"""
Python-specific module: the graph editor's scene canvas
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
The scene canvas: the preview's optics, drawn as the scene builder draws them,
and edited there into the graph's own inputs
===============================================================================
The preview (`graph.preview`) works out the scene the graph makes. The scene
canvas draws it with the scene builder's drawing (`builder.SceneEditor`): its
own view, panned and zoomed, each object under the pointer, the rays of a
quick trace. What a person does there changes **the graph**, never a scene of
its own: the graph stays the one record of the design, and the scene is drawn
again from it.

- **A click** selects the node that made the object, so its form, the graph's,
  is the one where its numbers are changed.
- **A drag of a whole object** becomes its node's placing inputs:
  - standing on an axis: the move along the axis is added to ``along``, and
    the move across it to ``off_axis``;
  - else, its positions given as numbers (``p1``, ``p2``, ``position``) are
    each moved by it;
  - an element remade by another (a ``SculptedGlass``'s base) is moved
    through what it was made from.
- **A drag of an end** (a detector's ``p1``) sets that input, for an object
  placed by its ends. One standing on an axis has its ends from its
  ``width`` and its place: refused, with the inputs to change.
- **A drag of an axis** moves its ``point``.

A refused drag leaves the graph as it was, the reason said. A move is
rounded to the view's pixel, so a drag gives ``0.25 mm``, not
``0.2501937 mm``.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from ..blocks import get_block
from .document import wire_source, wires_of

#: The view's nominal size, screen pixels; the page scales the drawing to the room it has.
WIDTH, HEIGHT = 800, 380
#: Screen pixels per scene unit for a scene that is one point (a lone point source).
POINT_SCALE = 40.0
#: Inputs that take an element to make another of it (`preview.REMAKES`): a drag of what is made moves what it is made
#: from, when what is made has no place of its own.
_MAKERS = {"SculptedGlass": "base", "array_of": "entry"}


class CanvasError(ValueError):
    """A drag that cannot be carried into the graph; the message says why."""


def _kind(t: Any) -> str:
    while hasattr(t, "inner"):
        t = t.inner
    return t.name


def _step(scale: float) -> float:
    """The round step a drag is given in: a power of ten no longer than one screen pixel."""
    return 10.0 ** math.floor(math.log10(1.0 / scale)) if scale > 0 else 1e-3


def _rounded(v: float, step: float) -> float:
    return round(round(v / step) * step, 12)


class SceneCanvas:
    """The scene builder's view over the scene a graph makes (see the module's text).

    Each scene shown keeps the view (centre and scale) of the one before; the first is fitted.
    """

    def __init__(self, width: int = WIDTH, height: int = HEIGHT) -> None:
        self.width, self.height = width, height
        self.editor: Any = None                         # a SceneEditor over the scene shown
        self.owners: Dict[str, str] = {}                # a scene object's name -> the node that made it
        self.axes: Dict[str, str] = {}                  # an axis's name -> the node that made it
        self.segments: List[Any] = []
        self._svg: Optional[Tuple[Any, str]] = None
        self._wide = False                              # whether the view was fitted to more than a point

    # --- what is shown ------------------------------------------------------------

    def show(self, scene: Any, segments: List[Any], owners: Dict[str, str], axes: Dict[str, str]) -> None:
        """Draw ``scene`` (made by the nodes ``owners`` names) with the rays ``segments``, in the view kept."""
        from ..builder.editor import SceneEditor, extent_points  # noqa: PLC0415 -- the builder is the drawing
        view = None if self.editor is None or not self._wide else (self.editor.center, self.editor.scene.scale)
        scene.snap_to_grid = False                      # a drag gives what was dragged, rounded to a pixel
        self.editor = SceneEditor(scene, width=self.width, height=self.height, quick_max_rays=0)
        pts = [p for o in scene.objs for p in extent_points(o)]
        self._wide = len({(round(x, 9), round(y, 9)) for x, y in pts}) > 1
        if view is not None:                            # the view kept, once fitted to a scene with an extent
            self.editor.center, self.editor.scene.scale = view
        elif not self._wide:
            self.editor.scene.scale = POINT_SCALE       # one point: about 20 mm across, not a fit to nothing
        self.owners, self.axes, self.segments, self._svg = owners, axes, segments, None

    def clear(self) -> None:
        self.editor, self.owners, self.axes, self.segments, self._svg, self._wide = None, {}, {}, [], None, False

    def node_of(self, obj: Any) -> Optional[str]:
        """The node that made a scene object (a designed element's part: its element's)."""
        return self.owners.get(self.editor._owner(obj).name)

    def state(self) -> Optional[Dict[str, Any]]:
        """What the page draws: ``svg``, ``view``, and each object with its node, its ``at`` for a point object, and the
        ``handles`` of an object moved by its ends."""
        if self.editor is None:
            return None
        ed = self.editor
        key = (id(ed.scene), ed.center.x, ed.center.y, ed.scene.scale)
        if self._svg is None or self._svg[0] != key:
            self._svg = (key, ed.svg(self.segments))
        objects = []
        for obj in ed.scene.objs:
            owner = ed._owner(obj)
            entry: Dict[str, Any] = {"uuid": obj.uuid, "name": obj.name, "node": self.owners.get(owner.name),
                                     "owner": owner.name if owner is not obj else None}
            x, y = getattr(obj, "x", None), getattr(obj, "y", None)
            if isinstance(x, (int, float)) and isinstance(y, (int, float)) and not hasattr(obj, "p1"):
                entry["at"] = [x, y]
            handles = ed._handles(obj)
            if handles:
                entry["handles"] = handles
            objects.append(entry)
        return {"svg": self._svg[1], "objects": objects, "axes": self.axes,
                "view": {"viewbox": ed.viewbox(), "scale": ed.scene.scale, "width": ed.width, "height": ed.height}}

    def view(self, m: Dict[str, Any]) -> None:
        """``fit``, ``zoom`` about (``x``, ``y``), or ``pan`` by [dx, dy], as the builder's ``view`` message."""
        if self.editor is None:
            raise CanvasError("the scene canvas has nothing to show yet")
        self.editor._on_view(m)

    # --- a drag, as the graph's inputs ------------------------------------------------

    def drag(self, doc: Dict[str, Any], m: Dict[str, Any], live: Dict[str, Dict[str, Any]]) -> Tuple[str, List[str]]:
        """Carry a drag into ``doc`` (changed in place): from (``x0``, ``y0``) to (``x1``, ``y1``), on the object the page
        drew there (``target``), or on the axis ``axis``. ``live``: the values the preview worked out, by node. Returns
        the node changed and what was set, each as ``node.input = value``. Raises `CanvasError`, ``doc`` untouched."""
        if self.editor is None:
            raise CanvasError("the scene canvas has nothing to show yet")
        x0, y0, x1, y1 = (float(m[k]) for k in ("x0", "y0", "x1", "y1"))
        dx, dy = x1 - x0, y1 - y0
        step = _step(self.editor.scene.scale)
        nodes = {n["id"]: n for n in doc["nodes"]}
        if m.get("axis") is not None:
            nid = self.axes.get(m["axis"])
            if nid is None:
                raise CanvasError(f"the axis {m['axis']!r} was not made by a node of the graph")
            return nid, self._shift_points(nodes[nid], dx, dy, step, what="the axis")
        hit = self.editor.pick({"x": x0, "y": y0, "target": m.get("target")})
        if hit is None:
            raise CanvasError("nothing there to drag")
        obj, ctx = hit
        nid = self.node_of(obj)
        if nid is None or nid not in nodes:
            raise CanvasError(f"{self.editor._owner(obj).name} was not made by a node of the graph")
        if ctx is None or ctx.get("part", 0) == 0:     # pressed on its drawing, off its ends: the whole of it
            return self._move(nodes, nid, dx, dy, step, live)
        from ..core.mouse import Mouse, MousePoint  # noqa: PLC0415
        before = obj.serialize()
        moved = type(obj)(self.editor.scene, dict(before))        # a copy: the scene shown is the graph's, left alone
        moved.on_drag(Mouse(MousePoint(x1, y1), self.editor.scene), ctx, False, False)
        after = moved.serialize()
        moved = {k: after[k] for k in after if isinstance(after[k], dict) and set(after[k]) == {"x", "y"}
                 and after[k] != before.get(k)}
        return nid, self._set_ends(nodes[nid], moved, step)

    def _move(self, nodes: Dict[str, Dict[str, Any]], nid: str, dx: float, dy: float, step: float,
              live: Dict[str, Dict[str, Any]]) -> Tuple[str, List[str]]:
        node = nodes[nid]
        block = get_block(node["block"])
        ports = {p.name: p for p in block.inputs}
        given = node.setdefault("inputs", {})
        if given.get("axis") is not None and "along" in ports:
            axis = self._axis_of(node, live)
            ux, uy = axis.direction
            along, across = dx * ux + dy * uy, dx * uy - dy * ux            # off_axis: to the right of the light
            done = []
            for name, d in (("along", along), ("off_axis", across)):
                d = _rounded(d, step)
                if abs(d) < step / 2:
                    continue
                if name not in ports:
                    raise CanvasError(f"{nid} stands on the axis and has no {name}: it moves along the axis only")
                done.append(self._add(node, ports[name], d))
            return nid, done
        try:
            return nid, self._shift_points(node, dx, dy, step, what=nid)
        except CanvasError:
            maker = _MAKERS.get(block.name)
            sources = [wire_source(w)[0] for w in wires_of(given.get(maker))] if maker else []
            if len(sources) == 1 and sources[0] in nodes:
                return self._move(nodes, sources[0], dx, dy, step, live)
            raise

    @staticmethod
    def _add(node: Dict[str, Any], port: Any, d: float) -> str:
        """``d`` added to a length input given as a number (its default if not given); refused when it is wired."""
        given = node["inputs"]
        value = given.get(port.name)
        if value is not None and any(True for _ in wires_of(value)):
            raise CanvasError(f"{node['id']}.{port.name} is wired from {wire_source(next(wires_of(value)))[0]}: "
                              f"change it there, or give {port.name} a number")
        old = port.type.parse(value, port.name) if value is not None else (port.default or 0.0)
        new = round(float(old) + d, 12)
        given[port.name] = port.type.format(new)
        return f"{node['id']}.{port.name} = {given[port.name]}"

    @staticmethod
    def _axis_of(node: Dict[str, Any], live: Dict[str, Dict[str, Any]]) -> Any:
        value = node["inputs"]["axis"]
        ends = [wire_source(w) for w in wires_of(value)]
        if ends:
            src, port = ends[0]
            got = (live.get(src) or {}).get(port)
            if got is None:
                raise CanvasError(f"{node['id']}'s axis, from {src}, is not worked out yet")
            return got
        port = next(p for p in get_block(node["block"]).inputs if p.name == "axis")
        return port.type.parse(value, "axis")

    @staticmethod
    def _shift_points(node: Dict[str, Any], dx: float, dy: float, step: float, what: str) -> List[str]:
        """Each position input given as numbers (or required, from its default) moved by (dx, dy)."""
        block = get_block(node["block"])
        given = node.setdefault("inputs", {})
        dx, dy = _rounded(dx, step), _rounded(dy, step)
        done = []
        for p in block.inputs:
            if _kind(p.type) != "position" or p.name in ("from_place",):
                continue
            value = given.get(p.name)
            if value is not None and any(True for _ in wires_of(value)):
                raise CanvasError(f"{node['id']}.{p.name} is wired from {wire_source(next(wires_of(value)))[0]}: "
                                  "move that instead")
            if value is None and p.default is None:     # an end not given: the block works it out
                continue
            x, y = p.type.parse(value, p.name) if value is not None else p.default
            given[p.name] = [_rounded(x + dx, step), _rounded(y + dy, step)]
            done.append(f"{node['id']}.{p.name} = {given[p.name]}")
        if not done:
            raise CanvasError(f"{what} has no place given as numbers to move: it is placed by "
                              f"{', '.join(k for k in given if k not in ('name',)) or 'its defaults'}; "
                              "change its place in its form")
        return done

    @staticmethod
    def _set_ends(node: Dict[str, Any], moved: Dict[str, Dict[str, float]], step: float) -> List[str]:
        block = get_block(node["block"])
        ports = {p.name: p for p in block.inputs}
        given = node.setdefault("inputs", {})
        if not moved:
            return []
        if given.get("axis") is not None:
            raise CanvasError(f"{node['id']} stands on the axis: its ends follow its width, along, off_axis and turn; "
                              "set them in its form, or drag it whole")
        done = []
        for key, p in moved.items():
            port = ports.get(key)
            if port is None or _kind(port.type) != "position":
                raise CanvasError(f"{block.name} has no input {key!r} to take this end: change it in its form")
            value = given.get(key)
            if value is not None and any(True for _ in wires_of(value)):
                raise CanvasError(f"{node['id']}.{key} is wired from {wire_source(next(wires_of(value)))[0]}: "
                                  "move that instead")
            given[key] = [_rounded(p["x"], step), _rounded(p["y"], step)]
            done.append(f"{node['id']}.{key} = {given[key]}")
        return done


__all__ = ["CanvasError", "HEIGHT", "POINT_SCALE", "SceneCanvas", "WIDTH"]
