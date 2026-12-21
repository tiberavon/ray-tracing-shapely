"""
Python-specific module: test thermal shapes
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
A part's cooling beyond the plate: the box, the cylinder, the finite elements (`C-MFG-22`)
===============================================================================
- The series: a box with two sides that do not end is the plate; the plate's
  series is eq. 8.2 once its first term dominates; a long cylinder's first
  zero and coefficient are J0's; the shape factor does not depend on the
  diffusivity.
- The finite elements agree with the series: a revolved square section (a
  cylinder as long as it is wide), an extruded square (a cube), and a box on
  tetrahedra; the part's mean reaches the ejection temperature before its
  hottest point.
- The wall behind a contact length k / h_c: the cube's hottest point agrees
  with the product of the plate's series with its Biot roots (λ tan λ = Bi).
- When a share of the volume may stay hotter: the times agree with the
  series' own field sampled on a fine grid (a cube, held and behind a contact;
  a cylinder, which checks the revolved part's r weighting). One run reads any
  share, any ejection temperature, and another diffusivity (t ∝ 1/α).
- What they refuse: a shape with no dimension that ends, a cylinder with no
  diameter, a revolved section at r < 0, a share outside 0-0.5, a negative
  contact length, a time the run did not cool to.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.manufacturing import ManufacturingError
from ray_tracing_shapely.optical_elements.manufacturing import thermal as TH
from ray_tracing_shapely.optical_elements.manufacturing.materials import ThermalBlock

PMMA = TH.FITTED_THERMAL["PMMA"]


# --- the series ----------------------------------------------------------------------------

def test_a_box_with_two_open_sides_is_the_plate_and_the_plate_is_eq_8_2():
    assert TH.shape_factor("box", [4.0, None, None], PMMA) == pytest.approx(1.0, abs=1e-12)
    assert TH.series_cooling("slab", [4.0], PMMA) == pytest.approx(TH.slab_cooling(4.0, PMMA), rel=1e-4)
    assert TH.series_cooling("box", [4.0, 5.0, 6.0], PMMA) == pytest.approx(
        TH.series_cooling("box", [6.0, 4.0, 5.0], PMMA), rel=1e-12)


def test_the_long_cylinder_and_the_cube_follow_their_first_terms():
    lam, coef = TH._bessel_terms()[0]
    assert lam == pytest.approx(2.404825557695773, abs=1e-12) and coef == pytest.approx(1.601974697, abs=1e-8)
    a, alpha, t = 4.0, 0.1, 200.0                                   # Fo = 1.25: the first term alone
    cube = TH.centre_share("box", [a, a, a], alpha, t)
    assert cube == pytest.approx((4 / math.pi) ** 3 * math.exp(-3 * math.pi ** 2 * alpha * t / a ** 2), rel=1e-9)
    rod = TH.centre_share("cylinder", [a, None], alpha, t)
    assert rod == pytest.approx(coef * math.exp(-lam ** 2 * alpha * t / (a / 2) ** 2), rel=1e-9)


def test_the_shape_factor_is_the_temperatures_not_the_diffusivity():
    slow = ThermalBlock(0.05, PMMA.melt_C, PMMA.mould_C, PMMA.eject_C, "t")
    fast = ThermalBlock(0.20, PMMA.melt_C, PMMA.mould_C, PMMA.eject_C, "t")
    assert TH.shape_factor("cylinder", [4.0, 4.0], slow) == pytest.approx(
        TH.shape_factor("cylinder", [4.0, 4.0], fast), rel=1e-9)
    band = TH.shape_cooling_band("box", [4.0, 4.0, 4.0], {"fitted": PMMA})
    assert band.low == pytest.approx(TH.slab_cooling(4.0, PMMA) * TH.shape_factor("box", [4.0, 4.0, 4.0], PMMA))


@pytest.mark.parametrize("shape,dims,reason", [
    ("box", [None, None, None], "at least one dimension"),
    ("cylinder", [None, 4.0], "needs its diameter"),
    ("sphere", [4.0], "one of"),
    ("box", [4.0, 4.0], "takes 3"),
])
def test_shapes_refused_say_why(shape, dims, reason):
    with pytest.raises(ManufacturingError, match=reason):
        TH.shape_factor(shape, dims, PMMA)


# --- the finite elements --------------------------------------------------------------------

def test_the_finite_elements_agree_with_the_series():
    pytest.importorskip("skfem")
    from ray_tracing_shapely.optical_elements.manufacturing import thermal_fem as FEM

    cyl = FEM.revolved_cooling([(0, 0), (2, 0), (2, 4), (0, 4)], PMMA, h_mm=0.1)
    assert cyl.hottest_s == pytest.approx(TH.series_cooling("cylinder", [4.0, 4.0], PMMA), rel=3e-3)
    assert cyl.mean_s < cyl.hottest_s
    cube = FEM.extruded_cooling([(0, 0), (4, 0), (4, 4), (0, 4)], 4.0, PMMA, h_mm=0.1)
    assert cube.hottest_s == pytest.approx(TH.series_cooling("box", [4.0, 4.0, 4.0], PMMA), rel=3e-3)
    bar = FEM.extruded_cooling([(0, 0), (4, 0), (4, 4), (0, 4)], None, PMMA, h_mm=0.1)
    assert bar.hottest_s == pytest.approx(TH.series_cooling("box", [4.0, 4.0, None], PMMA), rel=3e-3)
    tet = FEM.box_cooling([4.0, 4.0, 4.0], PMMA, n=12)
    assert tet.hottest_s == pytest.approx(TH.series_cooling("box", [4.0, 4.0, 4.0], PMMA), rel=0.04)


def test_a_revolved_section_lies_at_positive_r():
    pytest.importorskip("skfem")
    from ray_tracing_shapely.optical_elements.manufacturing import thermal_fem as FEM

    with pytest.raises(ManufacturingError, match="r >= 0"):
        FEM.revolved_cooling([(-1, 0), (2, 0), (2, 4), (-1, 4)], PMMA)


# --- the wall's contact, and the share of the volume left hot ----------------------------------

def _series_share(fields, weights, t_hi, goal, share):
    """The time a separable series field's volume share above ``goal`` falls to ``share`` (bisection)."""
    lo, hi = 0.0, t_hi
    for _ in range(36):
        mid = 0.5 * (lo + hi)
        f = fields(mid)
        lo, hi = (mid, hi) if (weights * (f > goal)).sum() / weights.sum() > share else (lo, mid)
    return lo


