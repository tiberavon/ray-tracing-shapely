"""
Python-specific module: the SMS 3D Köhler lens (Chaves §12.6)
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
Köhler channels cut into an SMS 3D lens: a one-directional integrator
===============================================================================
Chaves §12.6, Figs. 12.59-12.79. The base is an RR SMS 3D lens (``seeded3d``)
for two flat fronts w1, w2 tilted in x onto two receiver points R2, R1, its
faces fitted as height fields over a rectangle; its plane y = 0 is a plane of
symmetry, where it is a 2D SMS lens.

**The channels' edges** (Fig. 12.72, as Fig. 12.24 in 2D): in the plane
y = 0, from P_0 = Q_0 on the axis, the next edges P_k on the top and Q_k on
the bottom are the root of U1 = U2 = U3: U1 the étendue of the directions
between the fronts' onto P_{k-1} P_k, U2 = n times the crossed strings from
P_{k-1} P_k to Q_{k-1} Q_k, U3 the crossed strings from Q_{k-1} Q_k to R1 R2.
Through each edge runs a curve across the face: b_k on the top, e_k on the
bottom, the face's iso-curve x = const (the faces are parameterised by
(x, y); the book lets the parameterisation be chosen, Fig. 12.70).

**A Cartesian oval surface that contains a curve c and sends a front's rays
through a curve f** (Figs. 12.59-12.62): at a point P of c, every normal
normal to c's tangent t refracts the incoming ray onto one cone about t
(its half-angle from p1 . t = n cos a, eq. 12.11); the cone meets f at X
(eq. 12.13, a root along f), which fixes the ray and its optical path S
from the front through P to X. Rays leaving X with directions turned about
f's tangent at X, at the same optical path back to the front, give a curve
g through P across the lenticulation; each point's normal sends the front's
ray on to X. P moved along c gives the surface, one S per g.

**The lenticulations**, between b_k and b_{k+1} on the top and e_k and
e_{k+1} on the bottom, by either construction (decision D18):

- ``"edge"`` (Figs. 12.72-12.75): the top one contains b_k and sends w1's
  rays (the front moving toward +x) through e_{k+1}; the bottom one contains
  e_k and sends R2's (the receiver toward +x) through b_k. Each misses its
  far edge: a step there.
- ``"mid"`` (Figs. 12.77-12.78): the top one contains its middle curve b
  (x half-way between b_k and b_{k+1}) and sends the middle front's rays
  (along the mean of w1's and w2's directions) through the bottom's middle
  curve e; the bottom one contains e and sends the receivers' middle point's
  rays through b. Steps at both edges.

The channels on x < 0 are the mirror images. Beyond the last channel (to the
rectangle's end) each face keeps the base lens's. Each face is fitted strip
by strip (``freeform.fit_cut_height_field``): one B-spline, a jump at every
edge.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..freeform import BSplineSurface
from ..freeform.fit import HeightFieldFit, fit_cut_height_field
from .vec3 import Front3D, refraction_normal

#: How far (in the face's y) the cone's meeting with the target curve is searched from P's y.
_TAU_REACH = 0.4
#: Bisection steps.
_BISECT = 60
#: The construction methods (module docstring).
METHODS = ("edge", "mid")


class Kohler3DError(ValueError):
    """A layout or a construction that has no lenticulation."""


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


@dataclass(frozen=True)
class IsoCurve:
    """The curve x = ``x`` across a height field: (x, y, s(x, y)) with its unit tangent (along +y)."""
    surface: BSplineSurface
    x: float

    def point(self, y) -> np.ndarray:
        y = np.atleast_1d(np.asarray(y, dtype=float))
        x = np.full(y.shape, self.x)
        return np.stack([x, y, self.surface.sag(x, y)], axis=-1)

    def tangent(self, y) -> np.ndarray:
        y = np.atleast_1d(np.asarray(y, dtype=float))
        sy = self.surface.sag(np.full(y.shape, self.x), y, dy=1)
        return _unit(np.stack([np.zeros(y.shape), np.ones(y.shape), sy], axis=-1))


def _path(front: Front3D, Q: np.ndarray) -> np.ndarray:
    """The optical path from ``front`` to the points Q (k, 3)."""
    if front.kind == "point":
        return front.n * np.linalg.norm(Q - front.at, axis=-1)
    return front.n * (Q - front.at) @ front.d


def _arriving(front: Front3D, Q: np.ndarray) -> np.ndarray:
    """The direction of the front's light arriving at Q (k, 3)."""
    if front.kind == "point":
        return _unit(Q - front.at)
    return np.broadcast_to(front.d, Q.shape)


