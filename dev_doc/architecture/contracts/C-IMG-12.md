---
id: C-IMG-12
title: A lens's pupil coefficients agree by the exchanged rays and by Table A2.1, and two lenses join into one system only when their images and pupils meet, its primary aberrations the sum of theirs
parties:
  provides: imaging_algebra, imaging_measures (core pupils.py: seidel_sums, exchanged, pupil_seidel_sums, pupil_coefficients, pupil_from_image, pupil_chromatic, relative_illumination; bridge lens_system.py: pupil_coefficients, seidel_waves, pupil_colour, relative_illumination_13_6, optic_rows, external_stop, reversed_optic, join)
  relies:   Optiland's paraxial marginal and chief rays and its per-surface indices (C-IMG-02, C-IMG-10)
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/pupils.py; ray_tracing_shapely_optiland/lens_system.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_system.py::test_the_cores_sums_are_optilands_and_the_two_routes_agree
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_pupils.py::test_the_exchanged_rays_give_table_a2_1
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-12 — Pupil coefficients by two routes, and lenses joined

**Assumptions.** A rotationally symmetric lens on its axis, its surfaces
spheres, conics or planes, its object at any distance. Slopes follow
n′u′ = nu − yφ. 𝒦 = nūy − nuȳ. Coefficients are in the book's sign, in waves
at the primary wavelength. The field is taken on the side that makes 𝒦
positive, the frame Optiland's sums are in: a lens turned round has its odd
coefficients flipped.

**Guarantees.**
- **The image sums.** The core's Seidel sums (Table A1.1) of a lens's
  paraxial rays are Optiland's to 1e-9, and they stay finite for a lens that
  images to infinity. Optiland's scale by the image-space marginal slope and
  read NaN there.
- **The pupil coefficients, two routes.**
  - The exchanged route: the Seidel sums with the marginal and chief rays
    exchanged.
  - The identity route: Table A2.1, from the image coefficients and the
    slopes in object and image space.
  - W̄131, W̄222, W̄220 and W̄311 agree by the two to 1e-9.
  - Exchanging twice gives the rays back, and 𝒦 changes sign.
- **The pupil's colour.**
  - C̄_L = ΣĀȳΔ(δn/n) and C̄_T = ΣAȳΔ(δn/n): Table A2.2 prints C̄_T with
    C̄_L's summand; the exchange gives this one.
  - The exit pupil's shift between two wavelengths is −C̄_L/(n′ū′²) of the
    surfaces after the stop, to the linearisation of the dispersion.
- **Joined systems.**
  - `join` returns one `Optic` only when the first's image is the second's
    object and its exit pupil the second's entrance pupil, to `JOIN_RTOL`.
  - Two kinds of meeting: in collimated space (the same beam radius, the
    chief ray's slope the second's field, the gap set where the pupils
    coincide), or at a finite image (the same cone, the same image height,
    the pupils equally far from that image).
  - Its primary coefficients are the sum of its parts' to 1e-9.
  - A system telecentric on both sides has W̄131 = W311, W̄222 = W222 and
    W̄220 = W220.
- **Lenses made for joining.** `external_stop` puts the stop at the front
  focal point, so ū′ = 0 to 1e-9. `reversed_optic` turns a lens round: its
  even coefficients are kept, its odd ones flipped, and it is telecentric in
  object space when the lens was in image space.
- **Refusals.**
  - A join whose image is not the other's object (finite against infinity).
  - A join whose beam radius, cone, field or pupil place differs, the
    mismatch named with both values.
  - A negative gap.
  - An external stop for a finite object, or with no room in front of the
    lens.
  - Index changes not one per surface.

**Not covered.**
- Eq. 13.6 against the real illumination. The real cone of rays (Optiland's
  `RelativeIllumination`, and our own trace, which agree) falls a constant
  0.89 of the equation's at small fields on the book's Cooke with its stop in
  front. `relative_illumination` computes the equation as printed.
- The sixth-order extrinsic aberrations (Table A1.6) and pupil walking
  (Fig. 13.3).
- Joins with a lateral displacement (eq. 13.2).

**Why silent.** Pupil coefficients are numbers of the same size whatever
went wrong: a slope after the surface instead of before, 𝒦 of the wrong
sign, the chief ray's slope after a surface not recomputed. A join with the
pupils a few millimetres apart still traces and still reports sums. Only two
routes that must agree, and a join that names its mismatch, show it.

**Checked by.**
- `test_lens_system.py`: the sums against Optiland's, the two routes, the
  exit pupil's colour, external stop and reversal, two relays and their sums
  and identities, the refusals.
- `test_imaging_pupils.py`: a lens traced by hand, both routes, the double
  exchange, one surface in closed form, the colour and the refusals.

The notebook `46_p4_pupils_and_systems` adds the book's Cooke and stream 45's
five lenses, pupil spherical aberration, eq. 13.6 against the real cone, and
Figs. 13.10 and 13.11.
