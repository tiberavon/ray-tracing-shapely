"""
Python-specific module: vector flux -- the light field J of Lambertian sources, its potential G and its flow lines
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
PYTHON-SPECIFIC MODULE: vector flux
===============================================================================
The vector flux J says where light flows net, at every point of the plane
(Chaves, Introduction to Nonimaging Optics, Ch. 5; the irradiance vector D of
García-Botella, Winston and Jiang's Field Theory of Nonimaging Optics). In 2D, with the
basic radiance L* = L/n factored out,

    J = (integral dp2, -integral dp1) = n * integral (cos a, sin a) da

over the directions a of the light at the point (eq. 5.20, 5.22). For light
between two edge rays at a mutual angle 2 theta, J lies along their bisector
with |J| = 2 n sin(theta) (eq. 5.23, 5.39). Across a curve, dU = J . dc_N
(eq. 5.24, 5.27). J = 2 (-dG/dx2, dG/dx1) for a potential G (eq. 5.33), so
J . grad G = 0 and the lines of J, the *flow lines*, are the lines
G = constant. Away from sources div J = 0 (eq. 5.34), and flow lines never
cross. A mirror along a flow line does not change the field (Chaves Fig.
4.37; Field Theory Sec. 1.9): the Winston-Welford design method.

**The field** (`LambertianSegments`): straight Lambertian pieces in one
medium, each emitting to the left of its first end -> second end, with a
basic radiance of its own (default 1). An end may be at infinity,
``toward((dx, dy))``: the piece is then a half-line from its other end in
that direction, as the book makes the CPC from semi-infinite sources (Figs.
5.19-5.21). Seen from a point P, a piece sends light in one interval of
directions: from A->P to B->P for a segment, and to or from the direction
the half-line's far end is seen in for a half-line. Each interval
contributes n L* (sin b - sin a, cos a - cos b). A point behind a piece's
line sees none of it. The pieces may share ends (a source made of facets),
but must not hide one another: an overlap of two intervals seen from a point
is refused, since what is hidden is not computed here.

**Its potential** (`potential_G`): dG = (J . (-dx2, dx1)) / 2, integrated
along the straight line from a reference point (Gauss-Legendre). So
U(ref -> P) = 2 (G(P) - G(ref)) across that line (eq. 4.55). For one segment
seen whole, G = (n/2)([P, A] - [P, B]), up to a constant.

**Flow lines** (`flow_line`): dX/ds = J/|J|, by fourth-order Runge-Kutta at a
fixed step. The edges a point sees are its *zone* (`zone`); where the zone
changes the field is made by other edges, and the line follows another law,
a hyperbola in one zone, a parabola or a straight line in the next (Chaves
Figs. 4.41-4.42, 5.20). J is continuous there, so a line goes on across: the
crossing is found by bisection, kept in the line's ``boundaries``, and a
tangent that jumps at it is refused (the line stops, saying so). With
``stop_at_zone`` the line ends at its first crossing instead: a mirror
designed on one zone's law ends there. A line also stops at its length, at
the edge of a box, where |J| is zero, or on a source piece, where it begins.
`flow_lines_by_etendue` starts k + 1 lines at the points that divide a cut
across the field into equal etendue: neighbours hold the same etendue
between them, and, for a uniform Lambertian source, the same power.

Units: lengths in scene units, J in units of L* (a 2D etendue per unit
length, so |J| <= 2n), angles in degrees at the boundary.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .etendue import EtendueError, _index, _point

XY = Tuple[float, float]
Box = Tuple[float, float, float, float]
End = Union[XY, Dict[str, Any]]

#: Angles closer than this (radians) count as the same direction: two facets sharing an end.
_ANGLE_TOL = 1e-12
#: How far a zone crossing is located along a step, as a fraction of the step.
_CROSSING_TOL = 1e-10
#: The largest turn of J's direction across a zone boundary that still counts as continuous.
_TANGENT_JUMP_TOL = 1e-6
#: Gauss-Legendre nodes and weights on [-1, 1], 8 points.
_GL_X = (-0.9602898564975363, -0.7966664774136267, -0.5255324099163290, -0.1834346424956498,
         0.1834346424956498, 0.5255324099163290, 0.7966664774136267, 0.9602898564975363)
_GL_W = (0.1012285362903763, 0.2223810344533745, 0.3137066458778873, 0.3626837833783620,
         0.3626837833783620, 0.3137066458778873, 0.2223810344533745, 0.1012285362903763)


class FieldError(EtendueError):
    """A field, a point or a flow line that cannot be computed, with the reason."""


def toward(direction: Sequence[float]) -> Dict[str, List[float]]:
    """An end at infinity, in ``direction`` from the piece's other end (JSON-ready)."""
    return {"toward": [float(direction[0]), float(direction[1])]}


