"""
Python-specific module: test block moulding cost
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
The moulding cost blocks: Mäkinen's model factor by factor (`C-MFG-21`)
===============================================================================
- Each block gives its library function's numbers exactly: the cooling (a
  plate, a box or a cylinder, or by finite elements) and the cycle (`thermal`), the tooling, moulding, coating, part and module
  costs, the capacity, the drying step, the yield's cost, the sensitivity and the band
  (`cost`).
- Through the blocks, Table 8.1 to its four digits, Table 8.3's six parts to
  Table 8.4's three decimals, §8.9's yields, and the 82 % variant of §8.8
  (one AR coating on each lens: 1.11 € a module).
- A crossover volume is where the two options cost the same.
- What they refuse, with the reason: a value with no source, a share out of
  range, a material with no thermal block and not all its values, half a
  fixed time, a price with no source, one option, counts that do not match.
- A graph wires them: cooling to cycle to part cost, run by the runner.
===============================================================================
"""

import math

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.blocks import BlockTypeError, call_block, run_block, wire_accepts  # noqa: E402
from ray_tracing_shapely.blocks import types as T  # noqa: E402
from ray_tracing_shapely.blocks.moulding_cost import band_of  # noqa: E402
from ray_tracing_shapely.optical_elements import manufacturing as mfg  # noqa: E402
from ray_tracing_shapely.optical_elements.manufacturing import cost as C  # noqa: E402
from ray_tracing_shapely.optical_elements.manufacturing import thermal as TH  # noqa: E402

PRISM = {"weight": "1.8 g", "material": "COP"}


def _inputs(**given):
    return call_block("cost_inputs", given)["inputs"]


def _part(name, **changes):
    """One of Table 8.3's parts through the blocks: its total band."""
    row = C.TABLE_8_3[name]
    ci = _inputs(preset=name, **changes, **({"source": "a variant"} if changes else {}))
    return call_block("part_cost", {"weight": f"{row['weight_g']} g", "price": row["price"],
                                    "price_source": "Table 8.3"},
                      wired={"cycle": band_of(row["cycle_s"]), "inputs": ci})


# --- each block is its function ------------------------------------------------------------

def test_table_8_1_through_the_blocks_to_four_digits():
    ci, cyc = _inputs(), band_of(240.0)
    m = call_block("moulding_cost", PRISM, wired={"cycle": cyc, "inputs": ci})
    coat = call_block("coating_cost", {}, wired={"moulding": m["moulding"], "inputs": ci})
    tool = call_block("tooling_cost", {}, wired={"inputs": ci})
    part = call_block("part_cost", PRISM, wired={"cycle": cyc, "inputs": ci})
    by_hand = C.part_cost(240.0, 1.8, C.MATERIAL_PRICE["COP"])
    assert m["low"] == m["high"] == by_hand.moulding.total
    assert m["moulding"]["breakdown"]["low"] == by_hand.moulding.as_dict()
    assert coat["low"] == by_hand.coating and tool["per_piece"] == by_hand.tooling
    assert part["low"] == by_hand.total
    assert [round(x, 4) for x in (tool["per_piece"], m["low"], coat["low"])] == [0.0460, 0.9176, 0.2104]
    assert round(part["low"], 2) == 1.17 and round(part["capacity"]["low"]["day"]) == 1047


def test_table_8_3_s_parts_give_table_8_4_through_the_blocks():
    expected = {"lens 1": 0.428, "lens 2": 0.467, "case half": 0.138, "imaging prism": 0.961,
                "protective cap": 0.076, "coated prism": 1.500}
    got = {name: round(_part(name)["low"], 3) for name in expected}
    assert got == expected


def test_the_modules_and_the_82_percent_variant():
    def module(**lens):
        parts = [_part("lens 1", **lens)["cost"], _part("lens 2", **lens)["cost"], _part("case half")["cost"]]
        return call_block("module_cost", {"counts": [1, 1, 2], "assembly": "30 s", "bought": 0.12},
                          wired={"parts": parts})["low"]
    assert round(module(), 2) == 1.37
    assert round(module(coatings=1), 2) == 1.11             # §8.8: two AR coatings for the system
    cap = call_block("module_cost", {"assembly": "10 s", "bought": 0.0},
                     wired={"parts": [_part("imaging prism")["cost"], _part("protective cap")["cost"]]})
    assert round(cap["low"], 3) == 1.064


