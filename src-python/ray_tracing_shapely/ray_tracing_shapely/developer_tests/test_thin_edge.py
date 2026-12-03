"""
Python-specific module: test thin edge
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
SMS with a thin edge (Chaves section 9.3, Fig. 9.19-9.25; C-SMS-07)
===============================================================================
- flat inputs at +-theta: the edge on the ellipse of eq. 9.29, the étendue
  across the edges the same both ways, the wedge sending all four edge rays;
- traced: each beam's rays on the receiver's edge; a finite emitter's edge
  fans likewise (Fig. 9.21);
- the chain carried past the axis is its own mirror image;
- a lens grown from its middle (thick rim): the étendue in and out differ,
  less and less as its chains run toward the rim (Fig. 9.20);
- an output given as a sampled wavefront; refusals.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.blocker.blocker import Blocker
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.prisms.sms_adjust import Front, chain_at, symmetric_guess
from ray_tracing_shapely.optical_elements.prisms.sms_chain import SampledWavefront, SMSPoint
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.prisms.thin_edge import (
    ThinEdgeError, _wedge, aperture_etendues, design_intensity_lens, design_thin_edge_lens, edge_ellipse, edge_point,
)
from ray_tracing_shapely.optical_elements.prisms.xtheta import XThetaDesign
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

TH, N = 5.0, 1.5
R1, R2 = (-0.5, -3.0), (0.5, -3.0)
E1, E2 = (-1.0, 6.0), (1.0, 6.0)


def _dir(a):
    return (math.sin(math.radians(a)), -math.cos(math.radians(a)))


def _flat():
    return Front.plane((0.0, 10.0), _dir(TH)), Front.plane((0.0, 10.0), _dir(-TH)), Front.point(R1), Front.point(R2)


def _finite():
    return Front.point(E1), Front.point(E2), Front.point(R1), Front.point(R2)


@pytest.fixture(scope="module")
def flat():
    return design_thin_edge_lens(*_flat(), N, 2.0, (-2.99, 10.0))


@pytest.fixture(scope="module")
def finite():
    return design_thin_edge_lens(*_finite(), N, 2.0, (-2.9, 5.9))


def _landings(lens, starts, dirs):
    s = Scene()
    s.add_object(lens.glass(s, partial_reflect=False))
    src = RaySetSource.from_rays(s, starts, dirs, [1.0] * len(starts))
    src.name = "rays"
    s.add_object(src)
    s.add_object(Blocker(s, {"p1": {"x": -5.0, "y": -3.0}, "p2": {"x": 5.0, "y": -3.0}}))
    return [sg.p2["x"] for sg in Simulator(s, max_rays=100000).run()
            if abs(sg.p2["y"] + 3.0) < 1e-9 and sg.p1["y"] > -2.9]


def test_the_edge_is_on_the_ellipse_and_the_etendue_is_the_same_both_ways(flat):
    a, b = edge_ellipse(math.dist(R1, R2), TH)
    assert flat.X[1] == pytest.approx(R1[1] + b * math.sqrt(1 - (2.0 / a) ** 2), abs=1e-12)        # eq. 9.29
    assert flat.etendue == pytest.approx(2 * 2.0 * 2 * math.sin(math.radians(TH)), abs=1e-12)     # |XY| 2 sin
    U_in, U_out = aperture_etendues((flat.Y, flat.X), (flat.Y, flat.X), *_flat())
    assert U_out == pytest.approx(U_in, abs=1e-12)                                                  # eq. 9.20
    alpha = math.atan2(flat.n_B[0], -flat.n_B[1])
    n_T, _, miss = _wedge(flat.X, alpha, *_flat(), N)
    assert abs(miss) < 1e-12 and n_T == pytest.approx(flat.n_T, abs=1e-12)
    assert flat.top[0].p == flat.Y and flat.top[-1].p == flat.X == flat.bottom[-1].p


def test_traced_each_beam_lands_on_a_receiver_edge(flat):
    for angle, edge in ((TH, R2[0]), (-TH, R1[0])):
        d = _dir(angle)
        shift = (6.0 - flat.X[1]) * d[0] / -d[1]               # each ray crosses the edges' height inside XY
        starts = [(-1.98 + 3.96 * k / 40 - shift, 6.0) for k in range(41)]
        on = _landings(flat, starts, [d] * 41)
        # measured 1.2e-8
        assert len(on) == 41 and max(abs(x - edge) for x in on) < 1e-6
    on = _landings(flat, [(-1.9 + 3.8 * k / 20, 6.0) for k in range(21)], [(0.0, -1.0)] * 21)
    assert len(on) == 21 and max(abs(x) for x in on) < 0.5


def test_a_finite_emitters_edges_are_imaged_on_the_receivers(finite):
    for source, edge in ((E1, R2[0]), (E2, R1[0])):
        xs = [finite.Y[0] + 0.01 + (finite.X[0] - finite.Y[0] - 0.02) * k / 40 for k in range(41)]
        dirs = [(x - source[0], finite.X[1] - source[1]) for x in xs]
        dirs = [(u / math.hypot(u, v), v / math.hypot(u, v)) for u, v in dirs]
        on = _landings(finite, [source] * 41, dirs)
        # measured 5.1e-4, at the middle, where the chain's points are furthest apart
        assert len(on) == 41 and max(abs(x - edge) for x in on) < 1e-3


def test_the_chain_carried_past_the_axis_is_its_own_mirror_image(flat):
    past = design_thin_edge_lens(*_flat(), N, 2.0, axis_x=-1.0, edge_y=flat.X[1])
    for surface in (past.top, past.bottom):
        own = [q.p for q in surface if q.p[0] > -1.0 + 1e-12]
        right = sorted(p for p in own if p[0] > 0)
        left = [p for p in own if p[0] < 0]
        assert len(left) > 50
        for x, y in left:
            if -x <= right[0][0]:
                continue                                       # nearer the axis than the first point right of it
            k = next(i for i, p in enumerate(right) if p[0] >= -x)
            (xa, ya), (xb, yb) = right[k - 1], right[k]
            # measured 8.7e-6: the straight line between neighbouring points
            assert y == pytest.approx(ya + (-x - xa) / (xb - xa) * (yb - ya), abs=2e-5)


def test_a_thick_rim_lens_differs_in_and_out_less_toward_the_rim():
    w1, w2, r1, r2 = (Front.plane((0.0, 5.0), _dir(TH)), Front.plane((0.0, 5.0), _dir(-TH)),
                      Front.point(R1), Front.point(R2))
    p0 = SMSPoint((0.0, 0.0), (0.0, 1.0))
    S = symmetric_guess(w2, r1, p0, N, 0.5)
    gaps = []
    for steps in range(1, 9):
        c = chain_at(w1, w2, r1, r2, p0, N, S, S, steps=steps)
        U_in, U_out = aperture_etendues((c.top[0].p, c.top[-1].p), (c.bottom[0].p, c.bottom[-1].p), w1, w2, r1, r2)
        gaps.append(U_in / U_out - 1)
    # measured 0.92, 0.25, 0.11, 0.049, 0.023, 0.010, 4.5e-3, 1.6e-3
    assert gaps[0] > 0.5 and gaps[-1] < 2e-3
    assert all(b < a for a, b in zip(gaps, gaps[1:]))


def test_an_output_wavefront_given_as_a_curve():
    def circle(G, radius=4.0, k=60):
        angles = [math.radians(30 + 120 * i / (k - 1)) for i in range(k)]
        return SampledWavefront([(G[0] + radius * math.cos(a), G[1] + radius * math.sin(a)) for a in angles],
                                [(-math.cos(a), -math.sin(a)) for a in angles], path=radius)
    front, point = Front.wavefront(circle(R1)), Front.point(R1)
    for P in ((0.3, 1.0), (-1.2, 0.4), (1.7, -0.6)):
        assert front.path_to(P) == pytest.approx(point.path_to(P), abs=1e-7)
        d = point.forward().direction(P)                       # toward R1
        assert front.source_out(P) == pytest.approx((P[0] + d[0], P[1] + d[1]), abs=1e-5)   # 1.2e-6
    with pytest.raises(ValueError, match="output front"):
        front.path_from((0.0, 0.0))
    # the edge's output directions given as the fronts give them: the same lens to the bit
    w1, w2, r1, r2 = _flat()
    X = edge_point(2.0, w1, w2, r1, r2, (-2.99, 10.0))
    dirs = (r1.forward().direction(X), r2.forward().direction(X))
    a = design_thin_edge_lens(w1, w2, r1, r2, N, 2.0, (-2.99, 10.0))
    b = design_thin_edge_lens(w1, w2, r1, r2, N, 2.0, (-2.99, 10.0), out_dirs=dirs)
    assert a.top == b.top and a.bottom == b.bottom


def test_refused():
    with pytest.raises(ThinEdgeError, match="right of the axis"):
        design_thin_edge_lens(*_flat(), N, -1.0, (-2.99, 10.0))
    with pytest.raises(ThinEdgeError, match="not on curve e"):
        design_thin_edge_lens(*_flat(), N, 2.0, edge_y=2.0)
    with pytest.raises(ThinEdgeError, match="no point of curve e"):
        edge_point(2.0, *_flat(), (3.0, 10.0))
    with pytest.raises(ThinEdgeError, match="y_range"):
        design_thin_edge_lens(*_flat(), N, 2.0)


#: How far the traced intensity may be from the prescribed one, per 3-degree bin inside +-23 degrees, averaged
#: over +-theta and normalised over those bins (six seeds: within 2.5% of the mean; two seeds add their noise).
ILENS_TOL = 0.06
#: The traced light's share beyond 27 degrees (measured 7e-5).
OUTSIDE = 1e-3
SEEDS = (1, 2)


def _cos3(t):
    return math.cos(math.radians(t)) ** 3


def test_a_thin_edge_lens_for_a_prescribed_intensity():
    from ray_tracing_shapely.analysis.xtheta_view import achieved, intensity_against
    design = XThetaDesign.from_intensity(_cos3, 25.0, 1.0, samples=401)
    il = design_intensity_lens(design, 1.0)
    (e1, _), (e2, _) = il.emitter
    xl, xr = design.aperture
    c = 0.5 * (xl + xr)
    # curve e at the aperture's edge: the emitter, under the aperture's middle, is 0.99999 wide
    assert 0.5 * (e1 + e2) == pytest.approx(c, abs=1e-9) and e2 - e1 == pytest.approx(1.0, abs=1e-3)
    assert il.lens.X == pytest.approx((xr, 1.0), abs=1e-12) and il.lens.axis_x == c
    for face in (il.lens.top, il.lens.bottom):     # the chains reach the axis: within the step between two points
        xs = sorted(q.p[0] for q in face)
        assert min(abs(x - c) for x in xs) <= max(b - a for a, b in zip(xs, xs[1:]))
    s = Scene()
    s.ray_density = 12.0
    s.add_object(il.lens.glass(s, partial_reflect=False))
    for b in il.blockers(s):
        s.add_object(b)
    s.add_object(Beam(s, {"p1": {"x": e2, "y": 1e-9}, "p2": {"x": e1, "y": 1e-9}, "brightness": 1.0,
                          "lambert": True, "emisAngle": 179.9, "random": True}))
    cmp = intensity_against(achieved(s, [[-4.0, 2.0], [5.0, 2.0]], x_bins=2, theta_bins=24, theta_max_deg=36.0,
                                     seeds=SEEDS),
                            lambda t: _cos3(t) if abs(t) <= 25.0 else 0.0)
    th, tr, tg = cmp["theta_deg"], cmp["traced"], cmp["target"]
    m = len(th)
    inner = [k for k in range(m // 2, m) if th[k] < 23.0]            # bins wholly inside +-25 degrees
    sym = {k: (tr[k] + tr[m - 1 - k]) / 2 for k in inner}
    scale = sum(tg[k] for k in inner) / sum(sym.values())
    for k in inner:
        assert sym[k] * scale == pytest.approx(tg[k], rel=ILENS_TOL)
    assert sum(v for a, v in zip(th, tr) if abs(a) > 27.0) < OUTSIDE * sum(tr)
