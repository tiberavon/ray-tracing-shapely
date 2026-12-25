"""
Python-specific module: tolerancing -- the statistics of an as-built lens: the RSS rule, error budgets, rings and radius, index and focal length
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
Lens tolerancing arithmetic (Sasián, *Introduction to Lens Design*, chapter 10)
===============================================================================
What a tolerance analysis computes once each parameter's effect is known; the
Monte Carlo trials themselves run in Optiland, through the bridge's
`lens_tolerance`. The grades of Table 10.1 are tolerance sets in
`optical_elements.manufacturing` (``glass_lens_<grade>``).

- `rss(changes)`: the root-sum-square of the criterion's changes (eq. 10.4),
  the statistical estimate of their spread.
- `criterion_statistics(nominal, mean_changes, sigmas)`: the criterion's mean
  and standard deviation from each parameter's (eqs. 10.2, 10.3).
- `budget_total(*shares)` and `budget_remainder(total, *shares)`: an error
  budget allocated by RSS (§10.7: 0.03, 0.04, 0.05 → 0.0707 λ RMS).
- `rings_to_radius(radius, semi_diameter, rings)` and `radius_to_rings`: a
  radius tolerance in Newton rings (one ring, half a test wavelength of sag
  at the edge) and in millimetres.
- `focal_shift_from_index(f, n, dn)`: a thin lens's focal shift from an index
  error.
- `trials_for(parameters)`: the rule of thumb for a Monte Carlo's trials (the
  square of the parameters in error, §10.8).
- `share_within(values, nominal, fraction)`: the share of as-built lenses
  within a fraction of the nominal criterion (a yield).

Shannon (*The Art and Science of Optical Design*, chapter 6) adds:

- `sag_error(diameter, radius, delta_radius)`: the sag error a radius error
  makes at the edge, δz ≈ (D/r)²·δr/8 (eq. 6.1): a flat surface's radius
  tolerance is better stated as a share of the radius.
- `per_item(total, n)` and `combined(item, n)`: the √N rule of §6.2.3, n
  equal independent errors each total/√n (twenty errors of 0.02 mm allowed one
  at a time leave 0.0045 mm each).
- `error_budget(total, relative)`: the RSS shares of a total in given
  proportions (Tables 6.4 and 6.5), and `rescale_tolerance(value, share_from,
  share_to)`: a tolerance whose effect is linear in its size, moved from one
  share to another.
- `neutral_point(coma_per_decenter, coma_per_tilt)`: where a component may
  turn about without coma, its tilt's coma cancelled by the decenter the turn
  brings (§6.2.4.3).

Kidger (*Intermediate Optical Design*, chapter 11, design for manufacture)
adds:

- `centring_axis(r1, r2, thickness, decentre)`: a glass is edged about the
  line through its two centres of curvature. One face decentred across the
  other turns that line by decentre / (distance between the centres), and moves
  it at the first vertex by decentre · r1 / that distance. A nearly monocentric
  meniscus has its centres close together, so its axis is ill defined and
  centring it takes glass off the edge.
- `wavefront_per_sag(n_before, n_after, mirror)`: the wavefront error a
  figure error of unit sag makes. At a refracting surface it is the index
  difference |n′ − n|, about 0.5-0.6 from air to glass. At a mirror in a medium
  of index n it is 2n: 2 in air, about 3 behind glass.
- `nearest_test_plate(radius, plates, semi_diameter)`: the test plate of
  nearest radius to a surface (a plate serves a convex and a concave surface),
  its relative change and, given the semi-diameter, the Newton rings between
  them. Test-plate fitting itself, one surface fixed at a time with the rest
  reoptimised, is the bridge's `lens_staged.fit_test_plates`.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Dict, NamedTuple, Optional, Sequence

#: The test wavelength of a ring count, µm (He-Ne), unless a shop states another.
TEST_WAVELENGTH_UM = 0.6328


def rss(changes: Sequence[float]) -> float:
    """√(Σ ΔS_i²) (eq. 10.4): the spread of a criterion whose changes add at random. The large changes count most,
    entering as their squares."""
    return math.sqrt(sum(c * c for c in changes))


def criterion_statistics(nominal: float, mean_changes: Sequence[float], sigmas: Sequence[float]) -> Dict[str, float]:
    """The criterion's mean ⟨S⟩ = S₀ + Σ⟨ΔS_i⟩ (eq. 10.2) and standard deviation σ_S = √(Σσ_i²) (eq. 10.3).

    Raises:
        ValueError: lists of different lengths.
    """
    if len(mean_changes) != len(sigmas):
        raise ValueError("one mean change per standard deviation")
    return {"mean": nominal + sum(mean_changes), "sigma": rss(sigmas)}


def budget_total(*shares: float) -> float:
    """The total of an error budget whose shares add by RSS (§10.7)."""
    return rss(shares)


def budget_remainder(total: float, *shares: float) -> float:
    """What is left of an RSS budget ``total`` once ``shares`` are allocated.

    Raises:
        ValueError: shares that already exceed the total.
    """
    left = total * total - sum(s * s for s in shares)
    if left < -1e-12 * total * total:
        raise ValueError(f"the shares ({budget_total(*shares):g}) exceed the budget ({total:g})")
    return math.sqrt(max(left, 0.0))


def _sag(radius: float, h: float) -> float:
    root = radius * radius - h * h
    if root < 0.0:
        raise ValueError(f"a sphere of radius {radius:g} does not reach the height {h:g}")
    return radius - math.copysign(math.sqrt(root), radius)


def radius_to_rings(radius: float, semi_diameter: float, delta_radius: float, *,
                    wavelength_um: float = TEST_WAVELENGTH_UM) -> float:
    """The Newton rings a radius error shows against a test plate of the nominal radius: the sag difference at the
    edge over half the test wavelength (§10.1). Positive when the surface is deeper than nominal.

    Raises:
        ValueError: a plane (an infinite radius: give its rings directly), or a sphere that does not reach the
            semi-diameter.
    """
    if not math.isfinite(radius):
        raise ValueError("a plane has no radius to change: a ring count on a plane is a power error")
    ds = abs(_sag(radius + delta_radius, semi_diameter)) - abs(_sag(radius, semi_diameter))
    return ds / (wavelength_um * 1e-3 / 2.0)


def rings_to_radius(radius: float, semi_diameter: float, rings: float, *,
                    wavelength_um: float = TEST_WAVELENGTH_UM, tol: float = 1e-14) -> float:
    """The radius change ΔR that shows ``rings`` Newton rings (the inverse of `radius_to_rings`, by Newton's method
    from the small-sag estimate ΔR ≈ −2R²·Δs/h²).

    Raises:
        ValueError: as `radius_to_rings`.
    """
    if not math.isfinite(radius):
        raise ValueError("a plane has no radius to change: a ring count on a plane is a power error")
    target = rings
    dr = -math.copysign(1.0, radius) * 2.0 * radius * radius * rings * wavelength_um * 1e-3 / 2.0 / semi_diameter ** 2
    for _ in range(60):
        f = radius_to_rings(radius, semi_diameter, dr, wavelength_um=wavelength_um) - target
        if abs(f) < tol * max(1.0, abs(target)):
            break
        h = 1e-9 * max(abs(radius), 1.0)
        slope = (radius_to_rings(radius, semi_diameter, dr + h, wavelength_um=wavelength_um) - f - target) / h
        dr -= f / slope
    return dr


def focal_shift_from_index(f: float, n: float, dn: float) -> float:
    """A thin lens's focal shift Δf = −f·Δn/(n − 1) from an index error Δn (power ∝ n − 1)."""
    if n == 1.0:
        raise ValueError("n = 1: a lens of no power")
    return -f * dn / (n - 1.0)


