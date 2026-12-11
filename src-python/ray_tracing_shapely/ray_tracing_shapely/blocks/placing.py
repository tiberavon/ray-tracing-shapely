"""
Python-specific module: blocks that place along an axis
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
Placing elements along an axis, and in groups, as blocks
===============================================================================
    axis --+--> on_axis ------> (a designed element, set down on the axis)
           +--> across_axis --> p1, p2 of a detector, a beam, a blocker; its line, to draw in the scene
           +--> fold --------> a mirror, and the axis it turns the light along
           +--> split -------> a beam splitter, and the two axes after it

A scene is mostly a row of things along the light. These blocks place them so:
an axis, and distances along it and off it, in place of coordinates.

- **Where from.** A distance is from the axis's own point or, with
  ``from_element`` and ``from_place``, from a place of an element already
  placed: a lens's ``focus``, a concentrator's ``opening``
  (`optical_elements.places`; the block `places_of` lists them).
- **Which way.** The axis points the way the light goes. `on_axis` turns an
  element so it takes its light along it, and `across_axis` gives a line's
  two ends in the order that makes a detector count, and a beam shine, along
  the axis.
- **Signs.** ``off_axis`` is to the right of the light, as a scene axis's
  decenter; ``tilt`` is counter-clockwise.

- **Round a corner.** `fold` stands a mirror on the axis and gives the axis
  after it, which starts at the mirror: what is further along is placed on it.
  `split` does so with a beam splitter, and gives two axes.

- **On a face.** `layer_on` lays a glass, or a liquid, on a flat face of one
  already placed.

An element that declares no places is refused by name.

Several elements as one wire: `array_of` repeats an element, round a point or
in a row; `list_of` groups elements already there. `assemble` takes the
groups among its entries.
===============================================================================
"""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Tuple

from .chain import flat
from .library import _json_safe
from .registry import block
from .types import (ACROSS_LINE, AXIS, DIRECTION, INTEGER, JSON, NUMBER, POSITION, SCENE_ENTRIES, SCENE_ENTRY, TEXT, BlockTypeError,
                    Choice, ListOf, Optional_, Quantity)

XY = Tuple[float, float]
_MM = Quantity("mm")

_AXIS_INPUT = (AXIS, "the axis")
_FROM_ELEMENT = (Optional_(SCENE_ENTRY), "measure the distance from a place of this element; without it, from the "
                                         "axis's own point")
_FROM_PLACE = (Optional_(TEXT), "which of that element's places, e.g. focus, opening, receiver (places_of lists them)")
_OFF_AXIS = (_MM, "how far off the axis, to the right of the light")


def _places(entry: Dict[str, Any], block_name: str) -> Dict[str, Any]:
    """The places of the element an entry makes, built in a scratch scene."""
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..optical_elements.places import places_of as of  # noqa: PLC0415
    kind = entry.get("recipe") or (entry.get("object") or {}).get("type")
    try:
        scene = sf.assemble([entry])
    except sf.SceneFileError as exc:
        raise BlockTypeError(f"{block_name}: {exc}") from None
    found = of(scene.objs[0]) if scene.objs else {}
    if not found:
        raise BlockTypeError(f"{block_name}: a {kind} does not say where its places are; give it coordinates")
    return found


def _place(entry: Dict[str, Any], name: Optional[str], block_name: str) -> Any:
    found = _places(entry, block_name)
    if name is None:
        return next(iter(found.values()))
    if name not in found:
        kind = entry.get("recipe") or entry["object"]["type"]
        raise BlockTypeError(f"{block_name}: this {kind} has no place {name!r}; its places: {', '.join(found)}")
    return found[name]


