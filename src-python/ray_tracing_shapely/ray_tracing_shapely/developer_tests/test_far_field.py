"""
Python-specific module: tests of the far-field tally and its beam metrics (C-FAR-01)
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
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.far_field import (
    FarFieldTally,
    beam_metrics,
    chunk_noise,
    mw_cm2_at_1m,
    rms_against,
)


def _profile(intensity_of_theta, source_w: float = 1.0) -> FarFieldTally:
    """A tally whose rings hold intensity(theta centre) W/sr, spread evenly round the axis."""
    t = FarFieldTally.empty()
    flux = np.array([intensity_of_theta(th) for th in t.theta_deg]) * t.ring_solid_angles()
    t.flux = np.repeat(flux[:, None] / t.phi_bins, t.phi_bins, axis=1)
    t.source_w = source_w
    return t


def test_c_far_01_a_top_hat_gives_its_own_widths_efficiency_and_uniformity():
    t = _profile(lambda th: 2.0 if th < 10.0 else 0.0, source_w=1.0)
    m = beam_metrics(t, within_deg=10.0)
    within = 2.0 * 2.0 * math.pi * (1.0 - math.cos(math.radians(10.0)))
    assert m["forward_w"] == pytest.approx(within)
    assert m["within_w"] == pytest.approx(within)
    assert m["efficiency"] == pytest.approx(within)
    assert m["fwhm_deg"] == pytest.approx(20.0)                 # 50 % between the bins at 9.75 and 10.25 deg
    assert m["fw10_deg"] == pytest.approx(2 * (9.75 + 0.5 * 0.9))
    assert m["uniformity_rms"] == pytest.approx(0.0, abs=1e-12)
    assert m["peak_mw_cm2_1m"] == pytest.approx(0.2)            # 2 W/sr at 1 m
    assert m["on_axis_mw_cm2_1m"] == pytest.approx(0.2)
    assert not m["ring"] and not m["dark_centre"]


@pytest.mark.validation
def test_c_far_01_a_ring_and_a_dark_centre_are_flagged():
    t = _profile(lambda th: math.exp(-((th - 12.0) / 4.0) ** 2))
    m = beam_metrics(t)
    assert m["ring"] and m["dark_centre"]
    assert m["peak_deg"] == pytest.approx(12.0, abs=0.25)
    flat = beam_metrics(_profile(lambda th: math.exp(-(th / 12.0) ** 2)))
    assert not flat["ring"] and not flat["dark_centre"]


def test_c_far_01_nothing_is_binned_past_the_forward_hemisphere():
    t = FarFieldTally.empty()
    d = np.array([[0.0, 0.0, 1.0], [math.sin(0.3), 0.0, math.cos(0.3)], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]])
    t.add_rays(d, [1.0, 2.0, 4.0, 8.0])
    assert t.forward_w == pytest.approx(3.0)
    assert t.losses["backward"] == pytest.approx(12.0)          # at 90 deg and beyond: booked, never binned
    i = int(math.degrees(0.3) / 0.5)
    assert t.flux[i].sum() == pytest.approx(2.0)
    assert t.flux[i, 12] == pytest.approx(2.0)                  # phi 0: the bin starting at 0 deg
    # about another axis: +x, the same rays
    u = FarFieldTally.empty()
    u.add_rays(d, [1.0, 2.0, 4.0, 8.0], axis=(1.0, 0.0, 0.0))
    assert u.forward_w == pytest.approx(2.0) and u.losses["backward"] == pytest.approx(13.0)


def test_c_far_01_tallies_merge_by_addition():
    rng = np.random.default_rng(1)
    d = rng.normal(size=(400, 3))
    d /= np.linalg.norm(d, axis=1)[:, None]
    f = rng.uniform(size=400)
    a, b, both = FarFieldTally.empty(), FarFieldTally.empty(), FarFieldTally.empty()
    a.add_rays(d[:200], f[:200])
    b.add_rays(d[200:], f[200:])
    both.add_rays(d, f)
    a.source_w, b.source_w, a.rays, b.rays = 1.0, 2.0, 200, 200
    m = FarFieldTally.merge([a, b])
    assert np.allclose(m.flux, both.flux) and m.losses["backward"] == pytest.approx(both.losses["backward"])
    assert m.source_w == 3.0 and m.rays == 400
    back = FarFieldTally.from_dict(m.to_dict())
    assert np.array_equal(back.flux, m.flux) and back.losses == m.losses
    with pytest.raises(ValueError, match="bins differ"):
        a + FarFieldTally.empty(bin_deg=1.0)
    with pytest.raises(ValueError, match="divide 90"):
        FarFieldTally.empty(bin_deg=0.7)


def test_c_far_01_the_units_and_identical_chunks_exactly():
    assert mw_cm2_at_1m(1.0) == pytest.approx(0.1, rel=1e-15)
    t = _profile(lambda th: math.cos(math.radians(th)) / math.pi)
    n = chunk_noise([t, t, t])
    assert n["peak_rel_noise_pct"] == 0.0 and n["curve_noise_pct_of_peak"] == pytest.approx(0.0, abs=1e-12)
    assert math.isnan(chunk_noise([t])["peak_rel_noise_pct"])
    th, cut = t.cut_w_sr()
    assert rms_against(th, cut, th, 3.0 * cut) == pytest.approx(0.0, abs=1e-12)     # peak-normalised


@pytest.mark.validation
def test_c_far_01_units_noise_and_the_comparison_with_a_curve():
    assert mw_cm2_at_1m(1.0) == pytest.approx(0.1)              # 1 W/sr = 1 W/m² at 1 m = 0.1 mW/cm²
    t = _profile(lambda th: math.cos(math.radians(th)) / math.pi)
    n = chunk_noise([t, t, t])
    assert n["peak_rel_noise_pct"] == pytest.approx(0.0) and n["curve_noise_pct_of_peak"] == pytest.approx(0.0)
    assert math.isnan(chunk_noise([t])["peak_rel_noise_pct"])
    th, cut = t.cut_w_sr()
    assert rms_against(th, cut, th, 3.0 * cut) == pytest.approx(0.0, abs=1e-12)     # peak-normalised
    assert rms_against(th, cut, [0.25, 60.0], [1.0, 0.0]) == pytest.approx(math.sqrt(0.5 * 0.5 ** 2), rel=1e-3)
