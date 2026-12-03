"""
Python-specific module: irradiance lens -- a lens for a prescribed irradiance, built point by point (Chaves section 10.3)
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
IRRADIANCE LENS -- a prescribed irradiance on a receiver at a finite distance
===============================================================================
Chaves, Introduction to Nonimaging Optics, 2nd ed., section 10.3, Fig.
10.26-10.30: a lens with a flat bottom O1O2 above a Lambertian emitter E1E2,
its top surface built point by point so that the irradiance on a receiver
R1R2 above it is the one asked for.

**The irradiance as an étendue per unit length.** The light reaching a point
of the receiver fills a cone between two edge rays; its étendue per unit
length is u = 2 cos(gamma) sin(theta) (eq. 10.12), which is
sin(a_max) - sin(a_min) for the cone's arrival angles a from the receiver's
normal. The irradiance is L u (eq. 10.11). So given one edge ray of the cone
and the u asked for there, the other follows: sin(a_min) = sin(a_max) - u.
The shape u_A(x) is scaled to carry the étendue the lens takes from the
emitter, U = 2([E1, O2] - [E2, O2]) (eq. 10.13-10.15).

**The construction** (the left half; the lens is symmetric):

1. At R1 the cone's left edge ray comes from the lens's edge O1. Its right
   edge ray follows from u(R1). The top surface's first portion, O1X1, is the
   Cartesian oval that sends E2's rays (refracted at the flat bottom) to R1,
   between those two directions (Fig. 10.26).
2. Rays from points E4 of the emitter crossing the lens at its edge O1 (two
   refractions there) reach the receiver at R4: each is the left edge ray of
   R4's cone, u(R4) gives its right one, and that ray, met with the tangent
   of the last point built, gives the top's next point, its normal the one
   that sends the ray back to E2 (Fig. 10.27-10.28).
3. Rays from E1 through the points already built do the same, further along
   (Fig. 10.29), until the surface reaches the axis (Fig. 10.30).

The receiver's centre is reached last: the part of it between R_L (where the
right edge ray from the axis lands) and its mirror image R_R is not
controlled (``uncontrolled``).

The extension of the surface from one point to the next is along its tangent
there, a first-order step, as the book's; the steps are as fine as the
emitter is sampled.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

from .nonimaging_geometry import rfnrm
from .sms_chain import RefractedEikonal, SMSPoint, _solve_along

Point = Tuple[float, float]


class IrradianceLensError(ValueError):
    """A prescribed irradiance this construction cannot reach, with the reason."""


def _nrm(v: Point) -> Point:
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _refract(d: Point, normal: Point, n1: float, n2: float) -> Optional[Point]:
    nn = normal if _dot(d, normal) > 0 else (-normal[0], -normal[1])
    c = _dot(d, nn)
    eta = n1 / n2
    k = 1.0 - eta * eta * (1.0 - c * c)
    if k < 0:
        return None
    return _nrm((eta * d[0] + (math.sqrt(k) - eta * c) * nn[0], eta * d[1] + (math.sqrt(k) - eta * c) * nn[1]))


def _trapz(xs: Sequence[float], ys: Sequence[float]) -> float:
    return sum(0.5 * (ys[k] + ys[k + 1]) * (xs[k + 1] - xs[k]) for k in range(len(xs) - 1))


@dataclass(frozen=True)
class IrradianceLens:
    """The designed lens: its outline, the top's points, and what it controls.

    Attributes:
        top: The top surface's points with their normals, from O1 to the axis (the left half).
        path: The glass's outline (a ``CurvedGlass`` path: the top one spline, the bottom straight, split at the axis).
        etendue: U, the étendue the lens takes from the emitter.
        uncontrolled: (x_L, x_R), the receiver's central stretch the construction does not reach.
        n: The lens's index.
    """
    top: Tuple[SMSPoint, ...]
    path: Tuple[dict, ...]
    etendue: float
    uncontrolled: Tuple[float, float]
    n: float

    def glass(self, scene, name: str = "lens", partial_reflect: bool = True):
        """The lens as a ``CurvedGlass`` in ``scene`` (not added to it)."""
        import copy  # noqa: PLC0415
        from ..curved_glass import CurvedGlass  # noqa: PLC0415
        g = CurvedGlass(scene, {"path": copy.deepcopy(list(self.path)), "refIndex": self.n,
                                "partialReflect": bool(partial_reflect)})
        g.name = name
        return g


def design_irradiance_lens(u_shape: Callable[[float], float], emitter: Tuple[Point, Point],
                           receiver: Tuple[Point, Point], o1: Point, n: float = 1.5, steps: int = 400,
                           oval_points: int = 40) -> IrradianceLens:
    """A lens for a prescribed irradiance (Chaves section 10.3, Fig. 10.26-10.30).

    Args:
        u_shape: The irradiance shape along the receiver, a function of x (only its shape counts: it is
            scaled to the étendue, eq. 10.14).
        emitter: (E1, E2), left and right, at one height, emitting up, symmetric about x = 0.
        receiver: (R1, R2), left and right, at one height above the lens, symmetric about x = 0.
        o1: The lens's left edge O1 (its flat bottom runs to O2, O1's mirror image), between them.
        n: The lens's index (in air).
        steps: How finely the emitter, then the built points, are walked.
        oval_points: Points on the first portion, the Cartesian oval O1X1.

    Raises:
        IrradianceLensError: The irradiance asked for is out of reach at some point (no edge ray gives it).
    """
    E1, E2 = (tuple(map(float, emitter[0])), tuple(map(float, emitter[1])))
    R1, R2 = (tuple(map(float, receiver[0])), tuple(map(float, receiver[1])))
    O1 = tuple(map(float, o1))
    O2 = (-O1[0], O1[1])
    yR, yb = R1[1], O1[1]
    if not (E1[1] < yb < yR and abs(E1[0] + E2[0]) < 1e-12 and abs(R1[0] + R2[0]) < 1e-12 and O1[0] < 0):
        raise IrradianceLensError("emitter below the lens's bottom, receiver above it, all symmetric about x = 0, "
                                  "O1 on the left")
    U = 2.0 * (math.dist(E1, O2) - math.dist(E2, O2))       # eq. 10.13's U, the strings to the aperture
    xs = [R1[0] + (R2[0] - R1[0]) * k / 400 for k in range(401)]
    ua = [float(u_shape(x)) for x in xs]
    if any(v < 0 for v in ua):
        raise IrradianceLensError("the irradiance shape must not be negative")
    scale = U / _trapz(xs, ua)

    def u(x: float) -> float:
        return scale * float(u_shape(x))

    from ...core.glass_curves import SplineCurve  # noqa: PLC0415
    bottom = SplineCurve([O1, O2], [(1.0, 0.0), (1.0, 0.0)], 0.0, 1.0)
    eik = {E: RefractedEikonal(bottom, ("point", E), 1.0, n, side=1.0) for E in (E1, E2)}

    def inside(E: Point, X: Point) -> Point:
        """The direction inside the lens at X of E's ray through the flat bottom."""
        return eik[E](X)[1]

    def right_ray(R: Point, left: Point) -> Point:
        """The cone's other edge ray at R, given its left one (eq. 10.12): sin(a_min) = sin(a_max) - u."""
        s = left[0] - u(R[0])                                # a from the receiver's normal (0, 1): sin a = d_x
        if not -1.0 < s < 1.0:
            raise IrradianceLensError(f"at x = {R[0]:.6g} the irradiance asked for is out of reach of the edge "
                                      f"rays (sin a would be {s:.4g})")
        return (s, math.sqrt(1.0 - s * s))

    def to_receiver(X: Point, d: Point) -> Point:
        t = (yR - X[1]) / d[1]
        return (X[0] + t * d[0], yR)

    # 1. the Cartesian oval O1X1: E2's rays to R1, between the ray from O1 and the cone's other edge
    left_at_r1 = _nrm((R1[0] - O1[0], R1[1] - O1[1]))
    right_at_r1 = right_ray(R1, left_at_r1)
    whole = left_at_r1[0] - _nrm((R1[0] - O2[0], R1[1] - O2[1]))[0]   # the étendue per length the whole lens gives R1
    if u(R1[0]) > whole:
        raise IrradianceLensError(f"at the receiver's edge R1 the irradiance asked for needs an étendue per unit "
                                  f"length of {u(R1[0]):.4g}, more than the whole lens O1O2 gives it ({whole:.4g}): "
                                  f"a smaller emitter, a wider lens, or a wider or nearer receiver")
    S = math.dist(E2, O1) + math.dist(O1, R1)
    a0, a1 = math.atan2(left_at_r1[0], left_at_r1[1]), math.atan2(right_at_r1[0], right_at_r1[1])
    top: List[SMSPoint] = []
    for k in range(oval_points):
        a = a0 + (a1 - a0) * k / (oval_points - 1)
        v = (math.sin(a), math.cos(a))                       # arriving at R1
        back = (-v[0], -v[1])
        if k == 0:
            X = O1
        else:
            reach = (R1[1] - yb) / -back[1] * (1.0 - 1e-9)   # the glass ends at the flat bottom
            t = _solve_along(R1, back, 1.0, lambda P: eik[E2](P)[0], S, reach)
            if t is None:
                raise IrradianceLensError("the first portion of the top (the oval O1X1) has no solution")
            X = (R1[0] + t * back[0], R1[1] + t * back[1])
        d_in = _nrm((X[0] - E2[0], X[1] - E2[1])) if k == 0 else inside(E2, X)
        if k == 0:
            d_in = _refract(d_in, (0.0, 1.0), 1.0, n)
        top.append(SMSPoint(X, _nrm(rfnrm(d_in, v, n, 1.0))))

    def extend(R: Point, left: Point) -> Optional[bool]:
        """From the receiver point R and its left edge ray: the right edge ray, met with the tangent of the
        last point, gives the next point. False when it would pass the axis (the surface is done); None when
        it gives no new point beyond the last (that ray is skipped)."""
        right = right_ray(R, left)
        P, N = top[-1]
        # the line R - s right, met with the tangent line through P (normal N): (R - s right - P).N = 0
        den = _dot(right, N)
        if abs(den) < 1e-15:
            return None
        s = _dot((R[0] - P[0], R[1] - P[1]), N) / den
        X = (R[0] - s * right[0], R[1] - s * right[1])
        if X[0] >= 0.0:
            return False
        if X[0] <= P[0] + 1e-12:
            return None
        top.append(SMSPoint(X, _nrm(rfnrm(inside(E2, X), right, n, 1.0))))
        return True

    # 2. rays from the emitter through the edge O1, E4 from E2 to E1
    n_o1 = top[0].n
    for k in range(1, steps + 1):
        f = k / steps
        E4 = (E2[0] + f * (E1[0] - E2[0]), E2[1])
        d = _refract(_nrm((O1[0] - E4[0], O1[1] - E4[1])), (0.0, 1.0), 1.0, n)
        out = _refract(d, n_o1, n, 1.0) if d is not None else None
        if out is None or out[1] <= 0:
            continue
        if extend(to_receiver(O1, out), out) is False:
            break
    # 3. rays from E1 through the points built, further along
    k = 1
    reached = None
    while k < len(top):
        X, N = top[k]
        out = _refract(inside(E1, X), N, n, 1.0)
        k += 1
        if out is None or out[1] <= 0:
            continue
        R = to_receiver(X, out)
        step = extend(R, out)
        if step is False:
            reached = R
            break
        if step:
            reached = R
    x_l = reached[0] if reached is not None else R1[0]
    # the outline: the top from O1 through the axis to O2 (its mirror half), the flat bottom back
    left = [q for q in top if q.p[0] < -1e-9]
    axis_pt = SMSPoint((0.0, top[-1].p[1]), (0.0, 1.0)) if top[-1].p[0] < -1e-9 else top[-1]
    surface = left + [axis_pt] + [SMSPoint((-q.p[0], q.p[1]), (-q.n[0], q.n[1])) for q in reversed(left)]
    # The flat bottom is split at the axis: a glass of two vertices (one spline edge and its chord) traces,
    # but the SVG renderer draws only a path of three or more (KW-CORE-05).
    vertices = [q.p for q in surface] + [(0.0, top[0].p[1])]
    from .sms_chain import spline_outline  # noqa: PLC0415
    path = spline_outline(vertices, [left + [axis_pt]], axis_x=0.0)
    return IrradianceLens(tuple(left + [axis_pt]), tuple(path), U, (x_l, -x_l), n)


__all__ = ["IrradianceLens", "IrradianceLensError", "design_irradiance_lens"]
