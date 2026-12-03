---
id: C-FIELD-07
title: The net light crossing a symmetry axis is zero for symmetric light and first order in a small decenter; analytic and measured agree
parties:
  provides: analysis_field (axis_flux.axis_flux, axis_flux.axis_flux_measured)
  relies:   a tolerance analysis that reads how much light changes side when a source or an element is decentred
binds: analysis_field (axis_flux.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_axis_flux.py::test_the_analytic_flux_is_zero_centred_and_odd_and_linear_off_centre; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_axis_flux.py::test_the_measured_flux_is_the_analytic_one_within_its_noise; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_axis_flux.py::test_through_a_decentred_lens_the_measured_flux_is_zero_centred_and_odd
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_axis_flux.py::test_through_a_decentred_lens_the_measured_flux_is_zero_centred_and_odd
tracked_by: null
conflicts_with: null
refines: C-FIELD-01
rationale: KD5
since: 0.4
---

# C-FIELD-07 — How much light changes side

**Assumptions.** A segment of an axis, from `start` to `end` along it. For
`axis_flux`, a Lambertian field that no source piece crosses on that segment.
For `axis_flux_measured`, any scene.

**Guarantees.**
- **Analytic.** `axis_flux` is the net etendue crossing the segment toward the
  axis's right, −2 [G(end) − G(start)] (Chaves eq. 4.55, 5.33).
  - It is zero, to round-off, for a field symmetric about the axis.
  - It is odd in a decenter of the source, and linear in a small one: the slope
    is the same at δ = 0.005 and δ = 0.02 to 2e-3.
- **Measured.** `axis_flux_measured` is the signed power of the traced rays
  crossing the segment, from four traces by default; their standard error is
  its noise. For a Lambertian strip it equals the analytic value times L*,
  within three times the noise plus 1e-3.
- **Through a lens.** A strip E1E2 under an RR lens attached to the axis
  (`C-SYM-10`):
  - at decenter 0, the flux below the lens is zero within three times its noise;
  - at ±0.05, it changes side, with Φ(+) − Φ(−) above four times the combined
    noise, and it is odd within three.

**Not promised.** That two seeds estimate the noise. Their spread
underestimates it; four is the default for that reason.

**Checked by.** `test_axis_flux.py`: the analytic flux at three decenters, the
measured one at 0 and 0.05 against it, and the lens at 0 and ±0.05.
