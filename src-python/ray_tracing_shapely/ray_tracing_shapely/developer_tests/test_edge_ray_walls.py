"""
Python-specific module: tests of the edge-ray walls, a CPC's and an angle transformer's (C-ZOOM-02)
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
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.common_setups import IlluminatorSetup, trace_setup_2d
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.mirrors import NestedReflector, Section
from ray_tracing_shapely.optical_elements.mirrors.edge_ray_walls import angle_transformer_wall, cpc_wall
from ray_tracing_shapely.optical_elements.prisms.angle_transformer import build_angle_transformer


def test_c_zoom_02_the_walls_exactly_and_cut():
    """The exact parts (the slopes against a finite difference and a fine sampling are the validation tests'):
    a wall ends where the library's angle transformer does, a CPC's sizes are their closed forms, and a cut wall
    keeps its points, its length and its small end."""
    w = angle_transformer_wall(1.0, 30.0, 70.0)
    at = build_angle_transformer(Scene(), 30.0, 70.0, 1.0)
    assert (w.r[w.flat_points - 1], w.z[w.flat_points - 1]) == pytest.approx(at["P"], abs=1e-12)
    assert (w.r[-1], w.z[-1]) == pytest.approx(at["A"], abs=1e-12)
    c = cpc_wall(3.0, 30.0)
    assert c.flat_points == 0 and c.big_width == pytest.approx(6.0, rel=1e-12)
    assert c.length == pytest.approx((3.0 + 6.0) / 2.0 / math.tan(math.radians(30.0)), rel=1e-12)
    coarse = angle_transformer_wall(6.5, 13.75, 27.5)
    for share in (0.3, 0.95):
        cut = coarse.truncated(share * coarse.length)
        assert cut.length == pytest.approx(share * coarse.length, abs=1e-12)
        assert cut.big_width == pytest.approx(2 * cut.r[-1], abs=1e-12)
        assert all(a < b for a, b in zip(cut.z, cut.z[1:])) and cut.z[:-1] == coarse.z[:len(cut.z) - 1]
        assert cut.small_width == coarse.small_width and cut.narrow_deg == coarse.narrow_deg
        assert len(cut.section("cut").profile) == len(cut.z)
    assert coarse.truncated(coarse.length) is coarse
    for bad in (lambda: coarse.truncated(1.01 * coarse.length), lambda: coarse.truncated(0.0)):
        with pytest.raises(ValueError):
            bad()
    with pytest.raises(ValueError, match="narrow < wide"):
        angle_transformer_wall(1.0, 40.0, 30.0)
    with pytest.raises(ValueError, match="one slope"):
        Section("s", ((0.0, 1.0), (1.0, 2.0)), slopes=(1.0,))


@pytest.mark.validation
def test_c_zoom_02_the_walls_against_their_closed_forms_and_the_library():
    w = angle_transformer_wall(1.0, 30.0, 70.0)
    at = build_angle_transformer(Scene(), 30.0, 70.0, 1.0)
    p = w.flat_points - 1
    assert (w.r[p], w.z[p]) == pytest.approx(at["P"], abs=1e-12)
    assert (w.r[-1], w.z[-1]) == pytest.approx(at["A"], abs=1e-12)
    assert w.big_width == pytest.approx(math.sin(math.radians(70.0)) / math.sin(math.radians(30.0)), rel=1e-12)
    c = cpc_wall(3.0, 30.0)
    assert c.flat_points == 0 and c.big_width == pytest.approx(6.0, rel=1e-12)
    assert c.length == pytest.approx((3.0 + 6.0) / 2.0 / math.tan(math.radians(30.0)), rel=1e-12)
    for wall in (w, c):
        z, r, k = map(np.asarray, (wall.z, wall.r, wall.slope))
        inner = slice(wall.flat_points + 1, -1)
        assert np.max(np.abs(np.gradient(r, z)[inner] - k[inner])) < 1e-3
    with pytest.raises(ValueError, match="narrow < wide"):
        angle_transformer_wall(1.0, 40.0, 30.0)
    with pytest.raises(ValueError, match="one slope"):
        Section("s", ((0.0, 1.0), (1.0, 2.0)), slopes=(1.0,))


@pytest.mark.validation
@pytest.mark.parametrize("stack", [(30.0,), (30.0, 20.0)])
def test_c_zoom_02_a_lambertian_strip_leaves_the_stack_within_its_last_angle(stack):
    """A CPC to theta1, then a theta1-theta2 transformer on it: the 3 mm strip's light leaves within the last angle."""
    walls, width, wide = [], 3.0, 90.0
    for th in stack:
        w = angle_transformer_wall(width, th, wide)
        walls.append(w.section(f"s{len(walls)}"))
        width, wide = w.big_width, th
    r = NestedReflector(tuple(walls), source_radius=1.5)
    scene = Scene()
    for m in r.mirrors_2d(scene, 0.0):
        scene.add_object(m)
    rays = IlluminatorSetup().rays((0.0, 0.0), 90.0, n_rays=3000, dim=2, seed=5)
    p, d, f = trace_setup_2d(scene, rays)
    up = d[:, 1] > 0
    angle = np.degrees(np.abs(np.arctan2(d[up, 0], d[up, 1])))
    assert f[up].sum() / f.sum() > 0.999                              # all of it forward
    assert f[up][angle <= stack[-1] + 0.5].sum() / f[up].sum() > 0.995


@pytest.mark.validation
def test_c_zoom_02_a_truncated_wall_lies_on_the_wall():
    """Cut at any length, the wall keeps its points up to there and ends on the wall itself: the cut
    point and its slope match a finely sampled copy of the same wall, and the big aperture is the
    cut's width."""
    coarse = angle_transformer_wall(6.5, 13.75, 27.5)
    fine = angle_transformer_wall(6.5, 13.75, 27.5, samples=4000)
    for share in (0.3, 0.59, 0.67, 0.95):
        cut = coarse.truncated(share * coarse.length)
        assert cut.length == pytest.approx(share * coarse.length, abs=1e-12)
        assert cut.big_width == pytest.approx(2 * cut.r[-1], abs=1e-12)
        assert cut.r[-1] == pytest.approx(float(np.interp(cut.length, fine.z, fine.r)), abs=2e-4)
        assert cut.slope[-1] == pytest.approx(float(np.interp(cut.length, fine.z, fine.slope)), abs=2e-3)
        assert all(a < b for a, b in zip(cut.z, cut.z[1:]))
        assert cut.z[:-1] == coarse.z[:len(cut.z) - 1]
        assert cut.small_width == coarse.small_width and cut.narrow_deg == coarse.narrow_deg
        assert len(cut.section("cut").profile) == len(cut.z)
    assert coarse.truncated(coarse.length) is coarse
    with pytest.raises(ValueError):
        coarse.truncated(1.01 * coarse.length)
    with pytest.raises(ValueError):
        coarse.truncated(0.0)
