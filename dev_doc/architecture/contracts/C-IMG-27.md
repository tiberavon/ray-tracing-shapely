---
id: C-IMG-27
title: A finished lens's operating point is read from curves a trace samples, the image put back after every sweep; the working F-number at a conjugate counts the pupil magnification; a finite-conjugate lens's principal-point separation follows from its listing's first order
parties:
  provides: imaging_algebra (core optical_elements/imaging/operating_point.py: depth_at_contrast, diffraction_limited_from, best_aperture, principal_separation, conjugate_track; layout.working_f_number with the pupil magnification); imaging_measures (bridge lens_operating.py: through_focus_mtf, best_focus, mtf_curves, stopped_to, used_conjugates, distortion_by_field, opd_by_field)
  relies:   pure Python (core); Optiland's paraxial trace, FFT MTF and wavefront (bridge)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/operating_point.py); imaging_algebra (ray_tracing_shapely/optical_elements/imaging/layout.py); imaging_measures (ray_tracing_shapely_optiland/lens_operating.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_operating.py::test_a_symmetric_lens_at_unit_magnification_has_no_distortion_and_the_working_f_number_holds
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_operating_point.py::test_the_depth_is_the_worst_curves_window_and_its_best_focus
tracked_by: null
conflicts_with: null
refines: C-IMG-23
rationale: KD5
since: 0.6
---

# C-IMG-27 — A finished lens's operating point

**Assumptions.** A rotationally symmetric lens in air, fields along y,
normalised to the largest. Curves are sampled at increasing focus shifts or
F-numbers. A listing's front focus is measured from its first surface, its
back focus from its last.

**Guarantees.**
- **Depth at a contrast** (`depth_at_contrast`): the range around the focus
  where the worst of the curves is highest over which that worst curve stays
  at or above the contrast. Its ends are interpolated linearly between
  samples, and an end at the sweep's edge is reported as that edge. There is
  no range when no sample reaches the contrast.
- **The diffraction-limited F-number** (`diffraction_limited_from`): the
  F-number beyond which every sample is at or below the limit (Maréchal's
  1/14 wave by default). A dip below the limit before a rise is ignored.
- **The best aperture** (`best_aperture`): the contrast's peak in F-number,
  a parabola through the best sample and its neighbours. A maximum at an end
  of the sweep is flagged.
- **First order at a conjugate**:
  - `principal_separation`: the separation of the principal points, from
    the focal length, front and back focus and vertex length.
  - `conjugate_track`: f(1 − 1/m), f(1 − m) and their sum.
  - `layout.working_f_number`: F(1 − m/m_p) at the image and
    F(1/m_p − 1/m) at the object. With m_p = 1 these are the thin-lens rules
    and the rule F(1 + |m|).
- **The bridge**:
  - **Sweeps**: through-focus and best-focus sweeps put the image back
    afterwards. `best_focus` moves its sweep while the best sample sits at
    an end.
  - **Stopping down**: `stopped_to` changes only the entrance pupil, on a
    copy.
  - **Used conjugates**: `used_conjugates` refuses an object at infinity.
    Its paraxial 1/(2u′) is `layout.working_f_number` with the measured
    pupil magnification.
  - **Distortion**: `distortion_by_field` scales the paraxial chief ray by
    the object height, or by tan θ for field angles.
  - **OPD**: `opd_by_field` removes piston and tilt per wavelength. At one
    wavelength its RMS is `lens_evaluation.rms_wavefront`'s.
- **Refusals**:
  - Shifts or F-numbers not increasing, or fewer than two.
  - Curves of the wrong length.
  - A focal length that is zero or not finite.
  - A magnification of zero.
  - A pupil magnification that is not positive.
  - An empty sweep, or fewer than three points.

**Not covered.**
- The focus criterion is the caller's: the mean MTF at one frequency here.
- Tilted or decentred lenses.
- Fields along x.
- Vignetting beyond what the lens's apertures and Optiland's field factors do.

**Why silent.** Every reading is a number:
- a depth measured from the wrong focus;
- a diffraction limit read at the first crossing;
- a working F-number without the pupil magnification, off by a factor of two
  for a viewer lens;
- a distortion scaled linearly in field angle;
- a sweep that leaves the image moved.

Each looks plausible.

**Checked by.**
- `test_imaging_operating_point.py` (made-up curves and a thick lens): the
  worst curve's window, the early dip ignored, a parabola's peak, the thick
  lens's principal points by the matrix method, the track at m = −10, the
  working F-number with unequal pupils, the refusals.
- `test_lens_operating.py` (made-up lenses):
  - the best focus is the lens's, and the image is put back;
  - stopped to F/16, a doublet's axial MTF is the aberration-free one;
  - a symmetric pair at unit magnification has no distortion, and its
    working F-number holds;
  - the OPD's RMS is the evaluation's.
- The notebook `47_p8_double_gauss_and_finite_conjugate` reads two double Gauss
  lenses and a finite-conjugate lens from a textbook (private).
