"""
Python-specific module: test the common setups and a design's cost per watt (C-ECON-01, C-ECON-02)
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

What is checked:
- C-ECON-01: the common numbers and the sizes they give, in closed form (the source's distance, the ideal
  entrance and exit, the envelope's narrowest acceptance); each setup's rays carry the setup's power: sunlight
  E · A · cos(tilt) through the aperture, the finite source's irradiance at the receiver's place, a Lambertian
  emitter's share sin² α (sin α in 2D) on the target; the rays placed as a rayfile land where they are; a 2D
  trace of the setup through a CPC is its ideal step at 30°; an immersed receiver (a face of a PMMA slab) gets
  the light Fresnel lets through the entrance, each ray counted once; a trough's rectangular aperture
  (``length_mm``) carries E · width · length and its rays cover it; a tubular receiver's étendue is 2 n × its
  perimeter (2D), and a 2D trace through a CMPC delivers all of the light within ±θ to the tube, each ray once;
  a spot's profile counts the light `delivered` counts on the same disc, its rings add up to it, and its share
  and unevenness are a spot merit's on the same rays.
- C-ECON-02: a cost per watt divides a part's cost band by a traced power, refuses an ideal one, adds a module's
  parts and says its band is wider; a result record needs its example, setups and economics.
"""

import math
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from ray_tracing_shapely.analysis.common_setups import (COMMON, ConcentratorSetup, Delivered, Envelope,
                                                         FiniteSourceSetup, IlluminatorSetup, SetupError, delivered,
                                                         arrivals_2d, setups_dict, shape_area_mm2, spot_profile,
                                                         trace_setup_2d, tube_arrivals_2d, tube_etendue)
from ray_tracing_shapely.analysis.design_economics import (EconomicsError, design_economics, read_result,
                                                           write_result)
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.flowline import CMPC, CPC
from ray_tracing_shapely.optical_elements.sources.source_spec import source_axes


def _within(d: Delivered, expected: float, k: float = 4.0) -> bool:
    return abs(d.power_w - expected) <= k * d.sigma_w + 1e-12


@pytest.mark.validation
def test_c_econ_01_common_numbers_and_ideal_sizes():
    f, i, e = FiniteSourceSetup(), IlluminatorSetup(), Envelope()
    assert f.distance_mm == pytest.approx(125.0 / math.tan(math.radians(5.0)))
    assert f.distance_mm == pytest.approx(1428.76, abs=0.01)
    assert f.ideal_entrance_mm(dim=2) == pytest.approx(3.0 / math.sin(math.radians(5.0)))
    assert f.ideal_entrance_mm(shape="square") == pytest.approx(math.sqrt(4 * 9.0 / math.pi) / math.sin(math.radians(5)))
    assert i.target_half_angle_deg == pytest.approx(math.degrees(math.atan(0.125)))
    assert i.ideal_exit_mm(dim=2) == pytest.approx(24.19, abs=0.01)
    assert i.ideal_exit_mm() == pytest.approx(27.29, abs=0.01)
    assert i.ideal_exit_mm(shape="circumscribed") == pytest.approx(34.21, abs=0.01)
    assert e.min_acceptance_deg() == pytest.approx(math.degrees(math.asin(0.05)))
    assert e.min_acceptance_deg(n=1.5) == pytest.approx(4.301, abs=1e-3)
    c = ConcentratorSetup()
    assert c.ideal_aperture_mm(30.0) == pytest.approx(6.0)
    assert c.ideal_acceptance_deg(6.0) == pytest.approx(30.0)
    assert c.etendue(dim=2, n=1.5) == pytest.approx(9.0)
    assert c.etendue(shape="square") == pytest.approx(9.0 * math.pi)
    assert shape_area_mm2(3.0, "circumscribed") == pytest.approx(2 * shape_area_mm2(3.0, "disc"))
    assert e.check(61.0, 10.0).fits is False and e.check(60.0, 60.0).fits
    with pytest.raises(SetupError):
        Envelope(diameter_mm=4.0).min_acceptance_deg(n=1.5)
    with pytest.raises(SetupError):
        c.etendue(dim=4)
    changed = setups_dict(replace(c, receiver_mm=5.0), e)
    assert changed["concentrator"]["receiver_mm"] == 5.0 and changed["Envelope"]["diameter_mm"] == 60.0
    assert set(COMMON) == {"concentrator", "finite source", "illuminator", "envelope"}


