"""
Python-specific module: test making a moulded part thinner (C-MFG-03)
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

What is checked, on cases whose answer is known (the capability, on real designs, is notebook B's):
- A 10 x 10 slab crossed by a 2-wide collimated beam: its dead glass is the two strips outside the beam
  grown by the margin (35.5 each), their volume shares by Pappus, the faces they touch, no stray light.
- Cut away, the strip left is labelled IN, OUT and CUT; the light on the target is unchanged exactly
  (`C-MFG-03`); the cooling wall falls to the strip's. A region whose cut splits the part is kept, a
  region inside the glass is refused, a curved face keeps its skin.
- Constrain, then relax: the slab's height swept behind blockers, the best within the wall and the best of
  all, and a design that is not a part skipped.
- Layers: the walls are the strips', the seams on a mirror face flagged.
"""

import json

import pytest

from ray_tracing_shapely.analysis.thinning import (DeadRegion, ThinningError, cut_profile, dead_glass,
                                                   design_sweep, remove_dead_glass, split_report)
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.blocker.blocker import Blocker
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.lenses import SingletLens
from ray_tracing_shapely.optical_elements.manufacturing.perturb import profile_of
from ray_tracing_shapely.optical_elements.prisms.base_prism import BasePrism

TARGET = [[50, 5], [50, -5]]
SCALE = mfg.PhysicalScale.from_lengths("width", "10 mm", 10.0)
LABELS = (("BOT", "blocker", None), ("OUT", "exit", "refract"), ("TOP", "wall", "reflect"),
          ("IN", "entrance", "refract"))


def _slab(scene, h=10.0, w=10.0, corners=None):
    """A w x h slab, its faces labelled (TOP a mirror)."""
    g = BasePrism.from_vertices(Scene(), corners or [(0, -h / 2), (w, -h / 2), (w, h / 2), (0, h / 2)], n=1.5)
    p = profile_of(g)
    for sp, (label, role, mechanism) in zip(p["spans"], LABELS):
        sp.update(short_label=label, long_label=label, role=role, mechanism=mechanism)
    g = BasePrism.from_profile(scene, p, n=1.5)
    g.name = "slab"
    return g


def _beam(s, lo, hi):
    s.add_object(Beam(s, {"p1": {"x": -5.0, "y": lo}, "p2": {"x": -5.0, "y": hi}}))


def _scene(beams=((-1.0, 1.0),)):
    s = Scene()
    s.add_object(_slab(s))
    for lo, hi in beams:
        _beam(s, lo, hi)
    s.ray_density = 10.0
    return s


@pytest.fixture(scope="module")
def dead():
    return dead_glass(_scene(), "slab", TARGET, margin=0.5, axis=((0, 0), (1, 0)))


# --- dead glass -------------------------------------------------------------------------------------

def test_the_dead_glass_is_outside_the_beam(dead):
    # rays at |y| <= 0.95 (density 10), grown by 0.5: |y| <= 1.45 is used, 5 - 1.45 = 3.55 left each side
    assert [r.area for r in dead.regions] == pytest.approx([35.5, 35.5])
    assert dead.share == pytest.approx(0.71)
    pappus = 35.5 * (1.45 + 3.55 / 2) / (2 * 50 * 2.5)                       # over the whole section's
    assert [r.volume_share for r in dead.regions] == pytest.approx([pappus, pappus])
    assert {frozenset(r.touches) for r in dead.regions} == {frozenset({"IN", "OUT", "TOP"}),
                                                            frozenset({"IN", "OUT", "BOT"})}
    assert all(r.stray == 0.0 for r in dead.regions)
    json.dumps(dead.as_dict())
    assert "dead glass 71.0%" in dead.describe()


def test_dead_glass_refusals():
    with pytest.raises(ThinningError, match="margin"):
        dead_glass(_scene(), "slab", TARGET, margin=0)
    with pytest.raises(ThinningError, match="no glass"):
        dead_glass(_scene(), "nothing", TARGET, margin=0.5)
    with pytest.raises(ThinningError, match="no light"):
        dead_glass(_scene(), "slab", [[50, 100], [50, 90]], margin=0.5)


# --- removing it (C-MFG-03) -------------------------------------------------------------------------

def test_the_cut_leaves_the_strip_and_the_light(dead):
    r = remove_dead_glass(_scene(), "slab", dead, scale=SCALE)
    assert r.cut == (0, 1) and r.kept == ()
    assert r.removed_share == pytest.approx(0.71) and r.removed_volume_share == pytest.approx(dead.volume_share)
    assert sorted(sp["short_label"] for sp in r.profile["spans"]) == ["CUT", "CUT", "IN", "OUT"]
    ys = sorted({round(p[1], 9) for p in r.profile["points"]})
    assert ys == [-1.45, 1.45]
    assert r.power_ratio == pytest.approx(1.0, abs=1e-12) and r.shape == pytest.approx(0.0, abs=1e-12)
    assert r.invisible and r.stray == 0.0
    assert r.wall_before_mm == pytest.approx(10.0, rel=1e-5) and r.wall_after_mm == pytest.approx(2.9, rel=1e-5)
    assert r.build(Scene(), 1.5).name == "slab"
    json.dumps(r.as_dict())


