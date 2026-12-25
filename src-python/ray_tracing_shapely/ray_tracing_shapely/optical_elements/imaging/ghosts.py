"""
Python-specific module: ghosts -- two-bounce ghost images to first order (Sasián, chapter 14)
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
Two-bounce ghosts, first order (Sasián, *Introduction to Lens Design*, chapter 14)
===============================================================================
Light reflected by a surface ``j``, then by an earlier surface ``i``, goes on
to the image plane as a ghost. To first order each ghost is found by tracing
the paraxial marginal and chief rays forward to ``j``, back to ``i`` and
forward again: where the marginal ray crosses the axis is the ghost image,
where the chief ray does the ghost pupil (the stop's image along that path),
and the marginal ray's slope gives the ghost's F-number (Table 14.1).

- `GhostLens`: a lens in air or not, surface by surface: curvatures, the
  thicknesses after each surface (the last to the image plane), the indices
  between them (object space first), the stop's surface.
- `ghost_ray(lens, first, second, y, u)`: one paraxial ray along a ghost
  path, its height and slope at the image plane.
- `first_order_ghosts(lens, epd)`: every pair, as Table 14.1 (the image
  plane may be one of the two reflectors: a sensor's reflection).
- `ghost_count(k)`, `fresnel_reflectance(n1, n2)` (14.1),
  `two_bounce_share(R)`, `ghost_share(R, T, first, second)`,
  `thin_lens_ghost_slope(power, y, n)` (14.2), `narcissus_products(surfaces)`
  (the product niy, §14.6).

Numbering: the book's. The lens's surfaces are 1..K, the image plane K + 1.
A pair is ``(first, second)``, first > second: reflected at ``first``, then
at ``second`` (the book's "7-5": the image plane, then surface 5).

Distances are from the image plane along the axis, negative in front of it.
An object at infinity; the marginal ray enters at the entrance pupil's
radius, the chief ray is the one through the stop's centre.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from .stress import ParaxialSurface


@dataclass(frozen=True)
class GhostLens:
    """A lens surface by surface, for the ghost trace.

    Attributes:
        curvatures: each surface's curvature, 1/mm (0 for a plane), K of them.
        thicknesses: the axial distance after each surface, the last to the image plane, mm (K).
        indices: the index before the first surface, then after each (K + 1).
        stop: the stop's surface, numbered from 1.
    """

    curvatures: Tuple[float, ...]
    thicknesses: Tuple[float, ...]
    indices: Tuple[float, ...]
    stop: int

    def __post_init__(self) -> None:
        k = len(self.curvatures)
        if k < 1:
            raise ValueError("a lens has at least one surface")
        if len(self.thicknesses) != k or len(self.indices) != k + 1:
            raise ValueError(f"{k} surfaces need {k} thicknesses and {k + 1} indices, got "
                             f"{len(self.thicknesses)} and {len(self.indices)}")
        if not 1 <= self.stop <= k:
            raise ValueError(f"the stop is a surface from 1 to {k}, got {self.stop}")

    @property
    def surfaces(self) -> int:
        """K, the lens's surfaces (the image plane is K + 1)."""
        return len(self.curvatures)


@dataclass(frozen=True)
class FirstOrderGhost:
    """One two-bounce ghost to first order (a row of Table 14.1).

    Attributes:
        first, second: the reflecting surfaces, ``first`` met first (``first`` > ``second``).
        ghost_mm: the ghost image's distance from the image plane (inf when the beam leaves collimated).
        pupil_mm: the ghost pupil's distance from the image plane.
        f_number: 1/(2|u′|) of the ghost's marginal ray in image space.
        blur_mm: the ghost beam's radius on the image plane (the marginal ray's height there).
    """

    first: int
    second: int
    ghost_mm: float
    pupil_mm: float
    f_number: float
    blur_mm: float

    @property
    def pair(self) -> str:
        """The book's name, ``"7-5"``."""
        return f"{self.first}-{self.second}"


def _refract(y: float, u: float, c: float, n: float, n_prime: float) -> float:
    return (n * u - y * c * (n_prime - n)) / n_prime


def _forward(lens: GhostLens, y: float, u: float, start: int, end: int) -> Tuple[float, float]:
    """From surface ``start`` (0-based, the ray at it before refracting) to surface ``end``, before it."""
    for s in range(start, end):
        u = _refract(y, u, lens.curvatures[s], lens.indices[s], lens.indices[s + 1])
        y += lens.thicknesses[s] * u
    return y, u


def _check_pair(lens: GhostLens, first: int, second: int) -> None:
    if not 1 <= second < first <= lens.surfaces + 1:
        raise ValueError(f"a ghost pair needs 1 <= second < first <= {lens.surfaces + 1} (the image plane), "
                         f"got first={first}, second={second}")


def ghost_ray(lens: GhostLens, first: int, second: int, y: float, u: float) -> Tuple[float, float]:
    """A paraxial ray entering at the first surface with height ``y`` and slope ``u``, along the ghost path
    (reflected at ``first``, then ``second``): its height and slope at the image plane.

    A reflection is a refraction into the index's negative; light going back meets each surface with the
    indices exchanged and negated, and travels the thicknesses backwards.
    """
    _check_pair(lens, first, second)
    k = lens.surfaces
    c = list(lens.curvatures) + [0.0]
    n, t = lens.indices, lens.thicknesses
    j, i = first - 1, second - 1                                  # 0-based; k is the image plane
    y, u = _forward(lens, y, u, 0, j)
    u = _refract(y, u, c[j], n[j], -n[j])
    for s in range(j - 1, i, -1):
        y -= t[s] * u
        u = _refract(y, u, c[s], -n[s + 1], -n[s])
    y -= t[i] * u
    u = _refract(y, u, c[i], -n[i + 1], n[i + 1])
    y += t[i] * u
    return _forward(lens, y, u, i + 1, k)


