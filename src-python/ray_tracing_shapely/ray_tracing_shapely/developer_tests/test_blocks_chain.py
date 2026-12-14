"""
Python-specific module: test block chain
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
The example chain: a rayfile to a risk group, as blocks and by hand (KD5)
===============================================================================
- the chain run as blocks from JSON, and the same chain written by hand with
  the library's own calls, give the same numbers, exactly: the slice, the
  reading, the irradiance, the weighted value, the group;
- the trace's JSON form is its run folder, read back to the same readings;
- each link refuses what it must: a shared name, a revolved reading, a
  radiance where an irradiance goes, both blue-light forms, an unknown
  detector, a profile the detector does not keep;
- the spectral weighting: a flat band weighs its share, the unweighted IR
  band nothing of a visible source.
===============================================================================
"""

import json
import warnings

import numpy as np
import math

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.blocks import BlockTypeError, call_block, run_block  # noqa: E402
from ray_tracing_shapely.blocks.types import TRACE, BlockWarning, Trace, block_warnings  # noqa: E402

SPECTRUM = [(400.0, 0.0), (450.0, 1.0), (500.0, 0.2), (550.0, 0.6), (650.0, 0.3), (750.0, 0.0)]
ALPHA = 0.005                                         # rad: a small source, blue light as an irradiance


@pytest.fixture(scope="module")
def rayfile_path(tmp_path_factory):
    from ray_tracing_shapely.optical_elements.sources.rayfile import write_tm25
    rng = np.random.default_rng(1)
    n = 600
    th, ph = rng.uniform(-1.3, 1.3, n), rng.uniform(-0.05, 0.05, n)
    dirs = np.c_[np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)]
    pos = np.c_[rng.uniform(-0.4, 0.4, n), rng.uniform(-0.4, 0.4, n), np.zeros(n)]
    return str(write_tm25(tmp_path_factory.mktemp("led") / "led.tm25", pos, dirs, np.cos(th) * 1e-3,
                          spectrum_nm=SPECTRUM))


DETECTOR = {"p1": [80, -40], "p2": [80, 40], "irradMap": True, "binSize": "10 mm", "name": "det"}


NA = "not applicable"


def _only_blue(blue, alpha="5 mrad", **extra):
    """classify_iec62471's inputs for a source whose only hazard is blue light; every other one stated."""
    out = {"alpha": alpha, "actinic_uv": NA, "near_uv": NA, "blue_light": blue, "retinal_thermal": NA, "ir": NA}
    if alpha in ("5 mrad", "0.005 rad") or (alpha.endswith(" rad") and float(alpha.split()[0]) < 0.011):
        out["blue_light_viewing"] = "table_6_1"
    out.update(extra)
    return out


def _by_blocks(rayfile_path, runs_dir):
    """The chain, every link run from the JSON form of its inputs."""
    sl = run_block("slice_rayfile", {"rayfile": rayfile_path, "position": [0, 0], "direction_deg": "0 deg",
                                     "max_offset_mm": "0.5 mm"})["slice"]
    entries = [run_block("source_from_slice", {"slice": sl, "name": "led"})["entry"],
               run_block("TIRCollimator", {"name": "tir"})["entry"],
               run_block("Detector", DETECTOR)["entry"]]
    scene = run_block("assemble", {"entries": entries})["scene"]
    trace = run_block("trace", {"scene": scene, "runs_dir": str(runs_dir), "run_id": "r1"})["trace"]
    reading = run_block("detector_reading", {"trace": trace, "detector": "det", "profile": True})["reading"]
    phys = run_block("physical_reading", {"reading": reading, "calibration": "1 W/m", "detector_length": "80 mm"})
    weighted = run_block("hazard_weighted", {"irradiance": phys["irradiance"], "rayfile": rayfile_path,
                                             "hazard": "blue_light"})["weighted"]
    group = run_block("classify_iec62471", _only_blue(weighted, alpha=f"{ALPHA} rad",
                                                      runs_dir=str(runs_dir)))["classification"]
    return {"slice": sl, "trace": trace, "reading": reading, "physical": phys, "weighted": weighted,
            "classification": group}


