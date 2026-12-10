---
id: C-ECON-02
title: A cost per watt divides a part's cost band by a traced delivered power with its noise, never by an ideal one
parties:
  provides: manufacturability (design_economics.design_economics, design_economics.CostOfLight, design_economics.write_result)
  relies:   C-ECON-01 (the delivered power); estimate_part (the cost band, Mäkinen's model)
binds: manufacturability (analysis/design_economics.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_02_cost_per_watt_needs_a_traced_power
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_02_cost_per_watt_needs_a_traced_power
tracked_by: null
conflicts_with: null
refines: C-ECON-01
rationale: KD1
since: 0.4
---

# C-ECON-02 — A cost per watt is a traced one

**Assumptions.** A part's estimate (`estimate_part`: its cost band) and the
power a trace of the design delivered (`Delivered`, `C-ECON-01`).

**Guarantees.**
- € per part is the cost band's 5 %, 50 % and 95 % points; a module adds its
  parts (each times its count), its assembly and what is bought in, and
  says its band is wider than its own (the parts' points summed).
- € per watt is that band over the delivered power, its ends widened by
  twice the power's noise.
- An ideal power (a number, not a `Delivered`), a power traced with no
  rays, or a cost that is not an estimate's band are refused.
- `write_result` refuses a record without its example, its setups and its
  economics.

**Not covered.** The cost's own inputs (Mäkinen's Table 8.1, assumed); a
moulded reflector's shell and coating (`C-MFG-20`).

**Checked by.** `test_common_setups.py`.
