"""
Python-specific module: manufacturing tools -- an agent asks whether a design can be moulded, and at what cost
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
PYTHON-SPECIFIC MODULE: manufacturing tools
===============================================================================
Three tools on moulding a design (`optical_elements.manufacturing`):

    manufacturability_report(element, material, scale, ...)   a designed element of the attached scene: its
                                                              scale, walls, process, cycle and cost bands, and
                                                              the rules' findings; the wall layer drawn
    cooling_estimate(wall_mm, material, grade, wall_ratio)    a wall's cooling and cycle band and its process
    dfm_check(optic_type, od_mm, centre_thickness_mm, ...)    before any optic exists: the rules and the cost from
                                                              numbers, labelled source "numbers"

The scale is an object of the element's lengths, ``{"source": "3 mm"}``
(``list_generators`` and the element's construction say which it has): a
design has no size until one is given. Every number comes back with its
source and mark; a rule not checked says why.

Like the other builder tools: plain dicts, ``{"status": "ok", "data"}`` or
``{"status": "error", "message"}``, never raising (`KA3`, `KA4`); a material
or element not found says which there are (`KA2`); every argument checked
(`KA9`); the report's lists capped (`KA8`). Added to the core's tool lists by
`register()`, called explicitly (`KA7`).
===============================================================================
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .agentic import _STATE, _editor, _error, _number, _ok

#: The most findings a report returns (KA8).
MAX_FINDINGS = 40


def _owner(name: Any) -> Any:
    if not isinstance(name, str) or not name:
        raise ValueError("element is a designed glass's name in the attached scene")
    owners = []
    for obj in _editor().scene.objs:
        o = obj
        while getattr(o, "_built_inside", None) is not None:
            o = o._built_inside
        if o not in owners:
            owners.append(o)
    for o in owners:
        if o.name == name:
            return o
    raise LookupError(f"no element named {name!r}; the scene's: "
                      f"{', '.join(str(o.name) for o in owners if getattr(o, 'path', None)) or 'none'}")


def _material(key: Any) -> Any:
    from ..optical_elements import manufacturing as mfg  # noqa: PLC0415
    if not isinstance(key, str):
        raise ValueError(f"material is a Schaub Table 4.1 key ({', '.join(mfg.MATERIALS)}), got {key!r}")
    return mfg.material(key.upper())


def _point(p: Any, name: str) -> Optional[List[float]]:
    if p is None:
        return None
    if not isinstance(p, (list, tuple)) or len(p) != 2:
        raise ValueError(f"{name} is a point [x, y], got {p!r}")
    return [_number(p[0], f"{name}[0]"), _number(p[1], f"{name}[1]")]


def _grade(grade: Any) -> str:
    if grade not in ("commercial", "precision"):
        raise ValueError(f"grade is 'commercial' or 'precision', got {grade!r}")
    return grade


def _thresholds(spec: Any) -> Dict[str, Any]:
    from ..optical_elements import manufacturing as mfg  # noqa: PLC0415
    if spec is None:
        return {}
    if not isinstance(spec, dict):
        raise ValueError("thresholds is {rule id: {value, unit, source}}")
    out = {}
    for k, v in spec.items():
        if not isinstance(v, dict) or not {"value", "unit", "source"} <= set(v):
            raise ValueError(f"thresholds[{k!r}] is {{value, unit, source}}: a threshold says where it comes from")
        out[k] = mfg.Override(_number(v["value"], f"thresholds[{k!r}].value"), str(v["unit"]), str(v["source"]))
    return out


def _brief(report: Any) -> Dict[str, Any]:
    e, d = report.estimate, report.dfm
    findings = [f.as_dict() for f in d.findings]
    for f in findings:
        f.pop("describe", None)
    out = {"describe": report.describe(), "scale": e.scale.describe(),
           "cooling_wall_mm": e.wall.wall_mm, "wall_ratio": e.wall_ratio, "process": e.process.as_dict(),
           "cycle_s": [e.cycle.cycle.low, e.cycle.cycle.high], "cycle_sources": e.cycle.cycle.sources,
           "shot_g": e.weight_g, "cost_eur": [e.cost_low.total, e.cost_high.total], "cost_band": e.band.as_dict(),
           "findings": findings[:MAX_FINDINGS], "not_checked": d.not_checked, "notes": e.notes + d.notes}
    if len(findings) > MAX_FINDINGS:
        out["truncated"] = f"{len(findings)} findings, {MAX_FINDINGS} returned"
    ca = report.measures.clear_aperture
    if ca is not None:
        out["clear_aperture"] = {"ratio": ca.ratio, "edge_break_mm": ca.edge_break_mm, "kept": ca.kept,
                                 "describe": ca.describe()}
    return out


def manufacturability_report(element: str, material: str, scale: Dict[str, Any], gate_at: Optional[List[float]] = None,
                             volume: Optional[float] = None, grade: str = "commercial", trace: bool = False,
                             direction: Optional[List[float]] = None, within_deg: Optional[float] = None,
                             receiver: Optional[str] = None,
                             thresholds: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A designed element's moulding: its scale, walls, process, cycle and cost bands, and what the
    rules find. With ``trace``, the attached scene is traced for the clear aperture and the edge break."""
    from ..optical_elements import manufacturing as mfg  # noqa: PLC0415
    try:
        el = _owner(element)
        mat = _material(material)
        if not isinstance(scale, dict) or not scale:
            raise ValueError("scale is {length name: physical length}, e.g. {\"source\": \"3 mm\"}: a design has no "
                             "size until one is given")
        sc = mfg.scale_from(el, **scale)
        gate = _point(gate_at, "gate_at")
        vol = None if volume is None else _number(volume, "volume")
        if not isinstance(trace, bool):
            raise ValueError(f"trace is true or false, got {trace!r}")
        part = mfg.MoldedPart(el, mat)
        ca = None
        if trace:
            from ..analysis.clear_aperture import clear_aperture  # noqa: PLC0415
            d = _point(direction, "direction")
            w = None if within_deg is None else _number(within_deg, "within_deg")
            ca = clear_aperture(_editor().scene, el.name, sc, receiver=receiver, direction=d, within_deg=w)
        report = mfg.manufacturability_report(part, sc, gate_at=gate, clear_aperture=ca, grade=_grade(grade),
                                              volume=vol, thresholds=_thresholds(thresholds), n=500)
        _editor().walls = (report.measures.wall_map, report.measures.wall)
        if _STATE["widget"] is not None:
            _STATE["widget"].refresh()
        return _ok(_brief(report))
    except (ValueError, LookupError, TypeError, mfg.ManufacturingError) as exc:
        return _error(str(exc))


