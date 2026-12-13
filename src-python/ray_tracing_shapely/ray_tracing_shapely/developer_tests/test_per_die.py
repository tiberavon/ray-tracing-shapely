"""
Python-specific module: test the per-die maps (C-KOH-09, C-FIELD-14)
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
One irradiance map per die of a source
===============================================================================
- 2D: the dies' maps add up to the whole source's trace, each under its
  die's name and with its noise; a map keeps its die's power; imaged by a
  lens two dies are apart, and with the shell mixer before it together;
- bare dies: on the axis, the rectangle's closed form; a map of a
  large plane holds the die's power; turning and moving a die moves its map;
- from a 3D trace's chunks: the sum, and the noise of unequal chunks;
- what cannot be mapped is refused by name.
===============================================================================
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.irradiance import ExitPlane
from ray_tracing_shapely.analysis.measured_field import crossing_profile
from ray_tracing_shapely.analysis.per_die import (LINE_UNIT, DieMap, PerDieError, PerDieMaps, per_die_maps,
                                                   per_die_maps_analytic)
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs import Beam
from ray_tracing_shapely.core.scene_objs.glass.ideal_lens import IdealLens
from ray_tracing_shapely.optical_elements.prisms.kohler_shell import ShellMixer



def _scene(density=1.0, shell=False):
    """Two Lambertian dies, the red one twice the blue's power per length, facing up."""
    s = Scene()
    s.ray_density = density
    if shell:
        s.add_object(ShellMixer(s, (-0.5, 0.0), (0.5, 0.0), (0.0, 2.0), (0.0, 2.6), 0.01, name="shell",
                                partial_reflect=False))
    for name, x, b in (("red", 0.25, 1.0), ("blue", -0.25, 0.5)):
        die = Beam(s, {"p1": {"x": x + 0.1, "y": 0.0}, "p2": {"x": x - 0.1, "y": 0.0}, "brightness": b,
                       "lambert": True, "emisAngle": 179.9, "random": True})
        die.name = name
        s.add_object(die)
    return s


UP = [[-3.0, 4.0], [3.0, 4.0]]


@pytest.mark.validation
def test_c_koh_09_the_dies_maps_add_up_to_the_whole_sources_trace():
    scene = _scene(10.0)
    maps = per_die_maps(scene, UP, bins=8, seeds=(1, 2, 3, 4))
    assert maps.names == ("red", "blue") and maps.unit == "W per length"
    assert len([o for o in scene.objs if isinstance(o, Beam)]) == 2            # the scene untouched
    total, noise = maps.total()
    traces = np.array([crossing_profile(scene, *map(tuple, UP), 8, seed=s)[1] for s in (11, 12, 13, 14)])
    spread = np.hypot(noise, traces.std(axis=0, ddof=1) / 2.0)
    assert total.min() > 0.0
    assert math.sqrt(np.mean(((total - traces.mean(axis=0)) / spread) ** 2)) < 2.5
    assert total.sum() == pytest.approx(traces.mean(axis=0).sum(), rel=0.03)
    assert maps.of("red").power_w == pytest.approx(2.0 * maps.of("blue").power_w, rel=0.02)   # random rays
    assert (maps.of("red").values[4:].sum() > maps.of("red").values[:4].sum())           # the red die is at the right
    back = PerDieMaps.from_dict(json.loads(json.dumps(maps.to_dict())))
    assert np.array_equal(back.of("blue").values, maps.of("blue").values) and back.mixing() == maps.mixing()


def test_c_koh_09_a_coarse_trace_s_maps_add_and_come_back():
    scene = _scene(0.5)
    maps = per_die_maps(scene, UP, bins=4, seeds=(1, 2))
    assert maps.names == ("red", "blue") and maps.unit == "W per length" and maps.how == "traced"
    assert len([o for o in scene.objs if isinstance(o, Beam)]) == 2            # the scene untouched
    total, noise = maps.total()
    assert total.tolist() == (maps.of("red").values + maps.of("blue").values).tolist()
    assert noise == pytest.approx(np.hypot(maps.of("red").noise, maps.of("blue").noise), rel=1e-12)
    back = PerDieMaps.from_dict(json.loads(json.dumps(maps.to_dict())))
    assert np.array_equal(back.of("blue").values, maps.of("blue").values) and back.mixing() == maps.mixing()
    assert back.v_edges is None and back.u_edges.tolist() == maps.u_edges.tolist()


