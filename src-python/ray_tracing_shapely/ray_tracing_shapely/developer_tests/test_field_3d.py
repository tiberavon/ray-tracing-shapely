"""
Python-specific module: test field 3d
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
The field in 3D: the Lambertian disk, the trough over p3, and what a 2D
field says about a solid (C-FIELD-05)
===============================================================================
- the disk's J is Chaves eq. 5.51-5.52 (rewritten without cancellation), on
  its axis pi sin^2 theta, on the disk pi, behind it 0; the flux of J_3
  through a coaxial disk is eq. 5.50's etendue; that etendue is the view
  factor counted from rays drawn from the disk;
- check 10: J of the disk points along the strip's J at every meridional
  point (to round-off), so its flow lines are the strip's hyperbolas; its
  magnitude is not the strip's;
- check 11: a trough's etendue is the section's integrated over p3, pi a L
  for a strip in air; a slice's etendue is the section's at its in-section
  index; a CPC trough traced in p3 slices transmits the same in every slice;
- validity_3d: exact flow lines for an extrusion and for a revolved disk (a
  trumpet), an approximation for a revolved CPC, nothing claimed undeclared;
  the field tools return it.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis import field_3d as f3
from ray_tracing_shapely.analysis import p3_slices as ps
from ray_tracing_shapely.analysis.etendue import etendue_strings
from ray_tracing_shapely.analysis.vector_flux import LambertianSegments, vector_flux
from ray_tracing_shapely.builder import field_tools as ftools
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.developer_tests.test_flowline_designs import unit
from ray_tracing_shapely.optical_elements import generators as gn
from ray_tracing_shapely.optical_elements.flowline import CPC, Trumpet
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

D = 1.0
POINTS = [(0.3, 0.7), (1.5, 0.2), (2.0, 3.0), (0.01, 0.5), (4.0, 0.1), (0.999, 0.001), (0.0, 2.0)]


def _book(d, r, h):
    """Chaves eq. 5.51-5.52 as printed."""
    S = math.sqrt((d * d + r * r + h * h) ** 2 - 4 * d * d * r * r)
    jr = math.pi / 2 * h / r * ((d * d + r * r + h * h) / S - 1) if r > 0 else 0.0
    return jr, math.pi / 2 * ((d * d - r * r - h * h) / S + 1)


def test_the_disk_field_is_the_book_formula_and_its_flux_is_the_etendue():
    for r, h in POINTS:
        assert f3.disk_vector_flux(D, r, h) == pytest.approx(_book(D, r, h), rel=1e-9, abs=1e-12)
    assert f3.disk_vector_flux(D, 0.0, 1.0) == pytest.approx((0.0, math.pi * math.sin(math.radians(45)) ** 2))
    assert f3.disk_vector_flux(D, 0.5, 0.0) == (0.0, math.pi)                  # its exitance over L*
    assert f3.disk_vector_flux(D, 0.5, -1.0) == (0.0, 0.0)
    assert all(math.isnan(v) for v in f3.disk_vector_flux(D, 1.0, 0.0))        # the rim
    assert f3.disk_vector_flux(D, 0.0, 1.0, n=1.5)[1] == pytest.approx(2.25 * math.pi / 2)
    jr, j3 = f3.disk_vector_flux(D, np.array([0.3, 1.5]), np.array([0.7, 0.2]))
    assert jr.shape == (2,) and j3[1] == pytest.approx(_book(D, 1.5, 0.2)[1], rel=1e-12)
    for rho, h in ((0.5, 0.7), (2.0, 1.3), (5.0, 0.2)):                      # eq. 5.50 by the flux of J_3
        edges = np.linspace(0.0, rho, 20001)
        mid = (edges[1:] + edges[:-1]) / 2
        _, j3 = f3.disk_vector_flux(D, mid, np.full_like(mid, h))
        assert float((j3 * 2 * np.pi * mid * np.diff(edges)).sum()) == pytest.approx(f3.disk_etendue(D, rho, h),
                                                                                     rel=1e-7)
    assert f3.disk_etendue(D, 1e4, 1e-3) == pytest.approx(math.pi ** 2, rel=1e-6)  # all of it: pi times the area
    assert f3.disk_half_angle_deg(D, 1.0) == pytest.approx(45.0)


@pytest.mark.validation
def test_the_disk_etendue_is_the_view_factor_counted_from_rays():
    rng = np.random.default_rng(7)
    k = 400_000
    r = D * np.sqrt(rng.random(k))                                         # uniform on the disk
    phi = 2 * np.pi * rng.random(k)
    x, y = r * np.cos(phi), r * np.sin(phi)
    s = np.sqrt(rng.random(k))                                             # Lambertian: sin theta = sqrt(u)
    psi = 2 * np.pi * rng.random(k)
    dx, dy, dz = s * np.cos(psi), s * np.sin(psi), np.sqrt(1 - s * s)
    for rho, h in ((0.5, 0.7), (2.0, 1.3)):
        t = h / dz
        share = float(np.mean(np.hypot(x + t * dx, y + t * dy) <= rho))
        expected = f3.disk_etendue(D, rho, h) / (math.pi * math.pi * D * D)
        sigma = math.sqrt(expected * (1 - expected) / k)
        assert abs(share - expected) < 4 * sigma, (rho, h, share, expected)


@pytest.mark.validation
def test_check_10_the_disk_lines_are_the_strips_hyperbolas_and_its_magnitude_is_not():
    strip = LambertianSegments([[[-D, 0.0], [D, 0.0]]])
    ratios = []
    for r, h in POINTS:
        jr, j3 = f3.disk_vector_flux(D, r, h)
        sx, sy = vector_flux(strip, (r, h))
        assert abs(math.atan2(jr * sy - j3 * sx, jr * sx + j3 * sy)) < 1e-10, (r, h)   # 1e-11 by the rim
        ratios.append(math.hypot(jr, j3) / math.hypot(sx, sy))
    assert min(ratios) < 0.5 and max(ratios) > 1.2                           # 0.39 to 1.40: not the 2D one
    for start in ((0.5, 0.5), (0.2, 2.0), (1.8, 0.3)):
        line = f3.disk_flow_line(D, start, step=0.01, max_length=6.0)
        v = [math.dist(p, (-D, 0.0)) - math.dist(p, (D, 0.0)) for p in line.points]
        assert line.stopped == "length" and max(v) - min(v) < 1e-9, (start, max(v) - min(v))
    back = f3.disk_flow_line(D, (0.5, 0.5), step=0.01, max_length=6.0, direction="backward")
    assert back.stopped == "source" and back.points[-1][1] < 0.02


def test_check_10_a_coarse_disk_flow_line_keeps_its_hyperbola_and_bad_starts_are_refused():
    for start in ((0.5, 0.5), (1.8, 0.3)):
        line = f3.disk_flow_line(D, start, step=0.05, max_length=1.0)
        v = [math.dist(p, (-D, 0.0)) - math.dist(p, (D, 0.0)) for p in line.points]
        assert (line.stopped, len(line.points)) == ("length", 21) and max(v) - min(v) < 1e-7
    back = f3.disk_flow_line(D, (0.5, 0.5), step=0.05, max_length=6.0, direction="backward")
    assert back.stopped == "source" and all(p[1] > 0.0 for p in back.points)
    assert back.as_dict()["points"][0] == [0.5, 0.5] and back.as_dict()["length"] == back.length
    with pytest.raises(f3.Field3DError, match="direction"):
        f3.disk_flow_line(D, (0.5, 0.5), direction="sideways")
    with pytest.raises(f3.Field3DError, match="in front of the disk"):
        f3.disk_flow_line(D, (0.5, 0.0))
    with pytest.raises(f3.Field3DError):
        f3.disk_flow_line(D, (0.5, 0.5), step=0.0)


def test_check_11_a_troughs_etendue_is_the_sections_over_p3():
    a, L = 3.0, 2.0
    t = f3.trough_etendue(2 * a, L, slices=400)
    assert t["U_3d"] == pytest.approx(math.pi * a * L, rel=1e-15)
    assert t["by_slices"] == pytest.approx(math.pi * a * L, rel=1e-4)        # the midpoint sum converges
    n = 1.5
    assert f3.trough_etendue(1.0, 1.0, n=n)["factor"] == pytest.approx(math.pi * n / 2)
    src, tgt = ((-0.5, 0.0), (0.5, 0.0)), ((-2.0, 3.0), (1.0, 2.5))
    whole = etendue_strings(src, tgt, n=n).U
    for row in f3.trough_etendue(whole, 1.0, n=n, slices=5)["slices"]:
        p3 = row["p3"]
        in_section = math.sqrt(n * n - p3 * p3)
        if p3 < 1.0:                                   # a ray from air: the slice's index, as p3_slices sets it
            assert ps.apparent_ratio(n, p3) * math.sqrt(1 - p3 * p3) == pytest.approx(in_section, rel=1e-14)
        assert row["u_2d"] == pytest.approx(etendue_strings(src, tgt, n=in_section).U, rel=1e-12)


def test_check_11_a_cpc_trough_traced_in_slices_keeps_its_paths():
    s = Scene()
    cpc = CPC(s, 1.0, 20.0, name="cpc")
    for m in cpc.mirrors:
        s.add_object(m)
    gn.declare(cpc, gn.Extrude(5.0))
    (d, c), (a, b) = cpc.aperture, cpc.receiver
    det = Detector(s, {"p1": {"x": a[0], "y": a[1]}, "p2": {"x": b[0], "y": b[1]}})
    det.name = "receiver"
    s.add_object(det)
    rays = [((d[0] + (c[0] - d[0]) * (k + 0.5) / 40, d[1] - 1e-6), unit(math.sin(math.radians(15)),
                                                                         -math.cos(math.radians(15))))
            for k in range(40)]
    s.add_object(RaySetSource.from_rays(s, [p for p, _ in rays], [q for _, q in rays], [1.0] * len(rays)))

    def paths(scene):
        return [(round(g.p1["x"], 12), round(g.p1["y"], 12)) for g in Simulator(scene, max_rays=10000).run()]

    def share(scene):
        Simulator(scene, max_rays=10000).run()
        return abs([o for o in scene.objs if isinstance(o, Detector)][0].power) / len(rays)
    total = ps.sum_over_slices(s, share, source="lambertian", slices=4)
    assert total.values == (1.0,) * 4 and total.total == pytest.approx(1.0) and total.fresnel_exact
    reference = paths(ps.slice_scene(s, 0.0))
    for p3 in (0.3, 0.7, 0.95):
        assert paths(ps.slice_scene(s, p3)) == reference


def test_validity_3d_says_what_holds_for_each_solid():
    trumpet, cpc = Trumpet(Scene(), 2.0, 0.6, 3.0), CPC(Scene(), 1.0, 20.0)
    ft = LambertianSegments.from_dict(trumpet.design_field())
    fc = LambertianSegments.from_dict(cpc.design_field())
    axis = gn.Revolve((0.0, 0.0), (0.0, 1.0))
    assert f3.validity_3d(ft, axis)["exact"] is True                          # a disk: the hyperboloids
    assert f3.validity_3d(fc, axis)["exact"] is False                         # edges at infinity
    assert f3.validity_3d(ft, gn.Revolve((0.5, 0.0), (0.0, 1.0)))["exact"] is False   # off the axis
    assert f3.validity_3d(fc, gn.Extrude(4.0))["exact"] is True
    assert f3.validity_3d(fc)["exact"] is None and f3.validity_3d(fc, gn.Free())["exact"] is False
    s = Scene()
    c = CPC(s, 1.0, 20.0, name="cpc")
    for m in c.mirrors:
        s.add_object(m)
    gn.declare(c, gn.Extrude(4.0))
    rays = f3.validity_3d(fc, gn.Extrude(4.0), gn.reduction_report(s))["rays"]
    assert rays["exact_for"] == "all rays"
    revolve = gn.offers(c)[0]                          # about its declared mirror line, the receiver's axis
    assert revolve["kind"] == "revolve" and revolve["axis"] == {"point": [0.0, 0.0], "direction": [0.0, 1.0]}


def test_the_field_tools_return_it():
    t = ftools.design_flowline_mirrors("Trumpet", source_width=2.0, receiver_width=0.6, height=3.0)
    assert t["status"] == "ok"
    assert t["data"]["validity_3d"]["revolve"]["exact"] is True and t["data"]["validity_3d"]["extrude"]["exact"]
    c = ftools.design_flowline_mirrors("CPC", receiver_width=1.0, half_angle_deg=20.0)
    assert c["data"]["validity_3d"]["revolve"]["exact"] is False
    v = ftools.vector_flux_at([[0.0, 1.0]], field={"segments": [[[-1, 0], [1, 0]]]})
    assert v["data"]["validity_3d"]["generator"] is None
    e = ftools.etendue_between([[-1, 0], [1, 0]], [[-1, 2], [1, 2]])
    assert "pi n / 2" in e["data"]["validity_3d"]["extrude"]


def test_refusals_say_why():
    with pytest.raises(f3.Field3DError, match="positive"):
        f3.disk_vector_flux(0.0, 1.0, 1.0)
    with pytest.raises(f3.Field3DError, match="at least 0"):
        f3.disk_vector_flux(1.0, -1.0, 1.0)
    with pytest.raises(f3.Field3DError, match="in front of the disk"):
        f3.disk_flow_line(1.0, (0.5, 0.0))
    with pytest.raises(f3.Field3DError, match="direction"):
        f3.disk_flow_line(1.0, (0.5, 0.5), direction="both")
    with pytest.raises(f3.Field3DError, match="u_2d"):
        f3.trough_etendue(-1.0, 1.0)
