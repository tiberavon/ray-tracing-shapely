"""
Python-specific module: field 3d -- the vector flux of a Lambertian disk, a trough's etendue over p3, and what a 2D field says about a solid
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
PYTHON-SPECIFIC MODULE: field 3d
===============================================================================
The 2D field of `vector_flux` is a field of the plane. A solid made from a
section by a generator (`optical_elements.generators`) has a 3D field, and
what the 2D one says about it depends on the generator:

- **An extrusion** (a trough, its source extruded with it). Each ray keeps
  p₃, and the slice at p₃ is the 2D scene with in-section momentum
  √(n² − p₃²) in place of n. The source's edges are lines along the
  extrusion, so every slice has the same edge rays, zones and flow lines:
  the 2D lines are exact. The étendue is the 2D one integrated over p₃
  (`trough_etendue`): U₃D = L ∫ U₂D(p₃) dp₃ = (π n / 2) L U₂D. For a
  Lambertian strip of width a in air, π a L.
- **A revolve.** For a Lambertian **disk** (the section's single source
  segment centred on the axis and across it) the field is known in closed
  form (Chaves eq. 5.50–5.52, `disk_vector_flux`, `disk_etendue`), and its
  lines in a meridian plane are the strip's hyperbolas, with foci at the
  rim (Field Theory §2.5): the revolved 2D lines are exact, and a mirror on
  one (the revolved trumpet) is ideal in 3D. The magnitudes are not the
  2D ones. With several pieces, edges at infinity or zones, the 3D lines are
  not the revolved 2D ones (a revolved CPC is not ideal); the 2D field is
  then a design approximation, measured in 3D through the Optiland bridge.

`validity_3d` says which case a field and a generator are in, as a value a
tool returns with its result, with the rays the scene's 2D trace is exact
for (`generators.reduction_report`) when it is given one.

A flat polygon's field is `polygon_vector_flux`; its **vector potential**,
`vector_potential_polygon`, turns a flux into a contour integral, so the
étendue from a source through a cell of any shape is one line integral
round the cell (`flux_through_polygon`, `C-FIELD-11`). Two more sources: an
elliptic disk, exactly (`elliptic_disk_vector_flux`, `C-FIELD-12`), and a
patch whose brightness depends on direction, by integration
(`patch_vector_flux`, `C-FIELD-13`).

The disk's field is in units of the basic radiance L*, as the 2D field is:
|**J**| = π n² sin² θ on the axis, θ the half-angle the disk subtends, and
π n² on the disk itself (its exitance over L*).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import numpy as np

XY = Tuple[float, float]


class Field3DError(ValueError):
    """A disk, a point or a trough that cannot be evaluated, with the reason."""


def _positive(v: Any, what: str) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError) as exc:
        raise Field3DError(f"{what} is a number, got {v!r}") from exc
    if not (math.isfinite(x) and x > 0.0):
        raise Field3DError(f"{what} must be positive and finite, got {v!r}")
    return x


# --- the Lambertian disk ----------------------------------------------------------------------


def disk_etendue(radius: float, rho: float, h: float, n: float = 1.0) -> float:
    """The étendue from a Lambertian disk of ``radius`` to a coaxial disk of radius ``rho`` at height
    ``h`` above it, in a medium of index ``n`` (Chaves eq. 5.50, times n²):
    U = n² π²/4 (√((ρ − d)² + h²) − √((ρ + d)² + h²))².

    Raises:
        Field3DError: A radius not positive, or a negative ``rho``.
    """
    d, n = _positive(radius, "radius"), _positive(n, "n")
    rho, h = float(rho), float(h)
    if rho < 0.0:
        raise Field3DError(f"rho is a radius, at least 0, got {rho}")
    a, b = math.hypot(rho - d, h), math.hypot(rho + d, h)
    # a - b without cancellation: (a² - b²) / (a + b) = -4 d rho / (a + b)
    diff = -4.0 * d * rho / (a + b) if a + b > 0.0 else 0.0
    return n * n * math.pi ** 2 / 4.0 * diff * diff


def disk_vector_flux(radius: float, rho: Any, h: Any, n: float = 1.0) -> Tuple[Any, Any]:
    """**J** of a Lambertian disk of ``radius`` in the plane h = 0, centred on the axis, emitting
    toward h > 0, at the meridional point (ρ, h): its components (J_ρ, J₃), Chaves eq. 5.51–5.52
    times n². ``rho`` and ``h`` may be arrays (of one shape); the result is then two arrays.

    The book's forms are rewritten without cancellation: with A = d² + ρ² + h² and
    S = √(A² − 4 d² ρ²), J_ρ = 2π n² d² h ρ / (S (A + S)), and J₃ = π n² (S + d² − ρ² − h²) / (2S),
    whose numerator is 4 d² h² / (S − d² + ρ² + h²) where d² − ρ² − h² < 0. On the axis J_ρ = 0
    and J₃ = π n² d² / (d² + h²). Behind the disk (h < 0) there is no light: (0, 0). On the disk
    (h = 0, ρ < d), J = (0, π n²); on its rim the field is singular (NaN).

    Raises:
        Field3DError: A radius or n not positive, a negative ρ.
    """
    d, n = _positive(radius, "radius"), _positive(n, "n")
    R, H = np.asarray(rho, dtype=float), np.asarray(h, dtype=float)
    if np.any(R < 0.0):
        raise Field3DError("rho is a distance from the axis, at least 0")
    d2 = d * d
    A = d2 + R * R + H * H
    S = np.sqrt(np.maximum(A * A - 4.0 * d2 * R * R, 0.0))
    B = d2 - R * R - H * H
    with np.errstate(divide="ignore", invalid="ignore"):
        top = np.where(B >= 0.0, S + B, 4.0 * d2 * H * H / (S - B))
        j3 = math.pi * n * n * top / (2.0 * S)
        jr = 2.0 * math.pi * n * n * d2 * H * R / (S * (A + S))
    rim = (S == 0.0)                                   # rho = d, h = 0
    on = (H == 0.0) & (R < d)
    jr = np.where(H < 0.0, 0.0, np.where(on, 0.0, jr))
    j3 = np.where(H < 0.0, 0.0, np.where(on, math.pi * n * n, j3))
    jr, j3 = np.where(rim, np.nan, jr), np.where(rim, np.nan, j3)
    if jr.ndim == 0:
        return float(jr), float(j3)
    return jr, j3


def disk_half_angle_deg(radius: float, h: float) -> float:
    """The half-angle the disk subtends on its axis at height ``h``: atan(d / h)."""
    d = _positive(radius, "radius")
    h = _positive(h, "h")
    return math.degrees(math.atan2(d, h))


@dataclass
class DiskFlowLine:
    """A flow line of a disk's field in a meridian plane: its (ρ, h) points, its length, and why it
    stopped (``"length"``, ``"axis"``, ``"source"``)."""
    points: list
    length: float
    stopped: str

    def as_dict(self) -> Dict[str, Any]:
        return {"points": [list(p) for p in self.points], "length": self.length, "stopped": self.stopped}


def _unit(radius: float, n: float, p: XY) -> Optional[XY]:
    jr, j3 = disk_vector_flux(radius, max(p[0], 0.0), p[1], n)
    m = math.hypot(jr, j3)
    if not math.isfinite(m) or m == 0.0:
        return None
    return jr / m, j3 / m


def disk_flow_line(radius: float, start: XY, step: float = 0.01, max_length: float = 10.0,
                   n: float = 1.0, direction: str = "forward") -> DiskFlowLine:
    """The flow line of a disk's **J** through ``start`` = (ρ, h), h > 0, in a meridian plane, by RK4
    on **J**/|**J**| at a fixed ``step`` (as `vector_flux.flow_line` in 2D). ``"forward"`` goes along
    **J** (away from the disk), ``"backward"`` against it, down to the disk; it stops on the axis
    (ρ < 0) or at the disk (h ≤ 0).

    Raises:
        Field3DError: A start not in the field (h ≤ 0, ρ < 0), a step or length not positive, an
            unknown direction.
    """
    d, n = _positive(radius, "radius"), _positive(n, "n")
    h_, L = _positive(step, "step"), _positive(max_length, "max_length")
    if direction not in ("forward", "backward"):
        raise Field3DError(f"direction is 'forward' or 'backward', got {direction!r}")
    p = (float(start[0]), float(start[1]))
    if p[0] < 0.0 or p[1] <= 0.0:
        raise Field3DError(f"a start is (rho, h) with rho >= 0 and h > 0 (in front of the disk), got {start!r}")
    sgn = 1.0 if direction == "forward" else -1.0

    def f(q: XY) -> Optional[XY]:
        u = _unit(d, n, q)
        return None if u is None else (sgn * u[0], sgn * u[1])
    pts, length = [p], 0.0
    while length < L - 1e-15:
        k1 = f(p)
        if k1 is None:
            return DiskFlowLine(pts, length, "source")
        k2 = f((p[0] + 0.5 * h_ * k1[0], p[1] + 0.5 * h_ * k1[1]))
        if k2 is None:
            return DiskFlowLine(pts, length, "source")
        k3 = f((p[0] + 0.5 * h_ * k2[0], p[1] + 0.5 * h_ * k2[1]))
        if k3 is None:
            return DiskFlowLine(pts, length, "source")
        k4 = f((p[0] + h_ * k3[0], p[1] + h_ * k3[1]))
        if k4 is None:
            return DiskFlowLine(pts, length, "source")
        q = (p[0] + h_ / 6.0 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]),
             p[1] + h_ / 6.0 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]))
        if q[1] <= 0.0:
            return DiskFlowLine(pts, length, "source")
        if q[0] < 0.0:
            return DiskFlowLine(pts, length, "axis")
        pts.append(q)
        length += h_
        p = q
    return DiskFlowLine(pts, length, "length")


# --- the Lambertian polygon ---------------------------------------------------------------------


def polygon_vector_flux(vertices: Any, points: Any, n: float = 1.0) -> np.ndarray:
    """**J** of a flat Lambertian polygon at ``points``, in units of the basic radiance L* as the disk's:
    J = (n² / 2) Σᵢ αᵢ ĝᵢ (Field Theory of Nonimaging Optics, eq. 3.32), αᵢ the angle side i subtends at
    the point, ĝᵢ the unit normal to the plane through the point and side i.

    The polygon emits to one side: the side its vertices turn counter-clockwise when seen from, the
    right-hand normal of their order. **J** there points away from the source (its component along that
    normal is the irradiance on a plane parallel to the source, positive); behind the source and in its
    plane it is 0. A point on a side or a vertex is singular (NaN).

    Args:
        vertices: (k, 3), k ≥ 3, the polygon's corners in order, coplanar (to 1e-9 of its size).
        points: (3,) or (m, 3).
        n: The index of the medium.

    Returns:
        (3,) or (m, 3), as ``points``.

    Raises:
        Field3DError: Fewer than 3 vertices, vertices not coplanar or of zero area, n not positive, or
            points not 3D.
    """
    n = _positive(n, "n")
    V = np.asarray(vertices, dtype=float)
    if V.ndim != 2 or V.shape[1] != 3 or len(V) < 3:
        raise Field3DError(f"vertices is (k, 3) with k >= 3, got shape {V.shape}")
    P = np.asarray(points, dtype=float)
    single = P.ndim == 1
    P = np.atleast_2d(P)
    if P.shape[1] != 3:
        raise Field3DError(f"points are 3D, got shape {np.asarray(points).shape}")
    W = np.roll(V, -1, axis=0)
    newell = 0.5 * np.cross(V, W).sum(axis=0)                     # area times the right-hand normal
    area = float(np.linalg.norm(newell))
    size = float(np.ptp(V, axis=0).max())
    if not area > 1e-12 * size * size:
        raise Field3DError("the polygon has no area")
    normal = newell / area
    if np.abs((V - V[0]) @ normal).max() > 1e-9 * size:
        raise Field3DError("the vertices are not coplanar")
    R = V[None, :, :] - P[:, None, :]                              # (m, k, 3)
    Rn = np.roll(R, -1, axis=1)
    c = np.cross(R, Rn)                                            # (m, k, 3)
    cn = np.linalg.norm(c, axis=2)
    alpha = np.arctan2(cn, np.einsum("mkj,mkj->mk", R, Rn))
    with np.errstate(divide="ignore", invalid="ignore"):
        g = c / cn[:, :, None]
        J = 0.5 * n * n * np.einsum("mk,mkj->mj", alpha, g)
    height = (P - V[0]) @ normal
    J = np.sign(J @ normal)[:, None] * J                          # away from the source
    J = np.where((height <= 0.0)[:, None], 0.0, J)
    return J[0] if single else J


# --- the vector potential: a flux as a contour integral --------------------------------------------


def vector_potential_polygon(vertices: Any, points: Any, n: float = 1.0) -> np.ndarray:
    """**A** of a flat Lambertian polygon, curl **A** = **J** in front of it, in units of L* times a
    length: **A** = -(n² / 2) Σ ∮ ln r d**l** over the sides (Field Theory eq. 3.19, 3.38), each side in
    closed form. Its circulation round a loop is the flux through it (`flux_through_polygon`).

    Args:
        vertices, n: As `polygon_vector_flux`.
        points: (3,) or (m, 3), in front of the polygon. Behind it, where no light goes, **A** is not the
            field's.
    """
    n = _positive(n, "n")
    V = np.asarray(vertices, dtype=float)
    P = np.asarray(points, dtype=float)
    single = P.ndim == 1
    P = np.atleast_2d(P)
    side = np.roll(V, -1, axis=0) - V
    length = np.linalg.norm(side, axis=1)
    e = side / length[:, None]
    R = V[None, :, :] - P[:, None, :]                              # (m, k, 3)
    t0 = np.einsum("mkj,kj->mk", R, e)
    h = np.linalg.norm(R - t0[:, :, None] * e, axis=2)

    def prim(t: np.ndarray) -> np.ndarray:                         # of ln sqrt(t² + h²)
        r = np.hypot(t, h)
        with np.errstate(divide="ignore", invalid="ignore"):
            log = np.where(r > 0.0, t * np.log(r), 0.0)
        return log - t + h * np.arctan2(t, h)
    A = -0.5 * n * n * np.einsum("mk,kj->mj", prim(t0 + length) - prim(t0), e)
    return A[0] if single else A


def vector_potential_disk(radius: float, rho: Any, h: Any, n: float = 1.0) -> Any:
    """**A** of a Lambertian disk at (ρ, h): its one component, round the axis. By symmetry the
    circulation round the circle through the point is the étendue through it, so A = U / (2πρ) with
    U `disk_etendue`'s (Field Theory eq. 3.71-3.73); 0 on the axis. Arrays accepted."""
    d, n = _positive(radius, "radius"), _positive(n, "n")
    R, H = np.asarray(rho, dtype=float), np.asarray(h, dtype=float)
    if np.any(R < 0.0):
        raise Field3DError("rho is a distance from the axis, at least 0")
    total = np.hypot(R - d, H) + np.hypot(R + d, H)
    out = 2.0 * math.pi * n * n * d * d * R / total ** 2           # disk_etendue / (2 pi rho)
    return float(out) if out.ndim == 0 else out