def _reach(X: np.ndarray, u: np.ndarray, n: float, front: Front3D, S: np.ndarray) -> np.ndarray:
    """s > 0 with n s + front.path(X + s u) = S, per row (NaN where none)."""
    if front.kind == "plane":
        den = n + front.n * (u @ front.d)
        s = (S - _path(front, X)) / den
    else:
        w = front.at - X
        nt = front.n
        a = nt * nt - n * n
        b = -2.0 * nt * nt * np.sum(w * u, axis=-1) + 2.0 * S * n
        c = nt * nt * np.sum(w * w, axis=-1) - S * S
        disc = b * b - 4.0 * a * c
        sq = np.sqrt(np.where(disc >= 0.0, disc, np.nan))
        roots = np.stack([(-b - sq) / (2.0 * a), (-b + sq) / (2.0 * a)])
        ok = (roots > 0.0) & (S - n * roots >= -1e-12 * np.maximum(1.0, np.abs(S)))
        s = np.where(ok, roots, np.inf).min(axis=0)
    return np.where((s > 0.0) & np.isfinite(s), s, np.nan)


def _rotate(u: np.ndarray, axis: np.ndarray, angle: np.ndarray) -> np.ndarray:
    """Rodrigues: u (k, 3) turned by ``angle`` (k,) about the unit ``axis`` (k, 3)."""
    c, s = np.cos(angle)[:, None], np.sin(angle)[:, None]
    return u * c + np.cross(axis, u) * s + axis * np.sum(axis * u, axis=-1, keepdims=True) * (1.0 - c)


@dataclass(frozen=True)
class OvalPatch:
    """A Cartesian oval lenticulation's points and normals, and each point's optical path (its g curve's S),
    with the curves it was built from."""
    points: np.ndarray
    normals: np.ndarray
    paths: np.ndarray
    targets: np.ndarray            # each point's X on the target curve


