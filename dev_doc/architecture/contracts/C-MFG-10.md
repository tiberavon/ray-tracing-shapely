---
id: C-MFG-10
title: A tolerance Monte Carlo names its distributions and runs at least end_point and parabolic; each tolerance is applied as a named perturbation of the design
parties:
  provides: manufacturability (analysis.tolerance_mc.tolerance_mc, tolerance_sensitivity; manufacturing.perturb, tolerances)
  relies:   a tolerance yield and its cost (cost.yield_costs), the over-tight specification rule, the designer and the moulder
binds: manufacturability (analysis/tolerance_mc.py, perturb.py, tolerances.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_mc_requires_end_point_and_parabolic; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_mc_names_its_distributions_and_keeps_patterns; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_draws_are_optilands; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_a_scaled_face_keeps_its_aperture; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_shift_decenter_wedge_move_the_vertex; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_a_circle_scaled_becomes_its_conic; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_perturbation_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_tolerance_axes; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_sensitivity_ranks_decenter_first; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_decenter_2d_against_optiland
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_tolerancing.py::test_mc_requires_end_point_and_parabolic
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-MFG-10 — a tolerance Monte Carlo says how it drew its parts

**Assumptions.** A glass with a revolve axis (declared, or given) whose
optical faces cross it, with a straight span between two faces; a scene
whose light reaches a receiver segment; a tolerance set from `tolerances`
(Schaub Tables 4.2 and 5.5, Pfeffer Table 2.3, Mäkinen Table 8.5) and a
physical scale.

**Guarantees.**
- **Named distributions, at least two.** `tolerance_mc` runs one set of
  parts per distribution it names, and refuses, before any trace, a run
  without `end_point` and `parabolic` (Schaub §4.3.5: replicated parts are
  not uniformly distributed) or with a name it does not know. Its result
  names each distribution with its yield. The draws are Optiland's: the same
  generator gives the same deviations.
- **Each tolerance a named perturbation.** An entry becomes one axis per
  face (or one for the element) in a traced mode, with how its cell became
  the limit; an entry not traced is listed with the reason (one wavelength,
  no surface error model, a cosmetic grade, a derived quantity).
- **The modes do what they say.** A scaled face's vertex radius is R(1 + v)
  and its aperture is kept (a circle becomes the conic with
  K = (1 + v)² − 1); a shift moves the face along its vertex normal; a
  decenter across the axis; a wedge turns it about its vertex; the design
  itself is not changed.
- **Sensitivity first.** `tolerance_sensitivity` traces each axis alone at
  its limits, and the radius as springing (both faces together, Schaub
  §4.4.1), ranked by their use of the specification.
- **Patterns kept.** The first parts' patterns are kept, and the worst
  part's.
- **2D against 3D.** On Chaves Example 9.1's RR lens, the chief-ray shift per
  unit decenter of a face is the same in the 2D twin (the fitted faces) and in
  Optiland's sequential model of the revolved lens; the design's differs by
  the fit's effect; the centroids are reported side by side, the same order
  of magnitude, not equal.

**Not covered.** Surface form and irregularity (no fringes-to-slopes
model), roughness (no scatter), dispersion (one wavelength), the diameter;
a part's other perturbations than a face's (a gate's flow lines, sink,
shrinkage: the process errors). The 2D centroid is not the 3D one: the 2D
section has no sagittal rays.

**Checked by.** `test_manufacturing_tolerancing.py`.
