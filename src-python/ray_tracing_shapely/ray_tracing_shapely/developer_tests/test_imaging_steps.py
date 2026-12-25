"""
Python-specific module: test imaging steps -- a lens joined, thickened and edited on its record; a claim as a block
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
The design steps on the record, on made-up lenses
===============================================================================
Join keeps every part's surfaces and puts the image at the paraxial focus;
thicken holds the thin lens's focal length and meets its edges; the record's
edits (remove, move the stop, a conic) change only what they name; a chain of
surface rules gives each surface its rule's zero sums and the focal length
asked. The claim block reports a failing claim as failing.
===============================================================================
"""
from __future__ import annotations

import math

import pytest

from ray_tracing_shapely.blocks.registry import run_block
from ray_tracing_shapely.blocks.types import LENS_PART, BlockTypeError
from ray_tracing_shapely.optical_elements.imaging.bricks import brick, first_order, lens_terms
from ray_tracing_shapely.optical_elements.imaging.prescription import LensPrescription, Medium, PrescriptionSurface
from ray_tracing_shapely.optical_elements.imaging.steps import (
    StepError, chain, glasses, join, move_stop, numbers, refocus, remove_element, semi_diameters, set_conic, thicken,
)

CROWN = {"n": 1.6, "v": 58.0}
FLINT = {"n": 1.65, "v": 33.0}
SYSTEM = {"epd": 10.0, "field_angles_deg": (0.0, 3.0, 5.0), "wavelengths_um": (0.48, 0.55, 0.65)}


def _triplet() -> LensPrescription:
    b = brick("cooke_triplet", focal_length=80.0, glasses=[CROWN, FLINT, CROWN], petzval=-0.3)
    return b.lens


def test_join_keeps_each_part_and_focuses_the_image():
    a = brick("achromat", focal_length=150.0, crown=CROWN, flint=FLINT)
    b = brick("thin_lens", focal_length=-250.0, medium={"n": 1.55, "v": 50.0})
    lens = join([a, b], [12.0], **SYSTEM)
    assert len(lens.surfaces) == 5 and lens.stop == 1
    assert [s.radius for s in lens.surfaces] == [s.radius for s in a.surfaces + b.surfaces]
    assert lens.surfaces[2].thickness == 12.0
    fo = numbers(lens)
    # a thin pair: 1/f = 1/f1 + 1/f2 - d/(f1 f2)
    assert fo["focal_length"] == pytest.approx(1.0 / (1 / 150.0 - 1 / 250.0 + 12.0 / (150.0 * 250.0)), rel=1e-9)
    assert lens.surfaces[-1].thickness == pytest.approx(fo["back_focal_distance"], rel=1e-12)
    assert numbers(refocus(lens))["back_focal_distance"] == pytest.approx(fo["back_focal_distance"], rel=1e-12)


def test_join_refuses_spaces_that_do_not_match_and_a_stop_off_the_lens():
    a = brick("thin_lens", focal_length=100.0, medium=CROWN)
    with pytest.raises(StepError):
        join([a, a], [], **SYSTEM)
    with pytest.raises((StepError, ValueError)):
        join([a, a], [5.0], stop=9, **SYSTEM)


def test_a_part_may_be_a_brick_or_a_record_and_the_wire_type_takes_both():
    a = brick("thin_lens", focal_length=100.0, medium=CROWN)
    rec = join([a], [], **SYSTEM)
    assert len(join([rec, a], [4.0], **SYSTEM).surfaces) == 4
    assert LENS_PART.parse(a.to_dict()).kind == "thin_lens"
    assert isinstance(LENS_PART.parse(rec.to_dict()), LensPrescription)
    with pytest.raises(BlockTypeError):
        LENS_PART.parse({"format": "something else"})


def test_thicken_holds_the_focal_length_and_meets_each_edge():
    thin = _triplet()
    f0 = numbers(thin)["focal_length"]
    out = thicken(thin, min_center=2.0, min_edge=1.0, min_air=0.2)
    assert numbers(out)["focal_length"] == pytest.approx(f0, rel=1e-9)
    h = semi_diameters(thin)
    s = out.surfaces
    for i in range(len(s) - 1):
        hh = min(h[i], h[i + 1])

        def sag(c, y):
            return c * y * y / (1 + math.sqrt(1 - (c * y) ** 2))
        edge = s[i].thickness - sag(s[i].curvature, hh) + sag(s[i + 1].curvature, hh)
        assert s[i].thickness >= (2.0 if s[i].medium else 0.2) - 1e-12
        assert edge >= (1.0 if s[i].medium else 0.2) - 1e-9
    assert s[-1].thickness == pytest.approx(numbers(out)["back_focal_distance"], rel=1e-12)


def test_thicken_refuses_a_mirror():
    m = LensPrescription(surfaces=(PrescriptionSurface(radius=-200.0, thickness=-100.0, mirror=True),), stop=1,
                         aperture=("epd", 20.0), wavelengths_um=(0.55,), primary_um=0.55, field_angles_deg=(0.0,))
    with pytest.raises(StepError):
        thicken(m)


