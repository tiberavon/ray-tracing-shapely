---
id: C-FIELD-08
title: The pattern's first-order change with a rigid motion of the source equals the analytic field moved and differenced, and the traces differenced within their noise; a sweep of an attached element shows the margin's shape
parties:
  provides: analysis_field (misalignment.irradiance_sensitivity, misalignment.irradiance_sensitivity_measured, misalignment.tolerance_sweep)
  relies:   a tolerance analysis that reads where the light goes, apart from how much is collected (C-FIELD-06)
binds: analysis_field (misalignment.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_misalignment.py::test_the_first_order_change_equals_the_moved_field_differenced; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_misalignment.py::test_a_translated_strip_analytic_against_two_traces; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_misalignment.py::test_a_sweep_moves_the_element_puts_it_back_and_charts
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_misalignment.py::test_a_translated_strip_analytic_against_two_traces
tracked_by: null
conflicts_with: null
refines: C-FIELD-06
rationale: KD5
since: 0.4
---

# C-FIELD-08 — Where the light goes when something moves

**Assumptions.** For `irradiance_sensitivity`, a Lambertian field in a
homogeneous medium and a rigid motion of its source. For
`irradiance_sensitivity_measured` and `tolerance_sweep`, any scene. For the
sweep, an element attached to a scene axis (`C-SYM-10`).

**Guarantees.**
- **First order, nothing traced.** `irradiance_sensitivity` gives E = J·N
  along the receiver and dE/dt = dJ/dt·N, with
  dJ/dt = ω k×J − ((d + ω k×(x − c))·∇)J, and the rates of the power and of
  the centroid. All agree with the field moved by ±t and differenced to 1e-8,
  for a decenter, a tilt and a combined move.
- **Against traces.** For a Lambertian strip translated, the analytic dE
  (times L*), averaged per bin, is within three times the noise plus 0.01 of
  two traces differenced (`irradiance_sensitivity_measured`, four seeds), in
  every one of ten bins.
- **The sweep shows the margin's shape.** `tolerance_sweep` moves an attached
  element through its offsets, counts the power crossing a receiver and its
  centroid, and puts the element back. An LED die exactly as wide as a CPC's
  receiver (margin 0), with the CPC decentred, loses power in a V: linear,
  symmetric, the loss at 0.06 twice that at 0.03 within the noise. A die 0.8
  as wide (a margin) loses none within three times the noise. The centroid
  moves in both.

**Checked by.** `test_misalignment.py`. The V without margin and the flat with
one are not a test: they are traced and asserted in the notebook
`30_symmetry_axis_misalignment_example` (section 2).
