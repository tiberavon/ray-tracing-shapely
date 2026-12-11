"""
Python-specific module: graph templates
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
Templates: a graph begun, with the choices left blank
===============================================================================
A template is a graph document with a layout (`graph.layout`), the blocks every
graph of its task has, already wired, and **blanks** (``"slots"``): places
where a block is still to be chosen. `template(name)` gives one.

**A design that is known to work** is a template too, whole, with no blank:
each SMS optic of the scene builder's examples (``sms_rr``, ``sms_rx``,
``sms_xr``, ``sms_xx``, ``sms_rxi``), lit, read and drawn. Its free choices
are the book's, which make one; a person starts from there.

**One template feeds another.** `add_template` puts one into a graph that has
blocks already: its nodes are added, renamed where a name is taken, and what it
**takes** (``"takes": ["solid.scene"]``, inputs of its own nodes) is wired from
the graph's output of that type. The second template so begins where the first
ends. A satellite adds its templates to `TEMPLATES`, and their layouts to
`graph.layout.LAYOUTS`, in its blocks' module.

A blank says which blocks it takes and what choosing each one does:

    {"id": "light", "title": "a light", "column": 3, "rank": 0,
     "options": [{"blocks": ["Beam"],
                  "inputs": {"axis": {"from": "axis.axis"}, ...},
                  "nodes": [...], "set": {"setup": {"entries": [{"from": "light.entry"}]}}}]}

- ``blocks``: their names, or ``{"column": 0}``, every block of that column of
  the layout. The first option that has the block is the one used.
- ``inputs``: the new node's, in so far as its block has them. Its id is the
  blank's, so everything here can name it.
- ``nodes``: other nodes added with it.
- ``set``: inputs of nodes already there. A list of wires is added to the one
  there, ``null`` takes an input away, anything else replaces it. A node the
  person has deleted meanwhile is left out, and so is a wire from it. What it
  sets of another blank is kept there, for the block chosen later.

The blanks are in the document, so a graph half chosen is saved and reopened
as it is. A graph with a blank is not finished: it is not run or compiled. A
blank that is not wanted is deleted as a node is.
===============================================================================
"""

from __future__ import annotations

import copy
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..blocks import catalogue, get_block, list_blocks
from ..blocks.pairs import PAIRS
from ..blocks.types import ListOf
from .document import GRAPH_VERSION, GraphError, free_id, is_wire, wire_source, wires_of
from .layout import LAYOUTS, column_of, is_axis, layout_of


def _w(end: str) -> Dict[str, str]:
    return {"from": end}


def _n(nid: str, block: str, **inputs: Any) -> Dict[str, Any]:
    return {"id": nid, "block": block, "inputs": inputs}


