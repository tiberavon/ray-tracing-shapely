"""
Python-specific module: a what-if from numbers, before any optic exists, with the calculator's call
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
Assessment from numbers (`manufacturability`, `C-MFG-11`)
===============================================================================
`assess_from_numbers` takes the call of the moulding calculator this
component replaces (`sms_optics_mfg.full_assessment`: the optic's type, its
diameter, centre and edge thickness, the material, the annual volume, the
region, whether it is mirror-coated, the temperatures), and answers with this
component's models, labelled ``source="numbers"``:
- the cooling and cycle band (`cycle_estimate`) at the given centre
  thickness. A designed part's cooling wall is measured (an RXI's is a ring,
  off the axis); from numbers the thickness given is all there is;
- the process by that wall, moved by the centre-to-edge ratio;
- the rules that numbers can feed (`rules.dfm_check`); the others are listed
  as not checked;
- Mäkinen's cost, the weight a disc of the diameter and the mean thickness
  [assumed].

What the calculator did and this does not: a moldability class from the
diameter-to-thickness ratio alone (the process follows the wall); a cost
linear in the diameter, with regional tooling tables (no source: the region
is accepted and noted); a material without thermal data taken as PMMA (it is
refused here, and reported); the flange-TIR flag on every RX and RXI (a
stray-light trace decides it); the mirror-masking flag on an RXI without a
mirror.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Dict, List, Optional

from .cost import CostBand, CostInputs, PartCost, cost_band, cost_inputs, material_price, part_cost
from .materials import MoldingMaterial, ThermalBlock
from .materials import material as lookup
from .rules import DfmResult, Measures, MirrorJunction, dfm_check
from .sourced import Constant, ManufacturingError
from .thermal import CycleEstimate, ProcessBand, cycle_estimate, process_band

OPTIC_TYPES = ("RR", "RX", "RXI")


@dataclass(frozen=True)
class NumbersAssessment:
    """An assessment from numbers: the cycle band, the process, the rules and the cost."""

    source: str
    given: Dict[str, Any]
    material: MoldingMaterial
    cycle: Optional[CycleEstimate]
    process: ProcessBand
    dfm: DfmResult
    weight_g: float
    cost_low: Optional[PartCost]
    cost_high: Optional[PartCost]
    band: Optional[CostBand]
    notes: List[str]

    @property
    def flags(self) -> List[str]:
        """The findings' rule ids, critical first."""
        return [f.rule for f in self.dfm.findings]

    def describe(self) -> str:
        g = self.given
        lines = [f"from numbers: {g['optic_type']} {g['od_mm']:g} mm, centre {g['centre_thickness_mm']:g} mm, edge "
                 f"{g['edge_thickness_mm']:g} mm, {self.material.key}, {g['annual_volume']:,} a year"]
        lines.append("cycle: " + (self.cycle.describe() if self.cycle else "not estimated"))
        lines.append(f"process: {self.process.meaning} (by wall: {self.process.by_wall}"
                     + (f", moved {self.process.moved_by_ratio} by the centre/edge ratio"
                        if self.process.moved_by_ratio else "") + ")")
        if self.cost_low is not None:
            lines.append(f"cost: {self.cost_low.total:.3g}–{self.cost_high.total:.3g} €/piece over the cycle band "
                         f"({self.weight_g:.3g} g); " + self.band.describe())
        lines.append(self.dfm.describe())
        return "\n".join(lines + [f"note: {n}" for n in self.notes])

    def as_dict(self) -> Dict[str, Any]:
        return {"source": self.source, "given": dict(self.given), "material": self.material.key,
                "cycle": None if self.cycle is None else self.cycle.as_dict(), "process": self.process.as_dict(),
                "dfm": self.dfm.as_dict(), "flags": self.flags, "weight_g": self.weight_g,
                "cost_low": None if self.cost_low is None else self.cost_low.as_dict(),
                "cost_high": None if self.cost_high is None else self.cost_high.as_dict(),
                "band": None if self.band is None else self.band.as_dict(), "notes": list(self.notes),
                "describe": self.describe()}


def _optic_type(optic_type: Any) -> str:
    name = getattr(optic_type, "name", optic_type)
    if not isinstance(name, str) or name.upper() not in OPTIC_TYPES:
        raise ManufacturingError(f"optic_type is one of {', '.join(OPTIC_TYPES)}, got {optic_type!r}")
    return name.upper()


def _positive(value: Any, name: str) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise ManufacturingError(f"{name} must be a number, got {value!r}") from None
    if not (math.isfinite(x) and x > 0):
        raise ManufacturingError(f"{name} must be positive, got {value!r}")
    return x


