"""
Python-specific module: test the cooling, the cycle band and Mäkinen's cost model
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
Cooling, cycle and cost (`manufacturing`, `C-MFG-02`, `C-MFG-07`, `C-MFG-15`)
===============================================================================
- Eq. 8.2: the fitted blocks give Mäkinen Fig. 8.4's 4 mm times (PMMA 53 s,
  PC 27 s); the fixed time is the PC lens's 27 s cycle less its cooling.
- The published cycle data: each fit inside the band, lens 2 and the prism
  (Zeonex, no block) between the PC and PMMA bands, the comparisons reported
  outside it; Schaub's precision floor; the process bands.
- The cost model against Mäkinen's worked examples: Table 8.1 to its four
  digits and its capacity; Table 8.4's six parts and three modules from Table
  8.3's inputs; Table 8.2's four-cavity moulding row over volume; the
  sensitivity's ranking (Fig. 8.3's ranking only: its values do not
  reproduce).
- Refusals: a bare number, a unit that is not the input's, a material with no
  price, a material with no thermal block.
- The chained estimate of a revolved PMMA RXI: every number a band or sourced.
===============================================================================
"""

import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.generators import Revolve, declare
from ray_tracing_shapely.optical_elements.manufacturing import (CYCLE_DATA, FIXED_TIME_S, INPUTS, ManufacturingError,
                                                                Override, capacity, cost_band, cost_inputs,
                                                                cost_sensitivity, cycle_estimate, layered_cooling,
                                                                material, material_price, module_cost, moulding_cost,
                                                                part_cost, process_band, slab_cooling, thermal_blocks)
from ray_tracing_shapely.optical_elements.prisms.rxi_direct import RXIOpticDirect


def _t83(**values):
    """Inputs from Mäkinen Table 8.3, each an override with its unit."""
    return cost_inputs(**{k: Override(v, INPUTS[k][0], "Mäkinen Table 8.3") for k, v in values.items()})


# Table 8.3's columns: price, weight, cycle and the inputs that differ from Table 8.1.
_COMMON = {"mould_life": 1e6}
T83 = {
    "lens 1": (10, 0.24, 27, dict(uptime=.87, **{"yield": .92}, workers_per_machine=1, inserts_per_cavity=2,
                                  coating_pieces=2000, coatings=2)),
    "lens 2": (25, 0.25, 35, dict(uptime=.87, **{"yield": .92}, workers_per_machine=1, inserts_per_cavity=2,
                                  coating_pieces=2000, coatings=2)),
    "case": (5, 0.62, 22, dict(machine_rate=25, uptime=.90, **{"yield": .95}, workers_per_machine=1,
                               mould_design=3000, mould=40000, insert=0, inserts_per_cavity=0, coating_pieces=2000,
                               coating_yield=1, coatings=0)),
    "prism": (25, 1.8, 240, dict(mould_design=3000, mould=50000, coating_yield=1, coatings=0)),
    "cap": (5, 0.62, 14, dict(uptime=.93, **{"yield": .97}, workers_per_machine=1, mould_design=1000, mould=20000,
                              insert=0, inserts_per_cavity=0, coating_yield=1, coatings=0)),
    "prism coated": (25, 1.8, 240, dict(mould_design=3000, mould=50000, coatings=3)),
}
# Table 8.4: tooling, moulding, coating, total (€/piece).
T84 = {"lens 1": (0.028, 0.130, 0.270, 0.428), "lens 2": (0.028, 0.167, 0.272, 0.467),
       "case": (0.011, 0.127, 0.000, 0.138), "prism": (0.043, 0.918, 0.0, 0.961),
       "cap": (0.005, 0.070, 0.0, 0.076), "prism coated": (0.043, 0.918, 0.539, 1.500)}


def _t83_cost(name):
    price, weight, cycle, inputs = T83[name]
    return part_cost(cycle, weight, price, _t83(**_COMMON, **inputs))


# --- cooling and the cycle --------------------------------------------------------------------

@pytest.mark.parametrize("key, seconds", [("PMMA", 53.0), ("PC", 27.0)])
def test_fitted_block_gives_makinen_fig_8_4(key, seconds):
    blocks = thermal_blocks(key)
    assert set(blocks) == {"assumed", "fitted"}
    assert blocks["fitted"].mark == "fitted"
    assert slab_cooling(4.0, blocks["fitted"]) == pytest.approx(seconds, rel=1e-9)
    # The assumed block cools faster: the band runs from it to the fitted one.
    assert slab_cooling(4.0, blocks["assumed"]) < seconds


def test_cooling_goes_as_the_wall_squared():
    b = thermal_blocks("PMMA")["fitted"]
    assert slab_cooling(8.0, b) == pytest.approx(4 * slab_cooling(4.0, b), rel=1e-12)


