"""
Python-specific module: test the periodic pair of lenslet plates -- cells for a beam at infinity, and plate 2 shifted to steer it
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
The periodic pair (`kohler_plates.periodic_plates`, `kohler_view.steering_sweep`,
`C-KOH-07`)
===============================================================================
- built: every cell the same, U1 = U2 = U3; the gap and the thickness each
  from the other; a lenticulation refracts a level front onto its partner's
  middle; as the gap closes, the one-piece array;
- refused: what cannot be matched, or leaves no range;
- each plate labelled, symmetric and a recipe, and it knows its own cells
  when moved;
- traced: the shift's tilt, no crosstalk inside the range, the paraxial line
  past it, and a matched beam losing light at once.

Cells of pitch 1 taking 10 degrees, lit by a beam of 4: c = 0.397, the clean
shift 0.302, the clean tilt 6.0 degrees.
===============================================================================
"""

import json
import math

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.glass_geometry import glass_to_polygon
from ray_tracing_shapely.analysis.kohler_view import steering_sweep
from ray_tracing_shapely.builder import SceneEditor, agentic, kohler_tools
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.placement import Placement, place
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerError, PeriodicKohlerLens
from ray_tracing_shapely.optical_elements.prisms.kohler_plates import (LayeredPath, PeriodicKohlerPlate,
                                                                       periodic_plates)
from ray_tracing_shapely.optical_elements.prisms.nonimaging_geometry import rfr
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

ALPHA, BETA, PITCH, N = 10.0, 4.0, 1.0, 1.5


def _pair(scene=None, count=3, **kw):
    kw = {"gap": 0.5, "partial_reflect": False} | kw
    if kw.get("thickness") is not None:
        kw.pop("gap")
    return periodic_plates(scene or Scene(), ALPHA, BETA, (0.0, 0.0), PITCH, count, 0.005, **kw)


@pytest.mark.validation
def test_c_koh_07_every_cell_is_the_same_and_holds_its_light():
    a, b = _pair()
    layers = LayeredPath(N, *a.faces)
    yq = a.q0[1]
    first = a.march.channels[0]
    for k, c in enumerate(a.march.channels):
        assert c.p1 == (k * PITCH, 0.0) and c.q2 == ((k + 1) * PITCH, yq)
        assert c.u1 == pytest.approx(2 * PITCH * math.sin(math.radians(ALPHA)), rel=1e-12)
        assert c.u2 == pytest.approx(c.u1, rel=1e-12) and c.u3 == c.u1
        for q, q0 in zip((*c.top, *c.bottom), (*first.top, *first.bottom)):
            assert q.p == pytest.approx((q0.p[0] + k * PITCH, q0.p[1]), abs=1e-12)
    mid_p, mid_q = (0.5 * PITCH, 0.0), (0.5 * PITCH, yq)
    for q in first.top:                            # light straight down, refracted to the partner's middle
        assert rfr((0.0, 1.0), (-q.n[0], -q.n[1]) if q.n[1] > 0 else q.n, 1.0, N) == pytest.approx(layers.direction(q.p, mid_q), abs=1e-12)
    for q in first.bottom:                         # light from the entrance cell's middle leaves straight down
        d = layers.direction(mid_p, q.p)
        assert rfr((-d[0], -d[1]), (-q.n[0], -q.n[1]) if q.n[1] > 0 else q.n, N, 1.0) == pytest.approx((0.0, -1.0),
                                                                                                        abs=1e-12)
    c = math.tan(math.radians(BETA)) / math.tan(math.radians(ALPHA))
    assert a.fill == pytest.approx(c) and a.clean_shift == pytest.approx(0.5 * (1 - c) * PITCH)
    assert math.tan(math.radians(a.clean_tilt_deg)) == pytest.approx(
        math.tan(math.radians(ALPHA)) - math.tan(math.radians(BETA)), rel=0.03)
    assert a.clean_turn_deg == pytest.approx(math.degrees((1 - c) * PITCH / (2 * 3 * PITCH)))


