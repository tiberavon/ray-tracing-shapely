---
id: C-LIGHT-11
title: The blocks of designing on the light give the library's own light; an LED's package, its task and its trace are values on wires, and what cannot be read is refused by name
parties:
  provides: optiland_scene_bridge (light_blocks: led_package, light_task, trace_on_light, light_reading, view_on_light, setup_source, light_by_face, plane_light, accepted_light, route, tir_cup_free, design_on_light, lenses_on_light, field_on_light, field_view, LightTrace, LightField, SetupSource, net_through, source_etendue, placed_rays, package_parts; the value types led_source, light_task, setup_trace, plane_light, field_3d; light_jobs: light_field_job, LightFieldSweepSpec, design_job, design_entry, design_light, DesignSweepOnLight, lenses_job, LensesSweepOnLight, stored_sweep, field_groups; blocks._parts_of)
  relies:   C-LIGHT-09's DomedChip and trace_design; C-ECON-01's common setups (COMMON); the bridge's light_by_face_3d; PlaneLight, Gate and accepted_etendue (C-LIGHT-04/05); suggest_route; TIRCollimator.free_proportions; C-FIELD-15's measured field (field_from_sums, resolution); C-FLOW-04's stored sweep (run_sweep, SweepStore); C-LIGHT-06's LightMerit and optimise_on_light; C-LIGHT-07's light_zoom_layout and lenses_on_light; C-LIGHT-10's spot_profile_3d; C-ECON-01's delivered (delivered_3d); the bridge's components_3d and trace_setup_3d; LensesAfter; to_3d's way of making a section solid
binds: optiland_scene_bridge (ray_tracing_shapely_optiland/light_blocks.py, ray_tracing_shapely_optiland/light_jobs.py, ray_tracing_shapely_optiland/blocks.py)
port: P-NODE-CATALOGUE
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_the_blocks_give_the_library_s_light_on_the_same_rays; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_the_chip_alone_puts_a_lambertian_share_in_a_spot_and_a_beam; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_what_cannot_be_read_is_refused; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_a_spot_read_net_is_the_open_air_reading_and_against_it_the_opposite; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_a_common_setup_s_source_carries_its_watts_and_says_what_it_needs; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_the_route_takes_the_led_s_etendue_and_the_plane_its_light; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_a_cup_by_its_free_proportions_and_its_light_by_face; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_the_field_by_workers_is_the_kernel_s_trace_stored_and_read_back; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_a_design_searched_by_a_worker_reads_the_same_on_the_canvas; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_lenses_shaped_by_a_worker_are_the_library_s_and_stand_on_the_axis; src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_a_design_searched_through_lenses_reads_them_as_lenses_after_does; src-python/ray_tracing_shapely_optiland/tests/test_one_3d_path.py::test_trace_on_light_is_the_scene_made_solid_and_lit_by_the_led; src-python/ray_tracing_shapely_optiland/tests/test_one_3d_path.py::test_one_trace_is_read_by_a_detector_and_by_the_light_readings; src-python/ray_tracing_shapely_optiland/tests/test_one_3d_path.py::test_a_square_lamp_made_solid_is_the_bare_chip; src-python/ray_tracing_shapely_optiland/tests/test_one_3d_path.py::test_what_one_path_cannot_do_is_refused_with_the_reason
witness: src-python/ray_tracing_shapely_optiland/tests/test_light_blocks.py::test_c_light_11_the_blocks_give_the_library_s_light_on_the_same_rays
tracked_by: null
conflicts_with: null
refines: C-LIGHT-09
rationale: KC10
since: 0.7
---

# C-LIGHT-11 — The blocks of designing on the light

**Assumptions.** A 2D scene from `assemble` whose optics are round about an
axis (a `SymmetryAxis`, its point where the chip sits, its direction the way
the chip shines); an LED that is a square Lambertian chip, bare or under a
solid half-ball dome (`DomedChip`); a spot square to that axis, or a beam.

**Guarantees.**
- **The library's light.** `trace_on_light` makes the scene's optics solid as
  `to_3d` makes them (`_parts_of`, revolved about the axis), adds the LED's
  dome about the same axis, and moves the chip's rays onto it (`placed_rays`):
  with the axis at the origin along +b, the parts and the rays are
  `trace_design`'s, and `light_reading`'s light in a spot is `delivered_3d`'s on
  the same rays, its standard error too, to round-off; its profile is
  `spot_profile_3d`'s. On another axis the same light comes within its noise.
- **One share.** The chip's rays carry 1 W, so a power read is a share of the
  chip's light; `share` averages the spot's distances.
- **The scene's own lights and detectors are left out**: the LED is the light,
  and a reading is taken from each ray's crossings, not from a detector.
