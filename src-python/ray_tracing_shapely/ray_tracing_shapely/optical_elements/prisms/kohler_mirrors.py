"""
Python-specific module: kohler_mirrors -- Köhler channels on two mirrors, the source at infinity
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
KÖHLER MIRRORS -- the XX made an integrator (Chaves 12.3, Fig. 12.27-12.29)
===============================================================================
An XX concentrator (`xx_concentrator`) focuses each direction of the sun
onto one place of its receiver. Its two mirrors can be replaced by Köhler
channels (Fig. 12.28): each direction inside the acceptance then lights the
whole receiver, and the pattern keeps its shape as the sun moves inside it.

**The source at infinity** (Figs. 12.14-12.16, 12.24). The light comes from
the directions within +-theta of the axis, not from a segment, and the
étendue of a stretch P1P2 is the integral over those directions of its
projected width (`etendue_of_directions`): 2 (P21 - P11) sin(theta) for a
symmetric beam, as the book writes it, whatever the stretch's tilt. With
obstacles (the secondary, above the primary) each direction's shadow on the
stretch is taken out, and the integral is taken piecewise between the
directions where a shadow's edge passes an end of the stretch.

**The channels** (`march_mirror_channels`). The ends of each channel are on
the XX's own mirrors: P1P2 on the primary, Q1Q2 on the secondary, two
unknowns per channel fixed by U1 = U2 = U3 (eq. 12.6):

- U1 the beam's étendue across P1P2 (`etendue_of_directions`);
- U2 the strings from P1P2 to Q1Q2, in air;
- U3 the strings from Q1Q2 to the receiver R1R2.

The strings hold while nothing stands between the stretches. Between the
mirrors only the receiver can (it faces up between them): a channel whose
strings it would cut is not built, and the march stops there.

The march starts at the rims and goes inward. The centre of the primary is
in the secondary's shadow (most of it, on an XX), and the light is at the
rim: from the axis outward, the first channels would be dark and the last
lit stretch left as it was. The stretch the march does not reach, about the
axis, keeps the XX's mirrors.

**The lenticulations are conics.** The primary's images the sun's middle
direction (the axis) onto Q, the middle of Q1Q2: a parabola with its focus
at Q and its axis along the axis, through P1. The secondary's images P, the
middle of P1P2, onto R, the receiver's middle: an ellipse with foci P and R,
through Q1. Each is a `ConicMirror`, intersected exactly. A parabola ends
where the axis's direction through P2 meets it, an ellipse on the ray from P
through Q2. The next lenticulation starts at P2 or Q2, so each junction is a
step: along the axis on the primary (seen edge-on by the sun's middle
direction), along P's ray on the secondary. Each channel reports its steps.

**What it gives** (`KohlerXX`): the XX's mirrors, as lists of parts. Its
shadow is the secondary's (`shadow`, as `XXConcentrator.shadow`), and each
channel's lit share of its U1 is reported.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ...core.scene_objs.base_scene_obj import BaseSceneObj
from .kohler import KohlerError, _newton, strings

Point = Tuple[float, float]
Segment = Tuple[Point, Point]

_GAUSS = np.polynomial.legendre.leggauss(24)


def _sub(a: Point, b: Point) -> Point:
    return (a[0] - b[0], a[1] - b[1])


def _mid(a: Point, b: Point) -> Point:
    return (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))


def _cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _pt(p: Sequence[float]) -> Point:
    return (float(p[0]), float(p[1]))


# --- the étendue of a beam at infinity ------------------------------------------------------------

def _direction(axis: Point, phi: float) -> Point:
    """``axis`` turned counter-clockwise by ``phi``."""
    c, s = math.cos(phi), math.sin(phi)
    return (c * axis[0] - s * axis[1], s * axis[0] + c * axis[1])


def _angle_of(axis: Point, d: Point) -> float:
    return math.atan2(_cross(axis, d), axis[0] * d[0] + axis[1] * d[1])


def _shaded(P1: Point, P2: Point, d: Point, obstacles: Sequence[Sequence[Point]]) -> float:
    """The share of P1P2 that light travelling along ``d`` meets only past an obstacle: the union of
    the obstacles' edges' shadows along ``d`` on the stretch."""
    v = _sub(P2, P1)
    den = _cross(v, d)
    if abs(den) < 1e-300:
        return 0.0
    intervals = []
    for ob in obstacles:
        for A, B in zip(ob[:-1], ob[1:]):
            ends = []
            for X in (A, B):
                w = _sub(X, P1)
                t = _cross(w, d) / den                     # where X's line along d crosses P1P2's line
                s = _cross(v, w) / den                     # X = P1 + t v + s d: s < 0, X is upstream
                ends.append((t, s))
            (ta, sa), (tb, sb) = ends
            if sa >= 0.0 and sb >= 0.0:
                continue
            if sa >= 0.0 or sb >= 0.0:                     # the edge crosses the stretch's line: clip it
                f = sa / (sa - sb)
                tc = ta + f * (tb - ta)
                ta, tb = (tc, tb) if sa >= 0.0 else (ta, tc)
            lo, hi = max(min(ta, tb), 0.0), min(max(ta, tb), 1.0)
            if hi > lo:
                intervals.append((lo, hi))
    if not intervals:
        return 0.0
    intervals.sort()
    total, (lo, hi) = 0.0, intervals[0]
    for a, b in intervals[1:]:
        if a > hi:
            total += hi - lo
            lo, hi = a, b
        else:
            hi = max(hi, b)
    return total + hi - lo


def etendue_of_directions(segment: Segment, theta1_deg: float, theta2_deg: float, n: float = 1.0, *,
                          axis: Point = (0.0, -1.0), obstacles: Sequence[Sequence[Sequence[float]]] = ()) -> float:
    """The étendue of the light from the directions between theta1 and theta2 that crosses ``segment``
    (Chaves Figs. 12.14-12.16, 12.24): the integral over the directions of its projected width,

        U = n integral |(P2 - P1) x d(phi)| dphi,

    d(phi) ``axis`` (the direction of travel at phi = 0) turned counter-clockwise by phi. Across a
    stretch perpendicular to ``axis`` it is n |P1P2| (sin theta2 - sin theta1); a beam of +-theta
    across any stretch gives 2 n |projected width| sin theta (the book's 2 (P21 - P11) sin theta).
    The strings (`kohler.strings`) are the same thing for a source at a finite distance.

    Args:
        segment: P1P2, the stretch the light crosses.
        theta1_deg, theta2_deg: The beam's directions, theta1 < theta2, within 90 degrees of ``axis``.
        n: The index the light travels in.
        axis: The direction of travel at 0 degrees; by default straight down, the sun overhead.
        obstacles: Opaque polylines (each a list of points) the light meets before the stretch: each
            direction's shadow is taken out, integrated piecewise between the directions where a
            shadow's edge passes an end of the stretch (exact to the quadrature's 24 points a piece).

    Raises:
        ValueError: theta1 >= theta2, or a direction 90 degrees or more from the axis.
    """
    t1, t2 = float(theta1_deg), float(theta2_deg)
    if not t1 < t2:
        raise ValueError(f"theta1 < theta2, got {t1} and {t2}")
    if max(abs(t1), abs(t2)) >= 90.0:
        raise ValueError("the beam's directions are within 90 degrees of its axis")
    m = math.hypot(*axis)
    ax = (axis[0] / m, axis[1] / m)
    P1, P2 = _pt(segment[0]), _pt(segment[1])
    v = _sub(P2, P1)
    a, b = math.radians(t1), math.radians(t2)
    # (P2 - P1) x d(phi) = A cos(phi) + B sin(phi): its zeros split the range
    A, B = _cross(v, ax), _cross(v, (-ax[1], ax[0]))
    breaks = {a, b}
    if A or B:
        z = math.atan2(-A, B)
        for k in range(-2, 3):
            if a < z + k * math.pi < b:
                breaks.add(z + k * math.pi)
    obs = [[_pt(p) for p in ob] for ob in obstacles]
    if not obs:
        bs = sorted(breaks)
        return float(n) * sum(abs(A * (math.sin(y) - math.sin(x)) - B * (math.cos(y) - math.cos(x)))
                              for x, y in zip(bs[:-1], bs[1:]))
    for ob in obs:
        for X in ob:
            for E in (P1, P2):
                if math.dist(X, E) > 0.0:
                    phi = _angle_of(ax, (E[0] - X[0], E[1] - X[1]))
                    if a < phi < b:
                        breaks.add(phi)
    bs = sorted(breaks)
    nodes, weights = _GAUSS
    total = 0.0
    for x, y in zip(bs[:-1], bs[1:]):
        h, c = 0.5 * (y - x), 0.5 * (y + x)
        for t, w in zip(nodes, weights):
            phi = c + h * t
            d = _direction(ax, phi)
            total += w * h * abs(_cross(v, d)) * (1.0 - _shaded(P1, P2, d, obs))
    return float(n) * total


# --- the conic lenticulations ---------------------------------------------------------------------

@dataclass(frozen=True)
class ConicPart:
    """A lenticulation as a `ConicMirror`'s arguments: the vertex, the unit axis (into the conic),
    Optiland's radius and conic constant, and the extent along s (the axis turned 90 degrees
    counter-clockwise); ``ends`` its first and last points."""
    vertex: Point
    axis: Point
    radius: float
    conic: float
    extent: Tuple[float, float]
    ends: Tuple[Point, Point]

    def local(self, p: Point) -> Tuple[float, float]:
        """(s, z) of a point in the part's frame."""
        w = _sub(p, self.vertex)
        s_axis = (-self.axis[1], self.axis[0])
        return (w[0] * s_axis[0] + w[1] * s_axis[1], w[0] * self.axis[0] + w[1] * self.axis[1])

    def point(self, s: float) -> Point:
        from ..mirrors.conic import conic_sag  # noqa: PLC0415
        z = conic_sag(s, self.radius, self.conic)
        s_axis = (-self.axis[1], self.axis[0])
        return (self.vertex[0] + s * s_axis[0] + z * self.axis[0], self.vertex[1] + s * s_axis[1] + z * self.axis[1])

    def mirror(self, line_x: float) -> "ConicPart":
        """The part's mirror image across the vertical line x = line_x."""
        def m(p: Point) -> Point:
            return (2.0 * line_x - p[0], p[1])
        return ConicPart(m(self.vertex), (-self.axis[0], self.axis[1]), self.radius, self.conic,
                         (-self.extent[1], -self.extent[0]), (m(self.ends[0]), m(self.ends[1])))

    def as_mirror(self, scene: Any, name: str) -> Any:
        from ..mirrors.conic import ConicMirror  # noqa: PLC0415
        from ..roles import Role  # noqa: PLC0415
        return ConicMirror(scene, self.vertex, self.axis, self.radius, self.conic, extent=self.extent, name=name,
                           role=Role.WALL)


