---
id: C-SMS3D-04
title: The RR SMS 3D lens grown from a seed curve is, in its plane of symmetry, the 2D centre-seeded chain; every step is at one optical path, and the ribs' normals are normal to the ribs
parties:
  provides: nonimaging_design (sms3d.design_seeded_lens_3d, sms3d.SeedCurve, sms3d.symmetric_path, sms3d.SeededLens3D)
  relies:   a 3D SMS design read against the 2D one it extends (KD5); the route a seeded SMS 3D Köhler takes
binds: nonimaging_design (sms3d/seeded3d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms3d_seeded.py::test_c_sms3d_04_in_the_plane_y_0_the_centre_rib_is_the_2d_chain
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms3d_seeded.py::test_c_sms3d_04_every_step_is_at_s_and_the_ribs_normals_are_normal_to_the_ribs; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms3d_seeded.py::test_a_seed_from_a_2d_face_passes_through_it_and_a_flat_normal_is_refused
tracked_by: null
conflicts_with: null
refines: C-SMS3D-02
rationale: KD5
since: 0.4
---

# C-SMS3D-04 — the 3D lens grown from a seed curve

**Assumptions.** Flat input fronts w1, w2 and point receivers R1, R2 in the
plane y = 0 (w1's light to R2, w2's to R1), the layout its own mirror image
in x and in y; a seed c0 on the top in the plane x = 0, a graph z = g(y)
symmetric in y (`SeedCurve`: a line, or the top of a 2D lens with its
normals).

**Guarantees.**
- **One path.** S (w2 → R1 = w1 → R2, equal by the symmetry) is w2's ray at
  the seed's centre refracted, run `thickness` in the glass and straight
  to R1 (`symmetric_path`); every chain step keeps it to 1e-12 S
  (measured 7e-15).
- **In the plane.** The rib from the seed's centre is the 2D
  `adjust_path_lengths` chain at the same thickness (whose adjusted S_B is
  S_A here, by the symmetry): its points within 1e-12 (measured 4e-14),
  nothing out of the plane.
- **The ribs.** Their normals come out normal to them: |n · c1'| < 1e-7
  (measured 3e-9, the finite difference's), from the equal paths alone.
- **The skin.** The trial surface s0 between the first two bottom ribs is,
  per seed point, the cubic Hermite from T1 to S1 with its tangents in the
  ends' tangent planes; its normal is the cross of its two derivatives, the
  ribs' own at its ends. Chains run both ways from its interior points.
- **The seed.** `SeedCurve.from_2d` passes through the 2D points with their
  normals (1e-12); a normal with no z component is refused.

**If the assumption is violated.** Not checked: an asymmetric layout or
seed is designed on one quadrant and mirrored all the same. A chain stops
where its step grows past GROWTH (1.5) or has no solution; the design's
footprint is where its chains reached (rounded: the ribs from the seed's
ends run inward as they run out), not a rectangle.

**Checked by.** `test_sms3d_seeded.py`.
