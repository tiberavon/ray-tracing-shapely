"""
Python-specific module: test glass tolerance cost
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
Tolerances as cost factors (Williamson, Field Guide to Optical Fabrication)
===============================================================================
Each cell of the book's table at values where it is exact by hand; a
tolerance set priced entry by entry; the refusals.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.glass_working.tolerance_cost import (
    CAPABILITIES, blocking_discontinuity, capability, cost_factor, cost_row, material_factor, relative_cost,
    set_cost, tightening)
from ray_tracing_shapely.optical_elements.manufacturing.sourced import ManufacturingError, Override
from ray_tracing_shapely.optical_elements.manufacturing.tolerances import MOLDED_GLASS


@pytest.mark.parametrize("name, value, expected", [
    ("diameter", 3.16, 2.0), ("wedge", 0.5, 2.0), ("power", 1.0, 2.0), ("irregularity", 0.25, 2.0),
    ("thickness", 12.64, 2.0), ("aspect_ratio", 10.0, 1.3), ("stain_class", 2.0, 1.08),
    ("scratch_dig", (10, 5), 3.0), ("scratch_dig", "60-40", 1 + 10 / 60 + 5 / 40)])
def test_each_willey_durham_cell_at_a_value_exact_by_hand(name, value, expected):
    c = cost_factor(name, value)
    assert c.value == pytest.approx(expected, rel=1e-12)
    assert c.mark == "cited" and "Willey and Durham" in c.source and cost_row(name).cell in c.source


@pytest.mark.parametrize("name, value, expected", [
    ("wedge", 1.0, 0.6), ("power", 1.0, 1.2), ("irregularity", 32.0, 0.5), ("scratch_dig", "10/5", 2 ** 0.8)])
def test_each_nelson_cell_at_a_value_exact_by_hand(name, value, expected):
    assert cost_factor(name, value, "nelson").value == pytest.approx(expected, rel=1e-12)


def test_tightening_is_the_ratio_of_the_two_factors():
    assert tightening("wedge", 10.0, 1.0) == pytest.approx(1.5 / 1.05, rel=1e-12)
    assert tightening("thickness", 50.0, 50.0) == 1.0


def test_relative_cost_is_the_product_marked_assumed_and_names_its_driver():
    r = relative_cost({"wedge": 1.0, "thickness": 12.64}, material="FS")
    assert r.total.value == pytest.approx(1.5 * 2.0 * 1.4, rel=1e-12)
    assert r.total.mark == "assumed" and r.factors["wedge"].mark == "cited"
    assert r.driver == "thickness"


def test_a_tolerance_set_priced_entry_by_entry_and_what_it_cannot_price_named():
    r = set_cost(MOLDED_GLASS["commercial"])
    expected = {"thickness": 1 + 12.64 / 50, "diameter": 1 + 3.16 / 25, "wedge": 1.05, "power": 1.2,
                "irregularity": 1.125, "scratch_dig": 1 + 10 / 60 + 5 / 40}
    assert {k: c.value for k, c in r.factors.items()} == pytest.approx(expected, rel=1e-12)
    assert r.total.value == pytest.approx(math.prod(expected.values()), rel=1e-12)
    assert set(r.not_costed) == {"decentration", "surface_roughness"}
    tight = set_cost(MOLDED_GLASS["precision"])
    assert tight.total.value > r.total.value
    nelson = set_cost(MOLDED_GLASS["commercial"], column="nelson")
    assert "power" in nelson.not_costed and "fringes" in nelson.not_costed["power"]


def test_material_factor_cited_or_overridden_never_guessed():
    assert material_factor("Al2O3").value == 8.0
    with pytest.raises(ManufacturingError, match="gives no cost factor for 'SF6'"):
        material_factor("SF6")
    c = material_factor("SF6", Override(1.8, "×", "a supplier's quote"))
    assert c.mark == "override" and c.value == 1.8


@pytest.mark.parametrize("call, match", [
    (lambda: cost_factor("diameter", 0.0), "positive"),
    (lambda: cost_factor("diameter", 5.0, "nelson"), "gives no factor for 'diameter'"),
    (lambda: cost_factor("wedge", 1.0, "smith"), "is not one of"),
    (lambda: cost_factor("scratch_dig", "sixty"), "not of the form"),
    (lambda: relative_cost({}), "nothing|no tolerance"),
    (lambda: capability("laser_cutter"), "no capability"),
    (lambda: blocking_discontinuity(0.0, 10.0), "positive")])
def test_refusals_name_the_reason(call, match):
    with pytest.raises(ManufacturingError, match=match):
        call()


def test_capabilities_and_the_blocking_band():
    assert capability("contacting_angle").high == 0.2 and capability("contacting_angle").unit == "arcsec"
    assert all(c.source.startswith("Williamson") for c in CAPABILITIES.values())
    assert [blocking_discontinuity(r, 10.0)["side"] for r in (8.0, 10.0, 12.0)] == ["below", "within", "above"]


def test_cost_per_good_part_divides_by_the_yield_and_refuses_no_yield():
    from ray_tracing_shapely.optical_elements.glass_working.tolerance_cost import cost_per_good_part
    r = relative_cost({"wedge": 1.0})
    assert cost_per_good_part(r, 0.75).value == pytest.approx(2.0, rel=1e-12)
    assert cost_per_good_part(r, 0.75).mark == "assumed"
    with pytest.raises(ManufacturingError, match=r"in \(0, 1\]"):
        cost_per_good_part(r, 0.0)


def test_the_block_prices_tolerances_in_their_units_and_per_good_part():
    from ray_tracing_shapely.blocks.registry import run_block
    from ray_tracing_shapely.blocks.types import BlockTypeError
    out = run_block("glass_tolerance_cost", {"thickness": "0.01264 mm", "wedge": "30 arcsec", "material": "FS",
                                             "yield_share": 0.5})
    assert out["relative_cost"] == pytest.approx(2.0 * 2.0 * 1.4, rel=1e-9)
    assert out["per_good_part"] == pytest.approx(2 * 5.6, rel=1e-9)
    assert out["factors"]["driver"] in ("thickness", "wedge")
    with pytest.raises(BlockTypeError, match="glass_tolerance_cost: .*no tolerance and no material"):
        run_block("glass_tolerance_cost", {})
