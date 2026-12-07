"""
Python-specific module: test manufacturing finishes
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
A rough face's Harvey scatter and a glass's bulk haze, traced (C-MFG-17)
===============================================================================
- the Harvey fan: its cells' weights sum to one, peak at the specular direction, and its TIS at
  normal incidence is Schaub's eq. 3.28;
- a ray through a slab with a Harvey exit face: the specular ray keeps 1 - TIS, the fan the TIS,
  and the rays the face makes carry what arrived;
- a ray through a slab with haze: the direct ray keeps exp(-μ L), the rest leaves the segment's
  midpoint as haze rays, and together they carry what arrived;
- a stray scan with both closes, and names the events ``scatter`` and ``haze``.
"""

import math

import pytest

from ray_tracing_shapely.analysis.stray import Event, stray_scan
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs import Glass, SingleRay
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.manufacturing.finishes import (HAZE_TEST_THICKNESS_MM, BulkHaze,
                                                                       HarveyFinish)
from ray_tracing_shapely.optical_elements.manufacturing.scatter import tis
from ray_tracing_shapely.optical_elements.manufacturing.sourced import ManufacturingError

N = 1.5
T = 10.0           # the slab's thickness, x in [0, T]
EXIT = 1           # the slab's path entry where its exit face (x = T) starts


def _slab(partial=False, finish=None, haze=None, depth=3):
    scene = Scene()
    scene.min_brightness_exp = 12
    scene.max_ray_depth = depth       # the first hits are what is checked: a rectangle traps rays by TIR
    g = Glass(scene, {'path': [{'x': 0, 'y': -50}, {'x': T, 'y': -50}, {'x': T, 'y': 50}, {'x': 0, 'y': 50}],
                      'refIndex': N, 'partialReflect': partial})
    g.name = 'slab'
    if finish is not None:
        g.edge_finishes = {EXIT: finish}
    if haze is not None:
        g.bulk_scatter = haze
    scene.add_object(g)
    return scene


def _one_ray(scene):
    scene.add_object(SingleRay(scene, {'p1': {'x': -10, 'y': 0}, 'p2': {'x': -5, 'y': 0}, 'brightness': 1.0}))
    segs = Simulator(scene, max_rays=200_000).run()
    inside = next(s for s in segs if s.interaction_type == 'refract' and s.p1['x'] < 1e-9)   # entry to exit
    children = [s for s in segs if s.parent_uuid == inside.uuid]   # what the exit face (and the bulk) made of it
    direct = [s for s in children if s.interaction_type == 'refract' and abs(s.p2['y'] - s.p1['y']) < 1e-9]
    return inside, children, direct


def test_the_harvey_fan():
    f = HarveyFinish(40.0, l=0.01, s=-2.0)
    for beta0 in (0.0, 0.3, -0.95):
        cells = f.cells(beta0)
        assert sum(w for _, w in cells) == pytest.approx(1.0, abs=1e-12)
        assert all(-1.0 <= b <= 1.0 for b, _ in cells)
        peak = max(cells, key=lambda c: c[1])
        assert abs(peak[0] - beta0) < f.l
    left = [w for b, w in f.cells(0.0) if b < -1e-9]
    right = [w for b, w in f.cells(0.0) if b > 1e-9]
    assert sum(left) == pytest.approx(sum(right), rel=1e-9)        # symmetric about the normal
    # at normal incidence the transmitted TIS is Schaub's eq. 3.28; the reflected one [4π n σ / λ]²
    r, t = f.tis(1.0, N, 1.0, 450.0)
    assert t == pytest.approx(tis(40.0, 0.45, N), rel=1e-12)
    assert r == pytest.approx((4 * math.pi * 40e-4 / 0.45) ** 2, rel=1e-12)
    assert f.tis(N, 1.0, 0.5, 540.0)[1] == 0.0                     # past the critical angle: nothing crosses
    for bad in (dict(sigma_angstrom=-1.0), dict(sigma_angstrom=40.0, l=0.0), dict(sigma_angstrom=40.0, s=1.0)):
        with pytest.raises(ManufacturingError):
            HarveyFinish(**bad)


def test_c_mfg_17_a_harvey_face_scatters_its_tis_and_loses_nothing():
    f = HarveyFinish(200.0, l=0.01, s=-2.0)            # rough, so the scatter is well above the floor
    _, t = f.tis(N, 1.0, 1.0, 540.0)
    inside, children, direct = _one_ray(_slab(finish=f))
    assert inside.total_brightness == pytest.approx(1.0)
    assert len(direct) == 1 and direct[0].total_brightness == pytest.approx(1.0 - t, rel=1e-12)
    scattered = [s for s in children if s.interaction_type == 'scatter']
    assert len(scattered) > 10 and sum(s.total_brightness for s in scattered) == pytest.approx(t, rel=1e-9)
    assert sum(s.total_brightness for s in children) == pytest.approx(1.0, abs=1e-12)
    # with partial reflection the reflected branch scatters too, and still nothing is lost
    inside, children, _ = _one_ray(_slab(partial=True, finish=f))
    assert {s.interaction_type for s in children} == {'refract', 'reflect', 'scatter'}
    assert sum(s.total_brightness for s in children) == pytest.approx(inside.total_brightness, rel=1e-12)


def test_c_mfg_17_haze_takes_exp_minus_mu_l_and_loses_nothing():
    h = BulkHaze(0.02)
    assert h.thickness == HAZE_TEST_THICKNESS_MM.value == 3.2 and HAZE_TEST_THICKNESS_MM.mark == 'assumed'
    assert h.mu == pytest.approx(-math.log(0.98) / 3.2)
    inside, children, direct = _one_ray(_slab(haze=h))
    assert len(direct) == 1 and direct[0].total_brightness == pytest.approx(math.exp(-h.mu * T), rel=1e-12)
    hazy = [s for s in children if s.interaction_type == 'haze']
    assert len(hazy) == h.rays and all(s.p1['x'] == pytest.approx(T / 2) for s in hazy)    # from the midpoint
    assert sum(s.total_brightness for s in children) == pytest.approx(inside.total_brightness, rel=1e-12)
    for bad in (dict(haze=1.0), dict(haze=0.01, thickness=0.0), dict(haze=0.01, rays=0)):
        with pytest.raises(ManufacturingError):
            BulkHaze(**bad)


def test_a_scan_with_both_closes_and_names_them():
    scene = _slab(partial=True, finish=HarveyFinish(100.0), haze=BulkHaze(0.03, rays=6), depth=6)
    scene.add_object(Beam(scene, {'p1': {'x': -10, 'y': -5}, 'p2': {'x': -10, 'y': 5}, 'brightness': 1.0}))
    design = [[('slab', '', 'refract'), ('slab', '', 'refract')]]    # a bare Glass names no faces
    sc = stray_scan(scene, [[40.0, 60.0], [40.0, -60.0]], design=design)
    assert sc.closes
    kinds = {e.kind for p in sc.paths for e in p.events}
    assert {'scatter', 'haze'} <= kinds
    assert sc.paths[0].events == (Event('slab', '', 'refract'), Event('slab', '', 'refract'))
