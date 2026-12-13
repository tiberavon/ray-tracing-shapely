---
id: C-KOH-09
title: The irradiance of each die of a source, on one grid, under the die's name and with its noise; the dies' maps add up to the whole source's, in 2D and in 3D
parties:
  provides: 'analysis_field (analysis.per_die: per_die_maps, PerDieMaps, DieMap, die_names); optiland_scene_bridge (ray_tracing_shapely_optiland.per_die: per_die_maps_3d; sweep_jobs'' map and plates)'
  relies:   a designer or an agent asking whether the dies of a source mix behind an optic (Chaves section 12.5); builder (die_mixing)
binds: analysis_field (per_die.py); optiland_scene_bridge (per_die.py, sweep_jobs.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_per_die.py::test_c_koh_09_the_dies_maps_add_up_to_the_whole_sources_trace; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_per_die.py::test_c_koh_09_the_chunks_of_a_3d_trace_sum_and_give_the_noise; src-python/ray_tracing_shapely_optiland/tests/test_per_die_3d.py::test_c_koh_09_the_map_changes_no_ray_and_its_light_is_the_far_fields; src-python/ray_tracing_shapely_optiland/tests/test_per_die_3d.py::test_c_koh_09_a_sweep_over_the_dies_gives_the_maps_traced_here
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_per_die.py::test_c_koh_09_imaged_by_a_lens_the_dies_are_apart_and_behind_a_shell_mixer_together; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_per_die.py::test_c_koh_09_what_cannot_be_mapped_is_refused_by_name; src-python/ray_tracing_shapely_optiland/tests/test_per_die_3d.py::test_c_koh_09_a_free_form_plate_is_one_of_the_jobs_parts; src-python/ray_tracing_shapely_optiland/tests/test_per_die_3d.py::test_c_koh_09_what_cannot_be_traced_is_refused
tracked_by: null
conflicts_with: null
refines: C-KOH-03
rationale: null
since: 0.4
---

# C-KOH-09 — One irradiance map for each die

**Assumptions.** In 2D, a scene whose sources have names: sources sharing a
name are one die. In 3D, dies given as source specifications, their flux in
W, and optics as `sweep_jobs` takes them (`C-BRIDGE-23`).

**Guarantees.**
- **One die at a time.** Each die is lit alone and traced with rays of its
  own; the scene it came from is untouched. Two seeds (2D) or two chunks
  (3D) at least: the noise of every bin is the standard error over them, for
  chunks of unequal size too.
- **Levels kept.** A map is in W per scene length on a line, mW/cm² on a
  plane in mm, not divided by its mean, so the dies' maps add up to the
  whole source's trace within the noise.
- **The map is a tally.** In 3D the watts are added to the pixels as the rays
  cross the plane, and the rays go on: the far field of the same chunk is
  bin for bin what it is without the map.
- **Mixing.** `PerDieMaps.mixing` is, per pair of dies, the rms and the
  largest |A/Ā − B/B̄| over the bins, and what the noise alone gives: 0 when
  the patterns have one shape, whatever their powers. A noisy map reads
  above 0: compare it with ``rms_noise``.
- **No colour.** What a die emits is passed through in ``emitter``, unread.

**Invariants.** A name the scene has no source of, a name given twice, one
seed or one chunk, or a scene built for one die that lights another, raises
`PerDieError` naming it.

**Not covered.** Light a die sends onto a neighbour, which is not a body in
the scene.

**Checked by.** `test_per_die.py`, `test_per_die_3d.py`.
