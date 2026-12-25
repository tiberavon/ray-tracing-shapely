"""
Python-specific module: mirrors -- mirror systems to fourth order: single mirrors, two-mirror telescopes and their conics, concentric and flat-field solutions, afocal pairs, three-mirror systems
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
Mirror systems (Sasián, *Introduction to Lens Design*, ch. 16)
===============================================================================
A mirror is a surface from n to −n: the paraxial rays, the Seidel sums and the
structural coefficients of lenses hold for it once the index after it is
negative (and stays so until the next reflection). Its conic and its
fourth-order asphere add to the sums.

- **Surface by surface**: `trace` gives each surface's paraxial rays
  (`stress.ParaxialSurface`) for a coaxial system of mirrors and lenses;
  `aspheric_sums` the conic and A4 terms; `mirror_seidel_sums` the whole
  sums (with `pupils.seidel_sums`).
- **One mirror**: `mirror_power`, `sphere_spherical` (16.7), `paraboloid_coma`
  (16.1), `astigmatism_free_pupils` (16.4), `schmidt_a4` (16.8),
  `asphere_spherical`, `asphere_coma` (16.11). Table 16.1 is
  `structural.reflecting_surface` with its stop shift.
- **Two mirrors, the stop at the primary, the object at infinity**:
  `TwoMirror` (the layout from the primary's focal length f₁, the secondary's
  magnification m and L = separation/back focus), `two_mirror_structural`
  (Table 16.2), `two_mirror_conics` (Table 16.3: Cassegrain, Dall–Kirkham,
  Pressman–Carmichel, Ritchey–Chrétien), `concentric_two_mirror` (§16.3,
  m = (−1 ± √5)/2), `schwarzschild` (§16.4).
- **Afocal pairs**: `afocal_two_mirror_sums` (Table 16.4; Mersenne).
- **Three mirrors**: `paul` and `paul_baker` (§16.6), `offner` (§16.7), as
  surface lists for `trace`.

**Sign.** The book's: a concave mirror facing the light has a negative radius
and positive power, φ = −2n/r; the distance after a reflection is negative;
the Seidel sums as `structural.SeidelSums`.

**Three notes on Tables 16.2 and 16.3**, settled by the sums of the two
mirrors' own coefficients (`structural.combine`, Table A3.7) and by real rays:
- σ_III's first term is +m, the primary's share (the power ratio m times its
  σ_III = 1); the table prints −1.
- σ_V's factor is (1 + mL)², the inverse square of the secondary's ray height;
  the table prints 1/(1 + mL)². The secondary's distortion then matches a real
  chief ray's.
- The Ritchey–Chrétien secondary's second term is −2(1 + mL)/(L(m − 1)³); the
  table prints (1 − m)³, which leaves spherical aberration. The form here is
  what Table 16.2 gives with σ_I = σ_II = 0.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .pupils import seidel_sums
from .stress import ParaxialSurface
from .structural import SeidelSums, Structural


# --- surface by surface ---------------------------------------------------------------------------------------

def trace(curvatures: Sequence[float], thicknesses: Sequence[float], indices: Sequence[float], stop: int, *,
          field: float, epd: Optional[float] = None, object_distance: float = math.inf,
          object_slope: Optional[float] = None) -> List[ParaxialSurface]:
    """Each surface's paraxial marginal and chief rays, a coaxial system of mirrors and lenses.

    Args:
        curvatures: each surface's, 1/mm (0 for a plane).
        thicknesses: from each surface to the next, ``len(curvatures) - 1`` of them, negative after a reflection
            (the image distance is not needed).
        indices: ``len(curvatures) + 1``: the object space's, then the index after each surface, negative after an
            odd number of reflections (a mirror: the next index is minus the one before).
        stop: the stop surface, counted from 0.
        field: the chief ray's slope in object space (paraxially, the tangent of the angle) for an object at
            infinity; the object height for an object at a finite distance.
        epd: for an object at infinity, the entrance pupil's diameter: the marginal ray enters at epd/2.
        object_distance: from the object to the first surface; ``math.inf`` for an object at infinity.
        object_slope: for an object at a finite distance, the marginal ray's slope leaving the object's axis point.

    Raises:
        ValueError: lists of the wrong lengths, a stop outside them, the marginal ray's size missing, or a chief
            ray that cannot be made to cross the stop's centre.
    """
    k = len(curvatures)
    if len(thicknesses) != k - 1 or len(indices) != k + 1:
        raise ValueError(f"{k} surfaces need {k - 1} thicknesses and {k + 1} indices")
    if not 0 <= stop < k:
        raise ValueError(f"the stop is surface {stop}, outside 0..{k - 1}")

    def run(y: float, u: float) -> List[Tuple[float, float, float]]:
        out = []
        for i in range(k):
            n, n2 = indices[i], indices[i + 1]
            u2 = (n * u - y * curvatures[i] * (n2 - n)) / n2
            out.append((y, u, u2))
            if i < k - 1:
                y, u = y + thicknesses[i] * u2, u2
        return out

    if math.isinf(object_distance):
        if epd is None:
            raise ValueError("an object at infinity needs the entrance pupil's diameter (epd)")
        marginal = run(0.5 * float(epd), 0.0)
        axis, top = run(1.0, 0.0), run(0.0, float(field))           # a parallel ray, and the field's ray at 0
    else:
        if object_slope is None:
            raise ValueError("an object at a finite distance needs the marginal ray's slope (object_slope)")
        d = float(object_distance)
        axis, top = run(d, 1.0), run(float(field), 0.0)             # from the axis point, and from the object's top
        marginal = [(y * object_slope, u * object_slope, u2 * object_slope) for y, u, u2 in axis]
    if axis[stop][0] == 0.0:
        raise ValueError("the chief ray cannot be made to cross the stop's centre")
    t = top[stop][0] / axis[stop][0]
    chief = [(yb - t * ya, ub - t * ua) for (ya, ua, _), (yb, ub, _) in zip(axis, top)]
    return [ParaxialSurface(c=float(curvatures[i]), n=float(indices[i]), n_prime=float(indices[i + 1]),
                            y=marginal[i][0], u=marginal[i][1], u_prime=marginal[i][2], ybar=chief[i][0],
                            ubar=chief[i][1]) for i in range(k)]


def aspheric_sums(surfaces: Sequence[ParaxialSurface], conics: Optional[Sequence[float]] = None,
                  a4: Optional[Sequence[float]] = None) -> SeidelSums:
    """The Seidel sums a conic K and a fourth-order term A₄ (sag A₄h⁴) add at each surface: with
    q = Δn(Kc³ + 8A₄)y⁴ and e = ȳ/y, S_I += q, S_II += qe, S_III += qe², S_V += qe³ (Table A1.1's conic terms;
    eq. 16.11 for A₄).

    Raises:
        ValueError: lists not one per surface, or a term at a surface the marginal ray does not reach (y = 0).
    """
    k = len(surfaces)
    conics = [0.0] * k if conics is None else list(conics)
    a4 = [0.0] * k if a4 is None else list(a4)
    if len(conics) != k or len(a4) != k:
        raise ValueError(f"{k} surfaces need {k} conics and {k} fourth-order terms")
    s1 = s2 = s3 = s5 = 0.0
    for s, kk, a in zip(surfaces, conics, a4):
        if kk == 0.0 and a == 0.0:
            continue
        if s.y == 0.0:
            raise ValueError("an aspheric term where the marginal ray's height is 0 has no fourth-order sum here")
        q = (s.n_prime - s.n) * (kk * s.c ** 3 + 8.0 * a) * s.y ** 4
        e = s.ybar / s.y
        s1, s2, s3, s5 = s1 + q, s2 + q * e, s3 + q * e * e, s5 + q * e ** 3
    return SeidelSums(s1, s2, s3, 0.0, s5)


def mirror_seidel_sums(surfaces: Sequence[ParaxialSurface], conics: Optional[Sequence[float]] = None,
                       a4: Optional[Sequence[float]] = None) -> SeidelSums:
    """The Seidel sums of a system of mirrors and lenses: the spherical surfaces' (`pupils.seidel_sums`) and the
    aspheric terms' (`aspheric_sums`)."""
    a, b = seidel_sums(surfaces), aspheric_sums(surfaces, conics, a4)
    return SeidelSums(*(x + y for x, y in zip(a.as_tuple()[:5], b.as_tuple()[:5])), C_L=a.C_L, C_T=a.C_T)


