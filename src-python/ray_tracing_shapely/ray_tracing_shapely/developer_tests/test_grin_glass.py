"""
Python-specific module: test grin glass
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
GRIN glasses in the 2D scene: GrinGlass, CircleGrinGlass (C-GRIN-04)
===============================================================================
Contract: C-GRIN-04. Upstream's Euler stepper is checked against upstream's own scenes by the
conformance tool (dev_doc/tools/upstream.py, in Guards); these check the parsing, the stepper
selection, and the RK4 stepper against `trace_grin` (C-GRIN-01) on a flat and a curved exit.
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.core.scene_objs import BaseGrinGlass, CircleGrinGlass, GrinGlass, SingleRay
from ray_tracing_shapely.core.scene_objs.base_grin_glass import euler_step
from ray_tracing_shapely.optical_elements.grin import medium_from_index, trace_grin
from ray_tracing_shapely.optical_elements.grin_steppers import rk4_step

SLAB = [{'x': 0, 'y': -50}, {'x': 200, 'y': -50}, {'x': 200, 'y': 50}, {'x': 0, 'y': 50}]


def _slab(method, step):
    """A ray along y = 20 into a slab of n = 1.5 − 1e-4 y², x in [0, 200]."""
    scene = Scene()
    glass = GrinGlass(scene, {'type': 'GrinGlass', 'path': [dict(p) for p in SLAB], 'refIndexFn': '1.5-0.0001y^2',
                              'stepSize': step, 'partialReflect': False})
    glass.method = method
    scene.add_object(glass)
    scene.add_object(SingleRay(scene, {'type': 'SingleRay', 'p1': {'x': -20, 'y': 20}, 'p2': {'x': -10, 'y': 20}}))
    sim = Simulator(scene, max_rays=10_000)
    sim.run()
    assert glass.error is None
    segs = sim.ray_segments
    out = next(s for s in segs if s.interaction_type == 'refract' and s.p1['x'] > 199)
    inside = [s for s in segs if s.interaction_type == 'grin' or (s.interaction_type == 'refract' and s.p1['x'] < 1)]
    opl = sum(s.medium_index * math.dist((s.p1['x'], s.p1['y']), (s.p2['x'], s.p2['y'])) for s in inside)
    d = np.array([out.p2['x'] - out.p1['x'], out.p2['y'] - out.p1['y']])
    return out.p1['y'], d[1] / np.linalg.norm(d), opl, segs


def _slab_reference():
    med = medium_from_index(lambda x: 1.5 - 1e-4 * x[1] ** 2, lambda x: np.array([0.0, -2e-4 * x[1]]))
    ref = trace_grin(med, [0.0, 20.0], [1.0, 0.0], ds=0.01, s_max=1e3, stop=lambda x, p: x[0] - 200, stop_direction=1)
    return ref.end[1], ref.end_momentum[1], ref.opl[-1]


def test_index_parsed_differentiated_and_moved_to_the_origin():
    """n, ∂n/∂x and ∂n/∂y from the LaTeX, relative to `origin`; \\exp keeps its x."""
    scene = Scene()
    g = CircleGrinGlass(scene, {'type': 'CircleGrinGlass', 'p1': {'x': 5, 'y': -2}, 'p2': {'x': 55, 'y': -2},
                                'refIndexFn': '1+0.5\\exp\\left(-\\frac{x^2+y^2}{50^2}\\right)',
                                'origin': {'x': 5, 'y': -2}})
    assert g.error is None
    x, y = 20.0, 7.0
    u, v = x - 5, y + 2
    e = math.exp(-(u * u + v * v) / 2500)
    assert g.fn_p(x=x, y=y, z=540) == pytest.approx(1 + 0.5 * e, rel=1e-14)
    assert g.fn_p_der_x(x=x, y=y, z=540) == pytest.approx(-u / 2500 * e, rel=1e-12)
    assert g.fn_p_der_y(x=x, y=y, z=540) == pytest.approx(-v / 2500 * e, rel=1e-12)
    # upstream's default index, and a wavelength-dependent one (\lambda is z, in nm)
    assert CircleGrinGlass(scene, {'type': 'CircleGrinGlass', 'p1': {'x': 0, 'y': 0}, 'p2': {'x': 1, 'y': 0}}
                           ).fn_p(x=0, y=0, z=540) == pytest.approx(2.0)
    c = CircleGrinGlass(scene, {'type': 'CircleGrinGlass', 'p1': {'x': 0, 'y': 0}, 'p2': {'x': 1, 'y': 0},
                                'refIndexFn': '1.5+\\frac{0.2}{\\left(0.001\\lambda\\right)^2}'})
    assert c.fn_p(x=0, y=0, z=500) == pytest.approx(1.5 + 0.2 / 0.25)


def test_stepper_selected_by_name():
    """'rk4' by default, 'euler' upstream's, others registered; an unknown name is refused."""
    scene = Scene()
    g = GrinGlass(scene, {'type': 'GrinGlass', 'path': [dict(p) for p in SLAB]})
    assert g.method == 'rk4'
    g.method = 'euler'
    assert g.method == 'euler'
    with pytest.raises(ValueError, match="no GRIN stepper 'rk45'"):
        g.method = 'rk45'
    assert {'euler', 'rk4'} <= set(BaseGrinGlass.steppers)
    # the 'method' is not written to a scene file: upstream's keys only
    assert 'method' not in g.serialize()


