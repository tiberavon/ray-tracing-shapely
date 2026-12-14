"""
Python-specific module: the graph editor's live preview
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
The live preview: the optics a graph makes, drawn as they are added
===============================================================================
A graph is run by **Run**, and its trace may be long. While it is drawn, the
person needs to see what the blocks make: the preview draws every element,
light and detector the graph makes now, and traces it quickly when there is
a light.

- **What is drawn.** Each node that gives a scene entry (or a group of them),
  whether it is wired into an ``assemble`` or not yet wired at all, but not one
  remade by another (a ``SculptedGlass``'s base, what ``on_axis`` sets down,
  what ``array_of`` repeats or ``list_of`` groups): that one's result is drawn
  instead. The axes the drawn nodes stand on are drawn too.
- **What is left out.** A node with an input still to be given, or that stands
  on one; a node that comes after a trace. A node that fails is left out, and
  its reason told.
- **How.** The nodes are run by a runner of the preview's own, so only what
  changed is worked out again, and **Run**'s results are not touched. The
  scene takes the first ``assemble``'s density and settings; its light is
  traced from `SAMPLE` of its rays, evenly chosen, to `SEGMENTS` segments at most, and `RAYS` of them are drawn.
- **Where.** On the scene canvas (`graph.scene_canvas`): the scene builder's
  drawing, where an object is selected and dragged, and the drag becomes its
  node's inputs. Its state is ``scene``.
===============================================================================
"""

from __future__ import annotations

import copy
import json
import time
from typing import Any, Dict, List, Optional, Set

from ..blocks import BlockTypeError, call_block, get_block
from .document import wire_source, wires_of
from .runner import ESTIMATES, GraphRunner, RunnerError
from .scene_canvas import SceneCanvas

#: The most segments the preview traces, how many of the launched rays it traces (evenly chosen), and how many it draws.
SEGMENTS, SAMPLE, RAYS = 3000, 300, 40
#: Inputs that take an element to make another of it: the element itself is not drawn, what is made of it is.
REMAKES = frozenset({("SculptedGlass", "base"), ("on_axis", "entry"), ("array_of", "entry"), ("list_of", "entries")})


def _kind(t: Any) -> str:
    while hasattr(t, "inner"):
        t = t.inner
    return t.name


