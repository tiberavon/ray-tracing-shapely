"""
Python-specific module: agentic (sculpt) -- an agent sculpts a designed glass through the builder's own rules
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
PYTHON-SPECIFIC MODULE: agentic (sculpt)
===============================================================================
Nineteen tools with which an agent sculpts a designed glass, reads or
declares a scene's symmetry and its axes, and declares how its sections become solids, by the same messages the scene builder's page
sends (`SceneEditor`'s ``sculpt_*`` and ``symmetry_*``), so a person and an
agent follow one set of rules:

    sculpt_start(glass, receiver, tubes, bundles)   begin: the glass made sculptable, its light cut
    list_flux_tubes()                               the tubes: shares, Map B, main route
    describe_flux_tube(tube_id)                     a tube's routes, its crossings, the handles near them
    list_sculpt_handles(edge, tube_id, max_items)   the handles: where, which way, their limits, who crosses
    preview_handle_move(handle_id, delta, kind)     the first-order change of the maps; nothing traced
    apply_handle_move(handle_id, delta, kind)       the edit recorded, the light traced again, events
    undo_handle_move()                              the last edit undone
    sculpt_report(svg_path)                         the edits, the maps and routes against the start, a drawing
    list_symmetry_constraints(owner, max_items)     the mirror lines and constraints, each element's and the user's
    symmetry_report(owner, status, top)             each constraint's residual, worst first; holds or broken
    declare_symmetry(constraints, line, replace)    constraints added to the user's, saved with the scene
    infer_symmetry(point, direction, name, accept)  what is mirror-symmetric about a line, proposed (or accepted)
    list_generators(name)                           each optic's declared 3D generator and what its design offers
    declare_generator(name, generator)              revolve, extrude or free, saved with the scene
    reduction_report()                              which rays the 2D trace is exact for, given the generators
    set_symmetry_axis(name, point, direction, ...)  a scene axis placed, moved or removed (not traced)
    bind_to_axis(element, axis)                     an element measured against a scene axis (coaxial)
    attach_to_axis(element, axis, along, ...)       an element placed on a scene axis, with offsets; it follows it
    misalignment_report(axis)                       each bound element's decenter and tilt, worst first

On a glass whose base declares its symmetry, a move is symmetric by default:
the handle and its mirror partner move together (``symmetric=False`` is a
declared break, which the symmetry report then shows broken).

The scene they work on is attached by the notebook, explicitly (`KA5`):
``attach(scene)``, ``attach(editor)``, or ``attach(builder)`` with a scene
builder widget, whose page then shows each step as the agent takes it, on the
same kernel (`KD7`). They are added to the core's tool lists by `register()`,
called explicitly, never at import (`KA7`). Every tool answers ``{"status":
"ok", "data": ...}`` or ``{"status": "error", "message": ...}`` and never
raises (`KA3`, `KA4`); a tool that takes a name says where the names are
listed (`KA2`), and every argument is checked here (`KA9`). Lists are capped
and say so (`KA8`); the drawing is written to a file and described, not
returned.

A natural loop: preview several handles, apply the one whose predicted
spread is lowest within its limit, read the events, repeat. That is
coordinate descent on the first-order gradient.
===============================================================================
"""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from .editor import SceneEditor

#: The most handles `list_sculpt_handles` returns by default (KA8).
MAX_HANDLES = 40
#: Where `sculpt_report` writes its drawing when not told: a run folder, not the working folder itself.
DEFAULT_REPORT = "_sculpt_runs/sculpt_report.svg"
#: The most handles `describe_flux_tube` names near one crossing.
NEAR = 3

_STATE: Dict[str, Any] = {"editor": None, "widget": None, "baseline": None}


def _ok(data: Any) -> Dict[str, Any]:
    return {"status": "ok", "data": data}


def _error(message: str) -> Dict[str, str]:
    return {"status": "error", "message": message}


def attach(target: Any) -> SceneEditor:
    """The scene the sculpt tools work on: a `Scene`, a `SceneEditor`, or a scene builder widget.

    A scene is wrapped in an editor of its own (its rays not traced: the tools trace the tubes
    and bundles); the editor's scene is then the one edited (``attach(scene).scene``). A widget's
    page is refreshed after every tool that changes something, so a person watches the agent work.
    """
    widget = target if hasattr(target, "editor") and hasattr(target, "refresh") else None
    if widget is not None:
        editor = widget.editor
    elif isinstance(target, SceneEditor):
        editor = target
    else:
        editor = SceneEditor(target, quick_max_rays=0)
    _STATE.update(editor=editor, widget=widget, baseline=None)
    return editor


def detach() -> None:
    """Forget the attached scene."""
    _STATE.update(editor=None, widget=None, baseline=None)


def _editor() -> SceneEditor:
    if _STATE["editor"] is None:
        raise LookupError("no scene attached: the notebook calls "
                          "ray_tracing_shapely.builder.agentic.attach(scene or builder) first")
    return _STATE["editor"]


def _session() -> Any:
    e = _editor()
    if e.sculpt is None:
        raise LookupError("not sculpting: call sculpt_start(glass) first")
    return e.sculpt


def _send(message: Dict[str, Any]) -> Dict[str, Any]:
    e = _editor()
    state = e.handle(message, draw=False)                 # the numbers; a widget draws its own
    if _STATE["widget"] is not None:
        _STATE["widget"].refresh()
    return state


def _number(value: Any, name: str) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(x):
        raise ValueError(f"{name} must be finite, got {x}")
    return x


def _kind(kind: Any) -> str:
    if kind not in ("position", "normal"):
        raise ValueError(f"kind is 'position' (the point moved along the glass's outward normal, scene units) "
                         f"or 'normal' (its tangent turned counter-clockwise, degrees), got {kind!r}")
    return kind


