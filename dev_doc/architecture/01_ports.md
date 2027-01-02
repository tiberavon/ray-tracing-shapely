# Port register

A **port** is something one component makes that another component uses.
Every place two parts of the program meet is a port, and every port is
listed here, with who makes it, who uses it, and which promises apply.

## The five kinds

Ports come in five kinds, and the kind tells you what it looks like:

| Kind | What it is | Example |
|---|---|---|
| **in-memory type** | A structure that exists while the program runs — a record, a list, an object. | A ray segment, with its endpoints and brightness. |
| **persisted artefact** | A file or folder written to disk, meant to be read back later, possibly by a different program. | A saved run's folder. |
| **extension point** | A set of questions a component asks, which anything that answers them can plug into. | The three questions the engine asks every optical object. |
| **convention** | An agreement with no code enforcing it — a promise about how things are named or spelled. | Object names stay the same across runs. |
| **live kernel state** | A place in the running notebook where live objects are kept for tools to find. | The context an AI assistant's tools read from. |

## Register

The **Concept** column names the reasoning behind the port's shape. The
**Promises** column names the contracts that state what must hold at it.

| Port | Kind | What it is | Made by | Used by | Concept | Promises |
|---|---|---|---|---|---|---|
| `P-SCENE-PROTOCOL` | extension point | The three questions the engine asks every optical object: get ready; does this ray hit you; it hit you, what happens. | `core_simulator` | every object in `core_scene_objects` | `KC1` | `C-CORE-01`, `C-CORE-02` |
| `P-RAY-LINEAGE` | in-memory type | Ray segments, the list of them, and the parent/child tree over them. | `core_simulator` | `analysis_lineage`, `analysis_signature`, `analysis_bidirectional`, `svg_renderer`, `agentic_layer` | `KB1`, `KB4` | `C-LINEAGE-01`, `C-HIT-01`, `C-CORE-03` |
| `P-SCENE-NAMES` | convention | Every object's `.name`, and the promise that it means the same thing in every run you compare. | `core_scene_objects` | `analysis_signature`, `analysis_run_registry`, `analysis_bidirectional`, `agentic_layer` | `KA1` | `C-LABEL-01` |
| `P-ROLE-MECHANISM` | in-memory type | The two word lists: what a surface is for, and what light does there. | `core_labelling` | `nonimaging_design`, `analysis_signature`, `optiland_scene_bridge` | `KA1` | `C-LABEL-02`, `C-VOCAB-01` |
| `P-HIT-RECORD` | in-memory type | A detector's record of each counted crossing: which ray, where, how bright, at what angle. | `core_scene_objects` | `analysis_lineage`, `analysis_bidirectional`, `agentic_layer`, `optical_elements_physics` | `KB4` | `C-DET-01`, `C-HIT-01`, `C-CORE-02` |
| `P-BEAM-CTOR` | in-memory type | The settings that build a beam — in particular its spread angle. | `core_scene_objects` | whoever builds a scene | — | `C-BEAM-01` |
| `P-SIGNATURE` | in-memory type | A route through the optic, reduced to a list of *(surface, edge, what happened)*. | `analysis_signature` | `analysis_run_registry`, `analysis_bidirectional`, `agentic_layer` | `KB3` | `C-SIG-01` |
| `P-SIGNATURE-SPECTRUM` | persisted artefact | The saved table of every route in a run and the energy each carried. | `analysis_signature` | `analysis_run_registry` | `KB3` | `C-SIG-02` |
| `P-RUN-BUNDLE` | persisted artefact | A saved run's folder: settings, every segment as a database, the headline numbers, and the manifest line. | `analysis_run_registry` | `analysis_run_registry`, `agentic_layer`, future models trained on many runs | `KB8`, `KC3` | `C-RUN-01`, `C-RUN-02`, `C-CONV-01`, `C-LABEL-01`, `C-IMG-49` |
| `P-SCENE-FILE` | persisted artefact | A whole 2D scene as a file: its settings, then every object in order, a primitive as its own serialized form, a designed element as the constructor and arguments that build it, a part of one as a reference to it. | `analysis_run_registry` (`save_scene`) | `analysis_run_registry` (`load_scene`), whoever opens a scene again | `KC2`, `KD3` | `C-SCENE-01`, `C-LABEL-01` |
| `P-PROFILE` | persisted artefact | A designed element's outline, span by span, with exact normals and roles, ready to become a 3D solid — or read back from one. | `nonimaging_design`; `optiland_scene_bridge`, reading a solid back | `optiland_scene_bridge`, `optiland_sms_plugin`; `nonimaging_design`, rebuilding the element in 2D | `KB7`, `KC2` | `C-PROFILE-01`, `C-BRIDGE-06` to `C-BRIDGE-08`, `C-SOURCE-01` (its `sources`, `P-SOURCE-SPEC`) |
| `P-RAYFILE` | persisted artefact | A measured LED's rays as its supplier ships them (IES TM-25, or Zemax binary): start, direction and flux per ray (W or lm), one spectrum (TM-25), in the LED's own frame. | the LED's supplier; `write_tm25`, `write_zemax_bin` for synthetic files | `nonimaging_design` (`read_rayfile`, `slice_rayfile`, `radiation_pattern`); `optiland_scene_bridge` (`RayfileSource`, `compare_slice_3d`) | `KD5` | `C-SOURCE-02`, `C-SOURCE-03`, `C-SOURCE-04`, `C-SOURCE-05`, `C-SOURCE-06`, `C-SOURCE-08`, `C-SOURCE-09`, `C-PLANE-01` |
| `P-LED-LIBRARY` | persisted artefact | The LEDs a user has brought in from makers: a folder the user chose, `leds.sqlite` at its top, one folder per LED under an 8-character key holding its processed ray files, spectrum, STEP and `source.json`. | `nonimaging_design` (`LedPackageFlow`, `LedLibrary`) | `blocks` (`find_led`, `open_led`), `agentic_layer` (`led_find`, `led_entry`, `led_confirm`) | `KD16` | `C-SOURCE-07` |
| `P-DESIGNED-FACES` | in-memory type | A designed element's optical faces as exact points and normals in the element's own frame — the source at the origin, the axis along it — for building the same element in a different tracer. Not a profile: no roles, no outline, only the faces light meets. | `nonimaging_design` (`TIRCollimator.section_faces`) | `optiland_scene_bridge` (`sequential_collimator`) | `KD5` | — |
| `P-PHYSICAL-SCENE` | in-memory type | A scene that knows its length unit and how brightness becomes power, plus the projection models that turn 2D into 3D quantities. | `optical_elements_physics` | `eye_safety`, `nonimaging_design` | `KC1`, `KC4` | `C-UNITS-01` |
| `P-QUANTITY-PARSING` | in-memory type | The one registry of units, and the two functions that turn text or a value into a checked number-with-unit. | `optical_elements_units` | `optical_elements_physics`, `eye_safety_classification_flow`, `agentic_layer` | `KC4`, `KA9` | `C-UNITS-02` |
| `P-HAZARD-ROUTINES` | in-memory type | The two standards' exposure limits and classification, each returning a limit that says where it came from. | `eye_safety` | `eye_safety_classification_flow`, `agentic_layer` (planned) | `KC5`, `KC6` | `C-EYE-01` to `C-EYE-08` |
| `P-FLOW-RUN` | persisted artefact | One folder per run of a flow: the inputs, every step as an event, the result, and a live picture of the current state; beside the folders, a run log and every run's heartbeat. | `flows` | the dashboard, the run list, whoever reads the record | `KD10`, `KC7` | `C-FLOW-01`, `C-IMG-57`, `C-LIGHT-12` |
| `P-CLASSIFICATION-RUN` | persisted artefact | A `P-FLOW-RUN` of a classification: the result is the classification. | `eye_safety_classification_flow` | the dashboard, whoever reads the record, the classification blocks | `KD10` | `C-EYE-05`, `C-EYE-09` |
| `P-INTAKE-RUN` | persisted artefact | A `P-FLOW-RUN` of a session that gathered the inputs field by field, with a link to the classification it launched. | `eye_safety_classification_flow` | the dashboard | `KD10` | — |
| `P-SLICING-RUN` | persisted artefact | A `P-FLOW-RUN` of a session choosing a rayfile slice's limit on h: the questions and answers as events, the table as the result. | `nonimaging_design` (`RayfileSlicingFlow`) | whoever chooses the limit | `KD10` | `C-SOURCE-03` |
| `P-COMPARISON-RUN` | persisted artefact | A `P-FLOW-RUN` of a comparison from profile files, 2D against 3D ray by ray or a rayfile's slice against its records: the questions and answers as events, its two jobs' handles, the summary as the result, the per-ray table as `rays.json` (`slice.json` for a slice). | `optiland_scene_bridge` (`Compare2D3DFlow`, `SliceCompareFlow`) | whoever checks a 2D design, or a 2D slice, against 3D | `KD10`, `KB7` | `C-BRIDGE-15`, `C-BRIDGE-16` |
| `P-AGENTIC-ENVELOPE` | in-memory type | The answer shape every tool returns: a status, then data or a message. | `agentic_layer` | AI assistants and the programs acting for them | `KA4`, `KA3` | `C-AGENT-01`, `C-AGENT-02`, `C-FLOW-02` |
| `P-KERNEL-CONTEXT` | live kernel state | The store of live objects — scene, segments, lineage, the per-run database — in named contexts, of which the tools read the active one; a saved run loads into one by reference. | `agentic_layer` | every tool that needs a simulation | `KA5`, `KD7` | `C-AGENT-01`, `C-AGENT-04`, `C-AGENT-05` |
| `P-TOOL-REGISTRY` | in-memory type | The list of tools with their names, descriptions and parameters, in a form any assistant framework can read. **New in this register.** | `agentic_layer` | `mcp_server`, any assistant framework | `KA2`, `KA7` | `C-AGENT-02` |
| `P-OPTILAND-PLUGIN` | extension point | A profile's spline span registered with Optiland's sequential engine as the surface type `sms_spline`, found by entry point, differentiable under torch. | `optiland_sms_plugin` | Optiland's sequential engine | `KB7`, `KC2` | `C-PLUGIN-01`, `C-3D-01` |
| `P-NSQ-SCENE` | in-memory type | The 3D surfaces built from a profile, placed and ready for Optiland to trace. | `optiland_scene_bridge` | `optiland_nsq_viewer`, `optiland_nsq_run_registry` | `KB7`, `KC7` | `C-BRIDGE-01` to `C-BRIDGE-05`, `C-BRIDGE-09` to `C-BRIDGE-13`, `C-VIEWER-01` |
| `P-NSQ-RUN-BUNDLE` | persisted artefact | A saved 3D trace: every event as a database row, plus the settings. | `optiland_nsq_run_registry` | anything querying a 3D run | `KB8`, `KA6` | `C-NSQ-RUN-01` to `C-NSQ-RUN-03` |
| `P-LENS-PRESCRIPTION` | type | An imaging lens's record: its surfaces in order (radius, conic, aspheric terms, thickness, medium, mirror, semi-diameter, a paraxial surface, a placement) and its system (stop, aperture, fields, wavelengths, object, positions); a JSON form and the row tuples a book prints. | `imaging_algebra` (`prescription.LensPrescription` and its adapters); `imaging_measures` (`lens_prescription.prescription_of`, any builder's `Optic` read back) | `imaging_algebra` (`operations`), `imaging_measures` (`lens_prescription.optic_of`), `imaging_agentic` (`Lens`, `prescription_of_lens`, `lens_from_prescription`), `imaging_algebra` (`collection`, which writes one per published design) | `KC8` | `C-IMG-04`, `C-IMG-20`, `C-IMG-42`, `C-IMG-43`, `C-IMG-46`, `C-IMG-47`, `C-IMG-54`, `C-IMG-64`, `C-VOCAB-02` |
| `P-LENS-DATABASE` | in-memory type | An imaging lens as thirteen SQL tables (the lens, surfaces, paraxial rays, aberrations, real rays, field metrics, MTF, foci, stress, merit items, tolerances, ghosts, configurations), each filled from its record by an existing function the first time a query names it (the lens table carries the record's citation); read-only, capped queries. | `imaging_measures` (`lens_db.LensDatabase`) | `imaging_agentic` (`query_lens`, `describe_lens_schema`, `lens_stop_shift`, `lens_sensitivity`, `lens_limit`), AI assistants | `KC8`, `KA6` | `C-IMG-48` |
| `P-LENS-COLLECTION` | persisted artefact | A published lens design as a collection entry: its `P-LENS-PRESCRIPTION` with a citation, the lens type, the licence and notices, a credited person, the patents, the origin (source, version, record, revision), the source's approximations, the converter's notes, what the record states and the Optiland check; one JSON line each in a collection folder built on the user's machine, with the refused records and the source's licence files beside them, and a read-only SQLite index to search it. | `imaging_algebra` (`collection.convert`, `build_collection`, `build_index`); `imaging_measures` (`lens_collection.check_collection`) | `imaging_algebra` (`collection.find`, `entry`), `imaging_measures` (`lens_collection.open_entry`, the `lens_from_collection` block, the tools `describe_collection_schema`, `query_collection`, `open_collection_design`), notebooks, AI assistants | `KD15`, `KA6` | `C-IMG-64`, `C-IMG-65`, `C-IMG-66`, `C-IMG-67` |
| `P-LENS-BRICK` | type | A lens fragment with the property it guarantees: its kind and arguments, its surfaces, the property in words and each check of it (quantity, value, target, tolerance), the beam a surface rule was made for, and the brick as a lens of its own. | `imaging_algebra` (`bricks.brick`, sixteen kinds) | `blocks` (the `brick` block), the design steps that join, glass and thicken bricks | `KC9` | `C-IMG-50`, `C-IMG-51`, `C-IMG-52`, `C-IMG-53` |
| `P-NONIMAGING-FACE` | type | A face of a nonimaging optic with the property it guarantees: its kind and arguments, its label, role and mechanism, its points and normals in the canonical frame (F at the origin, the axis along +x), the property in words and each check of it (quantity, value, target, tolerance). | `nonimaging_design` (`nonimaging_bricks.make`, four kinds; `tir_cup_faces`) | `blocks` (`face_brick`, `tir_cup_faces`, `join_faces`; the recipe `FacesGlass`) | `KC10` | `C-LIGHT-13` |
| `P-LENS-MERIT` | type | An optimiser's merit function as stages, each `optimise_lens`'s settings (iterations, distortion weight, field and wavelength weights, method, edges) and a label, run in turn. | `imaging_agentic` (`lens_general.merit_function`) | `imaging_agentic` (`optimise_lens`'s `merit`) | `KC9` | `C-IMG-55` |
| `P-LENS-SPEC` | in-memory type | What an imaging lens must do: its name, focal length, F-number, half-field, wavelengths and primary, total track and image-quality targets. | `imaging_measures` (`lens_design.Specification`) | `imaging_agentic` (the `lens_specification` value type), `starting_points` | `KC2`, `KC9` | `C-IMG-09` |
| `P-LENS` | in-memory type | An imaging lens on a wire: its specification, its Optiland lens and the steps that made it. Its JSON form holds the prescription's rows, the stop, the fields' vignetting, the steps and the construction. | `imaging_agentic` (`lens_blocks.Lens`) | the graph, the lens tools, the 3D blocks | `KA10`, `KC9` | `C-IMG-03`, `C-IMG-18` |
| `P-LENS-SECTION` | in-memory type | An imaging lens drawn in the 2D scene: radii, thicknesses, indices, semi-diameters, stop, conics, aspheric terms, mirrors and their holes, a group's decentre and tilt; built as `SingletLens`es and the stop's two blockers. | `imaging_algebra` (`LensSection`) | `imaging_measures` (`lens_section`), `optiland_scene_bridge` (`to_3d`) | `KB7`, `KC8` | `C-IMG-05`, `C-IMG-08`, `C-IMG-19`, `C-IMG-37` |

## Reading the register

**A port with no concept** is one whose shape needs no explaining: a beam's
settings are a beam's settings.

**A port with no promises** is one no contract covers. `P-INTAKE-RUN`
adds only its link to `P-FLOW-RUN`'s shape. `P-DESIGNED-FACES` is checked only
by its result: the faces are fitted again on the receiving side, and the
fit's own error and the traced beam are asserted in tests, but no contract
states what the faces must satisfy.

**One port is not yet real.** `P-RUN-BUNDLE`'s schema-version field, required by
`C-RUN-01`, is not yet written into the files.

**Every imaging builder writes one record.** `P-LENS-PRESCRIPTION` is the
core's `LensPrescription`. The builders of the bridge stay as they are, and
each `Optic` they make reads back as a record and is rebuilt from it exactly
(`C-IMG-47`). A decentred, zoom or mirror listing also has a core adapter that
makes the record without Optiland. The row tuples are the same record as a
book prints it. `C-VOCAB-02` keeps the words the same across them.

**A lens is asked by SQL.** `P-LENS-DATABASE` holds no number of its own: each
table is the output of a function the bridge already has, read from the lens's
`P-LENS-PRESCRIPTION`, and filled only when a query names it (`C-IMG-48`). A
table it cannot fill for a lens (the paraxial tables of a lens off its axis)
is answered empty, with the reason.

**A brick keeps its promise.** `P-LENS-BRICK` carries the property a fragment guarantees and its
checks, made when it is made by the paraxial trace and the Seidel sums, never by the formula that made it
(`C-IMG-50`). The block passes on only a brick whose checks all hold. Bricks and records join as parts
(the wire type `lens_part` takes either, `C-IMG-54`).

**A merit function is staged.** `P-LENS-MERIT` is a list of stages, each the optimiser's settings; a stage is
added after those before it, and `optimise_lens` runs them in order, one step each (`C-IMG-55`).

**The field-by-field detail** of every port is in `03_alphabet.md`.
