"""
Python-specific module: test the parametric-curve mixin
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
Parametric curves (`ParamCurveObjMixin`): the path, the inside, the crossings
===============================================================================
- a piecewise square, four straight pieces, is sampled at each piece's ends
  and steps, closed and counter-clockwise; its inside, outside and boundary
  are the square's;
- a ray across it, between samples, meets it twice, at the points and parameters the pieces
  give, with the incident types of a counter-clockwise outline;
- move, rotate and scale act on the origin and drop the cached path;
- what cannot be sampled is refused with its reason.
===============================================================================
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from ray_tracing_shapely.core import geometry
from ray_tracing_shapely.core.scene_objs.param_curve_obj_mixin import ParamCurveObjMixin


class _Scene:
    error = None


class _Host:
    def __init__(self, scene, json_obj=None):
        pass


class _Curve(ParamCurveObjMixin, _Host):
    type = "TestParamCurve"

    def __init__(self, pieces, origin=(0.0, 0.0)):
        self.scene = _Scene()
        self.origin = {"x": origin[0], "y": origin[1]}
        self.pieces = pieces
        self.intersect_tol = 1e-6
        super().__init__(self.scene)


def _square():
    """The square |x|, |y| <= 1, counter-clockwise from (1, -1), each side a piece with t in [0, 2]."""
    side = [("1", "t-1"), ("1-t", "1"), ("-1", "1-t"), ("t-1", "-1")]
    return _Curve([{"eqnX": x, "eqnY": y, "tMin": 0, "tMax": 2, "tStep": 0.5} for x, y in side])


def test_a_square_s_path_is_its_pieces_closed_and_counter_clockwise():
    sq = _square()
    assert sq.init_path() and sq.error is None
    assert len(sq.path) == 4 * 5                                              # t = 0, 0.5, 1, 1.5, 2 each
    assert [(p["x"], p["y"]) for p in sq.path[:5]] == [(1, -1), (1, -0.5), (1, 0), (1, 0.5), (1, 1)]
    assert [p["piece_index"] for p in sq.path[::5]] == [0, 1, 2, 3]
    assert sq.is_closed() and sq.is_positively_oriented()
    assert sq.is_inside(geometry.point(0.3, -0.2)) and not sq.is_outside(geometry.point(0.3, -0.2))
    assert sq.is_outside(geometry.point(1.5, 0.0)) and not sq.is_inside(geometry.point(1.5, 0.0))
    assert sq.is_on_boundary(geometry.point(1.0, 0.25)) and not sq.is_inside(geometry.point(1.0, 0.25))
    assert sq.distance_point_to_segment(geometry.point(3.0, 0.0),
                                        geometry.line(geometry.point(1, -1), geometry.point(1, 1))) == 2.0
    assert sq.count_intersections(geometry.point(0.3, -0.2)) % 2 == 1


def test_a_ray_across_the_square_meets_it_where_its_pieces_say():
    sq = _square()
    ray = SimpleNamespace(p1={"x": -3.0, "y": 0.3}, p2={"x": -2.0, "y": 0.3})      # the simulator's ray
    hits = sorted(sq.get_ray_intersections(ray), key=lambda h: h["s_point"].x)
    assert [v for h in hits for v in (h["s_point"].x, h["s_point"].y)] == pytest.approx([-1.0, 0.3, 1.0, 0.3],
                                                                                          abs=1e-12)
    assert [h["incident_piece"] for h in hits] == [2, 0]
    assert [h["incident_pos"] for h in hits] == pytest.approx([0.7, 1.3], abs=1e-12)     # y = 1 - t, y = t - 1
    assert [h["incident_type"] for h in hits] == [-1, 1]                     # in, then out
    for h in hits:
        assert math.hypot(h["normal"]["x"], h["normal"]["y"]) == pytest.approx(1.0, abs=1e-12)
        assert h["normal"]["y"] == pytest.approx(0.0, abs=1e-12)


def test_moves_act_on_the_origin_and_drop_the_path():
    sq = _square()
    sq.init_path()
    assert sq.move(2.0, -1.0) and not hasattr(sq, "path") and sq.origin == {"x": 2.0, "y": -1.0}
    sq.init_path()
    assert (sq.path[0]["x"], sq.path[0]["y"]) == (3.0, -2.0)
    assert sq.rotate(math.pi / 2, geometry.point(0.0, 0.0)) is False and not hasattr(sq, "path")
    assert (sq.origin["x"], sq.origin["y"]) == pytest.approx((1.0, 2.0), abs=1e-12)
    assert sq.scale(2.0, geometry.point(0.0, 0.0)) is False and sq.origin == pytest.approx({"x": 2.0, "y": 4.0})
    centre = sq.get_default_center()
    assert (centre.x, centre.y) == (sq.origin["x"], sq.origin["y"])
    sq.rotate(1.0)                                                           # about its own origin: it stays
    assert (sq.origin["x"], sq.origin["y"]) == pytest.approx((2.0, 4.0), abs=1e-12)


@pytest.mark.parametrize("piece, reason", [
    ({"eqnX": "t", "eqnY": "t", "tMin": 0, "tMax": 1, "tStep": 0}, "Invalid step size"),
    ({"eqnX": "t", "eqnY": "t", "tMin": 1, "tMax": 0, "tStep": 0.1}, "Invalid range"),
    ({"eqnX": "1/t", "eqnY": "t", "tMin": 0, "tMax": 1, "tStep": 0.5}, "Error in piece 1 at t=0"),
])
def test_what_cannot_be_sampled_is_refused_with_its_reason(piece, reason):
    c = _Curve([piece])
    assert not c.init_path() and reason in c.error and not hasattr(c, "path")
    assert c.get_ray_intersections(SimpleNamespace(p1={"x": 0, "y": 0}, p2={"x": 1, "y": 0})) == []
    assert not c.is_closed() and not c.is_inside(geometry.point(0.5, 0.5))


def test_an_unknown_key_in_a_piece_is_reported_on_the_scene():
    c = _Curve([{"eqnX": "t", "eqnY": "t", "tMin": 0, "tMax": 1, "tStep": 0.5, "colour": "red"}])
    assert c.scene.error == "Unknown key 'pieces[0].colour' in object type 'TestParamCurve'"