def _part(vertex: Point, axis: Point, radius: float, conic: float, A: Point, B: Point) -> ConicPart:
    probe = ConicPart(vertex, axis, radius, conic, (0.0, 0.0), (A, B))
    sa, sb = probe.local(A)[0], probe.local(B)[0]
    lo, hi = min(sa, sb), max(sa, sb)
    return ConicPart(vertex, axis, radius, conic, (lo, hi), (A, B))


def parabola_part(focus: Point, through: Point, x_end: float) -> ConicPart:
    """The parabola with ``focus`` and its axis vertical, opening up, through ``through``: the
    primary's lenticulation, which sends light coming straight down to the focus. It ends at
    x = ``x_end`` (where the sun's middle direction through the next junction meets it).

    Raises:
        KohlerError: ``through`` is not below the focus.
    """
    f = 0.5 * (math.dist(through, focus) - through[1] + focus[1])
    if not f > 0.0 or through[1] >= focus[1]:
        raise KohlerError(f"a primary lenticulation through {through} cannot focus onto {focus} from below")
    vertex = (focus[0], focus[1] - f)
    end = (x_end, vertex[1] + (x_end - focus[0]) ** 2 / (4.0 * f))
    return _part(vertex, (0.0, 1.0), 2.0 * f, -1.0, through, end)


