"""
Python-specific module: test glass prism making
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
A glass prism's making: its tolerances priced, and its polishing time
===============================================================================
The refractometer prism's tolerance set priced on Williamson's table (each
kind at its tightest, the stand-in rows marked assumed), what holds and
verifies each angle, and Preston's polishing time with Williamson's depth,
at values exact by hand; one check against Suratwala's Fig. 1.3; the
refusals.
===============================================================================
"""
import pytest

from ray_tracing_shapely.optical_elements.glass_working.polishing_time import (
    FIG_1_3_POLISHING, PRESSURE, VELOCITY, polishing_time, preston_coefficient, removal_depth, removal_rate)
from ray_tracing_shapely.optical_elements.glass_working.prism_tolerances import (
    PrismTolerance, price_prism, process_for, refractometer_prism_tolerances)
from ray_tracing_shapely.optical_elements.manufacturing.sourced import Constant, ManufacturingError, Override


def _angle(tol):
    return process_for(PrismTolerance("a", "an angle", "angle", tol, ("M", "E"), "test"))


def test_the_example_set_is_priced_each_kind_at_its_tightest():
    priced = price_prism(refractometer_prism_tolerances())
    f = priced.cost.factors
    # wedge 1 + 0.5/3; diameter 1 + 3.16/50; power 1 + 1/1 (M); irregularity 1 + 0.25/0.25 (M); S-D 1 + 10/40 + 5/20.
    assert f["wedge"].value == pytest.approx(7 / 6) and f["diameter"].value == pytest.approx(1.0632)
    assert (f["power"].value, f["irregularity"].value, f["scratch_dig"].value) == (2.0, 2.0, 1.5)
    assert priced.cost.total.value == pytest.approx(7 / 6 * 1.0632 * 2 * 2 * 1.5)
    assert (f["wedge"].mark, f["diameter"].mark, f["power"].mark) == ("assumed", "assumed", "cited")
    assert "power_M" in f["power"].source
    assert set(priced.cost.not_costed) == {"chamfers", "groove"}
    assert priced.entries["power_EX"]["factor"] == 1.5


def test_a_material_is_the_table_s_row_or_an_override():
    assert price_prism(refractometer_prism_tolerances(), material="FS").cost.factors["material"].value == 1.4
    with pytest.raises(ManufacturingError, match="Override"):
        price_prism(refractometer_prism_tolerances(), material="N-SF10")
    given = price_prism(refractometer_prism_tolerances(), material="N-SF10",
                        material_override=Override(2.0, "×", "a quote"))
    assert given.cost.factors["material"].mark == "override"


def test_an_angle_s_process_and_gauge_follow_the_capabilities():
    assert (_angle(3.0)["held_by"], _angle(3.0)["status"], _angle(3.0)["verified_by"]) == (
        "wax_blocking_angle", "holds", "autocollimator")
    assert _angle(2.0)["status"].startswith("at the edge")
    assert (_angle(0.5)["held_by"], _angle(0.5)["status"]) == ("contacting_angle", "holds")
    assert _angle(10.0)["verified_by"] == "bevel_protractor" and _angle(20.0)["verified_by"] == "protractor"
    tight = _angle(0.001)                       # 0.06 arcsec: under contacting's 0.2, over the autocollimator's 0.05
    assert (tight["held_by"], tight["verified_by"]) == (None, "autocollimator")


def test_preston_s_rate_and_the_time_are_exact_by_hand():
    k_p = preston_coefficient("given", override=Override(1e-13, "m^2/N", "test"))
    p, v = Constant("pressure", 1000.0, "Pa", "test", "cited"), Constant("velocity", 1.0, "m/s", "test", "cited")
    assert removal_rate(k_p, p, v).value == pytest.approx((0.36, 0.36))      # 1e-10 m/s
    depth = removal_depth(9.0)
    assert depth.value == 18.0 and removal_depth(9.0, "ssd_bound").value == pytest.approx(12.6)
    t = polishing_time(k_p, depth, ("M", "E", "X"), 10, p, v)
    assert t.per_face == pytest.approx((50.0, 50.0)) and t.per_part.value == pytest.approx((15.0, 15.0))
    assert t.per_part.mark == "assumed"


def test_the_book_s_coefficients_give_bands_and_a_rate_inside_fig_1_3():
    assert preston_coefficient("SF6").value == (1.6e-13, 1.6e-13)
    pad = removal_rate(preston_coefficient("FS", "polyurethane")).value
    assert pad[1] / pad[0] == pytest.approx(20 / 9)
    fs = removal_rate(preston_coefficient("FS")).value[0]      # pitch, 0.3 psi, 0.8 m/s
    assert FIG_1_3_POLISHING[0] <= fs <= FIG_1_3_POLISHING[1]
    assert (PRESSURE.mark, VELOCITY.mark) == ("cited", "assumed")


def test_the_refusals():
    with pytest.raises(ManufacturingError, match="no Preston coefficient for N-SF10"):
        preston_coefficient("N-SF10")
    with pytest.raises(ManufacturingError, match="m\\^2/N"):
        preston_coefficient("x", override=Override(1e-13, "Pa", "test"))
    with pytest.raises(ManufacturingError, match="rule"):
        removal_depth(9.0, "deep")
    with pytest.raises(ManufacturingError, match="parts_per_block"):
        polishing_time(preston_coefficient("BK7"), removal_depth(9.0), ("M",), 0)


def test_the_blocks():
    from ray_tracing_shapely.blocks.registry import run_block
    from ray_tracing_shapely.blocks.types import BlockTypeError
    out = run_block("prism_tolerance_cost", {"angle": "3 arcmin", "dimension": "0.05 mm", "yield_share": 0.8})
    assert out["relative_cost"] == pytest.approx(7.4424) and out["per_good_part"] == pytest.approx(7.4424 / 0.8)
    assert out["prism"]["entries"]["angle_ME"]["held_by"] == "wax_blocking_angle"
    hours = run_block("polishing_time", {"preston": "1e-13 m^2/N", "preston_source": "test", "previous_grit": "9 um",
                                         "pressure": "1000 Pa", "velocity": "1 m/s", "faces": 3,
                                         "parts_per_block": 10})
    assert (hours["hours_low"], hours["hours_high"]) == (pytest.approx(15.0), pytest.approx(15.0))
    with pytest.raises(BlockTypeError, match="either a glass or a Preston coefficient"):
        run_block("polishing_time", {"previous_grit": "9 um"})
    with pytest.raises(BlockTypeError, match="needs its source"):
        run_block("polishing_time", {"preston": "1e-13 m^2/N", "previous_grit": "9 um"})
