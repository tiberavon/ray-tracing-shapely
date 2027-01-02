---
id: C-SCENE-02
title: A glass added to a scene, or moved, turned or scaled in it, that overlaps another glass is warned of by name, where and how deep; a touch, a glass wholly inside another and GRIN glasses the scene merges are not overlaps
parties:
  provides: core_scene_objects (Scene.add_object, Scene.glass_overlaps, BaseGlass's move, rotate and scale), analysis.glass_overlap (glass_overlaps, warn_glass_overlaps, GlassOverlap, GlassOverlapWarning)
  relies:   whoever builds or edits a scene (a person, a notebook, a builder, an optimiser that moves glasses)
binds:      core_scene_objects (core/scene.py, core/scene_objs/base_glass.py, analysis/glass_overlap.py)
port: null
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_glass_overlap.py::test_touching_boxes_do_not_overlap_and_a_box_moved_into_another_warns_once; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_glass_overlap.py::test_a_glass_inside_another_is_not_an_overlap_and_a_circle_is_its_circle; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_glass_overlap.py::test_added_turned_and_scaled_into_another_warns_and_the_check_can_be_off; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_glass_overlap.py::test_a_path_edited_by_hand_is_seen_by_a_fresh_check; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_glass_overlap.py::test_a_group_moving_its_parts_one_at_a_time_is_judged_where_it_ends; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_glass_overlap.py::test_a_cemented_pair_of_arcs_does_not_overlap
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_glass_overlap.py::test_touching_boxes_do_not_overlap_and_a_box_moved_into_another_warns_once
tracked_by: null
conflicts_with: null
refines: null
rationale: null
since: 0.7
---

# C-SCENE-02 — Glasses that overlap are warned of

The simulator traces overlapping glasses as upstream does: where glasses
overlap, their indices multiply. Two lenses pushed into each other therefore
trace without complaint, as glass that cannot be made. This contract makes
the scene say so when it happens.

**Assumptions.** A glass's body is its path (arcs followed within 1e-5) or,
for a circle glass, its circle. A glass is moved through its `move`, `rotate`
or `scale`; a path edited by hand is seen by `Scene.glass_overlaps()` (fresh by
default), not when it is edited.

**Guarantees.**
- `Scene.add_object` of a glass, and the end of the outermost `move`, `rotate`
  or `scale` of a glass in a scene, warn (`GlassOverlapWarning`) of each glass
  it now overlaps, once per pair, naming both, the area shared, its depth
  (twice the area over its perimeter) and a point inside it.
- A group that moves its parts one at a time (a designed element's `move`
  calling its parts') is judged where it ends, not on the way.
- Not overlaps: glasses that only touch (an overlap no deeper than
  `DEPTH_TOLERANCE`, 1e-4 scene units: a cemented face drawn twice); a glass
  wholly inside another (upstream's way to give a glass an index relative to
  its surroundings); GRIN glasses when the scene merges them
  (`symbolic_body_merging`).
- `scene.check_glass_overlaps = False` stops the warnings; `glass_overlaps`
  still finds them.

**Not covered.** Mirrors, blockers and other objects (the simulator reports
the incompatible overlaps a ray meets); 3D solids; a minimum clearance between
glasses (the lens optimisers keep their own: `C-LIGHT-07`, `C-IMG-17`).

**Why a warning, not an error.** The overlap is physically defined in the
trace, and a scene may be meant that way; refusing it would break scenes the
JavaScript simulator opens.