@pytest.mark.validation
def test_c_koh_09_imaged_by_a_lens_the_dies_are_apart_and_behind_a_shell_mixer_together():
    """Chaves section 12.5: behind the shell each die appears as the whole emitter, so its image is the emitter's."""
    got = {}
    for shell in (False, True):
        s = _scene(3.0, shell)
        s.add_object(IdealLens(s, {"p1": {"x": -2.0, "y": 6.0}, "p2": {"x": 2.0, "y": 6.0}, "focalLength": 3.0}))
        got[shell] = per_die_maps(s, [[-1.0, 12.0], [1.0, 12.0]], bins=10, seeds=(1, 2))      # the 1:1 image
    bare = got[False]
    assert bare.mixing()["rms"] > 2.5
    assert bare.of("red").values[5:].max() == 0.0 and bare.of("blue").values[:5].max() == 0.0     # inverted
    assert got[True].mixing()["rms"] < 0.2 * bare.mixing()["rms"]


def test_c_koh_09_what_cannot_be_mapped_is_refused_by_name():
    s = _scene()
    with pytest.raises(PerDieError, match="no source named green; the scene's: red, blue"):
        per_die_maps(s, UP, dies=["red", "green"])
    with pytest.raises(PerDieError, match="two seeds"):
        per_die_maps(s, UP, seeds=(1,))
    with pytest.raises(PerDieError, match="name the dies"):
        per_die_maps(lambda die: s, UP)
    with pytest.raises(PerDieError, match="lights blue, red"):
        per_die_maps(lambda die: _scene(0.1), UP, dies=["red"])
    with pytest.raises(PerDieError, match="no dies"):
        per_die_maps(Scene(), UP)


@pytest.mark.validation
def test_c_koh_09_the_chunks_of_a_3d_trace_sum_and_give_the_noise():
    w = np.ones((3, 2, 2)) * np.array([1.0, 1.0, 2.0])[:, None, None]
    even = PerDieMaps.from_tallies(1.0, {"a": {"map_chunks_w": w, "map_chunks_rays": [10, 10, 20], "source_w": 9.0}})
    assert even.of("a").values == pytest.approx(np.full((2, 2), 4.0e5))        # 4 W on 1 mm^2
    assert even.of("a").noise == pytest.approx(np.zeros((2, 2)))               # each chunk its own share
    rng = np.random.default_rng(1)
    n = np.array([100, 300, 200, 400])
    draws = [PerDieMaps.from_tallies(0.5, {"a": {"map_chunks_w": rng.poisson(n / 10.0)[:, None, None],
                                                 "map_chunks_rays": n, "source_w": 1.0}}).of("a")
             for _ in range(2000)]
    true = np.std([d.values[0, 0] for d in draws])
    assert math.sqrt(np.mean([d.noise[0, 0] ** 2 for d in draws])) == pytest.approx(true, rel=0.06)
    with pytest.raises(PerDieError, match="two chunks"):
        PerDieMaps.from_tallies(1.0, {"a": {"map_chunks_w": w[:1], "map_chunks_rays": [1], "source_w": 1.0}})


def test_c_koh_09_even_chunks_are_their_power_with_no_noise():
    w = np.ones((3, 2, 2)) * np.array([1.0, 1.0, 2.0])[:, None, None]
    even = PerDieMaps.from_tallies(1.0, {"a": {"map_chunks_w": w, "map_chunks_rays": [10, 10, 20], "source_w": 9.0}})
    assert even.of("a").values == pytest.approx(np.full((2, 2), 4.0e5), rel=1e-12)    # 4 W on 1 mm^2
    assert even.of("a").noise == pytest.approx(np.zeros((2, 2)), abs=1e-9)
    with pytest.raises(PerDieError, match="two chunks"):
        PerDieMaps.from_tallies(1.0, {"a": {"map_chunks_w": w[:1], "map_chunks_rays": [1], "source_w": 1.0}})


def _die(name="d", at=(0.0, 0.0, 0.0), size=(1.0, 2.0), flux=2.0, **kw):
    return {"name": name, "kind": "patch", "position": list(at), "direction_deg": 90.0, "emission": "lambertian",
            "size": list(size), "flux": flux, **kw}