def flux_through_polygon(source: Any, cell: Any, n: float = 1.0, order: int = 48) -> float:
    """The étendue from a Lambertian polygon ``source`` through a polygon ``cell`` (times L*, the power):
    the circulation of the source's vector potential round the cell's edge (Field Theory eq. 3.33-3.34),
    by Gauss-Legendre on each of its sides. Nothing stands between the two.

    Args:
        source: (k, 3), as `polygon_vector_flux`'s: it emits along its right-hand normal.
        cell: (j, 3), in order; its edge need not be flat. Positive when the light goes out along the
            right-hand normal.
        n: The medium's index.
        order: Points per side. A cell whose edge comes near the source's needs more.

    Raises:
        Field3DError: A point of the cell behind the source, where there is no light; or
            `polygon_vector_flux`'s.
    """
    C = np.asarray(cell, dtype=float)
    if C.ndim != 2 or C.shape[1] != 3 or len(C) < 3:
        raise Field3DError(f"a cell is (j, 3) with j >= 3, got shape {C.shape}")
    V = np.asarray(source, dtype=float)
    polygon_vector_flux(V, C.mean(axis=0) + 1.0, n)                 # the source, checked
    newell = np.cross(V, np.roll(V, -1, axis=0)).sum(axis=0)
    height = (C - V[0]) @ (newell / np.linalg.norm(newell))
    if height.min() < -1e-12 * max(1.0, float(np.ptp(V, axis=0).max())):
        raise Field3DError("part of the cell is behind the source, where there is no light")
    x, w = np.polynomial.legendre.leggauss(int(order))
    total = 0.0
    for a, b in zip(C, np.roll(C, -1, axis=0)):
        A = vector_potential_polygon(V, a + 0.5 * (x[:, None] + 1.0) * (b - a), n)
        total += 0.5 * float(w @ (A @ (b - a)))
    return total


