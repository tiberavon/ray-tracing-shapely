---
id: C-BRIDGE-22
title: An extruded mirror sheet traces in-plane rays as its 2D mirrors do, and with mirrored ends keeps each ray's projection on its section
parties:
  provides: optiland_scene_bridge (ExtrudedProfileSheet, components_3d; setup_trace's tube_crossings_3d)
  relies:   whoever builds a trough or a light pipe from 2D mirrors (a CMPC or CMEC onto a tube, an angle rotator), through export_sheet_profile with an Extrude
binds: ray_tracing_shapely_optiland (scene_bridge.py, compare_jobs.py, setup_trace.py); ray_tracing_shapely (prisms/profile_export.py, mirrors/sheet_profile.py)
port: P-NSQ-SCENE
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_extruded_sheet.py::test_c_bridge_22_in_plane_rays_leave_where_they_leave_the_2d_mirrors; src-python/ray_tracing_shapely_optiland/tests/test_extruded_sheet.py::test_c_bridge_22_a_trough_with_mirrored_ends_takes_all_of_its_cone; src-python/ray_tracing_shapely_optiland/tests/test_extruded_sheet.py::test_c_bridge_22_what_an_extruded_sheet_refuses
witness: src-python/ray_tracing_shapely_optiland/tests/test_extruded_sheet.py::test_c_bridge_22_a_trough_with_mirrored_ends_takes_all_of_its_cone
tracked_by: null
conflicts_with: null
refines: C-BRIDGE-19
rationale: KB7
since: 0.4
---

# C-BRIDGE-22 — A trough is its section, swept

**Assumptions.** A `body: "sheet"` profile exported with an extrusion
(`export_sheet_profile(mirrors, symmetry={"kind": "extrude", "length": L})`):
every mirror whole, a span each, in the order given; a line a line, a
spline its own spline, a conic a spline through its exact points and
normals. The section need not be symmetric. For mirrored ends, the spans
joined end to end (each turned to start where the last ended) and closed
across the gap from the last back to the first are the section: a trough's
arms and its aperture, a light pipe's walls and its two apertures.

**Guarantees.** `ExtrudedProfileSheet` builds one `ReflectiveComponent` per
span, swept along world y over −L/2 .. L/2: a line a flat face, a spline an
exact `ExtrudedSplineGeometry` checked against the span's samples and
normals (`C-BRIDGE-19`). Each span needs a reflectance. With `end_mirrors`
two flat mirrors of that reflectance, cut to the section's polygon, close
the ends. `components_3d` builds one from a profile entry with
`reflectance` (and `end_mirrors`); `mirrors_from_sheet_profile` gives back
the 2D mirrors, each span whole. The bridge's `tube_crossings_3d` measures a
tubular receiver along the extrusion, each ray at its first arrival on its
wall.

**Invariants.** A ray in the section's plane leaves the sheet where it
leaves the profile's 2D mirrors, in the same direction. Reflection off a
face swept along y, or off an end mirror square to y, keeps the ray's
projection on the section a 2D ray of those mirrors: with mirrored ends a
trough delivers to its receiver every ray whose projection its section
delivers in 2D (an ideal CMPC: all of a ±θ cone, each ray once), and
without them it loses what walks out of its ends.

**If the assumption is violated.** Loud, at construction: a profile that
is not a sheet, a revolved sheet, a span that does not reflect, a span with
no reflectance, a spline whose samples are off its face; in the export, an
extrusion without a length, or mirrors without distinct names.

**Checked by.** The angle rotator (Example 3.5, d = 3 mm, extruded 3 mm,
mirrored ends): 60 in-plane rays leave the 3D sheet at the 2D mirrors'
points to 1e-7 and in their directions to 1e-9. The CMPC onto a Ø 3 mm
tube at 40°, 60 mm long: with mirrored ends, light filling a ±40° cone
reaches the tube, every ray once; open, 3-15 % walks out; at 42° none. The
refusals.
