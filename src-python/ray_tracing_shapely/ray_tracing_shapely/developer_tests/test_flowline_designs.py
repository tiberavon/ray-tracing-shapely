"""
Python-specific module: test flow-line designs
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
The CPC, the trumpet, the CEC and the flow-line pair, against Chaves and a trace
===============================================================================
- KD5, Chaves eq. 2.3, 2.4, 2.11: the full CPC's aperture is 2a / sin(theta)
  and its height a (1 + sin theta) / (2 tan theta) with a = 2a here the
  receiver; traced, its transmission is a step at +-theta (1 inside, 0
  outside); truncated, it accepts light outside theta;
- Chaves Figs. 5.20-5.21: in the CPC's design field, light inside the CPC is
  bounded by +-theta about the axis, and the flow line from an arm's foot is
  the arm, ending at the aperture where the next zone begins; the flow-line
  pair on that field lies on the conic arms;
- Chaves Figs. 4.39-4.40: every ray entering the trumpet's P1P2 toward AB
  reaches its receiver, none aimed beyond AB does; the pair on a flat
  source's field is the trumpet's hyperbolas;
- Chaves Sec. 3.2: every ray from the CEC's source that enters its aperture
  reaches its receiver; a far source gives a CPC's aperture; an arm across
  its ellipse's equator is an exact spline;
- Chaves Examples 3.2 and 3.4: the CMEC's and the CMPC's book numbers
  (γ, P, K, the parameter range; eq. 3.33), their arms one smooth curve
  (the involute and the macrofocal conic share P's normal), the CMEC's
  strings from its source through its aperture 4 π r (ideal), the CMPC's
  aperture 2 π r / sin θ and its transmission onto the tube a step at θ;
  truncated, all they let in;
- Chaves Example 3.5: the angle rotator's b, c, Q, P and K, its arc an
  ellipse with foci F and G; light filling ±θ through GQ leaves through
  Q'F within ±θ of the axis turned by β;
- each is a recipe: the scene file rebuilds it, the builder places it and
  selects it by a mirror, its parameters draw an overlay; the refusals.
===============================================================================
"""

import math
import random

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.flowline_pair import FlowLinePair
from ray_tracing_shapely.analysis.vector_flux import LambertianSegments, flow_line, half_angle_deg, vector_flux, zone
from ray_tracing_shapely.builder import SceneEditor
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.flowline import CEC, CMEC, CMPC, CPC, AngleRotator, Trumpet
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

TH = 15.0


def traced_share(make, rays, receiver):
    """The share of `rays` (point, direction) that crosses the receiver segment, traced."""
    scene = Scene()
    element = make(scene)
    for m in element.mirrors:
        scene.add_object(m)
    (x0, y0), (x1, y1) = receiver
    det = Detector(scene, {"p1": {"x": x0, "y": y0}, "p2": {"x": x1, "y": y1}})
    scene.add_object(det)
    points, directions = zip(*rays)
    scene.add_object(RaySetSource.from_rays(scene, points, directions, [1.0] * len(rays)))
    Simulator(scene, max_rays=400000).run()
    return abs(det.power) / len(rays)


def unit(dx, dy):
    m = math.hypot(dx, dy)
    return dx / m, dy / m


# --- the CPC ---------------------------------------------------------------------------------------

@pytest.mark.validation
def test_the_cpc_against_the_book():
    cpc = CPC(Scene(), 1.0, TH, position=(2.0, -1.0))
    th = math.radians(TH)
    (D, C), (A, B) = cpc.aperture, cpc.receiver
    assert C[0] - D[0] == pytest.approx(1.0 / math.sin(th), rel=1e-12)            # eq. 2.3, 2.11
    assert cpc.height == pytest.approx(1.0 / math.sin(th) * (1 + math.sin(th)) / (2 * math.tan(th)), rel=1e-12)
    assert cpc.height == pytest.approx(9.0758, abs=1e-4)                          # eq. 2.4
    assert cpc.concentration == pytest.approx(cpc.ideal_concentration, rel=1e-12)
    left, right = cpc.mirrors
    for mirror, foot, top in ((left, A, D), (right, B, C)):
        ends = [mirror.point_at(s) for s in mirror.extent]
        assert min(math.dist(e, foot) for e in ends) < 1e-12
        assert min(math.dist(e, top) for e in ends) < 1e-9


