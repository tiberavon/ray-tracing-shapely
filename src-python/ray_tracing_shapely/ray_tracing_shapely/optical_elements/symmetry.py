"""
Python-specific module: symmetry -- mirror symmetry declared as constraints between named pieces, each with a measured residual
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
PYTHON-SPECIFIC MODULE: symmetry
===============================================================================
A designed element is often built symmetric: an RR lens grows half its
surfaces and mirrors them. Here that symmetry is written down, as a sketcher
does it: a *mirror line*, and constraints that tie named pieces of the scene
to it. Each constraint has a *residual*, always a number, never an
exception: how far from holding it is. A tolerance only labels it
(``holds`` or ``broken``); the number is kept.

**The pieces** (references, by name, so a file can hold them):

- `PointRef`: a Hermite point of a glass's spline edge: the glass, the edge
  (its functional label, ``"N"``, or its index) and the point's index, as a
  sculpting handle names it (``"lens/N/26"``);
- `VertexRef`: a vertex of a glass's outline, by its path index;
- `ObjectRef`: a whole object by name: a point source (its point), a line
  object such as a detector or a mirror (its segment), a curved mirror (its
  samples), a glass (its outline).

**The constraints:**

| Constraint | Residual |
|---|---|
| `Symmetric(a, b, about)` | the distance from b to a's mirror image; for two Hermite points also the angle between b's tangent and a's mirrored tangent reversed (a mirror runs an outline the other way); ``Symmetric(a, a)`` is an object symmetric in itself |
| `OnLine(a, line)` | the distance from a to the line (an object: its farthest point) |
| `NormalAlong(a, line)` | the angle between a Hermite point's normal and the line |
| `SymmetricEdges(e1, e2, about)` | the largest distance from a sample of e1's mirror image to e2 (the export's check, `profile_export.mirror_gap`) |
| `Coaxial(a, axis)` | an element's own mirror line against a scene axis: the decenter (distance from the axis, at the element's centre) and the tilt (angle between the two lines) |

A glass is measured exactly, through its spans; other objects through their
points or samples (Shapely's Hausdorff distance). A reference that does not
resolve (no such object, edge or point) gives the residual infinity and the
status ``unresolved``, with the reason.

**The report** (`symmetry_report`) lists every constraint, worst first (by
residual over tolerance), counts those that hold, and keeps the *optics*
(glasses and mirrors) apart from the *light* (sources and receivers). A
symmetric glass lit by an off-axis die is a symmetric optic in an asymmetric
field, and a tool that needs the light to be symmetric reads the latter.

**An element's own** (`declared`, `report_of`): a designed element whose class
defines ``symmetry()`` writes down the symmetry its construction makes
(`RRLens.symmetry`); `report_of` measures it on the element alone, which is
what an export to a solid of revolution reads (`C-SYM-03`).

**Inferred** (`infer_symmetry`): for a scene that declares none, every piece
mirrored and paired with what its image falls on, within a tolerance: the
constraints proposed, none applied.

**A scene's** (`scene_symmetry`, `scene_report`): each designed element's own
set, rebuilt from its recipe and never saved, and the user's
(`user_symmetry`): constraints a person or an agent declared, or accepted from
`infer_symmetry`, kept on the scene and saved with it in the scene file.

**Scene axes** (`SymmetryAxis`, `add_axis`, `scene_axes`): FreeCAD's datum
line. An axis is placed once in the scene, saved with it in the scene file,
drawn and dragged in the builder, and never traced. Its ``generator`` says what
it means in 3D: revolve about it, extrude with it as the mirror plane's trace,
or mirror only. Elements are bound to it by `Coaxial`, and `misalignment`
lists each bound element's decenter and tilt, worst first. A constraint's line
is looked up in its own set first, then among the scene's axes, so the user's
constraints may tie sources and receivers to a scene axis with `OnLine` and
`Symmetric`.

Units: distances in scene units, angles in degrees.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

XY = Tuple[float, float]

#: The default tolerances: a residual within them holds.
DISTANCE_TOL = 1e-9
ANGLE_TOL_DEG = 1e-6


class SymmetryError(ValueError):
    """A constraint or a mirror line that cannot be made from its arguments, with the reason."""


@dataclass(frozen=True)
class MirrorLine:
    """A mirror line of the 2D scene: a name, a point on it, its unit direction."""
    name: str
    point: XY
    direction: XY

    def __post_init__(self) -> None:
        d = math.hypot(*self.direction)
        if not (d > 0.0 and math.isfinite(d)):
            raise SymmetryError(f"mirror line {self.name!r}: its direction must be a non-zero vector")
        object.__setattr__(self, "point", (float(self.point[0]), float(self.point[1])))
        object.__setattr__(self, "direction", (self.direction[0] / d, self.direction[1] / d))

    def mirror(self, p: XY) -> XY:
        vx, vy = p[0] - self.point[0], p[1] - self.point[1]
        along = vx * self.direction[0] + vy * self.direction[1]
        return (self.point[0] + 2 * along * self.direction[0] - vx, self.point[1] + 2 * along * self.direction[1] - vy)

    def mirror_vector(self, v: XY) -> XY:
        along = v[0] * self.direction[0] + v[1] * self.direction[1]
        return (2 * along * self.direction[0] - v[0], 2 * along * self.direction[1] - v[1])

    def distance(self, p: XY) -> float:
        return abs(self.direction[0] * (p[1] - self.point[1]) - self.direction[1] * (p[0] - self.point[0]))


@dataclass(frozen=True)
class PointRef:
    """A Hermite point of a glass's spline edge: ``glass/edge/index``."""
    glass: str
    edge: Union[str, int]
    index: int

    def __str__(self) -> str:
        return f"{self.glass}/{self.edge}/{self.index}"


@dataclass(frozen=True)
class VertexRef:
    """A vertex of a glass's outline, by its path index: ``glass#v<index>``."""
    glass: str
    index: int

    def __str__(self) -> str:
        return f"{self.glass}#v{self.index}"


@dataclass(frozen=True)
class ObjectRef:
    """A whole object of the scene, by name."""
    name: str

    def __str__(self) -> str:
        return self.name


Ref = Union[PointRef, VertexRef, ObjectRef]


@dataclass(frozen=True)
class Symmetric:
    """``b`` is ``a``'s mirror image about the line ``about`` (``a`` and ``b`` may be the same object)."""
    a: Ref
    b: Ref
    about: str
    kind = "symmetric"

    @property
    def id(self) -> str:
        return f"symmetric:{self.a}~{self.b}@{self.about}"

    def refs(self) -> Tuple[Ref, ...]:
        return (self.a, self.b)


@dataclass(frozen=True)
class OnLine:
    """``a`` lies on the line."""
    a: Ref
    line: str
    kind = "on_line"

    @property
    def id(self) -> str:
        return f"on_line:{self.a}@{self.line}"

    def refs(self) -> Tuple[Ref, ...]:
        return (self.a,)


@dataclass(frozen=True)
class NormalAlong:
    """A Hermite point's normal lies along the line (a surface crossing the axis at right angles)."""
    a: PointRef
    line: str
    kind = "normal_along"

    @property
    def id(self) -> str:
        return f"normal_along:{self.a}@{self.line}"

    def refs(self) -> Tuple[Ref, ...]:
        return (self.a,)


@dataclass(frozen=True)
class SymmetricEdges:
    """Edge ``e2`` of a glass is the mirror image of edge ``e1`` (whole curves, sampled):
    each a (glass, edge) pair, the edge by functional label or index."""
    e1: Tuple[str, Union[str, int]]
    e2: Tuple[str, Union[str, int]]
    about: str
    kind = "symmetric_edges"

    @property
    def id(self) -> str:
        return f"symmetric_edges:{self.e1[0]}/{self.e1[1]}~{self.e2[0]}/{self.e2[1]}@{self.about}"

    def refs(self) -> Tuple[Ref, ...]:
        return (ObjectRef(self.e1[0]), ObjectRef(self.e2[0]))


