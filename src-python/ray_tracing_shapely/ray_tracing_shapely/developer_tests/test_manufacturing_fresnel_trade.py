"""
Python-specific module: test Mäkinen's Fresnel trade (C-MFG-15)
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

What is checked (the trade itself, Mäkinen's trend traced, is notebook B's):
- The module's €/W formula gives Mäkinen's Fig. 8.16 from his moulding costs and transmissions.
- Each design's row is consistent: its thickness is the base and the deepest groove, its €/W the formula
  of its own cost and transmission, a square lens 4/π the round one's mass; the refusals.
"""

import json
import math

import pytest

from ray_tracing_shapely.analysis.fresnel_trade import (MAKINEN_FIG_8_16, FresnelTradeError, fresnel_lens_scene,
                                                        fresnel_trade, module_eur_per_w)
from ray_tracing_shapely.optical_elements import manufacturing as mfg


@pytest.mark.validation
def test_the_module_formula_gives_makinens_figure():
    for rings, cost, t, eur_w in MAKINEN_FIG_8_16:
        assert module_eur_per_w(cost, t, 0.05 * 0.05) == pytest.approx(eur_w, rel=0.01), rings
    with pytest.raises(FresnelTradeError, match="positive"):
        module_eur_per_w(0.1, 0.0, 0.0025)


@pytest.fixture(scope="module")
def pair():
    kw = dict(focal_distance=50.0, cell_mm=1.0, density=1.0)
    return fresnel_trade([3, 2], **kw), fresnel_trade([2], square=False, **kw)


def test_each_row_is_consistent(pair):
    trade, round_ = pair
    assert [r.zones for r in trade.rows] == [2, 3]                       # sorted
    for r in trade.rows:
        _, lens = fresnel_lens_scene(r.zones, focal_distance=50.0, n=mfg.material("PMMA").n_d)
        assert r.thickness_mm == pytest.approx(2.0 + lens.design["depth"])
        assert r.cycle_s[0] <= r.cycle_s[1] and r.moulding_eur[0] <= r.moulding_eur[1]
        assert 0.0 < r.transmission < 1.0
        assert r.eur_per_w == pytest.approx(tuple(module_eur_per_w(c, r.transmission, 0.05 * 0.05)
                                                  for c in r.moulding_eur))
    assert trade.rows[0].mass_g == pytest.approx(round_.rows[0].mass_g * 4 / math.pi)
    assert trade.best in (0, 1) and not trade.interior                   # two rows have no interior
    json.dumps(trade.as_dict())
    assert "lowest €/W" in trade.describe()


def test_refusals():
    with pytest.raises(FresnelTradeError, match="at least 2"):
        fresnel_trade([1, 3], focal_distance=50.0, cell_mm=1.0)
    with pytest.raises(FresnelTradeError, match="cell"):
        fresnel_trade([3], focal_distance=50.0, cell_mm=0.0)