@dataclass(frozen=True)
class Interval:
    """The directions of the light one piece sends to a point: from ``a`` to ``b`` (radians,
    ``a < b``, counter-clockwise), bounded by the edge rays from ``edge_a`` and ``edge_b``."""
    a: float
    b: float
    radiance: float
    edge_a: str
    edge_b: str
    point_a: Optional[XY] = None
    point_b: Optional[XY] = None

    @property
    def half_angle(self) -> float:
        return 0.5 * (self.b - self.a)


@dataclass(frozen=True)
class _Piece:
    """A source piece: its ends (``None`` where at infinity) and, for a half-line, the unit
    direction from its finite end toward the infinite one."""
    a: Optional[XY]
    b: Optional[XY]
    d: Optional[XY]
    radiance: float
    label: str

    def far(self, length: float) -> Tuple[XY, XY]:
        """The piece as a segment, an infinite end replaced by a point ``length`` away."""
        if self.a is None:
            return (self.b[0] + length * self.d[0], self.b[1] + length * self.d[1]), self.b
        if self.b is None:
            return self.a, (self.a[0] + length * self.d[0], self.a[1] + length * self.d[1])
        return self.a, self.b


def _end(value: Any, what: str) -> Tuple[Optional[XY], Optional[XY]]:
    """(point, None) for a finite end, (None, unit direction) for one at infinity."""
    if isinstance(value, dict):
        if set(value) != {"toward"}:
            raise FieldError(f"{what} is a point (x, y) or {{'toward': (dx, dy)}}, got {value!r}")
        d = _point(value["toward"], f"{what}'s direction")
        m = math.hypot(*d)
        if m == 0.0:
            raise FieldError(f"{what} is at infinity in a zero direction")
        return None, (d[0] / m, d[1] / m)
    return _point(value, what), None


def _cross(u: XY, v: XY) -> float:
    return u[0] * v[1] - u[1] * v[0]


def _dot(u: XY, v: XY) -> float:
    return u[0] * v[0] + u[1] * v[1]