@dataclass(frozen=True)
class Coaxial:
    """An element's own mirror line (its ``symmetry()``) lies on the scene axis ``axis``."""
    a: ObjectRef
    axis: str
    kind = "coaxial"

    @property
    def id(self) -> str:
        return f"coaxial:{self.a}@{self.axis}"

    @property
    def line(self) -> str:
        return self.axis

    def refs(self) -> Tuple[Ref, ...]:
        return (self.a,)


Constraint = Union[Symmetric, OnLine, NormalAlong, SymmetricEdges, Coaxial]

#: What a scene axis means in 3D, and the glyph it is drawn with.
GENERATORS = {"revolve": "\u27f3", "extrude": "\u21e5", "mirror": "\u21cb"}


@dataclass(frozen=True)
class SymmetryAxis:
    """A named axis of the scene, placed once, that elements are built about and measured against:
    a point on it, its unit direction, and its ``generator`` (``"revolve"``, ``"extrude"`` or
    ``"mirror"``). It is not traced.

    ``after``: the name of the axis it goes on from, where the light is turned (a fold): it starts at its
    point, and the other is drawn to there."""
    name: str
    point: XY
    direction: XY
    generator: str = "revolve"
    after: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.name:
            raise SymmetryError("a symmetry axis needs a name")
        if self.generator not in GENERATORS:
            raise SymmetryError(f"axis {self.name!r}: generator {self.generator!r}; one of {', '.join(GENERATORS)}")
        line = MirrorLine(self.name, self.point, self.direction)
        object.__setattr__(self, "point", line.point)
        object.__setattr__(self, "direction", line.direction)

    @property
    def line(self) -> MirrorLine:
        return MirrorLine(self.name, self.point, self.direction)

    def moved(self, dx: float, dy: float) -> "SymmetryAxis":
        return replace(self, point=(self.point[0] + dx, self.point[1] + dy))

    def turned(self, angle_deg: float, center: Optional[XY] = None) -> "SymmetryAxis":
        """The axis turned counter-clockwise by ``angle_deg`` about ``center`` (default: its point)."""
        c = self.point if center is None else center
        a = math.radians(angle_deg)
        ca, sa = math.cos(a), math.sin(a)
        vx, vy = self.point[0] - c[0], self.point[1] - c[1]
        d = self.direction
        return replace(self, point=(c[0] + ca * vx - sa * vy, c[1] + sa * vx + ca * vy),
                       direction=(ca * d[0] - sa * d[1], sa * d[0] + ca * d[1]))

    def as_dict(self) -> Dict[str, Any]:
        out = {"name": self.name, "point": list(self.point), "direction": list(self.direction),
               "generator": self.generator}
        return out if self.after is None else {**out, "after": self.after}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "SymmetryAxis":
        if not isinstance(d, dict) or not {"name", "point", "direction"} <= set(d):
            raise SymmetryError(f"an axis is {{'name', 'point', 'direction', 'generator'?}}, got {d!r}")
        return cls(str(d["name"]), tuple(map(float, d["point"])), tuple(map(float, d["direction"])),
                   str(d.get("generator", "revolve")), None if d.get("after") is None else str(d["after"]))


@dataclass(frozen=True)
class AcrossLine:
    """A construction line square across an axis: where it crosses the axis, and its two ends. Drawn faintly,
    never traced."""
    point: XY
    p1: XY
    p2: XY

    def __post_init__(self) -> None:
        for name in ("point", "p1", "p2"):
            x, y = map(float, getattr(self, name))
            if not (math.isfinite(x) and math.isfinite(y)):
                raise SymmetryError(f"a line across an axis: {name} is not finite, {(x, y)}")
            object.__setattr__(self, name, (x, y))
        if math.dist(self.p1, self.p2) <= 0.0:
            raise SymmetryError("a line across an axis: its two ends are one point")

    def as_dict(self) -> Dict[str, Any]:
        return {"point": list(self.point), "p1": list(self.p1), "p2": list(self.p2)}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "AcrossLine":
        if not isinstance(d, dict) or not {"point", "p1", "p2"} <= set(d):
            raise SymmetryError(f"a line across an axis is {{'point', 'p1', 'p2'}}, got {d!r}")
        return cls(tuple(d["point"]), tuple(d["p1"]), tuple(d["p2"]))


def across_lines(scene: Any) -> List[AcrossLine]:
    """The scene's construction lines across its axes (saved with it in the scene file); empty if none."""
    return list(getattr(scene, "across_lines", None) or [])


def scene_axes(scene: Any) -> Dict[str, SymmetryAxis]:
    """The scene's symmetry axes by name (saved with it in the scene file); empty if none."""
    axes = getattr(scene, "symmetry_axes", None)
    return axes if isinstance(axes, dict) else {}


def set_axis(scene: Any, axis: SymmetryAxis) -> SymmetryAxis:
    """Add `axis` to the scene, or replace the one of its name. The elements attached to it follow it
    (`attach`): each placed again on it with its own offsets (`C-SYM-10`)."""
    axes = dict(scene_axes(scene))
    axes[axis.name] = axis
    scene.symmetry_axes = axes
    for obj in attached(scene, axis.name):
        _place_on(scene, obj, axis, obj._attachment)
    return axis


def add_axis(scene: Any, name: str = "axis", point: XY = (0.0, 0.0), direction: XY = (0.0, 1.0),
             generator: str = "revolve") -> SymmetryAxis:
    """A new symmetry axis placed in the scene (FreeCAD's datum line).

    Raises:
        SymmetryError: The scene already has an axis of that name, or the arguments make none.
    """
    if name in scene_axes(scene):
        raise SymmetryError(f"the scene already has an axis {name!r}")
    return set_axis(scene, SymmetryAxis(name, point, direction, generator))


def remove_axis(scene: Any, name: str) -> None:
    """Remove the scene's axis `name`; constraints bound to it then read unresolved."""
    axes = dict(scene_axes(scene))
    if name not in axes:
        raise SymmetryError(f"no axis {name!r}; axes: {', '.join(axes) or 'none'}")
    del axes[name]
    scene.symmetry_axes = axes
    for obj in attached(scene, name):                    # they stay where they are
        obj._attachment = None


@dataclass
class SymmetrySet:
    """Mirror lines and the constraints tied to them."""
    lines: Dict[str, MirrorLine] = field(default_factory=dict)
    constraints: List[Constraint] = field(default_factory=list)

    def add_line(self, line: MirrorLine) -> "SymmetrySet":
        self.lines[line.name] = line
        return self

    def add(self, constraint: Constraint) -> "SymmetrySet":
        self.constraints.append(constraint)
        return self

    def extend(self, other: "SymmetrySet") -> "SymmetrySet":
        """Another set's lines and constraints added to this one (a line of one name kept once)."""
        for line in other.lines.values():
            self.lines.setdefault(line.name, line)
        self.constraints.extend(other.constraints)
        return self

    def as_dict(self) -> Dict[str, Any]:
        return {"lines": [{"name": ln.name, "point": list(ln.point), "direction": list(ln.direction)}
                          for ln in self.lines.values()],
                "constraints": [_constraint_dict(c) for c in self.constraints]}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SymmetrySet":
        out = cls()
        for ln in data.get("lines", []):
            out.add_line(MirrorLine(ln["name"], tuple(ln["point"]), tuple(ln["direction"])))
        for c in data.get("constraints", []):
            out.add(_constraint_from(c))
        return out


def _ref_dict(r: Ref) -> Dict[str, Any]:
    if isinstance(r, PointRef):
        return {"point": [r.glass, r.edge, r.index]}
    if isinstance(r, VertexRef):
        return {"vertex": [r.glass, r.index]}
    return {"object": r.name}


def _ref_from(d: Dict[str, Any]) -> Ref:
    if "point" in d:
        g, e, i = d["point"]
        return PointRef(g, e, int(i))
    if "vertex" in d:
        g, i = d["vertex"]
        return VertexRef(g, int(i))
    if "object" in d:
        return ObjectRef(d["object"])
    raise SymmetryError(f"a reference is {{'point'|'vertex'|'object': ...}}, got {d!r}")


