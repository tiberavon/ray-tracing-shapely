"""
Python-specific module: stress -- the Petzval sum of a thick lens, lens stress and symmetry, and the thin Cooke triplet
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
Lens stress and the classical lenses (Sasián, *Introduction to Lens Design*, chapter 12)
===============================================================================
How a lens's power is spread over its surfaces, and how symmetric it is about
its stop, from its first-order rays; the Petzval radius of a thick lens; and
the thin-lens equations of the Cooke triplet.

- `ParaxialSurface`: one surface's curvature, indices, and its marginal and
  chief rays' heights and slopes, as a paraxial trace gives them.
- `petzval_radius_thick(surfaces)`: the Petzval radius from the surfaces
  (eq. 12.1), independent of the thicknesses.
- `weighted_power` (w = φy = n′u′ − nu, eq. 12.5), `power_distribution`
  (W, eq. 12.6), `stop_symmetry` (S, eq. 12.7), `ray_stress` (R, eq. 12.8,
  from real rays' n sin I).
- `thin_triplet(f, n, nu, length)`: the three thin lenses and two air spaces
  of a Cooke triplet with the stop at the middle lens, solving equations
  12.10 to 12.13 (power, axial and lateral colour, Petzval).

Slopes follow the paraxial convention n′u′ = nu − yφ. W and S square each
surface's term, so their sign does not matter. A surface counts in W and S
when it changes the index (a dummy surface, such as a stop in air, does not).
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Sequence


@dataclass(frozen=True)
class ParaxialSurface:
    """One surface as a paraxial trace sees it.

    Attributes:
        c: curvature, 1/mm (0 for a plane).
        n, n_prime: the index before and after it.
        y, u, u_prime: the marginal ray's height, and its slope before and after the surface.
        ybar, ubar: the chief ray's height, and its slope before the surface.
    """

    c: float
    n: float
    n_prime: float
    y: float
    u: float
    u_prime: float
    ybar: float
    ubar: float

    @property
    def refracts(self) -> bool:
        """Whether the surface changes the index (a dummy surface does not)."""
        return self.n != self.n_prime


def petzval_radius_thick(surfaces: Sequence[ParaxialSurface], *, rho_object: float = math.inf) -> float:
    """The Petzval radius ρ′ of a lens from its surfaces (eq. 12.1):

        1/(n′_k ρ′) − 1/(n_1 ρ_1) = −Σ (n′_i − n_i)/(n_i n′_i r_i).

    Thicknesses do not enter. ``rho_object``: the object surface's radius (a flat object by default).

    Raises:
        ValueError: no surfaces, or a Petzval sum of zero (a flat Petzval surface).
    """
    if not surfaces:
        raise ValueError("no surfaces")
    total = -sum((s.n_prime - s.n) / (s.n * s.n_prime) * s.c for s in surfaces)
    if math.isfinite(rho_object):
        total += 1.0 / (surfaces[0].n * rho_object)
    if total == 0.0:
        raise ValueError("the Petzval sum is zero: the Petzval surface is flat")
    return 1.0 / (surfaces[-1].n_prime * total)


def weighted_power(s: ParaxialSurface) -> float:
    """The surface's weighted power, w = φy, as the change n′u′ − nu of the marginal ray (eq. 12.5)."""
    return s.n_prime * s.u_prime - s.n * s.u


def chief_invariant(s: ParaxialSurface) -> float:
    """The chief ray's refraction invariant at the surface, Ā = n(ū + cȳ)."""
    return s.n * (s.ubar + s.c * s.ybar)


def _counted(surfaces: Sequence[ParaxialSurface]) -> List[ParaxialSurface]:
    counted = [s for s in surfaces if s.refracts]
    if not counted:
        raise ValueError("no surface changes the index")
    return counted


def _image_slope(surfaces: Sequence[ParaxialSurface]) -> float:
    last = surfaces[-1]
    nu = last.n_prime * last.u_prime
    if nu == 0.0:
        raise ValueError("the marginal ray leaves parallel to the axis: an afocal lens has no W or S")
    return nu


