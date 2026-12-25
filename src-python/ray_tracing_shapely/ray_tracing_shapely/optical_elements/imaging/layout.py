"""
Python-specific module: layout -- a lens laid out to first order: the y-nu trace, its solves and clear apertures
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
A lens laid out to first order: the y-nu trace
===============================================================================
The layout of a lens before it has glass: thin lenses (or surfaces) of given
power, the spaces between them, the stop, the object. Two paraxial rays carry
everything a layout needs:

    n'u' = nu - y phi          (phi = (n' - n) c for a surface, the power of a thin lens in air)
    y_next = y + t (n'u') / n'

- `Layout`: the powers, the spaces after each (the last to the image plane),
  the index after each, the object's distance and the stop. `Layout.surfaces`
  builds one from curvatures and indices.
- `trace_layout(layout, y, nu)`: a ray from the object plane (height ``y``,
  slope ``nu`` = n u), or, with the object at infinity, from the first
  surface. `LayoutRay` holds the heights on the object plane, each surface
  and the image plane, and n u in each space.
- `layout_marginal`, `layout_chief`: the marginal ray (from the axial object
  point, scaled to an entrance slope, a first height or the stop's
  semi-diameter) and the chief ray (from the edge of the field, through the
  stop's centre), each found by the trace's linearity, without iterating.
- `layout_invariant(marginal, chief)`: H = n(ybar u - ubar y), the same in
  every space; `nodal_field_angle_deg(H, y)` the field angle a component must
  cover, tan theta = -H / y, whatever the stop's place.
- `clear_diameters(marginal, chief)`: 2(|y| + |ybar|) on each surface.
- `layout_power`, `magnification`, `working_f_number`: the system's power,
  the magnification m = nu / n'u', and the F-number at a conjugate,
  F/inf (1 - m) on the image side and F/inf (1 - 1/m) on the object side.
- Solves: `image_distance_solve` (the space after the last surface that puts
  the marginal ray on the axis), `angle_solve` (the power that turns a ray to
  a given slope), and `solve_layout`, damped Gauss-Newton on any residuals
  (powers and spaces as variables, bounds held), a spreadsheet's solver.

Lengths in any one unit; slopes are paraxial (tangents at the object, by
convention). The object's height is negative below the axis, as in the
spreadsheets of the textbooks this follows.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

__all__ = ["Layout", "LayoutRay", "Solved", "angle_solve", "clear_diameters", "image_distance_solve", "layout_chief",
           "layout_invariant", "layout_marginal", "layout_power", "magnification", "nodal_field_angle_deg",
           "solve_layout", "trace_layout", "working_f_number"]


@dataclass(frozen=True)
class Layout:
    """A lens to first order.

    Attributes:
        powers: Each surface's power: (n' - n) c, or a thin lens's 1/f in air.
        spaces: The distance after each surface; the last is to the image plane.
        indices: The index after each surface (default: air throughout).
        object_distance: From the object plane to the first surface (positive: the object before it);
            ``math.inf`` for an object at infinity.
        object_index: The index of the object space.
        stop: The aperture stop's surface, counted from 1.
    """

    powers: Tuple[float, ...]
    spaces: Tuple[float, ...]
    indices: Tuple[float, ...] = ()
    object_distance: float = math.inf
    object_index: float = 1.0
    stop: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "powers", tuple(float(p) for p in self.powers))
        object.__setattr__(self, "spaces", tuple(float(t) for t in self.spaces))
        k = len(self.powers)
        if k == 0:
            raise ValueError("a layout has at least one surface")
        if len(self.spaces) != k:
            raise ValueError(f"one space after each surface: {k} surfaces, {len(self.spaces)} spaces")
        n = tuple(float(v) for v in self.indices) if self.indices else (1.0,) * k
        if len(n) != k or any(not v > 0 for v in n):
            raise ValueError(f"one positive index after each surface, got {self.indices!r}")
        object.__setattr__(self, "indices", n)
        if not (1 <= int(self.stop) <= k):
            raise ValueError(f"the stop is a surface from 1 to {k}, got {self.stop}")
        if not self.object_index > 0:
            raise ValueError(f"the object space's index is positive, got {self.object_index}")
        if not (math.isinf(self.object_distance) or math.isfinite(self.object_distance)):
            raise ValueError("the object distance is a number or math.inf")

    @property
    def finite(self) -> bool:
        """Whether the object is at a finite distance."""
        return math.isfinite(self.object_distance)

    @classmethod
    def surfaces(cls, curvatures: Sequence[float], spaces: Sequence[float], indices: Sequence[float], *,
                 object_distance: float = math.inf, object_index: float = 1.0, stop: int = 1) -> "Layout":
        """A layout of refracting surfaces: each power (n' - n) c from its curvature and the indices about it."""
        before = [float(object_index)] + [float(v) for v in indices[:-1]]
        powers = [(float(n2) - n1) * float(c) for c, n1, n2 in zip(curvatures, before, indices)]
        return cls(tuple(powers), tuple(spaces), tuple(indices), object_distance, object_index, stop)

    def replace(self, **changes) -> "Layout":
        """A copy with some attributes changed."""
        values = {k: getattr(self, k) for k in ("powers", "spaces", "indices", "object_distance", "object_index",
                                                 "stop")}
        values.update(changes)
        return Layout(**values)


@dataclass(frozen=True)
class LayoutRay:
    """A paraxial ray through a layout.

    Attributes:
        heights: On the object plane (``nan`` with the object at infinity), each surface, and the image plane.
        slopes: n u in the object space and after each surface (``len(powers) + 1`` values).
        indices: The index of each of those spaces.
    """

    heights: Tuple[float, ...]
    slopes: Tuple[float, ...]
    indices: Tuple[float, ...]

    @property
    def angles(self) -> Tuple[float, ...]:
        """u in each space (the slopes over the index)."""
        return tuple(s / n for s, n in zip(self.slopes, self.indices))

    @property
    def at_surfaces(self) -> Tuple[float, ...]:
        """The heights on the surfaces only."""
        return self.heights[1:-1]

    @property
    def image_height(self) -> float:
        return self.heights[-1]

    def __add__(self, other: "LayoutRay") -> "LayoutRay":
        return LayoutRay(tuple(a + b for a, b in zip(self.heights, other.heights)),
                         tuple(a + b for a, b in zip(self.slopes, other.slopes)), self.indices)

    def scaled(self, k: float) -> "LayoutRay":
        return LayoutRay(tuple(k * h for h in self.heights), tuple(k * s for s in self.slopes), self.indices)


def trace_layout(layout: Layout, y: float, nu: float) -> LayoutRay:
    """A paraxial ray through ``layout`` (eqs. n'u' = nu - y phi, y' = y + t u').

    Args:
        y: The height on the object plane; with the object at infinity, on the first surface.
        nu: n u in the object space.
    """
    n0 = float(layout.object_index)
    if layout.finite:
        h0 = float(y)
        y1 = h0 + layout.object_distance * float(nu) / n0
    else:
        h0, y1 = math.nan, float(y)
    heights, slopes, indices = [h0, y1], [float(nu)], [n0]
    yj, s = y1, float(nu)
    k = len(layout.powers)
    for j in range(k):
        s = s - yj * layout.powers[j]
        n = layout.indices[j]
        slopes.append(s)
        indices.append(n)
        yj = yj + layout.spaces[j] * s / n
        heights.append(yj)
    return LayoutRay(tuple(heights), tuple(slopes), tuple(indices))


def _stop_height(layout: Layout, ray: LayoutRay) -> float:
    return ray.heights[layout.stop]


def layout_marginal(layout: Layout, *, nu0: Optional[float] = None, y1: Optional[float] = None,
                    stop_semi: Optional[float] = None) -> LayoutRay:
    """The marginal ray: from the axial object point (or parallel to the axis, the object at infinity), set by one
    of ``nu0`` (n u in the object space; a finite object only), ``y1`` (its height on the first surface) or
    ``stop_semi`` (its height on the stop).

    Raises:
        ValueError: Not exactly one of them given, ``nu0`` with the object at infinity, or a layout whose stop
            the axial ray does not reach.
    """
    given = [v is not None for v in (nu0, y1, stop_semi)]
    if sum(given) != 1:
        raise ValueError("give exactly one of nu0, y1 and stop_semi")
    if layout.finite:
        unit = trace_layout(layout, 0.0, 1.0)
        if nu0 is not None:
            return unit.scaled(float(nu0))
        ref = unit.heights[1] if y1 is not None else _stop_height(layout, unit)
    else:
        if nu0 is not None:
            raise ValueError("an object at infinity: set the marginal ray by y1 or stop_semi")
        unit = trace_layout(layout, 1.0, 0.0)
        ref = 1.0 if y1 is not None else _stop_height(layout, unit)
    if ref == 0.0:
        raise ValueError("the axial ray does not reach that surface away from the axis")
    return unit.scaled(float(y1 if y1 is not None else stop_semi) / ref)


def layout_chief(layout: Layout, *, height: Optional[float] = None, nu_bar: Optional[float] = None) -> LayoutRay:
    """The chief ray, through the stop's centre: from the object height ``height`` (a finite object) or at the slope
    ``nu_bar`` = n tan(theta) in the object space (an object at infinity).

    Raises:
        ValueError: The wrong one of the two for the object, or a stop the chief ray cannot be aimed at.
    """
    if layout.finite:
        if height is None or nu_bar is not None:
            raise ValueError("a finite object: give the chief ray's object height")
        base, aim = trace_layout(layout, float(height), 0.0), trace_layout(layout, 0.0, 1.0)
    else:
        if nu_bar is None or height is not None:
            raise ValueError("an object at infinity: give the chief ray's slope nu_bar")
        base, aim = trace_layout(layout, 0.0, float(nu_bar)), trace_layout(layout, 1.0, 0.0)
    a = _stop_height(layout, aim)
    if a == 0.0:
        raise ValueError("no ray can be aimed at the stop's centre")
    return base + aim.scaled(-_stop_height(layout, base) / a)


def layout_invariant(marginal: LayoutRay, chief: LayoutRay, *, space: int = 1) -> float:
    """H = ybar (n u) - (n ubar) y, from the heights on surface ``space`` (1: the first) and the slopes after it
    (0: the object plane and the object space). It is the same in every space."""
    j = int(space)
    return chief.heights[j] * marginal.slopes[j] - chief.slopes[j] * marginal.heights[j]


def nodal_field_angle_deg(invariant: float, y: float, n: float = 1.0) -> float:
    """The field angle a component at marginal height ``y`` must cover, tan theta = -H / (n y): the chief ray through
    its centre, whatever the stop's place."""
    return math.degrees(math.atan(-invariant / (n * y)))


def clear_diameters(marginal: LayoutRay, chief: LayoutRay) -> Tuple[float, ...]:
    """Each surface's paraxial clear diameter, 2(|y| + |ybar|)."""
    return tuple(2.0 * (abs(y) + abs(yb)) for y, yb in zip(marginal.at_surfaces, chief.at_surfaces))


def layout_power(layout: Layout) -> float:
    """The power of the surfaces together, -n' u' / y for a ray parallel to the axis."""
    ray = trace_layout(layout.replace(object_distance=math.inf), 1.0, 0.0)
    return -ray.slopes[-1]


def magnification(marginal: LayoutRay) -> float:
    """m = (n u) / (n' u'), from the marginal ray of a finite object."""
    return marginal.slopes[0] / marginal.slopes[-1]


def working_f_number(f_number_infinity: float, m: float, *, side: str = "image",
                     pupil_magnification: float = 1.0) -> float:
    """The F-number at a conjugate: F/inf (1 - m) on the image side, F/inf (1 - 1/m) on the object side (thin lens,
    the pupils at the principal planes). With the exit pupil ``pupil_magnification`` times the entrance pupil
    (a thick lens), F/inf (1 - m/m_p) on the image side and F/inf (1/m_p - 1/m) on the object side: the paraxial
    1/(2u') at each."""
    if not pupil_magnification > 0.0:
        raise ValueError(f"the pupil magnification must be positive, got {pupil_magnification}")
    mp = float(pupil_magnification)
    if side == "image":
        return f_number_infinity * (1.0 - m / mp)
    if side == "object":
        return f_number_infinity * (1.0 / mp - 1.0 / m)
    raise ValueError(f"side is 'image' or 'object', got {side!r}")


def image_distance_solve(layout: Layout, marginal: LayoutRay) -> float:
    """The space after the last surface that brings the marginal ray to the axis (a thickness solve)."""
    k = len(layout.powers)
    s = marginal.slopes[-1]
    if s == 0.0:
        raise ValueError("the marginal ray leaves parallel to the axis: the image is at infinity")
    return -marginal.heights[k] * layout.indices[-1] / s


def angle_solve(y: float, nu_before: float, nu_after: float) -> float:
    """The power that turns a ray at height ``y`` from slope ``nu_before`` to ``nu_after`` (an angle solve):
    phi = -(n'u' - nu) / y."""
    if y == 0.0:
        raise ValueError("a ray on the axis cannot be turned by a power")
    return -(nu_after - nu_before) / y


@dataclass(frozen=True)
class Solved:
    """What `solve_layout` found: the variables, the residuals there, the steps taken, and whether it converged."""

    x: Tuple[float, ...]
    residuals: Tuple[float, ...]
    iterations: int
    converged: bool
    history: Tuple[float, ...] = field(default=())

    @property
    def norm(self) -> float:
        return math.sqrt(sum(r * r for r in self.residuals))


def _solve_linear(a: List[List[float]], b: List[float]) -> List[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-300:
            raise ZeroDivisionError("singular")
        m[c], m[p] = m[p], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][k] * x[k] for k in range(r + 1, n))) / m[r][r]
    return x