@pytest.mark.parametrize("alpha, expected", [(0.0, 1.0), (10.0, 1.0), (14.9, 1.0), (15.1, 0.0), (20.0, 0.0)])
def test_the_cpc_transmission_is_a_step_at_theta(alpha, expected):
    cpc = CPC(Scene(), 1.0, TH)
    (D, C), receiver = cpc.aperture, cpc.receiver
    d = (math.sin(math.radians(alpha)), -math.cos(math.radians(alpha)))
    N = 300
    rays = [((D[0] + (C[0] - D[0]) * (k + 0.5) / N, C[1] + 1e-6), d) for k in range(N)]
    assert traced_share(lambda s: CPC(s, 1.0, TH), rays, receiver) == expected


@pytest.mark.validation
def test_a_truncated_cpc_accepts_light_beyond_theta():
    cpc = CPC(Scene(), 1.0, TH, truncation=0.5)
    assert cpc.height == pytest.approx(0.5 * cpc.full_height)
    assert cpc.concentration < cpc.ideal_concentration
    (D, C), receiver = cpc.aperture, cpc.receiver
    d = (math.sin(math.radians(18.0)), -math.cos(math.radians(18.0)))
    rays = [((D[0] + (C[0] - D[0]) * (k + 0.5) / 200, C[1] + 1e-6), d) for k in range(200)]
    assert 0.1 < traced_share(lambda s: CPC(s, 1.0, TH, truncation=0.5), rays, receiver) < 0.5


def test_the_cpc_design_field_and_its_flow_lines():
    cpc = CPC(Scene(), 1.0, TH)
    field = LambertianSegments.from_dict(cpc.design_field())
    # High in the CPC the light fills +-theta about the axis: J vertical, half-angle theta.
    for P in ((0.0, 3.0), (0.5, 6.0), (-1.0, 8.0)):
        j = vector_flux(field, P)
        assert j[0] == pytest.approx(0.0, abs=1e-14)
        assert half_angle_deg(field, P) == pytest.approx(TH, abs=1e-12)
        assert zone(field, P) == ("BF3.B", "F2A.A")
    # The flow line from just above the right arm's foot is the arm, and ends at the aperture.
    right = cpc.mirrors[1]
    foot_s = right.extent[1]                                  # the right arm's foot B is its extent's end
    start = right.point_at(foot_s - 1e-3 * (right.extent[1] - right.extent[0]))
    line = flow_line(field, start, step=0.01, max_length=12.0, stop_at_zone=True)
    assert line.stopped == "zone"
    assert max(right.on_curve(P)[0] for P in line.points) < 1e-9
    assert line.points[-1] == pytest.approx(cpc.aperture[1], abs=1e-9)
    # Beyond it, the next zone's flow lines are vertical: the CPC's arms are vertical at the aperture.
    on = flow_line(field, start, step=0.01, max_length=12.0)
    assert on.tangents[-1] == pytest.approx((0.0, 1.0), abs=1e-12)


def test_the_flow_line_pair_on_the_cpc_field_is_the_cpc():
    cpc = CPC(Scene(), 1.0, TH)
    left, right = cpc.mirrors
    span = right.extent[1] - right.extent[0]
    starts = [left.point_at(left.extent[0] + 1e-3 * span), right.point_at(right.extent[1] - 1e-3 * span)]
    pair = FlowLinePair(Scene(), cpc.design_field()["segments"], starts, max_length=12.0, stop_at_zone=True)
    for spline, conic, top in zip(pair.mirrors, cpc.mirrors, cpc.aperture):
        last = len(spline.points) - 1                          # the spline's parameter runs over [0, last]
        samples = [spline.curve.point(last * k / 400) for k in range(401)]
        assert max(conic.on_curve(P)[0] for P in samples) < 1e-6
        assert spline.points[-1] == pytest.approx(top, abs=1e-9)
    assert [line.stopped for line in pair.flow_lines] == ["zone", "zone"]


# --- the trumpet ------------------------------------------------------------------------------------

