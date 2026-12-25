---
id: C-IMG-57
title: The lens recipe as a flow - one box per step of the books' common recipe (specify, lay out, budget the Petzval sum, solve the groups, choose glass, thicken, optimise in stages, find the limits, tolerance, set beside a reference), each decision recorded with the lens it made, the flow's lens the lens the same blocks give in the same order
parties:
  provides: imaging_agentic (lens_recipe.py: LensRecipeFlow, run_recipe, optimise_job, numbers_of; the flow kind lens_recipe, registered by agentic.register)
  relies:   C-FLOW-01's machine and executors; C-IMG-55's general blocks; C-IMG-54's chain; C-IMG-50's bricks; C-IMG-48's limit; two_doublet_lens for the book's two-group construction
binds: imaging_agentic (ray_tracing_shapely_optiland/lens_recipe.py)
port: P-FLOW-RUN
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_recipe.py::test_the_flow_s_lens_is_the_blocks_lens_in_the_same_order; src-python/ray_tracing_shapely_optiland/tests/test_lens_recipe.py::test_every_box_is_on_record_with_its_decision_and_lens_file; src-python/ray_tracing_shapely_optiland/tests/test_lens_recipe.py::test_a_brick_group_a_chain_group_and_a_stop_midway
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_recipe.py::test_a_wrong_answer_is_refused_and_a_failed_step_sends_back; src-python/ray_tracing_shapely_optiland/tests/test_lens_recipe.py::test_a_step_whose_lens_misses_the_focal_length_is_recorded_with_a_warning
tracked_by: null
conflicts_with: null
refines: C-IMG-55
rationale: KD10
since: 0.7
---

# C-IMG-57 — The lens recipe as a flow

**Assumptions.** An object at infinity. The general blocks make each step (`C-IMG-55`); the flow asks and records.
A merit stage's time is estimated from its iterations; the optimisation is a job (in this process or a worker).

**Guarantees.**
- The boxes are fixed (`KD10`): specification, layout, Petzval budget, groups, glass, thickness, merit, limits,
  tolerances, reference, each a question box (a `FlowField` with its default) and a working box. A step with
  nothing to do (no model glass, no tolerances, no reference) is entered and says so.
- Each working box records its step: the decision in words, the answer it came from, the lens's numbers (focal
  length, F-number, track, Petzval sum, RMS spot) and, when it made a lens, that lens's record in
  `steps/<nn>_<box>.json` of the run's folder. The result holds every step, the final record, the limits, the
  tolerances and the comparison; `lens.json` holds the lens.
- A step whose lens loses rays at a field, or whose focal length is more than 1 % from the one asked, is recorded
  with a warning in its decision (`warnings`): the record never shows such a lens as a plain step.
- The flow's lens is the lens the same blocks give run in the same order on the same answers, exactly.
- A group is a thin solve with catalogue glasses, a brick with model glass (its focal length, F-number, field and
  Petzval target filled from the layout and the budget when it takes them), a chain of surface rules, or the two
  groups solved together by the book's construction; the stop may be placed on a surface or midway between two
  groups.

**On violation.** An answer with an unknown key, the wrong number of groups or a value of the wrong kind is refused
where it enters, the flow left at its question with the reason and an example. A step a block refuses sends the
flow back to its question, with the block's reason (`sent_back`).
