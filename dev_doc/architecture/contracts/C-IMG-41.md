---
id: C-IMG-41
title: A Gaussian beam is carried through a lens's paraxial matrix by its q parameter and judged against the 1/e² clear apertures; an afocal lens's wavefront is measured from a plane at right angles to the chief ray, and its coma by the sine condition's output height
parties:
  provides: imaging_algebra (gaussian_beam.py: rayleigh_range, beam_radius, wavefront_radius, divergence, q_parameter, transform_q, abcd_matrix, beam_from_q, Beam, aperture_transmission); imaging_measures (lens_afocal.py: afocal_wavefront, sine_condition_height, SineHeight)
  relies:   Optiland's sequential trace with each ray's optical path and its recorded points and directions per surface; the bridge's opd_at (C-IMG-31) as the second route
binds: imaging_algebra (optical_elements/imaging/gaussian_beam.py); imaging_measures (ray_tracing_shapely_optiland/lens_afocal.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_afocal.py::test_an_expanders_wavefront_from_a_plane_and_its_sine_condition_height
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_gaussian_beam.py::test_a_lens_a_telescope_and_an_aperture
tracked_by: null
conflicts_with: null
refines: C-IMG-35
rationale: KD5
since: 0.6
---

# C-IMG-41 — Gaussian beams, and an afocal lens judged as a whole

**Assumptions.**
- A beam's radius w is its 1/e² irradiance radius. Lengths and the vacuum wavelength are in one unit; n is the
  medium's index.
- A paraxial matrix acts on (y, n u), as the core's y-nu trace builds it.
- An afocal lens is traced from an object at infinity, its last surface (or a plane behind it) the image surface.

**Guarantees.**
- **Closed forms** (core): z_R = π w₀² n/λ; w(z) = w₀ √(1 + (z/z_R)²); R(z) = z (1 + (z_R/z)²), infinite at the
  waist; θ = λ/(π w₀ n); q = z + i z_R.
- **The ABCD law** (`transform_q`): q′/n′ = (A q/n + B)/(C q/n + D). `abcd_matrix` builds the matrix from
  curvatures, thicknesses and indices, the thicknesses reduced by their index.
- **`beam_from_q`** gives w, R, w₀, the distance to the waist (positive when it lies ahead) and z_R. A q with
  no positive imaginary part is refused.
- **`aperture_transmission`**: 1 − exp(−2a²/w²), 1 − e⁻² at a = w.
- **The afocal wavefront** (`afocal_wavefront`): the chief ray's optical path less the ray's, both from a
  plane at right angles to the incoming beam to a plane at right angles to the chief ray after the last
  surface, in lengths. On an afocal lens it equals the wavefront of a perfect lens put behind it.
- **The sine-condition height** (`sine_condition_height`): the real marginal ray's height on a surface, the
  paraxial height there (scaled from a ray at 1e-5 of the pupil), and their ratio less one. Zero offence is
  the afocal sine condition, freedom from coma.

**Not covered.**
- **Truncated or higher-order beams.** A beam clipped inside its 1/e² radius is no longer Gaussian; the
  transmission is reported, the diffraction it causes is not.
- **Astigmatic and elliptical beams.** One section at a time: the caller carries x and y apart.
- **Defocused output.** For a lens not quite afocal the wavefront from a plane includes the defocus; a perfect
  lens behind it measures from a sphere centred elsewhere, and the two differ.

**Why silent.**
- **A wavefront of a fraction of a wave.** Optical paths that start on a plane square to the axis rather than to
  the beam add a tilt equal to the field angle times the height; a waist placed with q's sign reversed lies on
  the wrong side of the lens. Both give plausible numbers.

**Checked by.**
- `test_imaging_gaussian_beam.py`: free space by the ABCD law against the closed forms; a slab's reduced
  thickness; a thin lens against the beam's lens law; a −20/+80 mm telescope multiplying the waist by 4 and
  dividing the divergence by 4; the aperture rule; bad inputs refused.
- `test_lens_afocal.py`, on a made-up afocal expander: the wavefront from a plane equals a perfect lens's
  behind it; the chief ray's is zero; the sine-condition height agrees with the paraxial at a small aperture.
- The notebook `49_p5_laser_optics` reads a textbook's expanders, f-θ lens and disk lenses (private).