def _spot(block_name: str, axis: Any, along: float, off_axis: float, from_element: Optional[Dict[str, Any]],
          from_place: Optional[str]) -> Tuple[XY, Any]:
    """The point ``along`` the axis and ``off_axis``, and the place it is measured from (or None)."""
    start, place = 0.0, None
    if from_element is not None:
        if from_place is None:
            raise BlockTypeError(f"{block_name}: from_place: say which place of the element; "
                                 f"it has {', '.join(_places(from_element, block_name))}")
        place = _place(from_element, from_place, block_name)
    elif from_place is not None:
        raise BlockTypeError(f"{block_name}: from_place {from_place!r} needs from_element, the element it is of")
    (px, py), (ux, uy) = axis.point, axis.direction
    if place is not None:
        start = (place.point[0] - px) * ux + (place.point[1] - py) * uy
    t = start + along
    return (px + t * ux + off_axis * uy, py + t * uy - off_axis * ux), place


def _width(block_name: str, width: Optional[float], place: Any, from_place: Optional[str]) -> float:
    """The width given, or the place's own."""
    if width is None:
        width = None if place is None else place.width
        if width is None:
            raise BlockTypeError(f"{block_name}: give a width: " + (
                "it is not measured from a place" if place is None else f"a {from_place} has none of its own"))
    if not width > 0.0:
        raise BlockTypeError(f"{block_name}: the width must be positive, got {width:g} mm")
    return width


@block(inputs={"point": (POSITION, "a point on it: what distances along it start from"),
               "direction": (DIRECTION, "the way the light goes along it, e.g. [1, 0] to the right, [0, -1] down"),
               "name": (TEXT, "its name in the scene")},
       outputs={"axis": AXIS})
def axis(point: XY = (0.0, 0.0), direction: XY = (1.0, 0.0), name: str = "axis") -> Any:
    """An axis to place things along: a point, and the way the light goes."""
    from ..optical_elements.symmetry import SymmetryAxis, SymmetryError  # noqa: PLC0415
    try:
        return SymmetryAxis(name, tuple(point), tuple(direction), "mirror")
    except SymmetryError as exc:
        raise BlockTypeError(f"axis: {exc}") from None


@block(inputs={"entry": (SCENE_ENTRY, "the designed element to place")}, outputs={"places": (JSON, "by name, each place's point in mm, its direction (the way the light goes there), and its width "
                           "in mm, null if it has none")})
def places_of(entry: Dict[str, Any]) -> Dict[str, Any]:
    """Where an element's opening, receiver, focus or faces are, and how wide: the numbers of its places."""
    return {name: p.as_dict() for name, p in _places(entry, "places_of").items()}


@block(inputs={"entry": (SCENE_ENTRY, "the designed element"),
               "place": (Optional_(TEXT), "which of its places, e.g. opening, receiver, exit face (places_of lists "
                                          "them); by default its first, where the light comes in"),
               "turn": (Quantity("deg"), "the axis turned from the way the light goes there, counter-clockwise"),
               "name": (TEXT, "its name in the scene")},
       outputs={"axis": AXIS})
def axis_at(entry: Dict[str, Any], place: Optional[str] = None, turn: float = 0.0, name: str = "axis") -> Any:
    """The axis through a place of an element, the way the light goes there: to light it, or to read what leaves it.

    Distances along it start at the place: before it they are negative.

    Raises:
        BlockTypeError: An element that declares no places, or not the one named.
    """
    from ..optical_elements.placement import Placement  # noqa: PLC0415
    from ..optical_elements.symmetry import SymmetryAxis, SymmetryError  # noqa: PLC0415
    its = _place(entry, place, "axis_at")
    try:
        return SymmetryAxis(name, its.point, Placement.turned(turn).apply_vector(its.direction), "mirror")
    except SymmetryError as exc:
        raise BlockTypeError(f"axis_at: {exc}") from None


@block(inputs={"entry": (SCENE_ENTRY, "the designed element to place"), "axis": _AXIS_INPUT,
               "along": (_MM, "how far along the axis"),
               "place": (Optional_(TEXT), "which of its own places is put there; by default its first, where the "
                                          "light comes in"),
               "from_element": _FROM_ELEMENT, "from_place": _FROM_PLACE, "off_axis": _OFF_AXIS,
               "tilt": (Quantity("deg"), "turned from the axis, counter-clockwise, about that place")},
       outputs={"entry": SCENE_ENTRY})
