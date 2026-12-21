"""
Python-specific module: tolerance_cost -- what a glass part's tolerances cost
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
TOLERANCE COST -- each tolerance of a glass part as a factor on its base cost
===============================================================================
R. Williamson, Field Guide to Optical Fabrication (SPIE FG20, 2011), section
"Realistic Tolerances" (p. 11): "relative cost factors due to various
tolerances, to be multiplied by a base cost", in two columns:

- ``"willey_durham"``: after Willey and Durham, "Maximizing production yield
  and performance in optical instruments through effective design and
  tolerancing" (SPIE CR43, 1992). Each factor is 1 + k / tolerance: a loose
  tolerance costs nothing extra, and halving a tight one nearly doubles its
  share.
- ``"nelson"``: after Nelson, Youngworth and Aikens, "The cost of
  tolerancing" (Proc. SPIE 7433, 2009). Power laws of the tolerance.

Each row is kept as printed, with its unit. The Nelson column's lens wedge
is in mm (as printed: a wedge given as an edge thickness difference), and
its power and irregularity in µm, where Willey and Durham's are in fringes;
nothing converts one column into the other. A row a column leaves blank is
refused, not filled in from the other column.

**Material.** The table's last rows are a factor by material (BK7 1, Pyrex
1.25, fused silica 1.4, ZnSe 1.6, MgF2 3, sapphire 8). A material it does
not list needs an `Override` with its source.

**The product is assumed.** The book says each factor multiplies a base
cost; that the factors of one part multiply together is this module's
reading, and `relative_cost` marks its total ``"assumed"``. Each factor
alone is ``"cited"``.

**What a process holds** (`CAPABILITIES`), from the same book: a precision
saw's cut (a few arcmin, a few µm, at limited depth), wax blocking and
optical contacting of an angle, and what each gauge can verify. A sawn
groove's tolerance is the saw's.

**The blocking discontinuity.** "An important discontinuity in price is
found at a ratio of R/φ_eff somewhere below ~0.87-1.1, where the block
quantity drops from 3 to 1" (`blocking_discontinuity`).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from ..manufacturing.sourced import Constant, ManufacturingError, Override, resolve

BOOK = "Williamson, Field Guide to Optical Fabrication (SPIE FG20, 2011)"

#: The table's two columns, by key.
SOURCES: Dict[str, str] = {
    "willey_durham": f"{BOOK}, Realistic Tolerances (p. 11), after Willey and Durham (SPIE CR43, 1992)",
    "nelson": f"{BOOK}, Realistic Tolerances (p. 11), after Nelson, Youngworth and Aikens (Proc. SPIE 7433, 2009)",
}


@dataclass(frozen=True)
class CostFactor:
    """One cell of the table: the factor a tolerance multiplies the base cost by.

    Attributes:
        name: The tolerance's key, as `ToleranceSet` entries name it (``wedge``, ``thickness``, ...).
        label: The row as the book prints it.
        column: ``"willey_durham"`` or ``"nelson"``.
        cell: The formula as printed.
        unit: The unit the tolerance is given in.
        formula: The factor as a function of the tolerance (two numbers, S and D, for scratch-dig).
    """

    name: str
    label: str
    column: str
    cell: str
    unit: str
    formula: Callable[..., float] = field(repr=False, compare=False)

    def factor(self, value: Any) -> float:
        """The factor at ``value`` (a pair (S, D) for scratch-dig).

        Raises:
            ManufacturingError: a value that is not positive, or not a pair for scratch-dig.
        """
        args = _args(self, value)
        return float(self.formula(*args))


def _args(row: CostFactor, value: Any) -> Tuple[float, ...]:
    if row.name == "scratch_dig":
        if isinstance(value, str):
            value = _scratch_dig(value)
        try:
            s, d = (float(v) for v in value)
        except (TypeError, ValueError):
            raise ManufacturingError(f"scratch_dig is a pair (S, D) or a string such as '60-40', got {value!r}") from None
        args: Tuple[float, ...] = (s, d)
    else:
        try:
            args = (float(value),)
        except (TypeError, ValueError):
            raise ManufacturingError(f"{row.name}: a number in {row.unit}, got {value!r}") from None
    if not all(math.isfinite(a) and a > 0 for a in args):
        raise ManufacturingError(f"{row.name}: a tolerance is positive and finite, got {value!r} ({row.unit}); "
                                 f"a zero tolerance has no price")
    return args


def _scratch_dig(text: str) -> Tuple[float, float]:
    for sep in ("-", "/"):
        if sep in text:
            s, d = text.split(sep, 1)
            try:
                return float(s), float(d)
            except ValueError:
                break
    raise ManufacturingError(f"scratch_dig {text!r} is not of the form '60-40' or '60/40'")


_ROWS: Tuple[CostFactor, ...] = (
    CostFactor("diameter", "Diameter tol.", "willey_durham", "1 + 3.16/(# µm)", "µm", lambda x: 1 + 3.16 / x),
    CostFactor("wedge", "Lens wedge", "willey_durham", "1 + 0.5/(# arcmin)", "arcmin", lambda x: 1 + 0.5 / x),
    CostFactor("wedge", "Lens wedge", "nelson", "0.6 (# mm)^-0.2", "mm", lambda x: 0.6 * x ** -0.2),
    CostFactor("power", "Curvature (power) tolerance", "willey_durham", "1 + 1/(# fringes)", "fringes",
               lambda x: 1 + 1 / x),
    CostFactor("power", "Curvature (power) tolerance", "nelson", "1.2 (# µm)^-0.4", "µm", lambda x: 1.2 * x ** -0.4),
    CostFactor("irregularity", "Irregularity", "willey_durham", "1 + .25/(# fringes)", "fringes",
               lambda x: 1 + 0.25 / x),
    CostFactor("irregularity", "Irregularity", "nelson", "(# µm)^-0.2", "µm", lambda x: x ** -0.2),
    CostFactor("aspect_ratio", "Aspect ratio", "willey_durham", "1 + 0.0003(φ/t)^3", "φ/t",
               lambda x: 1 + 0.0003 * x ** 3),
    CostFactor("thickness", "CT (center thickness) tolerance", "willey_durham", "1 + 12.64/(# µm)", "µm",
               lambda x: 1 + 12.64 / x),
    CostFactor("scratch_dig", "S-D per MIL-PRF", "willey_durham", "1 + 10/S + 5/D", "S-D",
               lambda s, d: 1 + 10 / s + 5 / d),
    CostFactor("scratch_dig", "S-D per MIL-PRF", "nelson", "2[(S/10) + (D/5)]^-0.2", "S-D",
               lambda s, d: 2 * (s / 10 + d / 5) ** -0.2),
    CostFactor("stain_class", "Schott stain class", "willey_durham", "1 + 0.01(SC)^3", "SC",
               lambda x: 1 + 0.01 * x ** 3),
)

#: The table's cells, by (column, tolerance name).
COST_FACTORS: Dict[Tuple[str, str], CostFactor] = {(r.column, r.name): r for r in _ROWS}

#: The table's material row, as printed.
MATERIAL_FACTORS: Dict[str, float] = {"BK7": 1.0, "Pyrex": 1.25, "FS": 1.4, "ZnSe": 1.6, "MgF2": 3.0,
                                      "Al2O3": 8.0}


def _column(column: str) -> str:
    if column not in SOURCES:
        raise ManufacturingError(f"column {column!r} is not one of {', '.join(SOURCES)}")
    return column


def cost_row(name: str, column: str = "willey_durham") -> CostFactor:
    """The table's cell for tolerance ``name`` in ``column``.

    Raises:
        ManufacturingError: an unknown column, or a tolerance the column leaves blank, with those it has.
    """
    _column(column)
    row = COST_FACTORS.get((column, name))
    if row is None:
        has = [n for (c, n) in COST_FACTORS if c == column]
        raise ManufacturingError(f"{SOURCES[column]} gives no factor for {name!r}; it gives: {', '.join(has)}")
    return row


def cost_factor(name: str, value: Any, column: str = "willey_durham") -> Constant:
    """The factor tolerance ``name`` at ``value`` multiplies the base cost by, cited.

    Args:
        name: The tolerance (``diameter``, ``wedge``, ``power``, ``irregularity``, ``aspect_ratio``,
            ``thickness``, ``scratch_dig``, ``stain_class``).
        value: The tolerance in the cell's unit (`CostFactor.unit`); scratch-dig as (S, D) or ``"60-40"``.
        column: ``"willey_durham"`` or ``"nelson"``.

    Raises:
        ManufacturingError: see `cost_row` and `CostFactor.factor`.
    """
    row = cost_row(name, column)
    return Constant(name, row.factor(value), "×", f"{SOURCES[column]}: {row.cell}", "cited")


def tightening(name: str, loose: Any, tight: Any, column: str = "willey_durham") -> float:
    """How much more a tolerance costs tightened from ``loose`` to ``tight``: the ratio of the two factors."""
    row = cost_row(name, column)
    return row.factor(tight) / row.factor(loose)


def material_factor(material: str, override: Optional[Override] = None) -> Constant:
    """The table's factor for ``material`` (BK7 = 1), or the caller's `Override`.

    Raises:
        ManufacturingError: a material the table does not list and no override.
    """
    value = MATERIAL_FACTORS.get(material)
    if value is None and override is None:
        raise ManufacturingError(f"{BOOK} gives no cost factor for {material!r}; it lists "
                                 f"{', '.join(MATERIAL_FACTORS)}. Pass an Override with its source")
    return resolve("material", value, "×", f"{BOOK}, Realistic Tolerances (p. 11)", "cited", override,
                   owner=material)


@dataclass(frozen=True)
class ToleranceCost:
    """A part's tolerances priced: each factor (cited), their product (assumed), and what drives it.

    Attributes:
        column: The table's column used.
        factors: Each tolerance's factor, by name (``material`` too, if one was given).
        total: The product of the factors, the part's cost over its base cost.
        driver: The tolerance with the largest factor.
        not_costed: Tolerances given that the column cannot price, each with the reason.
    """

    column: str
    factors: Dict[str, Constant]
    total: Constant
    driver: str
    not_costed: Dict[str, str]

    def as_dict(self) -> Dict[str, Any]:
        return {"column": self.column, "factors": {k: c.value for k, c in self.factors.items()},
                "total": self.total.value, "driver": self.driver, "not_costed": dict(self.not_costed)}


def relative_cost(tolerances: Mapping[str, Any], *, column: str = "willey_durham", material: Optional[str] = None,
                  material_override: Optional[Override] = None) -> ToleranceCost:
    """A part's cost over its base cost, from its tolerances (each in its cell's unit) and its material.

    Raises:
        ManufacturingError: no tolerance and no material, a tolerance the column leaves blank, or a value
            `CostFactor.factor` refuses.
    """
    _column(column)
    factors: Dict[str, Constant] = {name: cost_factor(name, value, column) for name, value in tolerances.items()}
    if material is not None:
        factors["material"] = material_factor(material, material_override)
    if not factors:
        raise ManufacturingError("relative_cost: no tolerance and no material to price")
    return _priced(column, factors, {})


def _priced(column: str, factors: Dict[str, Constant], not_costed: Dict[str, str]) -> ToleranceCost:
    total = math.prod(c.value for c in factors.values())
    driver = max(factors, key=lambda k: factors[k].value)
    note = (f"{SOURCES[column]}; the factors multiplied together (assumed: the book gives each as a factor "
            f"on the base cost)")
    return ToleranceCost(column, factors, Constant("relative_cost", total, "×", note, "assumed"), driver,
                         not_costed)


def cost_per_good_part(cost: Any, yield_: float) -> Constant:
    """A part's cost over its base cost per good part: its relative cost divided by the share of parts that pass.

    Args:
        cost: A `ToleranceCost`, or a relative cost as a number.
        yield_: The share of parts within their tolerances (a Monte Carlo yield), in (0, 1].

    Raises:
        ManufacturingError: a yield outside (0, 1].
    """
    if not 0.0 < float(yield_) <= 1.0:
        raise ManufacturingError(f"a yield is in (0, 1], got {yield_!r}; at 0 no part passes and none has a price")
    total = cost.total.value if isinstance(cost, ToleranceCost) else float(cost)
    mark = cost.total.mark if isinstance(cost, ToleranceCost) else "override"
    return Constant("cost_per_good_part", total / float(yield_), "×",
                    f"relative cost {total:g} over a yield of {float(yield_):g}", mark)


#: A tolerance set's units that convert to a cell's unit: (from, to) -> multiplier.
_CONVERT: Dict[Tuple[str, str], float] = {("mm", "µm"): 1000.0, ("µm", "µm"): 1.0, ("mm", "mm"): 1.0,
                                          ("arcmin", "arcmin"): 1.0, ("fringes", "fringes"): 1.0,
                                          ("µm", "mm"): 0.001}


def set_cost(tset: Any, *, column: str = "willey_durham", end: str = "loose", material: Optional[str] = None,
             material_override: Optional[Override] = None) -> ToleranceCost:
    """A `ToleranceSet` priced: each entry the column has a cell for, in a unit that converts to the cell's.

    The surface quality grade is read as scratch-dig. An entry that cannot be priced (no cell, or a unit that
    does not convert, such as fringes into the Nelson column's µm, which needs a wavelength) is listed in
    ``not_costed`` with the reason.

    Raises:
        ManufacturingError: nothing in the set could be priced and no material was given.
    """
    _column(column)
    factors: Dict[str, Constant] = {}
    not_costed: Dict[str, str] = {}
    for t in tset.entries:
        name = "scratch_dig" if t.name == "surface_quality" else t.name
        row = COST_FACTORS.get((column, name))
        if row is None:
            not_costed[t.name] = f"the {column} column has no cell for it"
            continue
        if name == "scratch_dig":
            factors[name] = cost_factor(name, t.cell, column)
            continue
        k = _CONVERT.get((t.unit, row.unit))
        if k is None:
            not_costed[t.name] = f"given in {t.unit}, the cell in {row.unit}: no conversion without more data"
            continue
        factors[name] = cost_factor(name, t.limit(end) * k, column)
    if material is not None:
        factors["material"] = material_factor(material, material_override)
    if not factors:
        raise ManufacturingError(f"{tset.name}: nothing in it has a cell in the {column} column; "
                                 f"not priced: {not_costed}")
    return _priced(column, factors, not_costed)


@dataclass(frozen=True)
class Capability:
    """What a process holds, or a gauge verifies, as the book gives it.

    Attributes:
        name: Its key.
        what: The process or gauge, and what it holds.
        cell: The words or numbers as printed.
        low, high: The numbers (equal for a single value; None where the book gives words only).
        unit: Their unit.
        source: The book's section.
    """

    name: str
    what: str
    cell: str
    low: Optional[float]
    high: Optional[float]
    unit: str
    source: str


def _cap(name: str, what: str, cell: str, low: Optional[float], high: Optional[float], unit: str,
         section: str) -> Capability:
    return Capability(name, what, cell, low, high, unit, f"{BOOK}, {section}")


#: Process capabilities and gauge limits, by key.
CAPABILITIES: Dict[str, Capability] = {c.name: c for c in (
    _cap("precision_saw_angle", "a precision saw's cut, angular accuracy", "a few arcminutes", None, None,
         "arcmin", "Sawing"),
    _cap("precision_saw_dimension", "a precision saw's cut, dimensional tolerance, at limited depth",
         "a few microns", None, None, "µm", "Sawing"),
    _cap("wax_blocking_angle", "an angle repeated by wax blocking on a machined plate", "1-3 arcmin", 1.0, 3.0,
         "arcmin", "Wedge Tools"),
    _cap("contacting_angle", "an angle repeated by optical contacting on wedged bars", "0.2 arcsec", 0.2, 0.2,
         "arcsec", "Wedge Tools"),
    _cap("protractor", "a protractor verifies a physical angle (angles above ~10 deg)", "~15 arcmin", 15.0, 15.0,
         "arcmin", "Angle Testing with an Autocollimator"),
    _cap("bevel_protractor", "a bevel protractor, with skill", "5 arcmin", 5.0, 5.0, "arcmin",
         "Dimensional and Geometric Measurement"),
    _cap("autocollimator", "an autocollimator's resolution", "30 to 0.05 arcsec", 0.05, 30.0, "arcsec",
         "Angle Testing with an Autocollimator"),
    _cap("interferometric_deviation", "interferometry verifies beam deviation (angles below ~2 arcmin)",
         "~0.1 arcsec", 0.1, 0.1, "arcsec", "Angle Testing with an Autocollimator"),
    _cap("drop_gauge", "a drop gauge compares heights", "~2 µm", 2.0, 2.0, "µm",
         "Angle Testing with an Autocollimator"),
)}


def capability(name: str) -> Capability:
    """The capability ``name``.

    Raises:
        ManufacturingError: an unknown name, with those there are.
    """
    if name not in CAPABILITIES:
        raise ManufacturingError(f"no capability {name!r}; there are: {', '.join(CAPABILITIES)}")
    return CAPABILITIES[name]


def blocking_discontinuity(radius: float, phi_eff: float) -> Dict[str, Any]:
    """Where a spherical face stands against the book's price step in R/φ_eff (~0.87-1.1).

    Below the band a block holds one part, above it three; within it the step falls somewhere.

    Returns:
        ``{"ratio", "band": (0.87, 1.1), "side": "below" | "within" | "above", "source"}``.

    Raises:
        ManufacturingError: a radius or effective diameter that is not positive.
    """
    if not (radius > 0 and phi_eff > 0):
        raise ManufacturingError(f"radius and phi_eff are positive, got {radius!r} and {phi_eff!r}")
    ratio = abs(radius) / phi_eff
    side = "below" if ratio < 0.87 else ("above" if ratio > 1.1 else "within")
    return {"ratio": ratio, "band": (0.87, 1.1), "side": side, "source": f"{BOOK}, Realistic Tolerances (p. 11)"}


__all__: List[str] = ["BOOK", "CAPABILITIES", "COST_FACTORS", "Capability", "CostFactor", "MATERIAL_FACTORS",
                      "SOURCES", "ToleranceCost", "blocking_discontinuity", "capability", "cost_factor",
                      "cost_per_good_part", "cost_row", "material_factor", "relative_cost", "set_cost", "tightening"]
