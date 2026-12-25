"""
Python-specific module: test imaging ghosts -- two-bounce ghosts to first order: functional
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
First-order ghosts: they work
===============================================================================
Functional tests in closed form: a thin lens's ghost slope whatever its shape
(eq. 14.2); a flat plate in a converging beam, whose ghost focuses 2t/n before
the image at the image's F-number; a surface concentric with the image, whose
narcissus product is zero and whose ghost with the image plane is in focus;
the counts and shares (a plane in air reflects nothing); the refusals. The book's Cooke triplet (Table 14.1) is
in `notebooks/46_lens_evaluation_and_systems/46_p5_ghosts`.
===============================================================================
"""
import pytest

from ray_tracing_shapely.optical_elements.imaging import ParaxialSurface
from ray_tracing_shapely.optical_elements.imaging.ghosts import (GhostLens, first_order_ghosts, fresnel_reflectance,
                                                                 ghost_count, ghost_ray, ghost_share,
                                                                 narcissus_products, thin_lens_ghost_slope,
                                                                 two_bounce_share)

N = 1.5
THIN = 1e-9


def _thin_lens(c1, c2, n=N, image=100.0):
    return GhostLens((c1, c2), (THIN, image), (1.0, n, 1.0), 1)


def test_a_thin_lens_ghost_slope_is_eq_14_2_whatever_its_shape():
    phi = 0.01
    for bend in (-0.02, 0.0, 0.01, 0.03):                    # c1 − c2 = φ/(n − 1), shapes from meniscus to meniscus
        c1 = bend + 0.5 * phi / (N - 1.0)
        lens = _thin_lens(c1, c1 - phi / (N - 1.0))
        y, u = ghost_ray(lens, 2, 1, 5.0, 0.0)
        assert u == pytest.approx(thin_lens_ghost_slope(phi, 5.0, N), rel=1e-6)
    assert thin_lens_ghost_slope(phi, 5.0, N) == pytest.approx(-7.0 * phi * 5.0)


def test_a_flat_plate_ghost_focuses_2t_over_n_before_the_image():
    f, t, gap, epd = 100.0, 6.0, 40.0, 10.0
    c = 1.0 / (f * (N - 1.0))                                  # a thin plano-convex lens of focal length f
    back = f - gap - t / N                                     # the plate moves the image back by t(1 − 1/n)
    lens = GhostLens((c, 0.0, 0.0, 0.0), (THIN, gap, t, back), (1.0, N, 1.0, N, 1.0), 1)
    rows = {g.pair: g for g in first_order_ghosts(lens, epd, image_reflects=False)}
    plate = rows["4-3"]
    assert plate.ghost_mm == pytest.approx(-2.0 * t / N, abs=1e-6)
    assert plate.f_number == pytest.approx(f / epd, rel=1e-6)
    assert len(rows) == ghost_count(4)


def test_a_surface_concentric_with_the_image_sends_its_reflection_back_into_focus():
    f, epd, gap, t = 100.0, 10.0, 30.0, 2.0
    c = 1.0 / (f * (N - 1.0))
    y = 0.5 * epd * (1.0 - (gap + t / N) / f)                 # the marginal ray at the rear face of a plano plate
    u = -0.5 * epd / f / N                                    # its slope inside the glass
    c4 = -u / y                                                # the rear face concentric with the converging beam:
    image = -y / u                                             # i = 0, the ray goes on unbent, its focus the image's
    lens = GhostLens((c, 0.0, 0.0, c4), (THIN, gap, t, image), (1.0, N, 1.0, N, 1.0), 1)
    surfaces = []
    yy, uu = 0.5 * epd, 0.0
    for k in range(4):
        n, n2, ck = lens.indices[k], lens.indices[k + 1], lens.curvatures[k]
        u2 = (n * uu - yy * ck * (n2 - n)) / n2
        surfaces.append(ParaxialSurface(c=ck, n=n, n_prime=n2, y=yy, u=uu, u_prime=u2, ybar=0.0, ubar=0.0))
        yy, uu = yy + lens.thicknesses[k] * u2, u2
    assert abs(yy) < 1e-9                                        # the image plane is at focus
    niy = narcissus_products(surfaces)
    assert niy[3] == pytest.approx(0.0, abs=1e-10) and min(abs(x) for x in niy[:3]) > 1e-3
    narcissus = {g.pair: g for g in first_order_ghosts(lens, epd)}["5-4"]
    assert narcissus.ghost_mm == pytest.approx(0.0, abs=1e-7)
    assert narcissus.blur_mm == pytest.approx(0.0, abs=1e-9)


def test_counts_and_shares():
    assert ghost_count(6) == 15 and ghost_count(1) == 0
    assert fresnel_reflectance(1.0, 1.5) == pytest.approx(0.04)
    assert two_bounce_share([0.04] * 6) == pytest.approx(0.04 ** 2 * 15)
    r, t = [0.04, 0.05, 0.02, 0.03], [0.96, 0.95, 0.98, 0.97]
    assert ghost_share(r, t, 4, 1) == pytest.approx(0.03 * 0.04 * 0.95 ** 2 * 0.98 ** 2)
    assert ghost_share(r, t, 2, 1) == pytest.approx(0.05 * 0.04)
    stopped = GhostLens((0.0, 0.02, -0.02), (5.0, 3.0, 50.0), (1.0, 1.0, N, 1.0), 1)   # a stop's plane in air first
    assert [g.pair for g in first_order_ghosts(stopped, 10.0)] == ["3-2", "4-2", "4-3"]


def test_refusals():
    with pytest.raises(ValueError, match="2 surfaces need 2 thicknesses and 3 indices"):
        GhostLens((0.0, 0.0), (1.0,), (1.0, N, 1.0), 1)
    with pytest.raises(ValueError, match="the stop is a surface from 1 to 2"):
        GhostLens((0.0, 0.0), (1.0, 1.0), (1.0, N, 1.0), 3)
    lens = _thin_lens(0.01, -0.01)
    with pytest.raises(ValueError, match="1 <= second < first <= 3"):
        ghost_ray(lens, 1, 2, 1.0, 0.0)
    with pytest.raises(ValueError, match="diameter is positive"):
        first_order_ghosts(lens, 0.0)
    with pytest.raises(ValueError, match="one transmittance each"):
        ghost_share([0.04, 0.04], [0.96], 2, 1)
    with pytest.raises(ValueError, match="index 1 has no reflections"):
        thin_lens_ghost_slope(0.01, 1.0, 1.0)
