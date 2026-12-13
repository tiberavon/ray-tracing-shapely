---
id: C-DRW-05
title: 'The material callout is complete: type, manufacturer and grade, with the fixed notes (no substitution without written approval, no regrind)'
parties:
  provides: manufacturability (drawing_spec.MaterialCallout, drawing_spec.validate_drawing)
  relies:   the drawing's material note; the moulder
binds: manufacturability (drawing_spec.py)
port: null
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_05_the_material_callout_is_complete
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_05_the_material_callout_is_complete
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-DRW-05 — The material callout is complete

**Assumptions.** A `MoldingMaterial` of Table 4.1 (`C-MFG-06`), by key or
from a `MoldedPart` (whose index the design shares, `C-MFG-08`).

**Guarantees.** A `MaterialCallout` without a manufacturer or a grade is
refused: a type alone lets the moulder substitute a resin with another
index, dn/dT or haze. Its notes always include `FIXED_MATERIAL_NOTES`;
`validate_drawing` refuses a drawing.json missing any of them.

**Not covered.** Whether the grade named has the table's index: the
datasheet's, not checked.

**Checked by.** `test_manufacturing_drawing_spec.py`.