# --- one mirror -----------------------------------------------------------------------------------------------

def mirror_power(r: float, n: float = 1.0) -> float:
    """A mirror's power in a medium of index n, φ = −2n/r: positive for a concave mirror facing the light (r < 0)."""
    return 0.0 if math.isinf(r) else -2.0 * float(n) / float(r)


def sphere_spherical(y: float, r: float) -> float:
    """A spherical mirror's W040 for an object at infinity, −y⁴/(4r³) (16.7), in the unit of y and r."""
    return -y ** 4 / (4.0 * r ** 3)


def paraboloid_coma(y: float, r: float, ubar: float) -> float:
    """A paraboloid's W131 with the stop at it, −y³ū/r² (16.1): the Newtonian telescope's field limit."""
    return -y ** 3 * ubar / r ** 2


def astigmatism_free_pupils(r: float, K: float) -> Tuple[float, float]:
    """The two entrance pupils, from the mirror, at which a conic mirror of vertex radius r has no astigmatism,
    the object at infinity: s̄ = r/(1 ± ε), ε = √(−K) (16.4). A sphere has one, its centre of curvature; a
    paraboloid's other is at infinity (returned as ``math.inf``).

    Raises:
        ValueError: K > 0 (an oblate ellipsoid: no real eccentricity, no such pupil).
    """
    if K > 0.0:
        raise ValueError("an oblate ellipsoid (K > 0) has no astigmatism-free pupil")
    e = math.sqrt(-K)
    return r / (1.0 + e), (math.inf if e == 1.0 else r / (1.0 - e))