def trials_for(parameters: int) -> int:
    """The rule of thumb for a Monte Carlo: about the square of the parameters in error (§10.8); 100 at least."""
    if parameters < 1:
        raise ValueError("at least one parameter")
    return max(100, parameters * parameters)


def share_within(values: Sequence[float], nominal: float, fraction: float) -> float:
    """The share of ``values`` (an as-built criterion, smaller better) within ``fraction`` of ``nominal``:
    value ≤ nominal·(1 + fraction).

    Raises:
        ValueError: no values.
    """
    if not values:
        raise ValueError("no values")
    limit = nominal * (1.0 + fraction)
    return sum(1 for v in values if v <= limit) / len(values)


def sag_error(diameter: float, radius: float, delta_radius: float) -> float:
    """δz ≈ (1/8)(D/r)²·δr (Shannon's eq. 6.1): the sag error at the edge of a surface of diameter D from a radius
    error δr, to first order: its size, a longer radius making a shallower sag (`radius_to_rings` is the exact
    form, in rings).

    Raises:
        ValueError: a zero radius.
    """
    if radius == 0.0:
        raise ValueError("a zero radius")
    return (diameter / radius) ** 2 * delta_radius / 8.0


def per_item(total: float, n: int) -> float:
    """Each of ``n`` equal independent errors whose RSS is ``total``: total/√n (Shannon §6.2.3).

    Raises:
        ValueError: n below 1.
    """
    if n < 1:
        raise ValueError("at least one error")
    return total / math.sqrt(n)