def _by_hand(rayfile_path):
    """The same chain in a notebook's own calls: no block, no unit parsed."""
    from ray_tracing_shapely.analysis.parameter_study import read_detector
    from ray_tracing_shapely.core.scene import Scene
    from ray_tracing_shapely.core.scene_objs import Detector
    from ray_tracing_shapely.core.simulator import Simulator
    from ray_tracing_shapely.optical_elements.eye_safety import iec62471, weighted_fraction
    from ray_tracing_shapely.optical_elements.physical_scene import PhysicalScene
    from ray_tracing_shapely.optical_elements.sources import read_rayfile, slice_rayfile
    from ray_tracing_shapely.optical_elements.lenses import TIRCollimator
    from ray_tracing_shapely.optical_elements.units import ureg

    rf = read_rayfile(rayfile_path)
    slc = slice_rayfile(rf, (0.0, 0.0), 0.0, max_offset_mm=0.5)
    scene = Scene()
    scene.add_object(slc.source_2d(scene, "led"))
    tir = TIRCollimator(scene)
    tir.name = "tir"
    scene.add_object(tir)
    det = Detector(scene, {"p1": {"x": 80, "y": -40}, "p2": {"x": 80, "y": 40}, "irradMap": True, "binSize": 10})
    det.name = "det"
    scene.add_object(det)
    result = Simulator(scene, max_rays=100000).run_with_result()
    reading = read_detector(scene, result, "det", profile=True)
    phys = PhysicalScene(scene_unit="mm")
    phys.set_calibration(1.0, ureg.Quantity(1.0, "W/m"))
    irradiance = (reading["power"] * phys.calibration_factor / ureg.Quantity(phys.to_m(80.0), "m")).to("W/m^2")
    weighted = irradiance.magnitude * weighted_fraction(rf.spectrum_nm, "blue_light")
    return {"slice": slc, "reading": reading, "irradiance": irradiance.magnitude, "weighted": weighted,
            "group": iec62471.classify_measurement(ALPHA, blue_light_value=weighted)}


@pytest.fixture(scope="module")
def chains(rayfile_path, tmp_path_factory):
    return _by_blocks(rayfile_path, tmp_path_factory.mktemp("runs")), _by_hand(rayfile_path)


def _magnitude(text):
    number, _unit = text.split(" ", 1)
    return float(number)


@pytest.mark.validation
def test_the_chain_as_blocks_equals_the_chain_by_hand(chains):
    blocks, hand = chains
    assert blocks["reading"] == json.loads(json.dumps(hand["reading"]))
    assert _magnitude(blocks["physical"]["irradiance"]) == hand["irradiance"]
    assert _magnitude(blocks["weighted"]) == hand["weighted"]
    assert blocks["classification"]["group"] == hand["group"]
    assert hand["reading"]["hits"] > 100 and 0.5 < hand["reading"]["share"] < 1.0   # the collimator does collimate


def test_the_profile_is_each_bins_irradiance(chains):
    blocks, hand = chains
    profile = [_magnitude(v) for v in blocks["physical"]["profile"]]
    bins = hand["reading"]["profile"]["power"]
    assert profile == pytest.approx([p / 0.010 for p in bins], rel=1e-12)          # 1 W/m over a 10 mm bin
    assert sum(bins) == pytest.approx(hand["reading"]["power"], rel=1e-12)


def test_the_slice_reads_back_as_the_same_slice(chains):
    blocks, hand = chains
    again = run_block("slice_rayfile", {"rayfile": blocks["slice"]["rayfile"], "position": [0, 0],
                                        "direction_deg": "0 deg", "max_offset_mm": "0.5 mm"})["slice"]
    assert again == blocks["slice"]
    live = call_block("source_from_slice", {"slice": blocks["slice"], "name": "led"})["entry"]
    assert live == hand["slice"].scene_entry("led")


def test_the_trace_reads_back_from_its_folder(chains):
    blocks, _hand = chains
    back = TRACE.parse(blocks["trace"])
    assert isinstance(back, Trace) and back.result is None
    assert set(back.readings) == {"det"}
    assert [o.name for o in back.scene.objs] == ["led", "tir", "det"]
    assert TRACE.format(back) == blocks["trace"]


def test_a_trace_not_saved_has_no_json_form(rayfile_path):
    entry = run_block("Detector", DETECTOR)["entry"]
    with pytest.raises(BlockTypeError, match="runs_dir"):
        run_block("trace", {"scene": run_block("assemble", {"entries": [entry]})["scene"]})
    live = call_block("trace", {"scene": run_block("assemble", {"entries": [entry]})["scene"]})["trace"]
    assert live.readings["det"]["hits"] == 0 and live.folder is None


def test_assemble_refuses_a_shared_name():
    entry = run_block("Detector", DETECTOR)["entry"]
    with pytest.raises(BlockTypeError, match="names must be unique; shared"):
        run_block("assemble", {"entries": [entry, entry]})


def test_detector_reading_refusals(chains):
    blocks, _hand = chains
    with pytest.raises(BlockTypeError, match="no detector named 'tir'"):
        run_block("detector_reading", {"trace": blocks["trace"], "detector": "tir"})
    assert "profile" not in run_block("detector_reading", {"trace": blocks["trace"], "detector": "det"})["reading"]


def test_a_revolved_reading_is_refused_with_the_reason(chains):
    blocks, _hand = chains
    with pytest.raises(BlockTypeError, match="RevolvedProjection.*C-EYE-03"):
        run_block("physical_reading", {"reading": blocks["reading"], "calibration": "1 W/m",
                                       "detector_length": "80 mm", "symmetry": "revolve"})


def test_physical_reading_checks_its_units(chains):
    blocks, _hand = chains
    with pytest.raises(BlockTypeError):
        run_block("physical_reading", {"reading": blocks["reading"], "calibration": "1 W",
                                       "detector_length": "80 mm"})


