---
id: C-DRW-06
title: 'No drawing without a physical scale: drawing.json is in mm, and its scale (mm per design unit, with the length it came from) is required'
parties:
  provides: manufacturability (drawing_spec.PartDrawingSpec, drawing_spec.validate_drawing)
  relies:   every length on the drawing and in the solid, which multiply the profile by the scale
binds: manufacturability (drawing_spec.py)
port: null
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_06_no_drawing_without_a_scale; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_written_and_read_back_with_digests
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_06_no_drawing_without_a_scale
tracked_by: null
conflicts_with: null
refines: null
rationale: KC4
since: 0.4
---

# C-DRW-06 — No drawing without a physical scale

**Assumptions.** `C-MFG-14`: a `PhysicalScale` from a length of the scene.

**Guarantees.** A `PartDrawingSpec` without a `PhysicalScale` is refused.
drawing.json says `"units": "mm"`, every prescription is in mm, and
`geometry.scale` carries mm per unit and its origin (and any length that
confirmed it); the profile stays in design units and is named by path and
digest. `validate_drawing` refuses other units and a scale that is not a
positive number.

**Not covered.** Whether the scale is the intended one: `C-MFG-14`'s
agreement between lengths.

**Checked by.** `test_manufacturing_drawing_spec.py`.