def test_steppers_follow_the_interface():
    """Euler: the tangent turns by h(∇n − (∇n·t)t)/n at the start; RK4: exact in a uniform medium."""
    n_fn = lambda x, y: 1.5 + 0.01 * y  # noqa: E731
    grad = lambda x, y: (0.0, 0.01)  # noqa: E731
    (x1, y1), (tx, ty), opl = euler_step((0.0, 0.0), (1.0, 0.0), 2.0, n_fn, grad)
    assert (tx, ty) == pytest.approx((1.0, 2.0 * 0.01 / 1.5))
    assert (x1, y1) == pytest.approx((2.0, 2.0 * ty))
    assert opl == pytest.approx(1.5 * math.hypot(x1, y1))
    (x1, y1), t1, opl = rk4_step((1.0, 2.0), (0.6, 0.8), 5.0, lambda x, y: 1.5, lambda x, y: (0.0, 0.0))
    assert (x1, y1) == pytest.approx((4.0, 6.0), abs=1e-14)
    assert t1 == pytest.approx((0.6, 0.8), abs=1e-15)
    assert opl == pytest.approx(7.5, abs=1e-13)


def test_c_grin_04_upstream_s_euler_steps_are_each_one_step_long():
    y, slope, _, segs = _slab('euler', 4)
    steps = [math.dist((x.p1['x'], x.p1['y']), (x.p2['x'], x.p2['y'])) for x in segs if x.interaction_type == 'grin']
    assert len(steps) == 50 and steps.count(min(steps)) == 1                 # a shorter last one, to the face
    assert all(v == pytest.approx(4.0, abs=1e-12) for v in steps if v != min(steps))
    assert y < 0.0 and slope < 0.0                                         # bent toward the axis and past it


@pytest.mark.validation
def test_c_grin_04_rk4_slab_matches_trace_grin_to_fourth_order():
    """Exit point, exit direction (Snell with the trace's momentum) and optical path, as trace_grin's;
    the error falls as h⁴ (h 2 -> 4: about 16 times)."""
    y_ref, s_ref, opl_ref = _slab_reference()
    y1, s1, opl1, segs = _slab('rk4', 1)
    assert abs(y1 - y_ref) < 1e-7
    assert abs(s1 - s_ref) < 1e-9
    assert abs(opl1 - opl_ref) < 1e-8
    assert 200 <= sum(s.interaction_type == 'grin' for s in segs) <= 205    # about 201 in arc length, steps of 1
    e2 = abs(_slab('rk4', 2)[0] - y_ref)
    e4 = abs(_slab('rk4', 4)[0] - y_ref)
    assert 10 < e4 / e2 < 25
    # upstream's Euler: first order, far coarser at the same step
    assert abs(_slab('euler', 1)[0] - y_ref) > 0.05


def test_c_grin_04_rk4_exit_on_a_curved_boundary():
    """CircleGrinGlass: the exit found on the curve and refracted along its tangent, as trace_grin
    from the same entry to the circle and Snell's law with its momentum."""
    R, C = 50.0, np.array([10.0, 5.0])

    def n(x):
        return 1 + math.exp(-((x[0] - C[0]) ** 2 + (x[1] - C[1]) ** 2) / 2500)

    def grad(x):
        return -2 * (np.asarray(x) - C) / 2500 * (n(x) - 1)

    scene = Scene()
    g = CircleGrinGlass(scene, {'type': 'CircleGrinGlass', 'p1': {'x': 10, 'y': 5}, 'p2': {'x': 60, 'y': 5},
                                'origin': {'x': 10, 'y': 5}, 'partialReflect': False})
    scene.add_object(g)
    scene.add_object(SingleRay(scene, {'type': 'SingleRay', 'p1': {'x': -100, 'y': 30}, 'p2': {'x': -90, 'y': 31}}))
    sim = Simulator(scene, max_rays=10_000)
    sim.run()
    assert g.error is None
    refracts = [s for s in sim.ray_segments if s.interaction_type == 'refract']
    entry, out = refracts[0], refracts[1]
    ref = trace_grin(medium_from_index(n, grad), [entry.p1['x'], entry.p1['y']], entry.grin_state['t0'],
                     ds=0.01, s_max=1e4, stop=lambda x, p: (x - C) @ (x - C) - R * R, stop_direction=1)
    q, p = ref.end, ref.end_momentum
    normal = (q - C) / R
    pt = p - (p @ normal) * normal
    expected = pt + math.sqrt(1 - pt @ pt) * normal
    d = np.array([out.p2['x'] - out.p1['x'], out.p2['y'] - out.p1['y']])
    assert np.hypot(out.p1['x'] - q[0], out.p1['y'] - q[1]) < 1e-6
    assert np.linalg.norm(d / np.linalg.norm(d) - expected) < 1e-8
    inside = [entry] + [s for s in sim.ray_segments if s.interaction_type == 'grin']
    opl = sum(s.medium_index * math.dist((s.p1['x'], s.p1['y']), (s.p2['x'], s.p2['y'])) for s in inside)
    assert abs(opl - ref.opl[-1]) < 1e-7


def test_web_scene_reads_grin_glasses_and_symbolic_merging():
    """The web loader builds both types, and keeps symbolicBodyMerging."""
    from ray_tracing_shapely.analysis.scene_file import scene_from_web_dict
    data = {'version': 5, 'symbolicBodyMerging': True, 'objs': [
        {'type': 'CircleGrinGlass', 'p1': {'x': 0, 'y': 0}, 'p2': {'x': 10, 'y': 0}},
        {'type': 'GrinGlass', 'path': [dict(p) for p in SLAB], 'refIndexFn': '1.5'}]}
    scene, report = scene_from_web_dict(data)
    assert scene.symbolic_body_merging is True
    assert sorted(type(o).__name__ for o in scene.objs) == ['CircleGrinGlass', 'GrinGlass']
    assert not report['skipped']