def on_axis(entry: Dict[str, Any], axis: Any, along: float = 0.0, place: Optional[str] = None,
            from_element: Optional[Dict[str, Any]] = None, from_place: Optional[str] = None,
            off_axis: float = 0.0, tilt: float = 0.0) -> Dict[str, Any]:
    """A designed element set down on an axis, turned to take its light along it.

    Raises:
        BlockTypeError: An element that declares no places, or not the one named.
    """
    from ..optical_elements.placement import Placement  # noqa: PLC0415
    its = _place(entry, place, "on_axis")
    target, _ = _spot("on_axis", axis, along, off_axis, from_element, from_place)
    (dx, dy), (ux, uy) = its.direction, axis.direction
    turn = math.degrees(math.atan2(dx * uy - dy * ux, dx * ux + dy * uy)) + tilt
    step = Placement.turned(turn, its.point) if abs(turn) > 1e-12 else Placement()
    step = step.then(Placement.moved(target[0] - its.point[0], target[1] - its.point[1]))
    out = {k: v for k, v in entry.items() if k not in ("placement", "attachment")}
    now = (Placement.from_dict(entry["placement"]) if entry.get("placement") else Placement()).then(step)
    if not now.is_identity:
        out["placement"] = now.as_dict()
    return out


def _line_across(block_name: str, axis: Any, along: float, width: Optional[float], from_element: Optional[Dict[str, Any]],
                 from_place: Optional[str], off_axis: float, turn: float) -> Tuple[XY, XY, XY, XY]:
    """A line across an axis, turned from square: its two ends, its middle, and the point of the axis it is beside.

    The ends are in the order that makes a detector count, and a beam shine, along the axis: light crossing p1 -> p2
    from its left to its right counts.
    """
    (mx, my), place = _spot(block_name, axis, along, off_axis, from_element, from_place)
    half, (ux, uy) = 0.5 * _width(block_name, width, place, from_place), axis.direction
    foot = (mx - off_axis * uy, my + off_axis * ux)
    if turn % 360.0 == 180.0:
        ux, uy = -ux, -uy
    elif turn:
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        ux, uy = c * ux - s * uy, s * ux + c * uy
    return (mx + half * uy, my - half * ux), (mx - half * uy, my + half * ux), (mx, my), foot


@block(inputs={"axis": _AXIS_INPUT, "along": (_MM, "how far along the axis"),
               "width": (Optional_(_MM), "the line's length; without it, the width of from_place"),
               "from_element": _FROM_ELEMENT, "from_place": _FROM_PLACE, "off_axis": _OFF_AXIS,
               "turn": (Quantity("deg"), "turned from square to the axis, counter-clockwise, about its middle"),
               "facing": (Choice(["along", "against"]), "along: a beam shines, and a detector counts light, the way "
                                                        "the axis points; against: the other way")},
       outputs={"p1": (POSITION, "one end: wire it to p1"), "p2": (POSITION, "the other end: wire it to p2"),
                "middle": (POSITION, "its middle, e.g. for a point source"),
                "line": (ACROSS_LINE, "the line itself: wire it to assemble's lines, to see it in the scene")})
def across_axis(axis: Any, along: float = 0.0, width: Optional[float] = None,
                from_element: Optional[Dict[str, Any]] = None, from_place: Optional[str] = None,
                off_axis: float = 0.0, turn: float = 0.0, facing: str = "along") -> Dict[str, Any]:
    """The two ends of a line across an axis, for things to share, or to draw. A light or a detector takes an axis itself.

    Raises:
        BlockTypeError: No width given and none to be had, or an element or place that is not there.
    """
    from ..optical_elements.symmetry import AcrossLine  # noqa: PLC0415
    p1, p2, middle, foot = _line_across("across_axis", axis, along, width, from_element, from_place, off_axis,
                                        turn + (0.0 if facing == "along" else 180.0))
    return {"p1": p1, "p2": p2, "middle": middle, "line": AcrossLine(foot, p1, p2)}


