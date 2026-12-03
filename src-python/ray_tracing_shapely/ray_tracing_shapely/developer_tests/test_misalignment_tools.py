"""
Python-specific module: test misalignment tools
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
The misalignment tools an agent calls, and the axis flux drawn
===============================================================================
- etendue_between with a motion: the sensitivity, stationary for a decenter
  of a symmetric layout; refused with obstacles;
- etendue_margin: zero and first order when matched, positive and second
  order with margin;
- axis_flux: analytic for a field, measured on the attached scene, refused
  without an axis;
- irradiance_sensitivity: the pattern's rates; tolerance_sweep: rows and a
  chart written; errors are values;
- the ten field tools register once; the axis layer draws the flux bar.
===============================================================================
"""

import sys

import pytest

from ray_tracing_shapely.analysis.axis_layer import draw_axis_layer
from ray_tracing_shapely.builder import SceneEditor
from ray_tracing_shapely.builder import agentic, field_tools as ft
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.core.svg_renderer import SVGRenderer
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.flowline import CPC

STRIP = {"segments": [[[-0.5, 0.0], [0.5, 0.0]]]}


def test_etendue_between_gives_its_sensitivity_to_a_motion():
    out = ft.etendue_between([[-0.5, 0.0], [0.5, 0.0]], [[-2.0, 5.0], [2.0, 5.0]], motion={"of": "source", "translate": [1, 0]})
    assert out["status"] == "ok"
    s = out["data"]["sensitivity"]
    assert s["dU"] == 0.0 and s["order"] == 2 and s["d2U"] / 2 == pytest.approx(-0.0326, abs=5e-5)
    bad = ft.etendue_between([[-0.5, 0.0], [0.5, 0.0]], [[-2.0, 5.0], [2.0, 5.0]], obstacles=[[[0, 2], [0.1, 2]]],
                             motion={"of": "source", "translate": [1, 0]})
    assert bad["status"] == "error" and "obstacles" in bad["message"]
    assert ft.etendue_between([[-0.5, 0.0], [0.5, 0.0]], [[-2.0, 5.0], [2.0, 5.0]], motion={"of": "lens"})["status"] == "error"


def test_etendue_margin_says_the_tolerance_class():
    matched = ft.etendue_margin(2.9238, 2.9238, 20.0, 20.0)["data"]
    assert matched["margin_2d"] == pytest.approx(0.0, abs=1e-12) and matched["tolerance_2d"] == "first order"
    wide = ft.etendue_margin(1.0, 1.2)["data"]
    assert wide["margin_2d"] == pytest.approx(0.2) and wide["tolerance_2d"] == "second order"
    assert ft.etendue_margin(-1.0, 1.0)["status"] == "error"


def _scene():
    s = Scene()
    s.ray_density = 2.0
    c = CPC(s, 1.0, 20.0, name="cpc")
    s.add_object(c)
    for m in c.mirrors:
        s.add_object(m)
    b = Beam(s, {"p1": {"x": 0.5, "y": 1e-6}, "p2": {"x": -0.5, "y": 1e-6}, "brightness": 1.0, "lambert": True,
                 "emisAngle": 179.9, "random": True})
    b.name = "die"
    s.add_object(b)
    return s, c


def test_axis_flux_irradiance_and_sweep_tools(tmp_path):
    s, c = _scene()
    agentic.attach(SceneEditor(s))
    try:
        out = ft.axis_flux(0.05, 3.0, axis={"point": [0.02, 0], "direction": [0, 1]}, field=STRIP)
        assert out["status"] == "ok" and out["data"]["flux"] > 0                  # the source is left of the axis
        assert "set_symmetry_axis" in ft.axis_flux(0.05, 3.0)["message"]          # no scene axis yet
        agentic.set_symmetry_axis("axis", [0, 0], [0, 1])
        agentic.attach_to_axis("cpc")
        out = ft.axis_flux(0.05, 2.0, measured=True)
        assert out["status"] == "ok" and abs(out["data"]["flux"]) <= 3 * out["data"]["noise"] + 1e-3
        assert ft.axis_flux(0.05, 2.0, measured=True, field=STRIP)["status"] == "error"
        out = ft.irradiance_sensitivity([[-1.5, 1.0], [1.5, 1.0]], {"of": "source", "translate": [1, 0]}, field=STRIP)
        from ray_tracing_shapely.analysis.etendue import Motion
        from ray_tracing_shapely.analysis.misalignment import irradiance_sensitivity
        from ray_tracing_shapely.analysis.vector_flux import LambertianSegments
        direct = irradiance_sensitivity(LambertianSegments.from_dict(STRIP), [[-1.5, 1.0], [1.5, 1.0]],
                                        Motion("source", translate=(1.0, 0.0)), points=41)
        assert out["status"] == "ok" and out["data"]["dcentroid"] == pytest.approx(direct.dcentroid, rel=1e-12)
        assert 0 < out["data"]["dcentroid"] < 1                    # the pattern follows, less than the source
        assert ft.irradiance_sensitivity([[-1.5, 1.0], [1.5, 1.0]], {"of": "target"}, field=STRIP)["status"] == "error"
        D, C = c.aperture
        rec = [[D[0] - 0.3, D[1] + 1e-3], [C[0] + 0.3, C[1] + 1e-3]]
        out = ft.tolerance_sweep("cpc", [0.0, 0.05], rec, svg_path=str(tmp_path / "sweep.svg"))
        assert out["status"] == "ok" and len(out["data"]["rows"]) == 2
        assert (tmp_path / "sweep.svg").read_text().count("sweep-power-point") == 2
        assert ft.tolerance_sweep("cpc", list(range(30)), rec)["status"] == "error"
        assert ft.tolerance_sweep("nope", [0.0], rec)["status"] == "error"
    finally:
        agentic.detach()


def test_the_ten_field_tools_register_once(monkeypatch):
    from ray_tracing_shapely.analysis import tool_registry
    monkeypatch.setattr(tool_registry, "_REGISTRY", list(tool_registry._REGISTRY))
    monkeypatch.setattr(tool_registry, "_EXTERNAL_TOOLS", [])
    monkeypatch.delitem(sys.modules, "ray_tracing_shapely.analysis.mcp_server", raising=False)
    assert len(ft.TOOLS) == 10
    assert ft.register() is True and ft.register() is False
    assert tool_registry.check_tool_lists() == []


def test_the_axis_layer_draws_the_flux_bar_on_the_side_that_gains():
    s = Scene()
    sym.add_axis(s)
    r = SVGRenderer(width=400, height=400, viewbox=(-5, -5, 10, 10))
    draw_axis_layer(r, s, flux={"axis": {"value": -0.02, "start": 0.0, "end": 2.0}, "nope": {"value": 1, "start": 0, "end": 1}})
    svg = r.to_string()
    assert 'class="axis-flux"' in svg and 'data-flux="-0.02"' in svg and "-0.02" in svg
    assert svg.count('class="axis-flux"') == 1
