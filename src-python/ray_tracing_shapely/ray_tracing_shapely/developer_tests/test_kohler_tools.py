"""
Python-specific module: test kohler tools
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
The three Köhler tools an agent designs and measures with
===============================================================================
- the designed lens is Example 12.1's (six channels, 0.4498 of the emitter),
  and placed in the scene it is the same lens;
- its channels traced: crosstalk about 0.1, nearly all the kept light on the
  receiver; any Köhler element is read, an unknown name lists them;
- the pattern's shape as the source moves: the answer's form, the scene left as
  it was, the refusals;
- two dies imaged apart are told apart, each lit alone;
- bad arguments come back as errors naming what is wrong; the tools register
  once and the three lists agree.
===============================================================================
"""

import json
import sys

import pytest

from ray_tracing_shapely.builder import SceneEditor, agentic, kohler_tools as t
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.glass.ideal_lens import IdealLens
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerChannelledLens, KohlerLens
from ray_tracing_shapely.optical_elements.prisms.kohler_mirrors import KohlerXX
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

E = [[-0.4, 2.0], [0.4, 2.0]]                      # Example 12.1 (Chaves section 12.8)
R = [[-0.5, -2.5], [0.5, -2.5]]
F1, F2, G1, G2 = (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0)     # Example 9.1's RR lens


def _beam(scene, a, b):
    return Beam(scene, {"p1": {"x": a[0], "y": a[1]}, "p2": {"x": b[0], "y": b[1]}, "brightness": 1.0,
                        "lambert": True, "emisAngle": 179.9, "random": True})


@pytest.fixture
def attached():
    def attach(scene):
        return agentic.attach(SceneEditor(scene, quick_max_rays=0))
    yield attach
    agentic.detach()


def test_the_designed_lens_is_example_12_1s_and_placed_it_is_the_same(attached):
    out = t.design_kohler_lens(E, R, [0, 0.6], [0, -0.6], blend_width=0.004, partial_reflect=False)
    assert out["status"] == "ok"
    d = out["data"]
    json.dumps(out)
    assert d["stopped"] == "min_share" and d["channels_total"] == 6 and not d["channels_truncated"]
    assert d["share_of_emitter"] == pytest.approx(0.4498, abs=1e-4)
    assert all(c["residual"] < 1e-11 and abs(c["u1"] - c["u3"]) < 1e-9 for c in d["channels"])
    assert "top" not in d["channels"][0] and d["validity_3d"]["extrude"].startswith("exact")
    s = Scene()
    attached(s)
    out = t.design_kohler_lens(E, R, [0, 0.6], [0, -0.6], blend_width=0.004, partial_reflect=False, add=True)
    lens = agentic._editor().scene.objs[0]
    assert isinstance(lens, KohlerLens) and out["data"]["added_as"] == lens.name
    assert lens.etendue == pytest.approx(d["etendue"], abs=1e-9)
    assert "warning" in t.design_kohler_lens(E, R, [0, 0.6], [0, -0.6], blend_width=0.0)["data"]


def test_bad_arguments_come_back_as_errors():
    for kw, says in (({"blend_width": -1.0}, "blend_width"), ({"min_share": 1.5}, "min_share"),
                     ({"max_channels": 0}, "max_channels"), ({"add": "yes"}, "add is true or false")):
        out = t.design_kohler_lens(E, R, [0, 0.6], [0, -0.6], **kw)
        assert out["status"] == "error" and says in out["message"]
    assert "is a point [x, y]" in t.design_kohler_lens([1, 2], R, [0, 0.6], [0, -0.6])["message"]
    assert "no scene attached" in t.kohler_report("k")["message"]
    assert "moves is 1 to" in t.pattern_stability([[0.5, -2.5], [-0.5, -2.5]], [])["message"]


@pytest.mark.validation
def test_any_kohler_element_is_read_and_a_lens_traced(attached):
    s = Scene()
    s.ray_density = 4.0
    s.add_object(KohlerLens(s, *map(tuple, E), *map(tuple, R), (0.0, 0.6), (0.0, -0.6), blend_width=0.004,
                            name="k", partial_reflect=False))
    s.add_object(KohlerXX(s, (29.5, 0.0), (30.5, 0.0), 5.0, (30.0, 3.0), name="kxx"))
    s.add_object(_beam(s, *E))
    attached(s)
    out = t.kohler_report("k", measured=True)
    assert out["status"] == "ok", out
    json.dumps(out)
    tr = out["data"]["traced"]
    assert tr["channels_total"] == 12 and 0.03 < tr["crosstalk"] < 0.15 and tr["kept_on_receiver"] > 0.9
    for row in tr["channels"]:
        assert row["traced_share"] == pytest.approx(row["etendue_share"], abs=0.02)        # 0.011 at most, seed 1
    xx = t.kohler_report("kxx")
    assert xx["status"] == "ok" and xx["data"]["kind"] == "KohlerXX"
    json.dumps(xx)
    assert "pattern_stability" in t.kohler_report("kxx", measured=True)["message"]
    assert "k (KohlerLens), kxx (KohlerXX)" in t.kohler_report("nope")["message"]


def _small_source_scene(channels):
    s = Scene()
    s.ray_density = 2.0
    rr = RRLens(Scene() if channels else s, F1, F2, G1, G2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7,
                name="rr")
    s.add_object(KohlerChannelledLens(s, rr, F1, F2, G1, G2, blend_width=0.004, name="k") if channels else rr)
    s.add_object(_beam(s, (-0.125, 2.0), (0.125, 2.0)))
    return s