def ellipse_part(f1: Point, f2: Point, through: Point, toward: Point) -> ConicPart:
    """The ellipse with foci ``f1`` and ``f2`` through ``through``: the secondary's lenticulation,
    which images f1 onto f2. It ends where the ray from f1 through ``toward`` meets it. Of its four
    vertices the frame is the one whose half holds the arc farthest from that half's edge (the
    single-valued part `ConicMirror` takes).

    Raises:
        KohlerError: The arc does not fit in any vertex's half.
    """
    a = 0.5 * (math.dist(through, f1) + math.dist(through, f2))
    c = 0.5 * math.dist(f1, f2)
    b = math.sqrt(a * a - c * c)
    u = ((f2[0] - f1[0]) / (2 * c), (f2[1] - f1[1]) / (2 * c)) if c > 0 else (1.0, 0.0)
    nrm = (-u[1], u[0])
    M = _mid(f1, f2)
    ray = (toward[0] - f1[0], toward[1] - f1[1])
    r = math.hypot(*ray)
    ray = (ray[0] / r, ray[1] / r)
    D = _sub(f1, f2)
    t = (4 * a * a - (D[0] ** 2 + D[1] ** 2)) / (2 * (ray[0] * D[0] + ray[1] * D[1]) + 4 * a)
    end = (f1[0] + t * ray[0], f1[1] + t * ray[1])
    arc = [through, _mid(through, end), end]
    best: Optional[Tuple[float, ConicPart]] = None
    for along, across, w in ((a, b, u), (b, a, nrm)):
        for sign in (1.0, -1.0):
            vertex = (M[0] + sign * along * w[0], M[1] + sign * along * w[1])
            axis = (-sign * w[0], -sign * w[1])
            part = ConicPart(vertex, axis, across * across / along, across * across / (along * along) - 1.0,
                             (0.0, 0.0), (through, end))
            loc = [part.local(p) for p in arc]
            if any(z > along for _, z in loc):
                continue
            worst = max(abs(s) for s, _ in loc) / across
            if best is None or worst < best[0]:
                best = (worst, part)
    if best is None or best[0] > 1.0 - 1e-9:
        raise KohlerError(f"the ellipse through {through} with foci {f1} and {f2} has no vertex half that holds the arc")
    p = best[1]
    return _part(p.vertex, p.axis, p.radius, p.conic, through, end)


