---
id: C-FREEFORM-01
title: A free-form face is a height field z = S(x, y), a tensor-product B-spline on clamped knots, exact to its polynomial degree, handed on as a plain dict
parties:
  provides: nonimaging_design (optical_elements.freeform.BSplineSurface, basis)
  relies:   a 3D design's free-form faces (separable Köhler arrays, SMS 3D faces) and their trace in Optiland (C-BRIDGE-20)
binds: nonimaging_design (optical_elements/freeform/bspline.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_freeform_bspline.py::test_c_freeform_01_interpolation_reproduces_a_quadratic_exactly
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_freeform_bspline.py::test_c_freeform_01_the_basis_is_scipys; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_freeform_bspline.py::test_c_freeform_01_the_dict_round_trips_and_bad_input_is_refused
tracked_by: null
conflicts_with: null
refines: null
rationale: KC2
since: 0.4
---

# C-FREEFORM-01 — A free-form face as a B-spline height field

**Assumptions.** A face that is a graph over a plane: z = S(x, y) over a
rectangle. A face folding over itself is not one.

**Guarantees.**
- **The surface.** S(x, y) = Σ c_ij N_i,p(x) N_j,q(y), with N the B-spline
  basis on clamped, non-decreasing knots (the first and last repeated p + 1
  times), over the knots' rectangle. The sag is linear in the control
  heights c_ij, and lies between the smallest and the largest of them.
- **The basis** is the Cox–de Boor recursion, values and derivatives, equal
  to scipy's `BSpline` to 1e-12, a partition of unity on the whole domain,
  the right end included.
- **Exact to its degree.** `interpolate` (knots by averaging, The NURBS
  Book eq. 9.8) reproduces any polynomial of degree up to (p, q), with its
  derivatives and normal, to round-off.
- **The dict.** `to_dict` gives `{"type": "bspline_sag", "degree": [p, q],
  "knots_x", "knots_y", "heights"}`; `from_dict` reads it back unchanged.
  The Optiland bridge reads this dict without importing the library.

**Invariants.** Knots not clamped, a control net of the wrong shape, a
degree below 1, a point outside the domain, or a dict of another type raise
`ValueError`.

**Units and frames.** The design's length unit; x, y, z in the surface's own
frame, z the height.

**If the assumption is violated.** A folded face cannot be written as one; it
needs a parametric surface, not built.

**Checked by.** `test_freeform_bspline.py`.
