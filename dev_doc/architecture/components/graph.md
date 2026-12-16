# `graph`

Blocks joined by wires, saved as a document, and compiled to the notebook
that runs them.

A graph is a saved file saying which blocks to run and which outputs feed
which inputs. This component reads and checks such a file, turns it into
a notebook (one cell per node, in the order the wires imply), and draws it
on a canvas where it is edited. Nothing runs a
graph by any other route (`KA10`), so a graph and its notebook are one run.

**The document.**

    {"graph_version": 1,
     "nodes": [{"id": "slice", "block": "slice_rayfile",
                "inputs": {"rayfile": "led.tm25", "position": [0, 0],
                           "direction_deg": "0 deg", "max_offset_mm": "0.5 mm"}},
               {"id": "led", "block": "source_from_slice",
                "inputs": {"slice": {"from": "slice.slice"}, "name": "led"}}]}

- A node names a block (`blocks`), gives some of its inputs as their JSON
  form, and may have a place on a canvas (`at`). An input not given takes the
  block's default.
- A wire is an input, `{"from": "<node>.<output>"}`, or the items of a list
  input, all wires. There is no separate list of wires.
- Checked when read, with the node, the input and the reason
  (`C-GRAPH-02`): known blocks and inputs, wires from existing outputs of a
  type the input accepts, literals their type accepts, unique ids that are
  Python names, no cycle. A literal naming a file is not opened until the
  notebook runs. The version is checked first (`C-GRAPH-01`).

**The compiled notebook.** A note, an import, then one cell per node:

    # led: source_from_slice (ray_tracing_shapely.blocks.chain:source_from_slice)
    led = call_block('source_from_slice', {
        'name': 'led',
    }, wired={
        'slice': slice['slice'],
    })

Literals go as their JSON, parsed by their types as `run_block` parses them.
A wire goes in `wired`, the source node's live output as it is, since a
quantity's live form is a bare float its type would refuse as JSON. The
compiler adds nothing else to a call: no default, no conversion, no
reordering. A node whose block gives a picture names it on its cell's last
line, so the notebook shows it.

A node that works the graph out again (`blocks.sweep`) has a function first in
its cell, `_again_<node>(value)`: the calls of the nodes from the one it changes
up to it, with that input at `value`. Checked with the graph (`rerun_of`): the
input is there, is given and not wired, takes the values, and leads to what is
watched; no other such node is between.

**The runner.** `GraphRunner` runs a graph's compiled cells
(`node_source`) in a namespace of its own, the graph's store, and keeps each
node's result. A node runs again only when it is stale: its fingerprint, a
hash of its cell's text, the fingerprints of what feeds it and the stamps of
the files it reads, is not the one it ran under, or something feeding it is
stale. So a run after an edit is the compiled notebook less the cells whose
results it holds. A node with an estimate (a trace: its segment limit at the
measured rate) over a minute is sent to an executor (`flows`) as a JSON job
and comes back through its outputs' types; with no executor it is refused,
the estimate given, before anything runs. A trace's upper bound is its
`max_rays`: when that is over a minute, the trace is measured instead when its
scene is there (`MEASURED`), by a pilot of its own rays, so a trace long only on
paper runs. A sweep's time is known only from how
long the nodes it runs again took, so it is refused, or sent, when the run comes
to it; as a job it takes the graph with it.

A block's warnings (`blocks`) are kept with the node's result
(`NodeRun.warnings`) and come back with a job's. On the canvas a fresh node
that has one is marked, and its inspector shows the text.

**The editor.** `GraphEditor` is the canvas's model: the document, changed
by JSON messages (add, move, delete, rename a node; set an input; connect,
disconnect a wire; undo, redo; open, save, compile; run, poll). Every change is checked
by `check_graph(doc, complete=False)`, the compiler's rule less the required
inputs not given yet, so a graph is drawn, saved and reopened unfinished, and
compiled only when finished. A change refused leaves the document as it was,
the reason in the state's `error`. The state gives each output's targets, the
inputs that accept it less those that would close a cycle, so the page can
light them up while a wire is dragged without knowing the rule. Each node's
state is fresh, stale, running or failed, from the runner.
`graph_editor` (`widget.py`, the `widgets` extra) is its notebook view: plain
JavaScript drawing SVG, no build step, as the scene builder's.

A fresh node whose block gives a picture (`scene_view`) shows it, small on the
canvas and full size in the inspector.

**A layout keeps a graph in a table** (`graph/layout.py`), so graphs of one
task look alike. A document may name one (`"layout": "raytrace_2d"`); the
toolbar chooses it. Each kind of block has its column: optics, placed, lines
across, lights and detectors, scene, trace, readings and pictures. The first
row is the axes', and of what tells about them (`axis_crossing`, `layout.ON_AXES`). A graph with two `assemble` nodes has two groups of rows.
The table is worked out from the blocks and the wires, so only the order within
a column is the person's: a node dragged goes back to its column, higher or
lower. A wire to a column further off runs between the rows, behind no node. A
layout is drawing only: the compiled notebook is the same without it.