def _constraint_dict(c: Constraint) -> Dict[str, Any]:
    if isinstance(c, Symmetric):
        return {"kind": c.kind, "a": _ref_dict(c.a), "b": _ref_dict(c.b), "about": c.about}
    if isinstance(c, (OnLine, NormalAlong)):
        return {"kind": c.kind, "a": _ref_dict(c.a), "line": c.line}
    if isinstance(c, Coaxial):
        return {"kind": c.kind, "a": _ref_dict(c.a), "axis": c.axis}
    return {"kind": c.kind, "e1": list(c.e1), "e2": list(c.e2), "about": c.about}


def _constraint_from(d: Dict[str, Any]) -> Constraint:
    kind = d.get("kind")
    if kind == "symmetric":
        return Symmetric(_ref_from(d["a"]), _ref_from(d["b"]), d["about"])
    if kind == "on_line":
        return OnLine(_ref_from(d["a"]), d["line"])
    if kind == "normal_along":
        a = _ref_from(d["a"])
        if not isinstance(a, PointRef):
            raise SymmetryError("normal_along ties a Hermite point (a 'point' reference)")
        return NormalAlong(a, d["line"])
    if kind == "symmetric_edges":
        return SymmetricEdges(tuple(d["e1"]), tuple(d["e2"]), d["about"])
    if kind == "coaxial":
        a = _ref_from(d["a"])
        if not isinstance(a, ObjectRef):
            raise SymmetryError("coaxial ties a whole element (an 'object' reference)")
        return Coaxial(a, str(d["axis"]))
    raise SymmetryError(f"no constraint kind {kind!r}; kinds: symmetric, on_line, normal_along, symmetric_edges, "
                        f"coaxial")


# --- resolving references ------------------------------------------------------------------------

class _Unresolved(Exception):
    pass


def _object(scene: Any, name: str) -> Any:
    for obj in getattr(scene, "objs", []):
        if getattr(obj, "name", None) == name:
            return obj
    for obj in getattr(scene, "objs", []):                 # a designed element in the scene by its parts
        owner = getattr(obj, "_built_inside", None)
        while owner is not None:
            if getattr(owner, "name", None) == name:
                return owner
            owner = getattr(owner, "_built_inside", None)
    raise _Unresolved(f"no object named {name!r} in the scene")


#: Each glass's spans while one report runs (`symmetry_report`): a constraint per Hermite point would
#: otherwise rebuild every curve of the outline once per point, quadratic in a long spline's points.
_SPAN_CACHE: Optional[Dict[Tuple[int, int], Dict[int, Any]]] = None


def _spans(glass: Any) -> Dict[int, Any]:
    from ..core.glass_spans import glass_spans  # noqa: PLC0415
    path = getattr(glass, "path", None)
    if not path or len(path) < 3:
        raise _Unresolved(f"{getattr(glass, 'name', glass)!r} is not a glass with an outline")
    key = (id(glass), id(path))
    if _SPAN_CACHE is not None and key in _SPAN_CACHE:
        return _SPAN_CACHE[key]
    spans = {s.index: s for s in glass_spans(path)}
    if _SPAN_CACHE is not None:
        _SPAN_CACHE[key] = spans
    return spans


def _edge(glass: Any, edge: Union[str, int]) -> Tuple[int, Any]:
    spans = _spans(glass)
    if isinstance(edge, int) or (isinstance(edge, str) and edge.isdigit()):
        k = int(edge)
        if k in spans:
            return k, spans[k]
        raise _Unresolved(f"{glass.name!r} has no edge {k}; edges: {sorted(spans)}")
    for k in spans:
        for labels in (getattr(glass, "_functional_labels", None), getattr(glass, "edge_labels", None)):
            entry = labels.get(k) if isinstance(labels, dict) else None
            if isinstance(entry, (tuple, list)) and entry and str(entry[0]) == edge:
                return k, spans[k]
    raise _Unresolved(f"{glass.name!r} has no edge labelled {edge!r}")


def edge_index(glass: Any, edge: Union[str, int]) -> Optional[int]:
    """The index of a glass's edge named by functional label or index, or None."""
    try:
        return _edge(glass, edge)[0]
    except _Unresolved:
        return None


def _hermite(scene: Any, r: PointRef) -> Tuple[XY, XY]:
    """A Hermite point and its unit tangent, as the edge's descriptor holds them."""
    glass = _object(scene, r.glass)
    k, span = _edge(glass, r.edge)
    desc = glass.path[span.path_indices[0]].get("curve")
    if not (isinstance(desc, dict) and desc.get("type") == "spline"):
        raise _Unresolved(f"edge {r.edge!r} of {r.glass!r} is not a spline: it has no Hermite points")
    points, tangents = desc["points"], desc.get("tangents")
    if not (0 <= r.index < len(points)) or tangents is None:
        raise _Unresolved(f"edge {r.edge!r} of {r.glass!r} has no point {r.index} (it has {len(points)})")
    tx, ty = tangents[r.index]
    m = math.hypot(tx, ty)
    return (float(points[r.index][0]), float(points[r.index][1])), (tx / m, ty / m)


def _vertex(scene: Any, r: VertexRef) -> XY:
    glass = _object(scene, r.glass)
    path = getattr(glass, "path", None) or []
    if not (0 <= r.index < len(path)):
        raise _Unresolved(f"{r.glass!r} has no vertex {r.index} (it has {len(path)})")
    return float(path[r.index]["x"]), float(path[r.index]["y"])


def _geometry(scene: Any, r: Ref) -> Tuple[str, Any]:
    """('point', XY), ('points', [XY...]) or ('glass', obj) for a reference."""
    if isinstance(r, PointRef):
        return "point", _hermite(scene, r)[0]
    if isinstance(r, VertexRef):
        return "point", _vertex(scene, r)
    obj = _object(scene, r.name)
    path = getattr(obj, "path", None)
    if path and len(path) >= 3:
        return "glass", obj
    p1, p2 = getattr(obj, "p1", None), getattr(obj, "p2", None)
    from ..core.scene_objs.circle_obj_mixin import CircleObjMixin  # noqa: PLC0415
    if isinstance(obj, CircleObjMixin):                # p1 its centre, which says where it stands; p2 is any point of it
        return "point", (float(p1["x"]), float(p1["y"]))
    if isinstance(p1, dict) and isinstance(p2, dict):
        return "points", [(float(p1["x"]), float(p1["y"])), (float(p2["x"]), float(p2["y"]))]
    if callable(getattr(obj, "sample_points", None)):
        return "points", [tuple(p) for p in obj.sample_points()]
    x, y = getattr(obj, "x", None), getattr(obj, "y", None)
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return "point", (float(x), float(y))
    parts = [o for o in (obj.objects() if callable(getattr(obj, "objects", None)) else []) if o is not obj]
    if parts:
        pts: List[XY] = []
        for part in parts:
            kind, g = _geometry(scene, ObjectRef(part.name)) if part.name else ("points", [])
            pts.extend([g] if kind == "point" else (g if kind == "points" else []))
        if pts:
            return "points", pts
    raise _Unresolved(f"{r.name!r} has no geometry symmetry can measure")


def _is_light(scene: Any, r: Ref) -> bool:
    if not isinstance(r, ObjectRef):
        return False
    try:
        obj = _object(scene, r.name)
    except _Unresolved:
        return False
    module, name = type(obj).__module__, type(obj).__name__
    return ".light_source." in module or ".optical_elements.sources." in module or "Detector" in name


def _shape(kind: str, g: Any, line: Optional[MirrorLine] = None) -> Any:
    from shapely.geometry import LineString, Point  # noqa: PLC0415
    if kind == "point":
        p = line.mirror(g) if line else g
        return Point(p)
    pts = [line.mirror(p) for p in g] if line else list(g)
    return LineString(pts) if len(pts) > 1 else Point(pts[0])


def _glass_gap(a: Any, b: Any, line: MirrorLine) -> float:
    from .prisms.profile_export import mirror_gap  # noqa: PLC0415
    sa, sb = list(_spans(a).values()), list(_spans(b).values())
    one = mirror_gap(sa, sb, line.point, line.direction)[0]
    two = mirror_gap(sb, sa, line.point, line.direction)[0]
    return max(one, two)


