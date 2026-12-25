"""
Python-specific package: manufacturing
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

Whether a design can be moulded, measured on the design (Schaub et al.,
Molded Optics: Design and Manufacture). This package needs no trace: what
needs one is in ``analysis``.

Modules:
- sourced: `Constant` (a number with its unit, source and mark),
  `Override`, `ManufacturingError`.
- materials: Schaub Table 4.1 cell by cell (`MATERIALS`, `material`), n_d and
  V_d from the glass code, Cauchy coefficients, thermal blocks (assumed),
  the index shift of moulded glass.
- tolerances: Schaub Table 4.2 (`MOLDED_STANDARD`) and Table 5.5
  (`MOLDED_GLASS`), Pfeffer's Table 2.3 grades (`PLASTIC_GRADES`), Mäkinen's
  Table 8.5 sets (`MOULDED_PRISM_SETS`), each entry with its perturbation
  modes; the distributions and `draw`.
- perturb: a glass's faces (`faces_of`) perturbed as its tolerances say
  (`perturb`), and a tolerance set as the axes a Monte Carlo draws
  (`tolerance_axes`).
- process: process and environment errors as a new glass (`apply_process`):
  `shrink`, `water_uptake`, `temperature_change`, `molded_glass_index`,
  `sink`, `sink_at_cooling_wall`; mould compensation (`insert_correction`,
  `scan_to_design`).
- scatter: a face's scatter and coatings (Schaub §3.4.2, §3.5.6): `tis`,
  `harvey_b0`, `harvey_bsdf`, `abg_from_harvey`, the AR transmissions.
- part: `MoldedPart`, a designed element and its material, their indices
  checked to agree.
- scale: `PhysicalScale`, mm per design unit, derived from a length of the
  scene (`characteristic_lengths`, `scale_from_source`, `scale_from_target`,
  `scale_from_distance`, `scale_from`, `scale_from_scene`); pint is imported
  only when a scale is made.
- geometry: measures of the outline, each with a scale and refusing an
  invalid outline: `cooling_wall`, `wall_map`, `volume_mass`, `planarity`,
  `demould`, `gate_edge`, `flow_path_min_wall`.
- thermal: `slab_cooling` (Mäkinen eq. 8.2), the thermal blocks (assumed,
  and fitted to Mäkinen's cooling times), `cycle_estimate` (a band: fixed
  time, cooling, Schaub's precision floor), `process_band`,
  `layered_cooling`, `CYCLE_DATA`.
- cost: Mäkinen's cost model (eq. 8.1, 8.4-8.9), every input a `Constant`:
  `cost_inputs`, `part_cost`, `module_cost`, `capacity`, `compare`,
  `cost_sensitivity`, `cost_band`, `material_price`, `yield_costs` (a
  tolerance yield into the moulding cost).
- estimate: `estimate_part`, a molded part's wall, process, cycle, shot and
  cost, chained.
- rules: the design-for-moulding rules as data (`RULES`), each with its
  source, threshold and mark; `measure` (every measure they read, on a
  design), `dfm_check`.
- report: `manufacturability_report`, the estimate and the rules' findings.
- drawing_spec: the part drawing as data: `PartDrawingSpec` and
  drawing.json, each face's `Prescription`, `Sourced` tolerances, the
  `MaterialCallout`, `validate_drawing`, `read_drawing`, `DRAWING_SCHEMA`
  (C-DRW-02, -03, -05, -06, -08).
- review_sheet: the discussion drawing for moulders, from a drawing spec
  (`review_sheet.review_sheet`, called through the module: section, surface table, tolerance grades, the
  design-for-moulding review, the part in 3D), `surface_table`,
  `render_table_svg` (C-DRW-04); matplotlib imported when a sheet is drawn.
- read_back: `read_back`, the part a toolmaker would cut from drawing.json,
  face by face from its prescriptions, measured against the design and
  ready to trace beside it (C-DRW-07).
- shell: a mirror made a moulded part (`reflector_shell`, `ReflectorShell`): a
  plastic shell behind its curve, measured and costed as any part with one
  metallisation, its reflectance (`REFLECTANCE`) the trace's (C-MFG-20).
- compat: `assess_from_numbers`, a what-if from numbers before any optic
  exists, with the moulding calculator's call.
"""

