---
id: C-DRW-08
title: The core's drawing spec imports no CAD (FreeCAD, OCP, ezdxf) and not Optiland; drawing.json is checked as plain data by the standard library alone
parties:
  provides: manufacturability (drawing_spec.py)
  relies:   cad_export (the ray-tracing-shapely-cad satellite), FreeCAD scripts under FreeCAD's own Python 3.11, any reader of drawing.json
binds: manufacturability (drawing_spec.py)
port: null
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_08_no_cad_and_no_optiland_imported
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_08_no_cad_and_no_optiland_imported
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-DRW-08 — The drawing spec imports no CAD and no Optiland

**Assumptions.** CAD runs elsewhere: OCP in the satellite
`ray-tracing-shapely-cad` (component `cad_export`), FreeCAD
under its own interpreter (Python 3.11), reading drawing.json and the files
it names.

**Guarantees.** Importing `manufacturing.drawing_spec` loads none of
FreeCAD, OCP, cadquery, ezdxf or Optiland. `validate_drawing` and
`read_drawing` need only the standard library; `DRAWING_SCHEMA` is a JSON
Schema any reader can apply.

**Not covered.** The satellite's own imports: it imports OCP, and FreeCAD
only in the scripts it hands to FreeCAD's own interpreter.

**Checked by.** `test_manufacturing_drawing_spec.py`.