def test_c_koh_07_the_gap_and_the_thickness_each_give_the_other_and_no_gap_is_the_one_piece_array():
    a, _ = _pair(count=1)
    again, _ = _pair(count=1, thickness=a.thickness)
    assert again.gap == pytest.approx(0.5, abs=1e-12)
    s = math.sin(math.radians(ALPHA)) / N
    closed, _ = _pair(count=2, gap=1e-9)
    assert 2 * closed.thickness == pytest.approx(PITCH * (1 - s * s) / (2 * s), rel=1e-6)
    lens = PeriodicKohlerLens.for_beam(Scene(), ALPHA, (0.0, 0.0), PITCH, 2, 0.005, N)     # its ends 10^4 away
    for p, q in zip(lens.march.channels[1].top, closed.march.channels[1].top):
        assert math.dist(p.p, q.p) < 1e-4


@pytest.mark.parametrize("change, says", [
    ({"beam_half_angle_deg": ALPHA}, "no range"), ({"half_angle_deg": 95.0}, "below 90"),
    ({"pitch": 0.0}, "pitch"), ({"count": 0}, "whole number"), ({"blend_width": 0.0}, "blend_width"),
    ({"gap": None}, "one of them"), ({"thickness": 1.0}, "one of them"), ({"gap": 3.0}, "too wide"),
    ({"gap": -1.0}, "above 0"), ({"gap": None, "thickness": 3.0}, "leave no gap"), ({"which": "middle"}, "which is"),
    ({"blend_width": 2.5}, "too wide"),
])
def test_c_koh_07_what_cannot_be_a_pair_is_refused(change, says):
    args = {"half_angle_deg": ALPHA, "beam_half_angle_deg": BETA, "p0": (0.0, 0.0), "pitch": PITCH, "count": 1,
            "blend_width": 0.005, "gap": 0.5} | change
    with pytest.raises(KohlerError, match=says):
        PeriodicKohlerPlate(Scene(), **args)


def test_c_koh_07_each_plate_is_a_labelled_symmetric_recipe_that_knows_its_cells_where_it_is():
    scene = Scene()
    for p in _pair(scene, count=2):
        scene.add_object(p)
    back = sf.scene_from_dict(sf.scene_to_dict(scene))
    for p, q, lent in zip(scene.objs, back.objs, ("KT", "KB")):
        assert p.path == q.path and glass_to_polygon(p).is_valid and json.dumps(p.report())
        assert {p._functional_labels[i][0] for i in range(4)} == {lent, "FLAT", "RIM"}
        assert sym.report_of(p).all_hold
    b = scene.objs[1]
    y = b.q0[1]
    assert [b.channel_of((x, y)) for x in (-1.5, -0.5, 0.5, 1.5)] == [-2, -1, 1, 2]
    place(b, Placement.moved(0.7, 0.0))
    assert [b.channel_of((x + 0.7, y)) for x in (-1.5, -0.5, 0.5, 1.5)] == [-2, -1, 1, 2]
    assert b.channel_of((0.5, y)) == -1


@pytest.fixture(scope="module")
def pair():
    return _pair()


@pytest.mark.validation
def test_c_koh_07_the_shift_tilts_the_beam_and_inside_the_range_no_light_crosses(pair):
    d = 0.95 * pair[0].clean_shift
    sweep = steering_sweep(*pair, (0.0, d, -d), rays=250)
    zero, right, left = sweep.rows
    assert abs(zero.tilt_deg) < 0.1 and right.tilt_deg == pytest.approx(-left.tilt_deg, abs=0.3)
    # arctan(d / f) is paraxial: at cells of 10 degrees the traced tilt is 3 to 5 % above it
    assert 1.0 < 0.5 * (right.tilt_deg - left.tilt_deg) / right.tilt_predicted_deg < 1.06
    for r in sweep.rows:
        assert r.crosstalk <= 0.01 and r.lost < 1e-12 and r.crosstalk_predicted == 0.0
        assert sum(r.profile) == pytest.approx(1.0)
    assert zero.width_deg == pytest.approx(2 * ALPHA, rel=0.06)     # the cells' angle, not the beam's
    assert json.dumps(sweep.as_dict())
    assert steering_sweep(*pair, (d,), rays=250).rows[0] == right   # the same rays every time


