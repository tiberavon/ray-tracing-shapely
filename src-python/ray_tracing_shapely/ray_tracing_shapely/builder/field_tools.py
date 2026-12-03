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
Ten tools on the Winston-Welford method (the analysis_field component):

    etendue_between(source, target, n, obstacles)          the etendue across a target: strings, or windows past obstacles
    vector_flux_at(points, field | element)                J at points: its value, |J|/2n (sin of the half-angle), the zone
    trace_field_line(start, field | element, ...)          a flow line: its points, length, why it stopped, its zone crossings
    design_flowline_mirrors(kind, ..., add)                a CPC, trumpet or CEC: its arms, apertures, concentration, field
    mirror_disturbance(element, density, ...)              an element's measured field against its design field, in noise units
    etendue_dilution(receiver, tubes)                      Map C: the window the light needs over the etendue it came with
    etendue_margin(source_*, accepted_*)                   how much more an optic accepts than its source holds; tolerance
    axis_flux(start, end, axis, field | element | measured) the net light crossing a symmetry axis: zero when symmetric
    irradiance_sensitivity(receiver, motion, field | ...)  the pattern's first-order change when the source moves
    tolerance_sweep(element, values, receiver, offset)     an attached element swept: power and centroid, and a chart

``etendue_between`` also takes ``motion``: the etendue's first and second
derivatives with respect to a rigid motion of the source or the target.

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
        if callable(getattr(owner, "placed_design_field", None)) and owner.name and owner.name not in out:
            try:
                if owner.placed_design_field() is not None:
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
        design = owner.placed_design_field() if callable(getattr(owner, "placed_design_field", None)) else None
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
    f = LambertianSegments.from_dict(element.placed_design_field())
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


def _motion(value: Any) -> Any:
    from ..analysis.etendue import Motion  # noqa: PLC0415
    if not isinstance(value, dict) or "of" not in value or not set(value) <= {"of", "translate", "turn_deg", "center"}:
        raise ValueError(f"motion is {{'of': 'source'|'target', 'translate'?: [dx, dy], 'turn_deg'?, 'center'?: "
                         f"[x, y]}}, got {value!r}")
    return Motion(value["of"], _xy(value.get("translate", [0.0, 0.0]), "motion's translate"),
                  _number(value.get("turn_deg", 0.0), "motion's turn_deg"),
                  None if value.get("center") is None else _xy(value["center"], "motion's center"))


