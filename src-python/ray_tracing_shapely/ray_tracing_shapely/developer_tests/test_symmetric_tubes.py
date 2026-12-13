"""
Python-specific module: test symmetric tubes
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
Paired tubes and Map A's asymmetry, on the Example 9.1 RR lens (Chaves) lit by
a point LED at the middle of its source, (0, 2)
===============================================================================
- on the axis: T*k* paired with T(*K*−1−*k*), the central tube with itself for
  odd *K*, every seed's mirror on its partner's; Map B partner against partner
  is round-off, an even *K* included (the ray along the axis belongs to one
  central tube and is skipped);
- the LED moved off the axis by delta: the user's ``OnLine`` constraint reads
  delta, and its own tubes are not paired (their seeds lie at least 2 delta
  from their partners'); the tubes cut on the axis, their seeds moved by delta and
  replayed (what a moved point source emits), give a Map B difference linear
  in delta: d(T2 − T5)/d(delta) = −0.0211 per scene unit;
- refused: a scene declaring no symmetry, an optic whose constraint is broken
  (the worst named), two lines and none named;
- Map A's asymmetry: E1→R2 against E2→R1 ray by ray reads round-off on the lens
  and after a symmetric edit, and a declared break's difference doubles with
  the break;
- the sculpt session keeps its pairs with its cut: after a break the tools
  still name each tube's partner, with its Map B difference, and the report
  gives Map A's asymmetry.
===============================================================================
"""

import dataclasses

import pytest

from ray_tracing_shapely.analysis import edge_bundles as eb
from ray_tracing_shapely.analysis import flux_tubes as ft
from ray_tracing_shapely.analysis.sculpted_glass import SculptedGlass
from ray_tracing_shapely.builder import agentic as tools
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

RR = {"e1": [-1, 2], "e2": [1, 2], "r1": [-0.5, -2], "r2": [0.5, -2], "seed_n_angle_deg": 303.3, "seed_x_angle_deg": 42.7}
#: d(Map B of T2 − T5)/d(delta), per scene unit, at ray density 2 and K = 8.
SLOPE = -0.0211


