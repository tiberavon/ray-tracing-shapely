---
id: C-SMS-03
title: The mirror optic designed for a prescribed intensity gives it, traced, with no light outside the prescribed region; a constant lit area designs the CPC; edge rays that fold are refused
parties:
  provides: nonimaging_design (xtheta.design_reflector, ReflectorDesign); analysis_field (xtheta_view.achieved, intensity_against, outside_share, draw_regions)
  relies:   a prescribed-intensity design read by its trace, not by its construction (KD5)
binds: nonimaging_design (xtheta.py); analysis_field (xtheta_view.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta_reflector.py::test_a_constant_lit_area_designs_the_cpc; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta_reflector.py::test_a_lit_area_growing_away_from_zero_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta_reflector.py::test_traced_the_optic_gives_the_prescribed_intensity
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xtheta_reflector.py::test_traced_the_optic_gives_the_prescribed_intensity
tracked_by: null
conflicts_with: null
refines: C-SMS-02
rationale: KD5
since: 0.4
---

# C-SMS-03 — A mirror optic for a prescribed intensity

**Assumptions.** A region from `XThetaDesign` whose boundaries run
monotonically along the aperture, and a Lambertian emitter in air.

**Guarantees.**
- **A constant lit area designs the CPC.** Its depth is (A + r)/(2 tan θ) to
  1e-5. Its arms lie on the CPC element's parabolas to 1e-5 and end on the
  emitter's edges, with no gap past them.
- **Traced, it gives the prescribed intensity.** For the CPC and for an
  I ∝ cos³θ target:
  - the traced intensity is within 4σ + 3% of the prescribed shape in every
    bin wholly inside ±θ_R, and zero beyond θ_R;
  - under 0.1% of the power falls outside the prescribed (x, θ) region.
- **What it does not realise exactly, it says.** Past the left arm's end, the
  region's edge rays should be the emitter edge's direct rays. The largest gap
  between the two is reported (`tail_error_deg`): zero for the CPC, 4.2° for
  the cos³ target. That target is still met within the noise.
- **Folding is refused.** A lit area that grows away from θ = 0 (a batwing) on
  the smallest-aperture placement folds c₁ or c₂, and is refused, naming the
  angle.

**Checked by.** `test_xtheta_reflector.py`. The cos³ target's trace is
asserted in the notebook `31_sms_wavefronts_prescribed_output_example` (section 3).
