"""
Python-specific module: test manufacturing lens rules -- the moulding guidelines of a lens element as rules: functional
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
manufacturing.rules (LENS_RULES), manufacturing.materials (with_index)
===============================================================================
A lens element's guidelines run where its thickness profile is measured and not elsewhere; named, they say what
they need; a moulder's override changes them; a family's material takes a grade's index with its source.
"""
from types import SimpleNamespace

import pytest

from ray_tracing_shapely.optical_elements.manufacturing.materials import TABLE_4_1_SOURCE, material
from ray_tracing_shapely.optical_elements.manufacturing.rules import LENS_RULES, RULES, Measures, dfm_check
from ray_tracing_shapely.optical_elements.manufacturing.sourced import ManufacturingError, Override

LENS_IDS = [r.id for r in LENS_RULES]


def _profile(centre, edge, thickest=None, thinnest=None):
    return SimpleNamespace(centre=centre, edge=edge, thickest=thickest or max(centre, edge),
                           thinnest=thinnest or min(centre, edge), height=1.0,
                           shape="positive" if centre >= edge else "negative")


def test_lens_rules_run_on_a_lens_element_and_not_on_another_part():
    part = dfm_check(Measures("numbers", "a part", wall_ratio=2.0))
    assert not set(LENS_IDS) & ({r.id for r in part.rules} | set(part.not_checked))
    assert len(part.rules) == len(RULES)
    lens = dfm_check(Measures("numbers", "a lens", profile=_profile(1.0, 0.25)))
    assert [r.id for r in lens.rules][-4:] == LENS_IDS
    assert {f.rule for f in lens.findings if f.rule in LENS_IDS} == {"LENS_POSITIVE_RATIO", "LENS_POSITIVE_EDGE"}
    named = dfm_check(Measures("numbers", "named, no profile"), rules=LENS_IDS)
    assert set(named.not_checked) == set(LENS_IDS) and "thickness_profile" in named.not_checked[LENS_IDS[0]]


def test_a_negative_lens_by_its_rules_and_a_moulders_override():
    m = Measures("numbers", "a negative lens", profile=_profile(0.25, 0.8))
    assert {f.rule for f in dfm_check(m, rules=LENS_IDS).findings} == {"LENS_NEGATIVE_RATIO", "LENS_NEGATIVE_CENTRE"}
    eased = dfm_check(m, rules=LENS_IDS, thresholds={"LENS_NEGATIVE_RATIO": Override(4.0, "1", "a quote"),
                                                     "LENS_NEGATIVE_CENTRE": Override(0.2, "mm", "a quote")})
    assert not eased.findings and all(r.threshold.mark == "override" for r in eased.rules if r.id.startswith(
        "LENS_NEGATIVE"))
    f = dfm_check(m, rules=["LENS_NEGATIVE_CENTRE"]).findings[0]
    assert f.mark == "cited" and "17.3" in f.source


def test_a_family_takes_a_grades_index_with_its_source():
    cop = material("COP")
    grade = cop.with_index("531.560", "a vendor's sheet", name="a COP grade")
    assert grade.key == "COP" and grade.n_d == pytest.approx(1.531) and grade.V_d == pytest.approx(56.0)
    assert grade.constant("n_d").source == "a vendor's sheet" and cop.constant("n_d").source == TABLE_4_1_SOURCE
    assert grade.constant("water_absorption").source == TABLE_4_1_SOURCE
    assert grade.cell("Glass code") == cop.glass_code  # the table's own cell is kept
    with pytest.raises(ManufacturingError):
        cop.with_index("53.56", "a typo")
