"""
Python-specific module: test glasses that overlap, found when one is added or moved (C-SCENE-02)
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
analysis.glass_overlap; Scene.add_object, Scene.glass_overlaps; BaseGlass's move, rotate and scale
===============================================================================
- Two 10 x 10 boxes that touch along a face do not overlap; moved 3 into
  each other they overlap by 30, 3 deep, and the move warns once.
- A box inside another (an index relative to its surroundings) is not an
  overlap; a circle glass is measured as its circle.
- A glass added over another warns; turned or scaled into it warns; the
  check can be turned off; a path edited by hand is seen by a fresh check.
- A group that moves its parts one at a time is judged where it ends.
- A cemented pair of arcs (one face shared) does not overlap.
===============================================================================
"""

import math
import warnings

import pytest

from ray_tracing_shapely.analysis.glass_overlap import GlassOverlapWarning, glass_overlaps
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.glass.circle_grin_glass import CircleGrinGlass
from ray_tracing_shapely.core.scene_objs.glass.glass import Glass


def _box(scene, x, y=0.0, w=10.0, h=10.0, name=None):
    g = Glass(scene, {"path": [{"x": x, "y": y, "arc": False}, {"x": x + w, "y": y, "arc": False},
                               {"x": x + w, "y": y + h, "arc": False}, {"x": x, "y": y + h, "arc": False}],
                      "refIndex": 1.5})
    g.name = name
    return g


def _caught(action):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        action()
    return [x for x in w if issubclass(x.category, GlassOverlapWarning)]


def test_touching_boxes_do_not_overlap_and_a_box_moved_into_another_warns_once():
    s = Scene()
    a, b = _box(s, 0, name="a"), _box(s, 10, name="b")
    assert _caught(lambda: (s.add_object(a), s.add_object(b))) == []
    w = _caught(lambda: b.move(-3, 0))
    assert len(w) == 1 and "'a'" in str(w[0].message) and "'b'" in str(w[0].message)
    (o,) = s.glass_overlaps()
    assert o.area == pytest.approx(30.0) and o.depth == pytest.approx(2 * 30 / 26)
    assert 7 <= o.where[0] <= 10 and 0 <= o.where[1] <= 10
    assert _caught(lambda: b.move(3, 0)) == [] and s.glass_overlaps() == []


def test_a_glass_inside_another_is_not_an_overlap_and_a_circle_is_its_circle():
    s = Scene()
    s.add_object(_box(s, 0, w=20, h=20))
    assert _caught(lambda: s.add_object(_box(s, 5, 5, w=5, h=5))) == []      # wholly inside
    assert _caught(lambda: s.add_object(_box(s, 0, 0, w=5, h=20))) == []     # inside, sharing faces
    c = CircleGrinGlass(s, {"p1": {"x": 30, "y": 10}, "p2": {"x": 34, "y": 10}})
    assert _caught(lambda: s.add_object(c)) == []
    w = _caught(lambda: c.move(-12, 0))                                      # its centre at 18, radius 4
    assert len(w) >= 1 and "CircleGrinGlass" in str(w[0].message)
    hit = [o for o in glass_overlaps(s, c)]
    assert hit and all(o.area <= math.pi * 16 + 1e-6 for o in hit)


def test_added_turned_and_scaled_into_another_warns_and_the_check_can_be_off():
    s = Scene()
    s.add_object(_box(s, 0, name="a"))
    assert len(_caught(lambda: s.add_object(_box(s, 5, name="over")))) == 1
    s2 = Scene()
    a, b = _box(s2, 0), _box(s2, 11, 5, w=10, h=1)            # a bar beside a, turned about its end
    s2.add_object(a)
    s2.add_object(b)
    assert len(_caught(lambda: b.rotate(math.pi / 2, {"x": 11.0, "y": 5.0}))) == 0   # upright: touching a
    assert len(_caught(lambda: b.rotate(math.pi / 2, {"x": 11.0, "y": 5.0}))) == 1   # into a
    s3 = Scene()
    a, b = _box(s3, 0), _box(s3, 12)
    s3.add_object(a)
    s3.add_object(b)
    assert len(_caught(lambda: b.scale(2.0, {"x": 22.0, "y": 5.0}))) == 1
    s3.check_glass_overlaps = False
    assert _caught(lambda: s3.add_object(_box(s3, 1))) == []
    assert len(s3.glass_overlaps()) == 3                     # still found when asked


def test_a_path_edited_by_hand_is_seen_by_a_fresh_check():
    s = Scene()
    a, b = _box(s, 0), _box(s, 10)
    s.add_object(a)
    s.add_object(b)
    for p in b.path:
        p["x"] -= 4
    assert s.glass_overlaps(fresh=False) == [] and len(s.glass_overlaps()) == 1


def test_a_group_moving_its_parts_one_at_a_time_is_judged_where_it_ends():
    class Pair(Glass):
        """A glass that carries a second glass with it, moved after it."""

        def __init__(self, scene, json_obj=None, part=None):
            super().__init__(scene, json_obj)
            self.part = part

        def move(self, diff_x, diff_y):
            out = super().move(diff_x, diff_y)
            if self.part is not None:
                self.part.move(diff_x, diff_y)
            return out

    s = Scene()
    second = _box(s, 10)
    first = Pair(s, {"path": _box(s, 0).path, "refIndex": 1.5}, part=second)
    s.add_object(first)
    s.add_object(second)
    assert _caught(lambda: first.move(6, 0)) == []         # first passes through where second was


def test_a_cemented_pair_of_arcs_does_not_overlap():
    s = Scene()
    left = Glass(s, {"path": [{"x": 0, "y": -10, "arc": False}, {"x": 5, "y": -10, "arc": False},
                              {"x": 8, "y": 0, "arc": True}, {"x": 5, "y": 10, "arc": False},
                              {"x": 0, "y": 10, "arc": False}], "refIndex": 1.5})
    right = Glass(s, {"path": [{"x": 5, "y": 10, "arc": False}, {"x": 8, "y": 0, "arc": True},
                               {"x": 5, "y": -10, "arc": False}, {"x": 12, "y": -10, "arc": False},
                               {"x": 12, "y": 10, "arc": False}], "refIndex": 1.7})
    assert _caught(lambda: (s.add_object(left), s.add_object(right))) == []
    assert s.glass_overlaps() == []