def oval_patch(contain: IsoCurve, source: Front3D, n: float, target: IsoCurve, x_range: Tuple[float, float],
               ys: Sequence[float], count: int, y_domain: Tuple[float, float]) -> OvalPatch:
    """The Cartesian oval surface containing ``contain`` that sends ``source``'s rays (index source.n outside,
    n inside) through ``target`` (module docstring), sampled on ``count`` points of each g curve between
    x_range's ends and one g curve per ``ys`` on ``contain``.

    Raises:
        Kohler3DError: A cone that misses the target curve within its domain, or a g curve that cannot reach
            the lenticulation's ends.
    """
    ys = np.asarray(ys, dtype=float)
    P = contain.point(ys)
    t = contain.tangent(ys)
    i = _arriving(source, P)
    cos_a = source.n * np.sum(i * t, axis=-1) / n                      # eq. 12.11
    lo = np.clip(ys - _TAU_REACH, *y_domain)
    hi = np.clip(ys + _TAU_REACH, *y_domain)

    def h(tau):
        d = target.point(tau) - P
        return np.sum(d * t, axis=-1) / np.linalg.norm(d, axis=-1) - cos_a   # eq. 12.13

    hlo, hhi = h(lo), h(hi)
    if np.any(np.sign(hlo) == np.sign(hhi)):
        k = int(np.argmax(np.sign(hlo) == np.sign(hhi)))
        raise Kohler3DError(f"the cone at y = {ys[k]:.4g} on the contained curve x = {contain.x:.4g} misses the "
                            f"target curve x = {target.x:.4g} within its domain.")
    for _ in range(_BISECT):
        mid = 0.5 * (lo + hi)
        hm = h(mid)
        same = np.sign(hm) == np.sign(hlo)
        lo, hlo, hi = np.where(same, mid, lo), np.where(same, hm, hlo), np.where(same, hi, mid)
    tau = 0.5 * (lo + hi)
    X = target.point(tau)
    tX = target.tangent(tau)
    S = _path(source, P) + n * np.linalg.norm(X - P, axis=-1)
    u0 = _unit(P - X)

    def at(angle):
        u = _rotate(u0, tX, angle)
        return X + _reach(X, u, n, source, S)[:, None] * u

    def angle_to(x_end):
        """The turn about t_X that takes the g curve to x = x_end, per g curve."""
        x0 = P[:, 0]
        if np.allclose(x0, x_end, atol=1e-14):
            return np.zeros(len(P))
        step = 1e-3
        sign = np.sign(at(np.full(len(P), step))[:, 0] - x0) * np.sign(x_end - x0)   # which way x grows
        a, b = np.zeros(len(P)), sign * step
        for _ in range(40):                                             # widen until past x_end
            xb = at(b)[:, 0]
            past = np.sign(xb - x_end) != np.sign(x0 - x_end)
            if np.all(past):
                break
            b = np.where(past, b, 2.0 * b)
        else:
            raise Kohler3DError(f"a g curve from x = {contain.x:.4g} does not reach x = {x_end:.4g}.")
        fa = x0 - x_end
        for _ in range(_BISECT):
            m = 0.5 * (a + b)
            fm = at(m)[:, 0] - x_end
            same = np.sign(fm) == np.sign(fa)
            a, fa, b = np.where(same, m, a), np.where(same, fm, fa), np.where(same, b, m)
        return 0.5 * (a + b)

    g0, g1 = angle_to(x_range[0]), angle_to(x_range[1])
    s = np.linspace(0.0, 1.0, count)
    angles = g0[:, None] + (g1 - g0)[:, None] * s[None, :]              # (rows, count)
    rows = len(P)
    Q = np.stack([at(angles[:, j]) for j in range(count)], axis=1).reshape(rows * count, 3)
    Xr = np.repeat(X, count, axis=0)
    if np.any(~np.isfinite(Q)):
        raise Kohler3DError("a g curve has no point at its optical path.")
    d_in = _arriving(source, Q)
    d_out = _unit(Xr - Q)
    normals = np.array([refraction_normal(a_, b_, source.n, n) for a_, b_ in zip(d_in, d_out)])
    normals *= np.sign(normals[:, 2:3])
    return OvalPatch(Q, normals, np.repeat(S, count), Xr)


@dataclass(frozen=True)
class ChannelEdges:
    """The channels' edges in the plane y = 0: ``top`` x values P_0 = 0 < P_1 < ..., ``bottom`` Q_k, and each
    channel's étendues (U1, U2, U3)."""
    top: np.ndarray
    bottom: np.ndarray
    etendues: np.ndarray


def _strings(A1, A2, B1, B2) -> float:
    d = np.linalg.norm
    return float(d(A1 - B2) + d(A2 - B1) - d(A1 - B1) - d(A2 - B2))