# --- other sources: an elliptic disk, a patch that is not Lambertian ------------------------------


def elliptic_disk_vector_flux(p: float, q: float, points: Any, n: float = 1.0) -> np.ndarray:
    """**J** of a Lambertian elliptic disk of semi-axes ``p`` (along x) and ``q`` (along y) in the plane
    z = 0, emitting toward +z, in units of L* (Field Theory §3.9, eq. 3.102).

    The lines from a point to the disk's rim make a cone; its matrix has one negative eigenvalue λ₃, whose
    eigenvector is the cone's axis and **J**'s direction. The cone's section is an ellipse of semi-axes
    √(-λ₃/λ₁) and √(-λ₃/λ₂) at unit distance, and |**J**| = π n² times the product of the sines of the
    half-angles they make. Behind the disk and in its plane 0 (its rim included).

    Args:
        p, q: The semi-axes.
        points: (3,) or (m, 3).
        n: The index.

    Raises:
        Field3DError: A semi-axis or n not positive, points not 3D.
    """
    p, q, n = _positive(p, "p"), _positive(q, "q"), _positive(n, "n")
    P = np.asarray(points, dtype=float)
    single = P.ndim == 1
    P = np.atleast_2d(P)
    if P.shape[1] != 3:
        raise Field3DError(f"points are 3D, got shape {np.asarray(points).shape}")
    out = np.zeros_like(P)
    front = P[:, 2] > 0.0
    x, y, h = P[front].T
    o = np.zeros_like(x)
    a, b, c = np.stack([-h, o, x], -1) / p, np.stack([o, -h, y], -1) / q, np.stack([o, o, o + 1.0], -1)
    M = a[:, :, None] * a[:, None, :] + b[:, :, None] * b[:, None, :] - c[:, :, None] * c[:, None, :]
    if len(M):
        lam, vec = np.linalg.eigh(M)
        s2 = -lam[:, :1] / (lam[:, 1:] - lam[:, :1])               # sin² of the two half-angles
        axis = vec[:, :, 0]
        out[front] = (math.pi * n * n * np.sqrt(s2.prod(axis=1)) * np.sign(axis[:, 2]))[:, None] * axis
    return out[0] if single else out


