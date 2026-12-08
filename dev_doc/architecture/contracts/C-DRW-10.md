---
id: C-DRW-10
title: The drawing measures as the design; every dimension is read back as FreeCAD measures it on its view and equals the design's value, the title block carries the part, and nothing is written otherwise
parties:
  provides: cad_export (drawing.build_drawing, drawing.dimensions, drawing.datums, freecad/make_drawing.py)
  relies:   the toolmaker and the moulder reading the drawing; C-DRW-09's checked document; C-DRW-02, C-DRW-03 (the surface table and its sources)
binds: cad_export (drawing.py, freecad/make_drawing.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_cad/tests/test_drawing.py::test_c_drw_10_the_drawing_measures_as_the_design; src-python/ray_tracing_shapely_cad/tests/test_drawing.py::test_c_drw_10_a_dimension_not_the_designs_is_refused; src-python/ray_tracing_shapely_cad/tests/test_drawing.py::test_the_dimensions_and_the_datum_come_from_the_design
witness: src-python/ray_tracing_shapely_cad/tests/test_drawing.py::test_c_drw_10_the_drawing_measures_as_the_design
tracked_by: null
conflicts_with: null
refines: C-DRW-09
rationale: KD1
since: 0.1
---

# C-DRW-10 — The drawing measures as the design

**Assumptions.** The part's FreeCAD document, checked by `C-DRW-09`; ISO
practice (D4); a page A3 or A4 landscape (FreeCAD's ISO 5457 template).

**Guarantees.**
- **Dimensions from the design.** The centre thickness is the distance
  between the profile's two points on the axis. The overall length is given
  where it differs, and the outer diameter at the profile's largest radius.
  An extruded part has its width, height and length. Each dimension runs
  between the view's vertices found where the design puts its points. Where
  the section has no vertex there (a face crossing the axis), a cosmetic
  vertex is made at the design's point. A dimension carries the element's
  tolerance of that name when it is a ± in mm or µm; other tolerances stay
  in the surface table and the notes.
- **Measured.** Each dimension's value as FreeCAD computes it on its view
  equals the design's within `dim_tol_mm` (1e-4 mm). The title block
  carries the part's name, number and revision and the material. The body
  is unchanged.
- **Refused loudly.** Otherwise `CadError`; `part.drawing.json` says why,
  and no drawing file is written.
- **Recorded.** `part.drawing.json` holds every dimension (expected,
  measured, as printed), the datums, the cosmetic vertices, the title block,
  and the SHA-256 of each file. The datums are the drawing's own, or by
  default (D5, no flange) A at the rear vertex plane.

**Not covered.** Geometric tolerances (feature control frames). The
placement of the page's items, which is checked by eye. ASME practice,
which is refused. The PDF and SVG where FreeCAD's GUI cannot be run.

**Checked by.** `test_drawing.py` in the satellite; the FreeCAD cases are
skipped where FreeCAD is not found.
