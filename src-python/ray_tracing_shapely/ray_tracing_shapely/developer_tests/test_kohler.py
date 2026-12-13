"""
Python-specific module: test Köhler channels and the Köhler integrator lens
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
Köhler channels (Chaves section 12.2, Example 12.1), `C-KOH-01`
===============================================================================
- Example 12.1: P2 and Q2 to the book's six digits, U1 = U2 = U3, the
  étendues equal to `etendue_strings`'s;
- the lenticulations are the book's Cartesian ovals (eq. 12.17-12.20, which
  print the mirror channel: x negated) and pass through the solved ends;
- spurious roots (trivial, folded) are refused by name; the other direction
  gives the mirror channel;
- the march ends by itself (6 channels, under 1% of the first's étendue);
- the lens: each surface one spline edge, no vertex between lenticulations,
  its symmetry declared and holding; a blend too wide is refused;
- traced: the design's edge rays aimed at the junctions all pass (with exact
  corners they meet vertices, now traced and counted, KW-CORE-06); each channel takes the light
  its étendue says; the crosstalk between channels is the ovals' aberration;
  the blends take the light their reported étendue says.
===============================================================================
"""

import json
import math

import pytest
from shapely.geometry import Point as ShapelyPoint

from ray_tracing_shapely.analysis.etendue import etendue_strings
from ray_tracing_shapely.analysis.glass_geometry import glass_to_polygon
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.core.scene_objs.light_source.single_ray import SingleRay
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms.kohler import (
    KohlerError, KohlerLens, kohler_channel, march_channels, strings,
)

# Example 12.1 (Chaves section 12.8)
E1, E2 = (-0.4, 2.0), (0.4, 2.0)
R1, R2 = (-0.5, -2.5), (0.5, -2.5)
EMITTER, RECEIVER = (E1, E2), (R1, R2)
P1, Q1 = (0.0, 0.6), (0.0, -0.6)
N = 1.5
BOOK_P2, BOOK_Q2 = (0.365958, 0.518326), (0.387795, -0.509867)
#: A blend that every lenticulation of Example 12.1's lens can take (channel 6's bottom is 0.008 long).
BLEND = 0.004


def _lens(scene, w=BLEND, **kw):
    lens = KohlerLens(scene, E1, E2, R1, R2, P1, Q1, blend_width=w, n=N, name="k", **kw)
    lens.partialReflect = False
    return lens


# --- the channel ----------------------------------------------------------------------------------

def test_example_12_1_is_reproduced():
    ch = kohler_channel(EMITTER, RECEIVER, P1, Q1, N)
    assert ch.p2 == pytest.approx(BOOK_P2, abs=1e-6) and ch.q2 == pytest.approx(BOOK_Q2, abs=1e-6)
    assert ch.residual < 1e-12
    assert ch.u1 == pytest.approx(0.185883, abs=1e-6)
    assert abs(ch.u1 - ch.u2) < 1e-12 and abs(ch.u2 - ch.u3) < 1e-12
    # the strings against the analysis's own, in its orientation (the source emits to its left)
    assert etendue_strings((E2, E1), (ch.p1, ch.p2)).U == pytest.approx(ch.u1, abs=1e-12)
    assert etendue_strings((ch.p2, ch.p1), (ch.q1, ch.q2), N).U == pytest.approx(ch.u2, abs=1e-12)
    assert etendue_strings((ch.q2, ch.q1), (R1, R2)).U == pytest.approx(ch.u3, abs=1e-12)
    json.dumps(ch.as_dict())


def test_the_lenticulations_are_the_books_ovals():
    ch = kohler_channel(EMITTER, RECEIVER, P1, Q1, N)
    assert ch.top[0].p == P1 and ch.top[-1].p == pytest.approx(ch.p2, abs=1e-12)
    assert ch.bottom[0].p == Q1 and ch.bottom[-1].p == pytest.approx(ch.q2, abs=1e-12)
    E, R = (0.0, 2.0), (0.0, -2.5)
    P, Q = ((P1[0] + ch.p2[0]) / 2, (P1[1] + ch.p2[1]) / 2), ((Q1[0] + ch.q2[0]) / 2, (Q1[1] + ch.q2[1]) / 2)
    d = math.dist
    s_top, s_bottom = d(E, P1) + N * d(P1, Q), N * d(P, Q1) + d(Q1, R)
    # Eq. 12.17-12.20 as printed describe the mirror channel, centred on (-Q_x, Q_y) and (-P_x, P_y):
    # each of their points, x negated, lies on this channel's oval, to what six printed
    # digits allow (measured 2.3e-5 in an optical path of 3.16).
    for k in range(9):
        phi = -0.0905889 + (0.234709 + 0.0905889) * k / 8
        K1 = 3.78797 - 2.04982 * math.cos(phi) - 0.8 * math.sqrt(21.4537 - 24.2646 * math.cos(phi)
                                                                  + 3.28264 * math.cos(2 * phi))
        X = (-(-0.193898 + K1 * math.cos(1.49505 + phi)), -0.554934 + K1 * math.sin(1.49505 + phi))
        assert d(E, X) + N * d(X, Q) == pytest.approx(s_top, abs=5e-5)
        phi = 0.0968203 + (-0.249039 - 0.0968203) * k / 8
        K2 = 4.39233 - 2.4517 * math.cos(phi) - 0.8 * math.sqrt(29.8335 - 33.6522 * math.cos(phi)
                                                                + 4.69598 * math.cos(2 * phi))
        X = (-(-0.182979 + K2 * math.cos(4.77213 + phi)), 0.559163 + K2 * math.sin(4.77213 + phi))
        assert N * d(P, X) + d(X, R) == pytest.approx(s_bottom, abs=5e-5)
    # every oval point keeps its optical path, and its normal refracts the design ray into the focus
    for q in ch.top:
        assert d(E, q.p) + N * d(q.p, Q) == pytest.approx(s_top, abs=1e-12)
    for q in ch.bottom:
        assert N * d(P, q.p) + d(q.p, R) == pytest.approx(s_bottom, abs=1e-12)


