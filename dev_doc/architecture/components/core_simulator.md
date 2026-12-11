# `core_simulator`

The engine. It takes a scene full of optical objects and a list of light
sources, and works out where every ray goes.

## Why this component is different

It knows nothing about optics. It does not know what glass is, or what a
mirror does, or how light bends. What it knows is a queue: take the next ray,
find the first object it hits, ask that object what happens, and put whatever
comes back in the queue. That is the whole loop. The queue is the JavaScript
simulator's: slots walked in passes, where the ray that goes on keeps its slot
and a spawned ray is appended. Which weak rays a glass keeps by sampling
depends on the slot, so the order is upstream's too. The
physics lives in the objects, and the engine only carries messages between
them.

This is deliberate, and it is why new kinds of optical element can be added
without touching the engine — the engine never asks what an object *is*,
only what it *returned*.

## Concepts this component realises

- **`KC1`** — the engine is a geometry loop and nothing else. The four files
  here hold rays, the scene, the lineage tree and the loop. None of them
  mentions a watt, a nanometre or a refractive index as a *physical* thing:
  a ray has a `wavelength` field because something downstream needs it, but
  the engine never uses it. Everything that turns a ray into a physical
  measurement sits in the layer above and reads from here.

- **`KB1`** — every ray segment carries a unique identifier, the identifier
  of its parent, and the kind of event that created it (*source*,
  *refract*, *reflect*, *tir* — total internal reflection). Those three
  fields make the output a **directed graph**: a network of segments joined
  by "this one came from that one". `RayLineage` indexes it so that
  questions like *which paths reached the sensor* are walks over the graph
  rather than searches over a flat list.

- **`KB4`** — quantities the engine computes on the way are kept on the
  segment rather than used and dropped. The index of the medium a segment
  is travelling through, how many total internal reflections it has
  undergone, and — when asked for — the point, surface and angle at which it
  hit something. Each of these was once computed and thrown away, and each
  was needed by something built later. The last set costs memory on every
  segment, so it is only recorded when the simulation is started with
  `record_surface_hits=True`, which also keeps on each segment the object it ended on
  (`Ray.met_uuid`), a detector it went on through included.

## Modules

| File | What it holds |
|---|---|
| `core/scene.py` | `Scene`: the container holding every object and every source, plus run-wide settings like ray density and the brightness below which a ray is dropped. An object added to a scene becomes that scene's (`add_object`), so it traces with these settings whichever scene it was built in (`KW-CORE-07`, Python-specific). |
| `core/ray.py` | `Ray`: one straight segment of light, with its endpoints, brightness (split into two polarisations), wavelength, identifiers, and the fields above; the GRIN medium it is in (`body_merging_obj`, upstream's) and, Python-specific, an RK4 GRIN step's state (`grin_state`). |
| `core/ray_lineage.py` | `RayLineage`: the parent/child index over all segments, with queries for ancestors, children, leaves, and export to a standard graph library. |
| `core/simulator.py` | `Simulator`: the queue loop, and the four places in it where a new segment is created from an old one. A new ray is queued only above a floor (`new_ray_floor`; by default the smaller of `1e-6` and the scene's threshold), a safety net for objects that do not drop their own dim rays (`C-CORE-03`). Each interaction adds one to a ray's `depth`, and the rays it spawns inherit it; past the scene's `max_ray_depth` (the JavaScript simulator's `maxRayDepth`, no limit by default) the ray is drawn up to the object it meets and ends there. A ray's GRIN medium and step state go with it to the objects' intersection tests and through each interaction (upstream mutates the ray in place); an object that knows the incident segment's index better after the interaction sets `incident_medium_index` (a GRIN step cut short at the boundary), and an object's in-place step can name its interaction (`'grin'`) instead of `'reflect'` (`C-GRIN-04`). |
| `core/geometry.py` | Shared geometric helpers used by the objects. |

## What it produces

A **port** is something this component makes available for other parts of
the program to use.

- **`P-SCENE-PROTOCOL`** — the three questions the engine asks every object.
  *Get ready* (`on_simulation_start`, once per object before any ray moves).
  *Does this ray hit you?* (`check_ray_intersects`). *It hit you — what
  happens?* (`on_ray_incident`). An object that answers those three is a
  scene object, whatever else it is. The engine dispatches only on the shape
  of the answers, with one exception noted in `C-CORE-01`: when two glasses
  share a surface, it checks the object's type to decide which one owns the
  boundary.
- **`P-RAY-LINEAGE`** — the segments, the list of them, and the parent/child
  tree, with every per-segment field filled in at each of the four places a
  segment is born.

## What it needs from elsewhere

Nothing from inside this codebase. This is the root: everything else depends
on it and it depends on the objects only through the three questions above.

## Promises this component makes and relies on

A **contract** is a written promise about what must be true at a boundary,
with a note on what happens if it is broken and, where possible, a test that
checks it.

| Contract | This component's part |
|---|---|
| `C-CORE-01` | **Owns** it. Objects own their physics; the engine only processes the queue. Every scene object is the other party. |
| `C-CORE-02` | **Relies** on it. A detector never ends a ray — light passes through and is counted — and the engine must not treat a detector crossing as a termination. |
| `C-CORE-03` | **Owns** it. The floor under which a new ray is not queued never cuts finer than the scene's threshold asks, and can be set per run. |
| `C-CORE-04` | **Owns** it, with `core_scene_objects`' `Glass`. A ray an object absorbs as undefined is counted, recorded (`undefined_behavior_events`), flagged on its segment and warned; a ray meeting a glass outline at a smooth or shallow vertex (normals within 30°) is traced on with the bisector normal (`KW-CORE-06`). |
| `C-GRIN-04` | **Carries** it. The GRIN medium and an RK4 step's state reach the glass's intersection test and its incident handling, and the incident segment's index set after a cut-short step is the one the lineage keeps. |
| `C-LINEAGE-01` | **Owns** it. The lineage is a proper family tree: one parent per segment, no loops, and a parent is always registered before any child of it can exist. A segment is registered before the object it meets is asked for its children, so this holds without a separate check, whatever the queue's order. |

## How it is shipped

Core package. It depends on a geometry library and a graph library, both
mandatory rather than optional, because every entry point into the analysis
would otherwise need a guard for their absence.
