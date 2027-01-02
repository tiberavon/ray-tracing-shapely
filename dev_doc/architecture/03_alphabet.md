# Alphabet — what each port is made of, field by field

`01_ports.md` says what each port is for. This page says what is *in* it:
every field, what it holds, and anything a reader needs to know to
interpret it. Where a field exists because of a promise, the promise is
named.

Types are given for the reader who wants them and can be skipped by the
reader who does not. *Optional* means the field may be empty. *Dimensionless*
means a plain number with no unit — the engine's brightness is like that,
and it only gains a unit in the physical layer.

## `P-SCENE-PROTOCOL` — the three questions

Every optical object answers these. The engine calls the first once before
any ray moves, and the other two for every ray that might touch the object.

| Question | What the object answers |
|---|---|
| `on_simulation_start()` | Nothing, usually. A source answers with the rays it is emitting. |
| `check_ray_intersects(ray)` | The point where this ray would hit me, or nothing if it would not. |
| `on_ray_incident(ray, ...)` | What happens: nothing (the ray continues), one new ray, or several. |

The answer to the third question is a small record, every part of it
optional:

| Field | Meaning |
|---|---|
| `isAbsorbed` | The ray stops here. |
| `newRays` | The rays that leave this surface — a refracted one, a reflected one, or both. |
| `truncation` | Brightness dropped because it fell below the cutoff. |
| `brightnessScale` | A correction when the ray density under-samples this object. |
| `isUndefinedBehavior` | Something the object could not handle properly. |

## `P-RAY-LINEAGE` — a ray segment, and the tree over all of them

One straight piece of a ray's path. It records its own identity, where it
came from, and what it is carrying.

| Field | Meaning | Type |
|---|---|---|
| `uuid` | This segment's own identifier, freshly made and never reused (`C-LINEAGE-01`). | text |
| `parent_uuid` | The identifier of the segment this one came from. Empty only for a ray straight from a source. | text, optional |
| `interaction_type` | The event that created this segment: `source`, `reflect`, `refract`, or `tir` (total internal reflection). Spelled exactly as the mechanism vocabulary spells it (`C-VOCAB-01`). | one of four words |
| `p1`, `p2` | The segment's two endpoints, in scene units. | two points |
| `brightness_s`, `brightness_p` | Brightness in the two polarisations. Dimensionless. | two numbers |
| `wavelength` | In nanometres. Empty unless colour is being simulated. | number, optional |
| `is_tir_result`, `caused_tir` | This segment was born of, or itself triggered, total internal reflection. | yes/no |
| `tir_count` | How many total internal reflections in this ray's history so far. | whole number |
| `is_grazing_result__…`, `caused_grazing__…` | Three separate tests for a ray skimming a surface — by angle, by polarisation, by transmission. | yes/no, each |
| `source_uuid`, `source_label` | Which source emitted the ray this segment belongs to: set on a source's rays and inherited by every descendant. Empty on a backward pass's segments. | text, optional |
| `medium_index` | The refractive index of whatever the segment is travelling through. Default 1 (air). Needed for optical path length. | number |
| `hit_surface_uuid`, `hit_point`, `hit_normal` | Where this segment ended: which surface (a blocker that absorbed it included), at what point, with what surface direction. Only recorded when the simulation was started with `record_surface_hits=True`. | optional |
| `incident_angle` | The angle at which this segment struck the surface that stopped it, from the surface's perpendicular. Between 0 and 90°. **Not** the same field as a detector hit's angle (`C-HIT-01`). | number, optional |
| `gap`, `is_new`, `body_merging_obj` | Internal bookkeeping for the engine. | — |

The tree itself (`RayLineage`) is stored as four lookups: each segment's
parent, each segment's children, each segment by identifier, and each
segment's interaction type. They are filled as the run proceeds and never
edited afterwards.

## `P-SCENE-NAMES` — an object's name

| Field | Meaning | Type |
|---|---|---|
| `name` | The name you gave the object. Empty by default, and nothing here checks it — the check happens when two runs are compared (`C-LABEL-01`). | text, optional |

## `P-ROLE-MECHANISM` — the two word lists

| Field | Meaning | Values |
|---|---|---|
| `Role` | What a surface is for. | `entrance`, `wall`, `absorber`, `exit`, `blocker`, `source`, `sample_medium` |
| `Mechanism` | What light does at it. Must be spelled exactly as a segment's `interaction_type` (`C-VOCAB-01`). | `refract`, `reflect`, `tir` |
| `.role` on any object | The object's role, if it has one. | a `Role`, optional |
| An element's edge-role entry | For each edge of a designed element: a short label, a long label, and optionally its role (`C-LABEL-02`). | 2 or 3 items |

## `P-HIT-RECORD` — one counted crossing of a detector

| Field | Meaning | Type |
|---|---|---|
| `ray_uuid` | Which segment crossed. | text |
| `bin_index` | Which bin along the detector it landed in. Empty if the detector has no bins. | whole number, optional |
| `position` | How far along the detector line from its first end. | number |
| `incident_point` | Where exactly. | a point |
| `brightness_s`, `brightness_p`, `brightness_total` | Brightness at the crossing, by polarisation and combined. | numbers |
| `sign` | Which direction it crossed: `+1` or `-1`. Only the absorbing side is counted by default (`C-DET-01`). | +1 or −1 |
| `wavelength` | In nanometres, or empty. | number, optional |
| `incident_angle` | The angle to the detector line's perpendicular, 0 to 90°. The detector's own measurement, separate from the ray's field of the same name (`C-HIT-01`). | number |

## `P-BEAM-CTOR` — what builds a beam

| Field | Meaning | Type |
|---|---|---|
| `p1`, `p2` | The line the beam is emitted from. | two points |
| `brightness` | Starting brightness. Default 0.5. | number |
| `wavelength` | Default green. | number |
| `emisAngle` (formerly `emis_angle`) | The **full** angle the beam spreads across, 0 to 180°. Not a half-angle. Negative values raise (`C-BEAM-01`). | number |
| `lambert` | Emit more straight ahead and less to the sides, as a diffuse surface does. | yes/no |
| `random` | Place rays randomly across the spread rather than evenly. | yes/no |

## `P-SIGNATURE` — a route, reduced

One entry per interaction along the route, in order.

| Field | Meaning | Type |
|---|---|---|
| `surface_name` | The object's name. Empty if it was unnamed. | text, optional |
| `edge_index` | Which edge of that object: one number per physical surface, in outline order. A circular arc is one edge, however it is stored; a curve that a design cut into straight pieces is one edge per piece, so the number is a position along the cut-up curve, not a coordinate (`C-SIG-01`). | whole number, optional |
| `interaction_type` | What happened there. | one of four words |

## `P-SIGNATURE-SPECTRUM` — every route in a run, with its energy

The saved form of the table above, one row per distinct route.

| Field | Meaning | Type |
|---|---|---|
| `signature` | The route, as a list of the triples above. | list |
| `energy` | The summed energy of every path that reduced to this route. Ranks routes against each other; not a physical amount (`C-SIG-02`). | number |
| `count` | How many paths reduced to this route. | whole number |

## `P-RUN-BUNDLE` — a saved run

One folder per run, of one engine: a 2D run and a 3D trace go in sibling
folders, and each writer refuses the other's (`C-RUN-03`). A folder contains:

**`params.json`** — the settings, in two sections (`C-RUN-02`):

| Field | Meaning |
|---|---|
| `physical_params` | Settings that describe the device: geometry, index, wavelength. |
| `numerical_params` | Settings that describe the simulation: ray density, brightness cutoff, mesh resolution. |
| `name_topology` | A fingerprint of every object's name and type, checked before any comparison (`C-LABEL-01`). |

**`summary.json`** — the headline numbers: how many rays and segments,
counts of total internal reflection and grazing events, the wavelengths
present, the sources present, and whether the run succeeded.

**`rays.sqlite`** — every segment and its relationships, as seven tables an
assistant can query:

| Table | One row per | Holds |
|---|---|---|
| `rays` | segment | Everything in `P-RAY-LINEAGE` above, flattened into columns. |
| `glass_objects` | glass | Name, type, refractive index, edge count, centroid, area. |
| `edges` | edge of a glass | Its labels, type (`line`, `circular`, `conic` or `spline`), endpoints, midpoint, length. For a curved edge the midpoint is on the curve and the length is the arc length. |
| `ray_glass_membership` | (segment, glass) | Which segments lie inside which glass. |
| `ray_edge_crossing` | (segment, edge) | Which segments cross or end on which edge, and at what angle to the edge's perpendicular. A curved edge's perpendicular is taken where the segment meets it: the one the simulator used there, when the run recorded its hits, else computed from the edge (`recompute_angles=True` always computes it; the two agree to rounding). |
| `detectors` | detector | Name, endpoints, bin size. |
| `detector_hits` | counted crossing | `P-HIT-RECORD`, as rows. |
| `connections` | joined forward/backward pair | Only present after a bidirectional run: which two segments were matched, on which surface, how close, how nearly opposite. |
| `surface_map` | (object, face) | Only present for a lens's traced section (`C-IMG-49`): each object and face of the section as the lens's surface it stands for, its element and its kind (`face`, `rim`, `mirror`, `stop`, `image`, `barrel`, `mount`). |
| `surface_hits` | segment | Only present for a lens's traced section: the object and face the segment ended on, as a surface, and what came of it (`refract`, `reflect`, `tir`, comma-joined; `detected` at the image; empty when it stopped there). |
| `image_paths` | ray at the image | Only present for a lens's traced section: its source ray and field, where it landed, its light, its reflections and the surfaces they were at (a ghost's pair, later first), its TIR count, the surfaces it met in order, and whether it met the lens at all. |

A glass's edge may be an exact curve rather than a straight line or an arc:
a point of its outline (`path[i]`) may carry a `curve` descriptor, a conic or
a spline with the same fields as `spans[i].curve` in `P-PROFILE` below, or an
even asphere, `{"type": "asphere", "vertex", "axis", "radius", "conic",
"coefficients"}`: the conic's sag plus A1 s² + A2 s⁴ + …, the coefficients in
Zemax's and Optiland's order, `radius` null for a flat base. The edge from
that point to the next is then that curve, traced exactly
(`core.glass_curves`: `ConicCurve`, `AsphereCurve`, `SplineCurve`), and
moving, rotating or scaling the glass carries it along. In `edges` it is one
row, of type `conic`, `asphere` or `spline`. In `profile.json` an asphere
span is schema 1.5's.

**`manifest.jsonl`** — one line appended per run, so a design's history is
one file. **`graph.json`** and **`signature_spectrum.json`** — present
when the run was bidirectional; the graph's own attributes carry
`detector_name`, the detector the backward pass started from.

Saved from an agentic context (`save_context_tool`), `rays.sqlite` is that
context's database as it stood, so it also holds the backward rays and the
`connections` table. A folder may also hold a package's file, loaded into
the same context when the package has registered a loader
(`register_run_file_loader`): the 3D bridge's `nsq_events.sqlite`.

A schema version and a confidence field are required by `C-RUN-01` and not
yet written.

## `P-SCENE-FILE` — a whole scene, saved

Written by `save_scene` and read by `load_scene`, as JSON, a plain text
format for nested lists and records. By convention the file is named
`<name>.scene.json`.

| Field | Meaning | Type |
|---|---|---|
| `schema` | Always `"ray_tracing_shapely.scene"`. A file saying anything else is refused. | text |
| `version` | Currently `"1.3"`. A file whose first number differs from the reader's is refused rather than misread; an older 1.x file reads, its missing fields as absent (a 1.0 file's old key names load with a deprecation warning). | text |
| `settings` | The scene's settings by name: `mode`, `color_mode`, `ray_mode_density`, `image_mode_density`, `min_brightness_exp` (null: the colour mode's default), `length_scale`, `simulate_colors`, `show_ray_arrows`, the three grazing thresholds, `max_ray_depth` (since 1.1), and the scene's `name`. | record |
| `objects` | Every object, in the scene's order: one entry each, of the three kinds below. | list of records |
| `objects[i].name` | The object's name, where it has one. Names are unique within a file (`C-LABEL-01`). | text, optional |
| `objects[i].object` | **A primitive** — an object the engine builds from a record of its own fields: its `serialize()` record, with `type` the JavaScript simulator's type name (`"Mirror"`, `"Glass"`, `"Beam"`, `"PointSource"`, `"Detector"`, …). | record |
| `objects[i].recipe`, `.args` | **A designed element** — one built from requirements: the name of its constructor (`"TIRCollimator"`, `"RRLens"`, …) and the arguments it was built with, by name, defaults included. A point is written `{"$point": [x, y]}`, a role or mechanism `{"$enum": "Role", "value": "wall"}`. | text, record |
| `objects[i].part_of`, `.attribute`, `.index` | **A part** — an object an element's constructor made: the entry of the element that made it, and where the element keeps it (`primary`, entry 0). It is taken from the rebuilt element, not built again. | whole number, text, whole number (optional) |
| `objects[i].in_scene` | `false` for an element written only because the scene holds its parts, or for a part the scene does not hold; it is built and not added. Absent means true. An element's entry that no part entry names opens with all of its parts (its `objects()`), each named after it. | true or false, optional |
| `objects[i].role`, `.edge_labels` | The object's role, and its edges' labels (`{"0": ["B", "Base"]}`), where they were set by hand. | text, record, optional |
| `objects[i].args` holding `{"$recipe": ...}` | **A designed element built on another** (since 1.3): an argument that is itself a designed element, written as its own recipe — the optic a Köhler channelled lens is built on. Only constructors registered to take one accept it. A milled glass (`MilledGlass`) keeps the glass it was cut from differently: as a plain `{"recipe": ..., "args": ...}` argument beside its grooves, so the file holds the steps, not the cut outline. | record |
| `objects[i].generator` | How the object's section becomes a solid, as the user declared it: an extrusion, a revolution or a free-form part, each with its own fields (since 1.2). | record, optional |
| `objects[i].placement` | Where a designed element was moved, turned or scaled to after it was built; replayed when the file opens, so the recipe still builds the element and the placement puts it where it was (since 1.3). | record, optional |
| `objects[i].attachment` | The symmetry axis the element is attached to, and its offsets from it (since 1.3). | record, optional |
| `symmetry` | The mirror lines and constraints the user declared; may hold `coaxial` constraints binding elements to an axis. A designed element's own symmetry is not saved: it comes back with its recipe (since 1.2). | record, optional |
| `symmetry_axes` | The scene's symmetry axes, which are drawn and not traced; an axis may name the axis a fold turned it from (`after`) (since 1.3). | list of records, optional |
| `across_lines` | Construction lines across the axes, drawn and not traced (since 1.3). | list of records, optional |
| `p3_slice` | Marks the scene as the slice of an extruded optic at that depth: each glass's index is read through the apparent ratio (since 1.2). | number, optional |

Lengths are in the scene's own length unit, and angles in degrees where an
argument's name ends `_deg`; the file adds no unit of its own.

**Each object is checked where it is written** (`KD3`): it is rebuilt from
what the file will hold and compared with the original, and one that does
not come back the same is refused by name rather than saved as it was
before an edit.

## `P-PROFILE` — a designed outline, ready to become 3D

The same shape travels both ways: written by `export_profile` from a 2D
element, and by `import_from_optiland` from a 3D solid; read by the 3D
bridge, and by `BasePrism.from_profile` to rebuild the element in 2D.