@pytest.mark.validation
def test_c_koh_07_past_the_range_the_crosstalk_is_the_paraxial_line_and_a_matched_beam_crosses_at_once(pair):
    past = steering_sweep(*pair, (0.4,), rays=250).rows[0]
    assert past.crosstalk_predicted == pytest.approx(0.248, abs=1e-3)
    assert past.crosstalk == pytest.approx(past.crosstalk_predicted, abs=0.03)
    matched = steering_sweep(*pair, (0.1,), beam_half_angle_deg=ALPHA, rays=250).rows[0]
    assert matched.crosstalk_predicted == pytest.approx(0.1) and matched.crosstalk == pytest.approx(0.1, abs=0.03)


def test_c_koh_07_a_coarse_sweep_has_its_rows_and_repeats(pair):
    """The form of a sweep on 20 rays a shift: one row a shift, profiles of the entering light, the same rays
    every time (the numbers are the validation tests')."""
    sweep = steering_sweep(*pair, (0.0, 0.1), rays=20, bins=10)
    assert [r.shift for r in sweep.rows] == [0.0, 0.1] and len(sweep.edges_deg) == 11
    for r in sweep.rows:
        assert len(r.profile) == 10 and r.width_deg == r.high_deg - r.low_deg
        assert r.kept + r.crosstalk + r.lost == pytest.approx(1.0, abs=1e-12)
    assert steering_sweep(*pair, (0.1,), rays=20, bins=10).rows[0] == sweep.rows[1]
    d = json.loads(json.dumps(sweep.as_dict()))
    assert d["beam_half_angle_deg"] == BETA and d["rows"][1]["width_deg"] == sweep.rows[1].width_deg


def test_c_koh_07_what_is_not_a_pair_is_not_swept(pair):
    a, b = pair
    other = _pair(gap=0.4)[1]
    for args, says in (((b, a, (0.0,)), "entrance plate"), ((a, other, (0.0,)), "one design"),
                       ((a, b, ()), "at least one shift"), ((*_pair(count=1), (0.0,)), "two cells")):
        with pytest.raises(ValueError, match=says):
            steering_sweep(*args)


def test_an_agent_reads_the_pair_s_fill_and_is_told_of_a_missing_half():
    """The exact parts of `test_an_agent_reads_the_pair_as_it_stands` (its kept share and tilt are that test's)."""
    scene = Scene()
    for p in _pair(scene, count=2):
        scene.add_object(p)
    xs = [-0.8 + 0.4 * k for k in range(5)]
    scene.add_object(RaySetSource.from_rays(scene, [(x, 1.0) for x in xs], [(0.0, -1.0)] * 5, [1.0] * 5))
    agentic.attach(SceneEditor(scene, quick_max_rays=0))
    try:
        out = kohler_tools.kohler_report("plate2", measured=True)
        assert out["status"] == "ok", out
        assert out["data"]["fill"] == pytest.approx(0.3966, abs=1e-4) and "traced" in out["data"]
        agentic._editor().scene.remove_object(agentic._editor().scene.objs[0])
        assert "other half" in kohler_tools.kohler_report("plate2", measured=True)["message"]
    finally:
        agentic.detach()


@pytest.mark.validation
def test_an_agent_reads_the_pair_as_it_stands():
    scene = Scene()
    for p in _pair(scene, count=2):
        scene.add_object(p)
    xs = [-0.8 + 0.1 * k for k in range(17)]
    scene.add_object(RaySetSource.from_rays(scene, [(x, 1.0) for x in xs], [(0.0, -1.0)] * 17, [1.0] * 17))
    agentic.attach(SceneEditor(scene, quick_max_rays=0))
    try:
        out = kohler_tools.kohler_report("plate2", measured=True)
        assert out["status"] == "ok", out
        assert out["data"]["fill"] == pytest.approx(0.3966, abs=1e-4)
        assert out["data"]["traced"]["kept"] > 0.8 and abs(out["data"]["traced"]["tilt_deg"]) < 0.2
        agentic._editor().scene.remove_object(agentic._editor().scene.objs[0])
        assert "other half" in kohler_tools.kohler_report("plate2", measured=True)["message"]
    finally:
        agentic.detach()
