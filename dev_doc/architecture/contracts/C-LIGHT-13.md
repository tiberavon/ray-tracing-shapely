---
id: C-LIGHT-13
title: A nonimaging brick is a face with a stated property, checked when it is made, carried on a wire only when every check holds; the cup's faces joined are its constructor's section and read its light
parties:
  provides: nonimaging_design (optical_elements/nonimaging_bricks.py: Face, FaceCheck, BrickError, BRICKS, make, join_faces, tir_cup_faces, TIR_CUP_PATHS, FacesGlass); blocks (blocks/nonimaging_bricks.py: face_brick, tir_cup_faces, join_faces; blocks/types.py: the type nonimaging_face; the recipe FacesGlass)
  relies:   the collimator constructions TIRCollimator is made by (lenses/collimator_design.py); TIRCollimator's ring clearance and its free proportions (C-LIGHT-09); BasePrism's labelled edges and design paths; C-SCENE-01 for the recipe; C-LIGHT-11's blocks for the light read on the joined cup
binds: nonimaging_design (ray_tracing_shapely/optical_elements/nonimaging_bricks.py); blocks (ray_tracing_shapely/blocks/nonimaging_bricks.py, ray_tracing_shapely/blocks/types.py: NONIMAGING_FACE)
port: P-NONIMAGING-FACE
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nonimaging_bricks.py::test_the_cup_s_bricks_joined_are_its_constructor_s_section; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nonimaging_bricks.py::test_every_face_s_property_holds_and_its_form_is_made_again; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nonimaging_bricks.py::test_joined_on_an_axis_the_glass_stands_at_f_turned_as_the_axis; src-python/ray_tracing_shapely_optiland/tests/test_bricks_on_light.py::test_a_cup_joined_from_its_bricks_reads_tir_cup_free_s_light
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_nonimaging_bricks.py::test_what_cannot_be_built_is_refused_with_the_reason
tracked_by: null
conflicts_with: null
refines: null
rationale: KC10
since: 0.7
---

# C-LIGHT-13 — A nonimaging brick states its property and is checked when made

**Assumptions.** A section in the canonical frame: the point source F at the origin, the axis along +x, the upper
half (r = y ≥ 0) given; the glass round about the axis. One index for the glass, in air.

**Guarantees.**
- `make(kind, **arguments)` makes every kind `BRICKS` lists: `flat_face` (a floor, an exit, a mount),
  `refracting_wall` (F's light enters it), `collimating_face` (F's light, after a flat face, leaves parallel) and
  `tir_face` (F's light, after a wall, reflects totally and leaves parallel after a flat exit).
- Each face carries its property in words (`guarantees`), the mechanism light meets it by (refract, tir, reflect or
  none) and its checks: each a quantity, its value, its target and a tolerance of 10^-9. A collimating face is
  checked by Snell's law as vectors at every point and by its optical path against (n − 1) t; a TIR face by the
  reflected direction against the incoming one and by the angle against the critical angle; a wall by F lying on
  its air side. The checks are made on the face's points and normals, never by the formula that made them.
- The JSON form is made again from its kind and arguments when read.
- `join_faces` closes the upper half's faces, in order from the axis back to it, into one outline: mirrored about
  the axis, a face that meets the axis made one face across it, an `ST` step where two faces do not meet; each face
  keeps its label, its role and its mechanism.
- `join_faces` takes the glass's index from the faces, the index they were designed for; faces designed for
  different glasses, or for another index than one given, are refused.
- `tir_cup_faces` makes the cup's faces by the bricks, from the same proportions as `TIRCollimator`, and the faces
  joined are its constructor's section exactly, at the defaults and at proportions a search chose; placed by
  `join_faces` on an axis, the cup read by the light blocks gives `tir_cup_free`'s share and books, face by face.
- The blocks pass a face on only when every check holds.

**Invariants.** A face is never changed after it is made: joining makes a new glass, its faces copied.

**On violation.** An unknown kind or argument, numbers that make no such face, a ring that would cut the cup's rim,
faces designed for another glass, faces whose first or last is off the axis, or faces that cross each other raise `BrickError` with the reason (the
blocks' `BlockTypeError`); a check that fails is refused by `face_brick`.

**Not covered.** The Fresnel lens's facets as bricks; faces for a source that is not a point.

Demonstrated in the featuring notebooks.
