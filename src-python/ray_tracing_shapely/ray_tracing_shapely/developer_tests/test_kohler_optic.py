"""
Python-specific module: test Köhler channels added to an existing lens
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
Köhler channels on an existing optic (Chaves section 12.2, Fig. 12.19-12.20,
12.24), on the RR lens of Example 9.1, `C-KOH-02`
===============================================================================
- placed by étendue: each channel's ends lie on the lens's own surfaces and
  U1 = U2 = U3 to 1e-12 (`etendue_strings` the oracle); the march stops at
  the rim; the ovals miss the next junction by a step, which is reported;
- placed by flow lines (each taken as the ray through the emitter's or the
  receiver's midpoint): the étendues are reported with their mismatch;
- the lens: each surface one spline edge, the steps as risers with filleted
  corners, no outline vertex at a junction, symmetric; the design's edge rays
  aimed at the junctions pass; refusals name what is wrong;
- traced: each channel, the surface left beyond the channels and each step
  take the light their étendues say.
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
    KohlerChannelledLens, KohlerError, _surface_curve, march_on_optic,
)
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

# Example 9.1's RR lens (Chaves section 9.2)
E1, E2 = (-1.0, 2.0), (1.0, 2.0)
R1, R2 = (-0.5, -2.0), (0.5, -2.0)
EMITTER, RECEIVER = (E1, E2), (R1, R2)
N = 1.5
BLEND = 0.004


def _base():
    return RRLens(Scene(), E1, E2, R1, R2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="rr")


def _curves():
    base = _base()
    return _surface_curve(base, "N"), _surface_curve(base, "X")


def _lens(scene, w=BLEND, **kw):
    lens = KohlerChannelledLens(scene, _base(), E1, E2, R1, R2, blend_width=w, name="k", **kw)
    lens.partialReflect = False
    return lens


# --- the channels ---------------------------------------------------------------------------------

@pytest.mark.validation
def test_channels_placed_by_etendue_keep_three_equal_etendues():
    c1, c2 = _curves()
    march = march_on_optic(c1, c2, EMITTER, RECEIVER, N)
    assert march.stopped == "rim" and len(march.channels) == 2
    assert [c.etendue for c in march.channels] == pytest.approx([0.329913, 0.132560], abs=1e-5)
    for ch in march.channels:
        assert c1.nearest(ch.p2)[0] < 1e-9 and c2.nearest(ch.q2)[0] < 1e-9
        assert ch.residual < 1e-12 and ch.u2 == pytest.approx(ch.u1, abs=1e-12)
        assert ch.u3 == pytest.approx(ch.u1, abs=1e-12)
        assert etendue_strings((E2, E1), (ch.p1, ch.p2)).U == pytest.approx(ch.u1, abs=1e-12)
        assert etendue_strings((ch.p2, ch.p1), (ch.q1, ch.q2), N).U == pytest.approx(ch.u2, abs=1e-12)
        assert etendue_strings((ch.q2, ch.q1), (R1, R2)).U == pytest.approx(ch.u3, abs=1e-12)
        # eq. 12.1-12.2 cannot hold too: the ovals miss the next junction by a step
        assert ch.top[0].p == ch.p1 and ch.bottom[0].p == ch.q1
        assert 0.02 < abs(ch.step_top) < 0.08 and 0.02 < abs(ch.step_bottom) < 0.04
    assert march.channels[0].p1[0] == pytest.approx(0.0, abs=1e-12)
    assert march.channels[1].p1 == march.channels[0].p2
    mirror = march_on_optic(c1, c2, EMITTER, RECEIVER, N, direction=-1)
    for a, b in zip(march.channels, mirror.channels):
        assert b.etendue == pytest.approx(a.etendue, abs=1e-12)
        assert b.p2 == pytest.approx((-a.p2[0], a.p2[1]), abs=1e-9)


@pytest.mark.validation
def test_channels_placed_by_flow_lines_report_their_mismatch():
    """The flow lines taken as the rays through E and R (Fig. 12.20b) hold far from the emitter; this
    emitter is as wide as its distance from the lens, and the étendues differ by 7%."""
    c1, c2 = _curves()
    march = march_on_optic(c1, c2, EMITTER, RECEIVER, N, placement="flow_line")
    assert march.stopped == "no_root" and "does not reach" in march.detail and len(march.channels) == 1
    ch = march.channels[0]
    assert c1.nearest(ch.p2)[0] < 1e-9 and c2.nearest(ch.q2)[0] < 1e-9
    assert (ch.u1, ch.u2, ch.u3) == pytest.approx((0.34987, 0.35178, 0.32839), abs=1e-5)
    assert ch.residual == pytest.approx(max(abs(ch.u1 - ch.u2), abs(ch.u2 - ch.u3)), abs=1e-15)
    assert abs(ch.u3 / ch.u1 - 1.0) < 0.1
    with pytest.raises(KohlerError, match="placement is"):
        march_on_optic(c1, c2, EMITTER, RECEIVER, N, placement="flow")


@pytest.mark.validation
def test_channels_placed_by_sms_chains_report_their_mismatch():
    """Section 12.6 (Fig. 12.64-12.66): the top's ends from the SMS chain through the top's axis point,
    the bottom's from the chain through the bottom's, each followed by the lens's own edge rays. Close
    to the étendue placement's ends; the étendues are not conserved, U2 short by 3% and 9%."""
    from ray_tracing_shapely.optical_elements.prisms.kohler import _edge_ray_hit
    from ray_tracing_shapely.optical_elements.prisms.nonimaging_geometry import rfr
    c1, c2 = _curves()
    march = march_on_optic(c1, c2, EMITTER, RECEIVER, N, placement="sms_chains")
    by_etendue = march_on_optic(c1, c2, EMITTER, RECEIVER, N)
    assert march.stopped == "rim" and len(march.channels) == 2
    for ch, ref in zip(march.channels, by_etendue.channels):
        assert c1.nearest(ch.p2)[0] < 1e-9 and c2.nearest(ch.q2)[0] < 1e-9
        assert math.dist(ch.p2, ref.p2) < 0.03 and math.dist(ch.q2, ref.q2) < 0.03
        assert ch.residual == pytest.approx(max(abs(ch.u1 - ch.u2), abs(ch.u2 - ch.u3)), abs=1e-15)
        assert 0.02 < ch.residual / ch.u1 < 0.1 and ch.u2 < min(ch.u1, ch.u3)
        assert abs(ch.u3 / ch.u1 - 1.0) < 2e-3                     # U1 and U3 nearly equal (measured)
        # the chain is the lens's own: E1's ray through P2, refracted at both surfaces, reaches R2
        t = _edge_ray_hit(c1, c1.nearest(ch.p2)[1], E1, c2, N)
        X = c2.point(t)
        a = c1.nearest(ch.p2)[1]
        inside = (X[0] - c1.point(a)[0], X[1] - c1.point(a)[1])
        L = math.hypot(*inside)
        nrm = c2.left_normal(t)
        nrm = nrm if nrm[0] * inside[0] + nrm[1] * inside[1] > 0 else (-nrm[0], -nrm[1])
        out = rfr((-inside[0] / L, -inside[1] / L), nrm, N, 1.0)
        miss = abs((R2[0] - X[0]) * out[1] - (R2[1] - X[1]) * out[0])
        assert miss < 1e-3
    assert [round(c.u1, 5) for c in march.channels] == [0.32293, 0.12666]
    assert [round(c.step_top, 4) for c in march.channels] == [0.0225, 0.0452]


