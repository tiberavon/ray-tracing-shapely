"""
Python-specific module: kohler_plates -- a Köhler integrator in two plates, one movable against the other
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
KÖHLER PLATES -- the channel split across an air gap
===============================================================================
The book's Köhler channel (Chaves section 12.2, `kohler`) is one piece of
glass with a lenticulation on each face. Moving one array of lenticulations
against the other (to zoom or steer the output, as two microlens arrays do)
needs two plates with an air gap: plate 1 carries the entrance
lenticulations on its top and a flat bottom, plate 2 a flat top and the exit
lenticulations on its bottom. Each channel then has four refractions. No
example in the book checks this channel: it is checked here by its own
equations and by tracing.

**The optical path across the gap** (`LayeredPath`). From a point P in plate
1 to a point Q in plate 2 the light crosses two parallel flat faces, so its
direction in both plates is the same and the path is fixed by one angle:
the horizontal offset h tan(a) + g tan(b) (h the glass it crosses, g the
gap, n sin a = sin b) equals Q's offset from P. Solved by Newton's method; the
optical path is n h / cos(a) + g / cos(b). This is the eikonal across the
gap.

**The channel** (`plate_channel`): eq. 12.1-12.6 with the paths between the
lenticulations taken across the gap, W(P, Q):

- [E, P1] + W(P1, Q) = [E, P2] + W(P2, Q) (the entrance lenticulation images
  E onto Q, through both flat faces);
- W(P, Q1) + [Q1, R] = W(P, Q2) + [Q2, R];
- U1 = U2 = U3, U2 = W(P1, Q2) + W(P2, Q1) - W(P1, Q1) - W(P2, Q2).

The lenticulations are the surfaces those two paths make constant
(`_PathOval`): along each ray from E (into plate 1) or from R (back into
plate 2), the point where the path is the channel's, its normal from the
refraction there. Each passes through its channel's other end.

**The march** (`march_plates`) is `kohler.march_channels`'s, stopping also
where a lenticulation would come within ``min_thickness`` of its plate's
flat face (``"face"``).

**The plates** (`KohlerPlate`): plate 1 or plate 2 of the design, each a
glass of its own (a recipe), so each can be attached to the scene axis and
plate 2 shifted across it or along it (`symmetry.set_attachment`): the shift
is one number. Each lenticulated face is one spline with blended junctions
(`KW-CORE-06`), the flat face a straight edge, the rims straight.

**The periodic pair** (`PeriodicKohlerPlate`, `periodic_plates`): the two
microlens arrays that steer a beam. The source and the receiver are at
infinity, exactly: a front from E is flat, so a lenticulation is the surface
where W(X, G) -/+ y is constant, and every cell is the same one, moved by
the pitch. The cells take a beam of half-angle alpha (``half_angle_deg``):
U1 = 2 p sin alpha = U2 fixes the plates' thickness from the gap, or the gap
from the thickness. The beam that lights them has a half-angle beta below
alpha (``beam_half_angle_deg``): its image fills c = tan beta / tan alpha of
each exit cell, and what it leaves dark is the range. Plate 2 shifted by d
tilts the beam by arctan(d / f), and no light crosses to a neighbour up to
d = (1 - c) p / 2, a tilt of tan alpha - tan beta whatever the pitch. The
arithmetic is paraxial; the trace is `analysis.kohler_view.steering_sweep`.
===============================================================================
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, ClassVar, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .base_prism import BasePrism
from .kohler import (KohlerChannel, KohlerError, KohlerMarch, _check_blend, _closing, _mid, _mirror_pt, _newton, _nrm,
                     _outline, _Oval, _pt, _sub, strings)
from .nonimaging_geometry import rfnrm
from .sms_chain import SMSPoint

if TYPE_CHECKING:
    from ...core.scene import Scene
    from ..symmetry import SymmetrySet

Point = Tuple[float, float]
Segment = Tuple[Point, Point]


class LayeredPath:
    """The optical path from a point in plate 1 (index n, above its flat face y = y1) to a point in
    plate 2 (below its flat face y = y2 < y1) across the air gap between them."""

    def __init__(self, n: float, y1: float, y2: float) -> None:
        if not y1 > y2:
            raise KohlerError(f"plate 1's flat face (y = {y1}) lies above plate 2's (y = {y2})")
        self.n, self.y1, self.y2 = float(n), float(y1), float(y2)

    def _tangent(self, P: Point, Q: Point) -> Tuple[float, float]:
        """(tan b, h): b the angle in the gap, signed, and h the glass crossed."""
        n, g = self.n, self.y1 - self.y2
        h = (P[1] - self.y1) + (self.y2 - Q[1])
        if h < -1e-12:
            raise ValueError(f"P {P} or Q {Q} is in the gap, not in its plate")
        h, D, k = max(h, 0.0), abs(Q[0] - P[0]), n * n - 1.0
        t = 0.0
        for _ in range(200):                   # the offset is concave in tan b: Newton from 0 rises to the root
            r = math.sqrt(n * n + k * t * t)
            step = (D - t * (g + h / r)) / (g + h * n * n / (r * r * r))
            t += step
            if abs(step) <= 1e-15 * t:
                break
        return math.copysign(t, Q[0] - P[0]), h

    def path(self, P: Point, Q: Point) -> float:
        """W(P, Q), the optical path across the gap."""
        t, h = self._tangent(P, Q)
        c = math.sqrt(1.0 + t * t)             # 1 / cos b; and n / cos a = n^2 c / sqrt(n^2 c^2 - t^2)
        n2 = self.n * self.n
        return h * n2 * c / math.sqrt(n2 * c * c - t * t) + (self.y1 - self.y2) * c

    def direction(self, P: Point, Q: Point) -> Point:
        """The direction of travel in the glass, at P leaving and at Q arriving (the same)."""
        t, _ = self._tangent(P, Q)
        s = t / (self.n * math.sqrt(1.0 + t * t))
        return (s, -math.sqrt(1.0 - s * s))


class _PathOval(_Oval):
    """The surface on which the optical path from the focus F (in air) to G through the layers is the
    same as at A, met along the rays from F, between those through A and B. ``entering`` True: F is
    E above plate 1, G a point Q in plate 2 (the entrance lenticulation); False: F is R below plate 2,
    G a point P in plate 1 (the exit lenticulation, the path read backward)."""

    def __init__(self, F: Point, G: Point, layers: LayeredPath, entering: bool, A: Point, B: Point) -> None:
        self.F, self.G, self.layers, self.entering = F, G, layers, entering
        self.n1, self.n2 = 1.0, layers.n
        self.A, self.B = A, B
        self.S = self._total(A)
        a, b = _nrm(_sub(A, F)), _nrm(_sub(B, F))
        self.phi_a = math.atan2(a[1], a[0])
        self.dphi = math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])
        self._ra, self._rb = math.dist(F, A), math.dist(F, B)

    def _total(self, X: Point) -> float:
        w = self.layers.path(X, self.G) if self.entering else self.layers.path(self.G, X)
        return math.dist(self.F, X) + w

    def point(self, t: float) -> Point:
        if t == 0.0:
            return self.A
        phi = self.phi_a + t * self.dphi
        u = (math.cos(phi), math.sin(phi))

        def g(r: float) -> float:
            return self._total((self.F[0] + r * u[0], self.F[1] + r * u[1])) - self.S

        r0 = self._ra + t * (self._rb - self._ra)
        step = 1e-3 * max(self._ra, self._rb)
        a, ga = r0, g(r0)
        b = r0 + step
        gb = g(b)
        for _ in range(60):                    # walk out to a sign change, then the Illinois method
            if ga * gb <= 0.0:
                break
            if abs(ga) < abs(gb):
                b, gb = a - (b - a), g(a - (b - a))
            else:
                a, ga = b, gb
                b = b + (b - r0)
                gb = g(b)
        else:
            raise ValueError("the lenticulation has no point on this ray")
        side = 0
        for _ in range(200):
            c = b - gb * (b - a) / (gb - ga)
            gc = g(c)
            if abs(gc) < 1e-15 or abs(b - a) < 1e-15:
                a = b = c
                break
            if gc * gb < 0.0:
                a, ga = b, gb
                side = 0
            else:
                ga = ga / 2.0 if side == -1 else ga
                side = -1
            b, gb = c, gc
        r = b
        return (self.F[0] + r * u[0], self.F[1] + r * u[1])

    def normal(self, t: float) -> Point:
        X = self.point(t)
        if self.entering:                      # from E in air into plate 1, toward Q
            return _nrm(rfnrm(_nrm(_sub(X, self.F)), self.layers.direction(X, self.G), 1.0, self.layers.n))
        d = self.layers.direction(self.G, X)   # arriving in plate 2 from P, leaving toward R
        return _nrm(rfnrm(d, _nrm(_sub(self.F, X)), self.layers.n, 1.0))


def _equations(z: np.ndarray, E1: Point, E2: Point, R1: Point, R2: Point, layers: LayeredPath,
               P1: Point, Q1: Point) -> Tuple[np.ndarray, Tuple[float, float, float]]:
    d, W = math.dist, layers.path
    P2, Q2 = (float(z[0]), float(z[1])), (float(z[2]), float(z[3]))
    E, R, P, Q = _mid(E1, E2), _mid(R1, R2), _mid(P1, P2), _mid(Q1, Q2)
    U1 = strings((E1, E2), (P1, P2))
    U2 = W(P1, Q2) + W(P2, Q1) - W(P1, Q1) - W(P2, Q2)
    U3 = strings((Q1, Q2), (R1, R2))
    f = np.array([d(E, P1) + W(P1, Q) - d(E, P2) - W(P2, Q),
                  W(P, Q1) + d(Q1, R) - W(P, Q2) - d(Q2, R),
                  U1 - U2, U2 - U3])
    return f, (U1, U2, U3)


def _ovals(E1: Point, E2: Point, R1: Point, R2: Point, layers: LayeredPath,
           P1: Point, P2: Point, Q1: Point, Q2: Point) -> Tuple[_PathOval, _PathOval]:
    E, R, P, Q = _mid(E1, E2), _mid(R1, R2), _mid(P1, P2), _mid(Q1, Q2)
    return _PathOval(E, Q, layers, True, P1, P2), _PathOval(R, P, layers, False, Q1, Q2)


def plate_channel(emitter: Segment, receiver: Segment, p1: Point, q1: Point, faces: Tuple[float, float],
                  n: float = 1.5, *, guess: Optional[Sequence[float]] = None, min_etendue: float = 0.0,
                  oval_points: int = 24, tol: float = 1e-12) -> KohlerChannel:
    """One Köhler channel split across two plates (module notes): P2 and Q2 from P1 and Q1, grown toward
    E2 (+x), the emitter above plate 1 and the receiver below plate 2.

    Args:
        emitter, receiver: (E1, E2) and (R1, R2), each left to right.
        p1, q1: The channel's given ends: P1 on plate 1's top, Q1 on plate 2's bottom.
        faces: (y1, y2): plate 1's flat bottom and plate 2's flat top, y1 > y2.
        n: The plates' index.
        guess, min_etendue, oval_points, tol: As `kohler.kohler_channel`.

    Returns:
        A `KohlerChannel` (``top`` the entrance lenticulation, ``bottom`` the exit one).

    Raises:
        KohlerError: No start gives a channel with positive étendue past P1 and Q1.
    """
    E1, E2, R1, R2, P1, Q1 = (_pt(p) for p in (*emitter, *receiver, p1, q1))
    layers = LayeredPath(n, *faces)
    if not (E1[1] > P1[1] > layers.y1 and layers.y2 > Q1[1] > R1[1]):
        raise KohlerError("the emitter above P1, P1 above plate 1's flat face, Q1 below plate 2's, the receiver "
                          "below Q1")
    pts = (E1, E2, R1, R2, P1, Q1)
    scale = max(math.dist(a, b) for a in pts for b in pts)
    args = (E1, E2, R1, R2, layers, P1, Q1)
    starts: List[Sequence[float]] = [] if guess is None else [guess]
    width = math.dist(E1, E2)
    for f in (0.5, 0.25, 1.0, 0.125, 2.0):
        starts.append((P1[0] + f * width, P1[1], Q1[0] + f * width, Q1[1]))
    found = []
    floor = 1e-8 * scale
    for z0 in starts:
        try:
            z = _newton(z0, args, scale, tol * scale, equations=_equations)
        except ValueError:                      # a trial point in the gap
            z = None
        if z is None:
            found.append("no convergence")
            continue
        f, (U1, U2, U3) = _equations(z, *args)
        P2, Q2 = (float(z[0]), float(z[1])), (float(z[2]), float(z[3]))
        if abs(U1) <= floor or math.dist(P1, P2) <= floor or math.dist(Q1, Q2) <= floor:
            found.append("the trivial channel (U = 0)")
            continue
        if U1 <= min_etendue:
            found.append(f"U = {U1:.4g}")
            continue
        if P2[0] <= P1[0] or Q2[0] <= Q1[0]:
            found.append("a folded channel (P2 or Q2 behind P1 or Q1)")
            continue
        try:
            top_oval, bottom_oval = _ovals(E1, E2, R1, R2, layers, P1, P2, Q1, Q2)
            top, bottom = top_oval.sample(0.0, 1.0, oval_points), bottom_oval.sample(0.0, 1.0, oval_points)
        except ValueError as exc:
            found.append(f"a lenticulation cannot be built ({exc})")
            continue
        return KohlerChannel(P1, P2, Q1, Q2, U1, U2, U3, float(np.max(np.abs(f))), tuple(top), tuple(bottom))
    raise KohlerError(f"no two-plate channel from P1 = {P1}, Q1 = {Q1}: the starts found " + "; ".join(found))


def march_plates(emitter: Segment, receiver: Segment, p0: Point, q0: Point, faces: Tuple[float, float],
                 n: float = 1.5, *, min_share: float = 0.01, min_thickness: float = 0.05, max_channels: int = 50,
                 oval_points: int = 24, tol: float = 1e-12) -> KohlerMarch:
    """The two-plate integrator's channels from P0 and Q0 on the axis toward E2 (`kohler.march_channels`),
    stopping also where a lenticulation would come within ``min_thickness`` of its plate's flat face
    (``"face"``).

    Raises:
        KohlerError: The first channel cannot be built, or already reaches its face.
    """
    y1, y2 = faces

    def too_thin(ch: KohlerChannel) -> bool:
        return (min(q.p[1] for q in ch.top) - y1 < min_thickness
                or y2 - max(q.p[1] for q in ch.bottom) < min_thickness)

    first = plate_channel(emitter, receiver, p0, q0, faces, n, oval_points=oval_points, tol=tol)
    if too_thin(first):
        raise KohlerError(f"the first channel's lenticulations come within {min_thickness} of the flat faces")
    channels = [first]
    floor = min_share * first.etendue
    stopped, detail = "max_channels", f"{max_channels} channels"
    while len(channels) < max_channels:
        last = channels[-1]
        z = np.array([*last.p2, *last.q2])
        nxt = z + (z - np.array([*last.p1, *last.q1]))
        try:
            ch = plate_channel(emitter, receiver, last.p2, last.q2, faces, n, guess=nxt, min_etendue=floor,
                               oval_points=oval_points, tol=tol)
        except KohlerError as exc:
            stopped = "min_share" if ("trivial" in str(exc) or "U = " in str(exc)) else "no_root"
            detail = f"no channel above {min_share:.3g} of the first's étendue: {exc}"
            break
        if too_thin(ch):
            stopped, detail = "face", f"the next channel would come within {min_thickness} of a flat face"
            break
        channels.append(ch)
    return KohlerMarch(tuple(channels), stopped, detail, sum(c.etendue for c in channels))


def _blended(ovals: Sequence[_PathOval], w: float, name: str, oval_points: int) -> List[SMSPoint]:
    """The right half of a lenticulated face from the axis outward: each oval between its cuts, w/2
    from each junction (the outer end of the last uncut)."""
    out: List[SMSPoint] = []
    ends = []
    for k, oval in enumerate(ovals):
        length = math.dist(oval.A, oval.point(1.0))
        outer = 0.5 * w if k + 1 < len(ovals) else 0.0
        if 0.5 * w + outer >= length:
            raise KohlerError(f"blend_width {w:.4g} is too wide for channel {k + 1}'s {name} lenticulation "
                              f"({length:.4g} long)")
        t0 = oval.cut(False, 0.5 * w)
        t1 = oval.cut(True, outer) if outer > 0.0 else 1.0
        pts = oval.sample(t0, t1, oval_points)
        ends.append((pts[0], pts[-1]))
        out.extend(pts)
    _check_blend(_mirror_pt(ends[0][0]), ends[0][0], name, 0)
    for k in range(1, len(ovals)):
        _check_blend(ends[k - 1][1], ends[k][0], name, k)
    return out


class KohlerPlate(BasePrism):
    """
    One plate of a two-plate Köhler integrator (module notes): ``which`` = ``"entrance"`` is plate 1
    (the entrance lenticulations on its top, labelled ``KT``, its flat bottom ``FLAT``), ``"exit"`` is
    plate 2 (its flat top ``FLAT``, the exit lenticulations on its bottom, ``KB``). Both plates of
    one design are built from the same arguments; each is a glass and a recipe of its own, so each can
    be attached to the scene axis and moved on it.

    The layout is `kohler.KohlerLens`'s: the emitter above, the receiver below, both centred on one
    vertical line, P0 and Q0 on it. The channels are marched to the right and mirrored.

    Args:
        scene: The scene.
        e1, e2, r1, r2, p0, q0: As `KohlerLens`.
        faces: (y1, y2), plate 1's flat bottom and plate 2's flat top, P0 above y1 > y2 above Q0.
        blend_width: w at each junction (a tool radius; positive).
        which: ``"entrance"`` (plate 1) or ``"exit"`` (plate 2).
        n: The plates' index.
        min_share, min_thickness, max_channels, oval_points: The march's (`march_plates`).
        name: The plate's name.
        partial_reflect: Fresnel reflection at its faces.

    Attributes:
        march: The right half's channels, in the design's own frame (x from its axis).
        etendue: Both halves' étendue (2 × the march's).

    Raises:
        KohlerError: A layout not as described, a first channel that cannot be built, or a blend too
            wide or folding.

    Reference:
        Chaves, J., Introduction to Nonimaging Optics, 2nd ed., CRC Press, Ch. 12, section 12.2,
        eq. 12.1-12.6 (the one-piece channel this one splits); no example of the book checks the
        two-plate channel.
    """

    _edge_roles: ClassVar[List[Tuple[str, str]]] = []
    _vertex_roles: ClassVar[List[Tuple[str, str]]] = []
    _apex_vertex_index: ClassVar[Optional[int]] = None
    _supports_refinement: ClassVar[bool] = False
    type = 'KohlerPlate'
    placement_points = ('e1', 'e2', 'r1', 'r2', 'p0', 'q0')

    def __init__(self, scene: 'Scene', e1: Point, e2: Point, r1: Point, r2: Point, p0: Point, q0: Point,
                 faces: Sequence[float], blend_width: float, which: str = "entrance", n: float = 1.5,
                 min_share: float = 0.01, min_thickness: float = 0.05, max_channels: int = 50,
                 oval_points: int = 24, name: Optional[str] = None, partial_reflect: bool = True) -> None:
        e1, e2, r1, r2, p0, q0 = (_pt(p) for p in (e1, e2, r1, r2, p0, q0))
        y1, y2 = float(faces[0]), float(faces[1])
        if which not in ("entrance", "exit"):
            raise KohlerError(f"which is 'entrance' or 'exit', got {which!r}")
        x0 = 0.5 * (e1[0] + e2[0])
        tol = 1e-9 * max(1.0, math.dist(e1, r1))
        if (abs(e1[1] - e2[1]) > tol or abs(r1[1] - r2[1]) > tol or not e1[0] < e2[0] or not r1[0] < r2[0]
                or abs(0.5 * (r1[0] + r2[0]) - x0) > tol or abs(p0[0] - x0) > tol or abs(q0[0] - x0) > tol):
            raise KohlerError("KohlerPlate: E1E2 and R1R2 level, each left to right, centred on one vertical line, "
                              "with P0 and Q0 on it")
        if not e1[1] > p0[1] > y1 > y2 > q0[1] > r1[1]:
            raise KohlerError("KohlerPlate: the emitter above P0, P0 above y1 > y2, Q0 below y2, the receiver below")
        if not blend_width > 0.0:
            raise KohlerError(f"blend_width must be positive, got {blend_width}")
        self.e1, self.e2, self.r1, self.r2, self.p0, self.q0 = e1, e2, r1, r2, p0, q0
        self.faces, self.which, self.n_lens, self.blend_width = (y1, y2), which, float(n), float(blend_width)
        self.axis_x = x0
        loc = lambda p: (p[0] - x0, p[1])            # noqa: E731
        E1, E2, R1, R2, P0, Q0 = (loc(p) for p in (e1, e2, r1, r2, p0, q0))
        self.march = march_plates((E1, E2), (R1, R2), P0, Q0, (y1, y2), n, min_share=min_share,
                                  min_thickness=min_thickness, max_channels=max_channels, oval_points=oval_points)
        self.etendue = 2.0 * self.march.etendue
        layers = LayeredPath(n, y1, y2)
        ovals = [_ovals(E1, E2, R1, R2, layers, c.p1, c.p2, c.q1, c.q2) for c in self.march.channels]
        s = 0 if which == "entrance" else 1
        self._plate(scene, n, [o[s] for o in ovals], oval_points, name, partial_reflect)

    def _plate(self, scene: 'Scene', n: float, ovals: List[Any], oval_points: int, name: Optional[str],
               partial_reflect: bool) -> None:
        """Become this plate's glass: ``ovals`` its right half's lenticulations, from the axis outward."""
        x0, (y1, y2), which = self.axis_x, self.faces, self.which
        s = 0 if which == "entrance" else 1
        right = _blended(ovals, self.blend_width, "entrance" if s == 0 else "exit", oval_points)
        face = [_mirror_pt(q) for q in reversed(right)] + right
        x_out = abs(face[0].p[0])
        y_flat = y1 if which == "entrance" else y2
        flat = [SMSPoint((-x_out, y_flat), (0.0, -1.0 if s == 0 else 1.0)),
                SMSPoint((x_out, y_flat), (0.0, -1.0 if s == 0 else 1.0))]
        top, bottom = (face, flat) if which == "entrance" else (flat, face)
        path, vertices = _outline(top, bottom)
        path = [dict(v, x=v["x"] + x0) if "curve" not in v else
                dict(v, x=v["x"] + x0, curve=dict(v["curve"], points=[[p[0] + x0, p[1]] for p in
                                                                      v["curve"]["points"]]))
                for v in path]
        self._become(scene, n, path, vertices, face, flat, name, partial_reflect)

    def _become(self, scene: 'Scene', n: float, path: List[Dict[str, Any]], vertices: List[Point],
                face: List[SMSPoint], flat: List[SMSPoint], name: Optional[str], partial_reflect: bool) -> None:
        from ...core.scene_objs.glass.glass import Glass  # noqa: PLC0415
        from ..roles import Mechanism, Role  # noqa: PLC0415
        from .sms_chain import SurfaceLabel, label_sms_edges  # noqa: PLC0415
        Glass.__init__(self, scene, json_obj=None)
        self.size = 0.0
        self._position = (0.0, 0.0)
        self._rotation = 0.0
        self._anchor = 'centroid'
        self.refIndex = float(n)
        self.partialReflect = bool(partial_reflect)
        self.path = path
        lent = (SurfaceLabel("KT", "Köhler entrance lenticulations (facing the emitter)", Role.ENTRANCE,
                             Mechanism.REFRACT, [q.p for q in face]) if self.which == "entrance" else
                SurfaceLabel("KB", "Köhler exit lenticulations (facing the receiver)", Role.EXIT,
                             Mechanism.REFRACT, [q.p for q in face]))
        flat_label = SurfaceLabel("FLAT", "Flat face (toward the other plate)",
                                  Role.EXIT if self.which == "entrance" else Role.ENTRANCE, Mechanism.REFRACT,
                                  [q.p for q in flat])
        (self._functional_labels, self._edge_role_tags,
         self._edge_mechanisms) = label_sms_edges(vertices, [lent, flat_label],
                                                  rim=SurfaceLabel("RIM", "Rim", None, Mechanism.REFRACT, []))
        self._vertex_labels = {i: (str(i), f"Vertex {i}") for i in range(len(vertices))}
        self.auto_label_cardinal()
        if name is not None:
            self.name = name

    def places(self) -> Dict[str, Any]:
        """The design's, the same on either plate: ``entrance`` and ``exit``, the little lenses the light goes in and out
        by, and the ``emitter`` and ``receiver`` (`optical_elements.places`)."""
        from ..places import Place  # noqa: PLC0415
        down, last = (0.0, -1.0), self.march.channels[-1]
        return {"entrance": Place(self.p0, down, 2.0 * last.p2[0]), "exit": Place(self.q0, down, 2.0 * last.q2[0]),
                "emitter": Place(_mid(self.e1, self.e2), down, math.dist(self.e1, self.e2)),
                "receiver": Place(_mid(self.r1, self.r2), down, math.dist(self.r1, self.r2))}

    def _frame(self) -> Tuple[Point, Point]:
        """Where the plate is now: its middle, and its direction along the flat face (left to right)."""
        (xa, ya), (xb, yb), (xc, yc), (xd, yd) = ((v["x"], v["y"]) for v in self.path)   # right, left, left, right
        left, right = (0.5 * (xb + xc), 0.5 * (yb + yc)), (0.5 * (xd + xa), 0.5 * (yd + ya))
        return _mid(left, right), _nrm(_sub(right, left))

    def channel_of(self, point: Point, surface: str = "top") -> int:
        """The channel a point of the lenticulated face lies in, where the plate now is: 1, 2... to the right
        of its axis, -1, -2... to the left (a point in a blend, the junction's side it is on)."""
        centre, e = self._frame()
        x = (point[0] - centre[0]) * e[0] + (point[1] - centre[1]) * e[1]
        ends = [(c.p2 if self.which == "entrance" else c.q2)[0] for c in self.march.channels]
        k = next((i + 1 for i, end in enumerate(ends) if abs(x) <= end), len(ends))
        return k if x >= 0.0 else -k

    def report(self) -> Dict[str, Any]:
        """The design in numbers (JSON-ready): per channel its ends and étendues, why the march stopped,
        both halves' étendue against the emitter's."""
        emitter = 2.0 * math.dist(self.e1, self.e2)
        return {"which": self.which, "faces": list(self.faces),
                "channels": [c.as_dict() | {"top": None, "bottom": None} for c in self.march.channels],
                "stopped": self.march.stopped, "detail": self.march.detail, "etendue": self.etendue,
                "emitter_etendue": emitter, "share_of_emitter": self.etendue / emitter}

    def _axis_points(self) -> Segment:
        """Two points the plate's mirror line bisects, as built."""
        return self.e1, self.e2

    def symmetry(self) -> "SymmetrySet":
        """The mirror symmetry the construction makes (`C-SYM-01`), about the emitter's bisector: the
        lenticulated face's Hermite points pair, the flat face's two ends pair.

        Raises:
            SymmetryError: The plate has no name.
        """
        from ..symmetry import bisector, mirrored_glass  # noqa: PLC0415
        label = "KT" if self.which == "entrance" else "KB"
        return mirrored_glass(self, bisector(*self._axis_points()), point_pairs=((label, label), ("FLAT", "FLAT")),
                              edge_pairs=((label, label), ("FLAT", "FLAT")))


def kohler_plates(scene: 'Scene', e1: Point, e2: Point, r1: Point, r2: Point, p0: Point, q0: Point,
                  faces: Sequence[float], blend_width: float, *, names: Tuple[str, str] = ("plate1", "plate2"),
                  **kw: Any) -> Tuple[KohlerPlate, KohlerPlate]:
    """Both plates of one design, named ``names`` (not added to the scene)."""
    return (KohlerPlate(scene, e1, e2, r1, r2, p0, q0, faces, blend_width, "entrance", name=names[0], **kw),
            KohlerPlate(scene, e1, e2, r1, r2, p0, q0, faces, blend_width, "exit", name=names[1], **kw))


# --- the periodic pair ------------------------------------------------------------------------------


class _FlatFrontOval(_PathOval):
    """`_PathOval` with F at infinity, straight above (``entering``) or straight below: the surface between A
    and B, two points of one height, on which the path from (or to) a level front plus W to G is the same."""

    def __init__(self, G: Point, layers: LayeredPath, entering: bool, A: Point, B: Point) -> None:
        self.G, self.layers, self.entering, self.A, self.B = G, layers, entering, A, B
        self.S = self._total(A)

    def _total(self, X: Point) -> float:
        return (self.layers.path(X, self.G) - X[1]) if self.entering else (self.layers.path(self.G, X) + X[1])

    def point(self, t: float) -> Point:
        if t in (0.0, 1.0):
            return self.A if t == 0.0 else self.B
        x, y = self.A[0] + t * (self.B[0] - self.A[0]), self.A[1]
        up = 1.0 if self.entering else -1.0
        for _ in range(50):                     # Newton: the path grows outward at n cos(a) - 1
            X = (x, y)
            slope = -self.layers.n * self.layers.direction(X, self.G)[1] if self.entering else \
                -self.layers.n * self.layers.direction(self.G, X)[1]
            step = (self.S - self._total(X)) / (slope - 1.0)
            y += up * step
            if abs(step) < 1e-14:
                break
        return (x, y)

    def normal(self, t: float) -> Point:
        X, down = self.point(t), (0.0, -1.0)
        if self.entering:
            return _nrm(rfnrm(down, self.layers.direction(X, self.G), 1.0, self.layers.n))
        return _nrm(rfnrm(self.layers.direction(self.G, X), down, self.layers.n, 1.0))


def _mismatch(pitch: float, half_angle_deg: float, n: float, glass: float, gap: float) -> float:
    """U2 − U1 of a cell: ``glass`` across both plates, junction level to junction level, and the gap."""
    U1 = 2.0 * pitch * math.sin(math.radians(half_angle_deg))
    layers = LayeredPath(n, 0.0, -gap)
    return 2.0 * (layers.path((0.0, glass), (pitch, -gap)) - layers.path((0.0, glass), (0.0, -gap))) - U1


def _widest(pitch: float, half_angle_deg: float, n: float) -> float:
    """The depth in the index n alone (no glass: 1) at which U1 = U2, `for_beam`'s closed form."""
    s = math.sin(math.radians(half_angle_deg)) / n
    return pitch * (1.0 - s * s) / (2.0 * s)


def _matched(pitch: float, half_angle_deg: float, n: float, *, gap: Optional[float] = None,
             thickness: Optional[float] = None) -> Tuple[float, float]:
    """(gap, thickness) of the pair with U1 = U2, from one of them: U2 falls as either grows."""
    solid, air = _widest(pitch, half_angle_deg, n), _widest(pitch, half_angle_deg, 1.0)
    if gap is not None:
        if not 0.0 < gap < air:
            raise KohlerError(f"the gap {gap:.4g} alone is too wide for cells of pitch {pitch:.4g} taking "
                              f"{half_angle_deg:g} degrees: above 0 and below {air:.4g}, or a wider pitch")
        root = _closing(lambda h: _mismatch(pitch, half_angle_deg, n, h, gap), 0.0, solid, 1e-15 * solid)
        return gap, 0.5 * (solid if root is None else root)       # None: the gap is nil to round-off
    if not 0.0 < thickness < 0.5 * solid:                                            # type: ignore[operator]
        raise KohlerError(f"plates {thickness:.4g} thick leave no gap for cells of pitch {pitch:.4g} taking "
                          f"{half_angle_deg:g} degrees: above 0 and below {0.5 * solid:.4g}")
    root = _closing(lambda g: _mismatch(pitch, half_angle_deg, n, 2.0 * thickness, g),   # type: ignore[operator]
                    1e-12 * air, air, 1e-15 * air)
    if root is None:
        raise KohlerError(f"no gap gives plates {thickness:.4g} thick U1 = U2")
    return root, thickness                                                           # type: ignore[return-value]


class PeriodicKohlerPlate(KohlerPlate):
    """
    One plate of a pair of periodic lenslet arrays, for a beam at infinity straight down (module notes): the
    pair steers the beam when plate 2 is shifted. ``which`` = ``"entrance"`` is plate 1, ``"exit"`` plate 2;
    both are built from the same arguments (`periodic_plates`).

    Args:
        scene: The scene.
        half_angle_deg: The half-angle the cells take, alpha: also the half-width of the beam they send out.
        beam_half_angle_deg: The half-angle of the beam that lights them, beta, below alpha. Their difference
            is the range to steer in.
        p0: The middle of plate 1's junctions' level (a junction).
        pitch: The cells' width.
        count: Cells each side of the axis.
        blend_width: As `KohlerPlate`.
        which, n, oval_points, name, partial_reflect: As `KohlerPlate`.
        gap, thickness: The air gap, or each plate's thickness at its junctions: one of them, and the other
            follows from U1 = U2.

    Attributes:
        gap, thickness: Both.
        focal_length: f, an exit cell's distance to its entrance cell's level read in air: h / n + gap.
        fill: c, the share of an exit cell the beam's image fills.
        clean_shift: The shift up to which no light crosses to a neighbour (paraxial).
        clean_tilt_deg: The tilt there.
        clean_turn_deg: The same for plate 2 turned about the axis in 3D, the array's half-width the radius.
        march: The right half's cells, as `KohlerPlate`'s.

    Raises:
        KohlerError: alpha and beta not as described, neither or both of gap and thickness, or a layout that
            cannot be matched.
    """

    type = 'PeriodicKohlerPlate'
    placement_points = ('p0',)

    def __init__(self, scene: 'Scene', half_angle_deg: float, beam_half_angle_deg: float, p0: Point, pitch: float,
                 count: int, blend_width: float, which: str = "entrance", n: float = 1.5,
                 gap: Optional[float] = None, thickness: Optional[float] = None, oval_points: int = 24,
                 name: Optional[str] = None, partial_reflect: bool = True) -> None:
        a, b, p, p0 = float(half_angle_deg), float(beam_half_angle_deg), float(pitch), _pt(p0)
        if which not in ("entrance", "exit"):
            raise KohlerError(f"which is 'entrance' or 'exit', got {which!r}")
        if not 0.0 < b < a < 90.0:
            raise KohlerError(f"the beam's half-angle is above 0 and below the cells', itself below 90 degrees; got "
                              f"a beam of {b:g} and cells of {a:g} (equal, the pair has no range to steer in)")
        if not p > 0.0:
            raise KohlerError(f"the pitch must be positive, got {pitch}")
        if int(count) != count or count < 1:
            raise KohlerError(f"a whole number of cells each side, at least one; got {count}")
        if not blend_width > 0.0:
            raise KohlerError(f"blend_width must be positive, got {blend_width}")
        if (gap is None) == (thickness is None):
            raise KohlerError("give the gap or the plates' thickness: one of them, and U1 = U2 fixes the other")
        g, t = _matched(p, a, n, gap=None if gap is None else float(gap),
                        thickness=None if thickness is None else float(thickness))
        self.half_angle_deg, self.beam_half_angle_deg, self.p0, self.pitch, self.count = a, b, p0, p, int(count)
        self.which, self.n_lens, self.blend_width, self.gap, self.thickness = (which, float(n), float(blend_width),
                                                                               g, t)
        self.axis_x = x0 = p0[0]
        yP, y1, y2, yQ = p0[1], p0[1] - t, p0[1] - t - g, p0[1] - 2.0 * t - g
        self.q0, self.faces = (x0, yQ), (y1, y2)
        layers = LayeredPath(n, y1, y2)

        def oval(k: int, entering: bool) -> _FlatFrontOval:
            level, other = (yP, yQ) if entering else (yQ, yP)
            return _FlatFrontOval(((k + 0.5) * p, other), layers, entering, (k * p, level), ((k + 1) * p, level))

        U1 = 2.0 * p * math.sin(math.radians(a))
        U2 = 2.0 * (layers.path((0.0, yP), (p, yQ)) - layers.path((0.0, yP), (0.0, yQ)))
        ovals = [(oval(k, True), oval(k, False)) for k in range(self.count)]
        channels = []
        for k, (top, bottom) in enumerate(ovals):
            ends = ((k * p, yP), ((k + 1) * p, yP), (k * p, yQ), ((k + 1) * p, yQ))
            residual = max(abs(o._total(o.B) - o.S) for o in (top, bottom))
            channels.append(KohlerChannel(*ends, U1, U2, U1, residual, tuple(top.sample(0.0, 1.0, oval_points)),
                                          tuple(bottom.sample(0.0, 1.0, oval_points))))
        self.march = KohlerMarch(tuple(channels), "count", f"{self.count} channels of pitch {p:.4g}",
                                 U1 * self.count)
        self.etendue = 2.0 * self.march.etendue
        sag = yQ - ovals[0][1].point(0.5)[1]
        self.focal_length = (2.0 * t + sag) / n + g
        self.fill = math.tan(math.radians(b)) / math.tan(math.radians(a))
        self.clean_shift = 0.5 * (1.0 - self.fill) * p
        self.clean_tilt_deg = math.degrees(math.atan2(self.clean_shift, self.focal_length))
        self.clean_turn_deg = math.degrees(0.5 * (1.0 - self.fill) / self.count)
        s = 0 if which == "entrance" else 1
        self._plate(scene, n, [o[s] for o in ovals], oval_points, name, partial_reflect)

    def report(self) -> Dict[str, Any]:
        """The design in numbers (JSON-ready)."""
        return {"which": self.which, "faces": list(self.faces), "pitch": self.pitch, "count": self.count,
                "half_angle_deg": self.half_angle_deg, "beam_half_angle_deg": self.beam_half_angle_deg,
                "gap": self.gap, "thickness": self.thickness, "focal_length": self.focal_length, "fill": self.fill,
                "clean_shift": self.clean_shift, "clean_tilt_deg": self.clean_tilt_deg,
                "clean_turn_deg": self.clean_turn_deg,
                "channels": [c.as_dict() | {"top": None, "bottom": None} for c in self.march.channels],
                "stopped": self.march.stopped, "detail": self.march.detail, "etendue": self.etendue}

    def as_built(self, scene: Optional['Scene'] = None, name: Optional[str] = None) -> "PeriodicKohlerPlate":
        """The same plate where its arguments put it, unmoved: in ``scene`` (default one of its own)."""
        from ...core.scene import Scene  # noqa: PLC0415
        return PeriodicKohlerPlate(scene or Scene(), self.half_angle_deg, self.beam_half_angle_deg, self.p0,
                                   self.pitch, self.count, self.blend_width, self.which, self.n_lens,
                                   thickness=self.thickness, name=name, partial_reflect=self.partialReflect)

    def places(self) -> Dict[str, Any]:
        """The pair's ``entrance`` and ``exit``, the level its little lenses meet at on each side, the same on either
        plate (`optical_elements.places`)."""
        from ..places import Place  # noqa: PLC0415
        down, width = (0.0, -1.0), 2.0 * self.count * self.pitch
        return {"entrance": Place(self.p0, down, width), "exit": Place(self.q0, down, width)}

    def _axis_points(self) -> Segment:
        w = self.count * self.pitch
        return (self.p0[0] - w, self.p0[1]), (self.p0[0] + w, self.p0[1])


def periodic_plates(scene: 'Scene', half_angle_deg: float, beam_half_angle_deg: float, p0: Point, pitch: float,
                    count: int, blend_width: float, *, names: Tuple[str, str] = ("plate1", "plate2"),
                    **kw: Any) -> Tuple[PeriodicKohlerPlate, PeriodicKohlerPlate]:
    """Both plates of one periodic pair (`PeriodicKohlerPlate`), named ``names`` (not added to the scene)."""
    args = (scene, half_angle_deg, beam_half_angle_deg, p0, pitch, count, blend_width)
    return (PeriodicKohlerPlate(*args, "entrance", name=names[0], **kw),
            PeriodicKohlerPlate(*args, "exit", name=names[1], **kw))


__all__ = ["KohlerPlate", "LayeredPath", "PeriodicKohlerPlate", "kohler_plates", "march_plates", "periodic_plates",
           "plate_channel"]
