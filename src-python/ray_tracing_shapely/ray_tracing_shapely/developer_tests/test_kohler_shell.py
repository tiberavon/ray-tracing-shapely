"""
Python-specific module: test the shell mixer -- Köhler channels around the emitter, the receiver virtual and on it, light from one point appearing to come from all of it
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
The shell mixer (Chaves section 12.5, eq. 12.8-12.9, Fig. 12.46-12.48),
`C-KOH-01`
===============================================================================
- each channel keeps eq. 12.1, eq. 12.8 and U1 = U2 = U3 (U3 eq. 12.9,
  `etendue_strings`'s from Q1Q2 onto E1E2); its inner lenticulation sends E
  to Q, its outer one sends P's rays out as if from E;
- the march goes around the emitter and stops on its rule;
- the shell is one spline per surface, symmetric, a scene-file recipe;
- traced: a point source inside the emitter, seen through the shell, appears
  to come from all of it (its rays extended backward onto the emitter's line),
  and without the shell from its own point.

The layout: an emitter 1 wide, the shell's inner vertex 2 above its middle and
its outer vertex 2.6, n = 1.5.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.etendue import etendue_strings
from ray_tracing_shapely.analysis.glass_geometry import glass_to_polygon
from ray_tracing_shapely.analysis.kohler_view import apparent_origins
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerError
from ray_tracing_shapely.optical_elements.prisms.kohler_shell import ShellMixer, march_shell, shell_channel
from ray_tracing_shapely.optical_elements.prisms.nonimaging_geometry import rfr

E1, E2 = (-0.5, 0.0), (0.5, 0.0)
E = (0.0, 0.0)
P0, Q0 = (0.0, 2.0), (0.0, 2.6)
N = 1.5


def _mid(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _unit(v):
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def test_each_channel_keeps_its_paths_and_three_equal_etendues():
    march = march_shell((E1, E2), P0, Q0, N)
    d = math.dist
    for ch in march.channels:
        P, Q = _mid(ch.p1, ch.p2), _mid(ch.q1, ch.q2)
        assert ch.residual < 1e-10
        assert d(E, ch.p1) + N * d(ch.p1, Q) == pytest.approx(d(E, ch.p2) + N * d(ch.p2, Q), abs=1e-10)  # 12.1
        assert N * d(P, ch.q1) - d(ch.q1, E) == pytest.approx(N * d(P, ch.q2) - d(ch.q2, E), abs=1e-10)  # 12.8
        u1 = etendue_strings((E1, E2), (ch.p1, ch.p2)).U
        u3 = etendue_strings((ch.q2, ch.q1), (E1, E2)).U             # 12.9 (Q1Q2 facing down, onto E1E2)
        assert abs(u1) == pytest.approx(ch.u1, abs=1e-12) and abs(u3) == pytest.approx(ch.u3, abs=1e-12)
        assert ch.u1 == pytest.approx(ch.u2, abs=1e-10) and ch.u2 == pytest.approx(ch.u3, abs=1e-10)
        for q in ch.top:                           # the inner oval: E's ray refracted toward Q
            inc = _unit((q.p[0] - E[0], q.p[1] - E[1]))
            nrm = q.n if q.n[0] * inc[0] + q.n[1] * inc[1] > 0 else (-q.n[0], -q.n[1])
            out = rfr((-inc[0], -inc[1]), nrm, 1.0, N)
            to_q = _unit((Q[0] - q.p[0], Q[1] - q.p[1]))
            assert out[0] * to_q[0] + out[1] * to_q[1] == pytest.approx(1.0, abs=1e-12)
        for q in ch.bottom:                        # the outer oval: P's ray leaves as if from E
            inc = _unit((q.p[0] - P[0], q.p[1] - P[1]))
            nrm = q.n if q.n[0] * inc[0] + q.n[1] * inc[1] > 0 else (-q.n[0], -q.n[1])
            out = rfr((-inc[0], -inc[1]), nrm, N, 1.0)
            from_e = _unit((q.p[0] - E[0], q.p[1] - E[1]))
            assert out[0] * from_e[0] + out[1] * from_e[1] == pytest.approx(1.0, abs=1e-12)
        assert math.dist(ch.bottom[-1].p, ch.q2) < 1e-12 and math.dist(ch.top[-1].p, ch.p2) < 1e-12


@pytest.mark.validation
def test_the_march_goes_around_the_emitter_and_stops_on_its_rule():
    march = march_shell((E1, E2), P0, Q0, N)
    chs = march.channels
    assert march.stopped == "min_share" and len(chs) == 25
    angles = [math.atan2(c.p2[0], c.p2[1]) for c in chs]
    assert all(b > a for a, b in zip(angles, angles[1:])) and math.degrees(angles[-1]) > 65.0
    assert all(b.u1 < a.u1 for a, b in zip(chs, chs[1:]))           # the emitter seen ever more obliquely
    assert chs[-1].u1 >= 0.1 * chs[0].u1
    assert 0.94 < 2 * march.etendue / (2 * math.dist(E1, E2)) < 0.96   # the rest leaves through the rims
    short = march_shell((E1, E2), P0, Q0, N, max_angle_deg=30.0)
    assert short.stopped == "angle" and math.degrees(math.atan2(short.channels[-1].q2[0],
                                                                short.channels[-1].q2[1])) <= 30.0
    with pytest.raises(KohlerError, match="between the emitter's middle and Q1"):
        shell_channel((E1, E2), Q0, P0, N)


def _shell(scene=None, **kw):
    scene = scene or Scene()
    s = ShellMixer(scene, E1, E2, P0, Q0, 0.01, name="shell", **kw)
    scene.add_object(s)
    return scene, s


def test_the_shell_is_one_spline_per_surface_symmetric_and_a_recipe():
    scene, s = _shell()
    assert len(s.path) == 4 and "curve" in s.path[0] and "curve" in s.path[2]
    assert {s._functional_labels[i][0] for i in range(4)} == {"KT", "KB", "RIM"}
    assert glass_to_polygon(s).is_valid
    assert sym.report_of(s).all_hold
    assert len(s.junctions["inner"]) == len(s.junctions["outer"]) == 2 * 25 + 1
    rep = s.report()
    assert rep["share_of_emitter"] == pytest.approx(2 * s.march.etendue / 2.0, rel=1e-12)
    back = sf.scene_from_dict(sf.scene_to_dict(scene))
    assert back.objs[0].path == s.path
    with pytest.raises(KohlerError, match="too wide"):
        ShellMixer(Scene(), E1, E2, P0, Q0, 0.2)
    with pytest.raises(KohlerError, match="P0 above the emitter"):
        ShellMixer(Scene(), E1, E2, Q0, P0, 0.01)


def _traced(xs, shell=True):
    scene = Scene()
    scene.ray_density = 4
    if shell:
        scene.add_object(ShellMixer(scene, E1, E2, P0, Q0, 0.01, name="shell", partial_reflect=False))
    scene.add_object(PointSource(scene, {"x": xs, "y": 1e-3, "brightness": 0.5}))
    # light that leaves from near the emitter went out through the rims (or there is no shell)
    return apparent_origins(scene, E1, E2, exclude_within=1.9 if shell else 0.0).summary()


def test_the_apparent_origins_of_a_coarse_trace():
    """The form of `apparent_origins` on a coarse trace (the numbers are the validation test's)."""
    scene = Scene()
    scene.ray_density = 1
    scene.add_object(ShellMixer(scene, E1, E2, P0, Q0, 0.01, name="shell", partial_reflect=False))
    scene.add_object(PointSource(scene, {"x": 0.3, "y": 1e-3, "brightness": 0.5}))
    seen = apparent_origins(scene, E1, E2, exclude_within=1.9)
    assert len(seen.positions) == len(seen.powers) > 0 and seen.length == pytest.approx(E2[0] - E1[0])
    s = seen.summary(bins=6)
    assert set(s) == {"inside", "mean", "spread", "uniform_spread", "profile"} and len(s["profile"]) == 6
    assert 0.0 <= s["inside"] <= 1.0 and s["uniform_spread"] == pytest.approx(seen.length / math.sqrt(12.0))


@pytest.mark.validation
def test_traced_a_point_of_the_emitter_appears_as_all_of_it():
    centred, moved = _traced(0.0), _traced(0.3)
    for s in (centred, moved):
        assert s["inside"] > 0.9
        assert abs(s["mean"]) < 0.06
        assert s["spread"] == pytest.approx(s["uniform_spread"], rel=0.15)
    diff = np.asarray(centred["profile"]) - np.asarray(moved["profile"])
    assert float(np.sqrt(np.mean(diff * diff))) < 0.2
    bare = _traced(0.3, shell=False)                                  # without the shell: its own point
    assert bare["mean"] == pytest.approx(0.3, abs=0.01) and bare["spread"] < 0.05
