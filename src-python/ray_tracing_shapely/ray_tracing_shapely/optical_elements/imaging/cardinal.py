"""
Python-specific module: cardinal -- the six cardinal points of a centred lens, with any medium on each side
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
Cardinal points: focal F F', principal P P', nodal N N'
===============================================================================
The six points replace a lens of any complexity with one simple picture:

- F, F': where light parallel to the axis focuses, on each side;
- P, P': the planes imaged on each other at magnification 1, from which the
  focal lengths and conjugate distances are measured;
- N, N': the points imaged on each other at angular magnification 1: a ray
  aimed at N leaves from N' at the same angle; so they give the image size
  of a distant object.

From the (y, n u) matrix [A B; C D] between the first surface and the last,
n in front and n' behind, L the length between them, every point measured
from the first surface (positive to the right):

    F  = n D / C              F'  = L - n' A / C
    P  = n (D - 1) / C        P'  = L + n' (1 - A) / C
    N  = (n D - n') / C       N'  = L + (n - n' A) / C

With n = n' the nodal points are the principal points; they separate when
the media differ (an eye, a camera under water, an immersion objective).

- `cardinal_points_of_matrix(M, length, n, n_prime)`: the formulas, for any
  matrix between two planes ``length`` apart (0: the primed points then
  measured from the end plane, as `matrices.read_matrix` gives them).
- `cardinal_points(curvatures, thicknesses, indices)`: from surfaces, the
  arguments of `gaussian_beam.abcd_matrix`.
- `layout_cardinal_points(layout, first, last)`: a `Layout`'s surfaces
  ``first``..``last``, its object and image spaces left out.
- `prescription_cardinal_points(lens, first, last)`: a `LensPrescription`'s
  (paraxial surfaces included), the media its own: the index behind the lens
  is its last surface's medium, whatever the image surface is given; an
  Optiland lens through the bridge's `prescription_of`.
- `ZoomListing.cardinal_points` (zoom) gives a listing's at one position.

Focal lengths: ``focal_length`` is 1/power, as everywhere in the library;
``rear_focal_length`` n'/power (P' to F') and ``front_focal_length`` -n/power
(P to F, negative for a positive lens), Kidger's f' and f.

Paraxial and centred: no mirrors, no decentring, no aberrations. An afocal
system has no cardinal points (they are at infinity) and raises. Lengths in
any one unit.
===============================================================================
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .gaussian_beam import abcd_matrix

__all__ = ["CardinalError", "CardinalPoints", "POINT_NAMES", "cardinal_points", "cardinal_points_of_matrix",
           "layout_cardinal_points", "prescription_cardinal_points"]

POINT_NAMES = ("F", "F_prime", "P", "P_prime", "N", "N_prime")


class CardinalError(ValueError):
    """A system that has no cardinal points (afocal), or one they are not defined for here, with the reason."""


@dataclass(frozen=True)
class CardinalPoints:
    """The six cardinal points of a lens, each measured from its first surface (positive to the right).

    Attributes:
        F, F_prime: The front and rear focal points.
        P, P_prime: The front and rear principal points.
        N, N_prime: The front and rear nodal points.
        power: The lens's power, -C.
        n, n_prime: The index in front of the lens and behind it.
        length: From the first surface to the last.
    """

    F: float
    F_prime: float
    P: float
    P_prime: float
    N: float
    N_prime: float
    power: float
    n: float
    n_prime: float
    length: float

    @property
    def focal_length(self) -> float:
        """1/power, the library's focal length (the effective focal length)."""
        return 1.0 / self.power

    @property
    def rear_focal_length(self) -> float:
        """From P' to F', n'/power (Kidger's f')."""
        return self.n_prime / self.power

    @property
    def front_focal_length(self) -> float:
        """From P to F, -n/power (Kidger's f), negative for a positive lens."""
        return -self.n / self.power

    @property
    def back_focal_distance(self) -> float:
        """From the last surface to F'."""
        return self.F_prime - self.length

    @property
    def front_focal_distance(self) -> float:
        """From the first surface to F (negative: F in front of it)."""
        return self.F

    @property
    def nodal_shift(self) -> float:
        """N - P, the same as N' - P': (n' - n)/power, zero when the media are the same."""
        return (self.n_prime - self.n) / self.power

    def positions(self) -> Dict[str, float]:
        """The six points by name."""
        return {k: getattr(self, k) for k in POINT_NAMES}

    def shifted(self, z: float) -> Dict[str, float]:
        """The six points with the first surface at ``z`` (scene coordinates), and ``first`` and ``last``."""
        moved = {k: v + float(z) for k, v in self.positions().items()}
        return {**moved, "first": float(z), "last": float(z) + self.length}

    def reading(self, tol: float = 1e-9) -> List[str]:
        """What the points say, in words."""
        scale = max(abs(self.focal_length), self.length, 1e-300)
        out = []
        if abs(self.n - self.n_prime) <= tol:
            out.append("the same medium on both sides: the nodal points are the principal points")
        else:
            out.append(f"index {self.n:g} in front and {self.n_prime:g} behind: the nodal points are "
                       f"{abs(self.nodal_shift):.6g} {'behind' if self.nodal_shift > 0 else 'in front of'} the "
                       f"principal points")
        inside = [k for k, v in (("P", self.P), ("P'", self.P_prime))
                  if -tol * scale <= v <= self.length + tol * scale]
        if self.length == 0.0:
            out.append("P and P' are at the surface" if len(inside) == 2 else "P and P' are off the surface")
        elif len(inside) == 2:
            out.append("P and P' are inside the lens")
        elif inside:
            out.append(f"{inside[0]} is inside the lens, the other outside")
        else:
            out.append("P and P' are both outside the lens")
        if self.P_prime < self.P - tol * scale:
            out.append("P' is in front of P (the principal planes are crossed)")
        return out

    def to_dict(self) -> Dict[str, Any]:
        """Its JSON form: the points, the media, the focal lengths and the reading."""
        out: Dict[str, Any] = {"reference": "first surface, positive to the right"}
        out.update(self.positions())
        out.update(power=self.power, n=self.n, n_prime=self.n_prime, length=self.length,
                   focal_length=self.focal_length, rear_focal_length=self.rear_focal_length,
                   front_focal_length=self.front_focal_length, back_focal_distance=self.back_focal_distance,
                   reading=self.reading())
        return out