def power_distribution(surfaces: Sequence[ParaxialSurface], *, magnification: float = 0.0) -> float:
    """W, how the power is spread over the surfaces (eq. 12.6):

        W = √( Σ (φy / n′_k u′_k)² / (k (1 − m)²) ),

    k the surfaces that refract, m the transverse magnification (0 for an object at infinity). Independent of
    scale and of the conjugates; a single surface has W = 1, and splitting the power lowers it.

    Raises:
        ValueError: no refracting surface, an afocal lens, or m = 1.
    """
    if magnification == 1.0:
        raise ValueError("m = 1 leaves W undefined")
    counted = _counted(surfaces)
    nu = _image_slope(surfaces)
    total = sum((weighted_power(s) / nu) ** 2 for s in counted)
    return math.sqrt(total / (len(counted) * (1.0 - magnification) ** 2))


def stop_symmetry(surfaces: Sequence[ParaxialSurface], stop: int, *, magnification: float = 0.0) -> float:
    """S, how far the lens is from symmetric about its stop (eq. 12.7):

        S = √( Σ (Ā Δ(u/n) y / (n′_k u′_k Ā_stop y_stop))² / (k (1 − m)²) ),

    ``stop`` the index of the stop surface in ``surfaces``. Independent of the field, the scale and the F-number.

    Raises:
        ValueError: no refracting surface, an afocal lens, m = 1, a stop outside the list, or a chief ray that
            does not cross the stop at an angle.
    """
    if magnification == 1.0:
        raise ValueError("m = 1 leaves S undefined")
    if not 0 <= stop < len(surfaces):
        raise ValueError(f"the stop is surface {stop}, outside 0..{len(surfaces) - 1}")
    counted = _counted(surfaces)
    nu = _image_slope(surfaces)
    st = surfaces[stop]
    norm = nu * chief_invariant(st) * st.y
    if norm == 0.0:
        raise ValueError("the chief ray's invariant or the marginal height at the stop is zero")
    total = sum((chief_invariant(s) * (s.u_prime / s.n_prime - s.u / s.n) * s.y / norm) ** 2 for s in counted)
    return math.sqrt(total / (len(counted) * (1.0 - magnification) ** 2))


def ray_stress(n_sin_i: Sequence[float]) -> float:
    """R, the RMS of a real ray's n sin I over the surfaces (eq. 12.8): large angles of incidence, large higher
    orders.

    Raises:
        ValueError: no values.
    """
    if not n_sin_i:
        raise ValueError("no values")
    return math.sqrt(sum(v * v for v in n_sin_i) / len(n_sin_i))


def _triplet_rays(phi: Sequence[float], d1: float, d2: float) -> Dict[str, float]:
    pa, pb, _ = phi
    yb = 1.0 - d1 * pa
    yc = yb - d2 * (pa + yb * pb)
    return {"y_a": 1.0, "y_b": yb, "y_c": yc, "ybar_a": -d1, "ybar_b": 0.0, "ybar_c": d2}


def _triplet_residuals(x: Sequence[float], f: float, n: Sequence[float], nu: Sequence[float],
                       length: float, petzval_ratio: float = math.inf) -> List[float]:
    pa, pb, pc, d1 = x
    r = _triplet_rays((pa, pb, pc), d1, length - d1)
    ys = (r["y_a"], r["y_b"], r["y_c"])
    ybars = (r["ybar_a"], r["ybar_b"], r["ybar_c"])
    phis = (pa, pb, pc)
    return [sum(y * p for y, p in zip(ys, phis)) - 1.0 / f,                                 # 12.10, y_a = 1
            f * sum(y * y * p / v for y, p, v in zip(ys, phis, nu)),                        # 12.11
            sum(y * yb * p / v for y, yb, p, v in zip(ys, ybars, phis, nu)),                # 12.12
            f * sum(p / k for p, k in zip(phis, n)) + 1.0 / petzval_ratio]                  # 12.13, ρ = ratio·f