def march_channel_edges(top: BSplineSurface, bottom: BSplineSurface, w1: Front3D, w2: Front3D, r1: Front3D,
                        r2: Front3D, n: float, x_max: float, max_channels: int = 60, tol: float = 1e-13
                        ) -> ChannelEdges:
    """Edges on y = 0 by U1 = U2 = U3 (module docstring), from the axis while both stay within ``x_max``.

    Raises:
        Kohler3DError: Fronts that are not two planes, receivers that are not two points, or no first channel.
    """
    if w1.kind != "plane" or w2.kind != "plane" or r1.kind != "point" or r2.kind != "point":
        raise Kohler3DError("the channels are marched between two flat fronts and two receiver points.")

    def on(surface, x):
        """The face's point at x on y = 0, continued along its edge slope past its rectangle (for the solver's
        steps: a channel ending there stops the march)."""
        (x0, x1), _ = surface.domain
        xc = min(max(x, x0), x1)
        z = float(surface.sag(np.array([xc]), np.array([0.0]))[0])
        if xc != x:
            z += float(surface.sag(np.array([xc]), np.array([0.0]), dx=1)[0]) * (x - xc)
        return np.array([x, 0.0, z])

    span = w1.d - w2.d                                                  # U1 = |Δ . (d1 - d2)| (2D, in y = 0)

    def U(p1, p2, q1, q2):
        P1, P2, Q1, Q2 = on(top, p1), on(top, p2), on(bottom, q1), on(bottom, q2)
        return np.array([abs(float(np.dot(P2 - P1, span))) * w1.n, n * _strings(P1, P2, Q1, Q2),
                         abs(_strings(Q1, Q2, r1.at, r2.at))])

    xs_p, xs_q, us = [0.0], [0.0], []
    guess = None
    while len(us) < max_channels:
        p1, q1 = xs_p[-1], xs_q[-1]
        z = np.array(guess if guess is not None else (p1 + 0.05 * x_max, q1 + 0.05 * x_max))
        for _ in range(80):
            u = U(p1, z[0], q1, z[1])
            r = np.array([u[0] - u[1], u[1] - u[2]])
            J = np.zeros((2, 2))
            h = 1e-7 * max(1.0, x_max)
            for j in range(2):
                zz = z.copy()
                zz[j] += h
                uu = U(p1, zz[0], q1, zz[1])
                J[:, j] = (np.array([uu[0] - uu[1], uu[1] - uu[2]]) - r) / h
            dz = np.linalg.solve(J, -r)
            z = z + dz
            if np.abs(dz).max() < tol * max(1.0, x_max):
                break
        if not (z[0] > p1 and z[1] > q1) or np.any(~np.isfinite(z)):
            if not us:
                raise Kohler3DError(f"no first channel from the axis (found P = {z[0]:.4g}, Q = {z[1]:.4g}).")
            break
        if z[0] > x_max or z[1] > x_max:
            break
        xs_p.append(float(z[0]))
        xs_q.append(float(z[1]))
        us.append(U(p1, z[0], q1, z[1]))
        guess = (2.0 * z[0] - p1, 2.0 * z[1] - q1)
    return ChannelEdges(np.array(xs_p), np.array(xs_q), np.array(us))


def _mirror(points: np.ndarray) -> np.ndarray:
    return points * np.array([-1.0, 1.0, 1.0])


def _middle(a: Front3D, b: Front3D) -> Front3D:
    if a.kind == "plane":
        return Front3D.plane(0.5 * (a.at + b.at), _unit(a.d + b.d), a.n)
    return Front3D.point(0.5 * (a.at + b.at), a.n)