class LambertianSegments:
    """A field made of straight Lambertian pieces (segments or half-lines) in one medium.

    Args:
        segments: Each a pair of ends; it emits to the left of first -> second
            end. An end is a point (x, y), or ``toward((dx, dy))``: at infinity
            in that direction from the other end. At most one end of a piece is
            at infinity.
        n: The medium's index.
        radiance: The basic radiance L* of every piece, or one per piece.
        labels: A name per piece (default ``"S0"``, ``"S1"``, ...); its edges
            are ``"<label>.A"`` (first end) and ``"<label>.B"``.
        obstacles: Opaque objects between the pieces and the points the field is
            taken at: each a list of points, two for a segment, three or more
            for a closed polygon. A point sees a piece only where no obstacle
            is in the way; the edge rays an obstacle's corner bounds are named
            ``"O<k>.v<i>"``.

    Raises:
        FieldError: No pieces, a piece of zero length or with both ends at
            infinity, an index or a radiance that is not positive, or labels
            that do not match.
    """

    def __init__(self, segments: Sequence[Tuple[End, End]], n: float = 1.0,
                 radiance: Union[float, Sequence[float]] = 1.0,
                 labels: Optional[Sequence[str]] = None,
                 obstacles: Sequence[Sequence[Sequence[float]]] = ()) -> None:
        try:
            self.n = _index(n)
        except EtendueError as exc:
            raise FieldError(str(exc)) from exc
        count = len(segments)
        if not count:
            raise FieldError("a field needs at least one segment")
        values = [radiance] * count if isinstance(radiance, (int, float)) else list(radiance)
        if len(values) != count:
            raise FieldError(f"{len(values)} radiances for {count} segments")
        for k, L in enumerate(values):
            if not (math.isfinite(float(L)) and float(L) > 0.0):
                raise FieldError(f"segment {k}'s radiance must be positive, got {L!r}")
        self.labels = list(labels) if labels is not None else [f"S{k}" for k in range(count)]
        if len(self.labels) != count or len(set(self.labels)) != count:
            raise FieldError(f"labels must be {count} distinct names, got {self.labels!r}")
        self.pieces: List[_Piece] = []
        for k, seg in enumerate(segments):
            try:
                first, second = seg
            except (TypeError, ValueError) as exc:
                raise FieldError(f"segment {k} is a pair of ends, got {seg!r}") from exc
            a, da = _end(first, f"segment {k}'s first end")
            b, db = _end(second, f"segment {k}'s second end")
            if a is None and b is None:
                raise FieldError(f"segment {k} has both ends at infinity: a whole line is not a source here")
            if a is not None and b is not None and a == b:
                raise FieldError(f"segment {k} has zero length: both ends at {a}")
            self.pieces.append(_Piece(a, b, da if a is None else db, float(values[k]), self.labels[k]))
        self.radiance = [p.radiance for p in self.pieces]
        self.obstacles: List[List[XY]] = []
        for k, ob in enumerate(obstacles):
            pts = [_point(q, f"obstacle {k}'s point") for q in ob]
            if len(pts) < 2:
                raise FieldError(f"obstacle {k} needs two points (a segment) or three or more (a polygon)")
            self.obstacles.append(pts)
        self._spec = [[list(p.a) if p.a is not None else toward(p.d),
                       list(p.b) if p.b is not None else toward(p.d)] for p in self.pieces]

    @property
    def segments(self) -> List[List[Any]]:
        """The pieces as given: ends as points or ``{"toward": ...}`` (JSON-ready)."""
        return [list(s) for s in self._spec]

    def as_dict(self) -> Dict[str, Any]:
        out = {"segments": self.segments, "n": self.n, "radiance": self.radiance, "labels": self.labels}
        if self.obstacles:
            out["obstacles"] = [[list(q) for q in ob] for ob in self.obstacles]
        return out

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LambertianSegments":
        """A field from its description: ``as_dict``'s, or a designed element's ``design_field()``."""
        if not isinstance(data, dict) or "segments" not in data:
            raise FieldError(f"a field is {{'segments': [...], 'n'?, 'radiance'?, 'labels'?}}, got {data!r}")
        return cls(data["segments"], n=data.get("n", 1.0), radiance=data.get("radiance", 1.0),
                   labels=data.get("labels"), obstacles=data.get("obstacles", ()))

    def intervals(self, P: XY) -> List[Interval]:
        """The intervals of directions of the light reaching P, one per piece that sees it.

        Raises:
            FieldError: P on a piece, or two pieces overlapping as seen from P
                (one hides the other).
        """
        P = _point(P, "P")
        out: List[Interval] = []
        for pc in self.pieces:
            iv = _interval(pc, P)
            if iv is not None and iv.b - iv.a > _ANGLE_TOL:      # a piece seen edge-on sends nothing
                out.extend(_unblocked(iv, pc, P, self.obstacles) if self.obstacles else [iv])
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                if _overlap(out[i], out[j]):
                    raise FieldError(f"seen from {P}, segments {out[i].edge_a[:-2]} and {out[j].edge_a[:-2]} "
                                     "overlap: one hides the other, which this field does not compute")
        return out


def _interval(pc: _Piece, P: XY) -> Optional[Interval]:
    """The interval piece `pc` sends to P, or None if P is behind it."""
    name, L = pc.label, pc.radiance
    if pc.a is not None and pc.b is not None:
        u, v = (P[0] - pc.a[0], P[1] - pc.a[1]), (P[0] - pc.b[0], P[1] - pc.b[1])
        if math.hypot(*u) == 0.0 or math.hypot(*v) == 0.0:
            raise FieldError(f"P {P} is an end of segment {name}: the field is singular there")
        c = _cross(u, v)                       # > 0 when P is on the segment's left (its front)
        if c <= 0.0:
            if abs(c) <= 1e-15 * math.hypot(*u) * math.hypot(*v) and _dot(u, v) < 0.0:
                raise FieldError(f"P {P} lies on segment {name}: the field is singular there")
            return None
        a = math.atan2(u[1], u[0])
        return Interval(a, a + math.atan2(c, _dot(u, v)), L, f"{name}.A", f"{name}.B", pc.a, pc.b)
    O = pc.b if pc.a is None else pc.a
    u = (P[0] - O[0], P[1] - O[1])
    if math.hypot(*u) == 0.0:
        raise FieldError(f"P {P} is the end of half-line {name}: the field is singular there")
    back = (-pc.d[0], -pc.d[1])                # the direction its light comes from far away
    if pc.a is None:                           # infinity -> O: it runs along -d
        c = _cross(back, u)
        if c <= 0.0:
            if abs(c) <= 1e-15 * math.hypot(*u) and _dot(u, pc.d) > 0.0:
                raise FieldError(f"P {P} lies on half-line {name}: the field is singular there")
            return None
        a = math.atan2(back[1], back[0])
        return Interval(a, a + math.atan2(c, _dot(back, u)), L, f"{name}.A", f"{name}.B", None, O)
    c = _cross(pc.d, u)                        # O -> infinity: it runs along d
    if c <= 0.0:
        if abs(c) <= 1e-15 * math.hypot(*u) and _dot(u, pc.d) > 0.0:
            raise FieldError(f"P {P} lies on half-line {name}: the field is singular there")
        return None
    a = math.atan2(u[1], u[0])
    return Interval(a, a + math.atan2(_cross(u, back), _dot(u, back)), L, f"{name}.A", f"{name}.B", O, None)


