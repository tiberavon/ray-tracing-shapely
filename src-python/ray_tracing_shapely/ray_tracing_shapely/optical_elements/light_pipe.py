"""
Python-specific module: light_pipe -- a round light pipe from its centre line, its diameter and its tip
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
PYTHON-SPECIFIC MODULE: light pipe
===============================================================================
A round light pipe (a silicone or acrylic rod that guides light by total
internal reflection) as a labelled 2D glass: its meridional section, built
from a **centre line** of straight runs and circular arcs, a **diameter**, and
a **tip** at the far end. The pipe declares its centre line, so the 3D side
can sweep a circle along it (a bent pipe), or revolve the section when the
centre line is straight.

The centre line starts at ``position`` (the input face's centre) heading at
``rotation`` degrees from +x, and is a list of segments:

    ("line", length)              a straight run
    ("arc", radius, angle_deg)    a bend of centre-line radius ``radius``;
                                  positive angles turn left (counter-clockwise)

Each wall is the centre line offset by half the diameter: a straight run's
wall is straight, a bend's walls are arcs of radius R + D/2 (outside) and
R - D/2 (inside), exact arcs in the glass path. The last segment may widen
or narrow linearly to ``end_diameter`` (a flare); it must then be a line.

The tip, in its own frame (u along the last segment's direction, 0 at the end
plane; v across, -D/2 on the right wall):

    "flat"                 the end plane
    "concave", sag         a circular dimple, ``sag`` deep at the axis
    "convex", sag          a dome, ``sag`` high
    "notch", w, h          a V-notch: half-width ``w``, depth ``h``
    "cone", h              a pointed tip, ``h`` long

The input face (the **entry**) takes the same shapes, mirrored: a dome or a
cone stands out of the pipe towards the source, a dimple or a notch is cut
into it, ``u`` measured outwards from the input face's plane. A shaped entry
is for a straight pipe: a bent pipe's 3D sweep builds a flat input face.

Edge labels: ``IN`` the input face (a shaped entry's dome, dimple or flanks),
``IN_RIM`` an entry notch's flat ring; ``W1``, ``W2``, ... the walls of the
centre line's segments (both sides share a label); ``TIP`` the end face (a
dome, a dimple, a cone's or a notch's flanks), ``TIP_RIM`` a notch's flat
ring. Every edge refracts (``Mechanism.REFRACT``: bare glass; total internal
reflection is part of refraction). A finish set on a label
(``set_finish("W2", LambertianFinish(...))``) frosts that part of the pipe in
2D and, through the profile, in 3D.

The outline is the light-pipe study's ``pipe_path`` for the same parameters
(a left-turning bend, the study's tips), point for point.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, ClassVar, Dict, List, Optional, Sequence, Tuple, Union

from .prisms.base_prism import BasePrism
from .roles import Mechanism, Role

XY = Tuple[float, float]

#: The tips a pipe can end in, and the parameters each takes.
TIPS: Dict[str, Tuple[str, ...]] = {"flat": (), "concave": ("sag",), "convex": ("sag",), "notch": ("w", "h"),
                                   "cone": ("h",)}


def _rot(v: XY, ang: float) -> XY:
    c, s = math.cos(ang), math.sin(ang)
    return (c * v[0] - s * v[1], s * v[0] + c * v[1])


def _tip_points(kind: str, a: float, params: Dict[str, float]) -> List[Tuple[float, float, bool, str]]:
    """The tip's points between its two corners, (u, v, arc, label of the edge ending here), and the label of
    the last edge (to the corner at v = +a), in the tip's frame."""
    if kind == "flat":
        return [(0.0, a, False, "TIP")]
    if kind in ("concave", "convex"):
        sag = float(params.get("sag", 0.2 * a))
        if not 0.0 < sag <= a:
            raise ValueError(f"a {kind} tip's sag is in (0, D/2], got {sag}")
        return [((-sag if kind == "concave" else sag), 0.0, True, "TIP"), (0.0, a, False, "TIP")]
    if kind == "notch":
        w, h = float(params.get("w", 0.6 * a)), float(params.get("h", 0.6 * a))
        if not (0.0 < w <= a and h > 0.0):
            raise ValueError(f"a notch has 0 < w <= D/2 and h > 0, got w={w}, h={h}")
        pts = [] if w >= a else [(0.0, -w, False, "TIP_RIM")]
        pts += [(-h, 0.0, False, "TIP"), (0.0, w, False, "TIP")]
        if w < a:
            pts.append((0.0, a, False, "TIP_RIM"))
        return pts
    if kind == "cone":
        h = float(params.get("h", 1.5 * a))
        if h <= 0.0:
            raise ValueError(f"a cone's length is positive, got {h}")
        return [(h, 0.0, False, "TIP"), (0.0, a, False, "TIP")]
    raise ValueError(f"tip {kind!r} is not one of {sorted(TIPS)}")


