"""
Python-specific module: test skew trace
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
A 3D ray traced in a revolved or extruded element's 2D section (C-GRIN-03)
===============================================================================
- a skew ray through a revolved singlet, traced in its section with
  n* = sqrt(n^2 - h^2 / rho^2), is the closed-form 3D trace (straight lines,
  spheres): the same faces, points, directions and optical path, to rounding;
- through an extruded prism, with n* = sqrt(n^2 - p3^2): the same, through a
  total internal reflection, absorbed at the face with no mechanism;
- turning the ray about the axis turns the trace; the on-axis flux is the
  Fresnel transmittance (1 - 0.04)^2;
- in a graded medium (RK4) the trace converges on the closed form as the step
  near the axis shrinks;
- a ray that misses escapes; the refusals.
The same rays against the 3D bridge's trace of the solid: the bridge's tests
(test_skew_trace_3d.py).
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.generators import Extrude, Free, Revolve
from ray_tracing_shapely.optical_elements.grin import GrinError, uniform_medium
from ray_tracing_shapely.optical_elements.lenses import SingletLens
from ray_tracing_shapely.optical_elements.prisms.equilateral import EquilateralPrism
from ray_tracing_shapely.optical_elements.skew_trace import trace_skew

LENS = dict(radius_front=60.0, radius_back=-20.0, thickness=5.0, semi_diameter=10.0, n=1.5)
AXIS = Revolve((0.0, 0.0), (1.0, 0.0))


def _lens():
    return SingletLens(Scene(), **LENS)


def _refract(d, normal, n1, n2):
    nn = normal if d @ normal < 0 else -normal
    ci = -d @ nn
    eta = n1 / n2
    k = 1.0 - eta * eta * (1.0 - ci * ci)
    if k < 0.0:
        return d + 2.0 * ci * nn, False
    return eta * d + (eta * ci - math.sqrt(k)) * nn, True


def _sphere(o, d, c, r):
    oc = o - c
    b = oc @ d
    t = [x for x in sorted((-b - math.sqrt(b * b - oc @ oc + r * r), -b + math.sqrt(b * b - oc @ oc + r * r)))
         if x > 1e-9][0]
    return o + t * d


def _lens_3d(o, d, a_end):
    """The singlet in 3D, in closed form: front sphere (centre a = 60, R 60), back (a = -15, R 20)."""
    d = d / np.linalg.norm(d)
    c1, c2 = np.array([60.0, 0, 0]), np.array([-15.0, 0, 0])
    h1 = _sphere(o, d, c1, 60.0)
    d1, _ = _refract(d, (h1 - c1) / 60.0, 1.0, 1.5)
    h2 = _sphere(h1, d1, c2, 20.0)
    d2, _ = _refract(d1, (h2 - c2) / 20.0, 1.5, 1.0)
    e = h2 + (a_end - h2[0]) / d2[0] * d2
    opl = np.linalg.norm(h1 - o) + 1.5 * np.linalg.norm(h2 - h1) + np.linalg.norm(e - h2)
    return [h1, h2], e, d2, opl


@pytest.mark.parametrize("start, direction", [((-20.0, 3.0, 4.0), (1.0, -0.1, -0.15)),
                                              ((-2.0, 2.0, 0.3), (1.0, -0.5, 0.0)),
                                              ((-10.0, -6.0, 1.0), (1.0, 0.4, 0.2))])
def test_c_grin_03_a_skew_ray_through_a_revolved_lens_is_the_3d_ray(start, direction):
    start, direction = np.array(start), np.array(direction)
    tr = trace_skew(_lens(), start, direction, generator=AXIS, end=lambda q: q[0] - 40.0)
    hits, e, d2, opl = _lens_3d(start, direction, 40.0)
    assert tr.generator == "revolve" and tr.ended == "end" and tr.labels == ("S1", "S2")
    assert [ev.kind for ev in tr.events] == ["refract", "refract"]
    assert max(np.abs(ev.point - h).max() for ev, h in zip(tr.events, hits)) < 1e-12
    assert np.abs(tr.end - e).max() < 1e-11 and np.abs(tr.end_direction - d2).max() < 1e-13
    assert tr.opl == pytest.approx(opl, abs=1e-10)
    r = start - np.array([0.0, 0.0, 0.0])
    p = direction / np.linalg.norm(direction)
    assert tr.invariant == pytest.approx(np.cross(r, p)[0], abs=1e-14)       # h about the a axis


def _prism_3d(prism, o, d):
    ring = [np.array(s.start) for s in prism.spans]
    inside, n1, hits = False, 1.0, []
    d = d / np.linalg.norm(d)
    for _ in range(3):
        best = None
        for k in range(len(ring)):
            a, b = ring[k], ring[(k + 1) % len(ring)]
            e = b - a
            nrm = np.array([e[1], -e[0], 0.0]) / np.linalg.norm(e)
            if abs(d @ nrm) < 1e-15:
                continue
            t = ((np.r_[a, 0.0] - o) @ nrm) / (d @ nrm)
            p = o + t * d
            if t > 1e-9 and 0.0 <= ((p[:2] - a) @ e) / (e @ e) <= 1.0 and (best is None or t < best[0]):
                best = (t, p, nrm)
        _, p, nrm = best
        d, crossed = _refract(d, nrm, n1, 1.0 if inside else 1.5)
        if crossed:
            inside, n1 = not inside, (1.0 if inside else 1.5)
        o = p
        hits.append(p)
    return hits


def test_c_grin_03_an_extruded_prism_through_tir_to_its_absorbing_base():
    prism = EquilateralPrism(Scene(), side_length=10.0, position=(0.0, 0.0), n=1.5)
    start, direction = np.array([-15.0, 1.0, 0.0]), np.array([1.0, 0.1, 0.6])
    tr = trace_skew(prism, start, direction, generator=Extrude(20.0))
    assert tr.generator == "extrude" and tr.invariant == pytest.approx(1.0 * 0.6 / np.linalg.norm(direction))
    assert [(ev.label, ev.kind) for ev in tr.events] == [("E", "refract"), ("X", "tir"), ("B", "absorb")]
    assert tr.ended == "absorbed" and tr.flux == 0.0
    hits = _prism_3d(prism, start, direction)
    assert max(np.abs(ev.point - h).max() for ev, h in zip(tr.events, hits)) < 1e-12


def test_turning_the_ray_about_the_axis_turns_the_trace_and_the_flux_is_fresnels():
    lens = _lens()
    start, direction = np.array([-20.0, 3.0, 4.0]), np.array([1.0, -0.1, -0.15])
    a = 0.7
    R = np.array([[1.0, 0.0, 0.0], [0.0, math.cos(a), -math.sin(a)], [0.0, math.sin(a), math.cos(a)]])
    one = trace_skew(lens, start, direction, generator=AXIS, end=lambda q: q[0] - 40.0)
    two = trace_skew(lens, R @ start, R @ direction, generator=AXIS, end=lambda q: q[0] - 40.0)
    assert np.abs(R @ one.end - two.end).max() < 1e-11 and two.invariant == pytest.approx(one.invariant, abs=1e-14)
    axial = trace_skew(lens, np.array([-20.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0]), generator=AXIS)
    assert axial.invariant == 0.0 and axial.flux == pytest.approx((1.0 - 0.04) ** 2, rel=1e-12)
    plain = trace_skew(lens, start, direction, generator=AXIS, fresnel=False)
    assert plain.flux == 1.0 and one.flux < 1.0 and plain.ended == "escaped"


def test_a_graded_medium_converges_on_the_closed_form():
    lens = _lens()
    start, direction = np.array([-2.0, 2.0, 0.03]), np.array([1.0, -0.5, 0.0])
    exact = trace_skew(lens, start, direction, generator=AXIS, end=lambda q: q[0] - 40.0)
    err = []
    for near in (0.05, 0.025):
        g = trace_skew(lens, start, direction, generator=AXIS, medium=uniform_medium(1.5), ds=0.05,
                       near_axis=near, end=lambda q: q[0] - 40.0)
        assert g.labels == exact.labels
        err.append(np.abs(g.end - exact.end).max())
    assert err[1] < 2e-9 and err[0] / err[1] > 8.0


def test_a_ray_that_misses_escapes_and_the_refusals():
    lens = _lens()
    miss = trace_skew(lens, np.array([-20.0, 30.0, 0.0]), np.array([1.0, 0.0, 0.0]), generator=AXIS)
    assert miss.ended == "escaped" and miss.events == ()
    with pytest.raises(GrinError, match="revolve or an extrude"):
        trace_skew(lens, np.zeros(3), np.array([1.0, 0.0, 0.0]), generator=Free())
    with pytest.raises(GrinError, match="not zero"):
        trace_skew(lens, np.array([-20.0, 0.0, 0.0]), np.zeros(3), generator=AXIS)
    with pytest.raises(GrinError, match="3-vectors"):
        trace_skew(lens, np.zeros(2), np.array([1.0, 0.0]), generator=AXIS)
