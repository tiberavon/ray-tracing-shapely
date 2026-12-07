"""
Python-specific module: a molded part's manufacturability report, its scale on the first line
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
The report (`manufacturability`, `C-MFG-02`, `C-MFG-16`)
===============================================================================
`manufacturability_report(part, scale, ...)` measures the part once
(`rules.measure`), runs the rules on it (`rules.dfm_check`) and estimates its
cycle and cost (`estimate.estimate_part`). The report says first at what
scale it was measured, then what moulding it takes and costs, then what the
rules found, critical first, and which rules were not checked and why.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Sequence

from .cost import CostInputs
from .estimate import PartEstimate, estimate_part
from .part import MoldedPart
from .rules import DfmResult, Measures, dfm_check, measure
from .scale import PhysicalScale
from .sourced import Override


@dataclass(frozen=True)
class ManufacturabilityReport:
    """What moulding the part takes and costs, and what the rules found."""

    estimate: PartEstimate
    measures: Measures
    dfm: DfmResult

    def describe(self) -> str:
        return self.estimate.describe() + "\n" + self.dfm.describe()

    def as_dict(self) -> Dict[str, Any]:
        return {"estimate": self.estimate.as_dict(), "measures": self.measures.as_dict(), "dfm": self.dfm.as_dict(),
                "describe": self.describe()}


def manufacturability_report(part: MoldedPart, scale: PhysicalScale, *, gate_at: Optional[Sequence[float]] = None,
                             pull: Optional[Sequence[float]] = None, clear_aperture: Any = None,
                             grade: str = "commercial", volume: Optional[float] = None,
                             inputs: Optional[CostInputs] = None, thresholds: Optional[Mapping[str, Override]] = None,
                             runner_fraction: Optional[Override] = None, price: Optional[Override] = None,
                             generator: Any = None, n: int = 2000, tolerance: Any = None,
                             stray: Any = None) -> ManufacturabilityReport:
    """Measure a molded part, run the rules, estimate its cycle and cost.

    Args:
        part: The `MoldedPart`.
        scale: mm per design unit; required.
        gate_at: Where the gate is (the gate and flow rules need it).
        pull: The pull direction; by default a revolved part's axis.
        clear_aperture: A traced `analysis.clear_aperture.ClearAperture` (the edge-break and
            clear-aperture rules need it).
        grade: ``"commercial"`` or ``"precision"``.
        volume: Parts a year: the machine hours, and the volume the tooling is spread over.
        inputs: Mäkinen's cost inputs; Table 8.1's by default.
        thresholds: {rule id: Override} for the moulder's numbers.
        runner_fraction, price: As `estimate_part`.
        generator: How the section makes the solid, if not declared on the element.
        n: Draws in the cost band.
        tolerance: A tolerance sensitivity (`analysis.tolerance_mc.tolerance_sensitivity`): the
            ``SPEC_TOO_TIGHT`` rule needs it.
        stray: A stray-light scan (`analysis.stray.stray_scan`): the ``FLANGE_TIR`` rule needs it.
    """
    cavities = None if inputs is None else inputs["cavities"]
    m = measure(part, scale, gate_at=gate_at, pull=pull, clear_aperture=clear_aperture, grade=grade, volume=volume,
                cavities=cavities, generator=generator, tolerance=tolerance, stray=stray)
    est = estimate_part(part, scale, grade=grade, inputs=inputs, volume=volume, runner_fraction=runner_fraction,
                        price=price, generator=generator, n=n)
    return ManufacturabilityReport(est, m, dfm_check(m, thresholds=thresholds))


__all__ = ["ManufacturabilityReport", "manufacturability_report"]
