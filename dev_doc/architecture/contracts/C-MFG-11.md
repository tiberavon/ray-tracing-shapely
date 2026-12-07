---
id: C-MFG-11
title: A what-if from numbers takes the moulding calculator's call and answers with this component's corrected models, labelled source "numbers"
parties:
  provides: manufacturability (compat.assess_from_numbers; the dfm_check agent tool)
  relies:   a designer or agent asking before any optic exists
binds: manufacturability (compat.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_the_calculators_demonstration_cases; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_numbers_are_checked; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_the_tools
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_rules.py::test_the_calculators_demonstration_cases
tracked_by: null
conflicts_with: null
refines: C-MFG-02
rationale: KD1
since: 0.4
---

# C-MFG-11 — a what-if from numbers, with the calculator's call

The calculator this component replaces (another agent's `sms_optics_mfg.py`)
answered from a diameter, a centre and an edge thickness. Its call is kept
for questions asked before any optic exists; its answers are not.

**Assumptions.** The centre thickness is the thickest wall, and is taken as
the cooling wall: from numbers there is no outline to measure (an RXI's is a
ring off the axis). The weight is a disc of the diameter and the mean
thickness [assumed].

**Guarantees.**
- **Labelled.** The result, and its rules' result, say `source="numbers"`.
- **The calculator's three demonstration cases** give these findings:
  - 25 mm RXI, PMMA: GATE_EDGE, HIGH_WATER_ABS, COOLING_WALL, ASPECT_RATIO,
    TWO_TRACE_PROFILOMETRY, RXI_MIRROR_MASKING;
  - 50 mm RXI, COP (mirrorless): GATE_EDGE, WALL_RATIO, COOLING_WALL,
    ASPECT_RATIO, TWO_TRACE_PROFILOMETRY;
  - 15 mm RR, PMMA: GATE_EDGE, HIGH_WATER_ABS, ASPECT_RATIO,
    TWO_TRACE_PROFILOMETRY.
- **The calculator's cycles inside the band** where the material has thermal
  data (162.8 s at 7 mm and 29.5 s at 2.5 mm of PMMA).
- **Its corrections kept.** No flange-TIR finding from the optic type alone;
  no mirror-masking finding on a mirrorless RXI; no PMMA proxy for COP (no
  cycle, no cost, and a note saying why); water uptake judged for every type;
  the region accepted and not used (regional factors have no source); the
  cost is Mäkinen's, not linear in the diameter.
- **The rules that need a design** (edge break, flat faces, undercuts, flow,
  features) are listed as not checked.

**Not covered.** Whether the numbers describe a real design: the design's
own measures (`manufacturability_report`) replace them once it exists.

**Checked by.** `test_manufacturing_rules.py`: the three cases, the
refusals, the `dfm_check` tool.
