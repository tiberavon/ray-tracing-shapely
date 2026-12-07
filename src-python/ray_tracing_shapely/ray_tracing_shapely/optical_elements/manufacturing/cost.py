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
input, one moulding cost per tolerance set (section 8.9).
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


__all__ = ["INPUTS", "MATERIAL_PRICE", "T81", "T83", "CostBand", "CostInputs", "Moulding", "PartCost", "YieldCost",
           "capacity", "coating_cost", "compare", "cost_band", "cost_inputs", "cost_sensitivity", "material_price",
           "module_cost", "moulding_cost", "part_cost", "tooling_cost", "yield_costs"]