def _obstacle_edges(obstacles: Sequence[Sequence[XY]]) -> List[Tuple[XY, XY]]:
    out = []
    for ob in obstacles:
        n = len(ob)
        out.extend((ob[i], ob[i + 1]) for i in range(n - 1))
        if n >= 3:
            out.append((ob[-1], ob[0]))
    return out


def _ray_hits(P: XY, d: XY, reach: float, edges: Sequence[Tuple[XY, XY]]) -> bool:
    """Whether the ray from P along d meets an edge closer than ``reach``."""
    for a, b in edges:
        e = (b[0] - a[0], b[1] - a[1])
        den = _cross(d, e)
        if den == 0.0:
            continue
        w = (a[0] - P[0], a[1] - P[1])
        t = _cross(w, e) / den                 # along the ray
        s = _cross(w, d) / den                 # along the edge
        if 1e-12 < t < reach * (1 - 1e-12) and -1e-12 <= s <= 1 + 1e-12:
            return True
    return False


def _reach(P: XY, d: XY, pc: _Piece) -> float:
    """How far from P, along ``d`` (back toward where the light comes from), the piece lies
    (infinity for a far end)."""
    if pc.a is not None and pc.b is not None:
        e = (pc.b[0] - pc.a[0], pc.b[1] - pc.a[1])
        den = _cross(d, e)
        if den == 0.0:
            return math.inf
        w = (pc.a[0] - P[0], pc.a[1] - P[1])
        return max(_cross(w, e) / den, 0.0)
    O = pc.a if pc.a is not None else pc.b
    den = _cross(d, pc.d)
    if den == 0.0:
        return math.inf
    w = (O[0] - P[0], O[1] - P[1])
    t = _cross(w, pc.d) / den
    return t if t > 0 else math.inf


def _unblocked(iv: Interval, pc: _Piece, P: XY, obstacles: Sequence[Sequence[XY]]) -> List[Interval]:
    """The parts of ``iv`` no obstacle hides from P: split at every obstacle corner seen inside it,
    each part tested along its middle direction, the visible ones merged, each end named by the
    piece end or the obstacle corner that bounds it."""
    from shapely.geometry import Point, Polygon  # noqa: PLC0415
    for k, ob in enumerate(obstacles):
        if len(ob) >= 3 and Polygon(ob).contains(Point(P)):
            raise FieldError(f"P {P} is inside obstacle {k}: no light reaches it")
    cuts = [(iv.a, iv.edge_a, iv.point_a), (iv.b, iv.edge_b, iv.point_b)]
    for k, ob in enumerate(obstacles):
        for i, v in enumerate(ob):
            if v == P:
                continue
            th = math.atan2(v[1] - P[1], v[0] - P[0]) + math.pi       # light from v travels along this
            d = (th - iv.a) % (2.0 * math.pi)
            if _ANGLE_TOL < d < (iv.b - iv.a) - _ANGLE_TOL:
                cuts.append((iv.a + d, f"O{k}.v{i}", v))
    cuts.sort(key=lambda c: c[0])
    edges = _obstacle_edges(obstacles)
    out: List[Interval] = []
    for (a, ea, pa), (b, eb, pb) in zip(cuts, cuts[1:]):
        if b - a <= _ANGLE_TOL:
            continue
        mid = 0.5 * (a + b)
        back = (-math.cos(mid), -math.sin(mid))                         # from P toward the source
        if _ray_hits(P, back, _reach(P, back, pc), edges):
            continue
        if out and abs(out[-1].b - a) <= _ANGLE_TOL:
            last = out.pop()
            out.append(Interval(last.a, b, iv.radiance, last.edge_a, eb, last.point_a, pb))
        else:
            out.append(Interval(a, b, iv.radiance, ea, eb, pa, pb))
    return out


