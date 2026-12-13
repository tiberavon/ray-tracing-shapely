"""
Python-specific module: test the stepped flow-line concentrator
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
The stepped flow-line concentrator (Chaves Example 7.1), against the book and a trace
===============================================================================
- Example 7.1 (θ = 20°, one cell, [AB] = 1): α (eq. 7.5), C (eq. 7.6), F
  (eq. 7.7), E (eq. 7.8), the CPC's a and M (eqs. 7.9, 7.10), to the book's
  digits; the aperture [AB], the receiver [AB] sin θ;
- traced in 2D, one cell and four: every ray within ±θ (either side) that
  enters the CPCs' apertures reaches the tilted receiver, none beyond θ;
- more cells, a shorter device; its teeth are closed islands of equal area;
- the refusals.
===============================================================================
"""

import math

import pytest
from shapely.geometry import Polygon

from ray_tracing_shapely.analysis.common_setups import COMMON, delivered, trace_setup_2d
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.flowline import SteppedFlowLine

SIN20 = math.sin(math.radians(20.0))


def test_example_7_1_book_numbers():
    s = SteppedFlowLine(Scene(), SIN20, 20.0, cells=1)
    p = s.cells_points[0]
    assert s.alpha_deg == pytest.approx(35.7906, abs=1e-4)
    assert s.receiver[1] == pytest.approx((1.10806, -0.324499), abs=1e-5)
    assert p["F"] == pytest.approx((-0.31596, 0.948773), abs=1e-5)
    assert p["E"] == pytest.approx((-0.65798, 0.948773), abs=1e-5)
    assert (p["F"][0] - p["E"][0]) / 2 == pytest.approx(0.17101, abs=1e-5)
    assert (p["F"][0] + p["E"][0]) / 2 == pytest.approx(-0.48697, abs=1e-5)
    assert s.cell_width == pytest.approx(1.0)
    assert s.aperture_width == pytest.approx(1.0)
    assert s.concentration == pytest.approx(1 / SIN20)


def share(s, tilt_deg, n=600):
    scene = Scene()
    for m in s.mirrors:
        scene.add_object(m)
    (x0, top), (x1, _) = s.aperture
    B, C = s.receiver
    v = (C[0] - B[0], C[1] - B[1])
    rays = COMMON["concentrator"].rays(x1 - x0, ((x0 + x1) / 2, top), -90.0, tilt_deg=tilt_deg, n_rays=n, dim=2,
                                       lead_mm=0.05, sun=False, seed=1)
    p, d, f = trace_setup_2d(scene, rays)
    axis = math.degrees(math.atan2(v[0], -v[1]))          # crossing BC to its right, away from the device
    return delivered(p, d, f, ((B[0] + C[0]) / 2, (B[1] + C[1]) / 2), axis, math.hypot(*v), dim=2,
                     of_w=rays.power_w, rays=rays.n_rays).fraction


@pytest.mark.validation
@pytest.mark.parametrize("cells", [1, 4])
def test_traced_in_2d_it_is_ideal(cells):
    s = SteppedFlowLine(Scene(), 1.0, 20.0, cells=cells)
    for tilt in (0.0, 12.0, -12.0, 19.5, -19.5):
        assert share(s, tilt) > 0.9999, tilt
    for tilt in (20.5, -20.5, 30.0):
        assert share(s, tilt) < 1e-4, tilt


def test_more_cells_a_shorter_device_and_its_teeth():
    heights = [SteppedFlowLine.height_for(3.0, 20.0, n) for n in (1, 2, 5, 10)]
    assert all(a > b for a, b in zip(heights, heights[1:]))
    cpc_height = 1.5 * (1 + SIN20) * math.cos(math.radians(20.0)) / SIN20 ** 2
    assert heights[0] > cpc_height > heights[1]                # one cell is longer than the CPC, two shorter
    s = SteppedFlowLine(Scene(), 3.0, 20.0, cells=5, name="s")
    teeth = [Polygon(t) for t in s.teeth()]
    assert len(teeth) == 4 and all(t.is_valid for t in teeth)
    assert all(t.area == pytest.approx(teeth[0].area, rel=1e-9) for t in teeth)
    assert not any(a.intersects(b) for a, b in zip(teeth, teeth[1:]))
    assert s.mirrors[0].name == "s_lower" and s.mirrors[-1].name == "s_cell4_right"


@pytest.mark.parametrize("args, match", [
    ((0.0, 20.0), "receiver_width"),
    ((1.0, 95.0), "half_angle_deg"),
    ((1.0, 20.0, 0), "cells"),
    ((1.0, 20.0, 2.5), "cells"),
])
def test_refusals(args, match):
    with pytest.raises(ValueError, match=match):
        SteppedFlowLine(Scene(), *args)
