---
id: C-BRIDGE-23
title: A chunk of a revolved scene (profile files, a source and a seed in) is traced in Optiland's non-sequential engine to a far-field tally in watts; the same seed and chunk give the same tally bin for bin wherever it runs; lambertian discs and domes emit their closed-form laws; flux is conserved
parties:
  provides: 'optiland_scene_bridge (ray_tracing_shapely_optiland.sweep_jobs: revolved_chunk_job, trace_tally, RevolvedSweepSpec, trace_here, lambertian_source, chunk_seed, ray_paths, render_paths_3d)'
  relies:   a sweep on any executor (C-FLOW-03), Modal's rts-jobs included; the far-field tally (C-FAR-01); components_3d (C-BRIDGE-15)
binds: optiland_scene_bridge (ray_tracing_shapely_optiland/sweep_jobs.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_bridge_23_a_chunk_is_a_function_of_its_seed_and_index; src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_bridge_23_bare_lambertian_emitters_against_their_closed_forms; src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_bridge_23_flux_is_conserved_through_the_mirrors; src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_bridge_23_a_sweep_on_local_workers_stores_what_is_traced_here; src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_bridge_23_recorded_paths_are_the_traced_rays_and_change_nothing; src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_bridge_23_an_emitter_off_the_axis_is_the_same_emitter_moved
witness: src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_bridge_23_a_sweep_on_local_workers_stores_what_is_traced_here
tracked_by: null
conflicts_with: null
refines: null
rationale: null
since: 0.4
---

# C-BRIDGE-23 — A revolved scene's chunk, traced to a far-field tally

**Assumptions.** Revolve profiles (lenses as solids with an index, mirrors as
sheets with a reflectance, absorbers as sheets), the world's z the revolve
axis; a source on that axis, or moved off it; a chunk's rays, its index and the
configuration's seed.

**Guarantees.**
- **Plain data.** The job reads profile files and returns a tally's JSON, the
  chunk's index and the packages' commit where it ran: no rays travel, and no
  package of a sweep's own is needed where it runs.
- **Reproducible.** The rays are drawn with `chunk_seed(seed, chunk)` through
  Optiland's keyed generator: the same chunk gives the same tally bin for bin,
  here, in a worker or in a container of the same code; another chunk draws
  other rays.
- **The sources.** A lambertian disc facing +z sends sin²θ of its flux within
  θ; a lambertian hemisphere on it (each point lambertian about its normal)
  ½(1 − cos θ + ½ sin²θ), a quarter backwards. A chunk launches its share,
  flux × n / rays_total, so the chunks sum to the source's flux. A base
  absorber under the source plane catches what comes back across it.
  An emitter given `x_mm` is the same emitter moved that far across the
  axis (the faults of a mount, for a sensitivity sweep): bare, its far field
  is the centred one's bin for bin; in a scene, the symmetry is broken and
  the tally's φ bins carry it.
- **Watts conserved.** The tally's launched flux equals the far field's plus
  every loss (escaped, absorbed, coating, bulk-absorbed, dropped) to 1e-9.
- **A sweep of it.** `RevolvedSweepSpec` makes a configuration's chunks from
  the scene a subclass gives and merges them into `beam_metrics`,
  `chunk_noise`, the irradiance cut at 1 m and the tally; `trace_here`
  traces the same configuration in this process, chunk for chunk, so a
  remote run can be checked against it bin for bin.
- **Pictures of the trace itself.** A chunk given `record_paths` records
  that many of its rays (a hashed sample, the same wherever it runs) as it
  traces them, and returns them as polylines (`ray_paths`: the points, how
  the ray ended, its last direction and flux). Recording changes no ray: the
  tally and the losses are those of the chunk traced without it. A
  `RevolvedSweepSpec` with `record_paths` set records in each
  configuration's first chunk, and the merge keeps them in the data;
  `render_paths_3d` draws them over the scene's parts.

**Not covered.** The emitter is not a body in the scene: light sent back onto
the dome passes through it. Losses are booked by cause, not by component.
