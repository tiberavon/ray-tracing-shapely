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
numbers in the scene unit, the millimetre, as everywhere in the core. On a
wire a quantity is a `Measure`, a float that knows its unit, and the input it
reaches reads it in its own: degrees wired into radians are converted.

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

- **`assemble`** takes `ray_density`, or `rays`: about how many rays the sources launch, the density found for it (a beam that
  spreads launches as many more as the density squared). `trace_seconds` judges a trace by a pilot of its own rays, as the
  graph runner does for one whose `max_rays` alone is over its limit.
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
- **`flow_lines`** (`blocks/flow_lines.py`) draws the light of a part of the scene as a field: its vectors **J**
  (`measured_field.track_length` on the trace's rays) and its flow lines, with equal power between neighbours. The lines
  are places of equal summed net power at stations along an axis, not steps along **J**, so noise does not add up along them.
- **`which_way`** (`blocks/which_way.py`) sorts the light that meets a detector, or all the light, by what it met on its way
  (glass and face, mirror, total reflection), from the rays' lineage and their hit records, which the `trace` block keeps.
- **`seems_from`** (`blocks/seems_from.py`) tells where the light seems to come from, seen from along an axis: each ray that
  passes there is carried straight back to the lamp. `kohler_view.apparent_origins` is its 2D original, with a trace of its own.
- **In milliwatts.** A `FlatLamp` or `RoundLamp` has a `power`. Where each light of a scene has one, a reading tells its `mW`
  (its share of their sum), `flow_lines` too, and the 3D trace takes the sum as its power.
- **`physical_reading`** makes the 2D reading an irradiance for an
  **extruded** scene: power per metre of extrusion over the detector's
  length, so the height cancels. A **revolved** reading needs
  `RevolvedProjection`, a stub (`C-EYE-03`), so the block refuses it.
- **`hazard_weighted`** weighs an irradiance by a hazard's function over the
  rayfile's spectrum (`weighted_fraction`).
- **`classify_iec62471`** runs the IEC 62471 classification state machine
  and gives its run (`C-EYE-09`): the group, the run's folder, and each
  comparison as the run recorded it. Every hazard is a `Declared` input, a
  value or "not applicable", never left out. Blue light is one port, a
  radiance or an irradiance by α, with `blue_light_100mrad` for Exempt's
  field. `classify_iec60825_1` (`blocks/eye_safety.py`) does the same for a
  laser. No block compares a value with a limit itself.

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

**The cost of a moulded optic, factor by factor** (`blocks/moulding_cost.py`,
`C-MFG-21`), Mäkinen's model one block per factor:

    cooling_time -> cycle_time --+--> moulding_cost -> coating_cost
    (or cooling_fem)             |
    cost_inputs -----------------+--> tooling_cost, part_cost -> module_cost
                                 +--> capacity, drying, cost_sensitivity, cost_band
    yield_from_samples -> yield_cost            cavity_choice

- A time is a `TIME_BAND` (s) and a cost taken from it an `EURO_BAND` (€ per
  piece), at the band's two ends. The cost inputs travel as `COST_INPUTS`,
  each value with its source and mark; a value given with none is refused.
- `cost_inputs` is declared by hand: one of its inputs is named `yield`.

**What is placed takes the axis itself** (`blocks/standing.py`): a light, a
detector, a flat mirror, and any designed element with places have the inputs
`axis`, `along`, `from_element`, `from_place`, `off_axis` and `turn`; a line has
`width` too, and an element `place`. So a thing on an axis is one node.

- A primitive takes an axis **or** its own points, never both or neither. A
  block says so in its catalogue entry as `either`: the ways to give one thing,
  of which one is required. `Block.needed(given)` is what is still missing.
- `layer_on` lays a glass, or a liquid, on a flat face of a glass already placed, named as `places_of` names it: a sample on
  a refractometer's prism.
- `turn` turns it from the axis, counter-clockwise: `180 deg` for a detector
  facing the other way, 25° for a light that comes in aslant.
- A designed element given no axis stays where its own inputs put it.
- A `RoundDetector`'s or a `RoundLamp`'s `center` goes on the axis, as a `PointSource`'s
  `position`.

**One thing has one name.** A block may call an input otherwise than its constructor does (`library.SAID`, `SAID_IN`):
`half_angle_deg` for every acceptance half-angle, a `Trumpet`'s `target_width`, a mirror's `axis_direction`, since elsewhere
an axis is a wire. The old name is read still (`Block.old_names`): by the block, and in a graph, which is put right as it is
checked. The scene entry keeps the constructor's names.

**A glass's curves are listed** (`blocks/curve_points.py`): `curve_points` gives each curve's points that a `SculptedGlass`
edit can move, by face and index, where each is and which way is out, and numbers them on a picture.

**A lens brick** (`blocks/lens_bricks.py`): `brick` makes one fragment of the core's catalogue of lens bricks
(`optical_elements/imaging/bricks.py`) from its kind and its arguments as one JSON object, and gives the brick, the
brick as a lens of its own (none for a surface rule) and its checks. A brick whose checks do not all hold is refused.
The wire type `lens_part` takes a brick or a lens record, the parts the bridge's `join_lens` joins.
Two blocks generate lenses of surface rules (`optical_elements/imaging/rule_lenses.py`): `rule_lens` makes one layout
(each element two rules, C or A, and the stop where it sits) from its distances and indices, scaled to the focal
length, each surface's rule checked by its Seidel sums; `rule_lens_search` optimises layouts by their distances and
indices only and ranks them, the best as a lens (`C-IMG-59`).

**A matrix sheet** (`blocks/matrix_sheets.py`): `matrix_sheet` takes a system as numbers (powers or curvatures,
spaces, indices, object, stop), so it needs no scene, and gives the sheet of `analysis/matrix_sheet.py` as a picture,
with its steps, their product and its reading (`C-IMG-60`). An agent reaches it through `block_run`, not a tool of its
own (`KD12`); `block_value` writes a kept picture as its SVG, a file the agent or a browser can open.

**Cardinal points** (`blocks/cardinal_points.py`): `cardinal_points` takes a lens as numbers (curvatures or radii,
thicknesses, the indices in front, between and behind) and gives its six cardinal points, each from the first surface,
with their reading, and the lens drawn with them (`C-IMG-61`). An agent reaches it through `block_run`.

**A claim is a block** (`blocks/claims.py`): `check_against` checks a value against its reference by a test (within a
tolerance, an amount or a share of the reference; beyond it; below or above the reference, which may be wired) and
gives the claim, its difference and whether it holds; a failing claim is reported, not raised, so a graph's claims
are its nodes' outputs (`C-IMG-56`). Three blocks bring a claim's number out of another block's output: `value_at`
(the number at a dotted path, or the largest magnitude or sum of what is there), `combine_numbers` (two numbers made
one) and `table_difference` (a table against a printed one, a printed entry read to its own last digit).
`checked_table` lists a run graph's claims in the document's order: a notebook rebuilt as a graph gives its Checked
table so (`C-IMG-58`).

**A groove is milled into a glass** (`blocks/glass_working.py`): `mill_groove` takes a designed glass's entry, before it is
placed, and gives a `MilledGlass` entry (`optical_elements/glass_working`): the face by its label, the groove's `width` and
`depth` in mm, its `offset` along the face, its `finish`; a milled glass given again gets one groove more. A placed entry is
refused: mill it where it was built, then place it. `glass_tolerance_cost` prices a glass part's tolerances, each a factor on its
base cost (`optical_elements/glass_working/tolerance_cost.py`, Williamson's table): thickness and diameter in µm, wedge in
arcmin, power and irregularity in fringes, scratch-dig, the material by the table's row, Willey and Durham's or Nelson's
column; with a yield, the cost per good part. `edge_chip` gives the load that chips a glass edge per mm of distance from
it and how far a given load's chip reaches (`edge_chipping.py`, Suratwala's edge toughness): a material from the book's
table or a toughness with its source, the edge's angle, a chamfer. `prism_tolerance_cost` prices the refractometer
prism's tolerance set and gives what holds and verifies each entry (`prism_tolerances.py`); `polishing_time` gives the hours
to polish a glass's faces per part, by Preston's equation and the last grit (`polishing_time.py`). The Optiland bridge adds `catalogue_index`: a catalogue glass's index at a
wavelength, for a prism's `n_prism`.

**Where an axis crosses a surface** (`blocks/crossing.py`): `axis_crossing` gives how far along the axis
(`along`, from the axis's own point), the point and the normal where the axis crosses a surface of the elements
wired to it (or of a scene). Its `surface` names which: a glass's face by the element's place on it (`lens: front`,
`lens: back`, `prism: measuring surface`), another object by its name. Without it, the first after the axis's
point. The block offers that list to the canvas (`Block.choices`): the editor works it out for the selected node
from its other inputs, again at each change of what it stands on (an element added, moved or reshaped, the axis
moved), and the form gives a list to pick from. A name no longer crossed stays chosen and is marked.

**A pair of plates is one block** (`blocks/pairs.py`): `KohlerPlatePair` and
`PeriodicKohlerPlatePair` make both plates from one set of numbers, so they fit,
and move the second by `shift` across the light and `apart` along it. The
catalogue lists them as functions, since each makes two elements; the layout
keeps them with the optics.

**An element tells what it works out** (`blocks/worked_out.py`): `worked_out`
takes its entry and gives the numbers its constructor found from those it was
given, with their units and as a table. `ROWS` lists them by element; nothing
is traced. A placement's scale is counted in the lengths. `length_of`,
`angle_of` and `number_of` give one of them by name, times a factor, as a typed
output to wire on, so what depends on it follows the element.

**One input is tried at many values** (`blocks/sweep.py`): `sweep` is told an
input (`change`, as `node.input`), a first and a last value, and what to watch,
wired: a reading or a number. At each value everything after that input is
worked out again, so what stands on a changed element follows it. It gives the
best of the values tried, each result, and a plot. A value that fails is left
out, with its reason. It warns when the best is at an end, or nothing changes.

- A block that works others out again says so (`Block.reruns`), and is given
  `again`, a function of the changed value, with its inputs. The graph's
  compiler writes it (`graph`); a call by hand gives it to `call_block`.
- The values' type, `amount` (a number, or text with a unit), is checked as the
  changed input's own when the graph is.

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
| `blocks/types.py` | The vocabulary. Scalars; `Quantity(unit)`; `Choice`; `Position` and `Direction`; `Optional_`, `ListOf` and `Declared` (a quantity or "not applicable", never absent); `SceneEntry`, `SceneEntries`, `Scene`, `Rayfile`, `RayfileSlice`, `Profile`, `Trace`, `DetectorReading`, `Classification`, `LaserClassification`, `PartEstimate`, `Delivered`, `CostOfLight`, `CostInputs`, `TimeBand`, `EuroBand`, `FarFieldTally`, `GlassVertex`, `Axis`, `Picture`; `JSON` for what is not typed yet, shown as such. Each type has `parse`, `format`, `accepts` (the wire rule), and `describe` / `from_description`. Closed in the core; a satellite adds a type with `register_type`. |
| `blocks/explanations.py` | What each constructor's block and each of its inputs is, in plain words, where the constructor's own text is missing or not enough. |
| `blocks/registry.py` | `@block` (declare a function), `Block` and `Port`, `run_block` (JSON in and out), `call_block` (live; `wired` for other blocks' live outputs, taken as they are, which a compiled graph uses), `catalogue()` (every block as JSON), `wire_accepts`. `Block.choices`: for an input, a function of the live inputs giving the values the canvas offers for it. A satellite's blocks come by its entry point in the group `ray_tracing_shapely.blocks` (`ENTRY_POINTS`): a module imported once, when the registry is first read, and left out with a warning if it cannot be. |
| `blocks/chain.py` | The example chain's blocks: `slice_rayfile`, `source_from_slice`, `assemble`, `trace`, `detector_reading`, `physical_reading`, `hazard_weighted`, `classify_iec62471`. |
| `blocks/eye_safety.py` | Eye safety beside the chain: the measurements `apparent_source` and `hazard_weighted_radiance`, and `classify_iec60825_1`, which runs the laser classification flow. `chain.flow_run_summary` reads a classification run's comparisons. |
| `blocks/evenness.py` | `evenness`: a detector's length cut into equal parts and their light compared, as numbers and a picture. |
| `blocks/economics.py` | The blocks from a design to its tolerances and its cost: `tolerance_sensitivity`, `part_estimate`, `cost_of_light`, `beam_metrics`. |
| `blocks/moulding_cost.py` | The cost of a moulded optic factor by factor (`C-MFG-21`): `cooling_time` (a plate, a box or a cylinder), `cooling_fem` (a section by finite elements, with a share of the volume left hot and a contact at the wall, `C-MFG-22`), `cycle_time`, `cost_inputs`, `tooling_cost`, `moulding_cost`, `coating_cost`, `part_cost`, `capacity`, `drying`, `yield_from_samples`, `yield_cost`, `cavity_choice`, `cost_sensitivity`, `cost_band`, `module_cost`; `band_of` (a time band by hand). |
| `blocks/led_library.py` | `find_led`: the LEDs of a library that match (text, trust, unit, largest apparent source, widest light), each in a few fields; `open_led`: one LED's processed rays as a rayfile, with its description (`C-SOURCE-07`). |
| `blocks/nonimaging_bricks.py` | `face_brick`: a face of a nonimaging optic with the property it guarantees, its checks holding; `tir_cup_faces`: the TIR cup's faces from its free proportions; `join_faces`: faces joined into one glass on an axis (`C-LIGHT-13`). |
| `blocks/lens_bricks.py` | `brick`: a lens fragment with the property it guarantees, its checks holding (`C-IMG-50`); `rule_lens`, `rule_lens_search`: lenses of surface rules, one layout or a ranked search (`C-IMG-59`). |
| `blocks/matrix_sheets.py` | `matrix_sheet`: a first-order system, given as numbers, drawn with a 2 × 2 matrix per gap and power, their product and its reading (`C-IMG-60`). |
| `blocks/cardinal_points.py` | `cardinal_points`: a centred lens's focal, principal and nodal points from its surfaces, with any medium on each side, and the lens drawn with them (`C-IMG-61`). |
| `blocks/claims.py` | `check_against`: a value checked against its reference by a test, the claim reported and never raised; `value_at`, `combine_numbers`, `table_difference`: its number out of another block's output; `checked_table`: a graph's Checked table (`C-IMG-56`, `C-IMG-58`). |
| `blocks/pairs.py` | `KohlerPlatePair`, `PeriodicKohlerPlatePair`. |
| `blocks/placing.py` | `axis`, `axis_at`, `on_axis`, `across_axis`, `fold`, `split`, `places_of`, `layer_on`; `array_of`, `list_of`. |
| `blocks/crossing.py` | `axis_crossing`: where an axis crosses a chosen surface; `crossings`, `surfaces_of` (the choices offered). |
| `blocks/curve_points.py` | `curve_points`: the points of a glass's curves, by face and index, as numbers and a numbered picture. |
| `blocks/standing.py` | The inputs that stand a constructor's element on an axis: `ports` (which a block gets), `stand` (a primitive's points), `set_down` (a designed element's entry). |
| `blocks/probes.py` | `probes`: the light along an axis, forward and back, how wide, and its étendue, as numbers and pictures. |
| `blocks/worked_out.py` | `worked_out`: an element's own numbers, and `ROWS`, the list of them. |
| `blocks/flow_lines.py` | `flow_lines`: the light as a field, its vectors and its flow lines, as numbers and a picture. |
| `blocks/seems_from.py` | `seems_from`: where the light seems to come from, as numbers and a picture. |
| `blocks/which_way.py` | `which_way`: the light sorted by what it met, as shares and a picture for each way. |
| `blocks/sweep.py` | `sweep`: one input tried at many values, plotted, and the best of them. |
| `blocks/view.py` | `scene_view`: a scene and some of its rays as a picture. |
| `blocks/agentic.py` | The six construction tools, the store of kept values and of the calls that made them; `graph_of_values`; `register()`. |
| `blocks/formula.py` | A formula an input is given as, checked before the parser (which runs what it reads) has it: `check_formula`, its names and signs; `check_glass`, that a GRIN glass has an index, a slope and an absorption all over. |
| `blocks/ways.py` | The constructors whose block takes another way of giving its points (`SphericalLens`: ends, radii, thickness; `PeriodicKohlerLens`: a half-angle; a dish's second stage: its receiver's width), and `points_of`, which works the points out. |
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
| `C-MFG-21` | **Owns** it. The moulding cost blocks give the cost model's numbers factor by factor: a time a band, a cost at its two ends, every input sourced. |
| `C-MFG-22` | **Shares** it with `manufacturability`: `cooling_time` with a box or a cylinder, and `cooling_fem`, are the series and the finite elements that contract checks against each other. |
| `C-SOURCE-07` | **Shares** it with `nonimaging_design`: `find_led` and `open_led` read the library; `open_led` refuses a count the LED has not. |
| `C-LIGHT-13` | **Shares** it with `nonimaging_design`: the `face_brick` block and the `nonimaging_face` type carry a face only when its checks hold. |
| `C-IMG-50` | **Shares** it with `imaging_algebra`: the `brick` block and the `lens_brick` type carry a brick only when its checks hold. |
| `C-IMG-54` | **Shares** it with `imaging_algebra`: the `lens_part` type takes a brick or a lens record, the parts a join takes. |
| `C-IMG-56` | **Owns** it. A claim is a block: `check_against` reports a value against its reference by a test (within, beyond, below, above), a failing claim reported and not raised; `value_at`, `combine_numbers` and `table_difference` bring its number out of another output. |
| `C-IMG-58` | **Owns** it. A notebook's claims as a graph: its Checked table the claim nodes' outputs in the document's order, each verdict the notebook's for the claims it rebuilds. |
| `C-IMG-59` | **Shares** it with `imaging_algebra`: the `rule_lens` and `rule_lens_search` blocks make lenses whose every curvature follows its rule, and search them by distances and indices only. |
| `C-IMG-60` | **Shares** it with `imaging_algebra`: the `matrix_sheet` block draws a layout's matrices and returns every number it drew. |
| `C-IMG-61` | **Shares** it with `imaging_algebra`: the `cardinal_points` block gives a lens's six cardinal points and its picture. |
| `C-EYE-09` | **Owns** it. Eye safety in a graph is a classification flow's run: the classification blocks run the flows, every hazard is stated, and the measurement blocks give no verdict. |

## How it is shipped

In the core distribution. Quantities need the `radiometry` extra. The core
never imports this package.
