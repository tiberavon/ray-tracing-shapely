"""
Python-specific module: test block economics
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
The economics blocks: a design to its tolerances and its cost
===============================================================================
- Each block run from JSON gives its library function's numbers, exactly.
- The detector's front is the receiver: the same one drawn either way round,
  with its front on the same side, gives the same answer.
- What they refuse, with the reason: a name not in the scene, an object that
  is no detector, half an axis, no way to make the section a solid, two ways,
  an index not the material's, a price with no source, no specification; a
  detector's reading for a delivered power, nothing delivered, counts that do
  not match; a file that is no tally, an empty one.
- The values read back from their JSON; the wires; a kept value's summary; a
  graph's estimate for the tolerances.
===============================================================================
"""

import json

import numpy as np
import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.analysis import far_field as ff  # noqa: E402
from ray_tracing_shapely.analysis import scene_file as sf  # noqa: E402
from ray_tracing_shapely.analysis.common_setups import Delivered  # noqa: E402
from ray_tracing_shapely.analysis.design_economics import design_economics  # noqa: E402
from ray_tracing_shapely.analysis.tolerance_mc import Spec  # noqa: E402
from ray_tracing_shapely.analysis.tolerance_mc import tolerance_sensitivity as by_hand_sensitivity  # noqa: E402
from ray_tracing_shapely.blocks import BlockTypeError, agentic, run_block, wire_accepts  # noqa: E402
from ray_tracing_shapely.blocks import get_block, types as T  # noqa: E402
from ray_tracing_shapely.optical_elements import generators as gn  # noqa: E402
from ray_tracing_shapely.optical_elements import manufacturing as mfg  # noqa: E402

N = mfg.material("PMMA").n_d
AXIS = {"axis_point": [0, 0], "axis_direction": [1, 0]}
DELIVERED = {"power_w": 0.5, "sigma_w": 0.01, "of_w": 1.0, "rays_in": 500, "rays": 1000, "where": "the target"}


def _scene(**detector):
    """A PMMA singlet, 20 mm wide, a narrow beam through it, and a detector behind."""
    det = {"p1": [30, 10], "p2": [30, -10], "name": "det", **detector}
    entries = [run_block("SingletLens", {"radius_front": "40 mm", "radius_back": "-40 mm", "thickness": "6 mm",
                                         "semi_diameter": "10 mm", "n": N, "name": "lens"})["entry"],
               run_block("Beam", {"p1": [-10, -6], "p2": [-10, 6], "name": "light"})["entry"],
               run_block("Detector", det)["entry"]]
    return run_block("assemble", {"entries": entries, "settings": {"ray_mode_density": 0.5}})["scene"]


SENSITIVITY = {"element": "lens", "detector": "det", "tolerance_set": "plastic_commercial", "min_power": 0.9,
               "max_shape": 0.5, **AXIS}


@pytest.fixture(scope="module")
def scene():
    return _scene(p1=[30, -10], p2=[30, 10])


@pytest.fixture(scope="module")
def report(scene):
    return run_block("tolerance_sensitivity", {"scene": scene, **SENSITIVITY})


@pytest.fixture(scope="module")
def estimate(scene):
    return run_block("part_estimate", {"scene": scene, "element": "lens", "material": "PMMA", "volume": 100000,
                                       **AXIS})["estimate"]


# --- each block is its function ------------------------------------------------------------

def test_tolerances_are_the_function_s(scene, report):
    bare = sf.scene_from_dict(scene)
    bare.remove_object(bare.get_object_by_name("det"))
    out = by_hand_sensitivity(bare, "lens", [[30, 10], [30, -10]], "plastic_commercial", 1.0, spec=Spec(0.9, 0.5),
                              axis=((0.0, 0.0), (1.0, 0.0)), max_rays=100_000)
    assert report["report"]["rows"] == json.loads(json.dumps(out.as_dict()["rows"]))
    worst = max([*out.rows, *out.springing], key=lambda r: r.used)
    assert report["worst"] == worst.used and report["worst_tolerance"] == worst.axis.label
    assert report["passed"] is (worst.used <= 1.0)


def test_the_detector_s_front_is_the_receiver_whichever_way_it_is_drawn(report):
    other = _scene(p1=[30, 10], p2=[30, -10], twoSided=False, absorbingSide=-1)
    again = run_block("tolerance_sensitivity", {"scene": other, **SENSITIVITY})
    assert again["worst"] == pytest.approx(report["worst"], rel=1e-9)
    behind = _scene(p1=[30, 10], p2=[30, -10], twoSided=False)
    with pytest.raises(BlockTypeError, match="no light crosses the receiver"):
        run_block("tolerance_sensitivity", {"scene": behind, **SENSITIVITY})


