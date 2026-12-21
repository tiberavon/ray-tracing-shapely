"""
Python-specific module: prism_tolerances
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
PRISM TOLERANCES -- a glass prism's tolerances, each priced and given a process
===============================================================================
A prism is specified by what Williamson's *Specifications Checklist* lists
(*Field Guide to Optical Fabrication*, SPIE FG20, 2011): its angles and
pyramidal error, its dimensions, each optical face's power, irregularity and
scratch-dig, its bevels, and here its groove. Each entry of a
`PrismToleranceSet` names its faces and its kind, and the kind decides:

- **its price**, a cell of Williamson's cost table (`tolerance_cost`):
  power, irregularity and scratch-dig have their own cells (cited). The
  table is a lens's: a prism's angle and pyramidal error are priced as a
  lens's wedge (an angle between two faces, set by blocking), and a
  dimension as a lens's diameter; both are marked ``"assumed"``. A bevel and
  a groove have no cell and are listed as not priced.
- **once per kind**: the table prices a part's specification, and a prism's
  faces of one kind are priced at the tightest of them (assumed).
- **what holds it** and **what verifies it** (`CAPABILITIES`): an angle of
  3 arcmin or more is wax blocking's, from 1 to 3 at its edge, below 1
  optical contacting's (to 0.2 arcsec); the coarsest gauge whose limit is
  within the tolerance verifies it (protractor 15 arcmin, bevel protractor 5,
  autocollimator to 0.05 arcsec; drop gauge 2 µm). A precision saw holds "a
  few arcmin" and "a few µm": words, so a sawn dimension or groove is left to
  the reader to compare.

**No grade.** Neither book gives a prism's tolerances by grade.
`refractometer_prism_tolerances` builds the critical-ray refractometer
prism's set from values passed in; its defaults are **chosen for the
example**, marked so, and are not a supplier's.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from ..manufacturing.sourced import Constant, ManufacturingError, Override
from .tolerance_cost import BOOK, CAPABILITIES, ToleranceCost, _priced, cost_factor, material_factor

#: Each kind: (the cost table's row or None, the mark of that mapping, why).
KINDS: Dict[str, Tuple[Optional[str], str, str]] = {
    "angle": ("wedge", "assumed", "a prism's angle priced as a lens's wedge: both an angle between two faces, set "
                                  "by blocking"),
    "pyramidal": ("wedge", "assumed", "pyramidal error priced as a lens's wedge: an angle error set by blocking"),
    "dimension": ("diameter", "assumed", "a prism's dimension priced as a lens's diameter: both an outer size"),
    "power": ("power", "cited", "the table's own row"),
    "irregularity": ("irregularity", "cited", "the table's own row"),
    "scratch_dig": ("scratch_dig", "cited", "the table's own row"),
    "chamfer": (None, "", "the table has no cell for a bevel"),
    "groove": (None, "", "the table has no cell for a groove"),
}

#: The unit each kind is given in.
UNITS: Dict[str, str] = {"angle": "arcmin", "pyramidal": "arcmin", "dimension": "µm", "power": "fringes",
                         "irregularity": "fringes", "scratch_dig": "S-D", "chamfer": "mm", "groove": "µm"}

CHOSEN = "chosen for the example (no book gives a prism's tolerances by grade)"


@dataclass(frozen=True)
class PrismTolerance:
    """One entry: a tolerance on some faces, of a kind, with where its value comes from.

    Attributes:
        name: Its key (``angle_ME``, ``power_M``, ...).
        label: What it is, in words.
        kind: One of `KINDS`.
        value: The tolerance (±, in the kind's unit; scratch-dig as "60-40").
        faces: The faces it applies to, by label.
        source: Where the value comes from.
    """

    name: str
    label: str
    kind: str
    value: Any
    faces: Tuple[str, ...]
    source: str

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ManufacturingError(f"{self.name}: kind {self.kind!r} is not one of {', '.join(KINDS)}")

    @property
    def unit(self) -> str:
        return UNITS[self.kind]

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "label": self.label, "kind": self.kind, "value": self.value,
                "unit": self.unit, "faces": list(self.faces), "source": self.source}


@dataclass(frozen=True)
class PrismToleranceSet:
    """A prism's tolerances, by entry."""

    name: str
    entries: Tuple[PrismTolerance, ...]

    def get(self, name: str) -> PrismTolerance:
        for t in self.entries:
            if t.name == name:
                return t
        raise ManufacturingError(f"{self.name}: no entry {name!r}; there are {', '.join(t.name for t in self.entries)}")

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "entries": [t.as_dict() for t in self.entries]}