| Field | Meaning | Type |
|---|---|---|
| `schema_version` | Currently `"1.6"` (1.2 added conic and spline glass edges; 1.3 adds `sources`; 1.4 the `rayfile` source; 1.5 the asphere glass edge; 1.6 a span's `scatter`, a solid's `unset_mechanisms` and the `sweep` kind). A `"1.0"` profile — no `curve`, no `body` — still reads, as all straight spans and a solid. | text |
| `points` | Points along each span: its two ends for a straight span; for an arc, conic, asphere or spline, `curve_samples` points evenly spaced along it (33 by default), both ends included. | list of points |
| `normals` | The exact outward direction at each point — stored **per span**, so a sharp corner's two edges each keep their own (`C-PROFILE-01`). | list of unit vectors |
| `spans[i].index_start`, `.index_end` | Which entries in `points` and `normals` belong to this span. | two whole numbers |
| `spans[i].short_label`, `.long_label` | The span's functional labels. | text, optional |
| `spans[i].role`, `.mechanism` | What it is for and what light does there. Empty if the element's class did not tag it. | one word each, optional |
| `spans[i].curve` | The span's exact shape: `{"type": "line"}`, `{"type": "circle", "center": [a, b], "radius": R}`, `{"type": "conic", "vertex": [a, b], "axis": [ux, uy], "radius": R, "conic": K}` (R signed along the axis, as in Optiland), for a mirror or (schema 1.2) a glass edge, or `{"type": "spline", "points": [...], "tangents": [...]}`, a cubic Hermite curve through the points with those unit tangents, with an optional `"domain": [p0, p1]` for a piece of one. The points are checked against it. Absent means a line. | a small record |
| `spans[i].curve` (asphere) | Schema 1.5: `{"type": "asphere", "vertex", "axis", "radius", "conic", "coefficients"}`, the conic's sag plus A1 s² + A2 s⁴ + …; `radius` null for a flat base. | descriptor |
| `body` | `solid` — glass with an inside; or `sheet` — mirrors with no inside, every span reflecting, spans not necessarily joined (written by `export_sheet_profile`). | one word |
| `symmetry.kind` | How the outline becomes a solid: `extrude`, `revolve`, `sweep` (a round pipe along a centre line, schema 1.6), or `free`. | one word |
| `symmetry.centre_line`, `.diameter`, `.end_diameter`, `.walls`, `.input`, `.tip` | For `sweep`: the centre line (`start`, `direction`, `segments` of `["line", L]` and `["arc", R, deg]`), the circle's diameter and the last run's, and which outline labels are each segment's wall, the input face and the tip (`C-PROFILE-01`, `C-BRIDGE-25`). | required for `sweep` |
| `symmetry.plane_axes`, `.extrude_axis`, `.length` | For `extrude`: which two axes the outline lies in, which axis it extends along, and how far. | required for `extrude` |
| `symmetry.axis` | For `revolve`: the axis of revolution, as a point on it and a direction, `{"point": [a, b], "direction": [ux, uy]}`, in the outline's own coordinates. The spans are then only the half of the outline to the left of that direction, one chain from the axis back to it; a surface the axis crosses, such as a lens face, is cut there. | required for `revolve` |
| `construction_params` | The physical and numerical settings that built the element, split as in `P-RUN-BUNDLE`. When any span is curved, the numerical half records `curve_samples`. | two sections |
| `sources` | The light the element is designed for: source specifications, `P-SOURCE-SPEC` below, each with a distinct `name`. Empty when none was given; absent from a 1.2 profile, which reads as none. | list of records |
| `fit` | `null`, or for spans built from a measurement `{"spans": {label: record}}`: the scan file and its digest, the model the span holds (`fitted` or `as_measured`), the fitted surface and alignment, the residual (RMS, PV, slope and its noise floor), the correlation warnings, the smoothing, and the rotational symmetry assumed (one meridian) or measured (several). The span's normals are its model's. | record |

The glass's refractive index is not a field; a 2D rebuild is given it
separately — from `interior_index` when the profile was read off a solid.

### `P-SOURCE-SPEC` — one light source, for both engines

The format of one entry of a profile's `sources`, and the argument of
`build_source_2d` and `build_source_3d`. Written in the 2D scene's
coordinates, with one more out of the plane: a point is (a, b, c), and in
the 3D world it is (a, c, b). The (a, b) to (a, 0, b) half is the bridge's
plane mapping (`C-BRIDGE-10`).

