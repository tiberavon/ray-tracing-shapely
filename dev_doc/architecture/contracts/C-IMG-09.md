---
id: C-IMG-09
title: A lens's image quality read from its wave coefficients agrees with Optiland's diffraction, and a specification's quality targets reach its report
parties:
  provides: imaging_algebra, imaging_measures (core evaluation.py: airy_intensity, airy_encircled_energy, strehl_from_rms, wavefront_rms, aberration_for_rms, diffraction_mtf, cutoff_frequency, sine_condition_offence; bridge lens_evaluation.py: strehl_fft, strehl_seidel, rms_wavefront, mtf_at, ee_radius_um, sine_condition, evaluate; lens_design: QualityTarget, Specification.quality, DesignReport.quality)
  relies:   Optiland's FFT PSF, FFT MTF and Wavefront; the bridge's wave_coefficients (C-IMG-01, C-IMG-02)
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/evaluation.py; ray_tracing_shapely_optiland/lens_evaluation.py, lens_design.py, starting_points.py)
port: P-LENS-SPEC
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_evaluation.py::test_the_strehl_ratio_by_diffraction_and_by_the_wave_coefficients_agree
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_evaluation.py::test_a_nearly_perfect_lens_has_the_diffraction_mtf
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-09 — Image quality, two ways

**Assumptions.** A rotationally symmetric lens with a round pupil, its image
at the plane the `Optic` holds. Its aberrations are mostly primary: the
coefficients route knows only W020, W040, W131, W222, W220 and W311.

**Guarantees.**
- **The variance.** `wavefront_rms` is equation 9.3 (the book's 4.21) over
  the field, in waves. It removes the tilt by default, since a tilt moves the
  image point and does not lower its peak. It keeps the focus unless asked to
  remove it. An unknown term is refused, not ignored.
- **Two routes for the Strehl ratio.** `strehl_seidel` (the lens's wave
  coefficients, the variance, then Shack's formula) and `strehl_fft` (the
  peak of Optiland's FFT point spread function) agree within 0.01 while the
  wavefront stays under about 0.09 waves RMS. `rms_wavefront` (Optiland's
  real wavefront in the exit pupil, tilt and piston removed) agrees with
  the variance within 3 %.
- **The aberration-free MTF.** `mtf_at` of a lens with a negligible wavefront
  follows `diffraction_mtf` (eq. 9.10) within 0.02 up to the cut-off. A
  frequency beyond what Optiland's grid reaches is refused.
- **The sine condition.** `sine_condition` gives the offence (eq. A5.5) at
  each pupil height for an object at infinity, and refuses a finite object.
- **Targets.** A `Specification` may carry `QualityTarget`s (MTF at a
  frequency, T, S or both; Strehl; RMS wavefront; the 80 % radius of the
  geometric spot). They survive its JSON. `finish_report` reads each on the
  lens, and the report's markdown states each as met or not met.

**Not covered.**
- Higher-order aberrations in the coefficients route: past about 0.1 waves
  RMS the two routes part, and only the FFT one is read for a target.
- Polychromatic diffraction: the diffraction readings are at the primary
  wavelength; the 80 % radius is geometric, over all wavelengths.
- Through-focus MTF as a target; an object at a finite distance for the
  sine condition.
- Table 9.1's astigmatism row (0.319 λ): no reading of equation 9.3 gives it.

**Why silent.** A Strehl ratio, an MTF and a spot radius are numbers in
(0, 1] or in micrometres whatever went wrong: an image plane off focus, a
tilt left in the variance, a grid too coarse for the frequency. Only a second
route on the same lens shows it.

**Checked by.** `test_lens_evaluation.py` (the two routes at two apertures,
the diffraction MTF, the sine condition growing as the pupil squared and the
finite object refused, the targets' JSON and report, the refusals) and
`test_imaging_evaluation.py` (the Bessel functions, the Airy pattern, the
variance against its terms, Strehl and its inverse, the first-order rules).
The notebook `46_p1_image_evaluation` adds the book's numbers and stream 45's
five lenses judged.