def test_classification_refuses_the_wrong_kind():
    with pytest.raises(BlockTypeError):                                    # a radiance where E_IR goes
        run_block("classify_iec62471", {**_only_blue("1 W/m^2", alpha="0.005 rad"), "ir": "5 W/(m^2*sr)"})
    with pytest.raises(BlockTypeError, match="kind"):                      # a large source: a radiance
        run_block("classify_iec62471", _only_blue("1 W/m^2", alpha="0.05 rad"))
    with pytest.raises(BlockTypeError):                                    # a bare number for an angle
        run_block("classify_iec62471", {**_only_blue("1 W/m^2"), "alpha": 0.005})
    with pytest.raises(BlockTypeError, match="radiance"):                  # 100 mrad goes with a radiance
        run_block("classify_iec62471", _only_blue("1 W/m^2", blue_light_100mrad="1 W/(m^2*sr)"))


def test_classification_every_hazard_is_stated():
    """C-EYE-09: a hazard left out is refused as missing, not read as one the source does not emit."""
    for hazard in ("actinic_uv", "near_uv", "blue_light", "retinal_thermal", "ir"):
        given = _only_blue("0.5 W/m^2")
        del given[hazard]
        with pytest.raises(BlockTypeError, match=hazard):
            run_block("classify_iec62471", given)
    with pytest.raises(BlockTypeError, match="not applicable"):
        run_block("classify_iec62471", {**_only_blue("0.5 W/m^2"), "ir": "nothing"})


def test_classification_lists_its_limits():
    # Table 6.1, small source: Exempt and RG1 both 1.0 W/m^2, RG2 400 (C-EYE-07). This test once
    # expected 0.5 W/m^2 to be RG1, against the 0.01 W/m^2 that KW-EYE-03 corrected.
    out = run_block("classify_iec62471", _only_blue("0.5 W/m^2"))
    c = out["classification"]
    assert c["group"] == "Exempt"
    assert [(lim["group"], lim["within"]) for lim in c["limits"]] == [("exempt", True), ("rg1", True),
                                                                      ("rg2", True)]
    c = run_block("classify_iec62471", _only_blue("2 W/m^2"))["classification"]
    assert c["group"] == "RG2"
    assert [(lim["group"], lim["within"]) for lim in c["limits"]] == [("exempt", False), ("rg1", False),
                                                                      ("rg2", True)]


def test_classification_is_a_flow_run(tmp_path):
    """C-EYE-09 with C-EYE-05: the block's group and comparisons are those of a flow run on the same
    payload, and the run's record is where the block says."""
    from ray_tracing_shapely.optical_elements.eye_safety_classification_flow.iec62471_flow import (
        IEC62471ClassificationFlow,
    )
    from ray_tracing_shapely.optical_elements.eye_safety_classification_flow.persistence import read_events
    from ray_tracing_shapely.blocks.chain import flow_run_summary
    c = run_block("classify_iec62471", _only_blue("0.5 W/m^2", ir="20 W/m^2",
                                                  runs_dir=str(tmp_path / "block")))["classification"]
    folder = tmp_path / "block" / c["run_id"]
    assert c["folder"] == str(folder) and (folder / "events.jsonl").is_file()
    assert read_events(tmp_path / "block", c["run_id"])[-1]["result"] == c["group"]
    flow = IEC62471ClassificationFlow(base_dir=tmp_path / "direct", render_svg=False)
    payload = {"alpha_rad": "5 mrad", "blue_light_viewing": "table_6_1", "hazards": {
        h: {"applicable": False, "value": None} for h in ("actinic_uv", "near_uv", "retinal_thermal")}}
    payload["hazards"]["blue_light"] = {"applicable": True, "value": "0.5 W/m^2"}
    payload["hazards"]["ir"] = {"applicable": True, "value": "20 W/m^2"}
    flow.submit_input(payload)
    assert flow.result == c["group"]
    assert flow_run_summary(tmp_path / "direct", flow.run_id) == c["limits"]
    assert c["not_applicable"] == ["actinic_uv", "near_uv", "retinal_thermal"]


def test_classification_blue_light_per_field():
    """C-EYE-07: with blue_light_100mrad, Exempt is compared with the 0.1 rad radiance, RG1 and RG2 with
    the 0.011 rad one; the run records which."""
    c = run_block("classify_iec62471", _only_blue("500 W/(m^2*sr)", alpha="0.05 rad",
                                                  blue_light_100mrad="90 W/(m^2*sr)"))["classification"]
    assert c["group"] == "Exempt"
    assert [(lim["group"], lim["value"], lim["field_of_view_rad"]) for lim in c["limits"]] == [
        ("exempt", 90.0, 0.1), ("rg1", 500.0, 0.011), ("rg2", 500.0, 0.011)]
    c = run_block("classify_iec62471", _only_blue("500 W/(m^2*sr)", alpha="0.05 rad"))["classification"]
    assert c["group"] == "RG1"