def _clean(v: float, scale: float) -> float:
    """Round-off near zero as 0 (and never -0.0)."""
    return 0.0 if abs(v) <= 1e-13 * scale else v + 0.0


def cardinal_points_of_matrix(M: Any, length: float = 0.0, n: float = 1.0, n_prime: float = 1.0, *,
                              tol: float = 1e-12) -> CardinalPoints:
    """The six points from the (y, n u) matrix between two planes ``length`` apart, ``n`` before and ``n_prime``
    after; each from the first plane. With ``length`` 0, the primed points are from the second plane.

    The system is afocal when C is zero, or so small that |C| max(|B|, length) is within ``tol`` of the matrix's
    other entries.

    Raises:
        CardinalError: An afocal system (its points are at infinity).
    """
    (A, B), (C, D) = (tuple(float(v) for v in row) for row in np.asarray(M, dtype=float))
    n, n_prime, length = float(n), float(n_prime), float(length)
    reach = max(abs(B), abs(length))
    if C == 0.0 or (reach > 0.0 and abs(C) * reach <= tol * max(1.0, abs(A), abs(D))):
        raise CardinalError(f"an afocal system (C = {C:.3g}) has no cardinal points: its power is zero")
    scale = max(abs(n / C), abs(length), 1.0)
    pts = dict(F=n * D / C, F_prime=length - n_prime * A / C, P=n * (D - 1.0) / C,
               P_prime=length + n_prime * (1.0 - A) / C, N=(n * D - n_prime) / C,
               N_prime=length + (n - n_prime * A) / C)
    return CardinalPoints(**{k: _clean(v, scale) for k, v in pts.items()}, power=-C, n=n, n_prime=n_prime,
                          length=length)