# --- the lens -------------------------------------------------------------------------------------

@pytest.mark.validation
def test_the_lens_is_one_spline_per_surface_with_filleted_risers():
    lens = _lens(Scene())
    assert len(lens.path) == 4 and "curve" in lens.path[0] and "curve" in lens.path[2]
    assert {lens._functional_labels[i][0] for i in range(4)} == {"KT", "KB", "RIM"}
    vertices = [(v["x"], v["y"]) for v in lens.path]
    for surface in ("top", "bottom"):
        assert len(lens.junctions[surface]) == 5
        for J in lens.junctions[surface]:
            assert min(math.dist(J, v) for v in vertices) > 0.05      # the nearest: a rim corner
    assert glass_to_polygon(lens).is_valid
    assert sym.report_of(lens).all_hold
    joins = [t for t in lens.transitions if not t["axis"]]
    assert len(joins) == 4 and all(t["riser"] for t in joins)
    assert [round(t["step"], 4) for t in joins] == [0.0273, 0.0738, 0.0288, 0.0295]
    report = lens.report()
    json.dumps(report)
    assert report["etendue"] == pytest.approx(2 * (0.329913 + 0.132560), abs=1e-5)
    assert report["unchannelled_etendue"] == pytest.approx(0.0751, abs=1e-4)
    assert 0.0 < report["transition_etendue"] < 0.05 * report["etendue"]
    assert lens.channel_of((0.2, -0.32)) == 1 and lens.channel_of((-0.55, -0.48)) == -2
    assert lens.channel_of((0.7, -0.59)) == 0 and lens.channel_of((0.3, -1.04), "bottom") == 1
    assert lens.join_of((0.658, -0.59)) is not None and lens.channel_of((0.658, -0.59)) is None