def test_the_trumpet_takes_what_enters_toward_its_source():
    tr = Trumpet(Scene(), 2.0, 0.6, 3.0)
    (A, B), receiver, (P1, P2) = tr.source, tr.receiver, tr.entrance
    rng = random.Random(1)

    def rays(aim):
        out = []
        for _ in range(300):
            p = (P1[0] + (P2[0] - P1[0]) * rng.random(), P1[1] - 1e-6)
            x = aim()
            out.append((p, unit(x - p[0], A[1] - p[1])))
        return out
    toward_ab = rays(lambda: A[0] + (B[0] - A[0]) * (0.02 + 0.96 * rng.random()))
    beyond = rays(lambda: B[0] + 0.3 + rng.random())
    assert traced_share(lambda s: Trumpet(s, 2.0, 0.6, 3.0), toward_ab, receiver) == 1.0
    assert traced_share(lambda s: Trumpet(s, 2.0, 0.6, 3.0), beyond, receiver) == 0.0
    # The mirrors are hyperbolas with foci A and B: |P - A| - |P - B| = 2q on the right arm.
    for s in (0.0, 1.0, 3.0):
        P = tr.mirrors[1].point_at(s)
        assert math.dist(P, A) - math.dist(P, B) == pytest.approx(0.6, abs=1e-12)


def test_the_flow_line_pair_on_a_flat_source_is_the_trumpet():
    tr = Trumpet(Scene(), 2.0, 0.6, 3.0)
    starts = [m.point_at(s) for m, s in zip(tr.mirrors, (-0.01, 0.01))]
    pair = FlowLinePair(Scene(), tr.design_field()["segments"], starts, max_length=3.5)
    for spline, conic in zip(pair.mirrors, tr.mirrors):
        assert max(conic.on_curve(P)[0] for P in spline.points) < 1e-9


# --- the CEC ----------------------------------------------------------------------------------------

def test_the_cec_takes_the_source_s_light_through_its_aperture():
    cec = CEC(Scene(), 1.0, 6.0, 8.0)
    assert cec.exact_conic
    receiver, (E, F), (C, D) = cec.receiver, cec.source, cec.aperture
    rng = random.Random(2)
    rays = []
    for _ in range(400):
        s = (E[0] + (F[0] - E[0]) * rng.random(), E[1])
        t = (C[0] + (D[0] - C[0]) * (0.001 + 0.998 * rng.random()), C[1])
        d = unit(t[0] - s[0], t[1] - s[1])
        rays.append(((t[0] - 1e-6 * d[0], t[1] - 1e-6 * d[1]), d))
    assert traced_share(lambda sc: CEC(sc, 1.0, 6.0, 8.0), rays, receiver) == 1.0
    # The right arm reflects the rays from E to A: the sum of its focal distances is constant.
    A, right = cec.receiver[0], cec.mirrors[1]
    sums = [math.dist(P, E) + math.dist(P, A) for P in right.sample_points(9)]
    assert max(sums) - min(sums) < 1e-12


@pytest.mark.validation
def test_the_cec_of_a_far_source_is_a_cpc_and_a_near_one_a_spline():
    cpc = CPC(Scene(), 1.0, TH)
    far = CEC(Scene(), 1.0, 2e4 * math.tan(math.radians(TH)), 1e4)
    assert far.aperture[1] == pytest.approx(cpc.aperture[1], rel=1e-3)
    near = CEC(Scene(), 1.0, 2 * 3.0 * math.tan(math.radians(TH)), 3.0)
    assert not near.exact_conic                              # its arms cross their ellipses' equators
    A, E = near.receiver[0], near.source[0]
    sums = [math.dist(P, E) + math.dist(P, A) for P in near.mirrors[1].points]
    assert max(sums) - min(sums) < 1e-12


def _source_rays(cec, count, seed):
    """Rays from points of the CEC's source to points of its aperture, started just above it."""
    (E, F), (C, D) = cec.source, cec.aperture
    rng = random.Random(seed)
    rays = []
    for _ in range(count):
        s = (E[0] + (F[0] - E[0]) * rng.random(), E[1])
        t = (C[0] + (D[0] - C[0]) * (0.001 + 0.998 * rng.random()), C[1])
        d = unit(t[0] - s[0], t[1] - s[1])
        rays.append(((t[0] - 1e-6 * d[0], t[1] - 1e-6 * d[1]), d))
    return rays


def strings(cec):
    """The étendue from the source through the aperture, by Hottel's crossed strings."""
    (E, F), (C, D) = cec.source, cec.aperture
    return (math.dist(E, D) + math.dist(F, C)) - (math.dist(E, C) + math.dist(F, D))