def _slanted(block_name: str, axis: Any, along: float, turn: float, width: Optional[float],
             from_element: Optional[Dict[str, Any]], from_place: Optional[str]) -> Tuple[XY, XY, XY, XY]:
    """A flat plate on an axis that reflects the light round by ``turn``: where it stands, its two ends, and the way
    the light goes after it."""
    (x, y), place = _spot(block_name, axis, along, 0.0, from_element, from_place)
    width = _width(block_name, width, place, from_place)
    half_turn = math.radians(turn) / 2.0
    slant = abs(math.sin(half_turn))                  # how much of its length faces the light
    if slant < 1e-6:
        raise BlockTypeError(f"{block_name}: a turn of {turn:g} deg leaves the light as it was")
    (ux, uy), c, s = axis.direction, math.cos(half_turn), math.sin(half_turn)
    half = 0.5 * width / slant
    mx, my = half * (c * ux - s * uy), half * (s * ux + c * uy)      # along the plate: halfway round the turn
    c, s = math.cos(2 * half_turn), math.sin(2 * half_turn)
    return (x, y), (x - mx, y - my), (x + mx, y + my), (c * ux - s * uy, s * ux + c * uy)


def _axis_after(block_name: str, name: str, point: XY, direction: XY, axis: Any) -> Any:
    """The axis that goes on from ``axis`` at ``point``."""
    from ..optical_elements.symmetry import SymmetryAxis, SymmetryError  # noqa: PLC0415
    try:
        return SymmetryAxis(name, point, direction, axis.generator, axis.name)
    except SymmetryError as exc:
        raise BlockTypeError(f"{block_name}: {exc}") from None


def _plate(kind: str, name: str, p1: XY, p2: XY, **more: Any) -> Dict[str, Any]:
    ends = {"p1": {"x": p1[0], "y": p1[1]}, "p2": {"x": p2[0], "y": p2[1]}}
    return {"object": {"type": kind, **ends, **more}, "name": name}


def _outline(entry: Dict[str, Any], who: str) -> Any:
    """The element an entry makes, where it is, if it is a glass with an outline."""
    from ..analysis import scene_file as sf  # noqa: PLC0415
    kind = entry.get("recipe") or (entry.get("object") or {}).get("type")
    try:
        objs = sf.assemble([copy.deepcopy(entry)]).objs
    except sf.SceneFileError as exc:
        raise BlockTypeError(f"{who}: {exc}") from None
    if not objs or not getattr(objs[0], "path", None):
        raise BlockTypeError(f"{who}: a {kind} is no glass with an outline")
    return objs[0]


@block(inputs={"entry": (SCENE_ENTRY, "the glass it lies on, where it stands in the scene"),
               "place": (TEXT, "which of its flat faces (places_of lists them), e.g. measuring surface"),
               "thickness": (_MM, "how thick it is, out from the face"),
               "refIndex": (NUMBER, "its refractive index: 1.33 for water, 1.5 for common glass"),
               "width": (Optional_(_MM), "how far along the face it reaches, about the middle; without it, the whole face"),
               "name": (TEXT, "its name in the scene")},
       outputs={"entry": (SCENE_ENTRY, "the layer: wire it into assemble's entries, with the glass's own")})
