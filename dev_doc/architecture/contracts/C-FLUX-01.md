---
id: C-FLUX-01
title: Every watt a 2D trace launched is booked under how it ended (escaped, and through which labelled edge of a glass; absorbed; dropped below the brightness floor; stopped at the depth limit) and the books close; the escaped light's far field covers the whole circle
parties:
  provides: 'analysis_run_registry (analysis.boundary_flux: BoundaryFlux, boundary_flux, trace_boundary_flux, far_field_2d)'
  relies:   the core simulator's surface hits (`record_surface_hits`: each segment's object and edge) and its parent links; a glass's spans and labels (core.glass_spans, C-PROFILE-01's labels)
binds: analysis_run_registry (analysis/boundary_flux.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_boundary_flux.py::test_c_flux_01_a_slab_s_fresnel_shares; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_boundary_flux.py::test_c_flux_01_every_end_is_booked; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_boundary_flux.py::test_c_flux_01_the_2d_far_field_covers_the_circle
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_boundary_flux.py::test_c_flux_01_a_slab_s_fresnel_shares
tracked_by: null
conflicts_with: null
refines: null
rationale: KB4
since: 0.5
---

# C-FLUX-01 — The books of a 2D trace close

**Why it exists.** A 2D study placed detector rings, wall strips and
blockers by hand to find where a light pipe's light went, and still lost
1-2 % it could not name. The trace already holds the answer.

**Assumptions.** A 2D trace made with surface hits recorded
(`Simulator(..., record_surface_hits=True)`, which `trace_boundary_flux`
does), so each segment names the object and the path entry it ended on, and
each child names its parent. A ray that meets nothing is drawn to the scene's
far point (10 000 units).

**Guarantees.**
- **Every launched watt in one book.** `boundary_flux(scene, segments)` adds
  each segment's lost brightness to exactly one of: `escaped` (left the
  scene), `absorbed` (by object), `dropped` (what splitting at a glass left
  below the scene's brightness floor; a black-finished edge's share is
  absorbed instead), `depth_limited` (still going when its ray reached the
  scene's depth limit). The four add up to `launched` (`closes`), and the
  trace's stopping at its ray limit is recorded, never hidden.
- **Out through which edge.** For each glass, `out_through` gives the flux
  that crossed each labelled edge from inside to outside (the edge's outward
  normal decides the sides, whatever index the segments carry), keyed by the
  span's functional label (`S<i>` when it has none). A slab lit square on
  gives the Fresnel series: out through the far face T²/(1 − R²), back
  through the near one T²R/(1 − R²).
- **The far field over the circle.** `far_field_2d(books, axis_deg,
  bin_deg)` bins the escaped rays by direction from −180 to 180 deg about
  the axis; `bin_deg` must divide 360.

**Not covered.** The books are of brightness as the 2D simulator carries it
(per unit length of a source); a 3D watt budget is the bridge's records'
(`guide_end`). A trace made without surface hits is refused, not guessed.
