"""
Python-specific module: thermal fem
Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

===============================================================================
A part's cooling in the mould, by finite elements (`manufacturability`, `C-MFG-22`)
===============================================================================
The transient heat equation in the part, with constant properties (a
`ThermalBlock`'s), solved with scikit-fem (the `thermal` extra):

- `revolved_cooling`: a part revolved about an axis, on its half-section
  (r, z) in mm: the axisymmetric equation, the axis a line of symmetry.
- `extruded_cooling`: a profile (x, y) extruded over a length (None: a long
  bar). The planar solution times the slab's series along the length: exact
  for constant properties and a uniform mould.
- `box_cooling`: a box on a tetrahedral mesh, to check the solver against the
  series (`thermal.series_cooling`).

**The wall.** By default the faces against the mould are held at the mould's
temperature (eq. 8.2's own assumption). With a contact length ℓ = k / h_c (mm:
the part's conductivity over the polymer-to-steel contact coefficient, the
thickness of polymer that resists heat as much as the contact does), the wall
loses heat as −k ∂T/∂n = h_c (T − T_mould) instead; `contact_length_mm` makes
ℓ from h_c and k. ℓ = 0 is the held wall.

**When the part may leave.** The time the hottest point reaches the ejection
temperature (eq. 8.2's criterion), or the time no more than a share of the
part's volume is still above it (``above``: 0.25 leaves a quarter of the volume
hotter), and the time the mean does. The run keeps, at each step, the
temperature above which each share of the volume lies (`FemCooling.quantiles`),
so `FemCooling.time` reads any share and any ejection temperature from one run.
In the shares (the excess over the mould's temperature as a share of the
melt's) the temperatures do not enter the run, and times scale as 1/α at a
fixed contact length: one run per section and contact length serves every
thermal block. The time steps are BDF2 after one backward Euler step, on a
sparse LU factorisation.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .materials import ThermalBlock
from .sourced import ManufacturingError
from .thermal import series_cooling

_EXTRA = "the finite-element cooling needs the thermal extra: pip install ray-tracing-shapely[thermal]"

#: The volume shares a run keeps the temperature of, 0 (the hottest point) to a half, in hundredths.
SHARES: Tuple[float, ...] = tuple(round(0.01 * k, 2) for k in range(51))
_ROOTS = 60


def _skfem() -> Any:
    try:
        import skfem  # noqa: PLC0415 -- the thermal extra
    except ImportError as exc:  # pragma: no cover - the extra is in the test environment
        raise ManufacturingError(_EXTRA) from exc
    return skfem


def contact_length_mm(h_w_m2k: float, k_w_mk: float) -> float:
    """The contact length ℓ = k / h_c in mm: a polymer of conductivity ``k_w_mk`` (W/m·K) against the mould
    through a contact coefficient ``h_w_m2k`` (W/m²·K). The thickness of polymer that resists heat as
    much as the contact does."""
    if not (math.isfinite(h_w_m2k) and h_w_m2k > 0 and math.isfinite(k_w_mk) and k_w_mk > 0):
        raise ManufacturingError(f"a contact coefficient and a conductivity are positive, got {h_w_m2k!r} W/m²K "
                                 f"and {k_w_mk!r} W/mK")
    return 1000.0 * k_w_mk / h_w_m2k


@dataclass(frozen=True)
class FemCooling:
    """A part's cooling by finite elements.

    Attributes:
        hottest_s: Seconds until the hottest point reaches the ejection temperature (eq. 8.2's criterion).
        mean_s: Seconds until the part's mean temperature does.
        nodes, elements: The mesh's size.
        h_mm: The mesh's target edge length.
        dt_s: The time step.
        kind: "revolved", "extruded" or "box".
        history: (t s, hottest share, mean share) at each step: the excess temperature over the mould's,
            as a share of the melt's.
        above: The share of the volume allowed above the ejection temperature that ``eject_s`` is for.
        eject_s: Seconds until no more than ``above`` of the volume is above the ejection temperature (the
            hottest point's time for ``above`` = 0).
        contact_mm: The contact length k / h_c the wall had (0: held at the mould's temperature).
        target: The ejection temperature's share the run was for.
        alpha_mm2_s: The diffusivity the run was for.
        quantiles: At each step of ``history``, the share above which each of `SHARES` of the volume lies.
        fields: With ``keep_fields``, (points 2×N, triangles 3×E, [θ at each step of ``history``]) of the
            section's mesh, for pictures; else None.
    """

    hottest_s: float
    mean_s: float
    nodes: int
    elements: int
    h_mm: float
    dt_s: float
    kind: str
    history: List[Tuple[float, float, float]] = field(default_factory=list, repr=False)
    above: float = 0.0
    eject_s: float = math.nan
    contact_mm: float = 0.0
    target: float = math.nan
    alpha_mm2_s: float = math.nan
    quantiles: Any = field(default=None, repr=False)
    fields: Any = field(default=None, repr=False)

    def time(self, above: float = 0.0, target: Optional[float] = None, *, mean: bool = False,
             alpha_mm2_s: Optional[float] = None) -> float:
        """Seconds until no more than ``above`` of the volume (0 to 0.5; 0: the hottest point) is above the
        ejection temperature, or with ``mean`` until the mean is. ``target``: the ejection temperature as
        a share, (T_eject − T_mould) / (T_melt − T_mould); default the run's. ``alpha_mm2_s``: another
        diffusivity, the time scaled as 1/α (exact at the same contact length).

        Raises:
            ManufacturingError: A share outside 0-0.5, a target outside (0, 1), or one the run did not
                cool to (run it with a lower ``until``).
        """
        goal = self.target if target is None else float(target)
        if not 0 < goal < 1:
            raise ManufacturingError(f"an ejection share lies in (0, 1), got {goal!r}")
        tt = np.array([h[0] for h in self.history])
        if mean:
            curve = np.array([h[2] for h in self.history])
        else:
            if not 0 <= above <= SHARES[-1]:
                raise ManufacturingError(f"the share of the volume above the ejection temperature is 0 to "
                                         f"{SHARES[-1]:g}, got {above!r}")
            curve = np.array([np.interp(above, SHARES, row) for row in self.quantiles])
        below = np.nonzero(curve <= goal)[0]
        if not len(below):
            raise ManufacturingError(f"the run stopped at a share of {curve[-1]:.4g}, above {goal:.4g}: run it with "
                                     "a lower until")
        i = int(below[0])
        t = tt[0] if i == 0 else tt[i - 1] + (curve[i - 1] - goal) / (curve[i - 1] - curve[i]) * (tt[i] - tt[i - 1])
        return float(t) * (self.alpha_mm2_s / alpha_mm2_s if alpha_mm2_s else 1.0)

    def as_dict(self) -> Dict[str, Any]:
        return {"hottest_s": self.hottest_s, "mean_s": self.mean_s, "eject_s": self.eject_s, "above": self.above,
                "contact_mm": self.contact_mm, "nodes": self.nodes, "elements": self.elements, "h_mm": self.h_mm,
                "dt_s": self.dt_s, "kind": self.kind}


def _target(block: ThermalBlock) -> float:
    target = (block.eject_C - block.mould_C) / (block.melt_C - block.mould_C)
    if not 0 < target < 1:
        raise ManufacturingError(f"the ejection temperature must lie between the mould's and the melt's, got "
                                 f"{block.mould_C}/{block.eject_C}/{block.melt_C} °C")
    return target


def _checked(above: float, contact_mm: float, until: Optional[float], target: float) -> float:
    if not (isinstance(above, (int, float)) and 0 <= above <= SHARES[-1]):
        raise ManufacturingError(f"the share of the volume left above the ejection temperature is 0 to "
                                 f"{SHARES[-1]:g}, got {above!r}")
    if not (math.isfinite(contact_mm) and contact_mm >= 0):
        raise ManufacturingError(f"a contact length is 0 (the wall held at the mould's temperature) or positive "
                                 f"mm, got {contact_mm!r}")
    stop = target if until is None else float(until)
    if not 0 < stop <= target:
        raise ManufacturingError(f"until is a share in (0, the ejection share {target:.4g}], got {until!r}")
    return stop


def _polygon(profile: Any) -> Any:
    from shapely.geometry import Polygon  # noqa: PLC0415

    poly = profile if hasattr(profile, "exterior") else Polygon([tuple(map(float, p)) for p in profile])
    if not poly.is_valid or poly.is_empty or poly.area <= 0:
        raise ManufacturingError("a profile is a valid polygon with an area (a list of points, or a shapely Polygon)")
    return poly


def _mesh_polygon(poly: Any, h: float) -> Any:
    """A triangle mesh of ``poly``: its boundary at spacing ``h``, a staggered grid inside, Delaunay, and
    the triangles whose centroid is inside kept, less those of no area (three points along one straight
    edge: their stiffness would be ~1e16, and a wall behind a contact leaves their nodes free)."""
    from scipy.spatial import Delaunay  # noqa: PLC0415
    from shapely import contains_xy  # noqa: PLC0415

    fe = _skfem()
    rings = [poly.exterior, *poly.interiors]
    edge = np.vstack([np.asarray(r.segmentize(h).coords)[:-1] for r in rings])
    x0, y0, x1, y1 = poly.bounds
    dy = h * math.sqrt(3) / 2
    grid = [(x, y) for j, y in enumerate(np.arange(y0, y1 + dy, dy))
            for x in np.arange(x0 + (h / 2 if j % 2 else 0.0), x1 + h, h)]
    inner = poly.buffer(-0.45 * h)
    grid = np.asarray(grid)
    grid = grid[contains_xy(inner, grid[:, 0], grid[:, 1])] if len(grid) and not inner.is_empty else np.empty((0, 2))
    pts = np.vstack([edge, grid])
    tri = Delaunay(pts).simplices
    cen = pts[tri].mean(axis=1)
    tri = tri[contains_xy(poly, cen[:, 0], cen[:, 1])]
    a, b, c = pts[tri[:, 0]], pts[tri[:, 1]], pts[tri[:, 2]]
    area = 0.5 * np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1]))
    tri = tri[area > 1e-9 * h * h]
    used = np.unique(tri)
    remap = -np.ones(len(pts), dtype=int)
    remap[used] = np.arange(len(used))
    return fe.MeshTri(np.ascontiguousarray(pts[used].T), np.ascontiguousarray(remap[tri].T))


def _sampler(basis: Any, radial: bool) -> Tuple[Any, np.ndarray]:
    """(S, w): the field at the basis's quadrature points is S @ θ, each point standing for volume w (times
    r for a revolved part, whose volume is 2π r dA)."""
    from scipy.sparse import coo_matrix  # noqa: PLC0415

    nel, nqp = basis.dx.shape
    rows = np.arange(nel * nqp).reshape(nel, nqp)
    data, ii, jj = [], [], []
    for i, phi in enumerate(basis.basis):
        data.append(np.asarray(phi[0]).ravel())
        ii.append(rows.ravel())
        jj.append(np.repeat(basis.element_dofs[i], nqp))
    S = coo_matrix((np.concatenate(data), (np.concatenate(ii), np.concatenate(jj))),
                   shape=(nel * nqp, basis.N)).tocsr()
    w = np.asarray(basis.dx, dtype=float)
    if radial:
        w = w * np.asarray(basis.global_coordinates()[0])
    return S, w.ravel()


def _quantiles(values: np.ndarray, weights: np.ndarray, hottest: float, bins: int = 4096) -> np.ndarray:
    """The value above which each of `SHARES` of the (weighted) volume lies; the hottest point for 0. From a
    weighted histogram of ``bins`` over the values' range, linear within a bin (no sort: O(n) a step)."""
    lo, hi = float(values.min()), float(values.max())
    if hi - lo <= 1e-15:
        return np.full(len(SHARES), hottest)
    idx = np.minimum(((values - lo) / (hi - lo) * bins).astype(np.int64), bins - 1)
    mass = np.bincount(idx, weights=weights, minlength=bins)[::-1]          # hottest bin first
    cum = np.concatenate([[0.0], np.cumsum(mass)])
    cum /= cum[-1]
    edges = hi - (hi - lo) * np.arange(bins + 1) / bins                      # the bins' upper edges, falling
    return np.concatenate([[hottest], np.interp(np.asarray(SHARES[1:]), cum, edges)])


def _march(A: Any, M: Any, free: np.ndarray, alpha: float, until: float, t_guess: float, steps: int,
           probe: Callable[[np.ndarray, float], Tuple[float, float, np.ndarray]]) -> Tuple[float, List[Any]]:
    """Step M θ' = −α A θ from θ = 1 (0 on the held mould faces, those not in ``free``) until the hottest
    point falls to ``until``; (dt, [(t, hottest, mean, quantiles), ...]). A run that ends in under half of
    ``steps`` (the guess was long) is run again with ``steps`` over the time it took."""
    dt, rows = _steps(A, M, free, alpha, until, t_guess / steps, steps, probe)
    if len(rows) < steps // 2:
        dt, rows = _steps(A, M, free, alpha, until, rows[-1][0] / steps, steps, probe)
    return dt, rows


def _steps(A: Any, M: Any, free: np.ndarray, alpha: float, until: float, dt: float, steps: int,
           probe: Callable[[np.ndarray, float], Tuple[float, float, np.ndarray]]) -> Tuple[float, List[Any]]:
    from scipy.sparse.linalg import splu  # noqa: PLC0415

    Af, Mf = A[free][:, free].tocsc(), M[free][:, free].tocsc()
    be = splu((Mf + alpha * dt * Af).tocsc())
    bdf = splu((1.5 * Mf + alpha * dt * Af).tocsc())
    th = np.zeros(A.shape[0])
    th[free] = 1.0
    rows = [(0.0, *probe(np.ones(A.shape[0]), 0.0))]
    prev = th[free].copy()
    cur = be.solve(Mf @ prev)
    t, n = dt, 1
    while True:
        th[free] = cur
        rows.append((t, *probe(th, t)))
        if rows[-1][1] <= until:
            return dt, rows
        if n > 50 * steps:
            raise ManufacturingError("the cooling did not reach the ejection temperature: check the block")
        nxt = bdf.solve(Mf @ (2.0 * cur - 0.5 * prev))
        prev, cur = cur, nxt
        t, n = t + dt, n + 1


def _crossing(tt: Sequence[float], curve: Sequence[float], goal: float) -> float:
    for i in range(1, len(tt)):
        if curve[i] <= goal:
            return tt[i - 1] + (curve[i - 1] - goal) / (curve[i - 1] - curve[i]) * (tt[i] - tt[i - 1])
    raise ManufacturingError("the cooling did not reach the ejection temperature")  # pragma: no cover


def _result(rows: List[Any], target: float, above: float, contact: float, alpha: float, mesh: Any, h: float,
            dt: float, kind: str, kept: Optional[List[np.ndarray]] = None) -> FemCooling:
    tt = [r[0] for r in rows]
    hist = [(r[0], float(r[1]), float(r[2])) for r in rows]
    quant = np.array([r[3] for r in rows])
    hot = _crossing(tt, [r[1] for r in rows], target)
    mean = _crossing(tt, [r[2] for r in rows], target)
    out = FemCooling(hot, mean, mesh.nvertices, mesh.nelements, h, dt, kind, hist, float(above), math.nan,
                     float(contact), target, alpha, quant,
                     None if kept is None else (np.asarray(mesh.p), np.asarray(mesh.t), list(kept)))
    return replace(out, eject_s=out.time(above))


def _keeper(probe: Callable[[np.ndarray, float], Any], kept: Optional[List[np.ndarray]]) -> Callable[..., Any]:
    """``probe``, also keeping each field in ``kept`` (restarted at t = 0, so a rerun replaces it)."""
    if kept is None:
        return probe

    def keep(th: np.ndarray, t: float) -> Any:
        if t == 0:
            kept.clear()
        kept.append(th.copy())
        return probe(th, t)

    return keep


def _robin(fe: Any, mesh: Any, facets: np.ndarray, contact: float, radial: bool) -> Any:
    """The wall's term ∫ θ v / ℓ over the mould faces (times r for a revolved part)."""
    fb = fe.FacetBasis(mesh, fe.ElementTriP1() if mesh.dim() == 2 else fe.ElementTetP1(), facets=facets)
    if radial:
        form = fe.BilinearForm(lambda u, v, w: u * v * w.x[0] / contact)
    else:
        form = fe.BilinearForm(lambda u, v, w: u * v / contact)
    return form.assemble(fb)


def revolved_cooling(profile: Any, block: ThermalBlock, *, h_mm: Optional[float] = None, steps: int = 400,
                     above: float = 0.0, contact_mm: float = 0.0, until: Optional[float] = None,
                     keep_fields: bool = False) -> FemCooling:
    """The cooling of a part revolved about the z axis, from its half-section ``profile`` ((r, z) points in
    mm, r ≥ 0; the edges on r = 0 are the axis). Every other face is against the mould.

    Args:
        h_mm: The mesh's edge length; default a 40th of the section's larger extent.
        steps: Time steps over the plate estimate of the section's thickness.
        above: The share of the volume allowed above the ejection temperature for ``eject_s`` (0: the
            hottest point).
        contact_mm: The contact length k / h_c (`contact_length_mm`); 0 holds the faces at the mould's
            temperature.
        until: Run until the hottest point falls to this share (default the block's ejection share), for
            reading lower ejection temperatures from `FemCooling.time`.
        keep_fields: Keep the field at each step (`FemCooling.fields`).
    """
    fe = _skfem()
    poly = _polygon(profile)
    target = _target(block)
    stop = _checked(above, contact_mm, until, target)
    if poly.bounds[0] < -1e-9:
        raise ManufacturingError("a revolved profile lies at r >= 0 (its axis is r = 0)")
    x0, y0, x1, y1 = poly.bounds
    h = h_mm or max(x1 - x0, y1 - y0) / 40.0
    mesh = _mesh_polygon(poly, h)
    basis = fe.Basis(mesh, fe.ElementTriP1(), intorder=6)

    @fe.BilinearForm
    def stiff(u, v, w):
        return (u.grad[0] * v.grad[0] + u.grad[1] * v.grad[1]) * w.x[0]

    @fe.BilinearForm
    def mass(u, v, w):
        return u * v * w.x[0]

    K, M = stiff.assemble(basis), mass.assemble(basis)
    facets = mesh.boundary_facets()
    on_axis = np.all(mesh.p[0, mesh.facets[:, facets]] < 1e-9 * max(1.0, x1), axis=0)
    mould = facets[~on_axis]
    if contact_mm > 0:
        A, free = K + _robin(fe, mesh, mould, contact_mm, True), np.arange(mesh.nvertices)
    else:
        A, free = K, np.setdiff1d(np.arange(mesh.nvertices), np.unique(mesh.facets[:, mould]))
    S, w = _sampler(basis, True)
    total = float(w.sum())

    def probe(th: np.ndarray, t: float) -> Tuple[float, float, np.ndarray]:
        vals = S @ th
        hot = float(th.max())
        return hot, float(w @ vals) / total, _quantiles(vals, w, hot)

    kept: Optional[List[np.ndarray]] = [] if keep_fields else None
    guess = series_cooling("slab", [min(x1 - x0, y1 - y0)], block)
    dt, rows = _march(A, M, free, block.alpha_mm2_s, stop, guess, steps, _keeper(probe, kept))
    return _result(rows, target, above, contact_mm, block.alpha_mm2_s, mesh, h, dt, "revolved", kept)


def _slab_modes(L: float, contact: float) -> Tuple[np.ndarray, np.ndarray]:
    """(λ, c) of a plate ``L`` thick, its faces through a contact length ``contact`` (0: held): the
    excess at depth x from the middle is Σ c cos(λ x / (L/2)) exp(−λ² α t / (L/2)²)."""
    half = L / 2.0
    if contact <= 0:
        lam = (2 * np.arange(_ROOTS) + 1) * math.pi / 2
    else:
        bi = half / contact                                   # λ tan λ = Bi, one root in each (kπ, kπ + π/2)
        lam = np.empty(_ROOTS)
        for k in range(_ROOTS):
            lo, hi = k * math.pi + 1e-12, k * math.pi + math.pi / 2 - 1e-12
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                lo, hi = (mid, hi) if mid * math.tan(mid) < bi else (lo, mid)
            lam[k] = 0.5 * (lo + hi)
    c = 4 * np.sin(lam) / (2 * lam + np.sin(2 * lam))
    return lam, c


def extruded_cooling(profile: Any, length_mm: Optional[float], block: ThermalBlock, *,
                     h_mm: Optional[float] = None, steps: int = 400, above: float = 0.0, contact_mm: float = 0.0,
                     until: Optional[float] = None, keep_fields: bool = False) -> FemCooling:
    """The cooling of a profile ((x, y) points in mm) extruded over ``length_mm`` (None: a bar that does not
    end), every face against the mould. The planar solution times the slab's series along the length.
    ``above``, ``contact_mm``, ``until`` and ``keep_fields`` (the planar field) as in `revolved_cooling`."""
    fe = _skfem()
    poly = _polygon(profile)
    target = _target(block)
    stop = _checked(above, contact_mm, until, target)
    if length_mm is not None and not (math.isfinite(length_mm) and length_mm > 0):
        raise ManufacturingError(f"an extrusion's length is positive mm or None, got {length_mm!r}")
    x0, y0, x1, y1 = poly.bounds
    h = h_mm or max(x1 - x0, y1 - y0) / 40.0
    mesh = _mesh_polygon(poly, h)
    basis = fe.Basis(mesh, fe.ElementTriP1(), intorder=6)
    K = fe.asm(fe.BilinearForm(lambda u, v, w: u.grad[0] * v.grad[0] + u.grad[1] * v.grad[1]), basis)
    M = fe.asm(fe.BilinearForm(lambda u, v, w: u * v), basis)
    if contact_mm > 0:
        A, free = K + _robin(fe, mesh, mesh.boundary_facets(), contact_mm, False), np.arange(mesh.nvertices)
    else:
        A, free = K, np.setdiff1d(np.arange(mesh.nvertices), mesh.boundary_nodes())
    S, w = _sampler(basis, False)
    total = float(w.sum())
    alpha = block.alpha_mm2_s
    thick = min(x1 - x0, y1 - y0) if length_mm is None else min(x1 - x0, y1 - y0, length_mm)
    guess = series_cooling("slab", [thick], block)
    kept: Optional[List[np.ndarray]] = [] if keep_fields else None
    if length_mm is None:
        def probe(th: np.ndarray, t: float) -> Tuple[float, float, np.ndarray]:
            vals = S @ th
            hot = float(th.max())
            return hot, float(w @ vals) / total, _quantiles(vals, w, hot)

        dt, rows = _march(A, M, free, alpha, stop, guess, steps, _keeper(probe, kept))
        return _result(rows, target, above, contact_mm, alpha, mesh, h, dt, "extruded", kept)
    # the planar field at each step, times the slab along the length at Gauss points over its half
    L = float(length_mm)
    lam, c = _slab_modes(L, contact_mm)
    gz, gw = np.polynomial.legendre.leggauss(8)
    zeta = 0.5 * (gz + 1.0)                                    # depth from the middle over the half-length
    shapes = np.cos(np.outer(zeta, lam))                       # (nz, modes)
    joint_w = np.outer(w, gw).ravel()
    def slab(t: float) -> Tuple[np.ndarray, float, float]:
        if t <= 0:
            return np.ones(len(zeta)), 1.0, 1.0
        decay = c * np.exp(-lam ** 2 * alpha * t / (L / 2) ** 2)
        return shapes @ decay, float(decay.sum()), float((decay * np.sin(lam) / lam).sum())

    def probe(th: np.ndarray, t: float) -> Tuple[float, float, np.ndarray]:
        vals = S @ th
        z, centre, zmean = slab(t)
        joint = np.outer(vals, z).ravel()
        hot = float(th.max()) * centre
        return hot, float(w @ vals) / total * zmean, _quantiles(joint, joint_w, hot)

    dt, rows = _march(A, M, free, alpha, stop, guess, steps, _keeper(probe, kept))
    return _result(rows, target, above, contact_mm, alpha, mesh, h, dt, "extruded", kept)


def box_cooling(dims_mm: Sequence[float], block: ThermalBlock, *, n: int = 16, steps: int = 400,
                above: float = 0.0, contact_mm: float = 0.0, until: Optional[float] = None) -> FemCooling:
    """A box ``a × b × c`` mm on a tetrahedral mesh with ``n`` divisions a side, every face against the
    mould: the solver's check against `thermal.series_cooling` ("box"). ``above``, ``contact_mm`` and
    ``until`` as in `revolved_cooling`."""
    fe = _skfem()
    target = _target(block)
    stop = _checked(above, contact_mm, until, target)
    a, b, c = (float(d) for d in dims_mm)
    if not all(math.isfinite(d) and d > 0 for d in (a, b, c)):
        raise ManufacturingError(f"a box's sides are positive mm, got {list(dims_mm)!r}")
    tensor = fe.MeshTet.init_tensor(np.linspace(0, a, n + 1), np.linspace(0, b, n + 1), np.linspace(0, c, n + 1))
    mesh = fe.MeshTet(np.ascontiguousarray(tensor.p), np.ascontiguousarray(tensor.t))
    basis = fe.Basis(mesh, fe.ElementTetP1(), intorder=2)
    K = fe.asm(fe.BilinearForm(lambda u, v, w: u.grad[0] * v.grad[0] + u.grad[1] * v.grad[1]
                               + u.grad[2] * v.grad[2]), basis)
    M = fe.asm(fe.BilinearForm(lambda u, v, w: u * v), basis)
    if contact_mm > 0:
        A, free = K + _robin(fe, mesh, mesh.boundary_facets(), contact_mm, False), np.arange(mesh.nvertices)
    else:
        A, free = K, np.setdiff1d(np.arange(mesh.nvertices), mesh.boundary_nodes())
    S, w = _sampler(basis, False)
    total = float(w.sum())

    def probe(th: np.ndarray, t: float) -> Tuple[float, float, np.ndarray]:
        vals = S @ th
        hot = float(th.max())
        return hot, float(w @ vals) / total, _quantiles(vals, w, hot)

    guess = series_cooling("slab", [min(a, b, c)], block)
    dt, rows = _march(A, M, free, block.alpha_mm2_s, stop, guess, steps, probe)
    return _result(rows, target, above, contact_mm, block.alpha_mm2_s, mesh, max(a, b, c) / n, dt, "box")


__all__ = ["SHARES", "FemCooling", "box_cooling", "contact_length_mm", "extruded_cooling", "revolved_cooling"]
