"""
Python-specific module: test p3 slices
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
p3 slices of an extruded optic (Chaves eq. 17.17, 17.22): C-SYM-08, the
source's weights, and the Example 9.1 RR lens extruded
===============================================================================
- the apparent ratio: 1.50, 1.63, 1.86 for n = 1.5 at p3 = 0, 0.5, 0.7, read
  through get_ref_index_at, per wavelength for a Cauchy glass;
- C-SYM-08: the slice at p3 = 0 traces exactly as the plain scene, segment by
  segment; a trough CPC (mirrors only) gives the same projected paths at every
  p3, and its sum over slices is its 2D share, exact;
- the weights: an isotropic filament uniform in p3, a Lambertian strip
  (2/pi) sqrt(1 - p3^2); each sums to 1, and the strip's slices add up to its
  3D etendue, pi a;
- a slice survives the scene file the analyses copy through; refused: an optic
  not extruded, |p3| >= 1, a slice sliced again, an unreadable mark;
- the RR lens extruded: on the 45 rays on route at p3 = 0, Map A's in-section
  spread grows as 0.18 p3^2 and the miss as about 1.7 p3^2; by p3 = 0.7 a third
  of them leave the route; the LED's share summed over slices says the
  Fresnel powers are the slices' (KW-SYM-01).
===============================================================================
"""

import math
from types import SimpleNamespace

import pytest

from ray_tracing_shapely.analysis import edge_bundles as eb
from ray_tracing_shapely.analysis import p3_slices as ps
from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.developer_tests.test_generators import _cpc, _rr
from ray_tracing_shapely.optical_elements import generators as gn
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens


def _extruded(source_x=0.0):
    s = _rr(source_x)
    gn.declare(s.objs[0], gn.Extrude(5.0))
    return s


def _segments(scene):
    sim = Simulator(scene, max_rays=200_000)
    out = sim.run()
    return [(round(r.p1["x"], 12), round(r.p1["y"], 12), round(r.p2["x"], 12), round(r.p2["y"], 12))
            for r in out]


def _power(scene, name="R"):
    Simulator(scene, max_rays=400_000).run()
    return next(o for o in scene.objs if o.name == name).power


def test_the_apparent_ratio_is_read_through_get_ref_index_at():
    assert [round(ps.apparent_ratio(1.5, p), 2) for p in (0.0, 0.5, 0.7)] == [1.5, 1.63, 1.86]
    assert ps.apparent_ratio(1.5, 0.0) == 1.5
    sl = ps.slice_scene(_extruded(), 0.5)
    assert sl.objs[0].get_ref_index_at(None, None) == pytest.approx(math.sqrt(2.25 - 0.25) / math.sqrt(0.75))
    dispersive = _extruded()
    dispersive.simulate_colors = True
    dispersive.objs[0].cauchyB = 0.004
    sl = ps.apply(dispersive, 0.5)
    for wl in (450.0, 650.0):
        n = 1.5 + 0.004 / (wl * wl * 1e-6)
        assert sl.objs[0].get_ref_index_at(None, SimpleNamespace(wavelength=wl)) == pytest.approx(ps.apparent_ratio(n, 0.5))


def test_the_slice_at_zero_is_the_plain_trace():
    """C-SYM-08, first half."""
    plain, sliced = _extruded(0.3), ps.slice_scene(_extruded(0.3), 0.0)
    assert _segments(sliced) == _segments(plain)
    assert _power(ps.slice_scene(_extruded(0.3), 0.0)) == _power(_extruded(0.3))


def test_an_extruded_mirror_optic_has_the_same_paths_at_every_p3():
    """C-SYM-08, second half: a trough CPC."""
    def lit():
        s, cpc = _cpc()
        gn.declare(cpc, gn.Extrude(5.0))
        from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
        src = PointSource(s, {"x": 0.3, "y": 2.0, "brightness": 0.5})
        src.name = "LED"
        s.add_object(src)
        return s
    plain = _segments(lit())
    for p3 in (0.3, 0.7, 0.95):
        assert _segments(ps.slice_scene(lit(), p3)) == plain
    total = ps.sum_over_slices(lit(), lambda sc: len(_segments(sc)), slices=4)
    assert total.fresnel_exact and total.total == pytest.approx(len(plain)) and "KW-SYM-01" not in total.note


