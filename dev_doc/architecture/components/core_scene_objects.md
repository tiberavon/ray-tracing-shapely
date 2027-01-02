# `core_scene_objects`

The things light interacts with: glasses, lenses, mirrors, detectors,
blockers, and the sources that emit the light in the first place.

Each one is a class that answers the engine's three questions — *get ready*,
*does this ray hit you*, *it hit you, what happens* — and owns the physics of
its own answer. A glass computes refraction and reflection at its surface. A
mirror reflects. A detector records the crossing and lets the ray continue.
A blocker absorbs it. The engine never knows which of these it is talking to.

## Concepts this component realises

- **`KC1`** — every object owns its own physics. `refract()` in
  `base_glass.py` is where Snell's law and the Fresnel equations live; the
  engine calls it and uses what comes back. This is the other half of
  `core_simulator`'s promise: the engine has no optics because the optics
  are all here, each object responsible for exactly one kind of surface.

- **`KC2`** — objects are described by what they are for, not by their
  corners. A `Beam` is given a position, a direction and a divergence angle.
  A `Detector` is given the two ends of a line and a bin size. The objects
  compute their own geometry from that. Coordinates appear, but as the way to
  say *where*, never as a substitute for saying *what*.

- **`KB4`** — a detector keeps which ray hit it. `Detector.hit_records`
  holds, for every crossing that was absorbed, the ray's identifier, which
  bin it landed in, where along the detector, its brightness, its
  wavelength and its incidence angle. Before this was recorded, a detector
  could report *how much* light arrived but not *which paths* brought it,
  and the question a refractometer exists to answer — which routes reached
  the sensor — could not be asked.

## Modules

