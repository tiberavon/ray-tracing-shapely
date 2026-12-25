---
id: C-IMG-31
title: Aberrations measured from traced rays (the wavefront integrated from a fan, the geometric MTF summed over equal-area rings, Conrady's D − D chromatic wavefront) each agree with Optiland's own measure of the same lens
parties:
  provides: imaging_algebra (core optical_elements/imaging/ray_measures.py: wavefront_from_fan, equal_area_rings, geometric_mtf, conrady_delta_w, relative_partial_dispersion, secondary_spectrum_power); imaging_measures (bridge lens_measures.py: ray_fan, opd_at, fan_wavefront, ring_mtf, conrady_fan, chromatic_opd_difference)
  relies:   image_quality.diffraction_transfer, chromatic (partial_dispersion, secondary_spectrum, chromatic_focal_shift), evaluation.cutoff_frequency (core); Optiland's real-ray trace, Wavefront, GeometricMTF and surface apertures (bridge)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/ray_measures.py); imaging_measures (ray_tracing_shapely_optiland/lens_measures.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_measures.py::test_conrady_is_optilands_difference_over_a_narrow_band
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_measures.py::test_a_fan_integrates_to_optilands_wavefront
tracked_by: null
conflicts_with: null
refines: C-IMG-30
rationale: KD5
since: 0.6
---

# C-IMG-31 — Aberrations measured from rays agree with Optiland's

**Assumptions.**
- A rotationally symmetric lens traced with real rays, its object at
  infinity, its object and image spaces in air (no dispersion there).
- Wavefronts of a few waves. The second routes are first-order relations
  (a slope integrated, an index change times a path), and they part from
  the subtracted or diffracted measure as the wavefront grows.
- Relative pupil coordinates in [−1, 1]; frequencies in cycles per unit of
  the trace's lengths.

**Guarantees.**
- **The wavefront from a fan** (`wavefront_from_fan`):
  W(ρ) = n′sinU′ ∫₀^ρ δ dρ by the trapezium rule, W(0) = 0. For a polynomial
  wavefront it is exact as the fan grows fine.
- **The beam's own n′sinU′** (`ray_fan`): the mean of the rim rays' sines in
  the fan's section, measured from the chief ray. On axis this is the
  marginal ray's n′M′. Off axis the beam narrows, and the axial value would
  make a tangential fan 10-20 % too wide.
- **A fan integrated is Optiland's wavefront** (`fan_wavefront`): within a
  few per cent of its peak-to-valley, sagittal and tangential, near focus.
  The gap grows with pupil distortion and defocus.
- **The equal-area rings** (`equal_area_rings`): n rings, ring k cut into
  2k − 1 segments a half, mirrored. That is 2n² rays, each for the same
  area, at its segment's mid-area radius.
- **The geometric MTF** (`geometric_mtf`): |Σ w exp(−2πi f δ)| / Σ w, times
  the aberration-free MTF when the cutoff is given. A uniform blur disc gives
  |2J₁(x)/x|, and a point gives the aberration-free MTF alone.
- **The ring MTF is Optiland's geometric MTF** (`ring_mtf`): to 0.02 at
  every field, with or without vignetting. Rays the optic's apertures stop
  are left out, and the share kept is reported.
- **Conrady's D − D** (`conrady_delta_w`, `conrady_fan`):
  δW = Σ δn (D_chief − D), from one trace at the primary wavelength, the
  path in each space between the surfaces' recorded global ray points.
  - Between close wavelengths it is Optiland's wavefront at the two,
    subtracted, to a fraction of a per cent of the difference.
  - The gap grows as the square of the band.
  - Off axis, compare with the tilt removed: Optiland measures each
    wavelength from its own chief ray.
- **Partial dispersion** (`relative_partial_dispersion`):
  p = (n_F − n_d)/(n_F − n_C), minus `chromatic.partial_dispersion` at d.
- **The secondary spectrum** (`secondary_spectrum_power`):
  δK = K(p₁ − p₂)/(V₁ − V₂) = K_F − K_d. So f_d − f_F = f²δK, which is
  `chromatic.secondary_spectrum` with P = −p.
- **Refusals**:
  - A fan with fewer than two points, repeated or out-of-range ρ.
  - No rings.
  - An MTF with no rays, mismatched weights or a cutoff that is not positive.
  - Paths that do not match the spaces.
  - No dispersion, or equal V numbers.
  - A fan along an axis other than x or y.
  - A chief ray the apertures stop.
  - A fan integral over a vignetted fan.
  - A dispersive object or image space for D − D.

**Not covered.**
- Wide bands across colour-corrected lenses. There the F − C difference is a
  small residual of large terms, so the first-order D − D parts from the
  subtraction by a few hundredths of a wave on axis, more at the field's
  edge. The gap is reported, not corrected.
- The diffraction MTF. The geometric MTF times the aberration-free factor is
  right for large aberrations and for none, and pessimistic in between.
- Objects at a finite distance; skew fans other than the sagittal section.

**Why silent.** Each measure gives a plausible number when its bookkeeping
is wrong. Optiland records ray points in global coordinates. Adding each
surface's vertex again stretches every path, and D − D then comes out 10-20 %
off, with the right shape and sign. A fan integrated with the axial NA looks
right on axis and is wrong off it. A partial dispersion of the other
definition flips the secondary spectrum's sign. Only a second route catches
these.

**Checked by.**
- `test_imaging_ray_measures.py` (made-up data):
  - a polynomial fan integrated;
  - the rings' counts, areas and mirror symmetry;
  - a blur disc's and a point's MTF;
  - Conrady's sum;
  - p against the partial dispersion and the secondary spectrum against the
    focal shift;
  - the refusals.
- `test_lens_measures.py` (a made-up triplet near focus):
  - the sagittal and tangential fans against Optiland's wavefront;
  - the ring MTF against Optiland's geometric MTF;
  - D − D over a narrow band against the subtraction;
  - the refusal.
- The notebook `48_p3_aberrations_measured` reads a textbook's worked numbers
  (private).
