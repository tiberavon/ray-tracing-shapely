"""
Python-specific module: test the route from a nonimaging optic to its target (C-LIGHT-08)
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

What is checked here, small and exact: the three cases' routes (an imaged gate, a zoom on the light, a spot with
no lens and no zoom); the smallest last optic and the ceiling against the étendue formulas; an uneven opening
puts an integrator first; a PlaneLight is read in lens words; the refusals.

What the notebook `52_p5_route` asserts: the routes of the three worked cases and the comparison of last optics.
"""

import math

import pytest

from ray_tracing_shapely.analysis.etendue import etendue_ceiling, etendue_of_beam
from ray_tracing_shapely.analysis.plane_light import PlaneLight
from ray_tracing_shapely.analysis.route import RouteError, RouteTarget, smallest_last_optic_mm, suggest_route

DOMED = math.pi * 1.41 ** 2  # a 1 mm² Lambertian die under a dome of n = 1.41, mm²·sr


def test_a_spot_far_away_needs_no_lens_and_no_zoom():
    spot = RouteTarget(spot_radius_mm=87.5, distances_mm=(2000, 3000, 4000))
    r = suggest_route(DOMED, spot, nonimaging_mm=80, last_optic_mm=40)
    assert r.approaches == ("F", "G") and r.try_without_lens and not r.zoom
    assert r.smallest_last_optic_mm == pytest.approx(72.8, abs=0.2)
    src = etendue_of_beam(1.0, 90.0, n=1.41, area=1.0)
    assert r.ceiling == pytest.approx(etendue_ceiling(src, etendue_of_beam(40, r.narrowest_deg))["ceiling"])
    assert "Nothing needs to zoom" in r.reason
    assert not suggest_route(DOMED, spot, nonimaging_mm=60).try_without_lens
    assert RouteTarget(spot_radius_mm=87.5, distances_mm=(2000, 4000), fill=True).zoom


def test_a_zoom_on_the_light_and_an_imaged_gate():
    zoom = suggest_route(DOMED, RouteTarget(beams_deg=(5, 8, 13, 20)))
    assert zoom.approaches == ("G",) and zoom.zoom
    gate = suggest_route(DOMED, RouteTarget(beams_deg=(8,), shows_opening=True))
    assert gate.approaches == ("A", "B", "C") and not gate.integrator_first
    uneven = suggest_route(DOMED, RouteTarget(beams_deg=(8, 16), shows_opening=True), opening_even=False)
    assert uneven.approaches == ("D", "E") and uneven.integrator_first and "Köhler" in uneven.steps[0]
    assert suggest_route(DOMED, RouteTarget(beams_deg=(8,), prescribed_pattern=True)).approaches == ("F",)


def test_the_smallest_optic_is_the_etendue_formula_and_a_plane_light_speaks_lens_words():
    assert smallest_last_optic_mm((math.pi * 5 * 0.1) ** 2, math.degrees(math.asin(0.1))) == pytest.approx(10)
    light = PlaneLight.ideal_gate(5.622, math.degrees(math.asin(1 / 5.6)), rays=20_000)
    r = suggest_route(light, RouteTarget(beams_deg=(8,), shows_opening=True))
    assert r.lens_words["f_number"] == pytest.approx(2.8, rel=0.02)
    assert r.lens_words["focal_length_mm"] == pytest.approx(40, rel=0.02)


def test_refusals():
    with pytest.raises(RouteError):
        RouteTarget()
    with pytest.raises(RouteError):
        RouteTarget(beams_deg=(5,), spot_radius_mm=3, distances_mm=(10,))
    with pytest.raises(RouteError):
        RouteTarget(beams_deg=(95,))
    with pytest.raises(RouteError):
        suggest_route(-1.0, RouteTarget(beams_deg=(5,)))
    with pytest.raises(RouteError):
        suggest_route("light", RouteTarget(beams_deg=(5,)))