def test_a_cut_that_splits_the_part_is_kept():
    d = dead_glass(_scene(((-4.0, -2.0), (2.0, 4.0))), "slab", TARGET, margin=0.5)
    middle = next(i for i, r in enumerate(d.regions) if set(r.touches) == {"IN", "OUT"})
    r = remove_dead_glass(_scene(((-4.0, -2.0), (2.0, 4.0))), "slab", d)
    assert [i for i, _ in r.kept] == [middle] and "splits 'slab' in 2 parts" in r.kept[0][1]
    assert len(r.cut) == 2
    with pytest.raises(ThinningError, match="splits"):
        cut_profile(_slab(Scene()), d.regions, skin=0.5)


def test_a_region_inside_the_glass_is_not_cut():
    inner = DeadRegion(((4.0, -1.0), (6.0, -1.0), (6.0, 1.0), (4.0, 1.0), (4.0, -1.0)), 4.0, 0.04, None,
                       (5.0, 0.0), ())
    with pytest.raises(ThinningError, match="void"):
        cut_profile(_slab(Scene()), [inner], skin=0.5)
    with pytest.raises(ThinningError, match="no dead region"):
        remove_dead_glass(_scene(), "slab", dead_glass(_scene(), "slab", TARGET, margin=0.5), regions=[])


def test_a_curved_face_keeps_its_skin():
    s = Scene()
    lens = SingletLens(s, radius_front=60.0, radius_back=-60.0, thickness=5.0, semi_diameter=10.0)
    lens.name = "lens"
    s.add_object(lens)
    s.add_object(Beam(s, {"p1": {"x": -20.0, "y": -2.0}, "p2": {"x": -20.0, "y": 2.0}}))
    s.ray_density = 10.0
    d = dead_glass(s, "lens", [[80, 20], [80, -20]], margin=0.5)
    profile, area = cut_profile(lens, d.regions, skin=0.5)
    before = profile_of(lens)
    for label in ("S1", "S2"):                                        # the curved faces, point for point
        a = next(sp for sp in before["spans"] if sp["short_label"] == label)
        b = next(sp for sp in profile["spans"] if sp["short_label"] == label)
        assert before["points"][a["index_start"]:a["index_end"]] == profile["points"][b["index_start"]:b["index_end"]]
    assert 0 < area < sum(r.area for r in d.regions)                  # the skin is not cut


# --- constrain, then relax --------------------------------------------------------------------------

def _build(h):
    """A slab h high behind blockers that pass only the light through it; "bad" is a self-crossing one."""
    s = Scene()
    if h == "bad":
        s.add_object(_slab(s, corners=[(0, -2), (10, -2), (2, 3), (10, 2)]))
        h = 4.0
    else:
        s.add_object(_slab(s, h=h))
    for y0, y1 in ((h / 2, 10.0), (-10.0, -h / 2)):
        s.add_object(Blocker(s, {"p1": {"x": -1.0, "y": y0}, "p2": {"x": -1.0, "y": y1}}))
    _beam(s, -2.0, 2.0)
    s.ray_density = 10.0
    return s


def test_constrain_then_relax():
    sw = design_sweep(_build, [2.0, 3.0, 5.0, "bad"], element="slab", receiver=TARGET, scale=SCALE,
                      max_cooling_wall=4.0, material="PMMA")
    assert [r.value for r in sw.rows] == [2.0, 3.0, 5.0]
    assert [r.wall_mm for r in sw.rows] == pytest.approx([2.0, 3.0, 5.0], rel=1e-5)
    assert [r.within for r in sw.rows] == [True, True, False]
    assert sw.constrained == 1 and sw.relaxed == 2
    assert sw.gain == pytest.approx(40 / 30 - 1, rel=1e-9)               # 30 of the 40 rays pass, then all
    assert sw.skipped[0][0] == "bad" and "not a valid polygon" in sw.skipped[0][1]
    assert sw.rows[2].cycle_s[0] > sw.rows[1].cycle_s[1] - 1e-9
    json.dumps(sw.as_dict())
    assert "relaxing it buys" in sw.describe() and "not a part" in sw.describe()
    with pytest.raises(ThinningError, match="positive"):
        design_sweep(_build, [2.0], element="slab", receiver=TARGET, scale=SCALE, max_cooling_wall=0)
    with pytest.raises(ThinningError, match="no glass"):
        design_sweep(_build, [2.0], element="x", receiver=TARGET, scale=SCALE)
    with pytest.raises(ThinningError, match="at least one"):
        design_sweep(_build, [], element="slab", receiver=TARGET, scale=SCALE)


# --- layers -----------------------------------------------------------------------------------------

def test_layers_and_their_seams():
    rep = split_report(_slab(Scene()), SCALE, direction=(1, 0), material="PMMA")
    assert rep.walls_mm == pytest.approx((1.25, 7.5, 1.25), rel=1e-5) and rep.single_wall_mm == pytest.approx(10.0)
    assert [at for at, _ in rep.interfaces] == pytest.approx([0.125, 0.875])
    assert [s.face for s in rep.flagged] == ["TOP", "TOP"] and all(s.mechanism == "reflect" for s in rep.flagged)
    assert rep.cooling_s["longest_layer"][1] < rep.cooling_s["single"][0]
    json.dumps(rep.as_dict())
    assert "FLAGGED" in rep.describe()
    along_y = split_report(_slab(Scene()), SCALE, direction=(0, 1), fractions=(0.5, 0.5))
    assert [s.face for _, seams in along_y.interfaces for s in seams] == ["IN", "OUT"] and not along_y.flagged
    with pytest.raises(ThinningError, match="sum to 1"):
        split_report(_slab(Scene()), SCALE, fractions=(0.5, 0.6))
    with pytest.raises(ThinningError, match="no length"):
        split_report(_slab(Scene()), SCALE, direction=(0, 0))