def test_cooling_and_cycle_are_the_thermal_functions():
    c = call_block("cooling_time", {"wall": "3 mm", "material": "PC"})
    assert (c["low"], c["high"]) == (TH.cooling_estimate(3.0, "PC").low, TH.cooling_estimate(3.0, "PC").high)
    for grade in TH.GRADES:
        cy = call_block("cycle_time", {"grade": grade}, wired={"cooling": c["cooling"]})
        ref = TH.cycle_estimate(3.0, "PC", grade).cycle
        assert (cy["low"], cy["high"]) == (ref.low, ref.high)
    fixed = call_block("cycle_time", {"fixed_low": "10 s", "fixed_high": "12 s"}, wired={"cooling": c["cooling"]})
    assert (fixed["low"], fixed["high"]) == (10.0 + c["low"], 12.0 + c["high"])


def test_a_value_in_place_of_a_block_s_changes_every_block():
    c = call_block("cooling_time", {"wall": "4 mm", "material": "PMMA", "mould_temperature": 50.0,
                                    "thermal_source": "a hotter-running tool, as a test"})
    for name, b in TH.thermal_blocks("PMMA").items():
        assert c["cooling"]["parts"][f"{name}, changed"] == TH.slab_cooling(4.0, b.__class__(
            b.alpha_mm2_s, b.melt_C, 50.0, b.eject_C, "x"))
    own = call_block("cooling_time", {"wall": "4 mm", "material": "COP", "diffusivity": "0.1 mm^2/s",
                                      "melt_temperature": 280, "mould_temperature": 100, "eject_temperature": 125,
                                      "thermal_source": "a datasheet"})
    assert own["low"] == own["high"] == pytest.approx(16 / (0.1 * math.pi ** 2) * math.log(4 / math.pi * 180 / 25))


def test_capacity_and_the_machines_a_demand_needs():
    out = call_block("capacity", {"demand": 1e6}, wired={"cycle": band_of(240.0, 300.0), "inputs": _inputs()})
    year_long = C.capacity(300.0, C.cost_inputs())["year"]
    assert out["per_year_low"] == year_long and out["per_year_high"] == C.capacity(240.0, C.cost_inputs())["year"]
    assert out["machines"] == 4.0                                    # 1e6 / 281 305 a year at 300 s: 3.55


def test_the_yield_from_samples_and_its_cost():
    y = call_block("yield_from_samples", {"samples": [0.2, 0.3, 0.4, 0.5], "limit": 0.3, "limits": [0.25, 0.45]})
    assert y["yield"] == 0.75 and y["curve"] == [[0.25, 0.75], [0.45, 0.25]]
    assert call_block("yield_from_samples", {"samples": [1, 2, 3], "limit": 2, "above": False})["yield"] == 2 / 3
    out = call_block("yield_cost", {"yields": {"set 1": 0.90, "set 2": 0.98, "set 3": 1.0}, "parts": 500_000,
                                    "extra_mould": {"set 2": 20_000}, **PRISM},
                     wired={"cycle": band_of(240.0), "inputs": _inputs()})
    t = out["table"]
    assert [round(t[k]["low"], 2) for k in ("set 1", "set 2", "set 3")] == [0.92, 0.84, 0.83]
    assert t["set 2"]["net_low"] == t["set 2"]["saving_low"] - 20_000 and out["best"] == "set 3"


def test_a_crossover_is_where_two_moulds_cost_the_same():
    opts = [{"name": "one", "cavities": 1, "mould": 18000, "batch_setup_h": 5.5},
            {"name": "four", "cavities": 4, "mould": 56000}]
    out = call_block("cavity_choice", {"options": opts, "volumes": [1e3, 1e6], **PRISM},
                     wired={"cycle": band_of(240.0), "inputs": _inputs(coatings=0, source="Table 8.2: no coating")})
    (x,) = out["crossovers"]["low"]
    assert (x["below"], x["above"]) == ("one", "four") and out["cheapest"]["low"] == ["one", "four"]
    ci = C.cost_inputs(coatings=mfg.Override(0, "1", "t"), mould_design=mfg.Override(0, "€", "t"),
                       insert=mfg.Override(0, "€", "t"))
    one = ci.with_(cavities=mfg.Override(1, "1", "t"), mould=mfg.Override(18000, "€", "t"),
                   batch_setup_h=mfg.Override(5.5, "h", "t"))
    four = ci.with_(mould=mfg.Override(56000, "€", "t"))
    price = C.MATERIAL_PRICE["COP"]
    a, b = (C.part_cost(240.0, 1.8, price, i, x["volume"]).total for i in (one, four))
    assert a == pytest.approx(b, rel=1e-5)


