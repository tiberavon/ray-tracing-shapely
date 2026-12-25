"""
Python-specific module: test imaging sampling -- field, pupil and spectral sampling, the merit function by categories, the lens operations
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
imaging.sampling, imaging.operations: exact cases
===============================================================================
The equal-area field points and their areas, the pupil grids' weights, the
eye's curves at their tabulated points and peaks, eq. 11.2 equal to eq. 11.1
with the categories' own weights, sampling that settles; and on made-up
prescriptions: a lens turned round twice is the lens, its Petzval sum is the
same turned, a scaled lens is every length times k, a split or bent singlet
keeps its thick focal length.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging import (
    PHOTOPIC, SCOTOPIC, SPECTRAL_NM, TRADITIONAL_FIELDS, MeritTerm, area_weights, back_focal_distance, bend_element,
    element_focal_length, elements, equal_area_fields, merit, merit_by_category, peak_wavelength, petzval_sum,
    polar_pupil_grid, pupil_mean, reverse_rows, ring_fields, sample_until_converged, scale_rows, spectral_weight,
    spectral_weights, split_element, square_pupil_grid)

N = {"A": 1.5168, "B": 1.62}.__getitem__
DOUBLET = [(61.07, 4.0, "A"), (-44.5, 2.5, "B"), (-128.7, 92.0, None)]
TWO = [(50.0, 5.0, "A"), (-80.0, 20.0, None), (40.0, 3.0, "B"), (30.0, 40.0, None)]


def test_equal_area_field_points_and_their_areas():
    assert equal_area_fields(3) == pytest.approx(list(TRADITIONAL_FIELDS))
    assert area_weights(equal_area_fields(5)) == pytest.approx([0.125, 0.25, 0.25, 0.25, 0.125])
    rings = ring_fields(4)
    assert area_weights(rings) == pytest.approx([0.25] * 4) and rings[0] > 0 and rings[-1] < 1
    for bad in ([0.5, 0.2], [0.0, 1.2], []):
        with pytest.raises(ValueError):
            area_weights(bad)
    with pytest.raises(ValueError):
        equal_area_fields(1)


def test_pupil_grids_weigh_to_one_and_sample_the_disc():
    polar, square = polar_pupil_grid(5, 8), square_pupil_grid(12)
    for grid in (polar, square):
        assert sum(w for _, _, w in grid) == pytest.approx(1.0)
        assert all(x * x + y * y <= 1.0 + 1e-12 for x, y, _ in grid)
    # equal-area rings at their middle radius: the mean of rho^2 over the disc, 1/2, exactly
    assert pupil_mean(lambda x, y: x * x + y * y, polar) == pytest.approx(0.5, abs=1e-12)
    assert pupil_mean(lambda x, y: x * x + y * y, square) == pytest.approx(0.5, abs=0.02)


def test_the_eyes_curves_their_points_and_peaks():
    assert len(SPECTRAL_NM) == len(PHOTOPIC) == len(SCOTOPIC) == 30
    for nm, p, s in ((500, 0.32, 0.98), (550, 0.99, 0.48), (600, 0.63, 0.03)):      # to two decimals
        assert spectral_weight(nm) == pytest.approx(p, abs=0.006)
        assert spectral_weight(nm, "scotopic") == pytest.approx(s, abs=0.006)
    assert spectral_weight(555) == pytest.approx(0.995)                              # between two points
    assert peak_wavelength("photopic") == pytest.approx(555.0, abs=1.0)
    assert peak_wavelength("scotopic") == pytest.approx(507.0, abs=1.0)
    w = spectral_weights([486.13, 587.56, 656.27])
    assert sum(w) == pytest.approx(1.0) and w[1] > w[0] and w[1] > w[2]
    with pytest.raises(ValueError):
        spectral_weight(380.0)
    with pytest.raises(ValueError):
        spectral_weight(550.0, "mesopic")


def test_the_merit_function_by_categories_is_the_merit_function():
    terms = [MeritTerm("image quality", 0.0, 0.012, 1.0), MeritTerm("image quality", 0.0, 0.020, 0.5),
             MeritTerm("first order", 100.0, 99.5, 10.0), MeritTerm("packaging", 1.0, 0.8, 3.0),
             MeritTerm("distortion", 0.0, 0.3, 0.0)]
    whole = merit(terms)
    by = merit_by_category(terms)
    assert by["merit"] == pytest.approx(whole, rel=1e-12)
    assert list(by["categories"]) == ["image quality", "packaging", "distortion", "first order"]
    assert sum(c["share"] for c in by["categories"].values()) == pytest.approx(1.0)
    assert by["categories"]["first order"]["merit"] == pytest.approx(0.5)
    weighed = merit_by_category(terms, {"image quality": 1.0, "packaging": 0.0, "distortion": 0.0, "first order": 1.0})
    iq = math.sqrt((0.012 ** 2 + 0.25 * 0.020 ** 2) / 1.25)
    assert weighed["merit"] == pytest.approx(math.sqrt((iq ** 2 + 0.25) / 2.0))
    with pytest.raises(ValueError):
        merit_by_category(terms, {"image quality": 1.0})
    with pytest.raises(ValueError):
        merit([])


def test_sampling_until_the_answer_settles():
    c = sample_until_converged(lambda n: 1.0 + 1.0 / n ** 2, [2, 4, 8, 16, 32, 64], rel_tol=0.01)
    assert c.settled and c.settled_at == 16 and c.samplings == (2, 4, 8, 16, 32)      # 8 to 16: 1.2 %, 16 to 32: 0.3 %
    never = sample_until_converged(lambda n: float(n), [1, 2, 3], rel_tol=0.01)
    assert not never.settled and len(never.changes) == 2


def test_a_lens_turned_round_twice_is_the_lens():
    turned, stop, image = reverse_rows(DOUBLET, stop=1, object_distance=250.0)
    assert [r for r, _, _ in turned] == [128.7, 44.5, -61.07] and stop == 3 and image == 92.0
    assert [m for _, _, m in turned] == ["B", "A", None] and turned[-1][1] == 250.0
    back, stop2, od = reverse_rows(turned, stop=stop, object_distance=image)
    assert back == DOUBLET and stop2 == 1 and od == 250.0
    assert petzval_sum(turned, N) == pytest.approx(petzval_sum(DOUBLET, N), rel=1e-12)
    at_infinity, _, _ = reverse_rows(DOUBLET, n_of=N)
    assert at_infinity[-1][1] == pytest.approx(back_focal_distance(at_infinity, N))
    assert element_focal_length(at_infinity, 0, 2, N) == pytest.approx(element_focal_length(DOUBLET, 0, 2, N))
    with pytest.raises(ValueError):
        reverse_rows(DOUBLET)                                            # at infinity, no index to focus with


def test_scaling_splitting_and_bending_keep_what_they_should():
    assert scale_rows(TWO, 2.0) == [(2 * r, 2 * t, m) for r, t, m in TWO]
    assert elements(TWO) == [(0, 1), (2, 3)] and elements(DOUBLET) == [(0, 2)]
    f = element_focal_length(TWO, 0, 1, N)
    split = split_element(TWO, 0, N, share=0.4, gap=1.0)
    assert len(split) == 6 and split[1][1] == 1.0 and split[3][1] == TWO[1][1]
    assert element_focal_length(split, 0, 3, N) == pytest.approx(f, rel=1e-10)
    for shape in (-1.0, 0.0, 0.7):
        bent = bend_element(TWO, 0, shape, N)
        c1 = 0.0 if math.isinf(bent[0][0]) else 1 / bent[0][0]
        c2 = 0.0 if math.isinf(bent[1][0]) else 1 / bent[1][0]
        assert (c1 + c2) / (c1 - c2) == pytest.approx(shape, abs=1e-12)
        assert element_focal_length(bent, 0, 1, N) == pytest.approx(f, rel=1e-10) and bent[2:] == TWO[2:]
    for bad in (lambda: split_element(DOUBLET, 0, N), lambda: split_element(TWO, 0, N, share=1.0),
                lambda: bend_element(TWO, 1, 0.0, N), lambda: scale_rows(TWO, 0.0)):
        with pytest.raises(ValueError):
            bad()
