"""
Python-specific module: SMS irradiance lens (a lens that lights a target evenly from a small source)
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
SMS IRRADIANCE LENS -- a small source lights a wide target evenly
===============================================================================
An RR lens (Chaves, Introduction to Nonimaging Optics, ch. 9) sends the edges
of a source to the edges of a receiver. It so needs as much étendue towards
the receiver as the source gives, which fixes the lens's width: some 4 mm for
a 2 mm source and a target of 200 mm 200 mm away. A wider lens sends each
point of the target the light of a part of itself only. Which part is then
the design's choice, and with it how much light each point gets: the two
wavefronts the lens must make from the source's two edges are *prescribed* by
the irradiance (section 10.2), and the lens is the thin-edge SMS lens (section
9.3, `thin_edge`) between the source's edges and those.

**The wavefronts.** The target point t is lit from the stretch [L(t), R(t)] of
the aperture, the line between the lens's edges. Its irradiance is
proportional to sin(L to t) - sin(R to t), angles from the target's normal, and
for an even one that is the same at every t: U / W, U the étendue the source
sends through the aperture (Hottel's strings), W the target's width. The
stretch moves across the aperture with t: its middle is at k t, until its end
meets the lens's edge, at ``edge_share`` of the target's half-width; from there
on that end stays. So the light through each place of the lens goes to its own
part of the target, the right side of the lens to the right. The rays from L(t)
to t come from one edge of the source, those from R(t) from the other.

**A revolved one** is even too: the light within an angle a of a Lambertian
disk is as sin a in 2D, and as its square in 3D; the place it goes to on the
target is as sin a, and the area within it as the square.
===============================================================================
"""

from __future__ import annotations

import bisect
import math
from functools import lru_cache
from typing import Any, ClassVar, Dict, List, Optional, Tuple

from .base_prism import BasePrism
from .sms_adjust import Front
from .sms_chain import SMSPoint, Target
from .thin_edge import ThinEdgeError, ThinEdgeLens, design_thin_edge_lens, path_difference

Point = Tuple[float, float]

#: Target points the wavefronts are worked out at.
_POINTS = 400
#: The most points of a surface kept, each side of the axis.
_KEPT = 60


class _Rays(Target):
    """The rays from places x of the line y = ``h`` to places t(x) of the line ``h + g``, t growing with x
    and straight between the pairs given: the wavefront they are normal to, as an SMS step's target."""

    n = 1.0

    def __init__(self, pairs: List[Point], h: float, g: float) -> None:
        self.x, self.t = [p[0] for p in pairs], [p[1] for p in pairs]
        self.h, self.g = h, g
        self.s = [0.0]                                    # the path gained along the line: the integral of sin dx
        for k in range(1, len(pairs)):
            self.s.append(self.s[-1] + self._gain(k - 1, self.x[k]))

    def _gain(self, k: int, x: float) -> float:
        q0, q1 = self.t[k] - self.x[k], self.t[k + 1] - self.x[k + 1]
        b = (q1 - q0) / (self.x[k + 1] - self.x[k])
        q = q0 + b * (x - self.x[k])
        # integral of q / hypot(q, g) dx: (hypot(q) - hypot(q0)) / b, written to hold for b = 0
        return (q + q0) / (math.hypot(q, self.g) + math.hypot(q0, self.g)) * (x - self.x[k])

    def _foot(self, P: Point) -> Tuple[int, float]:
        lam = (P[1] - self.h) / self.g

        class At:
            def __len__(_) -> int:  # noqa: N805
                return len(self.x)

            def __getitem__(_, k: int) -> float:  # noqa: N805
                return self.x[k] + lam * (self.t[k] - self.x[k])
        at = At()
        k = min(max(bisect.bisect_right(at, P[0]) - 1, 0), len(self.x) - 2)
        a, b = at[k], at[k + 1]
        return k, self.x[k] + (P[0] - a) / (b - a) * (self.x[k + 1] - self.x[k])

    def _at(self, P: Point) -> Tuple[int, float, Point]:
        k, x = self._foot(P)
        t = self.t[k] + (x - self.x[k]) / (self.x[k + 1] - self.x[k]) * (self.t[k + 1] - self.t[k])
        m = math.hypot(t - x, self.g)
        return k, x, ((t - x) / m, self.g / m)

    def path(self, P: Point) -> float:
        k, x, d = self._at(P)
        return -(self.s[k] + self._gain(k, x) + (P[1] - self.h) / d[1])

    def direction(self, P: Point) -> Point:
        return self._at(P)[2]

    def solve(self, F: Point, v: Point, n1: float, S: float) -> Point:
        r = 0.0                                          # n1 r + path grows with r, for n1 > 1: Newton's steps
        for _ in range(60):
            P = (F[0] + r * v[0], F[1] + r * v[1])
            off, d = n1 * r + self.path(P) - S, self.direction(P)
            step = off / (n1 - (v[0] * d[0] + v[1] * d[1]))
            r -= step
            if abs(step) < 1e-13 * self.g:
                break
        if not r > 0.0:
            raise ValueError("no point of the ray has the optical path S")
        return (F[0] + r * v[0], F[1] + r * v[1])


