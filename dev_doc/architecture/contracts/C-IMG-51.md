---
id: C-IMG-51
title: The surface rules - a C surface adds no coma, astigmatism, distortion or lateral colour; an A surface no spherical aberration, coma or astigmatism, to all orders on the axis; an aplanatic meniscus divides the slope by n; a buried surface is invisible at d; a field lens at an image moves the pupil alone
parties:
  provides: imaging_algebra (optical_elements/imaging/bricks.py: the kinds concentric_surface, aplanatic_surface, aplanatic_meniscus, buried_surface, field_lens)
  relies:   C-IMG-50's checks; the beam given, as the paraxial rays at the brick's first vertex
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/bricks.py)
port: P-LENS-BRICK
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_a_c_surface_adds_no_coma_astigmatism_distortion_or_lateral_colour; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_an_a_surface_adds_no_spherical_coma_or_astigmatism_to_all_orders; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_an_aplanatic_meniscus_divides_the_slope_by_n_to_all_orders; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_a_buried_surface_is_invisible_at_d_and_adds_one_colour; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_a_field_lens_at_an_image_moves_the_pupil_alone
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_a_check_fails_when_the_rule_that_gives_it_is_broken
tracked_by: null
conflicts_with: null
refines: C-IMG-50
rationale: KC9
since: 0.7
---

# C-IMG-51 — The surface rules

**Assumptions.** A refracting surface in a beam the caller gives (marginal and chief rays at its vertex, and the
medium they are in). The rules are Shafer's C and A surfaces and the classical aplanatic meniscus.

**Guarantees.**
- **C** (`concentric_surface`): its centre of curvature is where the chief ray crosses the axis, so
  S_II = S_III = S_V = C_T = 0; S_I and S_IV remain. A real ray along the chief ray's line, however steep, passes
  undeviated.
- **A** (`aplanatic_surface`): the marginal ray's u/n is the same on both sides, so S_I = S_II = S_III = 0 and the
  marginal slope is multiplied by n'/n. Real rays from the beam's axis point meet at one image point at every
  aperture (aplanatic to all orders on the axis).
- **Aplanatic meniscus**: concentric about the marginal ray's focus, then aplanatic: S_I = S_II = 0, the marginal
  slope divided by the glass's index, and exact on the axis to all orders.
- **Buried surface**: between glasses of one index at d and two Abbe numbers: S_I to S_V = 0 and no power;
  concentric about the chief ray it adds axial colour alone (C_T = 0), about the marginal ray lateral colour alone
  (C_L = 0); with a radius given, both.
- **Field lens**: a thin lens where the marginal ray's height is 0: S_I = S_II = S_III = C_L = 0, the marginal ray
  unchanged, the chief ray sent to the pupil distance asked (telecentric for 'inf').

**On violation.** A beam where the rule has no finite surface (a C surface at the pupil, an A surface at an image,
a meniscus in a parallel beam, a field lens off an image, a buried surface between glasses of two indices) raises
`BrickError` naming why.