def _inside(theta: float, iv: Interval) -> bool:
    d = (theta - iv.a) % (2.0 * math.pi)
    return _ANGLE_TOL < d < (iv.b - iv.a) - _ANGLE_TOL


def _overlap(p: Interval, q: Interval) -> bool:
    """Whether two intervals share more than an end (two facets meeting at a corner share one)."""
    same_start = abs((p.a - q.a + math.pi) % (2.0 * math.pi) - math.pi) < _ANGLE_TOL
    return same_start or _inside(q.a, p) or _inside(q.b, p) or _inside(p.a, q) or _inside(p.b, q)


def vector_flux(field: LambertianSegments, P: XY) -> XY:
    """J at P (Chaves eq. 5.20, 5.43-5.44), in units of the basic radiance: n sum L*_k (sin b - sin a, cos a - cos b)."""
    j1 = j2 = 0.0
    for iv in field.intervals(P):
        j1 += iv.radiance * (math.sin(iv.b) - math.sin(iv.a))
        j2 += iv.radiance * (math.cos(iv.a) - math.cos(iv.b))
    return field.n * j1, field.n * j2


def vector_flux_grid(field: LambertianSegments, X: Any, Y: Any) -> Tuple[Any, Any]:
    """J at every point of the arrays X, Y (any shape), as two arrays of that shape: `vector_flux`
    over a grid at once (numpy), each piece's interval computed for all points together. A point
    on a piece, where the field is singular, reads NaN; where pieces overlap as seen from a point
    the sum is returned, not refused. With obstacles each point's visibility is found one at a time
    (`intervals`), as `vector_flux` does.
    """
    import numpy as np  # noqa: PLC0415
    X, Y = np.asarray(X, dtype=float), np.asarray(Y, dtype=float)
    if X.shape != Y.shape:
        raise FieldError(f"X and Y must have one shape, got {X.shape} and {Y.shape}")
    if field.obstacles:
        jx, jy = np.empty(X.shape), np.empty(X.shape)
        for idx in np.ndindex(X.shape):
            try:
                jx[idx], jy[idx] = vector_flux(field, (float(X[idx]), float(Y[idx])))
            except FieldError:
                jx[idx] = jy[idx] = np.nan
        return jx, jy
    j1, j2 = np.zeros(X.shape), np.zeros(X.shape)
    bad = np.zeros(X.shape, dtype=bool)
    for pc in field.pieces:
        L = pc.radiance
        if pc.a is not None and pc.b is not None:
            ux, uy = X - pc.a[0], Y - pc.a[1]
            vx, vy = X - pc.b[0], Y - pc.b[1]
            c = ux * vy - uy * vx
            on = (c <= 0) & (np.abs(c) <= 1e-15 * np.hypot(ux, uy) * np.hypot(vx, vy)) & (ux * vx + uy * vy < 0)
            bad |= on | ((ux == 0) & (uy == 0)) | ((vx == 0) & (vy == 0))
            seen = c > 0
            a = np.arctan2(uy, ux)
            b = a + np.arctan2(c, ux * vx + uy * vy)
        else:
            O = pc.b if pc.a is None else pc.a
            ux, uy = X - O[0], Y - O[1]
            bad |= (ux == 0) & (uy == 0)
            dx, dy = pc.d
            if pc.a is None:                                   # infinity -> O
                bx, by = -dx, -dy
                c = bx * uy - by * ux
                seen = c > 0
                a = np.full(X.shape, math.atan2(by, bx))
                b = a + np.arctan2(c, bx * ux + by * uy)
            else:                                              # O -> infinity
                c = dx * uy - dy * ux
                seen = c > 0
                a = np.arctan2(uy, ux)
                b = a + np.arctan2(ux * (-dy) - uy * (-dx), ux * (-dx) + uy * (-dy))
        keep = seen & ((b - a) > _ANGLE_TOL)
        j1 += np.where(keep, L * (np.sin(b) - np.sin(a)), 0.0)
        j2 += np.where(keep, L * (np.cos(a) - np.cos(b)), 0.0)
    j1, j2 = field.n * j1, field.n * j2
    j1[bad], j2[bad] = np.nan, np.nan
    return j1, j2


