"""
Python-specific module: test the aplanatic (infinitesimal-étendue) optics -- Chaves chapter 11, Example 11.1, the SMS limit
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
The aplanatic optics (`aplanatic`, `C-APL-01`, `C-APL-02`)
===============================================================================
- Example 11.1 (an RX, n = 1.5, R = (0, 0), the top from Q = (0, 2.5), the
  mirror from P = (0, -5), R = 1, theta = 6 degrees): f = 7.17508, and at
  the book's step of 12 degrees its three points and normals on each
  surface, to every printed digit.
- The scheme's order: the book's step first order, the corrected one second.
- The law on the built surfaces (each a spline through the kept points):
  the vertical ray at rho reaches R at alpha with rho = f sin(alpha), for
  the RX, the RR, the XR and the XX.
- Traced in a scene (Fig. 11.29): the vertical rays cross the receiver's
  level at R, the rays tilted by the acceptance's 6 degrees near the
  receiver's edges, +-0.5.
- The SMS limit (Fig. 11.6): an SMS RX (`RXConcentrator`) of receiver R and
  acceptance theta with f = n R / (2 sin theta) held, its law and its
  surfaces tend to the aplanat's as R shrinks, at second order.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.glass_geometry import glass_to_polygon
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms import aplanatic as ap
from ray_tracing_shapely.optical_elements.prisms.rx_concentrator import RXConcentrator
from ray_tracing_shapely.optical_elements.roles import Mechanism
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

R0, Q0, P0 = (0.0, 0.0), (0.0, 2.5), (0.0, -5.0)     # Example 11.1: the receiver, the top's start, the mirror's
N = 1.5
RX = (1.0, N, N)


def _example(**kw):
    return ap.AplanaticOptic(Scene(), "RX", R0, Q0, P0, 1.0, 6.0, N, name="rx", **kw)


@pytest.mark.validation
def test_example_11_1_f_and_the_books_listing():
    f = ap.magnification(N, 1.0, 6.0)
    assert f == pytest.approx(7.17508, abs=5e-6)
    assert ap.rho_of_alpha(30.0, f) == pytest.approx(f / 2) and ap.rho_of_alpha(30.0, f, "round") == \
        pytest.approx(f * math.pi / 6)
    pr = ap.march_aplanatic(Q0, P0, R0, f, RX, step_deg=12.0, order=1, alpha_max_deg=36.0, keep=1)
    assert pr.stopped == "alpha_max" and [s.alpha_deg for s in pr.steps] == [0.0, 12.0, 24.0, 36.0]
    book = [  # P, n on the mirror; Q, m on the top (Example 11.1)
        ((1.06278, -5.0), (0.0760773, -0.997102), (1.49178, 2.5), (0.169667, 0.985501)),
        ((2.18792, -4.91415), (0.158002, -0.987439), (2.91837, 2.2544), (0.295128, 0.955458)),
        ((3.42637, -4.71599), (0.251509, -0.967855), (4.21741, 1.85314), (0.344158, 0.938912)),
    ]
    for step, (P, n, Q, m) in zip(pr.steps[1:], book):
        assert step.last.p == pytest.approx(P, abs=5e-6) and step.last.n == pytest.approx(n, abs=5e-7)
        assert step.first.p == pytest.approx(Q, abs=5e-6) and step.first.n == pytest.approx(m, abs=5e-7)
        assert step.first.p[0] == pytest.approx(step.rho, abs=1e-12)          # T = (f sin(delta), 5) above Q
    assert pr.steps[0].last.n == (0.0, -1.0) and pr.steps[0].first.n == (0.0, 1.0)


@pytest.mark.validation
def test_the_books_step_is_first_order_and_the_corrected_one_second():
    f = ap.magnification(N, 1.0, 6.0)

    def at_30(step, order):
        pr = ap.march_aplanatic(Q0, P0, R0, f, RX, step_deg=step, order=order, alpha_max_deg=30.0, keep=1)
        s = pr.steps[-1]
        assert s.alpha_deg == pytest.approx(30.0)
        return s.first.p, s.last.p

    ref = at_30(0.01, 2)
    for order, ratio in ((1, 2.0), (2, 4.0)):
        err = [max(math.dist(a, b) for a, b in zip(at_30(h, order), ref)) for h in (1.0, 0.5, 0.25)]
        for e1, e2 in zip(err, err[1:]):
            assert e1 / e2 == pytest.approx(ratio, rel=0.1)
    assert max(math.dist(a, b) for a, b in zip(at_30(0.05, 2), ref)) < 3e-7


def test_each_kind_keeps_the_law_on_its_built_surfaces():
    """The law measured on each built optic (`trace_law`): the vertical ray at rho, through the two
    surfaces' exact curves, passes R within 2e-6 and keeps rho = f sin(alpha) to 2e-6 (the march at
    0.05 degrees, a point kept every 0.25; the RX to 1e-8)."""
    cases = [("RX", Q0, P0, 80.0), ("RR", (0.0, 5.0), (0.0, 3.8), 18.0), ("XR", (0.0, -3.0), (0.0, -0.5), 70.0)]
    for kind, first, last, amax in cases:
        o = ap.AplanaticOptic(Scene(), kind, R0, first, last, 1.0, 6.0, N, alpha_max_deg=amax, name=kind.lower())
        assert o.profile.stopped == "alpha_max" and glass_to_polygon(o).is_valid
        assert sym.report_of(o).all_hold
        rays = o.trace_law([o.f * k for k in (0.003, 0.05, 0.1, 0.15, 0.2)])
        assert all(r.miss < 2e-6 and abs(r.law_error) < (1e-8 if kind == "RX" else 2e-6) for r in rays), (kind, rays)
    assert o.f == pytest.approx(ap.magnification(N, 1.0, 6.0))                      # the XR's receiver in glass
    rr = ap.AplanaticOptic(Scene(), "RR", R0, (0.0, 5.0), (0.0, 3.8), 1.0, 6.0, N, alpha_max_deg=18.0)
    assert rr.f == pytest.approx(ap.magnification(1.0, 1.0, 6.0))                   # the RR's in air
    # the RX's mirror is the glass's own reflecting edge; the XR's primary a mirror of its own
    rx = _example(alpha_max_deg=80.0)
    assert rx._edge_mechanisms["X"] == Mechanism.REFLECT and rx._edge_mechanisms["R"] == Mechanism.REFRACT
    assert len(o.objects()) == 2 and o.objects()[1].name == "xr_primary"
    # the XX: two mirrors
    f = ap.magnification(1.0, 1.0, 6.0)
    pr = ap.march_aplanatic((0.0, -2.0), (0.0, 1.0), R0, f, (1.0, 1.0, 1.0), step_deg=0.05, alpha_max_deg=40.0,
                            keep=5)
    primary, secondary = ap.aplanatic_mirrors(Scene(), pr)
    rays = ap.trace_law([primary.curve], [secondary.curve], R0, pr.indices, [0.5, 1.0, 2.0, 2.9], f=f)
    assert all(r.miss < 1e-6 and abs(r.law_error) < 1e-6 for r in rays), rays
    # a round receiver: rho = f alpha
    pr = ap.march_aplanatic(Q0, P0, R0, 7.0, RX, step_deg=0.05, alpha_max_deg=60.0, keep=5, law="round")
    assert pr.steps[-1].first.p[0] == pytest.approx(7.0 * math.radians(60.0), abs=1e-12)


def _first_crossing(optic, x, theta_deg):
    """Where the ray coming down at x, tilted by theta, first rises through the receiver's level."""
    scene = Scene()
    scene.add_object(optic)
    t = math.radians(theta_deg)
    scene.add_object(RaySetSource.from_rays(scene, [(x, 4.0)], [(math.sin(t), -math.cos(t))], [1.0]))
    for ray in Simulator(scene, max_rays=50).run():
        (ax, ay), (bx, by) = (ray.p1["x"], ray.p1["y"]), (ray.p2["x"], ray.p2["y"])
        if ay < 0.0 < by:
            return ax - ay * (bx - ax) / (by - ay)
    return None


