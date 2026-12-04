"""
Python-specific module: test Köhler channels on the aplanatic RX -- the channels keep the étendue, the lenticulations image as they should, the glass, and traced its pattern against the RX's as the sun moves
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
What is checked
===============================================================================
- the channels on Example 11.1's RX (f = 7.17508, the receiver 1 wide, +-6
  degrees) solve U1 = U2 = U3, their strings the analysis module's, and the
  channels with the central stretch take the whole aperture's étendue;
- the march stops where the next channel would cross the axis;
- the top's lenticulation refracts the light coming straight down onto Q, the
  mirror's reflects P onto R, each through its inner end and ending on the
  ray through its outer end;
- the glass: KB reflects, its outline is closed and symmetric, channels are
  located on it, a recipe;
- traced: a sun tilted inside the acceptance moves the RX's spot across the
  receiver; the Köhler RX's pattern keeps its shape.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.etendue import etendue_strings
from ray_tracing_shapely.analysis.glass_geometry import glass_to_polygon
from ray_tracing_shapely.analysis.misalignment import pattern_sweep
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.blocker.blocker import Blocker
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms.aplanatic import AplanaticOptic, surface_curves
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerError
from ray_tracing_shapely.optical_elements.prisms.kohler_rx import (
    KohlerRX, _MirrorLenticulation, _TopLenticulation, march_rx_channels)
from ray_tracing_shapely.optical_elements.roles import Mechanism

N, TH = 1.5, 6.0
R1, R2 = (-0.5, 0.0), (0.5, 0.0)
SIN = math.sin(math.radians(TH))


def _krx(scene=None, **kw):
    scene = scene or Scene()
    k = KohlerRX(scene, (0.0, 0.0), (0.0, 2.5), (0.0, -5.0), 1.0, TH, N, name="krx", **kw)
    scene.add_object(k)
    return scene, k


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _unit(v):
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def test_the_channels_keep_the_etendue_and_take_the_aperture_with_the_central_stretch():
    _, k = _krx()
    ch = k.march.channels
    assert len(ch) == 13 and k.march.stopped == "axis"
    for c in ch:
        assert c.residual < 1e-11
        assert c.u1 == pytest.approx(2.0 * (c.p1[0] - c.p2[0]) * SIN, rel=1e-12)
        assert c.u2 == pytest.approx(etendue_strings((c.p1, c.p2), (c.q1, c.q2), n=N).U, rel=1e-10)
        assert c.u3 == pytest.approx(abs(etendue_strings((c.q2, c.q1), (R1, R2), n=N).U), rel=1e-10)
    # from the rim inward, the étendue grows: the RX's surfaces turn steeply at its rim
    assert all(b.etendue > a.etendue for a, b in zip(ch, ch[1:]))
    assert k.etendue + k.unchannelled_etendue == pytest.approx(k.aperture_etendue, rel=1e-12)
    assert 0.80 < k.etendue / k.aperture_etendue < 0.81
    # the channel the march would build next needs more than the stretch left about the axis
    assert "a channel across the axis" in k.march.detail


def test_the_lenticulations_image_as_their_channel_says():
    _, k = _krx()
    for c in k.march.channels[::4]:
        P, Q, R = ((c.p1[0] + c.p2[0]) / 2, (c.p1[1] + c.p2[1]) / 2), ((c.q1[0] + c.q2[0]) / 2,
                                                                       (c.q1[1] + c.q2[1]) / 2), (0.0, 0.0)
        top = _TopLenticulation(Q, N, c.p2, c.p1[0])
        assert top.point(0.0) == c.p2 and top.point(1.0)[0] == pytest.approx(c.p1[0], abs=1e-12)
        for q in top.sample(0.0, 1.0, 7):
            m, t = q.n, _unit((Q[0] - q.p[0], Q[1] - q.p[1]))
            assert m[1] > 0.0                                                   # out of the glass, up
            assert _cross((0.0, -1.0), m) == pytest.approx(N * _cross(t, m), abs=1e-12)   # Snell's law
        mir = _MirrorLenticulation(P, R, c.q2, c.q1)
        end = mir.point(1.0)
        assert abs(_cross(_unit((end[0] - P[0], end[1] - P[1])), _unit((c.q1[0] - P[0], c.q1[1] - P[1])))) < 1e-12
        for q in mir.sample(0.0, 1.0, 7):
            i, o = _unit((q.p[0] - P[0], q.p[1] - P[1])), _unit((R[0] - q.p[0], R[1] - q.p[1]))
            d = i[0] * q.n[0] + i[1] * q.n[1]
            refl = (i[0] - 2 * d * q.n[0], i[1] - 2 * d * q.n[1])
            assert math.dist(refl, o) < 1e-12 and d > 0.0                       # the coating faces the glass
        # the steps the channel reports
        assert c.step_top == pytest.approx(top.point(1.0)[1] - c.p1[1], abs=1e-12)
        assert abs(c.step_top) < 0.01 and abs(c.step_bottom) < 0.01


def test_the_march_on_the_rxs_curves_and_its_refusal():
    rx = AplanaticOptic(Scene(), "RX", (0.0, 0.0), (0.0, 2.5), (0.0, -5.0), 1.0, TH, N, alpha_max_deg=80.0)
    c1, c2 = surface_curves(rx, "R")[0], surface_curves(rx, "X")[0]
    m = march_rx_channels(c1, c2, TH, (R1, R2), N, max_channels=3)
    assert len(m.channels) == 3 and m.stopped == "max_channels"
    assert m.channels[0].p1 == pytest.approx(rx.profile.first[-1].p, abs=1e-9)
    with pytest.raises(KohlerError, match="no Köhler channel on the RX"):
        march_rx_channels(c1, c2, TH, ((-30.0, 0.0), (30.0, 0.0)), N)       # a receiver wider than the optic
    with pytest.raises(KohlerError, match="blend_width must be positive"):
        _krx(blend_width=0.0)


def test_the_glass():
    _, k = _krx()
    labels = {short for short, _ in k._functional_labels.values()}
    assert labels == {"KT", "KB", "RIM"}
    assert k._edge_mechanisms["KB"] == Mechanism.REFLECT and k._edge_mechanisms["KT"] == Mechanism.REFRACT
    jt = k.junctions["top"]
    assert len(jt) == 2 * 14 and all(a[0] == pytest.approx(-b[0], abs=1e-12) for a, b in zip(jt, reversed(jt)))
    c = k.march.channels[5]
    mid = ((c.p1[0] + c.p2[0]) / 2, (c.p1[1] + c.p2[1]) / 2)
    assert k.channel_of(mid, "top") == 6 and k.channel_of((-mid[0], mid[1]), "top") == -6
    centre = next(q.p for q in k.rx.profile.first if q.p[0] > 0.7)            # the RX's own stretch
    assert k.channel_of(centre, "top") == 0 and k.join_of((0.0, 2.5), "top") == 0      # the axis blend
    # every step is shorter than the blend here: no riser
    assert not any(t["riser"] for t in k.transitions)
    rep = k.report()
    assert rep["share_of_aperture"] == pytest.approx(k.etendue / k.aperture_etendue)
    assert rep["f"] == pytest.approx(7.17508, abs=5e-6)


def test_symmetry_placement_and_the_scene_file():
    scene, k = _krx()
    assert k.symmetry() is not None
    back = sf.scene_from_dict(sf.scene_to_dict(scene))
    assert back.objs[0].path == k.path and back.objs[0].junctions == k.junctions
    sym.add_axis(scene)
    sym.attach(scene, "krx")
    sym.set_attachment(scene, "krx", decenter=0.25)
    assert glass_to_polygon(k).centroid.x == pytest.approx(0.25, abs=1e-9)


def _scene(kind, tilt):
    s = Scene()
    s.ray_density = 4
    e = (AplanaticOptic(s, "RX", (0.0, 0.0), (0.0, 2.5), (0.0, -5.0), 1.0, TH, N, alpha_max_deg=80.0,
                        partial_reflect=False, name="rx") if kind == "rx"
         else KohlerRX(s, (0.0, 0.0), (0.0, 2.5), (0.0, -5.0), 1.0, TH, N, partial_reflect=False, name="krx"))
    s.add_object(e)
    s.add_object(Blocker(s, {"p1": {"x": -0.5, "y": 1e-3}, "p2": {"x": 0.5, "y": 1e-3}}))    # the receiver's back
    ph = math.radians(tilt)
    d = (math.sin(ph), -math.cos(ph))
    u = (-d[1], d[0])
    c = (-6.0 * d[0], 3.5 - 6.0 * d[1])
    p1, p2 = (c[0] - 7.3 * u[0], c[1] - 7.3 * u[1]), (c[0] + 7.3 * u[0], c[1] + 7.3 * u[1])
    s.add_object(Beam(s, {"p1": {"x": p1[0], "y": p1[1]}, "p2": {"x": p2[0], "y": p2[1]},
                          "brightness": 0.5, "emisAngle": 1.0, "random": True}))
    return s


def test_traced_the_rxs_spot_moves_with_the_sun_and_the_kohler_rxs_pattern_keeps_its_shape():
    """A sun of +-0.5 degrees at 0 and +-4: the RX images it, its spot runs across the receiver; the Köhler
    RX spreads it, but for the central stretch's spot (an aplanat, a fifth of the étendue), which moves."""
    tilts = [0.0, -4.0, 4.0]
    rec = [[-0.5, 0.0], [0.5, 0.0]]                             # light going up counts
    rx = pattern_sweep(lambda v: _scene("rx", v), tilts, rec, bins=10, seeds=(1, 2))
    kx = pattern_sweep(lambda v: _scene("krx", v), tilts, rec, bins=10, seeds=(1, 2))
    plain, kohler = rx.shape_metric(), kx.shape_metric()
    assert plain["rms"] > 3.0 and plain["rms"] > 10 * plain["rms_noise"]
    assert kohler["rms"] < 0.7 and kohler["rms"] < 0.2 * plain["rms"]
    assert max(rx.rows[0].profile) > 4.0 and max(kx.rows[0].profile) < 2.3
    assert 0.94 < kx.rows[0].power / rx.rows[0].power < 1.0
    for i in (1, 2):
        assert 0.88 < kx.rows[i].power / rx.rows[i].power < 1.0