def test_an_estimate_is_the_function_s(scene, estimate):
    part = mfg.MoldedPart(sf.scene_from_dict(scene).get_object_by_name("lens"), "PMMA")
    out = mfg.estimate_part(part, mfg.PhysicalScale.from_lengths("scene unit", "1 mm", 1.0), volume=100_000,
                            generator=gn.Revolve((0.0, 0.0), (1.0, 0.0)))
    assert estimate["band"] == json.loads(json.dumps(out.band.as_dict()))
    assert estimate["weight_g"] == out.weight_g and estimate["wall"]["wall_mm"] == out.wall.wall_mm
    assert (estimate["part"], estimate["material"]) == ("lens", "PMMA")


def test_the_scene_s_axis_is_the_element_s_if_it_has_none(estimate):
    axis = run_block("axis", {"point": [0, 0], "direction": [1, 0]})["axis"]
    live = run_block("assemble", {"entries": _scene()["objects"], "axes": [axis]})["scene"]
    out = run_block("part_estimate", {"scene": live, "element": "lens", "material": "PMMA",
                                      "volume": 100000})["estimate"]
    assert out["band"] == estimate["band"]


def test_a_drawn_out_part_weighs_its_length(scene):
    def weight(mm):
        return run_block("part_estimate", {"scene": scene, "element": "lens", "material": "PMMA",
                                           "extrude_length": f"{mm} mm"})["estimate"]["weight_g"]
    assert weight(40) == pytest.approx(2 * weight(20))


def test_a_price_given_takes_the_place_of_the_library_s(scene, estimate):
    out = run_block("part_estimate", {"scene": scene, "element": "lens", "material": "PMMA", **AXIS, "volume": 100000,
                                       "price": 9.0, "price_source": "a quote"})["estimate"]
    assert estimate["price"]["value"] == 5.0 and out["price"]["value"] == 9.0
    assert out["band"]["median"] > estimate["band"]["median"]


def test_a_cost_of_light_is_the_function_s(scene, estimate):
    out = run_block("cost_of_light", {"name": "module", "parts": [estimate, estimate], "counts": [1, 3],
                                      "delivered": DELIVERED, "assembly_eur": 0.2, "bought_eur": 1.5})["cost"]
    est = mfg.estimate_part(mfg.MoldedPart(sf.scene_from_dict(scene).get_object_by_name("lens"), "PMMA"),
                            mfg.PhysicalScale.from_lengths("scene unit", "1 mm", 1.0), volume=100_000,
                            generator=gn.Revolve((0.0, 0.0), (1.0, 0.0)))
    hand = design_economics("module", [("lens", est, 1), ("lens", est, 3)], Delivered(**DELIVERED), assembly_eur=0.2,
                            bought_eur=1.5)
    assert out["cost"] == hand.cost and out["per_w"] == hand.per_w


def _tally(tmp_path, flux=1.0):
    t = ff.FarFieldTally.empty()
    rng = np.random.default_rng(0)
    d = np.c_[rng.normal(0, 0.1, (4000, 2)), np.ones(4000)]
    t.add_rays(d / np.linalg.norm(d, axis=1)[:, None], np.full(4000, flux / 4000))
    t.source_w, t.rays = 2.0, 4000
    path = tmp_path / "tally.json"
    path.write_text(json.dumps(t.to_dict()))
    return t, str(path)


def test_beam_figures_are_the_function_s(tmp_path):
    t, path = _tally(tmp_path)
    out = run_block("beam_metrics", {"tally": path, "within": "20 deg"})
    hand = ff.beam_metrics(t, 20.0)
    assert out["efficiency"] == hand["efficiency"] == pytest.approx(0.5)
    live = {k: p.type.parse(out[k]) for k, p in ((p.name, p) for p in get_block("beam_metrics").outputs)
            if k in ("forward", "within_power", "peak", "fwhm", "fw10")}
    assert live == {"forward": hand["forward_w"], "within_power": hand["within_w"], "peak": hand["peak_mw_cm2_1m"],
                    "fwhm": hand["fwhm_deg"], "fw10": hand["fw10_deg"]}
    assert T.FAR_FIELD_TALLY.parse(T.FAR_FIELD_TALLY.format(t)).to_dict() == t.to_dict()


def test_a_beam_that_never_falls_has_no_width(tmp_path):
    t = ff.FarFieldTally.empty()
    t.flux[:] = t.solid_angles()
    t.source_w = t.forward_w
    (tmp_path / "flat.json").write_text(json.dumps(t.to_dict()))
    out = run_block("beam_metrics", {"tally": str(tmp_path / "flat.json")})
    assert out["fwhm"] is None and out["metrics"]["fwhm_deg"] is None
    json.dumps(out, allow_nan=False)


# --- refusals ------------------------------------------------------------------------------

