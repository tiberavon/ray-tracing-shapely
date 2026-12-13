"""
Python-specific module: test Köhler channels on two mirrors -- the étendue of a beam at infinity, the XX made an integrator, its pattern against the XX's as the sun moves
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
Köhler channels on the XX's mirrors (Chaves 12.3, Fig. 12.24, 12.27-12.29),
`C-KOH-02`
===============================================================================
- `etendue_of_directions` is `etendue_of_beam` across a flat aperture, the
  integral of the projected width across a tilted one, and takes out the
  shadow of an obstacle;
- the channels keep U1 = U2 = U3; U2 and U3 are `etendue_strings`'s, the
  receiver not in the way; the parabola sends the axis's direction to Q and
  the ellipse images P onto R;
- the Köhler XX's shadow is `XXConcentrator.shadow()`'s;
- traced: a sun tilted inside the acceptance moves the XX's spot across the
  receiver, and the Köhler XX's pattern keeps its shape;
- its symmetry, placement and scene-file round trip.

The XX is `test_xx_concentrator.py`'s: a receiver 1 wide, theta = 5 degrees,
the secondary's vertex 3 above the receiver.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.etendue import etendue_of_beam, etendue_strings
from ray_tracing_shapely.analysis.misalignment import pattern_sweep
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.blocker.blocker import Blocker
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerError
from ray_tracing_shapely.optical_elements.prisms.kohler_mirrors import (
    KohlerXX, ellipse_part, etendue_of_directions, march_mirror_channels, parabola_part)
from ray_tracing_shapely.optical_elements.prisms.xx_concentrator import XXConcentrator

TH = 5.0
R1, R2 = (-0.5, 0.0), (0.5, 0.0)


def _kxx(scene=None, **kw):
    scene = scene or Scene()
    k = KohlerXX(scene, R1, R2, TH, (0.0, 3.0), name="kxx", **kw)
    for o in k.objects():
        scene.add_object(o)
    return scene, k


def _numeric(seg, t1, t2, count=200001):
    """The étendue as the integral of |(P2 - P1) x d| over the directions, by the trapezoid rule."""
    (x1, y1), (x2, y2) = seg
    phi = np.linspace(math.radians(t1), math.radians(t2), count)
    w = np.abs((x2 - x1) * (-np.cos(phi)) - (y2 - y1) * np.sin(phi))
    return float(np.trapezoid(w, phi))


def test_the_etendue_of_directions_is_the_beams_and_the_projected_widths_integral():
    for a, th, n in ((3.0, 5.0, 1.0), (1.2, 30.0, 1.5), (0.4, 80.0, 1.0)):
        got = etendue_of_directions(((-a / 2, 1.0), (a / 2, 1.0)), -th, th, n)
        assert got == pytest.approx(etendue_of_beam(a, th, n).u_2d, rel=1e-14)
    seg = ((0.0, 0.0), (3.0, 1.0))
    assert etendue_of_directions(seg, -5, 5) == pytest.approx(2 * 3.0 * math.sin(math.radians(5)), rel=1e-14)
    for t1, t2 in ((-2.0, 7.0), (10.0, 40.0), (-80.0, -60.0), (-85.0, 85.0)):    # the last two: edge-on inside
        assert etendue_of_directions(seg, t1, t2) == pytest.approx(_numeric(seg, t1, t2), rel=1e-9)
    assert etendue_of_directions(((0, 0), (1, 0)), 0, 30, axis=(0, 1)) == pytest.approx(0.5, rel=1e-14)
    with pytest.raises(ValueError):
        etendue_of_directions(seg, 5, -5)
    with pytest.raises(ValueError):
        etendue_of_directions(seg, -90, 5)


def test_an_obstacle_takes_out_its_shadow():
    seg = ((-3.0, 0.0), (3.0, 0.0))
    full = etendue_of_directions(seg, -5, 5)
    for w, h in ((1.0, 2.0), (2.5, 0.3)):                     # a flat obstacle above: its shadow is 2 w sin(theta)
        lit = etendue_of_directions(seg, -5, 5, obstacles=[[(-w / 2, h), (w / 2, h)]])
        assert full - lit == pytest.approx(2 * w * math.sin(math.radians(5)), rel=1e-12)
    assert etendue_of_directions(seg, -5, 5, obstacles=[[(-1, -2), (1, -2)]]) == pytest.approx(full, rel=1e-14)
    lit = etendue_of_directions(seg, -5, 5, obstacles=[[(2.5, 1.0), (4.0, 1.0)]])    # its shadow off the end
    phi = np.linspace(-math.radians(5), math.radians(5), 200001)
    shade = np.clip(3.0 - (2.5 - np.tan(phi)), 0.0, None) * np.cos(phi)     # the shadow from 2.5 - tan(phi) to 3
    assert full - lit == pytest.approx(float(np.trapezoid(shade, phi)), rel=1e-8)


@pytest.mark.validation
def test_the_channels_keep_the_etendue_and_the_strings_are_the_analysis_ones():
    xx = XXConcentrator(Scene(), R1, R2, TH, (0.0, 3.0))
    m = march_mirror_channels(xx.primary.curve, xx.secondary.curve, TH, (R1, R2))
    assert len(m.channels) == 2 and m.stopped == "axis"
    rim = xx.primary_points[-1].p
    assert m.channels[0].p1 == pytest.approx((-rim[0], rim[1]), abs=1e-12)        # from the rim
    for ch in m.channels:
        assert ch.residual < 1e-10
        assert ch.u1 == pytest.approx(ch.u2, abs=1e-10) and ch.u2 == pytest.approx(ch.u3, abs=1e-10)
        u2 = etendue_strings((ch.p2, ch.p1), (ch.q2, ch.q1), obstacles=[[R1, R2]]).U
        u3 = etendue_strings((ch.q1, ch.q2), (R1, R2)).U
        assert abs(u2) == pytest.approx(ch.u2, rel=1e-12) and abs(u3) == pytest.approx(ch.u3, rel=1e-12)
        assert ch.p2[0] < ch.p1[0] and ch.q2[0] < ch.q1[0]
        assert 0.0 < ch.step_primary < 0.1 and 0.0 < ch.step_secondary < 0.1
    assert m.etendue < etendue_of_directions(((0.0, 0.0), (rim[0], 0.0)), -TH, TH)
    with pytest.raises(KohlerError, match="across the axis"):         # the first channel would cross it
        march_mirror_channels(xx.primary.curve, xx.secondary.curve, TH, (R1, R2), axis_x=2.5)


def test_the_channels_strings_and_the_shadow_are_the_analysis_ones_exactly():
    xx = XXConcentrator(Scene(), R1, R2, TH, (0.0, 3.0))
    m = march_mirror_channels(xx.primary.curve, xx.secondary.curve, TH, (R1, R2))
    assert len(m.channels) == 2 and m.stopped == "axis"
    for ch in m.channels:
        assert ch.residual < 1e-10 and ch.u1 == pytest.approx(ch.u3, abs=1e-10)
        u3 = etendue_strings((ch.q1, ch.q2), (R1, R2)).U
        assert abs(u3) == pytest.approx(ch.u3, rel=1e-12)
    with pytest.raises(KohlerError, match="across the axis"):
        march_mirror_channels(xx.primary.curve, xx.secondary.curve, TH, (R1, R2), axis_x=2.5)
    _, k = _kxx()
    got, want = k.shadow(), k.xx.shadow()
    assert got["aperture_etendue"] == pytest.approx(want["aperture_etendue"], rel=1e-12)
    assert got["shaded_etendue"] == pytest.approx(want["shaded_etendue"], rel=1e-9)
    assert len(got["per_channel"]) == len(k.channels)
    r = k.report()
    assert r["stopped"] == k.march.stopped and len(r["channels"]) == len(k.channels)


def test_the_parabola_sends_the_axis_to_q_and_the_ellipse_images_p_onto_r():
    from ray_tracing_shapely.optical_elements.mirrors.conic import ConicMirror
    Q, P1 = (1.2, 3.0), (2.4, -0.8)
    par = parabola_part(Q, P1, 1.7)
    mp = ConicMirror(Scene(), par.vertex, par.axis, par.radius, par.conic, extent=par.extent)
    for s in np.linspace(par.extent[0], par.extent[1], 7):
        X = mp.point_at(float(s))
        nx, ny = mp.normal_at(float(s))
        d = (0.0, -1.0)
        k = 2 * (d[0] * nx + d[1] * ny)
        r = (d[0] - k * nx, d[1] - k * ny)                      # straight down, reflected
        to_q = (Q[0] - X[0], Q[1] - X[1])
        assert abs(r[0] * to_q[1] - r[1] * to_q[0]) < 1e-12 * math.hypot(*to_q)
    assert {tuple(np.round(e, 12)) for e in par.ends} == {tuple(np.round(mp.point_at(s), 12)) for s in par.extent}
    P, R, Q1 = (2.0, -0.9), (0.0, 0.0), (2.1, 2.86)
    el = ellipse_part(P, R, Q1, (1.4, 2.95))
    me = ConicMirror(Scene(), el.vertex, el.axis, el.radius, el.conic, extent=el.extent)
    total = math.dist(Q1, P) + math.dist(Q1, R)
    for s in np.linspace(el.extent[0], el.extent[1], 7):
        assert math.dist(me.point_at(float(s)), P) + math.dist(me.point_at(float(s)), R) == pytest.approx(total, abs=1e-12)
    end = el.ends[1]
    assert abs((end[0] - P[0]) * (2.95 - P[1]) - (end[1] - P[1]) * (1.4 - P[0])) < 1e-12   # on P's ray
    with pytest.raises(KohlerError):
        parabola_part(Q, (2.0, 3.5), 1.7)                        # above its focus


@pytest.mark.validation
def test_the_shadow_is_the_xxs():
    _, k = _kxx()
    got, want = k.shadow(), k.xx.shadow()
    assert got["aperture_etendue"] == pytest.approx(want["aperture_etendue"], rel=1e-12)
    assert got["shaded_etendue"] == pytest.approx(want["shaded_etendue"], rel=1e-9)
    assert got["shaded_share"] == pytest.approx(want["shaded_share"], rel=1e-9)
    assert got["per_channel"][0] > 0.8 and got["per_channel"][1] < 0.1      # the light is at the rim


def _sun(scene, tilt, half):
    ph = math.radians(tilt)
    d = (math.sin(ph), -math.cos(ph))
    u = (-d[1], d[0])
    c = (-6.0 * d[0], 6.5 - 6.0 * d[1])
    p1, p2 = (c[0] - 3.3 * u[0], c[1] - 3.3 * u[1]), (c[0] + 3.3 * u[0], c[1] + 3.3 * u[1])
    scene.add_object(Beam(scene, {"p1": {"x": p1[0], "y": p1[1]}, "p2": {"x": p2[0], "y": p2[1]},
                                  "brightness": 0.5, "emisAngle": 2 * half, "random": True}))


def _scene(kind, tilt):
    s = Scene()
    s.ray_density = 10
    e = (XXConcentrator(s, R1, R2, TH, (0.0, 3.0), name="xx") if kind == "xx"
         else KohlerXX(s, R1, R2, TH, (0.0, 3.0), name="kxx"))
    for o in e.objects():
        s.add_object(o)
    s.add_object(Blocker(s, {"p1": {"x": -0.5, "y": -1e-3}, "p2": {"x": 0.5, "y": -1e-3}}))   # the receiver's back
    _sun(s, tilt, 1.0)
    return s


@pytest.mark.validation
def test_traced_the_xxs_spot_moves_with_the_sun_and_the_kohler_xxs_pattern_keeps_its_shape():
    tilts = [0.0, -4.0, 4.0]                                    # a sun of +-1 degree to the acceptance's edge
    rec = [[0.5, 0.0], [-0.5, 0.0]]                             # light coming down counts
    xx = pattern_sweep(lambda v: _scene("xx", v), tilts, rec, bins=10, seeds=(1, 2))
    kx = pattern_sweep(lambda v: _scene("kxx", v), tilts, rec, bins=10, seeds=(1, 2))
    plain, kohler = xx.shape_metric(), kx.shape_metric()
    assert plain["rms"] > 2.0 and plain["rms"] > 10 * plain["rms_noise"]
    assert kohler["rms"] < 0.5 and kohler["rms"] < 0.2 * plain["rms"]
    assert max(xx.rows[0].profile) > 4.0 and max(kx.rows[0].profile) < 1.6      # its spot, against a spread
    assert kx.rows[0].power == pytest.approx(xx.rows[0].power, rel=0.05)
    for i in (1, 2):
        assert 0.7 < kx.rows[i].power / xx.rows[i].power < 1.0


def test_symmetry_placement_and_the_scene_file():
    scene, k = _kxx()
    assert sym.symmetry_report(scene, sym.declared(k), tol=1e-9).all_hold
    k.move(0.3, -0.2)
    k.rotate(math.radians(4.0))
    assert sym.symmetry_report(scene, sym.declared(k), tol=1e-9).all_hold
    assert [m.name for m in k.primary_parts] == ["kxx_p0l", "kxx_p1l", "kxx_pc", "kxx_p1r", "kxx_p0r"]
    scene, k = _kxx(max_channels=1)
    assert len(k.channels) == 1 and k.march.stopped == "max_channels"
    back = sf.scene_from_dict(sf.scene_to_dict(scene))
    assert type(back.objs[0]).__name__ == "KohlerXX" and len(back.objs[0].channels) == 1
    assert len(back.objs) == len(k.objects())
