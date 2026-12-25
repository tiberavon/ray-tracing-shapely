"""
Python-specific module: test imaging stock -- a stock-lens list, the parts' optics and the substitution steps: functional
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
stock
===============================================================================
A made-up stock list (no supplier's catalogue) read, checked and written back; the thick-lens focal length against
the lensmaker's formula; shapes and turning a part round; the split into plano pieces, the equi radius, the nearest
part and its orientation, the order of substitution; and the refusals.
"""
import json
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging.stock import (
    StockGlass, StockLens, StockListError, equi_radius, load_stock_list, nearest_parts, nearly_equi, orientation,
    paraxial_focal_length, part_focal_length, split_plano, stock_list_dict, substitution_order, thin_power)

LIST = {"format": "stock lens list", "version": 1, "supplier": "Made-up Optics", "catalogue": "schott",
        "parts": [{"part": "PCX-40", "radii": [20.0, None], "thickness": [4.0], "glass": ["N-BK7"], "diameter": 25.4},
                  {"part": "PCX-60", "radii": [30.0, "plano"], "thickness": [3.5], "glass": ["N-BK7"],
                   "diameter": 25.4},
                  {"part": "PCV-40", "radii": ["inf", 20.0], "thickness": [2.0], "glass": ["N-BK7"],
                   "diameter": 12.7},
                  {"part": "DCX-50", "radii": [50.0, -50.0], "thickness": [5.0], "glass": [{"name": "N-SF11",
                                                                                            "catalogue": "schott"}],
                   "diameter": 25.4, "focal_length": 44.5},
                  {"part": "ACH-100", "radii": [60.0, -45.0, -200.0], "thickness": [6.0, 2.5],
                   "glass": ["N-BAK4", "N-SF10"], "diameter": 25.4, "note": "a made-up doublet"}]}
N = {"N-BK7": 1.5, "N-SF11": 1.8, "N-BAK4": 1.57, "N-SF10": 1.73}


def test_a_list_read_checked_and_written_back(tmp_path):
    stock = load_stock_list(LIST)
    assert len(stock) == 5 and stock.supplier == "Made-up Optics"
    assert stock.part("PCX-40").radii == (20.0, math.inf) and stock.part("PCV-40").radii == (math.inf, 20.0)
    assert stock.part("DCX-50").glasses == (StockGlass("N-SF11", "schott"),)
    assert stock.part("ACH-100").layers == 2 and stock.part("PCV-40").diameter == 12.7
    path = tmp_path / "stock.json"
    path.write_text(json.dumps(stock_list_dict(stock.parts, supplier="Made-up Optics")), encoding="utf-8")
    again = load_stock_list(path)
    assert again.parts == stock.parts and again.source == str(path)
    assert load_stock_list(json.dumps(LIST)).parts == stock.parts


@pytest.mark.parametrize("change, words", [
    (lambda d: d["parts"][0].pop("part"), "part number"),
    (lambda d: d["parts"][0].update(radii=[20.0, None, 5.0]), "one radius more"),
    (lambda d: d["parts"][0].update(radii=[0, None]), "radius of 0"),
    (lambda d: d["parts"][0].update(thickness=[-1.0]), "positive"),
    (lambda d: d["parts"][0].update(glass=[3]), "a glass is a name"),
    (lambda d: d["parts"][1].update(part="PCX-40"), "listed twice"),
    (lambda d: d.update(version=2), "version"),
    (lambda d: d.update(parts=[]), "non-empty"),
    (lambda d: d["parts"][0].update(diameter="wide"), "a number"),
])
def test_a_list_at_fault_is_refused_by_part_and_field(change, words):
    data = json.loads(json.dumps(LIST))
    change(data)
    with pytest.raises(StockListError, match=words):
        load_stock_list(data)


