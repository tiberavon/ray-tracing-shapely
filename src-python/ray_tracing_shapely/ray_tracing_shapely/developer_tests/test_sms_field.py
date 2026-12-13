"""
Python-specific module: test sms field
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
The field of an SMS lens from its own edge rays, and its refractive disturbance (C-FIELD-09)
===============================================================================
- J below the Example 9.1 lens, from the lens's edge rays, nothing traced,
  against the field measured from traces (Fresnel reflection off: the
  design's field is the lossless one), within the estimator's noise;
- on the axis J points straight down; a point by the receiver's edge is lit
  through the rim (E1's light reaches it only there);
- across the exit surface J.N is the same on both sides (étendue is
  conserved) to round-off; the field is bent nowhere on the axis, and by
  opposite angles either side of it.
===============================================================================
"""

import copy
import math

import pytest

from ray_tracing_shapely.analysis import measured_field as mf
from ray_tracing_shapely.analysis.sms_field import SMSField, refractive_disturbance
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.curved_glass import CurvedGlass
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

E1, E2 = (-1.0, 2.0), (1.0, 2.0)


@pytest.fixture(scope="module")
def lens():
    return RRLens(Scene(), E1, E2, (-0.5, -2.0), (0.5, -2.0), seed_n_angle_deg=303.3, seed_x_angle_deg=42.7,
                  name="lens")


@pytest.fixture(scope="module")
def field(lens):
    return SMSField(lens, (E1, E2), 1.5)


@pytest.mark.validation
def test_the_field_from_the_edge_rays_is_the_measured_one(lens, field):
    s = Scene()
    s.ray_density = 6.0
    glass = CurvedGlass(s, {"path": copy.deepcopy(lens.path), "refIndex": 1.5, "partialReflect": False})
    glass.name = "lens"
    s.add_object(glass)
    beam = Beam(s, {"p1": {"x": E1[0], "y": E1[1]}, "p2": {"x": E2[0], "y": E2[1]}, "brightness": 1.0,
                    "lambert": True, "emisAngle": 180, "random": True})
    beam.name = "E"
    s.add_object(beam)
    grid = mf.Grid(-0.3, 0.3, -1.85, -1.35, 4, 3)
    m = mf.measure_vector_flux(s, grid, seeds=(1, 2, 3, 4))
    lstar = mf.lstar_of_beam(m.emitted["E"], 2.0)
    xs, ys = grid.centres()
    worst = 0.0
    for i in range(grid.ny):
        for j in range(grid.nx):
            P = (float(xs[i, j]), float(ys[i, j])) if getattr(xs, "ndim", 1) == 2 else (float(xs[j]), float(ys[i]))
            J = field.vector_flux(P)
            diff = math.hypot(J[0] * lstar - m.jx[i, j], J[1] * lstar - m.jy[i, j])
            worst = max(worst, diff / (m.noise[i, j] + 0.02 * math.hypot(*J) * lstar))
    assert worst < 4.0


def test_on_the_axis_j_points_down_and_by_the_receiver_the_rim_bounds_the_light(field):
    J = field.vector_flux((0.0, -1.5))
    assert J[0] == pytest.approx(0.0, abs=1e-9) and J[1] < 0
    wins = field.edge_rays((0.0, -1.5))
    assert len(wins) == 1 and wins[0][0] == pytest.approx((-wins[0][1][0], wins[0][1][1]), abs=1e-6)
    side = field.vector_flux((0.3, -1.8))
    assert side is not None and side[0] > 0                              # past the axis, the light leans out


def test_across_the_exit_surface_flux_is_conserved_and_the_bend_is_odd(field):
    d = refractive_disturbance(field, samples=21)
    assert d["max_flux_mismatch"] < 1e-12                               # étendue across a refraction
    rows = d["points"]
    assert len(rows) >= 15
    mid = min(rows, key=lambda r: abs(r["point"][0]))
    assert abs(mid["point"][0]) < 1e-9 and abs(mid["bend_deg"]) < 1e-9
    by_x = {round(r["point"][0], 9): r["bend_deg"] for r in rows}
    for x, bend in by_x.items():
        if -x in by_x and x != 0:
            assert bend == pytest.approx(-by_x[-x], abs=1e-9)
    assert d["max_bend_deg"] > 1.0                                       # this lens is not quasipotential
