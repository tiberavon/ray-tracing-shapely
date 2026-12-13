---
id: C-ET2D-02
title: A strip of rays at plus and minus theta carries 2 n L sin theta, and the sheet from two edge points carries Hottel's strings, equal in size to etendue_strings on the same points
parties:
  provides: analysis_field (analysis.etendue_2d.etendue_2d, etendue_2d_from_points, etendue_2d_from_trace, momentum)
  relies:   the étendue a 3D design must conserve on each sheet, from its edge rays or edge points
binds: analysis_field (etendue_2d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_2d.py::test_a_strip_of_rays_at_plus_and_minus_theta; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_2d.py::test_two_edge_points_are_the_strings_signed_and_moved_rigidly; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_2d.py::test_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_2d.py::test_two_edge_points_are_the_strings_signed_and_moved_rigidly
tracked_by: null
conflicts_with: null
refines: C-ETENDUE-01
rationale: KD5
since: 0.4
---

# C-ET2D-02 — A strip's étendue, and Hottel's strings in 3D

**Assumptions.** An open curve in 3D from A to B, and two edge families
of rays crossing it, their momenta p_R and p_L given per point, for all,
or as functions of the point; or the two edge points R_L, R_R of an
emitter in a medium of index n.

**Guarantees.**
- **On an open curve** `etendue_2d` is ∫_A^B (p_R − p_L) · dx (Chaves
  eq. 18.49) by the trapezoid rule. Constant momenta at ±θ give
  2 n L sin θ to rounding, L the curve's extent along p_R − p_L, whatever
  its shape (eq. 18.50, 18.51); the same strip closed on itself, A to B
  with p_R and back with p_L, gives it as a loop (eq. 18.48).
- **From two edge points** `etendue_2d_from_points` is
  n([R_R, B] + [R_L, A] − [R_R, A] − [R_L, B]) (eq. 18.53, 18.54), signed
  (reversing A and B changes its sign); its size equals
  `etendue.etendue_strings` on the same points to rounding
  (`C-ETENDUE-01`). The line integral of eq. 18.49 with p_R = ∇S_R,
  p_L = ∇S_L over any curve from A to B converges to it as the square of
  the spacing.
- **Refused:** fewer than two points on an open curve; momenta that do not
  match the points; an index that is not positive; a direction with no
  length.

**Not covered.** Obstacles between the emitter and the curve
(`etendue_strings` bends its strings round them; this does not).

**Checked by.** `test_etendue_2d.py`.
