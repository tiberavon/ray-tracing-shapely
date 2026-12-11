"""
Python-specific module: test beam splitter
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
A beam splitter: the ported `BeamSplitter`, and the block `split`
===============================================================================
What is checked, each against the numbers given:

- the shares go through and back, whatever the share, the angle, the side and
  the scene's density, and nothing is lost between them;
- the reflected ray leaves at the mirror's angle, the other goes straight on;
- a weak ray is dropped as upstream drops it, and followed if the scene says;
- a dichroic one splits its own colour only;
- `split`'s two axes lie where its light goes;
- the scene file, and the web simulator's, keep it.
===============================================================================
"""

import math

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.analysis import scene_file as sf  # noqa: E402
from ray_tracing_shapely.blocks import BlockTypeError, call_block, run_block  # noqa: E402
from ray_tracing_shapely.core.scene import Scene  # noqa: E402
from ray_tracing_shapely.core.scene_objs.light_source.single_ray import SingleRay  # noqa: E402
from ray_tracing_shapely.core.scene_objs.mirror.beam_splitter import BeamSplitter  # noqa: E402
from ray_tracing_shapely.core.simulator import Simulator  # noqa: E402


def _trace(brightness=1.0, wavelength=532, colors=False, exp=None, source=((-5, 1), (0, 1)), **splitter):
    """One ray, along y = 1, onto a splitter at 45 degrees: the segments after it, by how they began."""
    scene = Scene()
    scene.simulate_colors = colors
    scene.min_brightness_exp = exp
    scene.add_object(BeamSplitter(scene, {"p1": {"x": -1, "y": -1}, "p2": {"x": 3, "y": 3}, **splitter}))
    (x1, y1), (x2, y2) = source
    scene.add_object(SingleRay(scene, {"p1": {"x": x1, "y": y1}, "p2": {"x": x2, "y": y2}, "brightness": brightness,
                                       "wavelength": wavelength}))
    first, *rest = Simulator(scene, max_rays=100).run()
    assert all(s.parent_uuid == first.uuid for s in rest)
    return first, {s.interaction_type: s for s in rest}


def _way(s):
    dx, dy = s.p2["x"] - s.p1["x"], s.p2["y"] - s.p1["y"]
    return (dx / math.hypot(dx, dy), dy / math.hypot(dx, dy))


@pytest.mark.parametrize("ratio", [0.0, 0.3, 0.5, 1.0])
@pytest.mark.parametrize("source, turned", [(((-5, 1), (0, 1)), (0, 1)), (((6, 1), (5, 1)), (0, -1))])
def test_the_light_is_shared(ratio, source, turned):
    first, after = _trace(transRatio=ratio, source=source)
    share = {k: s.total_brightness / first.total_brightness for k, s in after.items()}
    assert share == pytest.approx({k: v for k, v in (("transmit", ratio), ("reflect", 1 - ratio)) if v})
    for k, way in (("transmit", _way(first)), ("reflect", turned)):
        if k in after:
            assert _way(after[k]) == pytest.approx(way) and (after[k].p1["x"], after[k].p1["y"]) == pytest.approx((1, 1))


def test_a_weak_ray_is_dropped_as_upstream_drops_it_and_followed_if_the_scene_says():
    for brightness, ratio, kept in ((0.1, 0.5, {"transmit", "reflect"}), (0.015, 0.5, set()),
                                    (0.015, 0.1, {"reflect"}), (0.015, 0.9, {"transmit", "reflect"})):
        assert set(_trace(brightness, transRatio=ratio)[1]) == kept
        assert set(_trace(brightness, transRatio=ratio, exp=6)[1]) == {"transmit", "reflect"}


def test_a_dichroic_one_splits_its_own_colour():
    for wavelength, split in ((532, True), (540, True), (600, False)):
        first, after = _trace(wavelength=wavelength, colors=True, filter=True)
        assert (set(after) == {"transmit", "reflect"}) == split
        if not split:
            assert not after and first.p2["x"] > 100                 # straight past it


