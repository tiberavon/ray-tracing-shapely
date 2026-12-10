---
id: C-KOH-08
title: Through a 3D shell mixer's dome of cells, a die off the axis appears as the whole emitter from above and from every side; the light that passes under it or crosses between cells is reported
parties:
  provides: nonimaging_design (optical_elements.freeform.ShellDome); analysis_field (kohler_view.apparent_origins_3d); optiland_scene_bridge (shell.ShellDomeSolid)
  relies:   a designer mixing the dies of a colour LED
binds: nonimaging_design (optical_elements/freeform/shell3d.py); analysis_field (kohler_view.py); optiland_scene_bridge (shell.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_shell_dome.py::test_c_koh_08_a_die_off_the_axis_appears_as_the_whole_emitter_from_every_side; src-python/ray_tracing_shapely_optiland/tests/test_shell_dome_3d.py::test_c_koh_08_optiland_traces_the_dome_as_the_dome_does
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_shell_dome.py::test_c_koh_08_the_middle_s_light_goes_to_each_cells_q_and_p_s_leaves_as_if_from_the_middle; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_shell_dome.py::test_c_koh_08_on_a_cells_meridian_the_dome_is_the_2d_shell; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_shell_dome.py::test_c_koh_08_the_faces_are_the_envelopes_of_all_the_ovals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_shell_dome.py::test_c_koh_08_what_misses_is_counted_and_what_cannot_be_is_refused; src-python/ray_tracing_shapely_optiland/tests/test_shell_dome_3d.py::test_c_koh_08_the_dome_is_closed
tracked_by: null
conflicts_with: null
refines: C-KOH-01
rationale: null
since: 0.4
---

# C-KOH-08 — The shell mixer in 3D

**Assumptions.** An emitter in the plane z = 0, within a circle of diameter
`width` about the origin, under a glass dome in air. `march_shell` builds the
2D section (Chaves section 12.5).

**Guarantees.**
- **Each cell is the 2D channel turned** (p. 492): its inner face the oval
  of revolution about EQ, its outer one about EP. Light from E goes through Q
  and light through P leaves as if from E, to 1e-9; on a cell's meridian it
  is the 2D shell.
- **The faces are whole**: the nearest of the inner ovals and the farthest of
  the outer ones, with creases and no steps. The solid is closed.
- **A die off the axis appears as the whole emitter**, from above and from
  four sides (15 to 60 degrees): at 0.6 of the emitter's half-width its light
  appears centred within 0.12 of the width, spread 0.24 to 0.35 of it (a
  uniform square's is 0.289).
- **What is not mixed is counted**: the light under the foot (`missed`), and
  the crosstalk, none from within 0.8 of the emitter's half-width.
- **Optiland's trace** of `ShellDomeSolid`, with no Fresnel loss, is the
  dome's own to 1e-9.

**Invariants.** Heights out of order or no channels: `ValueError`,
`KohlerError`. A ray born outside the hollow: `ValueError`.

**Not covered.** The book's cylindrical bottom row: the light under the foot
(about 10 % of a Lambertian emitter's) is not mixed. Dies past the circle (a
square's corners, unless `width` is its diagonal). The tiling, which is ours.
Rounded creases, as moulding leaves.

**Checked by.** `test_shell_dome.py`; the bridge's `test_shell_dome_3d.py`.
