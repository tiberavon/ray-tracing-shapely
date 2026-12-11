"""
Python-specific module: graph layouts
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
Layouts: where each kind of block goes, so graphs of one task look alike
===============================================================================
A graph document may name a layout (``"layout": "raytrace_2d"``). The canvas
then keeps its nodes in a table: a node's column follows from its block, and
its row from its wires. A layout is how a graph is drawn, never what it
computes: the compiled notebook is the same without it.

**The table of `raytrace_2d`,** a scene of optics traced in 2D:

| | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8... |
|---|---|---|---|---|---|---|---|---|
| **row 1** | the axes, one a column | | | | | | | |
| **below** | optics | placed | lines across | lights, then detectors | assemble | trace | readings, then pictures | what uses them |

- **Row 1 is the axes' own,** and is left empty when there are none.
- **A scene is a group of rows.** A graph with two `assemble` nodes has two,
  the second below the first. A node that feeds both stands in the first.
- **In a column,** lights stand above detectors and readings above pictures.
  Otherwise the order is the one they are in, so dragging a node up or down
  changes it. A node dragged out of its column goes back to it.
- **A line across stands in the row of what it places,** its light or detector.

A block this table does not name goes by what it gives: a scene entry is
placed, a scene is assembled, a reading is read. So a satellite's block has a
cell too.

**Wires** to the next column are drawn straight to it. A longer one runs in the
space between columns and between rows, which holds no node.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from ..blocks import get_block, list_blocks
from ..blocks.pairs import PAIRS
from ..blocks.types import ListOf, Optional_, ValueType
from .document import GraphError, wire_source, wires_of

#: A node's width, a column's and a row's pitch beyond it, and where the table starts.
NODE_WIDTH, COLUMN_GAP, ROW_GAP = 210.0, 92.0, 44.0
LEFT, TOP = 40.0, 60.0
#: How far from a node a wire turns, so its number is read beside its port.
CLEAR = 28.0
#: How tall row 1 is at least: an axis's node, so the rows below start in the same place with or without one.
AXIS_ROW = 116.0
#: The space under row 1, where the columns' headings are.
HEADINGS = 26.0

#: The blocks that are lights, and those that are detectors.
LIGHTS = frozenset({"PointSource", "AngleSource", "Beam", "SingleRay", "RaySetSource", "source_from_slice"})
DETECTORS = frozenset({"Detector", "Photodetector"})
#: The blocks that give the lines, or the rays, that lights and detectors are made from.
ACROSS = frozenset({"across_axis", "slice_rayfile"})

_OPTICS, _PLACED, _ACROSS, _LIGHTS, _ASSEMBLE, _TRACE, _READ, _USE = range(8)


@dataclass(frozen=True)
class Layout:
    """A named layout."""

    name: str
    title: str
    columns: Tuple[str, ...]                 # each column's heading; a further one has none


#: The layouts there are.
LAYOUTS: Dict[str, Layout] = {"raytrace_2d": Layout(
    "raytrace_2d", "2D ray tracing",
    ("optics", "placed", "lines across", "lights, detectors", "scene", "trace", "readings, pictures"))}


@dataclass
class Table:
    """A graph laid out: each node's place and cell, and the columns and rows they make."""

    at: Dict[str, List[float]]
    cell: Dict[str, Tuple[int, int]]         # node -> (row, column), from 0; row 0 is the axes'
    columns: List[Dict[str, Any]] = field(default_factory=list)      # {"x", "width", "title"}
    rows: List[Dict[str, float]] = field(default_factory=list)       # {"y", "height"}

    def as_dict(self) -> Dict[str, Any]:
        """What a view draws under the nodes."""
        return {"columns": self.columns, "rows": self.rows}


def layout_of(doc: Dict[str, Any]) -> Optional[Layout]:
    """The document's layout, or None for a graph drawn freely.

    Raises:
        GraphError: If this library has no layout of that name.
    """
    name = doc.get("layout")
    if name is None:
        return None
    list_blocks()                                     # a satellite's layouts come with its blocks
    if not isinstance(name, str) or name not in LAYOUTS:
        raise GraphError(f"no layout {name!r}; layouts: {', '.join(LAYOUTS)}")
    return LAYOUTS[name]


def _inner(t: ValueType) -> str:
    while isinstance(t, (Optional_, ListOf)):
        t = t.inner
    return t.name


def is_axis(block_name: str) -> bool:
    """Whether a block gives an axis, so that it stands in row 1."""
    return any(_inner(p.type) == "axis" for p in get_block(block_name).outputs)


def column_of(block_name: str) -> Tuple[int, int]:
    """A block's column, and its rank in it (a lower rank stands higher)."""
    if block_name in LIGHTS:
        return _LIGHTS, 0
    if block_name in DETECTORS:
        return _LIGHTS, 1
    if block_name in ACROSS:
        return _ACROSS, 0
    block = get_block(block_name)
    if block.kind in ("recipe", "primitive") or block_name in PAIRS:
        return _OPTICS, 0
    gives = {_inner(p.type) for p in block.outputs}
    for types, cell in (({"scene_entry", "scene_entries"}, (_PLACED, 0)), ({"scene"}, (_ASSEMBLE, 0)),
                        ({"trace"}, (_TRACE, 0)), ({"detector_reading"}, (_READ, 0)), ({"picture"}, (_READ, 1))):
        if gives & types:
            return cell
    return (_PLACED, 0) if block_name == "places_of" else (_USE, 0)


def _upstream(doc: Dict[str, Any]) -> Dict[str, Set[str]]:
    return {n["id"]: {wire_source(w)[0] for v in (n.get("inputs") or {}).values() for w in wires_of(v)}
            for n in doc["nodes"]}