@pytest.mark.parametrize("dim", [2, 3])
def test_c_econ_01_sunlight_power_through_the_aperture(dim):
    c = ConcentratorSetup()
    rays = c.rays(10.0, (0.0, 20.0), -90.0, tilt_deg=25.0, n_rays=5000, dim=dim, seed=3)
    area = 10.0 if dim == 2 else math.pi * 25.0
    assert rays.power_w == pytest.approx(1e-3 * area * math.cos(math.radians(25.0)))
    # every ray crosses the aperture's plane within the aperture (the plane square to the axis)
    d = delivered(rays.positions, rays.directions, rays.flux, (0.0, 20.0), -90.0, 10.0 + 1e-9, dim=dim)
    assert d.rays_in == rays.n_rays and d.fraction == pytest.approx(1.0)
    off = np.degrees(np.arccos(np.clip(-rays.directions[:, 1], -1, 1)))
    assert off.min() >= 25.0 - c.sun_half_angle_deg - 1e-9 and off.max() <= 25.0 + c.sun_half_angle_deg + 1e-9


def test_c_econ_01_the_setups_formulas_power_and_refusals():
    """The exact parts of the setups (the cited sizes and the statistics are the validation tests'): each ideal
    size by its formula, a set of rays carrying the setup's power, rays on the dome and within the cone."""
    f, i, e, c = FiniteSourceSetup(), IlluminatorSetup(), Envelope(), ConcentratorSetup()
    assert f.distance_mm == pytest.approx(125.0 / math.tan(math.radians(5.0)), rel=1e-12)
    assert f.ideal_entrance_mm(dim=2) == pytest.approx(3.0 / math.sin(math.radians(5.0)), rel=1e-12)
    assert f.ideal_entrance_mm(shape="square") == pytest.approx(math.sqrt(4 * 9.0 / math.pi) / math.sin(math.radians(5)),
                                                                rel=1e-12)
    assert i.target_half_angle_deg == pytest.approx(math.degrees(math.atan(0.125)), rel=1e-12)
    assert i.ideal_exit_mm(dim=2) > 0.0 and i.ideal_exit_mm(shape="circumscribed") > i.ideal_exit_mm()
    assert e.min_acceptance_deg() == pytest.approx(math.degrees(math.asin(0.05)), rel=1e-12)
    assert c.ideal_aperture_mm(30.0) == pytest.approx(6.0, rel=1e-12) and c.ideal_acceptance_deg(6.0) == pytest.approx(30.0)
    assert c.etendue(dim=2, n=1.5) == pytest.approx(9.0, rel=1e-12) and c.etendue(shape="square") == pytest.approx(9 * math.pi)
    assert shape_area_mm2(3.0, "circumscribed") == pytest.approx(2 * shape_area_mm2(3.0, "disc"), rel=1e-12)
    assert e.check(61.0, 10.0).fits is False and e.check(60.0, 60.0).fits
    for bad in (lambda: Envelope(diameter_mm=4.0).min_acceptance_deg(n=1.5), lambda: c.etendue(dim=4),
                lambda: c.diffuse_rays(6.0, (0.0, 10.0), -90.0, half_angle_deg=0.0),
                lambda: i.dome_rays((0.0, 0.0), 90.0, diameter_mm=0.0)):
        with pytest.raises(SetupError):
            bad()
    with pytest.raises(SetupError, match="2D set has none"):
        c.rays(14.0, (0.0, 0.0), -90.0, dim=2, length_mm=60.0)
    with pytest.raises(SetupError, match="positive"):
        c.power_w(14.0, length_mm=0.0)
    # a trough: the power of its rectangle, every ray inside it
    r = c.rays(14.0, (0.0, 10.0), -90.0, length_mm=60.0, n_rays=200, lead_mm=0.0, sun=False, seed=1)
    assert r.power_w == pytest.approx(1e-3 * 14.0 * 60.0, rel=1e-12) == c.power_w(14.0, length_mm=60.0)
    assert np.abs(r.positions[:, 0]).max() <= 7.0 and np.abs(r.positions[:, 2]).max() <= 30.0
    dr = c.diffuse_rays(14.0, (0.0, 10.0), -90.0, half_angle_deg=40.0, length_mm=60.0, n_rays=50)
    assert dr.power_w == pytest.approx(1e-3 * 14.0 * 60.0, rel=1e-12)
    for dim in (2, 3):
        cone = c.diffuse_rays(6.0, (0.0, 10.0), -90.0, half_angle_deg=30.0, n_rays=200, dim=dim, seed=3)
        assert cone.power_w == pytest.approx(c.power_w(6.0, dim=dim), rel=1e-12) == pytest.approx(cone.flux.sum())
        assert np.degrees(np.arccos(np.clip(-cone.directions[:, 1], -1, 1))).max() <= 30.0 + 1e-9
        src = f.rays(30.0, (0.0, 0.0), -90.0, entrance_offset_mm=0.0, n_rays=200, dim=dim, seed=1)
        d = delivered(src.positions, src.directions, src.flux, (0.0, 0.0), -90.0, 10.0, dim=dim)
        assert src.power_w == pytest.approx(src.flux.sum(), rel=1e-12) and 0.0 <= d.power_w <= src.power_w
        dome = i.dome_rays((0.0, 0.0), 90.0, n_rays=200, dim=dim, seed=4)
        assert np.allclose(np.linalg.norm(dome.positions, axis=1), 1.5, atol=1e-5)
        assert dome.flux.sum() == pytest.approx(1.0, rel=1e-12)
        assert np.sum(dome.directions * dome.positions / 1.5, axis=1).min() > -1e-9    # all leave the dome
    tube = i.tube_rays((5.0, 1.0), 3.0, length_mm=60.0, n_rays=200, seed=3)
    radial = tube.positions[:, :2] - [5.0, 1.0]
    assert np.allclose(np.linalg.norm(radial, axis=1), 1.5, atol=1e-5) and np.all(np.abs(tube.positions[:, 2]) <= 30.0)
    assert tube.flux.sum() == pytest.approx(tube.power_w, rel=1e-12)
    assert np.all(np.sum(radial / 1.5 * tube.directions[:, :2], axis=1) > 0.0)            # all outwards
    with pytest.raises(SetupError):
        i.tube_rays((0.0, 0.0), 3.0, n_rays=10)                                         # 3D needs its length
    assert e.as_dict()["diameter_mm"] == e.diameter_mm