def cooling_estimate(wall_mm: float, material: str, grade: str = "commercial",
                     wall_ratio: Optional[float] = None) -> Dict[str, Any]:
    """A cooling wall's cooling and cycle band (Mäkinen eq. 8.2, fitted to his cooling times; Schaub's floor
    for a precision part) and the process it calls for."""
    from ..optical_elements import manufacturing as mfg  # noqa: PLC0415
    try:
        w = _number(wall_mm, "wall_mm")
        if w <= 0:
            raise ValueError(f"wall_mm must be positive, got {w}")
        mat = _material(material)
        ratio = None if wall_ratio is None else _number(wall_ratio, "wall_ratio")
        cyc = mfg.cycle_estimate(w, mat, _grade(grade))
        proc = mfg.process_band(w, ratio)
        return _ok({"describe": cyc.describe(), "cycle_s": [cyc.cycle.low, cyc.cycle.high],
                    "cooling_s": [cyc.cooling.low, cyc.cooling.high], "fixed_s": list(cyc.fixed),
                    "sources": cyc.cycle.sources, "process": proc.as_dict()})
    except (ValueError, LookupError, TypeError, mfg.ManufacturingError) as exc:
        return _error(str(exc))


def dfm_check(optic_type: str, od_mm: float, centre_thickness_mm: float, edge_thickness_mm: float, material: str,
              annual_volume: int = 10_000, mirror_coated: bool = True, grade: str = "commercial") -> Dict[str, Any]:
    """Before any optic exists: the design rules, the cycle band and Mäkinen's cost from a diameter, a centre
    and an edge thickness, labelled source "numbers"."""
    from ..optical_elements import manufacturing as mfg  # noqa: PLC0415
    try:
        if not isinstance(mirror_coated, bool):
            raise ValueError(f"mirror_coated is true or false, got {mirror_coated!r}")
        _material(material)
        a = mfg.assess_from_numbers(optic_type, od_mm, centre_thickness_mm, edge_thickness_mm, material,
                                    annual_volume, mirror_coated=mirror_coated, grade=_grade(grade), n=500)
        findings = [f.as_dict() for f in a.dfm.findings]
        for f in findings:
            f.pop("describe", None)
        return _ok({"source": "numbers", "describe": a.describe(), "flags": a.flags, "findings": findings,
                    "not_checked": a.dfm.not_checked, "process": a.process.as_dict(),
                    "cycle_s": None if a.cycle is None else [a.cycle.cycle.low, a.cycle.cycle.high],
                    "cost_eur": None if a.cost_low is None else [a.cost_low.total, a.cost_high.total],
                    "weight_g": a.weight_g, "notes": a.notes})
    except (ValueError, LookupError, TypeError, mfg.ManufacturingError) as exc:
        return _error(str(exc))