def _map_a(state: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    bundles = state["sculpt"]["bundles"]
    if bundles is None:
        return None
    return [{"bundle_id": b["bundle_id"], "spread": b["spread"], "rms": b["rms"], "max_miss": b["max_miss"],
             "rays_counted": b["counted"], "rays_off_route": len(b["off_route"])} for b in bundles]


def _map_b(state: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    tubes = state["sculpt"]["tubes"]
    if tubes is None:
        return None
    return [{"tube_id": t["tube_id"], "delivered_fraction": round(t["delivered_fraction"], 6)} for t in tubes]


def _route_text(route: Any) -> str:
    from ..analysis.flux_tubes import route_text  # noqa: PLC0415
    return route_text(route)


def _limits(session: Any, scene: Any) -> List[Dict[str, Any]]:
    out, seen = [], set()
    for h in session.handles_state(scene):
        if h["edge"] in seen:
            continue
        seen.add(h["edge"])
        measured = session.limits.get(h["edge"], {})
        out.append({"edge": h["label"] or h["edge"], "limit": h["limit"], "measured": bool(measured.get("measured")),
                    "error_per_unit_ratio": measured.get("per_ratio")})
    return out


# --- the tools ----------------------------------------------------------------------------


def sculpt_start(glass: str, receiver: Optional[str] = None, tubes: int = 8, bundles: bool = True) -> Dict[str, Any]:
    """Begin sculpting ``glass``: it becomes a sculpted glass (its recipe kept, no edits), its source's
    light is cut into tubes at ``receiver``, and an RR lens's edge bundles are aimed."""
    try:
        e = _editor()
        if not isinstance(glass, str) or not glass:
            raise ValueError("glass is the name of a designed glass in the scene")
        tubes = int(tubes)
        if not 2 <= tubes <= 20:
            raise ValueError(f"tubes is 2 to 20, got {tubes}")
        names = [o.name for o in e.scene.objs]
        if glass not in names:
            from .sculpt import SculptError, sculptable  # noqa: PLC0415
            ok = []
            for n in names:
                try:
                    sculptable(e.scene, n)
                    ok.append(n)
                except SculptError:
                    pass
            raise LookupError(f"no object named {glass!r}; designed glasses that can be sculpted: "
                              f"{', '.join(ok) or 'none'}")
        state = _send({"type": "sculpt_start", "glass": glass, "receiver": receiver, "tubes": tubes,
                       "bundles": bool(bundles)})
        if state["error"]:
            return _error(state["error"])
        sc = state["sculpt"]
        _STATE["baseline"] = {"map_a": _map_a(state), "map_b": _map_b(state),
                              "routes": _tube_routes(e.sculpt),
                              "edits": len(e._obj(glass)._construction_args["edits"])}
        return _ok({"glass": sc["glass"], "receiver": sc["receiver"],
                    "tubes": None if sc["tubes"] is None else len(sc["tubes"]),
                    "map_a": _map_a(state), "map_b": _map_b(state),
                    "handles": len(sc["handles"]), "edges": _limits(e.sculpt, e.scene),
                    "note": "Map A is the spread of each edge bundle's optical path length to its target (0 is "
                            "perfect); Map B the share of each tube's light that reaches the receiver."})
    except Exception as exc:  # noqa: BLE001 -- errors are values (KA4)
        return _error(f"{type(exc).__name__}: {exc}")


def _tube_routes(session: Any) -> Dict[str, List[List[Any]]]:
    if session.tubes is None:
        return {}
    return {t.tube_id: [[_route_text(r), round(w, 4)] for r, w in t.routes] for t in session.tubes.tubes}


def list_flux_tubes() -> Dict[str, Any]:
    """The tubes: each one's share of the source's power, the share of it delivered (Map B), its
    main route with that route's share of the tube's light, and Map C: the share of its light
    outside the window its source's étendue would fill at the receiver (for an extended source).
    Where the optics and a source's light are mirror-symmetric, each tube's partner and its Map B
    minus the partner's; otherwise ``unpaired`` says why."""
    from ..analysis.dilution import DilutionError, map_c  # noqa: PLC0415
    try:
        s = _session()
        if s.tubes is None:
            return _error("the sculpting has no tubes (no receiver was found); its map is Map A only")
        try:
            mc, why = map_c(_editor().scene, s.tubes), None
        except DilutionError as exc:
            mc, why = None, str(exc)
        pairs, unpaired = _tube_pairs(s)
        out = []
        for t in s.tubes.tubes:
            main = t.routes[0] if t.routes else None
            row = {"tube_id": t.tube_id, "power_fraction": round(t.power_fraction, 6),
                   "delivered_fraction": round(t.delivered_fraction, 6),
                   "main_route": None if main is None else _route_text(main[0]),
                   "main_route_share": None if main is None else round(main[1], 4),
                   "other_routes": max(0, len(t.routes) - 1)}
            if mc is not None:
                share = mc.tube(t.tube_id).outside_share
                row["map_c"] = None if share is None else round(share, 4)
            if pairs is not None and pairs.partner(t.tube_id) is not None:
                mate = s.tubes.tube(pairs.partner(t.tube_id))
                row["partner"] = mate.tube_id
                row["partner_difference"] = round(t.delivered_fraction - mate.delivered_fraction, 6)
            out.append(row)
        reply = {"tubes": out, "outside_fraction": {k: round(v, 6) for k, v in s.tubes.outside_fraction.items()}}
        if unpaired:
            reply["unpaired"] = unpaired
        if pairs is not None:
            reply["paired_about"] = pairs.line.name
            if pairs.axis is not None:           # about a scene axis: the elements off it are what the pairs read
                reply["misaligned"] = [{"element": m.element, "decenter": m.decenter, "tilt_deg": m.tilt_deg}
                                       for m in pairs.misaligned]
        if mc is not None:
            reply["dilution"] = {d.source: {"window_dilution": round(d.window_dilution, 4),
                                            "ideal_half_window": round(d.ideal_half_window, 6)} for d in mc.sources}
            reply["note"] = ("map_c is the share of a tube's light outside the window its source's étendue would "
                             "fill at the receiver (0 is ideal); window_dilution, the window the light needs over "
                             "the source's étendue (1 is ideal)")
        else:
            reply["note"] = f"étendue dilution (Map C) is not computed for this scene: {why}"
        return _ok(reply)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def _tube_pairs(s: Any) -> tuple:
    """The session's tube pairs, as cut (a later edit does not unpair them: it shows in their
    differences), and why a source (or ``all``) has none."""
    return s.pairs, dict(s.unpaired)


def _bundle_asymmetry(s: Any) -> Optional[List[Dict[str, Any]]]:
    """Map A's asymmetry: each bundle against its mirror image about the scene axis the glass is bound to,
    else about its declared line."""
    from ..analysis import edge_bundles as eb  # noqa: PLC0415
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    if s.bundles is None:
        return None
    scene = _editor().scene
    axis = sym.pairing_axis(scene, s.glass)              # about the scene axis it is bound to (C-SYM-11)
    if axis is not None:
        line = axis.line
    else:
        own = sym.declared(next(o for o in scene.objs if o.name == s.glass))
        if own is None or len(own.lines) != 1:
            return None
        line = next(iter(own.lines.values()))
    rows = [{k: (round(v, 12) if isinstance(v, float) else v) for k, v in a.summary().items()}
            for a in eb.bundle_asymmetry(s.bundles, line)]
    if not rows and axis is not None:                    # an empty list would read as "no asymmetry"
        return [{"about": axis.name, "note": "no bundle is the mirror image of another about the scene axis: the "
                                              "lens's design edge points moved off it with the lens; its decenter "
                                              "and tilt are in misalignment_report"}]
    return rows


def _crossings(s: Any, scene: Any, tube: Any) -> List[Dict[str, Any]]:
    """For the tube's main route, each hit on a spline edge of the sculpted glass, with the handles
    nearest where the tube's rays cross it."""
    from ..analysis import first_order as fo  # noqa: PLC0415
    if not tube.routes:
        return []
    main = tube.routes[0][0]
    glass = fo._glass(scene, s.glass)
    params: Dict[int, List[float]] = {}
    for a in tube.arrivals:
        if a.route != main:
            continue
        for h in a.hits:
            if h.surface != s.glass or h.edge is None:
                continue
            try:
                span = fo._span(glass, h.edge)
            except fo.FirstOrderError:
                continue
            params.setdefault(h.edge, []).append(span.shape.nearest(h.point)[1])
    labels = {x["edge"]: x["label"] for x in s.handles_state(scene)}
    out = []
    for step, (surface, edge, event) in enumerate(main):
        entry = {"step": step, "surface": surface, "edge": labels.get(edge, edge), "event": event}
        if surface == s.glass and edge in params:
            lo, hi = min(params[edge]), max(params[edge])
            n = len(fo._span(glass, edge).shape.points)
            centre = (lo + hi) / 2
            near = sorted(range(1, n - 1), key=lambda i: abs(i - centre))[:max(NEAR, math.ceil(hi) - math.floor(lo) + 1)]
            entry["crossed_between_points"] = [round(lo, 3), round(hi, 3)]
            entry["handles"] = [f"{s.glass}/{labels.get(edge, edge)}/{i}" for i in sorted(near)]
        out.append(entry)
    return out


def describe_flux_tube(tube_id: str) -> Dict[str, Any]:
    """One tube: its routes with their shares, and the crossings of its main route in order, each
    with the handles nearest where the tube's rays cross (the ones that move its light)."""
    try:
        s = _session()
        if s.tubes is None:
            return _error("the sculpting has no tubes")
        ids = [t.tube_id for t in s.tubes.tubes]
        if tube_id not in ids:
            return _error(f"no tube {tube_id!r}; tubes: {', '.join(ids)} (list_flux_tubes)")
        t = s.tubes.tube(tube_id)
        return _ok({"tube_id": tube_id, "power_fraction": round(t.power_fraction, 6),
                    "delivered_fraction": round(t.delivered_fraction, 6),
                    "routes": [{"route": _route_text(r), "share": round(w, 4)} for r, w in t.routes[:8]],
                    "routes_not_shown": max(0, len(t.routes) - 8),
                    "rays": len(t.seeds), "arrivals": len(t.arrivals),
                    "crossings": _crossings(s, _editor().scene, t)})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def list_sculpt_handles(edge: Optional[str] = None, tube_id: Optional[str] = None,
                        max_items: int = MAX_HANDLES) -> Dict[str, Any]:
    """The handles: each one's id, edge, point, outward normal, the shorter adjacent chord, its preview
    limit as a move (scene units for a point, degrees for a tangent), and the tubes and bundle rays
    that cross its two spans. Filter by edge label or by a tube; at most ``max_items``."""
    try:
        s, e = _session(), _editor()
        from ..analysis import first_order as fo  # noqa: PLC0415
        max_items = int(max_items)
        if max_items < 1:
            raise ValueError(f"max_items is at least 1, got {max_items}")
        handles = s.handles_state(e.scene)
        labels = sorted({str(h["label"] or h["edge"]) for h in handles})
        if edge is not None and str(edge) not in labels:
            return _error(f"no edge {edge!r} with handles; edges: {', '.join(labels)}")
        glass = fo._glass(e.scene, s.glass)
        crossed: Dict[tuple, Counter] = {}
        if s.tubes is not None:
            if tube_id is not None and tube_id not in [t.tube_id for t in s.tubes.tubes]:
                return _error(f"no tube {tube_id!r} (list_flux_tubes)")
            for t in s.tubes.tubes:
                for a in t.arrivals:
                    for h in a.hits:
                        if h.surface == s.glass and h.edge is not None:
                            try:
                                p = fo._span(glass, h.edge).shape.nearest(h.point)[1]
                            except fo.FirstOrderError:
                                continue
                            crossed.setdefault((h.edge, int(p)), Counter())[t.tube_id] += 1
        elif tube_id is not None:
            return _error("the sculpting has no tubes")
        bundle_hits: Counter = Counter()
        if s.bundles is not None:
            for b in s.bundles.bundles:
                for r in b.counted:
                    for h in r.hits:
                        bundle_hits[(h.edge, int(fo._span(glass, h.edge).shape.nearest(h.point)[1]))] += 1
        out = []
        for h in handles:
            if edge is not None and str(h["label"] or h["edge"]) != str(edge):
                continue
            spans = [(h["edge"], h["index"] - 1), (h["edge"], h["index"])]
            tubes = Counter()
            for sp in spans:
                tubes.update(crossed.get(sp, Counter()))
            if tube_id is not None and tube_id not in tubes:
                continue
            out.append({"handle_id": h["handle_id"], "edge": h["label"] or h["edge"], "index": h["index"],
                        "partner": h["partner"], "point": [round(h["x"], 6), round(h["y"], 6)],
                        "outward_normal": [round(v, 6) for v in h["normal"]], "chord": round(h["chord"], 6),
                        "limit_position": round(h["limit"] * h["chord"], 8),
                        "limit_normal_deg": round(math.degrees(h["limit"]), 6),
                        "tubes": sorted(tubes), "bundle_rays": sum(bundle_hits.get(sp, 0) for sp in spans)})
        return _ok({"handles": out[:max_items], "shown": min(len(out), max_items), "total": len(out),
                    "truncated": len(out) > max_items,
                    "note": "a 'position' move of delta pushes the point delta along its outward normal; a "
                            "'normal' move turns its tangent delta degrees counter-clockwise; a handle with a "
                            "partner moves with it (the same push, the opposite turn) unless the move is "
                            "symmetric=false; past the limit "
                            "the first-order preview is not trusted (apply re-traces). The limit is how far the "
                            "preview can be trusted, not a step size."})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def _check_handle(handle_id: Any) -> str:
    s, e = _session(), _editor()
    ids = [h["handle_id"] for h in s.handles_state(e.scene)]
    if handle_id not in ids:
        raise LookupError(f"no handle {handle_id!r}; handles are '{s.glass}/<edge>/<index>', e.g. "
                          f"{', '.join(ids[:3])} (list_sculpt_handles)")
    return handle_id


def _symmetric(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"symmetric is true (the handle and its mirror partner move together) or false "
                         f"(the handle alone, a declared break), got {value!r}")
    return value


def preview_handle_move(handle_id: str, delta: float, kind: str = "position",
                        symmetric: bool = True) -> Dict[str, Any]:
    """The first-order change of a move, nothing traced: per bundle the mean change of S and the spread
    it would give, per tube the mean change of its arrivals' S, and whether the move is within the
    edge's preview limit (past it, apply to know). A handle with a partner moves with it unless
    ``symmetric`` is false; ``partner`` says which moved."""
    try:
        state = _send({"type": "sculpt_preview", "handle_id": _check_handle(handle_id),
                       "kind": _kind(kind), "delta": _number(delta, "delta"), "symmetric": _symmetric(symmetric)})
        if state["error"]:
            return _error(state["error"])
        p, full = state["sculpt"]["preview"], _session().preview
        out = {"handle_id": handle_id, "kind": kind, "delta": p["delta"], "partner": p["partner"],
               "drag_ratio": p["ratio"], "limit": p["limit"], "trusted": p["trusted"]}
        if "bundles" in p:
            out["bundles"] = []
            for bid, v in p["bundles"].items():
                ch = list(full["bundle_changes"][bid].values())
                out["bundles"].append({"bundle_id": bid, "spread_before": v["spread_before"],
                                       "spread_after": v["spread_after"], "rms_before": v["rms_before"],
                                       "rms_after": v["rms_after"],
                                       "mean_change": sum(ch) / len(ch) if ch else 0.0})
        if "tubes" in p:
            out["tubes"] = [{"tube_id": tid, "mean_change": v["mean_dopl"], "arrivals_moved": v["arrivals_moved"]}
                            for tid, v in p["tubes"].items() if v["arrivals_moved"]]
        return _ok(out)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def apply_handle_move(handle_id: str, delta: float, kind: str = "position", symmetric: bool = True) -> Dict[str, Any]:
    """Make the move: the edit recorded in the glass's edit list, the tubes and bundles traced again.
    Returns the maps after it, the events (a tube split, total internal reflection switched, light
    leaving the receiver, rays leaving a bundle's route), and the edge's preview limit, measured from
    this move. An edit that breaks the outline is refused, the scene unchanged. A handle with a
    partner moves with it unless ``symmetric`` is false (a declared break)."""
    try:
        state = _send({"type": "sculpt_apply", "handle_id": _check_handle(handle_id),
                       "kind": _kind(kind), "delta": _number(delta, "delta"), "symmetric": _symmetric(symmetric)})
        sc = state["sculpt"]
        if state["error"]:
            return {"status": "error", "message": state["error"], "events": sc["events"] if sc else []}
        s = _session()
        return _ok({"edits": len(_editor()._obj(s.glass)._construction_args["edits"]),
                    "map_a": _map_a(state), "map_b": _map_b(state), "events": sc["events"],
                    "edges": _limits(s, _editor().scene), "trace_seconds": round(sc["trace_seconds"], 3)})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def undo_handle_move() -> Dict[str, Any]:
    """Undo the last change (an applied move), the light traced again. Undoing past sculpt_start ends
    the session with the glass as it was."""
    try:
        _session()
        state = _send({"type": "sculpt_undo"})
        if state["error"]:
            return _error(state["error"])
        if state["sculpt"] is None:
            return _ok({"sculpting": False, "note": "undone past sculpt_start: the glass is its recipe again"})
        s = _session()
        return _ok({"sculpting": True, "edits": list(_editor()._obj(s.glass)._construction_args["edits"]),
                    "map_a": _map_a(state), "map_b": _map_b(state)})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def sculpt_report(svg_path: Optional[str] = None) -> Dict[str, Any]:
    """The session so far: the edits made since sculpt_start (and how many the glass held before), Map A
    and Map B against the start, the tube routes gained and lost, and the drawing written to
    ``svg_path`` (default `DEFAULT_REPORT`), described, not returned (KA8)."""
    try:
        s, e = _session(), _editor()
        state = e.state(draw=True)
        base = _STATE["baseline"] or {}
        now_routes = _tube_routes(s)
        diff = []
        for tid, routes in now_routes.items():
            before = {r for r, w in base.get("routes", {}).get(tid, []) if w >= 0.05}
            after = {r for r, w in routes if w >= 0.05}
            if before != after:
                diff.append({"tube_id": tid, "gained": sorted(after - before), "lost": sorted(before - after)})
        path = Path(svg_path or DEFAULT_REPORT).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(state["svg"], encoding="utf-8")
        counts = Counter()
        for cls in ("sculpt-tube", "sculpt-bundle-ray", "sculpt-span", "sculpt-isoline", "sculpt-handle",
                    "sculpt-mirror-line", "sculpt-symmetry-pair", "sculpt-symmetry-point"):
            counts[cls] = state["svg"].count(f'class="{cls}"')
        edits = list(e._obj(s.glass)._construction_args["edits"])
        earlier = min(base.get("edits", 0), len(edits))
        return _ok({"glass": s.glass, "edits": edits[earlier:], "edits_before_start": earlier,
                    "map_a": {"start": base.get("map_a"), "now": _map_a(state)},
                    "map_b": {"start": base.get("map_b"), "now": _map_b(state)},
                    "route_changes": diff, "map_a_asymmetry": _bundle_asymmetry(s),
                    "svg": {"path": str(path), "bytes": path.stat().st_size, "elements": dict(counts),
                            "showing": f"Map {s.map}"}})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


# --- symmetry ------------------------------------------------------------------------------

#: The most constraints `list_symmetry_constraints` and `infer_symmetry` return by default (KA8).
MAX_CONSTRAINTS = 40
#: The most rows `symmetry_report` returns by default, worst first.
REPORT_TOP = 20


def _owners(measured: Any) -> List[str]:
    return [o for o, _ in measured.sets]


def _check_owner(measured: Any, owner: Any) -> None:
    if owner is not None and owner not in _owners(measured):
        raise LookupError(f"no symmetry owned by {owner!r}; owners: {', '.join(_owners(measured)) or 'none'} "
                          f"(list_symmetry_constraints)")


def _cap(max_items: Any) -> int:
    n = int(max_items)
    if n < 1:
        raise ValueError(f"max_items is at least 1, got {n}")
    return n


def _line_dict(line: Any) -> Dict[str, Any]:
    return {"name": line.name, "point": [round(v, 9) for v in line.point],
            "direction": [round(v, 9) for v in line.direction]}


def list_symmetry_constraints(owner: Optional[str] = None, max_items: int = MAX_CONSTRAINTS) -> Dict[str, Any]:
    """The scene's mirror lines and symmetry constraints: each designed element's own (rebuilt from its
    recipe) and the user's (``owner`` "user", saved with the scene). Each constraint with its id, kind,
    what it ties, and the dict `declare_symmetry` takes; at most ``max_items``."""
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    try:
        e, n = _editor(), _cap(max_items)
        measured = sym.scene_report(e.scene)
        _check_owner(measured, owner)
        lines, rows = [], []
        for o, st in measured.sets:
            if owner is not None and o != owner:
                continue
            lines += [{"owner": o, **_line_dict(ln)} for ln in st.lines.values()]
            for c in st.constraints:
                rows.append({"id": c.id, "owner": o, "kind": c.kind,
                             "line": c.about if isinstance(c, (sym.Symmetric, sym.SymmetricEdges)) else c.line,
                             "constraint": sym.constraint_dict(c)})
        return _ok({"lines": lines, "constraints": rows[:n], "shown": min(n, len(rows)), "total": len(rows),
                    "truncated": len(rows) > n, "owners": _owners(measured),
                    "note": "an element's own constraints come from its recipe and are not saved; the user's "
                            "are. symmetry_report measures them."})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def symmetry_report(owner: Optional[str] = None, status: Optional[str] = None, top: int = REPORT_TOP,
                    tol: Optional[float] = None, angle_tol_deg: Optional[float] = None) -> Dict[str, Any]:
    """Every constraint's residual on the scene as it is, worst first: how far from holding it is (scene
    units and degrees), its status against the tolerances, its owner, and whether it ties optics or
    light. The counts are of all; the rows at most ``top``, filtered by owner and status."""
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    try:
        e, top = _editor(), _cap(top)
        if status is not None and status not in ("holds", "broken", "unresolved"):
            raise ValueError(f"status is 'holds', 'broken' or 'unresolved', got {status!r}")
        t = sym.DISTANCE_TOL if tol is None else _number(tol, "tol")
        a = sym.ANGLE_TOL_DEG if angle_tol_deg is None else _number(angle_tol_deg, "angle_tol_deg")
        if t <= 0 or a <= 0:
            raise ValueError("tol and angle_tol_deg must be positive")
        measured = sym.scene_report(e.scene, t, a)
        _check_owner(measured, owner)
        if owner is not None:
            measured = sym.scene_report(e.scene, t, a, owner=owner)
        rep = measured.report.as_dict()
        rows = [dict(r, owner=o) for r, o in zip(rep["entries"], measured.owners)
                if status is None or r["status"] == status]
        rep.update(entries=rows[:top], shown=min(top, len(rows)), matching=len(rows), truncated=len(rows) > top,
                   owners=_owners(measured))
        if not measured.sets:
            rep["note"] = ("the scene declares no symmetry: no element declares its own, and the user has "
                           "declared none (infer_symmetry proposes some)")
        else:
            rep["note"] = ("distance in scene units, angle_deg in degrees, null where a reference does not "
                           "resolve (the detail says why); optics_hold and light_holds keep the glasses and "
                           "mirrors apart from the sources and receivers")
        return _ok(rep)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def declare_symmetry(constraints: List[Dict[str, Any]], line: Optional[Dict[str, Any]] = None,
                     replace: bool = False) -> Dict[str, Any]:
    """Add constraints to the user's symmetry, saved with the scene (undoable like any change): each a
    dict as list_symmetry_constraints or infer_symmetry gives it, each resolving on the scene. ``line``
    declares a mirror line they name; a line an element declares can be named without it. ``replace``
    drops the user's earlier constraints first."""
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    try:
        e = _editor()
        if not isinstance(replace, bool):
            raise ValueError(f"replace is true or false, got {replace!r}")
        if not isinstance(constraints, list) or not constraints:
            raise ValueError("constraints is a non-empty list of constraint dicts (list_symmetry_constraints "
                             "gives them as 'constraint')")
        before = sym.user_symmetry(e.scene)
        n_before = 0 if before is None or replace else len(before.constraints)
        state = _send({"type": "symmetry_declare", "constraints": constraints, "line": line, "replace": replace})
        if state["error"]:
            return _error(state["error"])
        user = sym.user_symmetry(e.scene)
        mine = sym.scene_report(e.scene, owner=sym.USER).report
        return _ok({"declared": len(user.constraints), "added": len(user.constraints) - n_before,
                    "lines": [_line_dict(ln) for ln in user.lines.values()],
                    "holds": mine.holds, "broken": mine.broken,
                    "worst": None if mine.worst is None else mine.as_dict(top=1)["entries"][0],
                    "note": "saved with the scene (its file's 'symmetry'); undo removes them"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def infer_symmetry(point: List[float], direction: List[float], name: str = "mirror",
                   tol: Optional[float] = None, accept: bool = False,
                   max_items: int = MAX_CONSTRAINTS) -> Dict[str, Any]:
    """What is mirror-symmetric about the line through ``point`` along ``direction``, within ``tol``:
    pairs of Hermite points and vertices, edges, whole glasses and objects. Proposed, none applied,
    unless ``accept``: then those not already declared are declared as the user's (declare_symmetry)."""
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    try:
        e, n = _editor(), _cap(max_items)
        if not isinstance(accept, bool):
            raise ValueError(f"accept is true or false, got {accept!r}")
        if not isinstance(name, str) or not name:
            raise ValueError("name is the mirror line's name, a non-empty string")
        try:
            p = [_number(v, "point") for v in point]
            d = [_number(v, "direction") for v in direction]
        except TypeError:
            raise ValueError("point and direction are [x, y]") from None
        if len(p) != 2 or len(d) != 2:
            raise ValueError("point and direction are [x, y]")
        t = sym.DISTANCE_TOL if tol is None else _number(tol, "tol")
        if t <= 0:
            raise ValueError("tol must be positive")
        line = sym.MirrorLine(name, tuple(p), tuple(d))
        found = sym.infer_symmetry(e.scene, line, t)
        declared = {c.id for _, st in sym.scene_symmetry(e.scene) for c in st.constraints}
        rows = [{"id": c.id, "kind": c.kind, "already_declared": c.id in declared,
                 "constraint": sym.constraint_dict(c)} for c in found.constraints]
        out = {"line": _line_dict(line), "proposed": rows[:n], "shown": min(n, len(rows)), "total": len(rows),
               "truncated": len(rows) > n, "new": sum(not r["already_declared"] for r in rows)}
        if accept:
            new = [r["constraint"] for r in rows if not r["already_declared"]]
            if new:
                state = _send({"type": "symmetry_declare", "constraints": new, "line": _line_dict(line)})
                if state["error"]:
                    return _error(state["error"])
            out["accepted"] = len(new)
        else:
            out["note"] = "nothing applied: declare_symmetry the ones to keep, or call again with accept=true"
        return _ok(out)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


# --- generators ----------------------------------------------------------------------------


def _optic_names() -> List[str]:
    from ..optical_elements import generators as gn  # noqa: PLC0415
    return [o.name for o in gn._optics(_editor().scene) if o.name]


def list_generators(name: Optional[str] = None) -> Dict[str, Any]:
    """Each optic's declared generator (how its 2D section becomes a solid: revolve, extrude, free, or
    none declared) and the generators its design offers, each with why."""
    from ..optical_elements import generators as gn  # noqa: PLC0415
    try:
        e, names = _editor(), _optic_names()
        if name is not None and name not in names:
            raise LookupError(f"no optic named {name!r}; optics: {', '.join(names) or 'none'}")
        rows = []
        for o in gn._optics(e.scene):
            if name is not None and o.name != name:
                continue
            g = gn.generator_of(o)
            group = gn.symmetry_group(o)
            rows.append({"name": o.name, "declared": None if g is None else g.as_dict(), "offers": gn.offers(o),
                         "group": None if group is None else group.as_dict()})
        return _ok({"optics": rows, "note": "the section does not decide the solid: declare_generator chooses one "
                                            "(an extrusion needs its length); the profile export reads it"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def declare_generator(name: str, generator: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Declare how an optic's section becomes a solid, saved with the scene (undoable): ``{"kind":
    "revolve", "axis": {"point", "direction"}}``, ``{"kind": "extrude", "length", "ends"?}``,
    ``{"kind": "free"}``, or null to clear it."""
    from ..optical_elements import generators as gn  # noqa: PLC0415
    try:
        names = _optic_names()
        if name not in names:
            raise LookupError(f"no optic named {name!r}; optics: {', '.join(names) or 'none'} (list_generators)")
        if generator is not None:
            gn.generator_from_dict(generator)                # checked here, with its own message (KA9)
        state = _send({"type": "generator_declare", "name": name, "generator": generator})
        if state["error"]:
            return _error(state["error"])
        g = gn.generator_of(_editor()._obj(name))
        return _ok({"name": name, "declared": None if g is None else g.as_dict(),
                    "exact_for": gn.reduce_one(_editor()._obj(name)).as_dict()})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def reduction_report() -> Dict[str, Any]:
    """Which rays the scene's 2D trace is exact for, given the declared generators: per optic its claim
    ('all rays', 'p3 = 0', 'meridional rays', 'none') and why, the group the optics share, the light's,
    and the scene's claim, the narrowest. Nothing is claimed for an optic with no generator."""
    from ..optical_elements import generators as gn  # noqa: PLC0415
    try:
        return _ok(gn.reduction_report(_editor().scene).as_dict())
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


# --- symmetry axes -------------------------------------------------------------------------

def _axes_out(e: Any) -> Dict[str, Any]:
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    return {"axes": [a.as_dict() for a in sym.scene_axes(e.scene).values()]}


def set_symmetry_axis(name: str = "axis", point: Optional[List[float]] = None,
                      direction: Optional[List[float]] = None, generator: str = "revolve",
                      delete: bool = False) -> Dict[str, Any]:
    """Place a symmetry axis in the scene, or replace the one of that name (``point`` and ``direction``
    as [x, y]; ``generator`` revolve, extrude or mirror), or remove it (``delete``). An axis is reference
    geometry: saved with the scene, drawn, never traced."""
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    try:
        e = _editor()
        if not isinstance(name, str) or not name:
            raise ValueError("name is the axis's name, a non-empty string")
        if not isinstance(delete, bool):
            raise ValueError(f"delete is true or false, got {delete!r}")
        if delete:
            state = _send({"type": "axis_delete", "name": name})
        else:
            if point is None or direction is None:
                raise ValueError("point and direction are [x, y] (delete=true removes an axis)")
            try:
                p = [_number(v, "point") for v in point]
                d = [_number(v, "direction") for v in direction]
            except TypeError:
                raise ValueError("point and direction are [x, y]") from None
            if len(p) != 2 or len(d) != 2:
                raise ValueError("point and direction are [x, y]")
            if generator not in sym.GENERATORS:
                raise ValueError(f"generator is one of {', '.join(sym.GENERATORS)}, got {generator!r}")
            state = _send({"type": "axis_set", "name": name, "point": p, "direction": d, "generator": generator})
        if state["error"]:
            return _error(state["error"])
        return _ok({**_axes_out(e), "note": "saved with the scene (its file's 'symmetry_axes'); undoable"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def bind_to_axis(element: str, axis: str = "axis") -> Dict[str, Any]:
    """Bind a designed element to a scene axis in measure mode: a coaxial constraint of the user's,
    saved with the scene. The element stays where it is; its decenter and tilt are measured."""
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    try:
        e = _editor()
        if not isinstance(element, str) or not element:
            raise ValueError("element is a designed element's name (list_generators lists the optics)")
        if axis not in sym.scene_axes(e.scene):
            raise LookupError(f"no axis {axis!r}; axes: {', '.join(sym.scene_axes(e.scene)) or 'none'} "
                              f"(set_symmetry_axis places one)")
        state = _send({"type": "axis_bind", "element": element, "axis": axis})
        if state["error"]:
            return _error(state["error"])
        owner = e._owner(e._obj(element)).name
        dec, tilt = sym.coaxial_offsets(e.scene, owner, axis)
        return _ok({"element": owner, "axis": axis, "decenter": dec, "tilt_deg": tilt,
                    "note": "decenter in scene units, positive on the right of the axis's direction; tilt in "
                            "degrees, counter-clockwise from the axis"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def attach_to_axis(element: str, axis: str = "axis", along: Optional[float] = None, decenter: float = 0.0,
                   tilt_deg: float = 0.0, detach: bool = False) -> Dict[str, Any]:
    """Attach a designed element to a scene axis: moved and turned rigidly so its own line lies on the
    axis, with its centre ``along`` it (default: where it is), off it by ``decenter`` and turned by
    ``tilt_deg``; moving the axis then moves it. Called again on an attached element, it changes its
    offsets (a tolerance sweep changes numbers, not geometry). ``detach`` leaves it where it is."""
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    try:
        e = _editor()
        if not isinstance(element, str) or not element:
            raise ValueError("element is a designed element's name (list_generators lists the optics)")
        if not isinstance(detach, bool):
            raise ValueError(f"detach is true or false, got {detach!r}")
        owner = e._owner(e._obj(element))
        if detach:
            state = _send({"type": "axis_detach", "element": owner.name})
        else:
            if axis not in sym.scene_axes(e.scene):
                raise LookupError(f"no axis {axis!r}; axes: {', '.join(sym.scene_axes(e.scene)) or 'none'} "
                                  f"(set_symmetry_axis places one)")
            d, t = _number(decenter, "decenter"), _number(tilt_deg, "tilt_deg")
            a = None if along is None else _number(along, "along")
            current = sym.attachment_of(owner)
            if current is not None and current.axis == axis:
                state = _send({"type": "axis_offsets", "element": owner.name, "along": a, "decenter": d,
                               "tilt_deg": t})
            else:
                state = _send({"type": "axis_attach", "element": owner.name, "axis": axis, "along": a,
                               "decenter": d, "tilt_deg": t})
        if state["error"]:
            return _error(state["error"])
        if detach:
            return _ok({"element": owner.name, "attached": None, "note": "left where it is; still measured"})
        dec, tilt = sym.coaxial_offsets(e.scene, owner.name, axis)
        return _ok({"element": owner.name, "attached": sym.attachment_of(e._owner(e._obj(owner.name))).as_dict(),
                    "measured": {"decenter": dec, "tilt_deg": tilt},
                    "note": "saved with the scene; moving the axis (set_symmetry_axis) moves it"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def misalignment_report(axis: Optional[str] = None, tol: Optional[float] = None,
                        angle_tol_deg: Optional[float] = None) -> Dict[str, Any]:
    """The misalignment table: each element bound to a scene axis (or to ``axis``), its signed decenter
    and tilt, holds or broken against the tolerances, worst first."""
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    try:
        e = _editor()
        t = sym.DISTANCE_TOL if tol is None else _number(tol, "tol")
        a = sym.ANGLE_TOL_DEG if angle_tol_deg is None else _number(angle_tol_deg, "angle_tol_deg")
        if t <= 0 or a <= 0:
            raise ValueError("the tolerances must be positive")
        if axis is not None and axis not in sym.scene_axes(e.scene):
            raise LookupError(f"no axis {axis!r}; axes: {', '.join(sym.scene_axes(e.scene)) or 'none'}")

        def num(v: float) -> Any:
            return v if math.isfinite(v) else None
        rows = [{"element": r.element, "axis": r.axis, "decenter": num(r.decenter), "tilt_deg": num(r.tilt_deg),
                 "status": r.status, "detail": r.detail} for r in sym.misalignment(e.scene, axis, t, a)]
        out = {**_axes_out(e), "rows": rows, "tol": t, "angle_tol_deg": a}
        if not rows:
            out["note"] = "no element is bound to an axis (bind_to_axis)"
        return _ok(out)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


# --- the registration ----------------------------------------------------------------------

_HANDLE = {"type": "string", "description": "A handle's id, 'glass/edge/index', as list_sculpt_handles gives it."}
_DELTA = {"type": "number", "description": "The move: scene units along the outward normal for 'position' "
                                           "(positive outward), degrees counter-clockwise for 'normal'."}
_KIND = {"type": "string", "enum": ["position", "normal"], "default": "position",
         "description": "'position' moves the point; 'normal' turns its tangent."}
_SYMMETRIC = {"type": "boolean", "default": True,
              "description": "Move the handle's mirror partner with it (the same push, the opposite turn), "
                             "where the glass declares one; false moves the handle alone, a declared break."}
_OWNER = {"type": "string", "description": "Only this owner's: a designed element's name, or 'user' (the "
                                           "constraints declared on the scene), as list_symmetry_constraints "
                                           "names them."}
_XY = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}

TOOLS = [
    (sculpt_start, "Begin sculpting a designed glass of the attached scene (a recipe with spline edges, such as "
                   "an RR lens): it becomes a sculpted glass whose edits are recorded, its source's light is cut "
                   "into flux tubes at the receiver (a detector), and an RR lens's two edge bundles are aimed. "
                   "Returns Map A (each bundle's optical path length spread to its target: 0 is a perfect "
                   "design), Map B (each tube's delivered share) and each edge's preview limit.",
     {"type": "object", "properties": {
         "glass": {"type": "string", "description": "The designed glass's name in the scene."},
         "receiver": {"type": "string", "description": "The detector the tubes are cut at; the scene's only "
                                                       "detector if not given."},
         "tubes": {"type": "integer", "description": "How many tubes, 2 to 20.", "default": 8},
         "bundles": {"type": "boolean", "description": "Aim the edge bundles (RR lens only).", "default": True}},
      "required": ["glass"]}),
    (list_flux_tubes, "The flux tubes of the sculpting session: each one's share of the source's power, the "
                      "share of it delivered to the receiver (Map B), and its main route. Where the scene is "
                      "mirror-symmetric, optics and light, each tube's partner and the Map B difference "
                      "between them; 'unpaired' says why a source's tubes have none.",
     {"type": "object", "properties": {}}),
    (describe_flux_tube, "One flux tube: its routes with their shares, and the surfaces its main route crosses, "
                         "in order, each with the handles nearest where the tube's rays cross it.",
     {"type": "object", "properties": {"tube_id": {"type": "string",
                                                   "description": "A tube's id, as list_flux_tubes gives it."}},
      "required": ["tube_id"]}),
    (list_sculpt_handles, "The handles of the sculpted glass: each one's id, edge, point, outward normal, the "
                          "shorter adjacent chord, its preview limit as a move, and the tubes and bundle rays "
                          "that cross it. Filter by edge label or by tube.",
     {"type": "object", "properties": {
         "edge": {"type": "string", "description": "An edge label (an RR lens: 'N' faces the source, 'X' the "
                                                   "receiver)."},
         "tube_id": {"type": "string", "description": "Only the handles this tube crosses."},
         "max_items": {"type": "integer", "description": "At most this many.", "default": MAX_HANDLES}}}),
    (preview_handle_move, "Estimate a handle move at first order, with nothing traced and nothing changed: per "
                          "bundle the mean change of S and the spread and rms the move would give (the rms is "
                          "smooth in the move, the spread is not), per tube the mean "
                          "change. 'trusted' is false past the edge's preview limit: then apply it to know.",
     {"type": "object", "properties": {"handle_id": _HANDLE, "delta": _DELTA, "kind": _KIND,
                                       "symmetric": _SYMMETRIC},
      "required": ["handle_id", "delta"]}),
    (apply_handle_move, "Make a handle move: the edit is recorded and the light traced again (about a second). "
                        "Returns Map A and Map B after it, the events (a tube split, total internal reflection "
                        "switched, light leaving the receiver, rays leaving a bundle's route; an outline broken "
                        "is refused), and the preview limits, measured from this move. On a symmetric "
                        "glass the handle's mirror partner moves with it unless symmetric is false.",
     {"type": "object", "properties": {"handle_id": _HANDLE, "delta": _DELTA, "kind": _KIND,
                                       "symmetric": _SYMMETRIC},
      "required": ["handle_id", "delta"]}),
    (undo_handle_move, "Undo the last applied move; the light is traced again.",
     {"type": "object", "properties": {}}),
    (sculpt_report, "The sculpting session so far: the edit list, Map A and Map B at the start and now, Map A's "
                    "asymmetry (each edge bundle's S against its mirror bundle's, ray by ray), the "
                    "tube routes gained and lost, and the drawing written to an SVG file (its path, size and "
                    "element counts are returned, not the drawing).",
     {"type": "object", "properties": {"svg_path": {"type": "string", "description": "Where to write the "
                                                    "drawing; _sculpt_runs/sculpt_report.svg if not given."}}}),
    (list_symmetry_constraints, "The mirror lines and symmetry constraints of the attached scene: each designed "
                                "element's own (from its recipe, such as an RR lens's mirror pairs) and the "
                                "user's (owner 'user', saved with the scene). Each constraint's id, kind, line, "
                                "and the dict declare_symmetry takes.",
     {"type": "object", "properties": {
         "owner": _OWNER,
         "max_items": {"type": "integer", "description": "At most this many constraints.",
                       "default": MAX_CONSTRAINTS}}}),
    (symmetry_report, "Measure the scene's symmetry constraints as the scene is now: each one's residual (how "
                      "far from holding: a distance in scene units and an angle in degrees), holds or broken "
                      "against the tolerances, worst first, and whether the optics' constraints hold and the "
                      "light's (sources, receivers).",
     {"type": "object", "properties": {
         "owner": _OWNER,
         "status": {"type": "string", "enum": ["holds", "broken", "unresolved"],
                    "description": "Only the constraints with this status."},
         "top": {"type": "integer", "description": "At most this many rows, worst first.", "default": REPORT_TOP},
         "tol": {"type": "number", "description": "The distance within which a constraint holds, scene units "
                                                  "(1e-9 if not given)."},
         "angle_tol_deg": {"type": "number", "description": "The angle within which it holds, degrees "
                                                            "(1e-6 if not given)."}}}),
    (declare_symmetry, "Declare symmetry constraints on the attached scene, as the user's: saved with the scene "
                       "and undoable. Each constraint is a dict as list_symmetry_constraints or infer_symmetry "
                       "gives it ('constraint'), and must resolve on the scene.",
     {"type": "object", "properties": {
         "constraints": {"type": "array", "items": {"type": "object"},
                         "description": "Constraint dicts, e.g. {'kind': 'symmetric', 'a': {'object': 'E1'}, "
                                        "'b': {'object': 'E2'}, 'about': 'axis'}."},
         "line": {"type": "object", "description": "A mirror line the constraints name: {'name', 'point': [x, "
                                                   "y], 'direction': [dx, dy]}; not needed for a line an element "
                                                   "already declares."},
         "replace": {"type": "boolean", "description": "Drop the user's earlier constraints first.",
                     "default": False}},
      "required": ["constraints"]}),
    (infer_symmetry, "Find what in the attached scene is mirror-symmetric about a line: pairs of glass points "
                     "and vertices, edges, whole glasses, sources and detectors. Proposed and nothing applied, "
                     "unless accept is true: then the ones not already declared become the user's.",
     {"type": "object", "properties": {
         "point": {**_XY, "description": "A point on the mirror line, [x, y]."},
         "direction": {**_XY, "description": "The line's direction, [dx, dy]."},
         "name": {"type": "string", "description": "The line's name.", "default": "mirror"},
         "tol": {"type": "number", "description": "How close a mirror image must fall, scene units (1e-9)."},
         "accept": {"type": "boolean", "description": "Declare what is found.", "default": False},
         "max_items": {"type": "integer", "description": "At most this many proposals listed.",
                       "default": MAX_CONSTRAINTS}},
      "required": ["point", "direction"]}),
    (list_generators, "Each optic of the attached scene: the 3D generator declared on it (how its 2D section "
                      "becomes a solid: revolve, extrude or free; null if none), the generators its design offers "
                      "with why, and the symmetry group the declared one gives.",
     {"type": "object", "properties": {"name": {"type": "string", "description": "Only this optic."}}}),
    (declare_generator, "Declare how an optic's 2D section becomes a 3D solid, saved with the scene and "
                        "undoable: {'kind': 'revolve', 'axis': {'point': [x, y], 'direction': [dx, dy]}}, "
                        "{'kind': 'extrude', 'length': L, 'ends': 'open'|'mirror'|'absorb'}, {'kind': 'free'}, "
                        "or null to clear. The profile export uses it.",
     {"type": "object", "properties": {
         "name": {"type": "string", "description": "The optic's name, as list_generators gives it."},
         "generator": {"type": ["object", "null"], "description": "The generator, or null to clear it."}},
      "required": ["name", "generator"]}),
    (reduction_report, "Which rays the 2D trace of the attached scene is exact for, given the declared "
                       "generators: per optic 'all rays' (an extrusion of mirrors), 'p3 = 0' (an extrusion with a "
                       "glass), 'meridional rays' (a revolve) or 'none', with why; the shared group, the light's, "
                       "and the scene's claim. Nothing is claimed without a generator.",
     {"type": "object", "properties": {}}),
    (set_symmetry_axis, "Place a symmetry axis in the attached scene (reference geometry elements are bound to and "
                        "measured against; never traced), replace the one of that name, or remove it. Saved with "
                        "the scene and undoable.",
     {"type": "object", "properties": {
         "name": {"type": "string", "description": "The axis's name.", "default": "axis"},
         "point": {**_XY, "description": "A point on the axis, [x, y]."},
         "direction": {**_XY, "description": "Its direction, [dx, dy]."},
         "generator": {"type": "string", "enum": ["revolve", "extrude", "mirror"], "default": "revolve",
                       "description": "What the axis means in 3D."},
         "delete": {"type": "boolean", "description": "Remove the axis.", "default": False}}}),
    (bind_to_axis, "Bind a designed element to a scene axis in measure mode (a coaxial constraint, saved with "
                   "the scene): it stays where it is, and its decenter (scene units) and tilt (degrees) against "
                   "the axis are measured and returned.",
     {"type": "object", "properties": {
         "element": {"type": "string", "description": "The designed element's name."},
         "axis": {"type": "string", "description": "The scene axis's name.", "default": "axis"}},
      "required": ["element"]}),
    (attach_to_axis, "Attach a designed element to a scene axis: it is moved and turned rigidly so its own "
                     "mirror line lies on the axis, with its centre 'along' the axis (default: where it is), off "
                     "it by 'decenter' (scene units, positive on the right of the axis) and turned by 'tilt_deg' "
                     "(counter-clockwise). Moving the axis then moves it. Called on an attached element it "
                     "changes the offsets; detach leaves it where it is.",
     {"type": "object", "properties": {
         "element": {"type": "string", "description": "The designed element's name."},
         "axis": {"type": "string", "description": "The scene axis's name.", "default": "axis"},
         "along": {"type": "number", "description": "Its centre's distance along the axis from the axis's point."},
         "decenter": {"type": "number", "description": "Off the axis, scene units.", "default": 0.0},
         "tilt_deg": {"type": "number", "description": "Turned from the axis, degrees, within ±90.", "default": 0.0},
         "detach": {"type": "boolean", "description": "Detach it instead.", "default": False}},
      "required": ["element"]}),
    (misalignment_report, "The misalignment table of the attached scene: each element bound to a scene axis, its "
                          "signed decenter and tilt, holds or broken against the tolerances, worst first. The "
                          "table a tolerance analysis starts from.",
     {"type": "object", "properties": {
         "axis": {"type": "string", "description": "Only the elements bound to this axis."},
         "tol": {"type": "number", "description": "Decenter within which an element holds (1e-9)."},
         "angle_tol_deg": {"type": "number", "description": "Tilt within which it holds, degrees (1e-6)."}}}),
]


def register() -> bool:
    """Add the nineteen sculpt, symmetry, axis and generator tools to the core's tool lists, once. Call before the MCP server starts.

    Returns:
        True if they were added now, False if they already were.

    Raises:
        RuntimeError: If the MCP server is already running (`register_tool`).
    """
    from ..analysis.tool_registry import get_agentic_tools, register_tool  # noqa: PLC0415

    present = {t["name"] for t in get_agentic_tools()}
    if all(fn.__name__ in present for fn, _, _ in TOOLS):
        return False
    for fn, description, schema in TOOLS:
        if fn.__name__ not in present:
            register_tool(fn, description, schema, module="ray_tracing_shapely.builder.agentic")
    return True


__all__ = ["MAX_CONSTRAINTS", "MAX_HANDLES", "REPORT_TOP", "TOOLS", "apply_handle_move", "attach", "bind_to_axis",
           "attach_to_axis", "misalignment_report", "set_symmetry_axis",
           "declare_generator", "declare_symmetry", "describe_flux_tube", "detach", "infer_symmetry",
           "list_flux_tubes", "list_generators", "list_sculpt_handles", "list_symmetry_constraints",
           "preview_handle_move", "reduction_report", "register", "sculpt_report", "sculpt_start", "symmetry_report",
           "undo_handle_move"]