def combined(item: float, n: int) -> float:
    """The RSS of ``n`` equal independent errors of ``item`` each: item·√n (four give twice one; twenty 4.5 times).

    Raises:
        ValueError: n below 1.
    """
    if n < 1:
        raise ValueError("at least one error")
    return item * math.sqrt(n)


def error_budget(total: float, relative: Sequence[float]) -> list:
    """The shares of an RSS budget ``total`` in the proportions ``relative``: total·r_i/√(Σr²) (Shannon's Tables
    6.4 and 6.5; equal proportions give total/√n each).

    Raises:
        ValueError: no proportions, a negative one, or all zero.
    """
    if not relative or any(r < 0 for r in relative):
        raise ValueError("proportions are zero or more, at least one")
    norm = rss(relative)
    if norm == 0.0:
        raise ValueError("all proportions are zero")
    return [total * r / norm for r in relative]


def rescale_tolerance(value: float, share_from: float, share_to: float) -> float:
    """A tolerance whose effect on the criterion is linear in its size, moved from the share ``share_from`` of the
    budget to ``share_to``: value·share_to/share_from (how Table 6.5's values follow from Table 6.4's).

    Raises:
        ValueError: a zero ``share_from``.
    """
    if share_from == 0.0:
        raise ValueError("share_from is zero")
    return value * share_to / share_from


def neutral_point(coma_per_decenter: float, coma_per_tilt: float) -> float:
    """−b/a for coma a·d + b·θ from a decenter d and a tilt θ (radians) about the vertex: the decenter per radian
    of tilt that leaves no coma. A turn by θ about a point on the axis at distance L from the vertex moves the
    vertex across by L·θ (in the sense of the tilt); turning about the point at L = −b/a, a component brings no
    coma to first order (Shannon's neutral point, §6.2.4.3).

    Raises:
        ValueError: no coma per decenter.
    """
    if coma_per_decenter == 0.0:
        raise ValueError("a decenter brings no coma: no neutral point")
    return -coma_per_tilt / coma_per_decenter


class CentringAxis(NamedTuple):
    """The axis a glass is edged about, when one face is decentred across the other.

    Attributes:
        tilt: the axis's angle to the mechanical axis, radians (its slope dx/dz, as an angle).
        offset: where the axis crosses the plane of the first vertex, across the mechanical axis, mm.
        centre_distance: from the first face's centre of curvature to the second's, along the axis, mm (0 for a
            monocentric glass).
    """

    tilt: float
    offset: float
    centre_distance: float


