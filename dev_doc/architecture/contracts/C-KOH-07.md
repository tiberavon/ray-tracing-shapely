---
id: C-KOH-07
title: A periodic pair of lenslet plates steers a beam by arctan(d / f), with no light crossing to a neighbouring cell up to a tilt of tan α − tan β
parties:
  provides: nonimaging_design (kohler_plates.PeriodicKohlerPlate, kohler_plates.periodic_plates); analysis_field (kohler_view.plate_passages, plate_report, steering_sweep)
  relies:   a designer steering a beam by moving one array against the other; builder (kohler_report)
binds: nonimaging_design (kohler_plates.py); analysis_field (kohler_view.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_periodic_plates.py::test_c_koh_07_every_cell_is_the_same_and_holds_its_light; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_periodic_plates.py::test_c_koh_07_the_shift_tilts_the_beam_and_inside_the_range_no_light_crosses; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_periodic_plates.py::test_c_koh_07_past_the_range_the_crosstalk_is_the_paraxial_line_and_a_matched_beam_crosses_at_once
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_periodic_plates.py::test_c_koh_07_the_gap_and_the_thickness_each_give_the_other_and_no_gap_is_the_one_piece_array; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_periodic_plates.py::test_c_koh_07_what_cannot_be_a_pair_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_periodic_plates.py::test_c_koh_07_each_plate_is_a_labelled_symmetric_recipe_that_knows_its_cells_where_it_is; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_periodic_plates.py::test_c_koh_07_what_is_not_a_pair_is_not_swept
tracked_by: null
conflicts_with: null
refines: C-KOH-01
rationale: null
since: 0.4
---

# C-KOH-07 — A periodic pair steers

**Assumptions.** Two plates across an air gap, each with one lenslet array
and one flat face, the cells one pitch p wide and facing each other. The
cells take a beam of half-angle α; the beam that lights them, straight down,
has a half-angle β below α. Plate 2 is shifted by d along its flat face.

**Guarantees.**
- **The cells are one cell, repeated.** Each lenslet is the surface that
  sends a level front onto the middle of its partner across the gap (and
  back), solved with the source and the receiver at infinity, not merely far:
  refraction to 1e-12. U1 = U2 = U3 = 2 p sin α, which fixes the thickness
  from the gap or the gap from the thickness. With no gap the pair is
  `PeriodicKohlerLens` (`C-KOH-06`).
- **The range is stated.** With c = tan β / tan α (`fill`): a shift up to
  (1 − c) p / 2 (`clean_shift`) sends at most 1 % of the light to a
  neighbour's lenslet. The tilt there, `clean_tilt_deg`, is
  arctan(tan α − tan β) within 3 % at α = 10°.
- **The tilt.** The light that keeps its cell is tilted by arctan(d / f),
  f = h / n + gap (`focal_length`): paraxial, and at α = 10° the traced tilt
  is 3 to 6 % above it inside the range.
- **Past the range** the crosstalk is (c/2 + d/p − 1/2) / c within 3 points,
  and a beam as wide as the cells (c = 1) loses light at any shift.
- **A sweep repeats exactly**: its rays are spread evenly, not drawn.

**Invariants.** β not below α, no range; neither or both of gap and
thickness; a gap or a thickness no pair can have; a pitch, count or blend out
of range: `KohlerError`, saying which. A sweep of plates not of one design
raises `ValueError`.

**Not covered.** Light in the outermost cells, which a shift pushes past the
other plate's rim; the blends between lenslets, `blend_width` wide, whose
light goes astray (a share of about blend_width / p); Fresnel reflections; a
turn of plate 2 (`clean_turn_deg` is arithmetic, not traced); α much above
10°, where the arithmetic is coarser.

**Checked by.** `test_periodic_plates.py`.