def test_the_placements_and_the_lens_exactly():
    """The exact parts of the placement and lens tests (the étendues' values and mismatches are the validation
    tests'): where each march stops, its channels' ends on the curves, the residual's definition, and the lens's
    structure and lookups."""
    c1, c2 = _curves()
    flow = march_on_optic(c1, c2, EMITTER, RECEIVER, N, placement="flow_line")
    chains = march_on_optic(c1, c2, EMITTER, RECEIVER, N, placement="sms_chains")
    assert flow.stopped == "no_root" and "does not reach" in flow.detail and len(flow.channels) == 1
    assert chains.stopped == "rim" and len(chains.channels) == 2
    for ch in [*flow.channels, *chains.channels]:
        assert c1.nearest(ch.p2)[0] < 1e-9 and c2.nearest(ch.q2)[0] < 1e-9
        assert ch.residual == pytest.approx(max(abs(ch.u1 - ch.u2), abs(ch.u2 - ch.u3)), abs=1e-15)
    with pytest.raises(KohlerError, match="placement is"):
        march_on_optic(c1, c2, EMITTER, RECEIVER, N, placement="flow")
    lens = _lens(Scene())
    assert len(lens.path) == 4 and "curve" in lens.path[0] and "curve" in lens.path[2]
    assert {lens._functional_labels[i][0] for i in range(4)} == {"KT", "KB", "RIM"}
    assert all(len(lens.junctions[surface]) == 5 for surface in ("top", "bottom"))
    assert glass_to_polygon(lens).is_valid and sym.report_of(lens).all_hold
    joins = [t for t in lens.transitions if not t["axis"]]
    assert len(joins) == 4 and all(t["riser"] for t in joins)
    report = json.loads(json.dumps(lens.report()))
    assert {"etendue", "unchannelled_etendue", "transition_etendue"} <= set(report)
    assert lens.channel_of((0.2, -0.32)) == 1 and lens.channel_of((-0.55, -0.48)) == -2
    assert lens.channel_of((0.7, -0.59)) == 0 and lens.channel_of((0.3, -1.04), "bottom") == 1
    assert lens.join_of((0.658, -0.59)) is not None and lens.channel_of((0.658, -0.59)) is None


def test_the_design_edge_rays_at_the_junctions_pass():
    absorbed = 0
    for J in _lens(Scene()).junctions["top"]:
        for E in (E1, E2):
            s = Scene()
            s.add_object(_lens(s))
            s.add_object(SingleRay(s, {"p1": {"x": E[0], "y": E[1]},
                                       "p2": {"x": (E[0] + J[0]) / 2, "y": (E[1] + J[1]) / 2}}))
            absorbed += len(Simulator(s, max_rays=50).run_with_result(name="edge").segments) == 1
    assert absorbed == 0


