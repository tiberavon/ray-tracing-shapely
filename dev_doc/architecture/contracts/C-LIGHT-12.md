---
id: C-LIGHT-12
title: The light recipe as a flow - one box per step of designing a nonimaging optic on the light (the source, the task and its étendue limit, the route, the design, read in 3D, shaped on the light, lenses in turn, the field, the LED's place, the claims), each decision recorded with the design it made, the flow's design the design the same blocks give in the same order
parties:
  provides: optiland_scene_bridge (light_recipe.py: LightRecipeFlow, run_light_recipe; the flow kind light_recipe, registered by agentic.register)
  relies:   C-FLOW-01's machine; C-LIGHT-11's blocks (led_package, setup_source, light_task, route, trace_on_light, light_reading, plane_light, design_on_light, lenses_on_light, field_on_light); the bridge's light_jobs (top_along, the lenses' sequential reading); C-FLOW-04's stored sweep for the long steps
binds: optiland_scene_bridge (ray_tracing_shapely_optiland/light_recipe.py)
port: P-FLOW-RUN
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_light_recipe.py::test_the_flow_s_design_is_the_blocks_design_in_the_same_order; src-python/ray_tracing_shapely_optiland/tests/test_light_recipe.py::test_every_box_is_on_record_and_the_lenses_stand_past_the_cup
witness: src-python/ray_tracing_shapely_optiland/tests/test_light_recipe.py::test_a_wrong_answer_is_refused_and_a_failed_step_sends_back
tracked_by: null
conflicts_with: null
refines: C-LIGHT-11
rationale: KC10
since: 0.7
---

# C-LIGHT-12 — The light recipe as a flow

**Assumptions.** A source the light blocks take (`led_package` or
`setup_source`); a task `light_task` takes; a design made by a block that
gives a scene entry, round about an axis it names (a place of the design, or a
point and a direction). Lenses are shaped on spots, one position per distance.

**Guarantees.**
- **The blocks' design, in their order.** Each working box calls the light
  blocks (`C-LIGHT-11`) with its answer, as a canvas would wire them: the
  design the flow ends with, and its reading at each distance, are what the
  same blocks give run in the same order on the same answers, to the last bit.
- **The limit first.** The task's box states the étendue limit (`route` on the
  source's étendue) before any optic; the route's box records the approaches
  in order with their reason.
- **Lenses in turn.** Each round shapes the lenses on the design's light at its
  top (`plane_light`, `lenses_on_light`), places each position's lenses on the
  axis past the top by their gaps, reads the chain in 3D at each distance with
  its own lenses, then searches the design through the lenses
  (`design_on_light` with `lenses`: sequential, as the lenses were shaped, the
  design kept below the first lens). The rounds stop when the search gains
  under two standard errors, or when they run out; a design that gains is kept.
- **On record.** Every box is a step with its decision and its answer; a
  working box writes the design it made (its scene entries) to
  `steps/<nn>_<box>.json`; the result holds every step, the shares (of the
  chip's light and of the light leaving its package, with their errors), the
  rounds, the lenses, the field's report and the claims; `design.json` the
  entries.
- **Claims against a reference.** Each distance's share is held against the
  reference's value within three standard errors and the tolerance: equal to
  it (`sense` "equal"), or no worse than it (`sense` "at_least", for a search
  that may do better); every step ending no worse than its start is claimed too.
- **Refused where it enters.** An unknown key, a reference with another number
  of values than distances, an LED shift that is not a distance over 0, a
  shift for a source that is not a package: refused with the reason. A step a
  block refuses sends the flow back to its question with the block's reason.
- **Stored, read back.** The long steps (the search, the lenses, the field) are
  the blocks' stored sweeps in the flow's runs folder: the same answers read
  them back.

**Not covered.** Bricks for the design's faces (the design is one block's
entry); a ray file in place of the package; the cost of the parts; lenses on
a beam; the field's workers off this machine.

**Checked by.** `test_light_recipe.py`; demonstrated in a featuring notebook
that replays a design made before by hand, its numbers set beside the
original's.