def test_drying_is_the_function_at_each_end_of_the_cycle():
    given = {"weight": "1 g", "material": "PC", "dryer_kw": "2 kW", "dryer_source": "a datasheet",
             "electricity_price": 0.25, "electricity_source": "a tariff"}
    out = call_block("drying", given, wired={"cycle": band_of(30.0, 40.0), "inputs": _inputs()})
    ref = {s: C.drying("PC", 1.0, s, dryer_kw=mfg.Override(2.0, "kW", "a datasheet"),
                       electricity_price=mfg.Override(0.25, "€/kWh", "a tariff")) for s in (30.0, 40.0)}
    assert (out["per_part"]["low"], out["per_part"]["high"]) == (ref[30.0].per_part, ref[40.0].per_part)
    assert out["hopper_l"] == ref[30.0].hopper_l and out["air_m3_h"] == ref[30.0].air_m3_h
    bare = call_block("drying", {"weight": "1 g", "material": "PMMA"}, wired={"cycle": band_of(30.0),
                                                                              "inputs": _inputs()})
    assert bare["per_part"] is None and bare["drying"]["low"]["hours"] == [3.0, 3.0]


def test_a_shape_s_cooling_and_the_finite_elements_are_their_functions():
    box = call_block("cooling_time", {"wall": "4 mm", "material": "PMMA", "shape": "box", "dimensions": [4, 4, None]})
    ref = TH.shape_cooling_band("box", [4.0, 4.0, None], TH.thermal_blocks("PMMA"))
    assert (box["low"], box["high"]) == (ref.low, ref.high)
    pytest.importorskip("skfem")
    from ray_tracing_shapely.optical_elements.manufacturing import thermal_fem as FEM

    square = [[0, 0], [2, 0], [2, 4], [0, 4]]
    fem = call_block("cooling_fem", {"profile": square, "kind": "revolved", "material": "PMMA", "mesh_size": "0.2 mm"})
    each = {k: FEM.revolved_cooling(square, b, h_mm=0.2).hottest_s for k, b in TH.thermal_blocks("PMMA").items()}
    assert fem["cooling"]["parts"] == each and fem["mean"]["fitted"]["mean_s"] < each["fitted"]
    assert call_block("cycle_time", {}, wired={"cooling": fem["cooling"]})["low"] > fem["low"]
    soft = call_block("cooling_fem", {"profile": square, "kind": "revolved", "material": "PMMA", "mesh_size": "0.2 mm",
                                      "above": 0.25, "contact_length": "0.19 mm",
                                      "contact_source": "assumed: k 0.19 W/mK over h_c 1000 W/m2K"})
    ref = {k: FEM.revolved_cooling(square, b, h_mm=0.2, above=0.25, contact_mm=0.19).eject_s
           for k, b in TH.thermal_blocks("PMMA").items()}
    assert soft["cooling"]["parts"] == ref and "contact length" in soft["cooling"]["sources"]["formula"]


def test_the_sensitivity_and_the_band_are_the_functions():
    ci, cyc = _inputs(), band_of(240.0)
    s = call_block("cost_sensitivity", PRISM, wired={"cycle": cyc, "inputs": ci})
    assert s["ranking"]["low"] == [list(r) for r in C.cost_sensitivity(240.0, 1.8, C.MATERIAL_PRICE["COP"])]
    assert s["first"] == "yield"
    b = call_block("cost_band", {"ranges": {"machine_rate": [12, 25]}, "draws": 200, "seed": 3, **PRISM},
                   wired={"cycle": band_of(220.0, 260.0), "inputs": ci})
    ref = C.cost_band((220.0, 260.0), 1.8, C.MATERIAL_PRICE["COP"], ranges={"machine_rate": (12, 25)}, n=200, seed=3)
    assert (b["p05"], b["median"], b["p95"]) == (ref.p05, ref.median, ref.p95)


# --- what they refuse ----------------------------------------------------------------------

