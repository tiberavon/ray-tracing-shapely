---
id: C-MFG-13
title: The Harvey scatter model and the total integrated scatter reproduce Schaub's worked example, and the conversion to the ABg form states how far the two are apart
parties:
  provides: manufacturability (optical_elements.manufacturing.scatter)
  relies:   a stray-light budget from a face's roughness, the coefficients passed to a non-sequential tracer (Optiland's HarveyShackBSDF)
binds: manufacturability (scatter.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_schaubs_worked_example; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_the_harvey_bsdf_integrates_to_its_tis; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_the_abg_form_is_harveys_only_at_slope_minus_two; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_scatter_refusals_and_sources
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_schaubs_worked_example
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-MFG-13 — Schaub's scatter numbers, and an honest conversion

**Assumptions.** A polished face of RMS roughness σ, index n (-1 for a
mirror), at wavelength λ, scattering by the Harvey model (Schaub eq. 3.24)
with roll-off l and slope s ≤ 0.

**Guarantees.**
- **Schaub's worked example.** `tis` (eq. 3.28) gives 0.0894 % for
  σ = 40 Å, λ = 0.45 µm, n = 1.5354; `harvey_b0` (eq. 3.26) gives
  b0 = 0.07906 sr^-1 with l = 0.01, s = -1.5, and 0.79062 with s = -2.5;
  eq. 3.27 is its limit at s = -2.
- **Consistent.** The Harvey BSDF integrated over the hemisphere at normal
  incidence (2π β dβ, β ≤ 1) is its TIS; `harvey_tis` inverts `harvey_b0`.
- **The ABg form, honestly.** `abg_from_harvey` keeps the peak and the far
  slope (l0 = l, g = -s) and reports the largest ratio of the two forms and
  each one's TIS: they are the same at s = -2 only, and differ by 1.19 times
  at the roll-off for s = -1.5.
- **Sourced.** The AR transmissions (96 %, 99 %), the typical roll-off and
  the roughness range are cited constants.

**Not covered.** Contamination scatter (eq. 3.29 does not reproduce
Schaub's own 0.080 % at level 400), bulk haze, and oblique incidence (the
TIS integral's hemisphere is the one at normal incidence).

**Checked by.** `test_manufacturing_stray.py`.