@pytest.mark.validation
def test_traced_the_rx_focuses_on_r_and_its_acceptance_near_the_receivers_edges():
    """Fig. 11.29: traced in a scene, the light straight down crosses the receiver's level at R; tilted by
    the acceptance's 6 degrees it crosses near R2 = (0.5, 0) (0.486-0.530 from the axis to near the rim)."""
    rx = _example(alpha_max_deg=80.0, partial_reflect=False)
    xs = (0.2, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 6.5)
    assert all(abs(_first_crossing(rx, x, 0.0)) < 1e-6 for x in xs)
    for theta, edge in ((6.0, 0.5), (-6.0, -0.5)):
        hits = [_first_crossing(rx, s * x, theta) for x in xs for s in (1, -1)]
        assert all(abs(h - edge) < 0.035 for h in hits), hits


@pytest.mark.validation
def test_the_sms_rx_tends_to_the_aplanat_as_its_receiver_shrinks():
    """Fig. 11.6: an SMS RX (`RXConcentrator`, its top at 2.5 above R, the mirror's seed 7.5 down the
    first ray) with f = n R / (2 sin theta) = 7.17508 held and R halved, from 1 to 0.125. On its own
    surfaces the vertical ray at rho reaches R's neighbourhood at alpha with rho - f sin(alpha) falling
    four times per halving (2.1e-4 f at R = 1), and its line passing R by a miss that falls as fast; its
    top and mirror approach the aplanat's grown from the same two axis points as fast (its mirror's
    vertex tends to Example 11.1's (0, -5))."""
    f = ap.magnification(N, 1.0, 6.0)

    def y_at(curves, x):
        return next(100.0 - t for c in curves for t, _ in c.line_hits((x, 100.0), (0.0, -1.0)))

    law, miss, top_dev, mirror_dev, vertex = [], [], [], [], []
    for R in (1.0, 0.5, 0.25, 0.125):
        theta = math.degrees(math.asin(N * R / (2.0 * f)))
        sms = RXConcentrator(Scene(), (-R / 2, 0.0), (R / 2, 0.0), theta, N, top_height=2.5, mirror_depth=7.5,
                             max_steps=20000)
        top, mirror = ap.surface_curves(sms, "R"), ap.surface_curves(sms, "X")
        rays = ap.trace_law(top, mirror, R0, RX, [f * k for k in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6)], f=f)
        law.append(max(abs(r.law_error) for r in rays) / f)
        miss.append(max(r.miss for r in rays))
        apl = ap.AplanaticOptic(Scene(), "RX", R0, (0.0, y_at(top, 0.0)), (0.0, y_at(mirror, 0.0)), R, theta, N,
                                alpha_max_deg=70.0)
        a_top, a_mirror = apl.surfaces()
        top_dev.append(max(abs(y_at(top, x) - y_at(a_top, x)) for x in (0.5, 1, 2, 3, 4, 5, 6)))
        mirror_dev.append(max(abs(y_at(mirror, x) - y_at(a_mirror, x)) for x in (0.5, 1, 2, 3, 4, 5)))
        vertex.append(y_at(mirror, 0.0))
    assert law[0] == pytest.approx(2.1e-4, rel=0.05) and miss[0] < 0.01
    for seq in (law, miss, top_dev, mirror_dev):
        for a, b in zip(seq, seq[1:]):
            assert a / b == pytest.approx(4.0, rel=0.05), seq
    assert [abs(v + 5.0) for v in vertex] == sorted((abs(v + 5.0) for v in vertex), reverse=True)
    assert abs(vertex[-1] + 5.0) < 2e-4


