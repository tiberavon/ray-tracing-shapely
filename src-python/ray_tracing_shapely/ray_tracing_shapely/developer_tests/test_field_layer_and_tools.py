"""
Python-specific module: test field layer and tools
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
The field drawn and asked for: the field layer (KB6) and the six field tools
(KA2-KA9, the three places KA7)
===============================================================================
- J on a grid at once (vector_flux_grid) is vector_flux point by point, bit for
  bit, NaN where singular, for a strip, a CPC's design field and two facets,
  and with obstacles;
- the drawing of a CPC's design field: every element present with its id and
  value; a background cell's colour is the sequential scale at its sin; an
  arrow's value is J at its centre; a zone boundary sits between two
  different zones; the flow lines carry equal steps of etendue; a disturbance
  cell's colour is the residual scale at its ratio;
- register() adds the six tools to the three lists once, in agreement; the MCP
  server publishes them and they run through it;
- each tool on a real case: the etendue past an obstacle, J and its zone, a
  flow line along a CPC's arm, a CPC designed and placed, its disturbance
  near 1, Map C on an ideal CPC reading 1; errors are values naming where the
  names are, every argument checked.
===============================================================================
"""

import asyncio
import importlib
import json
import math
import re
import sys

import numpy as np
import pytest

from ray_tracing_shapely.analysis import measured_field as mf
from ray_tracing_shapely.analysis.field_layer import draw_field_layer
from ray_tracing_shapely.analysis.sculpt_layer import residual_color, sequential_color
from ray_tracing_shapely.analysis.vector_flux import (LambertianSegments, flow_lines_by_etendue, vector_flux,
                                                      vector_flux_grid)
from ray_tracing_shapely.builder import agentic
from ray_tracing_shapely.builder import field_tools as tools
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.svg_renderer import SVGRenderer
from ray_tracing_shapely.optical_elements.flowline import CPC

TH = 20.0


def _cpc_field():
    return LambertianSegments.from_dict(CPC(Scene(), 1.0, TH).design_field())


FIELDS = {
    "strip": lambda: LambertianSegments([[[-1, 0], [1, 0]]]),
    "cpc": _cpc_field,
    "facets": lambda: LambertianSegments([[[-1, 0], [0, 0.3]], [[0, 0.3], [1, 0]]]),
    "obstacle": lambda: LambertianSegments([[[-1, 0], [1, 0]]], obstacles=[[[-0.3, 2.0], [0.3, 2.0]]]),
}


@pytest.mark.parametrize("name", sorted(FIELDS))
def test_the_grid_is_the_point_by_point_field_to_the_last_bits(name):
    field = FIELDS[name]()
    X, Y = np.meshgrid(np.linspace(-3, 3, 31), np.linspace(-0.5, 6, 27))
    gx, gy = vector_flux_grid(field, X, Y)
    for idx in np.ndindex(X.shape):
        try:
            sx, sy = vector_flux(field, (float(X[idx]), float(Y[idx])))
        except Exception:  # noqa: BLE001 -- singular: the grid reads NaN
            assert math.isnan(gx[idx]) and math.isnan(gy[idx])
            continue
        # the same operations per point, batched; numpy's trig and the math module's may differ in the
        # last bit on another platform (bit for bit on the development machine, 1-2 ulp on CI)
        assert gx[idx] == pytest.approx(sx, rel=1e-14, abs=1e-15) and gy[idx] == pytest.approx(sy, rel=1e-14, abs=1e-15)


def _attrs(svg, cls):
    return [dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(0)))
            for m in re.finditer(rf'<(?:rect|line|polyline|g)\b[^>]*class="{cls}"[^>]*>', svg)]


@pytest.fixture(scope="module")
def drawing():
    field = _cpc_field()
    renderer = SVGRenderer(width=500, height=600, viewbox=(-2.5, -0.5, 5.0, 6.5))
    cut = flow_lines_by_etendue(field, ((-1.4, 5.3), (1.4, 5.3)), 6, step=0.05, max_length=7.0,
                                box=(-2.5, -0.5, 2.5, 6.0))
    grid = mf.Grid(-1.0, 1.0, 1.0, 3.0, 4, 4)
    ratio = np.array([[0.2, 1.0, 3.0, 12.0], [0.5, np.nan, 0.9, 1.1], [2.0, 2.0, 2.0, 2.0], [0.0, 0.1, 0.2, 0.3]])
    disturbance = mf.Disturbance(15, 0.0, 0.0, 1.0, (0.0, 0.0, 12.0), 1.0, 0.0, grid, ratio)
    counts = draw_field_layer(renderer, field, (-2.5, 0.01, 2.5, 6.0), cells=(24, 16), arrows=(8, 6), lines=cut,
                              disturbance=disturbance)
    return field, cut, counts, renderer.to_string()


