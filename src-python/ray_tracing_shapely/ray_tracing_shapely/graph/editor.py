"""
Python-specific module: graph editor
Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

===============================================================================
GraphEditor -- the graph canvas's model: every rule in Python, no view
===============================================================================
A view (the notebook widget, later a VS Code editor) draws what `state()`
returns and sends back what the person did, as messages (`handle`). The
document it edits is the graph document of `graph.document`; every change is
checked by `check_graph(..., complete=False)`, the compiler's own rule less
the inputs not given yet, and a change it refuses leaves the document as it
was, the reason in ``state()["error"]``.

Messages (JSON):

- ``{"type": "add", "block", "at"?: [x, y], "id"?}``: a node of a block; its
  id made from the block's name unless given, its place moved aside from a
  node already there. The new node is selected.
- ``{"type": "move", "id", "at": [x, y]}``; ``{"type": "delete", "id"}``,
  which takes the wires from it away too; ``{"type": "rename", "id", "to"}``,
  which renames the wires from it too.
- ``{"type": "set", "id", "input", "value"}``: an input's JSON value; ``null``
  takes it away, so the block's default applies. A wired input set so loses
  its wire.
- ``{"type": "connect", "from": "<node>.<output>", "to": "<node>.<input>"}``:
  a wire. Into a list input it is added to the list's wires; into another, it
  takes the place of what was there. Refused when the input's type does not
  accept the output's, or when it would close a cycle.
- ``{"type": "disconnect", "to": "<node>.<input>", "index"?}``: a wire taken
  away, or one item of a list of wires.
- ``{"type": "preview", "on": bool}``: the live preview of the optics (`graph.preview`) in the state, or not.
- ``{"type": "scene_view", "fit"? | "zoom", "x", "y" | "pan": [dx, dy]}``: the preview's scene canvas
  (`graph.scene_canvas`) fitted, zoomed about a point, or panned.
- ``{"type": "scene_drag", "x0", "y0", "x1", "y1", "target"? | "axis"?}``: an object dragged on the scene canvas,
  from where it was pressed to where it was let go (scene units), carried into its node's inputs as one change
  (one undo); its node selected. Refused with the reason when the node cannot take it.
- ``{"type": "select", "id": <id | null>}``; ``{"type": "notes", "text"}``.
- ``{"type": "page", "id", "page": <n | null>}``: a node (or a blank) put on a page, one past the last making a new
  one; null, back on the page its layout gives it. ``{"type": "rename_page", "page", "title"}``. ``add`` takes a
  ``page`` too, which a graph drawn freely puts the node on. Pages are drawing only (`graph.layout`): a wire between
  two pages is the same wire, and the state gives each wire's two pages and each page what comes in and goes out.
- ``{"type": "layout", "name": <name | null>}``: the nodes kept in a layout's
  table (`graph.layout`), where each kind of block has its column; null, drawn
  freely again, each where it stands. In a layout, a node added goes to its
  place, and one moved goes up or down in its column.
- ``{"type": "template", "name"}``: a template's graph (`graph.templates`)
  put into an empty one, or added to one with blocks, which then feeds it. ``{"type": "choose", "id": <blank>, "block"}`` fills
  a blank of it. A blank is selected, moved and deleted as a node is.
- ``{"type": "undo"}``, ``{"type": "redo"}``.
- ``{"type": "new"}``, ``{"type": "open", "path"}``, ``{"type": "save",
  "path"}``: the graph file. A graph is saved as drawn, unfinished or not; a
  node without a place is laid out by its wires when opened.
- ``{"type": "compile", "path"}``: the notebook (`compile.write_notebook`),
  only of a graph with every required input given.
- ``{"type": "run"}``: the stale nodes run (`runner.GraphRunner`), as far as
  they go without waiting; a long node goes to the runner's executor, and
  ``{"type": "poll"}`` takes the run on once its job has ended. Each node's
  ``status`` says whether it is fresh, stale, running or failed; the
  selected node's computed ``values`` are its outputs' JSON, shortened; a
  fresh node's ``picture`` is the SVG text its block made, if it makes one.

**Wires are numbered,** as in a distribution board: an output that feeds
anything has a number, its ``net``, and every wire from it carries that number
at both ends. Each end also names what is at the other: an output's ``to``, an
input's ``wired``. An input fed by several wires has a row for each.

What a node shows: each output, and each input that is given, required, or of
a type some block's output can feed. The rest are its form's fields only.
===============================================================================
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from ..blocks import catalogue, get_block
from ..blocks.types import BlockTypeError, ListOf, Optional_, ValueType
from .compile import write_notebook
from .layout import LAYOUTS, NODE_WIDTH as _NODE_WIDTH, PAGE_TITLES, Table, arrange, given_page, layout_of, route
from .templates import TEMPLATES, add_template, blocks_for, choose, rename_in_slots
from .preview import Preview
from .scene_canvas import CanvasError
from .runner import GraphRunner, RunnerError
from .document import GraphError, check_graph, free_id, is_wire, new_graph, wire_source, wires_of

#: The palette's groups, in its order.
PALETTE_KINDS = ("function", "recipe", "primitive")
#: The functions' groups, in the palette's order: the axes first, as a design starts from one. A function in none (a
#: satellite's, a new one) goes in the last, "Other functions"; each group keeps the order given here.
PALETTE_GROUPS = (
    ("Axes", ("axis", "axis_at", "fold", "split", "axis_crossing", "across_axis")),
    ("Placing elements", ("on_axis", "layer_on", "array_of", "list_of", "KohlerPlatePair", "PeriodicKohlerPlatePair")),
    ("Working the glass", ("mill_groove", "glass_tolerance_cost", "prism_tolerance_cost", "polishing_time",
                           "edge_chip")),
    ("What an element works out", ("places_of", "worked_out", "length_of", "angle_of", "number_of", "curve_points")),
    ("Scene and trace", ("slice_rayfile", "source_from_slice", "assemble", "trace", "sweep", "to_3d", "trace_3d", "step_file")),
    ("Readings", ("detector_reading", "physical_reading", "evenness", "far_field", "beam_metrics", "which_way",
                  "seems_from", "probes", "flow_lines", "reading_3d", "light_by_face_3d")),
    ("Views", ("scene_view", "view_3d")),
    ("Lens design", ("brick", "rule_lens", "rule_lens_search", "matrix_sheet", "cardinal_points")),
    ("Nonimaging bricks", ("face_brick", "tir_cup_faces", "join_faces")),
    ("LED library", ("find_led", "open_led")),
    ("Claims", ("check_against", "value_at", "combine_numbers", "table_difference")),
    ("Safety, tolerances and cost", ("apparent_source", "hazard_weighted", "hazard_weighted_radiance", "classify_iec62471", "classify_iec60825_1", "eye_exposure", "irradiance_per_watt", "tolerance_sensitivity", "part_estimate",
                                     "cost_of_light")),
    ("The cost of a moulded optic", ("cooling_time", "cooling_fem", "cycle_time", "drying", "cost_inputs", "tooling_cost",
                                     "moulding_cost", "coating_cost", "part_cost", "capacity", "yield_from_samples",
                                     "yield_cost", "cavity_choice", "cost_sensitivity", "cost_band", "module_cost")),
)
#: Where a node is placed when the view gives no place, and how far apart laid-out nodes are.
_ORIGIN, _COLUMN, _ROW, _GAP = (40.0, 40.0), 260.0, 140.0, 24.0
#: A node as drawn: its width, its heading (its id over its block's name), a port's row, its picture. `widget` has the same
#: numbers.
NODE_WIDTH, NODE_HEAD, PORT_ROW, PICTURE_HEIGHT = _NODE_WIDTH, 38.0, 18.0, 120.0


def node_height(rows: int) -> float:
    """How tall a node with so many rows of ports is drawn: its outputs, then its inputs."""
    return NODE_HEAD + PORT_ROW * max(1, rows) + 6.0


def port_rows(wires: int) -> int:
    """How many rows an input takes that so many wires feed."""
    return max(1, wires)


#: How tall a blank is drawn.
SLOT_HEIGHT = 74.0


class EditorError(ValueError):
    """A message the editor cannot apply, with the reason."""


def _split(end: Any, what: str) -> tuple:
    if not isinstance(end, str) or "." not in end:
        raise EditorError(f"{what} is '<node>.<port>', got {end!r}")
    node, _, port = end.partition(".")
    return node, port


def _accepts(target: ValueType, source: ValueType) -> bool:
    """Whether an output of type ``source`` can be wired into an input of type ``target``."""
    if target.accepts(source):
        return True
    return isinstance(target, ListOf) and target.inner.accepts(source)


class GraphEditor:
    """A graph document, edited by messages, with undo.

    Args:
        doc: The document to edit; a new one if not given.
        path: A graph file to open instead.
        runner: What runs the graph; one with no executor if not given, so a long node is refused
            with its estimate.
        preview: Whether the state carries the live preview of the optics (`graph.preview`); a page turns it on and
            off with the ``preview`` message.
    """

    def __init__(self, doc: Optional[Dict[str, Any]] = None, path: Optional[str] = None,
                 runner: Optional[GraphRunner] = None, preview: bool = False) -> None:
        self.runner = runner if runner is not None else GraphRunner()
        self.preview: Optional[Preview] = Preview() if preview else None
        self._chooser: Optional[Preview] = None        # works out choices when there is no preview
        self._offered: Dict[str, Any] = {}             # a node's choices, by what they were worked out from
        self.doc: Dict[str, Any] = new_graph()
        self.path: Optional[str] = None
        self.selected: Optional[str] = None
        self.error: Optional[str] = None
        self.notice: Optional[str] = None
        #: The notebook the last message compiled to, for a host that opens it; None otherwise.
        self.compiled: Optional[str] = None
        self._undo: List[Dict[str, Any]] = []
        self._redo: List[Dict[str, Any]] = []
        self._output_types = [get_block(b["name"]).outputs for b in catalogue()]
        if path is not None:
            self._open(path)
        elif doc is not None:
            self._load(copy.deepcopy(doc))

    # --- the document --------------------------------------------------------------

    def document(self) -> Dict[str, Any]:
        """A copy of the document as it stands."""
        return copy.deepcopy(self.doc)

    def _node(self, nid: Any, doc: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        for node in (doc or self.doc)["nodes"]:
            if node["id"] == nid:
                return node
        raise EditorError(f"no node {nid!r}; nodes: {', '.join(n['id'] for n in (doc or self.doc)['nodes']) or 'none'}")

    def _new_id(self, block: str) -> str:
        return free_id(block, (n["id"] for n in [*self.doc["nodes"], *self._slots()]))

    def _slots(self, doc: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """The blanks still to be filled."""
        return (self.doc if doc is None else doc).get("slots") or []

    def _slot(self, sid: Any, doc: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        return next((s for s in self._slots(doc) if s["id"] == sid), None)

    def _commit(self, doc: Dict[str, Any]) -> None:
        """Check ``doc`` as a draft and make it the document; refused, the document stays."""
        check_graph(doc, complete=False)
        self._to_layout(doc)
        self._undo.append(self.doc)
        self._redo.clear()
        self.doc = doc

    def _load(self, doc: Dict[str, Any]) -> None:
        check_graph(doc, complete=False)
        doc.setdefault("notes", "")
        if layout_of(doc) is None:
            self._lay_out(doc)
        else:
            self._to_layout(doc)
        self.doc, self.selected = doc, None
        self._undo.clear()
        self._redo.clear()

    @staticmethod
    def _upstream(doc: Dict[str, Any]) -> Dict[str, Set[str]]:
        return {n["id"]: {wire_source(w)[0] for v in n.get("inputs", {}).values() for w in wires_of(v)}
                for n in doc["nodes"]}

    def _lay_out(self, doc: Dict[str, Any]) -> None:
        """Give a place to each node without one: its column by the wires feeding it."""
        ups = self._upstream(doc)
        depth: Dict[str, int] = {}

        def depth_of(nid: str) -> int:
            if nid not in depth:
                depth[nid] = 0
                depth[nid] = 1 + max((depth_of(u) for u in ups[nid] if u in ups), default=-1)
            return depth[nid]

        below: Dict[int, float] = {}
        for node in [*self._slots(doc), *doc["nodes"]]:
            if node.get("at") is None:
                col = depth_of(node["id"]) if "block" in node else 0
                y = below.get(col, _ORIGIN[1])
                node["at"] = [_ORIGIN[0] + col * _COLUMN, y]
                below[col] = y + self._room_for(node) + _GAP

    def _to_layout(self, doc: Dict[str, Any]) -> None:
        """Put each node in its place, when the document has a layout."""
        table = self.table(doc)
        if table is not None:
            for node in [*doc["nodes"], *self._slots(doc)]:
                node["at"] = table.at[node["id"]]

    def table(self, doc: Optional[Dict[str, Any]] = None) -> Optional[Table]:
        """The table the nodes stand in, or None for a graph drawn freely."""
        doc = self.doc if doc is None else doc
        return None if layout_of(doc) is None else arrange(doc, self._room_for)

    def _room_for(self, node: Dict[str, Any]) -> float:
        """How tall a node gets: with the ports it shows, and the picture it may make. A blank has neither."""
        if "block" not in node:
            return SLOT_HEIGHT
        block, given = get_block(node["block"]), node.get("inputs", {})
        ins = sum(port_rows(len(list(wires_of(given.get(p.name))))) for p in self._shown(block, given))
        picture = any(p.type.name == "picture" for p in block.outputs)
        return node_height(ins + len(block.outputs)) + (PICTURE_HEIGHT if picture else 0.0)

    def _shown(self, block: Any, given: Dict[str, Any]) -> List[Any]:
        """The inputs a node shows."""
        needed, idle = block.needed(given), block.idle(given)
        return [p for p in block.inputs if p.name in given or p.name in needed
                or (self._feedable(p.type) and p.name not in idle)]

    # --- messages ------------------------------------------------------------------

    def handle(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Apply one message; the new state. A refusal is kept in ``state()["error"]``."""
        self.error, self.notice, self.compiled = None, None, None
        kind = (message or {}).get("type")
        apply = getattr(self, f"_on_{kind}", None) if isinstance(kind, str) else None
        try:
            if apply is None:
                raise EditorError(f"no message type {kind!r}")
            apply(message)
        except (EditorError, GraphError, BlockTypeError, RunnerError) as e:
            self.error = str(e)
        except (OSError, json.JSONDecodeError) as e:
            self.error = f"{type(e).__name__}: {e}"
        return self.state()

    def _on_add(self, m: Dict[str, Any]) -> None:
        block = get_block(m.get("block")) if isinstance(m.get("block"), str) else None
        if block is None:
            raise EditorError(f"add needs a block name, got {m.get('block')!r}")
        nid = m.get("id") or self._new_id(block.name)
        at = m.get("at") or [_ORIGIN[0], _ORIGIN[1] + _ROW * len(self.doc["nodes"])]
        x, y = float(at[0]), float(at[1])
        if layout_of(self.doc) is not None:
            y = 1e9                                     # the last of its column
        while any(abs(n["at"][0] - x) < 20 and abs(n["at"][1] - y) < 20 for n in self.doc["nodes"] if n.get("at")):
            x, y = x + 30, y + 30                       # not on top of a node already there
        doc = self.document()
        doc["nodes"].append({"id": nid, "block": block.name, "inputs": {}, "at": [x, y]})
        page = m.get("page")
        if layout_of(self.doc) is None and isinstance(page, int) and not isinstance(page, bool) and page > 1:
            doc["nodes"][-1]["page"] = min(page, len(self.pages()) + 1)
        self._commit(doc)
        self.selected = nid

    def _on_move(self, m: Dict[str, Any]) -> None:
        at = m.get("at")
        if not (isinstance(at, (list, tuple)) and len(at) == 2):
            raise EditorError(f"move needs at: [x, y], got {at!r}")
        doc = self.document()
        (self._slot(m.get("id"), doc) or self._node(m.get("id"), doc))["at"] = [float(at[0]), float(at[1])]
        self._commit(doc)

    def _on_template(self, m: Dict[str, Any]) -> None:
        doc = self.document()
        started = not (doc["nodes"] or self._slots())
        wired = add_template(doc, m.get("name"), self.selected)
        if layout_of(doc) is None:
            self._lay_out(doc)
        self._commit(doc)
        self.selected = None
        if not started:
            self.notice = "; ".join(f"{to} is fed by {src}" if src else f"nothing here can feed {to}: wire it"
                                    for to, src in wired.items()) or None

    def _on_choose(self, m: Dict[str, Any]) -> None:
        doc = self.document()
        choose(doc, m.get("id"), m.get("block"))
        if layout_of(doc) is None:
            self._lay_out(doc)
        self._commit(doc)
        self.selected = m["id"]

    def _on_delete(self, m: Dict[str, Any]) -> None:
        doc = self.document()
        if self._slot(m.get("id"), doc) is not None:
            doc["slots"] = [s for s in doc["slots"] if s["id"] != m["id"]]
            if not doc["slots"]:
                del doc["slots"]
            self._commit(doc)
            self._keep_selection()
            return
        gone = self._node(m.get("id"), doc)["id"]
        doc["nodes"] = [n for n in doc["nodes"] if n["id"] != gone]
        for node in doc["nodes"]:
            inputs = node.get("inputs", {})
            for name, value in list(inputs.items()):
                if is_wire(value) and wire_source(value)[0] == gone:
                    del inputs[name]
                elif isinstance(value, list) and any(is_wire(v) for v in value):
                    kept = [v for v in value if wire_source(v)[0] != gone]
                    if kept:
                        inputs[name] = kept
                    else:
                        del inputs[name]
        self._commit(doc)
        if self.selected == gone:
            self.selected = None

    def _on_rename(self, m: Dict[str, Any]) -> None:
        doc = self.document()
        old, new = self._node(m.get("id"), doc)["id"], m.get("to")
        if new == old:
            return
        self._node(old, doc)["id"] = new
        rename_in_slots(doc, old, new)
        for node in doc["nodes"]:
            change = node.get("inputs", {}).get("change")
            if get_block(node["block"]).reruns and isinstance(change, str) and change.startswith(f"{old}."):
                node["inputs"]["change"] = new + change[len(old):]
            for name, value in node.get("inputs", {}).items():
                for w in wires_of(value):
                    src, out = wire_source(w)
                    if src == old:
                        w["from"] = f"{new}.{out}"
        self._commit(doc)
        if self.selected == old:
            self.selected = new

    def _input(self, node: Dict[str, Any], name: Any) -> Any:
        block = get_block(node["block"])
        name = block.old_names.get(name, name) if isinstance(name, str) else name
        port = next((p for p in block.inputs if p.name == name), None)
        if port is None:
            raise EditorError(f"{node['id']}: {block.name} has no input {name!r}; "
                              f"inputs: {', '.join(p.name for p in block.inputs)}")
        return port

    def _on_set(self, m: Dict[str, Any]) -> None:
        doc = self.document()
        node = self._node(m.get("id"), doc)
        port = self._input(node, m.get("input"))
        inputs = node.setdefault("inputs", {})
        if m.get("value") is None or m.get("value") == "":
            inputs.pop(port.name, None)
        else:
            inputs[port.name] = m["value"]
        self._commit(doc)

    def _on_connect(self, m: Dict[str, Any]) -> None:
        src, out = _split(m.get("from"), "a wire's from")
        dst, name = _split(m.get("to"), "a wire's to")
        doc = self.document()
        node = self._node(dst, doc)
        port = self._input(node, name)
        if src == dst:
            raise EditorError(f"{dst}.{name}: a node's output cannot feed its own input")
        wire = {"from": f"{src}.{out}"}
        inputs = node.setdefault("inputs", {})
        current = inputs.get(name)
        if isinstance(port.type, ListOf):
            wires = [w for w in current if is_wire(w)] if isinstance(current, list) else []
            if wire in wires:
                raise EditorError(f"{dst}.{name}: already wired from {wire['from']!r}")
            inputs[name] = wires + [wire]
        else:
            inputs[name] = wire
        self._commit(doc)

    def _on_disconnect(self, m: Dict[str, Any]) -> None:
        dst, name = _split(m.get("to"), "a wire's to")
        doc = self.document()
        node = self._node(dst, doc)
        self._input(node, name)
        inputs = node.get("inputs", {})
        current = inputs.get(name)
        index = m.get("index")
        if isinstance(current, list) and index is not None:
            if not (isinstance(index, int) and 0 <= index < len(current)):
                raise EditorError(f"{dst}.{name}: no wire {index!r}; it has {len(current)}")
            del current[index]
            if not current:
                del inputs[name]
        elif current is not None and next(wires_of(current), None) is not None:
            del inputs[name]
        else:
            raise EditorError(f"{dst}.{name} has no wire")
        self._commit(doc)

    def _on_preview(self, m: Dict[str, Any]) -> None:
        if m.get("on") is False:
            self.preview = None
        elif self.preview is None:
            self.preview = Preview()

    def _canvas(self) -> Any:
        if self.preview is None:
            raise EditorError("the scene is drawn by the preview: turn Preview on")
        self.preview.of(self.doc)                     # the scene as the document stands
        return self.preview.canvas

    def _on_scene_view(self, m: Dict[str, Any]) -> None:
        try:
            self._canvas().view(m)
        except CanvasError as exc:
            raise EditorError(str(exc)) from None

    def _on_scene_drag(self, m: Dict[str, Any]) -> None:
        doc = self.document()
        try:
            nid, done = self._canvas().drag(doc, m, self.preview.runner.namespace)
        except CanvasError as exc:
            raise EditorError(str(exc)) from None
        except (KeyError, TypeError, ValueError) as exc:
            raise EditorError(f"scene_drag needs x0, y0, x1 and y1 as numbers: {exc}") from None
        self.selected = nid
        if done:
            self._commit(doc)
            self.notice = "; ".join(done)

    def _choices(self, node: Dict[str, Any]) -> Dict[str, Any]:
        """The values offered for the selected node's inputs that its block works out from the others (`Block.choices`):
        input -> the list, or ``{"error": why}`` when they cannot be had yet. Worked out again whenever what they stand on
        changes, by the preview's runner (Run's results are left alone)."""
        block = get_block(node["block"])
        if not block.choices:
            return {}
        given = node.get("inputs") or {}
        if self.preview is None and self._chooser is None:
            self._chooser = Preview()                 # its runner only: nothing is drawn
        wired = (self.preview or self._chooser).wired_into(self.doc, node["id"])
        live: Dict[str, Any] = {p.name: None for p in block.inputs}
        for p in block.inputs:
            if p.name in wired:
                live[p.name] = p.type.receive(wired[p.name])
            elif given.get(p.name) is not None and not any(True for _ in wires_of(given[p.name])):
                try:
                    live[p.name] = p.type.parse(copy.deepcopy(given[p.name]), p.name)
                except BlockTypeError:
                    pass
        out: Dict[str, Any] = {}
        for name, offer in block.choices.items():
            key = json.dumps([node["id"], name, {k: v for k, v in given.items() if k != name}, sorted(wired)], sort_keys=True,
                             default=str) + str([id(v) for v in wired.values()])
            kept = self._offered.get((node["id"], name))
            waiting = sorted({wire_source(w)[0] for k, v in given.items() if k != name and k not in wired for w in wires_of(v)})
            if waiting:
                out[name] = {"error": f"waiting for {', '.join(waiting)}: give it its inputs"}
                continue
            if kept is None or kept[0] != key:
                try:
                    kept = (key, list(offer({**live, name: None})))
                except Exception as exc:  # noqa: BLE001 -- no choices yet is said, never a broken canvas
                    kept = (key, {"error": str(exc)})
                self._offered[(node["id"], name)] = kept
            out[name] = kept[1]
        return out

    def _preview_state(self) -> Optional[Dict[str, Any]]:
        if self.preview is None:
            return None
        try:
            return self.preview.of(self.doc)
        except Exception as exc:  # noqa: BLE001 -- the preview must never take the canvas with it
            return {"scene": None, "drawn": [], "waiting": [], "traced": False, "error": f"{type(exc).__name__}: {exc}"}

    def _on_select(self, m: Dict[str, Any]) -> None:
        nid = m.get("id")
        self.selected = None if nid is None else (self._slot(nid) or self._node(nid))["id"]

    def _on_page(self, m: Dict[str, Any]) -> None:
        page, count = m.get("page"), len(self.pages())
        if page is not None and not (isinstance(page, int) and not isinstance(page, bool) and 1 <= page <= count + 1):
            raise EditorError(f"page must be a page from 1 to {count + 1} (a new one), or null, got {page!r}")
        doc = self.document()
        node = self._slot(m.get("id"), doc) or self._node(m.get("id"), doc)
        if page is None:
            node.pop("page", None)
        else:
            node["page"] = page
        self._commit(doc)

    def _on_rename_page(self, m: Dict[str, Any]) -> None:
        page, count = m.get("page"), len(self.pages())
        if not (isinstance(page, int) and not isinstance(page, bool) and 1 <= page <= count):
            raise EditorError(f"rename_page: no page {page!r}; pages: 1 to {count}")
        doc = self.document()
        titles = list(doc.get("pages") or [])
        titles += [""] * (page - len(titles))
        titles[page - 1] = str(m.get("title") or "").strip()
        while titles and not titles[-1]:
            titles.pop()
        if titles:
            doc["pages"] = titles
        else:
            doc.pop("pages", None)
        self._commit(doc)

    def page_of(self, table: Optional[Table] = None) -> Dict[str, int]:
        """Each node's page, and each blank's, from 1: the layout's, or the one it was put on."""
        if table is None and layout_of(self.doc) is not None:
            table = self.table()
        if table is not None:
            return dict(table.page)
        return {n["id"]: given_page(n) or 1 for n in [*self.doc["nodes"], *self._slots()]}

    def pages(self, table: Optional[Table] = None) -> List[str]:
        """The pages' titles: those the document gives, else the layout's (when it cuts the table), else "Page n"."""
        table = self.table() if table is None and layout_of(self.doc) is not None else table
        count = max([len(table.pages) if table is not None else 1, *self.page_of(table).values()])
        given = list(self.doc.get("pages") or [])
        cut = table is not None and len(table.pages) > 1
        return [given[k] if k < len(given) and given[k] else
                (PAGE_TITLES[k] if cut and k < len(PAGE_TITLES) else f"Page {k + 1}") for k in range(count)]

    def _on_notes(self, m: Dict[str, Any]) -> None:
        doc = self.document()
        doc["notes"] = str(m.get("text") or "")
        self._commit(doc)

    def _on_layout(self, m: Dict[str, Any]) -> None:
        doc = self.document()
        doc.pop("layout", None)
        if m.get("name") is not None:
            doc["layout"] = m["name"]
        self._commit(doc)

    def _on_undo(self, _m: Dict[str, Any]) -> None:
        if not self._undo:
            raise EditorError("nothing to undo")
        self._redo.append(self.doc)
        self.doc = self._undo.pop()
        self._keep_selection()

    def _on_redo(self, _m: Dict[str, Any]) -> None:
        if not self._redo:
            raise EditorError("nothing to redo")
        self._undo.append(self.doc)
        self.doc = self._redo.pop()
        self._keep_selection()

    def _keep_selection(self) -> None:
        if self.selected not in {n["id"] for n in [*self.doc["nodes"], *self._slots()]}:
            self.selected = None

    def _path(self, m: Dict[str, Any]) -> str:
        path = m.get("path") or self.path
        if not isinstance(path, str) or not path:
            raise EditorError("a path is needed")
        return path

    def _on_new(self, _m: Dict[str, Any]) -> None:
        self._load(new_graph())
        self.path = None

    def _open(self, path: str) -> None:
        self._load(json.loads(Path(path).read_text(encoding="utf-8")))
        self.path = str(path)

    def _on_open(self, m: Dict[str, Any]) -> None:
        self._open(self._path(m))
        self.notice = f"opened {self.path}"

    def _on_save(self, m: Dict[str, Any]) -> None:
        path = self._path(m)
        check_graph(self.doc, complete=False)
        Path(path).write_text(json.dumps(self.doc, indent=2) + "\n", encoding="utf-8")
        self.path = path
        missing = self.missing()
        self.notice = f"saved {path}" + (f"; not finished: {'; '.join(missing)}" if missing else "")

    def _on_compile(self, m: Dict[str, Any]) -> None:
        path = m.get("path")
        if not path:
            if not self.path:
                raise EditorError("compile needs a path for the notebook, or save the graph first")
            path = re.sub(r"(\.graph)?\.json$", "", self.path) + ".ipynb"
        title = Path(self.path).name if self.path else None
        written = write_notebook(self.doc, path, title)
        self.compiled = str(written)
        self.notice = f"compiled to {written} ({len(self.doc['nodes'])} nodes)"

    def _on_run(self, _m: Dict[str, Any]) -> None:
        missing = self.missing()
        if missing:
            raise EditorError(f"the graph is not finished: {'; '.join(missing)}")
        self._after_run(self.runner.start(self.document()))

    def _on_poll(self, _m: Dict[str, Any]) -> None:
        if self.runner.report is None:
            return
        self._after_run(self.runner.advance())

    def _after_run(self, report: Any) -> None:
        failed = report.failed()
        if failed is not None:
            self.error = f"{failed.node}: {failed.error}"
        elif report.done:
            ran = report.ran()
            self.notice = f"ran {', '.join(ran)}" if ran else "nothing to run: every node is fresh"
        else:
            self.notice = f"waiting on {', '.join(self.runner.waiting)}"

    # --- what the view draws -------------------------------------------------------

    def _statuses(self, finished: bool) -> Dict[str, Dict[str, Any]]:
        """Each node's run status: fresh, stale, running or failed (with the reason); a fresh one's warnings."""
        report = self.runner.report
        stale = set(self.runner.stale(self.doc)) if finished else {n["id"] for n in self.doc["nodes"]}
        out = {}
        for node in self.doc["nodes"]:
            nid = node["id"]
            run = report.nodes.get(nid) if report is not None else None
            if nid in self.runner.waiting:
                out[nid] = {"status": "running", "where": run.where if run else None}
            elif run is not None and run.state == "failed" and nid in stale:
                out[nid] = {"status": "failed", "error": run.error}
            else:
                out[nid] = {"status": "stale" if nid in stale else "fresh"}
                if nid not in stale:
                    out[nid]["warnings"] = self.runner.warnings.get(nid, [])
        return out

    def _values(self, nid: str) -> Optional[Dict[str, str]]:
        """The selected node's outputs as JSON text, shortened, when it is fresh."""
        try:
            values = self.runner.values(self.doc, nid)
        except (RunnerError, BlockTypeError):
            return None
        out = {}
        for name, value in values.items():
            if isinstance(value, str) and "<svg" in value[:500]:
                out[name] = "a picture"
                continue
            text = json.dumps(value)
            out[name] = text if len(text) <= 120 else text[:117] + "..."
        return out

    def _picture(self, nid: str) -> Optional[str]:
        """A fresh node's picture (SVG text), when its block makes one."""
        name = next((p.name for p in get_block(self._node(nid)["block"]).outputs if p.type.name == "picture"), None)
        if name is None:
            return None
        try:
            return self.runner.outputs(nid)[name].svg
        except RunnerError:
            return None

    def missing(self) -> List[str]:
        """The blanks not filled yet, and the required inputs not given, one line each."""
        out = [f"{s['id']}: choose {s['title']}" for s in self._slots()]
        for node in self.doc["nodes"]:
            block = get_block(node["block"])
            given = node.get("inputs", {})
            need = block.needed(given)
            if need:
                ways = [" and ".join(w) for w in block.either if w != need and w[0] not in given]
                out.append(f"{node['id']} needs {', '.join(need)}" + (f", or {ways[0]}" if ways and block.either[0] == need else ""))
        return out

    def _feedable(self, t: ValueType) -> bool:
        """Whether some block's output can feed ``t``; a JSON input, which takes anything, counts only when given."""
        if (t.inner if isinstance(t, Optional_) else t).name == "json":
            return False
        return any(_accepts(t, p.type) for outputs in self._output_types for p in outputs)

    def palette(self) -> List[Dict[str, Any]]:
        """The blocks in groups, in order: the functions by what they are for (`PALETTE_GROUPS`, the axes first), then
        the recipes, then the primitives. Each group: its kind, its title and its blocks."""
        blocks = {b["name"]: b for b in catalogue()}
        shown = lambda names: [{"name": n, "doc": blocks[n]["doc"]} for n in names if n in blocks]  # noqa: E731
        grouped = [n for _, names in PALETTE_GROUPS for n in names]
        rest = sorted(n for n, b in blocks.items() if b["kind"] == "function" and n not in grouped)
        groups = [("function", title, names) for title, names in PALETTE_GROUPS] + [("function", "Other functions", rest)]
        groups += [(kind, kind.capitalize() + "s", sorted(n for n, b in blocks.items() if b["kind"] == kind))
                   for kind in PALETTE_KINDS if kind != "function"]
        return [{"kind": kind, "title": title, "blocks": shown(names)} for kind, title, names in groups if shown(names)]

    def _targets(self, src: str, t: ValueType, ups: Dict[str, Set[str]]) -> List[str]:
        """The inputs an output of node ``src`` and type ``t`` can be wired into: a type that accepts it, no cycle.

        A wire into a node that already feeds ``src`` would close a cycle, so ``src`` and what feeds it are left out.
        """
        feeding, todo = {src}, [src]
        while todo:
            for u in ups.get(todo.pop(), ()):
                if u not in feeding:
                    feeding.add(u)
                    todo.append(u)
        out = []
        for node in self.doc["nodes"]:
            if node["id"] in feeding:
                continue
            for p in get_block(node["block"]).inputs:
                if _accepts(p.type, t):
                    out.append(f"{node['id']}.{p.name}")
        return out

    def _slot_states(self) -> List[Dict[str, Any]]:
        """The blanks, each with the blocks it takes."""
        docs = {b["name"]: b["doc"] for b in catalogue()} if self._slots() else {}
        return [{"id": s["id"], "title": s["title"], "at": s.get("at") or list(_ORIGIN),
                 "blocks": [{"name": b, "doc": docs[b]} for b in blocks_for(s)]} for s in self._slots()]

    @staticmethod
    def _number(nodes: List[Dict[str, Any]], wires: List[Dict[str, Any]]) -> None:
        """Give each output that feeds anything a number, its wires too, and say what it feeds."""
        net = 0
        for node in nodes:
            for port in node["outputs"]:
                mine = [w for w in wires if w["from"] == f"{node['id']}.{port['name']}"]
                net += bool(mine)
                port["net"] = net if mine else None
                port["to"] = [w["to"] for w in mine]
                for w in mine:
                    w["net"] = net
        of = {w["from"]: w["net"] for w in wires}
        single = {n["id"]: len(n["outputs"]) == 1 for n in nodes}
        for node in nodes:
            for port in node["inputs"]:
                port["nets"] = [of[f] for f in port["wired"]]
                port["from_names"] = [f.split(".", 1)[0] if single[f.split(".", 1)[0]] else f for f in port["wired"]]

    def state(self) -> Dict[str, Any]:
        """What the view draws, as JSON."""
        ups = self._upstream(self.doc)
        kinds = {b["name"]: b for b in catalogue()}
        nodes, wires = [], []
        for node in self.doc["nodes"]:
            block = get_block(node["block"])
            given = node.get("inputs", {})
            offered = self._choices(node) if node["id"] == self.selected else {}
            shown, needed = {p.name for p in self._shown(block, given)}, block.needed(given)
            inputs = []
            for p in block.inputs:
                value = given.get(p.name)
                wired = [w["from"] for w in wires_of(value)] if value is not None else []
                for k, w in enumerate(wired):
                    wires.append({"from": w, "to": f"{node['id']}.{p.name}",
                                  "index": k if isinstance(value, list) else None})
                described = p.describe()
                inputs.append({**described, "required": p.required or p.name in needed, "value": None if wired else value, "wired": wired,
                               "list": isinstance(p.type, ListOf),
                               "shown": p.name in shown, **({"choices": offered[p.name]} if p.name in offered else {})})
            outputs = [{**p.describe(), "targets": self._targets(node["id"], p.type, ups)} for p in block.outputs]
            nodes.append({"id": node["id"], "block": block.name, "kind": block.kind, "doc": kinds[block.name]["doc"],
                          "origin": kinds[block.name].get("origin"), "at": node.get("at") or list(_ORIGIN),
                          "inputs": inputs, "outputs": outputs})
        self._number(nodes, wires)
        table = self.table()
        if table is not None:
            for wire, via in zip(wires, route(table, wires)):
                wire["via"] = via
        page = self.page_of(table)
        titles = self.pages(table)
        put = {n["id"]: given_page(n) is not None for n in self.doc["nodes"]}
        for n in nodes:
            n["page"], n["page_given"] = page.get(n["id"], 1), put[n["id"]]
        for w in wires:
            w["pages"] = [page.get(w["from"].split(".", 1)[0], 1), page.get(w["to"].split(".", 1)[0], 1)]
        pages = [{"page": k + 1, "title": t, "nodes": sum(1 for v in page.values() if v == k + 1),
                  "in": len({w["from"] for w in wires if w["pages"][1] == k + 1 != w["pages"][0]}),
                  "out": len({w["from"] for w in wires if w["pages"][0] == k + 1 != w["pages"][1]})}
                 for k, t in enumerate(titles)]
        missing = self.missing()
        order = None
        if not missing:
            try:
                order = check_graph(self.doc)
            except GraphError as e:                     # cannot happen after a draft check; said if it does
                missing = [str(e)]
        statuses = self._statuses(order is not None)
        for n in nodes:
            n.update(statuses[n["id"]])
            n["picture"] = self._picture(n["id"]) if n["status"] == "fresh" else None
        return {"nodes": nodes, "wires": wires, "palette": self.palette(), "notes": self.doc.get("notes", ""),
                "selected": self.selected, "missing": missing, "order": order, "error": self.error,
                "values": (self._values(self.selected) if self.selected and statuses.get(self.selected, {}).get(
                    "status") == "fresh" else None),
                "slots": [{**b, "page": page.get(b["id"], 1)} for b in self._slot_states()], "pages": pages,
                "templates": [{"name": k, "title": title} for k, (title, _) in TEMPLATES.items()],
                "waiting": self.runner.waiting, "layout": self.doc.get("layout"),
                "layouts": [{"name": x.name, "title": x.title} for x in LAYOUTS.values()],
                "table": None if table is None else table.as_dict(),
                "notice": self.notice, "path": self.path, "can_undo": bool(self._undo), "preview": self._preview_state(),
                "can_redo": bool(self._redo)}


__all__ = ["EditorError", "GraphEditor", "PALETTE_GROUPS", "PALETTE_KINDS"]