| Field | Meaning | Type |
|---|---|---|
| `name` | Unique within the profile; the 2D source's name and the 3D source's. | text |
| `kind` | `pencil` (one ray), `point`, `patch` (a flat rectangle square to its axis), or `rayfile` (a measured LED's rays; schema 1.4, fields below). | one word |
| `position` | `[a, b]` or `[a, b, c]`; `c` is 0 when left out. For a patch, the point `anchor` names. | two or three numbers |
| `direction_deg` | The emission axis: an angle in the 2D plane, from +a towards +b. An axis out of the plane cannot be written. | degrees |
| `emission` | `uniform` (equal intensity in every direction of the cone) or `lambertian` (intensity proportional to the cosine from the axis). Not for a pencil. | one word |
| `half_angle_deg` | The cone's half-angle, up to 90. A `lambertian` source fills the hemisphere, so it is 90; a `uniform` patch must be below 90. Both limits are the 3D engine's: it has no other counterpart. | degrees |
| `size` | A patch's sides: `[in_plane, out_of_plane]`, the first lying in the 2D plane when `roll_deg` is 0. | two numbers |
| `roll_deg` | A patch's turn about its axis; positive turns its first side from the plane towards +c. Default 0. | degrees |
| `anchor` | Where `position` is on a patch, as fractions of `size`: `[0.5, 0.5]` its centre (default), `[0, 0]` a corner. | two numbers |
| `flux`, `flux_unit` | Total flux; `W` (default) or `lm`. Default 1. | a number, one word |
| `wavelength_um` | One wavelength, in micrometres. Default 0.55; for a rayfile, none (its spectrum, the peak in 2D). | a number |

A `rayfile` source has `position`, `direction_deg` and `roll_deg`, placed
as `rayfile_frame` places a file (its z along the axis), and no emission
law, size or flux of its own. Instead:

| Field | Meaning | Type |
|---|---|---|
| `rayfile.path` | The file, relative to the profile's folder or absolute. The file is not in the profile. | text |
| `rayfile.format` | The format argument its parser takes (`read_rayfile`'s, one of `FORMATS`: `tm25`). | one word |
| `rayfile.n_rays`, `rayfile.flux`, `rayfile.flux_unit`, `rayfile.sha256` | The file when the spec was written. A file that no longer matches is refused. `flux` and `flux_unit` are copied to the top level. | numbers, text |
| `slice.max_offset_mm` | The 2D section's limit on h (`slice_rayfile`), chosen from the slicing flow's table. | mm |
| `slice.kept_share`, `slice.rays_kept` | What that limit kept; checked against the file when the 2D source is built. | a share, a count |

**In 2D** a source is its section by the scene plane (c = 0), as a
`RaySetSource`: a list of rays, each with its start, direction and
brightness. Positions sit at the midpoints of equal steps along the section, and
angles at the midpoints of equal steps across the cone. Each ray is
weighted by its law's intensity in the plane, the largest weight 1.
`flux_per_brightness` is the flux over the summed brightness of those rays.
A pencil or point off the plane, or a patch that does not cross it, has no
section and is refused.

## `P-RAYFILE` — a measured LED's rays

A supplier's rayfile (IES TM-25, binary), and what `read_rayfile` returns
from it: a `Rayfile`. Only the layouts checked against files are read, the
flags deciding the columns; a flag no file has shown is refused by name
(`C-SOURCE-02`, `C-SOURCE-04`).

| Field | Meaning | Type |
|---|---|---|
| `positions` | Where each ray starts, in the LED's own frame: z along its axis, origin where the supplier puts it (for ams OSRAM, the centre of the package on top of the mould's base). Rays start in air. | n × 3, mm |
| `directions` | Each ray's direction. | n × 3, unit |
| `flux` | Each ray's share of the flux, in `flux_unit`. | n numbers, W or lm |
| `flux_unit` | The file's unit, kept (`C-SOURCE-05`). | "W" or "lm" |
| `spectrum_nm` | One spectrum for every ray: wavelength and relative value. | k × 2, nm |
| `name` | The product, from the header. | text |
| `header` | Every header field read: radiant and luminous flux, ray count, date, text fields, the rays' flux checked against the header's (`flux_check`); fields not decoded kept raw. | record |

**In 3D** a rayfile is placed like a source specification's axes: its z along
the emission axis, its x along `e_out`, its y along `e_in`, at a point of the
2D scene (`rayfile_frame`). Ray *k* of a run is record *k* mod *n*.

**In 2D** a rayfile is sliced (`slice_rayfile`, `C-SOURCE-03`) for a
rotationally symmetric optic:
- **Skew:** each record's skew offset h is the distance at which its line
  passes the axis, 0 for a meridional ray.
- **The turn:** each ray is turned about the axis into the plane with its
  direction kept, and its offset dropped.
- **What is kept:** rays with |h| at most the caller's limit.
- **What is reported:** the flux in the rest, as `skew_share`: the light a
  2D section cannot carry.
- **The radiation pattern** (`radiation_pattern`, `radiation_plot_svg`):
  the kept rays' intensity against the angle from the axis, laid over the
  LED's own, so a slice that is not a fair sample of the LED's directions
  shows.
- **Choosing the limit** (`RayfileSlicingFlow`): a machine that asks for
  the rayfile and the package's footprint, checks one against the other,
  and tabulates the flux kept at a series of limits, with the limits at the
  ends of the range the choice is made in. It then asks for the choice, as
  a kept share or a limit, and, optionally, a `profile.json` to write the
  source into, with its slice.

## `P-DESIGNED-FACES` — a designed element's faces, for another tracer

Returned by `TIRCollimator.section_faces(points=None)`: one entry per
optical face of the upper half-section, keyed by the face's short label.

| Field | Meaning | Type |
|---|---|---|
| key | The face's short label, as in the element's outline: `12b`, `22b`, `12a`, `22c`, `22a`. | text |
| points | The face's points in the element's own frame: the source point F at the origin, the axis along the first coordinate, the distance from the axis (never negative) the second. A straight face is its two ends; a designed face is its designed points, `12a` from the vertex outwards, `22c` from its rear end to its front end. | list of points |
| normals | The exact unit normal at each point — the design's own, not estimated from neighbours. | list of unit vectors |
| `points=` | How many points per designed face, recomputed from the design; by default the spline edge's own count. | whole number, optional |

The receiving side (`sequential_collimator`) reads the first coordinate as
Optiland's z and the second as its y.

## `P-PHYSICAL-SCENE` — the scene with units

| Field | Meaning | Type |
|---|---|---|
| `PhysicalScene.scene_unit` | What one scene unit is: `nm`, `µm`, `mm`, `cm`, or `m`. Default `mm`. | text |
| `PhysicalScene.calibration_factor` | How much power one unit of brightness represents, per metre of scene. Empty until `set_calibration` is called. | quantity (W/m), optional |
| `ProjectionModel.symmetry` | Fixed by which projection class was chosen: `extrude`, `free`, or `revolve` (`C-UNITS-01`). | one word |
| `ProjectionModel.to_irradiance(...)`, `.to_power_per_m(...)` | The two conversions: power per metre to power per square metre, and total power to power per metre. The revolved projection's raise `NotImplementedError`. | quantity in, quantity out |
| `CylindricalPerpendicularProjection.height_m`, `PointSourceProjection.effective_depth_m`, `RevolvedProjection.receiver_radius_m` | The one physical dimension each projection needs. | quantity (m) |
| `Photoconversion.photosensitivity`, `.integration_time`, `.dark_output_voltage`, `.saturation_output_voltage`, `.output_offset_voltage`, `.readout_noise` | A sensor's response: how much voltage per unit of light per second, and its floor, ceiling, offset and noise. | quantities, unit-checked (`C-UNITS-02`) |
| `Photoconversion.compute_irradiance(...)`, `LinearSensor.compute_irradiance()` | Pixel readings back to irradiance. | quantity (W/m²) per pixel |

## `P-QUANTITY-PARSING` — reading and checking a number-with-unit

| Field | Meaning |
|---|---|
| `ureg`, `Quantity` | The one unit registry the whole physical layer shares, and the quantity type bound to it. |
| `parse_quantity(text, expected_kind)` | Turn `"30 mW/cm^2"` into a checked quantity of the expected kind, or raise a `ValueError`. For text arriving from outside. |
| `ensure_quantity(value, expected_kind, name=…)` | Check a quantity someone already has. For code receiving a value it must validate. |
| `parse_radiometric_quantity`, `ensure_radiometric_quantity` | Stricter versions that also tell an irradiance from a radiance — which the registry, treating angles as dimensionless, otherwise cannot. |
| `POWER`, `IRRADIANCE`, `RADIANCE`, `RADIANT_EXPOSURE`, `LENGTH`, `TIME`, `VOLTAGE`, `PHOTOSENSITIVITY`, `SOLID_ANGLE`, `ANGLE`, … | Named reference units for each kind of quantity the layer uses, so a caller writes `IRRADIANCE` rather than `"W/m^2"`. |

## `P-HAZARD-ROUTINES` — a limit that says where it came from

Every limit function returns a `LimitResult`:

| Field | Meaning | Type |
|---|---|---|
| `value`, `unit` | The limit and its unit. | number, text |
| `wavelength_nm`, `duration_s`, `alpha_rad` | What it was computed for: wavelength, exposure duration, and the source's apparent angular size (0 if not relevant). | numbers |
| `region` | Which hazard: `retinal_thermal`, `blue_light`, `actinic_uv`, … | text |
| `time_regime` | Which branch of the formula applied, e.g. `t <= 10 s`. | text |
| `equation` | A readable citation of the formula and its source. | text |
| `factors` | The correction factors that went in. | named numbers |
| `notes` | Anything else the reader should know. | text |

## `P-FLOW-RUN` — a flow's run, step by step

One folder per run, the same for every flow:

| File | Meaning |
|---|---|
| `inputs.json` | The inputs, exactly as submitted. |
| `events.jsonl` | One line per step entered: a sequence number, a timestamp, the step's name, the attempt number, and the step's explanation. Append-only. |
| `result.json` | The result, the attempt number, and how long it took. Rewritten on each attempt; holds the latest. |
| `state.svg` | A picture of the diagram with the current step marked. Rewritten on every move. Absent if drawing was switched off or the drawing tool was not installed. |

And two files at the top level: `manifest.jsonl`, one line per run; and
`heartbeats.json`, the current state of every run in progress, for the
dashboard.

A run that ends in `failed`, `cancelled` or `timed_out` writes `result.json`
too: `result` is null, and `status`, `reason` and `from_state` say how and
where it ended.

A heartbeat row has the flow's name, the process id, the state, the detail,
and since when. Two of its fields matter to a reader that does not know the
flow's diagram:

| Field | Meaning |
|---|---|
| `terminal` | Whether the state is one the run does not leave. |
| `detail.job` | The job a long box is following: its `handle` (executor, job id, and where to find it), procedure, label, `budget_s`, `limit_s`, when it was submitted, its last state and progress, and `over_budget`. Absent when no job is being followed. |

A local worker's job has its own folder, under the executor's root:

| File | Meaning |
|---|---|
| `job.json` | The job: procedure (`package.module:function`), inputs, files, budget, limit, label. |
| `status.json` | Its state (`queued`, `running`, `done`, `failed`, `cancelled`, `timed_out`), progress, error, start, finish, process id, and `updated_at`, the worker's own heartbeat, every few seconds. |
| `result.json` | `{"result": ...}`, the procedure's return value, once done. |
| `log.txt` | The worker's output. |
| `cancel` | Present once a cancel was asked for. |

Each flow documents only what its `result.json` holds.

## `P-CLASSIFICATION-RUN` — a classification, step by step

A `P-FLOW-RUN`. `result.json` holds the classification.

## `P-INTAKE-RUN` — gathering the inputs, step by step

A `P-FLOW-RUN`. `result.json` additionally records the identifier and result
of the classification run this intake launched.

## `P-SLICING-RUN` — choosing a rayfile slice's limit, step by step

A `P-FLOW-RUN`, from `RayfileSlicingFlow`. The events are its
questions, the answers' checks, the slicing, the choice and the profile
written. `result.json` holds the table and the choice:

| Field | Meaning |
|---|---|
| `rows` | Per limit on h (mm): rays kept, flux kept, kept and skew share, the kept flux's share within 30° of the axis, and whether the kept share is inside the kept range. |
| `limit_for_kept_share_mm` | The limits that keep exactly the two ends of the kept range. |
| `package_mm`, `half_diagonal_mm` | The footprint given, and the largest limit it allows. |
| `led_within_30deg` | The whole LED's share within 30°, for the rows' column. |
| `warnings` | Start points covering little of the footprint, or centred off the axis. |
| `choice` | The limit chosen (`max_offset_mm`), the share it keeps and its rays, and what was asked: `kept_share_asked` or `max_offset_mm_asked`. |
| `profile` | `null`, or the `profile.json` written: its `path`, the `source` spec written into it, and whether it `replaced` a source of the same name. |

## `P-COMPARISON-RUN` — 2D against 3D, from profile files

A `P-FLOW-RUN`, from `Compare2D3DFlow` or `SliceCompareFlow`. The events are its questions, the
answers' checks, the loading, the estimate and the two jobs. `result.json`
holds:

| Field | Meaning |
|---|---|
| `summary` | `Comparison.summary()`: rays, how many agree, the worst exit-direction and exit-point differences, the rays that differ with both paths. |
| `rays_file` | `rays.json`, in the run's folder: the per-ray table (`Comparison.rays`). |
| `profiles` | Each profile's `name`, `path`, and index `n` (a solid) or `reflectance` (a mirror sheet). |
| `options` | The comparison's options, defaults filled in. |
| `executor` | Where the two traces ran: `local_process`, `in_process` or `modal`. |

A slice comparison's `result.json` has `rays_file` `slice.json` (one row per
compared ray: `record`, `offset_mm`, `path_2d`, `end_2d`, `angle_2d_deg`,
`angle_3d_deg`, `share_on_2d_path`), `source` (`profile`, `name`,
`rays_kept`), and a `summary` of `rays`, `met_in_3d`,
`mean_share_on_2d_path`, `meridional` (`rays`, `worst_deg`) and
`by_offset` (per band of |h|: `h_mm`, `rays`, `mean_deg`, `worst_deg`).

## `P-AGENTIC-ENVELOPE` — a tool's answer

| Field | Meaning |
|---|---|
| `status` | `"ok"` or `"error"`. |
| `data` | Present only on `ok`. The answer, as plain data. |
| `message` | Present only on `error`. What went wrong, written to be acted on. |

