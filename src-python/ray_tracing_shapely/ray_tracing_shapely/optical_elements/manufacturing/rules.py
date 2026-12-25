"""
Python-specific module: the design-for-moulding rules, each with its source, threshold and mark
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
The design-for-moulding rules (`manufacturability`, `C-MFG-16`)
===============================================================================
A rule judges a measure. The measures are taken on the design (`measure`:
the cooling wall, the wall map, the faces, the demoulding, the gate and the
flow, the clear aperture a trace gives, the features a diamond tool cuts) or
given as numbers (`compat`); the rules are data in `RULES`, each with:
- the measure it reads (``needs``): a rule whose measure is missing is
  reported as not checked, with the reason, never passed;
- its threshold, a `Constant` with its unit, source and mark: ``cited`` from
  the book, ``assumed`` where the book gives the rule but no number. A
  threshold is changed with an `Override` in its unit (the moulder's value);
- its source and the action a finding asks for.

`dfm_check(measures)` runs them and returns the findings, critical first.
`LENS_RULES` are Sasián's guidelines for a moulded lens element (§17.3), read
from its thickness over its clear aperture (``Measures.profile``); they run on
measures that carry one.
Nothing here traces: the clear aperture comes from `analysis.clear_aperture`.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .geometry import (CoolingWall, Demould, FacePlanarity, FlowPath, GateEdge, WallMap, _edge_label, _element,
                       _generator, _label, _revolve, cooling_wall, demould, flow_path_min_wall, gate_edge,
                       outline_polygon, planarity, wall_map)
from .materials import MoldingMaterial
from .part import MoldedPart
from .scale import PhysicalScale, require_scale
from .sourced import Constant, ManufacturingError, Override
from .thermal import CycleEstimate, ProcessBand, cycle_estimate, process_band

SEVERITIES = ("crit", "warn", "info")

S44 = "Schaub, Molded Optics, §4.4"
S16 = "Schaub, Molded Optics, §1.6: zone widths of about 20 µm or more for diamond turning"
S41 = "Schaub, Molded Optics, Table 4.1"
S7 = "Schaub, Molded Optics, Ch. 7: two profiler traces, along and across the gate"
P252 = "Pfeffer, Handbook of Plastic Optics, §2.5.2"
B322 = "Bauer, Handbook of Plastic Optics, §3.2.2: the gate at least 3/4 of the edge thickness"
S435 = "Schaub, Molded Optics, §4.3.5: tighter tolerances cost more; settle them with the moulder early"
M89 = "Mäkinen, Handbook of Plastic Optics, §8.9: tighten the most sensitive values only"
GUIDE = "[web] the guide's §1.4 and §4.1 (the calculator's rules)"
S173 = "Sasián, Introduction to Lens Design, §17.3: guidelines for plastic injection moulding, over the clear aperture"
S3 = ("Schaub, Molded Optics, §3.4.1 and §3.5.6 (Figs. 3.14, 3.15): flanges give TIR and specular paths; "
      "'roughen or apply black paint to the surfaces at which TIR occurs'")


# --- the measures ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Feature:
    """A feature a diamond tool cuts: a Köhler blend, a Fresnel zone."""

    kind: str
    width_mm: float
    count: int
    note: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"kind": self.kind, "width_mm": self.width_mm, "count": self.count, "note": self.note}


@dataclass(frozen=True)
class MirrorJunction:
    """Where a mirror-coated span meets an uncoated one: the angle between their tangents there."""

    mirror: str
    other: str
    point: Tuple[float, float]
    angle_deg: float

    def as_dict(self) -> Dict[str, Any]:
        return {"mirror": self.mirror, "other": self.other, "point": list(self.point), "angle_deg": self.angle_deg}


@dataclass(frozen=True)
class Measures:
    """What the rules read. Each field is None where it was not measured; the rules that need it
    say so. ``source`` is ``"geometry"`` (measured on a design) or ``"numbers"`` (given)."""

    source: str
    label: str
    material: Optional[MoldingMaterial] = None
    scale: Optional[PhysicalScale] = None
    wall_mm: Optional[float] = None
    wall: Optional[CoolingWall] = None
    wall_ratio: Optional[float] = None
    wall_map: Optional[WallMap] = None
    faces: Optional[List[FacePlanarity]] = None
    demould: Optional[Demould] = None
    gate: Optional[GateEdge] = None
    gate_edge_mm: Optional[float] = None
    gate_direction: Optional[Tuple[float, float]] = None
    flow: Optional[FlowPath] = None
    cycle: Optional[CycleEstimate] = None
    process: Optional[ProcessBand] = None
    clear_aperture: Any = None
    features: Optional[List[Feature]] = None
    face_names: Dict[int, str] = field(default_factory=dict)
    mirror_junctions: Optional[List[MirrorJunction]] = None
    diameter_mm: Optional[float] = None
    thickness_mm: Optional[float] = None
    generator: Optional[str] = None
    volume: Optional[float] = None
    cavities: Optional[float] = None
    notes: List[str] = field(default_factory=list)
    tolerance: Any = None
    stray: Any = None
    profile: Any = None

    def as_dict(self) -> Dict[str, Any]:
        def d(x: Any) -> Any:
            return x.as_dict() if hasattr(x, "as_dict") else x
        return {"source": self.source, "label": self.label,
                "material": None if self.material is None else self.material.key,
                "wall_mm": self.wall_mm, "wall_ratio": self.wall_ratio,
                "gate": d(self.gate), "flow": d(self.flow), "cycle": d(self.cycle), "process": d(self.process),
                "faces": None if self.faces is None else [f.as_dict() for f in self.faces],
                "demould": d(self.demould), "clear_aperture": d(self.clear_aperture),
                "features": None if self.features is None else [f.as_dict() for f in self.features],
                "mirror_junctions": None if self.mirror_junctions is None else [
                    j.as_dict() for j in self.mirror_junctions],
                "diameter_mm": self.diameter_mm, "thickness_mm": self.thickness_mm, "generator": self.generator,
                "volume": self.volume, "cavities": self.cavities, "notes": list(self.notes),
                "tolerance": d(self.tolerance),
                "stray": None if self.stray is None else {"efficiency": self.stray.efficiency,
                                                          "stray_share": self.stray.stray_share},
                "profile": None if self.profile is None else {
                    k: getattr(self.profile, k) for k in ("centre", "edge", "thickest", "thinnest", "height",
                                                          "shape")}}


def features(element: Any, scale: PhysicalScale) -> List[Feature]:
    """The features a diamond tool cuts on a designed element: its Köhler blends (``blend_width``)
    and its Fresnel zones (``semi_diameter`` / ``zones``). An element with neither has none."""
    out: List[Feature] = []
    w = getattr(element, "blend_width", None)
    if w is not None:
        n = len(getattr(element, "blends", None) or ()) or 1
        out.append(Feature("kohler_blend", scale.mm(float(w)), n,
                           "a sharp junction: the tool's own radius rounds it" if float(w) == 0.0 else
                           "the width two lenticulations are blended over (a tool radius)"))
    zones, semi = getattr(element, "zones", None), getattr(element, "semi_diameter", None)
    if isinstance(zones, int) and zones > 0 and semi is not None:
        out.append(Feature("fresnel_zone", scale.mm(float(semi) / zones), zones, "the zone width"))
    return out


def face_name(element: Any, index: int) -> str:
    """A span's name: its functional label (an RXI's ``MT``, ``TOP``) where the element gives one, else
    its edge label, else ``span i``."""
    get = getattr(element, "get_functional_label", None)
    if callable(get):
        got = get(index)
        if got:
            return f"{got[0]} (span {index})"
    return _edge_label(element, index) or f"span {index}"


def _tangent_angle(a: Any, b: Any, p: Tuple[float, float]) -> float:
    na, nb = a.normal_at(p), b.normal_at(p)
    c = max(-1.0, min(1.0, na[0] * nb[0] + na[1] * nb[1]))
    return math.degrees(math.acos(abs(c)))


def mirror_junctions(element: Any) -> List[MirrorJunction]:
    """Each place a mirror-coated span meets an uncoated one, with the angle between their tangents:
    0 where the coating ends on a smooth surface (no step or groove for a mask to sit on)."""
    from ...core.glass_spans import glass_spans  # noqa: PLC0415
    reflects = getattr(element, "edge_reflects", None)
    if not callable(reflects):
        return []
    spans = glass_spans(element.path)
    coated = [bool(reflects(s.path_indices[0])) for s in spans]
    out = []
    for i, s in enumerate(spans):
        t = spans[(i + 1) % len(spans)]
        k = (i + 1) % len(spans)
        if coated[i] != coated[k]:
            m, o = (s, t) if coated[i] else (t, s)
            out.append(MirrorJunction(face_name(element, m.index), face_name(element, o.index),
                                      (float(s.end[0]), float(s.end[1])), _tangent_angle(s, t, s.end)))
    return out


def _axis_extents(part: Any, scale: PhysicalScale, generator: Any) -> Tuple[Optional[float], Optional[float]]:
    """A revolved part's diameter and its thickness along the axis, mm; (None, None) otherwise."""
    element, _ = _element(part)
    rev = _revolve(element, generator)
    if rev is None:
        return None, None
    poly = outline_polygon(element)
    (px, py), (dx, dy) = rev.point, rev.direction
    m = math.hypot(dx, dy)
    dx, dy = dx / m, dy / m
    along = [(x - px) * dx + (y - py) * dy for x, y in poly.exterior.coords]
    across = [abs((x - px) * -dy + (y - py) * dx) for x, y in poly.exterior.coords]
    return scale.mm(2 * max(across)), scale.mm(max(along) - min(along))


