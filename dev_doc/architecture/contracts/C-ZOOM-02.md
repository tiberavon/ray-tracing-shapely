---
id: C-ZOOM-02
title: The edge-ray walls of a CPC and an angle transformer are built exactly from their small aperture, points and slopes, the big aperture fixed by étendue; stacked as sections of a nested reflector, a Lambertian strip's light leaves within the last angle
parties:
  provides: 'nonimaging_design (optical_elements.mirrors.edge_ray_walls: EdgeRayWall, angle_transformer_wall, cpc_wall; Section''s slopes)'
  relies:   the patent's first embodiment (notebook 37_ideal_stack); designed walls for the patent's lens-mirror embodiments
binds: nonimaging_design (optical_elements/mirrors/edge_ray_walls.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_edge_ray_walls.py::test_c_zoom_02_the_walls_against_their_closed_forms_and_the_library; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_edge_ray_walls.py::test_c_zoom_02_a_lambertian_strip_leaves_the_stack_within_its_last_angle; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_edge_ray_walls.py::test_c_zoom_02_a_truncated_wall_lies_on_the_wall
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_edge_ray_walls.py::test_c_zoom_02_a_lambertian_strip_leaves_the_stack_within_its_last_angle
tracked_by: null
conflicts_with: null
refines: C-ZOOM-01
rationale: null
since: 0.4
---

# C-ZOOM-02 — The edge-ray walls, as sections

**Assumptions.** A small aperture of width w on the axis at z = 0; a wide
half-angle there (90° for a Lambertian source) and a narrow one at the big
aperture, 0 < narrow < wide ≤ 90°.

**Guarantees.**
- **Exact.** The wall is Chaves's (Example 3.3, eqs. 3.22-3.23): a flat mirror
  from the small aperture's edge at 90° − wide to the axis, then the parabola
  with its focus at the other edge and its axis tilted by the narrow angle;
  its points P and A are `build_angle_transformer`'s to 1e-12, its slopes the
  parabola's own derivative.
- **Étendue.** The big aperture is w sin(wide) / sin(narrow); at wide = 90°
  the flat mirror vanishes and the wall is a CPC's, of length
  (w + w') / (2 tan θ).
- **A section.** `EdgeRayWall.section` gives a `Section` carrying the exact
  slopes and the narrow angle as its exit angle; its 2D mirror takes its
  normals from the slopes.
- **Ideal in 2D.** A CPC from a 3 mm Lambertian strip, alone or with a
  transformer stacked on its exit, sends every watt forward and at least
  99.5 % within the last angle (+0.5°).

- **A truncated wall** (`EdgeRayWall.truncated`) keeps the wall's points up to
  the cut, and ends on the wall itself: the cut point and its slope come from
  a cubic Hermite interpolation on the exact slopes either side, within 2e-4
  mm of a finely sampled wall. Its big aperture is the cut's width; its
  angles stay the design's, which a truncated wall meets only approximately.

**Not covered.** The walls are sampled (64 points on the parabola by
default): rays past the angle at the 0.1 % level come from the sampling. In
3D, revolved, a CPC is not ideal (notebook 37_ideal_stack measures how far).