def test_where_the_march_ends_and_the_refusals():
    f1 = ap.magnification(1.0, 1.0, 6.0)
    # an RR whose surfaces would cross at the critical angle's limit: the march says so, the lens is refused
    pr = ap.march_aplanatic((0.0, 5.0), (0.0, 3.8), R0, f1, (1.0, N, 1.0), step_deg=0.1)
    assert pr.stopped == "meet" and "cross" in pr.detail
    with pytest.raises(ap.AplanaticError, match="crosses itself.*smaller alpha_max_deg"):
        ap.AplanaticOptic(Scene(), "RR", R0, (0.0, 5.0), (0.0, 3.8), 1.0, 6.0, N, step_deg=0.1)
    # past the critical angle, or a surface folding where the incoming ray grazes it
    pr = ap.march_aplanatic((0.0, 4.0), (0.0, 3.0), R0, f1, (1.0, N, 1.0))
    assert pr.stopped in ("deflection", "fold") and pr.steps[-1].alpha_deg < 15.0
    # the XR's lens reaching the receiver's level ends there, exactly
    pr = ap.march_aplanatic((0.0, -3.0), (0.0, -0.5), R0, ap.magnification(N, 1.0, 6.0), (1.0, 1.0, N),
                            alpha_max_deg=89.9)
    assert pr.stopped in ("alpha_max", "receiver_level")
    with pytest.raises(ap.AplanaticError, match="one vertical line"):
        ap.march_aplanatic((0.1, 2.5), P0, R0, 7.0, RX)
    with pytest.raises(ap.AplanaticError, match="different points"):
        ap.march_aplanatic(R0, P0, R0, 7.0, RX)
    with pytest.raises(ap.AplanaticError, match="order is 1 or 2"):
        ap.march_aplanatic(Q0, P0, R0, 7.0, RX, order=3)
    with pytest.raises(ap.AplanaticError, match="'flat' or 'round'"):
        ap.march_aplanatic(Q0, P0, R0, 7.0, RX, law="square")
    with pytest.raises(ap.AplanaticError, match="the first step"):
        ap.march_aplanatic((0.0, 3.8), (0.0, 5.0), R0, 4.8, (1.0, N, 1.0))   # an RR's first surface below its last
    with pytest.raises(ap.AplanaticError, match="aplanatic_mirrors"):
        ap.AplanaticOptic(Scene(), "XX", R0, (0.0, -2.0), (0.0, 1.0), 1.0, 6.0)
    with pytest.raises(ap.AplanaticError, match="no reflecting surface"):
        ap.aplanatic_mirrors(Scene(), ap.march_aplanatic((0.0, 5.0), (0.0, 3.8), R0, f1, (1.0, N, 1.0),
                                                         alpha_max_deg=10.0))
    with pytest.raises(ap.AplanaticError, match="theta_deg"):
        ap.magnification(N, 1.0, 90.0)


def test_symmetry_placement_and_the_scene_file():
    scene = Scene()
    rx = ap.AplanaticOptic(scene, "RX", R0, Q0, P0, 1.0, 6.0, N, alpha_max_deg=60.0, sample_deg=2.0, name="rx")
    scene.add_object(rx)
    back = sf.scene_from_dict(sf.scene_to_dict(scene))
    assert back.objs[0].path == rx.path and back.objs[0].kind == "RX"
    assert rx.report()["profile"]["stopped"] == "alpha_max" and rx.report()["f"] == pytest.approx(7.17508, abs=5e-6)
    sym.add_axis(scene)
    sym.attach(scene, "rx")
    sym.set_attachment(scene, "rx", decenter=0.25)
    assert glass_to_polygon(rx).centroid.x == pytest.approx(0.25, abs=1e-9)
