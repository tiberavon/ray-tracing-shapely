---
id: C-MFG-05
title: An exported face reports its position and normal residuals between its fitted points, and is refused above tolerance
parties:
  provides: nonimaging_design (lenses.profile_scan.export_surface, ExportedSurface, best_fit_sphere_departure, reimported_glass, runout_to_decenter, metrology_plan)
  relies:   manufacturability (a designed face handed to the toolmaker as an even asphere, and the part measured back against it)
binds: nonimaging_design (profile_scan.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_surface_export.py::test_a_sphere_exports_as_itself_and_should_stay_one; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_surface_export.py::test_a_parabola_exports_with_k_minus_one; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_surface_export.py::test_above_tolerance_it_is_refused_with_what_it_missed_by; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_surface_export.py::test_the_descriptor_and_the_face_read_back; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_surface_export.py::test_the_best_fit_sphere_the_runout_and_the_plan; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_surface_export.py::test_the_face_read_back_traces_as_the_design
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_surface_export.py::test_above_tolerance_it_is_refused_with_what_it_missed_by
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-MFG-05 — An exported face says how far it is from the design, and is refused past its tolerance

**Assumptions.** A designed glass with a curved face, labelled once
(`S1`, `N`...), whose curve is a circle, a conic, an asphere or a spline;
a `PhysicalScale` (`C-MFG-14`); a sag tolerance (µm) and a normal
tolerance (µrad), by default 1 µm and 200 µrad ([assumed]: of the order
of a moulded part's form tolerance, Schaub Table 4.2).

**Guarantees.**
- **The fit.** `export_surface` fits the face, in mm, with an even asphere
  (Schaub eq. 1.6: vertex radius, K, coefficients from s⁴), its vertex and
  axis free (`fit_scan_asphere`), on `fit_points` points of the face's own
  curve.
- **Checked between the fitted points.** The residuals are taken on
  `check_points` points, at least as many as the fit's, along the face:
  the sag along the asphere's axis and the angle between the face's normal
  and the asphere's, each as an RMS and a maximum. A sphere exports as
  itself and a parabola with K = −1, both to rounding.
- **Refused above tolerance.** If either maximum exceeds its tolerance the
  export raises `ExportError` with both numbers, unless `accept`, when it
  is returned marked (`within` False, "OUTSIDE"). A face within the sag
  tolerance but not the normal's is refused.
- **The best-fit sphere.** The face's largest departure from its best-fit
  sphere is reported; a face within the sag tolerance of it is reported as
  one that should be a sphere.
- **Read back.** `ExportedSurface.descriptor()` is the asphere in the
  design's units. `reimported_glass` replaces each exported face with
  what `scanned_face` gives for its fit (`fitted`: the asphere;
  `as_measured`: the asphere and its residual's even part), the straight
  spans next to it following its ends: an exact face read back is the
  design's face to 1e-9, and traces as the design.
- **Metrology.** `runout_to_decenter`: δ = TIR · R / (2 h), the tilt δ / R
  [derived]. `metrology_plan`: per face, two profile traces, along the gate
  direction and across it (Schaub's rule, compared by `symmetry_record`),
  the sag and normal budgets the export leaves, and a run-out's decenter
  read at 0.8 of the half width.
- **Refused:** a straight face; a label found other than once; a check on
  fewer points than the fit; a run-out height not in (0, |R|]; a gate
  direction with no length.

**Not covered.** Forbes polynomials and NURBS (`C-MFG-19`, `C-FREEFORM-02`,
through Optiland); a face
that is not symmetric about its axis is fitted as one (its odd residual is
in the fit's summary). Whether an export's residual matters to the light
is the trace's question: on an RR lens's faces it is shown in the export
notebook, not guaranteed here.

**Checked by.** `test_surface_export.py`.