# --- an element against a scene axis ----------------------------------------------------------------

def own_line(obj: Any) -> MirrorLine:
    """An element's own mirror line, from its declaration: its only line, or the one named ``axis``.

    Raises:
        SymmetryError: It declares no symmetry, or several lines none of which is ``axis``.
    """
    decl = declared(obj)
    if decl is None or not decl.lines:
        raise SymmetryError(f"{getattr(obj, 'name', obj)!r} declares no mirror line of its own")
    if len(decl.lines) == 1:
        return next(iter(decl.lines.values()))
    if "axis" in decl.lines:
        return decl.lines["axis"]
    raise SymmetryError(f"{obj.name!r} declares lines {', '.join(decl.lines)}: none is 'axis'")


def _centre(scene: Any, name: str) -> XY:
    """Where an object's decenter is read: a glass's area centroid; the mean of an object's points or
    samples. Both move rigidly with the object, so the decenter of an element turned on its axis is
    read at the same place of it (a bounding box's centre is not)."""
    kind, g = _geometry(scene, ObjectRef(name))
    if kind == "glass":
        from shapely.geometry import Polygon  # noqa: PLC0415
        from ..core.glass_spans import outline_coords  # noqa: PLC0415
        c = Polygon(outline_coords(g.path)).centroid
        return (float(c.x), float(c.y))
    if kind == "point":
        return g
    return (sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g))


def offsets(line: MirrorLine, axis: MirrorLine, at: XY) -> Tuple[float, float]:
    """How far `line` is off `axis`, read at the point of `line` nearest `at`: the signed decenter
    (positive on the right of the axis's direction) and the signed tilt in degrees, counter-clockwise
    from the axis to the line, in (−90, 90] (a line has no sense)."""
    d = line.direction
    t = (at[0] - line.point[0]) * d[0] + (at[1] - line.point[1]) * d[1]
    foot = (line.point[0] + t * d[0], line.point[1] + t * d[1])
    a = axis.direction
    decenter = (foot[0] - axis.point[0]) * a[1] - (foot[1] - axis.point[1]) * a[0]
    tilt = math.degrees(math.atan2(a[0] * d[1] - a[1] * d[0], a[0] * d[0] + a[1] * d[1]))
    if tilt > 90.0:
        tilt -= 180.0
    elif tilt <= -90.0:
        tilt += 180.0
    return decenter, tilt


def _coaxial(scene: Any, c: "Coaxial") -> Tuple[float, float]:
    axis = scene_axes(scene).get(c.axis)
    if axis is None:
        raise _Unresolved(f"no scene axis {c.axis!r}; axes: {', '.join(scene_axes(scene)) or 'none'}")
    obj = _object(scene, c.a.name)
    try:
        line = own_line(obj)
    except SymmetryError as exc:
        raise _Unresolved(str(exc)) from None
    return offsets(line, axis.line, _centre(scene, c.a.name))


def coaxial_offsets(scene: Any, element: str, axis: str = "axis") -> Tuple[float, float]:
    """An element's signed decenter (scene units) and tilt (degrees) against a scene axis (`offsets`).

    Raises:
        SymmetryError: No such axis or element, or the element declares no line of its own.
    """
    try:
        return _coaxial(scene, Coaxial(ObjectRef(element), axis))
    except _Unresolved as exc:
        raise SymmetryError(str(exc)) from None


# --- residuals -------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Residual:
    """One constraint measured: its distance and angle residuals (infinity where unresolved),
    its status against the tolerances, and what it ties."""
    id: str
    kind: str
    refs: Tuple[str, ...]
    line: str
    distance: float
    angle_deg: float
    status: str
    scope: str
    detail: str = ""

    @property
    def severity(self) -> float:
        """The residual over its tolerance, the larger of distance and angle (for sorting)."""
        return max(self.distance / DISTANCE_TOL, self.angle_deg / ANGLE_TOL_DEG)


def _angle(u: XY, v: XY) -> float:
    """The angle between two directions, degrees, by atan2: acos near 1 cannot read below 1.5e-8 rad."""
    return abs(math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])))


