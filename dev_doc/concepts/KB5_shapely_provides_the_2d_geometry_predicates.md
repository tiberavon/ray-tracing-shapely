---
key: KB5
title: Why the 2D geometry comes from Shapely
one_line: The analysis layer's containment, interpolation, centroids and intersections between glasses come from a geometry library; the tracer's own ray-edge intersections are the project's code, in plain numbers.
status: active
informs: [analysis_lineage, analysis_run_registry, core_simulator, nonimaging_design]
since: 0.1
---

The shapes in a scene — the outline of a prism, the line of a mirror — are
questioned in two places, and only one of them uses Shapely, a library for
two-dimensional geometry.

- **The analysis layer** asks Shapely. Whether a point or a ray segment
  lies inside a glass, what lies three-quarters of the way along a surface,
  where a glass's centroid is, where two glasses' boundaries meet: these come
  from the library, and the run database finds each segment's glass through
  its prepared geometries.
- **The tracer** does not. Where a ray meets an edge, for every ray and
  every surface, is the project's own code: straight edges in the geometry
  translated from the JavaScript original, curves in their own modules. It
  converts to Shapely only in helpers the trace never calls.

**This is one of the less well-argued choices here, and it is worth saying
so plainly.** For the analysis layer it was made against hand-written
geometry, not by comparing Shapely with other geometry libraries, and no
such comparison is claimed. For the tracer it was once believed to hold and
did not: a profile of a large trace found no call into Shapely at all.

## What hand-written geometry costs

Working out where two line segments cross, or whether a point lies inside a
polygon, sounds simple and is full of awkward special cases: segments that
overlap, a point exactly on a boundary, an edge of zero length. Each one
written from scratch is a chance to get a rare case wrong in a way that
produces a plausible-looking number. A library has already met those cases.

A library also gives vocabulary. `contains`, `intersects` and `interpolate`
say what they mean, and code that needs them is short enough to read.

## Where it stops

Shapely is two-dimensional. Every question about the third dimension —
whether a design survives being extruded into a solid, whether that solid
is closed, whether the trace can be differentiated — leaves this library
entirely, and is the reason a separate 3D tool exists at all.

It is also not the physics. Bending light at a surface, splitting it into
reflected and transmitted parts, total internal reflection: those are this
project's own code, and so is finding where a ray meets a surface.

## What was measured for the tracer

For the tracer's commonest step — one ray against many straight edges,
giving the nearest hit — Shapely was measured against the current code, the
same formulas in plain Python numbers, numpy and a compiled version, on the
edges and rays of a real trace. Every method found the same nearest edge.
Shapely was the slowest of the alternatives, and the only one whose hit
points differ from the current code's, in the last bits (about 10⁻¹² mm).
The tracer's speed is limited by the cost of building small objects in
Python for every test, not by any library.

## The fast path stays plain

Positions in the scene are plain numbers, not numbers-with-units. The
simulator checks geometry once per ray per surface, millions of times in a
large run, and that path is deliberately free of unit checking and
validation. Physical units begin in the layer above.

## What this does not claim

That Shapely is the best library for the analysis layer. It replaced
hand-written code there, which is a low bar it clears easily, and nothing
measured there says it is slow. If a reason to reconsider ever appears — a
3D requirement reaching back into the 2D model — there is no recorded
argument here that would have to be overturned first.

## Read also

- **KC1** — [physics_and_rendering_are_layers_above_core_never_inside_it](KC1_physics_and_rendering_are_layers_above_core_never_inside_it.md) — why the geometry layer carries no units
- **KB7** — [optiland_verifies_2d_designs_in_3d_and_hands_them_back](KB7_optiland_verifies_2d_designs_in_3d_and_hands_them_back.md) — what happens where 2D stops
- **KC2** — [elements_are_built_from_optical_requirements_not_vertices](KC2_elements_are_built_from_optical_requirements_not_vertices.md) — what produces the polygons
