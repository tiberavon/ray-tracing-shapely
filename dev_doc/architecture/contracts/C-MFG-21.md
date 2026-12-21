---
id: C-MFG-21
title: The moulding cost blocks give the cost model's numbers, factor by factor, with every input sourced
parties:
  provides: blocks (moulding_cost: cooling_time, cooling_fem, cycle_time, cost_inputs, tooling_cost, moulding_cost, coating_cost, part_cost, capacity, drying, yield_from_samples, yield_cost, cavity_choice, cost_sensitivity, cost_band, module_cost)
  relies:   a graph or an agent that costs a moulded optic one factor at a time
binds: blocks (blocks/moulding_cost.py); manufacturability (thermal.cooling_band, cycle_from_cooling; cost.TABLE_8_3, makinen_part, tooling_breakdown, cavity_crossovers, machines_for, yield_from_samples, drying, DRYING_TABLE)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_table_8_1_through_the_blocks_to_four_digits; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_table_8_3_s_parts_give_table_8_4_through_the_blocks; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_the_modules_and_the_82_percent_variant; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_cooling_and_cycle_are_the_thermal_functions; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_a_value_in_place_of_a_block_s_changes_every_block; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_the_yield_from_samples_and_its_cost; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_a_crossover_is_where_two_moulds_cost_the_same; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_drying_is_the_function_at_each_end_of_the_cycle; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_refusals_say_why; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_a_graph_runs_cooling_to_cycle_to_cost
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_table_8_1_through_the_blocks_to_four_digits
tracked_by: null
conflicts_with: null
refines: C-MFG-15
rationale: KD5
since: 0.6
---

# C-MFG-21 — The cost model, block by block

**Assumptions.** `C-MFG-15`: the cost model reproduces Mäkinen's worked
examples (Handbook of Plastic Optics, Ch. 8). `C-MFG-02`: a cost from an
uncertain time is a band.

**Guarantees.**
- **Each block is its function.** `cooling_time` and `cycle_time` give
  `cooling_estimate` and `cycle_estimate` exactly; `tooling_cost`,
  `moulding_cost`, `coating_cost`, `part_cost`, `capacity`, `yield_cost`,
  `cost_sensitivity` and `cost_band` give `cost.py`'s numbers exactly. A block
  adds types, refusals and the band, never a formula.
- **A thick part's cooling** (`cooling_time` with a box or a cylinder, and
  `cooling_fem` on a section) is `C-MFG-22`'s, and feeds `cycle_time` as any
  cooling band does.
- **Times are bands, and so are the costs drawn from them.** A cycle is a
  `TIME_BAND` (s); a cost that takes one is given at its two ends
  (`EURO_BAND`, € per piece).
- **Every cost input carries its source and mark** (`COST_INPUTS`): Table
  8.1's (assumed), Table 8.3's six parts (cited), or the caller's with a
  source. A value with no source is refused, as is a price with none.
- **A value in place of a thermal block's replaces it in every block**, marked
  `override`; a material with no block (COP, COC) needs the diffusivity and the
  three temperatures together, with their source: no proxy (`C-MFG-08`).
- **Through the blocks**: Table 8.1 to four digits (0.0460, 0.9176, 0.2104,
  1.17 €; 1 047 a day); Table 8.3's six parts to Table 8.4's three decimals;
  the three modules (1.37, 1.064 €) and §8.8's variant with one AR coating per
  lens (1.11 €); §8.9's yields (0.92, 0.84, 0.83 €).
- **The drying step** (`drying`) is `cost.drying` at each end of the cycle
  band: Shini's guideline rows for PC and PMMA size the hopper (kg/h × drying
  time × 1.2 / bulk density) and the dry air. Its cost per good part needs the
  dryer's power and the electricity price together, each with its source, and
  is set beside the moulding cost, not added to it (the chapter keeps energy
  inside the machine rate). COP has no row and is refused.
- **A crossover volume** (`cavity_choice`) is where the two options' totals
  agree to 10⁻⁵.

**Not covered.** Table 8.2's one-, two- and eight-cavity rows: their inputs
are not published (`C-MFG-15`). What the factors teach (Fig. 8.4's four
curves, the reverse-engineered setup times, the yield's three routes) is shown
in stream 42's notebooks, not tested.

**Checked by.** `test_blocks_moulding_cost.py`.
