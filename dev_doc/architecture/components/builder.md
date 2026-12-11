# `builder`

A drag-and-drop scene builder, like the JavaScript simulator's, in a notebook
cell.

A person draws a scene: picks a primitive from a palette and places it with
the pointer, drags an endpoint, a vertex or a whole object, places a designed
element from a form of its constructor's arguments, edits any property, and
sees a quick trace after every change. The result is a scene file, which the
parameter-study flow and an agent read.

**Every rule is in Python.** `SceneEditor` is the model. It holds the scene
and answers JSON messages: the pointer goes down, the pointer comes up, a tool
is chosen, a property is set, undo, save. Its answer is the whole state a view
draws. The view draws the SVG the editor renders, hovers and previews a drag
in the browser, and sends what the person did. A drag is applied once, on
release, by the scene objects' own editing hooks (`check_mouse_over`,
`on_drag`, `on_construct_mouse_*`), with the pointer as a `Mouse`: snapping to
the grid, to directions with shift, mirroring about the middle with ctrl, as
the JavaScript simulator does. So the geometry rules exist in one place, and
the same messages can serve another view: a VS Code editor for scene files,
or a page in an environment without notebook widgets.

**A designed element is moved by its placement only.** A drag anywhere on it
moves its `position`, or every point argument when it has no position. A
vertex drag would make it something its constructor did not build (`KC2`).
Its outline changes only through a recorded edit: a `SculptedGlass` holds its
base recipe and the edits made to its spline edges, and is moved by its base's
placement, the edits unchanged (`C-SCULPT-03`, `C-SCULPT-04`).
Its other parameters are its form, and a change rebuilds it through the scene
file, so a value its constructor refuses comes back as that refusal, with the
scene as it was.

## What the numbers mean, on the page

A form of coordinates is only usable if the person can see where they fall,
and a designed element's arguments only make sense together. So:

- **The canvas has guides**, drawn by the page under the scene and never
  saved: a grid at a round spacing (about 90 screen pixels between labelled
  lines, finer lines between), the axes through the origin, the coordinates
  of the labelled lines along the bottom and left edges, and a scale bar. The
  pointer's coordinates and the view's size are in the canvas's corner. With
  snapping on, the snap grid is drawn as dots; turned on with a grid too fine
  or too coarse to see, it takes the drawn grid's finer spacing.
- **A designed element's form starts from a working design, scaled to the
  view** (`builder/starters.py`). Each recipe has an example known to build,
  with its extent and which of its arguments are points and lengths. The
  form's suggestion is that example scaled to `VIEW_SHARE` of the view and
  centred in it: points and lengths scale, angles, indices and counts do not.
  Values the person has not changed follow the view as it is zoomed and
  panned. Each parameter shows its unit (scene units, degrees, or none) and
  a line of help from its constructor's docstring. A choice its help names
  (`"spline"` or `"polyline"`) is a dropdown. A selected designed element
  shows the same help, and the points its arguments name are marked and
  labelled on the canvas.
- **A designed element shows what each argument did.** A parameter of a
  selected element whose class draws it has an eye button. Pressed, the
  argument's overlay is drawn on the element, the rays faded under it, and
  its caption replaces the parameter's help; Esc or a second press hides
  it. The overlay comes from the construction the element kept, so it is
  the design's own geometry, not an illustration: an RR lens's etendue
  is the two hyperbolas its seeds lie on, each seed angle its seed on its
  hyperbola with the angle drawn, its index the design rays bending at the
  seeds, its points per section the first section's points among the
  points grown from them; an RX's or XR's acceptance angle is its two edge
  bundles, and its lengths are dimensions between the points they place.
  The class says what it draws (`parameter_overlays()`, in the shapes of
  `optical_elements.overlays`). The editor passes it in the selection, and
  an overlay that fails to draw is left out, not the selection.
