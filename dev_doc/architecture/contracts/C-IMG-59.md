---
id: C-IMG-59
title: Lenses of surface rules - every curvature follows its rule (C concentric about the chief ray, A aplanatic) with the stop in any air space, the layouts are counted as the rule says, and the search varies only distances and indices
parties:
  provides: imaging_algebra (optical_elements/imaging/rule_lenses.py: layouts, rule_curvatures, rule_lens, spot, optimise_layout, search; optical_elements/imaging/rule_search.py: the search as a sweep), blocks (blocks/lens_bricks.py: rule_lens, rule_lens_search)
  relies:   the paraxial y-nu trace; the record (C-IMG-29) and its Seidel table; least_squares.damped_step; flows.sweep for the chunks (C-FLOW-03)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/rule_lenses.py, ray_tracing_shapely/optical_elements/imaging/rule_search.py); blocks (ray_tracing_shapely/blocks/lens_bricks.py)
port: P-LENS-PRESCRIPTION
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rule_lenses.py::test_layouts_are_counted_as_the_rule_says; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rule_lenses.py::test_every_surface_keeps_its_rule_with_the_stop_in_any_place; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rule_lenses.py::test_a_rule_broken_shows_in_its_sums; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rule_lenses.py::test_the_sphere_trace_agrees_with_the_meridional_trace; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rule_lenses.py::test_the_spot_of_a_lens_is_measured_at_its_best_focus; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rule_lenses.py::test_one_layout_optimised_holds_its_limits_and_no_scan_beats_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rule_lenses.py::test_designs_keep_their_json_form_and_rank_by_their_limits_first; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rule_lenses.py::test_the_blocks_make_a_rule_lens_and_search_layouts; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rule_lenses.py::test_the_sweep_sends_layouts_in_chunks; src-python/ray_tracing_shapely_optiland/tests/test_lens_rule_lenses.py::test_optiland_sees_the_rule_lens_the_core_made
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_rule_lenses.py::test_choose_glass_puts_catalogue_glass_in_a_rule_lens
tracked_by: null
conflicts_with: null
refines: C-IMG-51
rationale: KC9
since: 0.7
---

# C-IMG-59 — Lenses of surface rules, enumerated

**Assumptions.** The object is at infinity; each glass is a model index of one colour; every surface is a sphere (or
the stop's plane); the marginal ray enters parallel to the axis, the chief ray through the stop's centre.

**Guarantees.**
- **Layouts.** Each element is two rules (CC, CA, AC, AA), the stop S in any air space, in front of the first element
  and behind the last included; a first element AA is left out (an A surface in parallel light is flat). For N
  elements there are 3·4^(N-1)·(N+1) layouts: 5,802 for one to five.
- **Rules.** Every C surface has the chief ray's refraction invariant zero (c = -ū/ȳ), every A surface the marginal
  ray's u/n unchanged (c = -(n + n')u/(n y)), whatever the stop's place: in front of the stop the curvatures are
  solved together, behind it each follows in turn. The C surfaces leave S_II, S_III and S_V, the A surfaces S_I,
  S_II and S_III, at zero by the record's own Seidel table; so a rule lens has no coma and no astigmatism, which
  Optiland's sums confirm. The rules are free of scale: the lens is scaled to the focal length asked.
- **Spot.** The real-ray RMS spot about each field's centroid (0, 0.7 and 1 of the half field), on equal-area rings
  of the pupil, at one best focus for every field (or each at its own); a ray that misses a surface or is totally
  reflected, the pupil's rim included, fails the lens. It agrees with Optiland's on a dense grid to 2 %.
- **Search.** `optimise_layout` varies only the distances and the indices (within the index range): no curvature
  is ever a variable. Its limits (length, back focus, distortion, centre and edge thickness, air on the axis and at
  the rims) are penalties in mm; a design holding all of them to 1 µm is ranked before any that does not.
- **Blocks.** `rule_lens` gives the lens and each surface's rule checked; `rule_lens_search` every layout's best,
  ranked, and the best lens. `rule_search` sends layouts as chunks of a sweep, each chunk stored when it ends.

**On violation.** A layout that cannot be read, distances or indices not one per place, a C surface where the chief
ray meets the axis, an A surface where the marginal ray does, rules in front of the stop with no solution and rules
with no positive power raise `RuleError` (the blocks `BlockTypeError`); a layout no start can make is returned with
an infinite spot and a note, never as a lens.