def layer_on(entry: Dict[str, Any], place: str, thickness: float, refIndex: float = 1.5, width: Optional[float] = None,  # noqa: N803 -- the Glass block's own name for it
             name: str = "layer") -> Dict[str, Any]:
    """A layer of another glass, or of a liquid, lying on a flat face of a glass, touching it: the light goes from one into the other.

    Raises:
        BlockTypeError: No place of that name, one that is not a flat face of a glass, or a size that is not positive.
    """
    if not thickness > 0.0:
        raise BlockTypeError(f"layer_on: the thickness must be positive, got {thickness:g} mm")
    if width is not None and not width > 0.0:
        raise BlockTypeError(f"layer_on: the width must be positive, got {width:g} mm")
    at = _place(entry, place, "layer_on")
    path = _outline(entry, "layer_on").path
    n = len(path)
    corners = [(float(v["x"]), float(v["y"])) for v in path]
    inside = sum(corners[k - 1][0] * corners[k][1] - corners[k][0] * corners[k - 1][1] for k in range(n))   # > 0: to the left
    for k in range(n):
        if path[k].get("arc") or path[(k + 1) % n].get("arc") or path[k].get("curve"):
            continue
        a, b = corners[k], corners[(k + 1) % n]
        long = math.dist(a, b)
        if math.dist(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), at.point) < 1e-6 * max(long, 1.0):
            break
    else:
        raise BlockTypeError(f"layer_on: its {place} is not a flat face of the glass: a layer has nothing flat to lie on there")
    ux, uy = (b[0] - a[0]) / long, (b[1] - a[1]) / long
    if width is not None:
        mx, my = at.point
        a, b = (mx - width / 2 * ux, my - width / 2 * uy), (mx + width / 2 * ux, my + width / 2 * uy)
    out = math.copysign(thickness, inside)                        # the outward normal is to the right of a counter-clockwise outline
    far = [(x + out * uy, y - out * ux) for x, y in (b, a)]
    return {"object": {"type": "Glass", "refIndex": refIndex, "path": [{"x": x, "y": y, "arc": False} for x, y in (a, b, *far)]}, "name": name}


_TURN = (Quantity("deg"), "how far it turns the light, counter-clockwise: 90 deg, from right to up; "
                          "-90 deg, from right to down")
_CATCH = (Optional_(_MM), "how wide a beam along the axis it catches: it is itself longer, as it stands slanted. "
                          "Without it, the width of from_place")


@block(inputs={"axis": _AXIS_INPUT, "along": (_MM, "how far along the axis the mirror stands"),
               "turn": _TURN, "width": _CATCH, "from_element": _FROM_ELEMENT, "from_place": _FROM_PLACE,
               "name": (TEXT, "the mirror's name in the scene; the new axis is named after it, as <name>_axis")},
       outputs={"entry": (SCENE_ENTRY, "the mirror: wire it to assemble's entries"),
                "axis": (AXIS, "the axis after the mirror: what is further along the light is placed on it")})
def fold(axis: Any, along: float = 0.0, turn: float = 90.0, width: Optional[float] = None,
         from_element: Optional[Dict[str, Any]] = None, from_place: Optional[str] = None,
         name: str = "fold") -> Dict[str, Any]:
    """A flat mirror on an axis, and the axis it turns the light along.

    Distances along the new axis start at the mirror.

    Raises:
        BlockTypeError: A turn that leaves the light as it was, no width given and none to be had, or an element or
            place that is not there.
    """
    point, p1, p2, way = _slanted("fold", axis, along, turn, width, from_element, from_place)
    return {"entry": _plate("Mirror", name, p1, p2), "axis": _axis_after("fold", f"{name}_axis", point, way, axis)}


@block(inputs={"axis": _AXIS_INPUT, "along": (_MM, "how far along the axis the beam splitter stands"),
               "transmission": (NUMBER, "the share of the light that goes through, from 0 to 1; the rest is turned"),
               "turn": _TURN, "width": _CATCH, "from_element": _FROM_ELEMENT, "from_place": _FROM_PLACE,
               "name": (TEXT, "the beam splitter's name in the scene; the axes are named after it, as <name>_through "
                              "and <name>_turned")},
       outputs={"entry": (SCENE_ENTRY, "the beam splitter: wire it to assemble's entries"),
                "through": (AXIS, "the axis of the light that goes through, from the beam splitter on"),
                "turned": (AXIS, "the axis of the light that is turned, from the beam splitter on")})
def split(axis: Any, along: float = 0.0, transmission: float = 0.5, turn: float = 90.0,
          width: Optional[float] = None, from_element: Optional[Dict[str, Any]] = None,
          from_place: Optional[str] = None, name: str = "split") -> Dict[str, Any]:
    """A beam splitter on an axis, and the two axes its light goes on along.

    Distances along both start at the beam splitter.

    Raises:
        BlockTypeError: A transmission not from 0 to 1, a turn that leaves the light as it was, no width given and
            none to be had, or an element or place that is not there.
    """
    if not 0.0 <= transmission <= 1.0:
        raise BlockTypeError(f"split: the transmission is a share, from 0 to 1, got {transmission:g}")
    point, p1, p2, way = _slanted("split", axis, along, turn, width, from_element, from_place)
    return {"entry": _plate("BeamSplitter", name, p1, p2, transRatio=transmission),
            "through": _axis_after("split", f"{name}_through", point, axis.direction, axis),
            "turned": _axis_after("split", f"{name}_turned", point, way, axis)}