@pytest.mark.parametrize("contact", [0.0, 0.2])
def test_a_cube_s_criteria_agree_with_its_series(contact):
    pytest.importorskip("skfem")
    from ray_tracing_shapely.optical_elements.manufacturing import thermal_fem as FEM

    cube = FEM.extruded_cooling([(0, 0), (4, 0), (4, 4), (0, 4)], 4.0, PMMA, h_mm=0.15, contact_mm=contact)
    lam, c = FEM._slab_modes(4.0, contact)
    z = (np.arange(80) + 0.5) / 80

    def plate(t):
        return np.cos(np.outer(z, lam)) @ (c * np.exp(-lam ** 2 * PMMA.alpha_mm2_s * t / 4.0))

    def centre(t):
        return float(plate(t)[0]) ** 3

    def field(t):
        p = plate(t)
        return p[:, None, None] * p[None, :, None] * p[None, None, :]

    hot = _series_share(lambda t: np.array([centre(t)]), np.ones(1), 300.0, cube.target, 0.0)
    assert cube.hottest_s == pytest.approx(hot, rel=3e-3)
    for share in (0.1, 0.25, 0.5):
        assert cube.time(share) == pytest.approx(_series_share(field, np.ones((80,) * 3), 300.0, cube.target,
                                                               share), rel=0.015)
    assert cube.time(0.0) == pytest.approx(cube.hottest_s, rel=1e-12)
    assert cube.time(0.5) < cube.time(0.25) < cube.hottest_s          # (the mean may lie above the median)


