"""
Python-specific module: test imaging layout -- a lens laid out to first order, by the y-nu trace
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
layout
===============================================================================
Made-up layouts: a thick lens by its surfaces has the power of the thick-lens
formula; the marginal and chief rays pass the stop's edge and centre; the
invariant is the same in every space; a telephoto from two_group images at
its back focal distance; a thin lens at finite conjugates has m = l'/l and
its working F-numbers; the solver finds two powers for an image position and
height, holds its bounds; and the refusals.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging import (Layout, angle_solve, clear_diameters, image_distance_solve,
                                                          layout_chief, layout_invariant, layout_marginal,
                                                          layout_power, magnification, nodal_field_angle_deg,
                                                          solve_layout, telephoto, trace_layout, working_f_number)


def test_a_thick_lens_by_its_surfaces_has_the_thick_lens_power():
    c1, c2, t, n = 0.03, -0.01, 4.0, 1.6
    lens = Layout.surfaces([c1, c2], [t, 0.0], [n, 1.0])
    phi = (n - 1) * (c1 - c2) + t * (n - 1) ** 2 / n * c1 * c2          # the lensmaker's equation
    assert layout_power(lens) == pytest.approx(phi, rel=1e-14)
    ray = trace_layout(lens, 2.0, 0.0)
    assert ray.slopes[1] == pytest.approx(-2.0 * (n - 1) * c1)          # n'u' = nu - y (n' - n) c
    assert ray.heights[2] == pytest.approx(2.0 + t * ray.slopes[1] / n)  # y' = y + t (n'u') / n'


def test_marginal_and_chief_pass_the_stop_and_the_invariant_holds_in_every_space():
    lens = Layout((0.01, -0.02, 0.015), (12.0, 9.0, 60.0), object_distance=300.0, stop=2)
    m = layout_marginal(lens, stop_semi=4.0)
    c = layout_chief(lens, height=-25.0)
    assert m.heights[0] == 0.0 and m.heights[2] == pytest.approx(4.0)
    assert c.heights[0] == -25.0 and c.heights[2] == pytest.approx(0.0, abs=1e-12)
    H = [layout_invariant(m, c, space=j) for j in range(4)]
    assert max(H) - min(H) < 1e-12
    assert clear_diameters(m, c) == pytest.approx(tuple(2 * (abs(a) + abs(b))
                                                        for a, b in zip(m.at_surfaces, c.at_surfaces)))
    assert nodal_field_angle_deg(H[1], m.heights[1]) == pytest.approx(math.degrees(math.atan(-H[1] / m.heights[1])))


def test_a_telephoto_from_two_group_images_at_its_back_focal_distance():
    fA, fB, d = telephoto(200.0, 160.0)
    lens = Layout((1 / fA, 1 / fB), (d, 160.0 - d))
    assert 1 / layout_power(lens) == pytest.approx(200.0, rel=1e-12)
    m = layout_marginal(lens, y1=10.0)
    assert image_distance_solve(lens, m) == pytest.approx(160.0 - d, rel=1e-12)
    c = layout_chief(lens, nu_bar=0.1)
    assert c.image_height == pytest.approx(200.0 * 0.1, rel=1e-12)       # h' = f tan(theta)


def test_a_thin_lens_at_finite_conjugates():
    f, l = 50.0, -75.0
    lp = 1 / (1 / f + 1 / l)
    lens = Layout((1 / f,), (lp,), object_distance=-l)
    m = layout_marginal(lens, nu0=0.1)
    assert m.image_height == pytest.approx(0.0, abs=1e-12)
    assert magnification(m) == pytest.approx(lp / l, rel=1e-12)
    D = 2 * m.heights[1]
    fno = f / D
    assert working_f_number(fno, magnification(m)) == pytest.approx(-1 / (2 * m.slopes[-1]), rel=1e-12)
    assert working_f_number(fno, magnification(m), side="object") == pytest.approx(1 / (2 * m.slopes[0]), rel=1e-12)
    assert angle_solve(m.heights[1], m.slopes[0], m.slopes[1]) == pytest.approx(1 / f, rel=1e-12)


def test_the_solver_finds_two_powers_for_an_image_place_and_size_and_holds_its_bounds():
    def lens(p):
        return Layout((0.02, p[0], p[1]), (40.0, 30.0, 200.0), object_distance=80.0)

    def residuals(p):
        L = lens(p)
        return [layout_marginal(L, nu0=0.05).image_height, layout_chief(L, height=-5.0).image_height - 30.0]

    s = solve_layout(residuals, [0.01, -0.01])
    assert s.converged and s.norm < 1e-10
    m, c = layout_marginal(lens(s.x), nu0=0.05), layout_chief(lens(s.x), height=-5.0)
    assert m.image_height == pytest.approx(0.0, abs=1e-9) and c.image_height == pytest.approx(30.0, abs=1e-9)
    held = solve_layout(lambda v: [v[0] - 3.0], [0.0], upper=[1.0])
    assert held.x[0] == 1.0 and not held.converged


def test_refusals():
    with pytest.raises(ValueError, match="one space after each surface"):
        Layout((0.01, 0.02), (10.0,))
    with pytest.raises(ValueError, match="the stop"):
        Layout((0.01,), (10.0,), stop=2)
    inf = Layout((0.01,), (100.0,))
    with pytest.raises(ValueError, match="exactly one"):
        layout_marginal(inf, y1=1.0, stop_semi=1.0)
    with pytest.raises(ValueError, match="infinity"):
        layout_marginal(inf, nu0=0.1)
    with pytest.raises(ValueError, match="nu_bar"):
        layout_chief(inf, height=1.0)
    with pytest.raises(ValueError, match="on the axis"):
        angle_solve(0.0, 0.1, 0.0)
    with pytest.raises(ValueError, match="side"):
        working_f_number(4.0, -1.0, side="pupil")