def walk_centre_line(start: Sequence[float], direction: Sequence[float], segments: Sequence[Sequence[Any]],
                     radius: float) -> List[Tuple[str, XY, XY, Any]]:
    """A centre line walked segment by segment.

    Args:
        start: Its first point.
        direction: Its first direction (normalised here).
        segments: ``("line", length)`` or ``("arc", radius, angle_deg)``, positive angles turning left.
        radius: The pipe's radius: a bend must be wider.

    Returns:
        Each segment as (kind, start point, start direction, data), data the length for a line and
        (centre, signed angle in radians) for an arc; then ("end", end point, end direction, None).

    Raises:
        ValueError: No segments, a zero direction, a non-positive radius or length, a bend not wider than the
            pipe, an angle of 0 or a full turn, or a kind that is not a line or an arc.
    """
    if not segments:
        raise ValueError("a light pipe needs a centre line of at least one segment")
    a = float(radius)
    if a <= 0.0:
        raise ValueError(f"the diameter is positive, got {2.0 * a}")
    norm = math.hypot(float(direction[0]), float(direction[1]))
    if norm == 0.0:
        raise ValueError("the centre line's direction is zero")
    p: XY = (float(start[0]), float(start[1]))
    t: XY = (float(direction[0]) / norm, float(direction[1]) / norm)
    out: List[Tuple[str, XY, XY, Any]] = []
    for k, seg in enumerate(segments):
        kind = seg[0]
        if kind == "line":
            length = float(seg[1])
            if length <= 0.0:
                raise ValueError(f"segment {k + 1}: a line's length is positive, got {length}")
            out.append(("line", p, t, length))
            p = (p[0] + length * t[0], p[1] + length * t[1])
        elif kind == "arc":
            bend, ang = float(seg[1]), math.radians(float(seg[2]))
            if bend <= a:
                raise ValueError(f"segment {k + 1}: a bend's radius {bend} must exceed the pipe's radius {a}")
            if ang == 0.0 or abs(ang) >= 2.0 * math.pi:
                raise ValueError(f"segment {k + 1}: a bend's angle is in (-360, 360) and not 0, got {seg[2]}")
            sgn = 1.0 if ang > 0 else -1.0
            c = (p[0] - sgn * bend * t[1], p[1] + sgn * bend * t[0])
            out.append(("arc", p, t, (c, ang)))
            rel = _rot((p[0] - c[0], p[1] - c[1]), ang)
            p, t = (c[0] + rel[0], c[1] + rel[1]), _rot(t, ang)
        else:
            raise ValueError(f"segment {k + 1}: {kind!r} is not 'line' or 'arc'")
    out.append(("end", p, t, None))
    return out


