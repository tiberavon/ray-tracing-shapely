---
id: C-LIGHT-09
title: A nonimaging design is shaped on the light it delivers, traced in 3D with its LED's package; a trial that cannot be built or holds no package is refused, scoring below every one that can, and the result is never worse than the start
parties:
  provides: optiland_scene_bridge (nonimaging_on_light: DomedChip, revolved, solids, trace_design, light_of, revolved_light, package_light, NonimagingOnLight, LightTrial, NonimagingDesign, search_job, problem_from, NonimagingSweepSpec, search_evaluations, trial_s, lens_parts); nonimaging_design (TIRCollimator.free_proportions)
  relies:   C-LIGHT-06's merit (LightMerit, its inside) and optimiser (optimise_on_light); C-LIGHT-07's LensesAfter (a merit with lenses after the design); the bridge's components_3d and trace_setup_3d; a library element's exact scale; analysis.glass_overlap.glass_outline
binds: optiland_scene_bridge (ray_tracing_shapely_optiland/nonimaging_on_light.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_a_trial_reads_the_light_delivered_3d_counts; src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_a_design_is_scaled_to_its_diameter_exactly; src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_a_design_too_near_the_package_or_not_built_is_refused; src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_the_search_never_ends_worse_than_its_start; src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_a_start_that_is_refused_is_refused_before_any_search; src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_a_search_runs_as_a_job_from_json_and_merges; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_collimators.py::test_six_free_proportions_build_a_cup_whose_mount_follows_its_cavity; src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_a_design_taller_than_its_room_is_refused_and_lenses_stand_where_their_gaps_put_them
witness: src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_a_trial_reads_the_light_delivered_3d_counts
tracked_by: null
conflicts_with: null
refines: C-LIGHT-06
rationale: KC10
since: 0.7
---

# C-LIGHT-09 — A nonimaging optic designed on its light

**Assumptions.** A 2D library element built by a factory from named numbers,
its axis +y, the source's chip at the origin; a `DomedChip` (a Lambertian
square chip under a solid half-ball dome, moved together, or bare); a
`LightMerit` whose spot distances are measured from the chip. A sequential
merit is not assumed: the trace is the bridge's 3D non-sequential trace,
Fresnel reflections included.

**Guarantees.**
- **The light read is the light delivered.** A trial's share at each distance
  is the power `delivered_3d` counts in the same disc, from the same trace,
  over the reference light (the light leaving the package upwards, or the
  chip's), to round-off. Its standard error is the spread of the rays' parts:
  √(Σc² − (Σc)²/N) over the reference, N the rays launched.
- **The same rays for every trial**, so two trials differ by their designs.
- **Scaled exactly.** With ``diameter_mm`` the design's outline is that wide
  (to 1e-9 mm): every length scales, no angle.
- **Refused trials, a hard limit.** A design the factory, the export or the 3D
  solid refuses scores 2 × −1000; one whose outline comes nearer the package
  than ``clearance_mm`` beyond its reach scores −1000 less its shortfall (at
  most 500): both below every design that keeps the limits, a near miss above
  a failed build. A design taller than ``max_height_mm``, or than the room a
  merit with lenses after it leaves (`LensesAfter.room_mm`), scores −1000 less
  its excess (at most 500). `check` says why a design would be refused without tracing
  a ray (built, clear of the package, made solid). `solve` refuses a start
  that is refused (`NonimagingDesignError`): from it a differential
  evolution whose population is all refused scores every member alike and
  stops at once. The design returned is checked again; if it is refused,
  `solve` raises `RuntimeError` rather than return it.
- **Never worse** than the start (`C-LIGHT-06`), at the design's rays; every
  trial is kept with its values, score and reason for refusal.

- **A search is a job.** `search_job` rebuilds the problem from plain JSON,
  its factory named by import path, and returns the design, its report, its
  start's and every trial; `NonimagingSweepSpec` runs searches as a
  `flows.sweep` (one job each, stored as each ends, `C-FLOW-04`).
- **A cup by its free proportions.** `TIRCollimator.free_proportions` keeps the
  mount just outside the cavity's rear end (2 % and 0.05 beyond it) and lets
  the ring take all of the cavity's light, so any six numbers the builder
  accepts make a cup.
- **Lenses after the design.** With a `LensesAfter` merit a trial's light is
  carried from the chip's plane through each position's lenses to its spot
  (sequential: no reflections there). `lens_parts` stands the same lenses as
  revolved solids where their gaps put them (each front vertex to 1e-9 mm),
  and ``trace_design(..., after=)`` traces the chain in 3D, reflections
  included. A search's JSON carries such a merit as ``{"lenses": ...}``.

**Not covered.** A global optimum; a package other than chip and dome (stream
54's `LedPackage`); the 2D design's own validity beyond what its builder
checks; overlaps with optics after it (`C-SCENE-02`, `C-LIGHT-07`'s air).

**Checked by.** `test_nonimaging_on_light.py`; the proposal's cup reproduced
through it to 1e-15, and searched from random starts (the stream's notebooks).
