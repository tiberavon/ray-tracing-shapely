"""
Python-specific module: field tools -- an agent asks for etendue, the vector flux and its flow lines, and designs by them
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
PYTHON-SPECIFIC MODULE: field tools
===============================================================================
Six tools on the Winston-Welford method (the analysis_field component):

    etendue_between(source, target, n, obstacles)          the etendue across a target: strings, or windows past obstacles
    vector_flux_at(points, field | element)                J at points: its value, |J|/2n (sin of the half-angle), the zone
    trace_field_line(start, field | element, ...)          a flow line: its points, length, why it stopped, its zone crossings
    design_flowline_mirrors(kind, ..., add)                a CPC, trumpet or CEC: its arms, apertures, concentration, field
    mirror_disturbance(element, density, ...)              an element's measured field against its design field, in noise units
    etendue_dilution(receiver, tubes)                      Map C: the window the light needs over the etendue it came with

A field is given as ``{"segments": [...], "n"?, "obstacles"?}`` (each segment
a pair of ends, an end a point or ``{"toward": [dx, dy]}``; it emits to the
left of first -> second), or as ``element``: the name of a designed element of
the attached scene with a design field (a CPC, a trumpet, a CEC). The scene
is the one the sculpt tools attach (`builder.agentic.attach`); the tools that
read only a given field need none. Names are not prefixed ``flow_``, which
belongs to the workflow tools.

Every result carries ``validity_3d``: what it says about the solid
(`field_3d.validity_3d`). For an element, from its declared generator (an
extrusion: the flow lines exact, the étendue (π n / 2) L U₂D; a revolve:
exact only for a disk's field, a trumpet's) and the scene's reduction report;
for a design, for each solid it offers; for a field given as segments, what
holds for each generator.

Like the sculpt tools: plain dicts, ``{"status": "ok", "data"}`` or
``{"status": "error", "message"}``, never raising (`KA3`, `KA4`); a name not
found says where the names are (`KA2`); every argument checked (`KA9`); lists
capped and saying so (`KA8`). Added to the core's tool lists by `register()`,
called explicitly (`KA7`).
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from .agentic import _editor, _error, _number, _ok, _send

#: The most points `vector_flux_at` takes, and `trace_field_line` returns, by default (KA8).
MAX_POINTS = 200
#: The designs `design_flowline_mirrors` builds, with their required arguments.
DESIGNS = {"CPC": ("receiver_width", "half_angle_deg"), "Trumpet": ("source_width", "receiver_width", "height"),
           "CEC": ("receiver_width", "source_width", "source_distance")}


def _xy(value: Any, what: str) -> tuple:
    try:
        x, y = value
        return (_number(x, what), _number(y, what))
    except (TypeError, ValueError):
        raise ValueError(f"{what} is a point [x, y], got {value!r}") from None


def _segment(value: Any, what: str) -> tuple:
    try:
        a, b = value
    except (TypeError, ValueError):
        raise ValueError(f"{what} is a segment [[x1, y1], [x2, y2]], got {value!r}") from None
    return (_xy(a, f"{what}'s first end"), _xy(b, f"{what}'s second end"))


def _elements_with_field() -> List[str]:
    out = []
    for obj in _editor().scene.objs:
        owner = obj
        while getattr(owner, "_built_inside", None) is not None:
            owner = owner._built_inside
        if callable(getattr(owner, "design_field", None)) and owner.name and owner.name not in out:
            try:
                if owner.design_field() is not None:
                    out.append(owner.name)
            except Exception:  # noqa: BLE001 -- an element that cannot give one is not listed
                pass
    return out


def _owner(name: str) -> Any:
    for obj in _editor().scene.objs:
        owner = obj
        while getattr(owner, "_built_inside", None) is not None:
            owner = owner._built_inside
        if owner.name == name:
            return owner
    raise LookupError(f"no element named {name!r}; elements with a design field: "
                      f"{', '.join(_elements_with_field()) or 'none'}")


def _field(field: Optional[Dict[str, Any]], element: Optional[str]) -> Any:
    from ..analysis.vector_flux import LambertianSegments  # noqa: PLC0415
    if (field is None) == (element is None):
        raise ValueError("give either field ({'segments': [...], 'n'?, 'obstacles'?}) or element (a designed "
                         "element's name), not both and not neither")
    if element is not None:
        owner = _owner(element)
        design = owner.design_field() if callable(getattr(owner, "design_field", None)) else None
        if design is None:
            raise LookupError(f"{element!r} has no design field; elements with one: "
                              f"{', '.join(_elements_with_field()) or 'none'}")
        return LambertianSegments.from_dict(design)
    if not isinstance(field, dict):
        raise ValueError(f"field is {{'segments': [...], 'n'?, 'obstacles'?}}, got {field!r}")
    return LambertianSegments.from_dict(field)


def _validity(f: Any, element: Optional[str]) -> Dict[str, Any]:
    """What the result says about the solid (`field_3d.validity_3d`): from the element's declared
    generator and the attached scene's reduction report, or, for a field given as segments, what
    holds for each generator."""
    from ..analysis.field_3d import validity_3d  # noqa: PLC0415
    from ..optical_elements.generators import generator_of, reduction_report  # noqa: PLC0415
    if element is None:
        return validity_3d(f)
    g = generator_of(_owner(element))
    try:
        report = reduction_report(_editor().scene) if g is not None else None
    except Exception:  # noqa: BLE001 -- the field's statement stands without the rays'
        report = None
    return validity_3d(f, g, report)


def _offered_validity(element: Any) -> Dict[str, Any]:
    """For a design not yet declared: what its field says about each solid it offers."""
    from ..analysis.field_3d import validity_3d  # noqa: PLC0415
    from ..analysis.vector_flux import LambertianSegments  # noqa: PLC0415
    from ..optical_elements.generators import Extrude, Revolve, offers  # noqa: PLC0415
    f = LambertianSegments.from_dict(element.design_field())
    out: Dict[str, Any] = {}
    for o in offers(element):
        if o["kind"] == "revolve":
            out["revolve"] = validity_3d(f, Revolve(tuple(o["axis"]["point"]), tuple(o["axis"]["direction"])))
        elif o["kind"] == "extrude":
            out["extrude"] = validity_3d(f, Extrude(1.0))
    return out


def _round(v: float, k: int = 9) -> Optional[float]:
    return round(v, k) if math.isfinite(v) else None


# --- the tools ----------------------------------------------------------------------------


def etendue_between(source: List[List[float]], target: List[List[float]], n: float = 1.0,
                    obstacles: Optional[List[List[List[float]]]] = None) -> Dict[str, Any]:
    """The 2D etendue of a Lambertian segment's light across a target segment: Hottel's crossed
    strings, or, past obstacles, the flux of J integrated exactly window by window."""
    from ..analysis.etendue import etendue_strings  # noqa: PLC0415
    try:
        src, tgt = _segment(source, "source"), _segment(target, "target")
        obs = [[_xy(q, f"obstacle {k}'s point") for q in ob] for k, ob in enumerate(obstacles or [])]
        r = etendue_strings(src, tgt, _number(n, "n"), obstacles=obs)
        out: Dict[str, Any] = {"U": r.U, "n": r.n, "share_of_source": r.U / (2 * r.n * math.dist(*src))}
        if r.crossed:
            out["strings"] = {"crossed": [list(x) for x in r.crossed], "uncrossed": [list(x) for x in r.uncrossed]}
        if r.windows:
            out["windows"] = list(r.windows[:40])
            out["windows_not_shown"] = max(0, len(r.windows) - 40)
        out["note"] = ("U in scene units (2D etendue); share_of_source is U over the source's 2nW, the share of a "
                       "Lambertian source's power that crosses the target")
        out["validity_3d"] = {"extrude": ("a trough of length L in a medium of index n: U_3D = (pi n / 2) L U "
                                          "(the 2D etendue integrated over p3, field_3d.trough_etendue)"),
                              "revolve": ("not the 2D figure: between coaxial disks, field_3d.disk_etendue "
                                          "(Chaves eq. 5.50); otherwise a 3D trace")}
        return _ok(out)
    except Exception as exc:  # noqa: BLE001 -- errors are values (KA4)
        return _error(f"{type(exc).__name__}: {exc}")


def vector_flux_at(points: List[List[float]], field: Optional[Dict[str, Any]] = None,
                   element: Optional[str] = None) -> Dict[str, Any]:
    """J at each point (Chaves eq. 5.20), in units of the basic radiance: its value, |J|/2n (the sine
    of the light's half-angle where one window is seen) and the point's zone (the edges bounding
    its light). A point where the field is singular says so."""
    from ..analysis.vector_flux import FieldError, vector_flux, zone  # noqa: PLC0415
    try:
        f = _field(field, element)
        if not isinstance(points, list) or not points:
            raise ValueError("points is a non-empty list of [x, y]")
        if len(points) > MAX_POINTS:
            raise ValueError(f"at most {MAX_POINTS} points at once, got {len(points)}")
        rows = []
        for k, p in enumerate(points):
            P = _xy(p, f"point {k}")
            try:
                j = vector_flux(f, P)
                m = math.hypot(*j)
                rows.append({"point": list(P), "J": [_round(j[0]), _round(j[1])], "magnitude": _round(m),
                             "sin_half_angle": _round(m / (2 * f.n)), "zone": list(zone(f, P))})
            except FieldError as exc:
                rows.append({"point": list(P), "error": str(exc)})
        return _ok({"points": rows, "n": f.n, "note": "J in units of the basic radiance L*: multiply by the "
                                                      "source's power over its etendue for power per length",
                    "validity_3d": _validity(f, element)})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def trace_field_line(start: List[float], field: Optional[Dict[str, Any]] = None, element: Optional[str] = None,
                     step: float = 0.01, max_length: float = 10.0, direction: str = "both",
                     stop_at_zone: bool = False, max_points: int = MAX_POINTS) -> Dict[str, Any]:
    """The flow line of J through ``start`` (RK4 at a fixed step): its points (at most ``max_points``,
    evenly picked), its length, why it stopped, and where it crossed from one zone to another."""
    from ..analysis.vector_flux import flow_line  # noqa: PLC0415
    try:
        f = _field(field, element)
        if direction not in ("forward", "backward", "both"):
            raise ValueError(f"direction is 'forward', 'backward' or 'both', got {direction!r}")
        if not isinstance(stop_at_zone, bool):
            raise ValueError(f"stop_at_zone is true or false, got {stop_at_zone!r}")
        step_, length_ = _number(step, "step"), _number(max_length, "max_length")
        if not (step_ > 0 and length_ > 0):
            raise ValueError("step and max_length must be positive")
        if length_ / step_ > 200_000:
            raise ValueError(f"max_length / step is {length_ / step_:.0f} steps; at most 200000")
        cap = int(max_points)
        if cap < 2:
            raise ValueError(f"max_points is at least 2, got {cap}")
        line = flow_line(f, _xy(start, "start"), step=step_, max_length=length_, direction=direction,
                         stop_at_zone=stop_at_zone)
        pts = list(line.points)
        picked = pts if len(pts) <= cap else [pts[round(i * (len(pts) - 1) / (cap - 1))] for i in range(cap)]
        return _ok({"points": [[_round(p[0]), _round(p[1])] for p in picked], "points_total": len(pts),
                    "truncated": len(pts) > cap, "length": _round(line.length), "stopped": line.stopped,
                    "boundaries": [[_round(b[0]), _round(b[1])] for b in line.boundaries[:20]],
                    "zones": [list(z) for z in line.zones[:20]], "validity_3d": _validity(f, element)})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def design_flowline_mirrors(kind: str, receiver_width: Optional[float] = None, half_angle_deg: Optional[float] = None,
                            truncation: float = 1.0, source_width: Optional[float] = None,
                            height: Optional[float] = None, source_distance: Optional[float] = None,
                            position: Optional[List[float]] = None, add: bool = False) -> Dict[str, Any]:
    """Design a pair of mirrors along flow lines: a CPC (receiver_width, half_angle_deg, truncation), a
    trumpet (source_width, receiver_width, height) or a CEC (receiver_width, source_width,
    source_distance). Returns its arms (sampled), apertures, concentration and design field; with
    ``add``, places it in the attached scene (undoable)."""
    from ..core.scene import Scene  # noqa: PLC0415
    from ..optical_elements.flowline import CEC, CPC, Trumpet  # noqa: PLC0415
    try:
        if kind not in DESIGNS:
            raise ValueError(f"kind is one of {', '.join(DESIGNS)}, got {kind!r}")
        given = {"receiver_width": receiver_width, "half_angle_deg": half_angle_deg, "source_width": source_width,
                 "height": height, "source_distance": source_distance}
        missing = [k for k in DESIGNS[kind] if given[k] is None]
        if missing:
            raise ValueError(f"a {kind} needs {', '.join(missing)}")
        args = {k: _number(given[k], k) for k in DESIGNS[kind]}
        if kind == "CPC":
            args["truncation"] = _number(truncation, "truncation")
        if not isinstance(add, bool):
            raise ValueError(f"add is true or false, got {add!r}")
        pos = list(_xy(position, "position")) if position is not None else [0.0, 0.0]
        element = {"CPC": CPC, "Trumpet": Trumpet, "CEC": CEC}[kind](Scene(), position=tuple(pos), name=kind.lower(),
                                                                       **args)       # named: it declares its symmetry
        out: Dict[str, Any] = {
            "kind": kind, "args": {**args, "position": pos},
            "arms": {side: [[_round(p[0], 6), _round(p[1], 6)] for p in m.sample_points(21)]
                     for side, m in zip(("left", "right"), element.mirrors)},
            "arm_types": [type(m).__name__ for m in element.mirrors],
            "receiver": [list(p) for p in element.receiver],
            "concentration": _round(element.concentration, 6), "design_field": element.design_field(),
            "validity_3d": _offered_validity(element)}
        for key in ("aperture", "entrance", "source"):
            if hasattr(element, key):
                out[key] = [list(p) for p in getattr(element, key)]
        if add:
            state = _send({"type": "place", "name": kind, "args": {**args, "position": pos}, "at": pos})
            if state["error"]:
                return _error(state["error"])
            out["added_as"] = state["selected"]["name"] if state.get("selected") else None
        return _ok(out)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def mirror_disturbance(element: str, density: float = 10.0, cells: Optional[List[int]] = None,
                       seeds: Optional[List[int]] = None, margin: float = 0.05) -> Dict[str, Any]:
    """How far an element's mirrors disturb its design field: the element (from the attached scene) lit
    from its receiver by a Lambertian beam in random mode, J measured from two traces (their
    difference is the noise), compared with the design field inside the mirrors. A ratio near 1 is
    undisturbed; well above it, a mirror off its flow line. Takes about ten seconds at density 10."""
    from shapely.geometry import Polygon  # noqa: PLC0415
    from ..analysis import measured_field as mf  # noqa: PLC0415
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..analysis.vector_flux import LambertianSegments  # noqa: PLC0415
    from ..core.scene import Scene  # noqa: PLC0415
    from ..core.scene_objs.light_source.beam import Beam  # noqa: PLC0415
    try:
        owner = _owner(element)
        if not (callable(getattr(owner, "design_field", None)) and hasattr(owner, "receiver")
                and hasattr(owner, "mirrors")):
            raise LookupError(f"{element!r} is not a pair of flow-line mirrors with a receiver; elements with a "
                              f"design field: {', '.join(_elements_with_field()) or 'none'}")
        d = _number(density, "density")
        if not 1.0 <= d <= 40.0:
            raise ValueError(f"density is 1 to 40 (the rays grow as its square), got {d}")
        nx, ny = (int(c) for c in (cells or [20, 30]))
        if not (2 <= nx <= 200 and 2 <= ny <= 200):
            raise ValueError("cells is [nx, ny], each 2 to 200")
        recipe = sf._recipe_name(owner)
        scene = Scene()
        scene.ray_density = d
        copy = sf.recipe_class(recipe)(scene, **{k: v for k, v in owner._construction_args.items() if k != "scene"})
        for m in copy.mirrors:
            scene.add_object(m)
        a, b = copy.receiver
        beam = Beam(scene, {"p1": {"x": b[0], "y": b[1]}, "p2": {"x": a[0], "y": a[1]}, "brightness": 1.0,
                            "lambert": True, "emisAngle": 180, "random": True})
        beam.name = "R"
        scene.add_object(beam)
        pts = [p for m in copy.mirrors for p in m.sample_points(50)]
        grid = mf.Grid(min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts),
                       max(p[1] for p in pts), nx, ny)
        field = mf.measure_vector_flux(scene, grid, seeds=tuple(seeds or (1, 2)))
        left, right = copy.mirrors
        outline = sorted(left.sample_points(200), key=lambda p: p[1]) + sorted(right.sample_points(200),
                                                                               key=lambda p: -p[1])
        region = list(Polygon(outline).buffer(-_number(margin, "margin")).exterior.coords)
        lstar = mf.lstar_of_beam(field.emitted["R"], math.dist(a, b))
        dist = mf.mirror_disturbance(field, LambertianSegments.from_dict(copy.design_field()), region, lstar)
        return _ok({"element": element, **dist.as_dict(), "density": d, "cells": [nx, ny],
                    "validity_3d": _validity(LambertianSegments.from_dict(copy.design_field()), element),
                    "note": "ratio is the RMS difference over the RMS noise: about 1 undisturbed, well above it a "
                            "mirror off its flow line; the noise falls as the density rises, so a small disturbance "
                            "needs a higher density to show"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def etendue_dilution(receiver: Optional[str] = None, tubes: int = 8) -> Dict[str, Any]:
    """Map C on the attached scene: for each extended source, the window its light needs at the
    receiver over the etendue it came with (1 is ideal), and per flux tube the share of its light
    outside the ideal window. Uses the sculpting session's tubes if one is running, else cuts them
    at ``receiver`` (a detector)."""
    from ..analysis import flux_tubes as ft  # noqa: PLC0415
    from ..analysis.dilution import map_c  # noqa: PLC0415
    from ..core.scene_objs.other.detector import Detector  # noqa: PLC0415
    try:
        e = _editor()
        k = int(tubes)
        if not 2 <= k <= 20:
            raise ValueError(f"tubes is 2 to 20, got {k}")
        if e.sculpt is not None and e.sculpt.tubes is not None and receiver is None:
            tube_set = e.sculpt.tubes
        else:
            detectors = [o.name for o in e.scene.objs if isinstance(o, Detector)]
            name = receiver if receiver is not None else (detectors[0] if len(detectors) == 1 else None)
            if name is None or name not in detectors:
                raise LookupError(f"name the receiver: detectors in the scene: {', '.join(detectors) or 'none'}")
            tube_set = ft.partition(e.scene, name, ft.TubeSettings(tubes=k))
        mc = map_c(e.scene, tube_set)
        return _ok({"sources": [{"source": d.source, "window_dilution": _round(d.window_dilution, 6),
                                 "ideal_half_window": _round(d.ideal_half_window, 6),
                                 "source_etendue": _round(d.source_etendue, 6)} for d in mc.sources],
                    "tubes": [{"tube_id": t.tube_id, "outside_share": None if t.outside_share is None
                               else _round(t.outside_share, 6)} for t in mc.tubes],
                    "note": "window_dilution: the window the light needs over the source's etendue (1 is ideal); "
                            "outside_share: a tube's light outside the ideal window (0 is ideal)",
                    "validity_3d": _scene_validity(e.scene)})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def _scene_validity(scene: Any) -> Dict[str, Any]:
    """Map C is measured in the section: what the section's trace is exact for in the solid."""
    from ..optical_elements.generators import reduction_report  # noqa: PLC0415
    try:
        r = reduction_report(scene)
        return {"rays": {"exact_for": r.exact_for, "note": r.note},
                "note": "Map C is measured on the section's trace: in the solid it holds for the rays named"}
    except Exception as exc:  # noqa: BLE001
        return {"rays": None, "note": f"no reduction report: {exc}"}


# --- the registration ----------------------------------------------------------------------

_POINT = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
_SEGMENT = {"type": "array", "items": _POINT, "minItems": 2, "maxItems": 2}
_FIELD = {"type": "object", "description": "A Lambertian field: {'segments': [[[x1, y1], [x2, y2]], ...] (each emits to "
                                           "the left of its first -> second end; an end may be {'toward': [dx, dy]}, "
                                           "at infinity), 'n'?, 'obstacles'?: [[[x, y], ...], ...]}."}
_ELEMENT = {"type": "string", "description": "Instead of field: a designed element of the attached scene with a "
                                             "design field (a CPC, a trumpet, a CEC)."}

TOOLS = [
    (etendue_between, "The 2D etendue of a Lambertian segment's light across a target segment: Hottel's crossed "
                      "strings, or past opaque obstacles the flux of J integrated exactly, window by window. Also "
                      "the share of the source's power that crosses the target.",
     {"type": "object", "properties": {
         "source": {**_SEGMENT, "description": "The emitter [[x1, y1], [x2, y2]]; it emits to the left of 1 -> 2."},
         "target": {**_SEGMENT, "description": "The target segment, in front of the source."},
         "n": {"type": "number", "default": 1.0, "description": "The medium's index."},
         "obstacles": {"type": "array", "description": "Opaque obstacles: each a list of points (two: a segment; "
                                                      "three or more: a polygon)."}},
      "required": ["source", "target"]}),
    (vector_flux_at, "The vector flux J (Chaves ch. 5) of a Lambertian field at given points: its value in units of "
                     "the basic radiance, |J|/2n (the sine of the light's half-angle), and the edges bounding the "
                     "light there (its zone). At most 200 points.",
     {"type": "object", "properties": {
         "points": {"type": "array", "items": _POINT, "description": "The points, [[x, y], ...]."},
         "field": _FIELD, "element": _ELEMENT},
      "required": ["points"]}),
    (trace_field_line, "Trace the flow line of a Lambertian field's J through a point (the line a mirror can follow "
                       "without disturbing the field): its points, length, why it stopped, and its zone crossings.",
     {"type": "object", "properties": {
         "start": {**_POINT, "description": "The point it passes through."},
         "field": _FIELD, "element": _ELEMENT,
         "step": {"type": "number", "default": 0.01}, "max_length": {"type": "number", "default": 10.0},
         "direction": {"type": "string", "enum": ["forward", "backward", "both"], "default": "both"},
         "stop_at_zone": {"type": "boolean", "default": False,
                          "description": "End where the line first leaves its starting zone."},
         "max_points": {"type": "integer", "default": MAX_POINTS}},
      "required": ["start"]}),
    (design_flowline_mirrors, "Design two mirrors along flow lines: a CPC (receiver_width, half_angle_deg, "
                              "truncation), a trumpet (source_width, receiver_width, height) or a CEC "
                              "(receiver_width, source_width, source_distance). Returns its arms, apertures, "
                              "concentration and design field; with add, places it in the attached scene.",
     {"type": "object", "properties": {
         "kind": {"type": "string", "enum": list(DESIGNS)},
         "receiver_width": {"type": "number"}, "half_angle_deg": {"type": "number"},
         "truncation": {"type": "number", "default": 1.0}, "source_width": {"type": "number"},
         "height": {"type": "number"}, "source_distance": {"type": "number"},
         "position": {**_POINT, "description": "The receiver's centre."},
         "add": {"type": "boolean", "default": False}},
      "required": ["kind"]}),
    (mirror_disturbance, "Measure how far a flow-line element's mirrors disturb its design field: lit from its "
                         "receiver, J measured from two traces, compared with the design field inside the mirrors. A "
                         "ratio near 1 is undisturbed. About ten seconds at density 10.",
     {"type": "object", "properties": {
         "element": {"type": "string", "description": "A CPC, trumpet or CEC of the attached scene."},
         "density": {"type": "number", "default": 10.0, "description": "Ray density, 1 to 40 (rays grow as its "
                                                                       "square)."},
         "cells": {"type": "array", "items": {"type": "integer"}, "description": "[nx, ny], default [20, 30]."},
         "seeds": {"type": "array", "items": {"type": "integer"}, "description": "At least two, default [1, 2]."},
         "margin": {"type": "number", "default": 0.05, "description": "How far inside the mirrors to compare."}},
      "required": ["element"]}),
    (etendue_dilution, "Map C on the attached scene: per extended source, the window its light needs at the "
                       "receiver over the etendue it came with (1 is ideal), and per flux tube its share outside "
                       "the ideal window. Uses the sculpting session's tubes, or cuts them at a receiver.",
     {"type": "object", "properties": {
         "receiver": {"type": "string", "description": "A detector; the scene's only one if not given."},
         "tubes": {"type": "integer", "default": 8}}}),
]


def register() -> bool:
    """Add the six field tools to the core's tool lists, once. Call before the MCP server starts.

    Returns:
        True if they were added now, False if they already were.
    """
    from ..analysis.tool_registry import get_agentic_tools, register_tool  # noqa: PLC0415
    present = {t["name"] for t in get_agentic_tools()}
    if all(fn.__name__ in present for fn, _, _ in TOOLS):
        return False
    for fn, description, schema in TOOLS:
        if fn.__name__ not in present:
            register_tool(fn, description, schema, module="ray_tracing_shapely.builder.field_tools")
    return True


__all__ = ["DESIGNS", "MAX_POINTS", "TOOLS", "design_flowline_mirrors", "etendue_between", "etendue_dilution",
           "mirror_disturbance", "register", "trace_field_line", "vector_flux_at"]
