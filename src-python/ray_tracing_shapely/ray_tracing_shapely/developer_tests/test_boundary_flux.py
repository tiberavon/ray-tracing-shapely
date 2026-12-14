"""
Python-specific module: test the 2D boundary flux and the full-sphere far field (C-FLUX-01, C-FAR-01)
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
Where a 2D trace's light ends, from the trace alone, and a far-field tally over
the whole sphere.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.boundary_flux import far_field_2d, trace_boundary_flux
from ray_tracing_shapely.analysis.far_field import FarFieldTally, beam_metrics
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs import Glass, SingleRay
from ray_tracing_shapely.core.scene_objs.blocker.blocker import Blocker
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam

N = 1.5


def _slab(depth=None):
    scene = Scene()
    scene.min_brightness_exp = 14
    if depth is not None:
        scene.max_ray_depth = depth
    g = Glass(scene, {'path': [{'x': 0, 'y': -50}, {'x': 10, 'y': -50}, {'x': 10, 'y': 50}, {'x': 0, 'y': 50}],
                      'refIndex': N})
    g.name = 'slab'
    scene.add_object(g)
    scene.add_object(SingleRay(scene, {'p1': {'x': -10, 'y': 0}, 'p2': {'x': -5, 'y': 0}, 'brightness': 1.0}))
    return scene


def test_c_flux_01_a_slab_s_fresnel_shares():
    """Normal incidence: R = ((n-1)/(n+1))^2 at each face; out through the far face T^2/(1-R^2), back out
    through the near face from inside T^2 R/(1-R^2), and R reflected at the entrance."""
    _, bf = trace_boundary_flux(_slab())
    r = ((N - 1) / (N + 1)) ** 2
    t = 1 - r
    assert bf.closes and bf.launched == pytest.approx(1.0)
    assert bf.out_through['slab']['S1'] == pytest.approx(t * t / (1 - r * r), abs=1e-10)
    assert bf.out_through['slab']['S3'] == pytest.approx(t * t * r / (1 - r * r), abs=1e-10)
    assert bf.escaped == pytest.approx(1.0, abs=1e-10) and bf.dropped < 1e-10
    assert bf.escaped == pytest.approx(r + sum(bf.out_through['slab'].values()), abs=1e-12)


def test_c_flux_01_every_end_is_booked():
    r = ((N - 1) / (N + 1)) ** 2
    _, bf = trace_boundary_flux(_slab(depth=2))       # two interactions: in, and out; the reflection inside stops
    assert bf.closes and bf.depth_limited == pytest.approx((1 - r) * r, abs=1e-12)
    assert bf.out_through['slab'] == {'S1': pytest.approx((1 - r) ** 2, abs=1e-12)}
    scene = _slab()
    b = Blocker(scene, {'p1': {'x': 20, 'y': -5}, 'p2': {'x': 20, 'y': 5}})
    b.name = 'stop'
    scene.add_object(b)
    _, bf = trace_boundary_flux(scene)
    assert bf.closes and bf.absorbed['stop'] == pytest.approx((1 - r) ** 2 / (1 - r * r), abs=1e-10)
    scene = _slab()
    scene.min_brightness_exp = 1                                 # a floor of 0.1: the second reflections go
    _, bf = trace_boundary_flux(scene)
    assert bf.closes and bf.dropped > 0.0


def test_c_flux_01_the_2d_far_field_covers_the_circle():
    scene = Scene()
    scene.ray_density = 1.0
    b = Beam(scene)
    b.p1, b.p2 = {'x': 0, 'y': -1}, {'x': 0, 'y': 1}
    b.emisAngle, b.lambert, b.brightness = 180, False, 1.0      # emits over +x, a half circle
    scene.add_object(b)
    _, bf = trace_boundary_flux(scene)
    theta, flux = far_field_2d(bf, axis_deg=0.0, bin_deg=10.0)
    assert theta[0] == -175.0 and theta[-1] == 175.0 and flux.sum() == pytest.approx(bf.escaped)
    assert flux[np.abs(theta) > 90].sum() == pytest.approx(0.0, abs=1e-12)
    assert flux[np.abs(theta) < 90].sum() == pytest.approx(bf.launched)
    _, back = far_field_2d(bf, axis_deg=180.0, bin_deg=10.0)    # seen from the other way, all of it behind
    assert back[np.abs(theta) < 90].sum() == pytest.approx(0.0, abs=1e-12)


def test_c_far_01_a_full_sphere_tally():
    rng = np.random.default_rng(4)
    d = rng.normal(size=(20000, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)                 # isotropic: half of it backwards
    full, half = FarFieldTally.empty(1.0, 12, max_deg=180), FarFieldTally.empty(1.0, 12)
    for t in (full, half):
        t.add_rays(d, np.full(len(d), 1.0 / len(d)))
        t.source_w = 1.0
    assert full.binned_w == pytest.approx(1.0) and full.losses.get('backward', 0.0) == 0.0
    assert full.forward_w == pytest.approx(half.forward_w) and full.backward_w == pytest.approx(half.backward_w)
    fh = full.forward_half()
    assert np.array_equal(fh.flux, half.flux) and fh.losses['backward'] == pytest.approx(half.losses['backward'])
    a, b = beam_metrics(full), beam_metrics(half)
    assert a.keys() == b.keys() and all(a[k] == b[k] or (a[k] != a[k] and b[k] != b[k]) for k in a)   # NaN = NaN
    _, cut = full.cut_w_sr()
    assert cut.mean() == pytest.approx(1 / (4 * math.pi), rel=0.05)    # isotropic: 1/(4 pi) W/sr everywhere
    back = FarFieldTally.from_dict(full.to_dict())
    assert back.max_deg == 180 and np.array_equal(back.flux, full.flux)
    old = half.to_dict()
    old.pop('max_deg')
    assert FarFieldTally.from_dict(old).max_deg == 90                   # a stored tally without it: 0-90
    assert (full + full).binned_w == pytest.approx(2.0)
    with pytest.raises(ValueError, match="bins differ"):
        full + half
    with pytest.raises(ValueError, match="max_deg is 90 or 180"):
        FarFieldTally.empty(1.0, 12, max_deg=120)
