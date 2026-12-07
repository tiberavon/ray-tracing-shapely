---
id: C-MFG-15
title: The cost model reproduces Mäkinen's worked examples from their published inputs
parties:
  provides: manufacturability (cost.part_cost, moulding_cost, tooling_cost, coating_cost, capacity, module_cost, yield_costs; analysis.fresnel_trade)
  relies:   every cost estimate and comparison built on the model
binds: manufacturability (cost.py, analysis/fresnel_trade.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_table_8_1_to_four_digits; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_table_8_4_parts_from_table_8_3; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_table_8_4_modules; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_table_8_2_four_cavity_moulding; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_tooling_over_a_small_volume_and_a_used_up_mould; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_sensitivity_ranking; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_cavities_against_volume; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_section_8_9_yield_to_cost; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_fresnel_trade.py::test_the_module_formula_gives_makinens_figure; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_fresnel_trade.py::test_each_row_is_consistent; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_fresnel_trade.py::test_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_table_8_1_to_four_digits
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-MFG-15 — Mäkinen's worked examples reproduced

**Assumptions.** Mäkinen's equations (Handbook of Plastic Optics, Ch. 8:
eq. 8.1, 8.4–8.9), with the year as 48 weeks and the batch as the volume
where that is smaller.

**Guarantees.**
- **Table 8.1**: tooling 0.0460, material 0.0500, machine 0.3950, labour
  0.1121, tool R&M 0.0032, indirect 0.3573, moulding 0.9176, coating 0.2104
  €/piece, total 1.17; capacity 1 047 a day, 7 326 a week, 29 303 a month,
  351 631 a year.
- **Table 8.4 from Table 8.3**: the six parts' tooling, moulding, coating and
  total to three decimals, and the three modules (1.37, 1.064, 1.50 €) with
  their assembly times.
- **Table 8.2's four-cavity moulding row** over volumes 1 to 10⁶, within
  0.6 %.
- **Fig. 8.3's ranking**: yield, cycle, cavities, uptime and machine rate
  move the moulding cost most. Its plotted values do not reproduce from the
  published inputs, and are not tested.
- **§8.9's yield-to-cost** (`yield_costs`): tolerance yields of 90, 98 and
  100 % on Table 8.1's prism (240 s, 1.8 g, 25 €/kg) give moulding costs of
  0.92, 0.84 and 0.83 €; the 90 % one is Table 8.1's 0.9176.
- **§8.10's module cost per watt** (`module_eur_per_w`): Fig. 8.16's eight
  points from Figs. 8.13(b) and 8.15(a), within 1 %.
- **§8.10's trade** (`fresnel_trade`): each design's thickness is its base and
  deepest groove, its €/W the formula of its own moulding cost and traced
  transmission, a square lens's mass 4/π the round one's. Mäkinen's trend
  itself (thinner and cheaper with the rings, less light, an interior €/W
  minimum) is a capability, traced in notebook B.

**Not covered.** §8.10's own numbers: its focal length and cell are not
given and its transmissions are Zemax's; the trend is checked, not the
values (the lowest €/W is at 7 zones here, at 10 rings there). A square
lens is the round one's mass × 4/π. Table 8.2's one-, two- and eight-cavity rows: their inputs
are not published. §8.9's savings, €40 000 and €5 000 over 500 000 parts,
are its rounded costs' differences; from the unrounded costs they are
€36 800 and €8 300, and the test holds the first between €35 000 and
€40 000.

**Checked by.** `test_manufacturing_cost.py`; §8.9 in
`test_manufacturing_tolerancing.py`; §8.10 in
`test_manufacturing_fresnel_trade.py`.
