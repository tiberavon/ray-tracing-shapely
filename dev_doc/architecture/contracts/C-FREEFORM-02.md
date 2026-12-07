---
id: C-FREEFORM-02
title: A height-field face is a NURBS exactly, its control points at the Greville abscissae and its knots on [0, 1], folds and jumps carried as they are and named
parties:
  provides: nonimaging_design (optical_elements.freeform.nurbs_net, NurbsNet, creases, greville)
  relies:   a free-form face handed to CAD or to Optiland's sequential NurbsGeometry as a NURBS (C-BRIDGE-21), and a polynomial fit told what it cannot hold (C-MFG-19)
binds: nonimaging_design (optical_elements/freeform/export.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_freeform_export.py::test_c_freeform_02_the_net_is_the_face; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_freeform_export.py::test_c_freeform_02_the_vertex_and_the_creases
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_freeform_export.py::test_c_freeform_02_the_net_is_the_face
tracked_by: null
conflicts_with: null
refines: C-FREEFORM-01
rationale: KD5
since: 0.4
---

# C-FREEFORM-02 — A height-field face is a NURBS, exactly

**Assumptions.** A `BSplineSurface` (`C-FREEFORM-01`): z = S(x, y) over a
rectangle, clamped knots of any interior multiplicity up to p + 1.

**Guarantees.**
- **Exact.** `nurbs_net` gives the parametric B-spline with control points
  (ξ_i, η_j, h_ij), ξ and η the Greville abscissae, unit weights, and the
  knots mapped onto [0, 1]: its point at (u, v) is the face's point at
  x = x0 + u (x1 − x0), y = y0 + v (y1 − y0), to rounding (1e-13), because a
  clamped spline reproduces a linear function (Marsden's identity). It holds
  on uneven knots, across a fold (multiplicity p) and a jump (p + 1).
- **Placed.** The net is relative to a vertex: (0, 0) and the face's height
  there, or the rectangle's centre if (0, 0) is outside it, or a given
  (x, y) inside it; in design units, or in mm with a `PhysicalScale`
  (`C-MFG-14`), every length times the scale. `optiland_kwargs` are
  Optiland's `NurbsGeometry` arguments; `to_dict` plain data, its weights
  1.
- **Named.** `creases` lists the interior knots of multiplicity p (a fold:
  continuous, its slope not) and p + 1 (a jump), with their axis and place;
  the net carries them.

**Invariants.** A vertex outside the rectangle raises.

**If the assumption is violated.** A rational surface (weights other than
1) is not made here: a height field is polynomial.

**Checked by.** `test_freeform_export.py` (the library's).