def solve_layout(residuals: Callable[[Sequence[float]], Sequence[float]], x0: Sequence[float], *,
                 lower: Optional[Sequence[float]] = None, upper: Optional[Sequence[float]] = None,
                 tol: float = 1e-12, max_iter: int = 100, step: float = 1e-7) -> Solved:
    """Damped Gauss-Newton (Levenberg-Marquardt) on ``residuals(x)``, the Jacobian by central differences, each
    variable held between its bounds: the solver of a layout spreadsheet.

    Args:
        residuals: The quantities to bring to zero, as a function of the variables.
        x0: The starting variables.
        lower, upper: Bounds per variable (None: none).
        tol: Converged when the residuals' norm, or a step, falls below this.
        step: The relative difference step.
    """
    x = [float(v) for v in x0]
    nv = len(x)
    lo = [-math.inf] * nv if lower is None else [(-math.inf if v is None else float(v)) for v in lower]
    hi = [math.inf] * nv if upper is None else [(math.inf if v is None else float(v)) for v in upper]
    if len(lo) != nv or len(hi) != nv:
        raise ValueError("one bound per variable")
    x = [min(max(v, a), b) for v, a, b in zip(x, lo, hi)]

    def f(v):
        return [float(r) for r in residuals(v)]

    r = f(x)
    cost = sum(q * q for q in r)
    lam, history = 1e-3, [math.sqrt(cost)]
    for it in range(1, max_iter + 1):
        if math.sqrt(cost) < tol:
            return Solved(tuple(x), tuple(r), it - 1, True, tuple(history))
        jac = []
        for i in range(nv):
            h = step * max(1.0, abs(x[i]))
            xp, xm = x[:], x[:]
            xp[i] += h
            xm[i] -= h
            rp, rm = f(xp), f(xm)
            jac.append([(a - b) / (2 * h) for a, b in zip(rp, rm)])
        jtj = [[sum(jac[i][k] * jac[j][k] for k in range(len(r))) for j in range(nv)] for i in range(nv)]
        jtr = [sum(jac[i][k] * r[k] for k in range(len(r))) for i in range(nv)]
        moved = False
        for _ in range(30):
            a = [[jtj[i][j] + (lam * max(jtj[i][i], 1e-30) if i == j else 0.0) for j in range(nv)] for i in range(nv)]
            try:
                dx = _solve_linear(a, [-v for v in jtr])
            except ZeroDivisionError:
                lam *= 10.0
                continue
            xn = [min(max(v + d, lo_), hi_) for v, d, lo_, hi_ in zip(x, dx, lo, hi)]
            rn = f(xn)
            cn = sum(q * q for q in rn)
            if cn < cost:
                small = max(abs(a_ - b_) / max(1.0, abs(b_)) for a_, b_ in zip(xn, x)) < tol
                x, r, cost = xn, rn, cn
                lam = max(lam / 10.0, 1e-12)
                moved = True
                history.append(math.sqrt(cost))
                if small:
                    return Solved(tuple(x), tuple(r), it, True, tuple(history))
                break
            lam *= 10.0
        if not moved:
            return Solved(tuple(x), tuple(r), it, math.sqrt(cost) < tol, tuple(history))
    return Solved(tuple(x), tuple(r), max_iter, math.sqrt(cost) < tol, tuple(history))