def measure(part: MoldedPart, scale: PhysicalScale, *, gate_at: Optional[Sequence[float]] = None,
            pull: Optional[Sequence[float]] = None, clear_aperture: Any = None, grade: str = "commercial",
            volume: Optional[float] = None, cavities: Optional[float] = None, generator: Any = None,
            tolerance: Any = None, stray: Any = None) -> Measures:
    """Take every measure the rules read on a molded part.

    Args:
        part: The `MoldedPart`.
        scale: mm per design unit; required.
        gate_at: Where the gate is, a point on or near the outline (design units); without it the gate
            and flow rules are not checked.
        pull: The pull direction; by default a revolved part's axis.
        clear_aperture: A `ClearAperture` from `analysis.clear_aperture` (a trace); without it the edge
            break and clear-aperture rules are not checked.
        grade: For the cycle band (`cycle_estimate`).
        volume: Annual parts, for the machine hours.
        cavities: The mould's cavities, for the machine hours (Mäkinen Table 8.1's 4 if not given).
        generator: How the section makes the solid, if not declared on the element.
        tolerance: A tolerance sensitivity (`analysis.tolerance_mc.tolerance_sensitivity`, a trace): without
            it ``SPEC_TOO_TIGHT`` is not checked.
        stray: A stray-light scan of the part in its system (`analysis.stray.stray_scan`, a trace): without
            it ``FLANGE_TIR`` is not checked.
    """
    if not isinstance(part, MoldedPart):
        raise ManufacturingError("measure needs a MoldedPart: the material sets the cooling and the rules on it")
    scale = require_scale(scale, what="measure")
    element = part.element
    notes: List[str] = []
    wall = cooling_wall(part, scale, generator=generator)
    wmap = wall_map(part, scale)
    try:
        cyc: Optional[CycleEstimate] = cycle_estimate(wall, part.material, grade)
    except ManufacturingError as exc:
        cyc = None
        notes.append(f"no cycle band: {exc}")
    try:
        dm: Optional[Demould] = demould(part, pull, generator=generator)
    except ManufacturingError as exc:
        dm = None
        notes.append(f"demould not checked: {exc}")
    gate = flow = None
    direction = None
    if gate_at is not None:
        gate = gate_edge(part, scale, gate_at)
        flow = flow_path_min_wall(part, scale, gate_at, generator=generator)
        direction = (float(gate.inward[0]), float(gate.inward[1]))
    g = _generator(element, generator)
    diameter, thickness = _axis_extents(part, scale, generator)
    faces = planarity(part, scale)
    return Measures("geometry", _label(element), part.material, scale, wall.wall_mm, wall, wmap.ratio, wmap,
                    faces, dm, gate, None if gate is None else gate.edge_mm, direction, flow, cyc, process_band(wall, wmap.ratio),
                    clear_aperture, features(element, scale), {f.index: face_name(element, f.index) for f in faces},
                    mirror_junctions(element), diameter, thickness, None if g is None else type(g).__name__.lower(),
                    volume, cavities, notes, tolerance=tolerance, stray=stray)