@dataclass
class SMSKohler3D:
    """Köhler channels cut into an SMS 3D lens (module docstring).

    Attributes:
        method: ``"edge"`` or ``"mid"``.
        edges: The channels' edges on y = 0.
        x_max, y_half: The faces' rectangle |x| <= x_max, |y| <= y_half.
        top, bottom: Each face's strips, from -x_max to x_max: (points, normals) per strip (the channels'
            lenticulations, mirrored on x < 0, and the base lens's beyond the last channel).
        patches: Per channel (x >= 0), the top and bottom lenticulations.
        n: The glass's index.
        base: The base lens's faces (top, bottom).
    """
    method: str
    edges: ChannelEdges
    x_max: float
    y_half: float
    top: List[Tuple[np.ndarray, np.ndarray]]
    bottom: List[Tuple[np.ndarray, np.ndarray]]
    patches: List[Tuple[OvalPatch, OvalPatch]]
    n: float
    base: Tuple[BSplineSurface, BSplineSurface]
    fits: Dict[str, HeightFieldFit] = field(default_factory=dict)

    def cuts(self, face: str) -> np.ndarray:
        """The face's strip edges, -x_max ... x_max (the channels' edges mirrored, and the rectangle's ends)."""
        e = self.edges.top if face == "top" else self.edges.bottom
        inner = e[1:] if e[-1] < self.x_max else e[1:-1]
        return np.concatenate([[-self.x_max], -inner[::-1], [0.0], inner, [self.x_max]])

    def points(self, face: str) -> Tuple[np.ndarray, np.ndarray]:
        """All the face's points and normals."""
        strips = self.top if face == "top" else self.bottom
        return np.vstack([p for p, _ in strips]), np.vstack([m for _, m in strips])

    def surface(self, face: str, spans: Tuple[int, int] = (4, 24)) -> HeightFieldFit:
        """The face fitted strip by strip, a jump at each edge (``fit_cut_height_field``); cached per spans."""
        key = f"{face}{tuple(spans)}"
        if key not in self.fits:
            strips = self.top if face == "top" else self.bottom
            self.fits[key] = fit_cut_height_field(strips, self.cuts(face), (-self.y_half, self.y_half), spans)
        return self.fits[key]

    def steps(self, face: str, spans: Tuple[int, int] = (4, 24), samples: int = 21) -> np.ndarray:
        """The fitted face's jump at each of its edges on x >= 0 (the axis's included): a row per edge,
        (x, the jump on y = 0 as the height just left of the edge less the height at it, the largest |jump|
        over ``samples`` points across)."""
        s = self.surface(face, spans).surface
        y = np.linspace(-self.y_half, self.y_half, samples)
        out = []
        for x in self.cuts(face)[1:-1]:
            if x < 0.0:
                continue
            jump = s.sag(np.full(samples, np.nextafter(x, -np.inf)), y) - s.sag(np.full(samples, x), y)
            at0 = float(s.sag(np.array([np.nextafter(x, -np.inf)]), np.array([0.0]))[0]
                        - s.sag(np.array([x]), np.array([0.0]))[0])
            out.append((float(x), at0, float(np.abs(jump).max())))
        return np.array(out)

    def path_errors(self) -> float:
        """The largest error of a lenticulation's points against their g curve's optical path (with the
        front's path recomputed through each point)."""
        worst = 0.0
        for k, (top_patch, bottom_patch) in enumerate(self.patches):
            for patch, source in ((top_patch, self._sources[k][0]), (bottom_patch, self._sources[k][1])):
                S = _path(source, patch.points) + self.n * np.linalg.norm(patch.targets - patch.points, axis=-1)
                worst = max(worst, float(np.abs(S - patch.paths).max()))
        return worst

    _sources: List[Tuple[Front3D, Front3D]] = field(default_factory=list)

    def report(self) -> Dict[str, Any]:
        return {"method": self.method, "channels": int(len(self.edges.top) - 1),
                "top_edges": self.edges.top.tolist(), "bottom_edges": self.edges.bottom.tolist(),
                "etendues": self.edges.etendues.tolist(),
                "points": [len(self.points("top")[0]), len(self.points("bottom")[0])],
                "path_error": self.path_errors()}


def _base_strip(surface: BSplineSurface, x0: float, x1: float, y_half: float, nx: int, ny: int
                ) -> Tuple[np.ndarray, np.ndarray]:
    gx, gy = np.meshgrid(np.linspace(x0, x1, nx), np.linspace(-y_half, y_half, ny))
    x, y = gx.ravel(), gy.ravel()
    return np.stack([x, y, surface.sag(x, y)], axis=-1), surface.normal(x, y)


