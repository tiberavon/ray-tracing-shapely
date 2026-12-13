"""
Python-specific module: test the Köhler views -- channels traced, their phase-space cells, the superposed patches, the pattern's shape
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
What a Köhler lens is for, measured (Chaves section 12.1-12.2, Fig. 12.17;
Field Theory section 3.4), `C-KOH-03` and `C-KOH-04`
===============================================================================
- the report: each channel of Example 12.1's lens takes the share of the
  light its étendue gives it, and keeps most of it;
- the cells: a point source moved across the integration area moves the
  angles each channel's light reaches the receiver with, not where on the
  receiver it lands (the quarter turn of Fig. 12.17);
- the superposed patches: the irradiance predicted from the lit parts of the
  exit lenticulations, in the trace's units, against the trace; never one
  without the other;
- the pattern's shape: a small source moved across Example 9.1's
  integration area (and so two dies), through the RR lens and through the
  same lens with Köhler channels;
- the lenses' scene-file round trip, which the measuring tools copy scenes by.
===============================================================================
"""

import json
import math
import re

import numpy as np
import pytest

from ray_tracing_shapely.analysis import kohler_view as kv
from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.misalignment import PatternSweep, pattern_sweep
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.core.svg_renderer import SVGRenderer
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerChannelledLens, KohlerLens
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

# Example 12.1 (Chaves section 12.8)
E1, E2 = (-0.4, 2.0), (0.4, 2.0)
R1, R2 = (-0.5, -2.5), (0.5, -2.5)
BLEND = 0.004

# Example 9.1's RR lens (Chaves section 9.2), as `test_kohler_optic.py`
F1, F2 = (-1.0, 2.0), (1.0, 2.0)
G1, G2 = (-0.5, -2.0), (0.5, -2.0)


def _lens(scene):
    return KohlerLens(scene, E1, E2, R1, R2, (0.0, 0.6), (0.0, -0.6), blend_width=BLEND, n=1.5, name="k",
                      partial_reflect=False)


def _beam(scene, a, b):
    return Beam(scene, {"p1": {"x": a[0], "y": a[1]}, "p2": {"x": b[0], "y": b[1]}, "brightness": 1.0,
                        "lambert": True, "emisAngle": 179.9, "random": True})


def _scene(a=E1, b=E2, density=4.0):
    s = Scene()
    s.ray_density = density
    lens = _lens(s)
    s.add_object(lens)
    s.add_object(_beam(s, a, b))
    return s, lens


# --- the round trip the measuring tools rely on ---------------------------------------------------

def test_the_lenses_round_trip_through_a_scene_file():
    """`measured_field` traces a copy made through the scene file: a Köhler lens is a recipe, with its
    partial reflection an argument, and a channelled lens writes the lens it is built on as its own."""
    s, lens = _scene()
    again = sf.scene_from_dict(sf.scene_to_dict(s))
    assert again.objs[0].serialize() == lens.serialize() and again.objs[0].partialReflect is False
    s = Scene()
    base = RRLens(Scene(), F1, F2, G1, G2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7)
    s.add_object(KohlerChannelledLens(s, base, F1, F2, G1, G2, blend_width=BLEND, name="kc"))
    data = sf.scene_to_dict(s)
    assert data["objects"][0]["args"]["base"]["$recipe"] == "RRLens"
    json.dumps(data)
    assert sf.scene_from_dict(data).objs[0].serialize() == s.objs[0].serialize()
    # the lens records the base as it was given; one moved before is not what its recipe builds
    base.move(0.0, 0.1)
    s = Scene()
    s.add_object(KohlerChannelledLens(s, base, (-1.0, 2.1), (1.0, 2.1), (-0.5, -1.9), (0.5, -1.9),
                                      blend_width=BLEND, name="kc"))
    with pytest.raises(sf.SceneFileError, match="moved or edited after it was built"):
        sf.scene_to_dict(s)


# --- the report ----------------------------------------------------------------------------------

@pytest.mark.validation
def test_each_channel_takes_its_etendue_and_keeps_most_of_it():
    s, lens = _scene(density=8.0)
    report = kv.channel_report(lens, kv.channel_passages(s, lens, seed=1))
    json.dumps(report)
    rows = {r["channel"]: r for r in report["channels"]}
    assert sorted(rows) == [-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6]
    assert sum(r["etendue_share"] for r in rows.values()) == pytest.approx(1.0, abs=1e-12)
    assert rows[1]["u1"] == pytest.approx(0.185883, abs=1e-6) and rows[-1]["u3"] == rows[1]["u3"]
    for r in rows.values():
        assert r["traced_share"] == pytest.approx(r["etendue_share"], abs=0.02)
    # first entries only: 7-9% of the channelled light changes channel (measured 0.069-0.085), and
    # of the light kept, 96% lands on R1R2
    assert 0.03 < report["crosstalk"] < 0.15
    assert report["kept_on_receiver"] > 0.9
    assert report["outside_channels_traced_share"] == 0.0
    assert kv.channel_report(lens)["traced"] is False


