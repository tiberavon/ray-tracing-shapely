---
id: C-MFG-16
title: Every design-for-moulding rule names its source, threshold and mark; a rule whose measure is missing is reported as not checked; the clear aperture is traced
parties:
  provides: manufacturability (rules.RULES, rules.LENS_RULES, rules.dfm_check, rules.measure, report.manufacturability_report, analysis.clear_aperture)
  relies:   'every reader of a report: designer, moulder, agent'
binds: manufacturability (rules.py, report.py, analysis/clear_aperture.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_every_rule_names_its_source_and_mark; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_lens_rules.py::test_lens_rules_run_on_a_lens_element_and_not_on_another_part; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_a_threshold_changes_by_an_override_in_its_unit; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_the_rxi_gated_at_its_rim; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_the_clear_aperture_is_traced; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_a_smaller_led_narrows_the_clear_aperture_on_the_same_outline; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_the_clear_aperture_refuses_what_it_cannot_trace; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_kohler_blends_against_the_tool; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_the_report_starts_with_the_scale; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_spec_too_tight
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_the_rxi_gated_at_its_rim
tracked_by: null
conflicts_with: null
refines: C-MFG-08
rationale: KD1
since: 0.4
---

# C-MFG-16 — the rules say where they come from, and what they did not check

**Assumptions.** The measures are those of `rules.measure` (on a design) or
of `compat` (from numbers).

**Guarantees.**
- **Sourced.** Each rule in `RULES` names its source, its mark and its
  action; a threshold is a `Constant` with a unit, a source and a mark:
  `cited` where the book gives the number (Schaub's 1 mm edge break and
  20 µm zone width, Pfeffer's 90 % clear aperture, 5:1 ratio and 75 mm
  diameter), `assumed` where it gives the rule only. A finding carries the
  threshold it was judged against.
- **Changed with a source.** A threshold is changed by an `Override` in its
  unit; a bare number, another unit and an unknown rule are refused.
- **Never passed silently.** A rule whose measure is missing (no gate, no
  trace, no volume, no thermal data) is reported as not checked, with what it
  needs; the over-tight specification rule without a tolerance sensitivity
  is one of them.
- **A lens element's rules where there is a lens element.** `LENS_RULES`
  (Sasián §17.3, cited: a positive lens's centre-to-edge ratio 3.2 and edge
  0.32 mm, a negative lens's thickest-to-centre ratio 2.7 and centre
  0.27 mm) read `Measures.profile`, an element's thickness over its clear
  aperture. `dfm_check` runs them by default only on measures that carry a
  profile: a part that is not a lens element is not reported against them.
  Named explicitly, they run, and without a profile are reported as not
  checked, as any rule is.
- **The clear aperture is traced.** `clear_aperture` traces the scene's
  sources and measures where the kept light meets each surface (a run of
  spans without a corner); the edge break is the distance from that light to
  the surface's end. A smaller source narrows it on the same outline. With
  the clear aperture, the flat-face rule judges only the faces the light
  uses.
- **The report starts with the scale**, then the cycle and cost, then the
  findings, critical first, then the rules not checked.

**Not covered.** A sampled trace gives a lower bound of the clear aperture:
more rays can only widen it. The flange-TIR rule (it needs a stray-light
trace) is not in the registry yet.

**Checked by.** `test_manufacturing_rules.py`; the over-tight
specification rule in `test_manufacturing_tolerancing.py`; the lens rules in
`test_manufacturing_lens_rules.py`.
