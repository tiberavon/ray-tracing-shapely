"""
Python-specific module: test etendue dilution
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
Map C, the etendue dilution, on an ideal and a truncated CPC
===============================================================================
A Lambertian die on a CPC's receiver, rays uniform in (x, p), traced to the
aperture and cut into tubes:
- C-FIELD-03: the full CPC reads a window dilution of 1 and no light outside
  the ideal window in any tube, the window being +-sin(theta), found from the
  source's etendue alone; truncated CPCs read above 1, more the shorter, with
  light outside the window in every tube, most in the outer ones at 0.7;
- Liouville: the cells the light covers at the aperture are the cells it
  covered at the source, ideal or truncated (the conservation check);
- the local outline is 1 for the ideal CPC and above it for the truncated;
- a Lambertian Beam, the core's own source, gives the same window;
- the refusals: a point source, a source off one line, a receiver that is not
  a detector; the badges in the sculpt layer carry each tube's value.
===============================================================================
"""

import json
import math

import pytest

from ray_tracing_shapely.analysis.dilution import DilutionError, map_c
from ray_tracing_shapely.analysis.flux_tubes import TubeSettings, partition
from ray_tracing_shapely.analysis.sculpt_layer import draw_sculpt_layer
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.core.svg_renderer import SVGRenderer
from ray_tracing_shapely.optical_elements.flowline import CPC
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource

TH = 15.0
M = 80                                   # rays across the die and across its angles: M * M rays


def cpc_scene(truncation, source="grid"):
    scene = Scene()
    cpc = CPC(scene, 1.0, TH, truncation=truncation)
    for m in cpc.mirrors:
        scene.add_object(m)
    (D, C), (A, B) = cpc.aperture, cpc.receiver
    # Light leaving upward crosses C -> D from its left: counted positive (C-DET-01).
    exit_ = Detector(scene, {"p1": {"x": C[0], "y": C[1]}, "p2": {"x": D[0], "y": D[1]}})
    exit_.name = "exit"
    scene.add_object(exit_)
    if source == "grid":
        points, directions = [], []
        for i in range(M):                      # x outer: tubes are slabs of the die
            x = A[0] + (B[0] - A[0]) * (i + 0.5) / M
            for j in range(M):
                p = -1.0 + 2.0 * (j + 0.5) / M
                points.append((x, 1e-9))
                directions.append((p, math.sqrt(1.0 - p * p)))
        src = RaySetSource.from_rays(scene, points, directions, [1.0] * len(points))
    elif source == "beam":
        # A beam's angular step is 2 pi / (500 * density): 25 angles here; length_scale sets
        # its positions, 50 across the die.
        scene.ray_density = 0.1
        scene.length_scale = 0.002
        src = Beam(scene, {"p1": {"x": B[0], "y": 1e-9}, "p2": {"x": A[0], "y": 1e-9},
                           "emisAngle": 179.0, "lambert": True})
    else:
        src = PointSource(scene, {"x": 0.0, "y": 1e-3})
    src.name = "die"
    scene.add_object(src)
    return scene, cpc


def cut(truncation, source="grid", tubes=8):
    scene, cpc = cpc_scene(truncation, source)
    ts = partition(scene, receiver="exit", settings=TubeSettings(tubes=tubes, max_rays=3_000_000))
    return scene, cpc, ts, map_c(scene, ts)


@pytest.fixture(scope="module")
def ideal():
    return cut(1.0)


@pytest.fixture(scope="module")
def truncated():
    return {t: cut(t) for t in (0.7, 0.5)}


@pytest.mark.validation
def test_the_ideal_cpc_dilutes_nothing(ideal):
    _, cpc, ts, mc = ideal
    s = mc.source("die")
    # Measured at M = 60, 80, 100: 0.995, 0.998, 0.998; the window found from U alone is +-sin(theta).
    assert s.window_dilution == pytest.approx(1.0, abs=0.01)
    assert s.ideal_half_window == pytest.approx(math.sin(math.radians(TH)), rel=0.01)
    assert s.exit_width == pytest.approx(cpc.aperture_width, rel=0.02)
    assert all(t.outside_share == 0.0 for t in mc.tubes)
    assert len(mc.tubes) == 8
    assert s.outline[16] == pytest.approx(1.0, abs=0.01)
    assert s.source_fill == 1.0


@pytest.mark.validation
def test_a_truncated_cpc_dilutes_and_says_where(truncated):
    windows = {}
    for t, (_, _, _, mc) in truncated.items():
        s = mc.source("die")
        windows[t] = s.window_dilution
        # Measured at M = 60, 80, 100: 1.18-1.26 at 0.7, 1.45-1.52 at 0.5 (the extreme rays set it).
        assert s.window_dilution > (1.15 if t == 0.7 else 1.4)
        assert s.outline[16] > 1.03
        shares = [tube.outside_share for tube in mc.tubes]
        assert all(v > 0.0 for v in shares)
    assert windows[0.5] > windows[0.7]
    shares = [tube.outside_share for tube in truncated[0.7][3].tubes]
    assert shares[0] > shares[3] and shares[-1] > shares[4]            # the outer tubes spoil most


@pytest.mark.validation
def test_liouville_the_covered_cells_are_kept(ideal, truncated):
    # The ideal CPC's light covers a box at both ends: exactly the same cells. A truncated CPC's is
    # sheared, and coarse cells along its edge read it within about 12 % (measured at M = 60-100):
    # a check of the trace and the sampling, not of the design.
    assert ideal[3].source("die").conserved[16] == pytest.approx(1.0, abs=1e-9)
    for _, _, ts, mc in truncated.values():
        s = mc.source("die")
        assert s.conserved[16] == pytest.approx(1.0, abs=0.15)
        assert s.rays_per_cell[16] == pytest.approx(M * M / 256)


@pytest.mark.validation
def test_a_lambertian_beam_gives_the_same_window():
    _, _, _, mc = cut(1.0, source="beam", tubes=4)
    s = mc.source("die")
    assert s.window_dilution == pytest.approx(1.0, abs=0.03)
    assert all(t.outside_share == pytest.approx(0.0, abs=1e-3) for t in mc.tubes)


def test_the_result_is_json_and_the_badges_carry_it(ideal):
    scene, _, ts, mc = ideal
    json.dumps(mc.as_dict())
    renderer = SVGRenderer(width=400, height=600, viewbox=(-3, -1, 6, 11))
    draw_sculpt_layer(renderer, scene, tubes=ts, map_c=mc)
    svg = renderer.to_string()
    assert svg.count('class="sculpt-map-c"') == 8
    assert 'data-map-c="0"' in svg


def test_refusals(ideal):
    with pytest.raises(DilutionError, match="is a point"):
        cut(1.0, source="point", tubes=2)
    scene, _, ts, _ = ideal
    empty = Scene()
    with pytest.raises(DilutionError, match="no line detector"):
        map_c(empty, ts)
    with pytest.raises(DilutionError, match="whole numbers"):
        map_c(scene, ts, cells=(0,))
