---
id: C-GRIN-01
title: In a uniform medium the GRIN integrator gives straight lines, with |p| = n and the optical path n s, to rounding
parties:
  provides: nonimaging_design (optical_elements.grin.trace_grin, uniform_medium)
  relies:   any trace through a medium of varying index (a GRIN glass, a skew ray's reduced medium), which must not bend a ray where the index is constant
binds: nonimaging_design (grin.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin.py::test_c_grin_01_a_uniform_medium_gives_straight_lines; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin.py::test_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin.py::test_c_grin_01_a_uniform_medium_gives_straight_lines
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-GRIN-01 — A uniform medium gives straight lines

**Assumptions.** A medium given by n² and n ∇n (`Medium`); a start point
and a direction.

**Guarantees.**
- **The equations.** `trace_grin` integrates dx/dσ = p, dp/dσ = n ∇n by
  classical RK4 in σ, with steps of about `ds` in arc length, carrying the
  arc length s and the optical path ∫ n ds = ∫ n² dσ. The start momentum is
  the direction scaled to |p| = n(x₀).
- **Uniform.** In a uniform medium, 2D or 3D, the points are x₀ + s t to
  10⁻¹², |p| − n is 0 to 10⁻¹², and the optical path is n s to 10⁻¹³; the
  trace lands on `s_max`.
- **Refused:** points or directions of the wrong dimension, a zero
  direction, n² ≤ 0 at the start, a step or length not positive.

**Checked by.** `test_grin.py`.
