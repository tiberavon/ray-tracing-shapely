"""
Python-specific module: test periodic Köhler channels and the pitch sweep (C-KOH-06, C-MFG-03)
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

What is checked, on cases whose answer is known (a COB integrator's pitch traded against its cycle is the
Köhler pitch notebook's):
- A beam at infinity: every channel is the same, one pitch wide, its junctions on two flat bases, its
  lenticulations closed (eq. 12.1, 12.2), its étendue 2 p sin α in and out, and the distance between the arrays
  the closed form p (1 - s^2) / (2 s), s = sin α / n, so the plate scales with the pitch; the junctions' share
  of the étendue doubles when the pitch halves.
- A finite emitter: a flat periodic pair's image leaves its partner a channel or two off the axis, refused
  with why; the refusals; the lens round-trips through a scene file.
- The pitch sweep's rows: channels, thickness, wall, cycle and gap loss per pitch, consistent; traced, the
  shape change against the first pitch; a pitch that does not divide the aperture refused.
"""

import json
import math

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.thinning import ThinningError, pitch_sweep
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.prisms.kohler import (KohlerError, PeriodicKohlerLens, periodic_channel,
                                                                periodic_march)

ALPHA, N = 10.0, 1.5
S = math.sin(math.radians(ALPHA)) / N


def _lens(pitch, count=3, w=0.004):
    return PeriodicKohlerLens.for_beam(Scene(), ALPHA, (0.0, 0.6), pitch, count, w, N, name="k")


@pytest.mark.validation
def test_every_channel_is_the_same_and_the_plate_scales_with_the_pitch():
    a, b = _lens(0.2), _lens(0.1, count=6)
    for lens, p in ((a, 0.2), (b, 0.1)):
        assert lens.separation == pytest.approx(p * (1 - S * S) / (2 * S), rel=2e-4)       # U1 = U2, closed form
        for c in lens.march.channels:
            assert c.p2[0] - c.p1[0] == pytest.approx(p, abs=1e-12) and c.p1[1] == 0.6 and c.p2[1] == 0.6
            assert c.q1[1] == pytest.approx(0.6 - lens.separation, abs=1e-12)
            assert c.residual < 1e-9                                                         # eq. 12.1, 12.2
            assert c.u1 == pytest.approx(2 * p * math.sin(math.radians(ALPHA)), rel=2e-4)
            assert c.u3 == pytest.approx(c.u1, rel=2e-4)
        assert max(abs(m) for m in lens.mismatch) < 1e-6
    assert b.separation / a.separation == pytest.approx(0.5, rel=1e-4)
    assert b.report()["blend_share"] / a.report()["blend_share"] == pytest.approx(2.0, rel=0.02)
    assert a.report()["pitch"] == 0.2 and json.dumps(a.report())


def test_a_finite_emitter_is_refused_off_the_axis():
    E, R = ((-0.4, 2.0), (0.4, 2.0)), ((-0.5, -2.5), (0.5, -2.5))
    with pytest.raises(KohlerError, match="outside its partner"):
        periodic_march(E, R, (0.0, 0.6), (0.0, -0.6), 0.2, 6)
    with pytest.raises(KohlerError, match="positive"):
        periodic_channel(E, R, (0.0, 0.6), (0.0, -0.6), 0.0)
    with pytest.raises(KohlerError, match="at least one"):
        periodic_march(E, R, (0.0, 0.6), (0.0, -0.6), 0.2, 0)
    with pytest.raises(KohlerError, match="half-angle"):
        PeriodicKohlerLens.for_beam(Scene(), 0.0, (0.0, 0.6), 0.2, 2, 0.004)


def test_the_lens_round_trips_through_a_scene_file():
    s = Scene()
    s.add_object(PeriodicKohlerLens.for_beam(s, ALPHA, (0.0, 0.6), 0.2, 2, 0.004, N, name="k"))
    back = sf.scene_from_dict(sf.scene_to_dict(s))
    assert type(back.objs[0]).__name__ == "PeriodicKohlerLens" and back.objs[0].path == s.objs[0].path


def test_the_pitch_sweep_s_rows_and_refusals():
    """The exact parts of `test_the_pitch_sweep` (its thickness ratios and cycle times are that test's)."""
    scale = mfg.PhysicalScale.from_lengths("aperture", "15 mm", 2.0)
    sw = pitch_sweep([1.0, 0.5, 0.25], aperture=2.0, half_angle_deg=15.0, blend_width=0.01, scale=scale,
                     material="PMMA", trace=False)
    assert [r.channels for r in sw.rows] == [2, 4, 8] and all(r.shape is None for r in sw.rows)
    assert [r.wall_mm for r in sw.rows] == sorted((r.wall_mm for r in sw.rows), reverse=True)
    assert [r.gap_loss for r in sw.rows] == sorted(r.gap_loss for r in sw.rows)
    traced = pitch_sweep([1.0, 0.5], aperture=2.0, half_angle_deg=15.0, blend_width=0.01, scale=scale,
                         material="PMMA", density=1.0, seeds=(1, 2), bins=12)
    assert traced.rows[0].power == 1.0 and traced.rows[0].shape["max"] == 0.0      # the reference row
    assert set(traced.rows[1].shape) == {"max", "rms", "rms_noise"}
    json.dumps(traced.as_dict())
    assert "gap loss" in traced.describe()
    with pytest.raises(ThinningError, match="does not divide"):
        pitch_sweep([0.3], aperture=2.0, half_angle_deg=15.0, blend_width=0.01, scale=scale, material="PMMA")
    with pytest.raises(ThinningError, match="at least one"):
        pitch_sweep([], aperture=2.0, half_angle_deg=15.0, blend_width=0.01, scale=scale, material="PMMA")


@pytest.mark.validation
def test_the_pitch_sweep():
    scale = mfg.PhysicalScale.from_lengths("aperture", "15 mm", 2.0)
    sw = pitch_sweep([1.0, 0.5, 0.25], aperture=2.0, half_angle_deg=15.0, blend_width=0.01, scale=scale,
                     material="PMMA", trace=False)
    assert [r.channels for r in sw.rows] == [2, 4, 8]
    t = [r.thickness_mm for r in sw.rows]
    assert t[1] / t[0] == pytest.approx(0.5, rel=0.02) and t[2] / t[1] == pytest.approx(0.5, rel=0.02)
    assert [r.wall_mm for r in sw.rows] == sorted((r.wall_mm for r in sw.rows), reverse=True)
    assert sw.rows[2].cycle_s[1] < sw.rows[0].cycle_s[1]
    assert [r.gap_loss for r in sw.rows] == sorted(r.gap_loss for r in sw.rows)
    assert all(r.shape is None for r in sw.rows)
    traced = pitch_sweep([1.0, 0.5], aperture=2.0, half_angle_deg=15.0, blend_width=0.01, scale=scale,
                         material="PMMA", density=1.0, seeds=(1, 2), bins=12)
    assert traced.rows[0].power == 1.0 and traced.rows[0].shape["max"] == 0.0
    assert traced.rows[1].power > 0.9 and set(traced.rows[1].shape) == {"max", "rms", "rms_noise"}
    json.dumps(traced.as_dict())
    assert "gap loss" in traced.describe()
    with pytest.raises(ThinningError, match="does not divide"):
        pitch_sweep([0.3], aperture=2.0, half_angle_deg=15.0, blend_width=0.01, scale=scale, material="PMMA")
    with pytest.raises(ThinningError, match="at least one"):
        pitch_sweep([], aperture=2.0, half_angle_deg=15.0, blend_width=0.01, scale=scale, material="PMMA")
