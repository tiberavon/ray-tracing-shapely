"""
Python-specific module: test the design-for-moulding rules, the report, the traced clear aperture and the tools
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
Rules, report, clear aperture, tools (`manufacturing`, `C-MFG-11`, `C-MFG-16`)
===============================================================================
- Every rule names its source, its mark and, where it has one, its threshold
  with a unit; a threshold is changed by an Override in its unit only.
- On the PMMA RXI gated at its rim: the wall ratio, the gate, the flow, the
  water uptake and the smooth mirror edge found; the rules that need a trace
  listed as not checked, with why.
- The clear aperture is traced: the RXI's light reaches its rim (99 % of its
  diameter, every edge break under 1 mm), and a smaller LED's light does not,
  on the same outline.
- On Example 12.1's Köhler lens the blends (10 µm at a 2 mm source) are found
  under the tool's 20 µm.
- From numbers, the calculator's three demonstration cases: the flags, the
  cycles the calculator gave inside the band, no proxy for COP.
- The wall layer, and the three agent tools registered once.
===============================================================================
"""

import sys

import pytest

from ray_tracing_shapely.analysis.clear_aperture import clear_aperture
from ray_tracing_shapely.builder import SceneEditor, agentic
from ray_tracing_shapely.builder import manufacturing_tools as t
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.generators import Revolve, declare
from ray_tracing_shapely.optical_elements.manufacturing import (DEMO_CASES, RULES, ManufacturingError, Override,
                                                                assess_from_numbers, dfm_check, measure)
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerLens
from ray_tracing_shapely.optical_elements.prisms.rxi_direct import RXIOpticDirect

GATE = (6.1, 1.3)
PMMA = mfg.material("PMMA")


def _rxi(scene=None):
    r = RXIOpticDirect(scene or Scene(), (-1, 0), (1, 0), theta_deg=10, n=PMMA.n_d, name="rxi")
    declare(r, Revolve((0, 0), (0, 1)))
    return r


def _scene(half=0.999):
    """The RXI with a Lambertian LED on its receiver (``half`` its half-width), emitting upward."""
    s = Scene()
    r = _rxi(s)
    s.add_object(r)
    b = Beam(s, {"p1": {"x": half, "y": 0.0}, "p2": {"x": -half, "y": 0.0}, "emisAngle": 179.0, "lambert": True})
    b.name = "led"
    s.add_object(b)
    s.ray_density = 1.0
    return s, r


@pytest.fixture(scope="module")
def rxi_part():
    r = _rxi()
    return mfg.MoldedPart(r, PMMA), mfg.scale_from_source(r, "3 mm")


@pytest.fixture(scope="module")
def traced():
    s, r = _scene()
    return s, r, clear_aperture(s, "rxi", mfg.scale_from_source(r, "3 mm"), direction=(0, 1), within_deg=12)


# --- the registry ---------------------------------------------------------------------------

def test_every_rule_names_its_source_and_mark():
    ids = [r.id for r in RULES]
    assert len(ids) == len(set(ids))
    for r in RULES:
        assert r.source and r.mark in ("cited", "assumed") and r.action
        if r.threshold is not None:
            assert r.threshold.unit and r.threshold.source and r.threshold.mark in ("cited", "assumed")
    cited = {r.id: r.threshold.value for r in RULES if r.threshold is not None and r.threshold.mark == "cited"}
    assert cited == {"EDGE_BREAK": 1.0, "CLEAR_APERTURE_90": 0.90, "MIN_FEATURE": 0.020, "ASPECT_RATIO": 5.0,
                     "HARD_TO_MOULD": 75.0}


def test_a_threshold_changes_by_an_override_in_its_unit(rxi_part):
    m = measure(*rxi_part, gate_at=GATE)
    base = dfm_check(m)
    assert any(f.rule == "WALL_RATIO" and f.severity == "crit" for f in base.findings)
    loose = dfm_check(m, thresholds={"FLOW_RESTRICTION": Override(0.2, "1", "the moulder")})
    assert not any(f.rule == "FLOW_RESTRICTION" for f in loose.findings)
    with pytest.raises(ManufacturingError, match="bare number"):
        dfm_check(m, thresholds={"FLOW_RESTRICTION": 0.2})
    with pytest.raises(ManufacturingError, match="'mm'"):
        dfm_check(m, thresholds={"EDGE_BREAK": Override(1.0, "in", "a drawing")})
    with pytest.raises(ManufacturingError, match="no rule"):
        dfm_check(m, thresholds={"THIN_EDGE": Override(1.0, "mm", "x")})