@pytest.mark.validation
@pytest.mark.parametrize("dim,width", [(2, 3.0), (3, 3.0)])
def test_c_econ_01_finite_source_gives_its_irradiance_at_the_receiver(dim, width):
    f = FiniteSourceSetup()
    rays = f.rays(30.0, (0.0, 0.0), -90.0, entrance_offset_mm=0.0, n_rays=200_000, dim=dim, seed=1)
    d = delivered(rays.positions, rays.directions, rays.flux, (0.0, 0.0), -90.0, width, dim=dim)
    area = width if dim == 2 else math.pi * width ** 2 / 4
    assert _within(d, 1e-3 * area)
    # the source's light through the entrance, nearly E · area for a small entrance far from it
    a_e = 30.0 if dim == 2 else math.pi * 225.0
    assert rays.power_w == pytest.approx(1e-3 * a_e, rel=2e-3)


@pytest.mark.parametrize("dim", [2, 3])
def test_c_econ_01_lambertian_emitter_share_on_the_target(dim):
    i = IlluminatorSetup()
    rays = i.rays((0.0, 0.0), 90.0, n_rays=200_000, dim=dim, seed=2)
    assert rays.power_w == pytest.approx(1.0) and rays.flux.sum() == pytest.approx(1.0)
    d = delivered(rays.positions, rays.directions, rays.flux, i.target_centre((0.0, 0.0), 90.0), 90.0, i.target_mm,
                  dim=dim, where="the target")
    s = math.sin(math.radians(i.target_half_angle_deg))
    # a small emitter's share: sin α in 2D, sin² α for a disc in 3D (to the emitter's size over the distance)
    assert _within(d, s if dim == 2 else s * s, k=5.0)


