---
id: C-IMG-55
title: The general lens blocks - each one step of a design on any lens (read a listing, a first-order layout, a thin solve, a join, glass chosen, thickened, its tables, its tolerances), edit_lens doing what the five operation blocks do with each operation taking only its own inputs, and a staged merit function run stage by stage
parties:
  provides: imaging_agentic (lens_general.py: lens_from_listing, first_order_layout, thin_solve, join_lens, choose_glass, thicken_lens, lens_tables, lens_tolerance, merit_function, index_of, specification_of, nearest_glass; lens_blocks.py: edit_lens and EDITS, two_doublet_lens's layout and its construction's numbers, the type merit, optimise_lens's merit input, scale_lens, reverse_lens, split_lens_element, bend_lens_element, reaim_lens and lens_offsets as edit_lens's operations)
  relies:   C-IMG-54's steps; C-IMG-50's bricks for the layout and the solves; C-IMG-47's optic_of and prescription_of; C-IMG-48's database; lens_tolerance.sensitivity; lens_operations; lens_design.optimise_rms; Optiland's catalogue for the glasses' indices
binds: imaging_agentic (ray_tracing_shapely_optiland/lens_general.py, ray_tracing_shapely_optiland/lens_blocks.py)
port: P-LENS-MERIT
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_a_thin_solve_keeps_its_checks_with_the_catalogue_glasses; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_a_group_s_own_focal_length_may_be_negative; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_thicken_holds_the_focal_length_in_optiland; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_join_lens_takes_a_brick_and_a_record_on_one_list; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_choose_glass_takes_the_nearest_and_reports_the_focal_length; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_edit_lens_does_what_the_five_blocks_do; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_the_record_edits_keep_the_focus_or_refocus; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_a_staged_merit_runs_each_stage_and_refuses_other_settings; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_lens_from_listing_reads_a_record_rows_and_a_file; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_first_order_layout_meets_its_checks_and_refuses_another_forms_input; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_lens_tables_and_lens_tolerance_answer_on_the_lens
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_edit_lens_refuses_an_input_its_operation_does_not_take_or_lacks; src-python/ray_tracing_shapely_optiland/tests/test_lens_blocks.py::test_the_construction_block_wires_the_groups_and_refuses; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_a_lens_on_axis_only_has_metrics_and_no_distortion; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_the_steps_template_is_a_complete_graph; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_the_recipe_template_is_a_complete_graph; src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_a_thin_solve_and_a_join_read_a_layout
tracked_by: null
conflicts_with: null
refines: C-IMG-54
rationale: KC9
since: 0.7
---

# C-IMG-55 — The general lens blocks

**Assumptions.** A lens on a wire is the bridge's `Lens` (its specification, its Optiland optic, its steps). A
block never changes the lens it is given. Catalogue glasses are read from Optiland's catalogues.

**Guarantees.**
- `thin_solve` solves at each catalogue glass's n_d and V_d (the achromat or Cooke triplet brick), every check
  holding, then gives the lens the catalogue's glasses: its focal length the one asked (the specification's, or a
  group's own, negative for a negative group) to 10^-9 in Optiland.
- `thicken_lens` holds the focal length to 10^-9 in Optiland; `join_lens` takes bricks and records on one list, and a layout's separation as its space;
  `choose_glass` takes the nearest glass in (n_d/index_step, V_d/abbe_step), reports the focal length before, swapped
  and after, and when held scales the lens back to the focal length it had; `first_order_layout` meets its rule's checks; `lens_from_listing` reads a record, a book's rows or a
  file (.json, .zmx) and reads the specification from the record when none is given; `lens_tables` answers the
  database's schema and one read-only query, its Seidel tables traced with the chief ray asked (paraxial or aimed,
  C-IMG-29); `lens_tolerance` is `sensitivity`.
- `two_doublet_lens` takes f_A and d, or a `first_order_layout`'s layout (its groups' focal lengths and
  separation), not both; its `construction` gives its numbers in words and, under `numbers`, as numbers (f_A,
  f_B, d, shapes, curvatures, residuals, thin wave coefficients). `lens_metrics` answers for a lens on axis only,
  its distortion 0.
- `edit_lens(lens, op, ...)` with op scale, reverse, split, bend or reaim gives the same record as `scale_lens`,
  `reverse_lens`, `split_lens_element`, `bend_lens_element`, `reaim_lens` (and decentre as `lens_offsets`),
  which stay registered as those operations; each op takes only its own inputs (`EDITS`) and refuses another's.
- `merit_function` chains stages (`before`); `optimise_lens(merit=...)` runs them in order, one step each, and
  refuses a merit with its own settings changed.

**On violation.** An input the operation or form does not take, a missing one, a glass not in its catalogue, a query
that is not a SELECT, an unknown tolerance raise `BlockTypeError`, naming the block.
