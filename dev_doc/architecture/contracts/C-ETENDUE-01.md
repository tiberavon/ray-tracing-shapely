---
id: C-ETENDUE-01
title: The etendue across a segment is the same from the crossed strings, from the optical path lengths to the source's edges, and from the flux of the vector flux across it
parties:
  provides: analysis_field (etendue.etendue_strings, etendue.etendue_optical, vector_flux.potential_G)
  relies:   whoever sizes an optic from its source's etendue (etendue_ceiling), and the flow lines at equal etendue (vector_flux.flow_lines_by_etendue)
binds: analysis_field (etendue.py, vector_flux.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vector_flux.py::test_etendue_three_ways; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_obstacles.py::test_without_obstacles_the_windows_are_hottels_strings; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_obstacles.py::test_with_obstacles_the_etendue_is_the_flux_of_j; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_obstacles.py::test_the_etendue_past_an_obstacle_is_the_traced_share; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_obstacles.py::test_a_hidden_target_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue.py::test_the_optical_form_equals_the_strings; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue.py::test_a_strip_radiates_2a_into_the_half_plane; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue.py::test_two_facing_strips
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vector_flux.py::test_flow_lines_at_equal_etendue
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-ETENDUE-01 — One etendue, three ways of computing it

**Assumptions.** A Lambertian segment FG emits to the left of F→G in a
medium of index n. The target P1P2 lies in front of it, and neither segment
straddles the other's line, so that every point of each sees every point of
the other.

**Guarantees.**
- `etendue_strings` gives n times the crossed strings minus the uncrossed ones
  (Chaves eq. 4.48). For a strip of width a and a target wide enough to take
  its whole half-plane that is 2a; for two equal facing strips a apart at
  distance d it is 2(√(a² + d²) − d).
- `etendue_optical` on the four optical path lengths [[F,P1]], [[F,P2]],
  [[G,P1]], [[G,P2]] gives the same number (eq. 4.48 in optical paths).
- `2 |potential_G(P2, P1)|`, the flux of **J** across P1P2 (eq. 4.55, 5.27),
  gives the same number to the integrator's precision (relative 1e-10 with
  the default panels).
- **With obstacles** between them, the strings bend round the obstacles'
  corners. `etendue_strings(..., obstacles=...)` integrates the flux of **J**
  across the target exactly, window by window:
  - the target is cut where it lines up with two of the source's ends and the
    obstacles' corners;
  - between two cuts each window's bounds are fixed, and the integral is a
    sum of distances to them.

  Without obstacles that equals the crossed strings to round-off. With them
  it equals the numeric flux of the obstacle-aware **J** to 1e-9, and a trace
  past opaque blockers to 0.3 %. A target the obstacles hide wholly is
  refused.
- A configuration the formula does not cover is refused with the reason,
  never computed: a target behind the source or on its line, or a source
  straddling the target's line.

**Checked by.** `test_etendue.py`: the half-plane, the facing strips, the
optical form. `test_vector_flux.py`: the three ways on one segment, in a
medium of index 1.5. Witness: the flow lines at equal etendue across a cut
hold total / k between neighbours, by the strings.
