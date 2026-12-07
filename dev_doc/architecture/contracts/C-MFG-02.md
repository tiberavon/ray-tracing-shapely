---
id: C-MFG-02
title: Cooling, cycle and cost are bands with every input's source and mark, never one number given as a quote
parties:
  provides: manufacturability (thermal.cooling_estimate, cycle_estimate; cost.cost_band; estimate.estimate_part)
  relies:   every caller of a cycle or cost estimate; the reports that print them
binds: manufacturability (thermal.py, cost.py, estimate.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_band_is_ordered_and_sourced; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_precision_floor_is_schaubs; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_cost_band_contains_the_ends; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_bare_number_and_wrong_unit_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_price_missing_raises_and_override_is_kept; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_estimate_of_a_revolved_pmma_rxi
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_cost.py::test_estimate_of_a_revolved_pmma_rxi
tracked_by: null
conflicts_with: null
refines: C-MFG-08
rationale: KD1
since: 0.4
---

# C-MFG-02 — cooling, cycle and cost are bands, each input sourced

**Assumptions.** The part has a cooling wall in mm (a `PhysicalScale` was
given, `C-MFG-14`) and a material with at least one `ThermalBlock`.

**Guarantees.**
- **A band.** `cooling_estimate` and `cycle_estimate` return a `Band`
  (low ≤ high) over the material's thermal blocks (assumed and fitted), the
  fixed time and, for a precision part, Schaub's 45–90 s floor. `cost_band`
  returns the cost's spread over the cycle band and any input ranges, with
  low ≤ 5 % ≤ median ≤ 95 % ≤ high, inside the deterministic costs at the
  band's ends.
- **Every input sourced.** Each cost input is a `Constant` with its unit,
  source and mark: Mäkinen Table 8.1's generic values `assumed`, Table 8.3's
  prices `cited`, the caller's `override`. A bare number, a unit that is
  not the input's, an unknown input and a share outside (0, 1] are refused.
- **No proxy.** A material without a thermal block, or without a price, is
  refused by name; an `Override` in its unit is the way to give one.
- **Said where it is weak.** `estimate_part`'s description starts with the
  scale and notes a weight without runner and sprue, and inputs that are all
  the generic table's.

**Not covered.** Whether the generic inputs fit a given moulder: a quote
replaces them. The cycle of a material with no thermal data (COP) is not
estimated.

**Checked by.** `test_manufacturing_cost.py`: the bands' order and
sources, the precision floor, the cost band inside its ends, the refusals,
and the estimate of a revolved PMMA RXI.
