---
id: C-LIGHT-07
title: One thin lens behind collimated light cannot zoom and is refused with the first-order reason; lenses laid out on the light, thin or real conic, are judged by the light merit over every zoom position
parties:
  provides: analysis_field (analysis.light_merit.ray_matrix, one_lens_cannot_zoom, light_zoom_layout, at_length, thin_trace); imaging_measures (light_lenses: ConicSinglet, trace_light, rim_clearance, lenses_on_light, LensesAfter)
  relies:   a zoom designed on the light (approach G of the route)
binds: analysis_field (light_merit.py); imaging_measures (ray_tracing_shapely_optiland/light_lenses.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_one_thin_lens_keeps_its_c_wherever_it_is; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_one_lens_behind_collimated_light_is_refused_with_its_reason; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_two_lenses_lay_out_a_small_zoom; src-python/ray_tracing_shapely_optiland/tests/test_light_lenses.py::test_a_plano_hyperbolic_singlet_focuses_collimated_light_exactly; src-python/ray_tracing_shapely_optiland/tests/test_light_lenses.py::test_shaping_lenses_on_light_never_ends_worse; src-python/ray_tracing_shapely_optiland/tests/test_light_lenses.py::test_the_air_between_two_lenses_is_measured_out_to_their_rims; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_a_layout_on_spots_reads_each_past_its_own_length; src-python/ray_tracing_shapely_optiland/tests/test_light_lenses.py::test_lenses_kept_after_an_optic_score_the_light_on_its_plane
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_merit.py::test_one_thin_lens_keeps_its_c_wherever_it_is
tracked_by: null
conflicts_with: null
refines: null
rationale: KC10
since: 0.7
---

# C-LIGHT-07 — Zooms laid out on the light

**Assumptions.** A `PlaneLight`; beams, or one `LightMerit` per position
(a spot's distances from the light's plane); the signs of the lenses; for
real lenses an Optiland sequential trace (no surface reflections).

**Guarantees.**
- **First order.** `ray_matrix` of one thin lens at any gap has C = −1/f and
  D = 1 − gap/f; `one_lens_cannot_zoom` returns the reason (C fixed, D
  acting on the light's own cone) when the light is collimated (within 10°)
  and more than one beam is asked, and `light_zoom_layout` raises it.
- **The layout** shares the focal lengths across positions and chooses the
  gaps per position on `C-LIGHT-06`'s merit, every rim cutting (one radius
  for all, or one per lens); it returns each position's share, unevenness,
  C, D and length.
- **Spots read where the light leaves the lenses.** A position's spot target
  is read at its distances less the position's length (`at_length`): the
  thin layout's gaps summed, the real lenses' gaps and thicknesses and the
  1 mm to the plane the sequential trace ends on. A target that would fall
  behind that plane raises `LightDesignError`.
- **Real lenses.** A `ConicSinglet`'s thickness keeps its edge and centre
  minimums; a face that ends before its rim cannot be made. `trace_light`
  is Optiland's real trace, and a plano-hyperbolic singlet of conic −n²
  focuses collimated rays to under 1e-6 mm. `lenses_on_light` ends no worse
  than its thin start (`C-LIGHT-06`).
- **Air at every height, a hard limit.** `rim_clearance` is the least air
  across each gap from the axis to the smaller rim of its two faces (the
  first gap from the plane the light is handed over at). Every gap of every
  beam `lenses_on_light` returns keeps ``min_air`` (0.5 mm) there: each start
  is widened until it does, a design that does not scores below every design
  that does, and the result is checked again (a `RuntimeError` otherwise). The
  result carries each beam's clearances.
- **Lenses kept after an optic.** `LensesAfter` scores the light on an
  optic's plane as `lenses_on_light` scored it (each position through its
  lenses, on its target), equal to its shares to round-off; `from_design`
  moves the lenses and the spots by a plane's height and gives the same
  score to the light carried back to the lower plane. ``room_mm`` is the
  highest the optic before may reach: the nearest gap, less the first face's
  bow towards it out to its rim, less ``min_air``.

**Not covered.** Surface reflections (four uncoated faces lose some 15 %);
tolerances; a global optimum.

**Checked by.** `test_light_lenses.py`, `test_light_merit.py`; demonstrated in stream 52's notebooks.
