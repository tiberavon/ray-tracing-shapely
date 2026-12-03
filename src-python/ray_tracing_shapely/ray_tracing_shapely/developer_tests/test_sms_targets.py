"""
Python-specific module: test sms targets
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
SMS to any wavefront (Chaves Ch. 9 section 9.5, Fig. 9.2)
===============================================================================
- PointTarget and PlaneTarget give the SMS step exactly what the point and
  plane arguments gave, bit for bit;
- a wavefront given as a curve: a circle about G carrying n rho is the
  point G (path, direction, the step's point), a straight line is the flat
  wavefront; the eikonal of a point source as a target is the point;
- the normals' sign: given normals that turn back are refused, toward
  chooses them;
- the generalised Cartesian oval: from a point's circle to another point's
  circle it is the classic oval; between two arbitrary curved wavefronts every
  point keeps the optical path S and refracts the source's ray into the
  target's.
===============================================================================
"""

import math
import random

import pytest

from ray_tracing_shapely.optical_elements.prisms.nonimaging_geometry import ccoptpt, rfr
from ray_tracing_shapely.optical_elements.prisms.sms_chain import (EikonalTarget, PlaneTarget, PointTarget,
                                                                   SampledWavefront, cartesian_oval, sms_chain_step)


def _circle(centre, rho, a0, a1, k, inward=True, n=1.0):
    pts, nrm = [], []
    for j in range(k):
        a = a0 + (a1 - a0) * j / (k - 1)
        u = (math.cos(a), math.sin(a))
        pts.append((centre[0] + rho * u[0], centre[1] + rho * u[1]))
        nrm.append((-u[0], -u[1]) if inward else u)
    return pts, nrm


def _same(old, new):
    """Both give the same point to the last bit, or both refuse."""
    try:
        a = old()
    except ValueError:
        with pytest.raises(ValueError):
            new()
        return True
    return a == new()


def test_point_and_plane_targets_give_the_old_step_bit_for_bit():
    rng = random.Random(4)
    for _ in range(20):
        kp = (rng.uniform(-1, 1), rng.uniform(1, 2))
        kn = (rng.uniform(-0.3, 0.3), 1.0)
        src = (rng.uniform(-1, 1), rng.uniform(3, 4))
        G = (rng.uniform(-0.5, 0.5), rng.uniform(-3, -2))
        S = math.dist(kp, G) * 1.5 + 0.3
        assert _same(lambda: sms_chain_step(kp, kn, src, 1.0, 1.5, G, None, 1.5, S, "refract", "refract"),
                     lambda: sms_chain_step(kp, kn, src, 1.0, 1.5, PointTarget(G, 1.5), None, 99.0, S, "refract",
                                            "refract"))
        w = (rng.uniform(-0.2, 0.2), -1.0)
        m = math.hypot(*w)
        w = (w[0] / m, w[1] / m)
        assert _same(lambda: sms_chain_step(kp, kn, src, 1.0, 1.5, G, w, 1.0, S, "refract", "refract"),
                     lambda: sms_chain_step(kp, kn, src, 1.0, 1.5, PlaneTarget(G, w, 1.0), None, 99.0, S, "refract",
                                            "refract"))


def test_a_points_circle_is_the_point_and_a_line_is_the_flat_wavefront():
    G, rho, n = (0.2, -3.0), 0.5, 1.5
    pts, nrm = _circle(G, rho, math.radians(30), math.radians(150), 81)
    circle = SampledWavefront(pts, nrm, path=n * rho, n=n)
    point = PointTarget(G, n)
    for P in ((0.1, 0.5), (-0.4, 1.2), (0.6, 0.0)):
        assert circle.path(P) == pytest.approx(point.path(P), abs=2e-6)
        assert circle.direction(P) == pytest.approx(point.direction(P), abs=2e-6)
    F, v, S = (0.0, 2.0), (0.1 / math.hypot(0.1, 1), -1 / math.hypot(0.1, 1)), 6.5
    assert circle.solve(F, v, 1.0, S) == pytest.approx(ccoptpt(F, 1.0, v, G, n, S), abs=2e-6)
    line = SampledWavefront([(-2.0, -1.0), (0.0, -1.2), (2.0, -1.4)], [(-0.1, -1.0)] * 3, n=1.2)
    flat = PlaneTarget((0.0, -1.2), (-0.1 / math.hypot(0.1, 1), -1.0 / math.hypot(0.1, 1)), 1.2)
    for P in ((0.3, 1.0), (-0.7, 0.4)):
        assert line.path(P) == pytest.approx(flat.path(P), abs=1e-9)
    assert line.solve(F, v, 1.0, 3.0) == pytest.approx(flat.solve(F, v, 1.0, 3.0), abs=1e-9)