_THRESHOLD = {"type": "object", "properties": {"value": {"type": "number"}, "unit": {"type": "string"},
                                               "source": {"type": "string"}}, "required": ["value", "unit", "source"]}
_POINT = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
_MATERIAL = {"type": "string", "description": "A Schaub Table 4.1 key: PMMA, PC, COP, COC, PS, NAS, PMP, O-PET, "
                                              "PEI, PES (cooling needs PMMA or PC: the others have no thermal data)."}
_GRADE = {"type": "string", "enum": ["commercial", "precision"], "default": "commercial"}

TOOLS = [
    (manufacturability_report,
     "Whether a designed element of the attached scene can be moulded and at what cost: its physical scale (first), "
     "cooling wall and wall ratio, process, cycle band, shot weight, Mäkinen cost band, and the design rules' "
     "findings (each with its source, threshold and mark; rules not checked say why). Draws the wall layer. With "
     "trace, traces the scene's sources for the clear aperture and edge break (keep rays leaving within within_deg "
     "of direction, or crossing receiver).",
     {"type": "object", "properties": {
         "element": {"type": "string", "description": "A designed glass in the attached scene."},
         "material": _MATERIAL,
         "scale": {"type": "object", "description": "The element's lengths in physical units, e.g. "
                                                    "{\"source\": \"3 mm\"}; two or more must agree."},
         "gate_at": {**_POINT, "description": "Where the gate is, a point at the outline (scene units)."},
         "volume": {"type": "number", "description": "Parts a year (machine hours; tooling spread over it)."},
         "grade": _GRADE, "trace": {"type": "boolean", "default": False},
         "direction": {**_POINT, "description": "With trace: the useful light's direction."},
         "within_deg": {"type": "number", "description": "With trace and direction: the half-angle kept."},
         "receiver": {"type": "string", "description": "With trace: keep only paths crossing this object."},
         "thresholds": {"type": "object", "additionalProperties": _THRESHOLD,
                        "description": "{rule id: {value, unit, source}}: the moulder's numbers."}},
      "required": ["element", "material", "scale"]}),
    (cooling_estimate,
     "The cooling and cycle time of a wall as a band (Mäkinen eq. 8.2 fitted to his cooling times, plus a fixed "
     "time; for a precision part Schaub's 45-90 s floor), with every source, and the process the wall calls for "
     "(moved up by a large wall ratio).",
     {"type": "object", "properties": {
         "wall_mm": {"type": "number", "description": "The cooling wall (the thickest inscribed circle), mm."},
         "material": _MATERIAL, "grade": _GRADE,
         "wall_ratio": {"type": "number", "description": "Thickest over thinnest wall, if known."}},
      "required": ["wall_mm", "material"]}),
    (dfm_check,
     "Before any optic exists, from numbers: the design-for-moulding rules numbers can feed, the cycle band, the "
     "process and Mäkinen's cost for an RR, RX or RXI of a diameter and centre and edge thickness. Labelled "
     "source 'numbers'; the rules that need a design (edge break, flat faces, undercuts, flow, features) are "
     "listed as not checked.",
     {"type": "object", "properties": {
         "optic_type": {"type": "string", "enum": ["RR", "RX", "RXI"]},
         "od_mm": {"type": "number"}, "centre_thickness_mm": {"type": "number"},
         "edge_thickness_mm": {"type": "number"}, "material": _MATERIAL,
         "annual_volume": {"type": "integer", "default": 10000},
         "mirror_coated": {"type": "boolean", "default": True}, "grade": _GRADE},
      "required": ["optic_type", "od_mm", "centre_thickness_mm", "edge_thickness_mm", "material"]}),
]


def register() -> bool:
    """Add the three manufacturing tools to the core's tool lists, once. Call before the MCP server starts.

    Returns:
        True if they were added now, False if they already were.
    """
    from ..analysis.tool_registry import get_agentic_tools, register_tool  # noqa: PLC0415
    present = {t["name"] for t in get_agentic_tools()}
    if all(fn.__name__ in present for fn, _, _ in TOOLS):
        return False
    for fn, description, schema in TOOLS:
        if fn.__name__ not in present:
            register_tool(fn, description, schema, module="ray_tracing_shapely.builder.manufacturing_tools")
    return True


__all__ = ["MAX_FINDINGS", "TOOLS", "cooling_estimate", "dfm_check", "manufacturability_report", "register"]
