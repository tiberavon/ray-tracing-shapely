"""
Python-specific module: test custom surfaces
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
Custom surfaces (`BaseCustomSurface`): outgoing rays from equations
===============================================================================
- theta_1 = theta_0 goes straight on (each polarisation a ray if their
  angles differ, one if not), theta_2 = pi - theta_0 is the mirror
  image; the P_j split the brightness;
- the first outgoing ray is the incident one, the others new, all with the
  incident ray's kind of points, the new ones marked as a gap;
- a ray too dim is truncated; no equation absorbs; an equation that cannot be
  read or evaluated is reported;
- a hit is recorded when the trace asks for it.
===============================================================================
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.base_custom_surface import BaseCustomSurface


class _Surface(BaseCustomSurface):
    type = "TestCustomSurface"
    serializable_defaults = {"outRays": [], "twoSided": False}


def _ray(s=1.0, p=0.0):
    """From (-1, 1) to the origin, on the surface y = 0: direction (1, -1)."""
    return SimpleNamespace(p1={"x": -1.0, "y": 1.0}, p2={"x": 0.0, "y": 0.0}, brightness_s=s, brightness_p=p,
                           wavelength=550)


def _hit(surface, ray):
    return surface.handle_out_rays(ray, 0, {"x": 0.0, "y": 0.0}, {"x": 0.0, "y": 1.0}, 0.5, [], None)


def _dir(r):
    dx, dy = r.p2["x"] - r.p1["x"], r.p2["y"] - r.p1["y"]
    return dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)


def test_straight_on_and_mirrored_split_the_brightness():
    s = _Surface(Scene(), {"outRays": [{"eqnTheta": "\\theta_0", "eqnP": "0.25 P_0"},
                                       {"eqnTheta": "\\pi-\\theta_0", "eqnP": "0.75 P_0"}]})
    assert s.error is None and len(s.fns) == 2
    ray = _ray()
    out = _hit(s, ray)
    assert out["isAbsorbed"] is False and out["truncation"] == 0 and len(out["newRays"]) == 1
    (new,) = out["newRays"]
    r = math.sqrt(0.5)
    assert _dir(ray) == pytest.approx((r, -r), abs=1e-12) and _dir(new) == pytest.approx((r, r), abs=1e-12)
    assert (ray.brightness_s, new.brightness_s) == (0.25, 0.75) and ray.brightness_p == new.brightness_p == 0
    assert isinstance(new.p1, dict) and isinstance(new.p2, dict)          # as the incident ray's
    assert ray.p1 == new.p1 == {"x": 0.0, "y": 0.0}


def test_each_polarisation_is_its_own_ray_when_their_angles_differ():
    s = _Surface(Scene(), {"outRays": [{"eqnTheta": "\\theta_0 + 0.1 p", "eqnP": "P_0"},
                                       {"eqnTheta": "\\pi-\\theta_0", "eqnP": "P_0"}]})
    ray = _ray(0.6, 0.4)
    out = _hit(s, ray)
    assert len(out["newRays"]) == 2 and all(n.gap for n in out["newRays"])
    first_p, mirrored = out["newRays"]                                   # the mirror image: one ray, both
    assert (mirrored.brightness_s, mirrored.brightness_p) == (0.6, 0.4)
    assert (ray.brightness_s, ray.brightness_p) == (0.6, 0) and (first_p.brightness_s, first_p.brightness_p) == (0, 0.4)
    assert math.atan2(*_dir(ray)[::-1]) - math.atan2(*_dir(first_p)[::-1]) == pytest.approx(0.1, abs=1e-12)


def test_a_dim_ray_is_truncated_and_no_equation_absorbs():
    s = _Surface(Scene(), {"outRays": [{"eqnTheta": "\\theta_0", "eqnP": "10^{-9} P_0"}]})
    out = _hit(s, _ray())
    assert out["isAbsorbed"] is True and out["truncation"] == pytest.approx(1e-9) and out["newRays"] == []
    assert _hit(_Surface(Scene(), {"outRays": []}), _ray()) == {"isAbsorbed": True}


def test_what_cannot_be_read_or_evaluated_is_reported():
    s = _Surface(Scene(), {"outRays": [{"eqnTheta": "\\frac{", "eqnP": "P_0"}]})
    assert s.fns == [] and s.error
    s = _Surface(Scene(), {"outRays": [{"eqnTheta": "\\theta_0", "eqnP": "P_0"}]})
    s.fns[0]["brightnessFn"] = lambda params: 1 / 0
    assert _hit(s, _ray()) == {"isAbsorbed": True} and s.error.startswith("Error evaluating P_1")
    scene = Scene()
    _Surface(scene, {"outRays": [{"eqnTheta": "\\theta_0", "eqnP": "P_0", "colour": "red"}]})
    assert scene.error == "Unknown key 'outRays[0].colour' for type 'TestCustomSurface'"


def test_a_hit_is_recorded_when_asked():
    s = _Surface(Scene(), {"outRays": [{"eqnTheta": "\\pi-\\theta_0", "eqnP": "P_0"}]})
    ray = _ray()
    ray.record_surface_hits = True
    _hit(s, ray)
    assert ray.hit_surface_uuid == s._uuid and ray.hit_point == {"x": 0.0, "y": 0.0}
    assert ray.hit_normal == {"x": 0.0, "y": 1.0} and ray.incident_angle == pytest.approx(math.pi / 4, abs=1e-12)
