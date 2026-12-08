---
id: C-DRW-04
title: The design-for-moulding review travels with the drawing; a review sheet needs one that ran the required rules (clear aperture, edge break, hard-to-mould shapes, aspect ratio, cooling wall, demoulding), and shows each one's verdict, every finding and every rule not checked, with why
parties:
  provides: manufacturability (drawing_spec.review_of, drawing_spec.review_problems, drawing_spec.REVIEW_RULES, review_sheet.review_sheet, review_sheet.rule_verdicts)
  relies:   the moulder reading the review sheet; C-MFG-16's rules and their findings
binds: manufacturability (drawing_spec.py, review_sheet.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_review_sheet.py::test_c_drw_04_no_review_or_a_partial_one_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_review_sheet.py::test_c_drw_04_the_sheet_shows_every_verdict_finding_and_gap
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_review_sheet.py::test_c_drw_04_the_sheet_shows_every_verdict_finding_and_gap
tracked_by: null
conflicts_with: null
refines: C-MFG-16
rationale: KD1
since: 0.4
---

# C-DRW-04 — The design-for-moulding review travels with the drawing, nothing dropped

**Assumptions.** A `DfmResult` of `dfm_check` (`C-MFG-16`) on the part's
measures; the clear aperture, where given, traced (`analysis.clear_aperture`).

**Guarantees.**
- **Kept on the drawing.** A `PartDrawingSpec` keeps its review as
  `review_of` gives it: the rules run, every finding (rule, severity,
  message, action, measured, threshold, source, mark), the rules not checked
  with why, the notes. `validate_drawing` refuses a review that did not run
  every rule of `REVIEW_RULES`: `CLEAR_APERTURE_90` (Pfeffer's 90 %),
  `EDGE_BREAK` (Schaub's 1 mm), `HARD_TO_MOULD` and `ASPECT_RATIO`
  (Pfeffer's hard shapes and diameter to thickness), `COOLING_WALL`,
  `UNDERCUT` (demoulding).
- **Refused without one.** `review_sheet` refuses a drawing with no review.
- **Nothing dropped.** The sheet gives each required rule's verdict: `pass`,
  each finding's severity and message, or `NOT CHECKED` with the measure it
  needed; then every finding, critical first, with its action and source;
  every rule not checked, with why; and the notes. A rule not checked is
  shown as such, never as a pass.

**Not covered.** Whether a finding is acted on: the sheet is for the
moulder's comment. Rules beyond `dfm_check`'s.

**Checked by.** `test_manufacturing_review_sheet.py` (the sheet's text
read back from its pages).
