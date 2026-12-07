---
id: C-SMS3D-01
title: The RR SMS 3D lens with a thin edge is, in its plane of symmetry y = 0, the 2D thin-edge lens -- the same edge, wedge and chain points
parties:
  provides: nonimaging_design (sms3d.design_thin_edge_lens_3d, sms3d.edge_point, sms3d.edge_normals, sms3d.chain_step, sms3d.Front3D)
  relies:   a 3D SMS design read against the 2D one it extends (KD5)
binds: nonimaging_design (sms3d/vec3.py, sms3d/thin_edge3d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms3d_thin_edge.py::test_c_sms3d_01_in_the_plane_y_0_the_design_is_the_2d_one
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms3d_thin_edge.py::test_c_sms3d_01_in_the_plane_y_0_the_design_is_the_2d_one
tracked_by: null
conflicts_with: null
refines: C-SMS-07
rationale: KD5
since: 0.4
---

# C-SMS3D-01 — the 3D thin-edge lens in its plane of symmetry

**Assumptions.** Input fronts w1, w2 (w1's light to R2, w2's to R1) and
output fronts R1, R2, each a point or a plane (`Front3D`); the layout its
own mirror image in x (w1 ↔ w2, R1 ↔ R2) and in y; the light going down
(−z); the edge on the plane z = h.

**Guarantees.** At φ = 0 the edge point, the wedge (n_T, n_B) and the points
of the chains run from it are the 2D `design_thin_edge_lens`'s with the same
fronts, edge and skinning step: every point within 1e-9 (measured 1e-10),
the normals within 1e-9, nothing leaving the plane (|y| < 1e-12). In 3D the
wedge is one angle α in the plane normal to the edge's tangent; the root of
the 3D miss there zeroes all of it (measured 1e-16), the top's normal normal
to the edge with it.

**If the assumption is violated.** Not checked: a layout without the two
mirror symmetries is designed on one quadrant and mirrored all the same.
On the plane x = 0 the wedge is not unique (a family meets the condition);
the edge points are kept off it (`phi_max_deg`), the root followed by
continuation from φ = 0.

**Checked by.** `test_sms3d_thin_edge.py`.
