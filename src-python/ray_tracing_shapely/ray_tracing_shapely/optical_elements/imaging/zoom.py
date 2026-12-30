"""
Python-specific module: zoom -- zoom lenses to first order, and object shifting (Sasián, chapter 18, Table A1.5)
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
Zoom lenses, first order (Sasián, *Introduction to Lens Design*, chapter 18)
===============================================================================
A zoom changes its focal length by moving groups along the axis and holds its
image where it is. To first order:

- `combined_power(phi_a, phi_b, t)`: eq. 18.2, φ = φ_A + φ_B − tφ_Aφ_B, ``t``
  between the principal planes.
- `Group`: a group of surfaces as one thick lens in air: its power, its
  principal planes from its first and last vertices, its length;
  `Group.thin(f)` a thin one; `Group.from_surfaces(...)` from a prescription.
- `two_group_position(a, b, f)`: the vertex gap and the back focal distance that give
  two groups the focal length ``f`` with the object at infinity; `cam(a, b,
  fs)` the positions over a range, each group's place measured from the
  image, which does not move (Fig. 18.2's NP and PN zooms).
- `donders(f1, f2, f3, m)`: the two gaps of a three-group afocal zoom (the
  Donders telescope, Fig. 18.7) of angular magnification ``m``, thin groups.
- `object_shift(W, ...)`: the primary coefficients after the object moves,
  S = Δy/ȳ at any surface (Table A1.5): the image coefficients, the pupil's
  spherical aberration and the slopes give them. `astigmatism_shift_free`
  is eq. 18.6's condition.

Zoom listings (Kidger, *Intermediate Optical Design*, chapter 9):

- `conjugate_length(f, m)`: eq. 9.2, a lens's object-image distance
  f(2 − m − 1/m), principal planes together; `symmetric_variator(Z)` the
  magnifications −1/√Z and −√Z that span a zoom ratio Z around −1, where
  the conjugate is the same at both ends; `conjugate_travel(f, m_a, m_b)`
  how far the conjugate changes over a range, what a compensator takes up.
- `conjugates(abcd, s)`: a system's magnification and image distance for
  an object ``s`` in front of it.
- `ZoomListing`: one prescription and a table of `ListingPosition`s, each
  setting some spaces (space 0 the object distance), as a book prints a
  zoom; each position's matrix, EFL, back focus, principal planes, a
  group's conjugates and magnification, and the Petzval sum (eq. 9.1),
  which no position changes; `ZoomListing.cardinal_points` a range's six
  cardinal points (`cardinal`), in the media on each side.

Lengths in any one unit; slopes follow n′u′ = nu − yφ.
===============================================================================
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from dataclasses import field as _field
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .cardinal import CardinalPoints, cardinal_points_of_matrix
from .gaussian_beam import abcd_matrix


def combined_power(phi_a: float, phi_b: float, t: float) -> float:
    """Two systems in air ``t`` apart (rear principal plane of A to front of B): φ = φ_A + φ_B − tφ_Aφ_B (18.2)."""
    return phi_a + phi_b - t * phi_a * phi_b


@dataclass(frozen=True)
class Group:
    """A group of lenses as one thick lens in air.

    Attributes:
        power: 1/f.
        front: the front principal plane from the first vertex (positive to the right).
        rear: the rear principal plane from the last vertex.
        length: the first vertex to the last.
    """

    power: float
    front: float = 0.0
    rear: float = 0.0
    length: float = 0.0

    @classmethod
    def thin(cls, focal_length: float) -> "Group":
        """A thin group of focal length ``focal_length``."""
        return cls(1.0 / float(focal_length))

    @classmethod
    def from_surfaces(cls, curvatures: Sequence[float], thicknesses: Sequence[float],
                      indices: Sequence[float]) -> "Group":
        """The group of surfaces with ``curvatures``, the ``thicknesses`` between them (one fewer) and the
        ``indices`` between them (one fewer; air before and after).

        Raises:
            ValueError: lengths that do not match, or a group of no power.
        """
        k = len(curvatures)
        if k < 1 or len(thicknesses) != k - 1 or len(indices) != k - 1:
            raise ValueError(f"{k} surfaces need {k - 1} thicknesses and {k - 1} indices between them, got "
                             f"{len(thicknesses)} and {len(indices)}")
        n = [1.0] + [float(x) for x in indices] + [1.0]
        a, b, c, d = 1.0, 0.0, 0.0, 1.0                           # (y, nu) from the first vertex
        for s in range(k):
            phi = float(curvatures[s]) * (n[s + 1] - n[s])
            a, b, c, d = a, b, c - phi * a, d - phi * b
            if s < k - 1:
                t = float(thicknesses[s]) / n[s + 1]
                a, b, c, d = a + t * c, b + t * d, c, d
        if c == 0.0:
            raise ValueError("an afocal group has no principal planes")
        phi = -c
        return cls(phi, (1.0 - d) / phi, (a - 1.0) / phi, float(sum(thicknesses)))

    @property
    def focal_length(self) -> float:
        return 1.0 / self.power


@dataclass(frozen=True)
class ZoomPosition:
    """Two groups at one focal length, the object at infinity.

    Attributes:
        focal_length: the system's.
        gap: A's last vertex to B's first.
        back: B's last vertex to the image.
        a_from_image, b_from_image: each group's first vertex, from the image (negative: in front of it).
        track: A's first vertex to the image.
    """

    focal_length: float
    gap: float
    back: float
    a_from_image: float
    b_from_image: float
    track: float


def two_group_position(a: Group, b: Group, focal_length: float) -> ZoomPosition:
    """The two groups placed to give ``focal_length`` with the image at focus (the object at infinity).

    The principal planes ``t = (φ_A + φ_B − φ)/(φ_Aφ_B)`` apart (18.2); the image f(1 − tφ_A) behind B's rear
    principal plane.

    Raises:
        ValueError: a focal length of zero, or a group of no power.
    """
    phi = 1.0 / float(focal_length)
    if a.power == 0.0 or b.power == 0.0:
        raise ValueError("each group of a two-group zoom has power")
    t = (a.power + b.power - phi) / (a.power * b.power)
    gap = t + a.rear - b.front
    back = (1.0 - t * a.power) / phi + b.rear
    b_at = -(back + b.length)
    a_at = b_at - gap - a.length
    return ZoomPosition(float(focal_length), gap, back, a_at, b_at, -a_at)


def cam(a: Group, b: Group, focal_lengths: Sequence[float]) -> List[ZoomPosition]:
    """The two groups at each focal length: the cam curves are their places from the image."""
    return [two_group_position(a, b, f) for f in focal_lengths]


def donders(f1: float, f2: float, f3: float, magnification: float) -> Tuple[float, float]:
    """The gaps (t1, t2) of three thin groups that make an afocal system of angular magnification
    ``magnification`` (a parallel beam's width shrinks by it), the Donders telescope (Fig. 18.7).

    Raises:
        ValueError: a magnification of zero.
    """
    m = float(magnification)
    if m == 0.0:
        raise ValueError("an afocal system's magnification is not zero")
    p1, p2, p3 = 1.0 / f1, 1.0 / f2, 1.0 / f3
    y3 = 1.0 / m                                                   # the ray entering at height 1 leaves at 1/m
    u2 = p3 * y3                                                   # parallel after the third: u2 − y3φ3 = 0
    y2 = -(u2 + p1) / p2                                           # u2 = −φ1 − y2φ2
    return (1.0 - y2) / p1, (y3 - y2) / u2


def object_shift(W: Dict[str, float], W040_bar: float, K: float, S: float, *, u: float, ubar: float,
                 u_prime: float, ubar_prime: float, dW_bar: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    """The primary coefficients after the object moves by S = (u* − u)/ū (Table A1.5), from the image
    coefficients ``W`` (W040, W131, W222, W220P, W311; dW020 and dW111 too for the colour rows), the pupil's
    W̄040 and the slopes in object and image space (all in one unit: lengths, or waves with 𝒦 in waves).

    ``dW_bar``: the pupil's chromatic coefficients (dW020, dW111) for the colour rows.
    """
    d_u2 = u_prime ** 2 - u ** 2
    d_uubar = u_prime * ubar_prime - u * ubar
    d_ubar2 = ubar_prime ** 2 - ubar ** 2
    w040, w131, w222, w220p, w311 = (W[k] for k in ("W040", "W131", "W222", "W220P", "W311"))
    out = {
        "W040": (w040 + (w131 + K * d_u2 / 8.0) * S + (1.5 * w222 + 3.0 * K * d_uubar / 8.0 + w220p) * S ** 2
                 + (w311 + 3.0 * K * d_ubar2 / 8.0) * S ** 3 + W040_bar * S ** 4),
        "W131": (w131 + (3.0 * w222 + K * d_uubar / 2.0 + 2.0 * w220p) * S + (3.0 * w311 + K * d_ubar2) * S ** 2
                 + 4.0 * W040_bar * S ** 3),
        "W220P": w220p,
        "W222": w222 + (2.0 * w311 + K * d_ubar2 / 2.0) * S + 4.0 * W040_bar * S ** 2,
        "W311": w311 + 4.0 * W040_bar * S,
    }
    out["W220"] = out["W220P"] + out["W222"] / 2.0
    if dW_bar is not None and "dW020" in W and "dW111" in W:
        out["dW111"] = W["dW111"] + 2.0 * dW_bar["dW020"] * S
        out["dW020"] = W["dW020"] + 0.5 * (W["dW111"] + dW_bar["dW111"]) * S + dW_bar["dW020"] * S ** 2
    return out


def astigmatism_shift_free(W311: float, W040_bar: float, K: float, ubar: float, ubar_prime: float, *,
                           tol: float = 1e-9) -> bool:
    """Eq. 18.6's condition: astigmatism does not change as the object moves when W̄040 = W311 = Δ(ū²) = 0."""
    return all(abs(x) <= tol for x in (W311, W040_bar, K * (ubar_prime ** 2 - ubar ** 2)))


def conjugate_length(focal_length: float, magnification: float) -> float:
    """A lens's object-image distance at ``magnification`` (usually negative), its principal planes together:
    f(2 − m − 1/m) (9.2). The same at m and 1/m; least, 4f, at m = −1.

    Raises:
        ValueError: a magnification of zero.
    """
    m = float(magnification)
    if m == 0.0:
        raise ValueError("a magnification of zero has no finite conjugate")
    return float(focal_length) * (2.0 - m - 1.0 / m)


def symmetric_variator(ratio: float) -> Tuple[float, float]:
    """The variator's magnifications (−1/√Z, −√Z) for a zoom ratio Z ≥ 1: symmetric about −1, so the conjugate is
    the same at both ends and the compensator's movement least (a 4:1 zoom: −0.5 to −2).

    Raises:
        ValueError: a ratio below 1.
    """
    if not ratio >= 1.0:
        raise ValueError(f"a zoom ratio is at least 1, got {ratio}")
    r = math.sqrt(float(ratio))
    return -1.0 / r, -r


def conjugate_travel(focal_length: float, m_a: float, m_b: float) -> float:
    """How far eq. 9.2's conjugate changes as the magnification runs from ``m_a`` to ``m_b`` (both negative): its
    largest minus its least over the range, which passes through 4f at m = −1 when the range spans it.

    Raises:
        ValueError: a magnification that is not negative.
    """
    if not (m_a < 0.0 and m_b < 0.0):
        raise ValueError("a variator's magnifications here are negative (a real image)")
    ends = [conjugate_length(focal_length, m_a), conjugate_length(focal_length, m_b)]
    if min(m_a, m_b) <= -1.0 <= max(m_a, m_b):
        ends.append(4.0 * float(focal_length))
    return max(ends) - min(ends)


def conjugates(abcd, object_distance: float, n_in: float = 1.0, n_out: float = 1.0) -> Tuple[float, float]:
    """The magnification and image distance (from the last surface, positive behind it) of a system whose (y, n u)
    matrix is ``abcd``, for an object ``object_distance`` in front of its first surface (negative: a virtual object
    behind it). An object at infinity gives magnification 0 and the back focus.

    Raises:
        ValueError: an object at infinity in front of an afocal system, or an image at infinity.
    """
    (A, B), (C, D) = np.asarray(abcd, dtype=float)
    if math.isinf(object_distance):
        if C == 0.0:
            raise ValueError("an afocal system images an object at infinity at infinity")
        return 0.0, -n_out * A / C
    s = float(object_distance) / n_in
    q = C * s + D
    if q == 0.0:
        raise ValueError("the object is at the front focus: its image is at infinity")
    return 1.0 / q, -n_out * (A * s + B) / q


@dataclass(frozen=True)
class ListingPosition:
    """One zoom position of a listing: the spaces it sets, keyed by the surface they follow (0: the object
    distance), and the EFL printed for it (None where none is printed)."""

    spaces: Mapping[int, float]
    efl: Optional[float] = None


@dataclass(frozen=True)
class ZoomListing:
    """A zoom as a book prints it: one prescription and its positions.

    Attributes:
        radii: one per surface from the first (``math.inf`` a plane).
        thicknesses: the space after each surface as listed; the last is the image distance.
        indices: the index after each surface.
        stop: the stop surface, counted from 1.
        positions: the zoom positions.
        object_distance: the listed object distance (``math.inf``: at infinity); a position may set it (space 0).
        object_index: the medium in front of the first surface.
        abbe, conics, aspherics, clear: carried for building the lens (Abbe numbers, 0 where none; conic constants
            and even-asphere coefficients from h⁴, keyed by surface; clear radii); paraxially unused.
        name: a label.

    Raises:
        ValueError: lists of different lengths, a stop outside the lens, or a position setting a space the lens does
            not have.
    """

    radii: Tuple[float, ...]
    thicknesses: Tuple[float, ...]
    indices: Tuple[float, ...]
    stop: int
    positions: Tuple[ListingPosition, ...]
    object_distance: float = math.inf
    object_index: float = 1.0
    abbe: Tuple[float, ...] = ()
    conics: Mapping[int, float] = _field(default_factory=dict)
    aspherics: Mapping[int, Tuple[float, ...]] = _field(default_factory=dict)
    clear: Tuple[float, ...] = ()
    name: str = ""

    def __post_init__(self) -> None:
        k = len(self.radii)
        if k == 0 or len(self.thicknesses) != k or len(self.indices) != k:
            raise ValueError("a listing needs one thickness and one index per surface")
        for name, seq in (("abbe", self.abbe), ("clear", self.clear)):
            if seq and len(seq) != k:
                raise ValueError(f"{name} has {len(seq)} entries for {k} surfaces")
        if not 1 <= self.stop <= k:
            raise ValueError(f"the stop is surface {self.stop}, outside 1..{k}")
        for i, p in enumerate(self.positions):
            bad = [s for s in p.spaces if not 0 <= int(s) <= k]
            if bad:
                raise ValueError(f"position {i} sets spaces {bad}: the spaces are 0..{k}")

    @property
    def surfaces(self) -> int:
        return len(self.radii)

    def spaces(self, position: int) -> List[float]:
        """The thicknesses at a position: the listed ones with the position's spaces set."""
        t = [float(x) for x in self.thicknesses]
        for s, v in self.positions[position].spaces.items():
            if int(s) > 0:
                t[int(s) - 1] = float(v)
        return t

    def position_object(self, position: int) -> float:
        """The object distance at a position."""
        return float(self.positions[position].spaces.get(0, self.object_distance))

    def _index_before(self, surface: int) -> float:
        return float(self.object_index) if surface == 1 else float(self.indices[surface - 2])

    def matrix(self, position: int, first: int = 1, last: Optional[int] = None) -> np.ndarray:
        """The (y, n u) matrix of surfaces ``first``..``last`` (from 1, inclusive) at a position.

        Raises:
            ValueError: a range outside the lens.
        """
        last = self.surfaces if last is None else last
        if not 1 <= first <= last <= self.surfaces:
            raise ValueError(f"surfaces {first}..{last} are not within 1..{self.surfaces}")
        c = [0.0 if math.isinf(r) else 1.0 / r for r in self.radii[first - 1:last]]
        t = self.spaces(position)[first - 1:last - 1]
        n = [self._index_before(first)] + [float(x) for x in self.indices[first - 1:last]]
        return abcd_matrix(c, t, n)

    def efl(self, position: int, first: int = 1, last: Optional[int] = None) -> float:
        """The effective focal length (1/power) of surfaces ``first``..``last`` at a position (inf: afocal)."""
        C = float(self.matrix(position, first, last)[1, 0])
        return math.inf if C == 0.0 else -1.0 / C

    def principal_planes(self, position: int, first: int = 1, last: Optional[int] = None) -> Tuple[float, float]:
        """The front principal plane from surface ``first``'s vertex and the rear one from ``last``'s (positive to
        the right), in the media on each side of the range (n (D - 1)/C and n' (1 - A)/C; air: (D - 1)/C and
        (1 - A)/C).

        Raises:
            ValueError: an afocal range.
        """
        last = self.surfaces if last is None else last
        (A, _), (C, D) = self.matrix(position, first, last)
        if C == 0.0:
            raise ValueError("an afocal system has no principal planes")
        return self._index_before(first) * (D - 1.0) / C, float(self.indices[last - 1]) * (1.0 - A) / C

    def cardinal_points(self, position: int, first: int = 1, last: Optional[int] = None) -> CardinalPoints:
        """The six cardinal points of surfaces ``first``..``last`` at a position, each from surface ``first``'s
        vertex (`cardinal.CardinalPoints`), in the media on each side of the range.

        Raises:
            ValueError: a range outside the lens; CardinalError (a ValueError) an afocal range.
        """
        last = self.surfaces if last is None else last
        M = self.matrix(position, first, last)
        length = float(sum(self.spaces(position)[first - 1:last - 1]))
        return cardinal_points_of_matrix(M, length, self._index_before(first), float(self.indices[last - 1]))

    def group_conjugates(self, position: int, first: int = 1,
                         last: Optional[int] = None) -> Tuple[float, float, float]:
        """Surfaces ``first``..``last`` at a position with their object the image the surfaces before them form of
        the position's object: (magnification, object distance in front of ``first``, image distance behind
        ``last``).

        Raises:
            ValueError: an object at infinity in front of the first group (no magnification), or an image at
                infinity in front of the group.
        """
        last = self.surfaces if last is None else last
        s = self.position_object(position)
        if first > 1:
            _, image = conjugates(self.matrix(position, 1, first - 1), s, self.object_index,
                                  float(self.indices[first - 2]))
            s = self.spaces(position)[first - 2] - image
        elif math.isinf(s):
            raise ValueError("the object is at infinity: the first group has no magnification")
        m, image = conjugates(self.matrix(position, first, last), s, self._index_before(first),
                              float(self.indices[last - 1]))
        return m, s, image

    def back_focus(self, position: int) -> float:
        """The paraxial image of the position's object, from the last surface."""
        return conjugates(self.matrix(position), self.position_object(position), self.object_index,
                          float(self.indices[-1]))[1]

    def track(self, position: int) -> float:
        """From the first surface to the image plane, the listed spaces at the position."""
        return float(sum(self.spaces(position)))

    def petzval(self) -> float:
        """The Petzval sum P = −Σ c δ(1/n) (9.1): curvatures and indices only, so every position has the same."""
        total, before = 0.0, float(self.object_index)
        for r, n in zip(self.radii, self.indices):
            if not math.isinf(r):
                total -= (1.0 / float(n) - 1.0 / before) / r
            before = float(n)
        return total


__all__ = ["Group", "ListingPosition", "ZoomListing", "ZoomPosition", "astigmatism_shift_free", "cam",
           "combined_power", "conjugate_length", "conjugate_travel", "conjugates", "donders", "object_shift",
           "symmetric_variator", "two_group_position"]