| File | What it holds |
|---|---|
| `core/scene_objs/base_scene_obj.py` | `BaseSceneObj`: what every object has in common, including its `.name`. Every object also records how it was built: for a constructor that takes requirements rather than a serialized dict, its arguments (`_construction_args`), and the object whose constructor was running when it was made, if any (`_built_inside`: an XR concentrator's primary mirrors). The scene file saves a designed element from that record (`C-SCENE-01`). A class's `legacy_keys` maps a key an earlier version of this package saved under another name to the current one, which is the JavaScript simulator's: the old name still loads, with a `DeprecationWarning`, and is never saved (`Glass`: `cauchy_b` to `cauchyB`). Each class also lists its editable properties, `property_schema()`: the JavaScript simulator's `getPropertySchema`, in its order, each entry a key path, a type (`PROPERTY_TYPES`), upstream's English label and, split out of it, a display unit; Python-only entries come last, marked `python_only`. |
| `core/key_path.py` | `get_by_key_path` and `set_by_key_path`: a schema entry's key path (`"p1"`, `"path.3.arc"`, `""` for the object itself) read or written on a scene object or its serialized dict, by upstream's rules. |
| `core/mouse.py` | `Mouse`: the pointer as the editing hooks see it, in scene coordinates: click extents of ten screen pixels at the scene's `scale`, snapping to the grid (`grid_size`, `snap_to_grid`) and to directions. Every object a person can draw implements the JavaScript simulator's editing hooks: construction by the pointer, `check_mouse_over` and `on_drag` (lines, glasses and their vertices, spherical lenses kept symmetric, point sources). |
| `core/scene_objs/base_glass.py`, `glass/` | Glass, ideal lens, spherical lens. `refract()` is here. A `Glass`'s outline is straight edges and circular arcs, as the JavaScript simulator's; one with a `curve` edge is refused. A glass with exact curved edges is a `CurvedGlass` (`optical_elements/curved_glass.py`), saved under its own type. Python-specific: an edge can have a finish (`Glass.edge_finish`, set on a designed element by `set_finish`): `ar` reflects a quarter of the Fresnel share (`refract(reflect_scale=)`), `black` absorbs, `ground` scatters a Lambertian fan (interaction `scatter`), and a finish object with a `scatter` method answers the hit itself (`HarveyFinish`, a rough face, in `optical_elements/manufacturing/finishes.py`); a glass's `bulk_scatter` (`BulkHaze`) is called for each segment that ends on its boundary from inside, attenuates it and adds rays (interaction `haze`); the rays a finish adds go out with the hit's own (`Glass._with_extra_rays`). A finish is not saved to a scene file. With hit records on, a glass hit also records the edge it hit (`Ray.hit_edge_index`), which a designed element names (`BasePrism.edge_label`). |
| `analysis/glass_overlap.py` | Glasses that overlap (`C-SCENE-02`): `glass_overlaps` (each pair whose bodies cross deeper than a touch; a glass wholly inside another, and GRIN glasses the scene merges, are not overlaps), `warn_glass_overlaps` (a `GlassOverlapWarning` naming the two, the area, its depth and where). `Scene.add_object` calls it for a glass added, and `BaseGlass`'s `move`, `rotate` and `scale` (each subclass's wrapped by `BaseGlass.__init_subclass__`) once the outermost call ends; `scene.check_glass_overlaps = False` turns it off, `Scene.glass_overlaps()` asks. |
| `core/glass_spans.py` | A glass outline read as its physical surfaces: one span per straight edge, whole arc, or curve edge, numbered in outline order. Everything downstream that counts edges — the analysis layer, signatures, the profile export — counts these. |
| `core/glass_curves.py` | The exact curve edges: `ConicCurve`, `AsphereCurve` (the even asphere: a conic plus a polynomial in s², coefficients in Zemax's and Optiland's order; a line's meeting points bracketed within the edge's sag bounds and refined, a grazing double crossing documented) and `SplineCurve` (a curve through given points with given directions). Where a ray meets one, its normal there, its length, and points along it. Plain geometry, no Shapely, so the glass can depend on it. |
| `core/scene_objs/base_grin_glass.py`, `glass/grin_glass.py`, `glass/circle_grin_glass.py` | Glass whose refractive index varies with position: `GrinGlass` (a polygon) and `CircleGrinGlass`, translated with their base, the index and absorption in LaTeX relative to an `origin`, overlapping ones merged (`body_merging_obj` on the ray; symbolically with the scene's `symbolic_body_merging`). The index is parsed once with SymPy, differentiated and moved to absolute coordinates by substitution. Python-specific, the stepper is chosen by name (`method`): `'euler'` is upstream's step (`euler_step`, here, in the stepper interface stepper(pos, tan, h, n_fn, grad_fn) -> (pos_new, tan_new, opl)), `'rk4'` the default (`optical_elements/grin_steppers.py`, registered by the package, a declared divergence); another is registered with `BaseGrinGlass.register_stepper`, and an unknown name is refused. An RK4 ray carries its step (`Ray.grin_state`): each segment is the chord of one step, its `medium_index` the step's optical path over the chord, its exit found on the curve and refracted along the curve's tangent (`C-GRIN-04`). Steps are interactions `'grin'`. `CurveGrinGlass`, `ParamGrinGlass` and drawing are not translated. |
| `core/scene_objs/base_custom_surface.py`, `base_filter.py` | Surfaces defined by an equation; wavelength filters. |
| `core/scene_objs/mirror/` | Mirror and ideal mirror. |
| `core/scene_objs/other/detector.py` | `Detector`: a line that counts light crossing it, two-sided by default as the JavaScript simulator's; its `power` keeps the crossing's sign, so it tells which way the light goes (`C-DET-01`). The sensor built on it, `Photodetector`, is in `optical_elements/sensors/`. |
| `core/scene_objs/blocker/blocker.py` | Absorbs any ray that reaches it. |
| `core/scene_objs/light_source/` | Beam, single ray, point source, angle source. (The backward source used to trace from a detector outward is in `analysis/`.) |

## What it produces

- **`P-SCENE-NAMES`** — every object has a `.name`, and every comparison
  between runs relies on those names meaning the same thing in both. This
  component provides the field; it does not check it. A name left empty, or
  a name that changes between runs, breaks comparisons downstream.
- **`P-HIT-RECORD`** — a detector's record of each absorbed crossing, with
  the fields listed under `KB4` above.
- **`P-BEAM-CTOR`** — a beam's construction parameters, in particular
  `emisAngle`: the *full* angle the beam spreads across, in degrees, from
  0 to 180. It is halved internally; it is not a half-angle and not an angle
  of incidence.

## What it needs from elsewhere

`P-SCENE-PROTOCOL` from `core_simulator` — the three questions. This
component implements them rather than consuming them.

## Promises this component makes and relies on

| Contract | This component's part |
|---|---|
| `C-CORE-01` | **Implements** it. Each object owns its physics. |
| `C-CORE-02` | **Makes** it. A detector never ends a ray (a sensor that absorbs does: `C-DET-01`). A crossing that is not absorbed changes nothing on the detector and nothing on the ray. |
| `C-DET-01` | **Makes** it. `Detector.power` is the signed flux across the line: both directions by default (`twoSided`, as the JavaScript simulator's), so light going both ways partly cancels; with `twoSided: false` only rays from the front (`absorbingSide`) meet it at all. A sensor's reading is `Photodetector.power`, the absorbed power, never negative. |
| `C-HIT-01` | **Makes** it. A hit record carries wavelength and incidence angle. The angle recorded there is the angle at the detector, and is a different field from the one recorded on a ray when it hits a surface and stops. |
| `C-BEAM-01` | **Makes** it. `emisAngle` is a full divergence angle. A negative value used to be accepted silently and flipped the sign of every ray's brightness; it now raises. |
| `C-LABEL-01` | **Provides** the names. Enforcement — refusing to compare runs whose names differ — happens in `analysis_run_registry`. |
| `C-MFG-17` | **Makes** the hook (`manufacturability` owns the contract). A finish object answers its edge's hit and a `bulk_scatter` its segment; the rays they add leave with the hit's own, nothing dropped. |
| `C-GRIN-04` | **Makes** it. A GRIN glass steps by its stepper: Euler as upstream's (its ten loadable scenes to 10⁻¹⁴), RK4 as `trace_grin` from the same entry, exit point, direction and optical path, to fourth order. |

## How it is shipped

Core package.
