"""
Python-specific module: test xtheta reflector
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
A mirror optic for a prescribed intensity (Chaves Fig. 10.14a, 10.15)
===============================================================================
- a constant lit area gives the CPC: its height, its arms on the CPC
  element's parabolas, the arms ending on the emitter's edges, no gap past
  them;
- a lit area that grows away from theta = 0 folds the edge rays and is
  refused, naming the angle;
- traced: the CPC's intensity, within the noise of the prescribed shape,
  nothing outside the prescribed region (an I ~ cos^3 target is traced in the
  notebook 31_sms_wavefronts_prescribed_output, section 3);
- the cos^3 design's gap past the arms is reported;
- the achieved region drawn against the prescribed one.
===============================================================================
"""

import math

import pytest
from shapely.geometry import LineString, Point

from ray_tracing_shapely.analysis.xtheta_view import achieved, draw_regions, intensity_against, outside_share
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.flowline import CPC
from ray_tracing_shapely.optical_elements.prisms.xtheta import XThetaDesign, XThetaError, design_reflector

COS = lambda t: math.cos(math.radians(t))                     # noqa: E731 -- a constant lit area
COS3 = lambda t: math.cos(math.radians(t)) ** 3               # noqa: E731
BATWING = lambda t: 1.0 + 2.0 * math.sin(math.radians(t)) ** 2  # noqa: E731


def test_a_constant_lit_area_designs_the_cpc():
    th, r = 20.0, 1.0
    R = design_reflector(XThetaDesign.from_intensity(COS, th, 2 * r, samples=401))
    A = r / math.sin(math.radians(th))
    assert R.height == pytest.approx((A + r) / (2 * math.tan(math.radians(th))), rel=1e-5)
    assert R.tail_error_deg < 1e-6 and abs(R.end_offset) < 1e-6
    assert R.left[0][-1] == pytest.approx(R.emitter[0], abs=1e-5) and R.right[0][-1] == pytest.approx(R.emitter[1], abs=1e-5)
    cpc = CPC(Scene(), r, th, position=((R.emitter[0][0] + R.emitter[1][0]) / 2, R.emitter[0][1]))
    for arm, mirror in ((R.left[0], cpc.mirrors[0]), (R.right[0], cpc.mirrors[1])):
        line = LineString(mirror.sample_points(20000))
        assert max(line.distance(Point(p)) for p in arm) < 1e-5


def test_a_lit_area_growing_away_from_zero_is_refused():
    with pytest.raises(XThetaError, match="folds back along the aperture at theta"):
        design_reflector(XThetaDesign.from_intensity(BATWING, 25.0, 1.0))


def test_a_target_met_approximately_says_so():
    assert design_reflector(XThetaDesign.from_intensity(COS3, 25.0, 1.0, samples=401)).tail_error_deg > 1.0


def _traced(shape, th, density=6.0):
    design = XThetaDesign.from_intensity(shape, th, 1.0, samples=401)
    R = design_reflector(design)
    s = Scene()
    s.ray_density = density
    for m in R.mirrors(s):
        s.add_object(m)
    E1, E2 = R.emitter
    b = Beam(s, {"p1": {"x": E2[0], "y": E2[1] + 1e-9}, "p2": {"x": E1[0], "y": E1[1] + 1e-9}, "brightness": 1.0,
                 "lambert": True, "emisAngle": 179.9, "random": True})
    b.name = "E"
    s.add_object(b)
    region = achieved(s, [R.aperture[0], R.aperture[1]], x_bins=16, theta_bins=12, theta_max_deg=1.2 * th)
    return design, R, region


@pytest.mark.validation
@pytest.mark.parametrize("shape, th", [(COS, 20.0)])
def test_traced_the_optic_gives_the_prescribed_intensity(shape, th):
    design, R, region = _traced(shape, th)
    cmp = intensity_against(region, lambda t: shape(t) if abs(t) <= th else 0.0)
    for t, traced, target, noise in zip(cmp["theta_deg"], cmp["traced"], cmp["target"], cmp["noise"]):
        if abs(t) > th + 2.0:
            assert traced == 0.0                                      # nothing beyond theta_R
        elif abs(t) < th - 2.0:                                      # bins wholly inside
            assert abs(traced - target) <= 4 * noise + 0.03 * target, (t, traced, target, noise)
    assert outside_share(region, design) < 1e-3
    svg = draw_regions(region, design)
    assert 'class="prescribed"' in svg and "achieved-cell" in svg


def test_a_coarse_trace_has_its_comparison_and_drawing():
    """The form of the comparison and the drawing on a coarse trace; nothing leaves past theta_R + 2 degrees
    (the intensity's agreement is the validation test's)."""
    design, R, region = _traced(COS, 20.0, density=0.5)
    cmp = intensity_against(region, lambda t: COS(t) if abs(t) <= 20.0 else 0.0)
    assert len(cmp["theta_deg"]) == len(cmp["traced"]) == len(cmp["target"]) == len(cmp["noise"]) == 12
    assert all(traced == 0.0 for t, traced in zip(cmp["theta_deg"], cmp["traced"]) if abs(t) > 22.0)
    assert 0.0 <= outside_share(region, design) <= 1.0
    svg = draw_regions(region, design)
    assert 'class="prescribed"' in svg and "achieved-cell" in svg
