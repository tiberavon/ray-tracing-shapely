---
id: C-IMG-53
title: The whole systems - a pair symmetric about the stop cancels coma, distortion and lateral colour at 1:1; a Cooke triplet meets its Petzval sum with no colour, coma, astigmatism or distortion; a Schmidt camera has no spherical aberration, coma or astigmatism; a paraboloid and a two-mirror telescope no spherical aberration, a Ritchey-Chretien no coma
parties:
  provides: imaging_algebra (optical_elements/imaging/bricks.py: the kinds symmetric_pair, cooke_triplet, schmidt_camera, paraboloid, two_mirror)
  relies:   C-IMG-50's checks; seidel_table_of on the record, its signs set at each mirror; triplet's solve and bendings, mirrors' Schmidt plate and two-mirror conics
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/bricks.py)
port: P-LENS-BRICK
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_a_symmetric_pair_cancels_coma_distortion_and_lateral_colour_at_unit_magnification_only; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_the_cooke_triplet_meets_its_petzval_sum_with_no_colour_coma_astigmatism_or_distortion; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_the_schmidt_camera_and_the_paraboloid; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_two_mirror_forms_free_of_spherical_aberration_and_the_rc_of_coma; src-python/ray_tracing_shapely_optiland/tests/test_lens_bricks.py::test_optiland_sees_each_brick_s_guaranteed_sums_zero
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_the_schmidt_camera_and_the_paraboloid
tracked_by: null
conflicts_with: null
refines: C-IMG-50
rationale: KC9
since: 0.7
---

# C-IMG-53 — Whole systems

**Assumptions.** Each system is a lens record, checked by its own Seidel table (`seidel_table_of`) with the model
glasses' colours; the triplet is thin, the mirrors in air.

**Guarantees.**
- **Symmetric pair**: a half and its mirror image about a stop in air, the object where the half sends the stop's
  parallel light: magnification -1 and S_II = S_V = C_T = 0. Off 1:1 the symmetry no longer cancels them.
- **Cooke triplet**: three thin lenses, the stop at the middle one: the focal length and Petzval sum asked,
  C_L = C_T = 0 by the powers and spaces, S_II = S_III = S_V = 0 by the shapes; S_I is what the glasses leave.
- **Schmidt camera**: the stop and a fourth-order plate at the mirror's centre of curvature: S_I = S_II = S_III = 0.
  Moved off the centre, coma returns.
- **Paraboloid**: S_I = 0 at infinity, the stop at the mirror.
- **Two-mirror telescope** (Cassegrain, Dall-Kirkham, Pressman-Carmichel, Ritchey-Chretien): the focal length and back
  focal distance asked, S_I = 0; the Ritchey-Chretien S_II = 0 too, the others not.
- Optiland reads the same S_I to S_IV for each, and S_V where the first surface is not a mirror.

**On violation.** A half that sends the stop's light to a virtual focus (no real object at 1:1), a triplet the solve
cannot reach, a two-mirror form outside Sasian's table or numbers that put the secondary outside the primary and the
image raise `BrickError`.
