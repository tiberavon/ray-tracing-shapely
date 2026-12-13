"""
Python-specific module: test measured field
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
J measured from a trace, and the disturbance map (C-FIELD-04)
===============================================================================
- the track-length estimator by hand: one segment across a cell reads
  P l t / A; a collimated beam reads its irradiance, P / W;
- a Lambertian strip in random mode: its measured J is its analytic J times
  L* = P / 2W, within the noise of two seeds; div J is 0 within its noise;
- the proposal's check 7 (Field Theory Fig. 3.15): a strip of 20 seen at 50,
  the irradiance counted from the rays crossing a line is J.N there, against
  the book's curve (0.35 at +-50, 0.15 at +-75, read off its figure);
- C-FIELD-04: lit from its receiver, the ideal CPC's and the trumpet's field
  inside the mirrors is their design field within the noise; a CPC whose
  right arm is moved off by 0.1 is not; the dimmest rays are traced (under
  the automatic threshold they were dropped, a bias of 0.5 %);
- refused, with the reason: one seed, no random source, a region with no cell.
===============================================================================
"""

import math

import numpy as np
import pytest
from shapely.geometry import Polygon

from ray_tracing_shapely.analysis import measured_field as mf
from ray_tracing_shapely.analysis.vector_flux import LambertianSegments, vector_flux
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.flowline import CPC, Trumpet


def _beam(scene, a, b, name, density, **more):
    """A Lambertian beam from a to b; it emits to the right of a -> b."""
    beam = Beam(scene, {"p1": {"x": a[0], "y": a[1]}, "p2": {"x": b[0], "y": b[1]}, "brightness": 1.0,
                        "lambert": True, "emisAngle": 180, "random": True, **more})
    beam.name = name
    scene.ray_density = density
    scene.add_object(beam)
    return beam


def test_the_estimator_by_hand():
    g = mf.Grid(0.0, 2.0, 0.0, 1.0, 2, 1)
    jx, jy = mf.track_length([((0.2, 0.5), (0.8, 0.5), 3.0)], g)       # 0.6 long, inside cell 0, along +x
    assert jx[0, 0] == pytest.approx(3.0 * 0.6 / 1.0) and jx[0, 1] == 0.0 and jy[0, 0] == 0.0
    jx, jy = mf.track_length([((-1.0, -1.0), (3.0, 3.0), 2.0)], g)     # cut at the grid's lines
    assert jx[0, 0] == pytest.approx(2.0 * math.sqrt(2) / math.sqrt(2)) and jx[0, 1] == pytest.approx(0.0)
    assert jy[0, 0] == jx[0, 0]
    # a collimated beam of width 1 straight up reads P / W in every cell it fills
    s = Scene()
    s.ray_density = 20.0
    up = Beam(s, {"p1": {"x": 0.5, "y": 0.0}, "p2": {"x": -0.5, "y": 0.0}, "brightness": 1.0})
    up.name = "up"
    s.add_object(up)
    segs, emitted = mf._trace(s, 1, 100_000)
    jx, jy = mf.track_length(segs, mf.Grid(-0.4, 0.4, 0.1, 1.1, 4, 5))
    assert np.allclose(jy, emitted["up"] / 1.0) and np.allclose(jx, 0.0, atol=1e-12)


@pytest.fixture(scope="module")
def strip():
    s = Scene()
    _beam(s, (0.5, 0.0), (-0.5, 0.0), "AB", 5.0)
    grid = mf.Grid(-1.5, 1.5, 0.05, 2.05, 24, 16)
    return mf.measure_vector_flux(s, grid)


@pytest.mark.validation
def test_a_lambertian_strip_measures_its_analytic_field(strip):
    assert strip.random_sources and strip.seeds == (1, 2)
    lstar = mf.lstar_of_beam(strip.emitted["AB"], 1.0)
    design = LambertianSegments([[[-0.5, 0.0], [0.5, 0.0]]])
    ax, ay = mf.analytic_on(strip.grid, lambda p: tuple(float(v) for v in vector_flux(design, p)))
    diff = np.hypot(strip.jx - lstar * ax, strip.jy - lstar * ay)
    ratio = math.sqrt((diff ** 2).mean()) / math.sqrt((strip.noise ** 2).mean())
    assert ratio < 1.5, ratio                                         # 0.84: the difference is the noise
    assert strip.at(0.0, 1.0)[1] == pytest.approx(lstar * float(vector_flux(design, (0.0, 1.0))[1]), rel=0.05)


@pytest.mark.validation
def test_the_divergence_is_zero_within_its_noise(strip):
    div, sigma = mf.divergence(strip)
    z = div / sigma
    assert math.sqrt((z ** 2).mean()) < 1.5 and (np.abs(z) < 3).mean() > 0.95