# --- the rules ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Finding:
    """One rule's judgement of the part."""

    rule: str
    severity: str
    message: str
    action: str
    measured: Dict[str, Any]
    threshold: Optional[Constant]
    source: str
    mark: str

    def describe(self) -> str:
        unit = "" if self.threshold is None or self.threshold.unit == "1" else f" {self.threshold.unit}"
        t = "" if self.threshold is None else f" [threshold {self.threshold.value:g}{unit}, {self.threshold.mark}]"
        return f"[{self.severity.upper()}] {self.rule}: {self.message}{t}"

    def as_dict(self) -> Dict[str, Any]:
        return {"rule": self.rule, "severity": self.severity, "message": self.message, "action": self.action,
                "measured": dict(self.measured), "threshold": None if self.threshold is None else
                self.threshold.as_dict(), "source": self.source, "mark": self.mark, "describe": self.describe()}


Check = Callable[[Measures, "Rule"], List[Tuple[str, str, Dict[str, Any]]]]


@dataclass(frozen=True)
class Rule:
    """A design-for-moulding rule.

    Attributes:
        id: Its name, as findings carry it.
        what: What it checks, one line.
        needs: The `Measures` fields it reads; any of them None and it is not checked.
        threshold: Its number as a `Constant` (None for a rule without one).
        source: Where the rule comes from.
        mark: ``cited`` (the rule and its number are the source's), ``assumed`` (the rule is the
            source's, its number is not), as the threshold's mark says for the number.
        action: What a finding asks for.
        check: Returns (severity, message, measured) for each finding; none when the part passes.
    """

    id: str
    what: str
    needs: Tuple[str, ...]
    threshold: Optional[Constant]
    source: str
    mark: str
    action: str
    check: Check

    def as_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "what": self.what, "needs": list(self.needs),
                "threshold": None if self.threshold is None else self.threshold.as_dict(), "source": self.source,
                "mark": self.mark, "action": self.action}