def test_classification_blue_light_viewing():
    """C-EYE-07: the block needs the small-source rule, as the flow does, and says which the run used."""
    given = _only_blue("0.5 W/m^2")
    del given["blue_light_viewing"]
    with pytest.raises(BlockTypeError, match="blue_light_viewing"):
        run_block("classify_iec62471", given)
    c = run_block("classify_iec62471", _only_blue("0.5 W/m^2"))["classification"]
    assert (c["group"], c["blue_light_rule"]) == ("Exempt", "table_6_1")
    c = run_block("classify_iec62471", _only_blue("0.5 W/m^2", blue_light_viewing="fixed_eye"))["classification"]
    assert (c["group"], c["blue_light_rule"]) == ("RG1", "fixed_eye")
    assert c["limits"][0]["limit"] == 0.01 and not c["limits"][0]["within"]
    c = run_block("classify_iec62471", _only_blue("50 W/(m^2*sr)", alpha="0.05 rad",
                                                  blue_light_viewing="fixed_eye"))["classification"]
    assert (c["group"], c["blue_light_rule"]) == ("Exempt", None)
    with pytest.raises(BlockTypeError):
        run_block("classify_iec62471", _only_blue("0.5 W/m^2", blue_light_viewing="stabilised"))


def test_laser_classification_is_a_flow_run(tmp_path):
    """C-EYE-09: the laser block runs IEC60825_1ClassificationFlow; its class is classify_measurement's."""
    from ray_tracing_shapely.optical_elements.eye_safety import iec60825_1
    c = run_block("classify_iec60825_1", {"power": "0.5 mW", "wavelength": "650 nm",
                                          "runs_dir": str(tmp_path)})["classification"]
    assert c["class"] == iec60825_1.classify_measurement(0.5e-3, 650.0) == "Class 2 or 2M"
    assert (tmp_path / c["run_id"] / "events.jsonl").is_file()
    assert {lim["class"] for lim in c["limits"]} == {"class_1_1m", "class_2_2m", "class_3r"}
    with pytest.raises(BlockTypeError):
        run_block("classify_iec60825_1", {"power": "0.5 mW/cm^2", "wavelength": "650 nm"})


def test_measurement_blocks():
    import math
    a = run_block("apparent_source", {"size": "2 mm", "distance": "200 mm"})["alpha"]
    assert float(a.split()[0]) == pytest.approx(2 * math.atan(1 / 200))
    a2 = run_block("apparent_source", {"size": "4 mm", "short_size": "2 mm", "distance": "200 mm"})["alpha"]
    assert float(a2.split()[0]) == pytest.approx((2 * math.atan(2 / 200) + 2 * math.atan(1 / 200)) / 2)
    with pytest.raises(BlockTypeError):
        run_block("apparent_source", {"size": "2 mm", "distance": "0 mm"})


def test_hazard_weighted_radiance(rayfile_path):
    from ray_tracing_shapely.optical_elements.eye_safety import weighted_fraction
    from ray_tracing_shapely.optical_elements.sources import read_rayfile
    out = run_block("hazard_weighted_radiance", {"radiance": "1000 W/(m^2*sr)", "rayfile": rayfile_path,
                                                 "hazard": "blue_light"})["weighted"]
    expected = 1000 * weighted_fraction(read_rayfile(rayfile_path).spectrum_nm, "blue_light")
    assert _magnitude(out) == pytest.approx(expected)
    with pytest.raises(BlockTypeError):
        run_block("hazard_weighted_radiance", {"radiance": "1 W/m^2", "rayfile": rayfile_path,
                                               "hazard": "blue_light"})


def test_weighted_fraction():
    from ray_tracing_shapely.optical_elements.eye_safety import weighted_fraction
    flat_near_uv = [(300.0, 1.0), (315.0, 1.0), (400.0, 1.0), (500.0, 1.0)]
    assert weighted_fraction(flat_near_uv, "near_uv") == pytest.approx(85.0 / 200.0)
    assert weighted_fraction(SPECTRUM, "ir") == 0.0
    assert 0.0 < weighted_fraction(SPECTRUM, "blue_light") < 1.0
    with pytest.raises(ValueError, match="unknown hazard"):
        weighted_fraction(SPECTRUM, "x")
    with pytest.raises(ValueError, match="increase"):
        weighted_fraction(list(reversed(SPECTRUM)), "ir")


# --- warnings --------------------------------------------------------------------

def _lit(detector, density=2, source=None):
    """The trace of a point at the origin and one detector 'd', 1 mm to its right unless moved."""
    source = source or run_block("PointSource", {"position": [0, 0]})["entry"]
    det = run_block("Detector", {"p1": [1, -5], "p2": [1, 5], "name": "d", **detector})["entry"]
    scene = call_block("assemble", {"entries": [source, det], "ray_density": density})["scene"]
    return call_block("trace", {"scene": scene})["trace"]


def _read(trace):
    with block_warnings() as warned:
        call_block("detector_reading", {"trace": trace, "detector": "d"})
    return warned


def test_a_good_reading_is_not_warned_about():
    assert _read(_lit({})) == []


