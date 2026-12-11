# `blocks`

Calls with typed inputs and outputs, and the vocabulary of what passes between
them.

A design can be built as a chain of calls: a rayfile, a collimator, a trace, a
reading, a classification. A graph editor draws such a chain as blocks joined
by wires; an agent builds it with tools. Both need the same thing: each call's
inputs and outputs, with a type that says whether one may feed another. An
annotation does not say enough. It says `float` where a wire needs a length
in millimetres, and `Point` where it needs a position or a direction. So
blocks are **declared**: a function is registered with its ports' types, and
stays the same function, to call from a notebook as before.

**A value type has two forms.**
- **JSON**, which a graph document, an agent's call or a flow's answer holds. A
  quantity is text with its unit (`"7 mm"`), a scene is a scene file or its
  path.
- **Live**, which the function receives in the kernel. A quantity is a float in
  the type's unit, a scene a `Scene`.

A block is run from the JSON form, every input parsed and checked at the
boundary (`KA9`). A bare number where a quantity is expected is refused,
since it says nothing of its unit (`KC4`). A quantity is checked as the
eye-safety layer checks one (`parse_radiometric_quantity`): its
dimensionality, then its kind, its base units with radian and steradian
kept. pint counts those two dimensionless, so dimensionality alone would let
a radiance pass where an irradiance is wanted, or a bare number pass as an
angle. Wires are matched by kind too. Scene coordinates stay plain
numbers in the scene unit, the millimetre, as everywhere in the core.

**The constructors are blocks too.** A constructor needs a live scene, so its
block gives the element's scene entry instead (`C-SCENE-01`): a designed
element's recipe and arguments, a primitive's `serialize()` dict. The element
is built once in a scratch scene, so a value its constructor refuses is
refused by the block, with the constructor's reason.
- A designed element's arguments are typed by rules written out in
  `blocks/library.py`, overridable per argument (`RECIPE_ARGUMENTS`) or per
  class. `test_blocks.py` lists the arguments left untyped and those typed a
  length: a new element's fails there until it is looked at.
- An element built on another (`base`) takes that element's block's output.
- A primitive's are its `property_schema`.

**The example chain is blocks too** (`blocks/chain.py`), each an ordinary
function as well:

    slice_rayfile -> source_from_slice --+
    (a constructor block) ---------------+-> assemble -> trace -> detector_reading
                                                                     |
              classify_iec62471 <- hazard_weighted <- physical_reading

- **`trace`** reads every named detector when it traces. Saved, its JSON form
  is the run's folder, which holds a run bundle (`P-RUN-BUNDLE`) with
  `scene.json` and `readings.json`, and reads back to the same readings.
  Unsaved, it is live only, and a JSON boundary refuses it with the reason.
- **`detector_reading`** may name a second detector as its `entrance`, across an
  optic's opening: it then tells how much of all the light came in there, and
  how much of that arrives.
- **`evenness`** (`blocks/evenness.py`) tells how even the light is along one
  detector of a trace: the darkest of its equal parts over the brightest. It
  needs the trace's rays, so a trace read back from its folder is refused.
- **`probes`** (`blocks/probes.py`) tells what happens to the light along an axis:
  how much crosses each of a row of lines, forward and back, and between which
  edges, and its étendue there. It reads the trace's rays and adds nothing to the scene. It follows the
  light that crosses the first line, by the rays' lineage.
- **`physical_reading`** makes the 2D reading an irradiance for an
  **extruded** scene: power per metre of extrusion over the detector's
  length, so the height cancels. A **revolved** reading needs
  `RevolvedProjection`, a stub (`C-EYE-03`), so the block refuses it.
- **`hazard_weighted`** weighs an irradiance by a hazard's function over the
  rayfile's spectrum (`weighted_fraction`).
- **`classify_iec62471`** checks each value's kind as the intake flow does
  (`checked_hazard_value`). Blue light is two ports, a radiance and an
  irradiance, one for each side of α = 0.011 rad.