def test_spurious_roots_are_refused_and_the_other_direction_mirrors():
    with pytest.raises(KohlerError, match="the starts found .*(trivial|U = |folded)"):
        kohler_channel(EMITTER, RECEIVER, P1, Q1, N, min_etendue=1.0)
    # started on the trivial root itself, the solver moves on to a valid one
    ch = kohler_channel(EMITTER, RECEIVER, P1, Q1, N, guess=(*P1, *Q1))
    assert ch.p2 == pytest.approx(BOOK_P2, abs=1e-6)
    left = kohler_channel(EMITTER, RECEIVER, P1, Q1, N, direction=-1)
    assert left.p2 == pytest.approx((-BOOK_P2[0], BOOK_P2[1]), abs=1e-6) and left.u1 == pytest.approx(ch.u1)
    with pytest.raises(KohlerError, match="same side"):
        kohler_channel(EMITTER, (R2, R1), P1, Q1, N)


def test_the_march_ends_by_itself():
    march = march_channels(EMITTER, RECEIVER, P1, Q1, N)
    us = [c.etendue for c in march.channels]
    assert len(us) == 6 and march.stopped == "min_share"
    assert all(b < a for a, b in zip(us, us[1:]))
    assert us[:3] == pytest.approx([0.185883, 0.089588, 0.043681], abs=1e-6)
    assert march.etendue == pytest.approx(0.359874, abs=1e-5)
    assert all(c.residual < 1e-10 for c in march.channels)
    for a, b in zip(march.channels, march.channels[1:]):
        assert b.p1 == a.p2 and b.q1 == a.q2
    assert strings(EMITTER, (march.channels[0].p1, march.channels[-1].p2)) == pytest.approx(march.etendue, abs=1e-12)
    short = march_channels(EMITTER, RECEIVER, P1, Q1, N, rim=0.7)
    assert len(short.channels) == 2 and short.stopped == "rim"
    json.dumps(march.as_dict())


# --- the lens -------------------------------------------------------------------------------------

@pytest.mark.validation
def test_each_surface_is_one_spline_with_no_vertex_between_lenticulations():
    lens = _lens(Scene())
    assert len(lens.path) == 4 and "curve" in lens.path[0] and "curve" in lens.path[2]
    labels = {lens._functional_labels[i][0] for i in range(4)}
    assert labels == {"KT", "KB", "RIM"}
    vertices = [(v["x"], v["y"]) for v in lens.path]
    for surface in ("top", "bottom"):
        for J in lens.junctions[surface]:
            assert min(math.dist(J, v) for v in vertices) > BLEND / 4      # no outline vertex at a junction
    assert glass_to_polygon(lens).is_valid
    assert sym.report_of(lens).all_hold
    report = lens.report()
    assert report["etendue"] == pytest.approx(2 * 0.359874, abs=1e-5)
    assert report["share_of_emitter"] == pytest.approx(0.4498, abs=1e-4)
    assert len(lens.blends) == 2 * 6 and 0.0 < report["blend_share"] < 0.03
    json.dumps(report)
    assert lens.channel_of((0.1, 0.6)) == 1 and lens.channel_of((-0.5, 0.45)) == -2
    assert lens.channel_of((0.7, -0.35), "bottom") == 3


def test_exact_corners_and_refusals():
    corners = _lens(Scene(), w=0.0)
    assert len(corners.path) == 2 * 12 + 2 and sym.report_of(corners).all_hold
    with pytest.raises(KohlerError, match="too wide for channel 6's bottom"):
        _lens(Scene(), w=0.02)
    with pytest.raises(KohlerError, match="centred on one vertical line"):
        KohlerLens(Scene(), E1, (0.5, 2.0), R1, R2, P1, Q1, blend_width=BLEND)
    with pytest.raises(KohlerError, match="emitter above P0"):
        KohlerLens(Scene(), E1, E2, R1, R2, Q1, P1, blend_width=BLEND)


