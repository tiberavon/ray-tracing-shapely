---
id: C-IMG-01
title: A wave coefficient is in waves at a stated wavelength and in the book's sign; Optiland's Seidel sums reach it by one stated rule
parties:
  provides: imaging_algebra, imaging_measures (ray_tracing_shapely_optiland.imaging: wave_coefficients, wave_coefficients_per_surface, OPTILAND_TO_WAVE_SIGN; optical_elements.imaging.structural)
  relies:   Optiland's aberrations.seidels() (its sign); Sasián's sign (a positive thin lens has positive spherical aberration)
binds: imaging_algebra, imaging_measures (optical_elements/imaging/structural.py, ray_tracing_shapely_optiland/imaging.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_imaging_prescription.py::test_the_sign_rule_and_the_surfaces_adding_up
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_structural.py::test_wave_coefficients_from_the_sums
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.6
---

# C-IMG-01 — The book's sign, by one rule

**Assumptions.** Optiland reports the Seidel sums S of a traced lens, in
lens units, with its own sign. The design layer follows **Sasián**, whose
sign makes an under-corrected positive lens's spherical aberration positive.

**Guarantees.**
- A wave coefficient (W040, W131, W222, W220, W311) is in waves at a stated
  wavelength, never in millimetres and never with the wavelength left open.
- Optiland's sums reach the book's by one rule, `OPTILAND_TO_WAVE_SIGN` =
  −1, applied in one place: W = sign × S / λ, with S_I over 8, S_II, S_III
  and S_V over 2, and (S_III + S_IV) over 4.
- The per-surface coefficients add up to the lens's.
- The core's structural route gives its sums in the book's sign directly.

**Not covered.** Higher orders; Optiland's own aberration displays, which
keep its sign.

**Why silent.** A sign flip leaves every number plausible: an
under-corrected lens reads as over-corrected, and a construction solves for
the wrong target with nothing failing.

**Checked by.** `test_imaging_prescription.py`, and the example notebooks
against the book's tables.
