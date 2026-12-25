---
id: C-BRIDGE-25
title: A swept pipe is built closed from exact surfaces (cylinders, torus sections for its bends, its tip revolved), every rim meeting another; its torus sections meet a ray where the torus equation holds, to round-off; a straight sweep is the revolved pipe; the skew invariant h is kept along each straight run and reported for those only
parties:
  provides: 'optiland_scene_bridge (ray_tracing_shapely_optiland.sweep: SweptProfileSolid, sweep_frames; geometry.TorusSectionGeometry; invariants.run_frames, sweep_invariants; visualization.renderers.SweptProfileRenderer3D)'
  relies:   a profile of symmetry kind sweep (C-PROFILE-01, schema 1.6), written by the 2D LightPipe (sweep_symmetry); the revolve bridge for the tip's spans (C-BRIDGE-07, C-BRIDGE-08) and its closed-solid checks (C-BRIDGE-09)
binds: optiland_scene_bridge (ray_tracing_shapely_optiland/sweep.py, geometry.py, invariants.py)
port: P-PROFILE
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_sweep.py::test_c_bridge_25_the_torus_intersection_is_exact; src-python/ray_tracing_shapely_optiland/tests/test_sweep.py::test_c_bridge_25_grazing_rays_along_the_inner_wall; src-python/ray_tracing_shapely_optiland/tests/test_sweep.py::test_c_bridge_25_a_straight_sweep_is_the_revolve; src-python/ray_tracing_shapely_optiland/tests/test_sweep.py::test_c_bridge_25_a_bent_pipe_is_watertight_and_keeps_h_along_each_run; src-python/ray_tracing_shapely_optiland/tests/test_sweep.py::test_c_bridge_25_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_light_pipe.py::test_a_bent_pipe_exports_as_a_sweep
witness: src-python/ray_tracing_shapely_optiland/tests/test_sweep.py::test_c_bridge_25_the_torus_intersection_is_exact
tracked_by: null
conflicts_with: null
refines: null
rationale: KB7
since: 0.5
---

# C-BRIDGE-25 — A bent pipe, exact and closed

**Why it exists.** The light-pipe study could not trace a bent pipe in 3D (a
torus was refused), and a faceted bend would break the invariant its
diagnosis rests on.

**Assumptions.** A sweep profile: a circle of the pipe's diameter swept
along a centre line of straight runs and circular arcs, each bend wider than
the pipe, the tip mirror-symmetric about the last run's axis and its spans
each labelled once a side.

**Guarantees.**
- **One exact surface per part.** The input face is a disc, a straight run a
  cylinder (a flared last run a frustum), a bend a `TorusSectionGeometry`, the
  tip's spans what the revolve bridge makes of them about the last run's axis.
  Each face takes its label's span: its mechanism, its finish, its scatter
  (`C-BRIDGE-24`).
- **Closed.** Every rim of every face meets another face's rim within
  Optiland's watertight tolerance (a torus section's rims are its two end
  circles), and rays from a point on the centre line cross the boundary an
  odd number of times; otherwise the solid is refused before any ray moves.
- **The torus, exact.** A ray meets a torus section at the nearest root of
  its quartic that lies within the section's angle, found for every ray at
  once (companion-matrix eigenvalues, polished by Newton's method) in units of
  the torus's size about the ray's point nearest its centre: against a
  brute-force root search, no hit or miss differs and the distance agrees to
  1e-9 mm, rays skimming the inner wall included; the normal is exact.
- **A straight sweep is the revolve.** Without a bend the swept pipe has the
  revolved pipe's faces, and traces the same paths point for point but for a
  ray that round-off splits after many bounces (under 0.2 %).
- **h along the straight runs.** `Frame.of` gives a straight sweep's one axis
  and refuses a bent one; `sweep_invariants` gives h about each straight run's
  axis, passage by passage, kept to round-off along each passage.

**Not covered.** A section other than a circle, a centre line out of its
plane, a tip that is not a solid of revolution about the last run (facets, sectors, textures: scoped, not built).
Rays that meet a straight wall at grazing incidence could re-hit it at the same
point on Optiland 0.7.0, an upstream defect of its frustum (`KW-OPTILAND-05`,
solved in 0.7.1, the bridge's least version): the bent-pipe notebook counts
them apart.