# --- the channels ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class MirrorChannel:
    """One channel on the two mirrors: its ends (P on the primary, Q on the secondary, marched from
    the rim: P1 and Q1 the outer ends), U1 to U3 and the residual, the two lenticulations, and the
    steps: ``step_primary`` how far the parabola at P2's x lies above P2, ``step_secondary`` how far
    along P's ray the ellipse ends past Q2."""
    p1: Point
    p2: Point
    q1: Point
    q2: Point
    u1: float
    u2: float
    u3: float
    residual: float
    primary: ConicPart
    secondary: ConicPart
    step_primary: float
    step_secondary: float

    @property
    def etendue(self) -> float:
        return self.u1

    def as_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["etendue"] = self.etendue
        return out


@dataclass(frozen=True)
class MirrorMarch:
    """The channels from the rim inward, why the march stopped (``rim``-to-``axis``, ``min_share``,
    ``receiver``, ``no_root``, ``max_channels``) and the étendue the channels take."""
    channels: Tuple[MirrorChannel, ...]
    stopped: str
    detail: str
    etendue: float


def _segments_cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    d1, d2 = _cross(_sub(b, a), _sub(c, a)), _cross(_sub(b, a), _sub(d, a))
    d3, d4 = _cross(_sub(d, c), _sub(a, c)), _cross(_sub(d, c), _sub(b, c))
    return d1 * d2 < 0.0 and d3 * d4 < 0.0


def _hidden(Ps: Segment, Qs: Segment, receiver: Segment) -> bool:
    """Whether the receiver cuts one of the strings between P1P2 and Q1Q2."""
    return any(_segments_cross(P, Q, *receiver) for P in Ps for Q in Qs)


