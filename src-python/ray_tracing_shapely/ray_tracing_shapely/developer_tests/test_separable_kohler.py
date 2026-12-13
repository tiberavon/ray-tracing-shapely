"""
Python-specific module: test separable kohler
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
Separable surfaces and the separable Köhler array (C-K3D-01)
===============================================================================
- a separable surface is the sum of its sections exactly (partition of unity);
- a fitted section is the 2D curve to its stated residual, smaller with more
  spans, and a straight one exactly; a curve that is not a graph is refused;
- the array's faces on a cell row's centre plane are the 2D sections, its
  cells the 2D channels, its étendues theirs (the 3D cell's their product);
- the per-cell report counts what it is given, with the separable
  prediction beside it.
The traced checks are the bridge's (test_separable_kohler_3d.py).
===============================================================================
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.freeform import (BSplineSurface, SeparableKohlerArray, fit_section,
                                                           separable_surface)
from ray_tracing_shapely.optical_elements.freeform.separable import _faces
from ray_tracing_shapely.optical_elements.prisms.kohler import PeriodicKohlerLens


def _lens(blend=0.1):
    return PeriodicKohlerLens.for_beam(Scene(), 5.0, (0.0, 0.0), 1.0, 2, blend, 1.5, partial_reflect=False)


@pytest.fixture(scope="module")
def array():
    return SeparableKohlerArray(_lens())


def test_c_k3d_01_a_separable_surface_is_the_sum_of_its_sections_exactly(array):
    fx, fy = array.fits[("top", "x")], array.fits[("bottom", "y")]
    s = separable_surface(fx, fy, 0.25)
    rng = np.random.default_rng(1)
    x, y = rng.uniform(-2.0, 2.0, 300), rng.uniform(-2.0, 2.0, 300)
    assert np.abs(s.sag(x, y) - (fx(x) + fy(y) - 0.25)).max() < 1e-12
    assert np.abs(s.sag(x, y, 1, 0) - fx(x, 1)).max() < 1e-9
    assert np.abs(s.sag(x, y, 0, 1) - fy(y, 1)).max() < 1e-9
    assert np.abs(s.sag(x, y, 1, 1)).max() < 1e-9                  # no cross term


@pytest.mark.validation
def test_c_k3d_01_a_fitted_section_is_the_2d_curve_to_its_residual():
    top = _faces(_lens())["top"]
    fine, coarse = (fit_section(top["points"], top["tangents"], subdivisions=k) for k in (3, 1))
    assert fine.sag_error < 1e-6 and math.degrees(fine.slope_error) < 0.01
    assert coarse.slope_error > 5 * fine.slope_error
    # the fit at the 2D curve's own points
    pts = np.array(top["points"])
    assert np.abs(fine(pts[:, 0]) - pts[:, 1]).max() <= fine.sag_error + 1e-15
    # a straight section is held exactly; either direction
    line = fit_section([(1.0, 0.5), (0.0, 0.2), (-2.0, -0.4)], [(-1.0, -0.3)] * 3)
    assert line.sag_error < 1e-14 and line.slope_error < 1e-13
    x = np.linspace(-2.0, 1.0, 7)
    assert np.abs(line(x) - (0.2 + 0.3 * x)).max() < 1e-14
    # refused: a curve that turns back in x, a range outside it, a lens with exact corners
    with pytest.raises(ValueError, match="not a graph"):
        fit_section([(0.0, 0.0), (1.0, 1.0), (0.5, 2.0)], [(1.0, 1.0), (0.0, 1.0), (-1.0, 1.0)])
    with pytest.raises(ValueError, match="not inside"):
        fit_section(top["points"], top["tangents"], (-3.0, 1.0))
    with pytest.raises(ValueError, match="exact corners"):
        SeparableKohlerArray(_lens(blend=0.0))


@pytest.mark.validation
def test_c_k3d_01_on_its_centre_planes_the_array_is_the_2d_lens(array):
    lens = array.lens_x
    faces = _faces(lens)
    x = np.linspace(-1.99, 1.99, 401)
    yc = array.centres("y", "top")[2]                    # the first cell right of the axis: the offset's
    assert np.abs(array.top.sag(x, np.full(x.size, yc)) - array.fits[("top", "x")](x)).max() < 1e-12
    for surface, face in (("top", array.top), ("bottom", array.bottom)):
        fit = array.fits[(surface, "x")]
        pts = np.array(faces[surface]["points"])
        pts = pts[np.abs(pts[:, 0]) < 1.99]
        for y in array.centres("y", surface):           # every centre: the 2D points, to the fit and pitch / far
            z = face.sag(pts[:, 0], np.full(len(pts), y))
            assert np.abs(z - pts[:, 1]).max() < fit.sag_error + 1e-5
    assert array.on_axis_slope() < 1e-3
    # cells: the junctions; the étendues the 2D channels', mirrored; the 3D cell the product
    assert np.allclose(array.cells_x["top"][1:-1], [p[0] for p in lens.junctions["top"]], atol=1e-12)
    assert np.allclose(array.cells_y["bottom"][1:-1], [p[0] for p in lens.junctions["bottom"]], atol=1e-12)
    ch = [c.u1 for c in lens.march.channels]
    assert array.etendue_x == ch[::-1] + ch
    rep = array.report()
    assert rep["cell_etendue"][0][3] == pytest.approx(array.etendue_x[0] * array.etendue_y[3], rel=1e-15)
    i, j = array.cell_of([-1.5, 0.2, 2.0, 2.5], [0.5, -0.1, -2.0, 0.0])
    assert i.tolist() == [0, 2, 3, -1] and j.tolist() == [2, 1, 0, 2]
    d = array.to_dict()
    assert d["type"] == "separable_kohler"
    assert np.array_equal(BSplineSurface.from_dict(d["bottom"]).heights, array.bottom.heights)


def test_c_k3d_01_the_cell_report_counts_what_it_is_given(array):
    entry = np.array([[0.5, 0.5], [0.5, 0.5], [0.5, 0.5], [0.5, 0.5], [-1.5, -1.5], [3.0, 0.0]])
    exit_ = np.array([[0.6, 0.4], [1.2, 0.5], [np.nan, np.nan], [0.4, 0.6], [-1.5, -1.4], [0.5, 0.5]])
    rep = array.cell_report(entry, exit_, weights=[1, 1, 1, 1, 2, 5],
                            axis_loss=([0.0, 0.1, 0.2, 0.0], [0.0, 0.0, 0.5, 0.0]))
    cells = {tuple(c["cell"]): c for c in rep["cells"]}
    assert set(cells) == {(2, 2), (0, 0)}                # the ray entering outside every cell is not counted
    assert cells[(2, 2)]["entered"] == 4 and cells[(2, 2)]["kept"] == 0.5
    assert cells[(2, 2)]["predicted"] == pytest.approx(1 - 0.8 * 0.5)
    assert cells[(0, 0)]["loss"] == 0.0 and cells[(0, 0)]["excess"] == 0.0
    assert rep["entered"] == 6 and rep["kept"] == pytest.approx(4 / 6)
    assert rep["predicted_loss"] == pytest.approx(4 * 0.6 / 6)
    with pytest.raises(ValueError, match="axis_loss"):
        array.cell_report(entry, exit_, axis_loss=([0.0], [0.0]))