def test_a_cylinder_s_share_weighs_by_radius_and_one_run_reads_any_target():
    pytest.importorskip("skfem")
    from scipy.special import j0, j1, jn_zeros

    from ray_tracing_shapely.optical_elements.manufacturing import thermal_fem as FEM

    cyl = FEM.revolved_cooling([(0, 0), (2, 0), (2, 4), (0, 4)], PMMA, h_mm=0.05, above=0.25,
                               until=None)
    lr = jn_zeros(0, 60)
    cr = 2 / (lr * j1(lr))
    lam, c = FEM._slab_modes(4.0, 0.0)
    x = (np.arange(300) + 0.5) / 300
    a = PMMA.alpha_mm2_s

    def field(t):
        radial = j0(np.outer(x, lr)) @ (cr * np.exp(-lr ** 2 * a * t / 4.0))
        axial = np.cos(np.outer(x, lam)) @ (c * np.exp(-lam ** 2 * a * t / 4.0))
        return radial[:, None] * axial[None, :]

    weights = np.repeat(x[:, None], 300, axis=1)
    assert cyl.eject_s == pytest.approx(_series_share(field, weights, 300.0, cyl.target, 0.25), rel=5e-3)
    lower = 0.6 * cyl.target                                         # a lower ejection temperature, same run
    assert cyl.time(0.25, lower) == pytest.approx(_series_share(field, weights, 300.0, lower, 0.25), rel=5e-3)
    assert cyl.time(0.25, alpha_mm2_s=2 * a) == pytest.approx(cyl.eject_s / 2, rel=1e-12)


def test_the_contact_length_and_the_share_are_checked():
    pytest.importorskip("skfem")
    from ray_tracing_shapely.optical_elements.manufacturing import thermal_fem as FEM

    assert FEM.contact_length_mm(1000.0, 0.19) == pytest.approx(0.19)
    square = [(0, 0), (2, 0), (2, 4), (0, 4)]
    with pytest.raises(ManufacturingError, match="0 to 0.5"):
        FEM.revolved_cooling(square, PMMA, above=0.6)
    with pytest.raises(ManufacturingError, match="contact length"):
        FEM.revolved_cooling(square, PMMA, contact_mm=-0.1)
    with pytest.raises(ManufacturingError, match="positive"):
        FEM.contact_length_mm(0.0, 0.19)
    run = FEM.revolved_cooling(square, PMMA, h_mm=0.2, keep_fields=True)
    points, triangles, fields = run.fields
    assert len(fields) == len(run.history) and fields[0].shape == (points.shape[1],) and triangles.shape[0] == 3
    with pytest.raises(ManufacturingError, match="lower until"):
        run.time(0.0, 0.5 * run.target)


def test_a_thin_cap_meshes_without_flat_triangles_and_cools_behind_a_contact():
    """The RXI of the 24 notebooks: a cap 0.04 mm thin over its receiver. Three points along one straight edge once
    made a triangle of no area, whose stiffness (~1e16) a wall behind a contact left free to grow."""
    pytest.importorskip("skfem")
    from shapely.geometry import box

    from ray_tracing_shapely.blocks import call_block
    from ray_tracing_shapely.optical_elements.manufacturing import thermal_fem as FEM
    from ray_tracing_shapely.optical_elements.manufacturing.geometry import outline_polygon

    entry = call_block("RXIOpticDirect", {"r1": [-1, 0], "r2": [1, 0], "half_angle_deg": "7.8 deg"})["entry"]
    scene = call_block("assemble", {}, wired={"entries": [entry]})["scene"]
    half = outline_polygon(scene.objs[0]).intersection(box(0, -100, 100, 100))      # revolved about x = 0
    mesh = FEM._mesh_polygon(half, 0.08)
    p = mesh.p[:, mesh.t]
    area = 0.5 * np.abs((p[0, 1] - p[0, 0]) * (p[1, 2] - p[1, 0]) - (p[0, 2] - p[0, 0]) * (p[1, 1] - p[1, 0]))
    assert area.min() > 1e-9 * 0.08 ** 2
    run = FEM.revolved_cooling(half, PMMA, h_mm=0.08, contact_mm=0.19, steps=40, until=0.08)
    assert max(h[1] for h in run.history) <= 1.05 and run.history[-1][1] <= 0.08
