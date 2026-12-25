---
id: C-IMG-30
title: The classical paraxial and third-order forms (the eccentricity, the stop shift in its form, Wynne's pupil relations and conjugate shift, transverse aberrations from the sums) are the core's own sums and rays, each with a second route
parties:
  provides: imaging_algebra (core optical_elements/imaging/eccentricity.py: eccentricity, chief_from_eccentricity, stop_shift_to, wynne_pupil_sums, conjugate_shifted, shift_marginal, conjugate_shift_for_object); imaging_algebra (core optical_elements/imaging/lens_forms.py: transverse_aberrations, thick_lens, aplanatic_conjugates, axicon_conic, shape_conjugate_from_kidger, shape_conjugate_to_kidger)
  relies:   pupils (seidel_terms, pupil_seidel_sums, ubar_prime, lagrange_invariant), SeidelSums.stop_shifted, mirrors.trace, seidel_tables.real_meridional (core)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/eccentricity.py); imaging_algebra (ray_tracing_shapely/optical_elements/imaging/lens_forms.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_eccentricity.py::test_the_conjugate_shift_is_the_moved_rays_and_a_retrace
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_eccentricity.py::test_the_transverse_forms_are_the_real_rays_as_the_lens_shrinks
tracked_by: null
conflicts_with: null
refines: C-IMG-29
rationale: KD5
since: 0.6
---

# C-IMG-30 — The classical forms are the core's sums

**Assumptions.**
- A coaxial system of refracting and reflecting surfaces, described by its
  paraxial marginal and chief rays at each surface (`stress.ParaxialSurface`).
- The core's sign: Welford's, with the invariant 𝒦 = nūy − nuȳ. Texts that
  write H = −𝒦 have E of the opposite sign, H dE = 𝒦 dE and −Hδ(·) = 𝒦Δ(·).
- Third order: the transverse forms are limits, exact only as aperture and
  field go to zero.

**Guarantees.**
- **The eccentricity** (`eccentricity`): 𝒦E = ȳ/y at each surface. Its
  step from one surface to the next is d/(n′ y_i y_{i+1}), from the marginal
  ray alone.
- **The chief ray from E** (`chief_from_eccentricity`): E = 0 at the stop,
  ȳ = 𝒦Ey, ū = (𝒦/n + uȳ)/y. It is the traced chief ray to rounding.
- **The stop shift** (`stop_shift_to`): S̄ = −ȳ/y at the new stop, the same
  𝒦ΔE at every surface. `SeidelSums.stop_shifted(S̄)` gives the sums of the
  system traced with that stop, to rounding.
- **Wynne's pupil relations** (`wynne_pupil_sums`):
  S̄_I = Σ(ȳ/y)[S_V − 𝒦Āȳ cΔ(1/n)], S̄_II = S_V + 𝒦ΣΔ(ū²),
  S̄_III = S_III + 𝒦ΣΔ(uū), S̄_IV = S_IV, S̄_V = S_II + 𝒦ΣΔ(u²). They equal the
  exchanged rays' sums (`pupils.pupil_seidel_sums`) to rounding. Each was
  derived symbolically for one surface.
- **The conjugate shift** (`conjugate_shifted`): the sums after the marginal
  ray becomes y + κȳ, the chief ray kept, as Wynne's polynomials in κ, with
  the pupil's S̄_I as the last coefficient.
  - They equal a fresh summation over the moved rays (`shift_marginal`).
  - They equal the system retraced with its object at the distance
    `conjugate_shift_for_object` gives.
  - S_IV does not move. With S̄_I = 0, S_V does not move.
- **Transverse aberrations** (`transverse_aberrations`), at the edge of the
  aperture and the field:
  - spherical S_I/(2n′u′);
  - coma 3S_II/(2n′u′);
  - tangential (3S_III + S_IV)/(2n′u′) and sagittal (S_III + S_IV)/(2n′u′);
  - distortion S_V/(2n′u′), or −S_V/(2𝒦) of the image height;
  - axial and lateral colour C_L/(n′u′) and C_T/(n′u′);
  - the Petzval surface's curvature −n′S_IV/𝒦².

  Real meridional rays approach them as the lens is scaled down. The
  Petzval radius equals `stress.petzval_radius_thick`.
- **The thick lens** (`thick_lens`): its power and principal points equal a
  paraxial trace, forwards and turned round.
- **Aplanatic conjugates** (`aplanatic_conjugates`): every real ray from l
  meets the axis at l′, at any aperture.
- **The axicon** (`axicon_conic`): at a large vertex curvature, the
  hyperboloid's sag approaches the cone of half-angle θ.
- **Kidger's thin-lens B and C** (`shape_conjugate_from_kidger`) map to
  X = B and Y = −C.
- **The real meridional trace** (`seidel_tables.real_meridional`) meets a
  conic exactly. Where the surface has no aspheric terms, a steep ray may
  meet a sphere beyond its equator, as in a hyper-hemispherical lens.
- **Refusals**:
  - E where the marginal ray crosses the axis, or with no field.
  - A stop outside the surfaces.
  - The wrong number of thicknesses.
  - An afocal image (u′ = 0) for the transverse forms.
  - A thick lens with n ≤ 1, a negative thickness or no power.
  - A plane, or no change of index, for aplanatic conjugates.
  - A cone half-angle outside (0°, 90°).
  - An object at the entrance pupil, for the conjugate shift.

**Not covered.**
- The chromatic sums under a conjugate shift (they are returned as 0).
- Skew rays: the sagittal form is not checked against real rays here.
- Higher-order aberrations. The transverse forms part from real rays at full
  aperture, and that part is reported, not corrected.
- Afocal images, which are judged in angle.

**Why silent.** Each form gives a plausible number with the wrong sign
convention. E with Kidger's H against the core's 𝒦 flips the stop shift.
The conjugate-shift polynomial with κ of the wrong sign still gives sums of
the right size. A transverse form read without its sign shows an
overcorrected lens as undercorrected. Only a second route catches these.

**Checked by.**
- `test_imaging_eccentricity.py` (a made-up triplet and singlet):
  - the chief ray from E;
  - the stop shift to each surface;
  - Wynne against the exchanged rays;
  - the conjugate shift against the moved rays and a retrace;
  - the transverse forms against real rays at a tenth of the size;
  - the thick lens against a trace;
  - an aplanatic surface's rays;
  - the axicon;
  - the refusals.
- `test_imaging_seidel_tables.py`: a steep ray meets a sphere beyond its
  equator.
- The notebook `48_p2_paraxial_and_third_order` reads a textbook's worked
  numbers (private).