def _scene(dx=0.0, edits=None, density=2.0, receiver=True):
    s = Scene()
    s.ray_density = density
    if edits is None:
        s.add_object(RRLens(s, (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                            seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens"))
    else:
        s.add_object(SculptedGlass(s, {"recipe": "RRLens", "args": RR}, edits, name="lens"))
    src = PointSource(s, {"x": dx, "y": 2.0, "brightness": 0.5})
    src.name = "LED"
    s.add_object(src)
    if receiver:
        det = Detector(s, {"p1": {"x": -0.6, "y": -2.0}, "p2": {"x": 0.6, "y": -2.0}})
        det.name = "R"
        s.add_object(det)
    return s


def _moved(tube_set, dx):
    return dataclasses.replace(tube_set, tubes=tuple(
        dataclasses.replace(t, seeds=tuple(dataclasses.replace(x, p=(x.p[0] + dx, x.p[1])) for x in t.seeds))
        for t in tube_set.tubes))


@pytest.fixture(scope="module")
def on_axis():
    scene = _scene()
    tubes = ft.partition(scene, "R", ft.TubeSettings(tubes=8))
    return scene, tubes, ft.pair_tubes(scene, tubes)


def test_on_the_axis_tube_k_pairs_with_tube_k_minus_1_minus_k():
    scene = _scene(density=4.0)
    tubes = ft.partition(scene, "R", ft.TubeSettings(tubes=7))
    pairs = ft.pair_tubes(scene, tubes)
    assert [(p.a, p.b) for p in pairs.pairs] == [("LED/T0", "LED/T6"), ("LED/T1", "LED/T5"),
                                                  ("LED/T2", "LED/T4"), ("LED/T3", "LED/T3")]
    assert pairs.unpaired == {} and all(p.seed_gap < 1e-12 for p in pairs.pairs)
    assert pairs.line.name == "axis" and pairs.partner("LED/T1") == "LED/T5" and pairs.partner("LED/T3") == "LED/T3"
    assert all(abs(d["difference"]) < 1e-9 for d in ft.tube_pair_differences(pairs, tubes))


def test_an_even_k_pairs_with_the_axial_ray_in_one_central_tube():
    scene = _scene(density=4.0)                      # 2000 rays: one runs straight down the axis
    tubes = ft.partition(scene, "R", ft.TubeSettings(tubes=8))
    pairs = ft.pair_tubes(scene, tubes)
    assert len(pairs.pairs) == 4 and pairs.unpaired == {}
    diffs = [d["difference"] for d in ft.tube_pair_differences(pairs, tubes)]
    assert all(abs(d) < 1e-9 for d in diffs[:3]) and abs(diffs[3]) < 1e-5   # that ray's share, no more


@pytest.mark.validation
def test_the_led_moved_reads_delta_and_map_b_differs_linearly(on_axis):
    scene, tubes, pairs = on_axis
    delta = 0.003
    moved = _scene(dx=delta)
    sym.set_user_symmetry(moved, sym.SymmetrySet().add_line(sym.MirrorLine("axis", (0.0, 0.0), (0.0, 1.0)))
                          .add(sym.OnLine(sym.ObjectRef("LED"), "axis")))
    row = sym.scene_report(moved, owner=sym.USER).report.entries[0]
    assert row.status == "broken" and row.scope == "light" and row.distance == pytest.approx(delta, abs=1e-12)
    cut = ft.partition(moved, "R", ft.TubeSettings(tubes=8))
    off = ft.pair_tubes(moved, cut)
    assert off.pairs == () and "its light is not symmetric about 'axis'" in off.unpaired["LED"]
    gap = float(off.unpaired["LED"].split("lie up to ")[1].split()[0])
    assert gap >= 2 * delta                                   # at least mirror against mirror, 2 delta

    slopes = {}
    for dx in (0.0005, 0.001, 0.002, 0.004):
        diff = {d["a"]: d["difference"] for d in ft.tube_pair_differences(pairs, ft.replay(scene, _moved(tubes, dx)))}
        slopes[dx] = diff["LED/T2"] / dx
    assert all(s == pytest.approx(SLOPE, rel=0.01) for s in slopes.values()), slopes


def test_pairing_is_refused_with_the_reason():
    bare = Scene()
    src = PointSource(bare, {"x": 0.0, "y": 2.0, "brightness": 0.5})
    src.name = "LED"
    bare.add_object(src)
    det = Detector(bare, {"p1": {"x": -0.6, "y": -2.0}, "p2": {"x": 0.6, "y": -2.0}})
    det.name = "R"
    bare.add_object(det)
    with pytest.raises(ft.FluxTubeError, match="declares no symmetry"):
        ft._scene_line(bare, None)

    broken = _scene(edits=[{"edge": "X", "index": 20, "kind": "position", "delta": 1e-4, "symmetric": False}])
    tubes = ft.partition(broken, "R", ft.TubeSettings(tubes=8))
    with pytest.raises(ft.FluxTubeError, match="optics are not symmetric about 'axis'.*lens/X"):
        ft.pair_tubes(broken, tubes)

    two = _scene()
    sym.set_user_symmetry(two, sym.SymmetrySet().add_line(sym.MirrorLine("tilted", (0.0, 0.0), (1.0, 1.0)))
                          .add(sym.OnLine(sym.ObjectRef("LED"), "tilted")))
    with pytest.raises(ft.FluxTubeError, match="2 different mirror lines; name the one to pair about: axis, tilted"):
        ft.pair_tubes(two, ft.partition(two, "R", ft.TubeSettings(tubes=8)))
    with pytest.raises(ft.FluxTubeError, match="no mirror line 'nope'"):
        ft._scene_line(two, "nope")


def _asymmetry(edits):
    scene = _scene(edits=edits, receiver=False)
    lens = RRLens(Scene(), (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                  seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens")
    bundles = eb.edge_bundles(scene, eb.rr_bundles(lens, glass="lens"), eb.BundleSettings(per_span=1))
    (only,) = eb.bundle_asymmetry(bundles, sym.declared(scene.objs[0]).lines["axis"])
    return only


@pytest.mark.validation
def test_map_a_asymmetry_is_round_off_when_symmetric_and_grows_with_a_break():
    exact = _asymmetry([])
    assert (exact.a, exact.b, exact.unmatched) == ("E1->R2", "E2->R1", 0) and len(exact.differences) == 45
    assert exact.max_difference < 1e-14 and exact.max_miss_sum < 1e-12
    kept = _asymmetry([{"edge": "X", "index": 20, "kind": "position", "delta": 1e-4, "symmetric": True}])
    assert kept.max_difference < 1e-14
    one = _asymmetry([{"edge": "X", "index": 20, "kind": "position", "delta": 1e-4, "symmetric": False}])
    two = _asymmetry([{"edge": "X", "index": 20, "kind": "position", "delta": 2e-4, "symmetric": False}])
    assert one.max_difference > 1e-5 and one.unmatched == 0
    assert two.max_difference / one.max_difference == pytest.approx(2.0, rel=0.01)
    assert two.rms_difference / one.rms_difference == pytest.approx(2.0, rel=0.01)


def test_the_session_keeps_its_pairs_after_a_break(tmp_path):
    tools.attach(_scene())
    try:
        assert tools.sculpt_start("lens")["status"] == "ok"
        listed = tools.list_flux_tubes()["data"]
        assert "unpaired" not in listed and listed["tubes"][0]["partner"] == "LED/T7"
        outer = [t for t in listed["tubes"] if t["tube_id"] not in ("LED/T3", "LED/T4")]   # not the axial ray's
        assert all(t["partner_difference"] == 0 for t in outer)
        assert tools.apply_handle_move("lens/N/14", 5e-4, symmetric=False)["status"] == "ok"
        after = tools.list_flux_tubes()["data"]
        assert after["tubes"][0]["partner"] == "LED/T7"
        assert max(abs(t["partner_difference"]) for t in after["tubes"]) > 5e-6
        report = tools.sculpt_report(str(tmp_path / "s.svg"))["data"]
        (asym,) = report["map_a_asymmetry"]
        assert asym["a"] == "E1->R2" and asym["max_difference"] > 1e-5
    finally:
        tools.detach()
