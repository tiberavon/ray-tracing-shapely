"""
Python-specific module: test xx concentrator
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
The XX concentrator (Chaves section 9.4, eq. 9.35, Fig. 9.40-9.44)
===============================================================================
- the edge rays: every ray of w1 (theta from the upper left) that the
  secondary does not shade lands on R2 after the two mirrors, every ray of
  w2 on R1, traced;
- the acceptance: rays inside theta land on the receiver, rays beyond it
  miss it;
- its symmetry holds as built, moved and turned; attached to a scene axis it
  reads zero offsets; a decentred secondary reads its decenter and saves;
- the shadow: the secondary's share of the beam, against a trace;
- the secondary decentred: the light delivered falls, in a V.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.blocker.blocker import Blocker
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms.xx_concentrator import XXConcentrator
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

TH = 5.0


def _xx(scene=None, **kw):
    scene = scene or Scene()
    x = XXConcentrator(scene, (-0.5, 0.0), (0.5, 0.0), TH, (0.0, 3.0), name="xx", **kw)
    scene.add_object(x)
    for m in x.mirrors:
        scene.add_object(m)
    return scene, x


def _landings(x, scene, angle_deg, n=60, skip_shadow=True):
    """Where pencils of one direction, aimed across the primary (at its rim's height), land on the receiver's
    line coming down from the secondary; pencils the secondary shades are left out unless asked for.

    A short absorbing segment covers the receiver: a ray counts once, where it first comes down there."""
    th = math.radians(angle_deg)
    d = (math.sin(th), -math.cos(th))
    half_a = 0.98 * x.aperture_width / 2
    half_s, y_rim, y_sec = x.secondary_width / 2, x.primary_points[-1].p[1], x.secondary_points[-1].p[1]
    starts = []
    for k in range(n):
        xa = -half_a + 2 * half_a * (k + 0.5) / n
        at_sec = xa + (y_sec - y_rim) * d[0] / d[1]                 # where the pencil passes the secondary's rim
        if skip_shadow and abs(at_sec) < half_s + 0.05:
            continue
        starts.append((xa - 10.0 * d[0], y_rim - 10.0 * d[1]))
    scene.add_object(Blocker(scene, {"p1": {"x": -0.6, "y": 0.0}, "p2": {"x": 0.6, "y": 0.0}}))
    scene.add_object(RaySetSource.from_rays(scene, starts, [d] * len(starts), [1.0] * len(starts)))
    out = []
    for sg in Simulator(scene, max_rays=200000).run():
        p, q = sg.p1, sg.p2
        if 2.0 < p["y"] < 3.2 and abs(q["y"]) < 1e-9:               # from the secondary (2.86 < y < 3) to the line
            out.append(q["x"])
    return starts, out


def test_the_edge_rays_land_on_the_receiver_edges():
    for angle, edge in ((TH, 0.5), (-TH, -0.5)):
        scene, x = _xx()
        starts, landed = _landings(x, scene, angle, n=240)
        assert len(landed) == len(starts) > 40
        assert max(abs(v - edge) for v in landed) < 1e-5, (angle, landed)


@pytest.mark.validation
def test_inside_the_acceptance_on_the_receiver_beyond_it_off():
    for angle in (0.0, 0.5 * TH, -0.8 * TH):
        scene, x = _xx()
        _, landed = _landings(x, scene, angle)
        assert landed and all(abs(v) < 0.5 for v in landed)
    for angle in (1.4 * TH, -1.4 * TH):                           # beyond: mostly off. Not a step: an XX
        scene, x = _xx()                                           # is not ideal, and a few find the
        starts, landed = _landings(x, scene, angle)                # receiver by another path
        assert sum(1 for v in landed if abs(v) <= 0.5) < 0.2 * len(starts)


def test_its_symmetry_holds_moved_and_attached_and_its_decenter_is_saved():
    scene, x = _xx()
    x.move(0.3, -0.2)
    x.rotate(math.radians(4.0))
    assert sym.symmetry_report(scene, sym.declared(x), tol=1e-9).all_hold
    scene, x = _xx()
    sym.add_axis(scene)
    sym.attach(scene, "xx")
    assert sym.coaxial_offsets(scene, "xx") == pytest.approx((0.0, 0.0), abs=1e-12)
    scene, x = _xx(secondary_decenter=0.02)
    rep = {r.id: r for r in sym.symmetry_report(scene, sym.declared(x), tol=1e-9).entries}
    assert rep["symmetric:xx_primary~xx_primary@axis"].status == "holds"
    assert rep["symmetric:xx_secondary~xx_secondary@axis"].status != "holds"
    assert sf.scene_from_dict(sf.scene_to_dict(scene)).objs[0].secondary_decenter == 0.02


@pytest.mark.validation
def test_its_symmetry_holds_moved_attached_and_a_decentred_secondary_reads_it():
    scene, x = _xx()
    assert sym.symmetry_report(scene, sym.declared(x), tol=1e-9).all_hold
    x.move(0.3, -0.2)
    x.rotate(math.radians(4.0))
    assert sym.symmetry_report(scene, sym.declared(x), tol=1e-9).all_hold
    scene, x = _xx()
    sym.add_axis(scene)
    sym.attach(scene, "xx")
    assert sym.coaxial_offsets(scene, "xx") == pytest.approx((0.0, 0.0), abs=1e-12)
    scene, x = _xx(secondary_decenter=0.02)
    rep = {r.id: r for r in sym.symmetry_report(scene, sym.declared(x), tol=1e-9).entries}
    assert rep["symmetric:xx_secondary~xx_secondary@axis"].distance == pytest.approx(0.04, rel=1e-3)
    assert rep["symmetric:xx_primary~xx_primary@axis"].status == "holds"
    back = sf.scene_from_dict(sf.scene_to_dict(scene))
    assert back.objs[0].secondary_decenter == 0.02


@pytest.mark.validation
def test_the_shadow_is_the_secondarys_share_of_the_beam():
    """Pencils spread across the aperture at angles within the acceptance: those the secondary does not
    shade all reach the receiver, so the share that does not is the shadow's, about the secondary's chord
    over the aperture."""
    scene, x = _xx()
    share = x.shadow()["shaded_share"]
    assert share == pytest.approx(x.secondary_width / x.aperture_width)
    landed = total = 0
    for angle in (-0.8 * TH, -0.3 * TH, 0.3 * TH, 0.8 * TH):
        scene, x = _xx()
        starts, on = _landings(x, scene, angle, n=200, skip_shadow=False)
        total += len(starts)
        landed += sum(1 for v in on if abs(v) <= 0.5)
    assert 1.0 - landed / total == pytest.approx(share, abs=0.03)


@pytest.mark.validation
def test_a_decentred_secondary_loses_light_in_a_v():
    """Pencils at 21 angles uniform in sin across the acceptance (a Lambertian beam's), outside the shadow:
    the share that reaches the receiver falls as the secondary is decentred, alike either way, more for more."""
    s_max = math.sin(math.radians(TH))
    angles = [math.degrees(math.asin(s_max * (-1 + 2 * (k + 0.5) / 21))) for k in range(21)]

    def delivered(dec):
        on = total = 0
        for angle in angles:
            scene, x = _xx(secondary_decenter=dec)
            starts, landed = _landings(x, scene, angle, n=40)
            total += len(starts)
            on += sum(1 for v in landed if abs(v) <= 0.5)
        return on / total
    d0, dp, dm, dp2 = delivered(0.0), delivered(0.1), delivered(-0.1), delivered(0.2)
    assert d0 == pytest.approx(1.0)
    assert dp < d0 and dm < d0 and dp == pytest.approx(dm, abs=0.02)    # alike either way
    assert d0 - dp2 > 1.5 * (d0 - dp)                                   # and more for more
