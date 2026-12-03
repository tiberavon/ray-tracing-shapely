"""
Python-specific module: test sms tools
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
The five SMS tools an agent designs and diagnoses with
===============================================================================
- the reflector for a constant lit area is the CPC (its height in closed
  form, met exactly), from samples as from null; a batwing is refused;
- the XX: its shadow, and placed in the attached scene with ``add``;
- an RR lens of the attached scene: its refractive disturbance, and its
  coupling report from its own apertures; a name not found lists the lenses;
- the irradiance lens: its étendue and uncontrolled centre, the same as the
  design's; the coupling report of its layout shapes;
- the tools register once, in agreement with the core's lists.
===============================================================================
"""

import math
import sys

import pytest

from ray_tracing_shapely.builder import SceneEditor, agentic, sms_tools as t
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.prisms.irradiance_lens import design_irradiance_lens
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens


def test_the_reflector_for_a_constant_lit_area_is_the_cpc_and_a_batwing_is_refused():
    th = 20.0
    height = (1 / math.sin(math.radians(th)) + 1) / (2 * math.tan(math.radians(th)))
    for intensity in (None, [[a, math.cos(math.radians(a))] for a in range(0, 21, 5)]):
        out = t.design_intensity_reflector(intensity, th, 2.0)
        assert out["status"] == "ok" and out["data"]["exact"]
        assert out["data"]["height"] == pytest.approx(height, rel=1e-5)
        assert len(out["data"]["left_arm"]) <= t.MAX_POINTS
    bad = t.design_intensity_reflector([[0, 1.0], [25, 3.0]], 25.0, 1.0)
    assert bad["status"] == "error" and "folds back" in bad["message"]
    assert t.design_intensity_reflector([[0, 1.0], [0, 2.0]], 20.0, 1.0)["status"] == "error"
    assert t.design_intensity_reflector(None, 95.0, 1.0)["status"] == "error"


def test_the_xx_its_shadow_and_placed_in_the_scene():
    agentic.attach(SceneEditor(Scene()))
    try:
        out = t.design_xx_concentrator([-0.5, 0.0], [0.5, 0.0], 5.0, [0.0, 3.0], add=True)
        assert out["status"] == "ok" and 0 < out["data"]["shadow"]["shaded_share"] < 1
        assert out["data"]["added_as"] and 2 <= len(out["data"]["primary"]) <= t.MAX_POINTS
        assert t.design_xx_concentrator([0.5, 0.0], [-0.5, 0.0], 5.0, [0.0, 3.0])["status"] == "error"
    finally:
        agentic.detach()


def test_an_rr_lens_of_the_scene_its_disturbance_and_its_coupling():
    s = Scene()
    s.add_object(RRLens(s, (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0), seed_n_angle_deg=303.3,
                        seed_x_angle_deg=42.7, name="lens"))
    agentic.attach(SceneEditor(s))
    try:
        out = t.refractive_disturbance("lens", samples=21)
        assert out["status"] == "ok" and out["data"]["max_flux_mismatch"] < 1e-12 and out["data"]["max_bend_deg"] > 1
        assert "RR lenses in the attached scene: lens" in t.refractive_disturbance("nope")["message"]
        out = t.coupling_report([[-1, 2], [1, 2]], [[-0.5, -2], [0.5, -2]], element="lens")
        assert out["status"] == "ok" and out["data"]["kind"] == "couples" and out["data"]["U1"] == pytest.approx(1.0)
        assert "not both" in t.coupling_report([[-1, 2], [1, 2]], [[-0.5, -2], [0.5, -2]])["message"]
    finally:
        agentic.detach()


def test_the_irradiance_lens_is_the_designs_and_its_layout_shapes():
    out = t.design_irradiance_lens(None, [[-0.25, 0], [0.25, 0]], [[-3, 6], [3, 6]], [-1, 0.5])
    lens = design_irradiance_lens(lambda x: 1.0, ((-0.25, 0.0), (0.25, 0.0)), ((-3.0, 6.0), (3.0, 6.0)), (-1.0, 0.5))
    assert out["status"] == "ok" and out["data"]["etendue"] == pytest.approx(lens.etendue, abs=1e-9)
    assert out["data"]["uncontrolled"] == pytest.approx(list(lens.uncontrolled), abs=1e-9)
    assert "more than the whole lens" in t.design_irradiance_lens(None, [[-0.5, 0], [0.5, 0]], [[-3, 6], [3, 6]],
                                                                   [-1, 0.5])["message"]
    out = t.coupling_report([[-0.25, 0], [0.25, 0]], [[-3, 6], [3, 6]], optic=[[-1, 0.5], [1, 0.5]])
    assert out["data"]["kind"] == "shapes" and out["data"]["tolerance"] == "second order"


def test_the_five_sms_tools_register_once(monkeypatch):
    from ray_tracing_shapely.analysis import tool_registry
    monkeypatch.setattr(tool_registry, "_REGISTRY", list(tool_registry._REGISTRY))
    monkeypatch.setattr(tool_registry, "_EXTERNAL_TOOLS", [])
    monkeypatch.delitem(sys.modules, "ray_tracing_shapely.analysis.mcp_server", raising=False)
    assert len(t.TOOLS) == 5
    assert t.register() is True and t.register() is False
    assert tool_registry.check_tool_lists() == []
