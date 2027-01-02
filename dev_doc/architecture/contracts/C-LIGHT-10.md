---
id: C-LIGHT-10
title: A spot read as a profile counts the light delivered counts and the unevenness the light merit scores, on the same rays; a lens sweep reads the light a lens accepts beside its spot, and measures published lenses in batches
parties:
  provides: manufacturability (analysis.common_setups.spot_profile, SpotProfile); optiland_scene_bridge (setup_trace.spot_profile_3d); imaging_measures (starting_points: DesignSweepSpec's "accepted" and "entries", accepted_metrics, gate_for, measure_entry)
  relies:   C-ECON-01's delivered (the crossing); C-LIGHT-06's ring_powers and unevenness; C-LIGHT-05's accepted_etendue; the lens collection (open_entry); C-FLOW-03's sweep
binds: manufacturability (analysis/common_setups.py); optiland_scene_bridge (ray_tracing_shapely_optiland/setup_trace.py); imaging_measures (ray_tracing_shapely_optiland/starting_points.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_a_spot_profile_is_the_light_delivered_and_the_merit_on_the_same_rays; src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_a_trial_reads_the_light_delivered_3d_counts; src-python/ray_tracing_shapely_optiland/tests/test_starting_points.py::test_a_sweep_reads_the_light_a_lens_accepts_and_measures_published_lenses_in_batches
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_a_spot_profile_is_the_light_delivered_and_the_merit_on_the_same_rays
tracked_by: null
conflicts_with: null
refines: C-LIGHT-06
rationale: KC10
since: 0.7
---

# C-LIGHT-10 — The spot as a profile, accepted light as a sweep metric

**Assumptions.** Each ray's last free segment and its flux (3D, scene frame),
a spot square to an axis; for the sweep, Optiland lenses with the object at
infinity, and the built lens collection for ``"entries"``.

**Guarantees.**
- **The profile is the light delivered.** `spot_profile`'s ``share`` is
  `delivered`'s fraction on a disc of twice its radius, from the same rays,
  and its ``sigma`` is `delivered`'s, to round-off; `spot_profile_3d` reads a
  3D trace as `delivered_3d` does. The power in its rings of equal area adds
  up to ``share``; ``relative`` is each ring's irradiance over the spot's
  mean; ``encircled`` the share inside each radius asked.
- **The profile is the merit.** Its rings are `light_merit.ring_powers` and
  its ``unevenness`` is `light_merit.unevenness` of the same rays, so a spot
  `LightMerit` on the light of the same trace gives the same share (of the
  power it is given) and the same unevenness, to round-off.
- **Accepted light beside the spot.** A `DesignSweepSpec` configuration with
  ``"accepted"`` stores `accepted_metrics` (on the axis, as given,
  telecentric, with the best field lens, that lens's tilt, edge over centre:
  `accepted_etendue`'s readings) against `gate_for`'s gate: the
  configuration's own, else the specification's, else the even telecentric
  gate the specification fills.
- **Published lenses in batches.** An ``"entries"`` configuration is one job
  for many collection lenses (`measure_entry`: each set to the test's
  F-number at its own focal length, its spot at three fields scaled to the
  test's focal length, NaN at a field where it loses a ray, the test's gate
  scaled to it); a lens that cannot be opened or covers less than the test's
  field is a refused row with its reason, never a failed job.

**Not covered.** Profiles off the axis's centre (an off-axis spot);
rings by area other than equal; a gate other than a disc.

**Checked by.** `test_common_setups.py`, `test_nonimaging_on_light.py`,
`test_starting_points.py`; demonstrated in stream 53's notebooks.
