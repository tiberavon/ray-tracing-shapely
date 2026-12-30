---
id: C-IMG-60
title: A layout's matrices - one unimodular 2 x 2 matrix on (y, n u) per gap and power, the layout's own trace; the pupils from the chief ray, the same as the stop imaged through each side; the sheet draws every step and says what it cannot draw
parties:
  provides: imaging_algebra (optical_elements/imaging/matrices.py: layout_steps, system_matrix, trace_steps, read_matrix, layout_pupils, pupil_layout; analysis/matrix_sheet.py: draw_matrix_sheet), blocks (blocks/matrix_sheets.py: matrix_sheet)
  relies:   the paraxial y-nu trace (layout.trace_layout, layout_marginal, layout_chief); zoom.conjugates; svg_renderer's draw_matrix and draw_text
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/matrices.py, ray_tracing_shapely/analysis/matrix_sheet.py); blocks (ray_tracing_shapely/blocks/matrix_sheets.py)
port: null
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_matrix_sheets.py::test_the_matrices_are_the_layouts_own_trace_and_unimodular; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_matrix_sheets.py::test_the_steps_between_the_surfaces_are_abcd_matrix; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_matrix_sheets.py::test_the_eyes_entrance_pupil; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_matrix_sheets.py::test_the_pupils_from_the_chief_ray_are_the_stop_imaged; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_matrix_sheets.py::test_the_reading_names_the_special_planes; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_matrix_sheets.py::test_a_stop_at_the_focus_is_telecentric_and_a_bare_stop_is_its_own_pupil; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_matrix_sheets.py::test_the_sheet_draws_a_matrix_for_every_step_inside_its_frame; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_matrix_sheets.py::test_the_block_gives_the_sheet_and_block_value_writes_it_as_svg
witness: null
tracked_by: null
conflicts_with: null
refines: null
rationale: KC9
since: 0.7
---

# C-IMG-60 — A layout's matrices, its pupils and the sheet

**Assumptions.** A centred, paraxial system as a `Layout`: powers (thin lenses or surfaces), the spaces after each,
the indices after each, the object (at a distance or at infinity) and the stop. No mirrors, no decentring, no
aberrations.

**Guarantees.**
- **The matrices are the trace.** `layout_steps` gives one step per gap (t/n in its index) and per power (−φ), in
  the light's order; each matrix acts on (y, n u), has determinant 1, and a ray carried through them is
  `trace_layout`'s on every plane. Between the first surface and the last their product is
  `gaussian_beam.abcd_matrix`'s.
- **The reading.** `read_matrix` says B = 0 (the planes are object and image, magnification A, D = 1/A), C = 0
  (afocal, the slopes' ratio D n/n′), A = 0 (the end plane the back focal plane) and D = 0 (the start plane the
  front focal plane), and where the start plane is imaged (`zoom.conjugates`).
- **The pupils.** `layout_pupils` puts each pupil where the chief ray crosses the axis in object and in image
  space, as wide as the marginal ray through the stop's rim is there; `pupil_layout` images the stop through the
  surfaces on one side (the entrance side walked backwards). The two agree (1e-9) on random layouts.
- **The sheet.** `draw_matrix_sheet` draws one matrix per step and their product, each a group of its own, all
  text inside the frame, and returns every number it drew (steps, product, reading, pupils, ray table). A gap
  over three median gaps is drawn cut and its length said.

**On violation.** A gap that is not finite, an unknown view or side, and a stop no ray can be aimed at (on the
object or the image) raise `MatrixError` (the block `BlockTypeError`). A pupil at infinity is not an error: the
pupil is reported at infinity, the sheet ends at the last surface and says the system is telecentric there. A stop
with no surface on the side asked gives a sheet with only that note.