#: The most panels a patch's side is cut into, and the Gauss points along each.
PATCH_PANELS, PATCH_POINTS = 32, 12


def patch_vector_flux(corners: Any, points: Any, intensity: Any = 0.0, n: float = 1.0) -> np.ndarray:
    """**J** of a flat parallelogram whose brightness depends on the direction, but is the same all over it
    (Field Theory §1.11): **J** = n² ∫ I(θ) **r̂** / r² dA, θ from its normal.

    Args:
        corners: (4, 3), a parallelogram's corners in order; it emits along its right-hand normal.
        points: (3,) or (m, 3). Points behind it get 0.
        intensity: What each unit of area sends at θ. A number m: the brightness falls as cosᵐ θ, so
            I = cosᵐ⁺¹ θ, and **J** is in units of the brightness along the normal (0: Lambertian). Or a
            measured pair (theta_deg, I), θ increasing, as `rayfile.intensity_vs_angle` gives: linear
            between its angles; with I the whole source's, per steradian, over the patch's area, **J** is
            power per area.
        n: The index.

    Raises:
        Field3DError: Corners that are no parallelogram; an exponent not above -1; a bad table; a point in
            front, nearer to the patch than its longer side over 32.
    """
    n = _positive(n, "n")
    C = np.asarray(corners, dtype=float)
    if C.shape != (4, 3):
        raise Field3DError(f"a patch is 4 corners in 3D, got shape {C.shape}")
    u, v = C[1] - C[0], C[3] - C[0]
    sides = np.array([np.linalg.norm(u), np.linalg.norm(v)])
    normal = np.cross(u, v)
    area = float(np.linalg.norm(normal))
    if np.abs(C[0] + u + v - C[2]).max() > 1e-9 * sides.max() or not area > 1e-12 * sides.max() ** 2:
        raise Field3DError("the corners are not a parallelogram's, in order")
    normal = normal / area
    if np.ndim(intensity) == 0:
        m = float(intensity)
        if not (math.isfinite(m) and m > -1.0):
            raise Field3DError(f"the brightness's exponent is above -1, got {intensity!r}")

        def law(c: np.ndarray) -> np.ndarray:
            return c ** (m + 1.0)
    else:
        t, i = (np.asarray(w, dtype=float) for w in intensity)
        if t.ndim != 1 or t.shape != i.shape or len(t) < 2 or np.any(np.diff(t) <= 0.0) or np.any(i < 0.0) \
                or not np.all(np.isfinite(i)):
            raise Field3DError("a measured intensity is (theta_deg, I): θ increasing, I at least 0")

        def law(c: np.ndarray) -> np.ndarray:
            return np.interp(np.degrees(np.arccos(np.minimum(c, 1.0))), t, i)
    P = np.asarray(points, dtype=float)
    single = P.ndim == 1
    P = np.atleast_2d(P)
    if P.shape[1] != 3:
        raise Field3DError(f"points are 3D, got shape {np.asarray(points).shape}")
    out = np.zeros_like(P)
    front = np.nonzero((P - C[0]) @ normal > 0.0)[0]
    if len(front):
        # each point's nearest point of the patch, in (u, v)'s dual coordinates (exact for a rectangle)
        G = np.linalg.solve(np.array([[u @ u, u @ v], [u @ v, v @ v]]), np.array([u, v]) @ (P[front] - C[0]).T)
        G = np.clip(G, 0.0, 1.0)
        away = np.linalg.norm(P[front] - C[0] - G[0][:, None] * u - G[1][:, None] * v, axis=1)
        if sides.max() > PATCH_PANELS * away.min() * (1.0 + 1e-9):
            raise Field3DError(f"a point is {away.min():.3g} from the patch: nearer than its side over {PATCH_PANELS}")
        g, w = np.polynomial.legendre.leggauss(PATCH_POINTS)
        panels = np.ceil(sides.max() / away).astype(int)            # no panel longer than the distance
        panels = np.minimum(2 ** np.ceil(np.log2(np.maximum(panels, 1))).astype(int), PATCH_PANELS)
        for k in np.unique(panels):
            s = ((np.arange(k)[:, None] + 0.5 * (g + 1.0)) / k).ravel()
            ws = np.tile(0.5 * w / k, k)
            Q = (C[0] + s[:, None, None] * u + s[None, :, None] * v).reshape(-1, 3)
            W = area * np.outer(ws, ws).ravel()
            rows = front[panels == k]
            step = max(1, 2_000_000 // len(Q))
            for at in range(0, len(rows), step):
                some = rows[at:at + step]
                R = P[some][:, None, :] - Q[None, :, :]
                r = np.linalg.norm(R, axis=2)
                f = W * law(np.clip(R @ normal / r, 0.0, None)) / r ** 3
                out[some] = n * n * np.einsum("mq,mqj->mj", f, R)
    return out[0] if single else out


# --- the trough: the 2D étendue over p3 ----------------------------------------------------------


def trough_etendue(u_2d: float, length: float, n: float = 1.0, slices: int = 0) -> Dict[str, Any]:
    """A trough's 3D étendue from its section's, U₂D (computed with index ``n``), and its length L.

    Each p₃ slice of the trough is the section with in-section momentum √(n² − p₃²) in place of n
    (`p3_slices`), so its étendue is U₂D √(n² − p₃²)/n, and U₃D = L ∫ U₂D(p₃) dp₃ over |p₃| < n
    = (π n / 2) L U₂D. For a Lambertian strip of width a in air, U₂D = 2a and U₃D = π a L.

    Args:
        u_2d: The section's étendue, at index n.
        length: The trough's length.
        n: The medium's index.
        slices: With a positive count, the integral is also summed over that many slices of p₃ in
            (0, n), at their midpoints (``"by_slices"``, and each slice's ``"slices"``), as a
            slice-by-slice trace would add it; the two agree as the slices are refined.

    Returns:
        ``{"U_3d", "u_2d", "length", "n", "factor"}`` (factor = U₃D / (L U₂D) = π n / 2), and with
        ``slices`` ``"by_slices"`` and ``"slices"`` (p₃, its U₂D, its width).
    """
    n, L = _positive(n, "n"), _positive(length, "length")
    u = float(u_2d)
    if not (math.isfinite(u) and u >= 0.0):
        raise Field3DError(f"u_2d is an étendue, at least 0, got {u_2d!r}")
    out: Dict[str, Any] = {"U_3d": math.pi * n / 2.0 * L * u, "u_2d": u, "length": L, "n": n,
                           "factor": math.pi * n / 2.0}
    k = int(slices)
    if k > 0:
        rows, total = [], 0.0
        for i in range(k):
            p3 = n * (i + 0.5) / k
            u_slice = u * math.sqrt(n * n - p3 * p3) / n
            rows.append({"p3": p3, "u_2d": u_slice, "width": n / k})
            total += 2.0 * L * u_slice * n / k                  # both signs of p3
        out["by_slices"], out["slices"] = total, rows
    return out


# --- what a 2D field says about the solid ---------------------------------------------------------


def _is_disk(field: Any, generator: Any, tol: float = 1e-9) -> bool:
    """One finite piece, no obstacles, its middle on the revolve axis and the piece across it."""
    segs = list(getattr(field, "segments", []))
    if len(segs) != 1 or getattr(field, "obstacles", None):
        return False
    a, b = segs[0]
    if isinstance(a, dict) or isinstance(b, dict):
        return False
    (px, py), (ux, uy) = generator.point, generator.direction
    m = math.hypot(ux, uy)
    ux, uy = ux / m, uy / m
    mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
    off = abs(ux * (mid[1] - py) - uy * (mid[0] - px))
    along = abs((b[0] - a[0]) * ux + (b[1] - a[1]) * uy)
    scale = max(1.0, math.dist(a, b))
    return off <= tol * scale and along <= tol * scale


def validity_3d(field: Any = None, generator: Any = None, report: Any = None) -> Dict[str, Any]:
    """What a 2D field (a `vector_flux.LambertianSegments`), its flow lines and its étendue say about
    the solid ``generator`` makes (`generators.Extrude`, `Revolve`, `Free`, or None: undeclared).

    Returns:
        ``{"generator", "flow_lines", "magnitude", "exact"}``: the generator's kind (or None), what
        holds for the flow lines and for |**J**| and the étendue, and whether the flow lines are exact in
        3D (True, False, or None when nothing is declared). With ``report`` (a
        `generators.ReductionReport`), also ``"rays"``: what the 2D trace is exact for, and its note.
    """
    kind = None if generator is None else getattr(generator, "kind", type(generator).__name__.lower())
    out: Dict[str, Any]
    if generator is None:
        out = {"generator": None, "exact": None,
               "flow_lines": ("a 2D result: no generator is declared. Extruded in air with its source, every p3 "
                              "slice has these flow lines; revolved, they are exact only for a disk (one source "
                              "segment centred on the axis and across it)"),
               "magnitude": "2D units (per unit length of a trough); declare a generator for the solid's"}
    elif kind == "extrude":
        out = {"generator": "extrude", "exact": True,
               "flow_lines": ("exact in 3D: the source's edges are lines along the extrusion, so every p3 slice has "
                              "the same edge rays, zones and flow lines (the flow lines are flow surfaces)"),
               "magnitude": ("the étendue integrates over p3: U_3D = (pi n / 2) L U_2D (trough_etendue); for a "
                             "Lambertian strip of width a in air, pi a L")}
    elif kind == "revolve":
        if field is not None and _is_disk(field, generator):
            out = {"generator": "revolve", "exact": True,
                   "flow_lines": ("exact in 3D: the field is a Lambertian disk's, whose meridional flow lines are "
                                  "the strip's hyperbolas (foci at the rim), so a mirror on one is ideal in 3D"),
                   "magnitude": ("not the 2D one: the disk's J is disk_vector_flux (Chaves eq. 5.51-5.52) and its "
                                 "étendue disk_etendue (eq. 5.50); the 2D magnitudes are a meridional profile only")}
        else:
            out = {"generator": "revolve", "exact": False,
                   "flow_lines": ("a design approximation: with edges at infinity, several pieces or zones, the 3D "
                                  "flow lines are not the revolved 2D ones (a revolved CPC is not ideal); measure the "
                                  "solid in 3D"),
                   "magnitude": "a meridional profile only; the solid's étendue and J need a 3D trace"}
    else:
        out = {"generator": kind, "exact": False,
               "flow_lines": "no 3D statement: a free solid has no continuous symmetry for the section to stand for",
               "magnitude": "no 3D statement"}
    if report is not None:
        out["rays"] = {"exact_for": report.exact_for, "note": report.note}
    return out


__all__ = ["DiskFlowLine", "Field3DError", "disk_etendue", "disk_flow_line", "disk_half_angle_deg",
           "disk_vector_flux", "elliptic_disk_vector_flux", "flux_through_polygon", "patch_vector_flux",
           "polygon_vector_flux", "trough_etendue", "validity_3d", "vector_potential_disk", "vector_potential_polygon"]
