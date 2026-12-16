"""
Python-specific module: test glass working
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
Glass working: the critical-ray refractometer prism, a groove milled into it
===============================================================================
- `CriticalRayRefractometerPrism` builds the outline `from_critical_ray_path`
  builds, and keeps its arguments, so a scene file holds it.
- `MilledGlass` cuts a groove: the outline loses width x depth exactly, the
  face's two pieces keep its label, the floor and walls are new faces, left
  ground unless told; with no groove it is its base. A groove that is not
  there, not flat, too wide or too deep is refused with the reason.
- `mill_groove` gives a milled glass's entry, a second groove one more.
- A shallow groove under the measuring surface leaves the design ray's path.
===============================================================================
"""
import math
import re

import pytest
from shapely.geometry import Polygon

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.blocks import run_block
from ray_tracing_shapely.blocks.types import BlockTypeError
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.glass_working import GrooveError, MilledGlass
from ray_tracing_shapely.optical_elements.prisms import CriticalRayRefractometerPrism, RefractometerPrism, tir_utils

ARGS = {"n_prism": 1.72, "n_target": 1.33, "ray_path_length": 20.0}
BASE = {"recipe": "CriticalRayRefractometerPrism", "args": ARGS}


def _area(glass):
    return Polygon([(p["x"], p["y"]) for p in glass.path]).area


def _labels(glass):
    return [glass.get_functional_label(sp.index)[0] for sp in glass.spans]


def test_the_critical_ray_prism_is_the_classmethod_s_shape_with_its_arguments_kept():
    by_method = RefractometerPrism.from_critical_ray_path(Scene(), position=(1.0, 2.0), rotation=10.0, **ARGS)
    prism = CriticalRayRefractometerPrism(Scene(), position=(1.0, 2.0), rotation=10.0, **ARGS)
    assert prism.path == by_method.path
    assert prism._construction_args == {**ARGS, "position": (1.0, 2.0), "rotation": 10.0}
    assert prism.design_paths() == ((("E", "refract"), ("M", "tir"), ("X", "refract")),)
    assert prism.refIndex == 1.72


def test_a_groove_takes_width_times_depth_and_adds_its_floor_and_walls():
    plain = MilledGlass(Scene(), BASE)
    milled = MilledGlass(Scene(), BASE, [{"face": "B", "width": 2.0, "depth": 4.0}])
    assert _area(plain) - _area(milled) == pytest.approx(8.0, abs=1e-12)
    assert _labels(plain) == ["B", "X", "M", "E"]
    assert _labels(milled) == ["B", "G1-a", "G1", "G1-b", "B", "X", "M", "E"]
    floor = milled.path[2], milled.path[3]
    assert [p["y"] for p in floor] == pytest.approx([milled.path[0]["y"] + 4.0] * 2)     # 4 mm up from the base
    assert abs(floor[1]["x"] - floor[0]["x"]) == pytest.approx(2.0)
    assert sorted(milled.edge_finishes.values()) == ["ground"] * 3
    assert milled.design_paths() == plain.design_paths()
    assert milled.refIndex == 1.72


def test_with_no_groove_the_glass_is_its_base():
    assert MilledGlass(Scene(), BASE).path == CriticalRayRefractometerPrism(Scene(), **ARGS).path


@pytest.mark.parametrize("finish, expected", [("black", ["black"] * 3), ("polished", [])])
def test_a_groove_s_finish_is_set_on_its_floor_and_walls(finish, expected):
    milled = MilledGlass(Scene(), BASE, [{"face": "B", "width": 2.0, "depth": 4.0, "finish": finish}])
    assert sorted((getattr(milled, "edge_finishes", None) or {}).values()) == expected


def test_an_offset_moves_the_groove_along_the_face():
    milled = MilledGlass(Scene(), BASE, [{"face": "B", "width": 1.0, "depth": 2.0, "offset": 1.5}])
    floor_middle = (milled.path[2]["x"] + milled.path[3]["x"]) / 2
    assert floor_middle == pytest.approx(1.5)                  # the base runs left to right


@pytest.mark.parametrize("groove, reason", [
    ({"face": "Q", "width": 1.0, "depth": 1.0}, "no face labelled 'Q'; the faces: B, E, M, X"),
    ({"face": "B", "width": 6.0, "depth": 1.0}, "leaves none of the face on one side"),
    ({"face": "B", "width": 2.0, "depth": 13.0}, "reaches another face"),
    ({"face": "B", "width": -1.0, "depth": 1.0}, "width and depth are positive"),
    ({"face": "B", "width": 1.0}, "no depth"),
    ({"face": "B", "width": 1.0, "depth": 1.0, "finish": "matt"}, "finish is one of ground, black, polished"),
    ({"face": "B", "width": 1.0, "depth": 1.0, "angle": 3}, "unknown keys angle"),
])
def test_a_groove_the_glass_cannot_take_is_refused_with_the_reason(groove, reason):
    with pytest.raises(GrooveError, match=re.escape(reason)):
        MilledGlass(Scene(), BASE, [groove])


