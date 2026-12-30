"""
Python-specific module: test cardinal points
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
CARDINAL POINTS -- the six points of a centred lens, with any medium on each side
===============================================================================
Each point against its definition, by rays through the lens's matrix; the
closed cases (one surface, a ball lens); the agreement with `Group` in air;
the same points from surfaces, a `Layout`, a `LensPrescription` (whatever its
image surface is given) and a zoom listing; a matrix between other planes;
an afocal system refused; the marks drawn, one label where points coincide;
the block. The random systems, the model eye, a book zoom and Optiland are
checked in the notebook 45_p11_cardinal_points.
===============================================================================
"""

import xml.etree.ElementTree as ET

import numpy as np
import pytest

from ray_tracing_shapely.analysis.cardinal_drawing import draw_cardinal_diagram
from ray_tracing_shapely.analysis.matrix_sheet import draw_matrix_sheet
from ray_tracing_shapely.optical_elements.imaging.cardinal import (CardinalError, cardinal_points,
                                                                   cardinal_points_of_matrix, layout_cardinal_points,
                                                                   prescription_cardinal_points)
from ray_tracing_shapely.optical_elements.imaging.gaussian_beam import abcd_matrix
from ray_tracing_shapely.optical_elements.imaging.layout import Layout
from ray_tracing_shapely.optical_elements.imaging.matrices import read_matrix
from ray_tracing_shapely.optical_elements.imaging.prescription import LensPrescription, Medium, PrescriptionSurface
from ray_tracing_shapely.optical_elements.imaging.zoom import Group, ListingPosition, ZoomListing

LENS = ([1 / 38, -1 / 70], [22.0])                 # R 38 / -70, 22 mm of n 1.5168
AIR = [1.0, 1.5168, 1.0]
WATER = [1.0, 1.5168, 1.336]


def _out(c, t, n, y, nu):
    """A ray (y, n u) on the first surface, carried to the last."""
    return abcd_matrix(c, t, n) @ np.array([y, nu])


@pytest.mark.parametrize("indices", [AIR, WATER, [1.333, 1.5168, 1.0]])
def test_each_point_meets_its_definition(indices):
    c, t = LENS
    p = cardinal_points(c, t, indices)
    n, n2, L = indices[0], indices[-1], sum(t)
    # a ray from F leaves parallel to the axis; a parallel ray crosses the axis at F'
    u = 0.01
    y1, nu1 = _out(c, t, indices, -p.F * u, n * u)
    assert nu1 == pytest.approx(0.0, abs=1e-15)
    y1, nu1 = _out(c, t, indices, 1.0, 0.0)
    assert L - y1 / (nu1 / n2) == pytest.approx(p.F_prime, rel=1e-12)
    # P and P' are images of each other at magnification 1: a ray's heights there are equal
    y0, nu0 = 1.0, 0.02
    h_P = y0 + (p.P - 0.0) * nu0 / n
    y1, nu1 = _out(c, t, indices, y0, nu0)
    h_P2 = y1 + (p.P_prime - L) * nu1 / n2
    y1b, nu1b = _out(c, t, indices, 2.0, -0.01)
    assert (h_P2 - y1b - (p.P_prime - L) * nu1b / n2) / (h_P - 2.0 - p.P * -0.01 / n) == pytest.approx(1.0, rel=1e-9)
    # a ray aimed at N leaves from N' at the same angle
    y1, nu1 = _out(c, t, indices, -p.N * u, n * u)
    assert nu1 / n2 == pytest.approx(u, rel=1e-12)
    assert L - y1 / (nu1 / n2) == pytest.approx(p.N_prime, rel=1e-12)
    assert p.N - p.P == pytest.approx(p.N_prime - p.P_prime, abs=1e-12)
    assert p.N - p.P == pytest.approx(p.nodal_shift, abs=1e-12)
    assert p.focal_length == pytest.approx(1.0 / p.power)
    assert p.F_prime - p.P_prime == pytest.approx(p.rear_focal_length, rel=1e-12)
    assert p.F - p.P == pytest.approx(p.front_focal_length, rel=1e-12)