def schmidt_a4(n: float, r: float) -> float:
    """The Schmidt plate's fourth-order coefficient for a spherical mirror of radius r, −1/(4(n − 1)r³) (16.8);
    its spherical aberration cancels the mirror's on the plate's glass-to-air face (Δn = 1 − n)."""
    return -1.0 / (4.0 * (n - 1.0) * r ** 3)


def asphere_spherical(a4: float, y: float, dn: float) -> float:
    """The W040 of a fourth-order term A₄ at a surface of index change Δn, Δn·A₄y⁴."""
    return dn * a4 * y ** 4


def asphere_coma(a4: float, y: float, ybar: float, dn: float) -> float:
    """The W131 of a fourth-order term A₄ away from the stop, 4(ȳ/y)A₄y⁴Δn (16.11)."""
    return 4.0 * (ybar / y) * a4 * y ** 4 * dn


# --- two mirrors, the stop at the primary, the object at infinity ----------------------------------------------

@dataclass(frozen=True)
class TwoMirror:
    """A two-mirror telescope from the primary's focal length ``f1``, the secondary's transverse magnification
    ``m`` (the system's focal length is m·f₁; m > 1 a Cassegrain, m < 0 a Gregorian) and ``L``, the mirrors'
    separation over the back focal distance (the secondary to the image).

    Radii and distances in the book's sign: the primary concave (r₁ = −2f₁), the distance after it negative.
    """

    f1: float
    m: float
    L: float

    def __post_init__(self) -> None:
        if self.m in (0.0, 1.0) or 1.0 + self.m * self.L == 0.0:
            raise ValueError("a two-mirror telescope needs m not 0 or 1 and 1 + mL not 0")

    @property
    def focal_length(self) -> float:
        return self.m * self.f1

    @property
    def back(self) -> float:
        """The secondary to the image."""
        return self.m * self.f1 / (1.0 + self.m * self.L)

    @property
    def separation(self) -> float:
        """The primary to the secondary (a length, positive)."""
        return self.L * self.back

    @property
    def secondary_height(self) -> float:
        """The marginal ray's height at the secondary over its height at the primary, 1/(1 + mL)."""
        return 1.0 / (1.0 + self.m * self.L)

    @property
    def powers(self) -> Tuple[float, float]:
        return 1.0 / self.f1, (1.0 + self.m * self.L) * (1.0 - self.m) / (self.m * self.f1)

    @property
    def radii(self) -> Tuple[float, float]:
        """r₁ = −2/φ₁; r₂ = 2/φ₂ (the light reaches the secondary in index −1)."""
        p1, p2 = self.powers
        return -2.0 / p1, 2.0 / p2

    def surfaces(self, epd: float, field: float) -> List[ParaxialSurface]:
        """The two mirrors' paraxial rays (`trace`), the stop at the primary; ``field`` the chief ray's slope."""
        r1, r2 = self.radii
        return trace([1.0 / r1, 1.0 / r2], [-self.separation], [1.0, -1.0, 1.0], 0, epd=epd, field=field)


