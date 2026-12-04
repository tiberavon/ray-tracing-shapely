---
id: C-CORE-04
title: A ray an object absorbs as undefined is counted, recorded with where and why, and warned; a ray meeting a glass outline at a smooth or shallow vertex is traced on with the bisector normal
parties:
  provides: core_simulator (Simulator), core_scene_objects (Glass.get_incident_data)
  relies:   analysis_run_registry (SimulationResult), agentic_layer (the rays table), every design that aims rays at the points where its edges join
port: P-RAY-LINEAGE
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vertex_hits.py::test_a_flat_face_split_at_the_hit_is_the_unsplit_face; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vertex_hits.py::test_a_polyline_lens_traces_the_rays_aimed_at_its_vertices; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vertex_hits.py::test_two_arcs_joined_smoothly_trace_a_ray_through_the_joint; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vertex_hits.py::test_a_corner_still_absorbs_and_is_counted_recorded_and_warned; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vertex_hits.py::test_the_counter_reaches_the_simulation_result
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vertex_hits.py::test_a_corner_still_absorbs_and_is_counted_recorded_and_warned
tracked_by: null
conflicts_with: null
refines: null
rationale: KD2
since: 0.4
---

# C-CORE-04 — No ray ends unsaid at a vertex

**Assumptions.** A glass outline is a closed path of straight, arc and spline
edges. A ray "meets a vertex" when its hit lies within
`EDGE_DETECTION_THRESHOLD` (1e-9 × `length_scale`) of a point where two edges
join. Designed rays are aimed at exactly such points.

**Guarantees.**
- **A vertex hit is probed.** Two rays shifted by `VERTEX_PROBE_OFFSET`
  (1e-6 × `length_scale`) to either side meet the two edges just off the
  vertex. If both enter the glass, or both leave it, and their normals differ
  by at most `VERTEX_KINK_MAX_DEG` (30°), the ray refracts or reflects at the
  vertex with the bisector of the two normals. That is the limit of an
  infinitesimal rounding of the joint, taken at its middle; for a smooth
  joint it is the joint's own normal. The segment carries
  `hit_vertex_kink_deg`, and the run counts it (`total_vertex_hits`).
- **An arc's own ends are on it.** A ray through the joint of two arcs meets
  the joint (upstream's test excludes both arcs' ends, and that ray crossed the
  glass untouched).
- **A true corner is absorbed and said.** A sharper corner, or one where one
  probe enters and the other leaves, is absorbed as upstream absorbs every
  vertex hit. As for any object that returns `isUndefinedBehavior`, the
  simulator:
  - counts it (`total_undefined_behavior`, upstream's `declareUndefinedBehavior`);
  - records it in `undefined_behavior_events`: the object, the point, the
    reason, the brightness lost, the segment;
  - flags the segment (`caused_undefined_behavior`, a column of the rays table);
  - sets the scene's warning at the first one, and emits one
    `RuntimeWarning` per run naming the objects, the first point and the reason.

  `SimulationResult` carries the count, the events and the vertex hits, and
  its XML and text descriptions list them. The parallel ray jobs merge them.

**Invariants.** `total_undefined_behavior` counts every absorption an object
declares undefined, including the surface-merging ones counted before.

**Units and frames.** Positions in scene units; angles in degrees.

**If the assumption is violated.** A vertex probe that lands on another vertex
(edges shorter than about 1e-6 × `length_scale`) is not probed again: the hit
stays undefined, and is counted.

**Divergence from upstream (`KD2`).** Upstream absorbs every vertex hit and
excludes an arc's ends. Both rules are changed here, in `glass.py`, marked
`PYTHON-SPECIFIC (KW-CORE-06)`; the counting is upstream's own.

**Checked by.** `test_vertex_hits.py`; the Köhler lens's exact-corner junctions
in `test_kohler.py::test_the_design_edge_rays_at_the_junctions_pass`.