@pytest.mark.parametrize("detector,says", [
    ({"p1": [1, 5], "p2": [1, -5]}, "reads negative"),
    ({"p1": [1, 5], "p2": [1, -5], "twoSided": False}, "from behind"),
    ({"p1": [1, 5], "p2": [1, -5], "twoSided": False, "absorbingSide": -1}, None),
])
def test_a_detector_turned_round_is_warned_about(detector, says):
    warned = _read(_lit(detector))
    assert ([says in w for w in warned] == [True]) if says else warned == []


def test_a_reading_of_few_rays_is_warned_about():
    (warned,) = _read(_lit({}, density=0.1))
    assert "only" in warned and "ray_density" in warned


def test_a_trace_without_light_is_warned_about():
    beam = run_block("Beam", {"p1": [0, -2], "p2": [0, 2]})["entry"]
    with block_warnings() as warned:
        trace = _lit({}, density=0.1, source=beam)          # 4 mm at the usual density: no ray at all
    assert ["no source gave any light" in w for w in warned] == [True]
    assert _read(trace) == []                               # said once


def test_a_trace_cut_short_is_warned_about():
    scene = _lit({}).scene
    with block_warnings() as warned:
        call_block("trace", {"scene": scene, "max_rays": 50})
    assert ["stopped at max_rays (50)" in w for w in warned] == [True]


def test_the_usual_density_gives_a_source_all_its_light():
    point = run_block("PointSource", {"position": [0, 0]})["entry"]
    emitted = []
    for more in ({}, {"ray_density": 2}):
        scene = call_block("assemble", {"entries": [point], **more})["scene"]
        result = call_block("trace", {"scene": scene})["trace"].result
        emitted.append(sum(s.brightness_s + s.brightness_p for s in result.segments if s.parent_uuid is None))
    assert emitted[0] == pytest.approx(emitted[1])


def test_ray_density_is_the_scene_s_and_not_given_twice():
    point = run_block("PointSource", {"position": [0, 0]})["entry"]
    scene = call_block("assemble", {"entries": [point], "ray_density": 3})["scene"]
    assert scene.ray_mode_density == 3
    assert call_block("assemble", {"entries": [point]})["scene"].ray_mode_density == 0.5
    assert call_block("assemble", {"entries": [point], "settings": {"ray_mode_density": 2}})["scene"].ray_mode_density == 2
    with pytest.raises(BlockTypeError, match="not both"):
        call_block("assemble", {"entries": [point], "ray_density": 3, "settings": {"ray_mode_density": 2}})
    with pytest.raises(BlockTypeError, match="positive"):
        call_block("assemble", {"entries": [point], "ray_density": 0})


def test_a_warning_is_python_s_own_outside_the_canvas():
    with pytest.warns(BlockWarning, match="reads negative"):
        call_block("detector_reading", {"trace": _lit({"p1": [1, 5], "p2": [1, -5]}), "detector": "d"})


def test_other_warnings_inside_are_shown_as_usual():
    with pytest.warns(DeprecationWarning, match="old"):
        with block_warnings() as warned:
            warnings.warn("old", DeprecationWarning)
            warnings.warn("odd", BlockWarning)
    assert warned == ["odd"]


# --- how even the light is -------------------------------------------------------

def _beams(lit, detector=None, density=20):
    """The trace of beams that fall straight on one detector 'd', from x = -5 to 5; each of ``lit``: its ends and brightness."""
    entries = [run_block("Beam", {"p1": [a, 10], "p2": [b, 10], "brightness": bright, "name": f"beam {i}"})["entry"]
               for i, (a, b, bright) in enumerate(lit)]
    entries.append(run_block("Detector", {"p1": [5, 0], "p2": [-5, 0], "name": "d", **(detector or {})})["entry"])
    scene = call_block("assemble", {"entries": entries, "ray_density": density})["scene"]
    return call_block("trace", {"scene": scene})["trace"]


@pytest.mark.validation
def test_evenness_compares_the_parts_of_a_detector():
    even = call_block("evenness", {"trace": _beams([(-5, 5, 1.0)]), "detector": "d", "parts": 2})
    assert even["evenness"] == pytest.approx(1.0, abs=0.02) and even["variation"] == pytest.approx(0.0, abs=0.01)
    assert [(p["from"], p["to"]) for p in even["parts"]] == [(0, 5), (5, 10)]
    half = call_block("evenness", {"trace": _beams([(0.1, 5, 1.0)]), "detector": "d", "parts": 2})
    assert half["evenness"] == 0.0 and half["variation"] == pytest.approx(1.0)
    assert [p["light"] for p in half["parts"]] == pytest.approx([2.0, 0.0])          # p1 is on the right, where the light is
    assert "<svg" in half["picture"].svg


def test_evenness_weighs_each_ray_by_its_light_whichever_way_the_detector_faces():
    uneven = [(-4.9, -0.1, 0.4), (0.1, 4.9, 0.8)]
    for detector in ({}, {"p1": [-5, 0], "p2": [5, 0]}):
        read = call_block("evenness", {"trace": _beams(uneven, detector), "detector": "d", "parts": 2})
        assert read["evenness"] == pytest.approx(0.5) and read["variation"] == pytest.approx(1 / 3)


