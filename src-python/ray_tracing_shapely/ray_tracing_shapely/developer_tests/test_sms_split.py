"""
Python-specific module: test a lens cut in two across an air gap, the gap's faces re-solved (C-SMS-09, C-MFG-03)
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

What is checked, on cases whose answer is known (a real lens split, traced and costed, is the split
assembly notebook's):
- A flat slab between two point sources and two point targets, cut at its middle: every ray of the gap's
  chain, from a source through the slab's top face, across the gap and through its bottom face to its
  target, has the optical path the chain was solved for, and obeys Snell's law at both new faces, to
  rounding; symmetric fronts give a symmetric gap (S_B = S_A, N1 and N2 their own mirror images); in a
  narrow slab the chain ends inside it.
- The parts are built as glasses; a seed outside the lens, a gap that is not positive, are refused.
- The module's cost: a 10 x 10 block against its two 10 x 4.5 halves, each row the cost functions' own
  numbers, the module the parts and the assembly at the operator's rate.
"""

import json

import pytest

from ray_tracing_shapely.analysis.thinning import ThinningError, split_assembly_cost
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.generators import Extrude
from ray_tracing_shapely.optical_elements.prisms.base_prism import BasePrism
from ray_tracing_shapely.optical_elements.prisms.sms_adjust import AdjustedChain, Front
from ray_tracing_shapely.optical_elements.prisms.sms_chain import SMSPoint
from ray_tracing_shapely.optical_elements.prisms.sms_split import SplitError, split_lens

SLAB = AdjustedChain(0.0, 0.0, 0.0, 0.0, (SMSPoint((2.0, 1.0), (0.0, 1.0)), SMSPoint((-2.0, 1.0), (0.0, 1.0))),
                     (SMSPoint((2.0, -1.0), (0.0, -1.0)), SMSPoint((-2.0, -1.0), (0.0, -1.0))))
FRONTS = (Front.point((-0.5, 4.0)), Front.point((0.5, 4.0)), Front.point((-0.5, -4.0)), Front.point((0.5, -4.0)))


@pytest.fixture(scope="module")
def split():
    return split_lens(SLAB, FRONTS, 1.5, seed=(0.0, 0.0), gap=0.2, steps=3, tol=1e-6)


def test_the_new_faces_keep_every_rays_optical_path(split):
    assert len(split.links) == 12 and {k.front for k in split.links} == {"w2-R1", "w1-R2"}
    assert split.residuals["path"] < 1e-12 and split.residuals["snell"] < 1e-12
    assert all(k.S in (split.gap.S_A, split.gap.S_B) for k in split.links)


@pytest.mark.validation
def test_symmetric_fronts_give_a_symmetric_gap(split):
    g = split.gap
    assert g.S_B == pytest.approx(g.S_A, abs=1e-5)
    for face in (g.top, g.bottom):
        for a, b in zip(face, face[::-1]):
            assert a.p[0] == pytest.approx(-b.p[0], abs=1e-4) and a.p[1] == pytest.approx(b.p[1], abs=1e-4)
    assert g.top[len(g.top) // 2].p == (0.0, 0.0)
    assert all(-0.25 < q.p[1] < -0.15 for q in g.bottom)                # the gap is about 0.2 across
    json.dumps(split.as_dict())


@pytest.mark.validation
def test_the_new_faces_end_inside_the_lens():
    # in a slab 4 wide the chain's eight steps reach |x| = 0.555; in one 0.6 wide it ends inside it
    narrow = AdjustedChain(0.0, 0.0, 0.0, 0.0, (SMSPoint((0.3, 1.0), (0.0, 1.0)), SMSPoint((-0.3, 1.0), (0.0, 1.0))),
                           (SMSPoint((0.3, -1.0), (0.0, -1.0)), SMSPoint((-0.3, -1.0), (0.0, -1.0))))
    s = split_lens(narrow, FRONTS, 1.5, seed=(0.0, 0.0), gap=0.2, steps=8, tol=1e-6)
    assert len(s.gap.top) == 9 and len(s.gap.bottom) == 10
    assert all(abs(q.p[0]) < 0.3 for q in s.gap.top + s.gap.bottom)
    assert s.residuals["path"] < 1e-12


def test_the_parts_are_glasses(split):
    up, low = split.glasses(Scene())
    assert (up.name, low.name) == ("upper", "lower")
    assert split.upper.top == SLAB.top and split.lower.bottom == SLAB.bottom
    assert split.upper.bottom == split.gap.top and split.lower.top == split.gap.bottom


def test_refusals():
    with pytest.raises(SplitError, match="positive"):
        split_lens(SLAB, FRONTS, 1.5, seed=(0.0, 0.0), gap=0.0)
    with pytest.raises(SplitError, match="not inside"):
        split_lens(SLAB, FRONTS, 1.5, seed=(0.0, 3.0), gap=0.2)


# --- the module's cost ------------------------------------------------------------------------------

def _block(y0, y1, name):
    g = BasePrism.from_vertices(Scene(), [(0, y0), (10, y0), (10, y1), (0, y1)], n=1.5)
    g.name = name
    return g


def test_the_module_cost_against_one_part():
    scale = mfg.PhysicalScale.from_lengths("width", "10 mm", 10.0)
    gen = Extrude(10.0)
    one = _block(-5, 5, "block")
    parts = [_block(0.5, 5, "top"), _block(-5, -0.5, "bottom")]
    c = split_assembly_cost(one, parts, scale, material="PMMA", assembly_s=20.0, generator=gen)
    assert c.one.wall_mm == pytest.approx(10.0, rel=1e-5) and [p.wall_mm for p in c.parts] == pytest.approx([4.5, 4.5], rel=1e-5)
    assert sum(p.mass_g for p in c.parts) == pytest.approx(0.9 * c.one.mass_g)
    assert c.one.coatings == 1 and [p.coatings for p in c.parts] == [2, 2]
    mat = mfg.material("PMMA")
    for r in [c.one] + list(c.parts):                                    # each row is the cost functions' own
        cyc = mfg.cycle_estimate(r.wall_mm, mat).cycle
        assert r.cycle_s == pytest.approx((cyc.low, cyc.high))
        inputs = mfg.cost_inputs(coatings=mfg.Override(r.coatings, "1", "test"))
        assert r.cost_eur[0] == pytest.approx(mfg.part_cost(cyc.low, r.mass_g, mfg.material_price(mat), inputs).total)
    assert c.assembly_eur == pytest.approx(20.0 / 3600.0 * 10.0)
    assert c.module_eur == pytest.approx(tuple(sum(p.cost_eur[e] for p in c.parts) + c.assembly_eur for e in (0, 1)))
    assert c.change == pytest.approx(tuple(m / o - 1 for m, o in zip(c.module_eur, c.one.cost_eur)))
    json.dumps(c.as_dict())
    assert "in 2 parts" in c.describe()
    with pytest.raises(ThinningError, match="no parts"):
        split_assembly_cost(one, [], scale, material="PMMA", assembly_s=0.0, generator=gen)
    with pytest.raises(ThinningError, match="not negative"):
        split_assembly_cost(one, parts, scale, material="PMMA", assembly_s=-1.0, generator=gen)
