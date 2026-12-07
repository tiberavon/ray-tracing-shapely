---
id: C-SMS3D-02
title: Every chain step of the 3D thin-edge lens is at the edge's optical path, and its edge is the ellipse of eq. 9.54
parties:
  provides: nonimaging_design (sms3d.design_thin_edge_lens_3d, sms3d.ThinEdgeLens3D.edge_outline, sms3d.chain_paths, sms3d.path_difference)
  relies:   a 3D SMS lens read by its optical paths (KD5); the faces' common trim (C-BRIDGE-20)
binds: nonimaging_design (sms3d/thin_edge3d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms3d_thin_edge.py::test_c_sms3d_02_every_step_is_at_the_edge_path_and_the_edge_is_the_ellipse_of_eq_9_54
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms3d_thin_edge.py::test_c_sms3d_02_every_step_is_at_the_edge_path_and_the_edge_is_the_ellipse_of_eq_9_54
tracked_by: null
conflicts_with: null
refines: C-SMS-07
rationale: KD5
since: 0.4
---

# C-SMS3D-02 — paths and edge of the 3D thin-edge lens

**Assumptions.** As `C-SMS3D-01`.

**Guarantees.**
- **Paths.** Each chain step joins a point on one face to the next on the
  other along one front's ray; front_in.path(a) + n |ab| + front_out.path(b)
  is the edge's path S to 1e-12 S (measured 7e-15).
- **The edge.** Every edge point has zero path difference (the straight
  paths w2 → P → R1 and w1 → P → R2 equal) to 1e-12 S. For flat inputs at
  ±θ and point receivers a distance f apart, a height H above them, the
  outline `edge_outline` is the ellipse of eq. 9.54, semi-axes
  c = √(f² − 4H² tan²θ) / (2 sin θ) (eq. 9.55) and c cos θ (eq. 9.52), to
  1e-12. Its azimuths are offset half a step from φ = 0: on the plane x = 0
  the path difference vanishes everywhere (the mirror symmetry), and the
  edge is its other zero set.
- **Sampling.** The faces' points crowd the edge (the chains start a step δ
  in, δ by default 1e-3 of the edge's half-width, their steps growing
  inward): for θ = 5°, f = 1, H = 3, 98 % of them lie in the outer tenth of
  the radius. A larger δ thins the crowd but gives the seeds on the flat
  stretch X1 X3 the edge's normal, wrong by the face's curvature (0.3° at
  δ = 1e-2); the interior is filled by more edge points and seeds.

**Checked by.** `test_sms3d_thin_edge.py`.