def _two_mirror_terms(m: float, L: float) -> Tuple[float, float, float]:
    if m == 1.0 or 1.0 + m * L == 0.0:
        raise ValueError("Table 16.2 needs m not 1 and 1 + mL not 0")
    return (1.0 + m) / (1.0 - m), 0.5 * (1.0 - m) * L / (1.0 + m * L), 1.0 + m * L


def two_mirror_structural(m: float, L: float, K1: float, K2: float) -> Structural:
    """Table 16.2 (with the corrections in this module's notes): the structural coefficients of a two-mirror
    telescope, the stop at the primary, the object at infinity. With the system's power Φ = 1/(m f₁), the marginal
    ray's height y at the primary and 𝒦 = ū y, `Structural.seidel_sums` gives the Seidel sums."""
    a, g, h = _two_mirror_terms(m, L)
    return Structural(
        sigma_I=m ** 3 * (1.0 + K1) + (1.0 - m) ** 3 / h * (a * a + K2),
        sigma_II=-m * m + (1.0 - m) ** 2 * (-a * (1.0 - g * a) + g * K2),
        sigma_III=m + (1.0 - m) * h * ((1.0 - g * a) ** 2 + g * g * K2),
        sigma_IV=-m - (1.0 - m) * h,
        sigma_V=h * h * (g * (1.0 - g * a) * (2.0 - g * a) + g ** 3 * K2))


TWO_MIRROR_KINDS = ("cassegrain", "dall_kirkham", "pressman_carmichel", "ritchey_chretien")


def two_mirror_conics(kind: str, m: float, L: float) -> Tuple[float, float]:
    """Table 16.3: the conic constants (K₁, K₂) of a two-mirror telescope free of spherical aberration;
    the Ritchey–Chrétien free of coma too (its K₂ as corrected in this module's notes).

    Raises:
        ValueError: an unknown kind, or m and L outside Table 16.2's reach.
    """
    a, g, h = _two_mirror_terms(m, L)
    if kind == "cassegrain":
        return -1.0, -a * a
    if kind == "dall_kirkham":
        return -1.0 - (1.0 - m) * (1.0 + m) ** 2 / (m ** 3 * h), 0.0
    if kind == "pressman_carmichel":
        return 0.0, -a * a - m ** 3 * h / (1.0 - m) ** 3
    if kind == "ritchey_chretien":
        if L == 0.0:
            raise ValueError("a Ritchey-Chretien needs a separation (L not 0)")
        return -1.0 - 2.0 / (L * m ** 3), -a * a - 2.0 * h / (L * (m - 1.0) ** 3)
    raise ValueError(f"unknown two-mirror kind {kind!r}: one of {TWO_MIRROR_KINDS}")


