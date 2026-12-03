---
id: C-SMS-02
title: The (x, theta) region built from a prescribed intensity carries the étendue it was given and gives that intensity; a constant lit area gives the CPC's region, and its wavefronts are normal to their rays
parties:
  provides: nonimaging_design (xtheta.XThetaDesign, centre_min_aperture, centre_from_edge, wavefront_of, wavefronts)
  relies:   an SMS optic designed for a prescribed intensity (its output wavefronts, C-SMS-01)
binds: nonimaging_design (xtheta.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta.py::test_a_constant_lit_area_is_the_cpc; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta.py::test_the_region_carries_the_etendue_and_the_intensity_it_was_given; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta.py::test_the_smallest_aperture_is_the_largest_lit_area_and_a_symmetric_target_mirrors; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta.py::test_the_placement_from_the_edge_fits_or_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta.py::test_the_wavefronts_are_normal_to_their_rays_and_are_sms_targets
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta.py::test_a_constant_lit_area_is_the_cpc
tracked_by: null
conflicts_with: null
refines: C-SMS-01
rationale: KD5
since: 0.4
---

# C-SMS-02 — From a prescribed intensity to the output wavefronts

**Assumptions.** An intensity shape I(θ) over (−θ_R, θ_R), not negative, and
the étendue U of the emitter the optic must carry (Chaves §10.2).

**Guarantees.**
- **The intensity and the étendue.** The lit area is a = v/(n cos θ), with v
  the shape scaled so that ∫ v dθ = U (eq. 10.6–10.9). The region's étendue,
  ∫ n a cos θ dθ, is U to 1e-12, and its intensity a cos θ is the shape scaled,
  to 1e-12.
- **A constant lit area is the CPC.** For the strings' étendue between an
  emitter and an aperture of width 3, with sin θ_R = U/6:
  - the region is the rectangle, as wide as the aperture to 1e-5;
  - c₂ is its top and right side, c₁ its left side and bottom (Fig. 10.15);
  - w₂ is flat, then a circle about the right edge O₂, its radius constant to
    1e-12.
- **The placements.**
  - The smallest aperture is the largest lit area, fully lit at θ = 0 when a
    peaks there (Fig. 10.13).
  - The placement from the edge lies on the edge from θ_R down to the join,
    and its mid-curve ends at (0, 0) (Fig. 10.10). A region that does not fit
    the aperture is refused, naming the angle.
  - A symmetric target gives mirror-image ends, to 1e-12.
- **The wavefronts** are exact from the eikonal across the aperture,
  dS = n sin θ dx. They are normal to their rays to the order of the
  sampling, and they are SMS targets (`SampledWavefront`).

**Checked by.** `test_xtheta.py`.
