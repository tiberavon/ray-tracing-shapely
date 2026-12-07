---
id: C-ET2D-01
title: A sheet of rays normal to a wavefront has no étendue around a closed curve - exactly for a plane wavefront, converging as the square of the spacing for a curved one
parties:
  provides: analysis_field (analysis.etendue_2d.etendue_2d_from_trace)
  relies:   a 3D design's sheets checked from a trace (an SMS 3D rib pair, a 3D Köhler channel)
binds: analysis_field (etendue_2d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_2d.py::test_a_sheet_normal_to_a_wavefront_has_none; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_2d.py::test_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_2d.py::test_a_sheet_normal_to_a_wavefront_has_none
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-ET2D-01 — A wavefront's sheet carries no étendue

**Assumptions.** Points on a closed curve in 3D, in order, and at each the
momentum p = n t of the ray crossing there; the rays normal to one
wavefront (p = ∇S).

**Guarantees.**
- **The loop integral.** `etendue_2d_from_trace` is ∮ p · dx along the
  polyline through the points, closed back to the first, by the trapezoid
  rule: exact for momenta constant along each segment (Chaves eq. 18.41).
- **A plane wavefront** gives 0 to rounding (1e-14); **a spherical one**
  gives 0 in the limit, the error falling as the square of the spacing (by
  four per halving), under 1e-8 at 800 points on a unit loop (eq. 18.43,
  18.44).
- **Refused:** fewer than three points; momenta that are not one per
  point or one for all; points or momenta that are not finite.

**Not covered.** Rays that do not cross the curve in order (a sheet folded
on the curve); the integral follows the points as given.

**Checked by.** `test_etendue_2d.py`.
