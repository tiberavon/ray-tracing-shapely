---
id: C-EYE-07
title: iec62471.classify_measurement's blue-light risk-group comparison uses IEC 62471's own Table 6.1 limits, so a small source is Exempt up to 1.0 W/m^2, not the 0.01 W/m^2 of a duration lookup
parties:
  provides: eye_safety (iec62471.py's classify_measurement / blue_light_classification_limit)
  relies:   any caller of classify_measurement; eye_safety_classification_flow (_compute_limit, the limits it shows); blocks (classify_iec62471, through the flow)
port: P-HAZARD-ROUTINES
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety.py::test_blue_light_classification_limits_match_table_6_1; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety.py::test_blue_light_classification_limit_unknown_group_raises; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety.py::test_mpe_blue_light_keeps_the_directive_value_for_a_stabilised_eye; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety.py::test_classify_measurement_small_blue_source_exempt_up_to_1_w_m2; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety_classification_flow.py::test_iec62471_flow_parity_small_blue_source_exempt; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety.py::test_blue_light_classification_limit_fixed_eye_changes_one_cell; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety.py::test_blue_light_viewing_unknown_value_raises; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety.py::test_classify_measurement_fixed_eye_small_source; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety_classification_flow.py::test_iec62471_frame_input_requires_blue_light_viewing_for_a_small_source; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety_classification_flow.py::test_iec62471_flow_blue_light_rule_parity; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety_classification_flow.py::test_iec62471_intake_flow_asks_blue_light_viewing_for_a_small_source; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_chain.py::test_classification_blue_light_viewing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety_classification_flow.py::test_blue_light_field_of_view_per_group; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety_classification_flow.py::test_blue_light_value_for_group_picks_the_groups_field; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety_classification_flow.py::test_iec62471_flow_blue_light_per_field_of_view; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_safety_classification_flow.py::test_iec62471_flow_blue_light_per_field_refusals
witness: null
tracked_by: null
conflicts_with: null
refines: C-EYE-06
rationale: KD5
since: 0.5
---

# C-EYE-07 — The lamp standard's blue-light risk groups use the standard's own table

**Assumptions.** None on the caller. The caller still gives blue light in the
form α selects: a radiance for α ≥ 11 mrad, an irradiance below.

**Guarantees.** `classify_measurement`'s blue-light comparison uses the
emission limits of the standard's Table 6.1 for each risk group:

| Risk group | α ≥ 11 mrad, L_B, W/(m²·sr) | α < 11 mrad, E_B, W/m² |
|---|---|---|
| Exempt | 100 | 1.0 |
| Risk group 1 | 10 000 | 1.0 |
| Risk group 2 | 4 000 000 | 400 |

Five cells are `mpe_blue_light` at the group's reference duration, so they
cannot drift out of step with it. The sixth, a small source's Exempt limit, is
Table 6.1's own value (Eq. 4.7b, t > 100 s). The state-machine flow and the
`classify_iec62471` block (which runs the flow) show the same limits, from the same function.

**The viewing condition.** A small source's blue light can also be classified
for an eye held still on it (ophthalmic instruments, surgery), where IEC 62471
Note 2 to 4.3.4 and the Directive's indices (e)/(f) keep 0.01 W/m². The choice
is the caller's, named `blue_light_viewing`, one of `"table_6_1"` and
`"fixed_eye"` (`iec62471.BLUE_LIGHT_VIEWINGS`):

- `blue_light_classification_limit` and `classify_measurement` take it, with
  `"table_6_1"` as the default. `"fixed_eye"` changes one cell only, a small
  source's Exempt limit (0.01 W/m², `mpe_blue_light` at 10 000 s, its
  `LimitResult` citing Note 2). Every other cell is the same under both.
- The classification flow **requires** it in its payload whenever blue light
  applies and α < 11 mrad, and refuses the payload without it: it is a
  judgement about how the source is used, not a value to assume. Its own
  state, `select_blue_light_rule`, records the rule on every run (or that no
  choice was needed), and `determine_risk_group` and `inputs.json` record it
  too. The intake flow asks it (`awaiting_blue_light_viewing`) only where it
  is required.
- The `classify_iec62471` block runs the flow (`C-EYE-09`), so it requires
  the rule where the flow does, with no default, and reports `blue_light_rule`
  as the run recorded it (None where no choice applied).

The flow, the direct call and the limits shown agree under either rule
(`C-EYE-05`), since all three call the same function with the same value.
An unknown value is refused everywhere.

**The field of view of a large source's radiance.** The standard averages a
large source's blue-light radiance over a field that grows with the exposure
time (§4.2.2, footnote to Table 6.1): 0.1 rad for Exempt (10 000 s), 0.011 rad
for risk groups 1 and 2 (100 s and 0.25 s); `blue_light_field_of_view_rad`
gives it. One radiance for every group is right only if the field does not
change it. A radiance measured over 0.011 rad is too strict for Exempt, one
measured over 0.1 rad too lenient for risk group 1. So the radiance may also
be given per field, `{field_rad: radiance}` to `classify_measurement`, and
`{"100 mrad": ..., "11 mrad": ...}` (an angle as key) in the flow's payload.
Each group is then compared with the radiance over its own field
(`blue_light_value_for_group`). The flow's event for each group records the
value it compared and `field_of_view_rad`. Both fields must be given; a small
source (one irradiance, no field) refuses the per-field form. One value stays
valid, for every group, as before.

**Invariants.** `mpe_blue_light` is not changed by this contract: as an exposure
limit it is Directive 2006/25/EC's, with 0.01 W/m² beyond 10 000 s, which IEC
62471 keeps for an eye held still (Note 2 to 4.3.4).

**Units and frames.** W/(m²·sr) for a large source, W/m² for a small one.

**If the assumption is violated.** Silent, and it was (`KW-EYE-03`). The earlier
code looked up Exempt's reference duration (10 000 s) in `mpe_blue_light`,
which gave 0.01 W/m² for a small source: 100 times stricter than the table, so
a small source between 0.01 and 1.0 W/m² was classified risk group 1 instead of
exempt. Found while checking a light-pipe study's results against the standard's
text.

**Checked by.** Tests in `test_eye_safety.py` that each group's limit matches
the table, at α on both sides of 11 mrad, and a flow test that the flow, the
direct call and the limit the flow shows agree. For the viewing condition:
the fixed-eye limits cell by cell, an unknown value refused, the flow refusing
a small source's payload without it, parity under both rules, the intake
asking it, and the block's port.
