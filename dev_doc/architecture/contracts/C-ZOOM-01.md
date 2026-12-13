---
id: C-ZOOM-01
title: A reflector in nested sections is placed by one travel, by the mirror-splitting rule; a placement that cuts one wall through another is refused, the outer section's lit test is the chain's steepest ray against its wall, and the walls go to a scene as 2D mirrors and through a sheet profile to 3D
parties:
  provides: 'nonimaging_design (optical_elements.mirrors.nested_reflector: Section, NestedReflector, Placement, NestingError, sections_from_profile)'
  relies:   a zoom luminaire's sweep over its travel (the 37_ notebooks); export_sheet_profile and mirrors_from_sheet_profile (C-PROFILE-01, C-BRIDGE-15) for the 3D scene
binds: nonimaging_design (optical_elements/mirrors/nested_reflector.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nested_reflector.py::test_c_zoom_01_extended_the_sections_meet_end_to_end; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nested_reflector.py::test_c_zoom_01_retracted_every_section_is_on_the_exit_plane_round_the_innermost; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nested_reflector.py::test_c_zoom_01_the_placement_is_continuous_across_a_stage_s_end; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nested_reflector.py::test_c_zoom_01_the_lost_travel_against_its_closed_form; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nested_reflector.py::test_c_zoom_01_the_chain_s_angle_by_default; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nested_reflector.py::test_c_zoom_01_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nested_reflector.py::test_c_zoom_01_the_mirrors_go_through_a_sheet_profile; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nested_reflector.py::test_c_zoom_01_retracted_the_parked_sections_change_nothing
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nested_reflector.py::test_c_zoom_01_the_lost_travel_against_its_closed_form
tracked_by: null
conflicts_with: null
refines: null
rationale: null
since: 0.4
---

# C-ZOOM-01 — A reflector in nested sections, placed by one travel

**Assumptions.** A revolved reflector cut into sections, given innermost first,
each a wall's half-profile r(s) from its entry (s = 0) to its exit, r > 0; a
source disc of a given radius at z = 0 on the axis, under the first section's
entry. Lengths in scene units (mm).

**Guarantees.**
- **One coordinate.** The travel t runs from 0 (fully extended: the sections
  end to end, one reflector as tall as their lengths' sum) to the lengths'
  sum but the first (fully retracted: every section's exit on the exit plane,
  round the innermost). A travel outside that range is refused.
- **The rule** (US 8,075,162 B2, its description and claims 4, 6 and 10). The
  inner sections are a chain from the source; one section, the outer one, has
  its exit on the exit plane and the chain's top inside it; the rest are
  parked, their exits on the exit plane too. Retracting slides the chain into
  the outermost section first, then into the next. The placement is
  continuous in t, across each stage's end.
- **No wall through another.** Where two sections share a height, the inner
  one's wall stays inside the outer one's (the chain inside the outer and the
  parked ones); a placement that breaks this is refused (`NestingError`),
  naming the two sections and the height. The walls have no thickness.
- **Lit or not.** The outer section is lit when the steepest ray leaving the
  chain's rim, at the chain's half-angle, meets its wall before the exit plane.
  The half-angle is the chain's top section's given one, or the larger of the
  steepest direct ray from the source's disc to that rim and the étendue's
  asin(r_source / r_exit). For two cones and a given angle, the travel where
  the outer cone stops being lit is L − (r_exit − r_chain) / tan θ (the
  "lost travel" that follows it, `lost_travel`, to the scan's step).
- **To a scene.** `mirrors_2d` gives each placed wall as 2D mirrors on both
  sides of the axis (a cone a `Mirror`, a smooth wall a `SplineMirror`), the
  left one named by its section, its image " (image)": `export_sheet_profile`
  keeps the left ones as the revolve's half-section and
  `mirrors_from_sheet_profile` rebuilds them (a smooth wall, a zone, as two).
- **Claim 2 holds in a trace.** Retracted, a 2D trace of a Lambertian
  source leaves the same rays with the parked sections there or not.

**Not covered.** Wall thickness and the housings; the patent's alternative
parking (FIG. 2: a parked section's exit below the beam cone, not on the exit
plane), which matters only for a parked section not fixed to the exit plane,
none in the patent's lens embodiments; the lit test is a meridional edge-ray
test, not a trace (skew rays in 3D may reach a wall it calls unlit).