def test_the_record_edits_change_only_what_they_name():
    a, b, c = (brick("thin_lens", focal_length=f, medium=CROWN) for f in (120.0, -200.0, 150.0))
    lens = join([a, b, c], [6.0, 8.0], stop=3, **SYSTEM)
    assert glasses(lens) == [0, 2, 4]
    out = remove_element(lens, 3, )
    assert len(out.surfaces) == 4 and out.stop == 3
    assert numbers(out)["focal_length"] == pytest.approx(first_order(list(out.surfaces))["focal_length"])
    gone = remove_element(lens, 1)
    assert gone.stop == 1 and len(gone.surfaces) == 4
    assert gone.surfaces[-1].thickness == pytest.approx(numbers(gone)["back_focal_distance"], rel=1e-12)
    with pytest.raises(StepError):
        remove_element(lens, 2)            # the stop is on it
    with pytest.raises(StepError):
        remove_element(lens, 4)
    moved = move_stop(lens, 5)
    assert moved.stop == 5 and moved.surfaces == lens.surfaces
    k = set_conic(lens, 1, -1.0)
    assert k.surfaces[0].conic == -1.0 and k.surfaces[0].radius == lens.surfaces[0].radius
    assert numbers(k)["focal_length"] == numbers(lens)["focal_length"]
    flat = join([brick("thin_lens", focal_length=100.0, medium=CROWN, shape="front_plane")], [], **SYSTEM)
    with pytest.raises(StepError):
        set_conic(flat, 1, -1.0)


def test_a_cemented_element_is_not_removed():
    a = brick("achromat", focal_length=150.0, crown=CROWN, flint=FLINT)
    b = brick("thin_lens", focal_length=200.0, medium=CROWN)
    lens = join([b, a], [5.0], **SYSTEM)
    with pytest.raises(StepError):
        remove_element(lens, 2)


def test_a_model_glass_needs_no_index_and_a_catalogue_glass_does():
    s = (PrescriptionSurface(radius=50.0, thickness=4.0, medium=Medium(glass="G", catalogue="cat")),
         PrescriptionSurface(radius=-50.0, thickness=40.0))
    lens = LensPrescription(surfaces=s, stop=1, aperture=("epd", 10.0), wavelengths_um=(0.55,), primary_um=0.55,
                            field_angles_deg=(0.0,))
    with pytest.raises(StepError):
        numbers(lens)
    assert numbers(lens, lambda m: 1.5)["focal_length"] == pytest.approx(
        1.0 / (0.5 * (2 / 50.0) - 0.5 ** 2 * 4.0 / (1.5 * 2500.0)), rel=1e-12)


def test_check_against_reports_a_claim_and_its_failure():
    ok = run_block("check_against", {"claim": "f", "value": 100.0 + 1e-8, "reference": 100.0, "tolerance": 1e-9,
                                     "relative": True})["checked"]
    assert ok["passed"] and ok["difference"] == pytest.approx(1e-8)
    bad = run_block("check_against", {"claim": "f", "value": 101.0, "reference": 100.0, "tolerance": 0.5})["checked"]
    assert not bad["passed"]
    with pytest.raises(BlockTypeError):
        run_block("check_against", {"claim": "f", "value": 1.0, "reference": 1.0, "tolerance": -1.0})


def _chain(rules, **kw):
    args = {"epd": 10.0, "field_angle_deg": 8.0, "stop_space": 4.0, "focal_length": 60.0,
            "wavelengths_um": (0.55,)}
    args.update(kw)
    return chain(rules, **args)


def test_a_chain_gives_each_surface_its_rule_and_the_focal_length_asked():
    rules = [{"rule": 40.0, "medium": CROWN, "thickness": 3.0}, {"rule": "M", "thickness": 6.0},
             {"rule": "A", "medium": FLINT, "thickness": 3.0}, {"rule": "C", "thickness": 0.0}]
    lens, scale = _chain(rules)
    assert lens.stop == 1 and math.isinf(lens.surfaces[0].radius)
    assert numbers(lens)["focal_length"] == pytest.approx(60.0, rel=1e-12)
    assert lens.surfaces[1].thickness == pytest.approx(3.0 * scale, rel=1e-12)
    terms = lens_terms(lens)
    big = max(abs(v) for t in terms for v in t.as_tuple())
    zero = {"M": ("S_I", "S_II"), "C": ("S_II", "S_III", "S_V"), "A": ("S_I", "S_II", "S_III")}
    for t, rule in zip(terms[2:], ("M", "A", "C")):
        for name in zero[rule]:
            assert abs(getattr(t, name)) < 1e-12 * big, (rule, name)


def test_a_chain_refuses_a_rule_it_cannot_make():
    with pytest.raises(StepError, match="chief ray crosses"):
        _chain([{"rule": "C", "medium": CROWN, "thickness": 2.0}, {"rule": 30.0}], stop_space=0.0)
    with pytest.raises(StepError, match="changes the index"):
        _chain([{"rule": 30.0, "thickness": 2.0}, {"rule": "A"}])
    with pytest.raises(StepError, match="one of C"):
        _chain([{"rule": "Q", "medium": CROWN}])
    with pytest.raises(StepError, match="sign"):
        _chain([{"rule": 30.0, "medium": CROWN, "thickness": 2.0}, {"rule": "flat"}], focal_length=-60.0)
