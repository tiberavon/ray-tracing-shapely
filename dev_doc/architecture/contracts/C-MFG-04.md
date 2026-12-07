---
id: C-MFG-04
title: Every first-order prediction of a process or environment error is reported with its re-trace and the trace noise
parties:
  provides: manufacturability (analysis.process_effect.process_effect; manufacturing.process)
  relies:   the designer and the moulder deciding whether a process error matters, a mould's compensation
binds: manufacturability (analysis/process_effect.py, process.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_a_prediction_comes_with_its_retrace; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_a_uniform_scale_is_predicted_within_the_trace_noise; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_process_effect_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_a_scale_keeps_every_face_kind; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_each_step_carries_its_constants; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_a_sink_has_its_depth_and_shape; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_the_design_is_untouched_and_the_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_compensation_from_a_measured_sink; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_a_scan_is_moved_into_the_design_frame
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_process.py::test_a_prediction_comes_with_its_retrace
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-MFG-04 — a prediction of a process error is never shown alone

**Assumptions.** A glass with a revolve axis (declared, or given); a scene
whose light reaches a receiver segment; a process or environment step from
`manufacturing.process` (shrink, water uptake, a temperature change, a
moulded glass's index, a sink), each a combination of a uniform scale, an
index shift and a sink.

**Guarantees.**
- **Prediction and re-trace together.** `process_effect` differentiates
  the step (central difference at -h and +h, h half its largest amount) and
  predicts each amount to first order; it re-traces every amount it
  predicts. Each row carries the predicted and the re-traced power and
  pattern, and their difference. There is no call that returns a
  prediction without its re-trace.
- **Read against the noise.** Every trace is made at two ray densities; a
  change from the nominal that differs between them is noise. A row's noise
  is its re-traced change's plus its predicted change's, and the row says
  whether its prediction is within twice it (one other sampling is one draw
  of the noise: a coverage factor of 2). A uniform scale's predicted pattern
  change is within the noise of its re-trace.
- **Sourced.** Every step carries the constants it used, with their marks:
  dn/dT cited (Schaub Table 4.1), the expansion and swelling coefficients
  assumed until overridden, the shrink and the sink depth the caller's,
  with their sources.
- **The changes are exact where they can be.** A uniform scale keeps each
  face's kind (a circle's radius, a conic's K, an asphere's sag at the
  scaled height); a sink is as deep as asked at its centre and zero, with
  zero slope, at the face's ends; the design is not changed.
- **Compensation closes.** An insert correction from a measured face, as
  sculpting edits, brings the part moulded again with the same error
  within 2 % of the first deviation (one iteration).

**Not covered.** The sink's shape (1 - (s/a)^2)^2 is an assumption; a
nonuniform shrink, warpage, birefringence and the index change water causes
are not modelled. The trace noise is one second sampling, not a
distribution: a pattern undersampled at both densities can agree by chance.

**Checked by.** `test_manufacturing_process.py`.