from .materials import (MATERIALS, MOLDED_GLASS_SHIFT, TABLE_4_1, MoldingMaterial, Range, ThermalBlock,
                        as_molded_glass, list_materials, material, parse_glass_code)
from .compat import DEMO_CASES, NumbersAssessment, assess_from_numbers
from .cost import (HYBRID_LENSES_2010, INPUTS, MACROLENS_2010, MATERIAL_PRICE, TABLE_8_2, TABLE_8_3, CostBand, CostInputs, Moulding, PartCost, capacity,
                   cavity_crossovers, coating_cost, compare, cost_band, DRYING_TABLE, Drying, drying, cost_inputs, cost_sensitivity, machines_for,
                   makinen_part, material_price, module_cost, moulding_cost, part_cost, tooling_breakdown,
                   tooling_cost, YieldCost, yield_costs, yield_from_samples)
from .drawing_spec import (DRAWING_SCHEMA, DrawingError, MaterialCallout, PartDrawingSpec, PartInfo, Prescription,
                           Sourced, SurfaceCallout, freeform_profile, optical_spans, read_drawing,
                           validate_drawing)
from .estimate import PartEstimate, estimate_part
from .read_back import ReadBack, read_back
from .shell import REFLECTANCE, ReflectorShell, curve_points, reflector_shell
from .review_sheet import render_table_svg, surface_table
from .geometry import (CoolingWall, Demould, FaceDraft, FacePlanarity, FlowPath, GateEdge, VolumeMass, WallMap,
                       cooling_wall, demould, flow_path_min_wall, gate_edge, outline_polygon, planarity, volume_mass,
                       wall_map)
from .part import MoldedPart, index_at_d
from .report import ManufacturabilityReport, manufacturability_report
from .rules import RULES, DfmResult, Feature, Finding, Measures, MirrorJunction, Rule, dfm_check, measure
from .scale import (AGREEMENT, DesignLength, PhysicalScale, ScaleOrigin, characteristic_lengths, physical_mm,
                    require_scale, scale_from, scale_from_distance, scale_from_length, scale_from_scene,
                    scale_from_source, scale_from_target, supported_elements)
from .sourced import Constant, ManufacturingError, Override
from .thermal import (CYCLE_DATA, FITTED_THERMAL, FIXED_TIME_S, PROCESS_BANDS, Band, CycleEstimate, ProcessBand,
                      cooling_band, cooling_estimate, cycle_estimate, cycle_from_cooling, fit_diffusivity, layered_cooling, process_band, slab_cooling,
                      thermal_blocks)
from .scatter import (AR_TRANSMISSION, HARVEY_L_TYPICAL, ROUGHNESS_RANGE_A, UNCOATED_TRANSMISSION, AbgConversion,
                      abg_bsdf, abg_from_harvey, harvey_b0, harvey_bsdf, harvey_tis, tis)
from .process import (EXPANSION_COEFFICIENT, PROCESS_MODES, SHRINK_TYPICAL, SWELLING_COEFFICIENT, InsertCorrection,
                      ProcessError, ProcessStep, apply_process, face_points, insert_correction, molded_glass_index, scan_to_design,
                      shrink, sink, sink_at_cooling_wall, temperature_change, water_uptake)
from .perturb import (NOT_TRACED, TRACED_MODES, Face, Perturbation, ToleranceAxis, faces_of, perturb, profile_of,
                      tolerance_axes)
from .tolerances import (DISTRIBUTIONS, FABRICATION_GRADES, GLASS_LENS_GRADES, MODES, MOLDED_GLASS, MOLDED_STANDARD, MOULDED_PRISM_SETS, PLASTIC_GRADES,
                         RECOMMENDED_DISTRIBUTIONS, Tolerance, ToleranceSet, draw, tolerance_set, tolerance_set_names)