def test_focal_length_of_a_thick_lens_is_the_lensmakers():
    n, r1, r2, t = 1.5, 20.0, -30.0, 4.0
    phi = (n - 1) * (1 / r1 - 1 / r2) + (n - 1) ** 2 * t / (n * r1 * r2)
    assert paraxial_focal_length((r1, r2), (t,), (n,)) == pytest.approx(1 / phi, rel=1e-12)
    # a plano-convex's focal length is R/(n - 1) whatever its thickness, either way round
    assert paraxial_focal_length((20.0, math.inf), (4.0,), (1.5,)) == pytest.approx(40.0, rel=1e-12)
    assert paraxial_focal_length((math.inf, -20.0), (4.0,), (1.5,)) == pytest.approx(40.0, rel=1e-12)
    assert thin_power(1.5, 20.0, -20.0) == pytest.approx(0.05)
    with pytest.raises(ValueError, match="afocal"):
        paraxial_focal_length((math.inf, math.inf), (2.0,), (1.5,))


def test_shapes_and_a_part_turned_round():
    stock = load_stock_list(LIST)
    assert [p.shape for p in stock] == ["plano-convex", "plano-convex", "plano-concave", "equi-convex", "doublet"]
    ach = stock.part("ACH-100")
    turned = ach.flipped()
    assert turned.radii == (200.0, 45.0, -60.0) and turned.thicknesses == (2.5, 6.0) and turned.is_flipped
    assert turned.glasses[0].name == "N-SF10" and turned.flipped().radii == ach.radii
    n = [N[g.name] for g in ach.glasses]
    assert turned.focal_length_at(n[::-1]) == pytest.approx(ach.focal_length_at(n), rel=1e-12)
    assert turned.as_dict()["radii"] == [60.0, -45.0, -200.0]           # written in the catalogue orientation
    assert StockLens("x", "m", (-30.0, -15.0), (3.0,), (StockGlass("N-BK7"),)).shape == "positive meniscus"
    assert StockLens("x", "m", (15.0, 30.0), (3.0,), (StockGlass("N-BK7"),)).shape == "positive meniscus"
    assert StockLens("x", "m", (30.0, 15.0), (3.0,), (StockGlass("N-BK7"),)).shape == "negative meniscus"


def test_split_into_plano_pieces_keeps_the_thin_power():
    (a1, a2, ta), (b1, b2, tb) = split_plano(25.0, -40.0, 6.0)
    assert (a2, b1) == (math.inf, math.inf) and ta + tb == pytest.approx(6.0)
    assert thin_power(1.5, a1, a2) + thin_power(1.5, b1, b2) == pytest.approx(thin_power(1.5, 25.0, -40.0))
    with pytest.raises(ValueError, match="already one plano"):
        split_plano(25.0, math.inf, 6.0)
    assert nearly_equi(40.0, -44.0) and not nearly_equi(40.0, -60.0) and not nearly_equi(40.0, 44.0)
    R = equi_radius(25.0, -40.0)
    assert thin_power(1.5, R, -R) == pytest.approx(thin_power(1.5, 25.0, -40.0))


def test_nearest_part_its_orientation_and_the_order():
    stock = load_stock_list(LIST)
    m = nearest_parts(stock.parts, 45.0, n_of=N)
    assert [x.part.part for x in m] == ["PCX-40", "PCX-60", "DCX-50"]   # sign kept; the doublet left out
    assert m[0].focal_length == pytest.approx(40.0) and m[0].miss == pytest.approx(abs(1 / 40 - 1 / 45) * 45)
    assert [x.part.part for x in nearest_parts(stock.parts, -35.0, n_of=N)] == ["PCV-40"]
    assert [x.part.part for x in nearest_parts(stock.parts, 45.0, n_of=N, shapes=("plano-convex",))] == [
        "PCX-40", "PCX-60"]
    assert [x.part.part for x in nearest_parts(stock.parts, -35.0, n_of=N, diameter_at_least=20.0)] == []
    assert nearest_parts(stock.parts, 100.0, n_of=N, singlets_only=False)[0].part.part == "ACH-100"
    assert part_focal_length(stock.part("DCX-50")) == 44.5           # the quoted value, with no indices
    with pytest.raises(ValueError, match="no quoted"):
        part_focal_length(stock.part("PCX-40"))
    pcx = stock.part("PCX-40")                                       # curved face in front
    assert orientation(pcx, 30.0, math.inf) is False and orientation(pcx, math.inf, -30.0) is True
    assert substitution_order([0.02, -0.05, 0.04, 0.1], [False, False, False, True]) == [1, 2, 0]