def test_an_eikonal_of_a_point_source_as_a_target_is_the_point():
    G, n = (0.3, -2.0), 1.4

    def eikonal(P):
        d = (P[0] - G[0], P[1] - G[1])
        m = math.hypot(*d)
        return n * m, (d[0] / m, d[1] / m), 0.0
    e = EikonalTarget(eikonal, n, reach=20.0)
    F, v = (0.0, 2.0), (0.0, -1.0)
    assert e.solve(F, v, 1.0, 5.0) == pytest.approx(PointTarget(G, n).solve(F, v, 1.0, 5.0), abs=1e-9)
    assert e.direction((0.0, 1.0)) == pytest.approx(PointTarget(G, n).direction((0.0, 1.0)))


def test_the_normals_sign_is_kept_along_the_curve():
    pts, nrm = _circle((0.0, 0.0), 1.0, 0.2, 1.4, 7)
    nrm[3] = (-nrm[3][0], -nrm[3][1])
    with pytest.raises(ValueError, match="normal at point 3 turns back"):
        SampledWavefront(pts, nrm)
    with pytest.raises(ValueError, match="toward"):
        SampledWavefront(pts)
    w = SampledWavefront(pts, toward=("point", (0.0, 0.0)))               # converging on the centre
    assert all(nk[0] * p[0] + nk[1] * p[1] < 0 for nk, p in zip(w.normals, pts))
    w = SampledWavefront(pts, toward=("direction", (1.0, 1.0)))           # diverging
    assert all(nk[0] * p[0] + nk[1] * p[1] > 0 for nk, p in zip(w.normals, pts))


def test_the_generalised_oval_between_two_circles_is_the_classic_oval():
    S0, G, n1, n2 = (0.0, 3.0), (0.0, -3.0), 1.0, 1.5
    src_pts, src_n = _circle(S0, 0.3, math.radians(-120), math.radians(-60), 41, inward=False)
    source = SampledWavefront(src_pts, src_n, path=n1 * 0.3, n=n1)
    tgt_pts, tgt_n = _circle(G, 0.4, math.radians(60), math.radians(120), 41)
    target = SampledWavefront(tgt_pts, tgt_n, path=n2 * 0.4, n=n2)
    S = 7.4
    rays = [(p, nk) for p, nk in zip(src_pts[14:28:3], src_n[14:28:3])]       # within 9 degrees of the axis
    oval = cartesian_oval(source, n1, target, S, rays)
    for (F, v), q in zip(rays, oval):
        classic = ccoptpt(S0, n1, v, G, n2, S)
        assert q.p == pytest.approx(classic, abs=5e-6)


def test_the_generalised_oval_between_two_curved_wavefronts_keeps_s_and_refracts():
    """Fig. 9.2: an arbitrary input wavefront (a parabola's arc, diverging) and output (an ellipse's arc,
    converging): every oval point has the optical path S and refracts the input ray into the output's."""
    xs = [-0.6 + 1.2 * k / 30 for k in range(31)]
    src = SampledWavefront([(x, 2.0 + 0.3 * x * x) for x in xs], toward=("direction", (0.0, -1.0)), path=0.0, n=1.0)
    tgt_pts = [(1.2 * math.cos(a), -2.5 + 0.6 * math.sin(a)) for a in (math.radians(40 + 100 * k / 40) for k in range(41))]
    tgt = SampledWavefront(tgt_pts, toward=("direction", (0.0, -1.0)), path=0.0, n=1.5)
    mid = 15                                                     # S from the middle ray, crossing at y = 0
    S = math.dist(src.points[mid], (0.0, 0.0)) + tgt.path((0.0, 0.0))
    rays = [(src.points[k], src.normals[k]) for k in range(9, 22, 2)]
    oval = cartesian_oval(src, 1.0, tgt, S, rays)
    for (F, v), q in zip(rays, oval):
        opl = 1.0 * math.dist(F, q.p) + tgt.path(q.p)
        assert opl == pytest.approx(S, abs=1e-9)                         # the optical path is S
        out = rfr((-v[0], -v[1]), q.n if q.n[0] * v[0] + q.n[1] * v[1] > 0 else (-q.n[0], -q.n[1]), 1.0, 1.5)
        assert out == pytest.approx(tgt.direction(q.p), abs=1e-9)        # and the ray turns into the target's
