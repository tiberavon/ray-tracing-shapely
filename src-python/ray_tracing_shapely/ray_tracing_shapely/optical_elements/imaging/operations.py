"""
Python-specific module: operations -- the mechanical lens operations of Sasián's §11.6 on a prescription: scale, reverse, split, bend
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
Changing a lens by hand (Sasián, *Introduction to Lens Design*, §11.5–11.6)
===============================================================================
Of the twenty ways §11.6 lists to modify a lens, four are mechanical: the
designer decides, and the arithmetic follows. Each works on prescription rows
``(radius, thickness after, medium)``, from the first surface, the last
thickness the distance to the image, ``math.inf`` a plane, the medium anything
(None is air); the glass's index comes from a function ``n_of(medium)``.

- `scale_rows`: every length times k (item 2). The F-number and the field are
  kept; the aberrations in length grow by k, the distortion in per cent does not.
- `reverse_rows`: the lens turned round (item 9): the surfaces in the other
  order, every radius's sign changed, the media and spaces with them; the
  object and the image exchange their distances. Turned twice, it is the lens
  it was.
- `split_element`: one singlet's power shared between two of the same glass
  and shape (item 4), their curvatures scaled together so that the pair has
  the singlet's (thick) focal length.
- `bend_element`: a singlet bent to another shape factor (item 5), its
  thickness and its (thick) focal length kept.
- `elements`: where the singlets and cemented groups stand in the rows.

A split or bent lens is no longer optimised: the next step is to re-optimise
(§11.6's closing paragraph), which the bridge's operations do when asked.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Any, Callable, List, Optional, Sequence, Tuple

from .stock import paraxial_focal_length

#: A prescription row: radius, thickness after, medium after (None: air).
Row = Tuple[float, float, Any]


def _c(r: float) -> float:
    return 0.0 if math.isinf(r) else 1.0 / r


def _r(c: float) -> float:
    return math.inf if c == 0.0 else 1.0 / c


def _rows(rows: Sequence[Sequence[Any]]) -> List[Row]:
    out = [(float(r[0]), float(r[1]), r[2]) for r in rows]
    if not out:
        raise ValueError("an empty prescription")
    if out[-1][2] is not None:
        raise ValueError("the last surface must be followed by air")
    return out


def elements(rows: Sequence[Sequence[Any]]) -> List[Tuple[int, int]]:
    """The elements as ``(first, last)`` row numbers (from 0): a run of surfaces with glass between them, from the
    one after air to the one followed by air. A cemented doublet is one element of three surfaces."""
    rs = _rows(rows)
    out, first = [], None
    for k, (_, _, m) in enumerate(rs):
        if m is not None and first is None:
            first = k
        if m is None and first is not None:
            out.append((first, k))
            first = None
    return out


def scale_rows(rows: Sequence[Sequence[Any]], k: float) -> List[Row]:
    """Every radius and thickness times ``k`` (> 0).

    Raises:
        ValueError: k not positive.
    """
    if not k > 0.0:
        raise ValueError(f"the scale must be positive, got {k:g}")
    return [(r * k, t * k, m) for r, t, m in _rows(rows)]


def back_focal_distance(rows: Sequence[Sequence[Any]], n_of: Callable[[Any], float]) -> float:
    """From the last surface to the paraxial focus of light from infinity (the last thickness ignored).

    Raises:
        ValueError: an afocal lens.
    """
    rs = _rows(rows)
    n = 1.0
    y, nu = 1.0, 0.0
    for k, (r, t, m) in enumerate(rs):
        n2 = 1.0 if m is None else float(n_of(m))
        nu = nu - y * _c(r) * (n2 - n)
        n = n2
        if k < len(rs) - 1:
            y = y + t * nu / n
    if nu == 0.0:
        raise ValueError("an afocal lens has no back focus")
    return -y / nu


def reverse_rows(rows: Sequence[Sequence[Any]], *, stop: Optional[int] = None, object_distance: float = math.inf,
                 n_of: Optional[Callable[[Any], float]] = None) -> Tuple[List[Row], Optional[int], float]:
    """The lens turned round: surface k of n becomes surface n + 1 − k, its radius's sign changed, the medium and
    space after it those before it before. The image distance becomes the object distance, and the object
    distance the image distance; with the object at infinity the turned lens's image is put at its paraxial focus
    (``n_of`` is then needed).

    Args:
        rows: the prescription.
        stop: the stop's row number, from 1; it is turned with the lens.
        object_distance: from the object to the first surface.
        n_of: the index of a medium, for an object at infinity.

    Returns:
        ``(rows, stop, object distance)`` of the turned lens.

    Raises:
        ValueError: an object at infinity without ``n_of``, or an afocal lens.
    """
    rs = _rows(rows)
    n = len(rs)
    gaps = [float(object_distance)] + [t for _, t, _ in rs]          # gap before surface k is gaps[k-1]
    media = [None] + [m for _, _, m in rs]                           # medium before surface k is media[k-1]
    out = []
    for i in range(1, n + 1):
        k = n + 1 - i
        out.append((-rs[k - 1][0] if not math.isinf(rs[k - 1][0]) else math.inf, gaps[k - 1], media[k - 1]))
    image = rs[-1][1]
    if math.isinf(object_distance):
        if n_of is None:
            raise ValueError("an object at infinity: give n_of, to put the turned lens's image at its focus")
        out[-1] = (out[-1][0], back_focal_distance(out, n_of), None)
    return out, None if stop is None else n + 1 - int(stop), image


def _singlet(rs: List[Row], first: int) -> Tuple[float, float, float, Any]:
    if not 0 <= first < len(rs) - 1 or rs[first][2] is None or rs[first + 1][2] is not None:
        raise ValueError(f"row {first} does not start a singlet (glass after it, air after the next)")
    return rs[first][0], rs[first + 1][0], rs[first][1], rs[first][2]


def element_focal_length(rows: Sequence[Sequence[Any]], first: int, last: int, n_of: Callable[[Any], float]) -> float:
    """The thick focal length of the surfaces from row ``first`` to row ``last`` (an element, or several with air
    between them), in air."""
    rs = _rows(rows)
    return paraxial_focal_length([rs[k][0] for k in range(first, last + 1)], [rs[k][1] for k in range(first, last)],
                                 [1.0 if rs[k][2] is None else float(n_of(rs[k][2])) for k in range(first, last)])


def _hold(f_target: float, focal: Callable[[float], float]) -> float:
    """The factor s on every curvature that gives the focal length ``f_target`` (secant on the power, from 1)."""
    p = 1.0 / f_target
    s0, s1 = 1.0, 1.0 + 1e-3
    p0, p1 = 1.0 / focal(s0), 1.0 / focal(s1)
    for _ in range(50):
        if p1 == p0:
            break
        s0, s1, p0 = s1, s1 + (p - p1) * (s1 - s0) / (p1 - p0), p1
        p1 = 1.0 / focal(s1)
        if abs(p1 - p) <= 1e-14 * abs(p):
            break
    return s1


def split_element(rows: Sequence[Sequence[Any]], first: int, n_of: Callable[[Any], float], *, share: float = 0.5,
                  gap: float = 0.5) -> List[Row]:
    """A singlet's power shared between two singlets of its glass, shape and thickness, ``gap`` of air between
    them: the first takes ``share`` of the thin power, the second the rest, then both curvatures are scaled
    together until the pair has the singlet's thick focal length. The lens grows by the thickness and the gap;
    the rest keeps its spaces.

    Raises:
        ValueError: not a singlet at ``first``, a share outside (0, 1), or a negative gap.
    """
    rs = _rows(rows)
    r1, r2, t, m = _singlet(rs, first)
    if not 0.0 < share < 1.0 or gap < 0.0:
        raise ValueError(f"share is within (0, 1) and the gap at least 0, got {share:g} and {gap:g}")
    n = float(n_of(m))
    f = element_focal_length(rs, first, first + 1, n_of)
    c1, c2 = _c(r1), _c(r2)
    after = rs[first + 1][1]

    def pair(s: float) -> List[Row]:
        a, b = share * s, (1.0 - share) * s
        return [(_r(c1 * a), t, m), (_r(c2 * a), gap, None), (_r(c1 * b), t, m), (_r(c2 * b), after, None)]

    def focal(s: float) -> float:
        p = pair(s)
        return paraxial_focal_length([x[0] for x in p], [x[1] for x in p[:3]], [n, 1.0, n])

    s = _hold(f, focal)
    return rs[:first] + pair(s) + rs[first + 2:]


def bend_element(rows: Sequence[Sequence[Any]], first: int, shape: float, n_of: Callable[[Any], float]) -> List[Row]:
    """A singlet bent to the shape factor X = (c₁ + c₂)/(c₁ − c₂) (0 equi-convex or equi-concave, ±1 plano), its
    thickness and thick focal length kept.

    Raises:
        ValueError: not a singlet at ``first``, or an afocal one.
    """
    rs = _rows(rows)
    r1, r2, t, m = _singlet(rs, first)
    n = float(n_of(m))
    f = element_focal_length(rs, first, first + 1, n_of)
    dc = 1.0 / (f * (n - 1.0))                      # thin: c1 - c2
    c1, c2 = dc * (shape + 1.0) / 2.0, dc * (shape - 1.0) / 2.0

    def focal(s: float) -> float:
        return paraxial_focal_length([_r(c1 * s), _r(c2 * s)], [t], [n])

    s = _hold(f, focal)
    return rs[:first] + [(_r(c1 * s), t, m), (_r(c2 * s), rs[first + 1][1], None)] + rs[first + 2:]


def petzval_sum(rows: Sequence[Sequence[Any]], n_of: Callable[[Any], float]) -> float:
    """Σ (n′ − n)/(n n′ r) over the surfaces (1/mm): the same for the lens turned round."""
    n, out = 1.0, 0.0
    for r, _, m in _rows(rows):
        n2 = 1.0 if m is None else float(n_of(m))
        out += (n2 - n) * _c(r) / (n * n2)
        n = n2
    return out


__all__ = ["Row", "back_focal_distance", "bend_element", "element_focal_length", "elements", "petzval_sum",
           "reverse_rows", "scale_rows", "split_element"]
