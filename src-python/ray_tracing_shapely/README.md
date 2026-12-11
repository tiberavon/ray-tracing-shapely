# ray-tracing-shapely

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23991020.svg)](https://doi.org/10.5281/zenodo.23991020)

A 2D optical **analysis and design** environment in Python, built on
[Shapely](https://shapely.readthedocs.io/) for geometry. It began as a
translation of a JavaScript interactive simulator and grew into something with
a different purpose.

## What it is for

Most 2D optics tools let you *watch* rays. This one lets you ask questions
about them afterwards, and lets you design a surface from what you want the
light to do.

Every traced ray keeps its lineage — a parent, a unique identity, the surfaces
it met and what happened at each one. That turns a simulation from a picture
into a record you can query: which paths reach the detector, how much energy
each carries, where two designs begin to differ, which rays are trapped by
repeated total internal reflection. Runs are stored and compared, so "did that
change help?" is a question with an answer rather than an impression.

On top of that sit layers the original simulator does not have:

- **Ray lineage as a graph** — parent/child tracking, structural path
  signatures, bidirectional tracing that connects a forward tree from the
  sources to a backward tree from the detector.
- **Nonimaging design** — surfaces built from optical requirements, not from
  vertices typed in by hand, on a reusable plane-curve toolbox, following
  Chaves's *Introduction to Nonimaging Optics*:
  - CPC-family concentrators (DTIRC, angle transformer, RXI);
  - Miñano–Benítez Simultaneous Multiple Surface (SMS) construction (RR, RX,
    XR, XX, RXI) to points, planes or any sampled wavefront, with thin-edge
    lenses and the optical path length adjustment for asymmetric designs;
  - optics for a prescribed intensity or irradiance;
  - aplanatic optics (the RX, RR, XR and XX from one marcher);
  - Köhler integrators, whose output keeps its shape when the source moves or
    changes: channelled lenses and mirrors, the shell mixer (in 3D, a dome of
    Köhler cells), two-plate channels, periodic lenslet plates that steer a
    beam by a shift, and a solar Köhler concentrator;
  - zoom reflectors: mirror sections that slide inside one another to widen
    or narrow a beam, and walls calculated from the beam's angles.

  A Köhler optic is checked for what it is for: each channel's share against
  its étendue, the crosstalk, and whether the pattern keeps its shape as the
  source moves. For a source of several dies, one irradiance map per die, each
  with its noise, says how well the dies mix (`analysis.per_die`).
- **Manufacturability** — whether a design can be moulded, and what moulding
  does to its light, measured on the design, following Schaub et al.'s
  *Molded Optics* and Mäkinen's cost model in the *Handbook of Plastic
  Optics*. Every number carries its source and says whether it is cited or
  assumed:
  - the moulded materials and tolerances as tables, and the physical scale of
    a design;
  - the cooling wall, the cycle time as a band, and the cost of moulding,
    coating and tooling;
  - the design-for-moulding rules, checked against the traced clear aperture;
  - tolerances, shrink, sink, water uptake and heat as optical errors, each
    re-traced, with a Monte Carlo and its yield into the cost;
  - stray light path by path, in 2D and in 3D: ghosts, a flange's TIR path,
    finishes (AR, black, ground), a rough face's Harvey scatter and the bulk's
    haze;
  - making a part thinner (dead glass cut away, a split assembly, periodic
    Köhler channels), and a face exported as an even asphere, checked between
    its points.
- **GRIN and the étendue of a sheet** — gradient-index glasses in the 2D scene,
  stepped by the original simulator's Euler step or by RK4, with the optical
  path read from the lineage; skew rays of a revolved GRIN part traced in its
  section; the étendue of a sheet of rays; and intensity laws for a uniformly
  lit plane.
- **The field of a source, without rays** — the vector flux, and so the
  irradiance, of a polygon, an elliptic disc, or a patch whose brightness
  falls with the angle, by a law or as measured on an LED
  (`analysis.field_3d`). The light of a Köhler plate is summed as one lit
  patch per cell (`analysis.kohler_patches_3d`), and always returned beside
  its trace: the sum is accurate on shallow plates and reads high on steep
  ones.
- **Free-form surfaces and 3D designs** — B-spline height fields
  (`optical_elements.freeform`), fitted to points and normals, folded or cut
  where a design needs it, and exported as a NURBS exactly; separable Köhler
  arrays, alone or as a pair of plates, one shifted or turned; the SMS method in 3D (`optical_elements.sms3d`: the thin-edge lens
  and the lens grown from a seed curve); the XR Köhler concentrator and the
  SMS 3D Köhler lens. Each is traced in 3D through the Optiland bridge.
- **Part drawings** — a part as the toolmaker receives it
  (`optical_elements.manufacturing`): the drawing spec (`drawing.json`: each
  optical face's prescription, a sphere, conic, even asphere, Forbes surface,
  NURBS net or a table of points and normals, with its tolerance and source;
  the material callout and the physical scale); the review sheet for moulders
  (the section, the surface table, the tolerance grades and the
  design-for-moulding review); and the part read back from the drawing's
  prescriptions alone, measured against the design and traced beside it.
- **Delivered power and cost per watt** — standard setups (receiver, source
  and size limits) to test any design under the same conditions
  (`analysis.common_setups`); the power it delivers, traced, with its noise;
  and the cost of each watt, from the moulding estimate
  (`analysis.design_economics`). A free-form part's volume and wall are measured from its
  solid (`freeform.measure_plate`) and carried to the estimate.
- **Symmetry and misalignment** — a symmetry axis in the scene, with elements
  attached to it by an offset, a decenter and a tilt, and exported together as
  one revolved assembly. A misalignment is measured against the axis: the net
  flux across it, the étendue's sensitivity, and tolerance sweeps of how much
  light is collected and where it goes.
- **Lenses and aspheres** — labelled singlets, LED collimators (a TIR lens and
  a Fresnel lens) and exact even aspheres as glass edges, with the
  coefficients in Zemax's and Optiland's order. A lens face measured by a
  profilometer is read from its DXF and fitted with its vertex and tilt. The
  fit reports which of its numbers the data do not separately determine, and
  becomes two models of the lens, fitted and as measured.
- **Light sources and measured LEDs** — a source described once, built in 2D
  and in 3D, and stored with the element it lights in `profile.json`. An LED's
  rayfile (IES TM-25) is read, drawn as a radiation pattern, and sliced into
  the 2D plane, with the share of its light a 2D section cannot carry stated.
- **Light on a plane** — the irradiance map, and the 2D line profile, of the
  light that leaves an optic.
- **Radiometry and eye safety** — unit-checked physical quantities, and
  exposure-limit routines for IEC 60825-1 (lasers) and IEC 62471 (lamps and
  LEDs), run as explicit state machines rather than nested conditionals.
- **An agentic surface** — the whole query layer is exposed as tools a language
  model can call, sharing one live kernel with the human at the notebook.
  Several runs are held at once as named contexts, a saved run is reloaded by
  reference, and a package built on the library adds tools of its own beside
  the core's.
- **Designs as blocks and graphs** — every element, source and detector, and
  what is done with them, as typed blocks, each input explained and with its
  unit. An agent builds with six generic tools over them, and hands its work
  back as a graph. A person draws the same graph on a canvas, runs only what
  an edit made stale, and compiles it to the notebook that runs it. The blocks:
  - place things along an axis, which a mirror can fold and a beam splitter
    split, so few coordinates are typed;
  - draw the scene, and warn of a detector turned round or too few rays;
  - measure the light: how much of what comes in arrives, how even it is along
    a detector, and how its power and étendue change along an axis;
  - tell what an element works out for itself, such as the angle a luminaire
    lights evenly;
  - go from a rayfile to a risk group, and from a design to its tolerances,
    part cost and cost per watt.
- **Long runs, off the notebook** — a procedure is a flow: a fixed diagram
  whose every step is recorded, so a run that stops can be read back. Its long
  jobs go to local processes or to Modal's serverless containers, each with an
  estimate of its time and cost before it starts, and a local dashboard shows
  what is running and what it has cost. A targeted re-simulation of the paths
  that matter, cut into chunks, runs this way and gives the run the kernel
  would have given.
- **Sweeps that survive a crash** (`flows.sweep`) — many configurations, each
  a set of jobs. A local machine is given only the jobs that fit its cores and
  memory, and a job that stops advancing fails early instead of hanging. Each
  configuration is stored as it ends and each finished chunk is kept, so after
  a crash `recover_all` collects what finished and a rerun sends only what is
  missing. A long sweep whose jobs would die with the session says so before
  it starts. An agent reads a sweep's results with six read-only tools.
- **Run persistence** — stored results and cross-run comparison.

If you want an interactive simulator with a gallery of worked scenes, the
upstream [Ray Optics Simulation](https://github.com/ricktu288/ray-optics) is
better. This is more an analytical tool to understand a design.

## Install

```bash
pip install ray-tracing-shapely
```

The core install stays deliberately small — `shapely`, `numpy`, `sympy`,
`svgwrite`, `networkx`. The heavier layers are extras, so you only pay for
what you use:

```bash
pip install "ray-tracing-shapely[radiometry]"    # unit-checked quantities (pint)
pip install "ray-tracing-shapely[flows]"         # observable step-by-step procedures (transitions)
pip install "ray-tracing-shapely[eye-safety]"    # IEC 60825-1 / IEC 62471
pip install "ray-tracing-shapely[agentic]"       # the MCP tool surface
pip install "ray-tracing-shapely[modal]"         # flows' jobs on Modal (the Modal client)
pip install "ray-tracing-shapely[widgets]"       # a flow's form, the scene builder and the graph editor in a notebook cell (anywidget)
pip install "ray-tracing-shapely[web]"           # the same three, as pages for hosts without widgets (solveit)
pip install "ray-tracing-shapely[notebook]"      # running the example notebooks (jupyterlab, papermill)
pip install "ray-tracing-shapely[all]"           # everything
```

Python 3.11 or newer. The blocks and the graph editor read quantities with
their units, so `widgets` and `web` bring `radiometry` with them.

## Thirty seconds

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

Sixteen segments from one incident ray: it refracts into the glass, reflects
internally, and splits at each surface it meets. Render the result as SVG with
`SVGRenderer`, and every element it draws carries the identity of the ray or
object that produced it, so a diagram can be clicked back to the simulation
that made it.

## Drawing a scene, filling in a flow

In a notebook (VS Code, JupyterLab, Colab), with the `widgets` extra:

```python
from ray_tracing_shapely.builder import scene_builder
from ray_tracing_shapely.flows.widget import flow_form

scene_builder(path="my.scene.json")   # draw and edit a scene with the pointer; Save writes the file
flow_form(flow)                       # a flow's questions as a form, answered in the cell
```

The scene builder places primitives from a palette and designed elements
from a form of their arguments, edits by dragging, as the web Ray Optics
Simulation does, and traces after every change. It saves a scene file, which a
parameter study or an agent reads, and opens and exports the web simulator's
own files. The scene's elements are listed as a tree beside the canvas, and
**Pan** makes every drag move the view. Every rule runs in Python; the page
only draws.

```python
from ray_tracing_shapely.graph import graph_editor

graph_editor(path="design.graph.json")   # blocks joined by wires; Compile writes the notebook that runs them
```

The graph editor draws a design as blocks joined by wires: an optic, a light
and a detector feed a scene, the scene a trace, the trace a reading. A wire
of the wrong type is refused as it is drawn, with the reason. The wires of
one output share a number and a colour, marked at both ends. **Start from a
template…** begins a graph with its blocks in place and the optic and the
light left to choose; its layout keeps each kind of block in its own column.
The graph is saved as a small file and compiled to
a notebook, one cell per block; the graph runs only as that notebook.

**Run** runs that notebook's cells in the editor and keeps each block's
result, so after an edit only the blocks it made stale run again; each block
shows whether it is fresh, stale, running or failed, and a fresh block's
values. A trace estimated at over a minute goes to a worker process, given
one (`graph_editor(runner=GraphRunner(executor=...))`), and is refused with
its estimate otherwise.

The blocks are also what an agent builds with. With the `agentic` extra,
`blocks.agentic.register()` adds six tools to the MCP server: list the
blocks, describe one, run one (its outputs kept under handles, wired into the
next block as `{"ref": "v3"}`), read or list the kept values, and
`block_graph`, which writes the agent's work as a graph file. The person opens
that file in the graph editor, or compiles it.

### In solveit

[solveit](https://solve.it.com) is Answer.AI's web environment for working
on code alongside an AI. You work in *dialogs*: one page that mixes code
cells, notes and prompts, where the AI sees what came before and runs code
in the same Python process you do. Each instance is a persistent server of
your own, with a terminal, files and git, and an app run there can be served
at the instance's public URL. To reach it, sign up at
[solve.it.com](https://solve.it.com): joining is free, and use (compute and
the AI's tokens) is billed as you go. Then open a dialog and install the
package in a code cell:

```python
!pip install "ray-tracing-shapely[web]"
```

A dialog runs Jupyter "except for ipywidgets", so the widgets above do not
show there. With the `web` extra, the same views are served as pages from a
FastHTML app in the dialog, and shown in an iframe:

```python
from fasthtml.common import FastHTML
from fasthtml.jupyter import JupyUvi
from ray_tracing_shapely.web import Views

app = FastHTML()
views = Views(base_url="https://<your instance's public URL>")
views.mount(app)                              # the pages' routes, under /rts
server = JupyUvi(app)                         # serves the app on port 8000

views.embed(views.builder(path="my.scene.json"))   # the scene builder
views.embed(views.flow(flow))                       # a flow's form
views.embed(views.graph(path="design.graph.json"))  # the graph editor
```

`base_url` is the address at which the instance serves the app on port 8000,
the public URL solveit gives the instance; the iframe loads the pages from
there. The pages and their routes are tested in a browser against a local
server, and the scene builder has been used by hand in a solveit dialog.
Outside solveit, `views.serve()` runs the pages on a local server for any
browser.

## Documentation

The code is documented in two layers, both shipped with the package:

- **`dev_doc/concepts/`** — why the code has the shape it has. Thirty-eight
  numbered concepts, each stating one claim and the evidence for it, written
  for a reader who wants to understand the design rather than just call it.
- **`dev_doc/architecture/`** — what is true now: a component map, a port
  register, and contracts stating what each boundary assumes and guarantees.

Docstrings cite both, so a question that starts in the code has somewhere to
go.

## References

The design methods are those of these books, and the tests check the library
against their worked examples. The code cites them by chapter, section,
equation and figure.

- Julio Chaves, *Introduction to Nonimaging Optics*, 2nd ed. CRC Press, 2015.
  [doi:10.1201/b18785](https://doi.org/10.1201/b18785). The étendue and flow
  lines, the SMS method, prescribed-output optics, aplanatic and Köhler optics.
- Roland Winston, Juan C. Miñano and Pablo Benítez, *Nonimaging Optics*.
  Elsevier Academic Press, 2005.
  [doi:10.1016/B978-0-12-759751-5.X5000-3](https://doi.org/10.1016/B978-0-12-759751-5.X5000-3).
- Ángel García-Botella, Roland Winston and Lun Jiang, *Field Theory of
  Nonimaging Optics*. CRC Press, 2024.
  [doi:10.1201/9780367551605](https://doi.org/10.1201/9780367551605). The
  vector flux and its flow lines.
- Roy Henderson and Karl Schulmeister, *Laser Safety*. Institute of Physics
  Publishing, 2004. The worked examples the laser-safety routines are checked
  against.
- Michael Schaub, Jim Schwiegerling, Eric Fest, Alan Symmons and R. Hamilton
  Shepard, *Molded Optics: Design and Manufacture*. CRC Press, 2011. ISBN
  978-1-4398-3256-1. The materials, tolerances, design rules, stray light and
  metrology of moulded optics (`optical_elements.manufacturing`,
  `analysis.stray`).
- Stefan Bäumer (ed.), *Handbook of Plastic Optics*, 2nd ed. Wiley-VCH, 2010.
  [doi:10.1002/9783527635443](https://doi.org/10.1002/9783527635443). Chiefly
  Jukka-Tapani Mäkinen's chapter 8, the cost model of injection-moulded optics
  whose worked examples the cost routines reproduce, and Koji Minami's chapter
  5, the properties of optical plastics.

The eye-safety layer implements these standards, and some elements are drawn
from patents:

- IEC 60825-1:2001 (edition 1.2), *Safety of laser products – Part 1*, as
  Henderson and Schulmeister present it.
- IEC 62471:2006, *Photobiological safety of lamps and lamp systems*.
- Directive 2006/25/EC (artificial optical radiation), and the European
  Commission's *Non-binding guide to good practice for implementing Directive
  2006/25/EC*, 2011, [doi:10.2767/74218](https://doi.org/10.2767/74218), whose
  worked examples the lamp assessments are checked against.
- ANSI/IES TM-25-13, the ray file format a measured LED is read from.
- US 7,762,697 B2 (the TIR collimator), US 8,075,162 B2 (the zoom mechanism of
  the nested reflector) and US 7,255,467 B2 (a headlamp projector unit, a test
  case of the 3D bridge).

`dev_doc/architecture/04_references.md` gives the full entries and the short
forms the code uses.

## Citing

If you use this software, please cite **both** this project and the Ray Optics
Simulation project it is in part translated from. `CITATION.cff` carries the
metadata for both; GitHub will format it for you from the *Cite this
repository* link.

This project: [doi:10.5281/zenodo.23991020](https://doi.org/10.5281/zenodo.23991020)
— that is the *concept* DOI and always resolves to the latest release. Each
release also has its own DOI, which is what to cite if you need to pin the
exact version a result came from.

Upstream: [doi:10.5281/zenodo.6386611](https://doi.org/10.5281/zenodo.6386611).

## Licence and attribution

Apache-2.0. See `LICENSE.txt` and `NOTICE.txt`.

<!-- attribution:begin -- generated by dev_doc/tools/attribution.py, do not edit -->
This project began as a translation of the
[Ray Optics Simulation](https://github.com/ricktu288/ray-optics) JavaScript project
(Copyright 2024 its authors and contributors, Apache-2.0,
[doi:10.5281/zenodo.6386611](https://doi.org/10.5281/zenodo.6386611)), and has grown a
great deal of new work on top of it.

Of this distribution's 506 source files, **40 are translations** of
that project — the ray-tracing engine and its scene objects — and **466
were written for this project**: the analysis layer, the nonimaging design
methods, the radiometric and photobiological layers, the agentic surface,
and the tests and examples. Every file says which it is in its own header,
and `NOTICE.txt` lists the translated set.

If you use this software please cite both, per `CITATION.cff`.
<!-- attribution:end -->

## Status

Early development: the translation of the original
simulator is not complete, and the API is not yet stable. Issues and
descriptions of what you are trying to do are the most useful contribution
right now .