class _Mirrored(Target):
    """Another's mirror image about x = 0."""

    n = 1.0

    def __init__(self, of: Target) -> None:
        self.of = of

    def path(self, P: Point) -> float:
        return self.of.path((-P[0], P[1]))

    def direction(self, P: Point) -> Point:
        d = self.of.direction((-P[0], P[1]))
        return (-d[0], d[1])

    def solve(self, F: Point, v: Point, n1: float, S: float) -> Point:
        P = self.of.solve((-F[0], F[1]), (-v[0], v[1]), n1, S)
        return (-P[0], P[1])


def _sine(x: float, t: float, g: float) -> float:
    return (t - x) / math.hypot(t - x, g)


def _from(t: float, s: float, g: float) -> float:
    """The place on the aperture whose ray meets the target at t with sine s."""
    if not -1.0 < s < 1.0:
        raise ValueError("the target asks for more light than any angle gives")
    return t - g * s / math.sqrt(1.0 - s * s)


def _wavefront(u: float, half: float, reach: float, joins: float, h: float, g: float) -> _Rays:
    """The wavefront of the rays from L(t) to t. ``joins``: the t at which R(t) meets the edge."""
    start = _from(joins, _sine(half, joins, g) + u, g)
    k = 0.5 * (start + half) / joins

    def left(t: float) -> float:
        if t >= joins:
            return _from(t, _sine(half, t, g) + u, g)
        lo, hi = 0.0, 4.0 * half                           # a stretch about k t
        for _ in range(70):
            a = 0.5 * (lo + hi)
            lo, hi = (a, hi) if _sine(k * t - a, t, g) - _sine(k * t + a, t, g) < u else (lo, a)
        return k * t - 0.5 * (lo + hi)

    pairs: List[Point] = []
    for i in range(_POINTS + 1):
        t = -joins + (reach + joins) * i / _POINTS
        x = left(t) if i else -half
        if not pairs or x > pairs[-1][0] + 1e-9 * half:
            pairs.append((x, t))
    if not pairs[-1][0] < half:
        raise ValueError("the light for the target's edge takes the whole lens: a wider lens, or a smaller source")
    return _Rays([(-2.0 * half, -joins - 1e-3 * reach), *pairs, (half, reach), (2.0 * half, reach + 1e-9)], h, g)


