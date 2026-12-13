"""
Python-specific module: test axis flux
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
The net light crossing the axis (C-FIELD-07)
===============================================================================
- analytic, for a Lambertian strip: zero when it is centred on the axis, odd
  and linear in a small decenter (the slope constant to second order);
- measured from four traces: zero within its noise when centred, and the
  analytic value times L* when decentred, within the noise;
- refusals: fewer than two seeds, an empty segment, a segment through the
  source.
===============================================================================
"""

import pytest

from ray_tracing_shapely.analysis import measured_field as mf
from ray_tracing_shapely.analysis.axis_flux import axis_flux, axis_flux_measured
from ray_tracing_shapely.analysis.vector_flux import FieldError, LambertianSegments
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.symmetry import SymmetryAxis

AXIS = SymmetryAxis("axis", (0.0, 0.0), (0.0, 1.0))


def _strip(d):
    return LambertianSegments([[[-0.5 + d, 0.0], [0.5 + d, 0.0]]])


def _scene(d):
    s = Scene()
    s.ray_density = 5.0
    b = Beam(s, {"p1": {"x": 0.5 + d, "y": 0.0}, "p2": {"x": -0.5 + d, "y": 0.0}, "brightness": 1.0,
                 "lambert": True, "emisAngle": 180, "random": True})
    b.name = "AB"
    s.add_object(b)
    return s


@pytest.mark.validation
def test_the_analytic_flux_is_zero_centred_and_odd_and_linear_off_centre():
    assert abs(axis_flux(_strip(0.0), AXIS, 0.05, 3.0)) < 1e-12
    slopes = []
    for d in (0.005, 0.01, 0.02):
        plus, minus = axis_flux(_strip(d), AXIS, 0.05, 3.0), axis_flux(_strip(-d), AXIS, 0.05, 3.0)
        assert plus == pytest.approx(-minus, abs=1e-12) and plus < 0     # the light moved right: some crosses left
        slopes.append(plus / d)
    assert slopes[0] == pytest.approx(slopes[2], rel=2e-3)                # linear: the slope constant to O(d^2)


@pytest.mark.parametrize("d", [0.0, 0.05])
def test_the_measured_flux_is_the_analytic_one_within_its_noise(d):
    s = _scene(d)
    m = axis_flux_measured(s, AXIS, 0.05, 3.0)
    assert len(m.traces) == 4 and m.noise > 0
    _, emitted = mf._trace(s, 1, 2_000_000)
    expected = axis_flux(_strip(d), AXIS, 0.05, 3.0) * mf.lstar_of_beam(emitted["AB"], 1.0)
    assert abs(m.value - expected) <= 3 * m.noise + 1e-3, (m.value, expected, m.noise)


def test_refusals():
    with pytest.raises(ValueError, match="two different seeds"):
        axis_flux_measured(_scene(0.0), AXIS, 0.05, 3.0, seeds=(1, 1))
    with pytest.raises(ValueError, match="end > start"):
        axis_flux(_strip(0.0), AXIS, 1.0, 1.0)
    with pytest.raises(FieldError):
        axis_flux(_strip(0.0), SymmetryAxis("h", (-2.0, 0.0), (1.0, 0.0)), 0.0, 4.0)     # along the source


def _lens_scene(decenter):
    from ray_tracing_shapely.optical_elements import symmetry as sym
    from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens
    s = Scene()
    s.ray_density = 2.0
    s.add_object(RRLens(s, (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0), seed_n_angle_deg=303.3,
                        seed_x_angle_deg=42.7, name="lens"))
    b = Beam(s, {"p1": {"x": -1.0, "y": 2.0}, "p2": {"x": 1.0, "y": 2.0}, "brightness": 1.0, "lambert": True,
                 "emisAngle": 180, "random": True})
    b.name = "E"
    s.add_object(b)
    sym.add_axis(s)
    sym.attach(s, "lens", decenter=decenter)
    return s


@pytest.mark.validation
def test_through_a_decentred_lens_the_measured_flux_is_zero_centred_and_odd():
    """C-FIELD-07 with a lens (the proposal's check 4): the strip E1E2 centred on the axis, the RR lens
    attached at decenter 0 and +-0.05; the axis below the lens, from y = -1.95 to just under it."""
    axis = SymmetryAxis("axis", (0.0, 0.0), (0.0, 1.0))
    m0, mp, mm = (axis_flux_measured(_lens_scene(d), axis, -1.95, -0.97) for d in (0.0, 0.05, -0.05))
    assert abs(m0.value) <= 3 * m0.noise
    spread = (mp.noise ** 2 + mm.noise ** 2) ** 0.5
    assert mp.value - mm.value > 4 * spread                       # it changes side with the decenter
    assert abs(mp.value + mm.value) <= 3 * spread                 # odd in it