def _raytrace_2d() -> Dict[str, Any]:
    return {
        "layout": "raytrace_2d",
        "notes": ("1. Click a dashed box and choose its block: the optic, the light.\n"
                  "2. Give the optic its inputs (those in red).\n"
                  "3. Say where the light and the detector stand along the axis, and how wide: in light and in screen.\n"
                  "4. Run."),
        "nodes": [
            _n("axis", "axis", point=[0, 0], direction=[1, 0]),
            _n("screen", "Detector", axis=_w("axis.axis"), along="50 mm", width="5 mm", name="screen"),
            _n("setup", "assemble", entries=[_w("screen.entry")], axes=[_w("axis.axis")], ray_density=5),
            _n("traced", "trace", scene=_w("setup.scene")),
            _n("reading", "detector_reading", trace=_w("traced.trace"), detector="screen"),
            _n("view", "scene_view", scene=_w("setup.scene"), trace=_w("traced.trace")),
        ],
        "slots": [
            {"id": "optic", "title": "an optic", "column": 0, "rank": 0, "options": [
                # a lens: set down on the axis, the detector at its focus
                {"blocks": ["SingletLens"], "inputs": {"name": "optic", "axis": _w("axis.axis")},
                 "set": {"setup": {"entries": [_w("optic.entry")]},
                         "screen": {"from_element": _w("optic.entry"), "from_place": "focus", "along": None}}},
                # a concentrator: lit through its opening, read at its receiver
                {"blocks": ["CPC"], "inputs": {"name": "optic", "axis": _w("axis.axis")},
                 "set": {"setup": {"entries": [_w("optic.entry")]},
                         "light": {"from_element": _w("optic.entry"), "from_place": "opening", "along": "0.01 mm",
                                   "width": None},
                         "screen": {"from_element": _w("optic.entry"), "from_place": "receiver", "along": "0.001 mm",
                                    "width": None}}},
                # a flat one: square across the axis
                {"blocks": ["IdealLens", "Mirror", "IdealMirror", "BeamSplitter", "GroundGlass", "Blocker"],
                 "inputs": {"name": "optic", "axis": _w("axis.axis"), "width": "20 mm"},
                 "set": {"setup": {"entries": [_w("optic.entry")]}}},
                # a pair of plates: both by one wire
                {"blocks": sorted(PAIRS), "inputs": {"name": "optic", "axis": _w("axis.axis")},
                 "set": {"setup": {"entries": [_w("optic.entries")]}}},
                # any other: on the axis if it has places, else where its own inputs put it
                {"blocks": {"column": 0}, "inputs": {"name": "optic", "axis": _w("axis.axis")},
                 "set": {"setup": {"entries": [_w("optic.entry")]}}}]},
            {"id": "light", "title": "a light", "column": 3, "rank": 0, "options": [
                {"blocks": ["Beam", "FlatLamp", "RoundLamp", "PointSource", "AngleSource", "SingleRay"],
                 "set": {"setup": {"entries": [_w("light.entry")]}},
                 "inputs": {"axis": _w("axis.axis"), "along": "-10 mm", "width": "5 mm", "name": "light"}}]},
        ]}


def _bench(nodes: List[Dict[str, Any]], entries: List[str], notes: str, ray_density: float, max_rays: int = 40000,
           axes: Tuple[str, ...] = ()) -> Dict[str, Any]:
    """A whole graph: the nodes given, the scene they make, its trace, what ``screen`` reads, and the picture."""
    setup = _n("setup", "assemble", entries=[_w(f"{e}.entry") for e in entries], ray_density=ray_density)
    if axes:
        setup["inputs"]["axes"] = [_w(f"{a}.axis") for a in axes]
    return {"layout": "raytrace_2d", "notes": notes, "nodes": [
        *nodes, setup, _n("traced", "trace", scene=_w("setup.scene"), max_rays=max_rays),
        _n("reading", "detector_reading", trace=_w("traced.trace"), detector="screen"),
        _n("view", "scene_view", scene=_w("setup.scene"), trace=_w("traced.trace"), rays=30)]}


_SMS = ("An SMS optic: its two surfaces computed together, point by point. Its free choices (seed angles, extensions) are those "
        "of Chaves's example, which are known to make one; with others, many make none.\n")


def _sms_rr() -> Dict[str, Any]:
    e1, e2, r1, r2 = [-10, 20], [10, 20], [-5, -20], [5, -20]
    return _bench([
        _n("optic", "RRLens", e1=e1, e2=e2, r1=r1, r2=r2, etendue="10 mm", seed_n_angle_deg="303.3 deg",
           seed_x_angle_deg="42.7 deg", name="lens"),
        _n("light", "AngleSource", p1=e1, p2=[-0.6, -6.2], emisAngle="22 deg", name="led"),
        _n("screen", "Detector", p1=[r2[0] - 0.1, r2[1]], p2=[r2[0] + 0.1, r2[1]], name="screen")],
        ["light", "optic", "screen"], _SMS + "The light of E1 meets at R2: nine tenths of it reaches the detector there; its two "
        "faces reflect the rest. Move the LED to E2, and its light goes to R1.", 10)


def _sms_rx() -> Dict[str, Any]:
    return _bench([
        _n("optic", "RXConcentrator", r1=[-0.5, 0], r2=[0.5, 0], half_angle_deg="2 deg", name="rx"),
        _n("light", "Beam", p1=[-6, 3], p2=[6, 3], emisAngle="3.8 deg", name="beam"),
        _n("screen", "Photodetector", p1=[0.5, 0], p2=[-0.5, 0], absorbs=True, name="screen")],
        ["light", "optic", "screen"], _SMS + "Light within ±2° of straight down, onto a receiver in the glass facing down: 88 % "
        "arrives; 4 % is reflected at the top, and the cell shades a twelfth of the beam.", 4, 15000)