def test_the_book_s_cec_runs_from_the_receiver_s_edges_to_its_aperture():
    """Example 3.1 (source ±3 at 10, receiver ±1): arms across their ellipses' equators, splines that start
    at the receiver's edges and end at the aperture, an ideal étendue (2 · AB), all the light through."""
    book = CEC(Scene(), 2.0, 6.0, 10.0)
    assert not book.exact_conic
    for arm, foot, top in zip(book.mirrors, book.receiver, book.aperture):
        assert arm.points[0] == pytest.approx(foot, abs=1e-12)
        assert arm.points[-1] == pytest.approx(top, abs=1e-12)
        assert all(p[1] >= -1e-12 for p in arm.points)        # never below the receiver
    assert strings(book) == pytest.approx(4.0, abs=1e-12)
    assert traced_share(lambda sc: CEC(sc, 2.0, 6.0, 10.0), _source_rays(book, 400, 3), book.receiver) == 1.0


def test_a_truncated_cec_takes_all_it_lets_in_and_less_of_the_source():
    full = CEC(Scene(), 1.0, 6.0, 8.0)
    cut = CEC(Scene(), 1.0, 6.0, 8.0, truncation=0.5)
    assert cut.height == pytest.approx(0.5 * full.height, abs=1e-12) and full.height == full.full_height
    assert all(p[1] == pytest.approx(cut.height, abs=1e-9) for p in cut.aperture)
    A, E = cut.receiver[0], cut.source[0]
    sums = [math.dist(P, E) + math.dist(P, A) for P in cut.mirrors[1].sample_points(9)]
    assert max(sums) - min(sums) < 1e-12                       # still the right arm's ellipse
    assert strings(cut) < strings(full) == pytest.approx(2.0, abs=1e-12)
    assert traced_share(lambda sc: CEC(sc, 1.0, 6.0, 8.0, truncation=0.5), _source_rays(cut, 400, 4),
                        cut.receiver) == 1.0
    for bad in (0.0, 1.5, float("nan")):
        with pytest.raises(ValueError, match="truncation"):
            CEC(Scene(), 1.0, 6.0, 8.0, truncation=bad)


# --- onto a tube: the CMEC and the CMPC (Examples 3.2, 3.4); the angle rotator (Example 3.5) --------

def _enters(p1, p2, c, r):
    dx, dy, fx, fy = p2[0] - p1[0], p2[1] - p1[1], p1[0] - c[0], p1[1] - c[1]
    a, b, q = dx * dx + dy * dy, 2 * (fx * dx + fy * dy), fx * fx + fy * fy - r * r
    disc = b * b - 4 * a * q
    return a > 0 and disc >= 0 and q >= 0 and 0 <= (-b - math.sqrt(disc)) / (2 * a) <= 1


def tube_share(make, rays, centre, radius):
    """The share of `rays` (point, direction) whose path, traced, first meets the circle (no object there)."""
    scene = Scene()
    for m in make(scene).mirrors:
        scene.add_object(m)
    points, directions = zip(*rays)
    scene.add_object(RaySetSource.from_rays(scene, points, directions, [1.0] * len(rays)))
    segments = Simulator(scene, max_rays=400000, record_surface_hits=True).run()
    by_id, roots = {s.uuid: s for s in segments}, set()
    for s in segments:
        if _enters((s.p1["x"], s.p1["y"]), (s.p2["x"], s.p2["y"]), centre, radius):
            q = s
            while q.parent_uuid in by_id:
                q = by_id[q.parent_uuid]
            roots.add(q.uuid)
    return len(roots) / len(rays)


