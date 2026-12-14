"""
Python-specific module: test eye exposure from rays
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
EYE EXPOSURE FROM RAYS (C-EYE-08)
===============================================================================
`eye_safety.exposure_from_rays` against sources whose exposure is known: a
lambertian disc of radiance L. A disc wider than both fields of view shows L in
each; a disc smaller than 11 mrad gives E = L * A * cos(theta) / d^2 on the
pupil, and each field's radiance is E over the field's solid angle (IEC 62471
Eq. 5.4). The two symmetries agree; chunks merge by addition; the record goes
to plain data and back.
===============================================================================
"""

import math

import json

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.eye_safety.exposure_from_rays import (
    PupilImages,
    eye_exposure,
    eye_exposure_from_rays,
    pupil_images,
)

L_DISC = 1000.0                     # W/(m^2*sr)
R_EYE_M = 0.2


def _disc(n, diameter_mm, seed=0):
    """A lambertian disc of radiance L_DISC at the origin, facing +x: points, directions, watts, area (m^2)."""
    rng = np.random.default_rng(seed)
    r = diameter_mm / 2.0 * np.sqrt(rng.random(n))
    ph = 2.0 * np.pi * rng.random(n)
    p = np.c_[np.zeros(n), r * np.cos(ph), r * np.sin(ph)]
    u = rng.random(n)
    st, ct, ps = np.sqrt(u), np.sqrt(1.0 - u), 2.0 * np.pi * rng.random(n)
    d = np.c_[ct, st * np.cos(ps), st * np.sin(ps)]
    area = math.pi * (diameter_mm / 2e3) ** 2
    return p, d, np.full(n, math.pi * L_DISC * area / n), area


KW = {"centre": (0.0, 0.0, 0.0), "axis": (1.0, 0.0, 0.0), "reference": (0.0, 1.0, 0.0)}


@pytest.fixture(scope="module")
def large():
    p, d, w, _ = _disc(600_000, 40.0)          # 200 mrad across at 200 mm: fills 100 and 11 mrad
    return eye_exposure_from_rays(p, d, w, thetas_deg=(30.0, 60.0), half_mrad=120.0, **KW)


@pytest.fixture(scope="module")
def small():
    p, d, w, area = _disc(600_000, 1.0)        # 5 mrad
    return p, d, w, area


def test_a_disc_filling_the_fields_shows_its_radiance(large):
    for a in large.angles:
        assert a.radiance[100.0].L == pytest.approx(L_DISC, rel=0.05), a.theta_deg
        assert a.radiance[11.0].L_unbiased == pytest.approx(L_DISC, rel=0.15), a.theta_deg
        # each axis clamped to 100 mrad before averaging; at 60 deg one axis is foreshortened to ~100 mrad
        assert a.alpha_rad == pytest.approx(0.1, abs=0.003)
        assert abs(a.collection_check["difference"]) < 4.0 * a.collection_check["noise"]


def test_a_small_disc_gives_I_over_d2_and_E_over_omega(small):
    p, d, w, area = small
    ex = eye_exposure_from_rays(p, d, w, thetas_deg=(30.0, 60.0), **KW)
    for a in ex.angles:
        expected = L_DISC * area * math.cos(math.radians(a.theta_deg)) / R_EYE_M ** 2
        assert a.E == pytest.approx(expected, rel=0.05), a.theta_deg
        for f in (100.0, 11.0):                       # the whole source is inside each field
            omega = math.pi * (f * 1e-3) ** 2 / 4.0
            assert a.radiance[f].L == pytest.approx(a.E / omega, rel=1e-9)
        assert a.outside_share == 0.0
    assert ex.worst[11.0]["theta_deg"] == 30.0 and ex.worst_E["theta_deg"] == 30.0


def test_alpha_of_a_small_disc(small):
    p, d, w, _ = small
    ex = eye_exposure_from_rays(p, d, w, thetas_deg=(30.0,), pixel_mrad=0.25, half_mrad=20.0,
                                fields_mrad=(11.0,), **KW)
    ax, ay = ex.angles[0].alpha_axes_mrad
    assert max(ax, ay) == pytest.approx(5.0, abs=1.0)                 # the disc's width, 5 mrad
    assert min(ax, ay) == pytest.approx(5.0 * math.cos(math.radians(30.0)), abs=1.0)


def test_revolve_and_no_symmetry_agree(small):
    p, d, w, _ = small
    rev = eye_exposure_from_rays(p, d, w, thetas_deg=(30.0,), symmetry="revolve", **KW).angles[0]
    one = eye_exposure_from_rays(p, d, w, thetas_deg=(30.0,), symmetry=None, **KW).angles[0]
    assert rev.E == pytest.approx(one.E, rel=4.0 * math.hypot(rev.E_rel_noise, one.E_rel_noise))
    assert rev.E_rel_noise < one.E_rel_noise                          # the band collects more rays


def test_chunks_merge_by_addition(small):
    p, d, w, _ = small
    kw = dict(thetas_deg=(0.0, 30.0), **KW)
    whole = pupil_images(p, d, w, **kw)
    parts = [pupil_images(p[s], d[s], w[s], **kw) for s in (slice(0, 250_001), slice(250_001, None))]
    merged = PupilImages.merge(parts)
    assert merged.rays == whole.rays
    np.testing.assert_allclose(merged.pupil_w, whole.pupil_w, rtol=1e-12)
    np.testing.assert_allclose(merged.image_w.sum(axis=1), whole.image_w.sum(axis=1), rtol=1e-9, atol=1e-15)
    assert eye_exposure(merged).worst_E["E"] == pytest.approx(eye_exposure(whole).worst_E["E"], rel=1e-12)
    back = PupilImages.from_dict(merged.to_dict())
    np.testing.assert_array_equal(back.counts, merged.counts)
    assert back.symmetry == "revolve" and back.check_collect_mm == merged.check_collect_mm
    compact = PupilImages.from_dict(json.loads(json.dumps(merged.to_dict(compact=True))))
    np.testing.assert_array_equal(compact.image_w, merged.image_w)
    np.testing.assert_array_equal(compact.counts, merged.counts)
    with pytest.raises(ValueError, match="cannot merge"):
        PupilImages.merge([whole, pupil_images(p, d, w, thetas_deg=(0.0, 45.0), **KW)])


def test_refusals(small):
    p, d, w, _ = small
    with pytest.raises(ValueError, match="too close to the axis"):
        pupil_images(p, d, w, thetas_deg=(1.0,), **KW)
    with pytest.raises(ValueError, match="as long"):
        pupil_images(p, d[:-1], w, **KW)
    with pytest.raises(ValueError, match="symmetry"):
        pupil_images(p, d, w, symmetry="extrude", **KW)
    with pytest.raises(ValueError, match="pixels of at most"):
        eye_exposure(pupil_images(p, d, w, thetas_deg=(30.0,), **KW), fields_mrad=(1.7,))


def test_a_ray_outside_the_sphere_is_not_counted():
    p = np.array([[0.0, 0.0, 0.0], [300.0, 0.0, 0.0]])
    d = np.array([[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    im = pupil_images(p, d, np.ones(2), thetas_deg=(0.0,), **KW)
    assert (im.rays, im.behind, int(im.pupil_rays[0])) == (2, 1, 1)