def test_every_element_is_drawn_with_its_id_and_value(drawing):
    field, cut, counts, svg = drawing
    assert counts == {"background": 384, "arrows": 48, "zones": counts["zones"], "lines": 7, "disturbance": 15}
    assert counts["zones"] > 10
    back = _attrs(svg, "field-half-angle")
    assert len(back) == 384
    for a in back:
        assert a["fill"] == sequential_color(min(float(a["data-sin"]), 1.0))
    for a in _attrs(svg, "field-arrow"):
        assert float(a["data-magnitude"]) == pytest.approx(math.hypot(float(a["data-jx"]), float(a["data-jy"])),
                                                           rel=1e-5)
    zones = _attrs(svg, "field-zone-boundary")
    assert zones and all(z["data-zones"].split("|")[0] != z["data-zones"].split("|")[1] for z in zones)
    lines = _attrs(svg, "field-line")
    steps = np.diff([float(a["data-etendue"]) for a in lines])
    assert [a["data-line"] for a in lines] == [str(k) for k in range(7)]
    assert np.allclose(steps, steps[0], rtol=1e-4)    # equal etendue between neighbours (written to 6 digits)
    cells = _attrs(svg, "field-disturbance")
    assert all(a["fill"] == residual_color(float(a["data-ratio"])) for a in cells)


def test_an_arrow_shows_j_at_its_centre(drawing):
    field = drawing[0]
    renderer = SVGRenderer(width=200, height=200, viewbox=(-1.0, 0.5, 2.0, 2.0))
    draw_field_layer(renderer, field, (-1.0, 0.5, 1.0, 2.5), cells=(2, 2), background=False, zones=False,
                     arrows=(2, 2))
    arrows = _attrs(renderer.to_string(), "field-arrow")
    centres = [(-0.5, 1.0), (0.5, 1.0), (-0.5, 2.0), (0.5, 2.0)]
    for a, c in zip(arrows, centres):
        jx, jy = vector_flux(field, c)
        assert float(a["data-jx"]) == pytest.approx(jx, rel=1e-5) and float(a["data-jy"]) == pytest.approx(jy, rel=1e-5)


def _ok(out):
    json.dumps(out)                                                       # KA3
    assert out["status"] == "ok", out.get("message")
    return out["data"]


def _err(out, *words):
    json.dumps(out)
    assert out["status"] == "error"
    for w in words:
        assert w in out["message"], out["message"]


def test_register_adds_the_field_tools_once_in_agreement(monkeypatch):
    from ray_tracing_shapely.analysis import tool_registry
    monkeypatch.setattr(tool_registry, "_REGISTRY", list(tool_registry._REGISTRY))
    monkeypatch.setattr(tool_registry, "_EXTERNAL_TOOLS", [])
    monkeypatch.delitem(sys.modules, "ray_tracing_shapely.analysis.mcp_server", raising=False)
    assert tools.register() is True and tools.register() is False
    names = {fn.__name__ for fn, _, _ in tools.TOOLS}
    assert names == {"etendue_between", "vector_flux_at", "trace_field_line", "design_flowline_mirrors",
                     "mirror_disturbance", "etendue_dilution", "etendue_margin", "axis_flux",
                     "irradiance_sensitivity", "tolerance_sweep"}
    assert names <= {t["name"] for t in tool_registry.get_agentic_tools()}
    assert names <= {fn.__name__ for fn in tool_registry.get_exposed_tools()}
    assert tool_registry.check_tool_lists() == []
    assert not any(n.startswith("flow_") for n in names)                  # flow_ is the workflow tools'


@pytest.mark.skipif(importlib.util.find_spec("mcp") is None, reason="mcp not installed (the agentic extra)")
def test_the_mcp_server_publishes_the_tools_and_they_run_through_it(monkeypatch):
    from ray_tracing_shapely import analysis
    from ray_tracing_shapely.analysis import tool_registry
    monkeypatch.setattr(tool_registry, "_REGISTRY", list(tool_registry._REGISTRY))
    monkeypatch.setattr(tool_registry, "_EXTERNAL_TOOLS", [])
    name = "ray_tracing_shapely.analysis.mcp_server"
    prior_module, prior_attr = sys.modules.pop(name, None), analysis.__dict__.pop("mcp_server", None)
    try:
        assert tools.register()
        server = importlib.import_module(name)
        published = {t.name for t in asyncio.run(server.mcp.list_tools())}
        assert {fn.__name__ for fn, _, _ in tools.TOOLS} <= published
        out = asyncio.run(server.mcp.call_tool("etendue_between", {"source": [[-1, 0], [1, 0]],
                                                                   "target": [[-1, 4], [1, 4]]}))
        content = out[0] if isinstance(out, tuple) else out
        assert _ok(json.loads(content[0].text))["U"] == pytest.approx(2 * math.sqrt(20) - 8)
    finally:
        sys.modules.pop(name, None)
        analysis.__dict__.pop("mcp_server", None)
        if prior_module is not None:
            sys.modules[name] = prior_module
        if prior_attr is not None:
            analysis.mcp_server = prior_attr