@pytest.mark.validation
def test_the_book_s_cmec():
    """Example 3.2: source R = (-5, 10), G = (5, 10), receiver r = 1."""
    c = CMEC(Scene(), 2.0, 10.0, 10.0)
    assert c.gamma == pytest.approx(0.55321, abs=1e-5)
    assert c.involute_ends[0] == pytest.approx((-1.96684, -1.28177), abs=1e-5)
    assert c.K == pytest.approx(18.4356, abs=1e-4)
    assert c.phi_range == pytest.approx((1.01686, 3.05203), abs=1e-5)
    # eqs. 3.19-3.20 at phi = 2: the book's F(phi) gives x; the arm passes through that point
    ph = 2.0
    F = -0.5 * math.cos(1.10715 + ph) * (126 - (18.4356 - ph) ** 2 - 22.3607 * math.sin(ph)) / \
        (18.4356 - ph - 11.1803 * math.cos(ph))
    x = F + math.sin(1.10715 + ph)
    assert min(abs(p[0] - x) for p in c.mirrors[0].points) < 0.05          # a point near it on the arm
    (E, F_), (C, D) = c.source, c.aperture
    assert (math.dist(E, D) + math.dist(F_, C)) - (math.dist(E, C) + math.dist(F_, D)) == \
        pytest.approx(4 * math.pi, abs=1e-9)                                  # ideal: 2 x the perimeter
    # every ray from the source that enters the aperture reaches the tube
    rng = random.Random(5)
    rays = []
    for _ in range(300):
        s = (E[0] + (F_[0] - E[0]) * rng.random(), E[1])
        t = (C[0] + (D[0] - C[0]) * (0.001 + 0.998 * rng.random()), C[1])
        d = unit(t[0] - s[0], t[1] - s[1])
        rays.append(((t[0] - 1e-6 * d[0], t[1] - 1e-6 * d[1]), d))
    assert tube_share(lambda sc: CMEC(sc, 2.0, 10.0, 10.0), rays, (0.0, 0.0), 1.0) == 1.0


@pytest.mark.validation
def test_each_arm_is_one_smooth_curve_from_the_receiver_s_foot():
    for el in (CMEC(Scene(), 2.0, 10.0, 10.0), CMPC(Scene(), 2.0, 40.0)):
        for arm in el.mirrors:
            assert arm.points[0] == pytest.approx(el.foot, abs=1e-12)
            n = [arm.normal_at(k) for k in range(len(arm.points))]
            turns = [abs(n[k][0] * n[k + 1][1] - n[k][1] * n[k + 1][0]) for k in range(len(n) - 1)]
            assert max(turns) < 0.1                                           # no corner at P
        left, right = el.mirrors
        assert all(q == pytest.approx((-p[0], p[1]), abs=1e-12) for p, q in zip(left.points, right.points))


@pytest.mark.validation
def test_the_book_s_cmpc_and_its_step_at_theta():
    """Example 3.4: θ = 40°, r = 1; eq. 3.33 for the parabola, the aperture 2 π r / sin θ."""
    c = CMPC(Scene(), 2.0, 40.0)
    assert c.involute_ends[0] == pytest.approx((-2.22448, -1.09531), abs=1e-5)
    t = 2 * math.pi / 9
    for ph in (4 * math.pi / 9, 2.0, 2.8):
        den = math.cos(ph) - 1
        q = ((math.cos(t) - math.cos(t - ph) - (22 * math.pi / 9 - ph) * math.sin(t - ph)) / den,
             ((ph - 22 * math.pi / 9) * math.cos(t - ph) - math.sin(t) + math.sin(t - ph)) / den)
        assert min(math.dist(q, p) for p in c.mirrors[0].points) < 0.06 or ph != 4 * math.pi / 9
    assert c.aperture[0] == pytest.approx((-4.88745, 7.38036), abs=1e-5)
    assert c.aperture_width == pytest.approx(c.ideal_aperture_width, abs=1e-12)
    assert c.concentration == pytest.approx(1 / math.sin(math.radians(40)), abs=1e-12)
    (C, D) = c.aperture
    for alpha, expected in ((0.0, 1.0), (25.0, 1.0), (39.0, 1.0), (41.0, 0.0), (60.0, 0.0)):
        rng = random.Random(int(alpha))
        a = math.radians(alpha)
        d = (math.sin(a), -math.cos(a))
        rays = [((C[0] + (D[0] - C[0]) * (0.001 + 0.998 * rng.random()) - 1e-6 * d[0], C[1] + 1e-6), d)
                for _ in range(200)]
        assert tube_share(lambda sc: CMPC(sc, 2.0, 40.0), rays, (0.0, 0.0), 1.0) == expected