def _t(name: str, value: float, unit: str, source: str, mark: str) -> Constant:
    return Constant(name, value, unit, source, mark)


def _edge_break(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    out = []
    for s in m.clear_aperture.surfaces:
        if s.hits and s.edge_break_mm < r.threshold.value:
            out.append(("warn", f"{s.label}: the light reaches {s.edge_break_mm:.2f} mm from the surface's end",
                        {"surface": s.label, "edge_break_mm": s.edge_break_mm}))
    return out


def _clear_aperture_90(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    ca = m.clear_aperture
    if ca.ratio is None or ca.ratio <= r.threshold.value:
        return []
    return [("warn", f"the clear aperture is {ca.ratio:.0%} of the part's diameter ({ca.radius_mm * 2:.2f} of "
                     f"{ca.physical_radius_mm * 2:.2f} mm)", {"ratio": ca.ratio})]


def _gate_edge(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    edge, wall = m.gate_edge_mm, m.wall_mm
    gate = 0.75 * edge
    out = []
    if m.gate is not None and m.gate.min_mm is not None and m.gate.meets is False:
        out.append(("crit", f"the edge at the gate, {edge:.2f} mm, is below the moulder's {m.gate.min_mm:g} mm",
                    {"edge_mm": edge, "min_mm": m.gate.min_mm}))
    if gate < r.threshold.value * wall:
        out.append(("warn", f"the gate the edge allows (3/4 of {edge:.2f} = {gate:.2f} mm) is {gate / wall:.2f} of "
                            f"the {wall:.2f} mm cooling wall: it freezes in about {(gate / wall) ** 2:.0%} of the "
                            "wall's cooling time, before the wall is packed",
                    {"edge_mm": edge, "gate_mm": gate, "wall_mm": wall}))
    return out


def _wall_ratio(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    q = m.wall_ratio
    crit = 6.0
    if q >= crit:
        return [("crit", f"the thickest wall is {q:.1f} times the thinnest (6 or more): the thin part freezes "
                         "first and the thick part shrinks unevenly", {"wall_ratio": q})]
    if q >= r.threshold.value:
        return [("warn", f"the thickest wall is {q:.1f} times the thinnest (4 to 6): uneven shrinkage",
                 {"wall_ratio": q})]
    return []


def _cooling_wall(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    p = m.process
    sev = {"conventional": None, "careful": "info", "icm_variotherm": "warn", "multilayer_or_casting": "crit"}
    s = sev[p.by_wall]
    if s is None:
        return []
    cyc = "" if m.cycle is None else f"; cycle {m.cycle.cycle.low:.0f}-{m.cycle.cycle.high:.0f} s"
    return [(s, f"a {m.wall_mm:.2f} mm cooling wall calls for {PROCESS_MEANING[p.by_wall]}{cyc}",
             {"wall_mm": m.wall_mm, "process": p.by_wall})]


def _planar_face(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    used = None
    if m.clear_aperture is not None:
        used = {i for s in m.clear_aperture.surfaces if s.hits for i in s.spans}
    out = []
    for f in m.faces:
        if used is not None and f.index not in used:
            continue
        if f.ratio < r.threshold.value:
            out.append(("warn", f"{m.face_names.get(f.index, f'span {f.index}')}: sag/chord {f.ratio:.4f} "
                                f"over {f.chord_mm:.2f} mm", {"index": f.index, "ratio": f.ratio}))
    return out


def _undercut(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    if m.demould.single_valued:
        return []
    return [("crit", f"a line along the pull meets the part more than once over {len(m.demould.undercuts)} "
                     "stretch(es): an undercut", {"undercuts": [list(u) for u in m.demould.undercuts]})]


def _flow(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    f = m.flow
    if f.ratio >= r.threshold.value:
        return []
    return [("warn", f"the melt reaches a {f.behind_mm:.2f} mm region through {f.bottleneck_mm:.2f} mm (ratio "
                     f"{f.ratio:.2f}): it flows round, and leaves a flow line", {"ratio": f.ratio})]


def _min_feature(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    out = []
    for f in m.features:
        if f.width_mm < r.threshold.value:
            out.append(("warn", f"{f.count} {f.kind.replace('_', ' ')}(s) {f.width_mm * 1000:.1f} µm wide "
                                f"({f.note}), under the tool's {r.threshold.value * 1000:g} µm",
                        {"kind": f.kind, "width_mm": f.width_mm, "count": f.count}))
    return out


GRADES_2_3 = (("low cost", 2.0), ("commercial", 3.0), ("state of the art", 5.0))


def _aspect(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    q = m.diameter_mm / m.thickness_mm
    grade = next((g for g, top in GRADES_2_3 if q <= top), None)
    if grade is None:
        return [("info", f"diameter/thickness {q:.1f}: beyond Table 2.3's 5:1; ask the moulder",
                 {"ratio": q})]
    return [("info", f"diameter/thickness {q:.1f}: within Table 2.3's {grade} grade", {"ratio": q, "grade": grade})]


def _hard(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    out = []
    if m.generator not in (None, "revolve"):
        out.append(("info", f"a non-circular part ({m.generator}): hard to mould to precision tolerances",
                    {"generator": m.generator}))
    if m.diameter_mm is not None and m.diameter_mm > r.threshold.value:
        out.append(("warn", f"diameter {m.diameter_mm:.1f} mm, over 75-100 mm: hard to mould to precision "
                            "tolerances", {"diameter_mm": m.diameter_mm}))
    return out


def _birefringence(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    b = m.material.birefringence
    if b is None or b < r.threshold.value:
        return []
    return [("warn", f"{m.material.key}: birefringence {b} of 10 (Table 4.1): matters where the light's "
                     "polarisation does", {"birefringence": b})]


def _water(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    w = m.material.water_absorption_pct
    if w is None or w.high < r.threshold.value:
        return []
    return [("warn", f"{m.material.key}: water absorption {w.cell} % (Table 4.1): it swells in humid air, and "
                     "the optic's focus moves", {"water_absorption_pct": w.high})]


def _hours(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    cav = m.cavities if m.cavities is not None else 4.0
    h = m.volume * m.cycle.cycle.high / 3600.0 / cav
    if h <= r.threshold.value:
        return []
    return [("warn", f"{m.volume:,.0f} parts a year at {m.cycle.cycle.high:.0f} s and {cav:g} cavities: "
                     f"{h:,.0f} machine hours, more than a shift-year", {"hours": h, "cavities": cav})]


def _two_trace(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    d = m.gate_direction
    along = "" if d is None else f": along ({d[0]:.2f}, {d[1]:.2f}) and across it"
    return [("info", f"profile each sampled part twice, along the gate's flow and across it{along}",
             {"gate_direction": None if d is None else list(d)})]


def _masking(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    out = []
    for j in m.mirror_junctions:
        if j.angle_deg < r.threshold.value:
            out.append(("info", f"the mirror {j.mirror} ends on a smooth surface ({j.angle_deg:.1f}° at "
                                f"({j.point[0]:.3g}, {j.point[1]:.3g})): no step or groove for a mask to sit on",
                        {"mirror": j.mirror, "angle_deg": j.angle_deg}))
    return out


def _spec_too_tight(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    t = m.tolerance
    rows = {}
    for row in t.rows:
        e = row.axis.entry
        if e not in rows or row.used > rows[e].used:
            rows[e] = row
    spring = max((row.used for row in t.springing), default=None)
    out = []
    for e, row in rows.items():
        if row.used >= r.threshold.value:
            continue
        msg = (f"{e} ({row.axis.cell}) uses {row.used:.0%} of the specification at its limit ({t.spec.describe()}): "
               f"a looser value would do")
        measured: Dict[str, Any] = {"entry": e, "used": row.used, "cell": row.axis.cell, "set": t.tolerance_set}
        out.append(("info", msg, measured))
    each = max((row.used for row in t.rows if row.axis.mode == "each_face_scale"), default=None)
    if spring is not None and each is not None and spring < r.threshold.value <= each:
        out.append(("info", f"the radii springing together use {spring:.0%} where one radius alone uses {each:.0%}: "
                            "a matched-radii specification is enough (Schaub §4.4.1)",
                    {"entry": "radius", "springing": spring, "each": each, "set": t.tolerance_set}))
    return out


def _flange_tir(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    scan = m.stray
    designed = {(e.element, e.face) for path in scan.design for e in path}
    total = scan.total
    faces: Dict[Tuple[str, str], float] = {}
    for p in scan.stray():
        for key in {(e.element, e.face) for e in p.events if e.kind == "tir" and (e.element, e.face) not in designed}:
            faces[key] = faces.get(key, 0.0) + p.flux
    out = []
    for (element, face), flux in sorted(faces.items(), key=lambda kv: -kv[1]):
        share = flux / total if total else 0.0
        if share >= r.threshold.value:
            out.append(("warn", f"stray light undergoes TIR at {element}:{face}, a face outside the design paths, and "
                                f"reaches the target: {share:.2%} of its light", {"element": element, "face": face,
                                                                                    "share": share}))
    return out


def _positive(m: Measures) -> bool:
    return m.profile.centre >= m.profile.edge


def _lens_positive_ratio(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    p = m.profile
    q = p.centre / p.edge
    if not _positive(m) or q <= r.threshold.value:
        return []
    return [("warn", f"a positive lens {q:.2f} times as thick at its centre ({p.centre:.3f} mm) as at the edge of "
                     f"its clear aperture ({p.edge:.3f} mm)", {"ratio": q, "centre_mm": p.centre, "edge_mm": p.edge})]


def _lens_positive_edge(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    p = m.profile
    if not _positive(m) or p.edge >= r.threshold.value:
        return []
    return [("warn", f"a positive lens's edge {p.edge:.3f} mm at its clear aperture", {"edge_mm": p.edge})]


def _lens_negative_ratio(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    p = m.profile
    q = p.thickest / p.centre
    if _positive(m) or q <= r.threshold.value:
        return []
    return [("warn", f"a negative lens {q:.2f} times as thick at its thickest ({p.thickest:.3f} mm) as at its "
                     f"centre ({p.centre:.3f} mm)", {"ratio": q, "thickest_mm": p.thickest, "centre_mm": p.centre})]


def _lens_negative_centre(m: Measures, r: Rule) -> List[Tuple[str, str, Dict[str, Any]]]:
    p = m.profile
    if _positive(m) or p.centre >= r.threshold.value:
        return []
    return [("warn", f"a negative lens's centre {p.centre:.3f} mm", {"centre_mm": p.centre})]


PROCESS_MEANING = {"conventional": "conventional moulding", "careful": "conventional moulding with care for "
                   "sink and stress", "icm_variotherm": "injection-compression and/or variotherm moulding",
                   "multilayer_or_casting": "multi-layer moulding, or casting or compression"}

RULES: Tuple[Rule, ...] = (
    Rule("EDGE_BREAK", "a 1 mm band between the clear aperture and each optical surface's end",
         ("clear_aperture",), _t("edge_break", 1.0, "mm", S44 + ": a 1 mm wide annular ring", "cited"),
         S44, "cited", "extend the optical surface past the light by 1 mm, or end the light earlier",
         _edge_break),
    Rule("CLEAR_APERTURE_90", "the clear aperture at most 90 % of the diameter", ("clear_aperture",),
         _t("clear_aperture", 0.90, "1", P252, "cited"), P252, "cited",
         "make the part wider than the light by a tenth, or the light narrower", _clear_aperture_90),
    Rule("GATE_EDGE", "the gate the edge allows, against the cooling wall it must pack", ("gate_edge_mm", "wall_mm"),
         _t("gate_to_wall", 0.5, "1", "[assumed] a gate freezing in a quarter of the wall's cooling time", "assumed"),
         B322 + "; " + S44, "assumed",
         "gate where the part is thicker, or thicken the edge at the gate (the gate is 3/4 of it at least)",
         _gate_edge),
    Rule("WALL_RATIO", "the thickest wall against the thinnest", ("wall_ratio",),
         _t("wall_ratio", 4.0, "1", "[assumed] the calculator's 4 (warn) and 6 (crit)", "assumed"),
         S44 + ", Fig. 4.10: split a part of large thickness variation", "assumed",
         "even out the walls, split the part, or mould by injection-compression", _wall_ratio),
    Rule("COOLING_WALL", "the process the cooling wall calls for", ("process", "wall_mm"), None,
         "[assumed] the 3D proposal's process bands; " + S44, "assumed",
         "make the part thinner (dead glass, a split), or plan the process it calls for", _cooling_wall),
    Rule("PLANAR_FACE", "an optical face near flat (it warps)", ("faces",),
         _t("sag_to_chord", 0.01, "1", "[assumed] sag under 1 % of the chord", "assumed"), S44, "assumed",
         "give the face a radius (self-support)", _planar_face),
    Rule("UNDERCUT", "the part leaves a two-part mould along the pull", ("demould",), None,
         "a two-part mould opens along one line", "assumed", "remove the undercut, or plan a slide", _undercut),
    Rule("FLOW_RESTRICTION", "the thinnest wall on the way from the gate, against the region behind it",
         ("flow",), _t("flow_ratio", 0.5, "1", "[assumed] half the region's wall", "assumed"),
         S44 + ", Fig. 4.11: a thin centre or flange restricts the flow", "assumed",
         "thicken the restriction, or gate on the other side of it", _flow),
    Rule("MIN_FEATURE", "a blend or zone narrower than the diamond tool cuts", ("features",),
         _t("min_feature", 0.020, "mm", S16, "cited"), S16, "cited",
         "widen the blends or zones to the tool's radius, and count the light the rounding loses", _min_feature),
    Rule("ASPECT_RATIO", "the diameter-to-thickness ratio against Table 2.3's grades",
         ("diameter_mm", "thickness_mm"), _t("diameter_to_thickness", 5.0, "1",
                                             P252 + ", Table 2.3: 2:1, 3:1, 5:1", "cited"),
         P252 + " Table 2.3 (read as the largest ratio each grade holds its tolerances at: [assumed])", "cited",
         "ask the moulder for the grade the ratio allows", _aspect),
    Rule("HARD_TO_MOULD", "a shape Pfeffer lists as hard to mould to precision", ("generator",),
         _t("diameter", 75.0, "mm", P252 + ": diameters over 75-100 mm", "cited"), P252, "cited",
         "expect looser tolerances, or a process for it", _hard),
    Rule("HIGH_BIREFRINGENCE", "the material's birefringence", ("material",),
         _t("birefringence", 6.0, "relative, 1 to 10", "[assumed] the calculator's 6", "assumed"), S41, "assumed",
         "where polarisation matters, a COP or COC (1 of 10)", _birefringence),
    Rule("HIGH_WATER_ABS", "the material's water absorption", ("material",),
         _t("water_absorption", 0.15, "%", "[assumed] the calculator's 0.15 %", "assumed"), S41, "assumed",
         "outdoors or humid, a COP or COC (< 0.01 %)", _water),
    Rule("HIGH_MACHINE_HOURS", "a year's parts in machine hours", ("volume", "cycle"),
         _t("machine_hours", 2000.0, "h", "[assumed] " + GUIDE + ": a shift-year of about 1 800 h", "assumed"),
         GUIDE, "assumed", "more cavities, a shorter cycle, or two shifts", _hours),
    Rule("TWO_TRACE_PROFILOMETRY", "the metrology plan", (), None, S7, "cited",
         "two profiler traces per sampled part", _two_trace),
    Rule("RXI_MIRROR_MASKING", "a mirror coating that ends on a smooth surface", ("mirror_junctions",),
         _t("step_angle", 5.0, "deg", "[assumed] a corner of 5° or more is a step a mask sits on", "assumed"),
         "Chaves §9.5 (the RXI's central mirror); " + GUIDE, "assumed",
         "put a step or groove where the coating ends, or a mirrorless (grooved) design", _masking),
    Rule("SPEC_TOO_TIGHT", "a tolerance the optic does not need that tight", ("tolerance",),
         _t("spec_used", 0.10, "1", "[assumed] an entry using under a tenth of the specification at its limit",
            "assumed"),
         S435 + "; " + M89, "assumed",
         "loosen it with the moulder (a looser grade, a looser set) and spend the tolerance where it is used",
         _spec_too_tight),
    Rule("FLANGE_TIR", "stray light reaching the target by TIR at a face outside the design (a flange)",
         ("stray",), _t("stray_tir_share", 0.005, "1",
                        "[assumed] half a percent of the target's light through one face", "assumed"),
         S3, "assumed", "roughen the face or paint it black (analysis.stray.mitigate), or cover it with a baffle",
         _flange_tir),
)


#: The rules of a lens element measured by its thickness over its clear aperture (``Measures.profile``): a
#: positive lens (its centre at least as thick as its edge) by its centre-to-edge ratio and its edge, a negative
#: one by its thickest-to-centre ratio and its centre. They run when the measures carry a profile, or by name.
LENS_RULES: Tuple[Rule, ...] = (
    Rule("LENS_POSITIVE_RATIO", "a positive lens's centre thickness against its edge thickness", ("profile",),
         _t("centre_to_edge", 3.2, "1", S173 + ": not more than 3.2", "cited"), S173, "cited",
         "thicken the edge or weaken the lens; ask the moulder for their ratio", _lens_positive_ratio),
    Rule("LENS_POSITIVE_EDGE", "a positive lens's edge thickness", ("profile",),
         _t("edge", 0.32, "mm", S173 + ": not less than 0.32 mm", "cited"), S173, "cited",
         "thicken the lens, or end the clear aperture earlier", _lens_positive_edge),
    Rule("LENS_NEGATIVE_RATIO", "a negative lens's thickest wall against its centre thickness", ("profile",),
         _t("thickest_to_centre", 2.7, "1", S173 + ": not larger than 2.7", "cited"), S173, "cited",
         "thicken the centre or weaken the lens; ask the moulder for their ratio", _lens_negative_ratio),
    Rule("LENS_NEGATIVE_CENTRE", "a negative lens's centre thickness", ("profile",),
         _t("centre", 0.27, "mm", S173 + ": not less than 0.27 mm", "cited"), S173, "cited",
         "thicken the centre", _lens_negative_centre),
)


def rule(rule_id: str) -> Rule:
    """The rule of that id (`RULES` or `LENS_RULES`).

    Raises:
        ManufacturingError: No such rule; the ids are listed.
    """
    for r in RULES + LENS_RULES:
        if r.id == rule_id:
            return r
    raise ManufacturingError(f"no rule {rule_id!r}; the rules: {', '.join(r.id for r in RULES + LENS_RULES)}")


def _with_threshold(r: Rule, change: Any) -> Rule:
    if r.threshold is None:
        raise ManufacturingError(f"rule {r.id} has no threshold to change")
    if not isinstance(change, Override):
        raise ManufacturingError(f"rule {r.id}: give Override({change!r}, {r.threshold.unit!r}, '<source>'), not a "
                                 "bare number: a threshold says where it comes from")
    if change.unit != r.threshold.unit:
        raise ManufacturingError(f"rule {r.id}'s threshold is in {r.threshold.unit!r}; the override is in "
                                 f"{change.unit!r}")
    return replace(r, threshold=Constant(r.threshold.name, float(change.value), r.threshold.unit, change.source,
                                         "override"))


@dataclass(frozen=True)
class DfmResult:
    """The findings, critical first, and the rules not checked with why."""

    source: str
    label: str
    findings: List[Finding]
    not_checked: Dict[str, str]
    rules: List[Rule]
    notes: List[str] = field(default_factory=list)

    def count(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)

    def describe(self) -> str:
        head = (f"{self.label} ({self.source}): {self.count('crit')} critical, {self.count('warn')} warnings, "
                f"{self.count('info')} notes; {len(self.not_checked)} rules not checked")
        lines = [head] + ["  " + f.describe() for f in self.findings]
        lines += [f"  not checked: {k} ({v})" for k, v in self.not_checked.items()]
        lines += [f"  note: {n}" for n in self.notes]
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"source": self.source, "label": self.label, "findings": [f.as_dict() for f in self.findings],
                "not_checked": dict(self.not_checked), "rules": [r.as_dict() for r in self.rules],
                "notes": list(self.notes), "describe": self.describe()}


def dfm_check(measures: Measures, *, thresholds: Optional[Mapping[str, Override]] = None,
              rules: Optional[Sequence[str]] = None) -> DfmResult:
    """Run the rules on the measures.

    Args:
        measures: From `measure` (a design) or `compat` (numbers).
        thresholds: {rule id: Override} for the rules whose number the moulder gives.
        rules: The rule ids to run; by default all of `RULES`, and `LENS_RULES` too when the measures carry a
            lens element's ``profile`` (a part that is not a lens is not reported against them).

    Raises:
        ManufacturingError: An unknown rule id, a bare-number or wrong-unit threshold.
    """
    if rules is not None:
        chosen = [rule(i) for i in rules]
    else:
        chosen = list(RULES) + (list(LENS_RULES) if measures.profile is not None else [])
    changes = dict(thresholds or {})
    for k in changes:
        rule(k)
    chosen = [_with_threshold(r, changes[r.id]) if r.id in changes else r for r in chosen]
    findings: List[Finding] = []
    not_checked: Dict[str, str] = {}
    for r in chosen:
        missing = [n for n in r.needs if getattr(measures, n) is None]
        if missing:
            not_checked[r.id] = f"needs {', '.join(missing)}: {_WHY.get(missing[0], 'not measured')}"
            continue
        for severity, message, measured in r.check(measures, r):
            mark = r.threshold.mark if r.threshold is not None else r.mark
            findings.append(Finding(r.id, severity, message, r.action, measured, r.threshold, r.source, mark))
    findings.sort(key=lambda f: SEVERITIES.index(f.severity))
    notes = list(measures.notes)
    if measures.clear_aperture is None and any(f.rule == "PLANAR_FACE" for f in findings):
        notes.append("PLANAR_FACE judged every face, optical or not: a clear aperture restricts it to the faces "
                     "the light uses")
    return DfmResult(measures.source, measures.label, findings, not_checked, chosen, notes)


_WHY = {"clear_aperture": "trace the design (analysis.clear_aperture) and pass it",
        "gate_edge_mm": "give gate_at, where the gate is", "flow": "give gate_at, where the gate is",
        "volume": "give the annual volume", "cycle": "no cycle band (a material without thermal data)",
        "diameter_mm": "a revolved part's (declare its Revolve)", "thickness_mm": "a revolved part's",
        "generator": "declare how the section makes the solid", "faces": "measured on a design only",
        "demould": "give the pull direction", "features": "measured on a design only",
        "mirror_junctions": "measured on a design only", "wall_ratio": "measured on a design, or given",
        "material": "a material is needed",
        "tolerance": "run a tolerance sensitivity (analysis.tolerance_mc.tolerance_sensitivity) and pass it",
        "stray": "run a stray-light scan (analysis.stray.stray_scan) and pass it",
        "profile": "a lens element's thickness over its clear aperture (imaging.miniature.thickness_profile)"}


__all__ = ["LENS_RULES", "RULES", "SEVERITIES", "DfmResult", "Feature", "Finding", "Measures", "MirrorJunction", "Rule",
           "dfm_check", "features", "measure", "mirror_junctions", "rule"]