def test_the_tools_on_real_cases():
    out = _ok(tools.etendue_between([[-1, 0], [1, 0]], [[-1, 4], [1, 4]], obstacles=[[[-0.3, 2], [0.3, 2]]]))
    assert out["U"] == pytest.approx(0.475848040, abs=1e-8) and out["windows"]
    assert out["share_of_source"] == pytest.approx(out["U"] / 4)
    pts = _ok(tools.vector_flux_at([[0, 1], [-1, 0]], field={"segments": [[[-1, 0], [1, 0]]]}))["points"]
    assert pts[0]["sin_half_angle"] == pytest.approx(math.sin(math.pi / 4)) and pts[0]["zone"] == ["S0.A", "S0.B"]
    assert "singular" in pts[1]["error"]

    agentic.attach(Scene())
    try:
        cpc = _ok(tools.design_flowline_mirrors("CPC", receiver_width=1.0, half_angle_deg=TH, add=True))
        name = cpc["added_as"]
        assert cpc["concentration"] == pytest.approx(1 / math.sin(math.radians(TH)), rel=1e-6)     # given to 6 digits
        assert name in agentic._editor().scene.objs[0].name or any(o.name == name for o in agentic._editor().scene.objs)
        corner = cpc["aperture"][1]
        line = _ok(tools.trace_field_line([corner[0] - 1e-6, corner[1]], element=name, step=0.01, max_length=7,
                                          direction="backward", max_points=50))
        assert len(line["points"]) == 50 and line["truncated"]
        coarse = _ok(tools.mirror_disturbance(name, density=1))          # the form; the numbers need density
        assert coarse["element"] == name and coarse["density"] == 1
        assert {"rms", "noise_rms", "ratio", "worst", "relative", "cells"} <= set(coarse)

        _err(tools.vector_flux_at([[0, 1]], element="nope"), "no element named 'nope'", name)
        _err(tools.vector_flux_at([[0, 1]]), "either field")
        _err(tools.design_flowline_mirrors("CPC", receiver_width=1.0), "needs half_angle_deg")
        _err(tools.design_flowline_mirrors("Horn"), "kind is one of")
        _err(tools.trace_field_line([0, 1], element=name, direction="sideways"), "direction")
        _err(tools.mirror_disturbance(name, density=100), "density is 1 to 40")
        _err(tools.etendue_between([[0, 0]], [[0, 1], [1, 1]]), "segment")
        _err(tools.vector_flux_at([[0, 1]] * 201, element=name), "at most 200")
    finally:
        agentic.detach()


@pytest.mark.validation
def test_the_tools_measure_a_cpc():
    """The flow line from the aperture's corner runs down the arm to the receiver's edge; the mirror disturbs the
    field little."""
    agentic.attach(Scene())
    try:
        cpc = _ok(tools.design_flowline_mirrors("CPC", receiver_width=1.0, half_angle_deg=TH, add=True))
        name = cpc["added_as"]
        corner = cpc["aperture"][1]
        line = _ok(tools.trace_field_line([corner[0] - 1e-6, corner[1]], element=name, step=0.01, max_length=7,
                                          direction="backward", max_points=50))
        assert math.dist(line["points"][-1], cpc["receiver"][1]) < 0.05
        dist = _ok(tools.mirror_disturbance(name))
        assert dist["ratio"] < 1.5 and dist["relative"] < 0.03
    finally:
        agentic.detach()


def test_map_c_through_the_tool_has_its_tubes_and_refusals():
    from ray_tracing_shapely.developer_tests.test_dilution import cpc_scene
    scene, _ = cpc_scene(1.0)
    agentic.attach(scene)
    try:
        out = _ok(tools.etendue_dilution(receiver="exit", tubes=2))
        assert len(out["sources"]) == 1 and len(out["tubes"]) == 2
        _err(tools.etendue_dilution(receiver="ghost"), "detectors in the scene: exit")
    finally:
        agentic.detach()


@pytest.mark.validation
def test_map_c_through_the_tool():
    from ray_tracing_shapely.developer_tests.test_dilution import cpc_scene
    scene, _ = cpc_scene(1.0)
    agentic.attach(scene)
    try:
        out = _ok(tools.etendue_dilution(receiver="exit"))
        (src,) = out["sources"]
        assert src["window_dilution"] == pytest.approx(1.0, abs=0.01)
        assert len(out["tubes"]) == 8 and all(t["outside_share"] == 0.0 for t in out["tubes"])
        _err(tools.etendue_dilution(receiver="ghost"), "detectors in the scene: exit")
    finally:
        agentic.detach()
