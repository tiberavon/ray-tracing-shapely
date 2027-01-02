---
id: C-LIGHT-08
title: The route from a nonimaging optic to its target puts the etendue limit first, says when no lens and no zoom are needed, and names the approaches of the decision tree with its reason
parties:
  provides: analysis_field (analysis.route.suggest_route, RouteTarget, smallest_last_optic_mm)
  relies:   a user or agent choosing how to deliver collected light
binds: analysis_field (route.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_route.py::test_a_spot_far_away_needs_no_lens_and_no_zoom; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_route.py::test_a_zoom_on_the_light_and_an_imaged_gate; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_route.py::test_the_smallest_optic_is_the_etendue_formula_and_a_plane_light_speaks_lens_words; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_route.py::test_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_route.py::test_a_spot_far_away_needs_no_lens_and_no_zoom
tracked_by: null
conflicts_with: null
refines: null
rationale: KC10
since: 0.7
---

# C-LIGHT-08 — The route

**Assumptions.** The light's étendue (measured from a `PlaneLight`, or
given in mm²·sr) and a target: beams, or a spot seen from distances.

**Guarantees.**
- **The limit.** The smallest last optic is 2√U/(π sin β) at the narrowest
  beam (a spot from its farthest distance); a given size holds at most
  min(1, (π a sin β)² / U), equal to `etendue_ceiling` for the same budget.
- **No zoom** for a spot over several distances unless it must be filled;
  several beams are a zoom.
- **No lens first** when no image is wanted and the nonimaging optic may be
  at least the smallest last optic.
- **The tree.** An image: A, B, C fixed; D, E zoom; an integrator first when
  the opening is not even. No image: F for a prescribed pattern, F or G for
  one beam, G for a zoom. The reason states the limit.
- **Refused:** a target with both or neither of beams and spot, angles
  outside (0, 90)°, a non-positive étendue, a light of another type.

**Not covered.** Running the approaches: the route names them.

**Checked by.** `test_route.py`; demonstrated in stream 52's notebooks.