def _mirror_equations(z: np.ndarray, c1: Any, c2: Any, P1: Point, Q1: Point, theta_deg: float,
                      receiver: Segment) -> Tuple[np.ndarray, Tuple[float, float, float]]:
    P2, Q2 = _pt(c1.point(float(z[0]))), _pt(c2.point(float(z[1])))
    U1 = 2.0 * (P1[0] - P2[0]) * math.sin(math.radians(theta_deg))    # +-theta: 2 (P11 - P21) sin(theta)
    U2 = abs(strings((P1, P2), (Q1, Q2)))
    U3 = abs(strings((Q1, Q2), receiver))
    return np.array([U1 - U2, U2 - U3]), (U1, U2, U3)


def _channel(P1: Point, P2: Point, Q1: Point, Q2: Point, theta_deg: float, receiver: Segment) -> MirrorChannel:
    U1 = etendue_of_directions((P2, P1), -theta_deg, theta_deg)
    U2 = abs(strings((P1, P2), (Q1, Q2)))
    U3 = abs(strings((Q1, Q2), receiver))
    Q, P, R = _mid(Q1, Q2), _mid(P1, P2), _mid(*receiver)
    try:
        prim = parabola_part(Q, P1, P2[0])
        sec = ellipse_part(P, R, Q1, Q2)
    except (KohlerError, ValueError) as exc:
        raise KohlerError(f"a lenticulation cannot be built ({exc})") from exc
    step_p = prim.ends[1][1] - P2[1]
    step_s = math.dist(P, sec.ends[1]) - math.dist(P, Q2)
    return MirrorChannel(P1, P2, Q1, Q2, U1, U2, U3, max(abs(U1 - U2), abs(U2 - U3)), prim, sec, step_p, step_s)


def _rim_param(curve: Any, side: float) -> float:
    """The curve's end on the side ``side`` (+1: x > axis)."""
    return curve.hi if side * (curve.point(curve.hi)[0] - curve.point(curve.lo)[0]) > 0 else curve.lo


def march_mirror_channels(c1: Any, c2: Any, theta_deg: float, receiver: Segment, *, axis_x: float = 0.0,
                          min_share: float = 0.05, max_channels: int = 50, tol: float = 1e-12) -> MirrorMarch:
    """Köhler channels on two mirrors with the sun at infinity (Chaves 12.3, Fig. 12.24, 12.27-12.28):
    c1 the primary, c2 the secondary, the half right of ``axis_x``, marched from the rims inward. Each
    channel's P2 on c1 and Q2 on c2 solve U1 = U2 = U3 (eq. 12.6) to ``tol`` (Newton, as
    `kohler.march_on_optic`); see the module's notes.

    Args:
        c1, c2: The mirrors' curves (a `SplineMirror`'s ``curve``), each across the axis.
        theta_deg: The acceptance half-angle; the beam is +-theta about straight down.
        receiver: R1R2, between the mirrors.
        axis_x: The axis's x: the march does not cross it.
        min_share: The march stops below this share of the first channel's étendue.
        max_channels: A bound on the channels.

    Raises:
        KohlerError: Not even the first channel can be built.
    """
    R1, R2 = _pt(receiver[0]), _pt(receiver[1])
    rec = (R1, R2)
    a, b = _rim_param(c1, 1.0), _rim_param(c2, 1.0)
    in1 = c1.lo if a == c1.hi else c1.hi
    in2 = c2.lo if b == c2.hi else c2.hi
    scale = max(abs(_pt(c1.point(a))[0] - axis_x), abs(_pt(c2.point(b))[0] - axis_x), math.dist(R1, R2))
    channels: List[MirrorChannel] = []
    stopped, detail = "max_channels", f"{max_channels} channels"
    prev: Optional[Tuple[float, float]] = None
    h = 1e-7 * max(c1.hi - c1.lo, c2.hi - c2.lo)
    while len(channels) < max_channels:
        P1, Q1 = _pt(c1.point(a)), _pt(c2.point(b))
        floor = min_share * channels[0].etendue if channels else 0.0
        starts: List[Sequence[float]] = [] if prev is None else [(2 * a - prev[0], 2 * b - prev[1])]
        starts += [(a + f * (in1 - a), b + f * (in2 - b)) for f in (0.25, 0.1, 0.5, 0.05, 0.4)]
        found: List[str] = []
        ch = None
        for z0 in starts:
            z = _newton(z0, (c1, c2, P1, Q1, theta_deg, rec), scale, tol * scale, equations=_mirror_equations, h=h)
            if z is None:
                found.append("no convergence")
                continue
            if not (c1.lo <= z[0] <= c1.hi and c2.lo <= z[1] <= c2.hi):
                found.append("a channel past the mirror's end")
                continue
            P2, Q2 = _pt(c1.point(float(z[0]))), _pt(c2.point(float(z[1])))
            if not (P2[0] < P1[0] - 1e-9 * scale and Q2[0] < Q1[0] - 1e-9 * scale):
                found.append("a folded channel")
                continue
            if P2[0] < axis_x or Q2[0] < axis_x:
                found.append("a channel across the axis")
                continue
            if _hidden((P1, P2), (Q1, Q2), rec):
                found.append("the receiver between P1P2 and Q1Q2")
                continue
            try:
                ch = _channel(P1, P2, Q1, Q2, theta_deg, rec)
            except KohlerError as exc:
                found.append(str(exc))
                continue
            if ch.etendue <= floor:
                found.append(f"U = {ch.etendue:.4g}")
                ch = None
                continue
            prev, (a, b) = (a, b), (float(z[0]), float(z[1]))
            break
        if ch is None:
            why = "; ".join(found)
            if not channels:
                raise KohlerError(f"no Köhler channel on the mirrors from P1 = {P1}, Q1 = {Q1}: {why}")
            if any("axis" in f for f in found):
                stopped = "axis"
            elif any("receiver" in f for f in found):
                stopped = "receiver"
            elif any(f.startswith("U = ") for f in found):
                stopped = "min_share"
            else:
                stopped = "no_root"
            detail = why
            break
        channels.append(ch)
    return MirrorMarch(tuple(channels), stopped, detail, sum(c.etendue for c in channels))


