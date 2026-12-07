---
id: C-BRIDGE-19
title: An extruded profile's spline span becomes an exact extruded spline face; repeated labels each get a face; a placed solid moves as one
parties:
  provides: optiland_scene_bridge (scene_bridge.face_from_span, ExtrudedPolygonSolid; geometry.ExtrudedSplineGeometry)
  relies:   a 2D design with curved edges (a lenticular Köhler plate) traced in 3D, alone or crossed with a copy turned about its axis
binds: optiland_scene_bridge (scene_bridge.py, geometry.py, visualization/renderers.py)
port: P-NSQ-SCENE
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_extruded_spline.py::test_c_bridge_19_the_plate_traces_meridional_rays_as_in_2d
witness: src-python/ray_tracing_shapely_optiland/tests/test_extruded_spline.py::test_c_bridge_19_hits_are_the_cubics_roots_and_the_normal_the_curves; src-python/ray_tracing_shapely_optiland/tests/test_extruded_spline.py::test_c_bridge_19_both_rims_are_built_and_other_curves_refused_by_name; src-python/ray_tracing_shapely_optiland/tests/test_extruded_spline.py::test_c_bridge_19_the_plate_turned_traces_the_same_rays_turned; src-python/ray_tracing_shapely_optiland/tests/test_extruded_spline.py::test_c_bridge_19_two_crossed_plates_spread_a_beam_over_a_square
tracked_by: null
conflicts_with: null
refines: C-BRIDGE-02
rationale: KB7
since: 0.4
---

# C-BRIDGE-19 — Extruded spline faces, distinct names, placed solids

**Assumptions.** An `extrude` profile (C-PROFILE-01) whose spans are lines
or splines: a spline span carries its `curve` (`points`, unit `tangents`,
optionally `domain`), the 2D glass edge's cubic Hermite spline, and its
samples and outward normals in `points` / `normals`.

**Guarantees.**
- **The spline face is exact.** `face_from_span` builds a spline span as an
  `ExtrudedSplineGeometry`: the curve in the profile's (x, z), swept along y
  over the solid's length. A ray's hit is a root of the cubic
  g(u) = (x(u) − o_x) d_z − (z(u) − o_z) d_x of the segment it meets,
  bracketed on 16 sub-intervals and bisected to round-off; the normal is the
  curve's own, with no y component. Every stored sample lies on the face
  within `SAG_TOL` (1e-9), every stored normal agrees within `SLOPE_TOL`
  (1e-9 on 1 − |cos|), and n_geom points into the solid; otherwise
  `ValueError`. A sample on the curve's end is checked by its distance to the
  end alone.
- **Meridional rays trace as in 2D.** A `PeriodicKohlerLens` plate exported
  as an extrusion traces rays in its section along the 2D main path, exit
  directions within 1e-9 and exit points within 1e-8 (F141: at a blend of
  radius r_b, the comparison's own 1e-9 pencil spread turns the direction by
  about 1e-9 (n − 1) / r_b per face, 1e-8 for r_b = 0.05).
- **Repeated labels each get a face (F140).** `span_names` names the spans:
  a label already used gets `-2`, `-3` ...; `build_faces_from_profile` keys
  its faces by those names, so a plate's two `RIM` spans are two faces.
- **Other curves are refused by name.** A circle, conic or any other curve in
  an extrusion raises `NotImplementedError` naming its type.
- **End caps follow the curve.** A cap's outline (and the containment
  check's) takes each spline span at `CAP_SAMPLES_PER_SEGMENT` (8) points per
  segment: between them the cap follows the chord.
- **A placed solid moves as one.** `ExtrudedPolygonSolid(cs=...)` gives every
  face and cap `cs` as its reference frame: the plate turned 90° about its
  axis traces the same rays turned, to 1e-9. `check_end_cap_crossings` and
  `import_from_optiland` read in the solid's frame.
- **Names for a shared scene.** `name_prefix` puts a prefix before every
  component name (`P1.KT`), so two solids from one profile share a scene and
  `compare_2d_3d` names their hits; `face()` takes the bare name.

**Invariants.** Two crossed plates (the second turned 90° about the axis):
a collimated beam through both leaves within the square of half-angle α
(+0.3°), its corners filled.

**Units and frames.** The profile's length unit; the solid's frame is the
profile's, (a, b) at (x, 0, z), extruded along y, placed by `cs`.

**If the assumption is violated.** Loud: an unsupported curve raises
`NotImplementedError`, a face off its samples `ValueError`. A ray tangent to
the curve within one sub-interval passes it (as for `C-BRIDGE-08`'s spline
of revolution).

**Checked by.** `test_extruded_spline.py`.
