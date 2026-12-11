"""
Python-specific module: where a block's element stands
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
Where an element stands: the inputs that place it on an axis
===============================================================================
A scene is mostly a row of things along the light, so a constructor's block
(`blocks.library`) takes an axis itself, and how far along it: no other block
between. The inputs are those of `across_axis` and `on_axis`, which stay, for
a line that several things share.

- **A line** (`LINES`): a detector, a beam, a flat lamp, a flat mirror. On an axis it stands
  square across it, turned so that it shines, or counts, the way the axis
  points. It takes an axis **or** its two ends.
- **An aimed source** (`AIMED`): it starts on the axis and points along it. An
  axis or its two points.
- **A point** (`POINTS`), or a round detector's or lamp's centre: an axis or a position.
- **A designed element with places** (`explanations.PLACES`): set down by one of
  them, its first unless told. Without an axis it stays where its own inputs
  put it.

``turn`` turns any of them from there, counter-clockwise.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from .types import AXIS, SCENE_ENTRY, TEXT, BlockTypeError, Optional_, Quantity

LINES = frozenset({"Beam", "BeamSplitter", "Blocker", "Detector", "FlatLamp", "GroundGlass", "IdealLens", "IdealMirror", "Mirror",
                   "Photodetector"})
AIMED = frozenset({"AngleSource", "SingleRay"})
#: And the input that says where it stands.
POINTS = {"PointSource": "position", "RoundDetector": "center", "RoundLamp": "center"}

_MM, _DEG = Quantity("mm"), Quantity("deg")
#: The inputs that mean something only with an axis.
WITH_AXIS = ("along", "width", "place", "from_element", "from_place", "off_axis", "turn")


def own_places(kind: str) -> Tuple[str, ...]:
    """The inputs of a primitive that an axis is given in place of."""
    return ("p1", "p2") if kind in LINES | AIMED else (POINTS[kind],) if kind in POINTS else ()


def ports(kind: str, place: bool = False) -> List[Tuple[str, Any, Any, str]]:
    """The placing inputs of a block: (name, type, default, text)."""
    own = own_places(kind)
    instead = f", in place of {' and '.join(own)}" if own else ", in place of where its own inputs put it"
    out: List[Tuple[str, Any, Any, str]] = [
        ("axis", Optional_(AXIS), None, f"an axis to stand on{instead}"),
        ("along", _MM, 0.0, "with axis: how far along it"),
        ("from_element", Optional_(SCENE_ENTRY), None, "with axis: measure along from a place of this element; without it, from "
                                                       "the axis's own point"),
        ("from_place", Optional_(TEXT), None, "with from_element: which of its places, e.g. focus, opening, receiver (places_of "
                                              "lists them)"),
        ("off_axis", _MM, 0.0, "with axis: how far off it, to the right of the light"),
        ("turn", _DEG, 0.0, "with axis: turned from it, counter-clockwise" + (
            ", about its middle" if kind in LINES else ", so it points another way" if kind in AIMED else ""))]
    if kind in LINES:
        out.insert(2, ("width", Optional_(_MM), None, "with axis: how long it is; without it, the width of from_place"))
    if place:
        out.insert(2, ("place", Optional_(TEXT), None, "with axis: which of its own places is put there; by default its first, "
                                                       "where the light comes in"))
    if kind in POINTS:
        out.pop()
    return out


def stand(kind: str, live: Dict[str, Any]) -> Dict[str, Any]:
    """A primitive's live inputs with the placing ones worked out: its ends, or its position.

    Raises:
        BlockTypeError: Neither an axis nor its own places given, or both, or a placing input with no axis.
    """
    from .placing import _line_across, _spot  # noqa: PLC0415
    own = own_places(kind)
    given = {k: live.pop(k) for k in ("axis", *WITH_AXIS) if k in live}
    axis, has = given.pop("axis"), [k for k in own if live.get(k) is not None]
    if axis is None:
        idle = [k for k, v in given.items() if v]
        if idle:
            raise BlockTypeError(f"{kind}: {', '.join(idle)} places it on an axis: wire one to its axis")
        missing = [k for k in own if k not in has]
        if missing:
            raise BlockTypeError(f"{kind}: say where it stands: give it an axis, or {' and '.join(missing)}")
        return live
    if has:
        raise BlockTypeError(f"{kind}: give it an axis or {' and '.join(has)}, not both")
    if kind in LINES:
        p1, p2, _, _ = _line_across(kind, axis, given["along"], given["width"], given["from_element"], given["from_place"],
                                    given["off_axis"], given["turn"])
        return {**live, "p1": p1, "p2": p2}
    (x, y), _ = _spot(kind, axis, given["along"], given["off_axis"], given["from_element"], given["from_place"])
    if kind in POINTS:
        return {**live, POINTS[kind]: (x, y)}
    (ux, uy), a = axis.direction, math.radians(given["turn"])
    return {**live, "p1": (x, y), "p2": (x + ux * math.cos(a) - uy * math.sin(a), y + ux * math.sin(a) + uy * math.cos(a))}


def set_down(kind: str, entry: Dict[str, Any], live: Dict[str, Any]) -> Dict[str, Any]:
    """A designed element's scene entry, on its axis if it is given one."""
    from .placing import on_axis  # noqa: PLC0415
    if live.get("axis") is None:
        idle = [k for k in WITH_AXIS if live.get(k)]
        if idle:
            raise BlockTypeError(f"{kind}: {', '.join(idle)} places it on an axis: wire one to its axis")
        return entry
    given = {k: live[k] for k in ("axis", "along", "place", "from_element", "from_place", "off_axis")}
    return on_axis(entry, tilt=live["turn"], **given)


__all__ = ["AIMED", "LINES", "POINTS", "WITH_AXIS", "own_places", "ports", "set_down", "stand"]
