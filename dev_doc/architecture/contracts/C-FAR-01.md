---
id: C-FAR-01
title: A far-field tally holds watts in fixed (theta, phi) bins of the forward hemisphere (0-90 deg) or of the whole sphere (0-180 deg) and merges by addition; over 0-90 deg light at 90 deg or more is booked as lost, never binned, and a whole-sphere tally read as a forward one gives that same tally; intensity is read over exact solid angles and reported as mW/cm² on a 1 m sphere, with the beam's widths, efficiency, uniformity and flags from its phi-averaged cut
parties:
  provides: 'analysis_run_registry (analysis.far_field: FarFieldTally (max_deg, forward_half, forward_w, backward_w, binned_w), beam_metrics, chunk_noise, rms_against, mw_cm2_at_1m)'
  relies:   a sweep's merge of its chunks (C-FLOW-03, C-BRIDGE-23); a luminaire's notebook reading its beam (the 37_ notebooks)
binds: analysis_run_registry (analysis/far_field.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_far_field.py::test_c_far_01_a_top_hat_gives_its_own_widths_efficiency_and_uniformity; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_far_field.py::test_c_far_01_a_ring_and_a_dark_centre_are_flagged; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_far_field.py::test_c_far_01_nothing_is_binned_past_the_forward_hemisphere; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_far_field.py::test_c_far_01_tallies_merge_by_addition; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_far_field.py::test_c_far_01_units_noise_and_the_comparison_with_a_curve; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_boundary_flux.py::test_c_far_01_a_full_sphere_tally
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_far_field.py::test_c_far_01_a_top_hat_gives_its_own_widths_efficiency_and_uniformity
tracked_by: null
conflicts_with: null
refines: null
rationale: null
since: 0.4
---

# C-FAR-01 — A far-field tally that merges by addition

**Assumptions.** Rays leaving a scene, each with a direction and a flux in W,
about an axis (+z unless given). The bins are fixed: theta by `bin_deg` (a
divisor of 90) from the axis, phi in equal sectors from −180 deg.

**Guarantees.**
- **Watts, over the reach declared.** A tally holds each bin's flux in W,
  the flux launched, the flux lost by cause and the rays. Its reach,
  `max_deg`, is 90 (the default) or 180, nothing else. Over 0–90 deg a ray
  at 90 deg or more from the axis is booked as `losses["backward"]`, never
  folded into the histogram's edge; over 0–180 deg every ray is binned.
  `forward_half()` gives a whole-sphere tally as the 0–90 deg tally of the
  same rays (its back half booked as `losses["backward"]`), and
  `backward_w` is the same either way, so a stored 0–90 deg tally (one
  written before the reach existed reads as 90) and a new one compare.
- **Additive.** Two tallies of the same bins sum bin by bin, their losses,
  launched flux and rays too; the sum of a configuration's chunks equals
  the tally of all their rays. Tallies of different bins, or of different reach, refuse to add.
  A tally goes to plain JSON and back unchanged.
- **Exact solid angles.** Intensity is each bin's flux over its exact solid
  angle, (cos a − cos b)·dphi; the cut averages round the axis (a ring's flux
  over the ring's solid angle). 1 W/sr is reported as 0.1 mW/cm² on a sphere
  of 1 m.
- **The beam's figures** (`beam_metrics`, and `chunk_noise`), over the
  forward hemisphere whatever the reach (a whole-sphere tally through
  `forward_half()`), from the cut: forward and within
  flux in W and as shares of the launched (the efficiency); peak and on-axis
  irradiance at 1 m; FWHM and FW10 % from the outermost crossing,
  interpolated (the IES beam and field angles); the uniformity, the rms of I
  over its mean weighted by solid angle within 0.8 of the HWHM; a dark centre
  (axis under half the peak) and a ring (the peak off the axis past half the
  HWHM, the axis under 0.8 of it). A top hat of half-angle 10 deg gives FWHM
  20 deg and a uniformity of 0.
- **Noise and comparison.** `chunk_noise` is the standard error of the
  chunks' mean (per watt launched), at the peak and over the curve above 5 %
  of it; `rms_against` compares two curves, each over its own peak.

**Not covered.** The peak is the largest bin of the cut, so it carries the
cut's noise (a few hundred thousand rays per configuration keep it under
about 1 %); no smoothing is applied.
