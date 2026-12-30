---
id: C-IMG-62
title: Wave coefficients in waves take the wavelength in µm and refuse a value that is not light in µm; lengths have their own name; the agent tool's answer carries its unit, wavelength, sign and terms
parties:
  provides: imaging_algebra (optical_elements/imaging/structural.py: SeidelSums.wave_coefficients, wave_coefficients_mm, wavelength_mm, WAVELENGTH_RANGE_UM; optical_elements/imaging/pupils.py: pupil_coefficients, pupil_coefficients_mm, pupil_from_image), imaging_agentic (ray_tracing_shapely_optiland.lens_agentic: lens_aberrations; ray_tracing_shapely_optiland.imaging: petzval_waves, WAVE_TERM_MEANINGS)
  relies:   the Seidel sums of a lens in mm (pupils.seidel_sums, the bridge's paraxial_surfaces and Optiland's seidels())
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/structural.py, ray_tracing_shapely/optical_elements/imaging/pupils.py)
port: null
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_structural.py::test_wave_coefficients_from_the_sums; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_structural.py::test_a_wavelength_that_is_not_light_in_um_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_pupils.py::test_the_exchanged_rays_give_table_a2_1; src-python/ray_tracing_shapely_optiland/tests/test_lens_blocks.py::test_the_lens_tools_read_what_is_set
witness: null
tracked_by: null
conflicts_with: null
refines: null
rationale: KC9
since: 0.7
---

# C-IMG-62 — Wave coefficients and their unit

**Assumptions.** Seidel sums of a lens whose lengths are in mm (the bridge's and the books' unit). A lens in
another unit takes the lengths and divides by the wavelength in its own unit.

**Guarantees.**
- `SeidelSums.wave_coefficients(wavelength_um)` gives W040 = S_I/8, W131 = S_II/2, W222 = S_III/2,
  W220 = (S_III + S_IV)/4, W311 = S_V/2, W220P = S_IV/4, δW020 = C_L/2, δW111 = C_T in waves of the wavelength in
  µm; `wave_coefficients_mm()` gives the same as lengths. The wavelength has no default: the unit is never assumed.
- `wavelength_mm` takes 0.1 to 20 µm (`WAVELENGTH_RANGE_UM`). The same light in nm (100 to 20000) or in mm (0.0001
  to 0.02) falls outside, so a value in either wrong unit is refused, never read a thousand times off.
- `pupil_coefficients(surfaces, wavelength_um)` and `pupil_coefficients_mm(surfaces)` likewise;
  `pupil_from_image(..., wavelength_um=None)` reads `W` in waves of that wavelength, or in 𝒦's unit when None.
- `lens_aberrations` answers with `unit` ("waves"), `wavelength_um`, `sign` (the book's; Optiland's `seidels()` has
  the opposite one) and `terms` (what each coefficient is, with its divisor), beside `per_surface` and `sum`, which
  include W220P (`petzval_waves`, already inside W220).

**On violation.** A wavelength outside the range raises `ValueError` naming the unit; no wavelength raises
`TypeError`. One call the check cannot see: 1.0 passed to mean "lengths" is 1 µm, light, and gives waves a thousand
times the lengths.
