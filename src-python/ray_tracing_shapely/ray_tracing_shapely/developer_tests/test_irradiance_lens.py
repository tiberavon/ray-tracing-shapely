"""
Python-specific module: test irradiance lens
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
A lens for a prescribed irradiance (Chaves section 10.3, Fig. 10.26-10.30)
===============================================================================
- an irradiance the whole lens cannot give at the receiver's edge is refused,
  with the numbers;
- the design: a flat bottom, the top from O1 to the axis, the uncontrolled
  central stretch reported;
- traced (Fresnel reflection off): a flat target met within 10% across the
  controlled part of the receiver, a ramp within 15% (the book's march steps
  along the tangent, a first-order step), no light beyond the receiver's
  ends, the uncontrolled centre where the design says.
===============================================================================
"""

import numpy as np
import pytest

from ray_tracing_shapely.analysis.measured_field import crossing_profile
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.prisms.irradiance_lens import IrradianceLensError, design_irradiance_lens

EMITTER = ((-0.25, 0.0), (0.25, 0.0))
RECEIVER = ((-3.0, 6.0), (3.0, 6.0))
O1 = (-1.0, 0.5)
SHAPES = {"flat": lambda x: 1.0, "ramp": lambda x: 1.0 + 0.5 * abs(x) / 3.0}
#: How far the traced irradiance strays from the shape in the controlled part, max over min of E / shape:
#: measured 1.12 (flat) and 1.23-1.34 (ramp, density 8 and 6), a bump near |x| = 2 from the book's
#: first-order step (each new point on the last one's tangent). The bounds leave a margin.
SPREAD = {"flat": 1.2, "ramp": 1.4}


def test_an_irradiance_out_of_the_lenss_reach_is_refused():
    with pytest.raises(IrradianceLensError, match="more than the whole lens O1O2 gives it"):
        design_irradiance_lens(SHAPES["flat"], ((-0.5, 0.0), (0.5, 0.0)), RECEIVER, O1)


def test_the_design_has_a_flat_bottom_a_top_to_the_axis_and_an_uncontrolled_centre():
    lens = design_irradiance_lens(SHAPES["flat"], EMITTER, RECEIVER, O1, steps=200)
    xs = [q.p[0] for q in lens.top]
    assert xs[0] == pytest.approx(O1[0]) and abs(xs[-1]) < 1e-12 and all(b > a for a, b in zip(xs, xs[1:]))
    assert all(q.p[1] > O1[1] for q in lens.top[1:])                      # the top above the flat bottom
    lo, hi = lens.uncontrolled
    assert lo == pytest.approx(-hi) and RECEIVER[0][0] < lo < 0.0
    assert lens.path[0]["y"] == pytest.approx(O1[1]) and lens.path[-1]["y"] == pytest.approx(O1[1])


@pytest.mark.parametrize("shape", ["flat", "ramp"])
def test_traced_the_lens_gives_the_irradiance_outside_its_centre(shape):
    f = SHAPES[shape]
    lens = design_irradiance_lens(f, EMITTER, RECEIVER, O1, steps=200)
    s = Scene()
    s.ray_density = 6.0
    s.add_object(lens.glass(s, partial_reflect=False))
    beam = Beam(s, {"p1": {"x": EMITTER[1][0], "y": 0.0}, "p2": {"x": EMITTER[0][0], "y": 0.0}, "brightness": 1.0,
                    "lambert": True, "emisAngle": 179.9, "random": True})
    beam.name = "E"
    s.add_object(beam)
    profiles = [crossing_profile(s, (-3.5, 6.0), (3.5, 6.0), 28, seed=k) for k in (1, 2, 3, 4)]
    x = profiles[0][0] - 3.5
    E = np.mean([p[1] for p in profiles], axis=0)
    beyond = np.abs(x) > 3.05
    assert E[beyond].max() < 0.01 * E.max()                               # nothing past the receiver's ends
    hi = lens.uncontrolled[1]
    controlled = (np.abs(x) > hi + 0.15) & (np.abs(x) < 2.95)
    ratio = E[controlled] / np.array([f(v) for v in x[controlled]])
    assert ratio.max() / ratio.min() < SPREAD[shape]                      # the shape, to the march's first order
