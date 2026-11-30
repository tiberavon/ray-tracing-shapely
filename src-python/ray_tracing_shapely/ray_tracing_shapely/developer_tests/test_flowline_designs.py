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
from ray_tracing_shapely.optical_elements.flowline import CEC, CPC, Trumpet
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


def test_the_cec_of_a_far_source_is_a_cpc_and_a_near_one_a_spline():
    cpc = CPC(Scene(), 1.0, TH)
    far = CEC(Scene(), 1.0, 2e4 * math.tan(math.radians(TH)), 1e4)
    assert far.aperture[1] == pytest.approx(cpc.aperture[1], rel=1e-3)
    near = CEC(Scene(), 1.0, 2 * 3.0 * math.tan(math.radians(TH)), 3.0)
    assert not near.exact_conic                              # its arms cross their ellipses' equators
    A, E = near.receiver[0], near.source[0]
    sums = [math.dist(P, E) + math.dist(P, A) for P in near.mirrors[1].points]
    assert max(sums) - min(sums) < 1e-12


# --- recipes ----------------------------------------------------------------------------------------

def _scene_with(entry):
    return sf.scene_from_dict({"schema": sf.SCHEMA, "version": sf.VERSION, "settings": {}, "objects": [entry]})


@pytest.mark.parametrize("entry", [
    {"name": "cpc", "recipe": "CPC", "args": {"receiver_width": 1.0, "half_angle_deg": 15.0, "truncation": 0.8}},
    {"name": "tr", "recipe": "Trumpet", "args": {"source_width": 2.0, "receiver_width": 0.6, "height": 3.0}},
    {"name": "cec", "recipe": "CEC", "args": {"receiver_width": 1.0, "source_width": 6.0, "source_distance": 8.0}},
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
    (lambda s: FlowLinePair(s, [[[-1, 0], [1, 0]]], [[0, 1]], 1.0), "two starts"),
    (lambda s: FlowLinePair(s, [[[-1, 0], [1, 0]]], [[0, -1], [0.2, -1]], 1.0), "does not leave its start"),
])
def test_refusals(make, words):
    with pytest.raises(ValueError, match=words):
        make(Scene())
