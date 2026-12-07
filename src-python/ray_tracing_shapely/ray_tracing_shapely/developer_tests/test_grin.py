"""
Python-specific module: test grin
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
Rays in a medium of varying index, in (x, p) (C-GRIN-01, C-GRIN-02)
===============================================================================
- C-GRIN-01: a uniform medium gives straight lines, |p| = n and an optical
  path n s, to rounding, in 2D and 3D;
- C-GRIN-02: Maxwell's fish-eye takes every ray from P through its inverse
  point with one optical path (pi n0 R / 2), converging as ds^4; a parabolic
  medium gives exact sines crossing the axis every pi p_a / (n0 g); an
  event lands on its surface;
- the reduced medium: a skew ray of a medium of revolution, traced in its
  meridian half-plane with n* = sqrt(n^2 - h^2 / rho^2), is the 3D ray's
  (rho, z) at equal sigma: a uniform medium's straight line (turning at its
  closest approach), the fish-eye's 3D ray.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements import grin as G


def test_c_grin_01_a_uniform_medium_gives_straight_lines():
    for dim, x0, d0 in ((2, [0.3, -1.0], [1.0, 2.0]), (3, [0.0, 0.5, 1.0], [1.0, 2.0, 2.0])):
        path = G.trace_grin(G.uniform_medium(1.5, dim), x0, d0, ds=0.07, s_max=10.0)
        t = np.asarray(d0) / np.linalg.norm(d0)
        assert path.ended == "s_max" and path.s[-1] == pytest.approx(10.0, rel=1e-13)
        assert np.abs(path.points - (np.asarray(x0) + path.s[:, None] * t)).max() < 1e-12
        assert path.max_drift < 1e-12 and np.allclose(path.opl, 1.5 * path.s, rtol=1e-13)


def _fish_eye_errors(ds):
    fe, P = G.maxwell_fish_eye(2.0, 1.0, 2), np.array([0.5, 0.0])
    image = -P / (P @ P)
    miss, opl = [], []
    for a in range(30, 335, 25):
        t = math.radians(a)
        path = G.trace_grin(fe, P, [math.cos(t), math.sin(t)], ds=ds, s_max=100.0,
                            stop=lambda x, p: (x - image) @ p, stop_direction=1)       # closest approach
        assert path.ended == "event"
        miss.append(np.linalg.norm(path.end - image))
        opl.append(abs(path.opl[-1] - math.pi))                                         # π n0 R / 2
    return max(miss), max(opl)


def test_c_grin_02_the_fish_eye_images_a_point_on_its_inverse():
    coarse, fine = _fish_eye_errors(0.02), _fish_eye_errors(0.01)
    assert fine[0] < 1e-6 and fine[1] < 1e-7
    assert coarse[0] / fine[0] > 10.0 and coarse[1] / fine[1] > 10.0                    # as ds⁴


def test_c_grin_02_a_parabolic_medium_gives_sines():
    n0, g = 1.6, 0.5
    for dim in (2, 3):
        for deg in (5.0, 20.0, 35.0):
            t = math.radians(deg)
            d0 = [math.sin(t), math.cos(t)] if dim == 2 else [math.sin(t), 0.0, math.cos(t)]
            path = G.trace_grin(G.parabolic_medium(n0, g, dim=dim), np.zeros(dim), d0, ds=0.01, s_max=30.0)
            pa = n0 * math.cos(t)
            want = n0 * math.sin(t) / (n0 * g) * np.sin(n0 * g * path.points[:, -1] / pa)
            assert np.abs(path.points[:, 0] - want).max() < 1e-9 and path.max_drift < 1e-11
            back = G.trace_grin(G.parabolic_medium(n0, g, dim=dim), np.zeros(dim), d0, ds=0.01, s_max=30.0,
                                stop=lambda x, p: x[0], stop_direction=-1)              # it crosses the axis
            assert back.ended == "event" and abs(back.end[0]) < 1e-12
            assert back.end[-1] == pytest.approx(math.pi * pa / (n0 * g), rel=1e-10)


def _meridian(med3):
    def lift(x):
        return np.array([x[0], 0.0, x[1]])
    return G.Medium(lambda x: med3.n2(lift(x)), lambda x: med3.half_grad_n2(lift(x))[[0, 2]], 2, med3.name)


def _meridian_start(x0, p0):
    rho = math.hypot(x0[0], x0[1])
    return [rho, x0[2]], [(x0[0] * p0[0] + x0[1] * p0[1]) / rho, p0[2]], x0[0] * p0[1] - x0[1] * p0[0]


def test_a_skew_ray_is_its_reduced_medium_trace():
    n = 1.5
    x0, d0 = np.array([0.4, 0.0, 0.1]), np.array([-0.6, 0.5, 0.3])                    # inward: it turns
    p0 = d0 / np.linalg.norm(d0) * n
    start, mom, h = _meridian_start(x0, p0)
    red = G.reduced_medium(_meridian(G.uniform_medium(n, 3)), h)
    errs = []
    for ds in (0.01, 0.005):
        path = G.trace_grin(red, start, mom, ds=ds, s_max=2.0)
        line = x0 + path.sigma[:, None] * p0                                          # dx/dσ = p
        errs.append(np.abs(path.points[:, 0] - np.hypot(line[:, 0], line[:, 1])).max())
        assert np.abs(path.points[:, 1] - line[:, 2]).max() < 1e-12                  # z: p_z is constant
    assert errs[1] < 1e-7 and errs[0] / errs[1] > 12.0                                # n* is not uniform: ds⁴
    closest = abs(h) / math.hypot(p0[0], p0[1])                                       # the line's, |h| / |p_xy|
    assert path.points[:, 0].min() >= closest - 1e-12 and path.points[:, 0].min() < closest * (1 + 1e-3)
    assert path.points[0, 0] > closest and path.points[-1, 0] > closest                 # in, and out again
    assert closest >= abs(h) / n                                                        # never inside the caustic
    fe3 = G.maxwell_fish_eye(2.0, 1.0, 3)
    x0, d0 = np.array([0.4, 0.0, 0.1]), np.array([0.2, 0.7, 0.3])
    p0 = d0 / np.linalg.norm(d0) * fe3.n(x0)
    start, mom, h = _meridian_start(x0, p0)
    at_z = lambda x, p: x[-1] - 0.45                                       # noqa: E731  (it tops out at 0.52)
    ray = G.trace_grin(fe3, x0, d0, ds=0.002, s_max=5.0, stop=at_z)
    red = G.trace_grin(G.reduced_medium(_meridian(fe3), h), start, mom, ds=0.002, s_max=5.0, stop=at_z)
    assert ray.ended == red.ended == "event"
    assert red.end[0] == pytest.approx(math.hypot(ray.end[0], ray.end[1]), abs=1e-9)
    assert red.sigma[-1] == pytest.approx(ray.sigma[-1], abs=1e-9)


def test_an_index_and_its_differenced_gradient():
    fe = G.maxwell_fish_eye(2.0, 1.0, 2)
    by_fd = G.medium_from_index(lambda x: 2.0 / (1.0 + x @ x), dim=2)
    by_hand = G.medium_from_index(lambda x: 2.0 / (1.0 + x @ x), lambda x: -4.0 * x / (1.0 + x @ x) ** 2, dim=2)
    for x in ([0.3, -0.2], [1.5, 0.7], [0.0, 0.0]):
        x = np.array(x)
        assert np.allclose(by_hand.half_grad_n2(x), fe.half_grad_n2(x), rtol=1e-14, atol=1e-15)
        assert np.allclose(by_fd.half_grad_n2(x), fe.half_grad_n2(x), rtol=1e-8, atol=1e-9)
    a = G.trace_grin(fe, [0.5, 0.0], [0.0, 1.0], ds=0.01, s_max=2.0)
    b = G.trace_grin(by_fd, [0.5, 0.0], [0.0, 1.0], ds=0.01, s_max=2.0)
    assert np.abs(a.points - b.points).max() < 1e-7


def test_refusals():
    m = G.uniform_medium(1.5, 2)
    for kw in [dict(x0=[0, 0, 0]), dict(p0=[0.0, 0.0]), dict(ds=0.0), dict(s_max=-1.0), dict(stop_direction=2)]:
        args = dict(x0=[0.0, 0.0], p0=[1.0, 0.0], ds=0.1, s_max=1.0) | kw
        with pytest.raises(G.GrinError):
            G.trace_grin(m, **args)
    with pytest.raises(G.GrinError, match="n²"):
        G.trace_grin(G.parabolic_medium(1.5, 1.0), [2.0, 0.0], [0.0, 1.0], ds=0.1, s_max=1.0)
    for bad in [lambda: G.uniform_medium(0.0), lambda: G.uniform_medium(1.0, 4),
                lambda: G.reduced_medium(G.uniform_medium(1.0, 3), 0.1),
                lambda: G.parabolic_medium(1.5, 1.0, axis=[0.0, 0.0])]:
        with pytest.raises(G.GrinError):
            bad()
