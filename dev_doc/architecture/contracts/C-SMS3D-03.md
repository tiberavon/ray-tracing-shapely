---
id: C-SMS3D-03
title: Fitted to its points and normals and trimmed to its edge, the 3D thin-edge lens traced non-sequentially images w1 onto R2 and w2 onto R1
parties:
  provides: nonimaging_design (freeform.fit_height_field, freeform.HeightFieldFit, freeform.bspline.local_basis)
  relies:   an SMS 3D design traced in Optiland as a solid (C-BRIDGE-20)
binds: nonimaging_design (freeform/fit.py, freeform/bspline.py)
port: P-NSQ-SCENE
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_sms3d_thin_edge_3d.py::test_c_sms3d_03_the_fitted_lens_is_closed_and_images_each_input_onto_its_receiver
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms3d_thin_edge.py::test_c_sms3d_03_a_height_field_fitted_to_points_and_normals_reproduces_a_cubic; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms3d_thin_edge.py::test_the_local_basis_is_the_dense_one_s_nonzero_columns
tracked_by: null
conflicts_with: null
refines: C-SMS3D-02
rationale: KD5
since: 0.4
---

# C-SMS3D-03 — the 3D thin-edge lens, fitted and traced

**Assumptions.** A design of `C-SMS3D-01`; each face a height field over
the edge's outline (its normals' z never zero).

**Guarantees.**
- **The fit.** `fit_height_field` takes the B-spline height field on uniform
  clamped knots nearest, by least squares, both the points (S = z) and the
  normals (S_x = −n_x/n_z, S_y = −n_y/n_z, rows weighted by
  `slope_weight`), with a small penalty on the heights' second differences
  (`smoothing`, relative to the data's mean weight per height); it reports
  the largest and rms sag and normal-angle residuals at the data. A cubic
  is reproduced exactly (1e-10). The surface is evaluated locally
  (`local_basis`: the p + 1 nonzero functions, the dense basis's columns
  to 1e-12).
- **Traced.** The two faces, fitted and trimmed to `edge_outline`, make a
  `FreeformLensSolid` (`C-BRIDGE-20`): closed (a ray inside, any
  direction, meets a face), and a collimated beam along w1 lands on R2 and
  one along w2 on R1. For θ = 5°, f = 1, H = 3, n = 1.5: 16 edge points and
  16 seeds a quadrant, 32² controls, smoothing 1e-3: centroid within 2e-3,
  rms spot under 0.015 (1.5 % of f). With 48 edge points, 24 seeds and 48²
  controls (the notebook): rms spot 4.8e-4, the largest 3e-3, at both
  receivers. Between the design fronts the spot is the lens's own
  aberration (0.031 rms for an input at 0°), measured, not bounded.

**If the assumption is violated.** The residuals are at the data only:
between design points the fit is held by its neighbours and the smoothing,
and where the design is sparse (the interior, `C-SMS3D-02`) it can depart
from the design's surface unseen; the traced spot is what shows it (0.32
rms with 8 edge points and 8 seeds, 0.061 with 16 and 16, at 48² controls
and smoothing 1e-8, every fit within 0.026° of its data). Rays between
the faces' fits near the edge (their sag residual, 1.5e-4) may meet one
face only (1 in 20 000).

**Checked by.** `test_sms3d_thin_edge.py`, `test_sms3d_thin_edge_3d.py`.
