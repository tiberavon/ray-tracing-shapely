---
id: C-IMG-52
title: The elements and groups - a thin lens of a named shape (no coma, or least spherical aberration), a cemented achromat with no axial colour or coma, a thick meniscus with no Petzval sum, and two-group layouts that meet their focal length, track or back focal distance
parties:
  provides: imaging_algebra (optical_elements/imaging/bricks.py: the kinds thin_lens, achromat, flattening_meniscus, telephoto, retrofocus, petzval_group)
  relies:   C-IMG-50's checks; structural's shapes, thin_doublet.cemented_doublet, two_group's layouts
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/bricks.py)
port: P-LENS-BRICK
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_thin_lens_shapes_and_the_record_route; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_the_achromat_has_no_axial_colour_or_coma_by_the_record_route; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_the_flattening_meniscus_has_no_petzval_sum; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_first_order_groups_meet_their_numbers; src-python/ray_tracing_shapely_optiland/tests/test_lens_bricks.py::test_optiland_reads_each_first_order_group_s_focal_length
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_bricks.py::test_optiland_sees_each_brick_s_guaranteed_sums_zero
tracked_by: null
conflicts_with: null
refines: C-IMG-50
rationale: KC9
since: 0.7
---

# C-IMG-52 — Elements and groups

**Assumptions.** Thin elements are of zero thickness, their stop in contact; groups are paraxial surfaces (a
first-order layout). Thickening is a later step, which these properties do not survive exactly.

**Guarantees.**
- **Thin lens**: the focal length asked; `zero_coma` S_II = 0 with the stop at it at the conjugate factor asked;
  `min_spherical` dS_I/dshape = 0, its S_I below any other shape's.
- **Achromat**: a thin cemented doublet of the focal length asked, C_L = S_II = 0; its S_I is what the glasses
  leave.
- **Flattening meniscus**: two equal radii: S_IV = 0, and a positive power n r^2 / ((n - 1)^2 d).
- **Telephoto, retrofocus, Petzval group**: the focal length asked, and the track or back focal distance asked.
- Each one standing as a lens reads the same Seidel sums in Optiland, and Optiland reads the same focal length.

**On violation.** A track a telephoto cannot reach (below 3f/4, or not below f), a retrofocus back focal distance not
above f, glasses with one Abbe number or none raise `BrickError`.
