"""
Python-specific module: etendue_2d -- the étendue of a sheet of rays (a two-parameter bundle) in 3D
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
PYTHON-SPECIFIC MODULE: etendue_2d
===============================================================================
A **sheet** of rays is a two-parameter bundle in 3D space: the rays crossing a surface one per point, or
the rays crossing a curve over a range of directions. It carries an invariant of its own, Chaves's étendue
2-D (Introduction to Nonimaging Optics, 2nd ed., §18.4-18.5), conserved through any optic as the full
(four-parameter) étendue is:

    U_2D = ∮_c p · dx          (eq. 18.24, 18.41)

p = n t the optical momentum of the ray crossing the curve c at x (t its unit direction). It is what an SMS
3D design conserves on each pair of ribs, and what a 3D Köhler channel matches per sheet; where a traced
free-form optic loses it, the surface is wrong there.

**Not the 2D étendue of this library's 2D traces**, although in one case it is the same number: a sheet
whose rays and curve all lie in one plane has the 2D étendue of that plane's 2D optic (Chaves Fig. 18.14),
`etendue.etendue_strings`'s for a Lambertian segment.

- **On an open curve** from A to B crossed by rays between two edge families (`etendue_2d`, eq. 18.49):
  U_2D = ∫_A^B (p_R − p_L) · dx. Constant edge momenta give 2 n L sin θ (eq. 18.50, 18.51), L the
  curve's extent along p_R − p_L.
- **From two edge points** R_L, R_R in a medium of index n (`etendue_2d_from_points`, eq. 18.53, 18.54):
  U_2D = n([R_R, B] + [R_L, A] − [R_R, A] − [R_L, B]), Hottel's strings in 3D.
- **From traced rays** crossing a closed curve (`etendue_2d_from_trace`): ∮ p · dx over the crossings,
  in order around the curve. A sheet normal to a wavefront gives 0 (eq. 18.44).

The integrals are taken along the polyline through the given points by the trapezoid rule: exact for
momenta constant along each segment, and converging as the square of the spacing otherwise. Signed: the
sign follows the curve's direction and which family is R.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Callable, Sequence, Union

import numpy as np

Momenta = Union[Sequence[float], Sequence[Sequence[float]], np.ndarray, Callable[[np.ndarray], Sequence[float]]]


class Etendue2DError(ValueError):
    """An étendue of a sheet that cannot be computed from the arguments, with the reason."""


def _points(curve: Any, what: str, least: int) -> np.ndarray:
    P = np.asarray(curve, dtype=float)
    if P.ndim != 2 or P.shape[1] not in (2, 3):
        raise Etendue2DError(f"{what}: points as rows of (x, y) or (x, y, z), got shape {P.shape}")
    if P.shape[1] == 2:
        P = np.c_[P, np.zeros(len(P))]
    if len(P) < least:
        raise Etendue2DError(f"{what}: at least {least} points")
    if not np.all(np.isfinite(P)):
        raise Etendue2DError(f"{what}: the points are not all finite")
    return P


def _momenta(p: Momenta, P: np.ndarray, what: str) -> np.ndarray:
    """One momentum per point: a constant vector, one row per point, or a function of the point."""
    if callable(p):
        M = np.array([np.asarray(p(x), dtype=float) for x in P])
    else:
        M = np.asarray(p, dtype=float)
        if M.ndim == 1:
            M = np.tile(M, (len(P), 1))
    if M.ndim != 2 or len(M) != len(P) or M.shape[1] not in (2, 3):
        raise Etendue2DError(f"{what}: one momentum per point, or one for all, got shape {M.shape} for "
                             f"{len(P)} points")
    if M.shape[1] == 2:
        M = np.c_[M, np.zeros(len(M))]
    if not np.all(np.isfinite(M)):
        raise Etendue2DError(f"{what}: the momenta are not all finite")
    return M


def _line_integral(P: np.ndarray, M: np.ndarray) -> float:
    """∫ p · dx along the polyline P, p linear along each segment (the trapezoid rule)."""
    dx = np.diff(P, axis=0)
    return float(np.sum(0.5 * (M[:-1] + M[1:]) * dx))


def momentum(direction: Sequence[float], n: float = 1.0) -> np.ndarray:
    """The optical momentum p = n t of a ray along ``direction`` (normalised here), in a medium of index n."""
    t = np.asarray(direction, dtype=float)
    norm = float(np.linalg.norm(t))
    if not norm > 0 or not math.isfinite(norm):
        raise Etendue2DError("a direction needs a finite, non-zero length")
    if not n > 0:
        raise Etendue2DError(f"the index must be positive, got {n}")
    return float(n) * t / norm


def etendue_2d(curve: Any, p_right: Momenta, p_left: Momenta) -> float:
    """The étendue of the sheet crossing an open curve between two edge families (Chaves eq. 18.49):
    ∫_A^B (p_R − p_L) · dx, from the curve's first point A to its last B.

    Args:
        curve: The curve's points, in order, (x, y, z) or (x, y) rows.
        p_right, p_left: The edge rays' momenta n t: one vector for all the points, one row per point, or a
            function of the point (``lambda x: n * unit(x - R_R)``).

    Raises:
        Etendue2DError: Fewer than two points, or momenta that do not match them.
    """
    P = _points(curve, "curve", 2)
    return _line_integral(P, _momenta(p_right, P, "p_right") - _momenta(p_left, P, "p_left"))


def etendue_2d_from_points(A: Sequence[float], B: Sequence[float], R_L: Sequence[float], R_R: Sequence[float],
                           n: float = 1.0) -> float:
    """The étendue of the sheet from an emitter's edges R_L, R_R to a curve from A to B, in a medium of index
    n (Chaves eq. 18.53, 18.54): n([R_R, B] + [R_L, A] − [R_R, A] − [R_L, B]). Hottel's strings, in 3D; it
    does not depend on the curve's shape between A and B.

    Raises:
        Etendue2DError: A point that is not finite, or an index that is not positive.
    """
    pts = _points([A, B, R_L, R_R], "the points", 4)
    if not n > 0:
        raise Etendue2DError(f"the index must be positive, got {n}")
    a, b, rl, rr = pts
    d = np.linalg.norm
    return float(n * (d(rr - b) + d(rl - a) - d(rr - a) - d(rl - b)))


def etendue_2d_from_trace(points: Any, momenta: Any, *, closed: bool = True) -> float:
    """∮ p · dx over the rays of a sheet where they cross a curve (Chaves eq. 18.41): ``points`` the
    crossings, in order along the curve, ``momenta`` each ray's n t there. A closed curve is closed from the
    last point back to the first; an open one is integrated from the first to the last.

    Raises:
        Etendue2DError: Fewer than three points for a closed curve (two for an open one), or momenta that do
            not match them.
    """
    P = _points(points, "points", 3 if closed else 2)
    M = _momenta(momenta, P, "momenta")
    if closed:
        P, M = np.vstack([P, P[:1]]), np.vstack([M, M[:1]])
    return _line_integral(P, M)


__all__ = ["Etendue2DError", "etendue_2d", "etendue_2d_from_points", "etendue_2d_from_trace", "momentum"]