class LightPipe(BasePrism):
    """A round light pipe's section: a centre line, a diameter, a tip (see the module's docstring).

    Args:
        scene: The scene it belongs to.
        centre_line: The segments, ``("line", length)`` or ``("arc", radius, angle_deg)``.
        diameter: The pipe's diameter.
        tip: The tip's kind (`TIPS`).
        tip_params: Its parameters (``sag``; ``w`` and ``h``; ``h``).
        entry: The input face's kind (`TIPS`, mirrored: see the module's docstring).
        entry_params: Its parameters, as a tip's.
        end_diameter: The diameter the last segment widens or narrows to (a line); None: no flare.
        n: Refractive index.
        position: The input face's centre.
        rotation: The centre line's first direction, degrees counter-clockwise from +x.

    Raises:
        ValueError: An empty centre line, a segment that is not a line or an arc, a non-positive length,
            diameter or radius, a bend tighter than the pipe's radius, a flare on an arc, or a tip or an entry
            that does not fit.
    """

    type = 'LightPipe'
    _vertex_roles: ClassVar[List[Tuple[str, str]]] = []
    _apex_vertex_index: ClassVar[Optional[int]] = None

    def __init__(self, scene: Any, *, centre_line: Sequence[Sequence[Any]], diameter: float, tip: str = "flat",
                 tip_params: Optional[Dict[str, float]] = None, end_diameter: Optional[float] = None,
                 n: float = 1.41, position: XY = (0.0, 0.0), rotation: float = 0.0, entry: str = "flat",
                 entry_params: Optional[Dict[str, float]] = None) -> None:
        self.centre_line = [tuple(s) for s in centre_line]
        self.diameter = float(diameter)
        self.tip = str(tip)
        self.tip_params = dict(tip_params or {})
        self.end_diameter = None if end_diameter is None else float(end_diameter)
        self.entry = str(entry)
        self.entry_params = dict(entry_params or {})
        for what, kind, params in (("tip", self.tip, self.tip_params), ("entry", self.entry, self.entry_params)):
            if kind not in TIPS:
                raise ValueError(f"{what} {kind!r} is not one of {sorted(TIPS)}")
            unknown = set(params) - set(TIPS[kind])
            if unknown:
                raise ValueError(f"a {kind} {what} takes {TIPS[kind] or 'no parameters'}, not {sorted(unknown)}")
        self._start = (float(position[0]), float(position[1]))
        self._heading = math.radians(float(rotation))
        self._pending, labels = self._outline()
        self._edge_roles = [(lab, _LONG[lab.rstrip("0123456789")] + (lab[1:] if lab[0] == "W" else ""),
                             _ROLE[lab.rstrip("0123456789")]) for lab in labels]
        self._edge_mechanisms = {lab: Mechanism.REFRACT for lab in labels}
        super().__init__(scene, size=self.diameter, position=position, rotation=rotation, n=n)
        if self.is_straight:
            from .generators import Revolve, declare  # noqa: PLC0415
            declare(self, Revolve(self._start, (math.cos(self._heading), math.sin(self._heading))))

    # --- the centre line ----------------------------------------------------------------------

    def _walk(self) -> List[Tuple[str, XY, XY, Any]]:
        """Each segment as (kind, start point, start direction, data), then ("end", point, direction, None)
        (`walk_centre_line`)."""
        if self.end_diameter is not None and self.centre_line and self.centre_line[-1][0] != "line":
            raise ValueError("a flare (end_diameter) is on a straight last segment")
        return walk_centre_line(self._start, (math.cos(self._heading), math.sin(self._heading)), self.centre_line,
                                self.diameter / 2.0)

    def _outline(self) -> Tuple[List[Dict[str, Union[float, bool]]], List[str]]:
        a = self.diameter / 2.0
        ae = a if self.end_diameter is None else self.end_diameter / 2.0
        if ae <= 0.0:
            raise ValueError(f"the end diameter is positive, got {self.end_diameter}")
        walk = self._walk()
        segs, (_, p_end, t_end, _) = walk[:-1], walk[-1]
        path: List[Dict[str, Union[float, bool]]] = []
        labels: List[str] = []

        def add(xy: XY, arc: bool = False) -> None:
            path.append({"x": float(xy[0]), "y": float(xy[1]), "arc": bool(arc)})

        def wall(p: XY, t: XY, off: float) -> XY:          # off > 0: the left wall
            return (p[0] - off * t[1], p[1] + off * t[0])

        def arc_through(c: XY, p: XY, ang: float) -> XY:
            r = _rot((p[0] - c[0], p[1] - c[1]), ang)
            return (c[0] + r[0], c[1] + r[1])

        nseg = len(segs)
        add(wall(segs[0][1], segs[0][2], -a))
        for k, (kind, p, t, data) in enumerate(segs):       # the right wall, forwards
            nxt = walk[k + 1]
            off = -(ae if (k == nseg - 1) else a)
            if kind == "line":
                add(wall(nxt[1], nxt[2], off))
            else:
                c, ang = data
                start = wall(p, t, -a)
                add(arc_through(c, start, ang / 2.0), True)
                add(arc_through(c, start, ang))
            labels.append(f"W{k + 1}")
        for u, v, arc, lab in _tip_points(self.tip, ae, self.tip_params):   # the tip, right to left
            add((p_end[0] + u * t_end[0] - v * t_end[1], p_end[1] + u * t_end[1] + v * t_end[0]), arc)
            if not arc:
                labels.append(lab)
        for k in range(nseg - 1, -1, -1):                  # the left wall, backwards
            kind, p, t, data = segs[k]
            if kind == "line":
                add(wall(p, t, a))
            else:
                c, ang = data
                end_left = wall(walk[k + 1][1], walk[k + 1][2], a)
                add(arc_through(c, end_left, -ang / 2.0), True)
                add(wall(p, t, a))
            labels.append(f"W{k + 1}")
        (s0x, s0y), (t0x, t0y) = segs[0][1], segs[0][2]
        entry = [(u, v, arc, "IN" + lab[3:]) for u, v, arc, lab in _tip_points(self.entry, a, self.entry_params)]
        for u, v, arc, lab in entry[:-1]:                  # the entry, left to right; u outwards (along -t)
            add((s0x - u * t0x + v * t0y, s0y - u * t0y - v * t0x), arc)
            if not arc:
                labels.append(lab)
        labels.append(entry[-1][3])                        # the closing edge, to the right wall's start
        return path, labels

    def _compute_path(self) -> List[Dict[str, Union[float, bool]]]:
        return [dict(e) for e in self._pending]

    # --- what the pipe declares ----------------------------------------------------------------

    @property
    def end_centre(self) -> XY:
        """The centre of the end plane (the tip's u = 0)."""
        return self._walk()[-1][1]

    @property
    def end_direction(self) -> XY:
        """The last segment's direction: the tip's axis."""
        return self._walk()[-1][2]

    @property
    def length(self) -> float:
        """The centre line's length to the end plane."""
        return sum(float(s[1]) if s[0] == "line" else float(s[1]) * math.radians(abs(float(s[2])))
                   for s in self.centre_line)

    @property
    def is_straight(self) -> bool:
        return all(s[0] == "line" for s in self.centre_line)

    def places(self) -> Dict[str, Any]:
        """Its ``input`` (the input face's plane, a shaped entry's rim) and its ``tip`` (the end plane), each
        facing the way the light goes through it and as wide as the pipe there (`optical_elements.places`)."""
        from .places import Place  # noqa: PLC0415
        start = (math.cos(self._heading), math.sin(self._heading))
        end_width = self.diameter if self.end_diameter is None else self.end_diameter
        return {"input": Place(self._start, start, self.diameter),
                "tip": Place(self.end_centre, self.end_direction, end_width)}

    def revolve_axis(self) -> Dict[str, List[float]]:
        """A straight pipe's axis as a profile's ``symmetry.axis``.

        Raises:
            ValueError: The centre line bends: a bent pipe is swept, not revolved.
        """
        if not self.is_straight:
            raise ValueError("a bent pipe is not a solid of revolution: sweep its section along its centre line")
        return {"point": list(self._start), "direction": [math.cos(self._heading), math.sin(self._heading)]}

    def centre_line_spec(self) -> Dict[str, Any]:
        """The centre line as data: its start, its first direction and its segments (angles in degrees)."""
        return {"start": list(self._start), "direction": [math.cos(self._heading), math.sin(self._heading)],
                "segments": [list(s) for s in self.centre_line]}

    def sweep_symmetry(self) -> Dict[str, Any]:
        """The pipe as a profile's ``symmetry`` of kind ``"sweep"`` (C-PROFILE-01): a circle of the pipe's
        diameter swept along its centre line, the tip revolved about the last segment's axis, and which
        edge labels are the walls (one per segment, in order), the input face and the tip."""
        if self.entry != "flat":
            raise ValueError(f"a {self.entry} entry is for a straight pipe, revolved: a bent pipe's sweep builds a "
                             "flat input face")
        return {"kind": "sweep", "section": "circle", "diameter": self.diameter, "end_diameter": self.end_diameter,
                "centre_line": self.centre_line_spec(),
                "walls": [f"W{k + 1}" for k in range(len(self.centre_line))], "input": "IN",
                "tip": sorted({lab for lab in (self.get_functional_label(sp.index)[0] for sp in self.spans)
                               if lab.startswith("TIP")})}


_LONG = {"IN": "Input face", "IN_RIM": "Input rim", "W": "Wall ", "TIP": "Tip", "TIP_RIM": "Tip rim"}
_ROLE = {"IN": Role.ENTRANCE, "IN_RIM": Role.ENTRANCE, "W": Role.WALL, "TIP": Role.EXIT, "TIP_RIM": Role.EXIT}

__all__ = ["LightPipe", "TIPS", "walk_centre_line"]