def _chief_start(lens: GhostLens, ubar: float) -> float:
    """The chief ray's height at the first surface, for slope ``ubar`` in object space, through the stop's
    centre."""
    s = lens.stop - 1
    a = _forward(lens, 0.0, ubar, 0, s)[0]
    b = _forward(lens, 1.0, ubar, 0, s)[0] - a
    return -a / b


def _crossing(y: float, u: float) -> float:
    return math.inf if u == 0.0 else -y / u


def first_order_ghosts(lens: GhostLens, epd: float, *, image_reflects: bool = True) -> List[FirstOrderGhost]:
    """Every two-bounce ghost of a lens with its object at infinity, to first order (Table 14.1), in the
    book's order: by the first reflector, then the second.

    ``image_reflects``: the image plane is a reflector too (a sensor), so pairs ``(K + 1, i)`` are listed. A
    surface with the same index on both sides (a stop's plane in air) reflects nothing and is left out; the
    others keep their numbers.
    """
    if not epd > 0.0:
        raise ValueError(f"the entrance pupil's diameter is positive, got {epd}")
    k = lens.surfaces
    ubar = 0.01
    ybar = _chief_start(lens, ubar)
    reflectors = [s for s in range(1, k + 1) if lens.indices[s - 1] != lens.indices[s]] + ([k + 1] if image_reflects
                                                                                          else [])
    out = []
    for b, first in enumerate(reflectors):
        for second in reflectors[:b]:
            ym, um = ghost_ray(lens, first, second, 0.5 * epd, 0.0)
            yc, uc = ghost_ray(lens, first, second, ybar, ubar)
            out.append(FirstOrderGhost(first, second, _crossing(ym, um), _crossing(yc, uc),
                                       math.inf if um == 0.0 else 1.0 / (2.0 * abs(um * lens.indices[-1])),
                                       abs(ym)))
    return out


def ghost_count(k: int) -> int:
    """The two-bounce ghosts of ``k`` reflecting surfaces: k(k − 1)/2."""
    if k < 0:
        raise ValueError(f"a count of surfaces is not negative, got {k}")
    return k * (k - 1) // 2


def fresnel_reflectance(n1: float, n2: float) -> float:
    """The reflectance at normal incidence between indices ``n1`` and ``n2`` (eq. 14.1 in air)."""
    return ((n1 - n2) / (n1 + n2)) ** 2


def two_bounce_share(reflectances: Sequence[float]) -> float:
    """The light in two-bounce ghosts, ΣR_iR_j over the pairs, as a share of the light entering (losses on
    the way left out: the book's 0.04² × 15 for six faces at 4 %)."""
    r = [float(x) for x in reflectances]
    return sum(r[a] * r[b] for b in range(len(r)) for a in range(b))


def ghost_share(reflectances: Sequence[float], transmittances: Sequence[float], first: int, second: int) -> float:
    """One ghost's power against the direct image's, through the same faces: R_first·R_second times the
    transmittance, squared, of each surface between the two (the ghost crosses each of them twice more than
    the direct light; every other face both cross once). Surfaces numbered from 1; apertures left out."""
    r = [float(x) for x in reflectances]
    if not 1 <= second < first <= len(r) or len(transmittances) != len(r):
        raise ValueError(f"a pair of surfaces from 1 to {len(r)} with one transmittance each, got "
                         f"({first}, {second}) and {len(transmittances)} transmittances")
    out = r[first - 1] * r[second - 1]
    for s in range(second, first - 1):
        out *= float(transmittances[s]) ** 2
    return out


def thin_lens_ghost_slope(power: float, y: float, n: float) -> float:
    """The marginal ray's slope after a thin lens's two-bounce ghost, the object at infinity (eq. 14.2):
    u′ = −φy(3 + 2/(n − 1)), whatever the lens's shape (about −7φy at n = 1.5)."""
    if n == 1.0:
        raise ValueError("a lens of index 1 has no reflections")
    return -power * y * (3.0 + 2.0 / (n - 1.0))


def narcissus_products(surfaces: Sequence[ParaxialSurface]) -> List[float]:
    """Each surface's niy (§14.6): the index before it, the marginal ray's angle of incidence i = u + yc and
    its height. A small product marks a surface that can send the image's reflection back into focus: one at
    an image (y = 0) or concentric with the marginal ray (i = 0)."""
    return [s.n * (s.u + s.y * s.c) * s.y for s in surfaces]


def as_table(ghosts: Sequence[FirstOrderGhost]) -> Dict[str, Dict[str, float]]:
    """The ghosts keyed by the book's pair name."""
    return {g.pair: {"ghost_mm": g.ghost_mm, "pupil_mm": g.pupil_mm, "f_number": g.f_number,
                     "blur_mm": g.blur_mm} for g in ghosts}


__all__ = ["FirstOrderGhost", "GhostLens", "as_table", "first_order_ghosts", "fresnel_reflectance", "ghost_count",
           "ghost_ray", "ghost_share", "narcissus_products", "thin_lens_ghost_slope", "two_bounce_share"]
