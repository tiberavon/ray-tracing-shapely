---
id: C-DRW-02
title: Every optical face on the drawing has a prescription a toolmaker can cut from (plane, sphere, conic, an even asphere within C-MFG-05, a Forbes Q or Q2D within C-MFG-19, an exact NURBS net, or a table with sag and slope budgets); a fit outside its tolerance is refused, and only optical spans are called out
parties:
  provides: manufacturability (drawing_spec.Prescription, drawing_spec.PartDrawingSpec, drawing_spec.validate_drawing)
  relies:   the review sheet, the solid and the FreeCAD drawing of stream 35, which read drawing.json; the toolmaker
binds: manufacturability (drawing_spec.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_review_sheet.py::test_a_straight_span_is_exactly_a_plane_cylinder_or_cone; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_review_sheet.py::test_a_curved_span_table_is_on_its_exact_curve; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_02_every_optical_face_and_only_those; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_02_the_simplest_kind_and_a_fit_outside_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_02_forbes_and_nurbs_prescriptions; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_02_a_free_form_part_its_outline_and_its_nets
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_02_the_simplest_kind_and_a_fit_outside_refused
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-DRW-02 — Every optical face on the drawing has a prescription a toolmaker can cut from

**Assumptions.** A part's `export_profile` dict (`C-PROFILE-01`): its optical spans
are those the design's light passes: an entrance, wall or exit role and a
mechanism (refract, reflect, TIR). A rim with no role is mechanical, even
where the 2D engine refracts at it. A face's prescription
is made from an `export_surface` result (`C-MFG-05`), a Forbes export of the
bridge (`C-MFG-19`, or its `to_dict("mm")`), a `nurbs_net` in mm
(`C-FREEFORM-02`), a table of points and normals, or given (plane, sphere,
conic).

**Guarantees.**
- **Coverage.** A `PartDrawingSpec` calls out every optical span of its
  profile by its short label, once, and no other span; a missing face, an
  unknown or non-optical label and a face called out twice are refused,
  named. A datum names a span that exists.
- **The simplest kind.** `Prescription.from_export` gives a plane, sphere or
  conic when the export's terms are all zero (|a| ≤ 1e-12), else the even
  asphere, each with the export's residuals and tolerance. A straight span
  is exact (`from_line`): revolved, a plane across the axis, a cylinder
  along it or a cone (its ends and half-angle); extruded, a plane. A curved
  span as a table (`from_span_table`) lies on its exact curve with its exact
  normals, in the axis's frame. `for_span` takes the first that holds:
  exact line, asphere within tolerance, else the table, saying why.
- **One span, one label.** A label that names two spans of the profile (an
  extruded section's mirrored edges) is refused: a prescription takes one.
- **Within tolerance or refused.** An export or a Forbes fit outside its
  tolerance (an `accept`-ed fit) is not a prescription: refused, naming the
  sag and normal it missed by.
- **Exact or budgeted.** A NURBS net is exact (no residual) and in mm only;
  a table carries a sag and a slope budget, both positive. Both go to a data
  file beside drawing.json, named by its SHA-256 (`read_drawing` refuses a
  changed file).

- **A free-form part.** `freeform_profile(outline, top, bottom)` gives a
  part with no section: two faces, each prescribed as a NURBS net or a
  Forbes Q2D fit (`FREEFORM_PRESCRIPTIONS`), any other kind refused, and the
  outline that trims both (three or more points).

**Not covered.** Whether a prescription traces as the design (a read-back
check, not yet written); the STEP's B-spline, which is never a prescription.

**Checked by.** `test_manufacturing_drawing_spec.py`.
