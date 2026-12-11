"""
Python-specific module: pairs of plates as one block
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
A pair of plates as one block
===============================================================================
The two plates of a Köhler integrator are designed together and must be given
the same numbers. `KohlerPlate` and `PeriodicKohlerPlate` make one plate each;
a pair block makes both from one set, so they always fit, and gives each on
its own (``entrance``, ``exit``) and both by one wire (``entries``).

- **Its inputs** are the plate's, less ``which``, and the second plate's move:
  ``shift`` across the light, ``apart`` along it.
- **On an axis** the two go as one: each plate tells the places of the whole
  design, so both are set down alike. The move comes after.
===============================================================================
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List

from .library import _recipe_block
from .registry import _REGISTRY, Block, Port, add_block
from .types import SCENE_ENTRIES, SCENE_ENTRY, BlockTypeError, Quantity

#: Each pair's block: the plate it is made of, and what it is.
PAIRS: Dict[str, tuple] = {
    "KohlerPlatePair": ("KohlerPlate", "Both plates of a Köhler integrator, made to fit: light from a near source spread evenly over a "
                                       "receiver. The second can be moved."),
    "PeriodicKohlerPlatePair": ("PeriodicKohlerPlate", "Two equal lenslet arrays, made to fit: a beam spread evenly over a cone, and "
                                                       "steered when the second is shifted."),
}

_MM = Quantity("mm")
#: How each second plate is moved.
MOVES = (
    ("shift", "the second plate moved across the light, to the right of it"),
    ("apart", "the second plate moved on along the light, so there is more air between the two; negative: less"),
)


def _moved(first: Dict[str, Any], second: Dict[str, Any], shift: float, apart: float, who: str) -> Dict[str, Any]:
    """The second plate, moved from where the design puts it."""
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..optical_elements.placement import Placement  # noqa: PLC0415
    from .placing import _place  # noqa: PLC0415
    if not shift and not apart:
        return second
    plate = sf.assemble([copy.deepcopy(first)]).objs[0]
    air = plate.faces[0] - plate.faces[1]
    if air + apart <= 0.0:
        raise BlockTypeError(f"{who}: apart {apart:g} mm takes away all the air between the plates, {air:.4g} mm: they would cross")
    ux, uy = _place(first, "entrance", who).direction
    was = Placement.from_dict(second["placement"]) if second.get("placement") else Placement()
    now = was.then(Placement.moved(apart * ux + shift * uy, apart * uy - shift * ux))
    return {**second, "placement": now.as_dict()}


def _pair_block(name: str, recipe: str, doc: str) -> Block:
    plate = _recipe_block(recipe)
    inputs: List[Port] = []
    for p in plate.inputs:
        if p.name == "axis":
            inputs += [Port(k, _MM, required=False, default=0.0, doc=d) for k, d in MOVES]
        if p.name == "name":
            p = Port(p.name, p.type, required=False, doc="the pair's name: the plates are named after it, pair_entrance and pair_exit")
        if p.name != "which":
            inputs.append(p)

    def call(live: Dict[str, Any]) -> Dict[str, Any]:
        live = dict(live)
        shift, apart, own = live.pop("shift"), live.pop("apart"), live.pop("name", None)
        made = {}
        for which in ("entrance", "exit"):
            given = {**live, "which": which, "name": f"{own}_{which}" if own else None}
            try:
                made[which] = plate.call(given)["entry"]
            except BlockTypeError as exc:
                raise BlockTypeError(str(exc).replace(recipe, name, 1)) from None
        made["exit"] = _moved(made["entrance"], made["exit"], shift, apart, name)
        return {**made, "entries": [made["entrance"], made["exit"]]}

    places = "its places (places_of lists them) are the design's"
    return Block(name, "function", inputs, [
        Port("entries", SCENE_ENTRIES, doc="both plates: wire it into assemble's entries"),
        Port("entrance", SCENE_ENTRY, doc=f"the plate the light meets first, alone; {places}"),
        Port("exit", SCENE_ENTRY, doc=f"the second plate, alone, where it was moved; {places}, moved with it")], call,
        doc=doc, origin=f"{__name__}:{name}", only_with=dict(plate.only_with))


def pair_blocks() -> List[str]:
    """Register the pairs' blocks; their names."""
    for name, (recipe, doc) in PAIRS.items():
        if name not in _REGISTRY:
            add_block(_pair_block(name, recipe, doc))
    return list(PAIRS)


__all__ = ["MOVES", "PAIRS", "pair_blocks"]