def _sms_xr() -> Dict[str, Any]:
    return _bench([
        _n("optic", "XRConcentrator", r1=[-0.5, 0], r2=[0.5, 0], half_angle_deg="2 deg", p0=[0, -4], n0=[0, -1], name="xr"),
        _n("light", "Beam", p1=[-21, 1], p2=[21, 1], emisAngle="3.8 deg", name="beam"),
        _n("cap", "Blocker", p1=[-7, 0.3], p2=[7, 0.3], name="cap"),
        _n("screen", "Photodetector", p1=[0.5, -0.001], p2=[-0.5, -0.001], name="screen")],
        ["light", "optic", "cap", "screen"], _SMS + "A wide mirror, then a glass face onto a receiver facing down, light within "
        "±2°. The glass shades a third of the mirror (the blocker over it stops the light that would come straight down into "
        "it): two thirds arrive.", 3, 15000)


def _sms_xx() -> Dict[str, Any]:
    return _bench([
        _n("optic", "XXConcentrator", r1=[-0.5, 0], r2=[0.5, 0], half_angle_deg="5 deg", p0=[0, 3], name="xx"),
        _n("light", "Beam", p1=[-2.95, 3.5], p2=[2.95, 3.5], emisAngle="9.8 deg", name="beam"),
        _n("screen", "Photodetector", p1=[-0.5, 0], p2=[0.5, 0], name="screen")],
        ["light", "optic", "screen"], _SMS + "Two mirrors onto a receiver facing up, light within ±5°. The small one shades "
        "nearly three quarters of the big one: a little over a quarter arrives. Its secondary_decenter moves it off, as if "
        "badly mounted.", 4, 15000)


def _sms_rxi() -> Dict[str, Any]:
    return _bench([
        _n("optic", "RXIOpticDirect", r1=[-1, 0], r2=[1, 0], half_angle_deg="7.8 deg", name="rxi"),
        _n("axis", "axis", point=[0, 1.8], direction=[0, -1]),
        _n("light", "Beam", axis=_w("axis.axis"), along="-3 mm", width="15.2 mm", name="beam"),
        _n("screen", "Photodetector", p1=[-1, 0], p2=[1, 0], name="screen"),
        _n("ways", "which_way", trace=_w("traced.trace"), detector="screen")],
        ["light", "optic", "screen"], _SMS + "Light within ±7.8° refracts in at the top, reflects at the mirrored bottom, then "
        "inside the top, and reaches the receiver in its hollow. which_way tells which way each part came. It takes a few "
        "seconds to build.", 20, 20000, axes=("axis",))


#: The templates there are: name -> (title, what makes its document). The SMS optics' are whole graphs, with no blanks.
TEMPLATES: Dict[str, Any] = {
    "raytrace_2d": ("2D ray tracing", _raytrace_2d),
    "sms_rr": ("SMS: an RR lens", _sms_rr),
    "sms_rx": ("SMS: an RX concentrator", _sms_rx),
    "sms_xr": ("SMS: an XR concentrator", _sms_xr),
    "sms_xx": ("SMS: an XX concentrator", _sms_xx),
    "sms_rxi": ("SMS: an RXI concentrator", _sms_rxi),
}


def template(name: str) -> Dict[str, Any]:
    """A new graph document begun from a template.

    Raises:
        GraphError: If there is no template of that name.
    """
    return _made(name)[0]


def _made(name: Any) -> Tuple[Dict[str, Any], List[str]]:
    """A template's new document, and the inputs it takes from the graph it is added to."""
    list_blocks()                                     # a satellite's templates come with its blocks
    if not isinstance(name, str) or name not in TEMPLATES:
        raise GraphError(f"no template {name!r}; templates: {', '.join(TEMPLATES)}")
    make: Callable[[], Dict[str, Any]] = TEMPLATES[name][1]
    doc = copy.deepcopy({"graph_version": GRAPH_VERSION, **make()})
    return doc, doc.pop("takes", [])