def test_refusals():
    with pytest.raises(KohlerError, match="blend_width must be positive"):
        _lens(Scene(), w=0.0)
    with pytest.raises(KohlerError, match="too wide for the surface beyond the channels"):
        _lens(Scene(), w=0.2)
    with pytest.raises(KohlerError, match="would fold"):
        _lens(Scene(), w=0.03)          # wider than the first step: a blend across a sawtooth
    with pytest.raises(KohlerError, match="no edge labelled 'Z'"):
        KohlerChannelledLens(Scene(), _base(), E1, E2, R1, R2, blend_width=BLEND, top="Z")
    with pytest.raises(KohlerError, match="centred on one vertical line"):
        KohlerChannelledLens(Scene(), _base(), E1, (0.8, 2.0), R1, R2, blend_width=BLEND)


# --- traced ---------------------------------------------------------------------------------------

@pytest.mark.validation
def test_traced_the_channels_the_rest_and_the_steps_take_their_etendue():
    """Each emitted ray's first entry into the glass, from an evenly spaced Lambertian beam."""
    s = Scene()
    s.ray_density = 4.0
    lens = _lens(s)
    s.add_object(lens)
    s.add_object(Beam(s, {"p1": {"x": E1[0], "y": E1[1]}, "p2": {"x": E2[0], "y": E2[1]}, "brightness": 1.0,
                          "lambert": True, "emisAngle": 179.9, "random": False}))
    result = Simulator(s, max_rays=200_000).run_with_result(name="kohler")
    key = lambda p: (round(p["x"], 9), round(p["y"], 9))      # noqa: E731
    firsts = {key(g.p2) for g in result.segments if abs(g.p1["y"] - E1[1]) < 1e-9}
    after = {}
    for g in result.segments:
        after.setdefault(key(g.p1), []).append(g)
    poly = glass_to_polygon(lens)
    entries = []
    for g in result.segments:
        a, b = (g.p1["x"], g.p1["y"]), (g.p2["x"], g.p2["y"])
        if key(g.p1) in firsts and poly.contains(ShapelyPoint((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)):
            out = [h for h in after.get(key(g.p2), []) if h.p2["y"] < b[1]]
            entries.append((a, b, g.total_brightness, out[0] if out else None))
    total = sum(e[2] for e in entries)
    report = lens.report()
    entering = lens.etendue + report["unchannelled_etendue"]
    # measured 0.653, 0.255 against 0.660, 0.265; beyond the channels 0.074 against 0.075
    for k, ch in enumerate(lens.march.channels, 1):
        share = sum(e[2] for e in entries if lens.channel_of(e[0]) in (k, -k)) / total
        assert share == pytest.approx(2 * ch.etendue / entering, abs=0.02)
    beyond = sum(e[2] for e in entries if lens.channel_of(e[0]) == 0) / total
    assert beyond == pytest.approx(report["unchannelled_etendue"] / entering, abs=0.01)
    # each top join, its light against its étendue (shaded by the rest of the surface): measured
    # 0.0031, 0.0074, 0.0070 against 0.0025, 0.0062, 0.0083 (at density 12: 0.0029, 0.0064, 0.0074)
    for i, t in enumerate(lens.transitions):
        if t["surface"] == "top":
            got = sum(e[2] for e in entries if lens.join_of(e[0]) == i) / total
            assert got == pytest.approx(t["etendue"] * (1 if t["axis"] else 2) / entering, rel=0.3)
    # crosstalk and the light kept in its channel, as for the free lens (`C-KOH-01`)
    channelled = [e for e in entries if lens.channel_of(e[0]) not in (0, None)]
    cross = sum(e[2] for e in channelled if lens.channel_of(e[0]) != lens.channel_of(e[1], "bottom")) / \
        sum(e[2] for e in channelled)
    assert 0.05 < cross < 0.2
    kept = [e for e in channelled if lens.channel_of(e[0]) == lens.channel_of(e[1], "bottom") and e[3] is not None]
    on = 0.0
    for a, b, power, h in kept:
        dx, dy = h.p2["x"] - b[0], h.p2["y"] - b[1]
        on += power * (dy < 0.0 and abs(b[0] + (R1[1] - b[1]) / dy * dx) <= R2[0])
    assert on / sum(e[2] for e in kept) > 0.9