@pytest.mark.parametrize("block,given,wired,reason", [
    ("cost_inputs", {"machine_rate": 12}, {}, "need their source"),
    ("cost_inputs", {"yield": 1.2, "source": "a guess"}, {}, "a share in"),
    ("cooling_time", {"wall": "4 mm", "material": "COP"}, {}, "has no thermal block"),
    ("cooling_time", {"wall": "4 mm", "material": "PC", "mould_temperature": 40}, {}, "thermal_source"),
    ("cooling_time", {"wall": "4 mm", "material": "PC", "mould_temperature": 200, "thermal_source": "x"}, {},
     "must be above the mould"),
    ("cooling_time", {"wall": "5 mm", "material": "PC", "shape": "box", "dimensions": [4, 6, 8]}, {},
     "smallest dimension"),
    ("cooling_time", {"wall": "4 mm", "material": "PC", "shape": "box"}, {}, "together"),
    ("cooling_fem", {"profile": [[0, 0], [1, 0], [0, 1]], "kind": "revolved", "material": "PC", "above": 0.6}, {},
     "0 to 0.5"),
    ("cooling_fem", {"profile": [[0, 0], [1, 0], [0, 1]], "kind": "revolved", "material": "PC",
                     "contact_length": "0.2 mm"}, {}, "contact_source"),
    ("cooling_fem", {"profile": [[0, 0], [1, 0], [0, 1]], "kind": "revolved", "material": "PC", "length": "3 mm"}, {},
     "takes no length"),
    ("cycle_time", {"fixed_low": "10 s"}, {"cooling": band_of(10.0)}, "together"),
    ("moulding_cost", {"weight": "1 g", "price": 9.0}, {"cycle": band_of(30.0)}, "price_source"),
    ("moulding_cost", {"weight": "1 g"}, {"cycle": band_of(30.0)}, "give a material"),
    ("cavity_choice", {"options": [{"cavities": 1, "mould": 1}], **PRISM}, {"cycle": band_of(30.0)}, "two options"),
    ("drying", {"weight": "1 g", "material": "PC", "dryer_kw": "2 kW", "electricity_price": 0.2,
                "electricity_source": "t"}, {"cycle": band_of(30.0)}, "dryer_source"),
    ("drying", {"weight": "1 g", "material": "PC", "dryer_kw": "2 kW", "dryer_source": "t"},
     {"cycle": band_of(30.0)}, "together"),
    ("module_cost", {"counts": [1, 2]}, {"parts": [{"low": 1.0, "high": 1.0}]}, "counts is one whole number"),
])
def test_refusals_say_why(block, given, wired, reason):
    if block not in ("cost_inputs", "cooling_time", "cooling_fem", "cycle_time", "module_cost"):
        wired = {**wired, "inputs": _inputs()}
    with pytest.raises(BlockTypeError, match=reason):
        call_block(block, given, wired=wired)


def test_the_bands_travel_as_json_and_their_wires_check():
    out = run_block("cooling_time", {"wall": "2 mm", "material": "PC"})
    assert out["low"].endswith(" s") and set(out["cooling"]) >= {"low", "high", "parts", "sources"}
    assert wire_accepts(T.TIME_BAND.describe(), T.TIME_BAND.describe())
    assert not wire_accepts(T.TIME_BAND.describe(), T.EURO_BAND.describe())
    assert not wire_accepts(T.JSON.describe(), T.COST_INPUTS.describe())


def test_a_graph_runs_cooling_to_cycle_to_cost():
    from ray_tracing_shapely.graph import GraphRunner
    w = lambda end: {"from": end}  # noqa: E731
    doc = {"graph_version": 1, "nodes": [
        {"id": "cool", "block": "cooling_time", "inputs": {"wall": "3 mm", "material": "PC"}},
        {"id": "cyc", "block": "cycle_time", "inputs": {"cooling": w("cool.cooling")}},
        {"id": "ci", "block": "cost_inputs", "inputs": {"preset": "lens 1"}},
        {"id": "cost", "block": "part_cost", "inputs": {"cycle": w("cyc.cycle"), "inputs": w("ci.inputs"),
                                                        "weight": "0.24 g", "material": "PC"}},
    ]}
    runner = GraphRunner(inline_limit_s=None)
    assert runner.run(doc).done
    cyc = TH.cycle_estimate(3.0, "PC").cycle
    ci, _, _, price = C.makinen_part("lens 1")
    assert runner.outputs("cost")["low"] == C.part_cost(cyc.low, 0.24, price, ci).total
    assert runner.outputs("cost")["high"] == C.part_cost(cyc.high, 0.24, price, ci).total
