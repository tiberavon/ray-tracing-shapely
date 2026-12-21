"""
Python-specific package: glass_working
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
The steps that work a glass into a part (stream 43)
===============================================================================
A designed glass is drawn as the optics want it; a real part is sawn, ground,
polished, chamfered and milled. Each step here takes a glass and gives the
glass the step leaves, its new faces labelled and finished, kept as a recipe
(the glass it was made from and the steps), so a scene file and a block hold
it and rebuild it.

- `milling`: a groove milled into a flat face (`MilledGlass`, `groove_profile`).
- `tolerance_cost`: what a glass part's tolerances cost, each as a factor on its base cost, and what each
  process holds (Williamson's *Field Guide to Optical Fabrication*).
- `edge_chipping`: the load that chips a glass edge and how far a chip reaches, by the edge's toughness, its
  angle and a chamfer (Suratwala's *Materials Science and Technology of Optical Fabrication*).
- `prism_tolerances`: a prism's tolerances (the refractometer prism's set), each priced on Williamson's table and
  given the process that holds it and the gauge that verifies it.
- `polishing_time`: the hours to polish a face, by Preston's equation (Suratwala's coefficients) and the depth
  the last grind leaves (Williamson's rule).
===============================================================================
"""
from .edge_chipping import (EDGE_TOUGHNESS, EdgeChip, chamfered_edges, edge_chip, edge_toughness,
                            estimated_edge_toughness, relative_edge_toughness)
from .milling import GrooveError, MilledGlass, groove_profile
from .polishing_time import PolishingTime, polishing_time, preston_coefficient, removal_depth, removal_rate
from .prism_tolerances import (PrismCost, PrismTolerance, PrismToleranceSet, price_prism, process_for,
                               refractometer_prism_tolerances)
from .tolerance_cost import (CAPABILITIES, COST_FACTORS, MATERIAL_FACTORS, ToleranceCost, capability, cost_factor,
                             cost_per_good_part, material_factor, relative_cost, set_cost, tightening)

__all__ = ["CAPABILITIES", "COST_FACTORS", "EDGE_TOUGHNESS", "EdgeChip", "GrooveError", "MATERIAL_FACTORS", "MilledGlass", "PolishingTime",
           "PrismCost", "PrismTolerance", "PrismToleranceSet", "ToleranceCost",
           "capability", "chamfered_edges", "cost_factor", "cost_per_good_part", "edge_chip", "edge_toughness",
           "estimated_edge_toughness", "groove_profile", "material_factor", "polishing_time",
           "preston_coefficient", "price_prism", "process_for", "refractometer_prism_tolerances", "removal_depth",
           "removal_rate", "relative_cost", "relative_edge_toughness",
           "set_cost", "tightening"]