def assess_from_numbers(optic_type: Any, od_mm: float, centre_thickness_mm: float, edge_thickness_mm: float,
                        material_key: str, annual_volume: int = 10_000, region: Any = None,
                        mirror_coated: bool = True, T_melt_C: Optional[float] = None,
                        T_mould_C: Optional[float] = None, T_eject_C: Optional[float] = None, *,
                        grade: str = "commercial", inputs: Optional[CostInputs] = None,
                        n: int = 1000) -> NumbersAssessment:
    """A what-if before any optic exists, with the calculator's call (its ``full_assessment``).

    Args:
        optic_type: ``"RR"``, ``"RX"`` or ``"RXI"`` (or the calculator's enum).
        od_mm: The diameter.
        centre_thickness_mm: The thickest wall (taken as the cooling wall).
        edge_thickness_mm: The edge, where the gate is.
        material_key: A Table 4.1 key, any case (``"pmma"``).
        annual_volume: Parts a year: the machine hours and the cost's volume.
        region: Accepted for the call, not used: regional factors have no source.
        mirror_coated: Whether an RXI has its central mirror (the masking rule).
        T_melt_C, T_mould_C, T_eject_C: The temperatures, replacing the material's assumed ones (the
            result's block is then marked ``override``).
        grade: For the cycle band.
        inputs: Mäkinen's cost inputs (Table 8.1's by default).
        n: Draws in the cost band.

    Raises:
        ManufacturingError: A bad number, an unknown optic type or material, an edge thicker than the
            centre.
    """
    kind = _optic_type(optic_type)
    od, centre, edge = (_positive(od_mm, "od_mm"), _positive(centre_thickness_mm, "centre_thickness_mm"),
                        _positive(edge_thickness_mm, "edge_thickness_mm"))
    if edge > centre:
        raise ManufacturingError(f"the edge ({edge:g} mm) is thicker than the centre ({centre:g} mm): give the "
                                 "thickest wall as centre_thickness_mm")
    volume = _positive(annual_volume, "annual_volume")
    mat = lookup(str(material_key).upper())
    notes = ["from numbers: the cooling wall is the centre thickness given (a designed part's is measured, and an "
             "RXI's is a ring off the axis)"]
    temps = {"melt_C": T_melt_C, "mould_C": T_mould_C, "eject_C": T_eject_C}
    if any(v is not None for v in temps.values()):
        if mat.thermal is None:
            notes.append(f"{mat.key}: temperatures given, but no diffusivity to go with them: no cycle")
        else:
            block = replace(mat.thermal, **{k: float(v) for k, v in temps.items() if v is not None},
                            source=f"{mat.thermal.source}; temperatures: the caller's", mark="override")
            mat = mat.with_thermal(ThermalBlock(block.alpha_mm2_s, block.melt_C, block.mould_C, block.eject_C,
                                                block.source, "override"))
    if region is not None:
        notes.append(f"region {getattr(region, 'name', region)!r} not used: regional cost factors have no source; "
                     "a moulder's quote replaces the cost inputs")
    try:
        cyc: Optional[CycleEstimate] = cycle_estimate(centre, mat, grade)
    except ManufacturingError as exc:
        cyc = None
        notes.append(f"no cycle band: {exc}")
    ratio = centre / edge
    proc = process_band(centre, ratio)
    junctions = [MirrorJunction("the central mirror", "the top", (0.0, 0.0), 0.0)] \
        if kind == "RXI" and mirror_coated else []
    if junctions:
        notes.append("RXI_MIRROR_MASKING from numbers: no geometry to find a step at the mirror's edge")
    m = Measures("numbers", f"{kind} {od:g} mm ({mat.key})", material=mat, wall_mm=centre, wall_ratio=ratio,
                 gate_edge_mm=edge, cycle=cyc, process=proc, mirror_junctions=junctions, diameter_mm=od,
                 thickness_mm=centre, generator="revolve", volume=volume)
    dfm = dfm_check(m)
    sg = mat.constant("specific_gravity").value
    weight = math.pi / 4.0 * od ** 2 * (centre + edge) / 2.0 / 1000.0 * float(sg)
    notes.append(f"weight {weight:.3g} g: a disc of {od:g} mm and the mean thickness [assumed]")
    low = high = band = None
    if cyc is not None:
        try:
            price: Constant = material_price(mat)
        except ManufacturingError as exc:
            notes.append(f"no cost: {exc}")
        else:
            c = inputs if inputs is not None else cost_inputs()
            low = part_cost(cyc.cycle.low, weight, price, c, volume)
            high = part_cost(cyc.cycle.high, weight, price, c, volume)
            band = cost_band((cyc.cycle.low, cyc.cycle.high), weight, price, c, volume=volume, n=n)
    else:
        notes.append("no cost: it needs the cycle")
    given = {"optic_type": kind, "od_mm": od, "centre_thickness_mm": centre, "edge_thickness_mm": edge,
             "material_key": str(material_key), "annual_volume": int(volume), "mirror_coated": bool(mirror_coated),
             "region": None if region is None else str(getattr(region, "name", region))}
    return NumbersAssessment("numbers", given, mat, cyc, proc, dfm, weight, low, high, band, notes)


#: The calculator's three demonstration cases (its ``__main__``).
DEMO_CASES: Dict[str, Dict[str, Any]] = {
    "25 mm RXI, PMMA": dict(optic_type="RXI", od_mm=25.0, centre_thickness_mm=7.0, edge_thickness_mm=2.0,
                            material_key="pmma", annual_volume=10_000, region="EU", mirror_coated=True),
    "50 mm RXI, COP": dict(optic_type="RXI", od_mm=50.0, centre_thickness_mm=14.0, edge_thickness_mm=3.0,
                           material_key="cop", annual_volume=10_000, region="MIXED", mirror_coated=False),
    "15 mm RR, PMMA": dict(optic_type="RR", od_mm=15.0, centre_thickness_mm=2.5, edge_thickness_mm=1.2,
                           material_key="pmma", annual_volume=50_000, region="CN", mirror_coated=False),
}


__all__ = ["DEMO_CASES", "OPTIC_TYPES", "NumbersAssessment", "assess_from_numbers"]