**A graph too wide is drawn on pages** (`graph/layout.py`, `PAGE_COLUMNS = 7`). While the table fits in 7 columns,
one page. Past that, page 1 "Design" holds the axes, optics, placed, lines across, lights and detectors; page 2
"Trace and read" the scene, trace, readings and what uses them, up to 7 columns; each page after takes 7 more. A
person may put a node on another page (`"page": n` in the document, the node's Page choice, or the node dropped
on a tab) and rename a page (`"pages"`: the titles; a double click on a tab). A free graph's nodes go on the page
shown when added. A page leaves out a column of its share whose nodes were all put on other pages (so a 3D
layout's page 2 does not show empty 3D columns when the 3D nodes are put on page 3). Pages are drawing only, as the layout is: a wire between two pages is the same wire, drawn as a
flag at each end (`▸ p2` at the output, `p1 ▸` at the input, beside the wire's number); a click on a flag opens
the other page at the node there. Each tab says how many wires come in and go out. A wire to another page is drawn
by dragging from an output over the page's tab, which opens it, or from the input's **wire from…** list, which
names every output, on any page, that the input accepts. The preview, Run, choices and compile see the whole
graph. `draw_block_graph` draws the pages one below another, and a wire between two pages as its number
at each end, with no line across.

**A wire is marked at both ends**, as in a wiring diagram. The wires of one
output are one net, with a number and a colour. The number stands in a small box
where they leave and where each arrives, and the names are written there too:
`entry → setup` at the output, `trace ← traced` at the input. An input that takes
several wires has a row for each. On the canvas, the pointer on a wire or its
number shows the whole net; a chosen node's wires are drawn thick. The numbers
are worked out from the graph (`editor.py`'s state), not saved in it.

**A template is a graph begun** (`graph/templates.py`): a layout, the blocks every
graph of its task has, already wired, and blanks for the ones still to be chosen.
`template("raytrace_2d")` leaves two, the optic and the light. Choosing a block for
a blank adds its node and wires it; some change others (a lens is put on the
axis, with the detector at its focus). The blanks are the document's `"slots"`, so a
half-chosen graph saves and reopens; it does not run or compile until each blank is
filled or deleted.

**A design known to work is a template too**, whole: each SMS optic (`sms_rr`,
`sms_rx`, `sms_xr`, `sms_xx`, `sms_rxi`) with its light, its detector, its trace,
reading and picture, its free choices the book's.

**The optics are drawn as they are added** (`graph/preview.py`): under the canvas, the
preview draws every element, light and detector the graph makes, wired into an
`assemble` or not yet, but not one another remakes (a `SculptedGlass`'s base, what
`on_axis` sets down): that one's result. Where there is light it is traced quickly,
from a few hundred of its rays evenly chosen. A node with an input still to be given
waits, and one refused says why. Its nodes run in a runner of the preview's own, so
only what changed is worked out again and **Run**'s results are untouched. On in the
notebook widget and in VS Code (the **Scene** button), off for a `GraphEditor`
made in code.

**The scene is edited where it is drawn** (`graph/scene_canvas.py`): the preview's
scene is drawn as the scene builder draws it (`SceneEditor`'s drawing and hit test),
panned and zoomed, the view kept across edits. It is the graph's scene, never a copy:
a click selects the node that made an object, whose form is where its numbers are
changed; a drag (`scene_drag`) becomes that node's own inputs, as one change and one
undo. An element on an axis is moved by its `along` and `off_axis`; one placed by its
points (`p1`, `p2`, `position`, a lens's design points) by them, and an end of it by
that end; an axis by its `point`; an element another remakes (a `SculptedGlass`'s
base) through what it is made from. What the inputs cannot say is refused with the
inputs to change (a detector on an axis has its ends from its `width`). A move is
rounded to the view's pixel. Each entry without a name is named after its node, so
every object leads back to one.

**A template feeds another.** Added to a graph that has blocks (`add_template`), a
template's nodes join it, renamed where a name is taken, and what it takes is wired
from the graph's output of that type: the selected node's, when several have one. A
satellite adds its own: `ray_tracing_shapely_optiland`'s `trace_3d` takes a 2D
scene, makes it solid and traces it in 3D.

**The graph as a picture.** The canvas needs a running kernel.
`draw_block_graph(graph)` draws a document, finished or not, once, as a picture
that stays in a saved notebook. It is a function and not a block, which would
have to be in the graph it draws. A layout's table cut into pages is drawn a
page below another, each past the first under its title, as the canvas shows
one page at a time.

**The agent's graph.** An agent builds by `block_run`, wiring outputs by
handle (`blocks`); the blocks' store records each call, so `block_graph`
writes the agent's work as a graph document: a call a node (named after its
object's `name`, or its block, by `free_id`), a handle a wire, every other
input as the agent gave it. It is checked as it is written, opens on the
canvas laid out by its wires, and compiles to a notebook giving the agent's
values. A list mixing handles and literals is refused with the reason, as a
graph cannot say it.

**Hosts.** Three views draw with the same page module and send the same
messages to a `GraphEditor`:

- a notebook cell: `graph_editor()`, an `anywidget` widget; the runner lives
  in the notebook's kernel;
- a VS Code editor for `*.graph.json`: the extension in `src-vscode/scene-editor`
  (with the scene builder's editor) starts `graph.server` with the interpreter
  the Python extension selected, and speaks JSON lines to it, as for a scene.
  No notebook kernel is involved: the runner lives in the server's process, a
  long node goes to a worker process (`LocalProcessExecutor`), and the page
  polls while it runs. The document is the file: an edit is written into it,
  a selection or a run is not, and an edit from elsewhere is loaded back. New,
  Open and Save are VS Code's; Compile offers to open the notebook it wrote;
  a fresh node's computed scene opens in the scene builder's editor, as a
  copy written beside the graph (`<graph>.<node>.scene.json`);
- a solveit dialog: `web.Views.graph()`, the page served by HTTP routes in
  the kernel's app.

The VS Code editor does not drive a notebook's kernel. Another extension can
reach only a kernel the person has already started for an open notebook, and
run code in it (the Jupyter extension's `kernels.getKernel`); widgets' messages
are not part of that. A graph's results belong to its editor while it is
open; the compiled notebook is how they reach a notebook.

## Concepts this component realises

| Concept | How |
|---|---|
| `KA10` | A graph runs only as its compiled notebook. |
| `KA9` | A literal is parsed by its block's input type, at the boundary. |
| `KD7` | The compiled notebook runs in the kernel everything else uses. |

## Modules

| File | What it holds |
|---|---|
| `graph/document.py` | `check_graph` (the checks; the run order), `load_graph`, `save_graph`, `new_graph`, `GraphError`, the wire helpers, `free_id` (a node id from a name), `GRAPH_VERSION` and `SUPPORTED_VERSIONS`. |
| `graph/compile.py` | `compile_graph` (a document to nbformat 4 JSON), `compile_script` (the same as a script), `node_source`, `write_notebook`. |
| `graph/preview.py` | `Preview`: the optics a graph makes, drawn and quickly traced as it is edited; `wired_into`, the live values wired into a node (which `Block.choices` are worked out from). |
| `graph/scene_canvas.py` | `SceneCanvas`: the preview's scene drawn as the scene builder draws it (`show`, `state`, `view`), and a drag on it carried into the node's inputs (`drag`); `CanvasError`. |
| `graph/runner.py` | `GraphRunner` (start, advance, run; stale, estimate_s; outputs, values), `RunReport`, `NodeRun`, `RunnerError`, `ESTIMATES`, `MEASURED` (a trace's pilot), `run_node_job` (the executor's procedure). |
| `graph/editor.py` | `GraphEditor` (the canvas's model: messages, undo, open, save, compile; the state the view draws), `EditorError`; `PALETTE_GROUPS`, the palette's groups of functions in order: axes, placing elements, what an element works out, scene and trace, readings, views, safety, tolerances and cost; then recipes and primitives. |
| `graph/widget.py` | `graph_editor`: the `anywidget` view (the `widgets` extra), its page module and style. |
| `graph/layout.py` | `LAYOUTS`, `arrange` (a document's nodes in its layout's table), `route` (the wires between the rows and columns), `column_of` (a block's column). |
| `graph/templates.py` | `TEMPLATES`, `template` (a new document begun from one), `add_template` (one put into a graph, which feeds it), `blocks_for` (the blocks a blank takes), `choose` (fills a blank). |
| `graph/picture.py` | `draw_block_graph`: a document, or an editor's, as a picture; a table's pages one below another. |
| `graph/server.py` | `python -m ray_tracing_shapely.graph.server`: one editor and its runner served on standard input and output, in JSON lines (`builder.server.serve_lines`), for the VS Code editor. The editor's messages less new, open and save, plus `hello` (the page), `load_text` (a document's text as the graph) `refresh` and `open_scene` (a fresh node's scene written to a file for the scene editor). A reply carries the document's text only when the graph changed, and never after a text it could not read; `compiled`, the notebook a compile wrote, and `scene`, the scene file to open, once each. |

## What it needs from elsewhere

- `blocks`: `get_block` and each block's ports, the value types' `parse` and
  `accepts`, and `call_block` with `wired`, which the compiled notebook calls.
- `flows`: `executors` (`Job`, an executor's five calls) and `budgets` (the
  trace's estimate) for long nodes, imported only when a node is long; the
  widget's `find_files`, the graph files the toolbar offers.
- `builder`: the scene builder the widget's `open_scene` opens, and
  `serve_lines`, the JSON-lines loop both servers answer with.

## Promises this component makes and relies on

| Contract | Role |
|---|---|
| `C-GRAPH-01` | **Owns** it. A document carries its version; one outside the range is refused. |
| `C-GRAPH-02` | **Owns** it. A wire is checked by the blocks' rule; the compiled graph equals the blocks run directly. |
| `C-UNITS-02` | **Relies on** it. A quantity in a document is the unit-bearing text that contract fixes. |

## How it is shipped

In the core distribution, beside `blocks`, and needs what it needs (the
`radiometry` extra); the widget needs the `widgets` extra, which brings
`radiometry` with it, imported only when one is made (the `web` extra likewise). The core never imports this package.