@pytest.mark.validation
def test_the_dies_of_a_scene_are_told_apart(attached):
    """C-KOH-09 asked through the tool: two dies imaged apart by the ideal lens, and the tool's refusals."""
    s = Scene()
    s.ray_density = 3.0
    for name, x in (("red", 0.25), ("blue", -0.25)):
        die = _beam(s, (x + 0.1, 0.0), (x - 0.1, 0.0))
        die.name = name
        s.add_object(die)
    s.add_object(IdealLens(s, {"p1": {"x": -2.0, "y": 6.0}, "p2": {"x": 2.0, "y": 6.0}, "focalLength": 3.0}))
    attached(s)
    out = t.die_mixing([[-1.0, 12.0], [1.0, 12.0]], bins=10, seeds=[1, 2])
    assert out["status"] == "ok", out
    json.dumps(out)
    d = out["data"]
    assert [r["die"] for r in d["dies"]] == ["red", "blue"] and d["mixing"]["rms"] > 2.5
    assert all(0.0 < r["share_on_receiver"] < 1.0 for r in d["dies"])
    assert len(s.objs) == 3
    assert "sources in the attached scene: red, blue" in t.die_mixing([[-1, 12], [1, 12]], dies=["red"])["message"]
    assert "no source named green" in t.die_mixing([[-1, 12], [1, 12]], dies=["red", "green"])["message"]


def test_the_tools_on_coarse_traces_and_their_refusals(attached):
    """The form of the two tools' answers on coarse traces (their shares and mixing are the validation tests')."""
    s = Scene()
    s.ray_density = 0.5
    s.add_object(KohlerLens(s, *map(tuple, E), *map(tuple, R), (0.0, 0.6), (0.0, -0.6), blend_width=0.004,
                            name="k", partial_reflect=False))
    s.add_object(KohlerXX(s, (29.5, 0.0), (30.5, 0.0), 5.0, (30.0, 3.0), name="kxx"))
    s.add_object(_beam(s, *E))
    attached(s)
    out = t.kohler_report("k", measured=True)
    assert out["status"] == "ok", out
    tr = json.loads(json.dumps(out))["data"]["traced"]
    assert tr["channels_total"] == 12 and len(tr["channels"]) == 12
    xx = t.kohler_report("kxx")
    assert xx["status"] == "ok" and xx["data"]["kind"] == "KohlerXX"
    assert "pattern_stability" in t.kohler_report("kxx", measured=True)["message"]
    assert "k (KohlerLens), kxx (KohlerXX)" in t.kohler_report("nope")["message"]
    s = Scene()
    s.ray_density = 0.5
    for name, x in (("red", 0.25), ("blue", -0.25)):
        die = _beam(s, (x + 0.1, 0.0), (x - 0.1, 0.0))
        die.name = name
        s.add_object(die)
    s.add_object(IdealLens(s, {"p1": {"x": -2.0, "y": 6.0}, "p2": {"x": 2.0, "y": 6.0}, "focalLength": 3.0}))
    attached(s)
    out = t.die_mixing([[-1.0, 12.0], [1.0, 12.0]], bins=4, seeds=[1, 2])
    assert out["status"] == "ok", out
    d = json.loads(json.dumps(out))["data"]
    assert [r["die"] for r in d["dies"]] == ["red", "blue"] and "rms" in d["mixing"] and len(s.objs) == 3
    assert "sources in the attached scene: red, blue" in t.die_mixing([[-1, 12], [1, 12]], dies=["red"])["message"]
    assert "no source named green" in t.die_mixing([[-1, 12], [1, 12]], dies=["red", "green"])["message"]


def test_the_four_kohler_tools_register_once(monkeypatch):
    from ray_tracing_shapely.analysis import tool_registry
    monkeypatch.setattr(tool_registry, "_REGISTRY", list(tool_registry._REGISTRY))
    monkeypatch.setattr(tool_registry, "_EXTERNAL_TOOLS", [])
    monkeypatch.delitem(sys.modules, "ray_tracing_shapely.analysis.mcp_server", raising=False)
    assert len(t.TOOLS) == 4
    assert t.register() is True and t.register() is False
    assert tool_registry.check_tool_lists() == []


def test_pattern_stability_answers_and_refuses(attached):
    """The tool's answer, on a coarse trace; what the pattern does is in test_kohler_view.py."""
    scene = _small_source_scene(False)
    scene.ray_density = 0.5
    attached(scene)
    out = t.pattern_stability([list(G2), list(G1)], [{"dx": 0.3}], bins=4, seeds=[1, 2])
    assert out["status"] == "ok", out
    json.dumps(out)
    d = out["data"]
    assert isinstance(d["keeps_shape"], bool) and d["shape_metric"]["rms"] > 0.0
    assert [m["move"]["dx"] for m in d["moves"]] == [0.3] and d["moves"][0]["power_ratio"] > 0.0
    assert agentic._editor().scene.objs[1].p1["x"] == pytest.approx(-0.125)       # the scene itself not moved
    two = _small_source_scene(False)
    two.add_object(_beam(two, (-0.1, 2.0), (0.1, 2.0)))
    attached(two)
    assert "name one with source" in t.pattern_stability([list(G2), list(G1)], [{"dx": 0.1}])["message"]
    assert "no source named" in t.pattern_stability([list(G2), list(G1)], [{"dx": 0.1}], source="x")["message"]
    assert "move 0 is" in t.pattern_stability([list(G2), list(G1)], [{"dz": 0.1}], source="x")["message"]