REFUSED = [
    ("part_estimate", {"element": "nobody"}, "no object named 'nobody'; the scene has: det, lens, light"),
    ("part_estimate", {"axis_point": None}, "axis_point and axis_direction together"),
    ("part_estimate", {"extrude_length": "10 mm"}, "not both"),
    ("part_estimate", {"axis_point": None, "axis_direction": None}, "(?i)generator|revolve"),
    ("part_estimate", {"material": "PC"}, "design it with that index"),
    ("part_estimate", {"price": 3.0}, "price_source"),
    ("part_estimate", {"material": "wood"}, "expected one of"),
    ("part_estimate", {"element": "det"}, "no refractive index"),
    ("tolerance_sensitivity", {"detector": "lens"}, "not a detector"),
    ("tolerance_sensitivity", {"min_power": None, "max_shape": None}, "needs min_power, max_shape or both"),
    ("tolerance_sensitivity", {"min_power": 95.0}, "a share of the nominal power"),
    ("tolerance_sensitivity", {"axis_point": None, "axis_direction": None}, "(?i)axis"),
    ("tolerance_sensitivity", {"max_rays": 10}, "reached max_rays"),
]


@pytest.mark.parametrize("name,wrong,reason", REFUSED, ids=[f"{n}-{next(iter(w))}" for n, w, _ in REFUSED])
def test_refused_with_the_reason(scene, name, wrong, reason):
    given = {"element": "lens", "material": "PMMA", **AXIS} if name == "part_estimate" else SENSITIVITY
    with pytest.raises(BlockTypeError, match=reason):
        run_block(name, {"scene": scene, **given, **wrong})


def test_a_cost_of_light_takes_a_delivered_power_only(estimate):
    given = {"name": "x", "parts": [estimate], "delivered": DELIVERED}
    reading = {"power": 1.0, "hits": 10, "emitted": 2.0, "share": 0.5, "centroid": 0.1}
    for wrong, reason in (({"delivered": reading}, "brightness, which is not watts"),
                          ({"delivered": {"power_w": 1.0}}, "a delivered with sigma_w"),
                          ({"delivered": {**DELIVERED, "rays": 0}}, "at least one ray"),
                          ({"delivered": {**DELIVERED, "power_w": 0.0}}, "nothing was delivered"),
                          ({"parts": []}, "no parts"), ({"counts": [1, 2]}, "each of the 1 parts"),
                          ({"parts": [{"cost": 3}]}, "a part_estimate with band")):
        with pytest.raises(BlockTypeError, match=reason):
            run_block("cost_of_light", {**given, **wrong})


def test_a_tally_is_a_tally(tmp_path):
    (tmp_path / "x.json").write_text("{}")
    (tmp_path / "y.json").write_text("not json")
    (tmp_path / "z.json").write_text(json.dumps(ff.FarFieldTally.empty().to_dict()))
    for name, reason in (("x.json", "not a far-field tally"), ("y.json", "JSON file"), ("z.json", "no light in it"),
                         ("none.json", "an existing file")):
        with pytest.raises(BlockTypeError, match=reason):
            run_block("beam_metrics", {"tally": str(tmp_path / name)})


# --- the surface around them ---------------------------------------------------------------

def test_the_wires():
    port = {(b, p.name): p.type.describe() for b in ("part_estimate", "cost_of_light", "detector_reading", "assemble",
                                                     "tolerance_sensitivity")
            for p in [*get_block(b).inputs, *get_block(b).outputs]}
    assert wire_accepts(port["assemble", "scene"], port["tolerance_sensitivity", "scene"])
    assert get_block("cost_of_light").inputs[1].type.inner.accepts(get_block("part_estimate").outputs[0].type)
    assert not wire_accepts(port["detector_reading", "reading"], port["cost_of_light", "delivered"])


def test_an_agent_gets_a_summary_and_a_handle(scene):
    reply = agentic.block_run("part_estimate", {"scene": scene, "element": "lens", "material": "PMMA", **AXIS})
    assert reply["status"] == "ok"
    kept = reply["data"]["outputs"]["estimate"]
    assert "€/piece" in kept["summary"]["describe"]
    cost = agentic.block_run("cost_of_light", {"name": "x", "parts": [{"ref": kept["ref"]}], "delivered": DELIVERED})
    assert cost["status"] == "ok"


@pytest.mark.validation
def test_a_graph_estimates_the_tolerances_as_many_traces():
    from ray_tracing_shapely.graph.runner import GraphRunner
    runner = GraphRunner()
    one = runner.estimate_s({"block": "trace", "inputs": {"max_rays": 1000}})
    many = runner.estimate_s({"block": "tolerance_sensitivity", "inputs": {"max_rays": 1000}})
    assert many > 10 * one
    assert runner.estimate_s({"block": "tolerance_sensitivity", "inputs": {}}) > many