def residual(scene: Any, symmetry: SymmetrySet, c: Constraint, tol: float = DISTANCE_TOL,
             angle_tol_deg: float = ANGLE_TOL_DEG) -> Residual:
    """One constraint's residual on the scene: always a number, never an exception (`C-SYM-05`)."""
    line_name = c.about if isinstance(c, (Symmetric, SymmetricEdges)) else c.line
    refs = tuple(str(r) for r in c.refs()) if not isinstance(c, SymmetricEdges) else (
        f"{c.e1[0]}/{c.e1[1]}", f"{c.e2[0]}/{c.e2[1]}")
    scope = "light" if any(_is_light(scene, r) for r in c.refs()) else "optics"
    distance, angle, detail = 0.0, 0.0, ""
    try:
        if isinstance(c, Coaxial):
            decenter, tilt = _coaxial(scene, c)
            distance, angle = abs(decenter), abs(tilt)
            detail = f"decenter {decenter:+.6g}, tilt {tilt:+.6g}°"
            status = "holds" if distance <= tol and angle <= angle_tol_deg else "broken"
            return Residual(c.id, c.kind, refs, line_name, distance, angle, status, scope, detail)
        line = symmetry.lines.get(line_name)
        if line is None and line_name in scene_axes(scene):
            line = scene_axes(scene)[line_name].line
        if line is None:
            raise _Unresolved(f"no mirror line {line_name!r}; lines: "
                              f"{', '.join(list(symmetry.lines) + list(scene_axes(scene))) or 'none'}")
        if isinstance(c, Symmetric):
            if isinstance(c.a, PointRef) and isinstance(c.b, PointRef):
                (pa, ta), (pb, tb) = _hermite(scene, c.a), _hermite(scene, c.b)
                distance = math.dist(pb, line.mirror(pa))
                ma = line.mirror_vector(ta)
                angle = _angle(tb, (-ma[0], -ma[1]))
            else:
                ka, ga = _geometry(scene, c.a)
                kb, gb = _geometry(scene, c.b)
                if ka == "glass" and kb == "glass":
                    distance = _glass_gap(ga, gb, line)
                elif "glass" in (ka, kb):
                    raise _Unresolved("a glass is mirrored onto a glass: both references must be glasses")
                else:
                    distance = _shape(ka, ga, line).hausdorff_distance(_shape(kb, gb))
        elif isinstance(c, OnLine):
            kind, g = _geometry(scene, c.a)
            if kind == "glass":
                from ..core.glass_spans import outline_coords  # noqa: PLC0415
                g, kind = outline_coords(g.path), "points"
            distance = line.distance(g) if kind == "point" else max(line.distance(p) for p in g)
        elif isinstance(c, NormalAlong):
            _, t = _hermite(scene, c.a)
            normal = (-t[1], t[0])
            angle = math.degrees(math.asin(min(1.0, abs(normal[0] * line.direction[1] - normal[1] * line.direction[0]))))
        else:
            g1, g2 = _object(scene, c.e1[0]), _object(scene, c.e2[0])
            (_, s1), (_, s2) = _edge(g1, c.e1[1]), _edge(g2, c.e2[1])
            from .prisms.profile_export import mirror_gap  # noqa: PLC0415
            gap, _, f = mirror_gap([s1], [s2], line.point, line.direction)
            back = mirror_gap([s2], [s1], line.point, line.direction)[0]
            distance = max(gap, back)
            detail = f"worst at {f:g} along {c.e1[0]}/{c.e1[1]}" if gap >= back else f"worst along {c.e2[0]}/{c.e2[1]}"
    except _Unresolved as exc:
        return Residual(c.id, c.kind, refs, line_name, math.inf, math.inf, "unresolved", scope, str(exc))
    except (ArithmeticError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        return Residual(c.id, c.kind, refs, line_name, math.inf, math.inf, "unresolved", scope,
                        f"{type(exc).__name__}: {exc}")
    status = "holds" if distance <= tol and angle <= angle_tol_deg else "broken"
    return Residual(c.id, c.kind, refs, line_name, distance, angle, status, scope, detail)


@dataclass(frozen=True)
class SymmetryReport:
    """Every constraint's residual, worst first; how many hold, are broken, are unresolved; and
    whether the optics' constraints hold and the light's."""
    entries: Tuple[Residual, ...]
    holds: int
    broken: int
    unresolved: int
    tol: float
    angle_tol_deg: float

    @property
    def worst(self) -> Optional[Residual]:
        return self.entries[0] if self.entries else None

    @property
    def all_hold(self) -> bool:
        return self.holds == len(self.entries)

    def holds_for(self, scope: str) -> bool:
        """Whether every constraint of ``"optics"`` or ``"light"`` holds (vacuously, with none)."""
        return all(e.status == "holds" for e in self.entries if e.scope == scope)

    def as_dict(self, top: Optional[int] = None) -> Dict[str, Any]:
        def num(v: float) -> Any:
            return v if math.isfinite(v) else None        # JSON has no infinity: None with the reason
        rows = [dict(asdict(e), distance=num(e.distance), angle_deg=num(e.angle_deg))
                for e in self.entries[:top]]
        return {"entries": rows, "holds": self.holds, "broken": self.broken, "unresolved": self.unresolved,
                "total": len(self.entries), "optics_hold": self.holds_for("optics"),
                "light_holds": self.holds_for("light"), "tol": self.tol, "angle_tol_deg": self.angle_tol_deg}


def symmetry_report(scene: Any, symmetry: SymmetrySet, tol: float = DISTANCE_TOL,
                    angle_tol_deg: float = ANGLE_TOL_DEG) -> SymmetryReport:
    """Every constraint of `symmetry` measured on `scene`, worst first (`C-SYM-05`: never raises).

    Args:
        scene: The scene the references name objects of.
        symmetry: The lines and constraints.
        tol: The distance within which a constraint holds, scene units.
        angle_tol_deg: The angle within which it holds, degrees.
    """
    global _SPAN_CACHE
    outer, _SPAN_CACHE = _SPAN_CACHE, {} if _SPAN_CACHE is None else _SPAN_CACHE
    try:                                       # nothing moves while the report runs: each outline's spans once
        rows = [residual(scene, symmetry, c, tol, angle_tol_deg) for c in symmetry.constraints]
    finally:
        _SPAN_CACHE = outer

    def key(r: Residual) -> float:
        return max(r.distance / tol if tol > 0 else r.distance, r.angle_deg / angle_tol_deg if angle_tol_deg > 0 else r.angle_deg)
    rows.sort(key=key, reverse=True)
    return SymmetryReport(entries=tuple(rows), holds=sum(r.status == "holds" for r in rows),
                          broken=sum(r.status == "broken" for r in rows),
                          unresolved=sum(r.status == "unresolved" for r in rows),
                          tol=tol, angle_tol_deg=angle_tol_deg)


# --- an element's own symmetry ----------------------------------------------------------------------

def declared(obj: Any) -> Optional[SymmetrySet]:
    """The symmetry an element declares (its ``symmetry()``), or None: no such method, no name, or a
    declaration it refuses. An element declares its lines in the frame it was built in; moved, turned
    or scaled since (`placement`), its lines are placed as it was. Its constraints name pieces, which
    moved with it."""
    make = getattr(obj, "symmetry", None)
    if not callable(make) or not getattr(obj, "name", None):
        return None
    try:
        out = make()
    except SymmetryError:
        return None
    if not isinstance(out, SymmetrySet):
        return None
    # declared in the frame it was built in; placed where it is (KW-SYM-02)
    out.lines = {n: placed_line(obj, ln) for n, ln in out.lines.items()}
    return out


def report_of(obj: Any, symmetry: Optional[SymmetrySet] = None, tol: float = DISTANCE_TOL,
              angle_tol_deg: float = ANGLE_TOL_DEG) -> Optional[SymmetryReport]:
    """An element's declared symmetry measured on the element alone (no scene needed), or None if
    it declares none."""
    from types import SimpleNamespace  # noqa: PLC0415
    symmetry = symmetry if symmetry is not None else declared(obj)
    if symmetry is None:
        return None
    return symmetry_report(SimpleNamespace(objs=[obj]), symmetry, tol, angle_tol_deg)


# --- inference -------------------------------------------------------------------------------------

def pair_by_position(points: List[XY], line: MirrorLine, tol: float = DISTANCE_TOL) -> List[Tuple[int, int]]:
    """Index pairs (i, j), i <= j, of points that are mirror images of each other within `tol`;
    (i, i) for a point on the line. Each point is in at most one pair, its nearest image."""
    out: List[Tuple[int, int]] = []
    taken: set = set()
    for i, p in enumerate(points):
        if i in taken:
            continue
        image = line.mirror(p)
        best, dist = None, tol
        for j in range(i, len(points)):
            if j in taken and j != i:
                continue
            d = math.dist(image, points[j])
            if d <= dist:
                best, dist = j, d
        if best is not None:
            out.append((i, best))
            taken.update((i, best))
    return out


def _edge_key(glass: Any, k: int, spans: Dict[int, Any]) -> Union[str, int]:
    """An edge's functional label where it names that edge alone, else its index."""
    labels = getattr(glass, "_functional_labels", None) or {}
    entry = labels.get(k)
    if isinstance(entry, (tuple, list)) and entry:
        label = str(entry[0])
        if sum(1 for j in spans if isinstance(labels.get(j), (tuple, list)) and labels[j] and labels[j][0] == label) == 1:
            return label
    return k


def infer_symmetry(scene: Any, line: MirrorLine, tol: float = DISTANCE_TOL,
                   angle_tol_deg: float = ANGLE_TOL_DEG) -> SymmetrySet:
    """Constraints proposed for a scene that declares none: what is mirror-symmetric about `line`
    within `tol`, found by mirroring every piece. Nothing is applied; the caller keeps what it wants.

    Proposes: pairs of Hermite points of glasses' spline edges (``Symmetric``; a point mirrored onto
    itself is ``OnLine``, and ``NormalAlong`` if its normal is along the line too); pairs of outline
    vertices; spline edges that are mirror images (``SymmetricEdges``); a glass symmetric as a whole;
    and objects: a point object on the line, a line or curved object symmetric in itself, two of one
    type that are mirror images.
    """
    from .prisms.profile_export import mirror_gap  # noqa: PLC0415
    out = SymmetrySet().add_line(line)
    glasses, others = [], []
    for obj in getattr(scene, "objs", []):
        if not getattr(obj, "name", None):
            continue
        path = getattr(obj, "path", None)
        (glasses if path and len(path) >= 3 else others).append(obj)
    for glass in glasses:
        try:
            spans = _spans(glass)
        except _Unresolved:
            continue
        hermite: List[Tuple[Union[str, int], int, XY, XY]] = []
        splines = []
        for k, span in spans.items():
            desc = glass.path[span.path_indices[0]].get("curve")
            if isinstance(desc, dict) and desc.get("type") == "spline" and desc.get("tangents"):
                key = _edge_key(glass, k, spans)
                splines.append((key, span))
                for idx, (pt, tg) in enumerate(zip(desc["points"], desc["tangents"])):
                    m = math.hypot(*tg)
                    hermite.append((key, idx, (float(pt[0]), float(pt[1])), (tg[0] / m, tg[1] / m)))
        for i, j in pair_by_position([h[2] for h in hermite], line, tol):
            (ea, ia, _, ta), (eb, ib, _, _) = hermite[i], hermite[j]
            a, b = PointRef(glass.name, ea, ia), PointRef(glass.name, eb, ib)
            if i != j:
                out.add(Symmetric(a, b, line.name))
            else:
                out.add(OnLine(a, line.name))
                normal = (-ta[1], ta[0])
                if abs(math.degrees(math.asin(min(1.0, abs(normal[0] * line.direction[1] - normal[1] * line.direction[0]))))) <= angle_tol_deg:
                    out.add(NormalAlong(a, line.name))
        vertices = [(float(p["x"]), float(p["y"])) for p in glass.path]
        for i, j in pair_by_position(vertices, line, tol):
            out.add(Symmetric(VertexRef(glass.name, i), VertexRef(glass.name, j), line.name) if i != j
                    else OnLine(VertexRef(glass.name, i), line.name))
        for n1, (k1, s1) in enumerate(splines):
            for k2, s2 in splines[n1:]:
                gap = max(mirror_gap([s1], [s2], line.point, line.direction)[0],
                          mirror_gap([s2], [s1], line.point, line.direction)[0])
                if gap <= tol:
                    out.add(SymmetricEdges((glass.name, k1), (glass.name, k2), line.name))
        try:
            if _glass_gap(glass, glass, line) <= tol:
                out.add(Symmetric(ObjectRef(glass.name), ObjectRef(glass.name), line.name))
        except (_Unresolved, ArithmeticError, ValueError):
            pass
    shapes = []
    for obj in others:
        try:
            kind, g = _geometry(scene, ObjectRef(obj.name))
        except _Unresolved:
            continue
        shapes.append((obj, kind, g))
    for n1, (o1, k1, g1) in enumerate(shapes):
        if k1 == "point" and line.distance(g1) <= tol:
            out.add(OnLine(ObjectRef(o1.name), line.name))
        elif k1 == "points" and _shape(k1, g1, line).hausdorff_distance(_shape(k1, g1)) <= tol:
            out.add(Symmetric(ObjectRef(o1.name), ObjectRef(o1.name), line.name))
        for o2, k2, g2 in shapes[n1 + 1:]:
            if type(o1) is not type(o2) or k1 != k2:
                continue
            if _shape(k1, g1, line).hausdorff_distance(_shape(k2, g2)) <= tol:
                out.add(Symmetric(ObjectRef(o1.name), ObjectRef(o2.name), line.name))
    return out


# --- a construction's own symmetry, written down ---------------------------------------------------

def axis_line(point: XY, direction: XY, name: str = "axis") -> MirrorLine:
    """The mirror line of an element built symmetric about ``point`` along ``direction``."""
    return MirrorLine(name, point, direction)


def bisector(r1: XY, r2: XY, name: str = "axis") -> MirrorLine:
    """The perpendicular bisector of R1R2: the axis of an element built on its receiver (RX, XR, RXI)."""
    mid = ((r1[0] + r2[0]) / 2, (r1[1] + r2[1]) / 2)
    dx, dy = r2[0] - r1[0], r2[1] - r1[1]
    return MirrorLine(name, mid, (-dy, dx))


def mirrored_glass(glass: Any, line: MirrorLine, point_pairs: Sequence[Tuple[Union[str, int], Union[str, int]]] = (),
                   edge_pairs: Sequence[Tuple[Union[str, int], Union[str, int]]] = ()) -> SymmetrySet:
    """What a glass built as two mirror halves declares (`C-SYM-01`), from its construction's own
    index arithmetic: for each pair (a, b) of ``point_pairs``, Hermite point i of edge a and point
    m − 1 − i of edge b are mirror images (an edge paired with itself pairs its two halves; with an
    odd count its middle point is on the line, its normal along it); each pair of ``edge_pairs``
    is a pair of whole edges; the outline's vertices are paired where they lie; and the outline is
    symmetric as a whole. Edges are named by functional label where it is unique, else by index.
    Vertices pair by the outline's own order (`vertex_pairs`).

    Several edges that are pieces of one spline (a ``domain`` each) share its points: pair them
    once, through one of the pieces.

    Raises:
        SymmetryError: The glass has no name, an edge is not a spline, or two paired edges hold
            different counts of points.
    """
    name = getattr(glass, "name", None)
    if not name:
        raise SymmetryError(f"name the {type(glass).__name__} first: its symmetry's constraints name the "
                            f"pieces they tie")
    out = SymmetrySet().add_line(line)
    for a, b in point_pairs:
        try:
            (_, sa), (_, sb) = _edge(glass, a), _edge(glass, b)
        except _Unresolved as exc:
            raise SymmetryError(str(exc)) from None
        da, db = (glass.path[s.path_indices[0]].get("curve") for s in (sa, sb))
        if not all(isinstance(d, dict) and d.get("type") == "spline" for d in (da, db)):
            raise SymmetryError(f"{name}: edges {a!r} and {b!r} must both be splines to pair their points")
        m = len(db["points"])
        if len(da["points"]) != m:
            raise SymmetryError(f"{name}: edges {a!r} and {b!r} hold {len(da['points'])} and {m} points")
        if sa.index == sb.index:
            for i in range(m // 2):
                out.add(Symmetric(PointRef(name, a, i), PointRef(name, b, m - 1 - i), line.name))
            if m % 2:
                out.add(OnLine(PointRef(name, a, m // 2), line.name))
                out.add(NormalAlong(PointRef(name, a, m // 2), line.name))
        else:
            for i in range(m):
                out.add(Symmetric(PointRef(name, a, i), PointRef(name, b, m - 1 - i), line.name))
    for a, b in edge_pairs:
        out.add(SymmetricEdges((name, a), (name, b), line.name))
    # the line is in the frame the glass was built in, its vertices where it is now: pair them about
    # the line placed as the glass was (`declared` places the line it returns)
    for i, j in vertex_pairs(glass, placed_line(glass, line)):
        out.add(Symmetric(VertexRef(name, i), VertexRef(name, j), line.name) if i != j
                else OnLine(VertexRef(name, i), line.name))
    out.add(Symmetric(ObjectRef(name), ObjectRef(name), line.name))
    return out


def placed_line(obj: Any, line: MirrorLine) -> MirrorLine:
    """A line of `obj`'s construction (in the frame it was built in), placed where `obj` now is."""
    from .placement import placement_of  # noqa: PLC0415
    p = placement_of(obj)
    return line if p.is_identity else MirrorLine(line.name, p.apply(line.point), p.apply_vector(line.direction))


def vertex_pairs(glass: Any, line: MirrorLine) -> List[Tuple[int, int]]:
    """An outline's vertex pairs (i, j), i <= j, under the mirror: a mirror reverses the order of a
    closed outline, so it maps vertex k to vertex (c − k) mod n for one c, the one whose pairs lie
    nearest their images over the whole outline. A vertex moved off its place does not change c: its
    pair is kept, and reads how far it moved. (i, i) is a vertex on the line."""
    vertices = [(float(p["x"]), float(p["y"])) for p in glass.path]
    n = len(vertices)
    images = [line.mirror(v) for v in vertices]
    best = min(range(n), key=lambda c: sum(math.dist(images[k], vertices[(c - k) % n]) for k in range(n)))
    return sorted({(min(k, (best - k) % n), max(k, (best - k) % n)) for k in range(n)})


def mirrored_pair(element: Any, left: Any, right: Any, line: MirrorLine) -> SymmetrySet:
    """What an element of two mirror-image parts declares: the parts are each other's image, and the
    element is symmetric as a whole (the flow-line mirrors)."""
    if not getattr(element, "name", None) or not getattr(left, "name", None) or not getattr(right, "name", None):
        raise SymmetryError(f"name the {type(element).__name__} first: its symmetry's constraints name its parts")
    return (SymmetrySet().add_line(line)
            .add(Symmetric(ObjectRef(left.name), ObjectRef(right.name), line.name))
            .add(Symmetric(ObjectRef(element.name), ObjectRef(element.name), line.name)))


# --- a scene's symmetry: its elements' own and the user's -------------------------------------------

#: The owner of the constraints a user declares (or accepts from `infer_symmetry`), kept with the scene.
USER = "user"


def user_symmetry(scene: Any) -> Optional[SymmetrySet]:
    """The constraints the user declared on `scene` (saved with it in the scene file), or None."""
    s = getattr(scene, "user_symmetry", None)
    return s if isinstance(s, SymmetrySet) and (s.lines or s.constraints) else None


def set_user_symmetry(scene: Any, symmetry: Optional[SymmetrySet]) -> None:
    """Set (or, with None or an empty set, clear) the user's constraints on `scene`."""
    scene.user_symmetry = symmetry if symmetry is not None and (symmetry.lines or symmetry.constraints) else None


def scene_symmetry(scene: Any) -> List[Tuple[str, SymmetrySet]]:
    """Every symmetry the scene holds, each with its owner: each designed element's own (by its name,
    rebuilt from its recipe, never saved), then the user's (`USER`). Each set is measured against its
    own lines, so two elements may each name a line ``axis``."""
    out: List[Tuple[str, SymmetrySet]] = []
    seen: set = set()
    for obj in getattr(scene, "objs", []):
        owner = obj
        while getattr(owner, "_built_inside", None) is not None:
            owner = owner._built_inside
        if id(owner) in seen:
            continue
        seen.add(id(owner))
        own = declared(owner)
        if own is not None and own.constraints:
            out.append((owner.name, own))
    user = user_symmetry(scene)
    if user is not None:
        out.append((USER, user))
    return out


@dataclass(frozen=True)
class SceneSymmetry:
    """A scene's symmetry measured: every set's constraints in one report, worst first, and the
    owner of each row (`owners[k]` is `report.entries[k]`'s)."""
    sets: Tuple[Tuple[str, SymmetrySet], ...]
    report: SymmetryReport
    owners: Tuple[str, ...]

    def line(self, owner: str, name: str) -> Optional[MirrorLine]:
        for o, s in self.sets:
            if o == owner and name in s.lines:
                return s.lines[name]
        return None


def scene_report(scene: Any, tol: float = DISTANCE_TOL, angle_tol_deg: float = ANGLE_TOL_DEG,
                 owner: Optional[str] = None, about: Optional[str] = None) -> SceneSymmetry:
    """`symmetry_report` over every set of `scene_symmetry` (or the one of `owner`), merged worst first;
    never raises (`C-SYM-05`). With ``about``, only the constraints measured against the scene axis of
    that name: those bound to it (`Coaxial`), and the user's that name it as their line."""
    sets = tuple((o, s) for o, s in scene_symmetry(scene) if owner is None or o == owner)
    rows: List[Tuple[float, int, str, Residual]] = []
    for o, s in sets:
        for r in symmetry_report(scene, s, tol, angle_tol_deg).entries:
            if about is not None and not (r.line == about and (r.kind == "coaxial" or
                                                              (o == USER and about not in s.lines))):
                continue
            key = max(r.distance / tol if tol > 0 else r.distance,
                      r.angle_deg / angle_tol_deg if angle_tol_deg > 0 else r.angle_deg)
            rows.append((key, len(rows), o, r))
    rows.sort(key=lambda t: (-t[0], t[1]))
    entries = tuple(r for _, _, _, r in rows)
    report = SymmetryReport(entries=entries, holds=sum(r.status == "holds" for r in entries),
                            broken=sum(r.status == "broken" for r in entries),
                            unresolved=sum(r.status == "unresolved" for r in entries),
                            tol=tol, angle_tol_deg=angle_tol_deg)
    return SceneSymmetry(sets=sets, report=report, owners=tuple(o for _, _, o, _ in rows))


# --- attach mode: an element's placement derived from a scene axis ----------------------------------

@dataclass(frozen=True)
class Attachment:
    """How an element sits on a scene axis: its centre ``along`` the axis from the axis's point, off
    it by ``decenter`` (positive on the right of the axis's direction), its own line turned by
    ``tilt_deg`` from the axis (counter-clockwise). A deliberate misalignment is two numbers, not a
    new geometry."""
    axis: str
    along: float = 0.0
    decenter: float = 0.0
    tilt_deg: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {"axis": self.axis, "along": self.along, "decenter": self.decenter, "tilt_deg": self.tilt_deg}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Attachment":
        if not isinstance(d, dict) or "axis" not in d or not set(d) <= {"axis", "along", "decenter", "tilt_deg"}:
            raise SymmetryError(f"an attachment is {{'axis', 'along', 'decenter', 'tilt_deg'}}, got {d!r}")
        out = cls(str(d["axis"]), float(d.get("along", 0.0)), float(d.get("decenter", 0.0)),
                  float(d.get("tilt_deg", 0.0)))
        if not all(math.isfinite(v) for v in (out.along, out.decenter, out.tilt_deg)) or abs(out.tilt_deg) >= 90:
            raise SymmetryError(f"an attachment's offsets are finite and its tilt within ±90°, got {d!r}")
        return out


def attachment_of(obj: Any) -> Optional[Attachment]:
    """How `obj` is attached to a scene axis, or None."""
    a = getattr(obj, "_attachment", None)
    return a if isinstance(a, Attachment) else None


def attached(scene: Any, axis: Optional[str] = None) -> List[Any]:
    """The elements of the scene attached to a scene axis (or to `axis`), each once."""
    out, seen = [], set()
    for obj in getattr(scene, "objs", []):
        owner = obj
        while getattr(owner, "_built_inside", None) is not None:
            owner = owner._built_inside
        a = attachment_of(owner)
        if a is not None and id(owner) not in seen and (axis is None or a.axis == axis):
            seen.add(id(owner))
            out.append(owner)
    return out


def _frame(scene: Any, obj: Any, axis: MirrorLine) -> Tuple[XY, XY]:
    """An element's own frame on its line: the foot of its centre, and its line's direction taken in
    the axis's sense."""
    line = own_line(obj)
    c = _centre(scene, obj.name)
    d = line.direction
    t = (c[0] - line.point[0]) * d[0] + (c[1] - line.point[1]) * d[1]
    foot = (line.point[0] + t * d[0], line.point[1] + t * d[1])
    if d[0] * axis.direction[0] + d[1] * axis.direction[1] < 0:
        d = (-d[0], -d[1])
    return foot, d


def _place_on(scene: Any, obj: Any, axis: SymmetryAxis, a: Attachment) -> None:
    """Move and turn `obj` rigidly so it sits on `axis` with the offsets of `a`."""
    import types  # noqa: PLC0415
    from .placement import Placement, place  # noqa: PLC0415
    view = scene if getattr(scene, "objs", None) is not None and any(o is obj for o in scene.objs) \
        else types.SimpleNamespace(objs=[obj])
    try:
        foot, d = _frame(view, obj, axis.line)
    except (SymmetryError, _Unresolved) as exc:
        raise SymmetryError(f"{getattr(obj, 'name', obj)!r} cannot be attached: {exc}") from None
    u = axis.direction
    n = (u[1], -u[0])
    tilt = math.radians(a.tilt_deg)
    target = (math.cos(tilt) * u[0] - math.sin(tilt) * u[1], math.sin(tilt) * u[0] + math.cos(tilt) * u[1])
    origin = (axis.point[0] + a.along * u[0] + a.decenter * n[0], axis.point[1] + a.along * u[1] + a.decenter * n[1])
    turn = math.degrees(math.atan2(d[0] * target[1] - d[1] * target[0], d[0] * target[0] + d[1] * target[1]))
    if abs(turn) <= 1e-12 and math.hypot(origin[0] - foot[0], origin[1] - foot[1]) <= 1e-12:
        return                                            # already there: round-off is not a move
    place(obj, Placement.turned(turn, foot).then(Placement.moved(origin[0] - foot[0], origin[1] - foot[1])))


def attach(scene: Any, element: str, axis: str = "axis", along: Optional[float] = None,
           decenter: float = 0.0, tilt_deg: float = 0.0) -> Attachment:
    """Attach an element to a scene axis: its placement derived from the axis (FreeCAD's attachment).
    It is moved and turned rigidly so its own line lies on the axis, turned by ``tilt_deg``, its
    centre ``along`` the axis from the axis's point (default: where it is now) and off it by
    ``decenter``. Moving or turning the axis then moves it (`set_axis`, `C-SYM-10`). The element is
    also bound (`bind`), so the misalignment table lists it.

    Raises:
        SymmetryError: No such axis or element, the element declares no line, or it cannot be turned.
    """
    ax = scene_axes(scene).get(axis)
    if ax is None:
        raise SymmetryError(f"no scene axis {axis!r}; axes: {', '.join(scene_axes(scene)) or 'none'}")
    try:
        obj = _object(scene, element)
    except _Unresolved as exc:
        raise SymmetryError(str(exc)) from None
    if along is None:
        try:
            foot, _ = _frame(scene, obj, ax.line)
        except _Unresolved as exc:
            raise SymmetryError(str(exc)) from None
        along = (foot[0] - ax.point[0]) * ax.direction[0] + (foot[1] - ax.point[1]) * ax.direction[1]
    a = Attachment(axis, float(along), float(decenter), float(tilt_deg))
    Attachment.from_dict(a.as_dict())                     # checked
    try:
        _place_on(scene, obj, ax, a)
    except ValueError as exc:
        raise SymmetryError(str(exc)) from None
    obj._attachment = a
    bind(scene, obj.name, axis)
    return a


def set_attachment(scene: Any, element: str, **offsets: float) -> Attachment:
    """Change an attached element's offsets (``along``, ``decenter``, ``tilt_deg``): a tolerance sweep
    changes numbers, not geometry.

    Raises:
        SymmetryError: The element is not attached, or the offsets are not numbers.
    """
    try:
        obj = _object(scene, element)
    except _Unresolved as exc:
        raise SymmetryError(str(exc)) from None
    a = attachment_of(obj)
    if a is None:
        raise SymmetryError(f"{element!r} is not attached to an axis (attach)")
    unknown = set(offsets) - {"along", "decenter", "tilt_deg"}
    if unknown:
        raise SymmetryError(f"offsets are along, decenter and tilt_deg; got {', '.join(sorted(unknown))}")
    new = Attachment.from_dict({**a.as_dict(), **offsets})
    _place_on(scene, obj, scene_axes(scene)[a.axis], new)
    obj._attachment = new
    return new


def detach(scene: Any, element: str) -> None:
    """Detach an element: it stays where it is, its binding (measure mode) is kept."""
    try:
        obj = _object(scene, element)
    except _Unresolved as exc:
        raise SymmetryError(str(exc)) from None
    if attachment_of(obj) is None:
        raise SymmetryError(f"{element!r} is not attached to an axis")
    obj._attachment = None


@dataclass(frozen=True)
class Misalignment:
    """One element bound to a scene axis: its signed decenter and tilt, and whether they are within
    the tolerances (``status`` as a residual's)."""
    element: str
    axis: str
    decenter: float
    tilt_deg: float
    status: str
    detail: str = ""


def misalignment(scene: Any, axis: Optional[str] = None, tol: float = DISTANCE_TOL,
                 angle_tol_deg: float = ANGLE_TOL_DEG) -> List[Misalignment]:
    """The misalignment table: every element bound to a scene axis (or to `axis`) by a `Coaxial` of
    the user's, its decenter and tilt, worst first. The table a tolerance analysis starts from.
    Never raises: an element that cannot be measured has infinite offsets and status ``unresolved``."""
    user = user_symmetry(scene)
    rows: List[Misalignment] = []
    for c in (user.constraints if user is not None else []):
        if not isinstance(c, Coaxial) or (axis is not None and c.axis != axis):
            continue
        try:
            dec, tilt = _coaxial(scene, c)
        except _Unresolved as exc:
            rows.append(Misalignment(c.a.name, c.axis, math.inf, math.inf, "unresolved", str(exc)))
            continue
        status = "holds" if abs(dec) <= tol and abs(tilt) <= angle_tol_deg else "broken"
        rows.append(Misalignment(c.a.name, c.axis, dec, tilt, status))

    def key(m: Misalignment) -> float:
        return max(abs(m.decenter) / tol if tol > 0 else abs(m.decenter),
                   abs(m.tilt_deg) / angle_tol_deg if angle_tol_deg > 0 else abs(m.tilt_deg))
    return sorted(rows, key=key, reverse=True)


def bind(scene: Any, element: str, axis: str = "axis") -> Coaxial:
    """Bind an element to a scene axis in measure mode: a `Coaxial` added to the user's constraints.
    The element stays where it is; the constraint measures it.

    Raises:
        SymmetryError: No such axis, or the element cannot be measured against it.
    """
    c = Coaxial(ObjectRef(element), axis)
    coaxial_offsets(scene, element, axis)                 # resolves, or says why not
    user = user_symmetry(scene) or SymmetrySet()
    if c.id not in {k.id for k in user.constraints}:
        user = SymmetrySet(dict(user.lines), list(user.constraints) + [c])
    set_user_symmetry(scene, user)
    return c


def bound_axis(scene: Any, element: str) -> Optional[str]:
    """The scene axis `element` is bound to: the one it is attached to, else the one a `Coaxial` of the
    user's binds it to (the first), else None."""
    try:
        obj = _object(scene, element)
    except _Unresolved:
        return None
    a = attachment_of(obj)
    if a is not None and a.axis in scene_axes(scene):
        return a.axis
    user = user_symmetry(scene)
    for c in (user.constraints if user is not None else []):
        if isinstance(c, Coaxial) and c.a.name == obj.name and c.axis in scene_axes(scene):
            return c.axis
    return None


def pairing_axis(scene: Any, element: Optional[str] = None) -> Optional[SymmetryAxis]:
    """The scene axis a pairing tool takes mirror pairs about (`C-SYM-11`), or None to fall back on an
    element's own line: the axis `element` is bound to; without an element, the one axis of the scene
    that any element is bound to (None if none is, or several are).

    Pairing an element about its own line hides how far it is off the scene axis: a lens decentred by
    δ is symmetric about its own line, and its pairs there show nothing. About the scene axis they
    show the decenter.
    """
    axes = scene_axes(scene)
    if element is not None:
        name = bound_axis(scene, element)
        return axes.get(name) if name is not None else None
    bound = {m.axis for m in misalignment(scene)} | {attachment_of(o).axis for o in attached(scene)}
    bound &= set(axes)
    return axes[next(iter(bound))] if len(bound) == 1 else None


def ref_point(scene: Any, ref: Ref) -> Optional[XY]:
    """Where a Hermite point or a vertex reference is (for drawing), or None: another kind, or unresolved."""
    try:
        if isinstance(ref, PointRef):
            return _hermite(scene, ref)[0]
        if isinstance(ref, VertexRef):
            return _vertex(scene, ref)
    except (_Unresolved, ArithmeticError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        return None
    return None


def constraint_dict(c: Constraint) -> Dict[str, Any]:
    """A constraint as the scene file and the agent tools write it."""
    return _constraint_dict(c)


def constraint_from_dict(d: Dict[str, Any]) -> Constraint:
    """A constraint from its dict (`constraint_dict`); raises `SymmetryError` with what is wrong."""
    if not isinstance(d, dict):
        raise SymmetryError(f"a constraint is a dict with 'kind', got {d!r}")
    try:
        return _constraint_from(d)
    except KeyError as exc:
        raise SymmetryError(f"constraint {d!r} lacks {exc}") from None
    except (TypeError, ValueError) as exc:
        raise SymmetryError(f"constraint {d!r}: {exc}") from None


__all__ = ["ANGLE_TOL_DEG", "Coaxial", "DISTANCE_TOL", "GENERATORS", "Misalignment", "MirrorLine",
           "SymmetryAxis", "AcrossLine", "Attachment", "across_lines", "add_axis", "attach", "attached", "attachment_of", "bind", "detach",
           "set_attachment", "coaxial_offsets", "misalignment", "offsets", "own_line",
           "bound_axis", "pairing_axis", "placed_line", "remove_axis", "scene_axes", "set_axis", "NormalAlong", "ObjectRef", "OnLine", "PointRef",
           "Residual", "SceneSymmetry", "Symmetric", "SymmetricEdges", "SymmetryError", "SymmetryReport",
           "SymmetrySet", "USER", "VertexRef", "axis_line", "bisector", "constraint_dict", "constraint_from_dict", "declared", "edge_index",
           "infer_symmetry", "mirrored_glass", "mirrored_pair", "pair_by_position", "ref_point", "vertex_pairs", "report_of", "residual", "scene_report",
           "scene_symmetry", "set_user_symmetry", "symmetry_report", "user_symmetry"]