def test_the_report_cells_and_patches_of_a_coarse_trace():
    """The form of each view on a coarse trace (the numbers are the validation tests')."""
    s, lens = _scene(density=1.0)
    passages = kv.channel_passages(s, lens, seed=1)
    report = kv.channel_report(lens, passages)
    assert report["traced"] is True and json.dumps(report)
    rows = {r["channel"]: r for r in report["channels"]}
    assert sorted(rows) == [-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6]
    assert sum(r["etendue_share"] for r in rows.values()) == pytest.approx(1.0, abs=1e-12)
    assert sum(r["traced_share"] for r in rows.values()) + report["outside_channels_traced_share"] \
        + report["beyond_channels_traced_share"] == pytest.approx(1.0, abs=1e-12)
    cells = kv.channel_cells(lens, passages)
    assert sorted(cells) == sorted(rows)
    assert set(json.loads(json.dumps(cells[1].as_dict()))) == {"channel", "input", "output"}
    p = kv.patch_prediction(lens, s, bins=8, seeds=(1, 2))
    d = json.loads(json.dumps(p.as_dict()))
    assert len(p.x) == 8 and p.dx == pytest.approx(p.x[1] - p.x[0], abs=1e-12)
    assert p.predicted_power == pytest.approx(float(np.sum(p.predicted)) * p.dx, rel=1e-12)
    assert p.traced_power == pytest.approx(float(np.sum(p.traced)) * p.dx, rel=1e-12)
    assert np.array_equal(p.difference, p.traced - p.predicted)
    assert {"aberration_share", "noise_share"} <= set(d)


# --- the cells: the quarter turn -----------------------------------------------------------------

@pytest.mark.validation
def test_a_point_source_moved_moves_the_angles_not_the_landing():
    """Across the middle half of the integration area (x = -0.2, 0, 0.2): each inner channel's light
    lands on R1R2 wherever the source is, while the angles it arrives at move with the source.
    Measured (density 20): channel 1's x-extent (5-95 %) from (-0.48, 0.44) to (-0.40, 0.38), its mean
    angle from -7.7 to -2.3 degrees; an imaging lens would move its spot by about half the receiver."""
    cells = {}
    for x in (-0.2, 0.0, 0.2):
        s = Scene()
        s.ray_density = 12.0
        lens = _lens(s)
        s.add_object(lens)
        s.add_object(PointSource(s, {"x": x, "y": 2.0, "brightness": 1.0}))
        cells[x] = kv.channel_cells(lens, kv.channel_passages(s, lens))
    width = R2[0] - R1[0]
    for k in (-2, -1, 1, 2):
        out = [cells[x][k].output for x in cells]
        for end in (0, 1):
            ends = [o.x_extent[end] for o in out]
            assert max(ends) - min(ends) < 0.2 * width, (k, end, ends)
        centred = cells[0.0][k].output.x_extent
        assert abs(centred[0] - R1[0]) < 0.15 * width and abs(centred[1] - R2[0]) < 0.15 * width
        # the input cell is the entrance lenticulation, whatever the source
        assert all(abs(cells[x][k].input.x_extent[1] - cells[0.0][k].input.x_extent[1]) < 0.05 for x in cells)
    for k in (-1, 1):
        means = [cells[x][k].output.theta_mean for x in (-0.2, 0.0, 0.2)]
        assert means == sorted(means) and means[2] - means[0] > 3.0, means
    json.dumps(cells[0.0][1].as_dict())


# --- the superposed patches (C-KOH-04) -----------------------------------------------------------

@pytest.mark.validation
def test_the_patch_prediction_against_the_trace():
    s, lens = _scene()
    p = kv.patch_prediction(lens, s, bins=20, seeds=(1, 2, 3))
    json.dumps(p.as_dict())
    # every exit lenticulation lit whole: the prediction is L* times the channels' étendue on R1R2
    assert p.predicted_power == pytest.approx(p.lstar * lens.etendue, rel=0.03)
    assert np.all(p.predicted[(p.x < R1[0] - 0.04) | (p.x > R2[0] + 0.04)] == 0.0)
    # traced: 95 % of it (crosstalk lands off the receiver); within an aberration share of 0.25
    # (measured 0.18, of which the seeds' noise 0.06)
    assert 0.85 < p.traced_power / p.predicted_power < 1.0
    assert p.aberration_share < 0.25 and p.noise_share < p.aberration_share