def half_angle_deg(field: LambertianSegments, P: XY) -> float:
    """The half-angle theta of the light at P, from |J| = 2 n sin(theta) (eq. 5.39), degrees.

    For light in one interval of unit radiance it is half the interval; with
    several intervals, or another radiance, it is the half-angle of the one
    interval that would give the same |J|.
    """
    j1, j2 = vector_flux(field, P)
    return math.degrees(math.asin(max(-1.0, min(1.0, math.hypot(j1, j2) / (2.0 * field.n)))))


def zone(field: LambertianSegments, P: XY) -> Tuple[str, ...]:
    """The edges that bound the light at P, sorted: P's zone (Chaves Sec. 4.10, Figs. 4.41-4.42).

    Two pieces meeting at a corner seen from P bound one interval together, so
    the corner is not an edge of the light: only the outer ends count.
    """
    ivs = sorted(field.intervals(P), key=lambda iv: iv.a)
    edges = []
    for iv in ivs:
        joined_before = any(abs((iv.a - o.b + math.pi) % (2 * math.pi) - math.pi) < 1e-9 for o in ivs if o is not iv)
        joined_after = any(abs((o.a - iv.b + math.pi) % (2 * math.pi) - math.pi) < 1e-9 for o in ivs if o is not iv)
        if not joined_before:
            edges.append(iv.edge_a)
        if not joined_after:
            edges.append(iv.edge_b)
    return tuple(sorted(edges))


def _segment_hits(p: XY, q: XY, pc: _Piece) -> bool:
    """Whether the segment p-q meets piece `pc` (a half-line included)."""
    O = pc.a if pc.a is not None else pc.b
    if pc.a is not None and pc.b is not None:
        d, smax = (pc.b[0] - pc.a[0], pc.b[1] - pc.a[1]), 1.0
    else:
        d, smax = pc.d, math.inf
    r = (q[0] - p[0], q[1] - p[1])
    den = _cross(r, d)
    w = (O[0] - p[0], O[1] - p[1])
    if den == 0.0:
        return False                           # parallel: a line along a source is not crossing it
    t = _cross(w, d) / den
    s = _cross(w, r) / den
    return 0.0 <= t <= 1.0 and 0.0 <= s <= smax


def _crosses_source(field: LambertianSegments, p: XY, q: XY) -> Optional[str]:
    for pc in field.pieces:
        if _segment_hits(p, q, pc):
            return pc.label
    return None


def potential_G(field: LambertianSegments, P: XY, reference: XY, panels: int = 64) -> float:
    """G(P) - G(reference), from dG = J . (-dx2, dx1) / 2 along the straight line between them.

    The etendue crossing that line is ``2 * |G(P) - G(reference)|`` (eq. 4.55),
    when J crosses it one way all along.

    Raises:
        FieldError: The line passes through a source piece, where G jumps.
    """
    P, R = _point(P, "P"), _point(reference, "reference")
    hit = _crosses_source(field, R, P)
    if hit is not None:
        raise FieldError(f"the line from {R} to {P} crosses source segment {hit}: G is not continuous across it")
    dx, dy = P[0] - R[0], P[1] - R[1]
    total = 0.0
    for k in range(panels):
        t0, t1 = k / panels, (k + 1) / panels
        mid, half = 0.5 * (t0 + t1), 0.5 * (t1 - t0)
        for x, w in zip(_GL_X, _GL_W):
            t = mid + half * x
            j1, j2 = vector_flux(field, (R[0] + t * dx, R[1] + t * dy))
            total += w * half * (-j1 * dy + j2 * dx)
    return 0.5 * total


@dataclass
class FlowLine:
    """A flow line: its points, the unit J at each, the zone at each, the points where it
    crossed from one zone to the next, its length and why it stopped."""
    points: List[XY] = field(default_factory=list)
    tangents: List[XY] = field(default_factory=list)
    zones: List[Tuple[str, ...]] = field(default_factory=list)
    boundaries: List[XY] = field(default_factory=list)
    length: float = 0.0
    stopped: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _unit_J(field: LambertianSegments, X: XY) -> Optional[XY]:
    j1, j2 = vector_flux(field, X)
    m = math.hypot(j1, j2)
    return None if m < 1e-14 else (j1 / m, j2 / m)