class Preview:
    """The optics of a graph, drawn as it is edited (see the module's text).

    Args:
        width, height: The scene canvas's nominal size, pixels (the page scales it to its room).
    """

    def __init__(self, width: int = 800, height: int = 380) -> None:
        self.width, self.height = width, height
        self.runner = GraphRunner(inline_limit_s=None)
        self._key: Optional[str] = None
        self._last: Dict[str, Any] = {}
        self.canvas = SceneCanvas(width, height)

    def _drawn(self, doc: Dict[str, Any]) -> Dict[str, str]:
        """The nodes whose entries are drawn: node -> its output."""
        remade: Set[str] = set()
        for node in doc["nodes"]:
            for name, value in (node.get("inputs") or {}).items():
                if (node["block"], name) in REMAKES:
                    remade |= {wire_source(w)[0] for w in wires_of(value)}
        out = {}
        for node in doc["nodes"]:
            if node["id"] in remade:
                continue
            ports = {p.name: _kind(p.type) for p in get_block(node["block"]).outputs}
            port = next((n for n, k in ports.items() if k == "scene_entries"), None) or next(
                (n for n, k in ports.items() if k == "scene_entry" and n == "entry"), None)
            if port is not None:
                out[node["id"]] = port
        return out

    def _ready(self, doc: Dict[str, Any], drawn: Dict[str, str]) -> List[Dict[str, Any]]:
        """The nodes to run: those drawn that can be, and what they stand on, in the document's order."""
        nodes = {n["id"]: n for n in doc["nodes"]}

        def ups(nid: str) -> Set[str]:
            return {wire_source(w)[0] for v in (nodes[nid].get("inputs") or {}).values() for w in wires_of(v)}

        verdict: Dict[str, Optional[Set[str]]] = {}         # node -> what it needs, None: it cannot be run

        def need(nid: str, seen: Set[str]) -> Optional[Set[str]]:
            if nid in verdict:
                return verdict[nid]
            node = nodes.get(nid)
            block = None if node is None else get_block(node["block"])
            if (block is None or nid in seen or block.reruns or block.name in ESTIMATES
                    or block.needed(node.get("inputs") or {})):
                verdict[nid] = None
                return None
            found = {nid}
            for u in ups(nid):
                more = need(u, seen | {nid})
                if more is None:
                    verdict[nid] = None
                    return None
                found |= more
            verdict[nid] = found
            return found
        wanted: Set[str] = set()
        for nid in drawn:
            wanted |= need(nid, set()) or set()
        return [copy.deepcopy(n) for n in doc["nodes"] if n["id"] in wanted]

    def wired_into(self, doc: Dict[str, Any], nid: str) -> Dict[str, Any]:
        """The live values wired into a node, worked out by the preview's runner: input -> value (a list for a list of
        wires). An input whose source cannot be worked out yet is left out."""
        node = next(n for n in doc["nodes"] if n["id"] == nid)
        sources = {wire_source(w)[0] for v in (node.get("inputs") or {}).values() for w in wires_of(v)}
        part = self._ready(doc, {s: "" for s in sources})
        if part:
            try:
                self.runner.run({"graph_version": doc.get("graph_version", 1), "nodes": part})
            except RunnerError:
                pass                                  # what did run is there; the rest is left out
        ran, have = self.runner.namespace, {n["id"] for n in part}
        out: Dict[str, Any] = {}
        for name, value in (node.get("inputs") or {}).items():
            ends = [wire_source(w) for w in wires_of(value)]
            if not ends:
                continue
            if any(src not in have or src not in ran for src, _ in ends):
                continue
            got = [ran[src][port] for src, port in ends]
            out[name] = got if isinstance(value, list) else got[0]
        return out

    def of(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        """The preview of ``doc``: ``scene`` (the scene canvas's state, `SceneCanvas.state`, or None), ``drawn`` (the
        nodes drawn), ``traced`` (whether there was light), ``error`` (why something is not drawn, or None),
        ``waiting`` (the nodes still to be given inputs), ``seconds``."""
        drawn = self._drawn(doc)
        part = self._ready(doc, drawn)
        setup = next((n for n in doc["nodes"] if n["block"] == "assemble"), None)
        given = {k: v for k, v in ((setup or {}).get("inputs") or {}).items()
                 if k in ("ray_density", "rays", "settings") and not any(True for _ in wires_of(v))}
        key = json.dumps([part, given, sorted(drawn)], sort_keys=True, default=str)
        if key != self._key:
            self._last = self._work_out(doc, drawn, part, given)
            self._key = key
        return {**self._last, "scene": self.canvas.state()}

    def _work_out(self, doc: Dict[str, Any], drawn: Dict[str, str], part: List[Dict[str, Any]],
                  given: Dict[str, Any]) -> Dict[str, Any]:
        start = time.perf_counter()
        error = None
        sub = {"graph_version": doc.get("graph_version", 1), "nodes": part}
        try:
            if part:
                self.runner.run(sub)
        except RunnerError as exc:
            error = str(exc)
        ran = self.runner.namespace
        here = [nid for nid in drawn if nid in ran and any(n["id"] == nid for n in part)]
        entries: List[Any] = []
        owners: Dict[str, str] = {}
        for nid in here:
            value = ran[nid][drawn[nid]]
            made = []
            for k, e in enumerate(value if isinstance(value, list) else [value]):
                if isinstance(e, dict) and not e.get("name"):           # named after its node, so it leads back to it
                    e = {**e, "name": nid if k == 0 else f"{nid}_{k + 1}"}
                made.append(e)
            entries += made
            owners.update({e["name"]: nid for e in made if isinstance(e, dict) and e.get("name")})
        axes, axis_nodes = [], {}
        for n in part:
            for p in get_block(n["block"]).outputs:
                v = ran.get(n["id"], {}).get(p.name) if _kind(p.type) == "axis" else None
                if v is not None:
                    axes.append(v)
                    axis_nodes.setdefault(getattr(v, "name", None) or n["id"], n["id"])
        out: Dict[str, Any] = {"drawn": here, "traced": False, "error": error,
                               "waiting": [nid for nid in drawn if nid not in here]}
        if not entries:
            self.canvas.clear()
        else:
            try:
                scene = call_block("assemble", given, wired={"entries": entries, "axes": axes})["scene"]
                from ..core.simulator import Simulator  # noqa: PLC0415
                import warnings  # noqa: PLC0415
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    sim = Simulator(scene, max_rays=SEGMENTS)
                    every = sim.launched_rays()
                    some = every[::max(1, len(every) // SAMPLE)]
                    sim.launched_rays = lambda: some          # a sample of the rays, evenly over every light
                    result = sim.run_with_result()
                out["traced"] = any(s.parent_uuid is None for s in result.segments)
                self.canvas.show(scene, _some_rays(result.segments, RAYS), owners, axis_nodes)
            except BlockTypeError as exc:
                out["error"] = str(exc)
                self.canvas.clear()
        out["seconds"] = round(time.perf_counter() - start, 3)
        return out


def _some_rays(segments: List[Any], count: int) -> List[Any]:
    """The segments of ``count`` of the traced rays, evenly chosen, with every segment that follows from them."""
    roots = [s for s in segments if s.parent_uuid is None]
    children: Dict[Any, List[Any]] = {}
    for s in segments:
        children.setdefault(s.parent_uuid, []).append(s)
    keep, todo = set(), [s for s in roots[::max(1, len(roots) // count)][:count]]
    while todo:
        s = todo.pop()
        if s.uuid not in keep:
            keep.add(s.uuid)
            todo += children.get(s.uuid, [])
    return [s for s in segments if s.uuid in keep]


__all__ = ["Preview", "RAYS", "REMAKES", "SAMPLE", "SEGMENTS"]