def test_the_thick_lens_in_air_and_in_water():
    c, t = LENS
    air = cardinal_points(c, t, AIR)
    assert (air.P, air.P_prime) == pytest.approx((5.484, 11.898), abs=5e-4)
    assert (air.N, air.N_prime) == (air.P, air.P_prime)
    g = Group.from_surfaces(c, t, [1.5168])
    assert (air.P, air.P_prime, air.focal_length) == pytest.approx((g.front, g.length + g.rear, g.focal_length),
                                                                   rel=1e-12)
    water = cardinal_points(c, t, WATER)
    assert (water.P, water.P_prime, water.N, water.N_prime) == pytest.approx((2.390, 5.186, 23.828, 26.623),
                                                                             abs=5e-4)
    assert (water.F, water.F_prime) == pytest.approx((-61.412, 90.426), abs=5e-4)
    assert water.rear_focal_length == pytest.approx(85.240, abs=5e-4)
    assert water.focal_length == pytest.approx(63.802, abs=5e-4)
    assert any("nodal points are" in s and "behind" in s for s in water.reading())


def test_one_surface_and_a_ball_lens():
    s = cardinal_points([1 / 30], [], [1.0, 1.5])
    assert (s.P, s.P_prime, s.N, s.N_prime) == pytest.approx((0.0, 0.0, 30.0, 30.0), abs=1e-12)
    assert str(s.P) == "0.0" and str(s.P_prime) == "0.0"           # no -0.0
    b = cardinal_points([1 / 5, -1 / 5], [10.0], [1.0, 1.5, 1.0])
    assert (b.P, b.P_prime, b.N, b.N_prime) == pytest.approx((5.0, 5.0, 5.0, 5.0), abs=1e-12)
    assert b.rear_focal_length == pytest.approx(7.5)


def test_the_same_points_from_a_layout_a_prescription_and_a_zoom_listing():
    c, t = LENS
    direct = cardinal_points(c, t, WATER)
    lay = Layout.surfaces(c, [t[0], 50.0], WATER[1:], stop=1)
    assert layout_cardinal_points(lay).positions() == pytest.approx(direct.positions(), rel=1e-12)
    surfaces = (PrescriptionSurface(radius=38.0, thickness=22.0, medium=Medium(n=1.5168)),
                PrescriptionSurface(radius=-70.0, thickness=60.0, medium=Medium(n=1.336)))
    for image in (None, PrescriptionSurface(medium=Medium(n=1.7))):     # the image surface plays no part
        lens = LensPrescription(surfaces=surfaces, stop=1, aperture=("epd", 10.0), wavelengths_um=(0.5876,),
                                primary_um=0.5876, field_angles_deg=(0.0,), image=image)
        assert prescription_cardinal_points(lens).positions() == pytest.approx(direct.positions(), rel=1e-12)
    z = ZoomListing(radii=(38.0, -70.0), thicknesses=(22.0, 60.0), indices=(1.5168, 1.336), stop=1,
                    positions=(ListingPosition({}),))
    assert z.cardinal_points(0).positions() == pytest.approx(direct.positions(), rel=1e-12)
    assert z.principal_planes(0) == pytest.approx((direct.P, direct.P_prime - 22.0), rel=1e-12)
    # a range inside it: surface 2 alone, glass in front and water behind
    alone = cardinal_points([-1 / 70], [], [1.5168, 1.336])
    assert z.cardinal_points(0, 2, 2).positions() == pytest.approx(alone.positions(), abs=1e-12)
    assert z.principal_planes(0, 2, 2) == pytest.approx((alone.P, alone.P_prime), abs=1e-12)


