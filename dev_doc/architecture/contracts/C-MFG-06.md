---
id: C-MFG-06
title: The moulding materials are Schaub's Table 4.1 cell by cell, and a material's n_d and V_d come only from its glass code; the tolerance tables are Schaub's Tables 4.2 and 5.5 as printed
parties:
  provides: manufacturability (materials.MATERIALS, materials.TABLE_4_1, MoldingMaterial, parse_glass_code, MoldingMaterial.cauchy; tolerances.MOLDED_STANDARD, tolerances.MOLDED_GLASS)
  relies:   whoever estimates cooling, mass or cost from a material, or perturbs a design by a moulding tolerance
binds: manufacturability (materials.py, tolerances.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_table_4_1_cell_by_cell; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_the_parsed_values_are_the_cells; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_glass_codes_are_parsed_or_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_cauchy_reproduces_n_d_and_the_abbe_number; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_table_4_2_as_printed_with_its_modes; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_table_5_5_grades
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_materials.py::test_table_4_1_cell_by_cell
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-MFG-06 — the materials and tolerances are the book's tables

**Assumptions.** Schaub et al., *Molded Optics: Design and Manufacture*,
Table 4.1 (properties of common moulded plastic optic materials), Table 4.2
(standard tolerances for injection-moulded plastic optics) and Table 5.5
(typical tolerances for a precision glass-moulded lens).

**Guarantees.**
- **Table 4.1, cell by cell.** `TABLE_4_1` holds the table's nine rows for
  its ten materials (PMMA, COP, COC, PC, PS, NAS, PMP, O-PET, PEI, PES) as
  printed, blanks as empty cells; `MoldingMaterial.cell(row)` returns each.
  The test compares them with a second transcription typed by material,
  where the module's is typed by property.
- **Parsed without change.** Every parsed value is its cell's number; a range
  ("1-2") or a bound ("<0.01") keeps its cell's text and its two ends; a
  blank is None.
- **n_d and V_d from the glass code only** (1000 (n_d − 1) . 10 V_d), never
  typed a second time; a malformed code is refused.
- **Cauchy coefficients** reproduce n_d at 587.56 nm and the Abbe number from
  486.13 and 656.27 nm, to round-off.
- **Table 4.2 as printed**, fringes at 632.8 nm, with a surface radial
  decenter and no element tilt; the radius tolerance perturbs each face alone
  and both faces together (Schaub §4.4.1). **Table 5.5** in its three grades.

**Not covered.** Whether a given grade or moulder matches the table: Schaub
calls the values guidance that varies with manufacturer and grade, and the
user's values come in as overrides (`C-MFG-08`). The thermal properties,
which are not in the book.

**Checked by.** `test_manufacturing_materials.py`.