@pytest.mark.validation
def test_a_source_on_one_side_lights_the_other_side_of_each_exit_lenticulation():
    """The entrance lenticulation images the source onto the exit one inverted: the right half of the
    integration area lights the left half of every exit lenticulation, either side of the axis."""
    s, lens = _scene(a=(0.0, 2.0), b=E2)
    p = kv.patch_prediction(lens, s, bins=20, seeds=(1, 2))
    q1, q2 = lens.march.channels[0].q1, lens.march.channels[0].q2
    a, b = sorted(p.lit[1])
    assert a[0] == pytest.approx(q1[0], abs=1e-9) and 0.3 * q2[0] < b[0] < 0.7 * q2[0]
    a, b = sorted(p.lit[-1])
    assert a[0] == pytest.approx(-q2[0], abs=0.005) and -0.7 * q2[0] < b[0] < -0.3 * q2[0]   # E2's image
    assert p.predicted_power == pytest.approx(0.5 * p.lstar * lens.etendue, rel=0.1)
    assert p.aberration_share < 0.3


def test_a_prediction_is_never_alone():
    x = np.linspace(0.0, 1.0, 4)
    with pytest.raises(ValueError, match="never alone"):
        kv.PatchPrediction(x, np.ones(4), None, np.zeros(4), 1.0)
    with pytest.raises(ValueError, match="same 4 bins"):
        kv.PatchPrediction(x, np.ones(4), np.ones(3), np.zeros(4), 1.0)
    with pytest.raises(ValueError, match="not finite"):
        kv.PatchPrediction(x, np.ones(4), np.array([1.0, np.nan, 1.0, 1.0]), np.zeros(4), 1.0)
    s = Scene()
    lens = _lens(s)
    s.add_object(lens)
    with pytest.raises(ValueError, match="exactly one Lambertian beam"):
        kv.patch_prediction(lens, s)


def test_the_layer_draws_each_patch_and_both_profiles():
    s, lens = _scene(density=2.0)
    p = kv.patch_prediction(lens, s, bins=10, seeds=(1, 2))
    renderer = SVGRenderer(width=400, height=600, viewbox=(-1.5, -3.5, 3.0, 6.0))
    counts = kv.draw_kohler_layer(renderer, lens, p)
    svg = renderer.to_string()
    assert counts == {"junctions": 22, "patches": 12, "profile_points": 10}
    patches = re.findall(r'class="kohler-patch"[^>]*data-channel="(-?\d+)"', svg)
    assert sorted(map(int, patches)) == [-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6]
    points = re.findall(r'data-predicted="([^"]+)" data-traced="([^"]+)"', svg)
    assert [float(t) for _, t in points] == pytest.approx(p.traced.tolist(), rel=1e-5)


# --- the pattern's shape (C-KOH-03) --------------------------------------------------------------

WIDTH = 0.25        # the small source moved across Example 9.1's integration area


def _maker(build, density):
    def make(v):
        s = Scene()
        s.ray_density = density
        s.add_object(build(s))
        s.add_object(_beam(s, (v - WIDTH / 2, 2.0), (v + WIDTH / 2, 2.0)))
        return s
    return make


def _rr(scene):
    return RRLens(scene, F1, F2, G1, G2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="rr")


def _channelled(scene):
    return KohlerChannelledLens(scene, _rr(Scene()), F1, F2, G1, G2, blend_width=BLEND, name="k")


@pytest.mark.validation
def test_the_pattern_keeps_its_shape_through_the_channels_not_the_bare_lens():
    """A source an eighth of the integration area wide, centred, then moved 0.6 either way: the RR lens
    images it, and its spot crosses the receiver; with Köhler channels the pattern keeps its shape. The
    two moved sources are also two dies: the shape difference between them is the colour
    non-uniformity.

    Measured, rms of |E/Ē - E₀/Ē₀| over 10 bins: the RR lens 2.2-2.3 (dies 2.5-2.6), its noise 0.4-0.8;
    with channels 0.52-0.68 (dies 0.54-0.60), as large as its noise at this density (0.54-0.69). At
    density 4 with three seeds: 0.37 against noise 0.20, the RR lens 2.1."""
    receiver = (G2, G1)                          # counted going down
    bare = pattern_sweep(_maker(_rr, 2.0), (0.0, -0.6, 0.6), receiver, bins=10, seeds=(1, 2))
    kohler = pattern_sweep(_maker(_channelled, 2.0), (0.0, -0.6, 0.6), receiver, bins=10, seeds=(1, 2))
    json.dumps(kohler.as_dict())
    b, k = bare.shape_metric(), kohler.shape_metric()
    assert b["rms"] > 1.5 and b["rms"] > 2.5 * b["rms_noise"]
    assert k["rms"] < 0.4 * b["rms"] and k["rms"] < 1.5 * k["rms_noise"], (k, b)
    dies_bare = PatternSweep(bare.rows, 1).shape_difference(2)
    dies_kohler = PatternSweep(kohler.rows, 1).shape_difference(2)
    assert dies_kohler["rms"] < 0.4 * dies_bare["rms"], (dies_kohler, dies_bare)
    assert [r.power for r in kohler.rows] == pytest.approx([kohler.rows[0].power] * 3, rel=0.25)
