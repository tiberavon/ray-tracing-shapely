---
id: C-MFG-07
title: The cycle band contains the published cycle and cooling times it is fitted to, and reports the ones it is only compared with
parties:
  provides: manufacturability (thermal.cycle_estimate, CYCLE_DATA, FITTED_THERMAL, FIXED_TIME_S)
  relies:   the cost estimate, which takes its cycle from the band
binds: manufacturability (thermal.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_fitted_block_gives_makinen_fig_8_4; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_fixed_time_is_the_pc_lens_less_its_cooling; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_fitted_data_inside_the_band; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_zeonex_parts_between_pc_and_pmma; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_comparisons_reported_outside_the_band; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_precision_floor_is_schaubs
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_fitted_data_inside_the_band
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-MFG-07 — the cycle band against the published times

A wrong cycle model does not fail: it prints a plausible number of seconds,
and the cost follows it. So the band is held to the data it is built from.

**Assumptions.** Cooling is Mäkinen's eq. 8.2 (a slab cooled from both
faces, k = 1) at the cooling wall; the cycle is a fixed time plus that
cooling, plus Schaub's hold for a precision part.

**Guarantees.**
- **The fits are reproduced.** The `fitted` thermal blocks give Mäkinen
  Fig. 8.4's 4 mm cooling times (PMMA 53 s, PC 27 s); the fixed time,
  13.0–18.3 s, is Mäkinen's PC lens cycle (27 s) less its cooling over its
  walls (2.27–2.88 mm); the precision floor is Schaub's 45–90 s.
- **Each datum is in `CYCLE_DATA` with its role.** Fits lie inside the band.
  Mäkinen's Zeonex parts (lens 2, 35 s; the prism, 240 s) have no thermal
  block, and lie between the PC band's low and the PMMA band's high.
  Comparisons (a simulated thick PC lens, an RXI table from the web) are
  reported outside the band, not fitted to.
- **Each default names its source and mark** (`fitted` for the blocks, the
  fixed time and the floor).

**Not covered.** The thermal properties of Pfeffer's Table 2.2: its
transcription could not be checked against the printed page, so it is not
used. The layered cooling of a thick part is reported per layer, not as a
cycle.

**Checked by.** `test_manufacturing_cost.py`: Fig. 8.4, the fixed time,
every entry of `CYCLE_DATA` by its role, the precision floor.