## `P-KERNEL-CONTEXT` — where the live objects are kept

Named contexts, each filled after a simulation (or a load), and one of them
active: every tool reads the active one (`C-AGENT-04`). A setter given no
`context_name` fills the active context; the default context is
`'default'`. Each context holds:

| Key | Holds | Filled by |
|---|---|---|
| `scene` | The scene. | `set_context` |
| `segments` | Every traced segment. | `set_context` |
| `lineage` | The parent/child tree, if there is one. | `set_context` |
| `db` | The per-run database, built from the segments. | `set_context` |
| `render_dir` | Where rendered drawings are saved. | `set_context` |
| `bidirectional` | A bidirectional result, if one was added. | `set_bidirectional_context` |
| `origin` | Where the context came from (`live` by default, `saved run` for a load), as `list_contexts` shows it. | `set_context`, `load_run_context` |
| `result` | The `SimulationResult`, which a save needs. | `set_context_from_result` |
| `detector_hits` | Each detector's hit records in this context's run, by detector uuid: the scene's detectors hold only the last run's (`C-AGENT-04`). | `set_context` |
| `run_dir` | The run folder the context was loaded from or saved to (`C-AGENT-05`). A loaded context holds `db` (read-only), `bidirectional` (the path graph only) and `n_segments`, and no `scene`, `segments` or `lineage`. | `load_run_context`, `save_context_tool` |
| `<package>.<name>` | A package's own objects (the 3D bridge's `optiland.nsq`, `optiland.compare`). | `set_extension_context` |

## `P-TOOL-REGISTRY` — the list of tools

One record per tool:

| Field | Meaning |
|---|---|
| `name` | What the assistant calls it. |
| `function` | The code that runs. |
| `description` | One line saying what it does — the text the assistant reads. |
| `parameters` | The tool's inputs, each with a type and a description, in the JSON Schema form assistant frameworks expect. |

## `P-OPTILAND-PLUGIN` — the surface type `sms_spline`

| Field | Meaning |
|---|---|
| `surface_type="sms_spline"` | The type a sequential surface is added with (`optic.surfaces.add(...)`); Optiland finds it through the `optiland.surfaces` entry point. |
| `profile` | The profile, as a dict or the path of its JSON file: a revolve profile over a full turn (`P-PROFILE`). |
| `span` | The short label of the spline span that is the surface: one span, from the axis to its rim (`C-PLUGIN-01`). |
| `reverse` | Whether light travels against the profile's axis direction, so the surface's local +z runs against it. Default False. |
| `tol`, `max_iter` | Optiland's intersection solve: tolerance and iteration limit. |
| `read_meridian(profile, span, reverse=)` returns | The span in the surface's (r, z) frame (`Meridian`): its points and tangents, the pieces from the axis to the rim, the profile's samples and normals, and the `vertex` and `vertex_along_axis` (where the curve meets the axis) and `rim_radius` a system's thicknesses and aperture are set from. |
| `SMSSplineGeometry.points` | The spline's points as (r, z), a backend array: under torch a leaf with a gradient, so a trace is differentiable with respect to them (`C-3D-01`). The tangents stay fixed. |

## `P-NSQ-SCENE` — the 3D surfaces built from a profile

| Field | Meaning |
|---|---|
| `build_faces_from_profile(...)` returns | One Optiland surface per span, keyed by the span's short label — refracting, reflecting or absorbing according to its mechanism (`C-BRIDGE-01`). A reflecting span takes its reflectance from the `reflectances` argument. |
| `ExtrudedPolygonSolid.surfaces` | The same surfaces, wrapped as one compound object so a viewer can draw it — plus the two end caps, `end_cap_neg` and `end_cap_pos`, when the solid was built with `end_caps` (`C-BRIDGE-04`). |
| `ExtrudedPolygonSolid.end_caps` | `None` (open ends, the default), `"refract"` (polished glass ends) or `"absorb"` (blackened ends). |
| `ExtrudedPolygonSolid.profile` | The original profile, kept so the 2D and 3D renderers can draw the cross-section, and so a read-back can recover the labels. |
| `span_outward_ray(...)` returns | Where and how to place a face, read from the span's own stored normal. |
| `PolygonPlaneGeometry.vertices` | An end cap's outline, in the cap's own flat frame. Optiland's own checks see only its bounding rectangle (`C-BRIDGE-04`). |
| `CutConicGeometry(radius, conic, aperture_radius, inner_radius=, azimuth_deg=)` | Optiland's conic of revolution with a central hole and/or cut to an azimuth range (degrees, from local +x towards +y). Each root of the surface is tested against the cut separately, so a ray through a removed part still meets the kept part behind it (`C-BRIDGE-12`). |
| `SplineRevolutionGeometry(points, tangents, domain=)` | A surface of revolution whose meridian is a spline (`(r, z)` points with unit tangents, the 2D spline edge's own curve), monotonic in r: a designed lens face or TIR wall, or a zone of one. Exact normals; roots bracketed per segment and refined by bisection, so only a ray grazing the surface within 1/16 of a segment can pass it. NumPy only, no gradients (`C-3D-01`). |
| `AsphereRevolutionGeometry(radius, conic, coefficients, outer_radius, inner_radius=)` | The even asphere of revolution about the local z axis, its vertex at the origin: the 2D asphere edge's surface, coefficients from r², `radius` None for a flat base; a zone when `inner_radius > 0`. Exact, NumPy only, forward only. |
| `symmetry.azimuth_deg` | In a sheet profile: the range about the axis the revolved mirror covers, from the half-section's side; `[-90, 90]` is the half on the side drawn in 2D (`C-PROFILE-01`, `C-BRIDGE-12`). |
| `check_containment(result)` returns | `crossings` — how many recorded ray paths passed through an end-cap position; `ray_ids` — which rays; `flux` — the light they carried. Warns when `crossings` is not zero. |
| `import_from_optiland(solid)` returns | A `P-PROFILE` with the live faces' points and normals and the original labels (`C-BRIDGE-06`). |
| `interior_index(solid, wavelength_um)` returns | The glass's refractive index at that wavelength, read from the faces. Wavelength in micrometres, Optiland's unit. |
| `RevolvedProfileSolid.surfaces` | One exact surface of revolution per span of the half-section, each named `<solid>.<short label>` (`L2.S1`); `face(label)` finds one by its short label (`C-BRIDGE-02`, `C-BRIDGE-10`). |
| `RevolvedProfileSolid.surface_kinds` | What each span became: `conic` (a lens face, or a zone of one), `spline` (a designed face: a spline meridian revolved), `disc`, `annulus` (a flat ring), or `frustum` (a cylinder or cone wall). |
| `RevolvedProfileSolid.volume` | Optiland's `Volume`; the faces were checked to form a closed solid by the bridge's versions of Optiland's two checks (every rim meets another face's; every ray from `interior_point(profile)` crosses the boundary an odd number of times), which accept zones and cone tips on the axis (`C-BRIDGE-09`, `KW-OPTILAND-06`, `KW-OPTILAND-07`). |
| `interior_point(profile)` | A point inside a revolve profile's half-section, as far from its edges as possible (its pole of inaccessibility); where the closed-solid check starts its rays, since `Volume()`'s own guess misses a steep meniscus (`KW-OPTILAND-04`). |
| `RevolvedProfileSolid.interior_on_back(label)` | Whether that face's glass is on the side Optiland calls its back, as read from the stored normal (`C-BRIDGE-07`). |
| `axis_frame(profile)` returns | The map between a revolve profile's 2D coordinates and the solid's own frame: the axis is z through the origin, the half-section's side +x. Without a placement, that frame is the world. |
| `RevolvedProfileSolid(..., cs=)` | Where the solid's own frame sits in the world, as a `Lens`'s `cs` places its front vertex (`C-BRIDGE-10`). `to_world(point)` maps a profile point to the world; `source_cs(z, field_angle_deg, x)` places a source on the placed axis, optionally tilted within the outline's plane. |
| `scene_placement(profile)` returns | The `cs` that puts the solid where its 2D scene had it: scene point (a, b) to world (a, 0, b), the extruded prism's mapping, so the elements of one 2D scene keep their places in 3D (`C-BRIDGE-10`). |
| `RevolvedProfileSheet(name, profile, reflectances, medium=, cs=)` | Revolved mirrors from a `sheet` profile: one Optiland mirror per span, named, placed and looked up as a solid's faces are; no volume. `reflectances` is one value for every span or one per label. A span not reaching the axis becomes a zone; `azimuth_deg` holds the profile's cut, None for a full turn (`C-BRIDGE-12`). |
| `RevolvedProfileSheetRenderer2D`, `RevolvedProfileSheetRenderer3D` | The same for a revolved sheet, span by span and unfilled: each mirror and its mirror image as open lines in 2D (a side only where a cut keeps it), one swept actor per span in 3D, over the cut's range (`C-BRIDGE-11`). |
| `PlanarPlate.from_segment(name, segment, polygon, reflectance= \| absorbing=True)` | A flat plate standing on a 2D segment, perpendicular to the 2D plane: one mirror or absorber face named `<name>.plate`. `polygon` is (u along the segment, v out of the 2D plane); its chord along v = 0 must be the segment (`C-BRIDGE-13`). `PlanarPlate(name, polygon, cs=...)` places one anywhere. |
| `PlanarPlateRenderer2D`, `PlanarPlateRenderer3D` | Draw a plate's outline from its live face, at its place (`C-BRIDGE-13`). |
| `RevolvedProfileRenderer2D`, `RevolvedProfileRenderer3D` | Draw a revolved solid in Optiland's viewers, from its live faces and at its placement: in 2D the section through the axis in the viewing plane; in 3D the contour turned about the solid's own axis, in double precision (`C-BRIDGE-11`). |