@lru_cache(maxsize=32)
def design_sms_irradiance_lens(source_width: float, receiver_width: float, receiver_distance: float, diameter: float,
                               rim_height: float, n: float = 1.5, edge_share: float = 0.97) -> ThinEdgeLens:
    """The lens, its source centred at the origin and shining up. Arguments: `SMSIrradianceLens`'s.

    Raises:
        ValueError: A size out of range, or no lens for these.
    """
    for name, value in (("source_width", source_width), ("receiver_width", receiver_width), ("diameter", diameter),
                        ("rim_height", rim_height)):
        if not value > 0.0:
            raise ValueError(f"{name} must be positive, got {value!r}")
    if not receiver_distance > rim_height:
        raise ValueError(f"the receiver must be beyond the lens: receiver_distance {receiver_distance!r}, rim_height {rim_height!r}")
    if not source_width < diameter < receiver_width:
        raise ValueError(f"the lens is wider than the source and narrower than the receiver, got {source_width!r}, {diameter!r}, "
                         f"{receiver_width!r}")
    if not 0.5 <= edge_share < 1.0:
        raise ValueError(f"edge_share is from 0.5 to below 1, got {edge_share!r}")
    if not n > 1.0:
        raise ValueError(f"n must be above 1, got {n!r}")
    e, half, reach, g = 0.5 * source_width, 0.5 * diameter, 0.5 * receiver_width, receiver_distance - rim_height
    X = (half, rim_height)
    E1, E2 = Front.point((-e, 0.0)), Front.point((e, 0.0))
    etendue = 2.0 * (math.hypot(half + e, rim_height) - math.hypot(half - e, rim_height))

    def outputs(u: float) -> Tuple[Front, Front]:
        rays = _wavefront(u, half, reach, edge_share * reach, rim_height, g)
        return Front.wavefront(_Mirrored(rays)), Front.wavefront(rays)

    def miss(u: float) -> float:
        return path_difference(X, E1, E2, *outputs(u))

    try:
        lo, hi = 0.9 * etendue / receiver_width, 1.1 * etendue / receiver_width
        below = miss(lo) > 0.0
        if (miss(hi) > 0.0) == below:
            raise ValueError("no even light fits the source's étendue")
        for _ in range(50):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if (miss(mid) > 0.0) == below else (lo, mid)
        r1, r2 = outputs(0.5 * (lo + hi))
        joins = edge_share * reach
        dirs = tuple((s, math.sqrt(1.0 - s * s)) for s in (_sine(half, joins, g), _sine(half, reach, g)))
        return design_thin_edge_lens(E1, E2, r1, r2, n, half, edge_y=rim_height, out_dirs=dirs, delta=0.006 * half, seeds=3,
                                     max_steps=3000)
    except (ThinEdgeError, ValueError) as exc:
        raise ValueError("no lens of these sizes can bend the light so. Try another rim_height, or a smaller edge_share") from exc


def _thinned(points: List[SMSPoint]) -> List[SMSPoint]:
    """Some of a half surface's points, from its edge to the axis: those not too near the one before."""
    length = sum(math.dist(a.p, b.p) for a, b in zip(points, points[1:]))
    out = [points[0]]
    for q in points[1:]:
        if math.dist(q.p, out[-1].p) >= length / _KEPT:
            out.append(q)
    return out


