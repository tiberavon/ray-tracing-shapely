# ray-tracing-shapely

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23991020.svg)](https://doi.org/10.5281/zenodo.23991020)

A Python library for the analysis and design of 2D optics, with 3D tracing through a separate bridge to
[Optiland](https://github.com/optiland/optiland). Geometry is handled by
[Shapely](https://shapely.readthedocs.io/). The ray-tracing engine is a translation of the
[Ray Optics Simulation](https://github.com/ricktu288/ray-optics) JavaScript project; the rest was written for this
library.

Each traced ray segment records its parent, its source and what happened at each surface. A run is a ray tree that
can be queried, stored and compared with other runs.

## Contents

- **Ray lineage.** Parent and child links, path signatures, and bidirectional tracing that joins a forward tree from
  the sources to a backward tree from a detector.
- **Nonimaging design**, following Chaves, *Introduction to Nonimaging Optics*:
  - CPC-family concentrators (DTIRC, angle transformer, RXI);
  - the Simultaneous Multiple Surface (SMS) method (RR, RX, XR, XX, RXI) to points, planes or a sampled wavefront,
    with thin-edge lenses and the optical path length adjustment for asymmetric designs;
  - optics for a prescribed intensity or irradiance;
  - aplanatic optics (RX, RR, XR, XX);
  - Köhler integrators: channelled lenses and mirrors, the shell mixer, two-plate channels, periodic lenslet plates
    steered by a shift, a solar Köhler concentrator; per-channel share, crosstalk, and one irradiance map per die
    of a multi-die source (`analysis.per_die`);
  - zoom reflectors with nested sliding sections, and walls computed from the beam's edge rays.
  - light pipes (`optical_elements.light_pipe`): round rods that guide light by total internal reflection,
    built from a centre line of straight runs and bends, a diameter and an optional flare, with a shaped
    tip and entry (flat, dimple, dome, V-notch, cone); each face labelled, so a finish can frost one part.
    Traced in 3D through the Optiland bridge, revolved when straight and swept along the centre line
    when bent.
- **Manufacturability**, following Schaub et al., *Molded Optics*, and Mäkinen's cost model in the *Handbook of
  Plastic Optics*. Each number carries its source.
  - materials and tolerances as tables; the physical scale of a design;
  - cooling wall, cycle time and the cost of moulding, coating and tooling;
  - design-for-moulding rules checked against the traced clear aperture;
  - tolerances, shrink, sink, water uptake and heat as optical errors, each re-traced, with a Monte Carlo yield;
  - stray light path by path in 2D and 3D: ghosts, flange TIR, finishes, Harvey scatter, bulk haze;
  - thinner parts (dead glass removed, split assemblies, periodic Köhler channels), and faces exported as even
    aspheres.
- **The cost of a moulded optic** (`optical_elements.manufacturing.cost`, `thermal`, `thermal_fem`, and the blocks
  of the graph editor's moulding-cost group). Mäkinen's model, checked against his worked examples and the cases of
  his thesis:
  - cooling and cycle time as a band, from the wall, the grade and the thermal data;
  - tooling against volume, the number of cavities and where each starts to pay, the machine and its capacity;
  - moulding, material, coating and drying costs; a module's cost from its parts and assembly;
  - the cost of yield, from the process errors' Monte Carlo samples; the cost band and its sensitivities;
  - a thick part's cooling beyond the plate: the box and the cylinder in closed form (Carslaw and Jaeger), and
    the part's own section by finite elements, revolved or extruded (`thermal_fem`, with the `thermal` extra);
  - when the part may leave the mould, set as the share of its volume still above the ejection temperature, and a
    wall in imperfect contact with the steel, given as a contact coefficient with its source.
- **Glass working** (`optical_elements.glass_working`): the steps that work a designed glass into a part. A groove
  milled into a flat face (`MilledGlass`, and the `mill_groove` block): width, depth, offset along the face, and its
  floor and walls left ground (they scatter), painted black (they absorb) or polished. The new faces are labelled,
  and the milled glass is kept as a recipe, so a scene file and a graph rebuild it. A groove wider than the face, or
  deep enough to reach another face, is refused. A refractometer prism built from its critical ray is a recipe too
  (`CriticalRayRefractometerPrism`), with its design path declared. A glass part's tolerances are priced, each as a
  factor on its base cost, from the table in Williamson's *Field Guide to Optical Fabrication* (`tolerance_cost`,
  and the `glass_tolerance_cost` block), with what a precision saw, wax blocking and optical contacting can hold.
  The load that chips a glass edge, and how far a knock's chip reaches into the face, comes from the edge's
  measured toughness, its angle and a chamfer, after Suratwala's *Materials Science and Technology of Optical
  Fabrication* (`edge_chipping`, and the `edge_chip` block). A prism's tolerance set
  is priced and given the process that holds each angle (`prism_tolerances`, `prism_tolerance_cost`), and the hours
  to polish a face come from Preston's equation and the last grit (`polishing_time`, and its block).
- **Imaging lens design** (`optical_elements.imaging`), following Sasián, *Introduction to Lens Design*,
  Shannon, *The Art and Science of Optical Design*, and Kidger, *Fundamental Optical Design* and *Intermediate
  Optical Design*. The algebra is here; the lenses are traced through the
  Optiland bridge.
  - the thin lens's structural aberration coefficients, stop shifting, field curves, colour and temperature as
    constructions, thin doublets and two-group layouts;
  - first-order layout (the y-nu trace with its solves, clear apertures, the working F-number with the pupil
    magnification) and the thin triplet from its marginal ray heights;
  - image evaluation and Shannon's rules (the Airy pattern, Strehl, focus per wave, any pupil's OTF, the
    empirical MTF, square-wave and three-bar targets);
  - damped least squares with constraints, additive or multiplicative damping, a search for the damping and the
    glass boundary; tolerancing (grades, the root-N rule, the error budget, sensitivities);
  - pupils, ghosts, zoom motions, mirror systems, miniature and stock lenses;
  - a lens's operating point (depth at a contrast, the diffraction-limited F-number, the best aperture) and its
    image irradiance (cos⁴, the T-number, the image area per solid angle);
  - Kidger's reading of a lens: the Seidel table surface by surface with the chief ray aimed at the real one,
    the eccentricity and the stop and conjugate shifts, aberrations measured from ray fans, the coma-free
    cemented doublet, two thin groups and the triplet's shapes, angular aberrations of an afocal image, and a
    black body's photons over a band with the band's V;
  - secondary spectrum: a glass from its n, V and partial dispersion, Abbe's normal line, the thin apochromatic
    triplet and the quadratic colour term of two separated groups;
  - Gaussian beams: the waist, radius, wavefront radius and divergence, q through a paraxial matrix, and the
    power an aperture passes;
  - a zoom listing as one prescription and a table of positions, each position's focal length, back focus,
    principal planes and a group's magnification from the record; eq. 9.2's conjugate and the symmetric variator;
  - decentred listings in SIGMA's convention (decentres, α, β about the new y′, γ; new-axis surfaces), each
    surface's vertex and frame, and the closest approach of two rays;
  - for manufacture, the nearest test plate to a surface, a glass's edging axis through its two centres of
    curvature, and the wavefront a figure error makes at a lens and at a mirror;
  - a lens as a section of the 2D scene, its faces spheres, conics, aspheres or mirrors, drawn and revolved;
  - the lens record (`LensPrescription`): surfaces, media, stop, fields and wavelengths in one plain record with no
    Optiland in it, read from a listing, a mirror system or a decentred listing, and written to and read from a dict;
  - lens bricks (`bricks`): sixteen kinds of fragment, from a concentric or aplanatic surface placed in a beam to an
    achromat, a Cooke triplet, a Schmidt camera or two mirrors, each with its property in words and its checks; and
    the steps that work on a lens (`steps`: join, thicken, refocus, move the stop, replace or remove an element, a
    chain of surface rules scaled to a focal length);
  - Shafer's synthesis (`rule_lenses`): every layout of concentric and aplanatic surfaces up to five elements, each
    one's curvatures solved by its rules, traced by real rays, optimised in its distances and indices, and ranked,
    as a stored sweep (`rule_search`);
  - in the graph editor, the bricks, steps and rule lenses as blocks, and a notebook's checks as blocks too
    (`value_at`, `combine_numbers`, `table_difference`, `check_against`), so its claims rebuild as a graph.
  - first order as matrices (`matrices`): a layout as a chain of 2 × 2 matrices, the product read for its foci,
    pupils and afocal case, and the six cardinal points of a centred lens with any medium on each side (`cardinal`),
    drawn as a matrix sheet (`analysis.matrix_sheet`, `analysis.cardinal_drawing`);
  - the wave coefficients with the wavelength in µm (`wave_coefficients(wavelength_um)`), or as lengths
    (`wave_coefficients_mm`);
  - a glass given by a dispersion formula (Sellmeier or a power series) in the lens record, and a lens's citation;
  - published lens designs (`collection`) and stock lenses from an open catalogue (`stock_sources`), converted and
    built on the user's machine from sources the user installs or downloads; none of their data ships here.
- **GRIN glasses** in the 2D scene, stepped by Euler or RK4, with optical paths read from the lineage; skew rays of a
  revolved GRIN part; the étendue of a sheet of rays; intensity laws for a uniformly lit plane.
- **Fields without rays.** The vector flux and irradiance of a polygon, an elliptic disc, or a patch with a measured
  or modelled angular law (`analysis.field_3d`); a Köhler plate's light as a sum of lit patches
  (`analysis.kohler_patches_3d`).
- **Free-form surfaces and 3D designs.** B-spline height fields fitted to points and normals and exported as NURBS
  (`optical_elements.freeform`); separable Köhler arrays; the SMS method in 3D (`optical_elements.sms3d`); the XR
  Köhler concentrator and the SMS 3D Köhler lens. Traced in 3D through the Optiland bridge.
- **Part drawings** (`optical_elements.manufacturing`). The drawing spec (`drawing.json`): each optical face's
  prescription (sphere, conic, even asphere, Forbes, NURBS, or points and normals) with its tolerance, the material
  and the scale. A review sheet for moulders. The part rebuilt from the prescriptions alone and traced beside the
  design.
- **Delivered power and cost per watt.** Standard receiver, source and size setups (`analysis.common_setups`);
  delivered power with its noise; cost per watt from the moulding estimate (`analysis.design_economics`).
- **Symmetry and misalignment.** A symmetry axis with elements attached by offset, decenter and tilt, exported as
  one revolved assembly; net flux across the axis, étendue sensitivity, tolerance sweeps.
- **Lenses and aspheres.** Labelled singlets, TIR and Fresnel LED collimators, even aspheres with coefficients in
  Zemax's and Optiland's order. A profilometer DXF of a lens face is fitted with its vertex and tilt.
- **Sources and measured LEDs.** A source described once and built in 2D and 3D. IES TM-25 rayfiles are read,
  drawn as radiation patterns and sliced into the 2D plane, with the share of light the slice cannot carry.
  - Makers' files read as they ship: TM-25 in every layout a file has shown, its flags deciding the columns, the flux
    kept in watts or lumens and checked against the header; Zemax binary rayfiles too (`sniff_format` tells the two
    apart). What no file has shown is refused by name.
  - What a rayfile's light is (`sources.source_description.describe`): the apparent source (its height, its 90 %
    disc, its offset from the axis), the half-flux angle, and the distance from a maker's stated focus. A rayfile is
    placed by its apparent source, not by the origin its measurement used (`rayfile_source_spec(place=...)`), in 2D
    and in 3D.
  - A synthetic LED (`sources.led_package.LedPackage`): a square Lambertian chip, bare or under a half-ball dome,
    written as a rayfile, for tests and examples that may not hold a maker's file.
  - An LED library (`sources.led_library.LedLibrary`): makers' LEDs kept in a folder the user chooses, one folder per
    LED with its processed ray files, spectrum, CAD and entry, a database at the top rebuilt from the folders. An
    agent brings a maker's unzipped package in through the flow `led_package`, each answer checked and the rays
    compared with the maker's stated flux and focus; the tools `led_guide`, `led_find`, `led_entry` and
    `led_confirm`, and the blocks `find_led` and `open_led`. No maker's data ships here.
- **Light on a plane.** Irradiance maps and 2D line profiles.
- **The light between a nonimaging optic and a lens.** The rays at a plane read by power quantile, in a lens
  designer's words: F-number, focal length per beam, pupil, étendue with its estimator (`analysis.plane_light`);
  a merit on the light (share in the beam, evenness) and zooms laid out on it, one lens refused with its reason
  (`analysis.light_merit`); the route to take, the étendue limit first (`analysis.route`).
  - A spot read as a profile (`common_setups.spot_profile`): the light across it in rings of equal area, on the
    rays the delivered power counts.
  - The field measured from 3D rays (`analysis.measured_field_3d`): the vector flux **J** and the density u on
    ring cells about an axis, inside the glass too, each cell with its standard error; a map is resolved by a stated
    rule, groups of rays added until it is; flow lines and the flux through a plane.
  - Nonimaging bricks (`optical_elements.nonimaging_bricks`): the faces of a nonimaging optic, each with the
    property it was designed by (a constant optical path from a point, total internal reflection with a margin)
    checked when it is made, joined into one glass whose faces keep their labels; a TIR cup built from them is its
    constructor's section exactly. As blocks: `face_brick`, `tir_cup_faces`, `join_faces`.
- **Glasses that overlap are warned of.** A glass added to a scene, or moved, turned or scaled in it, that overlaps
  another raises a `GlassOverlapWarning` naming both, with the area and its depth (`Scene.glass_overlaps()`).
- **Radiometry and eye safety.** Unit-checked quantities; exposure limits for IEC 60825-1 (lasers) and IEC 62471
  (lamps and LEDs), implemented as state machines. Blue light is checked against IEC 62471's Table 6.1, each
  risk group over its own field of view, with the fixed-eye limit as a stated choice; the eye's exposure is
  measured from a trace's rays.
- **Agentic tools.** The query layer as tools for a language model over MCP, sharing the notebook's kernel. Several
  runs are held as named contexts; saved runs are reloaded by reference. Every ray segment of a run is a row in a
  database the tools read with SQL. Other packages register their own tools beside the core's.
- **Blocks and graphs.** Elements, sources, detectors and analyses as typed blocks; each input has a type, a unit
  and a description, and a wire is accepted only between compatible types. An agent builds with six generic tools
  and returns its work as a graph. A person edits the graph on a canvas, runs only what an edit made stale, and
  compiles it to a notebook.
- **Flows and long runs.** A procedure is a flow: a fixed state diagram whose steps are recorded. Long jobs run in
  local processes or on Modal, each with a time and cost estimate before it starts. A local dashboard lists runs and
  spend.
- **Sweeps** (`flows.sweep`). Jobs are admitted by the cores and memory they need; stalled jobs fail early; each
  configuration and finished chunk is stored, and `recover_all` collects them after a crash.
- **Run persistence.** Stored runs and cross-run comparison.

## Install

```bash
pip install ray-tracing-shapely
```

The core depends on `shapely`, `numpy`, `sympy`, `svgwrite` and `networkx`. Optional layers are extras:

```bash
pip install "ray-tracing-shapely[radiometry]"    # unit-checked quantities (pint)
pip install "ray-tracing-shapely[flows]"         # procedures as state machines (transitions)
pip install "ray-tracing-shapely[eye-safety]"    # IEC 60825-1 / IEC 62471
pip install "ray-tracing-shapely[agentic]"       # the MCP tools
pip install "ray-tracing-shapely[modal]"         # flow jobs on Modal
pip install "ray-tracing-shapely[widgets]"       # flow form, scene builder and graph editor in a notebook (anywidget)
pip install "ray-tracing-shapely[web]"           # the same three as web pages (solveit)
pip install "ray-tracing-shapely[notebook]"      # running the example notebooks (jupyterlab, papermill)
pip install "ray-tracing-shapely[thermal]"       # a moulded part's cooling by finite elements (scikit-fem)
pip install "ray-tracing-shapely[all]"           # everything
```

Python 3.11 or newer. `widgets` and `web` include `radiometry`.

## Example

```python
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs import Glass, SingleRay
from ray_tracing_shapely.core.simulator import Simulator

scene = Scene()
scene.color_mode = 'linear'

prism = Glass(scene)
prism.path = [
    {'x': 100, 'y': 50,  'arc': False},
    {'x': 200, 'y': 50,  'arc': False},
    {'x': 150, 'y': 150, 'arc': False},
]
prism.refIndex = 1.5
scene.add_object(prism)

ray = SingleRay(scene)
ray.p1 = {'x': 50,  'y': 100}
ray.p2 = {'x': 100, 'y': 100}
scene.add_object(ray)

segments = Simulator(scene, max_rays=1000).run()
print(f"Traced {len(segments)} ray segments")   # Traced 16 ray segments
```

`SVGRenderer` draws the result as SVG; each drawn element carries the identity of the ray or object it came from.

## Scene builder and graph editor

In a notebook (VS Code, JupyterLab, Colab), with the `widgets` extra:

```python
from ray_tracing_shapely.builder import scene_builder
from ray_tracing_shapely.flows.widget import flow_form
from ray_tracing_shapely.graph import graph_editor

scene_builder(path="my.scene.json")      # a scene drawn and edited with the pointer
flow_form(flow)                          # a flow's questions as a form
graph_editor(path="design.graph.json")   # blocks joined by wires
```

**Scene builder.** Primitives are placed from a palette and designed elements from a form of their arguments; objects
are edited by dragging and the scene is traced after every change. It saves scene files, and opens and exports the
web Ray Optics Simulation's files. The scene is listed as a tree beside the canvas.

**Graph editor.** A design is a graph of blocks: an optic, a light and a detector feed a scene, the scene a trace,
the trace a reading.
- A wire of the wrong type is refused when drawn, with the reason. The wires of one output share a number and a
  colour, shown at both ends.
- The palette groups the blocks: axes, placing, what an element works out, scene and trace, readings, views, safety
  and cost, then designed elements and primitives.
- Templates start a graph with its blocks in place. The 2D layout keeps each kind of block in its own column.
- A scene view under the canvas draws the graph's scene as the scene builder draws it, and traces it once there
  is a light. An element is edited in either place: a click on it in the scene selects its block, and a drag
  becomes its block's inputs (along and off the axis for an element placed on one, else its points), one undo
  for each drag. A drag the inputs cannot express is refused, with the reason. The view zooms, pans and fits.
- `axis_crossing` gives where an axis crosses a chosen surface (a lens's front or back face, a mirror, a detector);
  the surfaces offered are recomputed on each change.
- A graph wider than 7 columns is drawn on pages, and a node can be put on another page than its column's. A wire
  between pages is shown as a flag at each end, which opens the other page; the drawing (`draw_block_graph`) shows
  it as its number at each end. A page drops a column whose nodes were all put on others.
- **Run** runs the blocks and keeps each result; after an edit only the blocks made stale run again. A trace
  estimated at over a minute goes to a worker process (`graph_editor(runner=GraphRunner(executor=...))`).
- **Compile** writes the graph as a notebook, one cell per block.

The same editors open `*.scene.json` and `*.graph.json` files in VS Code. The extension (`src-vscode/scene-editor`)
is the `.vsix` attached to the GitHub release v0.4.0; it runs each editor from the installed Python package, so it
shows the package's current editors.

**Blocks for an agent.** With the `agentic` extra, `blocks.agentic.register()` adds six MCP tools: list the blocks,
describe one, run one (outputs kept under handles and wired into the next block as `{"ref": "v3"}`), read or list
kept values, and `block_graph`, which writes the agent's work as a graph file for the editor.

### In solveit

[solveit](https://solve.it.com) is Answer.AI's environment of dialogs that mix code, notes and prompts, on a
persistent instance whose apps are served at a public URL. ipywidgets do not run in a dialog; with the `web` extra the
same views are served as pages from a FastHTML app and shown in an iframe:

```python
!pip install "ray-tracing-shapely[web]"
```

```python
from fasthtml.common import FastHTML
from fasthtml.jupyter import JupyUvi
from ray_tracing_shapely.web import Views

app = FastHTML()
views = Views(base_url="https://<your instance's public URL>")
views.mount(app)                              # routes under /rts
server = JupyUvi(app)                         # serves the app on port 8000

views.embed(views.builder(path="my.scene.json"))   # scene builder
views.embed(views.flow(flow))                       # a flow's form
views.embed(views.graph(path="design.graph.json"))  # graph editor
```

`base_url` is the public URL at which the instance serves port 8000. Outside solveit, `views.serve()` runs the pages
on a local server.

## Documentation

In the repository:

- `dev_doc/concepts/`: 38 numbered concepts, each a claim about the design and the evidence for it.
- `dev_doc/architecture/`: the component map, the port register, and the contracts each boundary assumes and
  guarantees, most with the test that checks them.

Docstrings cite both.

## References

The design methods follow these books; the tests check the library against their worked examples, and the code cites
them by chapter, section, equation and figure.

- Julio Chaves, *Introduction to Nonimaging Optics*, 2nd ed. CRC Press, 2015.
  [doi:10.1201/b18785](https://doi.org/10.1201/b18785).
- Roland Winston, Juan C. Miñano and Pablo Benítez, *Nonimaging Optics*. Elsevier Academic Press, 2005.
  [doi:10.1016/B978-0-12-759751-5.X5000-3](https://doi.org/10.1016/B978-0-12-759751-5.X5000-3).
- Ángel García-Botella, Roland Winston and Lun Jiang, *Field Theory of Nonimaging Optics*. CRC Press, 2024.
  [doi:10.1201/9780367551605](https://doi.org/10.1201/9780367551605). The vector flux and its flow lines.
- Roy Henderson and Karl Schulmeister, *Laser Safety*. Institute of Physics Publishing, 2004. The worked examples
  of the laser-safety routines.
- Michael Schaub, Jim Schwiegerling, Eric Fest, Alan Symmons and R. Hamilton Shepard, *Molded Optics: Design and
  Manufacture*. CRC Press, 2011. ISBN 978-1-4398-3256-1. Materials, tolerances, design rules, stray light and
  metrology of moulded optics.
- Stefan Bäumer (ed.), *Handbook of Plastic Optics*, 2nd ed. Wiley-VCH, 2010.
  [doi:10.1002/9783527635443](https://doi.org/10.1002/9783527635443). Mäkinen's chapter 8 (the cost model of
  injection-moulded optics) and Minami's chapter 5 (optical plastics).
- Jukka-Tapani Mäkinen, *Concurrent Engineering Approach to Plastic Optics Design*. Doctoral thesis, University of
  Oulu; VTT Publications 753, 2010. ISBN 978-951-38-7424-7. The cost cases the handbook's chapter does not have: a
  macrolens's moulds over the volume, and hybrid glass-plastic lenses.
- H. S. Carslaw and J. C. Jaeger, *Conduction of Heat in Solids*, 2nd ed. Oxford University Press, 1959. The
  cooling of a plate, a cylinder, a box and a finite cylinder held at the mould's temperature.
- Ray Williamson, *Field Guide to Optical Fabrication*. SPIE Field Guides FG20, SPIE Press, 2011.
  ISBN 978-0-8194-8676-9. The cost factor of each tolerance of a glass part (after Willey and Durham, SPIE CR43,
  1992, and Nelson, Youngworth and Aikens, Proc. SPIE 7433, 2009), process capabilities and polishing depth.
- Tayyab I. Suratwala, *Materials Science and Technology of Optical Fabrication*. Wiley and The American Ceramic
  Society, 2018. ISBN 978-1-119-42368-3. Preston's equation and its coefficients; edge chipping.
- José Sasián, *Introduction to Lens Design*. Cambridge University Press, 2019. The imaging-lens design method.
- Robert R. Shannon, *The Art and Science of Optical Design*. Cambridge University Press, 1997. First-order
  layout, image-quality rules, optimisation in stages, tolerancing, the triplet, the double Gauss.
- Michael J. Kidger, *Fundamental Optical Design*. SPIE Press, 2002. Seidel tables with the chief ray aimed,
  doublets, Petzval lenses, triplets, eyepieces, thermal infrared and catadioptric systems.
- Michael J. Kidger, *Intermediate Optical Design*. SPIE Press, 2004. Damped least squares as a design program
  takes it, secondary spectrum, Gaussian beams, zoom listings, decentred systems, test plates and centring.
- David R. Shafer, "Simple method for designing lenses", Proc. SPIE 237, 1980 International Lens Design
  Conference. Lenses whose every surface is concentric about the chief ray or aplanatic for the marginal ray.

Standards and patents:

- IEC 60825-1:2001 (edition 1.2), *Safety of laser products – Part 1*.
- IEC 62471:2006, *Photobiological safety of lamps and lamp systems*.
- Directive 2006/25/EC, and the European Commission's *Non-binding guide to good practice for implementing Directive
  2006/25/EC*, 2011, [doi:10.2767/74218](https://doi.org/10.2767/74218).
- ANSI/IES TM-25-13, the ray file format.
- ISO 10110 (drawings of optical elements), ISO 5457 (drawing sheets) and ISO 5455 (scales), for part drawings.
- US 7,762,697 B2 (TIR collimator), US 8,075,162 B2 (nested zoom reflector), US 7,255,467 B2 (headlamp projector
  unit, a test case of the 3D bridge).

**Published lens designs.** The lens collection converts the designs of
[os-optics-lens](https://github.com/JunLin615/os-optics-lens) (MIT, with a notice for some records; release
0.4.0), most of them transcribed from patents' numerical examples, into lens records. None of that data ships
with this project: the user installs the source (`pip install "ray-tracing-shapely-optiland[collection]"`), and
the collection is built on the user's machine with the source's licence and notice files beside it. Each lens
carries its own citation (the patent or file it was transcribed from, the record and its revision), and the
records credited to a person keep the credit. A published prescription may be studied and simulated; making or
selling the lens may need a licence while its patent is in force.

`dev_doc/architecture/04_references.md` gives the full entries.

## Citing

Cite this project and the Ray Optics Simulation project it is partly translated from. `CITATION.cff` has the
metadata for both.

- This project: [doi:10.5281/zenodo.23991020](https://doi.org/10.5281/zenodo.23991020) (the concept DOI, which
  resolves to the latest release; each release has its own DOI).
- Upstream: [doi:10.5281/zenodo.6386611](https://doi.org/10.5281/zenodo.6386611).

## Licence and attribution

Apache-2.0. See `LICENSE.txt` and `NOTICE.txt`.

<!-- attribution:begin -- generated by dev_doc/tools/attribution.py, do not edit -->
This project began as a translation of the
[Ray Optics Simulation](https://github.com/ricktu288/ray-optics) JavaScript project
(Copyright 2024 its authors and contributors, Apache-2.0,
[doi:10.5281/zenodo.6386611](https://doi.org/10.5281/zenodo.6386611)), and has grown a
great deal of new work on top of it.

Of this distribution's 671 source files, **40 are translations** of
that project — the ray-tracing engine and its scene objects — and **631
were written for this project**: the analysis layer, the nonimaging design
methods, the radiometric and photobiological layers, the agentic surface,
and the tests and examples. Every file says which it is in its own header,
and `NOTICE.txt` lists the translated set.

If you use this software please cite both, per `CITATION.cff`.
<!-- attribution:end -->
