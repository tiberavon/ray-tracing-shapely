"""
Python-specific module: test sms adjust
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
The SMS optical path length adjustment (Chaves section 9.8, Fig. 9.72-9.74; C-SMS-06)
===============================================================================
- symmetric fronts: S_B = S_A, beta 0, the chain its own mirror image and
  smooth (the SMS normals those of the curve through the points);
- a tilted beam: at S_B = S_A the chain undulates (beta of degrees, normals
  tens of degrees off the curve); adjusted, beta is 0 and the chain smooth,
  and S_B - S_A is about -|R1R2| sin(tilt);
- traced: the adjusted lens puts both tilted edge beams on the receiver's
  edges; the symmetric lens under the same beam misses them;
- a finite source off the axis is adjusted alike; no root in reach is
  refused.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.blocker.blocker import Blocker
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.prisms.sms_adjust import Front, PathAdjustError, adjust_path_lengths, chain_at
from ray_tracing_shapely.optical_elements.prisms.sms_chain import SMSPoint
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

R1, R2 = (-0.5, -3.0), (0.5, -3.0)
P0 = SMSPoint((0.0, 0.0), (0.0, 1.0))
TH, N, T = 5.0, 1.5, 0.5


def _beam(a):
    return (math.sin(math.radians(a)), -math.cos(math.radians(a)))


def _fronts(tilt):
    return (Front.plane((0.0, 5.0), _beam(TH + tilt)), Front.plane((0.0, 5.0), _beam(-TH + tilt)),
            Front.point(R1), Front.point(R2))


@pytest.mark.validation
def test_symmetric_fronts_need_no_adjustment():
    r = adjust_path_lengths(*_fronts(0.0), P0, N, T)
    assert r.S_B == r.S_A and abs(r.beta_deg) < 1e-12
    for a, b in zip(r.top, r.top[::-1]):
        assert a.p[0] == pytest.approx(-b.p[0], abs=1e-12) and a.p[1] == pytest.approx(b.p[1], abs=1e-12)
    assert r.mismatch_deg["top"] < 0.5 and r.mismatch_deg["bottom"] < 0.5


@pytest.mark.validation
@pytest.mark.parametrize("tilt", [1.0, 3.0, 6.0])
def test_a_tilted_beam_undulates_until_adjusted(tilt):
    fronts = _fronts(tilt)
    r = adjust_path_lengths(*fronts, P0, N, T)
    raw = chain_at(*fronts, P0, N, r.S_A, r.S_A)
    assert abs(r.beta_unadjusted_deg) > 0.5 and abs(r.beta_deg) < 1e-8
    assert max(raw.mismatch_deg.values()) > 10.0                          # Fig. 9.72b-9.73: the normals disagree
    assert max(r.mismatch_deg.values()) < 1.0                             # Fig. 9.74: points and normals agree
    # the extra path of the tilted wavefront across the receiver's width, to first order
    assert r.S_B - r.S_A == pytest.approx(-math.dist(R1, R2) * math.sin(math.radians(tilt)), abs=2e-4)


def _landings(glass, angle, half=0.28):
    s = Scene()
    s.add_object(glass(s))
    d = _beam(angle)
    starts = [(-half + 2 * half * k / 30 - 3 * d[0], 3.0) for k in range(31)]
    src = RaySetSource.from_rays(s, starts, [d] * len(starts), [1.0] * len(starts))
    src.name = "beam"
    s.add_object(src)
    s.add_object(Blocker(s, {"p1": {"x": -3.0, "y": -3.0}, "p2": {"x": 3.0, "y": -3.0}}))
    return [sg.p2["x"] for sg in Simulator(s, max_rays=100000).run()
            if abs(sg.p2["y"] + 3.0) < 1e-9 and sg.p1["y"] < -0.3]


@pytest.mark.validation
def test_traced_the_adjusted_lens_takes_the_tilted_edge_beams_to_the_receivers_edges():
    tilt = 3.0
    adjusted = adjust_path_lengths(*_fronts(tilt), P0, N, T)
    symmetric = adjust_path_lengths(*_fronts(0.0), P0, N, T)
    for angle, edge in ((TH + tilt, R2[0]), (-TH + tilt, R1[0])):
        on = _landings(lambda s: adjusted.glass(s, N, partial_reflect=False), angle)
        off = _landings(lambda s: symmetric.glass(s, N, partial_reflect=False), angle)
        # measured 7.4e-3 (the spline through 16-17 chain points; the symmetric lens on its own beams: the same)
        assert len(on) == 31 and max(abs(x - edge) for x in on) < 0.01
        assert max(abs(x - edge) for x in off) > 0.3


def test_a_finite_source_off_the_axis_is_adjusted_alike_and_no_root_in_reach_is_refused():
    outputs = (Front.point(R1), Front.point(R2))
    fronts = (Front.point((-0.6, 4.0)), Front.point((1.0, 4.0))) + outputs          # its middle at x = 0.2
    r = adjust_path_lengths(*fronts, P0, N, T)
    raw = chain_at(*fronts, P0, N, r.S_A, r.S_A)
    centred = adjust_path_lengths(Front.point((-0.8, 4.0)), Front.point((0.8, 4.0)), *outputs, P0, N, T)
    assert abs(r.beta_deg) < 1e-8 and r.S_B != r.S_A and max(raw.mismatch_deg.values()) > 10.0
    # adjusted, no worse than the centred source's own chain (1.9 degrees at its last points, where the curve
    # through them is one-sided; 1.46 here)
    assert max(r.mismatch_deg.values()) <= max(centred.mismatch_deg.values()) + 0.1
    with pytest.raises(PathAdjustError, match="keeps its sign"):
        adjust_path_lengths(*_fronts(6.0), P0, N, T, search=0)       # no step from the guess: nothing in reach