def test_a_milled_glass_is_not_a_base():
    milled = {"recipe": "MilledGlass", "args": {"base": BASE, "grooves": []}}
    with pytest.raises(GrooveError, match="its grooves go in one list"):
        MilledGlass(Scene(), milled)


def test_a_milled_glass_comes_back_from_its_file():
    scene = Scene()
    milled = MilledGlass(scene, BASE, [{"face": "B", "width": 2.0, "depth": 4.0}], name="prism")
    scene.add_object(milled)
    back = sf.scene_from_dict(sf.scene_to_dict(scene)).get_object_by_name("prism")
    assert back.path == milled.path and _labels(back) == _labels(milled)


def test_mill_groove_gives_a_milled_glass_and_a_second_groove_adds_one():
    prism = run_block("CriticalRayRefractometerPrism", {**ARGS, "ray_path_length": "20 mm", "name": "prism"})["entry"]
    once = run_block("mill_groove", {"entry": prism, "face": "B", "width": "2 mm", "depth": "4 mm"})["entry"]
    assert once["recipe"] == "MilledGlass" and once["name"] == "prism"
    assert once["args"]["grooves"] == [{"face": "B", "width": 2.0, "depth": 4.0}]
    twice = run_block("mill_groove", {"entry": once, "face": "M", "width": "3 mm", "depth": "0.5 mm", "offset": "6 mm",
                                      "finish": "black"})["entry"]
    assert [g["face"] for g in twice["args"]["grooves"]] == ["B", "M"]
    built = sf.assemble([twice]).objs[0]
    assert _labels(built) == ["B", "G1-a", "G1", "G1-b", "B", "X", "M", "G2-a", "G2", "G2-b", "M", "E"]


def test_mill_groove_refuses_a_placed_glass_and_a_groove_too_deep():
    prism = run_block("CriticalRayRefractometerPrism", {**ARGS, "ray_path_length": "20 mm"})["entry"]
    with pytest.raises(BlockTypeError, match="mill_groove: a groove 13 mm deep into face 'B' reaches another face"):
        run_block("mill_groove", {"entry": prism, "face": "B", "width": "2 mm", "depth": "13 mm"})
    axis = run_block("axis", {"point": [0, 0], "direction": [1, 0]})["axis"]
    placed = run_block("on_axis", {"entry": prism, "axis": axis, "along": "5 mm"})["entry"]
    with pytest.raises(BlockTypeError, match="already placed"):
        run_block("mill_groove", {"entry": placed, "face": "B", "width": "2 mm", "depth": "4 mm"})


def test_the_groove_s_faces_are_places_and_the_split_base_is_not():
    milled = MilledGlass(Scene(), BASE, [{"face": "B", "width": 2.0, "depth": 4.0}])
    places = milled.places()
    assert "base" not in places
    assert {"measuring surface", "groove g1 (floor)", "groove g1 (wall a)", "groove g1 (wall b)"} <= set(places)
    assert places["groove g1 (floor)"].width == pytest.approx(2.0)


def _design_ray_exit(grooves):
    """Where the design ray, square into the entrance face at its middle, leaves the prism, and which way."""
    from ray_tracing_shapely.core.scene_objs.light_source.single_ray import SingleRay
    from ray_tracing_shapely.core.simulator import Simulator
    scene = Scene()
    prism = MilledGlass(scene, BASE, grooves)
    scene.add_object(prism)
    dims = tir_utils.trapezoid_from_critical_ray_path(1.33, 1.72, 20.0)
    tc = math.radians(dims["theta_c_deg"])
    e = prism.find_edge_by_functional_label("E")
    v, w = prism.path[e], prism.path[(e + 1) % len(prism.path)]
    mx, my = (v["x"] + w["x"]) / 2, (v["y"] + w["y"]) / 2
    nx, ny = math.sin(tc), math.cos(tc)
    ray = SingleRay(scene)
    ray.p1 = {"x": mx - 2 * nx, "y": my - 2 * ny}
    ray.p2 = {"x": mx - nx, "y": my - ny}
    scene.add_object(ray)
    segments = Simulator(scene).run_with_result(name="design").segments
    last = max(segments, key=lambda s: s.p1["x"])
    return last.p1["x"], last.p1["y"], last.p2["x"] - last.p1["x"], last.p2["y"] - last.p1["y"]


def test_a_shallow_groove_under_the_measuring_surface_leaves_the_design_ray_alone():
    plain = _design_ray_exit([])
    milled = _design_ray_exit([{"face": "B", "width": 2.0, "depth": 4.0}])
    assert milled[:2] == pytest.approx(plain[:2], abs=1e-9)
    assert math.atan2(milled[3], milled[2]) == pytest.approx(math.atan2(plain[3], plain[2]), abs=1e-9)

