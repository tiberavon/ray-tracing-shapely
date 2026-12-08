---
id: C-DRW-09
title: The FreeCAD document is the STEP's solid; FreeCAD's Body is read back and measured, and part.FCStd is written only when it holds; it is marked as a reference
parties:
  provides: cad_export (document.build_document, freecad/make_document.py, solid.sketch_of)
  relies:   the moulder's engineer editing the part in FreeCAD; the TechDraw drawing made from the same document
binds: cad_export (document.py, freecad/make_document.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_cad/tests/test_document.py::test_c_drw_09_freecad_makes_the_steps_solid; src-python/ray_tracing_shapely_cad/tests/test_document.py::test_c_drw_09_a_freecad_solid_that_is_not_the_steps_is_refused
witness: src-python/ray_tracing_shapely_cad/tests/test_document.py::test_c_drw_09_freecad_makes_the_steps_solid
tracked_by: null
conflicts_with: null
refines: C-DRW-01
rationale: KD1
since: 0.1
---

# C-DRW-09 — The FreeCAD document is the STEP's solid

**Assumptions.** The part built and checked by `C-DRW-01`, its STEP written.
A FreeCAD named by `RTS_FREECAD` or on the PATH; 1.1.4 is pinned (D1), and
another version is run and recorded.

**Guarantees.**
- **The same edges.** FreeCAD is given the section's edges as OpenCascade
  built them (`sketch_of`: segments, arcs, B-splines with their poles,
  weights, knots and multiplicities), not samples. Its Sketch joins them by
  coincident constraints, and its Body is a Revolution or a Pad.
- **Measured.** FreeCAD's solid is read back in OpenCascade: one valid solid;
  `C-DRW-01` on its faces, with the same spans and tolerances; its volume
  within `volume_rtol` (1e-9) of the STEP solid's; no sketch point moved by
  the solver beyond `eps_um`.
- **Refused loudly.** Otherwise `CadError`, `part.freecad.json` says why, and
  no `part.FCStd` is written.
- **A reference.** The document's comment says that the STEP and the drawing
  govern (D7). `part.freecad.json` names the FreeCAD version and the SHA-256
  of the drawing, the STEP, the section and the document.

**Not covered.** What an engineer later changes in the document. Free-form
parts (`nurbs_net` faces) are not made in FreeCAD.

**Checked by.** `test_document.py` in the satellite, skipped where FreeCAD
is not found.