def test_c_econ_01_rays_as_a_rayfile_land_where_they_are():
    rays = ConcentratorSetup().rays(6.0, (1.0, 8.0), -90.0, tilt_deg=10.0, n_rays=50, seed=5)
    rf = rays.to_rayfile()
    ax = source_axes({"direction_deg": 90.0, "roll_deg": 0.0})
    rot = np.array([ax["e_out"], ax["e_in"], ax["n"]])
    assert np.allclose(rf.positions @ rot, rays.positions) and np.allclose(rf.directions @ rot, rays.directions)
    assert rf.total_flux == pytest.approx(rays.power_w)
    with pytest.raises(SetupError):
        rays.to_2d(None)


def test_c_econ_01_delivered_counts_only_rays_travelling_along_the_axis():
    p = np.array([[0.0, 1.0, 0.0], [0.0, 1.0, 0.0], [5.0, 1.0, 0.0], [0.0, -1.0, 0.0], [1.4, 1.0, 1.4]])
    d = np.array([[0.0, -1.0, 0.0], [0.0, 1.0, 0.0], [0.0, -1.0, 0.0], [0.0, -1.0, 0.0], [0.0, -1.0, 0.0]])
    f = np.ones(5)
    disc = delivered(p, d, f, (0.0, 0.0), -90.0, 3.0)
    square = delivered(p, d, f, (0.0, 0.0), -90.0, 3.0, shape="square")
    assert disc.rays_in == 1 and square.rays_in == 2          # the corner ray is in the square only
    with pytest.raises(SetupError):
        delivered(p, d, f, (0.0, 0.0), -90.0, 3.0, shape="hexagon")


def test_c_econ_01_a_receiver_that_takes_light_within_an_angle():
    """``within_deg``: rays arriving further off the axis than the receiver's acceptance do not count."""
    angles = np.radians([0.0, 30.0, 69.9, 70.1, 85.0])
    d = np.c_[np.sin(angles), -np.cos(angles), np.zeros(5)]
    p = np.zeros((5, 3)) - 0.1 * d                     # each just above the receiver's centre
    f = np.ones(5)
    assert delivered(p, d, f, (0.0, 0.0), -90.0, 3.0, dim=2).rays_in == 5
    assert delivered(p, d, f, (0.0, 0.0), -90.0, 3.0, dim=2, within_deg=70.0).rays_in == 3
    assert delivered(p, d, f, (0.0, 0.0), -90.0, 3.0, within_deg=90.0).rays_in == 5
    for bad in (0.0, 95.0):
        with pytest.raises(SetupError):
            delivered(p, d, f, (0.0, 0.0), -90.0, 3.0, within_deg=bad)


def test_c_econ_01_a_2d_trace_of_the_setup_through_a_cpc():
    scene = Scene()
    cpc = CPC(scene, 3.0, 30.0, name="cpc")
    for mirror in cpc.objects():
        scene.add_object(mirror)
    (d, c) = cpc.aperture
    n_objects = len(scene.objs)
    shares = {}
    for tilt in (20.0, 29.0, 31.0):
        rays = ConcentratorSetup().rays(abs(c[0] - d[0]), (0.0, d[1]), -90.0, tilt_deg=tilt, n_rays=400, dim=2,
                                        lead_mm=0.5, seed=1)
        p, u, f = trace_setup_2d(scene, rays)
        shares[tilt] = delivered(p, u, f, (0.0, 0.0), -90.0, 3.0, dim=2, of_w=rays.power_w, rays=rays.n_rays).fraction
    assert shares[20.0] == pytest.approx(1.0) and shares[29.0] == pytest.approx(1.0) and shares[31.0] == 0.0
    assert len(scene.objs) == n_objects                     # the source taken out again