def test_evenness_warns_of_too_few_rays_and_refuses_what_it_cannot_compare():
    trace = _beams([(-5, 5, 1.0)], density=0.5)
    with pytest.warns(BlockWarning, match="too few to tell"):
        call_block("evenness", {"trace": trace, "detector": "d"})
    for inputs, reason in (({"detector": "x"}, "detectors: d"), ({"detector": "d", "parts": 1}, "from 2 to")):
        with pytest.raises(BlockTypeError, match=reason):
            call_block("evenness", {"trace": trace, **inputs})
    with pytest.warns(BlockWarning, match="no light"):
        none = call_block("evenness", {"trace": _beams([(6, 8, 1.0)]), "detector": "d"})
    assert none["evenness"] == 0.0 and none["variation"] is None


def test_evenness_refuses_a_trace_read_back_from_its_folder(tmp_path):
    from ray_tracing_shapely.blocks.types import Trace
    trace = _beams([(-5, 5, 1.0)])
    with pytest.raises(BlockTypeError, match="keeps no rays"):
        call_block("evenness", {"trace": Trace(trace.scene, trace.readings, None, trace.folder), "detector": "d"})


# --- what arrives of what comes in -----------------------------------------------

def _two(opening, screen, kind="Photodetector", **read):
    """A beam 10 wide, falling; a detector 'in' at y = 5 and one 'd' at y = 0, each with these ends in x; the reading of 'd'."""
    entries = [run_block("Beam", {"p1": [-5, 10], "p2": [5, 10], "name": "beam"})["entry"]]
    entries += [run_block(kind, {"p1": [a, y], "p2": [b, y], "name": name})["entry"]
                for name, y, (a, b) in (("in", 5, opening), ("d", 0, screen))]
    trace = call_block("trace", {"scene": call_block("assemble", {"entries": entries, "ray_density": 100})["scene"]})["trace"]
    return call_block("detector_reading", {"trace": trace, "detector": "d", "entrance": "in", **read})["reading"]


@pytest.mark.validation
def test_a_reading_tells_what_arrives_of_what_comes_in():
    read = _two((-4, 4), (-2, 2))
    assert read["came_in"] == pytest.approx(0.8, abs=0.01) and read["share"] == pytest.approx(0.4, abs=0.01)
    assert read["arrives"] == pytest.approx(0.5, abs=0.01)


@pytest.mark.validation
def test_a_reading_s_entrance_the_other_way_round_is_the_same():
    from ray_tracing_shapely.blocks.types import DETECTOR_READING
    with pytest.warns(BlockWarning, match="'in' reads negative"):
        read = _two((4, -4), (4, -4), kind="Detector")
    assert read["came_in"] == pytest.approx(0.8, abs=0.01) and read["arrives"] == pytest.approx(-1.0)     # 'd' itself is turned too
    with pytest.warns(BlockWarning, match="'in' reads negative"):
        read = _two((4, -4), (-2, 2), kind="Detector")
    assert read["arrives"] == pytest.approx(0.5, abs=0.01)
    assert DETECTOR_READING.parse(json.loads(json.dumps(DETECTOR_READING.format(read)))) == read


@pytest.mark.validation
def test_a_reading_s_entrance_is_checked():
    with pytest.warns(BlockWarning, match="more light met 'd'"):
        assert _two((-2, 2), (-4, 4))["arrives"] == pytest.approx(2.0, abs=0.02)
    with pytest.warns(BlockWarning, match="no light reached 'in'"):
        assert _two((6, 8), (-4, 4))["arrives"] is None
    for name, reason in (("x", "detectors: d, in"), ("d", "a second detector")):
        with pytest.raises(BlockTypeError, match=reason):
            _two((-4, 4), (-2, 2), entrance=name)


# --- the light along an axis -----------------------------------------------------

def _along(*optics, end=9.0, density=100, max_rays=50000, **inputs):
    """`probes` along a beam 10 wide that falls from y = 10, down the axis x = 0 from there; ``optics``: (block, inputs)."""
    entries = [run_block(kind, given)["entry"] for kind, given in
               [("Beam", {"p1": [-5, 10], "p2": [5, 10], "name": "beam"}), *optics]]
    traced = call_block("trace", {"scene": call_block("assemble", {"entries": entries, "ray_density": density})["scene"],
                                  "max_rays": max_rays})["trace"]
    down = run_block("axis", {"point": [0, 10], "direction": [0, -1]})["axis"]
    given = {"trace": traced, "axis": down, "start": 1.0, "end": end, "count": 9, **inputs}
    return call_block("probes", {k: f"{v} mm" if isinstance(v, float) else v for k, v in given.items()})


def _of(found, key):
    return [p[key] for p in found["probes"]]