def _rename(doc: Dict[str, Any], old: str, new: str) -> None:
    """A template's own name changed, wherever its document uses it."""
    options = [o for s in doc.get("slots", []) for o in s["options"]]
    for thing in [*doc["nodes"], *doc.get("slots", []), *(n for o in options for n in o.get("nodes", []))]:
        if thing["id"] == old:
            thing["id"] = new
    for node in doc["nodes"]:
        for value in node.get("inputs", {}).values():
            for w in wires_of(value):
                src, out = wire_source(w)
                if src == old:
                    w["from"] = f"{new}.{out}"
    rename_in_slots(doc, old, new)


def _source_for(doc: Dict[str, Any], to: str, target: Any, prefer: Optional[str]) -> Optional[str]:
    """The output of ``doc`` that can feed an input of type ``target``: the preferred node's, or the only one."""
    found = [f"{n['id']}.{p.name}" for n in doc["nodes"] for p in get_block(n["block"]).outputs
             if target.accepts(p.type)]
    mine = [f for f in found if f.split(".", 1)[0] == prefer]
    if len(mine or found) > 1:
        raise GraphError(f"{to} can be fed by {', '.join(mine or found)}: select the block that is to feed it, "
                         "then add the template")
    return next(iter(mine or found), None)


def add_template(doc: Dict[str, Any], name: str, prefer: Optional[str] = None) -> Dict[str, Optional[str]]:
    """Put a template into a graph, in place: an empty one becomes it, another is continued by it.

    Args:
        prefer: The node that feeds it, when several could.

    Returns:
        What each input it takes was wired from (``{"solid.scene": "setup.scene"}``), None where
        nothing in the graph gives one.

    Raises:
        GraphError: There is no template of that name, or several nodes could feed it and none is preferred.
    """
    new, takes = _made(name)
    taken = {n["id"] for n in [*doc["nodes"], *doc.get("slots", [])]}
    taken |= {n["id"] for s in doc.get("slots", []) for o in s["options"] for n in o.get("nodes", [])}
    if not taken:
        notes = doc.get("notes")
        doc.update(new)
        doc["notes"] = notes or new.get("notes", "")
        return {to: None for to in takes}
    options = [o for s in new.get("slots", []) for o in s["options"]]
    own = {n["id"]: None for n in [*new["nodes"], *new.get("slots", []), *(n for o in options for n in o.get("nodes", []))]}
    for nid in own:
        if nid in taken:
            free = free_id(nid, taken | set(own))
            _rename(new, nid, free)
            takes = [free + to[len(nid):] if to.split(".", 1)[0] == nid else to for to in takes]
            taken.add(free)
    nodes = {n["id"]: n for n in new["nodes"]}
    wired: Dict[str, Optional[str]] = {}
    for to in takes:
        nid, port = to.split(".", 1)
        kind = next(p.type for p in get_block(nodes[nid]["block"]).inputs if p.name == port)
        wired[to] = _source_for(doc, to, kind.inner if isinstance(kind, ListOf) else kind, prefer)
        if wired[to] is not None:
            nodes[nid]["inputs"][port] = [_w(wired[to])] if isinstance(kind, ListOf) else _w(wired[to])
    doc["nodes"] += new["nodes"]
    if new.get("slots"):
        doc["slots"] = doc.get("slots", []) + new["slots"]
    doc["notes"] = "\n\n".join(t for t in (doc.get("notes"), new.get("notes")) if t)
    was, now = layout_of(doc), LAYOUTS.get(new.get("layout", ""))
    if was is not None and now is not None and now.columns[:len(was.columns)] == was.columns:
        doc["layout"] = now.name                      # the table it was in, with more columns
    return wired


def _takes(option: Dict[str, Any], block: str) -> bool:
    names = option["blocks"]
    if isinstance(names, dict):
        return (get_block(block).kind in ("recipe", "primitive") and not is_axis(block)
                and column_of(block)[0] == names.get("column"))
    return block in names


