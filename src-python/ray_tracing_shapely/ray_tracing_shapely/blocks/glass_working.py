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

`glass_tolerance_cost` prices a glass part's tolerances, each as a factor on
its base cost (Williamson's table, `optical_elements.glass_working.tolerance_cost`),
and, given a yield, per good part.

`edge_chip` gives the load that chips a glass edge, per mm of distance from
it, and how far a given load's chip reaches into the face (Suratwala's edge
toughness, `optical_elements.glass_working.edge_chipping`).

`prism_tolerance_cost` prices the critical-ray refractometer prism's
tolerances, each kind at its tightest, and says what holds and verifies each
(`prism_tolerances`). `polishing_time` gives the hours to polish a glass's
faces, by Preston's equation and the depth the last grind leaves
(`polishing_time`).
===============================================================================
"""
from __future__ import annotations

import copy
from typing import Any, Dict, Optional

from .registry import block
from .types import INTEGER, JSON, NUMBER, SCENE_ENTRY, TEXT, BlockTypeError, Choice, Optional_, Quantity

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


_COLUMNS = ["willey_durham", "nelson"]
_MATERIALS = ["BK7", "Pyrex", "FS", "ZnSe", "MgF2", "Al2O3"]


@block(inputs={"thickness": (Optional_(Quantity("um")), "the centre thickness's tolerance, ±"),
               "diameter": (Optional_(Quantity("um")), "the diameter's tolerance, ±"),
               "wedge": (Optional_(Quantity("arcmin")), "the wedge's tolerance (Willey and Durham); the Nelson "
                                                         "column gives wedge in mm, which this block does not take"),
               "power": (Optional_(NUMBER), "the power tolerance, fringes (Willey and Durham)"),
               "irregularity": (Optional_(NUMBER), "the irregularity tolerance, fringes (Willey and Durham)"),
               "scratch_dig": (Optional_(TEXT), "the surface quality, scratch-dig per MIL-PRF-13830: 60-40, 40-20, ..."),
               "material": (Optional_(Choice(_MATERIALS)), "the glass, by the table's material row (BK7 = 1)"),
               "column": (Choice(_COLUMNS), "whose factors: Willey and Durham (1 + k/tolerance), or Nelson, "
                                            "Youngworth and Aikens (power laws; scratch-dig only here)"),
               "yield_share": (Optional_(NUMBER), "the share of parts within tolerance (a Monte Carlo yield), "
                                                   "for the cost per good part")},
       outputs={"relative_cost": (NUMBER, "the part's cost over its base cost: the factors multiplied (assumed)"),
                "per_good_part": (NUMBER, "the same over the yield; the relative cost itself with no yield"),
                "factors": (JSON, "each tolerance's factor, its driver, and what the column could not price")})
def glass_tolerance_cost(thickness: Optional[float] = None, diameter: Optional[float] = None,
                         wedge: Optional[float] = None, power: Optional[float] = None,
                         irregularity: Optional[float] = None, scratch_dig: Optional[str] = None,
                         material: Optional[str] = None, column: str = "willey_durham",
                         yield_share: Optional[float] = None) -> Dict[str, Any]:
    """A glass part's tolerances priced, each a factor on its base cost.

    The factors are Williamson's table (Field Guide to Optical Fabrication, Realistic Tolerances).

    Raises:
        BlockTypeError: nothing to price, a tolerance the column has no factor for, a value not positive, or a
            yield outside (0, 1], with the reason.
    """
    from ..optical_elements.glass_working.tolerance_cost import cost_per_good_part, relative_cost  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    given = {"thickness": thickness, "diameter": diameter, "wedge": wedge, "power": power,
             "irregularity": irregularity, "scratch_dig": scratch_dig}
    tolerances = {k: v for k, v in given.items() if v is not None}
    try:
        cost = relative_cost(tolerances, column=column, material=material)
        per_good = cost_per_good_part(cost, yield_share) if yield_share is not None else cost.total
    except ManufacturingError as exc:
        raise BlockTypeError(f"glass_tolerance_cost: {exc}") from None
    return {"relative_cost": cost.total.value, "per_good_part": per_good.value, "factors": cost.as_dict()}


_EDGE_MATERIALS = ["FS", "BK7", "LHG8", "LG770"]


@block(inputs={"material": (Optional_(Choice(_EDGE_MATERIALS)), "the glass, by the book's measured edge toughness "
                                                                "(Table 3.1)"),
               "toughness": (Optional_(Quantity("N/mm")), "the edge toughness, for a glass the table does not list"),
               "toughness_source": (Optional_(TEXT), "where that toughness comes from (needed with it)"),
               "included_angle": (Quantity("deg"), "the edge's angle inside the glass: 90 for a square edge, as a "
                                                   "groove's mouth"),
               "chamfer_angle": (Optional_(Quantity("deg")), "a chamfer on the edge, its angle to one face; the "
                                                             "weaker of the two edges it leaves is taken"),
               "load": (Optional_(Quantity("N")), "a load pressed on the edge, for how far its chip reaches")},
       outputs={"load_per_mm": (NUMBER, "the load that chips the edge per mm of distance from it (N/mm)"),
                "reach": (Optional_(NUMBER), "how far into the face the load's chip can reach (mm)"),
                "chip": (JSON, "the toughness and the angle's factor, with their sources")})
def edge_chip(material: Optional[str] = None, toughness: Optional[float] = None,
              toughness_source: Optional[str] = None, included_angle: float = 90.0,
              chamfer_angle: Optional[float] = None, load: Optional[float] = None) -> Dict[str, Any]:
    """The load that chips a glass edge, and how far a load's chip reaches into the face.

    Suratwala's eq. 3.7, P = T_e d_e, with the edge's angle from his Fig. 3.7b. A chamfered edge past the
    figure's 120° takes the 120° value, a lower bound.

    Raises:
        BlockTypeError: neither or both of a material and a toughness, a toughness without its source, or an
            angle, chamfer or load the model refuses, with the reason.
    """
    from ..optical_elements.glass_working import edge_chipping as ec  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import ManufacturingError, Override  # noqa: PLC0415
    try:
        if (material is None) == (toughness is None):
            raise ManufacturingError("give either a material or a toughness (with its source)")
        if toughness is not None:
            if not (toughness_source or "").strip():
                raise ManufacturingError("a toughness needs its source")
            t_e = ec.edge_toughness("given", Override(toughness, "N/mm", toughness_source))
        else:
            t_e = ec.edge_toughness(material)
        if chamfer_angle is not None:
            angles = ec.chamfered_edges(included_angle, chamfer_angle)
            chips = [ec.edge_chip(t_e, a, load, beyond="floor") for a in angles]
            chip = min(chips, key=lambda c: c.load_per_mm)
        else:
            chip = ec.edge_chip(t_e, included_angle, load)
    except ManufacturingError as exc:
        raise BlockTypeError(f"edge_chip: {exc}") from None
    return {"load_per_mm": chip.load_per_mm, "reach": chip.reach, "chip": chip.as_dict()}


_ARCMIN, _UM = Quantity("arcmin"), Quantity("um")


@block(inputs={"angle": (_ARCMIN, "the angles M-E and M-X, ±"),
               "pyramidal": (_ARCMIN, "E's and X's pyramidal error against M"),
               "dimension": (_UM, "the prism's lengths and height, ±"),
               "power_m": (NUMBER, "M's power, fringes (M carries the sample)"),
               "irregularity_m": (NUMBER, "M's irregularity, fringes"),
               "power": (NUMBER, "E's and X's power, fringes"),
               "irregularity": (NUMBER, "E's and X's irregularity, fringes"),
               "scratch_dig_m": (TEXT, "M's surface quality, scratch-dig: 40-20, ..."),
               "scratch_dig": (TEXT, "E's and X's surface quality, scratch-dig: 60-40, ..."),
               "material": (Optional_(Choice(_MATERIALS)), "the glass, by the cost table's material row"),
               "yield_share": (Optional_(NUMBER), "the share of prisms within tolerance, for the cost per good part")},
       outputs={"relative_cost": (NUMBER, "the prism's cost over its base cost: each kind at its tightest, "
                                          "multiplied (assumed)"),
                "per_good_part": (NUMBER, "the same over the yield (or the relative cost, with no yield)"),
                "prism": (JSON, "each entry's factor, the row standing in for it, and what holds and verifies it")})
def prism_tolerance_cost(angle: float = 3.0, pyramidal: float = 3.0, dimension: float = 50.0, power_m: float = 1.0,
                         irregularity_m: float = 0.25, power: float = 2.0, irregularity: float = 0.5,
                         scratch_dig_m: str = "40-20", scratch_dig: str = "60-40", material: Optional[str] = None,
                         yield_share: Optional[float] = None) -> Dict[str, Any]:
    """The refractometer prism's tolerances priced, each with the process that holds it.

    Williamson's cost table, with a prism's angles priced as a lens's wedge and its dimensions as a diameter
    (assumed). The defaults are chosen for the example, not a supplier's.

    Raises:
        BlockTypeError: a tolerance the table refuses, or a yield outside (0, 1], with the reason.
    """
    from ..optical_elements.glass_working.prism_tolerances import (  # noqa: PLC0415
        CHOSEN, price_prism, refractometer_prism_tolerances)
    from ..optical_elements.glass_working.tolerance_cost import cost_per_good_part  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    try:
        tset = refractometer_prism_tolerances(angle, pyramidal, dimension, power_m, irregularity_m, power,
                                              irregularity, scratch_dig_m, scratch_dig,
                                              source=f"the block's inputs (defaults {CHOSEN})")
        priced = price_prism(tset, material=material)
        per_good = cost_per_good_part(priced.cost, yield_share) if yield_share is not None else priced.cost.total
    except ManufacturingError as exc:
        raise BlockTypeError(f"prism_tolerance_cost: {exc}") from None
    return {"relative_cost": priced.cost.total.value, "per_good_part": per_good.value, "prism": priced.as_dict()}


@block(inputs={"glass": (Optional_(Choice(["FS", "BK7", "SF6"])), "the glass, by the book's Preston coefficients"),
               "lap": (Choice(["pitch", "polyurethane"]), "the lap, ceria slurry (polyurethane: fused silica only)"),
               "preston": (Optional_(Quantity("m^2/N")), "a Preston coefficient, for another glass or process"),
               "preston_source": (Optional_(TEXT), "where that coefficient comes from (needed with it)"),
               "previous_grit": (_UM, "the last grind's abrasive size: 9 or 5 in Williamson's sequences"),
               "rule": (Choice(["practice", "ssd_bound"]), "how deep to polish: 2x the grit (practice) or 1.4x "
                                                          "(the damage's bound)"),
               "pressure": (Quantity("Pa"), "the polishing pressure (0.3 psi is 2068 Pa)"),
               "velocity": (Quantity("m/s"), "the mean relative velocity of lap and glass"),
               "faces": (INTEGER, "the faces polished, each on its own block"),
               "parts_per_block": (INTEGER, "the parts on each block")},
       outputs={"hours_low": (NUMBER, "the hours per part, at the faster end of the coefficient's band"),
                "hours_high": (NUMBER, "the hours per part, at the slower end"),
                "polishing": (JSON, "the rate (µm/h), the depth, the hours per face and per part, with sources")})
def polishing_time(glass: Optional[str] = None, lap: str = "pitch", preston: Optional[float] = None,
                   preston_source: Optional[str] = None, previous_grit: float = 9.0, rule: str = "practice",
                   pressure: float = 2068.43, velocity: float = 0.8, faces: int = 1,
                   parts_per_block: int = 1) -> Dict[str, Any]:
    """The hours to polish a glass's faces, per part, by Preston's equation.

    The rate is Suratwala's eq. 1.3 with his Preston coefficients; the depth is Williamson's rule on the last
    grit. The velocity's default is one study's (assumed).

    Raises:
        BlockTypeError: neither or both of a glass and a coefficient, a coefficient without its source, or a
            value the model refuses, with the reason.
    """
    from ..optical_elements.glass_working.polishing_time import (  # noqa: PLC0415
        PRESSURE, VELOCITY, preston_coefficient, removal_depth)
    from ..optical_elements.glass_working.polishing_time import polishing_time as hours  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import Constant, ManufacturingError, Override  # noqa: PLC0415
    try:
        if (glass is None) == (preston is None):
            raise ManufacturingError("give either a glass or a Preston coefficient (with its source)")
        if preston is not None:
            if not (preston_source or "").strip():
                raise ManufacturingError("a Preston coefficient needs its source")
            k_p = preston_coefficient("given", lap, Override(preston, "m^2/N", preston_source))
        else:
            k_p = preston_coefficient(glass, lap)
        p = PRESSURE if abs(pressure - PRESSURE.value) < 1.0 else Constant(
            "pressure", pressure, "Pa", "the block's input", "override")
        v = VELOCITY if velocity == VELOCITY.value else Constant(
            "velocity", velocity, "m/s", "the block's input", "override")
        if faces < 1:
            raise ManufacturingError(f"faces is at least 1, not {faces}")
        result = hours(k_p, removal_depth(previous_grit, rule),
                                    tuple(f"face {i + 1}" for i in range(faces)), parts_per_block, p, v)
    except ManufacturingError as exc:
        raise BlockTypeError(f"polishing_time: {exc}") from None
    low, high = result.per_part.value
    return {"hours_low": low, "hours_high": high, "polishing": result.as_dict()}


__all__ = ["edge_chip", "glass_tolerance_cost", "mill_groove", "polishing_time", "prism_tolerance_cost"]