def _solve4(a: List[List[float]], b: List[float]) -> List[float]:
    m = [row[:] + [bi] for row, bi in zip(a, b)]
    size = len(b)
    for col in range(size):
        piv = max(range(col, size), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-300:
            raise ZeroDivisionError("singular")
        m[col], m[piv] = m[piv], m[col]
        for r in range(size):
            if r != col:
                k = m[r][col] / m[col][col]
                m[r] = [x - k * y for x, y in zip(m[r], m[col])]
    return [m[i][size] / m[i][i] for i in range(size)]


def thin_triplet(f: float, n: Sequence[float], nu: Sequence[float], length: float, *,
                 petzval_ratio: float = math.inf, tol: float = 1e-12, max_iter: int = 100) -> Dict[str, float]:
    """The thin Cooke triplet: powers φ_a, φ_b, φ_c and air spaces d_1 + d_2 = ``length``, the stop at the middle
    lens, the object at infinity, solving at once (eqs. 12.10–12.13):

        y_a φ_a + y_b φ_b + y_c φ_c = y_a φ          (the focal length)
        Σ y² φ/ν = 0                                (no axial colour)
        Σ y ȳ φ/ν = 0                               (no lateral colour)
        Σ φ/n = −1/ρ                                (the Petzval radius ρ = ``petzval_ratio``·f; flat by default)

    A flat Petzval surface stresses the lens; the book's Cooke triplet leaves ρ/f about −3.2 (§12.4).

    Args:
        f: the focal length, mm.
        n, nu: each lens's index and Abbe number, front to back.
        length: the two air spaces together, mm.
        petzval_ratio: ρ/f, the Petzval radius over the focal length (``math.inf``: flat).

    Returns:
        ``phi_a``, ``phi_b``, ``phi_c`` (1/mm), ``f_a``, ``f_b``, ``f_c``, ``d1``, ``d2`` (mm), the marginal ray's
        heights ``y_a``, ``y_b``, ``y_c`` (y_a = 1) and the chief ray's ``ybar_a``, ``ybar_c`` (unit slope through
        the stop).

    Raises:
        ValueError: not three lenses, a length or focal length not positive, or no solution with both spaces
            positive (Newton's method from several starts).
    """
    if len(n) != 3 or len(nu) != 3:
        raise ValueError("a triplet has three lenses: three indices and three Abbe numbers")
    if not (f > 0 and length > 0):
        raise ValueError("the focal length and the length must be positive")
    if petzval_ratio == 0.0:
        raise ValueError("petzval_ratio is ρ/f: 0 is a Petzval surface of no radius")
    for scale in (1.5, 2.0, 2.5, 3.0, 1.2):
        x = [scale / f, -2.0 * scale / f, scale / f, length / 2.0]
        for _ in range(max_iter):
            r = _triplet_residuals(x, f, n, nu, length, petzval_ratio)
            if max(abs(v) for v in r) < tol:
                break
            jac = []
            for j in range(4):
                h = 1e-7 * max(abs(x[j]), 1e-3 / f if j < 3 else 1e-3)
                xp = list(x)
                xp[j] += h
                rp = _triplet_residuals(xp, f, n, nu, length, petzval_ratio)
                jac.append([(a - b) / h for a, b in zip(rp, r)])
            a = [[jac[j][i] for j in range(4)] for i in range(4)]
            try:
                step = _solve4(a, [-v for v in r])
            except ZeroDivisionError:
                break
            x = [xi + si for xi, si in zip(x, step)]
        else:
            continue
        if max(abs(v) for v in _triplet_residuals(x, f, n, nu, length, petzval_ratio)) < tol and 0 < x[3] < length:
            pa, pb, pc, d1 = x
            rays = _triplet_rays((pa, pb, pc), d1, length - d1)
            return {"phi_a": pa, "phi_b": pb, "phi_c": pc, "f_a": 1 / pa, "f_b": 1 / pb, "f_c": 1 / pc,
                    "d1": d1, "d2": length - d1, **{k: v for k, v in rays.items() if k != "ybar_b"}}
    raise ValueError(f"no thin triplet of f = {f:g} mm with its air spaces summing to {length:g} mm "
                     "and both positive, for these glasses")


def thin_petzval(f: float, n: float) -> float:
    """The Petzval radius of one thin lens in air, ρ = −n f (eq. 12.2)."""
    return -n * f
