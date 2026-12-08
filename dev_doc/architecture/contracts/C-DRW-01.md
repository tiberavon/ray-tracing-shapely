---
id: C-DRW-01
title: The exact solid is the profile's own curves, measured against them before any STEP is written; a solid that misses by more than the tolerance is refused, with the measurements kept
parties:
  provides: cad_export (solid.build_solid, solid.check_solid, solid.build_part)
  relies:   the toolmaker reading the STEP; the FreeCAD document and drawing built from the same drawing.json; C-PROFILE-01's exact samples and normals; C-DRW-03's files named by SHA-256
binds: cad_export (solid.py)
port: P-PROFILE
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_cad/tests/test_freeform.py::test_c_drw_01_two_nurbs_faces_trimmed_by_their_outline_exactly; src-python/ray_tracing_shapely_cad/tests/test_solid.py::test_c_drw_01_circles_and_lines_exactly_and_the_step_reads_back; src-python/ray_tracing_shapely_cad/tests/test_solid.py::test_c_drw_01_a_conic_and_splines_cut_at_the_axis_exactly; src-python/ray_tracing_shapely_cad/tests/test_solid.py::test_c_drw_01_an_asphere_is_interpolated_and_measured
witness: src-python/ray_tracing_shapely_cad/tests/test_solid.py::test_c_drw_01_a_conic_and_splines_cut_at_the_axis_exactly
tracked_by: null
conflicts_with: null
refines: C-PROFILE-01
rationale: KD1
since: 0.1
---

# C-DRW-01 — The exact solid is the profile's own curves, measured

**Assumptions.** A `drawing.json` that `read_drawing` accepts, its
`profile.json` unchanged (`C-DRW-03`); a solid body, revolved about its
axis or extruded along z.

**Guarantees.**
- **Exact where the curve is exact.** A line is a segment, a circle an arc,
  a spline span its own Bézier pieces as one B-spline (cut by de Casteljau
  where the span starts or ends inside a piece, such as at the axis), a conic
  rational quadratic pieces. Only an asphere span is interpolated, through
  `interp_points` of its own points with their tangents.
- **Measured.** Every span is sampled `check_factor` times finer than it was
  built; each sample is placed in the solid at three azimuths (revolve) or at
  both ends and the middle (extrude), and its distance to the solid's faces
  and the angle between the profile's normal and the face are measured.
  A part is accepted within `eps_um` (0.1 µm) and `eps_urad` (20 µrad).
- **Refused loudly.** A part that misses raises `CadError`; its
  `part.check.json` is written with every span's worst distance and angle,
  and no `part.step`. A free generator, a sheet body, an azimuth or a
  changed file is refused before anything is built.
- **Recorded.** `part.check.json` names the drawing's SHA-256, the solid's
  validity and volume, the STEP schema (AP242) and the STEP's SHA-256.

- **A free-form part in 3D.** Each face's NURBS net is a B-spline surface
  with the net's own poles and knots. The outline (a polygon up to 16
  points, else a periodic B-spline through them) is swept along z and cut
  by the two faces. Each face's design points on a grid inside the outline
  are found on the solid, in distance and in normal, against the same
  tolerances. The volume agrees with the faces' height difference
  integrated over the outline within 1e-3. A part whose faces cross on the
  outline, an outline a face does not cover, and a face given as a Forbes
  Q2D fit are refused.

**Not covered.** The FreeCAD document, checked against this STEP
(`C-DRW-09`); a free-form part has none.

**Checked by.** `test_solid.py` and `test_freeform.py` in the satellite
`ray-tracing-shapely-cad`.