def refractometer_prism_tolerances(angle: float = 3.0, pyramidal: float = 3.0, dimension: float = 50.0,
                                   power_m: float = 1.0, irregularity_m: float = 0.25, power: float = 2.0,
                                   irregularity: float = 0.5, scratch_dig_m: str = "40-20",
                                   scratch_dig: str = "60-40", chamfer: float = 0.1, groove: float = 20.0,
                                   source: str = CHOSEN) -> PrismToleranceSet:
    """The critical-ray refractometer prism's tolerance set (faces B, X, M, E and a groove in B).

    M carries the sample and the critical-angle boundary, so its flatness and surface quality are the tightest;
    E and X refract; B is ground. The defaults are chosen for the example.

    Args:
        angle: The angles M-E and M-X, ± arcmin.
        pyramidal: The pyramidal error of E and X against M, arcmin.
        dimension: The prism's lengths and height, ± µm.
        power_m, irregularity_m: M's flatness, fringes.
        power, irregularity: E's and X's flatness, fringes.
        scratch_dig_m, scratch_dig: M's and E's and X's surface quality.
        chamfer: The bevels' width, ± mm.
        groove: The groove's width, depth and place, ± µm.
        source: Where the values come from.
    """
    def e(name: str, label: str, kind: str, value: Any, faces: Tuple[str, ...]) -> PrismTolerance:
        return PrismTolerance(name, label, kind, value, faces, source)

    return PrismToleranceSet("refractometer_prism", (
        e("angle_ME", "the angle between M and E", "angle", angle, ("M", "E")),
        e("angle_MX", "the angle between M and X", "angle", angle, ("M", "X")),
        e("pyramidal_EX", "E's and X's pyramidal error against M", "pyramidal", pyramidal, ("E", "X")),
        e("dimensions", "the prism's lengths and height", "dimension", dimension, ("B", "X", "M", "E")),
        e("power_M", "M's power", "power", power_m, ("M",)),
        e("irregularity_M", "M's irregularity", "irregularity", irregularity_m, ("M",)),
        e("power_EX", "E's and X's power", "power", power, ("E", "X")),
        e("irregularity_EX", "E's and X's irregularity", "irregularity", irregularity, ("E", "X")),
        e("scratch_dig_M", "M's surface quality", "scratch_dig", scratch_dig_m, ("M",)),
        e("scratch_dig_EX", "E's and X's surface quality", "scratch_dig", scratch_dig, ("E", "X")),
        e("chamfers", "the bevels' width", "chamfer", chamfer, ("B", "X", "M", "E")),
        e("groove", "the groove's width, depth and place", "groove", groove, ("B",)),
    ))


def _holds_angle(tol: float) -> Dict[str, Any]:
    wax, contact = CAPABILITIES["wax_blocking_angle"], CAPABILITIES["contacting_angle"]
    if tol >= wax.high:
        held = ("wax_blocking_angle", "holds")
    elif tol >= wax.low:
        held = ("wax_blocking_angle", "at the edge (1-3 arcmin)")
    elif tol >= contact.low / 60.0:
        held = ("contacting_angle", "holds")
    else:
        held = (None, "nothing listed holds it")
    gauge = None
    for name in ("protractor", "bevel_protractor"):
        if tol >= CAPABILITIES[name].low:
            gauge = name
            break
    if gauge is None and tol >= CAPABILITIES["autocollimator"].low / 60.0:
        gauge = "autocollimator"
    return {"held_by": held[0], "status": held[1], "verified_by": gauge}


def process_for(t: PrismTolerance) -> Dict[str, Any]:
    """What holds an entry and what verifies it, from `CAPABILITIES` (None where the book lists nothing)."""
    if t.kind in ("angle", "pyramidal"):
        return _holds_angle(float(t.value))
    if t.kind in ("dimension", "groove"):
        return {"held_by": "precision_saw_dimension", "status": "words only: \"a few microns\"",
                "verified_by": "drop_gauge" if float(t.value) >= CAPABILITIES["drop_gauge"].low else None}
    return {"held_by": None, "status": "the book lists no capability for it", "verified_by": None}


@dataclass(frozen=True)
class PrismCost:
    """A prism's tolerances priced: the table's total, each entry's factor and process, and what is not priced.

    Attributes:
        cost: The `ToleranceCost` over the table's rows (each at the tightest entry of its kind).
        entries: By entry: its factor, its row, the mapping's mark and why, and its process.
    """

    cost: ToleranceCost
    entries: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {"cost": self.cost.as_dict(), "entries": self.entries}


def price_prism(tset: PrismToleranceSet, *, material: Optional[str] = None,
                material_override: Optional[Override] = None) -> PrismCost:
    """A prism's tolerance set priced in Willey and Durham's column, each kind at its tightest entry.

    Raises:
        ManufacturingError: a value the table refuses, or a material it does not list without an override.
    """
    column = "willey_durham"
    entries: Dict[str, Dict[str, Any]] = {}
    tightest: Dict[str, Tuple[str, Constant]] = {}
    not_costed: Dict[str, str] = {}
    for t in tset.entries:
        row, mark, why = KINDS[t.kind]
        info: Dict[str, Any] = {"row": row, "why": why, **process_for(t)}
        if row is None:
            not_costed[t.name] = why
            info.update(factor=None, mark=None)
        else:
            c = cost_factor(row, t.value, column)
            info.update(factor=c.value, mark=mark)
            if row not in tightest or c.value > tightest[row][1].value:
                tightest[row] = (t.name, c)
        entries[t.name] = info
    factors: Dict[str, Constant] = {}
    for row, (name, c) in tightest.items():
        assumed = any(KINDS[t.kind][0] == row and KINDS[t.kind][1] == "assumed" for t in tset.entries)
        factors[row] = Constant(row, c.value, "×", f"{c.source}; priced at {name}, the tightest of its kind"
                                + ("; the row stands in for a prism's (assumed)" if assumed else ""),
                                "assumed" if assumed else c.mark)
    if material is not None or material_override is not None:
        factors["material"] = material_factor(material or "given", material_override)
    if not factors:
        raise ManufacturingError(f"{tset.name}: nothing in it has a cell in {BOOK}'s table")
    return PrismCost(_priced(column, factors, not_costed), entries)


__all__: List[str] = ["CHOSEN", "KINDS", "PrismCost", "PrismTolerance", "PrismToleranceSet", "UNITS",
                      "price_prism", "process_for", "refractometer_prism_tolerances"]
