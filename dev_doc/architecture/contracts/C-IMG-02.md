---
id: C-IMG-02
title: A thin system's structural coefficients give the Seidel sums Optiland traces from it at vanishing thickness
parties:
  provides: imaging_algebra (optical_elements.imaging: structural, two_group, combine)
  relies:   Optiland's paraxial trace (ray_tracing_shapely_optiland.imaging.prescription_optic); C-IMG-01 (the sign)
binds: imaging_algebra (optical_elements/imaging/)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_imaging_structural_route.py
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_design.py::test_telephoto_construction_meets_its_targets_and_optiland_agrees
tracked_by: null
conflicts_with: null
refines: C-IMG-01
rationale: KD5
since: 0.6
---

# C-IMG-02 — Two routes agree

**Assumptions.** A thin lens's structural coefficients are algebra on its
index, shape and conjugate factors, with no ray traced. The same lens can be
built in Optiland at a thickness of 10⁻⁶ mm.

**Guarantees.**
- For each code path (a thin lens with a remote stop, at finite conjugates,
  two separated thin lenses combined, a conic mirror with a remote stop) the
  structural sums equal Optiland's, in the book's sign, to 10⁻⁶ of the
  largest sum. The thickness alone leaves a few 10⁻⁸.
- A construction solved in the thin model (two doublets for named targets)
  meets those targets when Optiland traces it thin.

**Not covered.** The thick lens: thickening moves the sums, and the
re-solve and the optimiser take it from there.

**Why silent.** A wrong coefficient gives a construction that solves, and a
lens that is worse than it should be, with nothing to say why.

**Checked by.** `test_imaging_structural_route.py`; every case the book's
tables cover is in the example notebooks.
