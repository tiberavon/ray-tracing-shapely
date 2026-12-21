"""
Python-specific module: block moulding cost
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
The cost of a moulded optic, factor by factor, as blocks (`C-MFG-21`)
===============================================================================
Mäkinen's model (Handbook of Plastic Optics, Ch. 8), one block per factor:

    cooling_time -> cycle_time --+--> moulding_cost -> coating_cost
    (or cooling_fem)
    cost_inputs -----------------+--> tooling_cost
                                 +--> part_cost ------> module_cost
                                 +--> capacity
                                 +--> drying
    yield_from_samples -> yield_cost      cavity_choice      cost_sensitivity      cost_band

Each block is the library's function (`manufacturing.thermal`, `.cost`) under
the block surface's types, and gives its numbers exactly: a block adds the
types, the refusals in plain words and the band, never a formula.

- **Times are bands** (`TIME_BAND`, s): a cooling time over the material's
  thermal blocks, a cycle over those and the fixed time. Every cost that
  takes a cycle is given at the band's two ends (`EURO_BAND`, € per piece),
  never at one number (`C-MFG-02`).
- **Every cost input says where it comes from** (`COST_INPUTS`): Table 8.1's
  ballpark values (assumed), Table 8.3's parts (cited), or the caller's with
  a source. A value with no source is refused.
- **A price is a material's** (Table 8.3's PMMA, PC, COP), or the caller's
  with its source.
- Money is in euros (2010 €, as the chapter's): no currency is converted.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from ..optical_elements.manufacturing import cost as C
from ..optical_elements.manufacturing import thermal as TH
from ..optical_elements.manufacturing.materials import MATERIAL_KEYS, ThermalBlock
from ..optical_elements.manufacturing.sourced import Constant, ManufacturingError, Override
from .registry import Block, Port, add_block, block
from .types import (
    BOOL, COST_INPUTS, EURO_BAND, INTEGER, JSON, NUMBER, TEXT, TIME_BAND, BlockTypeError, Choice, ListOf, Optional_,
    Quantity,
)

SECONDS = Quantity("s")
GRAMS = Quantity("g")
PRICED = sorted(C.MATERIAL_PRICE)
PRESETS = ["Table 8.1", *C.TABLE_8_3]

_PRICE = {
    "material": (Optional_(Choice(PRICED)), "the material whose price (€/kg, Table 8.3) is used: PMMA 5, PC 10, COP "
                                            "(Zeonex) 25; or give price and price_source"),
    "price": (Optional_(NUMBER), "the material's price in €/kg, in place of a material's"),
    "price_source": (Optional_(TEXT), "where that price is from (a supplier's quote); needed with it"),
}
_EITHER_PRICE = [["material"], ["price", "price_source"]]


# --- the live forms ----------------------------------------------------------------------------

def _fail(who: str, exc: Exception) -> BlockTypeError:
    return BlockTypeError(f"{who}: {exc}")


def _live_inputs(record: Mapping[str, Any], who: str) -> C.CostInputs:
    """A `COST_INPUTS` record as `CostInputs`, each value checked again."""
    values = record.get("values")
    if not isinstance(values, Mapping) or set(values) != set(C.INPUTS):
        missing = sorted(set(C.INPUTS) - set(values or {}))
        raise BlockTypeError(f"{who}: cost inputs need every input, from the cost_inputs block; missing: "
                             f"{', '.join(missing) or 'none'}")
    try:
        consts = {k: Constant(k, float(d["value"]), d["unit"], d["source"], d["mark"]) for k, d in values.items()}
        return C.cost_inputs(**consts)
    except (KeyError, TypeError, ValueError) as exc:
        raise _fail(who, exc) from None


def _record(inputs: C.CostInputs) -> Dict[str, Any]:
    return {"values": inputs.as_dict()}


def _band(record: Mapping[str, Any], who: str, what: str = "cycle") -> Tuple[float, float]:
    low, high = float(record["low"]), float(record["high"])
    if not (math.isfinite(low) and math.isfinite(high) and 0 < low <= high):
        raise BlockTypeError(f"{who}: a {what} band is 0 < low <= high seconds, got {low}, {high}")
    return low, high


def _price(material: Optional[str], price: Optional[float], price_source: Optional[str], who: str) -> Constant:
    if price is not None:
        if material is not None:
            raise BlockTypeError(f"{who}: give a material or a price, not both")
        if not (price_source and price_source.strip()):
            raise BlockTypeError(f"{who}: a price needs its price_source")
        try:
            return C.material_price(None, Override(float(price), "€/kg", price_source))
        except ValueError as exc:
            raise _fail(who, exc) from None
    if material is None:
        raise BlockTypeError(f"{who}: give a material (its price is Table 8.3's) or a price with its price_source")
    return C.MATERIAL_PRICE[material]


def _positive(value: Optional[float], name: str, who: str) -> Optional[float]:
    if value is not None and not (math.isfinite(float(value)) and float(value) > 0):
        raise BlockTypeError(f"{who}: {name} must be positive, got {value!r}")
    return None if value is None else float(value)


def _time_band(band: TH.Band) -> Dict[str, Any]:
    return band.as_dict()


# --- the time -----------------------------------------------------------------------------------

_THERMAL = {
    "material": (Choice(list(MATERIAL_KEYS)), "the material; PMMA and PC have thermal blocks, the others "
                                              "need diffusivity and the three temperatures given"),
    "diffusivity": (Optional_(Quantity("mm^2/s")), "the melt's thermal diffusivity, in place of each block's"),
    "melt_temperature": (Optional_(NUMBER), "the melt's temperature at injection, °C, in place of each block's"),
    "mould_temperature": (Optional_(NUMBER), "the mould's temperature, °C, in place of each block's"),
    "eject_temperature": (Optional_(NUMBER), "the temperature the part's centre must reach before it is ejected, "
                                             "°C, in place of each block's"),
    "thermal_source": (Optional_(TEXT), "where the values given in place of the blocks' come from; needed with any "
                                        "of them"),
}


def _thermal_blocks(who: str, material: str, diffusivity: Optional[float], melt_temperature: Optional[float],
                    mould_temperature: Optional[float], eject_temperature: Optional[float],
                    thermal_source: Optional[str]) -> Dict[str, ThermalBlock]:
    """The thermal blocks a cooling runs over: the material's, each changed by the values given in place
    of its own, or the one block those values make for a material with none."""
    given = {"alpha_mm2_s": diffusivity, "melt_C": melt_temperature, "mould_C": mould_temperature,
             "eject_C": eject_temperature}
    changes = {k: float(v) for k, v in given.items() if v is not None}
    if changes and not (thermal_source and thermal_source.strip()):
        raise BlockTypeError(f"{who}: values in place of the thermal blocks' need their thermal_source")
    try:
        try:
            blocks = TH.thermal_blocks(material)
        except ManufacturingError:
            if len(changes) < 4:
                lacking = [n for n, v in zip(("diffusivity", "melt_temperature", "mould_temperature",
                                              "eject_temperature"), given.values()) if v is None]
                raise BlockTypeError(f"{who}: {material} has no thermal block (neither Schaub nor Mäkinen gives its "
                                     f"values); give {', '.join(lacking)} too, with thermal_source") from None
            return {"override": ThermalBlock(source=thermal_source, mark="override", **changes)}
        if changes:
            blocks = {f"{name}, changed": replace(b, **changes, source=f"{b.source}; changed: {thermal_source}",
                                                  mark="override") for name, b in blocks.items()}
        return blocks
    except ManufacturingError as exc:
        raise _fail(who, exc) from None


@block(inputs={"wall": (Quantity("mm"), "the cooling wall: the thickness that cools last (a plate's full thickness)"),
               **_THERMAL,
               "shape": (Optional_(Choice(list(TH.SHAPES))), "the part as a box or a cylinder, which also loses heat "
                                                             "through its sides; null: a plate (eq. 8.2 alone)"),
               "dimensions": (Optional_(ListOf(Optional_(NUMBER))), "the shape's dimensions in mm: a box's three "
                                                                    "sides, a cylinder's diameter and length; null "
                                                                    "for a side that does not end")},
       outputs={"cooling": TIME_BAND, "low": SECONDS, "high": SECONDS})
def cooling_time(wall: float, material: str, diffusivity: Optional[float] = None,
                 melt_temperature: Optional[float] = None, mould_temperature: Optional[float] = None,
                 eject_temperature: Optional[float] = None, thermal_source: Optional[str] = None,
                 shape: Optional[str] = None, dimensions: Optional[Sequence[Optional[float]]] = None
                 ) -> Dict[str, Any]:
    """How long a wall takes to cool in the mould (Mäkinen eq. 8.2), over the material's thermal blocks.

    The time for the middle of a plate ``wall`` thick to reach the ejection temperature:
    t = h² / (α π²) · ln[(4/π)(T_melt − T_mould)/(T_eject − T_mould)]. PMMA and PC each have two
    blocks, the assumed one and one fitted to Mäkinen's stated times (Fig. 8.4: 4 mm of PMMA about
    53 s, of PC about 27 s); the band is over them. A value given in place of a block's replaces it in
    every block; a material with no block needs all four, and they make its one block. With a shape
    (a box, a cylinder), eq. 8.2 at its smallest dimension is multiplied by the shape factor: a cube
    cools in about 0.4 of a plate's time; the wall must then be that smallest dimension.

    Returns:
        ``cooling`` (the band, with each block's time and every source), ``low`` and ``high`` (s).

    Raises:
        BlockTypeError: A value with no source, a material with no block and not all four values,
            temperatures out of order (melt > eject > mould), or a shape whose smallest dimension is
            not the wall.
    """
    who = "cooling_time"
    blocks = _thermal_blocks(who, material, diffusivity, melt_temperature, mould_temperature, eject_temperature,
                             thermal_source)
    if (shape is None) != (dimensions is None):
        raise BlockTypeError(f"{who}: give shape and dimensions together, or neither")
    try:
        if shape is None:
            band = TH.cooling_band(wall, blocks)
        else:
            smallest = TH.shape_wall(shape, dimensions)
            if not math.isclose(smallest, float(wall), rel_tol=1e-9):
                raise BlockTypeError(f"{who}: the wall is the shape's smallest dimension ({smallest:g} mm), got "
                                     f"{float(wall):g} mm")
            band = TH.shape_cooling_band(shape, dimensions, blocks)
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    return {"cooling": _time_band(band), "low": band.low, "high": band.high}


@block(inputs={"profile": (ListOf(ListOf(NUMBER)), "the part's section, [[r, z], ...] in mm for a revolved part "
                                                   "(r >= 0, the edges on r = 0 its axis), [[x, y], ...] for an "
                                                   "extruded one"),
               "kind": (Choice(["revolved", "extruded"]), "how the section makes the part"),
               "length": (Optional_(Quantity("mm")), "an extruded part's length; null: a bar that does not end"),
               "mesh_size": (Optional_(Quantity("mm")), "the mesh's edge length; null: a 40th of the section"),
               **_THERMAL,
               "above": (Optional_(NUMBER), "the share of the part's volume that may still be above the ejection "
                                            "temperature when it is ejected, 0 to 0.5; null or 0: none, the "
                                            "hottest point (eq. 8.2's criterion)"),
               "contact_length": (Optional_(Quantity("mm")), "the wall's contact as a length, k / h_c (the part's "
                                                             "conductivity over the contact coefficient); null: the "
                                                             "faces held at the mould's temperature"),
               "contact_source": (Optional_(TEXT), "where contact_length comes from; needed with it")},
       outputs={"cooling": TIME_BAND, "low": SECONDS, "high": SECONDS, "mean": JSON})
def cooling_fem(profile: Sequence[Sequence[float]], kind: str, material: str, length: Optional[float] = None,
                mesh_size: Optional[float] = None, diffusivity: Optional[float] = None,
                melt_temperature: Optional[float] = None, mould_temperature: Optional[float] = None,
                eject_temperature: Optional[float] = None, thermal_source: Optional[str] = None,
                above: Optional[float] = None, contact_length: Optional[float] = None,
                contact_source: Optional[str] = None) -> Dict[str, Any]:
    """How long a part takes to cool in the mould, by finite elements on its own section (scikit-fem).

    The transient heat equation in the part, its properties the thermal block's, over the material's
    thermal blocks. By default its faces are held at the mould's temperature and it is ejected when its
    hottest point reaches the ejection temperature (eq. 8.2's criterion). ``above`` ejects it when no more
    than that share of its volume is hotter; ``contact_length`` puts the faces behind a contact
    coefficient, −k ∂T/∂n = h_c (T − T_mould), as k / h_c. A revolved part is solved on its half-section;
    an extruded one on its profile, times the slab along its length.

    Returns:
        ``cooling`` (the band over the blocks, by the criterion asked), ``low``, ``high`` (s), and ``mean``
        (each block's times: the hottest point's, the criterion's, the mean temperature's, with the mesh).

    Raises:
        BlockTypeError: A section that is not a polygon with an area, a revolved one at r < 0, a length
            given for a revolved part, a share outside 0-0.5, a value with no source; the thermal extra not
            installed.
    """
    who = "cooling_fem"
    from ..optical_elements.manufacturing import thermal_fem as FEM  # noqa: PLC0415 -- the thermal extra

    blocks = _thermal_blocks(who, material, diffusivity, melt_temperature, mould_temperature, eject_temperature,
                             thermal_source)
    if kind == "revolved" and length is not None:
        raise BlockTypeError(f"{who}: a revolved part takes no length")
    _positive(length, "length", who)
    _positive(mesh_size, "mesh_size", who)
    share = 0.0 if above is None else float(above)
    if not 0.0 <= share <= FEM.SHARES[-1]:
        raise BlockTypeError(f"{who}: above is a share of the volume, 0 to {FEM.SHARES[-1]:g}, got {above!r}")
    if contact_length is not None and not (contact_source and contact_source.strip()):
        raise BlockTypeError(f"{who}: a contact_length needs its contact_source")
    _positive(contact_length, "contact_length", who)
    contact = 0.0 if contact_length is None else float(contact_length)
    if len(profile) < 3 or any(len(p) != 2 for p in profile):
        raise BlockTypeError(f"{who}: a profile is three or more [x, y] points")
    opts = {"h_mm": mesh_size, "above": share, "contact_mm": contact}
    try:
        runs = {name: (FEM.revolved_cooling(profile, b, **opts) if kind == "revolved" else
                       FEM.extruded_cooling(profile, length, b, **opts)) for name, b in blocks.items()}
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    parts = {name: r.eject_s for name, r in runs.items()}
    sources = {f"block {name}": f"[{b.mark}] {b.source}" for name, b in blocks.items()}
    wall = (f"the faces behind a contact length k/h_c of {contact:g} mm ({contact_source})" if contact
            else "faces at the mould temperature")
    when = (f"ejected with {share:.0%} of the volume above the ejection temperature" if share
            else "the hottest point at the ejection temperature (eq. 8.2's criterion)")
    sources["formula"] = (f"[computed] the transient heat equation by finite elements (scikit-fem), {wall}, "
                          f"constant properties; {when}")
    band = TH.Band(min(parts.values()), max(parts.values()), "s",
                   f"the thermal blocks: {', '.join(parts)}; a {kind} part by finite elements", parts, sources)
    return {"cooling": _time_band(band), "low": band.low, "high": band.high,
            "mean": {name: r.as_dict() for name, r in runs.items()}}


@block(inputs={"cooling": (TIME_BAND, "the cooling time, from cooling_time"),
               "grade": (Choice(list(TH.GRADES)), "commercial: ejected once cooled (Mäkinen's examples); precision: "
                                                  "held until fully hardened, at least Schaub's 45-90 s for a lens "
                                                  "under 1 cm"),
               "fixed_low": (Optional_(SECONDS), "the shortest time for closing, filling, opening and ejecting, in "
                                                 "place of the one fitted to Mäkinen's PC lens (13 s)"),
               "fixed_high": (Optional_(SECONDS), "the longest such time (18.3 s fitted); give both or neither")},
       outputs={"cycle": TIME_BAND, "low": SECONDS, "high": SECONDS})
def cycle_time(cooling: Dict[str, Any], grade: str = "commercial", fixed_low: Optional[float] = None,
               fixed_high: Optional[float] = None) -> Dict[str, Any]:
    """The moulding cycle: a fixed time for the machine's moves, the cooling, and a precision part's hold.

    Returns:
        ``cycle`` (the band, with its parts and sources), ``low`` and ``high`` (s).

    Raises:
        BlockTypeError: One fixed time without the other, or low above high.
    """
    who = "cycle_time"
    if (fixed_low is None) != (fixed_high is None):
        raise BlockTypeError(f"{who}: the fixed time is fixed_low and fixed_high together")
    low, high = _band(cooling, who, "cooling")
    band = TH.Band(low, high, "s", str(cooling.get("over", "the cooling given")), dict(cooling.get("parts") or {}),
                   dict(cooling.get("sources") or {}))
    try:
        cycle, _ = TH.cycle_from_cooling(band, grade, fixed_s=None if fixed_low is None else (fixed_low, fixed_high))
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    return {"cycle": _time_band(cycle), "low": cycle.low, "high": cycle.high}


# --- the inputs ---------------------------------------------------------------------------------

def _cost_inputs_call(live: Dict[str, Any]) -> Dict[str, Any]:
    who = "cost_inputs"
    preset, base, source = live.get("preset") or "Table 8.1", live.get("base"), live.get("source")
    if base is not None:
        start = _live_inputs(base, who)
    elif preset == "Table 8.1":
        start = C.cost_inputs()
    else:
        start = C.makinen_part(preset)[0]
    given = {k: live[k] for k in C.INPUTS if live.get(k) is not None}
    if given and not (source and source.strip()):
        raise BlockTypeError(f"{who}: the values given need their source (a moulder's quote, a factory's accounts)")
    try:
        out = start.with_(**{k: Override(float(v), C.INPUTS[k][0], source) for k, v in given.items()}) if given else start
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    table = {k: {"value": c.value, "unit": c.unit, "mark": c.mark, "source": c.source} for k, c in out.values.items()}
    return {"inputs": _record(out), "table": table}


def _cost_inputs_block() -> Block:
    """`cost_inputs` is declared by hand: one of its inputs is named ``yield``, which no Python parameter can be."""
    ports = [Port("preset", Choice(PRESETS), required=False, default="Table 8.1",
                  doc="where the values start: Table 8.1's ballpark figures (assumed), or one of Table 8.3's parts "
                      "(cited)"),
             Port("base", Optional_(COST_INPUTS), required=False,
                  doc="cost inputs to start from instead, from another cost_inputs block")]
    for name, (unit, what, value) in C.INPUTS.items():
        ports.append(Port(name, Optional_(NUMBER), required=False,
                          doc=f"{what}, {unit if unit != '1' else 'a number'}; Table 8.1: {value:g}"))
    ports.append(Port("source", Optional_(TEXT), required=False,
                      doc="where the values given come from; needed with any of them"))
    return Block("cost_inputs", "function", ports,
                 [Port("inputs", COST_INPUTS), Port("table", JSON)], _cost_inputs_call,
                 doc="Mäkinen's process, tooling and coating inputs, each with its source and mark (Table 8.1).",
                 origin=f"{__name__}:_cost_inputs_call")


add_block(_cost_inputs_block())


# --- the costs ----------------------------------------------------------------------------------

@block(inputs={"inputs": (COST_INPUTS, "the cost inputs, from cost_inputs"),
               "volume": (Optional_(INTEGER), "how many parts are made; null: as many as the mould lasts (eq. 8.1)")},
       outputs={"per_piece": NUMBER, "mould": NUMBER, "inserts": NUMBER, "breakdown": JSON})
def tooling_cost(inputs: Dict[str, Any], volume: Optional[int] = None) -> Dict[str, Any]:
    """What the mould and its optical inserts cost per part (Mäkinen eq. 8.1), € per piece.

    Once the mould's life is used up, the mould and its design over the mould's life times the
    cavities, and an insert set over an insert's life. For a smaller volume, the mould, its design and
    every insert set bought, over the volume.

    Returns:
        ``per_piece``, ``mould`` and ``inserts`` (€ per piece), and the ``breakdown`` (the insert sets,
        whether the mould is used up).

    Raises:
        BlockTypeError: A volume that is not positive.
    """
    who = "tooling_cost"
    ci = _live_inputs(inputs, who)
    _positive(volume, "volume", who)
    try:
        b = C.tooling_breakdown(ci, volume)
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    return {"per_piece": b["total"], "mould": b["mould"], "inserts": b["inserts"], "breakdown": b}


@block(inputs={"cycle": (TIME_BAND, "the cycle time, from cycle_time (or a band given by hand)"),
               "weight": (GRAMS, "the part's weight, with its share of the runner and sprue"),
               "inputs": (COST_INPUTS, "the cost inputs, from cost_inputs"),
               **_PRICE,
               "volume": (Optional_(INTEGER), "how many parts are made, which sets the batch where it is smaller "
                                              "than the inputs' batch; null: a running production")},
       outputs={"moulding": EURO_BAND, "low": NUMBER, "high": NUMBER},
       either=_EITHER_PRICE)
def moulding_cost(cycle: Dict[str, Any], weight: float, inputs: Dict[str, Any], material: Optional[str] = None,
                  price: Optional[float] = None, price_source: Optional[str] = None,
                  volume: Optional[int] = None) -> Dict[str, Any]:
    """What moulding a part costs (Mäkinen eq. 8.4-8.8), € per piece, at the cycle band's two ends.

    Material (price × weight / yield), machine and labour (their rates over the good parts a cycle
    makes, and the batch's setting up), tool repair and maintenance, and the indirect share of those.

    Returns:
        ``moulding`` (the band, each end's breakdown under ``breakdown``), ``low`` and ``high``.

    Raises:
        BlockTypeError: No price, or a price with no source; a weight or volume out of range.
    """
    who = "moulding_cost"
    ci = _live_inputs(inputs, who)
    p = _price(material, price, price_source, who)
    _positive(volume, "volume", who)
    lo, hi = _band(cycle, who)
    try:
        ends = {name: C.moulding_cost(c, weight, p, ci, volume) for name, c in (("low", lo), ("high", hi))}
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    return {"moulding": {"low": ends["low"].total, "high": ends["high"].total,
                         "breakdown": {k: m.as_dict() for k, m in ends.items()}},
            "low": ends["low"].total, "high": ends["high"].total}


@block(inputs={"moulding": (EURO_BAND, "the moulding cost, from moulding_cost"),
               "inputs": (COST_INPUTS, "the cost inputs, from cost_inputs: the coating run, its parts, its yield, "
                                       "the coatings per part")},
       outputs={"coating": EURO_BAND, "low": NUMBER, "high": NUMBER})
def coating_cost(moulding: Dict[str, Any], inputs: Dict[str, Any]) -> Dict[str, Any]:
    """What coating a part costs (Mäkinen eq. 8.9), € per piece: the runs, and the moulded parts a bad coat loses.

    Returns:
        ``coating`` (the band, with the runs' share and the lost parts' share at each end), ``low``
        and ``high``.
    """
    who = "coating_cost"
    ci = _live_inputs(inputs, who)
    out: Dict[str, Any] = {}
    for end in ("low", "high"):
        m = float(moulding[end])
        total = C.coating_cost(m, ci)
        lost = 0.0 if ci["coatings"] == 0 else m * (1 - ci["coating_yield"])
        out[end] = {"total": total, "runs": total - lost, "lost_parts": lost}
    return {"coating": {"low": out["low"]["total"], "high": out["high"]["total"], "breakdown": out},
            "low": out["low"]["total"], "high": out["high"]["total"]}


@block(inputs={"cycle": (TIME_BAND, "the cycle time, from cycle_time"),
               "weight": (GRAMS, "the part's weight, with its share of the runner and sprue"),
               "inputs": (COST_INPUTS, "the cost inputs, from cost_inputs"),
               **_PRICE,
               "volume": (Optional_(INTEGER), "how many parts are made: the mould is paid over them, and the batch "
                                              "is them where they are fewer; null: as many as the mould lasts")},
       outputs={"cost": EURO_BAND, "low": NUMBER, "high": NUMBER, "capacity": JSON},
       either=_EITHER_PRICE)
def part_cost(cycle: Dict[str, Any], weight: float, inputs: Dict[str, Any], material: Optional[str] = None,
              price: Optional[float] = None, price_source: Optional[str] = None,
              volume: Optional[int] = None) -> Dict[str, Any]:
    """A part's whole cost, € per piece: tooling + moulding + coating (Mäkinen Table 8.1), at the cycle band's ends.

    Returns:
        ``cost`` (the band, each end's `PartCost.as_dict` under ``breakdown``), ``low``, ``high``, and
        the ``capacity`` (good parts a day, week, month, year) at each end.
    """
    who = "part_cost"
    ci = _live_inputs(inputs, who)
    p = _price(material, price, price_source, who)
    _positive(volume, "volume", who)
    lo, hi = _band(cycle, who)
    try:
        ends = {name: C.part_cost(c, weight, p, ci, volume) for name, c in (("low", lo), ("high", hi))}
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    breakdown = {k: {key: v for key, v in pc.as_dict().items() if key != "inputs"} for k, pc in ends.items()}
    return {"cost": {"low": ends["low"].total, "high": ends["high"].total, "breakdown": breakdown},
            "low": ends["low"].total, "high": ends["high"].total,
            "capacity": {k: dict(pc.capacity) for k, pc in ends.items()}}


@block(inputs={"cycle": (TIME_BAND, "the cycle time, from cycle_time"),
               "inputs": (COST_INPUTS, "the cost inputs, from cost_inputs: cavities, uptime, the yields"),
               "demand": (Optional_(NUMBER), "good parts needed a year, for the machines it takes")},
       outputs={"per_year_low": NUMBER, "per_year_high": NUMBER, "machines": Optional_(NUMBER), "capacity": JSON})
def capacity(cycle: Dict[str, Any], inputs: Dict[str, Any], demand: Optional[float] = None) -> Dict[str, Any]:
    """Good parts one machine makes a day, week, month and year (48 weeks of 24 h), and the machines a demand needs.

    Returns:
        ``per_year_low`` (at the long cycle), ``per_year_high`` (at the short one), ``machines`` (at
        the long cycle; null without a demand), and the whole ``capacity`` at each end.
    """
    who = "capacity"
    ci = _live_inputs(inputs, who)
    lo, hi = _band(cycle, who)
    _positive(demand, "demand", who)
    at = {"short cycle": C.capacity(lo, ci), "long cycle": C.capacity(hi, ci)}
    machines = None if demand is None else C.machines_for(demand, hi, ci)
    return {"per_year_low": at["long cycle"]["year"], "per_year_high": at["short cycle"]["year"],
            "machines": None if machines is None else machines["machines"],
            "capacity": {**at, **({"machines": machines} if machines else {})}}


@block(inputs={"cycle": (TIME_BAND, "the cycle time, from cycle_time"),
               "weight": (GRAMS, "the part's weight, with its share of the runner and sprue"),
               "inputs": (COST_INPUTS, "the cost inputs, from cost_inputs: cavities, yield, uptime, batch, machine rate"),
               "material": (Choice(sorted(C.DRYING_TABLE)), "the resin dried: Shini's guideline rows, PC and PMMA"),
               "dryer_kw": (Optional_(Quantity("kW")), "the dryer's mean power while it runs"),
               "dryer_source": (Optional_(TEXT), "where that power is from (the dryer's datasheet, a meter)"),
               "electricity_price": (Optional_(NUMBER), "the electricity price, €/kWh"),
               "electricity_source": (Optional_(TEXT), "where that price is from (a tariff, an invoice)"),
               "volume": (Optional_(INTEGER), "how many parts are made, which sets the batch where it is smaller "
                                              "than the inputs' batch; null: a running production")},
       outputs={"drying": JSON, "per_part": Optional_(EURO_BAND), "hopper_l": NUMBER, "air_m3_h": NUMBER})
def drying(cycle: Dict[str, Any], weight: float, inputs: Dict[str, Any], material: str,
           dryer_kw: Optional[float] = None, dryer_source: Optional[str] = None,
           electricity_price: Optional[float] = None, electricity_source: Optional[str] = None,
           volume: Optional[int] = None) -> Dict[str, Any]:
    """The drying step before moulding (Shini's guideline): its hopper, its air and its cost per good part.

    The hopper and the dry air come from the resin's row; the cost needs the dryer's power and the
    electricity price, each with its source.

    The chapter keeps energy inside the machine rate: this cost is to set beside the moulding cost,
    not to add to it. The hopper and the air are sized at the short cycle, where the resin goes
    through fastest.

    Returns:
        ``drying`` (`cost.drying` at each end of the cycle band), ``per_part`` (€ per good part at
        the two ends; null without a power and a price), ``hopper_l`` and ``air_m3_h``.

    Raises:
        BlockTypeError: A power or price without its source, or one without the other.
    """
    who = "drying"
    ci = _live_inputs(inputs, who)
    lo, hi = _band(cycle, who)
    _positive(volume, "volume", who)
    _positive(dryer_kw, "dryer_kw", who)
    _positive(electricity_price, "electricity_price", who)
    for value, src, name in ((dryer_kw, dryer_source, "dryer_kw"),
                             (electricity_price, electricity_source, "electricity_price")):
        if value is not None and not (src and src.strip()):
            raise BlockTypeError(f"{who}: {name} needs its source ({name.split('_')[0]}_source)")
    kw = None if dryer_kw is None else Override(float(dryer_kw), "kW", dryer_source)
    price = None if electricity_price is None else Override(float(electricity_price), "€/kWh", electricity_source)
    try:
        ends = {end: C.drying(material, weight, c, ci, dryer_kw=kw, electricity_price=price, volume=volume)
                for end, c in (("low", lo), ("high", hi))}
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    per_part = None if ends["low"].per_part is None else {
        "low": ends["low"].per_part, "high": ends["high"].per_part,
        "breakdown": {"per_hour": ends["low"].per_hour, "waiting_low": ends["low"].waiting}}
    return {"drying": {k: d.as_dict() for k, d in ends.items()}, "per_part": per_part,
            "hopper_l": ends["low"].hopper_l, "air_m3_h": ends["low"].air_m3_h}


# --- the yield ----------------------------------------------------------------------------------

@block(inputs={"samples": (ListOf(NUMBER), "one performance value per simulated part (a tolerance Monte Carlo's)"),
               "limit": (NUMBER, "the specification's limit"),
               "above": (BOOL, "true: a part passes at or above the limit (an MTF, a power); false: at or below it"),
               "limits": (Optional_(ListOf(NUMBER)), "limits to read the yield at too, for its curve (Fig. 8.11)")},
       outputs={"yield": NUMBER, "curve": JSON})
def yield_from_samples(samples: Sequence[float], limit: float, above: bool = True,
                       limits: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """The yield: the share of simulated parts that meet the specification (Mäkinen §8.9, Fig. 8.11).

    Returns:
        ``yield`` (0 to 1) at the limit, and the ``curve``: [limit, yield] at each of ``limits``.

    Raises:
        BlockTypeError: No samples, or a value that is not finite.
    """
    who = "yield_from_samples"
    try:
        y = C.yield_from_samples(samples, limit, above=above)
        curve = [[float(x), C.yield_from_samples(samples, x, above=above)] for x in (limits or [])]
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    return {"yield": y, "curve": curve}


@block(inputs={"yields": (JSON, "the yields to compare, by name: {\"set 1\": 0.90, \"set 2\": 0.98}; the first is "
                                "the one the others save against"),
               "cycle": (TIME_BAND, "the cycle time, from cycle_time"),
               "weight": (GRAMS, "the part's weight, with its share of the runner and sprue"),
               "inputs": (COST_INPUTS, "the cost inputs, from cost_inputs; their yield is replaced by each one's"),
               **_PRICE,
               "parts": (NUMBER, "the parts made, over which each yield's saving is counted"),
               "extra_mould": (Optional_(JSON), "what each yield's mould costs more than the first's, €, by name: "
                                                "what the saving must pay for")},
       outputs={"table": JSON, "best": TEXT},
       either=_EITHER_PRICE)
def yield_cost(yields: Dict[str, float], cycle: Dict[str, Any], weight: float, inputs: Dict[str, Any],
               material: Optional[str] = None, price: Optional[float] = None, price_source: Optional[str] = None,
               parts: float = 500_000.0, extra_mould: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """What each yield makes a part cost to mould, and what it saves over the parts made (Mäkinen §8.9).

    A part that fails is moulded and thrown away, so the yield divides the machine, the labour and the
    material. With ``extra_mould``, each yield's saving less what its better mould costs more.

    Returns:
        ``table``: by name, the yield, the moulding cost at the cycle band's ends, the saving over
        ``parts`` against the first, and the net of the extra mould; ``best``, the name with the largest
        net saving at the long cycle.

    Raises:
        BlockTypeError: No yields, a yield outside (0, 1], or an extra mould for a name not compared.
    """
    who = "yield_cost"
    ci = _live_inputs(inputs, who)
    p = _price(material, price, price_source, who)
    lo, hi = _band(cycle, who)
    if not isinstance(yields, Mapping) or not yields:
        raise BlockTypeError(f"{who}: yields are {{name: share}}, at least one")
    extra = dict(extra_mould or {})
    unknown = sorted(set(extra) - set(yields))
    if unknown:
        raise BlockTypeError(f"{who}: extra_mould names {', '.join(unknown)}, which yields does not")
    try:
        ends = {end: C.yield_costs({str(k): float(v) for k, v in yields.items()}, c, weight, p, ci, parts=parts)
                for end, c in (("low", lo), ("high", hi))}
    except ManufacturingError as exc:
        raise _fail(who, exc) from None
    table: Dict[str, Any] = {}
    for a, b in zip(ends["low"], ends["high"]):
        more = float(extra.get(a.name, 0.0))
        table[a.name] = {"yield": a.yield_, "low": a.total, "high": b.total, "saving_low": a.saving,
                         "saving_high": b.saving, "extra_mould": more, "net_low": a.saving - more,
                         "net_high": b.saving - more}
    best = max(table, key=lambda k: table[k]["net_high"])
    return {"table": table, "best": best}


# --- the choices and the risks ------------------------------------------------------------------

_OPTION_KEYS = {"name", "cavities", "mould", "cycle_s"} | set(C.INPUTS)


def _option(base: C.CostInputs, option: Mapping[str, Any], who: str) -> Tuple[str, C.CostInputs, Optional[float]]:
    unknown = sorted(set(option) - _OPTION_KEYS)
    if unknown or "cavities" not in option or "mould" not in option:
        raise BlockTypeError(f"{who}: an option is {{\"name\", \"cavities\", \"mould\" (€, its inserts included)}}, "
                             f"with any cost input it changes and its own \"cycle_s\"; got {dict(option)!r}")
    name = str(option.get("name") or f"{option['cavities']:g}-cavity")
    src = f"the {name} option"
    changes = {k: Override(float(v), C.INPUTS[k][0], src) for k, v in option.items() if k in C.INPUTS}
    changes.update({"mould_design": Override(0.0, "€", src + ": its price includes its design"),
                    "insert": Override(0.0, "€", src + ": its price includes its inserts"),
                    "mould": Override(float(option["mould"]), "€", src)})
    cyc = option.get("cycle_s")
    try:
        return name, base.with_(**changes), None if cyc is None else float(cyc)
    except ManufacturingError as exc:
        raise _fail(who, exc) from None


@block(inputs={"options": (ListOf(JSON), "the moulds to choose from, each {\"name\", \"cavities\", \"mould\"}: its price "
                                         "in €, its inserts included, with any cost input it changes (a longer "
                                         "batch_setup_h, a lower yield) and its own \"cycle_s\" if it differs"),
               "cycle": (TIME_BAND, "the cycle time, from cycle_time: of an option without its own"),
               "weight": (GRAMS, "the part's weight, with its share of the runner and sprue"),
               "inputs": (COST_INPUTS, "the cost inputs every option starts from"),
               **_PRICE,
               "volumes": (Optional_(ListOf(NUMBER)), "the volumes to tabulate; Table 8.2's, 1 to 10⁶, if left out")},
       outputs={"table": JSON, "crossovers": JSON, "cheapest": JSON},
       either=_EITHER_PRICE)
def cavity_choice(options: Sequence[Dict[str, Any]], cycle: Dict[str, Any], weight: float, inputs: Dict[str, Any],
                  material: Optional[str] = None, price: Optional[float] = None, price_source: Optional[str] = None,
                  volumes: Optional[Sequence[float]] = None) -> Dict[str, Any]:
    """Which mould is cheapest at which volume: one cavity or several (Mäkinen §8.4, Table 8.2, Fig. 8.2).

    Each option's total cost per piece over the volumes, with its mould paid over the volume; the
    volumes where the cheapest changes; at the cycle band's two ends.

    Returns:
        ``table`` (by end, each option's totals at ``volumes``), ``crossovers`` (by end: the volume,
        the option cheapest below and above), ``cheapest`` (by end, the option at each volume).

    Raises:
        BlockTypeError: Fewer than two options, two with one name, or an option that is not as described.
    """
    who = "cavity_choice"
    ci = _live_inputs(inputs, who)
    p = _price(material, price, price_source, who)
    lo, hi = _band(cycle, who)
    if len(options) < 2:
        raise BlockTypeError(f"{who}: a choice needs two options at least")
    parsed = [_option(ci, o, who) for o in options]
    names = [n for n, _, _ in parsed]
    if len(set(names)) != len(names):
        raise BlockTypeError(f"{who}: two options share a name: {names}")
    vols = [float(v) for v in (volumes or C.TABLE_8_2["volumes"])]
    if any(not v > 0 for v in vols):
        raise BlockTypeError(f"{who}: volumes must be positive")
    table, cross, cheapest = {}, {}, {}
    for end, c in (("low", lo), ("high", hi)):
        opts = {n: i for n, i, _ in parsed}
        cycles = {n: (own if own is not None else c) for n, _, own in parsed}
        try:
            got = C.compare(opts, cycles, weight, p, vols)
            cross[end] = C.cavity_crossovers(opts, cycles, weight, p)
        except ManufacturingError as exc:
            raise _fail(who, exc) from None
        table[end], cheapest[end] = got["total"], got["cheapest"]
    return {"table": {"volumes": vols, **table}, "crossovers": cross, "cheapest": cheapest}


@block(inputs={"cycle": (TIME_BAND, "the cycle time, from cycle_time"),
               "weight": (GRAMS, "the part's weight, with its share of the runner and sprue"),
               "inputs": (COST_INPUTS, "the cost inputs, from cost_inputs"),
               **_PRICE,
               "step": (NUMBER, "how much each input is moved, as a share of it: Fig. 8.3's 1 % is 0.01")},
       outputs={"ranking": JSON, "first": TEXT},
       either=_EITHER_PRICE)
def cost_sensitivity(cycle: Dict[str, Any], weight: float, inputs: Dict[str, Any], material: Optional[str] = None,
                     price: Optional[float] = None, price_source: Optional[str] = None,
                     step: float = 0.01) -> Dict[str, Any]:
    """Which input moves the moulding cost most when each is moved by the same share (Mäkinen Fig. 8.3).

    Returns:
        ``ranking`` (by cycle end: [input, % change of the moulding cost], largest first), and the
        ``first`` at the long cycle.

    Raises:
        BlockTypeError: A step that is not in (0, 1).
    """
    who = "cost_sensitivity"
    ci = _live_inputs(inputs, who)
    p = _price(material, price, price_source, who)
    lo, hi = _band(cycle, who)
    if not 0 < step < 1:
        raise BlockTypeError(f"{who}: step is a share in (0, 1), got {step!r}")
    ranking = {end: [[k, v] for k, v in C.cost_sensitivity(c, weight, p, ci, step=step)]
               for end, c in (("low", lo), ("high", hi))}
    return {"ranking": ranking, "first": ranking["high"][0][0]}


@block(inputs={"cycle": (TIME_BAND, "the cycle time, from cycle_time: the band drawn over"),
               "weight": (GRAMS, "the part's weight, with its share of the runner and sprue"),
               "inputs": (COST_INPUTS, "the cost inputs, from cost_inputs: the values not ranged over"),
               **_PRICE,
               "ranges": (Optional_(JSON), "the inputs' ranges to draw over, {input: [low, high]}: a machine rate "
                                           "between two quotes, a yield between two guesses"),
               "volume": (Optional_(INTEGER), "how many parts are made; null: as many as the mould lasts"),
               "draws": (INTEGER, "how many costs are drawn"),
               "seed": (INTEGER, "the draws' seed: the same seed, the same band"),
               "distribution": (Choice(["uniform", "end_point"]), "uniform: anywhere in each range; end_point: "
                                                                  "each draw at one end of each range")},
       outputs={"band": JSON, "p05": NUMBER, "median": NUMBER, "p95": NUMBER},
       either=_EITHER_PRICE)
def cost_band(cycle: Dict[str, Any], weight: float, inputs: Dict[str, Any], material: Optional[str] = None,
              price: Optional[float] = None, price_source: Optional[str] = None,
              ranges: Optional[Dict[str, Any]] = None, volume: Optional[int] = None, draws: int = 4000,
              seed: int = 0, distribution: str = "uniform") -> Dict[str, Any]:
    """The total cost per piece as a distribution over the inputs nobody knows exactly (Mäkinen §8.11).

    Returns:
        ``band`` (`CostBand.as_dict`), and its ``p05``, ``median`` and ``p95`` (€ per piece).

    Raises:
        BlockTypeError: A range of an input the model does not have, or one whose low is above its high.
    """
    who = "cost_band"
    ci = _live_inputs(inputs, who)
    p = _price(material, price, price_source, who)
    lo, hi = _band(cycle, who)
    _positive(volume, "volume", who)
    if draws < 1:
        raise BlockTypeError(f"{who}: draws must be at least 1, got {draws}")
    try:
        rng = {k: (float(v[0]), float(v[1])) for k, v in (ranges or {}).items()}
        band = C.cost_band((lo, hi), weight, p, ci, ranges=rng, volume=volume, n=draws, seed=seed,
                           distribution=distribution)
    except (ManufacturingError, TypeError, IndexError) as exc:
        raise _fail(who, exc) from None
    return {"band": band.as_dict(), "p05": band.p05, "median": band.median, "p95": band.p95}


@block(inputs={"parts": (ListOf(EURO_BAND), "each part's cost, from part_cost"),
               "counts": (Optional_(ListOf(INTEGER)), "how many of each part a module has, in order; one of each if "
                                                      "left out"),
               "assembly": (SECONDS, "the time to assemble one module, paid at the operator's rate"),
               "bought": (NUMBER, "what is bought in for one module (pins, a mirror), €"),
               "inputs": (Optional_(COST_INPUTS), "the cost inputs whose operator rate pays the assembly; Table "
                                                  "8.1's if left out")},
       outputs={"module": EURO_BAND, "low": NUMBER, "high": NUMBER})
def module_cost(parts: Sequence[Dict[str, Any]], counts: Optional[Sequence[int]] = None, assembly: float = 0.0,
                bought: float = 0.0, inputs: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A module's cost, € per module: its parts, its assembly and what is bought in (Mäkinen §8.8, Table 8.4).

    Returns:
        ``module`` (the band, with the parts', the assembly's and the bought share), ``low`` and ``high``.

    Raises:
        BlockTypeError: No parts, counts that do not match them, or a time or price below zero.
    """
    who = "module_cost"
    numbers = [1] * len(parts) if counts is None else list(counts)
    if not parts:
        raise BlockTypeError(f"{who}: no parts")
    if len(numbers) != len(parts) or any(k < 1 for k in numbers):
        raise BlockTypeError(f"{who}: counts is one whole number, at least 1, for each of the {len(parts)} parts, "
                             f"got {numbers}")
    if assembly < 0 or bought < 0:
        raise BlockTypeError(f"{who}: assembly and bought are not below zero")
    ci = C.cost_inputs() if inputs is None else _live_inputs(inputs, who)
    out = {end: C.module_cost([(SimpleNamespace(total=float(p[end])), n) for p, n in zip(parts, numbers)],
                              assembly_s=assembly, bought=bought, inputs=ci) for end in ("low", "high")}
    return {"module": {"low": out["low"]["total"], "high": out["high"]["total"], "breakdown": out},
            "low": out["low"]["total"], "high": out["high"]["total"]}


def band_of(seconds: float, high: Optional[float] = None) -> Dict[str, Any]:
    """A `TIME_BAND` by hand: a published cycle (Table 8.3's 240 s), or a quoted range."""
    hi = seconds if high is None else high
    return {"low": float(seconds), "high": float(hi), "unit": "s", "over": "given", "parts": {}, "sources": {}}


__all__ = ["PRESETS", "PRICED", "band_of", "capacity", "cavity_choice", "coating_cost", "cooling_time", "cost_band",
           "cooling_fem", "cost_sensitivity", "cycle_time", "drying", "module_cost", "moulding_cost", "part_cost", "tooling_cost",
           "yield_cost", "yield_from_samples"]