def design_sms_kohler_3d(top: BSplineSurface, bottom: BSplineSurface, w1: Front3D, w2: Front3D, r1: Front3D,
                         r2: Front3D, n: float, method: str = "edge", *, x_max: Optional[float] = None,
                         y_half: Optional[float] = None, rows: int = 41, count: int = 15) -> SMSKohler3D:
    """Köhler channels in an SMS 3D lens's faces (module docstring).

    Args:
        top, bottom: The base lens's faces, height fields over one rectangle symmetric about x = 0 and y = 0;
            the plane y = 0 a plane of symmetry of the layout.
        w1, w2: The flat fronts, w1's light moving toward +x (onto r2), w2's toward -x (onto r1).
        r1, r2: The receiver points, r1 at -x, r2 at +x.
        n: The glass's index.
        method: ``"edge"`` or ``"mid"``.
        x_max: The channelled faces' half-width in x (by default the base's).
        y_half: Their half-height in y; by default 0.94 of the base's, so each cone meets its target curve
            inside the base.
        rows: g curves per lenticulation (points along the contained curve, |y| <= y_half).
        count: Points along each g curve.

    Raises:
        Kohler3DError: An unknown method, a layout the module does not take, or a lenticulation that cannot be
            built.
    """
    if method not in METHODS:
        raise Kohler3DError(f"method is one of {METHODS}, got {method!r}.")
    if not (w1.kind == "plane" and w2.kind == "plane" and w1.d[0] > 0.0 > w2.d[0]):
        raise Kohler3DError("w1 and w2 are flat fronts, w1's light moving toward +x and w2's toward -x.")
    if not (r1.kind == "point" and r2.kind == "point" and r1.at[0] < 0.0 < r2.at[0]):
        raise Kohler3DError("r1 and r2 are points, r1 at -x and r2 at +x.")
    (bx0, bx1), (by0, by1) = top.domain
    x_max = float(bx1) if x_max is None else float(x_max)
    y_half = 0.94 * float(by1) if y_half is None else float(y_half)
    y_domain = (float(by0), float(by1))
    edges = march_channel_edges(top, bottom, w1, w2, r1, r2, n, x_max)
    ys = np.linspace(-y_half, y_half, rows)
    middle_front, middle_receiver = _middle(w1, w2), _middle(r1, r2)
    patches, sources = [], []
    tops, bottoms = [], []
    for k in range(len(edges.top) - 1):
        p0, p1 = edges.top[k], edges.top[k + 1]
        q0, q1 = edges.bottom[k], edges.bottom[k + 1]
        if method == "edge":
            spec_top = (IsoCurve(top, p0), w1, IsoCurve(bottom, q1))
            spec_bottom = (IsoCurve(bottom, q0), r2, IsoCurve(top, p0))
        else:
            pm, qm = 0.5 * (p0 + p1), 0.5 * (q0 + q1)
            spec_top = (IsoCurve(top, pm), middle_front, IsoCurve(bottom, qm))
            spec_bottom = (IsoCurve(bottom, qm), middle_receiver, IsoCurve(top, pm))
        a = oval_patch(spec_top[0], spec_top[1], n, spec_top[2], (p0, p1), ys, count, y_domain)
        b = oval_patch(spec_bottom[0], spec_bottom[1], n, spec_bottom[2], (q0, q1), ys, count, y_domain)
        patches.append((a, b))
        sources.append((spec_top[1], spec_bottom[1]))
        tops.append((a.points, a.normals))
        bottoms.append((b.points, b.normals))
    per = max(count, 6)
    for face, surface, last, store in (("top", top, edges.top[-1], tops), ("bottom", bottom, edges.bottom[-1], bottoms)):
        if last < x_max:
            store.append(_base_strip(surface, last, x_max, y_half, per, rows))

    def both(parts):
        """The strips on x >= 0, each clipped to |y| <= y_half, with their mirrors on x <= 0, from -x_max."""
        kept = []
        for P, N in parts:
            keep = np.abs(P[:, 1]) <= y_half
            kept.append((P[keep], N[keep]))
        return [(_mirror(P), _mirror(N)) for P, N in kept[::-1]] + kept

    design = SMSKohler3D(method, edges, x_max, y_half, both(tops), both(bottoms), patches, float(n), (top, bottom))
    design._sources = sources
    return design


__all__ = ["ChannelEdges", "IsoCurve", "Kohler3DError", "METHODS", "OvalPatch", "SMSKohler3D",
           "design_sms_kohler_3d", "march_channel_edges", "oval_patch"]
