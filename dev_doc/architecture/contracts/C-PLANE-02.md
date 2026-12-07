---
id: C-PLANE-02
title: In 2D a source whose intensity is I0 / cos²θ lights a line uniformly, traced; an intensity that follows the other dimension's law is flagged
parties:
  provides: nonimaging_design (optical_elements.targets.check_uniform_plane, intensity_for_uniform_plane, rays_for_intensity)
  relies:   a 2D design aimed at a uniform line (the section of an extruded illuminator), and whoever checks one
binds: nonimaging_design (targets.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_targets.py::test_c_plane_02_a_fan_with_the_2d_law_lights_a_line_and_the_3d_law_does_not; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_targets.py::test_the_check_names_the_law_and_flags_the_other_dimensions
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_targets.py::test_c_plane_02_a_fan_with_the_2d_law_lights_a_line_and_the_3d_law_does_not
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-PLANE-02 — I₀/cos²θ lights a line, in 2D, and the 3D law is flagged

**Assumptions.** A 2D source, small against its distance D from a line;
intensity per radian.

**Guarantees.**
- **The geometry.** E = I(θ) cos²θ / D (Chaves eq. 20.69–20.70); a
  Lambertian source gives E₀ cos³θ; a uniform line needs I₀ / cos²θ
  (eq. 20.71), and gets E = I₀ / D.
- **Traced.** A fan of those rays (`rays_for_intensity`, dim 2) as a
  `RaySetSource`, counted on a line at D by `crossing_profile`, is flat
  within 2 % (4000 rays in 20 bins) with E = I₀ / D within 0.5 %. Given
  the 3D law instead, the line is lit as 1/cos θ.
- **The flag.** `check_uniform_plane` fits k in I ∝ 1/cosᵏθ; within 0.1 of
  the design's dimension it says uniform; within 0.1 of the other's it sets
  `wrong_dimension` and warns (`PlaneLawWarning`), with the spread of
  the irradiance it gives, both ways (a 2D design given 1/cos³, a 3D one
  given 1/cos²). Neither law is said so, without a warning.

**Not covered.** An intensity that is no power of cos θ: the fitted k is a
summary, `spread` is the measure.

**Checked by.** `test_plane_targets.py`.