@pytest.mark.validation
def test_c_field_14_a_bare_die_is_the_rectangles_closed_form_and_holds_its_power():
    h, w, d = 1.5, 1.0, 2.0
    plane = ExitPlane.at((0.0, h), 90.0)
    m = per_die_maps_analytic([_die(size=(w, d))], plane, half_size_mm=1.0, pixels=1).of("d")
    x, y = 0.5 * w / h, 0.5 * d / h                  # the view factor from a point over a rectangle's centre
    f = 4.0 / (2.0 * math.pi) * (x / math.hypot(1, x) * math.atan(y / math.hypot(1, x))
                                 + y / math.hypot(1, y) * math.atan(x / math.hypot(1, y)))
    assert m.values[0, 0] == pytest.approx(2.0 / (w * d) * f * 1.0e5, rel=1e-12)        # mW/cm^2
    wide = per_die_maps_analytic([_die()], ExitPlane.at((0.0, 0.5), 90.0), half_size_mm=20.0, pixels=401)
    pixel_cm2 = (40.0 / 401 / 10.0) ** 2
    assert wide.of("d").values.sum() * pixel_cm2 / 1000.0 == pytest.approx(2.0, rel=0.002)
    assert wide.of("d").noise.max() == 0.0 and wide.unit == "mW/cm^2"


@pytest.mark.validation
def test_c_field_14_a_moved_die_moves_its_map_and_a_turned_one_turns_it():
    plane = ExitPlane.at((0.0, 2.0), 90.0)           # u = -x of the scene, v = c
    kw = dict(half_size_mm=2.0, pixels=41)
    a = per_die_maps_analytic([_die("a"), _die("b", at=(0.5, 0.0, -0.3)), _die("c", roll_deg=90.0)], plane, **kw)
    k_v, k_u = np.unravel_index(a.of("b").values.argmax(), (41, 41))
    c = 0.5 * (a.u_edges[1:] + a.u_edges[:-1])
    assert (c[k_u], c[k_v]) == pytest.approx((-0.5, -0.3), abs=0.05)
    assert a.of("c").values == pytest.approx(a.of("a").values.T, rel=1e-12)
    with pytest.raises(PerDieError, match="'d' is not wholly behind"):
        per_die_maps_analytic([_die(at=(0.0, 3.0))], plane, **kw)
    with pytest.raises(PerDieError, match="Lambertian patch"):
        per_die_maps_analytic([{"name": "p", "kind": "point", "position": [0, 0], "direction_deg": 90.0,
                                "emission": "lambertian"}], plane, **kw)


def test_c_field_14_a_turned_die_s_map_is_the_transpose_and_what_cannot_be_mapped_is_refused():
    plane = ExitPlane.at((0.0, 2.0), 90.0)
    kw = dict(half_size_mm=2.0, pixels=5)
    a = per_die_maps_analytic([_die("a"), _die("c", roll_deg=90.0)], plane, **kw)
    assert a.how == "analytic" and a.of("a").values.shape == (5, 5) and a.of("a").values.min() > 0.0
    assert a.of("c").values == pytest.approx(a.of("a").values.T, rel=1e-12)
    assert a.of("a").values == pytest.approx(a.of("a").values[::-1, ::-1], rel=1e-12)    # symmetric about the axis
    with pytest.raises(PerDieError, match="'d' is not wholly behind"):
        per_die_maps_analytic([_die(at=(0.0, 3.0))], plane, **kw)
    with pytest.raises(PerDieError, match="half_size_mm"):
        per_die_maps_analytic([_die()], plane, half_size_mm=0.0)
    with pytest.raises(PerDieError, match="a name of its own"):
        per_die_maps_analytic([_die(), _die()], plane, **kw)
    with pytest.raises(PerDieError, match="Lambertian patch"):
        per_die_maps_analytic([{"name": "p", "kind": "point", "position": [0, 0], "direction_deg": 90.0,
                                "emission": "lambertian"}], plane, **kw)


def test_mixing_is_zero_for_one_shape_and_names_the_worst_pair():
    one, two = np.array([1.0, 3.0]), np.array([3.0, 1.0])
    zero = np.zeros(2)
    m = PerDieMaps(np.arange(3.0), None, (DieMap("a", one, zero, 1.0), DieMap("b", 5 * one, zero, 5.0),
                                          DieMap("c", two, zero, 1.0)), LINE_UNIT, "traced").mixing()
    assert m["pairs"][0]["rms"] == 0.0 and m["worst"] in (["a", "c"], ["b", "c"])
    assert m["rms"] == m["max"] == 1.0
