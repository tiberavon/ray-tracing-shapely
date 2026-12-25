"""
Python-specific module: two_group -- the first order of a lens of two thin groups: telephoto, reverse telephoto, two positive groups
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
Two thin groups (Sasián, *Introduction to Lens Design*, §8.3–8.5, §8.8, §8.9)
===============================================================================
Chapter 8's lenses are two achromatic doublets. Before their shapes, their
powers and separation are set by first-order optics:

Each returns (f_A, f_B, d), in `TwoGroup`'s order.

- `telephoto(f, ttl)`: a positive group then a negative one of opposite
  power (σ_IV cancels), so short that the total track is ``ttl``;
- `reverse_telephoto(f, bfl)`: a negative group then a positive one of
  opposite power, the back focal length ``bfl``;
- `separation_for_focal_length(fA, fB, f)`: the separation that gives two
  groups the focal length f (the Petzval portrait lens);
- `equal_groups(f, d)`: the focal length of two equal groups d apart that
  give f (a symmetric lens; two identical doublets);
- `petzval_rule_of_thumb(f)`: Kidger's Petzval layout (§9.1): groups of
  power K/2 and K, 1/K apart, which share the marginal ray's deviation
  equally;
- `astigmatism_free_coma(invariant, powers, ybar_over_y)`: the coma S_II the
  second group must carry, both groups free of spherical aberration, so
  that the stop shift cancels the astigmatism 𝒦²ΣK of thin groups (Kidger
  eq. 9.3);
- `TwoGroup`: the paraxial rays through the two groups, the stop at either
  group, in front of the first or between them: the marginal and chief ray
  heights, each group's conjugate factor, and the Lagrange invariant, as
  `structural.combine` takes them; `telecentric_stop` puts the stop where
  the chief ray leaves parallel to the axis.

The object is at infinity. Lengths are in any one unit.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .structural import Component, Structural, combine, conjugate_factor_from_slopes


def telephoto(f: float, ttl: float, *, long_front: bool = True) -> Tuple[float, float, float]:
    """(f_A, f_B, d) of a telephoto with f_B = −f_A and a total track ``ttl`` (thin lenses, image at focus).

    With φ_B = −φ_A the power is d φ_A², and the track d + (1 − dφ_A)/φ is ``ttl``: f_A² − f f_A + f(f − ttl) = 0.
    The longer root (``long_front``) gives weaker groups, farther apart.

    Raises:
        ValueError: ``ttl`` below 3f/4, where no such pair exists, or not below f.
    """
    if not ttl < f:
        raise ValueError(f"a telephoto is shorter than its focal length: ttl {ttl} >= f {f}")
    disc = 1.0 - 4.0 * (f - ttl) / f
    if disc < 0:
        raise ValueError(f"two groups of opposite power cannot reach ttl {ttl} < 3f/4 = {0.75 * f}")
    fA = f * (1.0 + (1 if long_front else -1) * math.sqrt(disc)) / 2.0
    return fA, -fA, fA * fA / f


def reverse_telephoto(f: float, bfl: float) -> Tuple[float, float, float]:
    """(f_A, f_B, d) of a reverse telephoto with f_A = −f_B, a back focal length ``bfl`` (thin lenses).

    f_B = bfl − f and d = (bfl − f)²/f: for f = 100 and bfl = 200, groups of ∓100 mm, 100 mm apart.

    Raises:
        ValueError: ``bfl`` not above f.
    """
    if not bfl > f:
        raise ValueError(f"a reverse telephoto's back focal length exceeds its focal length: {bfl} <= {f}")
    fB = bfl - f
    return -fB, fB, fB * fB / f


def separation_for_focal_length(fA: float, fB: float, f: float) -> float:
    """The separation of two thin groups that gives the focal length f: d = f_A + f_B − f_A f_B / f."""
    return fA + fB - fA * fB / f


def equal_groups(f: float, d: float) -> float:
    """The focal length of each of two equal thin groups, d apart, that together give f.

    1/f = 2/f_g − d/f_g²: f_g = f + √(f² − f d), the weaker of the two roots (for d → 0, f_g → 2f).

    Raises:
        ValueError: d ≥ f, where no positive pair gives f.
    """
    if not d < f:
        raise ValueError(f"two equal groups give f = {f} only when d < f; d = {d}")
    return f + math.sqrt(f * f - f * d)


@dataclass(frozen=True)
class TwoGroup:
    """Two thin groups, object at infinity, entrance pupil ``epd``, the stop at group ``stop`` (0 or 1), or at
    ``stop_at``: its distance from group A, negative in front of it, between 0 and ``d`` between the groups.

    The heights are the system's rays at each group: the marginal ray from the pupil's edge, the chief ray at
    ``half_field`` degrees through the stop's centre.
    """

    fA: float
    fB: float
    d: float
    epd: float
    half_field: float
    stop: int = 0
    stop_at: Optional[float] = None

    def __post_init__(self) -> None:
        if self.stop not in (0, 1):
            raise ValueError(f"the stop is at group 0 or 1, or at stop_at; got stop={self.stop}")
        if self.stop_at is not None and self.stop_at > self.d:
            raise ValueError(f"a stop behind group B is not supported: stop_at {self.stop_at} > d {self.d}")

    @property
    def stop_position(self) -> float:
        """The stop's distance from group A: ``stop_at``, or 0 or d for a stop at a group."""
        if self.stop_at is not None:
            return float(self.stop_at)
        return 0.0 if self.stop == 0 else self.d

    @property
    def f(self) -> float:
        return 1.0 / (1.0 / self.fA + 1.0 / self.fB - self.d / (self.fA * self.fB))

    @property
    def bfl(self) -> float:
        """From the second group to the focus."""
        return self.f * (1.0 - self.d / self.fA)

    def marginal(self) -> List[Tuple[float, float]]:
        """(y, u after the group) at each group: the marginal ray, in from infinity at the pupil's edge."""
        y1 = self.epd / 2.0
        u1 = -y1 / self.fA
        y2 = y1 + self.d * u1
        return [(y1, u1), (y2, u1 - y2 / self.fB)]

    def chief(self) -> List[Tuple[float, float]]:
        """(ȳ, ū before the group) at each group: the chief ray through the stop's centre."""
        ub0 = math.tan(math.radians(self.half_field))
        s = self.stop_position
        if s <= 0.0:
            yb1 = -s * ub0                       # the stop in object space: no refraction before it
        else:
            # Through the stop s behind group A: ȳ₁ + s(ū₀ − ȳ₁/f_A) = 0.
            yb1 = -s * ub0 / (1.0 - s / self.fA)
        ub1 = ub0 - yb1 / self.fA
        return [(yb1, ub0), (yb1 + self.d * ub1, ub1)]

    def exit_chief_slope(self) -> float:
        """The chief ray's slope after group B: 0 when the lens is telecentric in image space."""
        (_, _), (yb2, ub2) = self.chief()
        return ub2 - yb2 / self.fB

    def telecentric_stop(self) -> "TwoGroup":
        """The same groups with the stop at the front focal point, so that the chief ray leaves parallel to the
        axis: −f(1 − d/f_B) from group A.

        Raises:
            ValueError: the front focal point is behind group B.
        """
        from dataclasses import replace  # noqa: PLC0415
        return replace(self, stop_at=-self.f * (1.0 - self.d / self.fB))

    @property
    def K(self) -> float:
        """The Lagrange invariant, in object space: ū y − u ȳ with u = 0."""
        return self.chief()[0][1] * self.marginal()[0][0]

    def conjugate_factors(self) -> Tuple[float, float]:
        """Each group's conjugate factor Y, from the marginal ray's slopes around it."""
        (_, u1), (_, u2) = self.marginal()
        return conjugate_factor_from_slopes(0.0, u1), conjugate_factor_from_slopes(u1, u2)

    def combine(self, sA: Structural, sB: Structural) -> Structural:
        """The system's structural coefficients from each group's, its stop at the group (Table A3.7)."""
        (y1, _), (y2, _) = self.marginal()
        (yb1, _), (yb2, _) = self.chief()
        return combine([Component(sA, 1.0 / self.fA, y1, yb1), Component(sB, 1.0 / self.fB, y2, yb2)],
                       phi=1.0 / self.f, y_p=self.epd / 2.0, K=self.K)


