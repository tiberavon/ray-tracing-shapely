"""
Python-specific module: test the periodic pair of lenslet plates in 3D -- plate 2 shifted and turned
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
The 3D pair (`freeform.SeparableKohlerPair`, `kohler_view.rotation_zoom_sweep`, `C-K3D-06`)
===============================================================================
- on a cell row's centre plane it is the 2D pair, traced by the 2D engine;
- a shift tilts the beam along it and not across; a turn carries each cell's
  exit lenslet round, so a cell's beam tilts by phi (-y, x) / f;
- up to the clean turn the crosstalk stays as it is unturned, the beam widens
  and its centre is as bright; past it light crosses to neighbours;
- what cannot be traced is refused.

Cells of 10 degrees lit by 4, six each side: the clean turn is 3.46 degrees.
===============================================================================
"""

import json
import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.kohler_view import plate_passages, rotation_zoom_sweep
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.freeform import SeparableKohlerPair
from ray_tracing_shapely.optical_elements.placement import Placement, place
from ray_tracing_shapely.optical_elements.prisms.kohler_plates import periodic_plates
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource


def _plates(scene=None, count=6, **kw):
    return periodic_plates(scene or Scene(), 10.0, 4.0, (0.0, 0.0), 1.0, count, 0.005,
                           **({"gap": 0.5, "partial_reflect": False} | kw))


@pytest.fixture(scope="module")
def pair():
    return SeparableKohlerPair(*_plates())


def _angles(trace):
    return np.degrees(np.arctan(trace.direction[:, :2] / -trace.direction[:, 2:]))


@pytest.mark.validation
def test_c_k3d_06_on_a_centre_plane_the_pair_is_the_2d_one():
    xs = [-0.83, -0.31, 0.42, 0.71, 1.2]
    scene = Scene()
    a, b = _plates(scene, count=2)
    pair3d = SeparableKohlerPair(a, b)
    place(b, Placement.moved(0.2, 0.0))
    assert SeparableKohlerPair(a, b).offset == pair3d.offset          # the design, wherever the plate now is
    t = math.radians(3.0)
    points = [(x, 1.0) for x in xs]
    for o in (a, b, RaySetSource.from_rays(scene, points, [(math.sin(t), -math.cos(t))] * len(xs), [1.0] * len(xs))):
        scene.add_object(o)
    flat = {p.origin[0]: p for p in plate_passages(scene, a, b)}
    got = pair3d.trace([(x, 0.5, 1.0) for x in xs], [(math.sin(t), 0.0, -math.cos(t))] * len(xs), (0.2, 0.0))
    assert len(flat) == len(xs) and got.through.all()
    for x, q, angle in zip(xs, got.exit, _angles(got)):
        p = flat[x]
        assert (q[0], q[2]) == pytest.approx(p.exit, abs=2e-6) and q[1] == pytest.approx(0.5, abs=1e-9)
        assert angle[0] == pytest.approx(p.theta_out_deg, abs=1e-3) and angle[1] == pytest.approx(0.0, abs=1e-6)


@pytest.mark.validation
def test_c_k3d_06_a_shift_tilts_the_beam_along_it_and_a_turn_tilts_each_cells_its_own_way(pair):
    r = pair.trace(*pair.beam(4000), shift=(0.0, 0.2)).report()
    expected = math.degrees(math.atan(0.2 / pair.focal_length))
    assert 1.0 < r["tilt_y_deg"] / expected < 1.06 and abs(r["tilt_x_deg"]) < 0.1
    assert r["crosstalk"] < 0.005 and r["lost"] < 0.001 and r["kept"] + r["crosstalk"] + r["lost"] == pytest.approx(1.0)
    middles = np.array([(x, y, 1.0) for x in (-3.5, 0.5, 2.5) for y in (-4.5, 1.5)])
    turned = pair.trace(middles, np.tile([0.0, 0.0, -1.0], (6, 1)), turn_deg=2.0)
    phi = math.radians(2.0)
    paraxial = np.degrees(np.arctan(phi * np.column_stack([-middles[:, 1], middles[:, 0]]) / pair.focal_length))
    assert _angles(turned) == pytest.approx(paraxial, rel=0.06, abs=0.1)
    assert turned.kept.all()


@pytest.mark.validation
def test_c_k3d_06_up_to_the_clean_turn_no_more_light_crosses_and_the_beam_widens_with_its_centre_as_bright(pair):
    clean = pair.clean_turn_deg()
    assert clean == pytest.approx(math.degrees((1.0 - pair.fill) / 10.0))
    still, inside, past = rotation_zoom_sweep(pair, (0.0, clean, 2.0 * clean), rays=8000)
    assert still.crosstalk < 0.005 and inside.crosstalk < still.crosstalk + 0.005 and past.crosstalk > 0.2
    assert inside.rms_deg > 1.15 * still.rms_deg and inside.edge_deg > 1.35 * still.edge_deg
    assert inside.edge_deg < math.degrees(math.atan((2.0 - pair.fill) * math.tan(math.radians(10.5))))
    for r in (still, inside):
        assert r.rms_deg == pytest.approx(r.rms_predicted_deg, rel=0.04)
    assert inside.half_width_deg == pytest.approx(still.half_width_deg, rel=0.07)          # not a zoom
    assert inside.centre_mw_cm2_1m == pytest.approx(still.centre_mw_cm2_1m, rel=0.08)
    assert past.centre_mw_cm2_1m < 0.85 * still.centre_mw_cm2_1m
    assert still.tally.forward_w + still.lost == pytest.approx(1.0)
    # 1 W over the square of +-10 degrees: the centre's irradiance, at 1 m
    assert still.centre_mw_cm2_1m == pytest.approx(0.1 / (2.0 * math.tan(math.radians(10.0))) ** 2, rel=0.1)


def test_c_k3d_06_a_coarse_turn_sweep_has_its_rows(pair):
    """The form of `rotation_zoom_sweep` on 200 rays (the numbers are the validation test's)."""
    (row,) = rotation_zoom_sweep(pair, (0.0,), rays=200)
    assert row.turn_deg == 0.0 and row.tally.rays == 200
    assert row.kept + row.crosstalk + row.lost == pytest.approx(1.0, abs=1e-12)
    assert row.rms_deg > 0.0 and row.edge_deg > 0.0 and row.centre_mw_cm2_1m > 0.0


def test_c_k3d_06_what_cannot_be_traced_is_refused_and_what_misses_is_lost(pair):
    a, b = _plates(count=2)
    for args, says in (((b, a), "entrance plate"), ((a, _plates(count=3)[1]), "one design")):
        with pytest.raises(ValueError, match=says):
            SeparableKohlerPair(*args)
    for kw in ({"rays": 0}, {"rays": 5, "half_angle_deg": 95.0}, {"rays": 5, "lit": 7}):
        with pytest.raises(ValueError, match="a beam of one ray"):
            pair.beam(**kw)
    with pytest.raises(ValueError, match="going down"):
        pair.trace([(0.0, 0.0, 1.0)], [(0.0, 0.0, 1.0)])
    with pytest.raises(ValueError, match="one turn"):
        rotation_zoom_sweep(pair, ())
    t = pair.trace([(0.5, 0.5, 1.0), (6.5, 0.0, 1.0)], [(0.0, 0.0, -1.0)] * 2)
    assert t.through.tolist() == [True, False] and t.cell_in.tolist() == [[6, 6], [-1, -1]]
    assert t.report()["lost"] == pytest.approx(0.5) and json.dumps(pair.report())
