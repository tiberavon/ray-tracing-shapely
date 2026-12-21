"""
Python-specific module: the cost of a moulded optic, Mäkinen's model, every input with its source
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
Cost (`manufacturability`, `C-MFG-15`, `C-MFG-02`)
===============================================================================
Mäkinen, "Cost modeling of injection-molded plastic optics", Handbook of Plastic
Optics, Ch. 8, per piece:
- tooling = (mould design + mould) / (mould life x cavities)
            + insert cost x inserts per cavity / insert life            (8.1)
  or, for a volume that does not use the mould up, the mould and its inserts
  over that volume;
- tool repair and maintenance = R&M time x skilled rate / batch           (8.4)
- machine = rate x cycle / cavities / (yield x uptime) + rate x setup / batch (8.5)
- labour = operator rate x workers x cycle / cavities / (yield x uptime)
           + skilled rate x setup / batch                                (8.6)
- indirect = indirect share x (machine + labour + R&M)                   (8.7)
- material = price x weight / yield                                      (8.8)
- coating = batch cost / pieces per batch / coating yield x coatings
            + moulding x (1 - coating yield)                             (8.9)
- capacity = 86 400 / cycle x cavities x uptime x yield x coating yield per day.

The inputs are `Constant`s. The defaults are Table 8.1's, which Mäkinen calls
generic ballpark figures for no region, in 2010 euros: marked `assumed`.
Material prices are Table 8.3's (PMMA, PC, Zeonex); a material without one
raises unless given (no proxy). The cost is a band over the cycle band and any
input ranges given (`cost_band`), with each input's sensitivity (Fig. 8.3).
`yield_costs` puts a tolerance Monte Carlo's yields in place of the yield
input, one moulding cost per tolerance set (section 8.9); `yield_from_samples`
reads a yield off a performance sample against its limit (Fig. 8.11).

Beside the equations: Table 8.3's six parts as presets (`TABLE_8_3`,
`makinen_part`), Table 8.2's four moulds and rows (`TABLE_8_2`), the tooling
split into the mould and its inserts (`tooling_breakdown`), the volumes at
which the cheapest of several moulds changes (`cavity_crossovers`), and the
machines a yearly demand needs (`machines_for`).
From Mäkinen's thesis (VTT Publications 753, 2010), two more cases as data:
the add-on macrolens's four moulds over the volume (`MACROLENS_2010`) and five
hybrid glass-plastic lenses costed per lens (`HYBRID_LENSES_2010`).
The drying step (`drying`), beside the chapter's terms: Shini's drying
guideline for PC and PMMA (`DRYING_TABLE`) sizes the hopper and the dry air,
and the dryer's power at an electricity price, both sourced, gives its cost per
hour and per good part. The chapter keeps energy inside the machine rate; this
term is for setting the dryer beside it, not for adding to it.
===============================================================================
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from .sourced import Constant, ManufacturingError, Override

T81 = "Mäkinen, Handbook of Plastic Optics, Table 8.1 (generic ballpark figures, no region, 2010 €)"
T83 = "Mäkinen, Handbook of Plastic Optics, Table 8.3 (2010 €)"

#: Every input: name -> (unit, what it is, Table 8.1's value).
INPUTS: Dict[str, Tuple[str, str, float]] = {
    "machine_rate": ("€/h", "the moulding machine's hourly rate", 18.0),
    "uptime": ("1", "the share of time the machine produces", 0.85),
    "yield": ("1", "the share of moulded parts that pass", 0.90),
    "cavities": ("1", "cavities in the mould", 4.0),
    "operator_rate": ("€/h", "work cost 1: an operator's hourly cost", 10.0),
    "skilled_rate": ("€/h", "work cost 2: a skilled technician's hourly cost", 20.0),
    "indirect": ("1", "indirect costs as a share of machine, labour and tool R&M", 0.70),
    "workers_per_machine": ("1", "operators per machine", 0.5),
    "batch_size": ("1", "parts per production batch", 50000.0),
    "batch_setup_h": ("h", "setting up a batch", 8.0),
    "repair_h": ("h", "tool repair and maintenance per batch", 8.0),
    "mould_design": ("€", "designing the mould", 2000.0),
    "mould": ("€", "the mould", 30000.0),
    "insert": ("€", "one optical insert", 1000.0),
    "mould_life": ("1", "cycles the mould lasts", 500000.0),
    "insert_life": ("1", "cycles an insert lasts", 100000.0),
    "inserts_per_cavity": ("1", "optical inserts per cavity", 3.0),
    "coating_batch": ("€", "one coating run", 250.0),
    "coating_pieces": ("1", "parts per coating run", 1600.0),
    "coating_yield": ("1", "the share of coated parts that pass", 0.95),
    "coatings": ("1", "coatings per part", 1.0),
}
_SHARES = ("uptime", "yield", "coating_yield")
_POSITIVE = ("machine_rate", "cavities", "batch_size", "mould_life", "insert_life", "coating_pieces")

#: Material prices, €/kg: Table 8.3's (the lenses' PC and Zeonex, the case's PMMA).
MATERIAL_PRICE: Dict[str, Constant] = {
    "PMMA": Constant("price", 5.0, "€/kg", T83 + ": the case and cap, PMMA", "cited"),
    "PC": Constant("price", 10.0, "€/kg", T83 + ": lens 1, PC", "cited"),
    "COP": Constant("price", 25.0, "€/kg", T83 + ": lens 2 and the prism, Zeonex", "cited"),
}


T83_PARTS = "Mäkinen, Handbook of Plastic Optics, Table 8.3 (the viewfinder's parts, 2010 €)"

#: Table 8.3's six parts: each one's inputs where they differ from Table 8.1's, its cycle (s), its weight (g) and
#: its material's price (€/kg). The prism with a cap and the coated prism differ only in their coatings.
TABLE_8_3: Dict[str, Dict[str, Any]] = {
    "lens 1": {"cycle_s": 27.0, "weight_g": 0.24, "price": 10.0, "inputs": {
        "uptime": 0.87, "yield": 0.92, "workers_per_machine": 1.0, "mould_life": 1e6, "inserts_per_cavity": 2.0,
        "coating_pieces": 2000.0, "coatings": 2.0}},
    "lens 2": {"cycle_s": 35.0, "weight_g": 0.25, "price": 25.0, "inputs": {
        "uptime": 0.87, "yield": 0.92, "workers_per_machine": 1.0, "mould_life": 1e6, "inserts_per_cavity": 2.0,
        "coating_pieces": 2000.0, "coatings": 2.0}},
    "case half": {"cycle_s": 22.0, "weight_g": 0.62, "price": 5.0, "inputs": {
        "machine_rate": 25.0, "uptime": 0.90, "yield": 0.95, "workers_per_machine": 1.0, "mould_design": 3000.0,
        "mould": 40000.0, "insert": 0.0, "mould_life": 1e6, "inserts_per_cavity": 0.0, "coating_pieces": 2000.0,
        "coating_yield": 1.0, "coatings": 0.0}},
    "imaging prism": {"cycle_s": 240.0, "weight_g": 1.8, "price": 25.0, "inputs": {
        "mould_design": 3000.0, "mould": 50000.0, "mould_life": 1e6, "coating_yield": 1.0, "coatings": 0.0}},
    "protective cap": {"cycle_s": 14.0, "weight_g": 0.62, "price": 5.0, "inputs": {
        "uptime": 0.93, "yield": 0.97, "workers_per_machine": 1.0, "mould_design": 1000.0, "mould": 20000.0,
        "insert": 0.0, "mould_life": 1e6, "inserts_per_cavity": 0.0, "coating_yield": 1.0, "coatings": 0.0}},
    "coated prism": {"cycle_s": 240.0, "weight_g": 1.8, "price": 25.0, "inputs": {
        "mould_design": 3000.0, "mould": 50000.0, "mould_life": 1e6, "coatings": 3.0}},
}

#: Table 8.2: the four moulds of one product (the prism of Fig. 8.7(a)), each with its price including inserts (€)
#: and its rows (€/piece) at the volumes 1 to 10⁶. Only the four-cavity row's inputs are published (Table 8.1's).
TABLE_8_2: Dict[str, Any] = {
    "source": "Mäkinen, Handbook of Plastic Optics, Table 8.2 (2010 €)",
    "volumes": [1.0, 10.0, 100.0, 1e3, 1e4, 1e5, 1e6],
    "moulds": {1: 18000.0, 2: 34000.0, 4: 56000.0, 8: 76000.0},
    "moulding": {1: [546.0, 56.1, 7.14, 2.25, 1.76, 1.72, 1.72], 2: [654.0, 66.6, 7.84, 1.96, 1.37, 1.32, 1.32],
                 4: [790.0, 79.8, 8.79, 1.69, 0.98, 0.92, 0.92], 8: [1170.0, 118.0, 12.5, 1.97, 0.92, 0.83, 0.83]},
    "total": {1: [18546.0, 1856.0, 187.0, 20.2, 3.56, 1.90, 1.73], 2: [34654.0, 3467.0, 348.0, 36.0, 4.77, 1.66, 1.36],
              4: [56790.0, 5680.0, 569.0, 57.7, 6.58, 1.48, 0.97], 8: [77170.0, 7718.0, 772.0, 78.0, 8.52, 1.59, 0.90]},
    "crossovers": {"1 to 2 cavities": 45000.0, "to 8 cavities": 220000.0},
}

T2010 = ("Mäkinen, Concurrent engineering approach to plastic optics design, VTT Publications 753 "
         "(doctoral thesis, 2010)")

#: Mäkinen 2010 §5.3 (the add-on macrolens, Figs. 17-19): a PMMA lens of about 0.6 g with its sprue, a 60 s
#: cycle, no coating, four moulds whose life is set to the volume (each mould paid over the parts made). The
#: process inputs are "a generic European production environment", with yield and uptime "estimated for each
#: case by taking into account the number of mould cavities"; none of them is published. ``quoted``: the
#: text's numbers (€/piece at a volume, or the volume where the cheapest mould changes); ``fig_19``: the
#: tooling share (%) of the four-cavity mould's cost at ``volumes``, read off the printed bars.
#: The text gives the eight-cavity mould at 10⁶ parts as both 0.38 and 0.39 €.
MACROLENS_2010: Dict[str, Any] = {
    "source": f"{T2010}, §5.3 and Figs. 18-19 (2010 €)",
    "weight_g": 0.6,
    "cycle_s": 60.0,
    "material": "PMMA",
    "moulds": {1: 15000.0, 2: 23000.0, 4: 31000.0, 8: 39000.0},
    "volumes": [1.0, 10.0, 100.0, 1e3, 1e4, 1e5, 1e6],
    "fig_19": [95.6, 95.6, 95.5, 94.4, 84.9, 41.4, 6.6],
    "quoted": {"1-cavity cheapest up to": (20000.0, 1.63), "8-cavity cheapest from": (100000.0, 0.73),
               "1-cavity at 1e6": (1e6, 0.89), "8-cavity at 1e6": (1e6, (0.38, 0.39)),
               "at one part": (1.0, 41000.0)},
}

#: Mäkinen 2010 §5.5 (Fig. 24, Table 4): five wide-angle (±75°) hybrid lenses for a 1/4" sensor, named by
#: their ground glass (gg), moulded glass (mg) and plastic (p) elements, costed per lens (elements only, no
#: assembly) with Fraunhofer IPT's tool, not with the moulding model. ``fig_24``: €/lens at ``volumes``, read
#: off the printed log-log chart (about ±10 %); ``mtf_nyquist``: line pairs/mm at MTF 0.3 (Table 4). The text
#: puts both plastic-heavy designs at "~900 €/lens" at 100 and the all-glass one at 53 € at 10⁶, which the
#: chart reads as about 650 and 45.
HYBRID_LENSES_2010: Dict[str, Any] = {
    "source": f"{T2010}, §5.5, Table 4 and Fig. 24 (2010 €)",
    "volumes": [100.0, 1e3, 1e4, 1e5, 1e6],
    "elements": {"0gg1mg4p": (0, 1, 4), "1gg0mg5p": (1, 0, 5), "3gg0mg3p": (3, 0, 3), "3gg3mg0p": (3, 3, 0),
                 "5gg0mg1p": (5, 0, 1)},
    "fig_24": {"0gg1mg4p": [650.0, 110.0, 30.0, 20.0, 18.0], "1gg0mg5p": [900.0, 110.0, 30.0, 15.0, 12.0],
               "3gg0mg3p": [650.0, 120.0, 50.0, 35.0, 30.0], "3gg3mg0p": [650.0, 170.0, 60.0, 50.0, 45.0],
               "5gg0mg1p": [450.0, 110.0, 40.0, 30.0, 25.0]},
    "mtf_nyquist": {"0gg1mg4p": 25.0, "1gg0mg5p": 45.0, "3gg0mg3p": 72.0, "3gg3mg0p": 100.0, "5gg0mg1p": 125.0},
}


def makinen_part(name: str) -> Tuple["CostInputs", float, float, Constant]:
    """One of Table 8.3's parts: its cost inputs, cycle (s), weight (g) and price (€/kg), each cited.

    Raises:
        ManufacturingError: A part the table does not have (its parts are listed).
    """
    if name not in TABLE_8_3:
        raise ManufacturingError(f"Table 8.3 has no part {name!r}; its parts: {', '.join(TABLE_8_3)}")
    row = TABLE_8_3[name]
    changes = {k: Constant(k, v, INPUTS[k][0], f"{T83_PARTS}: {name}", "cited") for k, v in row["inputs"].items()}
    price = Constant("price", row["price"], "€/kg", f"{T83_PARTS}: {name}", "cited")
    return cost_inputs(**changes), row["cycle_s"], row["weight_g"], price


@dataclass(frozen=True)
class CostInputs:
    """The process, tooling and coating inputs, each a `Constant` with its source and mark.

    Make one with `cost_inputs`; change it with `with_`.
    """

    values: Mapping[str, Constant]

    def __getitem__(self, name: str) -> float:
        return float(self.values[name].value)

    def with_(self, **changes: Any) -> "CostInputs":
        """These inputs with some changed: each an `Override` (its unit must be the input's) or a
        `Constant`."""
        return cost_inputs(base=self, **changes)

    def as_dict(self) -> Dict[str, Any]:
        return {k: c.as_dict() for k, c in self.values.items()}

    def sources(self) -> Dict[str, str]:
        return {k: f"[{c.mark}] {c.source}" for k, c in self.values.items()}


def _check(name: str, value: float) -> None:
    if not math.isfinite(value) or value < 0:
        raise ManufacturingError(f"cost input {name}: must be finite and not negative, got {value!r}")
    if name in _SHARES and not 0 < value <= 1:
        raise ManufacturingError(f"cost input {name}: a share in (0, 1], got {value!r}")
    if name in _POSITIVE and value <= 0:
        raise ManufacturingError(f"cost input {name}: must be positive, got {value!r}")


def cost_inputs(base: Optional[CostInputs] = None, **changes: Any) -> CostInputs:
    """Table 8.1's inputs (``assumed``), or ``base``'s, with ``changes``: each an `Override` with the
    input's unit and a source, or a `Constant`. A bare number is refused: say where it comes from.

    Raises:
        ManufacturingError: An unknown input (the known ones are listed), a bare number, a unit that is
            not the input's, or a value out of range.
    """
    values: Dict[str, Constant] = dict(base.values) if base is not None else {
        k: Constant(k, v, unit, T81, "assumed") for k, (unit, _, v) in INPUTS.items()}
    for name, change in changes.items():
        if name not in INPUTS:
            raise ManufacturingError(f"no cost input {name!r}; inputs: {', '.join(INPUTS)}")
        unit = INPUTS[name][0]
        if isinstance(change, Override):
            if change.unit != unit:
                raise ManufacturingError(f"cost input {name} is in {unit!r}; the override is in {change.unit!r}")
            const = Constant(name, float(change.value), unit, change.source, "override")
        elif isinstance(change, Constant):
            if change.unit != unit:
                raise ManufacturingError(f"cost input {name} is in {unit!r}; the constant is in {change.unit!r}")
            const = replace(change, name=name)
        else:
            raise ManufacturingError(f"cost input {name}: give Override({change!r}, {unit!r}, '<source>'), not a "
                                     "bare number: every cost input says where it comes from")
        _check(name, float(const.value))
        values[name] = const
    return CostInputs(values)


def material_price(mat: Any, override: Optional[Override] = None) -> Constant:
    """The material's price (€/kg): Table 8.3's for PMMA, PC and COP (Zeonex), else the override.

    Raises:
        ManufacturingError: No price for the material and no override (no proxy, `C-MFG-08`).
    """
    key = getattr(mat, "key", mat)
    if override is not None:
        if override.unit != "€/kg":
            raise ManufacturingError(f"a material price is in '€/kg'; the override is in {override.unit!r}")
        return Constant("price", float(override.value), "€/kg", override.source, "override")
    if key in MATERIAL_PRICE:
        return MATERIAL_PRICE[key]
    raise ManufacturingError(f"{key}: Mäkinen gives prices for {', '.join(MATERIAL_PRICE)} only; pass "
                             "Override(price, '€/kg', '<supplier quote>') rather than another material's price")


# --- the equations ----------------------------------------------------------------------------

def _price(price: Any) -> float:
    v = float(getattr(price, "value", price))
    if not (math.isfinite(v) and v >= 0):
        raise ManufacturingError(f"a material price must be finite and not negative, got {price!r}")
    return v


def tooling_cost(inputs: CostInputs, volume: Optional[float] = None) -> float:
    """€ per piece: eq. 8.1 once the mould's life is used up (``volume`` None, or beyond it); for a
    smaller volume, the mould, its design and one set of inserts per insert life, over the volume."""
    c = inputs
    steady = (c["mould_design"] + c["mould"]) / (c["mould_life"] * c["cavities"]) + \
        c["insert"] * c["inserts_per_cavity"] / c["insert_life"]
    if volume is None:
        return steady
    v = float(volume)
    if not v > 0:
        raise ManufacturingError(f"volume must be positive, got {volume!r}")
    cycles = v / c["cavities"]
    if cycles >= c["mould_life"]:
        return steady
    insert_sets = max(1, math.ceil(cycles / c["insert_life"]))
    inserts = c["insert"] * c["inserts_per_cavity"] * c["cavities"] * insert_sets
    return (c["mould_design"] + c["mould"] + inserts) / v


def tooling_breakdown(inputs: CostInputs, volume: Optional[float] = None) -> Dict[str, Any]:
    """`tooling_cost` split into the mould (with its design) and the optical inserts, € per piece, with
    the insert sets bought and whether the mould's life is used up over the volume."""
    c = inputs
    total = tooling_cost(c, volume)
    cycles = None if volume is None else float(volume) / c["cavities"]
    used_up = cycles is None or cycles >= c["mould_life"]
    if used_up:
        mould = (c["mould_design"] + c["mould"]) / (c["mould_life"] * c["cavities"])
        sets = None if cycles is None else cycles / c["insert_life"]
    else:
        mould = (c["mould_design"] + c["mould"]) / float(volume)
        sets = max(1, math.ceil(cycles / c["insert_life"]))
    return {"mould": mould, "inserts": total - mould, "total": total, "insert_sets": sets, "used_up": used_up,
            "volume": None if volume is None else float(volume)}


@dataclass(frozen=True)
class Moulding:
    """Eq. 8.4-8.8's terms, € per piece."""

    material: float
    machine: float
    labour: float
    repair: float
    indirect: float

    @property
    def total(self) -> float:
        return self.material + self.machine + self.labour + self.repair + self.indirect

    def as_dict(self) -> Dict[str, float]:
        return {"material": self.material, "machine": self.machine, "labour": self.labour, "repair": self.repair,
                "indirect": self.indirect, "total": self.total}


def _batch(inputs: CostInputs, volume: Optional[float]) -> float:
    """The batch: the input's, or the whole volume where that is smaller (Table 8.2)."""
    return inputs["batch_size"] if volume is None else min(inputs["batch_size"], float(volume))


def moulding_cost(cycle_s: float, weight_g: float, price: Any, inputs: CostInputs,
                  volume: Optional[float] = None) -> Moulding:
    """€ per piece, eq. 8.4-8.8, for a part of ``weight_g`` (with its share of runner and sprue) moulded
    in ``cycle_s``, at ``price`` €/kg (a `Constant` or a number already sourced)."""
    c = inputs
    if not (cycle_s > 0 and weight_g >= 0):
        raise ManufacturingError(f"cycle must be positive and weight not negative, got {cycle_s!r}, {weight_g!r}")
    b = _batch(c, volume)
    run = cycle_s / 3600.0 / c["cavities"] / (c["yield"] * c["uptime"])
    material = _price(price) * weight_g / 1000.0 / c["yield"]
    machine = c["machine_rate"] * run + c["machine_rate"] * c["batch_setup_h"] / b
    labour = c["operator_rate"] * c["workers_per_machine"] * run + c["skilled_rate"] * c["batch_setup_h"] / b
    repair = c["repair_h"] * c["skilled_rate"] / b
    indirect = c["indirect"] * (machine + labour + repair)
    return Moulding(material, machine, labour, repair, indirect)


def coating_cost(moulding: Union[Moulding, float], inputs: CostInputs) -> float:
    """€ per piece, eq. 8.9: the coating runs, and the moulded parts a failed coating loses."""
    c = inputs
    if c["coatings"] == 0:
        return 0.0
    m = moulding.total if isinstance(moulding, Moulding) else float(moulding)
    return c["coating_batch"] / c["coating_pieces"] / c["coating_yield"] * c["coatings"] + m * (1 - c["coating_yield"])


def capacity(cycle_s: float, inputs: CostInputs) -> Dict[str, float]:
    """Good parts per day (24 h), week (7 days), month (a twelfth of the year) and year (48 weeks)."""
    c = inputs
    coat = c["coating_yield"] if c["coatings"] else 1.0
    day = 86400.0 / cycle_s * c["cavities"] * c["uptime"] * c["yield"] * coat
    return {"day": day, "week": 7 * day, "month": 48 * 7 * day / 12, "year": 48 * 7 * day}


def machines_for(demand_per_year: float, cycle_s: float, inputs: CostInputs) -> Dict[str, float]:
    """The machines (each with one mould of the inputs' cavities) a yearly demand of good parts needs, and
    how full they are: `capacity`'s year (48 weeks of 24 h)."""
    d = float(demand_per_year)
    if not (math.isfinite(d) and d > 0):
        raise ManufacturingError(f"demand must be positive, got {demand_per_year!r}")
    year = capacity(cycle_s, inputs)["year"]
    machines = math.ceil(d / year)
    return {"machines": float(machines), "per_machine_year": year, "load": d / (machines * year)}


@dataclass(frozen=True)
class PartCost:
    """One part's cost, € per piece, and what it was computed from."""

    tooling: float
    moulding: Moulding
    coating: float
    cycle_s: float
    weight_g: float
    price: Constant
    volume: Optional[float]
    capacity: Dict[str, float]
    inputs: CostInputs

    @property
    def total(self) -> float:
        return self.tooling + self.moulding.total + self.coating

    def as_dict(self) -> Dict[str, Any]:
        return {"tooling": self.tooling, "moulding": self.moulding.as_dict(), "coating": self.coating,
                "total": self.total, "cycle_s": self.cycle_s, "weight_g": self.weight_g,
                "price": self.price.as_dict(), "volume": self.volume, "capacity": dict(self.capacity),
                "inputs": self.inputs.sources()}


def part_cost(cycle_s: float, weight_g: float, price: Any, inputs: Optional[CostInputs] = None,
              volume: Optional[float] = None) -> PartCost:
    """A part's tooling, moulding and coating cost, € per piece (eq. 8.1, 8.4-8.9)."""
    c = inputs if inputs is not None else cost_inputs()
    p = price if isinstance(price, Constant) else Constant("price", _price(price), "€/kg", "the caller's", "override")
    m = moulding_cost(cycle_s, weight_g, p, c, volume)
    return PartCost(tooling_cost(c, volume), m, coating_cost(m, c), float(cycle_s), float(weight_g), p,
                    None if volume is None else float(volume), capacity(cycle_s, c), c)


def module_cost(parts: Sequence[Tuple[PartCost, int]], *, assembly_s: float = 0.0, bought: float = 0.0,
                inputs: Optional[CostInputs] = None) -> Dict[str, Any]:
    """A module's cost (Mäkinen §8.8): its parts, the assembly time at the operator's rate, and the
    parts bought in (€)."""
    c = inputs if inputs is not None else cost_inputs()
    assembly = assembly_s / 3600.0 * c["operator_rate"]
    made = sum(p.total * n for p, n in parts)
    return {"parts": made, "assembly": assembly, "bought": float(bought), "total": made + assembly + bought}


# --- the drying step ----------------------------------------------------------------------------

SHINI = ("Shini, Dehumidifying & Drying selection guide, Material Properties Guideline (references for "
         "equipment selection only; the resin supplier's datasheet overrides it)")

#: Drying a hygroscopic resin before moulding: Shini's guideline rows for the optical resins it lists.
#: Temperature (°C), bulk density (kg/L), drying time (h), moisture before and after (%), and the dry air
#: the resin needs (Nm³ per kg·h, margin included); a range is (low, high). COP is not in the table.
DRYING_TABLE: Dict[str, Dict[str, Any]] = {
    "PC": {"temperature_c": (120.0, 120.0), "bulk_density": 0.7, "hours": (2.0, 3.0), "moisture_in": 0.3,
           "moisture_out": 0.01, "airflow": (1.8, 1.8)},
    "PMMA": {"temperature_c": (70.0, 100.0), "bulk_density": 0.65, "hours": (3.0, 3.0), "moisture_in": 0.5,
             "moisture_out": 0.02, "airflow": (2.0, 2.4)},
}
_HOPPER_SAFETY = 1.2  # Shini's safety factor on the hopper


@dataclass(frozen=True)
class Drying:
    """The drying step for one part: what the dryer must hold and blow, and, given its power and the
    electricity price, what it costs. Energy is per hour the dryer runs, not per kg: at an optic's
    throughput a dryer's draw hardly depends on the resin through it."""

    material: str
    throughput_kg_h: float
    hopper_l: float
    air_m3_h: float
    hours: Tuple[float, float]
    temperature_c: Tuple[float, float]
    per_hour: Optional[float]
    per_part: Optional[float]
    kwh_per_kg: Optional[float]
    waiting: float
    sources: Dict[str, str]

    def as_dict(self) -> Dict[str, Any]:
        return {"material": self.material, "throughput_kg_h": self.throughput_kg_h, "hopper_l": self.hopper_l,
                "air_m3_h": self.air_m3_h, "hours": list(self.hours), "temperature_c": list(self.temperature_c),
                "per_hour": self.per_hour, "per_part": self.per_part, "kwh_per_kg": self.kwh_per_kg,
                "waiting": self.waiting, "sources": dict(self.sources)}


def _sourced(value: Any, unit: str, what: str) -> Optional[Constant]:
    if value is None:
        return None
    if isinstance(value, Override):
        value = Constant(what, value.value, value.unit, value.source, "override")
    if not isinstance(value, Constant):
        raise ManufacturingError(f"{what} needs its source: pass Override(value, {unit!r}, '<where it is from>')")
    if value.unit != unit:
        raise ManufacturingError(f"{what} is in {unit!r}; got {value.unit!r}")
    v = float(value.value)
    if not (math.isfinite(v) and v > 0):
        raise ManufacturingError(f"{what} must be positive, got {value.value!r}")
    return value


def drying(material: str, weight_g: float, cycle_s: float, inputs: Optional[CostInputs] = None, *,
           dryer_kw: Any = None, electricity_price: Any = None, volume: Optional[float] = None) -> Drying:
    """The drying step (Shini's guideline): the resin the machine takes while it runs, the hopper that
    holds it for the drying time (× 1.2) and the dry air it needs; with the dryer's power (kW) and the
    electricity price (€/kWh), both sourced, its cost per hour and per good part.

    Per good part, the dryer runs while the machine does, over the same hours a good part takes as the
    machine term of eq. 8.5, plus one drying time ahead of each batch spread over the batch. ``waiting``
    is the machine's cost if it stands idle for that drying time at each batch's setting up (machine
    rate × drying time / batch): a planning risk, not added to ``per_part``.

    Raises:
        ManufacturingError: A material with no row (COP), a power or price without its source.
    """
    if material not in DRYING_TABLE:
        raise ManufacturingError(f"{material}: Shini's guideline gives drying for {', '.join(DRYING_TABLE)} only; "
                                 "take another resin's from its supplier's datasheet")
    if not (cycle_s > 0 and weight_g > 0):
        raise ManufacturingError(f"cycle and weight must be positive, got {cycle_s!r}, {weight_g!r}")
    c = inputs if inputs is not None else cost_inputs()
    row = DRYING_TABLE[material]
    kw = _sourced(dryer_kw, "kW", "dryer_kw")
    price = _sourced(electricity_price, "€/kWh", "electricity_price")
    kg_h = weight_g / 1000.0 * c["cavities"] * 3600.0 / cycle_s
    hours = row["hours"]
    hopper = kg_h * hours[1] * _HOPPER_SAFETY / row["bulk_density"]
    air = kg_h * row["airflow"][1]
    b = _batch(c, volume)
    waiting = c["machine_rate"] * hours[1] / b
    sources = {"drying": SHINI}
    per_hour = per_part = per_kg = None
    if kw is not None and price is not None:
        per_hour = float(kw.value) * float(price.value)
        run = cycle_s / 3600.0 / c["cavities"] / (c["yield"] * c["uptime"])
        per_part = per_hour * run + per_hour * hours[1] / b
        per_kg = float(kw.value) / kg_h
        sources.update(dryer_kw=kw.source, electricity_price=price.source)
    elif (kw is None) != (price is None):
        raise ManufacturingError("give the dryer's power and the electricity price together, or neither")
    return Drying(material, kg_h, hopper, air, hours, row["temperature_c"], per_hour, per_part, per_kg, waiting,
                  sources)


# --- what moves it ------------------------------------------------------------------------------

def cost_sensitivity(cycle_s: float, weight_g: float, price: Any, inputs: Optional[CostInputs] = None,
                     step: float = 0.01) -> List[Tuple[str, float]]:
    """How much the moulding cost changes (%, absolute) when each input moves by ``step`` (1 %), largest
    first (Mäkinen Fig. 8.3). Cycle, weight and price are inputs too."""
    c = inputs if inputs is not None else cost_inputs()
    base = moulding_cost(cycle_s, weight_g, price, c).total
    out = []
    for name in ("cycle_s", "weight_g", "price") + tuple(k for k in INPUTS if not k.startswith(("coating", "mould",
                                                                                             "insert"))):
        if name == "coatings":
            continue
        cyc, w, pr, ci = cycle_s, weight_g, _price(price), c
        if name == "cycle_s":
            cyc *= 1 + step
        elif name == "weight_g":
            w *= 1 + step
        elif name == "price":
            pr *= 1 + step
        else:
            v = c[name] * (1 + step)
            if name in _SHARES:
                v = min(v, 1.0)
            ci = c.with_(**{name: Constant(name, v, INPUTS[name][0], "sensitivity step", "override")})
        out.append((name, abs(moulding_cost(cyc, w, pr, ci).total / base - 1) * 100))
    return sorted(out, key=lambda t: -t[1])


@dataclass(frozen=True)
class CostBand:
    """The total cost per piece as a distribution over the cycle band and the input ranges given."""

    low: float
    median: float
    high: float
    p05: float
    p95: float
    samples: int
    over: Dict[str, Tuple[float, float]]
    distribution: str

    def describe(self) -> str:
        return (f"{self.p05:.3g}–{self.p95:.3g} €/piece (5-95 %; median {self.median:.3g}; {self.samples} draws, "
                f"{self.distribution}, over {', '.join(self.over) or 'nothing'})")

    def as_dict(self) -> Dict[str, Any]:
        return {"low": self.low, "median": self.median, "high": self.high, "p05": self.p05, "p95": self.p95,
                "samples": self.samples, "over": {k: list(v) for k, v in self.over.items()},
                "distribution": self.distribution, "describe": self.describe()}


def cost_band(cycle_s: Tuple[float, float], weight_g: float, price: Any, inputs: Optional[CostInputs] = None, *,
              ranges: Optional[Mapping[str, Tuple[float, float]]] = None, volume: Optional[float] = None,
              n: int = 4000, seed: int = 0, distribution: str = "uniform") -> CostBand:
    """The total cost per piece over the cycle band and any input ``ranges`` ({input: (low, high)}),
    drawn ``n`` times (Mäkinen §8.11's Monte Carlo over the inputs). ``distribution`` is ``"uniform"``
    or ``"end_point"`` (each draw at one end of each range)."""
    if distribution not in ("uniform", "end_point"):
        raise ManufacturingError(f"distribution is uniform or end_point, got {distribution!r}")
    c = inputs if inputs is not None else cost_inputs()
    over: Dict[str, Tuple[float, float]] = {"cycle_s": (float(cycle_s[0]), float(cycle_s[1]))}
    for k, (lo, hi) in (ranges or {}).items():
        if k not in INPUTS and k not in ("weight_g", "price"):
            raise ManufacturingError(f"no cost input {k!r} to range over")
        if not lo <= hi:
            raise ManufacturingError(f"range of {k} needs low <= high, got ({lo}, {hi})")
        over[k] = (float(lo), float(hi))
    rng = random.Random(seed)
    draw = (lambda lo, hi: rng.uniform(lo, hi)) if distribution == "uniform" else \
        (lambda lo, hi: lo if rng.random() < 0.5 else hi)
    totals = []
    for _ in range(int(n)):
        v = {k: draw(*r) for k, r in over.items()}
        changes = {k: Constant(k, x, INPUTS[k][0], "a draw of cost_band", "override") for k, x in v.items()
                   if k in INPUTS}
        ci = c.with_(**changes) if changes else c
        pc = part_cost(v["cycle_s"], v.get("weight_g", weight_g), v.get("price", _price(price)), ci, volume)
        totals.append(pc.total)
    totals.sort()
    q = lambda f: totals[min(len(totals) - 1, int(f * len(totals)))]  # noqa: E731
    return CostBand(totals[0], q(0.5), totals[-1], q(0.05), q(0.95), len(totals), over, distribution)


def compare(options: Mapping[str, CostInputs], cycle_s: Mapping[str, float], weight_g: float, price: Any,
            volumes: Iterable[float]) -> Dict[str, Any]:
    """Total cost per piece of several mould options (cavity counts, say) over volumes, and the cheapest
    at each (Mäkinen Table 8.2, Fig. 8.2)."""
    table: Dict[str, List[float]] = {}
    vols = [float(v) for v in volumes]
    for name, ci in options.items():
        table[name] = [part_cost(cycle_s[name], weight_g, price, ci, v).total for v in vols]
    cheapest = [min(table, key=lambda k: table[k][i]) for i in range(len(vols))]
    return {"volumes": vols, "total": table, "cheapest": cheapest}


def cavity_crossovers(options: Mapping[str, CostInputs], cycle_s: Mapping[str, float], weight_g: float, price: Any,
                      low: float = 1.0, high: float = 1e8, steps: int = 400) -> List[Dict[str, Any]]:
    """The volumes at which the cheapest of several mould options changes (Mäkinen Fig. 8.2's crossings),
    each to a part in 10⁶ of the volume: found on a logarithmic grid of ``steps`` volumes, then halved
    down. Each entry names the option cheapest below and above."""
    if not 0 < low < high:
        raise ManufacturingError(f"crossovers need 0 < low < high, got {low!r}, {high!r}")

    def cheapest(v: float) -> str:
        return min(options, key=lambda k: part_cost(cycle_s[k], weight_g, price, options[k], v).total)
    grid = [low * (high / low) ** (i / steps) for i in range(steps + 1)]
    out: List[Dict[str, Any]] = []
    prev = cheapest(grid[0])
    for a, b in zip(grid, grid[1:]):
        now = cheapest(b)
        if now == prev:
            continue
        lo, hi = a, b
        while hi / lo - 1 > 1e-6:
            mid = math.sqrt(lo * hi)
            lo, hi = (mid, hi) if cheapest(mid) == prev else (lo, mid)
        out.append({"volume": math.sqrt(lo * hi), "below": prev, "above": now})
        prev = now
    return out


@dataclass(frozen=True)
class YieldCost:
    """One tolerance set's yield and the moulding cost it gives (Mäkinen section 8.9)."""

    name: str
    yield_: float
    moulding: Moulding
    saving: float

    @property
    def total(self) -> float:
        return self.moulding.total

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "yield": self.yield_, "moulding": self.moulding.as_dict(), "total": self.total,
                "saving": self.saving}