- **Each source says how many rays it emits.** The ray density is in the
  toolbar. It applies to every source: a point source emits `500 × density`
  rays, a beam one per `1 / density` of its width, and none if it is
  narrower. That rule is the JavaScript simulator's and is kept, so a beam
  that emits nothing is said, in the status line and in its properties, with
  buttons to raise the density.
- **A file is chosen, not only typed.** Browse lists a folder's subfolders
  and JSON files (a host with no file dialog, such as a notebook, has no
  other way). Open and Save refuse a missing path, a folder or a missing file
  with the reason, the scene unchanged. A fault the editor did not foresee is
  shown as an error by the widget, not left to freeze the page.

## The sculpt mode

**Sculpt**, with a designed glass selected, edits it by its handles with its
light in view (`builder.sculpt`). The glass becomes a `SculptedGlass` (its
recipe kept as the base; undoable), its source's light is cut into flux tubes
at the receiver, and an RR lens's edge bundles are aimed. The canvas shows the
sculpt layer instead of the rays: Map A, Map B or both, and a handle at every
designed point.

- **A drag** moves a handle's point along its outward normal (shift: turns its
  tangent), the pointer's travel scaled down by the fine-drag factor, since at
  full scale one screen pixel is already past the first-order range. Each move
  is sent as `sculpt_preview`: the first-order estimate, nothing traced, the
  edited outline dashed, the panel's numbers updated. Past the edge's limit the
  preview is faded.