def blocks_for(slot: Dict[str, Any]) -> List[str]:
    """The blocks a blank takes: those it names first, then the rest of its columns."""
    out: List[str] = []
    every = [b["name"] for b in catalogue()]
    for option in slot["options"]:
        names = option["blocks"] if isinstance(option["blocks"], list) else every
        out += [b for b in names if b not in out and b in every and _takes(option, b)]
    return out


def _merge(mine: Dict[str, Any], inputs: Dict[str, Any], there: Callable[[Any], bool]) -> None:
    """A blank's ``set``, into a node's inputs."""
    for name, value in inputs.items():
        if value is None:
            mine.pop(name, None)
        elif isinstance(value, list) and value and all(is_wire(v) for v in value):
            was = [v for v in mine.get(name) or [] if is_wire(v)]
            mine[name] = was + [v for v in value if there(v) and v not in was]
        elif there(value):
            mine[name] = value


def choose(doc: Dict[str, Any], slot_id: str, block: str) -> None:
    """Fill a blank of ``doc`` with a block, in place.

    Raises:
        GraphError: If there is no such blank, or it does not take the block.
    """
    slot = next((s for s in doc.get("slots", []) if s["id"] == slot_id), None)
    if slot is None:
        raise GraphError(f"no blank {slot_id!r}; blanks: {', '.join(s['id'] for s in doc.get('slots', [])) or 'none'}")
    option = next((o for o in slot["options"] if isinstance(block, str) and block in blocks_for(slot)
                   and _takes(o, block)), None)
    if option is None:
        raise GraphError(f"{slot_id}: {block!r} is not {slot['title']}; it takes {', '.join(blocks_for(slot))}")
    option = copy.deepcopy(option)
    has = {p.name for p in get_block(block).inputs}
    node = {"id": slot_id, "block": block,
            "inputs": {k: v for k, v in option.get("inputs", {}).items() if k in has}}
    if slot.get("at") is not None:
        node["at"] = slot["at"]
    taken = {n["id"] for n in doc["nodes"]}
    added = [node] + [n for n in option.get("nodes", []) if n["id"] not in taken]
    doc["nodes"] += added
    nodes = {n["id"]: n for n in doc["nodes"]}

    def there(value: Any) -> bool:
        return all(wire_source(w)[0] in nodes for w in wires_of(value))

    def fits(name: str, value: Any) -> bool:                # an input of that name may be of another type, in another block
        port = next(p for p in get_block(block).inputs if p.name == name)
        feeds = [next(o for o in get_block(nodes[src]["block"]).outputs if o.name == out).type
                 for src, out in map(wire_source, wires_of(value))]
        return all(port.type.accepts(t) for t in feeds)
    for n in added:
        n["inputs"] = {k: v for k, v in n["inputs"].items() if there(v) and (n is not node or fits(k, v))}
    for nid, inputs in option.get("set", {}).items():
        if nid not in nodes:
            blank = next((b for b in doc["slots"] if b["id"] == nid), None)
            for later in blank["options"] if blank else ():       # still a blank: kept for what is chosen there
                _merge(later.setdefault("inputs", {}), inputs, there)
            continue
        _merge(nodes[nid].setdefault("inputs", {}), inputs, there)
    doc["slots"] = [s for s in doc["slots"] if s["id"] != slot_id]
    if not doc["slots"]:
        del doc["slots"]


def rename_in_slots(doc: Dict[str, Any], old: str, new: str) -> None:
    """A node renamed: the blanks that name it name it so too."""
    def go(value: Any) -> None:
        if is_wire(value):
            src, out = wire_source(value)
            if src == old:
                value["from"] = f"{new}.{out}"
        elif isinstance(value, dict):
            for v in value.values():
                go(v)
        elif isinstance(value, list):
            for v in value:
                go(v)
    for slot in doc.get("slots", []):
        for option in slot["options"]:
            go(option)
            if old in option.get("set", {}):
                option["set"][new] = option["set"].pop(old)


__all__ = ["TEMPLATES", "add_template", "blocks_for", "choose", "rename_in_slots", "template"]
