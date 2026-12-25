---
id: C-IMG-10
title: A lens's stress and symmetry (W, S, R) and its thick Petzval radius read from its rays are the book's algebra on that lens
parties:
  provides: imaging_algebra, imaging_measures (core stress.py: ParaxialSurface, petzval_radius_thick, weighted_power, power_distribution, stop_symmetry, ray_stress, thin_petzval, thin_triplet; bridge lens_stress.py: paraxial_surfaces, lens_stress, element_focal_lengths, n_sin_i, ray_stress_of)
  relies:   Optiland's paraxial marginal and chief rays, its per-surface indices and its real-ray trace (C-IMG-02)
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/stress.py; ray_tracing_shapely_optiland/lens_stress.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_stress.py::test_a_singlet_reads_as_the_book_says
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_stress.py::test_w_and_s_do_not_change_with_scale_or_field
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-10 — Stress and symmetry from a lens's rays

**Assumptions.** A rotationally symmetric lens on its axis, its object at
infinity, its surfaces spheres, conics or planes. Slopes follow
n′u′ = nu − yφ. A surface counts in W and S when it changes the index; a
dummy surface (a stop in air) does not.

**Guarantees.**
- **The Petzval radius** from the surfaces (eq. 12.1) does not depend on the
  thicknesses, reduces to −Σφ/n for thin lenses (eq. 12.2, −n f for one), and
  takes a curved object's own term.
- **W** (eq. 12.6) is 1 for a single surface and 1/√2 for a lens with all its
  power on one of its two surfaces. It falls when the power is split. **S**
  (eq. 12.7) is 0 or more. Neither changes when the lens is scaled, the field
  widened or the pupil opened.
- **n sin I** of a real meridional ray is read at each refracting surface
  from Optiland's trace and the surface's own normal. It is y/R for the
  marginal ray at a sphere, and sin θ for the chief ray through a stop at a
  vertex. **R** (eq. 12.8) is its RMS. A ray the apertures stop reads NaN in
  `ray_stress_of`, and raises in `n_sin_i`.
- **Elements.** Each run of glass between air spaces reads as a thick lens
  in air, a cemented group as one.
- **The thin triplet** (eqs. 12.10–12.13) returns powers and spaces that
  satisfy all four equations to 1e-10, with both spaces positive, or it
  refuses.
- **Refusals.** An object at a finite distance, a surface moved off the
  axis, an afocal lens (no W or S), a surface not a sphere, conic or plane
  for n sin I, and a lens without a stop.

**Not covered.**
- The book's own S values. On its Cooke triplet (0.78 against 0.74) and its
  flat-field Petzval (0.82 against 0.94) they are not reproduced; its W
  values are, within 0.01.
- Finite conjugates (m ≠ 0), aspheres beyond the conic, decentred lenses.

**Why silent.** W and S are numbers of order one whatever went wrong: a stop
counted as a surface, a slope taken after the surface instead of before, the
chief ray's invariant at the wrong surface. Only a lens whose values are
known by hand shows it.

**Checked by.** `test_lens_stress.py` (the singlet by hand, split power, the
stop found, the refusals) and `test_imaging_stress.py` (thin against thick
Petzval, W's ends, W and S invariant to scale, field and aperture, R, the
thin triplet's four equations, the refusals). The notebook
`46_p2_classical_lenses` adds the book's three lenses and stream 45's five.