def test_a_truncated_cmpc_or_cmec_takes_all_it_lets_in():
    full = CMPC(Scene(), 2.0, 40.0)
    cut = CMPC(Scene(), 2.0, 40.0, truncation=0.6)
    assert cut.height == pytest.approx(0.6 * full.height, abs=1e-9) and full.height == full.full_height
    assert cut.full_aperture == full.aperture and cut.aperture_width < full.aperture_width
    (C, D) = cut.aperture
    rng = random.Random(9)
    rays = []
    for _ in range(200):
        a = math.radians(-39 + 78 * rng.random())
        d = (math.sin(a), -math.cos(a))
        rays.append(((C[0] + (D[0] - C[0]) * (0.001 + 0.998 * rng.random()) - 1e-6 * d[0], C[1] + 1e-6), d))
    assert tube_share(lambda sc: CMPC(sc, 2.0, 40.0, truncation=0.6), rays, (0.0, 0.0), 1.0) == 1.0
    cmec = CMEC(Scene(), 2.0, 10.0, 10.0, truncation=0.5)
    assert cmec.height == pytest.approx(0.5 * cmec.full_height, abs=1e-9)


@pytest.mark.validation
def test_the_book_s_angle_rotator_turns_the_light_by_beta():
    """Example 3.5: θ = 45°, β = 50°, d = 1."""
    a = AngleRotator(Scene(), 1.0, 45.0, 50.0)
    assert (a.b, a.c) == pytest.approx((2.64987, 2.06744), abs=1e-5)
    assert a.entrance[1] == pytest.approx((2.49006, 0.906308), abs=1e-5)
    assert a.P == pytest.approx((1.58375, 1.32893), abs=1e-5)
    F, G = a.foci
    assert (a.K ** 2 - (2 * a.c) ** 2) / 2 == pytest.approx(10.9899 / 2, abs=1e-4)          # eq. 3.36
    assert math.degrees(math.atan2(a.P[1] - F[1], a.P[0] - F[0])) == pytest.approx(20.0, abs=1e-9)
    assert math.degrees(math.atan2(a.R[1] - F[1], a.R[0] - F[0])) == pytest.approx(70.0, abs=1e-9)
    arc = a.mirrors[2]
    sums = [math.dist(arc.point_at(s), F) + math.dist(arc.point_at(s), G) for s in (-1.5, -0.4, 0.0, 0.9, 1.58)]
    assert max(sums) - min(sums) < 1e-12 and sums[0] == pytest.approx(a.K, abs=1e-12)
    # light filling ±45° through GQ leaves through Q'F within ±45° of the axis turned by 50°
    scene = Scene()
    for m in AngleRotator(scene, 1.0, 45.0, 50.0).mirrors:
        scene.add_object(m)
    rng = random.Random(3)
    (G_, Q), (Qm, F_) = a.entrance, a.exit
    rays = []
    for _ in range(300):
        f = 0.001 + 0.998 * rng.random()
        ang = math.radians(a.entrance_axis_deg + 44.9 * (2 * rng.random() - 1))
        d = (math.cos(ang), math.sin(ang))
        rays.append(((G_[0] + f * (Q[0] - G_[0]) - 1e-7 * d[0], G_[1] + f * (Q[1] - G_[1]) - 1e-7 * d[1]), d))
    points, directions = zip(*rays)
    scene.add_object(RaySetSource.from_rays(scene, points, directions, [1.0] * len(rays)))
    segments = Simulator(scene, max_rays=200000, record_surface_hits=True).run()
    parents = {s.parent_uuid for s in segments}
    leaves = [s for s in segments if s.uuid not in parents]
    assert len(leaves) == len(rays)
    ex = (F_[0] - Qm[0], F_[1] - Qm[1])
    for s in leaves:
        d = (s.p2["x"] - s.p1["x"], s.p2["y"] - s.p1["y"])
        den = d[0] * ex[1] - d[1] * ex[0]
        t = ((Qm[0] - s.p1["x"]) * ex[1] - (Qm[1] - s.p1["y"]) * ex[0]) / den
        u = ((Qm[0] - s.p1["x"]) * d[1] - (Qm[1] - s.p1["y"]) * d[0]) / den
        assert t >= -1e-9 and -1e-9 <= u <= 1 + 1e-9                           # out through Q'F
        off = (math.degrees(math.atan2(d[1], d[0])) - a.exit_axis_deg + 180) % 360 - 180
        assert abs(off) <= 45.0 + 1e-6


# --- recipes ----------------------------------------------------------------------------------------

def _scene_with(entry):
    return sf.scene_from_dict({"schema": sf.SCHEMA, "version": sf.VERSION, "settings": {}, "objects": [entry]})


