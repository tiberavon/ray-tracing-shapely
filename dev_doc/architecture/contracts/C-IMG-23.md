---
id: C-IMG-23
title: A rule of thumb for image quality is a function with its source and its range, each checked against the diffraction it approximates
parties:
  provides: imaging_algebra (core optical_elements/imaging/image_quality.py: focus_per_wave_mm, lateral_shift_per_wave_mm, defocus_waves, PEAK_TO_RMS, strehl_marechal, strehl_empirical, defocus_strehl, diffraction_transfer, aberration_transfer, approximate_mtf, rms_for_mtf, obscured_transfer, primary_wavefront, gaussian_amplitude, pupil_otf, pupil_mtf, pupil_strehl, geometric_defocus_mtf, square_wave_response, bar_target_spectrum, bar_target_image, pixel_mtf, airy_radius_for_energy, largest_f_number_for_energy)
  relies:   numpy only; evaluation.py's Airy encircled energy and Bessel function
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/image_quality.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_image_quality.py::test_the_closed_form_transfer_functions_are_the_pupils_autocorrelation
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_image_quality.py::test_each_peak_to_rms_ratio_is_the_rms_of_its_form
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-23 — Image quality as rules

**Assumptions.** A circular pupil, uniformly filled unless an amplitude is given,
with the wavefront in waves over the unit pupil (y meridional). Frequencies are
relative to the incoherent cut-off, Ω = νλF. Wavelengths are in µm and lengths
in mm unless a name says otherwise.

**Guarantees.**
- **Focus and tilt per wave**: a wave of defocus at the pupil's edge is a focus
  change of 8λF²/n, and a wave of tilt a lateral shift of 2λF/n
  (`focus_per_wave_mm`, `lateral_shift_per_wave_mm`, `defocus_waves`).
- **Peak to RMS**: `PEAK_TO_RMS` holds each balanced form's coefficient over its
  RMS (Zernike's norms): √12, √180, √72, √24 and 20√7.
- **Strehl**: `strehl_marechal` is 1 − (2πσ)², `strehl_empirical` is
  exp(−(σ/0.148)²), and `defocus_strehl` is the exact [sin(πW)/(πW)]².
- **Transfer functions in closed form**: `diffraction_transfer` and
  O'Neill's annulus (`obscured_transfer`) equal the pupil's autocorrelation
  (`pupil_otf`/`pupil_mtf`) to 1e-3. `pupil_otf` handles any wavefront,
  obscuration, amplitude and azimuth. The azimuth is applied by turning the
  pupil, so turning the wavefront with it changes nothing.
- **The empirical MTF** (`approximate_mtf`, `aberration_transfer`) is
  DTF × [1 − (σ/0.18)²(1 − 4(Ω − 0.5)²)], cut at zero. `rms_for_mtf` inverts it.
  Its stated range is σ up to about 0.1–0.15 wave.
- **Bars, pixels, energy**:
  - Coltman's series gives a square wave's response from the MTF.
  - A three-bar target's spectrum, and its image through a given MTF.
  - A pixel's |sinc|.
  - The Airy radius holding a fraction of the energy (up to 0.95), and the
    largest F-number that holds it within a given diameter.
- **Refusals**: an unknown term or wave coefficient; an obscuration outside
  [0, 1); an edge intensity outside (0, 1]; fewer than 32 samples across the
  pupil; a negative frequency; an MTF the aberration-free lens cannot reach, or
  Ω outside (0, 1), for `rms_for_mtf`; an energy fraction outside (0, 0.95];
  no bars; non-positive wavelengths, F-numbers, periods, pixels and diameters.
  The closed-form transfer is 0 from Ω = 1.

**Not covered.**
- Partially coherent imaging, sampled-image aliasing beyond the pixel's
  transfer, and polychromatic weighting (the caller sums over wavelengths).
- The empirical MTF past its range: from about 0.18 wave it reaches zero at
  mid-frequency where real aberrations do not.

**Why silent.** A rule taken with the wrong power of F, or a peak taken for an
RMS, gives a tolerance that looks reasonable but is wrong by the F-number or by
a factor of three.

**Checked by.**
- `test_imaging_image_quality.py`, on a uniform pupil:
  - each ratio against the numeric RMS of its form;
  - the closed forms against the autocorrelation, open and obscured;
  - the Strehl forms against the pupil's Strehl;
  - a turned wavefront;
  - the Gaussian edge;
  - bars, pixels and energy;
  - the geometrical limit of large defocus.
- The notebook `47_p4_image_quality_rules` checks a textbook's tables and figures
  against Optiland's FFT MTF and PSF of perfect lenses with known wavefronts
  (private).