def _rk4(field: LambertianSegments, X: XY, h: float) -> Optional[XY]:
    k1 = _unit_J(field, X)
    if k1 is None:
        return None
    k2 = _unit_J(field, (X[0] + 0.5 * h * k1[0], X[1] + 0.5 * h * k1[1]))
    if k2 is None:
        return None
    k3 = _unit_J(field, (X[0] + 0.5 * h * k2[0], X[1] + 0.5 * h * k2[1]))
    if k3 is None:
        return None
    k4 = _unit_J(field, (X[0] + h * k3[0], X[1] + h * k3[1]))
    if k4 is None:
        return None
    return (X[0] + h / 6.0 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]),
            X[1] + h / 6.0 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]))


def _crossing(field: LambertianSegments, X: XY, z0: Tuple[str, ...], step: float) -> Tuple[float, XY]:
    """Where, along the step from X, the zone stops being z0: the fraction of the step and the
    point, each trial point an RK4 step of that fraction, so the crossing is on the line."""
    lo, hi = 0.0, 1.0
    Z = _rk4(field, X, step)
    while (hi - lo) > _CROSSING_TOL:
        mid = 0.5 * (lo + hi)
        Y = _rk4(field, X, mid * step)
        if Y is not None and zone(field, Y) == z0:
            lo = mid
        else:
            hi, Z = mid, Y
    return hi, (Z if Z is not None else _rk4(field, X, hi * step))


def _trace(field: LambertianSegments, start: XY, h: float, max_length: float,
           box: Optional[Box], stop_at_zone: bool) -> FlowLine:
    line = FlowLine()
    X = start
    z0 = zone(field, X)
    t = _unit_J(field, X)
    if t is None:
        line.points, line.stopped = [X], "no light at the start"
        return line
    line.points, line.tangents, line.zones = [X], [t], [z0]
    while line.length + 1e-12 < max_length:
        step = min(abs(h), max_length - line.length) * (1.0 if h > 0 else -1.0)
        t = line.tangents[-1]
        # Look one Euler step ahead: RK4's inner points would sample the dark side of the source.
        if _crosses_source(field, X, (X[0] + 1.5 * step * t[0], X[1] + 1.5 * step * t[1])) is not None:
            line.stopped = "source"
            return line
        try:
            Y = _rk4(field, X, step)
            zY = zone(field, Y) if Y is not None else None
        except FieldError as exc:
            line.stopped = f"field: {exc}"
            return line
        if Y is None:
            line.stopped = "no light"
            return line
        if box is not None and not (box[0] <= Y[0] <= box[2] and box[1] <= Y[1] <= box[3]):
            line.stopped = "box"
            return line
        if zY != z0:
            frac, Z = _crossing(field, X, z0, step)
            if Z is None:
                line.stopped = "no light"
                return line
            e = 4 * _CROSSING_TOL * abs(step)
            tz = _unit_J(field, Z)
            before = _unit_J(field, (Z[0] - e * tz[0], Z[1] - e * tz[1])) if tz else None
            after = _unit_J(field, (Z[0] + e * tz[0], Z[1] + e * tz[1])) if tz else None
            if before is None or after is None:
                line.stopped = "no light"
                return line
            jump = abs(math.atan2(_cross(before, after), _dot(before, after)))
            line.points.append(Z)
            line.tangents.append(after)
            line.zones.append(zone(field, (Z[0] + e * tz[0] * (1 if step > 0 else -1),
                                           Z[1] + e * tz[1] * (1 if step > 0 else -1))))
            line.boundaries.append(Z)
            line.length += frac * abs(step)
            if jump > _TANGENT_JUMP_TOL:
                line.stopped = f"tangent jump of {math.degrees(jump):.3g} degrees at a zone boundary"
                return line
            if stop_at_zone:
                line.stopped = "zone"
                return line
            X, z0 = Z, line.zones[-1]
            continue
        tY = _unit_J(field, Y)
        if tY is None:
            line.stopped = "no light"
            return line
        line.points.append(Y)
        line.tangents.append(tY)
        line.zones.append(zY)
        line.length += abs(step)
        X = Y
    line.stopped = "length"
    return line


