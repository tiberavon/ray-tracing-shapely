---
id: C-IMG-16
title: A miniature lens's specification, moulding and thermal checks read on an Optiland lens are the core's arithmetic on that lens's numbers
parties:
  provides: imaging_algebra, imaging_measures (core miniature.py: SensorFormat, ONE_THIRD_INCH, half_field_deg, image_circle, pixel_for_nyquist, telephoto_ratio, TABLE_17_1, typical_rows, TABLE_17_2, mtf_targets, TABLE_17_4, plastic, thermal_w020, focus_shift_from_w020, conic_sag, thickness_profile, moulding_findings, LENS_RULES_BY_SHAPE, moulding_material, implied_expansion, FAMILY_SOURCE, tolerance_grade; bridge lens_miniature.py: plastic_material, aspheric_optic, focal_length, set_radius_for_focal_length, focus_distance, total_track, max_field_deg, chief_ray_angle_deg, SensorSpecification, evaluate_sensor, highest_nyquist, element_profiles, moulding_check, molded_measures, molded_review, thermal_focus_shift)
  relies:   the core's evaluation (nyquist_frequency, cutoff_frequency; C-IMG-09); the manufacturing component's rules (LENS_RULES, dfm_check; C-MFG-16), materials (with_index) and thermal bands; the bridge's lens_design (Specification, QualityTarget, relative_illumination, distortion_percent, real_semi_diameters) and lens_evaluation (mtf_at); Optiland's even aspheres, paraxial rays, real rays, FFT MTF and its catalogue's Zeonex E48R
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/miniature.py; ray_tracing_shapely_optiland/lens_miniature.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_miniature.py::test_the_moulding_profile_is_the_cores_from_the_same_numbers
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_miniature.py::test_a_thickness_profile_is_the_centre_and_the_two_sags
tracked_by: null
conflicts_with: null
refines: C-IMG-09
rationale: KD5
since: 0.6
---

# C-IMG-16 — Miniature lenses: specification, moulding, temperature

**Assumptions.** A coaxial lens, the object at infinity, the stop anywhere; faces
spheres, conics or even aspheres (the moulding profile reads conics and A₄ only).
Plastics by n_d and ν (a model glass) or Optiland's catalogue data where it holds
them. The MTF at the primary wavelength.

**Guarantees.**
- **The arithmetic is §17.1's**: the half field atan(D/2f) from the sensor's
  diagonal, N_Q = 1/(2 × pixel), N_C = 1/(λN) (`evaluation`), the telephoto ratio;
  Table 17.2's cells at fractions of N_Q; Table 17.1's columns as limits.
- **One profile, two places**: `element_profiles` reads each element's centre
  thickness, faces (curvature, conic, A₄) and the real rays' height on them, and
  hands them to the core's `thickness_profile`; the bridge's profile is the core's
  on the same numbers to 1e-12. The guidelines (3.2 and 0.32 mm positive, 2.7 and
  0.27 mm negative) are the manufacturing component's `LENS_RULES`, applied by
  `dfm_check` only: `moulding_findings` and `moulding_check` read its findings, and
  a moulder's `Override` changes them there.
- **One part, one report**: `molded_measures` gives an element as the
  manufacturing component measures a part (profile, cooling wall, wall ratio,
  gate edge at the clear aperture, diameter, process band, material, cycle where
  the family has thermal data); `molded_review` runs every rule on it.
- **A plastic is its family with its own index**: `moulding_material` is the
  Table 4.1 family's material (constants and their sources kept) with the
  plastic's glass code from Table 17.4, its source named in ``index_source``.
- **Thermal defocus by two routes**: eq. 7.17 over thin elements on the paraxial
  marginal ray, and Optiland with each element's index moved so its power changes
  by γΔT. Their sign agrees (positive: away from the lens); their size within 10 %
  on the lenses tested.
- **The specification is read on the lens**: the field, CRA, relative illumination
  and distortion at the lens's own full field (which must cover the sensor's
  diagonal); `highest_nyquist` is consistent with `evaluate_sensor`: all MTF cells
  met with a pixel slightly larger than the one it returns, not all with a finer.
- **Refusals.** An unknown plastic or source, a catalogue Optiland does not hold, a
  sensor without a pixel asked for its Nyquist frequency, faces crossing inside the
  aperture or a height beyond a conic's reach, a focal length not reached in the
  bracket, coefficients of the wrong count, a cemented group, aspheric terms beyond
  A₄ in the moulding profile, an element `element_profiles` does not list, not one
  plastic per moulded element.

**Not covered.**
- The housing's expansion in the thermal shift; humidity; birefringence.
- Polychromatic MTF (Optiland's FFT MTF takes one wavelength); a sensor's spectral
  weighting and its micro-lens CRA table.
- The flange, edge geometry outside the clear aperture, and a moulder's own limits
  (passed as overrides).

**Why silent.** A sign at the thermal defocus or a field read at the sensor's
diagonal instead of the lens's both give plausible numbers (a focus moving the
wrong way; a distortion of 4 % for 0.2 %); only the two routes and the tests show
them.

**Checked by.**
- `test_imaging_miniature.py`: §17.1's arithmetic, Table 17.2's order, Table 17.1
  beside a lens, the sag of a sphere, a paraboloid and A₄, the thickness profile,
  the guidelines at their limits, the thin lens's thermal shift −fγΔT, the grades.
- `test_lens_miniature.py`: a made-up two-element plastic lens read back, a radius
  solved for f′, the focus against Optiland's image solve, the profile against the
  core's, the thermal routes, the highest Nyquist against `evaluate_sensor`, the
  refusals.

The notebook `46_p8_miniature_lenses` runs it on the book's four-element lens.