- **A release** sends `sculpt_apply`: the edit is recorded in the glass's edit
  list, the tubes and bundles are traced again (1.35 s on the Example 9.1
  lens), and what changed in kind is listed as events (a tube split, total
  internal reflection switched, light leaving the receiver, rays leaving a
  bundle's route, an outline refused).
- **Each edge's preview limit is measured**: at every apply the estimate made
  before the edit is compared with the re-trace after it, and the limit set so
  that the estimate's error stays within 10% of the change.
- Undo is the builder's; an undo past the start leaves the mode, the glass as
  it was.
- **A symmetric glass moves in pairs.** Where the glass's base declares its
  symmetry (an RR lens does), a handle's mirror partner is shown when the
  pointer is over it, and a drag moves both: the same push, the opposite turn.
  The preview is the sum of the two first-order estimates. Alt-drag moves the
  handle alone, a declared break. Either way the edit is written with
  `"symmetric"` (true or false), so the file says which it was; an edit list
  without the key moves one point, as it did before symmetric edits.
- **The symmetry is drawn and listed.** The sculpt layer shows each mirror line
  dashed, and a link between each pair of points coloured by its residual on a
  fixed scale: green at 0, amber at the tolerance, red at ten times it, each
  with its constraint id. The panel lists the constraints worst first. The
  report is measured once per scene state, not on every drag frame.
- **An agent sculpts through the same messages** (`builder.agentic`): it
  previews several handles, applies the best within its limit, reads the
  events, and repeats. Attached to a builder widget, the page shows each step.

## How a section becomes a solid

The inspector's **3D solid** row declares a designed element's generator from
what its design offers: revolve about its axis, extrude (with its length) or
free, or none. It is sent as `generator_declare`, is undoable, and is saved
with the scene file in the element's entry. The profile export reads it.

## Symmetry the user declares

`symmetry_declare` adds constraints to the scene's own set and `symmetry_clear`
drops them. They are undoable like any change and saved with the scene file
under `symmetry` (scene file 1.2). Each must resolve on the scene, and the line
it names must be given or already declared; an element's line is copied. A
designed element's own constraints are not saved: they come back with its
recipe. `state()["symmetry"]` carries every constraint's residual, worst first,
with its owner (an element's name, or `user`).

## Symmetry axes

A symmetry axis is reference geometry, as FreeCAD's datum line: placed once,
saved with the scene file under `symmetry_axes` (scene file 1.3), drawn as a
dash-dot line with its generator's glyph, never traced. Construction lines across
it (`across_lines`) are saved and drawn too. `axis_set` places one
or replaces it, `axis_move` and `axis_turn` move it, `axis_delete` removes it.
The page drags an axis by its drawing (`data-axis`) and sends `axis_move` on
release. `axis_bind` binds a designed element to it in measure mode: a
`coaxial` constraint of the user's, which reads the element's decenter and
tilt. `axis_attach` attaches it instead: it is moved and turned onto the axis
with its offsets (`along`, `decenter`, `tilt_deg`), and then follows the axis
when the axis is dragged or turned. `axis_offsets` changes them, a drag of an
attached element changes them (along and across the axis), and `axis_detach`
leaves it where it is. A designed element moved or turned since it was built
(its placement) is dragged by adding the drag to its placement. The drawing
links each bound element to its axis and shows its decenter and tilt
magnified. `state()["axes"]` lists the axes and the misalignment
table, worst first. The inspector's **Symmetry axes** panel adds an axis
through the view's centre, binds or attaches the selected element, shows an attached element's offsets as fields with Detach, and lists the table.

## Hosts

- **A notebook cell:** `scene_builder()`, an `anywidget` widget. Its messages travel over the
  kernel's widget channel.
- **A VS Code editor for `*.scene.json`:** the extension in `src-vscode/scene-editor` (which also
  holds the graph editor's, `graph`). It starts
  `builder.server` with the interpreter the Python extension selected, so it needs no kernel.
  - It serves the page the server sends, from local storage, under a strict content-security
    policy.
  - It writes each change into the document, so the editor's dirty marker, save, undo and
    version control work as for any text file.
  - A change made to the document from elsewhere is loaded back.

Both draw with the same module, and send the same messages to the same `SceneEditor`.

**The web simulator's files.** Open reads them too, converted, and *Export for the web* writes
the scene back in their format. What either leaves out is shown as a notice.

**The pointer, between messages.** While an object is built, the pointer's moves go to Python one
at a time, so the object follows the pointer by its own rule. That includes a polygon's next
vertex between clicks. A drag on empty canvas pans the view. A designed element with no editing
hooks (a curved mirror) is grabbed where the page drew it. It moves by the arguments its class
names as `placement_points`, its directions left as they are.

## Concepts this component realises

| Concept | How |
|---|---|
| `KB6` | The page finds each object in the drawing by the identity the renderer gives it, so hovering and selecting need no round trip. |
| `KC2` | A designed element is placed from its requirements and moved by its placement; its outline changes only through a recorded edit (a `SculptedGlass`'s edit list), itself an argument of the recipe. |
| `KC7` | The model imports no widget library; the view is the only part that does. |

## Modules

| File | What it holds |
|---|---|
| `builder/agentic.py` | The nineteen tools an agent sculpts, reads symmetry, places axes and declares generators with, added to the tool lists by an explicit `register()` (`KA7`): `sculpt_start`, `list_flux_tubes`, `describe_flux_tube`, `list_sculpt_handles`, `preview_handle_move`, `apply_handle_move`, `undo_handle_move`, `sculpt_report`, and `list_symmetry_constraints`, `symmetry_report`, `declare_symmetry`, `infer_symmetry`, and `list_generators`, `declare_generator`, `reduction_report`, and `set_symmetry_axis`, `bind_to_axis`, `attach_to_axis`, `misalignment_report`. A move is symmetric where the glass declares a partner, unless `symmetric=false`. `list_flux_tubes` gives each tube's mirror partner and Map B difference where the scene was symmetric when the tubes were cut (the pairs are kept with the cut, so a later break shows in the differences), and `sculpt_report` gives Map A's asymmetry. They send the editor's own `sculpt_*` and `symmetry_*` messages, to the scene the notebook attaches (`attach`: a scene, an editor, or a builder widget, whose page is refreshed after each change so a person watches the agent work). Plain dicts, errors as values, names listed, arguments checked, lists capped (`KA2`–`KA9`). |
| `builder/field_tools.py` | Ten tools on the Winston-Welford method, added by an explicit `register()` (`KA7`): `etendue_between` (strings, or windows past obstacles; with `motion`, the etendue's sensitivity to a decenter, tilt or focus shift), `vector_flux_at` (**J**, sin of the half-angle, the zone), `trace_field_line`, `design_flowline_mirrors` (a CPC, trumpet or CEC; with `add`, placed through the editor's `place`), `mirror_disturbance` (an element's measured field against its design field, in noise units), `etendue_dilution` (Map C). And on misalignment: `etendue_margin` (the margin and the tolerance class), `axis_flux` (the net light crossing a symmetry axis, analytic or measured), `irradiance_sensitivity` (the pattern's first-order change), `tolerance_sweep` (an attached element swept, power and centroid, a chart written). Before the four were added the tool list was audited (`KD12`): the sensitivity became an argument of `etendue_between` rather than a tool. A field is given as segments or as a designed element of the attached scene (`agentic.attach`). Plain dicts, errors as values, names listed, arguments checked, lists capped (`KA2`–`KA9`); no name starts `flow_`. Every result carries `validity_3d` (`field_3d.validity_3d`, `C-FIELD-05`): what it says about the solid, from the element's declared generator and the scene's reduction report, or for each solid a design offers. |
| `builder/sms_tools.py` | Five tools on the SMS method and wavefronts for a prescribed output (Chaves ch. 9–10), added by an explicit `register()` (`KA7`): `design_intensity_reflector` (a CPC-type mirror optic for an intensity given as samples, interpolated as its lit area I/cos θ; the region, emitter, arms and `tail_error_deg`, `C-SMS-03`), `design_xx_concentrator` (its mirrors and the secondary's shadow; with `add`, placed through the editor's `place`, `C-SMS-04`), `refractive_disturbance` (an RR lens of the attached scene: the bend of its field lines across the exit surface, `C-FIELD-09`), `design_irradiance_lens` (its outline, étendue and uncontrolled centre, `C-SMS-05`) and `coupling_report` (U1…U4, couples or shapes, the margin and tolerance; measured on the attached scene with `measured`, `C-FIELD-10`). Before adding them the tool list was audited (`KD12`): the field tools take Lambertian fields and flow-line designs, these take SMS designs, so they are a module of their own, with the field tools' helpers and conventions. Plain dicts, errors as values, names listed, arguments checked, lists capped (`KA2`–`KA9`); every result carries `validity_3d` (a section design: exact as an extrusion, meridional only as a revolve). |
| `builder/manufacturing_tools.py` | Three tools on moulding a design (`manufacturability`), added by an explicit `register()` (`KA7`): `manufacturability_report` (a designed element of the attached scene with a material and a scale given as its lengths: the scale first, the walls, process, cycle and cost bands, and the rules' findings; with `trace`, the scene traced for the clear aperture; it sets the editor's `walls`, drawn as the wall layer, `C-MFG-16`), `cooling_estimate` (a wall's cycle band and process, `C-MFG-02`) and `dfm_check` (before any optic exists, from numbers, labelled `source` "numbers", `C-MFG-11`). Before adding them the tool list (62 tools) was audited (`KD12`): no tool measures walls, cycles or costs; `dfm_check` is the what-if without an element, which the report cannot answer. Plain dicts, errors as values, names listed, arguments checked, findings capped (`KA2`–`KA9`). |
| `builder/kohler_tools.py` | Four tools on Köhler integration (Chaves ch. 12), added by an explicit `register()` (`KA7`): `design_kohler_lens` (a free `KohlerLens` marched: per channel its ends, U1…U3 and residual, the stop, its share of the emitter, the blends; with `add`, placed through the editor's `place`), `die_mixing` (the scene's sources as the dies of one, each lit alone: its pattern on a receiver, and per pair the difference in shape, `C-KOH-09`), `kohler_report` (any Köhler element of the attached scene by its own report; with `measured`, a lens's channels traced: each one's share against its étendue's, crosstalk, light kept on the receiver, `C-KOH-02`; or the pair's, for a plate, `C-KOH-07`) and `pattern_stability` (the scene's source shifted and tilted in copies of the scene: the normalised pattern against the unmoved one's with the seeds' noise, and the power, `C-KOH-03`). Audited first (`KD12`): no existing tool says whether a pattern keeps its shape; the channels on an existing optic stay in code, each on its own base. Plain dicts, errors as values, names listed, arguments checked, lists capped (`KA2`–`KA9`); every result carries `validity_3d`. |
| `builder/editor.py` | `SceneEditor`: the scene, the selection, the palette, construction and drags through the objects' hooks, properties through `property_schema` and key paths, designed elements through `recipe_parameters`, undo and redo as scene-file snapshots, save and open, the view (zoom about a point, pan, fit) and a quick trace after each change. `state()` is everything a view draws, as JSON, with each object's designed element and recipe, and a point object's place (`at`). |
| `builder/sculpt.py` | `SculptSession`: the sculpt mode's state and rules. The tubes as cut and the bundles as aimed (their seeds replayed on every trace), the estimate of a move (`estimate`), the events between two traces (`events_between`), the preview limit of each edge measured at each apply (`learn`), and the handles a view draws. |
| `builder/starters.py` | What a designed element's form starts from: `EXAMPLES` (per recipe, a design known to build, its extent, its point and length arguments, a summary, and help where the docstring has none), `suggested_args(recipe, viewbox)` (the example scaled into the view), `parameter_info(recipe)` (each parameter's help and unit). A test checks every example's recorded extent against the built one. |
| `builder/server.py` | `python -m ray_tracing_shapely.builder.server`: one editor served on standard input and output, in JSON lines (`serve_lines`, which `graph.server` uses too), for a host that is not a notebook. It takes the editor's messages, plus `hello` (the page's module and CSS, so the host serves the very page this version draws with) and `load_text` (a document's text as the scene). Every reply carries the scene file's text for the host's document. That text is withheld while an object is half-built, and when the document could not be read, so a document is never overwritten with something it did not say. |
| `builder/widget.py` | `scene_builder(scene=None, path=None)`: the editor as an `anywidget` widget. The page's JavaScript is one module with no build step: the canvas, the handles, the drag preview, the palette with a form for a designed element's arguments, the scene as a tree (each designed element with its parts; a row selects, a hover highlights), and a property form built from the selected object's schema. Each object has a grip: an invisible copy of its drawing whose stroke is the click extent wide, above the rays and labels, so a press within 10 screen pixels of an object takes it rather than panning; a press that still hits none picks the nearest point object (a point source) within the same extent. Rays, labels' layer aside, and the handles take no clicks: a handle shows where to grab, and the object's own hit test finds the part. A press on empty canvas pans; the **Pan** button makes every drag pan, objects included, until pressed again or Esc. |

## What it needs from elsewhere

- `core`: the scene objects' editing hooks, `core.mouse.Mouse`, `core.key_path`, and each object's `property_schema`.
- `analysis.scene_file`: the scene file, the primitive and recipe registries, `recipe_parameters`.
- `svg_renderer`: the drawing, with each object's identity on its elements.
- `flows.widget.find_files`: the scene files offered by Open.
- `core.glass_spans.outline_coords` and a curved mirror's `sample_points`: an object's extent, which Fit frames.
- A designed element's `parameter_overlays()` (`optical_elements.overlays`), where its class has one: the RR lens, the RX and the XR concentrators.

## Promises this component makes and relies on

| Contract | Role |
|---|---|
| `C-SCENE-01` | **Relies on** it. A scene saved by the builder is a scene file; a designed element is saved as its recipe. |
| `C-LABEL-01` | **Keeps** it. An object is named when it is placed and never renamed by an edit, so names are unique and stable across a study. |

## How it is shipped

In the core distribution. The model needs nothing beyond the core; the widget
needs the `widgets` extra (`anywidget`).
