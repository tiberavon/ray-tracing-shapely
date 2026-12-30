---
id: C-IMG-61
title: A lens's cardinal points - the six from one matrix, each from the first surface, with any medium on each side; the same from surfaces, a layout, a prescription and a zoom listing; an afocal system refused; drawn with one label where points coincide
parties:
  provides: imaging_algebra (optical_elements/imaging/cardinal.py: cardinal_points_of_matrix, cardinal_points, layout_cardinal_points, prescription_cardinal_points; zoom.ZoomListing.cardinal_points and principal_planes; matrices.read_matrix's cardinal; analysis/cardinal_drawing.py: draw_cardinal_points, draw_cardinal_diagram; analysis/matrix_sheet.py: show_cardinal), blocks (blocks/cardinal_points.py: cardinal_points)
  relies:   gaussian_beam.abcd_matrix; the LensPrescription record (P-LENS-PRESCRIPTION); svg_renderer's draw_text, draw_glass_path, draw_polyline and draw_annotation_vector
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/cardinal.py, ray_tracing_shapely/optical_elements/imaging/zoom.py, ray_tracing_shapely/optical_elements/imaging/matrices.py, ray_tracing_shapely/analysis/cardinal_drawing.py, ray_tracing_shapely/analysis/matrix_sheet.py); blocks (ray_tracing_shapely/blocks/cardinal_points.py)
port: null
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_cardinal_points.py::test_each_point_meets_its_definition; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_cardinal_points.py::test_the_thick_lens_in_air_and_in_water; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_cardinal_points.py::test_one_surface_and_a_ball_lens; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_cardinal_points.py::test_the_same_points_from_a_layout_a_prescription_and_a_zoom_listing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_cardinal_points.py::test_between_other_planes_the_points_are_the_same_places; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_cardinal_points.py::test_an_afocal_system_has_no_cardinal_points; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_cardinal_points.py::test_the_drawing_shares_a_label_where_points_coincide_and_points_off_the_page_get_an_arrow; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_cardinal_points.py::test_the_block_gives_the_points_and_a_picture
witness: null
tracked_by: null
conflicts_with: null
refines: null
rationale: KC9
since: 0.7
---

# C-IMG-61 — A lens's cardinal points

**Assumptions.** A centred, refracting, paraxial lens: its surfaces (curvatures, the thicknesses between them, the
index in front, between and behind), a `Layout`, a `LensPrescription` or a `ZoomListing` at one position. No
mirrors, no decentring, no aberrations.

**Guarantees.**
- **One set of formulas.** `cardinal_points_of_matrix` gives F, F′, P, P′, N, N′ from the (y, n u) matrix [A B; C D]
  between two planes `length` apart, n before and n′ after: F = n D/C, F′ = L − n′A/C, P = n(D − 1)/C,
  P′ = L + n′(1 − A)/C, N = (n D − n′)/C, N′ = L + (n − n′A)/C, each from the first plane (positive to the right).
  Every other entry point (surfaces, layout, prescription, zoom listing, `read_matrix`) goes through it.
- **The definitions hold.** A ray from F leaves parallel; a parallel ray crosses the axis at F′; P and P′ are
  conjugate at magnification 1; a ray aimed at N leaves from N′ at the same angle. N − P = N′ − P′ = (n′ − n)/power,
  zero in one medium. In air, P and P′ are `Group.from_surfaces`'s planes.
- **The same places from every input.** A layout's surfaces, a prescription (its image surface plays no part: the
  medium behind is its last surface's), a zoom listing's range, and the product of a whole layout read between other
  planes give the same points. `ZoomListing.principal_planes` is P and P′ moved to the range's vertices, in the media
  on each side.
- **Focal lengths.** `focal_length` is 1/power, as in the rest of the library; `rear_focal_length` n′/power (P′ to
  F′) and `front_focal_length` −n/power (P to F).
- **The drawing.** `draw_cardinal_points` marks P and P′ with dashed lines, N and N′ with dots, F and F′ with rings,
  writes one label where points coincide ("P = N"), moves a label that would overlap to a row of its own, and gives
  a point outside the picture's range an arrow at the border with its distance; it returns what it drew.

**On violation.** An afocal system (C zero, or within `tol` of it scaled by the matrix), a range outside the lens, a
mirror or a placed surface in a prescription's range raise `CardinalError` (a `ValueError`; the block
`BlockTypeError`). `read_matrix` reports `cardinal` as None for an afocal product instead of raising.