@block(inputs={"entries": (ListOf(SCENE_ENTRIES), "the elements, and groups of them")},
       outputs={"entries": ListOf(SCENE_ENTRY)})
def list_of(entries: List[Any]) -> List[Dict[str, Any]]:
    """Several elements as one group: one wire into assemble, or into array_of."""
    return flat(entries)


def _copy_of(entry: Dict[str, Any], step: Any, number: int) -> Dict[str, Any]:
    """An entry's element moved and turned by a placement, named after it and numbered."""
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..core.scene import Scene  # noqa: PLC0415
    from ..optical_elements.placement import Placement, _Center  # noqa: PLC0415
    out = copy.deepcopy(entry)
    if entry.get("name"):
        out["name"] = f"{entry['name']}_{number}"
    out.pop("attachment", None)
    if step.is_identity:
        return out
    if "recipe" in entry:
        was = Placement.from_dict(entry["placement"]) if entry.get("placement") else Placement()
        out["placement"] = was.then(step).as_dict()
        return out
    try:
        obj = sf._build_entry(Scene(), copy.deepcopy(entry))
    except sf.SceneFileError as exc:
        raise BlockTypeError(f"array_of: {exc}") from None
    if step.angle_deg and obj.rotate(math.radians(step.angle_deg), _Center(0.0, 0.0)) is False:
        raise BlockTypeError(f"array_of: a {entry['object']['type']} cannot be turned")
    if (step.dx or step.dy) and obj.move(step.dx, step.dy) is False:
        raise BlockTypeError(f"array_of: a {entry['object']['type']} cannot be moved")
    out["object"] = _json_safe(obj.serialize())
    return out


@block(inputs={"entry": (SCENE_ENTRIES, "the element to repeat, or a group of them"),
               "count": (INTEGER, "how many there are in all, the first included"),
               "about": (Optional_(POSITION), "round a ring: the point each is turned about"),
               "turn": (Optional_(Quantity("deg")), "round a ring: the angle from one to the next, "
                                                    "counter-clockwise; without it, they share the full circle"),
               "step": (Optional_(POSITION), "in a row: how far each is moved from the one before")},
       outputs={"entries": ListOf(SCENE_ENTRY)})
def array_of(entry: Any, count: int, about: Optional[XY] = None, turn: Optional[float] = None,
             step: Optional[XY] = None) -> List[Dict[str, Any]]:
    """An element repeated, round a point or in a row, as one group.

    A named element's copies are named ``<name>_1``, ``<name>_2``...

    Raises:
        BlockTypeError: A count under 1, neither ``about`` nor ``step``, a ``turn`` about nothing, or an element
            that cannot be turned.
    """
    from ..optical_elements.placement import Placement  # noqa: PLC0415
    if count < 1:
        raise BlockTypeError(f"array_of: the count is 1 or more, got {count}")
    if about is None and step is None:
        raise BlockTypeError("array_of: say how they are laid out: about (a ring) or step (a row)")
    if about is None and turn is not None:
        raise BlockTypeError("array_of: a turn needs about, the point they are turned about")
    angle = 0.0 if about is None else 360.0 / count if turn is None else turn
    out = []
    for k in range(count):
        to = Placement.turned(k * angle, about) if k and about is not None else Placement()
        if step is not None and k:
            to = to.then(Placement.moved(k * step[0], k * step[1]))
        out += [_copy_of(e, to, k + 1) for e in flat([entry])]
    return out


__all__ = ["across_axis", "array_of", "axis", "axis_at", "fold", "layer_on", "list_of", "on_axis", "places_of", "split"]