def petzval_rule_of_thumb(f: float) -> Tuple[float, float, float]:
    """(f_A, f_B, d) = (2f, f, f): powers K/2 and K, separated by 1/K, focal length f (Kidger §9.1). The marginal
    ray is deviated by y₁K/2 at each group.

    Raises:
        ValueError: f not positive.
    """
    if not f > 0.0:
        raise ValueError(f"a Petzval lens has a positive focal length, got {f}")
    return 2.0 * f, f, f


def astigmatism_free_coma(invariant: float, powers: Tuple[float, float], ybar_over_y: float) -> float:
    """S_II of the second of two thin groups, each free of spherical aberration, the stop at the first, that makes
    the total astigmatism zero: 𝒦²(K_A + K_B) + 2(ȳ_B/y_B)S_II,B = 0, so
    S_II,B = −𝒦²(K_A + K_B)/(2ȳ_B/y_B) (Kidger eq. 9.3, −0.75HK/E_B for the rule-of-thumb powers; his HE is the
    core's ȳ/y and his H² is 𝒦²). The first group then needs −S_II,B to leave no coma.

    Args:
        invariant: the Lagrange invariant 𝒦.
        powers: (K_A, K_B).
        ybar_over_y: the chief ray's height over the marginal ray's at the second group, the stop at the first.

    Raises:
        ValueError: the second group at the stop (ȳ = 0): moving it cannot change the astigmatism.
    """
    if ybar_over_y == 0.0:
        raise ValueError("the second group is at the stop: its coma cannot cancel the astigmatism")
    return -invariant ** 2 * (powers[0] + powers[1]) / (2.0 * ybar_over_y)


__all__ = ["TwoGroup", "astigmatism_free_coma", "equal_groups", "petzval_rule_of_thumb", "reverse_telephoto",
           "separation_for_focal_length", "telephoto"]