def yield_costs(yields: Mapping[str, float], cycle_s: float, weight_g: float, price: Any,
                inputs: Optional[CostInputs] = None, *, parts: float = 0.0, volume: Optional[float] = None,
                source: str = "a tolerance Monte Carlo") -> List[YieldCost]:
    """The moulding cost per piece at each tolerance set's yield, and what it saves over ``parts`` pieces
    against the first set: the tolerance Monte Carlo's yield in place of the cost inputs' ``yield``.

    A part that fails its specification is moulded and thrown away, so the yield divides the machine, the
    labour and the material (eq. 8.5, 8.6, 8.8). In section 8.9 yields of 90, 98 and 100 % give 0.92, 0.84
    and 0.83 € per piece (Table 8.1's prism: 240 s, 1.8 g, 25 €/kg).

    Raises:
        ManufacturingError: a yield outside (0, 1], or no yields.
    """
    if not yields:
        raise ManufacturingError("no yields")
    base = inputs if inputs is not None else cost_inputs()
    out: List[YieldCost] = []
    first: Optional[float] = None
    for name, y in yields.items():
        y = float(y)
        if not 0.0 < y <= 1.0:
            raise ManufacturingError(f"{name}: a yield is in (0, 1], got {y!r} (a set with no part passing has no "
                                     "moulding cost)")
        m = moulding_cost(cycle_s, weight_g, price, cost_inputs(base, **{"yield": Override(y, "1", source)}), volume)
        first = m.total if first is None else first
        out.append(YieldCost(str(name), y, m, (first - m.total) * float(parts)))
    return out