def centring_axis(r1: float, r2: float, thickness: float, decentre: float) -> CentringAxis:
    """The line through the two centres of curvature of a glass whose second face is decentred by ``decentre``
    across the first: the axis about which the glass is edged (Kidger, Intermediate, §11.4 and Fig. 11.2).

    The first face's centre is on the mechanical axis at z = r1, and the second face's centre is at z = thickness
    + r2, ``decentre`` across. The line through them has tilt decentre / (thickness + r2 − r1) and crosses the
    first vertex's plane at −decentre · r1 / (thickness + r2 − r1). A plane face has its centre at infinity, so the
    axis is the normal to the plane through the other centre.

    Raises:
        ValueError: both faces plane, or the two centres coinciding (a monocentric glass: no axis).
    """
    f1, f2 = math.isfinite(r1), math.isfinite(r2)
    if not f1 and not f2:
        raise ValueError("a glass with two plane faces has no centres of curvature to define an axis")
    if not f1:
        return CentringAxis(0.0, float(decentre), math.inf)
    if not f2:
        return CentringAxis(0.0, 0.0, math.inf)
    d = thickness + r2 - r1
    if d == 0.0:
        raise ValueError("the two centres of curvature coincide (a monocentric glass): no axis to edge about")
    return CentringAxis(math.atan(decentre / d), -decentre * r1 / d, d)


def wavefront_per_sag(n_before: float, n_after: float = 1.0, *, mirror: bool = False) -> float:
    """The wavefront error, in the units of the sag, that a figure error of unit sag makes at a surface: |n′ − n|
    at a refracting surface, 2n at a mirror in a medium of index ``n_before`` (2 in air, about 3 for a
    rear-silvered mirror). The same wavefront tolerance therefore asks a front mirror for a figure about four
    times better than a glass surface (Kidger, Intermediate, §11.6)."""
    if mirror:
        return 2.0 * abs(n_before)
    return abs(n_after - n_before)


class TestPlate(NamedTuple):
    """The nearest test plate to a surface.

    Attributes:
        radius: the plate's radius, signed as the surface's (``math.inf`` for a flat).
        change: (plate − surface) / surface (``math.inf`` for a flat).
        rings: the Newton rings between the surface and the plate over the semi-diameter, or None when no
            semi-diameter is given.
    """

    radius: float
    change: float
    rings: Optional[float]


def nearest_test_plate(radius: float, plates: Sequence[float], semi_diameter: Optional[float] = None, *,
                       wavelength_um: float = TEST_WAVELENGTH_UM) -> TestPlate:
    """The plate of nearest radius to a surface. A plate pair serves a convex and a concave surface, so the
    plates are radii without sign, and the one chosen takes the surface's sign. ``math.inf`` in the list is a flat:
    a nearly plane surface is better made plane (Kidger, Intermediate, §11.4). With ``semi_diameter`` the plates
    are ranked by the Newton rings between surface and plate (the shop's measure), otherwise by the relative change
    of curvature (of radius, for a curved plate near the surface).

    Raises:
        ValueError: a plane surface (no plate is needed), no plates, or a plate radius that is not positive.
    """
    if not math.isfinite(radius) or radius == 0.0:
        raise ValueError("a plane surface needs no test plate")
    if not plates:
        raise ValueError("no test plates")
    if any(not (p > 0.0) for p in plates):
        raise ValueError("test plates are radii without sign, each positive")
    sign = math.copysign(1.0, radius)

    def rings(p: float) -> float:
        if math.isinf(p):
            return -abs(_sag(radius, float(semi_diameter))) / (wavelength_um * 1e-3 / 2.0)
        return radius_to_rings(radius, float(semi_diameter), sign * p - radius, wavelength_um=wavelength_um)

    def signed(p: float) -> float:
        return math.inf if math.isinf(p) else sign * p

    def change(p: float) -> float:
        return math.inf if math.isinf(p) else (sign * p - radius) / radius

    if semi_diameter is None:
        best = min(plates, key=lambda p: abs(abs(radius) / p - 1.0))     # the curvature's relative change
        return TestPlate(signed(best), change(best), None)
    reach = [p for p in plates if p > semi_diameter]
    if not reach:
        raise ValueError(f"no plate reaches the semi-diameter {semi_diameter:g}")
    best = min(reach, key=lambda p: abs(rings(p)))
    return TestPlate(signed(best), change(best), rings(best))