@pytest.mark.validation
@pytest.mark.parametrize("dim", [2, 3])
def test_c_econ_01_light_filling_the_acceptance(dim):
    """``diffuse_rays``: E · area through the aperture, directions by projected solid angle within the cone."""
    setup = ConcentratorSetup()
    rays = setup.diffuse_rays(6.0, (0.0, 10.0), -90.0, half_angle_deg=30.0, n_rays=100_000, dim=dim, seed=3)
    assert rays.power_w == pytest.approx(setup.power_w(6.0, dim=dim)) == pytest.approx(rays.flux.sum())
    off = np.degrees(np.arccos(np.clip(-rays.directions[:, 1], -1, 1)))
    s = math.sin(math.radians(15.0)) / math.sin(math.radians(30.0))
    assert np.mean(off <= 15.0) == pytest.approx(s if dim == 2 else s * s, abs=0.01)
    assert off.max() <= 30.0 + 1e-9
    with pytest.raises(SetupError):
        setup.diffuse_rays(6.0, (0.0, 10.0), -90.0, half_angle_deg=0.0)


@pytest.mark.validation
def test_c_econ_01_an_ideal_concentrator_takes_the_etendue_s_share_of_light_filling_an_angle():
    """A 2D CPC of 30° takes all the light filling ±30°, and sin 30° / sin 40° of the light filling ±40°."""
    scene = Scene()
    cpc = CPC(scene, 3.0, 30.0, name="cpc")
    for mirror in cpc.objects():
        scene.add_object(mirror)
    (d, c) = cpc.aperture
    share = {}
    for h in (30.0, 40.0):
        rays = ConcentratorSetup().diffuse_rays(abs(c[0] - d[0]), (0.0, d[1]), -90.0, half_angle_deg=h, n_rays=4000,
                                                dim=2, lead_mm=0.5, seed=4)
        p, u, f = trace_setup_2d(scene, rays)
        share[h] = delivered(p, u, f, (0.0, 0.0), -90.0, 3.0, dim=2, of_w=rays.power_w, rays=rays.n_rays)
    assert share[30.0].fraction > 0.999
    expected = math.sin(math.radians(30.0)) / math.sin(math.radians(40.0))
    assert _within(share[40.0], expected * share[40.0].of_w)


def test_c_econ_01_an_immersed_receiver_counts_each_ray_once():
    from ray_tracing_shapely.optical_elements.prisms.base_prism import BasePrism

    n = 1.491
    scene = Scene()
    slab = BasePrism.from_vertices(scene, [(-5.0, 0.0), (5.0, 0.0), (5.0, 4.0), (-5.0, 4.0)], n=n)
    scene.add_object(slab)
    rays = ConcentratorSetup().rays(6.0, (0.0, 4.0), -90.0, n_rays=200, dim=2, sun=False, seed=1)
    got = arrivals_2d(scene, rays, (0.0, 0.0), -90.0, 6.0)
    fresnel = ((n - 1) / (n + 1)) ** 2
    # every ray reaches the bottom face once: 1 - R through the top; the light reflected back up and down again
    # (R² of it, and more) is not counted a second time
    assert got.fraction == pytest.approx(1 - fresnel, abs=1e-6)
    assert got.rays_in == rays.n_rays


def _estimate(p05, median, p95):
    return SimpleNamespace(band=SimpleNamespace(p05=p05, median=median, p95=p95))