def concentric_two_mirror(sign: int = 1) -> Tuple[float, float]:
    """§16.3: two spherical mirrors free of spherical aberration, coma and astigmatism, (m, L):
    m = (−1 + √5)/2 (``sign`` +1: concave primary, a virtual image) or (−1 − √5)/2 (−1: convex primary, a real
    image), L from σ_I = 0."""
    if sign not in (1, -1):
        raise ValueError("sign is +1 or -1")
    m = (-1.0 + sign * math.sqrt(5.0)) / 2.0
    h = -(1.0 - m) * (1.0 + m) ** 2 / m ** 3                        # 1 + mL from σ_I = 0 with K₁ = K₂ = 0
    return m, (h - 1.0) / m


def _bisect(f, lo: float, hi: float, tol: float = 1e-14) -> float:
    flo = f(lo)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if (fm < 0.0) == (flo < 0.0):
            lo, flo = mid, fm
        else:
            hi = mid
        if hi - lo < tol * max(1.0, abs(mid)):
            break
    return 0.5 * (lo + hi)


def schwarzschild(m_range: Tuple[float, float] = (-20.0, 20.0), steps: int = 4000) -> List[Dict[str, float]]:
    """§16.4: two-mirror solutions free of spherical aberration, coma, astigmatism and field curvature
    (σ_I = σ_II = σ_III = σ_IV = 0 in Table 16.2): each as m, L, K₁, K₂. σ_IV = 0 fixes L from m (the radii equal
    and opposite), σ_II = 0 gives K₂, σ_III = 0 is solved for m over ``m_range``, σ_I = 0 gives K₁."""
    def layout(m: float) -> Tuple[float, float]:
        L = (-m / (1.0 - m) - 1.0) / m                              # (1 − m)(1 + mL) = −m
        a, g, h = _two_mirror_terms(m, L)
        K2 = (m * m / (1.0 - m) ** 2 + a * (1.0 - g * a)) / g
        return L, K2

    def astig(m: float) -> float:
        L, K2 = layout(m)
        return two_mirror_structural(m, L, 0.0, K2).sigma_III

    out = []
    grid = [m_range[0] + (m_range[1] - m_range[0]) * k / steps for k in range(steps + 1)]
    prev = None
    for x in grid:
        try:
            v = astig(x) if x not in (0.0, 1.0) else None
        except (ValueError, ZeroDivisionError):
            v = None
        if v is not None and prev is not None and (v < 0.0) != (prev[1] < 0.0) and abs(v - prev[1]) < 1e3:
            m = _bisect(astig, prev[0], x)
            L, K2 = layout(m)
            a, g, h = _two_mirror_terms(m, L)
            K1 = -1.0 - (1.0 - m) ** 3 / h * (a * a + K2) / m ** 3
            out.append({"m": m, "L": L, "K1": K1, "K2": K2})
        prev = (x, v) if v is not None else None
    return out


# --- afocal pairs ----------------------------------------------------------------------------------------------

def afocal_two_mirror_sums(m: float, K1: float, K2: float) -> SeidelSums:
    """Table 16.4: the Seidel sums of two confocal mirrors (afocal), the stop at the primary, with 𝒦 = 1,
    φ₁ = 1, y₁ = 1, ȳ₁ = 0 and y₂ = m (the beam's width shrinks by m). Two paraboloids (Mersenne) are free of
    spherical aberration, coma and astigmatism."""
    if m == 0.0:
        raise ValueError("an afocal pair needs m not 0")
    return SeidelSums(S_I=0.25 * ((1.0 + K1) - m * (1.0 + K2)),
                      S_II=0.25 * (m - 1.0) * (1.0 + K2),
                      S_III=-0.25 * (m - 1.0) ** 2 / m * (1.0 + K2),
                      S_IV=-(m - 1.0) / m,
                      S_V=0.25 * (m - 1.0) / m ** 2 * (8.0 + 6.0 * (m - 1.0) + (m - 1.0) ** 2 * (1.0 + K2)))


