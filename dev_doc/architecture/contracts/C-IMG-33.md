---
id: C-IMG-33
title: Two separated thin groups (the Petzval rule of thumb shares the marginal ray's deviation equally, and the second group's coma from the stop-shift condition cancels the astigmatism) agree with the structural combination of thin components
parties:
  provides: imaging_algebra (core optical_elements/imaging/two_group.py: petzval_rule_of_thumb, astigmatism_free_coma)
  relies:   two_group.TwoGroup (rays, conjugate factors, combine), structural (Structural, combine, SeidelSums.stop_shifted) (core)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/two_group.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_two_group.py::test_the_second_groups_coma_cancels_the_astigmatism
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_two_group.py::test_the_petzval_rule_of_thumb_shares_the_deviation
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.6
---

# C-IMG-33 — Two separated thin groups

**Assumptions.**
- Two thin groups in air, the object at infinity, the stop at the first
  group.
- Each group free of spherical aberration (S_I = 0), so that moving the stop
  changes its astigmatism only through its coma.
- The core's sign: the invariant 𝒦 and the stop shift S̄ = ȳ/y of
  `SeidelSums.stop_shifted`. Texts that write H and E have H² = 𝒦² and
  HE = ȳ/y.

**Guarantees.**
- **The rule of thumb** (`petzval_rule_of_thumb`): (f_A, f_B, d) = (2f, f, f).
  `TwoGroup` gives it the focal length f, and the marginal ray is deviated
  by the same y₁K/2 at both groups.
- **The astigmatism-free coma** (`astigmatism_free_coma`):
  S_II,B = −𝒦²(K_A + K_B)/(2ȳ_B/y_B).
  - With the first group carrying −S_II,B, the system has S_I = S_II =
    S_III = 0 when its two groups are combined by `TwoGroup.combine`
    (Table A3.7's combination of thin components).
  - S_IV is then 𝒦²ΣK/n.
- **Refusals**:
  - A focal length that is not positive, for the rule of thumb.
  - A second group at the stop (ȳ = 0), where its coma cannot change the
    astigmatism.

**Not covered.**
- Thick groups and real rays. The listings that use the rule are judged by
  real rays in the notebook, not here.
- Groups with spherical aberration. Their stop shift adds S̄²S_I to the
  astigmatism.

**Why silent.** The coma's sign follows the chief ray's side of the axis at
the second group. With the texts' H and E read in the core's sign, or the
stop shift taken as −ȳ/y, the coma comes out the right size and the wrong
sign. The astigmatism then doubles instead of cancelling.

**Checked by.**
- `test_imaging_two_group.py`:
  - the rule of thumb's focal length and equal deviations;
  - the coma, with its opposite in the first group, combined to zero
    S_I-S_III and the expected S_IV;
  - the refusals.
- The notebook `48_p5_petzval_and_telephoto` reads a textbook's examples and
  listings (private).