@pytest.mark.validation
def test_c_econ_01_a_trough_s_rectangular_aperture():
    c, f = ConcentratorSetup(), FiniteSourceSetup()
    assert c.power_w(14.0, length_mm=60.0) == pytest.approx(1e-3 * 14.0 * 60.0)
    r = c.rays(14.0, (0.0, 10.0), -90.0, length_mm=60.0, n_rays=4000, lead_mm=0.0, sun=False, seed=1)
    assert r.power_w == pytest.approx(1e-3 * 14.0 * 60.0)
    assert np.abs(r.positions[:, 0]).max() <= 7.0 and np.abs(r.positions[:, 2]).max() <= 30.0
    assert np.abs(r.positions[:, 2]).max() > 29.0 and np.abs(r.positions[:, 0]).max() > 6.9
    dr = c.diffuse_rays(14.0, (0.0, 10.0), -90.0, half_angle_deg=40.0, length_mm=60.0, n_rays=200)
    assert dr.power_w == pytest.approx(1e-3 * 14.0 * 60.0)
    # the finite source through a long entrance: its power grows with the entrance's area
    a = f.rays(20.0, (0.0, 0.0), -90.0, entrance_offset_mm=30.0, length_mm=60.0, n_rays=20000, seed=2)
    b = f.rays(20.0, (0.0, 0.0), -90.0, entrance_offset_mm=30.0, length_mm=30.0, n_rays=20000, seed=2)
    assert a.power_w / b.power_w == pytest.approx(2.0, rel=0.01)
    with pytest.raises(SetupError, match="2D set has none"):
        c.rays(14.0, (0.0, 0.0), -90.0, dim=2, length_mm=60.0)
    with pytest.raises(SetupError, match="positive"):
        c.power_w(14.0, length_mm=0.0)


def test_c_econ_01_a_tubular_receiver():
    assert tube_etendue(3.0, dim=2) == pytest.approx(2 * math.pi * 3.0)
    assert tube_etendue(3.0, length_mm=60.0) == pytest.approx(math.pi * math.pi * 3.0 * 60.0)
    with pytest.raises(SetupError, match="length_mm"):
        tube_etendue(3.0)
    scene = Scene()
    cmpc = CMPC(scene, 3.0, 40.0)
    for m in cmpc.mirrors:
        scene.add_object(m)
    (C, D) = cmpc.aperture
    # the ideal CMPC: its aperture times 2 sin θ is the tube's 2D étendue
    assert cmpc.aperture_width * 2 * math.sin(math.radians(40.0)) == pytest.approx(tube_etendue(3.0, dim=2))
    c = ConcentratorSetup()
    for tilt, share in ((0.0, 1.0), (35.0, 1.0), (45.0, 0.0)):
        rays = c.rays(cmpc.aperture_width, (0.0, C[1]), -90.0, tilt_deg=tilt, dim=2, n_rays=400, lead_mm=0.5,
                      seed=3)
        got = tube_arrivals_2d(scene, rays, (0.0, 0.0), 3.0)
        assert got.fraction == pytest.approx(share, abs=1e-12)
        assert got.rays_in == (400 if share else 0)                                     # each ray once
    with pytest.raises(SetupError, match="diameter_mm"):
        tube_arrivals_2d(scene, rays, (0.0, 0.0), 0.0)


def test_c_econ_02_cost_per_watt_needs_a_traced_power(tmp_path):
    got = Delivered(power_w=0.5, sigma_w=0.01, of_w=0.6, rays_in=900, rays=1000, where="the receiver")
    one = design_economics("cpc", _estimate(0.8, 1.0, 1.3), got)
    assert one.cost == {"low": 0.8, "median": 1.0, "high": 1.3}
    assert one.per_w["median"] == pytest.approx(2.0)
    assert one.per_w["low"] == pytest.approx(0.8 / 0.52) and one.per_w["high"] == pytest.approx(1.3 / 0.48)
    with pytest.raises(EconomicsError, match="C-ECON-02"):
        design_economics("cpc", _estimate(0.8, 1.0, 1.3), 0.5)
    with pytest.raises(EconomicsError):
        design_economics("cpc", object(), got)
    module = design_economics("two-stage", [("primary", _estimate(1, 2, 3), 1), ("secondary", _estimate(0.1, 0.2, 0.3), 2)],
                              got, assembly_eur=0.05)
    assert module.cost["median"] == pytest.approx(2 + 0.4 + 0.05)
    assert any("wider" in n for n in module.notes)
    path = write_result(tmp_path / "r" / "result.json", {"example": "2.1", "setups": setups_dict(ConcentratorSetup()),
                                                         "economics": one})
    back = read_result(path)
    assert back["economics"]["per_w"]["median"] == pytest.approx(2.0) and back["setups"]["concentrator"]["receiver_mm"] == 3.0
    with pytest.raises(EconomicsError):
        write_result(tmp_path / "x.json", {"example": "2.1"})


