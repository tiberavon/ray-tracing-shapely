---
id: C-EYE-09
title: An eye-safety evaluation reached from a block graph is a run of a classification state machine; blocks give its inputs and never compare a value with a limit
parties:
  provides: blocks (chain.classify_iec62471, eye_safety.classify_iec60825_1; the measurement blocks apparent_source, hazard_weighted, hazard_weighted_radiance and the bridge's eye_exposure); blocks.types (Declared)
  relies:   any graph, agent or notebook that classifies a source through blocks; eye_safety_classification_flow (the flows run)
port: P-CLASSIFICATION-RUN
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_chain.py::test_classification_every_hazard_is_stated; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_chain.py::test_classification_is_a_flow_run; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_chain.py::test_classification_blue_light_viewing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_chain.py::test_classification_blue_light_per_field; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_chain.py::test_laser_classification_is_a_flow_run; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_chain.py::test_measurement_blocks; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_chain.py::test_hazard_weighted_radiance; src-python/ray_tracing_shapely_optiland/tests/test_blocks_3d.py::test_an_eye_sees_a_point_as_its_intensity_over_d_squared
witness: null
tracked_by: null
conflicts_with: null
refines: C-EYE-05
rationale: KD5
since: 0.5
---

# C-EYE-09 — Eye safety in a block graph is a flow run

**Assumptions.** None on the graph. A source is classified from blocks only
through a classification block.

**Guarantees.**

- **A classification block runs the state machine.** `classify_iec62471`
  runs `IEC62471ClassificationFlow`; `classify_iec60825_1` runs
  `IEC60825_1ClassificationFlow`. The block makes the flow's payload from its
  inputs and computes nothing itself. Its result is the run's group or class,
  where the run is (`run_id`, `folder`, holding `events.jsonl`), and each
  comparison as the run's own events recorded it (`flow_run_summary`), not
  recomputed. The run is written under `runs_dir`, or a new temporary folder.
- **Every hazard is stated.** Each of the five IEC 62471 hazards is a required
  input of type `Declared`: a quantity of the hazard's kind, or the text
  `"not applicable"`. One left unconnected is refused as missing (the graph is
  "not finished"), never read as a hazard the source does not emit. A
  `Declared` input does not accept a wire from an optional output, whose null
  would be a hazard left out.
- **The flow's own checks apply.** Each value's kind (`checked_hazard_value`),
  α, and a small source's `blue_light_viewing`, which the block does not
  default: missing where the flow needs it, the block is refused with the
  flow's reason (`C-EYE-07`). A large source's blue light can be given per
  field of view: `blue_light` over 0.011 rad and `blue_light_100mrad` over
  0.1 rad, as the flow takes it.
- **Measurements give inputs, never verdicts.** `apparent_source`,
  `hazard_weighted`, `hazard_weighted_radiance` and the bridge's
  `eye_exposure` (`C-EYE-08`) give quantities a classification block takes.
  There are no blocks over `mpe_*`, the AELs or a single hazard's comparison:
  a limit is read in a run's record.

The block and a direct run of the flow on the same payload give the same
group and the same recorded comparisons (`C-EYE-05`).

**Units and frames.** The standard's units beside its limits: W/m² and
W/(m²·sr) for IEC 62471, W for IEC 60825-1. A `Declared` value keeps its unit
on the wire (`Measure`), so a radiance and an irradiance stay apart.

**If the assumption is violated.** Silent. Before this contract
`classify_iec62471` called `classify_measurement` and the flow's limit
function directly: a hazard left out was read as not emitted, and a small
source's blue-light rule defaulted to Table 6.1. A graph could so give a
classification that no flow run would have accepted.

**Checked by.** Tests in `test_blocks_chain.py`: each hazard left out is
refused; the block's group and comparisons equal a direct flow run's, and its
run folder holds the events; the blue-light rule is required for a small
source; the per-field radiance; the laser block's class equals
`iec60825_1.classify_measurement`; the measurement blocks. In the bridge, an
eye's exposure of a point source wired into `classify_iec62471`.