# --- the element ----------------------------------------------------------------------------------

def _central(curve: Any, x_half: float, axis_x: float, count: int) -> Tuple[List[Point], List[Point]]:
    """Points and normals of ``curve`` between x = axis_x -+ x_half: the stretch the march left."""
    def param_at(x: float) -> float:
        hits = curve.line_hits((x, -1e6), (0.0, 1.0))
        if not hits:
            raise KohlerError(f"the mirror does not reach x = {x}")
        return hits[0][1]
    lo, hi = sorted((param_at(axis_x - x_half), param_at(axis_x + x_half)))
    ts = [lo + (hi - lo) * k / (count - 1) for k in range(count)]
    return [_pt(curve.point(t)) for t in ts], [_pt(curve.left_normal(t)) for t in ts]


class KohlerXX(BaseSceneObj):
    """
    An XX concentrator whose mirrors are Köhler channels (Chaves 12.3, Fig. 12.27-12.29): the XX of
    `XXConcentrator` built from the same arguments, channels marched on its mirrors from the rims
    inward (`march_mirror_channels`), each a parabola on the primary and an ellipse on the secondary
    (`ConicMirror` parts); the stretch about the axis the march leaves keeps the XX's mirrors
    (`SplineMirror` parts). Not traced itself: ``objects()`` are what a scene holds.

    Args:
        scene: The scene.
        r1, r2, theta_deg, p0: As `XXConcentrator`: the receiver, the acceptance half-angle, the
            secondary's vertex.
        p1_extension, primary_half_width, wavefront_offset, n_points_on_seed_circle, max_steps: As
            `XXConcentrator`.
        min_share, max_channels: As `march_mirror_channels`.
        name: The element's name; its parts are ``<name>_p<k>r`` / ``l`` (the primary's channel k, the
            right or left one), ``<name>_s<k>r`` / ``l``, ``<name>_pc`` and ``<name>_sc`` (the centre).

    Attributes:
        xx: The XX the channels are put on (not in the scene).
        march: The march (`MirrorMarch`): its channels on the right half, from the rim.
        primary_parts, secondary_parts: The mirrors' parts, left to right.
        centre_half_width: (on the primary, on the secondary) how far from the axis the centre reaches.

    Reference:
        Chaves, J., Introduction to Nonimaging Optics, 2nd ed., CRC Press, Ch. 12 "Köhler Optics and
        Color Mixing", section 12.3, Figures 12.24, 12.27-12.29.
    """

    type = 'KohlerXX'
    is_optical = False
    merges_with_glass = False
    serializable_defaults: Dict[str, Any] = {}
    placement_points = ('r1', 'r2', 'p0')

    def __init__(self, scene: Any, r1: Point, r2: Point, theta_deg: float, p0: Point, p1_extension: float = 4.0,
                 primary_half_width: float = 3.0, wavefront_offset: float = 10.0, n_points_on_seed_circle: int = 8,
                 max_steps: int = 1000, *, min_share: float = 0.05, max_channels: int = 50,
                 name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        from .xx_concentrator import XXConcentrator  # noqa: PLC0415
        from ..mirrors.spline import SplineMirror  # noqa: PLC0415
        from ..roles import Role  # noqa: PLC0415
        self.xx = XXConcentrator(scene, r1, r2, theta_deg, p0, p1_extension, primary_half_width, wavefront_offset,
                                 n_points_on_seed_circle, max_steps)
        self.r1, self.r2, self.p0 = self.xx.r1, self.xx.r2, self.xx.p0
        self.theta_deg = float(theta_deg)
        cx = 0.5 * (self.r1[0] + self.r2[0])
        self.march = march_mirror_channels(self.xx.primary.curve, self.xx.secondary.curve, self.theta_deg,
                                           (self.r1, self.r2), axis_x=cx, min_share=min_share,
                                           max_channels=max_channels)
        last = self.march.channels[-1]
        self.centre_half_width = (last.p2[0] - cx, last.q2[0] - cx)
        right_p = [ch.primary for ch in self.march.channels]
        right_s = [ch.secondary for ch in self.march.channels]
        k = len(right_p)
        self._parts: List[Tuple[str, Any]] = []
        prim: List[Any] = []
        sec: List[Any] = []
        for parts, out, tag in ((right_p, prim, "p"), (right_s, sec, "s")):
            for i, part in enumerate(parts):                      # left side, rim first
                out.append((f"{tag}{i}l", part.mirror(cx)))
            centre = _central(self.xx.primary.curve if tag == "p" else self.xx.secondary.curve,
                              self.centre_half_width[0 if tag == "p" else 1], cx, 9)
            out.append((f"{tag}c", centre))
            for i in reversed(range(k)):
                out.append((f"{tag}{i}r", parts[i]))
        self.primary_parts, self.secondary_parts = [], []
        for out, target in ((prim, self.primary_parts), (sec, self.secondary_parts)):
            for tag, part in out:
                obj = (SplineMirror(scene, *part, name=tag, role=Role.WALL) if tag.endswith("c")
                       else part.as_mirror(scene, tag))
                obj._kohler_tag = tag
                target.append(obj)
        self.mirrors = self.primary_parts + self.secondary_parts
        self.name = name

    # --- what it is -------------------------------------------------------------------------------

    @property
    def name(self) -> Optional[str]:
        return self._name

    @name.setter
    def name(self, value: Optional[str]) -> None:
        self._name = value
        for m in getattr(self, "mirrors", []):
            m.name = f"{value}_{m._kohler_tag}" if value else m._kohler_tag

    @property
    def receiver(self) -> Tuple[Point, Point]:
        return self.r1, self.r2

    @property
    def channels(self) -> Tuple[MirrorChannel, ...]:
        return self.march.channels

    def objects(self) -> List[Any]:
        """The element and its mirrors' parts: everything it puts into a scene."""
        return [self] + list(self.mirrors)

    def serialize(self) -> Dict[str, Any]:
        import json  # noqa: PLC0415
        args = dict(self._construction_args or {})
        args.pop("name", None)
        return {"type": self.type, **json.loads(json.dumps(args))}

    def secondary_outline(self) -> List[Point]:
        """The secondary as one polyline, left to right (its parts' points): what shades the primary."""
        pts: List[Point] = []
        for m in self.secondary_parts:
            pts.extend(_pt(p) for p in (m.sample_points(33) if hasattr(m, "extent") else m.sample_points(1e-5)))
        return pts

    def shadow(self) -> Dict[str, float]:
        """What the secondary shades of the beam of +-theta across the aperture, as
        `XXConcentrator.shadow`, but integrated (`etendue_of_directions`, the secondary's parts as the
        obstacle) over the primary's channels and its centre: ``aperture_etendue``, ``shaded_etendue``
        and ``shaded_share``, and ``per_channel`` the lit share of each channel's U1 (rim first)."""
        th = self.theta_deg
        ob = [self.secondary_outline()]
        cx = 0.5 * (self.r1[0] + self.r2[0])
        stretches: List[Segment] = []
        for ch in self.channels:
            stretches.append((ch.p2, ch.p1))
            stretches.append(((2 * cx - ch.p1[0], ch.p1[1]), (2 * cx - ch.p2[0], ch.p2[1])))
        last = self.channels[-1]
        stretches.append(((2 * cx - last.p2[0], last.p2[1]), last.p2))
        full = sum(etendue_of_directions(s, -th, th) for s in stretches)
        lit = [etendue_of_directions(s, -th, th, obstacles=ob) for s in stretches]
        per = [lit[2 * i] / self.channels[i].u1 for i in range(len(self.channels))]
        return {"aperture_etendue": full, "shaded_etendue": full - sum(lit), "shaded_share": 1.0 - sum(lit) / full,
                "per_channel": per}

    def report(self) -> Dict[str, Any]:
        return {"channels": [ch.as_dict() for ch in self.channels], "stopped": self.march.stopped,
                "detail": self.march.detail, "etendue": self.march.etendue,
                "half_aperture_etendue": 2.0 * self.xx.aperture_width / 2.0 * math.sin(math.radians(self.theta_deg)),
                "centre_half_width": self.centre_half_width}

    def symmetry(self) -> Any:
        """Each part's mirror image about the axis is its counterpart on the other side (the centre's is
        itself), and the element is symmetric as a whole (`C-SYM-01`).

        Raises:
            SymmetryError: The element has no name.
        """
        from ..symmetry import ObjectRef, Symmetric, SymmetryError, SymmetrySet, axis_line  # noqa: PLC0415
        if not self.name:
            raise SymmetryError("name the KohlerXX first: its symmetry's constraints name its parts")
        cx = 0.5 * (self.r1[0] + self.r2[0])
        line = axis_line((cx, self.r1[1]), (0.0, 1.0))
        out = SymmetrySet().add_line(line)
        by_tag = {m._kohler_tag: m for m in self.mirrors}
        for tag, m in by_tag.items():
            if tag.endswith("r"):
                continue
            twin = by_tag[tag[:-1] + "r"] if tag.endswith("l") else m
            out.add(Symmetric(ObjectRef(m.name), ObjectRef(twin.name), line.name))
        out.add(Symmetric(ObjectRef(self.name), ObjectRef(self.name), line.name))
        return out

    # --- moved and turned as a whole (`placement`) -----------------------------------------------

    def move(self, diff_x: float, diff_y: float) -> bool:
        from ..placement import Placement, record  # noqa: PLC0415
        for mirror in self.mirrors:
            mirror.move(diff_x, diff_y)
        record(self, Placement.moved(diff_x, diff_y))
        return True

    def rotate(self, angle: float, center: Any = None) -> bool:
        from ..placement import Placement, _Center, _xy, record, to_scene  # noqa: PLC0415
        c = _xy(center) if center is not None else to_scene(self, self.r1)
        for mirror in self.mirrors:
            mirror.rotate(angle, _Center(*c))
        record(self, Placement.turned(math.degrees(angle), c))
        return True

    def get_default_center(self):
        from ..placement import _Center, to_scene  # noqa: PLC0415
        cx = 0.5 * (self.r1[0] + self.r2[0])
        return _Center(*to_scene(self, (cx, self.r1[1])))


__all__ = ["ConicPart", "KohlerXX", "MirrorChannel", "MirrorMarch", "ellipse_part", "etendue_of_directions",
           "march_mirror_channels", "parabola_part"]