def arrange(doc: Dict[str, Any], height: Callable[[Dict[str, Any]], float]) -> Table:
    """The document's nodes in its layout's table.

    Args:
        doc: A graph document with a layout, its wires without a cycle.
        height: How tall a node, or a blank, is drawn.
    """
    layout = layout_of(doc)
    if layout is None:
        raise GraphError("the document names no layout")
    slots = {s["id"]: s for s in doc.get("slots") or []}             # a template's blanks: nodes to come
    nodes = {**{n["id"]: n for n in doc["nodes"]}, **slots}
    index = {nid: k for k, nid in enumerate(nodes)}
    ups: Dict[str, Set[str]] = {k: set() for k in slots}
    ups.update({k: {u for u in v if u in nodes} for k, v in _upstream(doc).items()})
    axes = [n for n in nodes if n not in slots and is_axis(nodes[n]["block"])]

    def was(nid: str, i: int) -> float:
        at = nodes[nid].get("at")
        return float(at[i]) if at else float("inf")

    closure: Dict[str, Set[str]] = {}

    def feeding(nid: str) -> Set[str]:
        if nid not in closure:
            closure[nid] = set().union(*({u} | feeding(u) for u in ups[nid]))
        return closure[nid]

    cells: Dict[str, Tuple[int, int]] = {}

    def column(nid: str) -> Tuple[int, int]:
        if nid not in cells:
            if nid in slots:
                col, rank = int(nodes[nid].get("column", 0)), int(nodes[nid].get("rank", 0))
            else:
                col, rank = column_of(nodes[nid]["block"])
            for u in (u for u in ups[nid] if u not in axes):      # never left of what feeds it
                c, r = column(u)
                c += col >= _USE or c >= _USE          # what uses a reading stands right of it, and so on
                if c > col:
                    col, rank = c, r if c < _USE else 0
            cells[nid] = (col, rank)
        return cells[nid]

    body = [n for n in nodes if n not in axes]
    scenes = sorted((n for n in body if n not in slots and column_of(nodes[n]["block"])[0] == _ASSEMBLE),
                    key=lambda n: (was(n, 1), index[n]))

    def band(nid: str) -> int:
        """The scene a node is of: the first it feeds, else the first that feeds it."""
        for k, s in enumerate(scenes):
            if nid == s or nid in feeding(s):
                return k
        return next((k for k, s in enumerate(scenes) if s in feeding(nid)), 0)

    row_of: Dict[str, int] = {}
    first = 1
    for k in range(max(1, len(scenes))):
        mine = [n for n in body if band(n) == k]
        last = first
        cols = sorted({column(n)[0] for n in mine}, reverse=True)
        for c in sorted(cols, key=lambda c: (c == _PLACED, c == _OPTICS, -c)):   # right to left: a line follows its light
            here = [n for n in mine if column(n)[0] == c]

            def target(nid: str) -> float:
                return min((row_of[d] for d in mine if nid in ups[d] and d in row_of and column(d)[0] <= _LIGHTS),
                           default=float("inf"))
            free = first
            for n in sorted(here, key=lambda n: (column(n)[1], target(n) if c < _LIGHTS else 0.0, was(n, 1), index[n])):
                row = free
                if c == _ACROSS and target(n) != float("inf"):
                    row = max(free, int(target(n)))
                row_of[n] = row
                free = row + 1
            last = max(last, free)
        first = max(last, first + 1)

    axes.sort(key=lambda n: (len(feeding(n)), was(n, 0), index[n]))
    cell = {n: (0, k) for k, n in enumerate(axes)}
    cell.update({n: (row_of[n], column(n)[0]) for n in body})
    heights = [0.0] * first
    for n, (r, _) in cell.items():
        heights[r] = max(heights[r], height(nodes[n]))
    heights[0] = max(heights[0], AXIS_ROW)
    if len(heights) > 1:
        heights[1] = max(heights[1], 60.0)
    rows, y = [], TOP
    for h in heights:
        rows.append({"y": y, "height": h})
        y += h + ROW_GAP + (0.0 if len(rows) > 1 else HEADINGS)
    count = max(len(layout.columns), 1 + max((c for _, c in cell.values()), default=0))
    columns = [{"x": LEFT + c * (NODE_WIDTH + COLUMN_GAP), "width": NODE_WIDTH,
                "title": layout.columns[c] if c < len(layout.columns) else ""} for c in range(count)]
    at = {n: [columns[c]["x"], rows[r]["y"]] for n, (r, c) in cell.items()}
    return Table(at, cell, columns, rows)


def route(table: Table, wires: List[Dict[str, Any]]) -> List[Optional[List[float]]]:
    """How each wire runs: ``[x1, y, x2]`` (across to x1, along at height y, down at x2), or None to the next column.

    Every one of those lines is in the space between columns or between rows. Wires of one output
    run together; others beside them.
    """
    lanes: Dict[str, int] = {}
    out: List[Optional[List[float]]] = []
    for w in wires:
        src, dst = w["from"].split(".", 1)[0], w["to"].split(".", 1)[0]
        (r1, c1), (r2, c2) = table.cell[src], table.cell[dst]
        if c2 == c1 + 1:
            out.append(None)
            continue
        lane = lanes.setdefault(w["from"], len(lanes))
        x1 = table.columns[c1]["x"] + NODE_WIDTH + CLEAR + 5 * (lane % 4)
        x2 = table.columns[c2]["x"] - CLEAR - 5 * (lane % 4)
        out.append([x1, table.rows[max(r1, r2, 1)]["y"] - 10 - 5 * (lane % 6), x2])
    return out


__all__ = ["DETECTORS", "LAYOUTS", "LIGHTS", "Layout", "Table", "arrange", "column_of", "is_axis", "layout_of", "route"]
