"""
Python-specific module: tests of the graph editor's live preview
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
"""

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.graph import GraphEditor  # noqa: E402


def _cpc(preview=True):
    e = GraphEditor(preview=preview)
    for m in ({"type": "template", "name": "raytrace_2d"}, {"type": "choose", "id": "optic", "block": "CPC"},
              {"type": "set", "id": "optic", "input": "receiver_width", "value": "2 mm"},
              {"type": "set", "id": "optic", "input": "half_angle_deg", "value": "30 deg"}):
        assert e.handle(m)["error"] is None
    return e


def test_the_optics_are_drawn_as_they_are_added_and_traced_once_there_is_light():
    e = _cpc()
    p = e.state()["preview"]
    assert sorted(p["drawn"]) == ["optic", "screen"] and not p["traced"] and "data-uuid" in p["scene"]["svg"]
    p = e.handle({"type": "choose", "id": "light", "block": "Beam"})["preview"]
    assert sorted(p["drawn"]) == ["light", "optic", "screen"] and p["traced"] and p["error"] is None
    assert list(e.runner.namespace) == ["call_block"]                 # Run's results are not the preview's


def test_a_block_still_to_be_given_waits_and_one_refused_says_why():
    e = _cpc()
    p = e.handle({"type": "add", "block": "SingletLens", "id": "spare"})["preview"]
    assert p["waiting"] == ["spare"] and "spare" not in p["drawn"] and "optic" in p["drawn"]
    for name, value in (("radius_front", "5 mm"), ("radius_back", "-5 mm"), ("thickness", "6 mm"), ("semi_diameter", "10 mm")):
        e.handle({"type": "set", "id": "spare", "input": name, "value": value})
    p = e.state()["preview"]
    assert "spare" in p["error"] and "spare" not in p["drawn"]       # a face smaller than the lens: refused, with why


def test_what_is_remade_is_drawn_and_not_its_original():
    e = GraphEditor(preview=True)
    e.handle({"type": "template", "name": "sms_rr"})
    e.handle({"type": "add", "block": "SculptedGlass", "id": "sculpted"})
    e.handle({"type": "connect", "from": "optic.entry", "to": "sculpted.base"})
    p = e.state()["preview"]
    assert "sculpted" in p["drawn"] and "optic" not in p["drawn"]


def test_the_preview_is_off_unless_asked_and_turns_on_and_off():
    e = _cpc(preview=False)
    assert e.state()["preview"] is None
    assert e.handle({"type": "preview", "on": True})["preview"]["drawn"]
    assert e.handle({"type": "preview", "on": False})["preview"] is None