def _split(axis, **inputs):
    return run_block("split", {"axis": axis, "along": "10 mm", "width": "3 mm", **inputs})


@pytest.mark.parametrize("direction", [(1, 0), (0, -1), (3, 4)])
@pytest.mark.parametrize("turn", [90, -60])
@pytest.mark.parametrize("density", [1, 200])
def test_split_s_axes_lie_where_its_light_goes(direction, turn, density):
    axis = run_block("axis", {"point": [1, 2], "direction": list(direction)})["axis"]
    out = _split(axis, turn=f"{turn} deg", transmission=0.7)
    (ux, uy), c, s = axis["direction"], math.cos(math.radians(turn)), math.sin(math.radians(turn))
    at = pytest.approx([1 + 10 * ux, 2 + 10 * uy])
    assert out["through"]["point"] == at and out["turned"]["point"] == at
    assert out["through"]["direction"] == pytest.approx([ux, uy])
    assert out["turned"]["direction"] == pytest.approx([c * ux - s * uy, s * ux + c * uy])
    assert out["through"]["after"] == out["turned"]["after"] == axis["name"]
    entries = [out["entry"]]
    for kind, on, name, along, width in (("Beam", axis, "light", 0, 2.9), ("Detector", out["through"], "through", 20, 3),
                                         ("Detector", out["turned"], "turned", 20, 3)):
        ends = run_block("across_axis", {"axis": on, "along": f"{along} mm", "width": f"{width} mm"})
        entries.append(run_block(kind, {"p1": ends["p1"], "p2": ends["p2"], "name": name})["entry"])
    scene = call_block("assemble", {"entries": entries, "ray_density": density,
                                    "axes": [axis, out["through"], out["turned"]]})["scene"]
    readings = call_block("trace", {"scene": scene})["trace"].readings
    assert [readings[k]["share"] for k in ("through", "turned")] == pytest.approx([0.7, 0.3])


def test_assemble_follows_weak_rays_only_where_one_ray_becomes_several_and_unless_told():
    out = _split(run_block("axis", {})["axis"])
    mirror = run_block("Mirror", {"p1": [0, 0], "p2": [1, 0]})["entry"]

    def floor(entries, **more):
        return call_block("assemble", {"entries": entries, **more})["scene"].min_brightness_exp
    glass = run_block("GroundGlass", {"p1": [0, 0], "p2": [1, 0]})["entry"]
    assert floor([out["entry"]]) == floor([[mirror, out["entry"]]]) == floor([glass]) == 6
    assert floor([mirror]) is None and floor([out["entry"]], settings={"min_brightness_exp": 3}) == 3


def test_split_s_refusals():
    axis = run_block("axis", {})["axis"]
    for inputs, words in (({"transmission": 1.5}, "from 0 to 1, got 1.5"), ({"transmission": -0.1}, "from 0 to 1"),
                          ({"turn": "0 deg"}, "split: a turn of 0 deg")):
        with pytest.raises(BlockTypeError, match=words):
            _split(axis, **inputs)


def test_the_scene_file_and_the_web_simulator_s_keep_it(tmp_path):
    scene = Scene()
    scene.add_object(BeamSplitter(scene, {"p1": {"x": 0, "y": 0}, "p2": {"x": 1, "y": 2}, "transRatio": 0.3}))
    again = sf.scene_from_dict(sf.scene_to_dict(scene))
    assert again.objs[0].serialize() == scene.objs[0].serialize() and again.objs[0].transRatio == 0.3
    path = tmp_path / "web.json"
    path.write_text('{"version": 5, "objs": [{"type": "BeamSplitter", "p1": {"x": 0, "y": 0}, '
                    '"p2": {"x": 1, "y": 2}}]}', encoding="utf-8")
    web, report = sf.load_web_scene(path)
    assert [type(o).type for o in web.objs] == ["BeamSplitter"] and web.objs[0].transRatio == 0.5
    assert not report["skipped"]
