"""
Python-specific module: block graph picture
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
A graph of blocks as a picture
===============================================================================
The canvas (`graph_editor`) is live: a saved notebook read without a kernel
does not show it. `draw_block_graph` draws the same thing once, as an SVG
picture that stays in the notebook: each node a box, its outputs on the right,
then its inputs on the left, the wires between them. A wire has its number at
both ends, and each end names what is at the other. A layout's table cut into
pages (`layout`) is drawn a page below another, each with its title and its
columns; a wire between two pages runs from one to the other.
===============================================================================
"""

from __future__ import annotations

import json
import math
from html import escape
from typing import Any, Dict, List, Union

from ..blocks.types import Picture
from .editor import NODE_HEAD, NODE_WIDTH, PORT_ROW, SLOT_HEIGHT, GraphEditor, node_height, port_rows
from .layout import PAGE_TITLES, arrange, layout_of, route

_FILL = {"function": "#eef5ff", "recipe": "#f3fbef", "primitive": "#fff8ec"}
_GAP = 24.0
#: The space between two pages drawn one below the other.
_PAGE_GAP = 96.0
#: A wire's colour, by its number. Its number tells it apart, where two share a colour. `widget` has the same.
WIRE_COLOURS = ("#2b6cb0", "#c05621", "#2f855a", "#6b46c1", "#b83280", "#8a6d1b", "#0f766e", "#9b2c2c")