# --- on the RXI -----------------------------------------------------------------------------

@pytest.mark.validation
def test_the_rxi_gated_at_its_rim(rxi_part):
    r = dfm_check(measure(*rxi_part, gate_at=GATE, volume=1e6))
    found = {f.rule: f for f in r.findings}
    assert found["WALL_RATIO"].measured["wall_ratio"] == pytest.approx(11.3, abs=0.1)
    assert found["GATE_EDGE"].measured["gate_mm"] < 0.5 * found["GATE_EDGE"].measured["wall_mm"]
    assert found["FLOW_RESTRICTION"].measured["ratio"] < 0.5
    assert "HIGH_WATER_ABS" in found and "HIGH_MACHINE_HOURS" in found
    masks = [f for f in r.findings if f.rule == "RXI_MIRROR_MASKING"]
    assert len(masks) == 2 and all("MT" in f.message for f in masks)          # the top mirror; MB ends at corners
    assert set(r.not_checked) == {"EDGE_BREAK", "CLEAR_APERTURE_90", "SPEC_TOO_TIGHT", "FLANGE_TIR"}
    assert "trace" in r.not_checked["EDGE_BREAK"]
    assert [f.severity for f in r.findings] == sorted((f.severity for f in r.findings), key=mfg.rules.SEVERITIES.index)
    ungated = dfm_check(measure(*rxi_part))
    assert {"GATE_EDGE", "FLOW_RESTRICTION", "HIGH_MACHINE_HOURS"} <= set(ungated.not_checked)


@pytest.mark.validation
def test_the_clear_aperture_is_traced(traced):
    s, r, ca = traced
    assert ca.kept > 0 and ca.ratio > 0.95                     # a lower bound: a sampled trace
    used = {x.label.split(" ")[0]: x for x in ca.surfaces if x.hits}
    assert {"CAV", "MB", "TOP"} <= set(used) and "RIM" not in used
    assert ca.edge_break_mm < 1.0
    rules = dfm_check(measure(mfg.MoldedPart(r, PMMA), mfg.scale_from_source(r, "3 mm"), clear_aperture=ca))
    found = {f.rule for f in rules.findings}
    assert {"EDGE_BREAK", "CLEAR_APERTURE_90"} <= found and not rules.not_checked.get("EDGE_BREAK")
    # PLANAR_FACE judges only the faces the light uses: not the flat foot and rim
    assert not any("FOOT" in f.message or "RIM" in f.message for f in rules.findings if f.rule == "PLANAR_FACE")


def test_the_traced_aperture_s_rules_read_its_own_numbers(traced, rxi_part):
    _, r, ca = traced
    m = measure(mfg.MoldedPart(r, PMMA), mfg.scale_from_source(r, "3 mm"), clear_aperture=ca)
    res = dfm_check(m, rules=["EDGE_BREAK", "CLEAR_APERTURE_90", "PLANAR_FACE"])
    assert "EDGE_BREAK" not in res.not_checked and "CLEAR_APERTURE_90" not in res.not_checked
    rule = {x.id: x for x in RULES}
    by_label = {x.label: x for x in ca.surfaces}
    for f in (f for f in res.findings if f.rule == "EDGE_BREAK"):
        s = by_label[f.measured["surface"]]
        assert s.hits and f.measured["edge_break_mm"] == s.edge_break_mm < rule["EDGE_BREAK"].threshold.value
    wide = [f for f in res.findings if f.rule == "CLEAR_APERTURE_90"]
    assert [f.measured["ratio"] for f in wide] == ([ca.ratio] if ca.ratio > rule["CLEAR_APERTURE_90"].threshold.value
                                                   else [])
    used = {i for x in ca.surfaces if x.hits for i in x.spans}
    flat = {f.index for f in m.faces if f.ratio < rule["PLANAR_FACE"].threshold.value}
    assert {f.measured["index"] for f in res.findings if f.rule == "PLANAR_FACE"} == flat & used
    assert flat - used                                                   # an unlit flat face is passed over
    hours = dfm_check(measure(*rxi_part, gate_at=GATE, volume=1e6), rules=["HIGH_MACHINE_HOURS"])
    (h,) = [f for f in hours.findings if f.rule == "HIGH_MACHINE_HOURS"]
    assert h.measured["cavities"] == 4.0 and h.severity == "warn"