# --- three mirrors ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class MirrorSystem:
    """A coaxial mirror system as `trace` takes it, with each surface's conic and A₄, the stop, and the image
    distance; radii and distances in the book's sign (``math.inf`` a plane)."""

    radii: Tuple[float, ...]
    thicknesses: Tuple[float, ...]
    conics: Tuple[float, ...]
    stop: int
    image_distance: float
    object_distance: float = math.inf
    a4: Tuple[float, ...] = ()

    @property
    def indices(self) -> List[float]:
        n = [1.0]
        for _ in self.radii:
            n.append(-n[-1])
        return n

    @property
    def curvatures(self) -> List[float]:
        return [0.0 if math.isinf(r) else 1.0 / r for r in self.radii]

    def surfaces(self, *, field: float, epd: Optional[float] = None,
                 object_slope: Optional[float] = None) -> List[ParaxialSurface]:
        return trace(self.curvatures, list(self.thicknesses), self.indices, self.stop, field=field, epd=epd,
                     object_distance=self.object_distance, object_slope=object_slope)

    def seidel_sums(self, **kwargs: float) -> SeidelSums:
        return mirror_seidel_sums(self.surfaces(**kwargs), self.conics, self.a4 or None)


def _mersenne(r1: float, m: float) -> Tuple[float, float]:
    """A confocal pair's secondary radius and separation (negative, after the primary)."""
    return m * r1, (1.0 - m) * r1 / 2.0


def paul(r1: float, m: float) -> MirrorSystem:
    """§16.6, Fig. 16.8 left: a Mersenne pair (primary radius r₁, the beam narrowed by m) made focal by a spherical
    tertiary of the secondary's radius, centred on the secondary, which is the stop; the primary a paraboloid and
    the secondary a sphere (the paraboloid's asphericity cancelled by the tertiary's correcting plate)."""
    r2, t1 = _mersenne(r1, m)
    r3 = r2
    return MirrorSystem(radii=(r1, r2, r3), thicknesses=(t1, -r3), conics=(-1.0, 0.0, 0.0), stop=1,
                        image_distance=r3 / 2.0)


def paul_baker(r1: float, m: float) -> MirrorSystem:
    """§16.6, Fig. 16.8 right: the Paul system with the tertiary's radius for a flat field (Petzval sum zero) and
    the secondary an ellipsoid for no spherical aberration; the tertiary still centred on the secondary (the stop),
    so it adds no coma or astigmatism."""
    r2, t1 = _mersenne(r1, m)
    c3 = 1.0 / r2 - 1.0 / r1                                        # −c₁ + c₂ − c₃ = 0
    r3 = 1.0 / c3
    base = MirrorSystem(radii=(r1, r2, r3), thicknesses=(t1, -r3), conics=(-1.0, 0.0, 0.0), stop=1,
                        image_distance=r3 / 2.0)
    s = base.surfaces(field=0.01, epd=1.0)
    S_I = mirror_seidel_sums(s, base.conics).S_I
    sec = s[1]
    K2 = -S_I / ((sec.n_prime - sec.n) * sec.c ** 3 * sec.y ** 4)
    return MirrorSystem(radii=base.radii, thicknesses=base.thicknesses, conics=(-1.0, K2, 0.0), stop=1,
                        image_distance=base.image_distance)


def offner(R: float) -> MirrorSystem:
    """§16.7, Fig. 16.9: the Offner relay, unit magnification: a concave mirror of radius R (used twice, primary
    and tertiary) and a convex secondary of R/2 (the stop), all concentric; the object and the image at the common
    centre of curvature. ``R`` > 0 is the concave mirror's radius as a length."""
    R = abs(float(R))
    return MirrorSystem(radii=(-R, -R / 2.0, -R), thicknesses=(-R / 2.0, R / 2.0), conics=(0.0, 0.0, 0.0), stop=1,
                        image_distance=-R, object_distance=R)


__all__ = ["MirrorSystem", "TWO_MIRROR_KINDS", "TwoMirror", "afocal_two_mirror_sums", "asphere_coma",
           "asphere_spherical", "aspheric_sums", "astigmatism_free_pupils", "concentric_two_mirror",
           "mirror_power", "mirror_seidel_sums", "offner", "paraboloid_coma", "paul", "paul_baker", "schmidt_a4",
           "schwarzschild", "sphere_spherical", "trace", "two_mirror_conics", "two_mirror_structural"]