@pytest.mark.validation
def test_the_weights_of_the_two_sources():
    iso, lam = ps.slice_weights("isotropic", 64), ps.slice_weights("lambertian", 64)
    assert sum(w for _, w in iso) == pytest.approx(1.0) and sum(w for _, w in lam) == pytest.approx(1.0)
    assert all(w == pytest.approx(1 / 64) for _, w in iso)
    for p, w in lam:                                     # each cell's exact share, against its midpoint's density
        if p < 0.9:
            assert w == pytest.approx((4 / math.pi) * math.sqrt(1 - p * p) / 64, rel=2e-3)
    # the strip's slices add up to its 3D etendue: 2 a sqrt(1 - p3^2) per unit p3, both signs, is pi a
    a = 1.0
    assert sum(2 * a * math.sqrt(1 - p * p) * (2 / 64) for p, _ in iso) == pytest.approx(math.pi * a, rel=1e-3)
    with pytest.raises(ps.SliceError, match="source is one of"):
        ps.slice_weights("laser")


def test_a_slice_survives_the_scene_file_and_refusals_say_why():
    sl = ps.slice_scene(_extruded(), 0.5)
    data = sf.scene_to_dict(sl)
    assert data["p3_slice"] == 0.5
    again = sf.scene_from_dict(data)
    assert ps.slice_of(again) == 0.5 and again.objs[0].get_ref_index_at(None, None) == pytest.approx(1.6329931618554523)
    assert "p3_slice" not in sf.scene_to_dict(_extruded())
    with pytest.raises(sf.SceneFileError, match="p3_slice cannot be applied"):
        sf.scene_from_dict(dict(data, p3_slice=1.2))
    with pytest.raises(ps.SliceError, match="every optic must declare an extrusion.*'lens' declares no generator"):
        ps.slice_scene(_rr(), 0.5)
    revolved = _rr()
    gn.declare(revolved.objs[0], gn.Revolve((0, 0), (0, 1)))
    with pytest.raises(ps.SliceError, match="extruded optic"):
        ps.sum_over_slices(revolved, lambda sc: 0.0)
    with pytest.raises(ps.SliceError, match=r"\|p3\| < 1"):
        ps.slice_scene(_extruded(), 1.0)
    with pytest.raises(ps.SliceError, match="already the slice"):
        ps.slice_scene(sl, 0.2)


@pytest.fixture(scope="module")
def bundles_by_p3():
    lens = RRLens(Scene(), (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                  seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens")
    specs = eb.rr_bundles(lens)
    return {p3: eb.edge_bundles(ps.slice_scene(_extruded(), p3), specs, eb.BundleSettings(per_span=1)).bundles[0]
            for p3 in (0.0, 0.1, 0.2, 0.3, 0.7)}


@pytest.mark.validation
def test_the_rr_lens_extruded_degrades_as_p3_squared(bundles_by_p3):
    on_route = {r.seed for r in bundles_by_p3[0.0].counted}
    assert len(on_route) == 45

    def kept(p3):
        return [r for r in bundles_by_p3[p3].counted if r.seed in on_route]

    def spread(p3):
        rs = kept(p3)
        return ps.in_section(max(r.opl for r in rs) - min(r.opl for r in rs), p3)
    assert spread(0.0) == pytest.approx(2.788e-4, rel=1e-3)                 # the design's waist
    for p3 in (0.1, 0.2, 0.3):
        assert len(kept(p3)) == 45
        assert spread(p3) / p3 ** 2 == pytest.approx(0.18, rel=0.05)
        assert max(abs(r.miss) for r in kept(p3)) / p3 ** 2 == pytest.approx(1.75, rel=0.15)
    assert len(kept(0.7)) == 31                                             # the rest leave the route


@pytest.mark.validation
def test_the_led_share_summed_over_slices_says_what_is_approximate():
    plain = _power(_extruded())
    total = ps.sum_over_slices(_extruded(), lambda sc: _power(sc) / plain, slices=4)
    assert not total.fresnel_exact and "KW-SYM-01" in total.note
    assert all(a > b for a, b in zip(total.values, total.values[1:]))          # less delivered as p3 grows
    assert total.values[0] > 0.99                                              # p3 = 0.125: nearly the 2D share
    assert 0.8 < total.total < 1.0 and total.as_dict()["slices"][0]["p3"] == 0.125