def test_a_smaller_led_narrows_the_clear_aperture_on_the_same_outline(traced):
    _, _, full = traced
    s, r = _scene(half=0.3)
    small = clear_aperture(s, "rxi", mfg.scale_from_source(r, "3 mm"), direction=(0, 1), within_deg=12)
    assert small.physical_radius_mm == pytest.approx(full.physical_radius_mm)
    assert small.radius_mm < full.radius_mm


def test_the_clear_aperture_refuses_what_it_cannot_trace(traced):
    s, r, _ = traced
    with pytest.raises(ManufacturingError, match="no object named"):
        clear_aperture(s, "lens", mfg.scale_from_source(r, "3 mm"))
    with pytest.raises(ManufacturingError, match="together"):
        clear_aperture(s, "rxi", mfg.scale_from_source(r, "3 mm"), direction=(0, 1))
    dark = Scene()
    dark.add_object(_rxi(dark))
    with pytest.raises(ManufacturingError, match="no path"):                  # no source in the scene
        clear_aperture(dark, "rxi", mfg.scale_from_source(r, "3 mm"))


def test_kohler_blends_against_the_tool():
    k = KohlerLens(Scene(), (-0.4, 2.0), (0.4, 2.0), (-0.5, -2.5), (0.5, -2.5), (0.0, 0.6), (0.0, -0.6),
                   blend_width=0.004, n=1.5, name="k")
    feats = mfg.rules.features(k, mfg.scale_from(k, source="2 mm"))
    assert [(f.kind, f.count) for f in feats] == [("kohler_blend", 12)]
    assert feats[0].width_mm == pytest.approx(0.010)
    m = mfg.Measures("geometry", "k", features=feats)
    r = dfm_check(m, rules=["MIN_FEATURE"])
    assert len(r.findings) == 1 and "10.0 µm" in r.findings[0].message
    wide = dfm_check(mfg.Measures("geometry", "k", features=mfg.rules.features(k, mfg.scale_from(k, source="8 mm"))),
                     rules=["MIN_FEATURE"])
    assert not wide.findings


# --- from numbers: the calculator's call ----------------------------------------------------

#: What the calculator flagged, and the cycle it gave, on its demonstration cases.
CALCULATOR = {"25 mm RXI, PMMA": (["FLANGE_TIR", "HIGH_WATER_ABS", "TWO_TRACE_PROFILOMETRY", "RXI_MIRROR_MASKING"],
                                  162.8),
              "50 mm RXI, COP": (["ELEVATED_CER", "FLANGE_TIR", "TWO_TRACE_PROFILOMETRY", "RXI_MIRROR_MASKING"],
                                 578.4),
              "15 mm RR, PMMA": (["THIN_EDGE_MARGINAL", "TWO_TRACE_PROFILOMETRY"], 29.5)}
OURS = {"25 mm RXI, PMMA": ["GATE_EDGE", "HIGH_WATER_ABS", "COOLING_WALL", "ASPECT_RATIO", "TWO_TRACE_PROFILOMETRY",
                            "RXI_MIRROR_MASKING"],
        "50 mm RXI, COP": ["GATE_EDGE", "WALL_RATIO", "COOLING_WALL", "ASPECT_RATIO", "TWO_TRACE_PROFILOMETRY"],
        "15 mm RR, PMMA": ["GATE_EDGE", "HIGH_WATER_ABS", "ASPECT_RATIO", "TWO_TRACE_PROFILOMETRY"]}


@pytest.mark.parametrize("case", list(DEMO_CASES))
def test_the_calculators_demonstration_cases(case):
    a = assess_from_numbers(**DEMO_CASES[case], n=100)
    assert a.source == "numbers" and a.dfm.source == "numbers"
    assert a.flags == OURS[case]
    assert "FLANGE_TIR" not in a.flags                     # a stray-light trace decides it, not the optic type
    _, cycle = CALCULATOR[case]
    if a.cycle is not None:                                # the calculator's cycle inside the band
        assert a.cycle.cycle.low <= cycle <= a.cycle.cycle.high
        assert a.cost_low.total <= a.band.p05 <= a.band.p95 <= a.cost_high.total
    else:                                                  # COP: no thermal data, no PMMA proxy
        assert case.endswith("COP") and any("no ThermalBlock" in n for n in a.notes)
    assert any("not used" in n for n in a.notes)           # the region: no source for regional factors
    for rid in ("EDGE_BREAK", "PLANAR_FACE", "UNDERCUT", "FLOW_RESTRICTION", "MIN_FEATURE"):
        assert rid in a.dfm.not_checked