## `P-NSQ-RUN-BUNDLE` — a saved 3D trace

**`nsq_events.sqlite`**, one table, one row per event:

| Column | Meaning |
|---|---|
| `row_id` | A stable key for the row. Not for ordering a path — use `bounce`. |
| `ray_id` | Which ray. |
| `event_type` | `birth`, `hit`, or `death`. Not the 2D vocabulary of refract/reflect/tir — a known gap. |
| `x`, `y`, `z` | Where the event happened. |
| `L`, `M`, `N` | The ray's direction at that moment, as direction cosines. |
| `flux` | How much light the ray carried. |
| `wavelength` | In micrometres — Optiland's convention, not nanometres. |
| `bounce` | The event's position in this ray's sequence. |
| `component_name` | Which surface. **Empty for every detector hit** — Optiland's detector has no name field to fill it from. |

**`params.json`** — the same physical/numerical split as a 2D bundle, and
`numerical_params.record_paths`, always present, holding the exact setting
the trace ran with (`C-NSQ-RUN-02`).

## `P-LENS-PRESCRIPTION` — an imaging lens's record

The live form is the core's `LensPrescription` (`optical_elements/imaging/prescription.py`); the JSON form,
`LensPrescription.to_dict()`, carries `"format": "lens_prescription/1"`, or `"lens_prescription/2"` when the record
has a citation or a formula medium (both are read). An infinite radius or object distance is
the text `"inf"`. The bridge's `lens_prescription.optic_of` makes the Optiland `Optic`, and `prescription_of`
reads any `Optic` back (`C-IMG-46`, `C-IMG-47`).

**Each surface** (`surfaces`, from the first after the object):

| Field | Meaning |
|---|---|
| `radius` | Radius of curvature, mm, Optiland's sign (positive when the centre is after the surface); `inf` for a plane. |
| `thickness` | To the next vertex along the axis, mm; the last surface's is the distance to the image; negative after a mirror. For a placed surface, the nominal layout it was moved from. |
| `medium` | What follows the surface: `null` (air) or a medium (below). For a mirror, the medium before it, in which the light turns back. |
| `conic` | *Optional.* Optiland's conic constant k; 0 for a sphere. |
| `aspheric` | *Optional.* Even-asphere coefficients from r²: A₂, A₄, A₆, …; a book's A₄ is the second. |
| `mirror` | *Optional.* `true`: the surface reflects. |
| `semi_diameter` | *Optional.* A clear semi-diameter, mm, that stops rays beyond it. |
| `focal_length` | *Optional.* A paraxial surface, a thin lens of this focal length, mm (a first-order layout). |
| `placement` | *Optional.* For a lens off its axis: `[x, y, z, rx, ry, rz]`, mm and degrees, global frame, Optiland's fixed axes. On every surface and the image, or on none. |