def _shown(node: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [p for p in node["inputs"] if p["wired"] or p["value"] is not None or p["required"]]


def _height(node: Dict[str, Any]) -> float:
    return node_height(sum(port_rows(len(p["wired"])) for p in _shown(node)) + len(node["outputs"]))


def _feeds(port: Dict[str, Any], room: int = 31) -> str:
    """An output's name, and the nodes it feeds, as many as fit."""
    to = list(dict.fromkeys(end.split(".", 1)[0] for end in port["to"]))
    for k in range(len(to), 0, -1):
        text = f"{port['name']} \u2192 {', '.join(to[:k])}" + (f" +{len(to) - k}" if k < len(to) else "")
        if len(text) <= room or k == 1:
            return _cut(text, room)
    return port["name"]


def _cut(text: str, room: int) -> str:
    return text if len(text) <= room else text[:max(1, room - 1)] + "…"


def _value(value: Any) -> str:
    def short(v: Any) -> Any:
        return float(f"{v:.4g}") if isinstance(v, float) else [short(x) for x in v] if isinstance(v, list) else v
    if isinstance(value, dict):
        return ", ".join(f"{k}: {_value(v)}" for k, v in value.items())
    return value if isinstance(value, str) else json.dumps(short(value))


def _rounded(points: List[tuple], radius: float = 8.0) -> str:
    """A line through points, its corners rounded, as an SVG path."""
    path = f"M {points[0][0]:g} {points[0][1]:g}"
    for (ax, ay), (bx, by), (cx, cy) in zip(points, points[1:], points[2:]):
        before, after = math.dist((ax, ay), (bx, by)), math.dist((bx, by), (cx, cy))
        r = min(radius, before / 2, after / 2)
        if r < 0.5:
            path += f" L {bx:g} {by:g}"
            continue
        p = (bx + (ax - bx) * r / before, by + (ay - by) * r / before)
        q = (bx + (cx - bx) * r / after, by + (cy - by) * r / after)
        path += f" L {p[0]:g} {p[1]:g} Q {bx:g} {by:g} {q[0]:g} {q[1]:g}"
    return path + f" L {points[-1][0]:g} {points[-1][1]:g}"


def draw_block_graph(graph: Union[Dict[str, Any], GraphEditor]) -> Picture:
    """A graph of blocks, drawn: nodes, wires, and each input given a value with that value.

    Args:
        graph: A graph document, finished or not, or the `GraphEditor` holding one (``widget.editor``).

    Returns:
        The picture; a notebook cell ending in it shows it.

    Raises:
        GraphError: A document that is not a graph's.
    """
    editor = graph if isinstance(graph, GraphEditor) else GraphEditor(graph)
    state = editor.state()
    nodes = {n["id"]: n for n in state["nodes"]}
    given = {n["id"] for n in editor.doc["nodes"]} if graph is editor else {
        n["id"] for n in graph.get("nodes", []) if n.get("at") is not None}
    blanks = {s["id"]: s for s in state["slots"]}
    at = {k: list(n["at"]) for k, n in {**nodes, **blanks}.items()}

    def tall(nid: str) -> float:
        return SLOT_HEIGHT if nid in blanks else _height(nodes[nid])
    below: Dict[float, float] = {}
    for k, n in nodes.items():                       # nodes the document gives no place: none over another
        if k not in given:
            at[k][1] = max(at[k][1] if at[k][0] not in below else 0.0, below.get(at[k][0], 0.0))
            below[at[k][0]] = at[k][1] + _height(n) + _GAP
    table = None
    if layout_of(editor.doc) is not None:            # in its layout's table, its rows as tall as these nodes
        table = arrange(editor.doc, lambda node: tall(node["id"]))
        at = {k: list(v) for k, v in table.at.items()}
    via = [None] * len(state["wires"]) if table is None else route(table, state["wires"])
    down: Dict[int, float] = {1: 0.0}                # each page's drop: the pages one below another
    ends_at: Dict[int, float] = {}                   # each page's bottom, before its drop: its lowest row's
    if table is not None:
        first = table.rows[min(1, len(table.rows) - 1)]["y"]
        for p in range(1, len(table.pages) + 1):
            last = max((r for n, (r, _) in table.cell.items() if table.page.get(n, 1) == p), default=1)
            row = table.rows[max(min(last, len(table.rows) - 1), min(1, len(table.rows) - 1))]
            ends_at[p] = row["y"] + row["height"] + 12
            if p > 1:
                down[p] = down[p - 1] + ends_at[p - 1] - first + _PAGE_GAP
        for k in at:
            at[k][1] += down[table.page.get(k, 1)]
        via = [None if v is None else [v[0], v[1] + down[table.page.get(w["from"].split(".", 1)[0], 1)], v[2]]
               for w, v in zip(state["wires"], via)]

    def port(end: str, side: str, wire: int = 0) -> tuple:
        nid, name = end.split(".", 1)
        outputs = [p["name"] for p in nodes[nid]["outputs"]]
        rows = [p["name"] for p in _shown(nodes[nid]) for _ in range(port_rows(len(p["wired"])))] if side == "in" else outputs
        i = rows.index(name) + wire + len(outputs) * (side == "in")
        return at[nid][0] + (0.0 if side == "in" else NODE_WIDTH), at[nid][1] + NODE_HEAD + PORT_ROW * (i + 0.5)

    def colour(net: int) -> str:
        return WIRE_COLOURS[(net - 1) % len(WIRE_COLOURS)]

    parts: List[str] = []
    for w, by_way in zip(state["wires"], via):
        if table is not None and table.page.get(w["from"].split(".", 1)[0], 1) != table.page.get(w["to"].split(".", 1)[0], 1):
            continue                                 # between pages: no line; the wire's number at each end says where
        (ax, ay), (bx, by) = port(w["from"], "out"), port(w["to"], "in", w["index"] or 0)
        if by_way is not None:
            x1, y, x2 = by_way
            curve = _rounded([(ax, ay), (x1, ay), (x1, y), (x2, y), (x2, by), (bx, by)])
        else:
            dx = max(40.0, abs(bx - ax) / 2)
            curve = f"M {ax:g} {ay:g} C {ax + dx:g} {ay:g}, {bx - dx:g} {by:g}, {bx:g} {by:g}"
        parts.append(f'<path class="wire" data-from="{escape(w["from"])}" data-to="{escape(w["to"])}" '
                     f'd="{curve}" '
                     f'fill="none" stroke="{colour(w["net"])}" stroke-width="1.6"/>')

    def text(x: float, y: float, what: str, size: int = 11, anchor: str = "start", fill: str = "#333",
             bold: bool = False) -> None:
        parts.append(f'<text x="{x:g}" y="{y:g}" font-size="{size}" text-anchor="{anchor}" fill="{fill}"'
                     f'{" font-weight=" + chr(34) + "600" + chr(34) if bold else ""}>{escape(what)}</text>')

    def dot(x: float, y: float, fill: str, stroke: str = "#2b6cb0") -> None:
        parts.append(f'<circle cx="{x:g}" cy="{y:g}" r="4.5" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')

    def number(x: float, y: float, net: int) -> None:
        """A wire's number, beside the port it is at: to its right if it goes out, else to its left."""
        wide = 9.0 + 6.0 * len(str(net))
        parts.append(f'<rect class="wire-number" x="{x - wide / 2:g}" y="{y - 6.5:g}" width="{wide:g}" height="13" rx="3" fill="white" '
                     f'stroke="{colour(net)}"/>')
        text(x, y + 3.5, str(net), 10, "middle", colour(net), bold=True)

    for nid, n in nodes.items():
        x, y = at[nid]
        parts.append(f'<g class="node" data-id="{escape(nid)}">'
                     f'<rect x="{x:g}" y="{y:g}" width="{NODE_WIDTH:g}" height="{_height(n):g}" rx="5" '
                     f'fill="{_FILL.get(n["kind"], "white")}" stroke="#888"/>')
        text(x + 8, y + 18, _cut(nid, 27), 12, bold=True, fill="#222")
        text(x + 8, y + 31, _cut(n["block"], 36), 10, fill="#666")
        for p in _shown(n):
            px, py = port(f"{nid}.{p['name']}", "in")
            need = p["required"] and not p["wired"] and p["value"] is None
            for k, (net, source) in enumerate(zip(p["nets"], p["from_names"])):      # a row a wire, each saying where it is from
                _, py = port(f"{nid}.{p['name']}", "in", k)
                dot(px, py, "white", colour(net))
                number(px - 17, py, net)
                text(px + 9, py + 4, _cut(f"{p['name']} \u2190 {source}", 31))
            if p["wired"]:
                continue
            dot(px, py, "white", "#c53030" if need else "#2b6cb0")
            value = f" = {_value(p['value'])}" if p["value"] is not None and not p["wired"] else ""
            text(px + 9, py + 4, _cut(p["name"] + value, 31), fill="#c53030" if need else "#333")
        for p in n["outputs"]:
            px, py = port(f"{nid}.{p['name']}", "out")
            dot(px, py, colour(p["net"]) if p["net"] else "#2b6cb0", colour(p["net"]) if p["net"] else "#2b6cb0")
            if p["net"]:
                number(px + 17, py, p["net"])
            text(px - 9, py + 4, _feeds(p), anchor="end")
        parts.append("</g>")
    for sid, slot in blanks.items():
        x, y = at[sid]
        parts.append(f'<g class="blank" data-id="{escape(sid)}">'
                     f'<rect x="{x:g}" y="{y:g}" width="{NODE_WIDTH:g}" height="{SLOT_HEIGHT:g}" rx="5" fill="white" '
                     'stroke="#718096" stroke-dasharray="6 4"/>')
        text(x + 8, y + 18, _cut(sid, 27), 12, bold=True, fill="#4a5568")
        text(x + 8, y + 40, f"choose {slot['title']}", fill="#718096")
        parts.append("</g>")
    xs, ys = [p[0] for p in at.values()], [p[1] for p in at.values()]
    ends = [p[1] + tall(k) for k, p in at.items()]
    ground = ""
    if table is not None:
        axes = table.rows[0]
        top = axes["y"] + axes["height"] + 8
        titles = list(editor.doc.get("pages") or PAGE_TITLES)
        ys = ys + [axes["y"] - 24]
        for p, columns in enumerate(table.pages, start=1):
            dy, bottom = down[p], ends_at[p]
            xs += [c["x"] - 10 for c in columns] + [columns[-1]["x"]]
            ends.append(bottom + dy)
            if p > 1:                            # each further page's title, above its columns
                title = titles[p - 1] if p - 1 < len(titles) else f"page {p}"
                ground += (f'<text class="page" x="{columns[0]["x"] - 10:g}" y="{top + dy - 14:g}" font-size="13" '
                           f'font-weight="600" fill="#4a5568">{escape(f"page {p}: {title}")}</text>')
            for c in columns:
                x, width = c["x"] - 10, c["width"] + 20
                ground += (f'<rect class="column" x="{x:g}" y="{top + dy:g}" width="{width:g}" height="{bottom - top:g}" '
                           f'rx="6" fill="#f1f4f8"/><text x="{c["x"]:g}" y="{top + dy + 17:g}" font-size="12" '
                           f'fill="#8a94a3">{escape(c["title"])}</text>')
        first = table.pages[0]
        ground += (f'<rect class="axes" x="{first[0]["x"] - 10:g}" y="{axes["y"] - 24:g}" '
                   f'width="{first[-1]["x"] + NODE_WIDTH + 20 - first[0]["x"]:g}" '
                   f'height="{axes["height"] + 28:g}" rx="6" fill="#e4eaf2"/>'
                   f'<text x="{first[0]["x"]:g}" y="{axes["y"] - 8:g}" font-size="12" fill="#8a94a3">axes</text>')
    x0, y0 = min([*xs, *(v[2] for v in via if v)], default=0.0) - 12, min(ys, default=0.0) - 12
    w = max((x + NODE_WIDTH for x in xs), default=100.0) + 40 - x0   # room for an output's wire number
    h = max(ends, default=50.0) + 12 - y0
    return Picture(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:g} {y0:g} {w:g} {h:g}" width="{w:g}" '
                   f'height="{h:g}" style="max-width:100%;height:auto" font-family="system-ui, sans-serif">'
                   f'<rect x="{x0:g}" y="{y0:g}" width="{w:g}" height="{h:g}" fill="#fbfbfb"/>'
                   + ground + "".join(parts) + "</svg>")


__all__ = ["WIRE_COLOURS", "draw_block_graph"]
