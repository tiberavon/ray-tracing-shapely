"""
Python-specific module: a molded part's cooling, cycle, process and cost, measured on its outline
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
A part's estimate (`manufacturability`, `C-MFG-02`)
===============================================================================
`estimate_part(part, scale, ...)` chains what the other modules measure and
estimate for a `MoldedPart`: the cooling wall and the wall ratio (geometry),
the process and the cycle band (thermal), the shot weight from the volume and
Table 4.1's specific gravity, and the cost band (Mäkinen's model). Every number
is a band or carries its source; `describe()` starts with the scale.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .cost import CostBand, CostInputs, PartCost, cost_band, cost_inputs, material_price, part_cost
from .geometry import CoolingWall, VolumeMass, cooling_wall, volume_mass, wall_map
from .part import MoldedPart
from .scale import PhysicalScale, require_scale
from .sourced import Constant, ManufacturingError, Override
from .thermal import CycleEstimate, ProcessBand, cycle_estimate, process_band


@dataclass(frozen=True)
class PartEstimate:
    """What moulding a part takes and costs, as bands with their sources."""

    scale: PhysicalScale
    wall: CoolingWall
    wall_ratio: float
    process: ProcessBand
    cycle: CycleEstimate
    mass: VolumeMass
    weight_g: float
    runner_fraction: Constant
    price: Constant
    cost_low: PartCost
    cost_high: PartCost
    band: CostBand
    notes: List[str]

    def describe(self) -> str:
        lines = [
            self.scale.describe(),
            f"cooling wall {self.wall.wall_mm:.3g} mm ({self.wall.note}); wall ratio {self.wall_ratio:.3g}",
            f"process: {self.process.meaning} (by wall: {self.process.by_wall}"
            + (f", moved {self.process.moved_by_ratio} by the wall ratio" if self.process.moved_by_ratio else "") + ")",
            "cycle: " + self.cycle.describe(),
            f"shot {self.weight_g:.3g} g ({self.mass.volume_mm3:.4g} mm³ × {self.mass.specific_gravity['value']} g/cm³"
            f", runner {self.runner_fraction.value:.0%} [{self.runner_fraction.mark}])",
            f"cost: {self.cost_low.total:.3g}–{self.cost_high.total:.3g} €/piece over the cycle band; "
            + self.band.describe(),
        ]
        return "\n".join(lines + [f"note: {n}" for n in self.notes])

    def as_dict(self) -> Dict[str, Any]:
        return {"scale": self.scale.as_dict(), "wall": self.wall.as_dict(), "wall_ratio": self.wall_ratio,
                "process": self.process.as_dict(), "cycle": self.cycle.as_dict(), "mass": self.mass.as_dict(),
                "weight_g": self.weight_g, "runner_fraction": self.runner_fraction.as_dict(),
                "price": self.price.as_dict(), "cost_low": self.cost_low.as_dict(),
                "cost_high": self.cost_high.as_dict(), "band": self.band.as_dict(), "notes": list(self.notes),
                "describe": self.describe()}


NO_RUNNER = Constant("runner_fraction", 0.0, "1", "runner and sprue not included (Mäkinen §8.5.5 says to include "
                                                   "them): give an Override", "assumed")


def estimate_part(part: MoldedPart, scale: PhysicalScale, *, grade: str = "commercial",
                  inputs: Optional[CostInputs] = None, volume: Optional[float] = None,
                  runner_fraction: Optional[Override] = None, price: Optional[Override] = None,
                  generator: Any = None, ranges: Optional[Dict[str, Any]] = None, n: int = 2000) -> PartEstimate:
    """A molded part's cooling wall, process, cycle band, shot weight and cost band.

    Args:
        part: The `MoldedPart` (its material gives the thermal blocks, the specific gravity and the
            price).
        scale: mm per design unit; required.
        grade: ``"commercial"`` or ``"precision"`` (`cycle_estimate`).
        inputs: The cost inputs; Table 8.1's by default (assumed).
        volume: The production volume, for tooling and batches; None for a mould used up.
        runner_fraction: The runner and sprue's share of the part's weight, an `Override` ("1"); by
            default none, and noted.
        price: The material's price, an `Override` in €/kg, where Mäkinen gives none.
        generator: How the section makes the solid, if not declared on the element.
        ranges: Input ranges for the cost band (`cost_band`).
        n: Draws in the cost band.
    """
    if not isinstance(part, MoldedPart):
        raise ManufacturingError("estimate_part needs a MoldedPart: the material sets the cooling, the mass and the "
                                 "price")
    scale = require_scale(scale, what="estimate_part")
    notes: List[str] = []
    wall = cooling_wall(part, scale, generator=generator)
    ratio = wall_map(part, scale).ratio
    proc = process_band(wall, ratio)
    cycle = cycle_estimate(wall, part.material, grade)
    mass = volume_mass(part, scale, generator=generator)
    if runner_fraction is None:
        runner = NO_RUNNER
        notes.append("the weight has no runner or sprue: the material cost is a lower bound")
    else:
        if runner_fraction.unit != "1":
            raise ManufacturingError(f"runner_fraction is a share ('1'), got {runner_fraction.unit!r}")
        runner = Constant("runner_fraction", float(runner_fraction.value), "1", runner_fraction.source, "override")
    weight = mass.mass_g * (1.0 + runner.value)
    p = material_price(part.material, price)
    c = inputs if inputs is not None else cost_inputs()
    low = part_cost(cycle.cycle.low, weight, p, c, volume)
    high = part_cost(cycle.cycle.high, weight, p, c, volume)
    band = cost_band((cycle.cycle.low, cycle.cycle.high), weight, p, c, ranges=ranges, volume=volume, n=n)
    if all(v.mark == "assumed" for v in c.values.values()):
        notes.append("every process input is Mäkinen's generic Table 8.1 value (2010 €): a moulder's quote replaces "
                     "them")
    return PartEstimate(scale, wall, ratio, proc, cycle, mass, weight, runner, p, low, high, band, notes)


__all__ = ["NO_RUNNER", "PartEstimate", "estimate_part"]