@pytest.mark.validation
def test_fixed_time_is_the_pc_lens_less_its_cooling():
    lo, hi = FIXED_TIME_S
    assert lo == pytest.approx(13.0, abs=0.01) and hi == pytest.approx(18.3, abs=0.01)
    pc = thermal_blocks("PC")["fitted"]
    assert 27.0 - slab_cooling(2.88, pc) == pytest.approx(lo, abs=1e-9)
    assert 27.0 - slab_cooling(2.27, pc) == pytest.approx(hi, abs=1e-9)


def _band(d, mat):
    lo, hi = d["wall_mm"]
    a, b = cycle_estimate(lo, mat, d["grade"]), cycle_estimate(hi, mat, d["grade"])
    attr = "cycle" if d["kind"] == "cycle" else "cooling"
    return getattr(a, attr).low, getattr(b, attr).high


@pytest.mark.parametrize("d", [d for d in CYCLE_DATA if d["role"] == "fit" and d["material"]],
                         ids=lambda d: d["what"])
def test_fitted_data_inside_the_band(d):
    lo, hi = _band(d, d["material"])
    assert lo - 1e-9 <= d["seconds"][0] and d["seconds"][1] <= hi + 1e-9


@pytest.mark.parametrize("d", [d for d in CYCLE_DATA if d["role"].startswith("check")], ids=lambda d: d["what"])
def test_zeonex_parts_between_pc_and_pmma(d):
    # No block for COP: its parts lie between the PC band's low and the PMMA band's high.
    with pytest.raises(ManufacturingError, match="no ThermalBlock"):
        thermal_blocks("COP")
    assert _band(d, "PC")[0] <= d["seconds"][0] and d["seconds"][1] <= _band(d, "PMMA")[1]


@pytest.mark.parametrize("d", [d for d in CYCLE_DATA if d["role"].startswith("comparison")],
                         ids=lambda d: d["what"])
def test_comparisons_reported_outside_the_band(d):
    lo, hi = _band(d, d["material"])
    assert d["seconds"][1] < lo or d["seconds"][0] > hi


def test_precision_floor_is_schaubs():
    e = cycle_estimate(2.5, "PMMA", "precision")
    assert (e.cycle.low, e.cycle.high) == (45.0, 90.0)
    assert "precision floor" in e.cycle.sources
    c = cycle_estimate(2.5, "PMMA")
    assert c.cycle.high < 90.0 and "precision floor" not in c.cycle.sources
    # A wall whose commercial cycle passes the floor keeps the commercial cycle.
    thick = cycle_estimate(6.0, "PMMA", "precision")
    assert thick.cycle.high == pytest.approx(cycle_estimate(6.0, "PMMA").cycle.high)
    with pytest.raises(ManufacturingError, match="grade"):
        cycle_estimate(2.5, "PMMA", "optical")


def test_band_is_ordered_and_sourced():
    e = cycle_estimate(3.0, "PC")
    assert e.cycle.low <= e.cycle.high and e.cooling.low <= e.cooling.high
    assert set(e.cycle.sources) >= {"fixed time"}
    assert "13" in e.describe()


@pytest.mark.parametrize("wall, ratio, process, moved", [(3, None, "conventional", 0), (6, None, "careful", 0),
                                                         (10, None, "icm_variotherm", 0),
                                                         (20, None, "multilayer_or_casting", 0),
                                                         (3, 5, "careful", 1), (3, 7, "icm_variotherm", 2),
                                                         (20, 9, "multilayer_or_casting", 0)])
def test_process_band(wall, ratio, process, moved):
    # The ratio moves the process up a band at 4 and at 6, and no further than the last band.
    p = process_band(wall, ratio)
    assert (p.process, p.moved_by_ratio) == (process, moved)


def test_layered_cooling_reports_each_layer():
    out = layered_cooling(8.0, "PMMA")
    assert out["longest_layer_mm"] == pytest.approx(6.0)
    assert sum(lay["fraction"] for lay in out["layers"]) == pytest.approx(1.0)
    with pytest.raises(ManufacturingError):
        layered_cooling(8.0, "PMMA", (0.5, 0.4))


# --- Mäkinen's worked examples ----------------------------------------------------------------

def test_table_8_1_to_four_digits():
    p = part_cost(240, 1.8, 25)
    assert round(p.tooling, 4) == 0.0460
    m = p.moulding
    assert [round(x, 4) for x in (m.material, m.machine, m.labour, m.repair, m.indirect, m.total)] == \
        [0.0500, 0.3950, 0.1121, 0.0032, 0.3573, 0.9176]
    assert round(p.coating, 4) == 0.2104
    assert round(p.total, 2) == 1.17
    assert [round(p.capacity[k]) for k in ("day", "week", "month", "year")] == [1047, 7326, 29303, 351631]