class SMSIrradianceLens(BasePrism):
    """A lens that lights a wide target evenly from a small flat source, such as an LED: two faces designed
    together (SMS) to make the wavefronts that light it so (Chaves 9.3 and 10.2).

    The source's middle is the origin and it shines up; the target is above, facing it. Nothing of the
    source's light beside the lens is taken account of.

    Args:
        scene: The scene it belongs to.
        source_width: The source's width.
        receiver_width: The target's width.
        receiver_distance: How far the target is from the source.
        diameter: The lens's width, from edge to edge.
        rim_height: How far above the source its edges are. Nearer, it takes more of the light, and bends it more.
        n: Its refractive index.
        edge_share: The part of the target, from the middle out, lit by a stretch of the lens that moves; the
            rest is lit past the lens's edge.
        name: Its name.

    Attributes:
        etendue: The étendue the lens takes, of the source's 2 x its width.

    Raises:
        ValueError: A size out of range, or no lens for these.
    """

    _edge_roles: ClassVar[List[Tuple[str, str]]] = []
    _vertex_roles: ClassVar[List[Tuple[str, str]]] = []
    _apex_vertex_index: ClassVar[Optional[int]] = None
    _supports_refinement: ClassVar[bool] = False
    type = 'SMSIrradianceLens'
    axis_x = 0.0

    def __init__(self, scene: Any, source_width: float, receiver_width: float, receiver_distance: float, diameter: float,
                 rim_height: float, n: float = 1.5, edge_share: float = 0.97, name: Optional[str] = None) -> None:
        from ...core.scene_objs.glass.glass import Glass  # noqa: PLC0415
        from ..roles import Mechanism, Role  # noqa: PLC0415
        from .sms_chain import SurfaceLabel, label_sms_edges, spline_outline  # noqa: PLC0415
        self.source_width, self.receiver_width, self.receiver_distance = source_width, receiver_width, receiver_distance
        self.diameter, self.rim_height, self.edge_share = diameter, rim_height, edge_share
        self.design = design_sms_irradiance_lens(float(source_width), float(receiver_width), float(receiver_distance),
                                                 float(diameter), float(rim_height), float(n), float(edge_share))
        self.etendue = self.design.etendue
        surfaces = []
        for points in (self.design.top, self.design.bottom):          # the one facing the source, then the other
            half = _thinned([q for q in points if q.p[0] > 1e-6 * diameter][::-1])
            surfaces.append([SMSPoint((-q.p[0], q.p[1]), (-q.n[0], q.n[1])) for q in half] + half[::-1])
        entrance, leaving = surfaces
        vertices = [q.p for q in entrance] + [q.p for q in leaving[1:-1]][::-1]
        Glass.__init__(self, scene, json_obj=None)
        self.size, self._position, self._rotation, self._anchor = 0.0, (0.0, 0.0), 0.0, 'centroid'
        self.refIndex = n
        self.path = spline_outline(vertices, [entrance, leaving])
        corners: List[Tuple[float, float]] = [(v['x'], v['y']) for v in self.path]
        (self._functional_labels, self._edge_role_tags, self._edge_mechanisms) = label_sms_edges(corners, [
            SurfaceLabel("N", "N surface (facing the source)", Role.ENTRANCE, Mechanism.REFRACT, [q.p for q in entrance]),
            SurfaceLabel("X", "X surface (facing the target)", Role.EXIT, Mechanism.REFRACT, [q.p for q in leaving]),
        ], rim=SurfaceLabel("RIM", "Rim", None, Mechanism.REFRACT, []))
        self._vertex_labels: Dict[int, Tuple[str, str]] = {i: (str(i), f"Vertex {i}") for i in range(len(corners))}
        self.auto_label_cardinal()
        if name is not None:
            self.name = name

    def places(self) -> Dict[str, Any]:
        """Its ``source``, the middles of its faces (``front`` towards the source, ``back``) and its ``receiver``, the light
        going from one to the other (`optical_elements.places`)."""
        from ..places import Place  # noqa: PLC0415
        up = (0.0, 1.0)
        return {"source": Place((0.0, 0.0), up, self.source_width), "front": Place((0.0, self.height_of("N")), up, self.diameter),
                "back": Place((0.0, self.height_of("X")), up, self.diameter),
                "receiver": Place((0.0, self.receiver_distance), up, self.receiver_width)}

    @property
    def light_taken(self) -> float:
        """The part of the source's light that meets the lens: its étendue over the source's, 2 x its width."""
        return self.etendue / (2.0 * self.source_width)

    @property
    def thickness(self) -> float:
        """How thick it is in the middle."""
        return self.height_of("X") - self.height_of("N")

    def height_of(self, face: str) -> float:
        """How far above the source a face's middle is: ``"N"`` (facing it) or ``"X"``."""
        points = self.design.top if face == "N" else self.design.bottom
        return min(points, key=lambda q: abs(q.p[0])).p[1]


__all__ = ["SMSIrradianceLens", "design_sms_irradiance_lens"]