def cardinal_points(curvatures: Sequence[float], thicknesses: Sequence[float],
                    indices: Sequence[float]) -> CardinalPoints:
    """A lens from its surfaces, as `gaussian_beam.abcd_matrix`: a curvature per surface, the thicknesses between
    them (one fewer), the indices in front of the lens, between the surfaces and behind it (one more).

    Raises:
        ValueError: Lengths that do not agree. CardinalError: an afocal lens.
    """
    M = abcd_matrix([float(c) for c in curvatures], [float(t) for t in thicknesses], [float(v) for v in indices])
    return cardinal_points_of_matrix(M, float(sum(thicknesses)), float(indices[0]), float(indices[-1]))


def _range(k: int, first: int, last: Optional[int]) -> Tuple[int, int]:
    last = k if last is None else int(last)
    if not 1 <= int(first) <= last <= k:
        raise CardinalError(f"surfaces {first}..{last} are not a range of 1..{k}")
    return int(first), last


def layout_cardinal_points(layout: Any, first: int = 1, last: Optional[int] = None) -> CardinalPoints:
    """A `Layout`'s surfaces ``first``..``last`` (default all), measured from surface ``first``; the media its
    own, the object and image spaces left out.

    Raises:
        CardinalError: A range outside the layout, or an afocal range.
    """
    first, last = _range(len(layout.powers), first, last)
    M = np.eye(2)
    for k in range(first, last + 1):
        M = np.array([[1.0, 0.0], [-float(layout.powers[k - 1]), 1.0]]) @ M
        if k < last:
            M = np.array([[1.0, float(layout.spaces[k - 1]) / float(layout.indices[k - 1])], [0.0, 1.0]]) @ M
    n = float(layout.object_index) if first == 1 else float(layout.indices[first - 2])
    length = float(sum(layout.spaces[first - 1:last - 1]))
    return cardinal_points_of_matrix(M, length, n, float(layout.indices[last - 1]))


def _index(medium: Any) -> float:
    return 1.0 if medium is None else float(medium.n)


def prescription_cardinal_points(lens: Any, first: int = 1, last: Optional[int] = None) -> CardinalPoints:
    """A `LensPrescription`'s surfaces ``first``..``last`` (default all), from surface ``first``; each surface's
    medium the one after it, the object's medium in front, a paraxial surface's power 1/f, an even asphere's
    r² term in its curvature. The image surface plays no part: the medium behind is the last surface's.

    Raises:
        CardinalError: A mirror or a placed (decentred) surface in the range, a range outside the lens, or an
            afocal range.
    """
    surfaces = list(lens.surfaces)
    first, last = _range(len(surfaces), first, last)
    chosen = surfaces[first - 1:last]
    if any(s.mirror for s in chosen):
        raise CardinalError("a mirror in the range: the cardinal points here are for refracting lenses")
    if any(s.placement is not None for s in chosen):
        raise CardinalError("a placed surface in the range: the cardinal points here are for centred lenses")
    n_before = _index(lens.object_medium) if first == 1 else _index(surfaces[first - 2].medium)
    M, n = np.eye(2), n_before
    for i, s in enumerate(chosen):
        n2 = _index(s.medium)
        if s.focal_length is not None:
            phi = 1.0 / float(s.focal_length)
        else:
            c = s.curvature + (2.0 * s.aspheric[0] if s.aspheric else 0.0)
            phi = c * (n2 - n)
        M = np.array([[1.0, 0.0], [-phi, 1.0]]) @ M
        if i < len(chosen) - 1:
            M = np.array([[1.0, float(s.thickness) / n2], [0.0, 1.0]]) @ M
        n = n2
    length = float(sum(s.thickness for s in chosen[:-1]))
    return cardinal_points_of_matrix(M, length, n_before, n)
