"""
Python-specific module: test GRIN blocks -- a glass's index given as a formula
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
Small cases, each with its known answer
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.blocks import BlockTypeError, BlockWarning, call_block, get_block
from ray_tracing_shapely.builder.editor import SceneEditor

SLAB = [{"x": x, "y": y} for x, y in ((0, -10), (60, -10), (60, 10), (0, 10))]


def _glass(kind="GrinGlass", **inputs):
    shape = {"path": SLAB} if kind == "GrinGlass" else {"p1": [0, 0], "p2": [20, 0]}
    return call_block(kind, {**shape, "origin": [0, 0], "name": "glass", "partialReflect": False, **inputs})["entry"]


def _share(glass, at, half, **beam):
    entries = [call_block("Beam", {"p1": [-25, -5], "p2": [-25, 5], "name": "beam", **beam})["entry"], glass,
               call_block("Detector", {"p1": [at, -half], "p2": [at, half], "name": "screen"})["entry"]]
    scene = call_block("assemble", {"entries": entries, "ray_density": 8})["scene"]
    return call_block("detector_reading", {"trace": call_block("trace", {"scene": scene})["trace"], "detector": "screen"})["reading"]["share"]


@pytest.mark.validation
@pytest.mark.parametrize("formula", ["1.5 sech(0.03 y)", "1.5/cosh(0.03*y)", r"\frac{1.5}{\cosh(0.03\cdot y)}"])
def test_parallel_light_meets_a_quarter_wave_into_a_sech_slab(formula):
    meets = math.pi / 2 / 0.03
    glass = _glass(refIndexFn=formula)
    assert _share(glass, meets, 0.02) == pytest.approx(1.0, abs=1e-6)
    assert _share(glass, meets - 2.0, 0.02) < 0.2


@pytest.mark.validation
def test_a_luneburg_ball_brings_parallel_light_to_its_far_side():
    ball = _glass("CircleGrinGlass", refIndexFn="sqrt(2 - (x^2 + y^2)/20^2)")
    assert _share(ball, 20.01, 0.05) == pytest.approx(1.0, abs=0.02)


def test_the_formula_is_measured_from_the_origin():
    glass = _glass(refIndexFn="1.5 sech(0.03 (y - 2))")
    assert _glass(refIndexFn="1.5 sech(0.03 y)", origin=[0, 2])["object"]["origin"] == {"x": 0, "y": 2}
    for g in (glass, _glass(refIndexFn="1.5 sech(0.03 y)", origin=[0, 2])):
        assert _share(g, math.pi / 0.06, 0.5) == 0.0


@pytest.mark.parametrize("step", ["1 mm", "0.7 mm"])                        # the last step ends at the glass's face
def test_it_absorbs_by_its_formula(step):
    glass = _glass(refIndexFn="1.5", absorptionFn="0.01", stepSize=step)
    assert _share(glass, 70.0, 8.0) == pytest.approx(math.exp(-0.6), rel=1e-6)


def test_its_inputs_are_those_that_do_something():
    for kind in ("GrinGlass", "CircleGrinGlass"):
        names = {p.name for p in get_block(kind).inputs}
        assert {"refIndexFn", "absorptionFn", "stepSize", "origin", "partialReflect"} <= names
        assert not names & {"refIndex", "cauchyB", "plotFns", "intersectTol"}
        glass = _glass(kind)["object"]
        assert "refIndexFn" not in glass                                   # a default is not written


@pytest.mark.parametrize("inputs, why", [
    ({"refIndexFn": "1.5 - foo(y)"}, "'foo' is not known"), ({"refIndexFn": ""}, "is empty"), ({"refIndexFn": "1.5 +"}, "cannot be read"),
    ({"refIndexFn": "1,5"}, "',' cannot be"), ({"refIndexFn": "arcsin(y)"}, "write asin"), ({"refIndexFn": "x.__class__"}, "'_' cannot be"),
    ({"refIndexFn": "x.func"}, "'func' is not known"), ({"refIndexFn": "sqrt(2 - y^2)"}, "no value at x = 0, y = -10"),
    ({"refIndexFn": "1 - 0.1 y"}, "an index is above 0"), ({"refIndexFn": "1.5 + sqrt(x^2 + y^2)/100"}, "no slope"),
    ({"absorptionFn": "y"}, "absorptionFn is -10"), ({"stepSize": "0 mm"}, "stepSize must be above 0")])
def test_a_formula_that_does_not_do_is_refused(inputs, why):
    with pytest.raises(BlockTypeError, match=why):
        _glass(**{**inputs, **({"origin": [30, 0]} if "slope" in why else {})})


def test_an_index_below_one_is_warned_of():
    with pytest.warns(BlockWarning, match="goes down to 0.9"):
        _glass(refIndexFn="1 - 0.001 y^2")


def test_the_scene_builder_reads_a_formula_when_it_is_set():
    scene = call_block("assemble", {"entries": [_glass()]})["scene"]
    e = SceneEditor(scene, quick_max_rays=0)
    e.handle({"type": "set", "name": "glass", "key": "refIndexFn", "value": "1.7"})
    glass = e.scene.get_object_by_name("glass")
    assert glass.refIndexFn == "1.7" and glass.fn_p(x=0, y=0, z=540) == 1.7
    assert "refIndexFn" in e.handle({"type": "set", "name": "glass", "key": "refIndexFn", "value": "1.7 +"})["error"]
    assert e.scene.get_object_by_name("glass").fn_p(x=0, y=0, z=540) == 1.7