def test_between_other_planes_the_points_are_the_same_places():
    c, t = LENS
    direct = cardinal_points(c, t, WATER)
    lay = Layout.surfaces(c, [t[0], 70.0], WATER[1:], object_distance=150.0, stop=1)
    from ray_tracing_shapely.optical_elements.imaging.matrices import layout_steps, system_matrix
    reading = read_matrix(system_matrix(layout_steps(lay)), n_in=1.0, n_out=1.336)
    unprimed = {k: v - 150.0 for k, v in reading.cardinal.positions().items() if not k.endswith("prime")}
    primed = {k: v + 92.0 for k, v in reading.cardinal.positions().items() if k.endswith("prime")}
    assert {**unprimed, **primed} == pytest.approx(direct.positions(), rel=1e-10)


def _telescope():
    """Thin lenses of f 100 and 25, 125 apart."""
    return np.array([[1, 0], [-0.04, 1]]) @ np.array([[1, 125.0], [0, 1]]) @ np.array([[1, 0], [-0.01, 1]])


def test_an_afocal_system_has_no_cardinal_points():
    with pytest.raises(CardinalError, match="afocal"):
        cardinal_points([0.0, 0.0], [5.0], [1.0, 1.5, 1.0])                      # a flat window
    with pytest.raises(CardinalError, match="afocal"):
        cardinal_points_of_matrix(_telescope(), 125.0)          # a Kepler telescope
    assert read_matrix([[1.0, 5.0], [0.0, 1.0]]).cardinal is None


def test_the_drawing_shares_a_label_where_points_coincide_and_points_off_the_page_get_an_arrow():
    c, t = LENS
    air = draw_cardinal_diagram(c, t, AIR)
    ET.fromstring(air.svg)
    assert sorted(m["label"] for m in air.marks) == sorted(["F", "P = N", "P′ = N′", "F′"])
    water = draw_cardinal_diagram(c, t, WATER)
    assert len(water.marks) == 6 and all(m["inside"] for m in water.marks)
    close = draw_cardinal_diagram(c, t, AIR, window=(-5.0, 30.0))
    off = [m for m in close.marks if not m["inside"]]
    assert {m["names"][0] for m in off} == {"F", "F_prime"} and all(" at " in m["label"] for m in off)
    assert air.svg.count('class="cardinal-plane"') == 2 and air.svg.count('class="cardinal-nodal"') == 2
    sheet = draw_matrix_sheet(Layout.surfaces(c, [t[0], 70.0], WATER[1:], stop=1), stop_semi=8.0,
                              show_cardinal=True)
    assert sheet.svg.count('class="cardinal-plane"') == 2 and "cardinal points, from the first surface" in sheet.svg


def test_the_block_gives_the_points_and_a_picture(tmp_path):
    from ray_tracing_shapely.blocks import agentic as tools
    from ray_tracing_shapely.blocks import run_block
    from ray_tracing_shapely.blocks.types import BlockTypeError
    lens = {"thicknesses": [22.0], "indices": WATER}
    out = run_block("cardinal_points", {**lens, "radii": [38.0, -70.0]})
    assert out["points"]["N"] == pytest.approx(23.828, abs=5e-4)
    assert out["points"]["focal_length"] == pytest.approx(63.802, abs=5e-4)
    same = run_block("cardinal_points", {**lens, "curvatures": [1 / 38, -1 / 70]})
    assert same["points"]["P_prime"] == pytest.approx(out["points"]["P_prime"])
    for bad in ({"radii": [38.0, -70.0], "curvatures": [0.1, 0.1]}, {"radii": [0.0, -70.0]},
                {"curvatures": [0.0, 0.0]}):
        with pytest.raises(BlockTypeError):
            run_block("cardinal_points", {**lens, **bad})
    tools.clear_values()
    try:
        reply = tools.block_run("cardinal_points", {**lens, "radii": [38.0, -70.0]})
        assert reply["status"] == "ok", reply
        path = tmp_path / "lens.svg"
        assert tools.block_value(reply["data"]["outputs"]["picture"]["ref"], str(path))["status"] == "ok"
        assert ET.fromstring(path.read_text(encoding="utf-8")).tag.endswith("svg")
    finally:
        tools.clear_values()
