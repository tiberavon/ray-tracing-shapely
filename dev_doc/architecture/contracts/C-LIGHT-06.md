---
id: C-LIGHT-06
title: The light merit is the share inside the target less a weight times its unevenness over equal-area rings, and its optimiser never returns worse than its start
parties:
  provides: analysis_field (analysis.light_merit.LightMerit, LightMerit.inside, optimise_on_light)
  relies:   a design shaped on traced light (light_zoom_layout, bridge light_lenses.lenses_on_light, bridge nonimaging_on_light.NonimagingOnLight)
binds: analysis_field (light_merit.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_the_share_inside_a_beam_and_a_spot; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_each_rays_weight_inside_gives_the_share; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_an_even_disc_is_even_and_a_peaked_one_is_not; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_the_soft_edge_is_between_the_hard_counts; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_the_optimiser_finds_a_known_best_and_never_returns_worse; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_a_bounded_local_search_never_leaves_a_ridge_for_a_lower_plateau
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_the_share_inside_a_beam_and_a_spot
tracked_by: null
conflicts_with: null
refines: null
rationale: KC10
since: 0.7
---

# C-LIGHT-06 — A merit on the light, and an optimiser that never ends worse

**Assumptions.** Rays leaving a design (places, unit directions, power,
and which got through); a target: a beam of half-angle β, or a spot of
radius ρ at one or more distances.

**Guarantees.**
- **The share** is the power inside the target over the power given, rays
  that did not get through counting as outside; several distances are
  averaged. `inside` gives each ray's weight inside the target, one row per
  distance: the share is its rows times the power over the total, averaged,
  so a caller can count a standard error or another reference light.
- **The unevenness** is the standard deviation over the mean of the power in
  rings of equal area (solid angle, for a beam) across the target: 0 when
  even (under 0.03 for 80,000 rays of an even disc).
- **A soft edge** (`softness`) counts each ray by a logistic step of that
  width: its share lies between the hard shares at β ± the width.
- **Never worse, and the best scored.** `optimise_on_light` (Powell, or
  differential evolution over bounds with the start in its first population)
  returns the best design it scored, or its start, saying so, when nothing
  scored above it. A bounded Powell search refuses a point outside its box
  (no score asked) and searches each line from the point it is at, so a line
  search never steps to a worse point: scipy's bounded line search could, and
  left a ridge between refused designs for a lower plateau.

**Not covered.** A global optimum: the local method finds the nearest.

**Checked by.** `test_light_merit.py`; demonstrated in stream 52's notebooks.