def yield_from_samples(samples: Sequence[float], limit: float, *, above: bool = True) -> float:
    """The share of ``samples`` (one performance value per simulated part) that pass ``limit``: at or above
    it when ``above``, at or below it otherwise. Mäkinen's Fig. 8.11 is this read at every limit.

    Raises:
        ManufacturingError: No samples, or a sample or the limit that is not finite.
    """
    xs = [float(x) for x in samples]
    if not xs:
        raise ManufacturingError("no samples to read a yield from")
    if not (math.isfinite(float(limit)) and all(math.isfinite(x) for x in xs)):
        raise ManufacturingError("samples and the limit must be finite")
    ok = sum(1 for x in xs if (x >= limit if above else x <= limit))
    return ok / len(xs)


__all__ = ["HYBRID_LENSES_2010", "INPUTS", "MACROLENS_2010", "MATERIAL_PRICE", "T2010", "T81", "T83", "T83_PARTS", "TABLE_8_2", "TABLE_8_3", "CostBand", "CostInputs",
           "Moulding", "PartCost", "YieldCost", "capacity", "cavity_crossovers", "coating_cost", "compare", "DRYING_TABLE", "Drying", "SHINI", "drying",
           "cost_band", "cost_inputs", "cost_sensitivity", "machines_for", "makinen_part", "material_price",
           "module_cost", "moulding_cost", "part_cost", "tooling_breakdown", "tooling_cost", "yield_costs",
           "yield_from_samples"]