@pytest.mark.validation
def test_probes_show_where_light_is_lost():
    found = _along(("Blocker", {"p1": [1, 4.5], "p2": [9, 4.5], "name": "stop"}))        # 4 of the beam's 10, at 5.5 along
    assert _of(found, "along") == pytest.approx(list(range(1, 10)))
    assert _of(found, "net") == pytest.approx([1.0] * 5 + [0.6] * 4, abs=0.01)
    assert found["came_in"] == pytest.approx(1.0) and found["arrives"] == pytest.approx(0.6, abs=0.01)
    first, last = found["probes"][0], found["probes"][-1]
    assert (first["left"], first["right"]) == pytest.approx((-4.5, 4.5), abs=0.1)
    # going down, the right of the light is x < 0: what is left goes from 1 to its left to 5 to its right
    assert (last["left"], last["right"]) == pytest.approx((-0.7, 4.7), abs=0.1)
    assert "<svg" in found["picture"].svg


@pytest.mark.validation
def test_probes_count_light_that_turns_back():
    found = _along(("Mirror", {"p1": [0, 4.5], "p2": [9, 4.5], "name": "mirror"}))       # half the beam, at 5.5 along
    assert _of(found, "forward") == pytest.approx([1.0] * 5 + [0.5] * 4, abs=0.01)
    assert _of(found, "back") == pytest.approx([0.5] * 5 + [0.0] * 4, abs=0.01)
    assert _of(found, "net") == pytest.approx([0.5] * 9, abs=0.01)


@pytest.mark.validation
def test_probes_let_in_once_what_comes_back_to_the_first_again():
    found = _along(("Mirror", {"p1": [-9, 4.5], "p2": [9, 4.5], "name": "low"}),
                   ("Mirror", {"p1": [-9, 9.5], "p2": [-0.0, 9.5], "name": "high"}), end=5.0)
    # the beam's right half starts above 'high', which sends it back up; the left half, let in, goes up and out again
    assert found["came_in"] == pytest.approx(0.5, abs=0.01)
    assert _of(found, "forward") == pytest.approx([1.0] * 9, abs=0.01) and found["arrives"] == pytest.approx(0.0, abs=0.01)


@pytest.mark.validation
def test_probes_follow_only_the_light_let_in_at_the_first():
    found = _along(width=4.0)
    assert found["came_in"] == pytest.approx(0.4, abs=0.01) and _of(found, "net") == pytest.approx([1.0] * 9)
    assert found["probes"][-1]["right"] <= 2.0


def test_probes_see_through_the_detectors_on_the_way():
    found = _along(("Detector", {"p1": [-9, 9], "p2": [9, 9], "name": "on the first"}),
                   ("Photodetector", {"p1": [-9, 4], "p2": [9, 4], "name": "between"}))
    assert _of(found, "net") == pytest.approx([1.0] * 9)


def test_probes_warn_and_refuse():
    with pytest.warns(BlockWarning, match="no light crosses"):
        none = _along(start=-5.0, end=-1.0)
    assert none["arrives"] == 0.0 and none["came_in"] == 0.0
    with pytest.warns(BlockWarning, match="so this is rough"):
        _along(density=1)
    with pytest.warns(BlockWarning, match="looks here as if it were lost"):
        _along(("IdealLens", {"p1": [-9, 5], "p2": [9, 5], "focalLength": "5 mm"}), max_rays=700)
    for inputs, reason in (({"end": 1.0}, "further along"), ({"count": 1}, "from 2 to"), ({"width": -1.0}, "positive")):
        with pytest.raises(BlockTypeError, match=reason):
            _along(**inputs)


# --- the etendue along an axis ---------------------------------------------------

def test_covered_is_a_grid_s_rectangle_in_its_pieces_and_nothing_for_a_line():
    import numpy as np
    from ray_tracing_shapely.analysis.phase_space import covered
    x, p = (v.ravel() for v in np.meshgrid(np.linspace(0, 4, 30), np.linspace(-0.5, 0.5, 30)))
    grid = np.column_stack([x, p])
    assert covered(grid).area == pytest.approx(4.0, rel=1e-12)
    apart = covered(grid[(x < 1) | (x > 3)])
    assert len(apart.geoms) == 2 and apart.area == pytest.approx(2 * 7 * 4 / 29, rel=1e-6)   # 7 steps each; points rounded to 1e-7
    many = np.random.default_rng(1).random((3100, 2))                  # thinned to MOST_POINTS: inside the square
    assert 0.0 < covered(many).area <= 1.0
    line = np.linspace(0, 1, 40)
    for flat in (np.column_stack([line, 0.3 * line]), np.column_stack([line, 0 * line]), grid[:2]):
        assert covered(flat).area == 0.0


@pytest.mark.validation
def test_covered_is_the_area_the_points_fill_without_the_bays_and_the_gaps():
    import numpy as np
    from ray_tracing_shapely.analysis.phase_space import covered
    x, p = (v.ravel() for v in np.meshgrid(np.linspace(0, 4, 50), np.linspace(-0.5, 0.5, 50)))
    grid = np.column_stack([x, p])
    assert covered(grid).area == pytest.approx(4.0)
    corner = grid[(x < 2) | (p < 0)]                                    # an L: a hull would fill half of what is missing
    assert covered(corner).area == pytest.approx(3.0, abs=0.12)
    apart = covered(grid[(x < 1) | (x > 3)])
    assert len(apart.geoms) == 2 and apart.area == pytest.approx(2.0, abs=0.12)
    line = np.linspace(0, 1, 400)
    for flat in (np.column_stack([line, 0.3 * line]), np.column_stack([line, 0 * line]), grid[:2]):
        assert covered(flat).area == pytest.approx(0.0, abs=1e-9)
    assert covered(np.column_stack([line, line ** 2])).area < 0.01      # a curve