- **One 3D path.** `trace_3d` lit by an LED (its `led`, on its `axis` or the
  scene's one axis) is `trace_on_light`: the same records, ray for ray, the
  LED's dome a part, when the scene has no detector that absorbs. The light
  readings (`light_reading`, `light_by_face`, `plane_light`, `view_on_light`,
  `field_on_light`) read a `trace_3d` as they read `trace_on_light`'s light,
  along its LED's axis or, lit by the scene's own lights, the scene's one axis;
  so one trace is read by a detector and by a spot, and they agree where the
  detector stands in the open. A 1 mm square Lambertian lamp made solid
  (`flat_lights` square) reads as the bare 1 mm chip, within the noise. The
  scene's lights, when it lights itself, are traced as before. A field is
  measured only on an LED's light (its groups trace the LED again).
- **Values on wires.** `led_source` and `light_task` have a JSON form (their
  fields), read back to the same `DomedChip` and `LightMerit`; `setup_trace`
  stays in the kernel and says so if written.
- **Refused by name.** A spot and a beam together; a spot with no distance; a
  dome that does not cover its chip (with the radius it needs); no rays, or
  more than the kernel's limit; an optic that is not round about the LED's
  axis (with the axis to wire instead). A reading that fewer than 100 rays
  reach is warned of.
- **How a spot counts.** `light_reading`'s `receiver`: `air` (the default) is
  the light that left the parts; `net` counts every crossing of the spot,
  along the axis counted and against it taken off, as a transparent detector
  does in 2D, and in the open it is `air`'s reading exactly; `crossing` and
  `face` each ray's first crossing or arrival. `against` reads the light
  travelling back towards the source (a dish's focus), the opposite of the
  reading along the axis. A beam is read only as light that left, along the
  axis: anything else is refused.
- **A common setup's source.** `setup_source` gives the concentrator's, the
  finite source's or the illuminator's rays (`COMMON`), carrying the setup's
  watts, in the frame `trace_on_light` places; one without the aperture it
  needs, or a tilt where there is no sun, is refused.
- **What the light is, for what comes next.** `light_by_face` is
  `light_by_face_3d`'s books on the same trace; `plane_light` is
  `PlaneLight.from_rays` on the rays that left, at a plane square to the
  axis; `accepted_light` is `accepted_etendue` on that light's gate, or on a
  gate by numbers; `route` is `suggest_route` on the LED's étendue (π n² A,
  n under a dome that covers it), on a plane's light, or on a number.
- **A cup by its free proportions.** `tir_cup_free` is
  `TIRCollimator.free_proportions` as a scene entry, its mount following its
  hollow; proportions it cannot meet, and an index not over 1, are refused
  with the reason. Given a `width`, every length is scaled to it and the
  angles kept, as the library scales a design; the entry keeps its
  proportions (`free_proportions`), so a search can change one of them.
- **A design searched on the light.** `design_on_light` runs
  `optimise_on_light` in a worker, each trial the blocks themselves (the
  entry rebuilt with the trial's numbers, `assemble`, `trace_on_light`,
  `light_reading`): the design found, assembled and read on the canvas with
  the report's rays, reads what the report says, to the last bit, and never
  worse than the start. Stored; the same inputs read it back. A number the
  design does not have (with the ones it has), bounds not around its value,
  and an estimate past `most_minutes` are refused. Given lenses
  (`lenses_on_light`'s chain), each trial's light leaving the design is
  carried through each position's lenses to its spot, sequentially, as
  `LensesAfter` reads it on the same rays; a design reaching the first lens is
  refused as a trial, and lenses with another number of positions than the
  task's distances are refused.
- **Lenses shaped on the light.** `lenses_on_light` sends a plane's light to
  a worker, which runs `light_zoom_layout` then `lenses_on_light` with the
  block's settings: its lenses and gaps are the library's on the same rays,
  to the last bit. A spot's distances are counted from the source, so the
  plane's `at` is taken off them; the chosen position's lenses are given as
  `SingletLens` entries on the wired axis, past the plane by their gaps.
  Stored and read back; a position the task does not have is refused.
- **The long step by workers, stored.** `field_on_light` writes one JSON
  configuration a group of rays (the parts as `LightTrace.entries`, the source
  by its fields, the axis, the seed) and sends those not stored in its run
  folder to local workers (`light_jobs.stored_sweep`, `C-FLOW-04`). A group
  is the kernel's own trace of the same seed: its sums on a grid are
  `track_sums_rz` of `segments_3d` on `trace_on_light`'s trace, to the last
  bit, and its spot `light_reading`'s; on a turned axis the field is the same
  to round-off. Groups are added until the first grid is resolved
  (`C-FIELD-15`) or the most groups are reached; a second run with the same
  inputs reads every group back and traces none. Groups not stored whose
  estimate passes `most_minutes` are refused before any starts. `field_view`
  draws one grid, mirrored, with the parts' sections.

**Not covered.** A ray file from a maker (stream 54) in place of the chip; a
zoom's lenses read together on the canvas at every position (one position's
entries a run); an extruded scene; a run folder for `setup_trace`; workers off this machine
(Modal) for the long steps; a detector that absorbs, in a `trace_3d` lit by an
LED, does not stop the field's rays (its workers trace the parts only).

**Checked by.** `test_light_blocks.py`, `test_one_3d_path.py`; demonstrated in the featuring
notebooks, each an original notebook's graph rebuilt with these blocks and its
numbers set beside the original's.