**Every block and every input is explained in the catalogue.** A designed
element's input takes its text from the constructor's docstring, as the scene
builder shows it; a primitive's from its property schema. Where those do not say
enough (which way a detector faces, what a radius's sign means),
`blocks/explanations.py` does.

**A block warns of a result that is probably a mistake** (`BlockWarning`), and
still gives it. `detector_reading` warns that no light reached the detector,
that most of it came from the back, or that the reading is of under 100 rays;
`trace`, that no source gave light, or that `max_rays` stopped it. Called in
Python it is Python's own warning; `block_run` puts it in its reply, and a graph
on its node.

**A design's tolerances and its cost are blocks too** (`blocks/economics.py`):

    assemble -> tolerance_sensitivity
    assemble -> part_estimate --+-> cost_of_light
    a delivered power ----------+
    a far-field tally ----------> beam_metrics

- Their lengths are millimetres, so a part is the size it is drawn and no
  scale is asked for. How its section becomes a solid is the element's own
  declaration, or the block's axis (or length): never guessed.
- **`tolerance_sensitivity`** re-traces the part once or twice per tolerance
  and gives the worst one. A named detector's front is the receiver.
- **`cost_of_light`** takes a delivered power in watts, as a 3D trace gives it
  (`C-ECON-02`). A 2D detector's reading is refused: its power is brightness.
- **`beam_metrics`** reads a far-field tally saved by a 3D trace (`C-FAR-01`).

**What is placed takes the axis itself** (`blocks/standing.py`): a light, a
detector, a flat mirror, and any designed element with places have the inputs
`axis`, `along`, `from_element`, `from_place`, `off_axis` and `turn`; a line has
`width` too, and an element `place`. So a thing on an axis is one node.

- A primitive takes an axis **or** its own points, never both or neither. A
  block says so in its catalogue entry as `either`: the ways to give one thing,
  of which one is required. `Block.needed(given)` is what is still missing.
- `turn` turns it from the axis, counter-clockwise: `180 deg` for a detector
  facing the other way, 25° for a light that comes in aslant.
- A designed element given no axis stays where its own inputs put it.

**A pair of plates is one block** (`blocks/pairs.py`): `KohlerPlatePair` and
`PeriodicKohlerPlatePair` make both plates from one set of numbers, so they fit,
and move the second by `shift` across the light and `apart` along it. The
catalogue lists them as functions, since each makes two elements; the layout
keeps them with the optics.

**An element tells what it works out** (`blocks/worked_out.py`): `worked_out`
takes its entry and gives the numbers its constructor found from those it was
given, with their units and as a table. `ROWS` lists them by element; nothing
is traced. A placement's scale is counted in the lengths.

**The placing blocks** (`blocks/placing.py`) make axes, and the lines that
several things share:

    axis --+--> on_axis      -> the entry of a designed element, set down on it
           +--> across_axis  -> p1, p2: the ends of a line square across it
           +--> fold         -> a mirror on it, and the axis it turns the light along
           +--> split        -> a beam splitter on it, and the two axes after it

- A distance is along the axis, from its own point or from a place of an
  element already placed: a lens's `focus`, a concentrator's `opening`. An
  element declares its places (`places()`, `optical_elements/places.py`);
  those that do are the prisms, `SingletLens`, the collimators, the concentrators of mirrors and the luminaires. One that
  does not is refused by name. `places_of` lists an entry's.
- The axis points the way the light goes. `on_axis` turns an element to take
  its light along it (a placement in the entry); a detector across it counts,
  and a beam shines, along it, or `against` it.
- `axis_at` is the axis through a place, the way the light goes there.
- `fold`'s new axis starts at its mirror, and remembers the axis it goes on from
  (`after`), so a folded path is drawn as one line with corners. A distance from
  a place of an element before the mirror is not carried round the corner: give
  what is left of it, along the new axis.
- `split` is `fold` with a `BeamSplitter`: its axes are `through` and `turned`.
  With one in the scene, `assemble` sets `min_brightness_exp` to 6 unless told:
  by default a ray under 0.01 is dropped, and a dense beam's would all be.
- `assemble` takes the axes to draw in the scene, and the lines across them:
  `across_axis` gives its `line`, drawn faintly with a dot where it crosses the
  axis, the point its distance is measured to. Neither changes the trace.
- **Several elements go by one wire:** `array_of` repeats an element, or a
  group, round a point or in a row, and `list_of` groups elements. Their
  output is a list of scene entries; `assemble` takes such lists among its
  entries (the type `scene_entries`), so the compiler converts nothing.

**A scene is seen by a block too** (`blocks/view.py`): `scene_view` takes a
scene, and its trace if there is one, and gives a `picture` (SVG text): the
objects, and some of the rays, each whole. It draws from a copy. On the graph
canvas its node shows the picture; in a notebook a `Picture` shows itself.

**An agent builds with six tools** (`blocks/agentic.py`), the same for every
block, as the flows' ten are for every flow. One tool per block would add a
tool with every recipe, which `KD12` argues against.
- `block_list`, `block_describe`, `block_run`, `block_value`, `block_values`
  and `block_graph`.
- `block_run` keeps each output in the kernel under a handle (`"v3"`) and
  answers with the value, or a summary when it is long. An input given as
  `{"ref": "v3"}`, alone or in a list, is that value, checked by the wire rule.
  So a 600-ray source never travels through the agent, and an unsaved trace
  still feeds the next block.
- The store is the blocks' own. The named contexts are never switched.
- The store records each call: the block, its inputs as given (handles
  included) and the handles of its outputs. So the agent's work reads back
  as a graph (`KA10`): `block_graph` writes it as a graph document (`graph`),
  a call a node, a handle a wire, the rest literals; with handles given, only
  those values and the calls they were made from. The person opens it on the
  graph canvas, or compiles it to the notebook that reruns the same calls.
  There is no tool to add a node or a wire: `block_run` is how an agent builds.
- `register()` adds the six tools to the three lists (`C-AGENT-02`), called
  explicitly, never at import.

A quantity's JSON form is the shortest text that reads back as the same
float, so a chain run through JSON gives the numbers a chain run live does.

## Concepts this component realises

| Concept | How |
|---|---|
| `KA9` | Every input is parsed and checked where it enters, as JSON. |
| `KC2` | A designed element's block takes its requirements, never its outline. |
| `KC4` | A physical magnitude crosses the boundary as a quantity with its unit. |
| `KA3` | A block's inputs and outputs, at the boundary, are plain JSON. |

## Modules

| File | What it holds |
|---|---|
| `blocks/types.py` | The vocabulary. Scalars; `Quantity(unit)`; `Choice`; `Position` and `Direction`; `Optional_` and `ListOf`; `SceneEntry`, `SceneEntries`, `Scene`, `Rayfile`, `RayfileSlice`, `Profile`, `Trace`, `DetectorReading`, `Classification`, `PartEstimate`, `Delivered`, `CostOfLight`, `FarFieldTally`, `GlassVertex`, `Axis`, `Picture`; `JSON` for what is not typed yet, shown as such. Each type has `parse`, `format`, `accepts` (the wire rule), and `describe` / `from_description`. Closed in the core; a satellite adds a type with `register_type`. |
| `blocks/explanations.py` | What each constructor's block and each of its inputs is, in plain words, where the constructor's own text is missing or not enough. |
| `blocks/registry.py` | `@block` (declare a function), `Block` and `Port`, `run_block` (JSON in and out), `call_block` (live; `wired` for other blocks' live outputs, taken as they are, which a compiled graph uses), `catalogue()` (every block as JSON), `wire_accepts`. A satellite's blocks come by its entry point in the group `ray_tracing_shapely.blocks` (`ENTRY_POINTS`): a module imported once, when the registry is first read, and left out with a warning if it cannot be. |
| `blocks/chain.py` | The example chain's blocks: `slice_rayfile`, `source_from_slice`, `assemble`, `trace`, `detector_reading`, `physical_reading`, `hazard_weighted`, `classify_iec62471`. |
| `blocks/evenness.py` | `evenness`: a detector's length cut into equal parts and their light compared, as numbers and a picture. |
| `blocks/economics.py` | The blocks from a design to its tolerances and its cost: `tolerance_sensitivity`, `part_estimate`, `cost_of_light`, `beam_metrics`. |
| `blocks/pairs.py` | `KohlerPlatePair`, `PeriodicKohlerPlatePair`. |
| `blocks/placing.py` | `axis`, `axis_at`, `on_axis`, `across_axis`, `fold`, `split`, `places_of`; `array_of`, `list_of`. |
| `blocks/standing.py` | The inputs that stand a constructor's element on an axis: `ports` (which a block gets), `stand` (a primitive's points), `set_down` (a designed element's entry). |
| `blocks/probes.py` | `probes`: the light along an axis, forward and back, how wide, and its étendue, as numbers and pictures. |
| `blocks/worked_out.py` | `worked_out`: an element's own numbers, and `ROWS`, the list of them. |
| `blocks/view.py` | `scene_view`: a scene and some of its rays as a picture. |
| `blocks/agentic.py` | The six construction tools, the store of kept values and of the calls that made them; `graph_of_values`; `register()`. |
| `blocks/library.py` | The constructor blocks, generated from the recipe registry and the primitives' schemas, with the argument rules as a table. A recipe registered later by a satellite becomes a block too. |

## What it needs from elsewhere

- `analysis.scene_file`: the recipe and primitive registries, `recipe_parameters`, building an entry.
- Each scene object's `property_schema`.
- `optical_elements.units`: quantity parsing (`P-QUANTITY-PARSING`), so the `radiometry` extra.
- The chain: `RayfileSlice.scene_entry`, `scene_file.assemble`, `parameter_study.read_detector`
  (its `DetectorReading`), `run_registry.persist_run_artifacts`, `PhysicalScene`,
  `eye_safety.weighted_fraction`, `iec62471.classify_measurement` and the intake flow's
  `checked_hazard_value`.
- `optical_elements.symmetry.SymmetryAxis`, `optical_elements.placement` and
  `optical_elements.places`, for the placing blocks.
- `builder.editor.SceneEditor`, which draws `scene_view`'s picture.

## Promises this component makes and relies on

| Contract | Role |
|---|---|
| `C-SCENE-01` | **Relies on** it. A constructor block's output is a scene entry, which builds back to the same element. |
| `C-AGENT-02` | **Relies on** it. The six tools join the three lists through `register_tool`. |
| `C-UNITS-01` | **Relies on** it. `physical_reading` takes the symmetry, and makes only `extrude` physical. |
| `C-EYE-03` | **Relies on** it. A revolved reading is refused until `RevolvedProjection` exists. |
| `C-UNITS-02` | **Relies on** it. A quantity's JSON form is the unit-bearing text that contract fixes. |

## How it is shipped

In the core distribution. Quantities need the `radiometry` extra. The core
never imports this package.