**A medium** is one of: `{"glass", "catalogue"}` a catalogue glass, never a bare name (`C-IMG-04`);
`{"glass", "reference"}` a named material from a data set (infrared, plastics); `{"glass", "indices",
"source"}` indices a source prints (`C-IMG-20`); `{"n", "v"}` a model glass (Buchdahl's dispersion);
`{"n"}` an index alone; `{"sweatt"}` Sweatt's model of a diffractive surface; `{"formula", "coefficients",
"terms"}` (format 2), a dispersion formula with an optional `glass` name, `range_um` and `source`: `sellmeier`,
n² = 1 + Σ Bλ²/(λ² − C) (the B, then the C in µm²), or `power_series`, n² = Σ aλ^e (the a, then the integer
exponents), λ in air in µm and the index relative to air.

**The system:**

| Field | Meaning |
|---|---|
| `stop` | The stop's surface, counted from 1. |
| `aperture` | `{"kind", "value"}`: `epd` (mm), `image_f_number`, `object_na`, or `stop_diameter` (mm). |
| `field_angles_deg` or `field_heights` | Field angles for an object at infinity; object heights, mm, for one at a finite distance. Never both. |
| `wavelengths_um`, `primary_um` | The wavelengths, µm, and the one the first-order data is read at. |
| `object_distance` | From the object to the first surface, mm; `inf` for an object at infinity. |
| `object_medium` | *Optional.* The medium before the first surface; air when absent. |
| `image` | *Optional.* The image surface when it is curved, clipped or placed. |
| `field_weights`, `vignetting`, `wavelength_weights` | *Optional.* One per field (vignetting `[vx, vy]`) or per wavelength; 1 and 0 when absent. |
| `positions` | *Optional.* Zoom positions or configurations: `{"spaces": [[surface, thickness], …], "label"}`, surface 0 the object distance. |
| `name` | *Optional.* The lens's name. |
| `citation` | *Optional* (format 2). Where the lens came from: a patent, a collection entry's citation. |

The row tuples `prescription_optic` reads, `(radius, thickness, medium[, conic])` with the system's numbers as its
arguments, are the same record written as a book prints it: `LensPrescription.from_rows` and `rows()` convert.

## `P-LENS-COLLECTION` — a published lens design with its origin

The live form is the core's `CollectionEntry` (`optical_elements/imaging/collection.py`); the JSON form, one line
of a collection folder's `designs.jsonl`, carries `"format": "lens_collection_entry/1"` (`C-IMG-64`). The folder is
built on the user's machine (`collection.default_collection_dir`, by the bridge's `lens_collection build`) and also
holds `refused.jsonl` (`{"id", "title", "code", "detail"}` per record not converted), `manifest.json` (the source,
its version, the counts, the check's), `licenses/` (the source's licence and notice files, as they are) and
`index.sqlite`, the index the search reads (`C-IMG-65`): tables `designs`, `glasses`, `notes` and `refused`, each
column described by `collection.INDEX_TABLES` and the tool `describe_collection_schema`; format
`lens_collection_index/1` in its `meta` table. A design is in the default search when checked within 1 %, with no
blank glass and a known licence (`in_default_search`). The same lens published twice (another source, or the
same prescription scaled) is one group: `group_id` (the group's best design), `group_size` and `group_rank`, and
`find` returns each group once (`C-IMG-66`). `confirmed_by` names the second source or the patent that agrees with
a design surface by surface, and how closely; NULL for a design checked against its own numbers only (`C-IMG-67`).

| Field | Meaning |
|---|---|
| `id` | The source's record id. |
| `lens` | The `P-LENS-PRESCRIPTION`, format 2, its `citation` set. |
| `kind` | The source's lens type: `camera_lens`, `eyepiece`, `microscope_objective`, ... |
| `title` | The source's title. |
| `citation` | The source's attribution sentence, then the origin and licence; a credited person last. |
| `licence`, `terms` | The licence in short (`MIT`, `MIT (site default)`, `unknown`) and the source's statement of its terms. |
| `notices` | The notice files that apply to the record (in `licenses/`). |
| `credit` | A person the notices credit for the file, or null. |
| `patents` | The patent numbers the citation names. |
| `origin` | The source, its version, the record and its revision. |
| `approximations` | The source's approximation codes for the record. |
| `notes` | What the converter decided: a glass's n_d and V_d from its name, a formula's reference not stated, a placeholder glass, a field derived from an image height. |
| `stated` | What the record states: `efl_mm`, `bfl_mm`, `total_track_mm`, `f_number`, `half_field_deg`, `max_image_height_mm`, `field_kind`, `conjugate`, `elements`, `aspheric_elements`, `groups`, `lens_type`, `upstream_paraxial_check`, `placeholder_glasses`. |
| `checks` | The bridge's: `opened`, `efl_mm` (Optiland's, at the primary wavelength), `efl_rel_diff`, `within_1pct`, and `error` when a lens did not open. Empty until checked. |

## `P-LENS-DATABASE` — an imaging lens as SQL tables

The live form is the bridge's `lens_db.LensDatabase`, made from a `P-LENS-PRESCRIPTION` (and a `P-LENS-SPEC` for
the merit table): an in-memory SQLite database of thirteen tables, each filled the first time a query names it.
A query is read-only, one `SELECT`, and returns at most 200 rows (the core's `agentic_db.execute_query`): its
`columns`, `rows`, `row_count`, `truncated` when cut, and `unfilled`, the reason for each table named that could
not be filled (a placed lens has no paraxial table). Each table is filled by a function the bridge already has,
and adds no number of its own (`C-IMG-48`). Lengths are mm, wavelengths µm, angles degrees; Seidel sums keep the
book's sign and say so in `convention`.

**`lens`**: one row. Filled by imaging.paraxial_summary, Optiland's EPD/EPL/XPD/XPL, seidel_table_of's invariant, lens_stress, the record's citation.

| Column | Type | Meaning |
|---|---|---|
| `name` | TEXT | The lens's name. |
| `efl` | REAL | Effective focal length, mm. |
| `bfd` | REAL | Last surface to paraxial focus, mm. |
| `f_number` | REAL | Paraxial working F-number at infinite conjugates (Optiland's FNO). |
| `epd` | REAL | Entrance-pupil diameter, mm. |
| `entrance_pupil_z` | REAL | Entrance pupil from the first surface, mm. |
| `exit_pupil_diameter` | REAL | Mm. |
| `exit_pupil_z` | REAL | Exit pupil from the image surface, mm. |
| `invariant` | REAL | Lagrange invariant, the core table's (book sign), mm. |
| `total_track` | REAL | First surface to image, mm. |
| `petzval_radius` | REAL | Thick-lens Petzval radius, mm (null: not read). |
| `object_distance` | REAL | Object to first surface, mm (null: at infinity). |
| `stop` | INTEGER | Stop surface, from 1. |
| `surfaces` | INTEGER | Surfaces between object and image. |
| `primary_um` | REAL | Primary wavelength, µm. |
| `citation` | TEXT | The source the lens is cited from (a published design); null: none. |

**`surfaces`**: one row per surface. Filled by the record, Optiland's materials and semi-apertures.

| Column | Type | Meaning |
|---|---|---|
| `surface` | INTEGER | From 1. |
| `radius` | REAL | Mm (null: a plane). |
| `curvature` | REAL | 1/mm. |
| `conic` | REAL | Optiland's k. |
| `a4` | REAL | The h⁴ aspheric term (0: none). |
| `thickness` | REAL | To the next vertex, mm (the last: to the image). |
| `medium` | TEXT | What follows the surface (air, a glass and its catalogue, n=..., mirror). |
| `n` | REAL | Index after the surface at the primary wavelength (without sign). |
| `v` | REAL | (n_d - 1)/(n_F - n_C) of the medium after (null: air or a mirror). |
| `semi_diameter` | REAL | The record's clear semi-diameter, mm (null: unlimited). |
| `ray_semi_diameter` | REAL | Optiland's semi-aperture from the marginal and chief rays, mm. |
| `stop` | INTEGER | 1 at the stop. |
| `mirror` | INTEGER | 1 for a mirror. |
| `paraxial_focal_length` | REAL | A paraxial surface's focal length, mm (null otherwise). |

**`paraxial`**: one row per surface × ray (marginal, chief) × wavelength. Filled by seidel_table_of (the core) at each wavelength, the paraxial chief ray through the stop's centre.

| Column | Type | Meaning |
|---|---|---|
| `surface` | INTEGER | From 1. |
| `ray` | TEXT | Marginal or chief. |
| `wavelength_um` | REAL | Μm. |
| `y` | REAL | Height at the surface, mm. |
| `u` | REAL | Slope before the surface (paraxial angle). |
| `u_prime` | REAL | Slope after the surface. |
| `i` | REAL | Paraxial angle of incidence, u + c·y. |
| `n` | REAL | Index before, signed after a mirror. |
| `n_prime` | REAL | Index after, signed after a mirror. |

**`aberrations`**: one row per surface × term × order (× wavelength for colour). Filled by seidel_table_of (book sign, paraxial chief ray) and lens_buchdahl.buchdahl_table.

| Column | Type | Meaning |
|---|---|---|
| `surface` | INTEGER | From 1. |
| `term` | TEXT | S_I..S_V, C_L, C_T; W040, W131, W222, W220, W311, dW020, dW111; Buchdahl's SA3, CMA3, AST3, PTZ3, DIS3, SA5, CMA5, ... SA7. |
| `aberration_order` | INTEGER | 3, 5 or 7. |
| `convention` | TEXT | Seidel_sum, wave_coefficient or buchdahl. |
| `part` | TEXT | Sphere, aspheric or total (a Seidel sum's base sphere and its asphere, listed apart). |
| `value` | REAL | The coefficient. |
| `unit` | TEXT | Mm, waves or mm (Buchdahl, transverse at mu = 1). |
| `wavelength_um` | REAL | The wavelength it is read at (waves are of it). |

**`real_rays`**: one row per sampled ray × surface. Filled by Optiland's trace_generic of the pupil points (0, 0), (0, ±0.5), (0, ±1), (0.5, 0), (1, 0) at every field and wavelength.

| Column | Type | Meaning |
|---|---|---|
| `ray_id` | INTEGER | The ray. |
| `field_index` | INTEGER | From 0. |
| `field` | REAL | The record's field value. |
| `hy` | REAL | Normalised field. |
| `wavelength_um` | REAL | Μm. |
| `px` | REAL | Normalised pupil x. |
| `py` | REAL | Normalised pupil y. |
| `surface` | INTEGER | From 1; the last is the image. |
| `x` | REAL | Mm. |
| `y` | REAL | Mm. |
| `z` | REAL | Mm. |
| `l` | REAL | Direction cosine on x after the surface. |
| `m` | REAL | Direction cosine on y. |
| `n` | REAL | Direction cosine on z. |
| `clipped` | INTEGER | 1 when an aperture stopped the ray. |

**`field_metrics`**: one row per field × wavelength (and the polychromatic row, wavelength_um null). Filled by lens_design.rms_spot, lens_evaluation.rms_wavefront, strehl_from_rms, lens_operating.distortion_by_field, lens_merit.focal_lines, Optiland's RelativeIllumination. Slow: seconds, not milliseconds.

| Column | Type | Meaning |
|---|---|---|
| `field_index` | INTEGER | From 0. |
| `field` | REAL | The record's value. |
| `hy` | REAL | Normalised field. |
| `wavelength_um` | REAL | Μm; null for the polychromatic row. |
| `rms_spot_um` | REAL | RMS spot radius about its centroid, µm (null: a ray lost). |
| `rms_wavefront_waves` | REAL | RMS wavefront, tilt and piston removed, waves. |
| `strehl` | REAL | Exp(-(2π σ)²) (Maréchal). |
| `distortion_pct` | REAL | Real against paraxial chief-ray height, % (primary only). |
| `s_focus_mm` | REAL | Sagittal focal line from the image plane, mm (primary, off axis). |
| `t_focus_mm` | REAL | Tangential focal line from the image plane, mm. |
| `relative_illumination` | REAL | Optiland's, 1 on axis. |

**`mtf`**: one row per field × azimuth × frequency × focus. Filled by lens_evaluation.mtf_at (Optiland's FFT MTF) at 0.1, 0.2, 0.3 and 0.5 of the cutoff 1/(λ·F#), at focus. Slow: seconds, not milliseconds.

| Column | Type | Meaning |
|---|---|---|
| `field_index` | INTEGER | From 0. |
| `hy` | REAL | Normalised field. |
| `azimuth` | TEXT | T (tangential) or S (sagittal). |
| `frequency_lpmm` | REAL | Lp/mm. |
| `cutoff_share` | REAL | The frequency over the cutoff 1/(λ F/#). |
| `focus_mm` | REAL | Defocus from the image plane, mm. |
| `modulation` | REAL | 0..1. |
| `wavelength_um` | REAL | Μm (the primary). |

**`foci`**: one row per wavelength × kind. Filled by lens_colour.paraxial_foci, best_foci (searched over 2 mm plus twice the farthest paraxial focus), zonal_foci at 0.7071 and 1 of the pupil.

| Column | Type | Meaning |
|---|---|---|
| `wavelength_um` | REAL | Μm. |
| `kind` | TEXT | Paraxial, best (least RMS spot on axis) or zonal. |
| `zone` | REAL | Relative pupil height of a zonal focus (null otherwise). |
| `z_mm` | REAL | From the image surface, mm. |
| `rms_spot_um` | REAL | The on-axis RMS spot at a best focus, µm (null otherwise). |

**`stress`**: one row per surface. Filled by seidel_table_of's surfaces with stress.weighted_power; lens_stress.n_sin_i.

| Column | Type | Meaning |
|---|---|---|
| `surface` | INTEGER | From 1. |
| `weighted_power` | REAL | N'u' - nu of the marginal ray (core stress.weighted_power). |
| `power_share` | REAL | Weighted_power over n'u' at the image. |
| `n_sin_i_marginal` | REAL | Real marginal ray's n sin I (null: a surface that does not refract). |
| `n_sin_i_chief` | REAL | Real full-field chief ray's. |
| `n_sin_i_upper` | REAL | Full-field upper rim ray's. |
| `n_sin_i_lower` | REAL | Full-field lower rim ray's. |

**`merit_items`**: one row per merit category. Filled by lens_blocks.lens_merit (needs the lens's specification). Slow: seconds, not milliseconds.

| Column | Type | Meaning |
|---|---|---|
| `category` | TEXT | Image quality, packaging, distortion, first order (Sasián eq. 11.2). |
| `value` | REAL | Its merit. |
| `weight` | REAL | Its weight. |
| `share` | REAL | Its share of the merit function squared (the shares add up to 1). |

**`tolerances`**: one row per perturbation. Filled by lens_tolerance.sensitivity at 0.1 % of each radius, 0.05 mm of each thickness and 0.0005 of each index, each alone, at the primary wavelength, the axis and the full field, three rings, the back focus compensating. Slow: seconds, not milliseconds.

| Column | Type | Meaning |
|---|---|---|
| `label` | TEXT | Optiland's perturbation label (the parameter and surface). |
| `key` | TEXT | The tolerance kind. |
| `minus` | REAL | The minus limit. |
| `plus` | REAL | The plus limit. |
| `change_minus` | REAL | Criterion change at the minus limit, waves (mean RMS wavefront, back focus compensated). |
| `change_plus` | REAL | Criterion change at the plus limit, waves. |
| `nominal` | REAL | The criterion, waves. |

**`ghosts`**: one row per surface pair. Filled by lens_ghosts.first_order_table.

| Column | Type | Meaning |
|---|---|---|
| `first_surface` | INTEGER | The later surface the light reflects from first (the image surface, numbered after the last, reflects too). |
| `second_surface` | INTEGER | The earlier one it reflects from next. |
| `ghost_mm` | REAL | Ghost image from the image plane, mm. |
| `pupil_mm` | REAL | Its pupil, mm. |
| `f_number` | REAL | Its F-number. |
| `blur_mm` | REAL | Its blur on the image plane (marginal height), mm. |

**`configurations`**: one row per position × space. Filled by the record's positions.

| Column | Type | Meaning |
|---|---|---|
| `position` | INTEGER | From 0. |
| `label` | TEXT | The position's label. |
| `surface` | INTEGER | The space after it (0: the object). |
| `thickness` | REAL | Mm. |

## `P-LENS-BRICK` — a lens fragment with the property it guarantees

The live form is the core's `Brick` (`optical_elements/imaging/bricks.py`); the JSON form, `Brick.to_dict()`,
carries `"format": "lens_brick/1"`, and is read by making the brick again from its kind and arguments (a form whose
surfaces differ is refused). The block type is `lens_brick` (`C-IMG-50`).

| Field | Meaning |
|---|---|
| `kind` | Its name in the catalogue: `concentric_surface`, `aplanatic_surface`, `aplanatic_meniscus`, `buried_surface`, `field_lens`, `thin_lens`, `achromat`, `flattening_meniscus`, `telephoto`, `retrofocus`, `petzval_group`, `symmetric_pair`, `cooke_triplet`, `schmidt_camera`, `paraboloid`, `two_mirror`. |
| `arguments` | What it was made from, by name (`brick_catalogue()` lists each kind's): lengths in mm, glasses as model glasses `{n, v}`, a beam as `{y, u, ybar, ubar, medium}`. |
| `guarantees` | The property, in words. |
| `surfaces` | The fragment, as `P-LENS-PRESCRIPTION`'s surfaces; the last thickness to the image for a brick that stands alone, else 0. |
| `beam` | The paraxial rays at its first vertex it was made for and checked in (marginal `y`, `u`; chief `ybar`, `ubar`; the `medium` they are in), or null for a whole system. |
| `lens` | The brick as a `P-LENS-PRESCRIPTION` of its own, or null for a surface rule. |
| `checks` | Each check: `quantity` (a Seidel sum `S_I` to `C_T`, or `focal_length`, `track`, `back_focal_distance`, `petzval`, `magnification`, `marginal_slope_ratio`, `chief_slope_after`, `dS_I/dshape`), `value`, `target`, `tolerance` (10^-9 of its scale), `holds`. |
| `holds` | Whether every check holds. |
| `notes` | What the brick leaves, by name: a sum it does not cancel, a group's focal length, a conic. |

The wire type `lens_part` (`blocks/types.py`) takes a `P-LENS-BRICK` or a `P-LENS-PRESCRIPTION`, and a wire of
either: the parts `join_lens` joins (`C-IMG-54`).

## `P-LENS-MERIT` — an optimiser's merit function, by stages

The live and JSON forms are one dict, `{"format": "lens_merit_function/1", "stages": [...]}`; the block type is
`merit` (`lens_blocks`, `C-IMG-55`). A stage missing a setting takes `optimise_lens`'s default.

| Field | Meaning |
|---|---|
| `stages[].maxiter` | The most iterations of the stage; 400 by default. |
| `stages[].distortion_weight` | Above 0, Seidel distortion held near zero with this weight; 0 by default. |
| `stages[].field_weights` | The spot's weight at the three design fields, or null for all 1. |
| `stages[].wavelength_weights` | The spot's weight at each wavelength, or null for all 1. |
| `stages[].method` | `lm` or `trf`. |
| `stages[].edges` | `soft` (weighted terms) or `hard` (constraints). |
| `stages[].label` | What the stage is for: the lens's step is named after it. |

## `P-LENS-SPEC` — what an imaging lens must do

| Field | Meaning |
|---|---|
| `name` | What the lens is called, for its report. |
| `focal_length` | mm. |
| `f_number` | At infinite conjugates. |
| `half_field_deg` | The largest field angle, degrees. |
| `wavelengths_um`, `primary_um` | The design band and its primary, µm; F, d and C by default. |
| `total_track` | *Optional.* The longest the lens may be, first surface to image, mm. |
| `quality` | *Optional.* Image-quality targets, each a kind (`mtf`, `strehl`, `rms_wavefront`, `ee80`), a normalised field, a limit, and for the MTF a frequency (lp/mm) and a direction. |

## `P-LENS` — an imaging lens on a wire

The live form is a `lens_blocks.Lens`; the JSON form, `Lens.to_dict()`:

| Field | Meaning |
|---|---|
| `spec` | Its `P-LENS-SPEC`. |
| `prescription` | Its `P-LENS-PRESCRIPTION`, from which the lens is rebuilt exactly. |
| `rows`, `stop`, `vignetting` | *For a lens of spheres, kept for readers of the earlier form.* The rows as `[radius, thickness, medium or null]`, the stop's surface, Optiland's vertical vignetting factor at each field. |
| `steps` | What made it, in order: each step's name, its first-order data, its wave coefficients and its RMS spot at 0, 0.7 and 1 of the field. |
| `construction` | The construction's numbers, for a lens constructed by the book's method; empty otherwise. |
| `offsets` | *Optional, earlier form.* One `[decentre, tilt]` per group of glasses moved off the axis. |

## `P-LENS-SECTION` — an imaging lens in the 2D scene

A `LensSection`:

| Field | Meaning |
|---|---|
| `radii`, `thicknesses`, `indices` | As the prescription, with the index after each surface (1 for air; the last is air). |
| `semi_diameters` | How far from the axis the glass reaches at each surface. |
| `stop` | The stop's surface, from 1, or none. |
| `position` | The first surface's vertex in the scene. |
| `offsets` | *Optional.* One `(decentre, tilt_deg)` per group of glasses, turned about the group's pivot and moved across the axis. |
| `conics`, `aspherics` | *Optional.* One conic constant, and one tuple of even-asphere coefficients, per surface. |
| `mirrors`, `holes` | *Optional.* The surfaces that reflect, and a hole radius for each. |
| `per_face` | Whether each face reaches its own semi-diameter (a listing's clear apertures) or each group is as wide as its widest face. |

