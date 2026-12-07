---
id: C-GRIN-02
title: Analytic GRIN media trace to the integrator's accuracy - the fish-eye images a point on its inverse, a parabolic medium gives sines - and a skew ray's reduced medium reproduces the 3D ray
parties:
  provides: nonimaging_design (optical_elements.grin.trace_grin, maxwell_fish_eye, parabolic_medium, medium_from_index, reduced_medium)
  relies:   a GRIN glass's trace; a revolved design's skew rays traced in its 2D section
binds: nonimaging_design (grin.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin.py::test_c_grin_02_the_fish_eye_images_a_point_on_its_inverse; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin.py::test_c_grin_02_a_parabolic_medium_gives_sines; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin.py::test_a_skew_ray_is_its_reduced_medium_trace; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin.py::test_an_index_and_its_differenced_gradient
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin.py::test_c_grin_02_the_fish_eye_images_a_point_on_its_inverse
tracked_by: null
conflicts_with: null
refines: C-GRIN-01
rationale: KD5
since: 0.4
---

# C-GRIN-02 — Analytic GRIN media, and the reduced medium of a skew ray

**Assumptions.** As C-GRIN-01, in media whose rays are known in closed form.

**Guarantees.**
- **Maxwell's fish-eye** (n₀ / (1 + r²/R²), Chaves §14.5): every ray from
  P reaches the inverse point −R² P / |P|² (its closest approach, found as
  an event) within 10⁻⁶ with ds = 0.01 R, with the optical path π n₀ R / 2
  within 10⁻⁷, both errors falling about sixteen-fold per halving of ds.
  Rays launched within about 30° of the line away from the image loop far
  through low index and need a smaller step.
- **A parabolic medium** (n² = n₀² (1 − g² ρ²)): a ray from the axis is
  the exact sine x = (p_x / n₀ g) sin(n₀ g z / p_a) within 10⁻⁹ (ds = 0.01),
  in 2D and 3D, and crosses the axis at z = π p_a / (n₀ g) to 10⁻¹⁰.
- **Events.** The trace stops where an event function g(x, p) changes sign
  (either way, or one way), the crossing refined by bisection: the last
  point is on g = 0 to 10⁻¹².
- **The reduced medium of a skew ray** (n*² = n² − h²/ρ² in the meridian
  half-plane (ρ, z), h = ρ p_φ): its trace at equal σ is the 3D ray's
  (ρ, z): a uniform medium's straight line, turning at its closest approach
  |h| / |p_xy| (never inside the caustic |h| / n), within 10⁻⁷ at ds = 0.005,
  converging as ds⁴; the fish-eye's 3D ray, at a plane of z, within 10⁻⁹.
- **A gradient by differences** (`medium_from_index` without one) agrees
  with the analytic n ∇n within 10⁻⁸.

**Not covered.** A boundary: the trace stops on it, and refraction there
is the caller's (a GRIN glass, `trace_skew`).

**Checked by.** `test_grin.py`.