@pytest.mark.validation
@pytest.mark.parametrize("dim, below", [(3, 0.25), (2, 0.5 - 1 / math.pi)])
def test_c_econ_01_a_domed_emitter(dim, below):
    """The emitting hemisphere: every ray starts on the dome, the power is the emitter's, and the share that
    leaves towards the dome's own base plane is its closed form, (1 - cos α) / 2 averaged over the dome."""
    rays = IlluminatorSetup().dome_rays((0.0, 0.0), 90.0, n_rays=200_000, dim=dim, seed=4)
    r = np.linalg.norm(rays.positions, axis=1)
    assert np.allclose(r, 1.5, atol=1e-5) and (rays.positions[:, 1] >= -1e-6).all()
    assert rays.flux.sum() == pytest.approx(1.0) and np.allclose(np.linalg.norm(rays.directions, axis=1), 1.0)
    if dim == 2:
        assert np.allclose(rays.positions[:, 2], 0.0) and np.allclose(rays.directions[:, 2], 0.0)
    share = (rays.directions[:, 1] < 0).mean()
    assert share == pytest.approx(below, abs=4 * math.sqrt(below * (1 - below) / rays.n_rays))
    # Lambertian about each normal: cos(angle to the normal) has mean 2/3 in 3D, π/4 in 2D
    cos_n = np.sum(rays.directions * rays.positions / 1.5, axis=1)
    assert cos_n.min() > -1e-9 and cos_n.mean() == pytest.approx(2 / 3 if dim == 3 else math.pi / 4, abs=5e-3)
    with pytest.raises(SetupError):
        IlluminatorSetup().dome_rays((0.0, 0.0), 90.0, diameter_mm=0.0)


def test_a_spot_profile_is_the_light_delivered_and_the_merit_on_the_same_rays():
    from ray_tracing_shapely.analysis.light_merit import LightMerit

    g = np.random.default_rng(5)
    k, L, R = 4000, 1000.0, 60.0
    xy = g.normal(0.0, 3.0, (k, 2))                                    # on the plane a = 0, (b, c)
    slopes = g.normal(0.0, 0.04, (k, 2))
    d = np.c_[np.ones(k), slopes]
    d /= np.linalg.norm(d, axis=1)[:, None]
    p = np.c_[np.zeros(k), xy]
    w = g.uniform(0.5, 1.5, k)
    w[:10] = 0.0
    d[10:20] *= -1.0                                                  # going back: never counted
    prof = spot_profile(p, d, w, (L, 0.0), 0.0, R, radii=(R / 2, R, 2 * R), of_w=w.sum() * 1.25)
    got = delivered(p, d, w, (L, 0.0), 0.0, 2 * R, of_w=w.sum() * 1.25)
    assert prof.share == pytest.approx(got.fraction, abs=1e-12) and prof.sigma * prof.of_w == pytest.approx(got.sigma_w)
    assert sum(prof.ring_shares) == pytest.approx(prof.share, abs=1e-12)
    assert prof.encircled[1] == (R, pytest.approx(prof.share, abs=1e-12)) and prof.encircled[0][1] < prof.share
    assert len(prof.ring_edges_mm) == 9 and prof.ring_edges_mm[-1] == R and np.mean(prof.relative) == pytest.approx(1)
    m = LightMerit(spot_radius_mm=R, distances_mm=(L,), evenness_weight=0.0)
    planar = np.c_[d[:, 1], d[:, 2], d[:, 0]]                         # the merit's frame: z along the axis
    v = m(xy, planar, w)                                               # a share of the power it is given
    assert v.share / 1.25 == pytest.approx(prof.share, abs=1e-12)
    assert v.unevenness == pytest.approx(prof.unevenness, abs=1e-12)
    with pytest.raises(SetupError, match="positive radius"):
        spot_profile(p, d, w, (L, 0.0), 0.0, 0.0)

