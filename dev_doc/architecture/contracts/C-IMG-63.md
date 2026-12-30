---
id: C-IMG-63
title: Each surface's share of the real wavefront is the change of the Zernike fit across it, each space measured against its own reference; the surfaces and the image shift add up to Optiland's ZernikeOPD, and the agent tool's answer carries its unit, sign and the Seidel terms in the same units
parties:
  provides: imaging_measures (ray_tracing_shapely_optiland/lens_wavefront.py: wavefront_by_surface, WavefrontBySurface, seidel_as_zernike, paraxial_field, TERMS, FAR_FACTOR), imaging_agentic (ray_tracing_shapely_optiland.lens_agentic: lens_wavefront_by_surface)
  relies:   Optiland's sequential trace and its per-surface records (positions, direction cosines, optical path), its paraxial marginal and chief rays, its exit-pupil point, its chief-ray reference sphere and launch-phase restoration (wavefront.strategy), its hexapolar distribution and Zernike bases; C-IMG-38's differencing across spaces; C-IMG-62's wavelength check
binds: imaging_measures (ray_tracing_shapely_optiland/lens_wavefront.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_wavefront.py::test_surfaces_add_up_to_the_whole_lens_which_is_optilands; src-python/ray_tracing_shapely_optiland/tests/test_lens_wavefront.py::test_near_the_axis_each_surface_is_its_seidel_terms; src-python/ray_tracing_shapely_optiland/tests/test_lens_wavefront.py::test_the_seidel_forms_are_optilands_fit; src-python/ray_tracing_shapely_optiland/tests/test_lens_wavefront.py::test_collimated_and_telecentric_spaces; src-python/ray_tracing_shapely_optiland/tests/test_lens_wavefront.py::test_what_is_not_read_is_refused; src-python/ray_tracing_shapely_optiland/tests/test_lens_blocks.py::test_the_lens_tools_read_what_is_set
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_wavefront.py::test_a_concave_mirror_is_its_seidel_spherical_term
tracked_by: null
conflicts_with: null
refines: C-IMG-38
rationale: KD5
since: 0.7
---

# C-IMG-63 — The real wavefront, surface by surface

**Assumptions.** A centred lens (no surface tilted or decentred) in Optiland, its image space not afocal, the field
along y. Lengths in mm, the wavelength in µm.

**Guarantees.**
- `wavefront_by_surface(optic, field_hy, wavelength_um=None, *, num_rings, num_terms, zernike_type)` traces the
  chief ray and one hexapolar grid once. In each space after a surface, the rays are measured against the sphere
  centred where the real chief ray meets the space's paraxial image plane, through the centre of the space's
  paraxial pupil; a space whose paraxial image is at infinity against the plane through the pupil square to the
  chief ray, one whose pupil is at infinity against the sphere of infinite radius (an axis crossing farther than
  `FAR_FACTOR` times the beam's size is at infinity). Inside the lens a ray meets its sphere on the pupil's side;
  in the image space on Optiland's side.
- Each space is fitted with Zernike terms in the rays' normalised entrance-pupil coordinates, the same in every
  space, over the rays that reach the image. A surface's terms are the fit after it less the fit before it.
- The whole lens (`total`) is measured as Optiland's `ZernikeOPD` measures it (the sphere centred on the chief ray
  at the image surface, through Optiland's exit-pupil point, the launch phase restored); `image_shift` is it less
  the last space. The surfaces and the image shift add up to `total` exactly, and `total` is `ZernikeOPD`'s fit
  with the same rings, terms and type.
- The sign is the book's (`lens_aberrations`', `ZernikeOPD`'s). With `noll` (the default) or `standard` each
  coefficient is an RMS in waves; `fringe` coefficients are not normalised and have no `rms`.
- `seidel_as_zernike(W, H)` puts the wave coefficients (edge heights) in Noll's RMS terms: spherical W040/(6√5),
  coma W131 H/(3√8) with tilt W131 H/3, astigmatism −W222 H²/(2√6), focus W040/(2√3) + W222 H²/(4√3) +
  W220 H²/(2√3); distortion is left out (the sphere is centred on the real chief ray). Near the axis each surface's
  real terms are these.
- `lens_wavefront_by_surface(field_hy, name)` answers with `unit`, `wavelength_um`, `field_hy`, `sign`, `terms` (each
  name's n and m), `per_surface`, `image_shift`, `total`, `rms` and `references`, and each surface's Seidel terms in
  the same units (`seidel_per_surface`).

**On violation.** A tilted or decentred surface, an afocal image space, a wavelength that is not light in µm, an
unknown Zernike type, fewer than 4 terms or 2 rings, no ray reaching the image, or a space whose rays miss its
sphere (its image too close to its pupil) raise `ValueError` naming the cause. What is not checked: where rims or a
central hole leave an annulus, the Zernike terms are not orthogonal on it and the RMS values are approximate; the
split depends on the reference chosen for each space, and a surface's terms hold what the surfaces before it sent
it.
