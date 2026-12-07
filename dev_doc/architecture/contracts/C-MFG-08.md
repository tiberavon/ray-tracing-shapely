---
id: C-MFG-08
title: No silent material proxy -- a constant the source does not give raises, naming the material, the constant and its unit, unless the caller supplies an override with its unit and source, which the result records
parties:
  provides: manufacturability (sourced.Constant, sourced.Override, MoldingMaterial.constant, ThermalBlock, MoldedPart)
  relies:   every estimate built on a material's constants (cooling, cycle, mass, cost, thermal and moisture sensitivities)
binds: manufacturability (sourced.py, materials.py, part.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_a_constant_carries_its_source_and_mark; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_no_proxy_for_a_missing_value; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_thermal_properties_are_assumed_where_given_and_absent_elsewhere; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_a_molded_part_checks_its_index; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_a_molded_part_reads_the_cauchy_index_when_colours_are_simulated
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_no_proxy_for_a_missing_value
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-MFG-08 — no silent material proxy

**Assumptions.** A material from `MATERIALS` (Schaub Table 4.1), possibly
given a `ThermalBlock`.

**Guarantees.**
- **Every constant carries its source.** `MoldingMaterial.constant(name)`
  returns a `Constant`: value, unit, source and mark: `cited` (read from
  Table 4.1), `assumed` (a representative default to calibrate) or
  `override` (the caller's).
- **A missing value raises.** A cell the table leaves blank, or a thermal
  property of a material with no `ThermalBlock`, raises
  `ManufacturingError` naming the material, the constant and its unit. It
  is never replaced by another material's value.
- **An override is explicit.** `Override(value, unit, source)` needs a
  source; its unit must be the constant's own, or it is refused; the result
  is marked `override` with the caller's source.
- **The thermal properties are marked.** PMMA's and PC's are `assumed`, and
  their source says they are not from Schaub; the other materials have none
  until given.
- **One index for a molded part.** `MoldedPart(element, material)` refuses
  an element whose index at the d line (Cauchy's when colours are simulated)
  differs from the material's n_d by more than 5e-4, naming both, unless an
  `index_reason` is given, which is kept in its warnings.

**Not covered.** Whether an assumed thermal value is right: that is the
cooling model's calibration.

**Checked by.** `test_manufacturing_materials.py`.