@pytest.mark.validation
def test_the_irradiance_is_j_dot_n_as_the_book_draws_it():
    """Field Theory Fig. 3.15: a Lambertian strip of 20, the irradiance at 50, normalised."""
    s = Scene()
    _beam(s, (10.0, 0.0), (-10.0, 0.0), "strip", 2.0)
    xs, counted = mf.crossing_profile(s, (-100.0, 50.0), (100.0, 50.0), 40)
    xs = xs - 100.0
    j_n = np.array([(x + 10) / math.hypot(x + 10, 50) - (x - 10) / math.hypot(x - 10, 50) for x in xs])
    counted, j_n = counted / np.interp(0.0, xs, counted), j_n / j_n.max()
    assert np.abs(counted - j_n).max() < 0.1                          # the trace's noise, 40 bins
    for x, book in ((-75, 0.15), (-50, 0.35), (50, 0.35), (75, 0.15)):  # read off the book's figure
        assert float(np.interp(x, xs, j_n)) == pytest.approx(book, abs=0.03)
        assert float(np.interp(x, xs, counted)) == pytest.approx(book, abs=0.05)


def _lit(make, shift=0.0, density=10.0):
    """An element lit from its receiver by a Lambertian beam into it; ``shift`` rebuilds its right
    mirror with its vertex moved along x (a mirror off its flow line)."""
    s = Scene()
    element = make(s)
    if shift:
        m = element.mirrors[1]
        args = {k: v for k, v in m._construction_args.items() if k != "scene"}
        args["vertex"] = (m.vertex[0] + shift, m.vertex[1])
        element.mirrors[1] = type(m)(s, **args)
    for m in element.mirrors:
        s.add_object(m)
    a, b = element.receiver
    _beam(s, b, a, "R", density)
    return s, element


def _disturbance(make, shift=0.0):
    s, e = _lit(make, shift)
    left, right = e.mirrors
    pts = [p for m in e.mirrors for p in m.sample_points(50)]
    grid = mf.Grid(min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts), 20, 30)
    field = mf.measure_vector_flux(s, grid)
    outline = sorted(left.sample_points(200), key=lambda p: p[1]) + sorted(right.sample_points(200), key=lambda p: -p[1])
    region = list(Polygon(outline).buffer(-0.05).exterior.coords)
    lstar = mf.lstar_of_beam(field.emitted["R"], math.dist(*e.receiver))
    return mf.mirror_disturbance(field, LambertianSegments.from_dict(e.design_field()), region, lstar)


@pytest.mark.validation
def test_an_ideal_flow_line_mirror_does_not_disturb_its_design_field():
    """C-FIELD-04."""
    cpc = _disturbance(lambda s: CPC(s, 1.0, 20.0, name="cpc"))
    trumpet = _disturbance(lambda s: Trumpet(s, 2.0, 0.6, 3.0, name="tr"))
    assert cpc.cells > 300 and cpc.ratio < 1.5 and cpc.relative < 0.03, cpc.as_dict()        # 1.12
    assert trumpet.cells > 200 and trumpet.ratio < 1.5 and trumpet.relative < 0.03, trumpet.as_dict()   # 0.79
    moved = _disturbance(lambda s: CPC(s, 1.0, 20.0, name="cpc"), shift=0.1)
    assert moved.ratio > 3.0, moved.as_dict()                          # 3.8: off its flow line
    assert moved.worst[1] < 1.0                                        # worst near the receiver, by the gap


def test_refusals_say_why():
    with pytest.raises(mf.MeasuredFieldError, match="two different seeds"):
        mf.measure_vector_flux(Scene(), mf.Grid(0, 1, 0, 1, 1, 1), seeds=(1,))
    with pytest.raises(mf.MeasuredFieldError, match="at least one cell"):
        mf.Grid(0, 1, 0, 1, 0, 1)
    s = Scene()
    s.ray_density = 5.0
    fixed = Beam(s, {"p1": {"x": 0.5, "y": 0.0}, "p2": {"x": -0.5, "y": 0.0}, "brightness": 1.0,
                     "lambert": True, "emisAngle": 180})
    fixed.name = "fixed"
    s.add_object(fixed)
    field = mf.measure_vector_flux(s, mf.Grid(-1, 1, 0.1, 1.1, 4, 4))
    assert not field.random_sources and float(field.noise.max()) == 0.0
    design = LambertianSegments([[[-0.5, 0.0], [0.5, 0.0]]])
    with pytest.raises(mf.MeasuredFieldError, match="no random source"):
        mf.mirror_disturbance(field, design, [(-1, 0), (1, 0), (1, 1), (-1, 1)], 1.0)
    rand = Scene()
    _beam(rand, (0.5, 0.0), (-0.5, 0.0), "AB", 2.0)
    field = mf.measure_vector_flux(rand, mf.Grid(-1, 1, 0.1, 1.1, 4, 4))
    with pytest.raises(mf.MeasuredFieldError, match="no cell"):
        mf.mirror_disturbance(field, design, [(0, 0.2), (0.01, 0.2), (0.01, 0.21)], 1.0)