@pytest.mark.parametrize("name", list(T84))
def test_table_8_4_parts_from_table_8_3(name):
    p = _t83_cost(name)
    assert [round(x, 3) for x in (p.tooling, p.moulding.total, p.coating, p.total)] == pytest.approx(
        list(T84[name]), abs=1e-9)


def test_table_8_4_modules():
    op = Override(10, "€/h", "Mäkinen Table 8.3")
    c = cost_inputs(operator_rate=op)
    separate = module_cost([(_t83_cost("lens 1"), 1), (_t83_cost("lens 2"), 1), (_t83_cost("case"), 2)],
                           assembly_s=30, bought=0.020 + 0.100, inputs=c)
    capped = module_cost([(_t83_cost("prism"), 1), (_t83_cost("cap"), 1)], assembly_s=10, inputs=c)
    coated = module_cost([(_t83_cost("prism coated"), 1)])
    assert round(separate["assembly"], 3) == 0.083 and round(capped["assembly"], 3) == 0.028
    assert round(separate["total"], 2) == 1.37 and round(capped["total"], 3) == 1.064
    assert round(coated["total"], 2) == 1.50


@pytest.mark.validation
@pytest.mark.parametrize("volume, moulding", [(1, 790), (10, 79.8), (100, 8.79), (1000, 1.69), (1e4, 0.98),
                                              (1e5, 0.92), (1e6, 0.92)])
def test_table_8_2_four_cavity_moulding(volume, moulding):
    # The four-cavity row is Table 8.1's prism, the batch the volume where that is smaller.
    m = moulding_cost(240, 1.8, 25, cost_inputs(), volume).total
    assert m == pytest.approx(moulding, rel=0.006)


def test_tooling_over_a_small_volume_and_a_used_up_mould():
    c = cost_inputs()
    assert mfg.tooling_cost(c) == pytest.approx(0.046)
    # 10 000 parts: the mould, its design and one set of 12 inserts.
    assert mfg.tooling_cost(c, 1e4) == pytest.approx((2000 + 30000 + 12 * 1000) / 1e4)
    assert mfg.tooling_cost(c, 1e8) == pytest.approx(0.046)


def test_the_sensitivity_s_five_largest_are_the_moulding_s_own():
    s = cost_sensitivity(240, 1.8, 25)
    assert {n for n, _ in s[:5]} == {"yield", "cycle_s", "uptime", "cavities", "machine_rate"}
    assert [v for _, v in s] == sorted((v for _, v in s), reverse=True)
    from ray_tracing_shapely.optical_elements.manufacturing.cost import yield_costs
    rows = yield_costs({"a": 0.90, "b": 0.98, "c": 1.00}, 240.0, 1.8, 25.0, parts=500_000)
    assert rows[0].saving == 0.0 and rows[0].total > rows[1].total > rows[2].total
    assert rows[2].saving == pytest.approx((rows[0].total - rows[2].total) * 500_000, rel=1e-12)
    assert rows[1].as_dict()["yield"] == 0.98
    with pytest.raises(ManufacturingError, match="a yield is in"):
        yield_costs({"none": 0.0}, 240.0, 1.8, 25.0)
    with pytest.raises(ManufacturingError, match="no yields"):
        yield_costs({}, 240.0, 1.8, 25.0)


@pytest.mark.validation
def test_sensitivity_ranking():
    s = cost_sensitivity(240, 1.8, 25)
    assert {n for n, _ in s[:5]} == {"yield", "cycle_s", "uptime", "cavities", "machine_rate"}
    assert dict(s)["indirect"] == pytest.approx(0.389, abs=0.002)
    assert dict(s)["cycle_s"] == pytest.approx(0.928, abs=0.002)


def test_cavities_against_volume():
    options = {f"{k}-cavity": cost_inputs(cavities=Override(k, "1", "an option")) for k in (1, 4)}
    out = mfg.compare(options, {k: 240 for k in options}, 1.8, 25, [100, 1e6])
    assert out["cheapest"] == ["1-cavity", "4-cavity"]


# --- refusals ---------------------------------------------------------------------------------

def test_bare_number_and_wrong_unit_refused():
    with pytest.raises(ManufacturingError, match="bare number"):
        cost_inputs(machine_rate=20)
    with pytest.raises(ManufacturingError, match="€/h"):
        cost_inputs(machine_rate=Override(20, "€/kg", "a quote"))
    with pytest.raises(ManufacturingError, match="no cost input"):
        cost_inputs(machine_hours=Override(20, "h", "a quote"))
    with pytest.raises(ManufacturingError, match="share"):
        cost_inputs(uptime=Override(1.2, "1", "a quote"))
    c = cost_inputs(machine_rate=Override(20, "€/h", "a quote"))
    assert c.values["machine_rate"].mark == "override"
    assert c.values["uptime"].mark == "assumed"