def test_numbers_are_checked():
    with pytest.raises(ManufacturingError, match="optic_type"):
        assess_from_numbers("XX", 25, 7, 2, "pmma")
    with pytest.raises(ManufacturingError, match="thicker than the centre"):
        assess_from_numbers("RR", 25, 2, 7, "pmma")
    with pytest.raises(ManufacturingError, match="positive"):
        assess_from_numbers("RR", -25, 7, 2, "pmma")
    hot = assess_from_numbers("RR", 15, 2.5, 1.2, "pmma", T_mould_C=60.0, n=50)
    assert hot.material.thermal.mark == "override" and hot.cycle.cycle.sources["block override"]


# --- the report, the layer, the tools ------------------------------------------------------

def test_the_report_starts_with_the_scale(rxi_part):
    rep = mfg.manufacturability_report(*rxi_part, gate_at=GATE, n=100)
    text = rep.describe()
    assert text.startswith("scale:") and "WALL_RATIO" in text and "not checked: EDGE_BREAK" in text
    d = rep.as_dict()
    assert d["dfm"]["findings"][0]["severity"] == "crit"


def test_the_wall_layer(rxi_part):
    from ray_tracing_shapely.analysis.wall_layer import draw_wall_layer
    from ray_tracing_shapely.core.svg_renderer import SVGRenderer
    walls = mfg.wall_map(*rxi_part)
    cw = mfg.cooling_wall(*rxi_part)
    svg = SVGRenderer(width=400, height=200, viewbox=(-7, -2, 14, 6))
    draw_wall_layer(svg, walls, cw)
    out = svg.to_string()
    assert 'id="layer-walls"' in out and out.count("data-wall-mm") == len(walls.points)
    assert f'data-cooling-wall-mm="{cw.wall_mm:.4g}"' in out


def test_the_tools(traced):
    s, _, _ = traced
    agentic.attach(SceneEditor(s))
    try:
        out = t.manufacturability_report("rxi", "pmma", {"source": "3 mm"}, gate_at=list(GATE))
        assert out["status"] == "ok" and out["data"]["scale"].startswith("scale:")
        assert any(f["rule"] == "WALL_RATIO" for f in out["data"]["findings"])
        assert agentic._editor().walls is not None and 'id="layer-walls"' in agentic._editor().svg()
        assert "no element named 'lens'" in t.manufacturability_report("lens", "pmma", {"source": "3 mm"})["message"]
        assert "a design has no size" in t.manufacturability_report("rxi", "pmma", {})["message"]
        assert "no 'target'" in t.manufacturability_report("rxi", "pmma", {"target": "1 m"})["message"]
        bad = t.manufacturability_report("rxi", "pmma", {"source": "3 mm"}, thresholds={"EDGE_BREAK": 1.0})
        assert bad["status"] == "error" and "says where it comes from" in bad["message"]
    finally:
        agentic.detach()
    c = t.cooling_estimate(3.0, "PC")
    assert c["status"] == "ok" and c["data"]["cycle_s"][0] < c["data"]["cycle_s"][1]
    assert "no ThermalBlock" in t.cooling_estimate(3.0, "COP")["message"]
    assert t.cooling_estimate(-1, "PC")["status"] == "error"
    d = t.dfm_check("RXI", 25, 7, 2, "pmma")
    assert d["status"] == "ok" and d["data"]["source"] == "numbers" and d["data"]["flags"] == OURS["25 mm RXI, PMMA"]
    assert "Table 4.1 key" in t.dfm_check("RXI", 25, 7, 2, 3)["message"]


def test_the_three_tools_register_once(monkeypatch):
    from ray_tracing_shapely.analysis import tool_registry
    monkeypatch.setattr(tool_registry, "_REGISTRY", list(tool_registry._REGISTRY))
    monkeypatch.setattr(tool_registry, "_EXTERNAL_TOOLS", [])
    monkeypatch.delitem(sys.modules, "ray_tracing_shapely.analysis.mcp_server", raising=False)
    assert [fn.__name__ for fn, _, _ in t.TOOLS] == ["manufacturability_report", "cooling_estimate", "dfm_check"]
    assert t.register() is True and t.register() is False
    assert tool_registry.check_tool_lists() == []
