"""
Python-specific module: glass_working -- the steps that work a glass, as blocks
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
Glass working as blocks
===============================================================================
`mill_groove` cuts a groove into a flat face of a designed glass: it takes the
glass's scene entry and gives a `MilledGlass` entry, the glass and its grooves
(`optical_elements.glass_working.milling`). A glass already milled gets one
groove more. The glass is milled where it was built, before it is placed: an
entry already placed on an axis is refused, so place the milled glass instead.
===============================================================================
"""
from __future__ import annotations

import copy
from typing import Any, Dict, Optional

from .registry import block
from .types import SCENE_ENTRY, TEXT, BlockTypeError, Choice, Optional_, Quantity

_MM = Quantity("mm")


@block(inputs={"entry": (SCENE_ENTRY, "the glass to cut, as its block gives it, before it is placed"),
               "face": (TEXT, "the flat face to cut into, by its label: B for a refractometer prism's base"),
               "width": (_MM, "how wide the groove is, along the face"),
               "depth": (_MM, "how deep it goes into the glass, square to the face"),
               "offset": (_MM, "its middle from the face's middle, along the face the way the outline runs"),
               "finish": (Choice(["ground", "black", "polished"]),
                          "how its floor and walls are left: ground off the tool (they scatter), painted black "
                          "(they absorb), or polished (bare glass)"),
               "label": (Optional_(TEXT), "the floor's label, its walls' with -a and -b; by default G1, G2, ... in order")},
       outputs={"entry": (SCENE_ENTRY, "the milled glass: the glass and its grooves")})
def mill_groove(entry: Dict[str, Any], face: str, width: float, depth: float, offset: float = 0.0,
                finish: str = "ground", label: Optional[str] = None) -> Dict[str, Any]:
    """A groove milled into a flat face of a glass, square to it, into the glass: its floor and walls new faces.

    Raises:
        BlockTypeError: An entry that is no designed glass or is already placed, or a groove the glass refuses
            (no such flat face, a size that is not positive, a groove wider than the face or so deep that it
            reaches another face), with the reason.
    """
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..core.scene import Scene  # noqa: PLC0415
    from ..optical_elements.glass_working.milling import GrooveError, MilledGlass  # noqa: PLC0415
    if "recipe" not in entry:
        raise BlockTypeError(f"mill_groove: a {(entry.get('object') or {}).get('type')} is a primitive, not a "
                             f"designed glass: it has no labelled faces to cut into")
    if entry.get("placement") or entry.get("attachment"):
        raise BlockTypeError("mill_groove: this glass is already placed; mill it where it was built, then place the "
                             "milled glass")
    lost = sorted(k for k in entry if k not in ("recipe", "args", "name"))
    if lost:
        raise BlockTypeError(f"mill_groove: the entry's {', '.join(lost)} would be lost in the milled glass")
    groove: Dict[str, Any] = {"face": face, "width": float(width), "depth": float(depth)}
    if offset:
        groove["offset"] = float(offset)
    if finish != "ground":
        groove["finish"] = finish
    if label is not None:
        groove["label"] = label
    if entry["recipe"] == MilledGlass.type:
        args = copy.deepcopy(entry["args"])
        args["grooves"] = list(args.get("grooves") or []) + [groove]
    else:
        args = {"base": {"recipe": entry["recipe"], "args": copy.deepcopy(entry.get("args") or {})},
                "grooves": [groove]}
    try:
        built = MilledGlass(Scene(), **sf._decode_args(MilledGlass, args))
    except GrooveError as exc:
        raise BlockTypeError(f"mill_groove: {exc}") from None
    out: Dict[str, Any] = {"recipe": MilledGlass.type, "args": args}
    name = entry.get("name") or built.name
    if name:
        out["name"] = name
    return out


__all__ = ["mill_groove"]
