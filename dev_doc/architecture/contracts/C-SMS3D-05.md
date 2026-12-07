---
id: C-SMS3D-05
title: Fitted over a rectangle and closed as a plate, the seeded 3D lens traced images w1 onto R2 and w2 onto R1 from any seed; grown from a 2D SMS seed it also images the seed's own fronts, which a straight seed does not
parties:
  provides: nonimaging_design (sms3d.design_seeded_lens_3d, sms3d.SeedCurve.from_2d)
  relies:   an SMS 3D design traced in Optiland as a solid (C-BRIDGE-20); a two-field lens from one 3D design
binds: nonimaging_design (sms3d/seeded3d.py)
port: P-NSQ-SCENE
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_sms3d_seeded_3d.py::test_c_sms3d_05_the_seeds_shape_sets_the_other_field
witness: src-python/ray_tracing_shapely_optiland/tests/test_sms3d_seeded_3d.py::test_c_sms3d_05_each_design_front_lands_on_its_receiver_from_either_seed
tracked_by: null
conflicts_with: null
refines: C-SMS3D-04
rationale: KD5
since: 0.4
---

# C-SMS3D-05 — the seeded 3D lens, traced

**Assumptions.** A design of `C-SMS3D-04`; both faces fitted
(`fit_height_field`) over a rectangle inside its footprint and closed by
`FreeformPlateSolid` (flat sides; its bottom below its top point by point,
`C-BRIDGE-20`); Fresnel off (a coating).

**Guarantees.** For θ = 5°, f = 1, H = 6, n = 1.5, thickness 0.6 at the
centre, the rectangle |x| ≤ 0.9, |y| ≤ 0.85:
- **The design fronts.** A collimated beam along w1 lands on R2 and one
  along w2 on R1: centroid within 1e-4, rms under 3e-4, from either seed
  (21 seed points, 8 skin points, 24² controls: 3e-5 to 7e-5; 81 and 24 at
  48²: 3e-6).
- **The seed's field.** With c0 the top of the 2D SMS lens for fronts
  tilted ±θ in y onto (0, ±f/2, −H) (Fig. 9.86), a beam tilted θ in y lands
  on (0, f/2, −H) within 1e-3 (measured 2e-4), rms under 8e-3 (5.1e-3): the
  seed's coupling, approximate (Chaves §9.9). From a straight seed the
  same beam's spot is over 2.5 times larger (1.6e-2) and falls short of the
  receiver by more than 5e-3 (0.012).

**If the assumption is violated.** The fit is held only at the design's
points: with too many controls for the points (32² on the 21 × 8 design)
the spot grows between them unseen by the fit's residual (`C-SMS3D-03`,
F145). Near the footprint's rounded edge the straight seed's top turns
steep (normals 44° off z at the corners of |x|, |y| ≤ 0.95) and is not
fitted there.

**Checked by.** `test_sms3d_seeded_3d.py`.