__all__ = ["DRAWING_SCHEMA", "DrawingError", "MaterialCallout", "PartDrawingSpec", "PartInfo", "Prescription",
           "Sourced", "SurfaceCallout", "freeform_profile", "optical_spans", "read_drawing", "validate_drawing",
           "render_table_svg", "ReadBack", "read_back", "REFLECTANCE", "ReflectorShell", "curve_points",
           "reflector_shell",
           "surface_table",
           "DEMO_CASES", "RULES", "DfmResult", "Feature", "Finding", "ManufacturabilityReport", "Measures",
           "MirrorJunction", "NumbersAssessment", "Rule", "assess_from_numbers", "dfm_check",
           "manufacturability_report", "measure",
           "CYCLE_DATA", "FITTED_THERMAL", "FIXED_TIME_S", "INPUTS", "MATERIAL_PRICE", "PROCESS_BANDS", "Band",
           "CostBand", "CostInputs", "CycleEstimate", "Moulding", "PartCost", "PartEstimate", "ProcessBand", "capacity",
           "coating_cost", "compare", "cooling_band", "cooling_estimate", "cost_band", "cost_inputs", "cost_sensitivity",
           "cycle_estimate", "cycle_from_cooling", "estimate_part", "fit_diffusivity", "layered_cooling", "material_price", "module_cost",
           "moulding_cost", "part_cost", "process_band", "slab_cooling", "thermal_blocks", "tooling_cost",
           "TABLE_8_2", "TABLE_8_3", "MACROLENS_2010", "HYBRID_LENSES_2010", "DRYING_TABLE", "Drying", "drying", "cavity_crossovers", "machines_for", "makinen_part", "tooling_breakdown",
           "yield_from_samples",
           "AGREEMENT", "CoolingWall", "Demould", "DesignLength", "FaceDraft", "FacePlanarity", "FlowPath",
           "GateEdge", "PhysicalScale", "ScaleOrigin", "VolumeMass", "WallMap", "characteristic_lengths",
           "cooling_wall", "demould", "flow_path_min_wall", "gate_edge", "outline_polygon", "physical_mm",
           "planarity", "require_scale", "scale_from", "scale_from_distance", "scale_from_length",
           "scale_from_scene", "scale_from_source", "scale_from_target", "supported_elements", "volume_mass",
           "wall_map",
           "FABRICATION_GRADES", "GLASS_LENS_GRADES", "MATERIALS", "MODES", "MOLDED_GLASS", "MOLDED_GLASS_SHIFT", "MOLDED_STANDARD",
           "RECOMMENDED_DISTRIBUTIONS", "TABLE_4_1", "Constant", "ManufacturingError", "MoldedPart",
           "MoldingMaterial", "Override", "Range", "ThermalBlock", "Tolerance", "ToleranceSet", "as_molded_glass",
           "index_at_d", "list_materials", "material", "parse_glass_code", "tolerance_set", "tolerance_set_names",
           "DISTRIBUTIONS", "MOULDED_PRISM_SETS", "NOT_TRACED", "PLASTIC_GRADES", "TRACED_MODES", "Face",
           "Perturbation", "ToleranceAxis", "YieldCost", "draw", "faces_of", "perturb", "profile_of", "tolerance_axes",
           "yield_costs",
           "EXPANSION_COEFFICIENT", "PROCESS_MODES", "SHRINK_TYPICAL", "SWELLING_COEFFICIENT", "InsertCorrection",
           "AR_TRANSMISSION", "HARVEY_L_TYPICAL", "ROUGHNESS_RANGE_A", "UNCOATED_TRANSMISSION", "AbgConversion",
           "abg_bsdf", "abg_from_harvey", "harvey_b0", "harvey_bsdf", "harvey_tis", "tis",
           "ProcessError", "ProcessStep", "apply_process", "face_points", "insert_correction", "molded_glass_index", "scan_to_design",
           "shrink", "sink", "sink_at_cooling_wall", "temperature_change", "water_uptake"]