def _spread(*optics, **inputs):
    """`_along`'s beam spread over 20 degrees each way, with no density of its own: its etendue is 2 x 10 x sin 20."""
    entries = [run_block(kind, given)["entry"] for kind, given in
               [("Beam", {"p1": [-5, 10], "p2": [5, 10], "emisAngle": "40 deg", "name": "beam"}), *optics]]
    traced = call_block("trace", {"scene": call_block("assemble", {"entries": entries, "ray_density": 3})["scene"]})["trace"]
    down = run_block("axis", {"point": [0, 10], "direction": [0, -1]})["axis"]
    return call_block("probes", {"trace": traced, "axis": down, "start": "0.1 mm", "end": "9 mm", "count": 5, **inputs})


@pytest.mark.validation
def test_probes_tell_the_etendue_and_it_stays():
    theirs = 2 * 10 * np.sin(np.radians(20))
    assert _of(_spread(), "etendue") == pytest.approx([theirs] * 5, rel=0.08)


@pytest.mark.validation
def test_probes_etendue_counts_the_index_inside_glass():
    block = [[-30, 8], [30, 8], [30, 4], [-30, 4]]
    glass = ("Glass", {"path": [{"x": x, "y": y} for x, y in block], "refIndex": 1.6, "partialReflect": False, "name": "glass"})
    found = _spread(glass)
    assert _of(found, "etendue") == pytest.approx([_of(found, "etendue")[0]] * 5, rel=0.08)


@pytest.mark.validation
def test_probes_etendue_falls_where_light_is_stopped():
    found = _spread(("Blocker", {"p1": [0, 9], "p2": [30, 9], "name": "stop"}))
    assert _of(found, "etendue")[1] == pytest.approx(0.5 * _of(found, "etendue")[0], rel=0.08)
    assert found["phase_space"].svg.count("<rect x=") == 5


def test_probes_a_beam_that_does_not_spread_has_no_etendue():
    found = _along()
    assert _of(found, "etendue") == [0.0] * 9 and "étendue" not in found["picture"].svg


@pytest.mark.validation
def test_a_round_detector_s_block_stands_on_an_axis_and_is_read():
    from ray_tracing_shapely.blocks import call_block
    axis = call_block("axis", {"point": [0, 10], "direction": [0, -1]})["axis"]
    tube = call_block("RoundDetector", {"radius": "2 mm", "along": "10 mm", "name": "tube"}, {"axis": axis})["entry"]
    assert tube["object"]["center"] == {"x": 0, "y": 0}
    beam = call_block("Beam", {"p1": [-4, 10], "p2": [4, 10]})["entry"]
    scene = call_block("assemble", {"entries": [tube, beam], "ray_density": 5})["scene"]
    trace = call_block("trace", {}, {"scene": scene})["trace"]
    assert call_block("detector_reading", {"detector": "tube"}, {"trace": trace})["reading"]["share"] == pytest.approx(0.5, abs=0.02)
    parts = call_block("evenness", {"detector": "tube", "parts": 2}, {"trace": trace})["parts"]
    assert parts[-1]["to"] == pytest.approx(4 * math.pi) and parts[1]["light"] == pytest.approx(0, abs=1e-9)
    assert "<circle" in call_block("scene_view", {}, {"scene": scene, "trace": trace})["picture"].svg


@pytest.mark.validation
def test_assemble_is_told_how_many_rays_and_finds_the_density():
    from ray_tracing_shapely.blocks.chain import launched
    beam = call_block("Beam", {"p1": [-6, 3], "p2": [6, 3], "emisAngle": "3.8 deg", "name": "beam"})["entry"]
    for wanted in (500, 20000):                       # a beam that spreads: its rays go as the density squared
        scene = call_block("assemble", {"entries": [beam], "rays": wanted})["scene"]
        assert launched(scene) == pytest.approx(wanted, rel=0.05)
    with pytest.raises(BlockTypeError, match="rays or ray_density, not both"):
        call_block("assemble", {"entries": [beam], "rays": 100, "ray_density": 2})
    with pytest.raises(BlockTypeError, match="launch no rays"):
        call_block("assemble", {"entries": [], "rays": 100})


def test_a_pilot_judges_a_trace_by_the_rays_there_are():
    from ray_tracing_shapely.blocks.chain import trace_seconds
    beam = call_block("Beam", {"p1": [-6, 3], "p2": [6, 3], "name": "beam"})["entry"]
    scene = call_block("assemble", {"entries": [beam], "rays": 200})["scene"]
    assert 0.0 < trace_seconds(scene, 10 ** 7) < 1.0          # 200 rays, one segment each: far from 10 million