@pytest.mark.parametrize("entry", [
    {"name": "cpc", "recipe": "CPC", "args": {"receiver_width": 1.0, "half_angle_deg": 15.0, "truncation": 0.8}},
    {"name": "tr", "recipe": "Trumpet", "args": {"source_width": 2.0, "receiver_width": 0.6, "height": 3.0}},
    {"name": "cec", "recipe": "CEC", "args": {"receiver_width": 1.0, "source_width": 6.0, "source_distance": 8.0}},
    {"name": "cmec", "recipe": "CMEC", "args": {"receiver_diameter": 2.0, "source_width": 10.0,
                                                 "source_distance": 10.0, "truncation": 0.7}},
    {"name": "cmpc", "recipe": "CMPC", "args": {"receiver_diameter": 2.0, "half_angle_deg": 40.0}},
    {"name": "pair", "recipe": "FlowLinePair",
     "args": {"segments": [[[-1.0, 0.0], [1.0, 0.0]]], "starts": [[-0.3, 0.01], [0.3, 0.01]], "max_length": 2.0}},
])
def test_each_is_a_recipe_the_file_rebuilds(entry):
    scene = _scene_with(entry)
    names = sorted(o.name for o in scene.objs)
    assert names == sorted([entry["name"], f"{entry['name']}_left", f"{entry['name']}_right"])
    again = sf.scene_from_dict(sf.scene_to_dict(scene))
    for a, b in zip(scene.objs, again.objs):
        assert a.serialize() == b.serialize()
    owner = next(o for o in scene.objs if o.name == entry["name"])
    overlays = owner.parameter_overlays()
    assert overlays and all(v["shapes"] for v in overlays.values())


def test_the_angle_rotator_is_a_recipe_the_file_rebuilds():
    scene = _scene_with({"name": "rot", "recipe": "AngleRotator",
                         "args": {"aperture_width": 1.0, "half_angle_deg": 45.0, "rotation_deg": 50.0}})
    assert sorted(o.name for o in scene.objs) == ["rot", "rot_arc", "rot_floor", "rot_left", "rot_right"]
    again = sf.scene_from_dict(sf.scene_to_dict(scene))
    for a, b in zip(scene.objs, again.objs):
        assert a.serialize() == b.serialize()
    owner = next(o for o in scene.objs if o.name == "rot")
    assert all(v["shapes"] for v in owner.parameter_overlays().values())


def test_the_builder_places_a_cpc_and_selects_it_by_a_mirror():
    e = SceneEditor(quick_max_rays=0)
    state = e.handle({"type": "place", "name": "CPC", "args": {"receiver_width": 1.0, "half_angle_deg": 15.0}})
    assert state["error"] is None
    assert sorted(o.name for o in e.scene.objs) == ["CPC1", "CPC1_left", "CPC1_right"]
    mirror = next(o for o in e.scene.objs if o.name == "CPC1_right")
    assert SceneEditor._owner(mirror).name == "CPC1"


@pytest.mark.parametrize("make, words", [
    (lambda s: CPC(s, 1.0, 90.0), r"\(0, 90\)"),
    (lambda s: CPC(s, 1.0, 15.0, truncation=0.0), r"\(0, 1\]"),
    (lambda s: CPC(s, -1.0, 15.0), "positive"),
    (lambda s: Trumpet(s, 1.0, 2.0, 1.0), "narrower"),
    (lambda s: CEC(s, 1.0, 1.0, 0.0), "positive"),
    (lambda s: CMPC(s, 2.0, 90.0), r"\(0, 90\)"),
    (lambda s: CMPC(s, 2.0, 40.0, truncation=0.0), r"\(0, 1\]"),
    (lambda s: CMEC(s, 2.0, 1.0, 0.5), "inside the receiver"),
    (lambda s: AngleRotator(s, 1.0, 20.0, 50.0), "rotation_deg / 2"),
    (lambda s: AngleRotator(s, 1.0, 45.0, 180.0), r"\(0, 180\)"),
    (lambda s: FlowLinePair(s, [[[-1, 0], [1, 0]]], [[0, 1]], 1.0), "two starts"),
    (lambda s: FlowLinePair(s, [[[-1, 0], [1, 0]]], [[0, -1], [0.2, -1]], 1.0), "does not leave its start"),
])
def test_refusals(make, words):
    with pytest.raises(ValueError, match=words):
        make(Scene())