def test_the_design_edge_rays_at_the_junctions_pass():
    """Blended, every ray from an emitter edge aimed at a top junction is traced on. With exact corners
    each meets an outline vertex: the tracer once absorbed nearly all of them there (KW-CORE-06); the
    junctions' kinks are shallow, so each is now traced with the bisector normal and counted as a vertex hit."""
    vertex_hits = []

    def absorbed(w):
        count = 0
        for J in _lens(Scene(), w).junctions["top"]:
            for E in (E1, E2):
                s = Scene()
                s.add_object(_lens(s, w))
                s.add_object(SingleRay(s, {"p1": {"x": E[0], "y": E[1]},
                                           "p2": {"x": (E[0] + J[0]) / 2, "y": (E[1] + J[1]) / 2}}))
                sim = Simulator(s, max_rays=50)
                count += len(sim.run_with_result(name="edge").segments) == 1
                vertex_hits.append(sim.total_vertex_hits > 0 and w == 0.0)
        return count
    assert absorbed(BLEND) == 0
    assert absorbed(0.0) == 0 and sum(vertex_hits) >= 18                # of 22 meet a vertex: KW-CORE-06


def _traced(lens, scene):
    """The emitter as a Lambertian beam of evenly spaced rays (no seed noise), traced through the lens;
    per ray inside the glass going down, its entry point, its exit point, its power and the segment
    leaving the exit point."""
    scene.ray_density = 8.0
    scene.add_object(lens)
    scene.add_object(Beam(scene, {"p1": {"x": E1[0], "y": E1[1]}, "p2": {"x": E2[0], "y": E2[1]}, "brightness": 1.0,
                                  "lambert": True, "emisAngle": 179.9, "random": False}))
    result = Simulator(scene, max_rays=600_000).run_with_result(name="kohler")
    poly = glass_to_polygon(lens)
    after = {}
    for g in result.segments:
        after.setdefault((round(g.p1["x"], 9), round(g.p1["y"], 9)), []).append(g)
    inside = []
    for g in result.segments:
        a, b = (g.p1["x"], g.p1["y"]), (g.p2["x"], g.p2["y"])
        if a[1] > b[1] and poly.contains(ShapelyPoint((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)):
            out = [h for h in after.get((round(b[0], 9), round(b[1], 9)), []) if h.p2["y"] < b[1]]
            inside.append((a, b, g.total_brightness, out[0] if out else None))
    return inside


@pytest.mark.validation
def test_traced_each_channel_takes_its_etendue_and_the_blends_theirs():
    s = Scene()
    lens = _lens(s, max_channels=4)
    inside = _traced(lens, s)
    last = lens.march.channels[-1].p2[0]
    within = [r for r in inside if abs(r[0][0]) <= last]
    total = sum(r[2] for r in within)
    for k, ch in enumerate(lens.march.channels, 1):
        share = sum(r[2] for r in within if abs(lens.channel_of(r[0])) == k) / total
        # measured 0.533, 0.261, 0.131, 0.075 against 0.541, 0.261, 0.127, 0.071: the evenly spaced
        # beam's Lambertian weighting is off by about this much, the same for any lens
        assert share == pytest.approx(2 * ch.etendue / lens.etendue, abs=0.02)
    # the light entering the top between a blend's cuts, against its reported étendue (the strings
    # across the blend's chord): measured 0.0068 against 0.0077 (random beams: 0.0073 and 0.0082)
    spans = [sorted((b["cuts"][0][0], b["cuts"][1][0])) for b in lens.blends if b["surface"] == "top"]
    blended = sum(r[2] for r in inside if any(lo <= r[0][0] <= hi for lo, hi in spans)) / sum(r[2] for r in inside)
    reported = sum(b["etendue"] for b in lens.blends if b["surface"] == "top") / lens.etendue
    assert blended == pytest.approx(reported, rel=0.2)
    # crosstalk: light entering one channel's top and leaving another's bottom. With exact ovals it is
    # the lenticulations' aberration (each images only the emitter's midpoint): 8.5 % for these four
    # channels, 12-13 % for all six, nearly the same at every blend width. Light
    # kept in its channel lands on the receiver.
    cross = sum(r[2] for r in inside if lens.channel_of(r[0]) != lens.channel_of(r[1], "bottom")) / \
        sum(r[2] for r in inside)
    assert 0.05 < cross < 0.2
    kept = [r for r in inside if lens.channel_of(r[0]) == lens.channel_of(r[1], "bottom") and r[3] is not None]
    on = 0.0
    for a, b, power, h in kept:
        dx, dy = h.p2["x"] - b[0], h.p2["y"] - b[1]
        x = b[0] + (R1[1] - b[1]) / dy * dx
        on += power * (abs(x) <= R2[0])
    assert on / sum(r[2] for r in kept) > 0.9
