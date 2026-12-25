---
id: C-IMG-03
title: A design report is never a prescription alone: it carries the specification, the construction, its steps, the lens and its glasses with their catalogues
parties:
  provides: imaging_measures, imaging_agentic (lens_design.DesignReport, construct_two_doublets, finish_report; lens_blocks.Lens.report)
  relies:   whoever reads or keeps a lens design
binds: imaging_measures, imaging_agentic (ray_tracing_shapely_optiland/lens_design.py, lens_blocks.py)
port: P-LENS
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_blocks.py::test_metrics_view_and_section; src-python/ray_tracing_shapely_optiland/tests/test_lens_blocks.py::test_a_lens_round_trips_through_its_json_form
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_blocks.py::test_a_graph_takes_a_lens_as_json_and_the_template_is_wired
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.6
---

# C-IMG-03 — A report says what a lens was made from

**Assumptions.** A lens is designed in steps: a specification, a thin
construction, thickened, re-solved, optimised.

**Guarantees.**
- `DesignReport` carries the specification (focal length, F-number, field,
  track, wavelengths), the construction (the groups, the stop, the targets,
  the solved shapes and their residuals), one snapshot per step (first
  order, wave coefficients, RMS spot), the prescription, the RMS spot
  against field, the distortion, the relative illumination and the glasses,
  each as `name (catalogue)`.
- A `lens` on a wire keeps its specification, steps and construction with
  its rows; made again from JSON it traces the same.

**Not covered.** The optimiser's own history; tolerances.

**Why silent.** A prescription alone looks complete. What it was designed
for, and from what, is lost without anything failing.

**Checked by.** `test_lens_blocks.py`.
