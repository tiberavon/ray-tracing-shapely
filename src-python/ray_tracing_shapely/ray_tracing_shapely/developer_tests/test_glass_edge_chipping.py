"""
Python-specific module: test glass edge chipping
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
Edge chipping (Suratwala, Materials Science and Technology of Optical Fabrication)
===============================================================================
The measured edge toughness, the estimate from K_Ic and E, the edge's angle
and a chamfer, at values exact by hand; the book's own indentation series as
a check; the refusals.
===============================================================================
"""
import pytest

from ray_tracing_shapely.optical_elements.glass_working.edge_chipping import (
    chamfered_edges, edge_chip, edge_toughness, estimated_edge_toughness, relative_edge_toughness)
from ray_tracing_shapely.optical_elements.manufacturing.sourced import ManufacturingError, Override


def test_the_measured_edge_toughness_is_the_table_s():
    bk7 = edge_toughness("BK7")
    assert (bk7.value, bk7.unit, bk7.mark) == (110.0, "N/mm", "cited")
    assert "Table 3.1" in bk7.source
    assert edge_toughness("FS").value == 109.0
    with pytest.raises(ManufacturingError, match="not 'N-SF10'.*Override"):
        edge_toughness("N-SF10")
    given = edge_toughness("N-SF10", Override(90.0, "N/mm", "a measured part"))
    assert (given.value, given.mark) == (90.0, "override")


def test_the_estimate_is_eq_3_8_and_fitted():
    # K_Ic 0.6 MPa·m^½ and E 90 GPa: K²/E = 0.36e12 / 90e9 = 4 J/m², so T_e = 120 (2 - 1) = 120 N/mm.
    t_e = estimated_edge_toughness(0.6, 90.0, "a datasheet")
    assert t_e.value == pytest.approx(120.0, rel=1e-12)
    assert t_e.mark == "fitted" and "a datasheet" in t_e.source
    # Fused silica, K_Ic 0.75 and E 73: about twice Table 3.1's 109 (the fit is across materials).
    assert estimated_edge_toughness(0.75, 73.0, "x").value == pytest.approx(213.1, abs=0.1)
    with pytest.raises(ManufacturingError, match="at or below 1 J/m"):
        estimated_edge_toughness(0.3, 90.0, "x")
    with pytest.raises(ManufacturingError, match="source"):
        estimated_edge_toughness(0.6, 90.0, " ")


def test_the_edge_s_angle_follows_the_figure():
    assert relative_edge_toughness(90.0).value == 1.0
    assert relative_edge_toughness(120.0).value == 3.8
    assert relative_edge_toughness(105.0).value == pytest.approx(1.75, rel=1e-12)   # halfway 1.4 to 2.1
    with pytest.raises(ManufacturingError, match="outside Fig. 3.7b"):
        relative_edge_toughness(135.0)
    with pytest.raises(ManufacturingError, match="outside Fig. 3.7b"):
        relative_edge_toughness(45.0)
    floor = relative_edge_toughness(135.0, beyond="floor")
    assert (floor.value, floor.mark) == (3.8, "assumed")


def test_a_chamfer_leaves_two_edges():
    assert chamfered_edges(90.0, 45.0) == (135.0, 135.0)
    assert chamfered_edges(90.0, 30.0) == (150.0, 120.0)
    for bad in (0.0, 90.0):
        with pytest.raises(ManufacturingError, match="chamfer"):
            chamfered_edges(90.0, bad)


def test_a_load_s_chip_reaches_p_over_t_e():
    square = edge_chip(edge_toughness("BK7"), 90.0, load=11.0)
    assert (square.load_per_mm, square.reach) == (110.0, pytest.approx(0.1, rel=1e-12))
    steep = edge_chip(edge_toughness("BK7"), 105.0, load=11.0 * 1.75)
    assert steep.reach == pytest.approx(0.1, rel=1e-12)
    assert edge_chip(edge_toughness("BK7")).reach is None
    with pytest.raises(ManufacturingError, match="positive"):
        edge_chip(edge_toughness("BK7"), load=0.0)


def test_the_book_s_indentation_series_falls_within_its_scatter():
    # Fig. 3.5: on fused silica, 9.8 N first chips the edge at 105 µm from it; P / T_e gives 90 µm.
    reach = edge_chip(edge_toughness("FS"), 90.0, load=9.8).reach
    assert reach == pytest.approx(0.105, rel=0.2)


def test_the_block_takes_a_material_or_a_sourced_toughness():
    from ray_tracing_shapely.blocks.registry import run_block
    from ray_tracing_shapely.blocks.types import BlockTypeError
    out = run_block("edge_chip", {"material": "BK7", "included_angle": "90 deg", "load": "11 N"})
    assert out["load_per_mm"] == pytest.approx(110.0) and out["reach"] == pytest.approx(0.1)
    bevelled = run_block("edge_chip", {"material": "BK7", "included_angle": "90 deg", "chamfer_angle": "45 deg"})
    assert bevelled["load_per_mm"] == pytest.approx(110.0 * 3.8)
    assert bevelled["chip"]["angle_factor"]["mark"] == "assumed" and bevelled["reach"] is None
    given = run_block("edge_chip", {"toughness": "90 N/mm", "toughness_source": "a measured part",
                                    "included_angle": "90 deg"})
    assert given["load_per_mm"] == pytest.approx(90.0)
    with pytest.raises(BlockTypeError, match="either a material or a toughness"):
        run_block("edge_chip", {"material": "BK7", "toughness": "90 N/mm", "included_angle": "90 deg"})
    with pytest.raises(BlockTypeError, match="needs its source"):
        run_block("edge_chip", {"toughness": "90 N/mm", "included_angle": "90 deg"})