def flow_line(field: LambertianSegments, start: XY, step: float = 0.01, max_length: float = 10.0,
              box: Optional[Box] = None, direction: str = "forward", stop_at_zone: bool = False) -> FlowLine:
    """The flow line through ``start``: dX/ds = J/|J| by RK4 at a fixed step.

    Args:
        field: The field.
        start: The first point.
        step: The step, scene units (positive).
        max_length: How far to go each way.
        box: (xmin, ymin, xmax, ymax), where the line stops; none by default.
        direction: ``"forward"`` (along J), ``"backward"``, or ``"both"`` (the
            backward part reversed, then the forward part: one line, along J).
        stop_at_zone: End the line where it first leaves its starting zone,
            instead of going on by the next zone's law.

    Returns:
        The line; ``stopped`` says why it ended (``"length"``, ``"box"``,
        ``"zone"``, ``"no light"``, ``"source"`` (it reached a source piece, where
        a flow line begins), or a tangent jump at a zone boundary); for
        ``"both"``, the two reasons ``"backward/forward"``.

    Raises:
        FieldError: A step or length that is not positive, an unknown
            direction, or a start where the field cannot be computed.
    """
    start = _point(start, "start")
    if not (step > 0.0 and math.isfinite(step)):
        raise FieldError(f"step must be positive, got {step!r}")
    if not (max_length > 0.0 and math.isfinite(max_length)):
        raise FieldError(f"max_length must be positive, got {max_length!r}")
    if direction not in ("forward", "backward", "both"):
        raise FieldError(f"direction is 'forward', 'backward' or 'both', got {direction!r}")
    if direction == "forward":
        return _trace(field, start, step, max_length, box, stop_at_zone)
    back = _trace(field, start, -step, max_length, box, stop_at_zone)
    if direction == "backward":
        return back
    fwd = _trace(field, start, step, max_length, box, stop_at_zone)
    return FlowLine(points=back.points[::-1] + fwd.points[1:], tangents=back.tangents[::-1] + fwd.tangents[1:],
                    zones=back.zones[::-1] + fwd.zones[1:], boundaries=back.boundaries[::-1] + fwd.boundaries,
                    length=back.length + fwd.length, stopped=f"{back.stopped}/{fwd.stopped}")


@dataclass
class EtendueCut:
    """Flow lines at equal etendue across a cut: the start points, the etendue from the cut's
    first end to each, the total, and the lines."""
    starts: List[XY]
    etendue: List[float]
    total: float
    lines: List[FlowLine]


def flow_lines_by_etendue(field: LambertianSegments, across: Tuple[XY, XY], k: int, step: float = 0.01,
                          max_length: float = 10.0, box: Optional[Box] = None) -> EtendueCut:
    """k + 1 flow lines through the points dividing a cut into k parts of equal etendue.

    Args:
        field: The field.
        across: The cut (Q1, Q2), crossed by J one way all along.
        k: How many parts (at least 1).
        step, max_length, box: As `flow_line`; each line goes both ways.

    Returns:
        The starts (Q1 first, Q2 last), the etendue from Q1 to each, and the lines.

    Raises:
        FieldError: k below 1, or a cut that J crosses both ways (the etendue
            from Q1 is then not monotonic, and equal parts are not defined).
    """
    if int(k) != k or k < 1:
        raise FieldError(f"k must be a whole number of parts, at least 1, got {k!r}")
    k = int(k)
    Q1, Q2 = _point(across[0], "the cut's first end"), _point(across[1], "the cut's second end")

    def at(s: float) -> XY:
        return (Q1[0] + s * (Q2[0] - Q1[0]), Q1[1] + s * (Q2[1] - Q1[1]))

    def U(s: float) -> float:
        return 2.0 * potential_G(field, at(s), Q1, panels=max(4, int(64 * s) + 1)) if s > 0.0 else 0.0

    samples = [U(i / 64) for i in range(65)]
    sign = 1.0 if samples[-1] >= 0.0 else -1.0
    if any(sign * (b - a) < -1e-12 * abs(samples[-1]) for a, b in zip(samples, samples[1:])):
        raise FieldError("J crosses the cut both ways: the etendue from its first end is not monotonic")
    total = abs(samples[-1])
    starts, values = [Q1], [0.0]
    for i in range(1, k):
        target = total * i / k
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            if sign * U(mid) < target:
                lo = mid
            else:
                hi = mid
        starts.append(at(0.5 * (lo + hi)))
        values.append(target)
    starts.append(Q2)
    values.append(total)
    lines = [flow_line(field, s, step, max_length, box, direction="both") for s in starts]
    return EtendueCut(starts=starts, etendue=values, total=total, lines=lines)


__all__ = ["EtendueCut", "FieldError", "FlowLine", "Interval", "LambertianSegments", "flow_line",
           "flow_lines_by_etendue", "half_angle_deg", "potential_G", "toward", "vector_flux", "vector_flux_grid",
           "zone"]