def test_price_missing_raises_and_override_is_kept():
    assert material_price("PMMA").mark == "cited"
    with pytest.raises(ManufacturingError, match="Override"):
        material_price(material("NAS"))
    p = material_price(material("NAS"), Override(4.0, "€/kg", "a supplier quote"))
    assert (p.value, p.mark) == (4.0, "override")


def test_cost_band_contains_the_ends():
    lo, hi = part_cost(30, 1.0, 5).total, part_cost(40, 1.0, 5).total
    b = cost_band((30, 40), 1.0, 5, n=500)
    assert lo - 1e-12 <= b.low <= b.p05 <= b.median <= b.p95 <= b.high <= hi + 1e-12
    e = cost_band((30, 40), 1.0, 5, n=200, distribution="end_point")
    assert e.low == pytest.approx(lo) and e.high == pytest.approx(hi)
    assert capacity(30, cost_inputs())["year"] > capacity(40, cost_inputs())["year"]


# --- the chained estimate ---------------------------------------------------------------------

@pytest.mark.validation
def test_estimate_of_a_revolved_pmma_rxi():
    pm = material("PMMA")
    r = RXIOpticDirect(Scene(), (-1, 0), (1, 0), theta_deg=10, n=pm.n_d)
    declare(r, Revolve((0, 0), (0, 1)))
    e = mfg.estimate_part(mfg.MoldedPart(r, pm), mfg.scale_from_source(r, "3 mm"), n=300)
    assert e.wall.wall_mm == pytest.approx(3.43, abs=0.01)
    assert e.cycle.cycle.low <= e.cycle.cycle.high
    assert e.cost_low.total <= e.band.low and e.band.high <= e.cost_high.total + 1e-12
    assert e.process.by_wall == "conventional" and e.process.moved_by_ratio == 2
    assert e.runner_fraction.mark == "assumed" and e.price.mark == "cited"
    text = e.describe()
    assert text.startswith("scale:") and "runner" in text and "Table 8.1" in text
    with_runner = mfg.estimate_part(mfg.MoldedPart(r, pm), mfg.scale_from_source(r, "3 mm"), n=50,
                                    runner_fraction=Override(0.5, "1", "the moulder's"))
    assert with_runner.weight_g == pytest.approx(1.5 * e.weight_g)
    precise = mfg.estimate_part(mfg.MoldedPart(r, pm), mfg.scale_from_source(r, "1 mm"), grade="precision", n=50)
    assert precise.cycle.cycle.low >= 45.0


# --- the drying step --------------------------------------------------------------------------

def test_drying_sizes_the_hopper_and_costs_the_dryer_per_hour():
    d = mfg.drying("PC", 1.0, 30.0, dryer_kw=Override(2.0, "kW", "a datasheet"),
                 electricity_price=Override(0.25, "€/kWh", "a tariff"))
    assert d.throughput_kg_h == pytest.approx(0.48)                  # 1 g × 4 cavities × 120 shots an hour
    assert d.hopper_l == pytest.approx(0.48 * 3 * 1.2 / 0.7)         # Shini: kg/h × hours × 1.2 / bulk density
    assert d.air_m3_h == pytest.approx(0.48 * 1.8)
    run = 30 / 3600 / 4 / (0.90 * 0.85)                              # eq. 8.5's hours per good part
    assert d.per_hour == 0.5 and d.per_part == pytest.approx(0.5 * run + 0.5 * 3 / 50000)
    assert d.kwh_per_kg == pytest.approx(2 / 0.48) and d.waiting == pytest.approx(18 * 3 / 50000)
    assert d.sources["dryer_kw"] == "a datasheet" and "Shini" in d.sources["drying"]
    bare = mfg.drying("PMMA", 1.0, 30.0)
    assert bare.per_part is None and bare.hours == (3.0, 3.0)


def test_drying_refuses_cop_and_an_unsourced_power():
    with pytest.raises(ManufacturingError, match="supplier's datasheet"):
        mfg.drying("COP", 1.0, 30.0)
    with pytest.raises(ManufacturingError, match="needs its source"):
        mfg.drying("PC", 1.0, 30.0, dryer_kw=2.0, electricity_price=Override(0.25, "€/kWh", "t"))
    with pytest.raises(ManufacturingError, match="together"):
        mfg.drying("PC", 1.0, 30.0, dryer_kw=Override(2.0, "kW", "t"))