def etendue_between(source: List[List[float]], target: List[List[float]], n: float = 1.0,
                    obstacles: Optional[List[List[List[float]]]] = None,
                    motion: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The 2D etendue of a Lambertian segment's light across a target segment: Hottel's crossed
    strings, or, past obstacles, the flux of J integrated exactly window by window. With ``motion``,
    also its first and second derivatives with respect to that rigid motion (no obstacles)."""
    from ..analysis.etendue import etendue_sensitivity, etendue_strings  # noqa: PLC0415
    try:
        src, tgt = _segment(source, "source"), _segment(target, "target")
        obs = [[_xy(q, f"obstacle {k}'s point") for q in ob] for k, ob in enumerate(obstacles or [])]
        if motion is not None and obs:
            raise ValueError("motion is not differentiated past obstacles: give one or the other")
        r = etendue_strings(src, tgt, _number(n, "n"), obstacles=obs)
        out: Dict[str, Any] = {"U": r.U, "n": r.n, "share_of_source": r.U / (2 * r.n * math.dist(*src))}
        if r.crossed:
            out["strings"] = {"crossed": [list(x) for x in r.crossed], "uncrossed": [list(x) for x in r.uncrossed]}
        if r.windows:
            out["windows"] = list(r.windows[:40])
            out["windows_not_shown"] = max(0, len(r.windows) - 40)
        out["note"] = ("U in scene units (2D etendue); share_of_source is U over the source's 2nW, the share of a "
                       "Lambertian source's power that crosses the target")
        if motion is not None:
            sens = etendue_sensitivity(src, tgt, _motion(motion), r.n)
            out["sensitivity"] = {"dU": sens.dU, "d2U": sens.d2U, "order": sens.order, "motion": sens.motion,
                                  "note": "U(t) = U + dU t + d2U t^2 / 2; order 2: stationary, the loss starts at "
                                          "second order (a decenter of a symmetric layout)"}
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
    from ..optical_elements.placement import to_scene  # noqa: PLC0415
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
            "receiver": [list(to_scene(element, p)) for p in element.receiver],   # where it now is
            "concentration": _round(element.concentration, 6), "design_field": element.placed_design_field(),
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
        if not (callable(getattr(owner, "placed_design_field", None)) and hasattr(owner, "receiver")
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
        dist = mf.mirror_disturbance(field, LambertianSegments.from_dict(copy.placed_design_field()), region, lstar)
        return _ok({"element": element, **dist.as_dict(), "density": d, "cells": [nx, ny],
                    "validity_3d": _validity(LambertianSegments.from_dict(copy.placed_design_field()), element),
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


def etendue_margin(source_aperture: float, accepted_aperture: float, source_half_angle_deg: float = 90.0,
                   accepted_half_angle_deg: float = 90.0, n: float = 1.0, source_area: Optional[float] = None,
                   accepted_area: Optional[float] = None) -> Dict[str, Any]:
    """How much more etendue an optic accepts than its source holds, margin = U_accepted / U_source - 1,
    in 2D and in 3D, and the tolerance it buys: no margin, a loss linear in any misalignment; some, none
    at first order for a small one."""
    from ..analysis.etendue import etendue_margin as margin, etendue_of_beam  # noqa: PLC0415
    try:
        src = etendue_of_beam(_number(source_aperture, "source_aperture"),
                              _number(source_half_angle_deg, "source_half_angle_deg"), _number(n, "n"),
                              None if source_area is None else _number(source_area, "source_area"))
        acc = etendue_of_beam(_number(accepted_aperture, "accepted_aperture"),
                              _number(accepted_half_angle_deg, "accepted_half_angle_deg"), _number(n, "n"),
                              None if accepted_area is None else _number(accepted_area, "accepted_area"))
        out = margin(src, acc)
        out["source"], out["accepted"] = src.as_dict(), acc.as_dict()
        out["validity_3d"] = {"note": "margin_3d is the solid's (a round aperture unless an area is given); "
                                      "margin_2d the section's only"}
        return _ok(out)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def _axis_of(axis: Any) -> Any:
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    if isinstance(axis, dict):
        return sym.SymmetryAxis("given", _xy(axis.get("point"), "axis point"), _xy(axis.get("direction"), "axis direction"))
    axes = sym.scene_axes(_editor().scene)
    if axis not in axes:
        raise LookupError(f"no scene axis {axis!r}; axes: {', '.join(axes) or 'none'} (set_symmetry_axis places one, "
                          f"or give {{'point', 'direction'}})")
    return axes[axis]


def axis_flux(start: float, end: float, axis: Any = "axis", field: Optional[Dict[str, Any]] = None,
              element: Optional[str] = None, measured: bool = False, seeds: Optional[List[int]] = None) -> Dict[str, Any]:
    """The net light crossing a symmetry axis toward its right, between ``start`` and ``end`` along it:
    zero when the light is symmetric, first order in a decenter. Analytic for a Lambertian field (or an
    element's design field), or ``measured`` from traces of the attached scene (lenses, mirrors)."""
    from ..analysis.axis_flux import axis_flux as analytic, axis_flux_measured  # noqa: PLC0415
    try:
        a = _axis_of(axis)
        s0, s1 = _number(start, "start"), _number(end, "end")
        if not isinstance(measured, bool):
            raise ValueError(f"measured is true or false, got {measured!r}")
        if measured:
            if field is not None or element is not None:
                raise ValueError("measured traces the attached scene: give neither field nor element")
            m = axis_flux_measured(_editor().scene, a, s0, s1, seeds=tuple(seeds or (1, 2, 3, 4)))
            return _ok({"flux": m.value, "noise": m.noise, "traces": list(m.traces), "segment": [list(p) for p in m.segment],
                        "units": "power", "validity_3d": _scene_validity(_editor().scene),
                        "note": "positive: net light toward the axis's right (the side a positive decenter is on)"})
        f = _field(field, element)
        return _ok({"flux": analytic(f, a, s0, s1), "units": "etendue (times L* for power)",
                    "validity_3d": _validity(f, element),
                    "note": "positive: net light toward the axis's right; zero when the field is symmetric about it"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def irradiance_sensitivity(receiver: List[List[float]], motion: Dict[str, Any], field: Optional[Dict[str, Any]] = None,
                           element: Optional[str] = None, points: int = 41) -> Dict[str, Any]:
    """How the irradiance a Lambertian field puts on a receiver changes, at first order, when the source
    moves rigidly (a decenter, a tilt): per point E and dE/dt, and the rates of the power and of the
    pattern's centroid. Nothing traced."""
    from ..analysis.misalignment import irradiance_sensitivity as sens  # noqa: PLC0415
    try:
        f = _field(field, element)
        k = int(_number(points, "points"))
        if not 3 <= k <= MAX_POINTS:
            raise ValueError(f"points is 3 to {MAX_POINTS}, got {points}")
        r = sens(f, _segment(receiver, "receiver"), _motion(motion), points=k)
        return _ok({"s": [_round(v) for v in r.s], "E": [_round(v) for v in r.E], "dE": [_round(v) for v in r.dE],
                    "power": r.power, "dpower": r.dpower, "centroid": r.centroid, "dcentroid": r.dcentroid,
                    "validity_3d": _validity(f, element),
                    "note": "E is J.N across the receiver's left normal, in etendue units (times L* for power); "
                            "dcentroid is how fast the pattern's centre moves along the receiver per unit t"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


#: The most values a tolerance sweep takes (each traces the scene once per seed).
MAX_SWEEP = 21


def tolerance_sweep(element: str, values: List[float], receiver: List[List[float]], offset: str = "decenter",
                    seeds: Optional[List[int]] = None, svg_path: Optional[str] = None) -> Dict[str, Any]:
    """Sweep an element attached to a scene axis through offsets (decenter, tilt_deg or along): per value,
    the power crossing the receiver and the centroid of where it crosses, traced; the element is put back.
    A design with margin draws a flat or parabolic power and a moving centroid; one without, a V."""
    from pathlib import Path  # noqa: PLC0415
    from ..analysis.misalignment import draw_sweep_chart, tolerance_sweep as sweep  # noqa: PLC0415
    try:
        if not isinstance(values, list) or not values or len(values) > MAX_SWEEP:
            raise ValueError(f"values is a list of 1 to {MAX_SWEEP} numbers")
        vals = [_number(v, "value") for v in values]
        scene = _editor().scene
        owner = _editor()._owner(_editor()._obj(element))
        rows = sweep(scene, owner.name, vals, _segment(receiver, "receiver"), offset=offset,
                     seeds=tuple(seeds or (1, 2)))
        out: Dict[str, Any] = {"rows": [{"value": r.value, "power": r.power, "power_noise": r.power_noise,
                                         "centroid": r.centroid} for r in rows],
                               "validity_3d": _scene_validity(scene)}
        path = Path(svg_path or "_sculpt_runs/tolerance_sweep.svg")
        path.parent.mkdir(parents=True, exist_ok=True)
        svg = draw_sweep_chart(rows, offset=offset)
        path.write_text(svg)
        out["chart"] = {"path": str(path), "bytes": len(svg)}
        return _ok(out)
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

_MOTION = {"type": "object", "description": "A rigid motion per unit of its parameter t: {'of': 'source'|'target', "
                                            "'translate'?: [dx, dy], 'turn_deg'?: degrees counter-clockwise, 'center'?: "
                                            "[x, y] (default the segment's middle)}. A decenter along x: {'of': 'source', "
                                            "'translate': [1, 0]}; a tilt: {'of': 'source', 'turn_deg': 1}."}

TOOLS = [
    (etendue_between, "The 2D etendue of a Lambertian segment's light across a target segment: Hottel's crossed "
                      "strings, or past opaque obstacles the flux of J integrated exactly, window by window. Also "
                      "the share of the source's power that crosses the target. With motion, its first and second "
                      "derivatives with respect to a rigid motion (a decenter, a tilt, a focus shift).",
     {"type": "object", "properties": {
         "source": {**_SEGMENT, "description": "The emitter [[x1, y1], [x2, y2]]; it emits to the left of 1 -> 2."},
         "target": {**_SEGMENT, "description": "The target segment, in front of the source."},
         "n": {"type": "number", "default": 1.0, "description": "The medium's index."},
         "obstacles": {"type": "array", "description": "Opaque obstacles: each a list of points (two: a segment; "
                                                      "three or more: a polygon)."},
         "motion": _MOTION},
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
    (etendue_margin, "How much more etendue an optic accepts than its source holds (margin = U_accepted / U_source - "
                     "1, in 2D and 3D) and the tolerance it buys: no margin, a loss linear in any misalignment; some, "
                     "none at first order for a small one.",
     {"type": "object", "properties": {
         "source_aperture": {"type": "number", "description": "The source's width (a die's)."},
         "accepted_aperture": {"type": "number", "description": "The optic's aperture width."},
         "source_half_angle_deg": {"type": "number", "default": 90.0, "description": "90 for a Lambertian die."},
         "accepted_half_angle_deg": {"type": "number", "default": 90.0, "description": "The optic's acceptance."},
         "n": {"type": "number", "default": 1.0},
         "source_area": {"type": "number", "description": "For 3D; a round aperture if not given."},
         "accepted_area": {"type": "number", "description": "For 3D; a round aperture if not given."}},
      "required": ["source_aperture", "accepted_aperture"]}),
    (axis_flux, "The net light crossing a symmetry axis toward its right between two points of it (distances along "
                "it): zero when the light is symmetric, first order in a decenter. Analytic for a Lambertian field or "
                "an element's design field, or measured from traces of the attached scene.",
     {"type": "object", "properties": {
         "start": {"type": "number"}, "end": {"type": "number"},
         "axis": {"description": "A scene axis's name (default 'axis'), or {'point': [x, y], 'direction': [dx, dy]}."},
         "field": _FIELD, "element": _ELEMENT,
         "measured": {"type": "boolean", "default": False, "description": "Trace the attached scene instead."},
         "seeds": {"type": "array", "items": {"type": "integer"}, "description": "For measured; default [1, 2, 3, 4]."}},
      "required": ["start", "end"]}),
    (irradiance_sensitivity, "How the irradiance a Lambertian field puts on a receiver segment changes at first order "
                             "when the source moves rigidly: per point E and dE/dt, and how fast the power and the "
                             "pattern's centroid move. Nothing traced.",
     {"type": "object", "properties": {
         "receiver": {**_SEGMENT, "description": "The receiver; E counted across its left normal."},
         "motion": {**_MOTION, "description": "A motion of the source ('of': 'source')."},
         "field": _FIELD, "element": _ELEMENT,
         "points": {"type": "integer", "default": 41}},
      "required": ["receiver", "motion"]}),
    (tolerance_sweep, "Sweep an element attached to a scene axis through offsets (decenter, tilt_deg or along): per "
                      "value the power crossing a receiver segment and the centroid of where it crosses, traced; the "
                      "element is put back. Writes a chart (SVG) and returns its path.",
     {"type": "object", "properties": {
         "element": {"type": "string", "description": "An element attached to a scene axis (attach_to_axis)."},
         "values": {"type": "array", "items": {"type": "number"}, "description": f"1 to {MAX_SWEEP} offsets."},
         "receiver": {**_SEGMENT, "description": "Where the power is counted."},
         "offset": {"type": "string", "enum": ["decenter", "tilt_deg", "along"], "default": "decenter"},
         "seeds": {"type": "array", "items": {"type": "integer"}, "description": "Default [1, 2]."},
         "svg_path": {"type": "string", "description": "Where to write the chart."}},
      "required": ["element", "values", "receiver"]}),
]


def register() -> bool:
    """Add the ten field tools to the core's tool lists, once. Call before the MCP server starts.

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


__all__ = ["DESIGNS", "MAX_POINTS", "MAX_SWEEP", "TOOLS", "axis_flux", "design_flowline_mirrors", "etendue_between",
           "etendue_dilution", "etendue_margin", "irradiance_sensitivity", "tolerance_sweep",
           "mirror_disturbance", "register", "trace_field_line", "vector_flux_at"]
