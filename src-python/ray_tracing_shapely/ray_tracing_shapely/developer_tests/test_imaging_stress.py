"""
Python-specific module: test imaging stress -- the thick Petzval radius, W, S, R and the thin Cooke triplet: functional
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
Lens stress and the thin triplet: they work
===============================================================================
Functional tests only, on thin surfaces traced here by hand: the thick Petzval
sum reduces to the thin one and ignores thickness, W is 1 for one surface and
falls when the power is split, W and S do not change with scale or field, R
is an RMS, and the thin triplet satisfies its four equations. The book's
lenses (Sasián, chapter 12) are checked in the notebook
`notebooks/46_lens_evaluation_and_systems/46_p2_classical_lenses`.
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging import petzval_radius
from ray_tracing_shapely.optical_elements.imaging.stress import (ParaxialSurface, petzval_radius_thick,
                                                                 power_distribution, ray_stress, stop_symmetry,
                                                                 thin_petzval, thin_triplet, weighted_power)
from ray_tracing_shapely.optical_elements.imaging.stress import _triplet_residuals


def trace(surfaces, *, y0=1.0, ubar0=0.1, stop=0):
    """Paraxial marginal and chief rays through (c, n_after, thickness_after) surfaces in air, the object at
    infinity, the chief ray through the centre of surface ``stop``."""
    def run(y, u):
        out, n = [], 1.0
        for c, n2, t in surfaces:
            u2 = (n * u - y * (n2 - n) * c) / n2
            out.append((y, u, u2, n, n2))
            y, u, n = y + t * u2, u2, n2
        return out
    m = run(y0, 0.0)
    # the chief ray: find its height at the first surface so that it crosses surface `stop` at 0 (linear in ybar0)
    h0 = run(0.0, ubar0)[stop][0]
    h1 = run(1.0, ubar0)[stop][0]
    yb0 = -h0 / (h1 - h0)
    ch = run(yb0, ubar0)
    return [ParaxialSurface(c=s[0], n=a[3], n_prime=a[4], y=a[0], u=a[1], u_prime=a[2], ybar=b[0], ubar=b[1])
            for s, a, b in zip(surfaces, m, ch)]


def test_the_thick_petzval_sum_is_the_thin_one_and_ignores_thickness():
    n, c1, c2 = 1.5168, 1 / 51.68, -1 / 80.0
    phi = (n - 1) * (c1 - c2)
    thin = petzval_radius_thick(trace([(c1, n, 0.0), (c2, 1.0, 50.0)]))
    assert thin == pytest.approx(petzval_radius([phi], [n]), rel=1e-12)
    assert petzval_radius_thick(trace([(c1, n, 12.0), (c2, 1.0, 50.0)])) == pytest.approx(thin, rel=1e-12)
    assert thin_petzval(100.0, n) == pytest.approx(-151.68)
    # a curved object adds its own term: 1/(n′ρ′) = 1/ρ_1 − Σ…
    rho_curved = petzval_radius_thick(trace([(c1, n, 0.0), (c2, 1.0, 50.0)]), rho_object=-200.0)
    assert 1 / rho_curved == pytest.approx(1 / thin - 1 / 200.0, rel=1e-12)
    with pytest.raises(ValueError, match="flat"):
        petzval_radius_thick(trace([(c1, n, 0.0), (c1, 1.0, 50.0)]))


def test_w_is_one_for_one_surface_and_falls_when_the_power_is_split():
    one = trace([(1 / 50.0, 1.5, 100.0)])
    assert power_distribution(one) == pytest.approx(1.0, rel=1e-12)
    plano = trace([(1 / 50.0, 1.5, 0.0), (0.0, 1.0, 100.0)])
    assert power_distribution(plano) == pytest.approx(1 / math.sqrt(2), rel=1e-12)
    split = trace([(1 / 100.0, 1.5, 0.0), (0.0, 1.0, 0.0), (1 / 100.0, 1.5, 0.0), (0.0, 1.0, 100.0)])
    assert power_distribution(split) == pytest.approx(math.sqrt(0.5 / 4), rel=1e-12)
    # the sum of the weighted powers is the lens's whole bend of the marginal ray
    assert sum(weighted_power(s) for s in split) == pytest.approx(split[-1].n_prime * split[-1].u_prime)
    # a dummy surface (a stop in air) does not count
    with_dummy = trace([(0.0, 1.0, 5.0), (1 / 50.0, 1.5, 0.0), (0.0, 1.0, 100.0)])
    assert power_distribution(with_dummy) == pytest.approx(1 / math.sqrt(2), rel=1e-12)


def test_w_and_s_do_not_change_with_scale_or_field():
    lens = [(1 / 40.0, 1.6, 4.0), (-1 / 200.0, 1.0, 8.0), (-1 / 30.0, 1.62, 1.5), (1 / 35.0, 1.0, 6.0),
            (1 / 120.0, 1.6, 4.0), (-1 / 32.0, 1.0, 40.0)]
    base = trace(lens, stop=2)
    W, S = power_distribution(base), stop_symmetry(base, 2)
    scaled = trace([(c / 2.0, n, t * 2.0) for c, n, t in lens], y0=2.0, stop=2)
    assert power_distribution(scaled) == pytest.approx(W, rel=1e-10)
    assert stop_symmetry(scaled, 2) == pytest.approx(S, rel=1e-10)
    wide = trace(lens, ubar0=0.4, stop=2)
    assert stop_symmetry(wide, 2) == pytest.approx(S, rel=1e-10)
    faster = trace(lens, y0=3.0, stop=2)
    assert stop_symmetry(faster, 2) == pytest.approx(S, rel=1e-10)
    assert 0.0 < S and 0.0 < W


def test_r_is_the_rms_and_the_refusals():
    assert ray_stress([3.0, 4.0]) == pytest.approx(math.sqrt(12.5))
    with pytest.raises(ValueError, match="no values"):
        ray_stress([])
    afocal = trace([(1 / 50.0, 1.5, 0.0), (1 / 50.0, 1.0, 10.0)])
    afocal[-1] = ParaxialSurface(**{**afocal[-1].__dict__, "u_prime": 0.0})
    with pytest.raises(ValueError, match="afocal"):
        power_distribution(afocal)
    with pytest.raises(ValueError, match="outside"):
        stop_symmetry(trace([(1 / 50.0, 1.5, 100.0)]), 3)
    with pytest.raises(ValueError, match="no surface"):
        power_distribution(trace([(0.0, 1.0, 10.0)]))


def test_the_thin_triplet_satisfies_its_four_equations():
    n, nu = [1.75, 1.62, 1.75], [52.0, 31.0, 52.0]
    for ratio in (math.inf, -3.2):
        t = thin_triplet(50.0, n, nu, 14.0, petzval_ratio=ratio)
        x = [t["phi_a"], t["phi_b"], t["phi_c"], t["d1"]]
        assert max(abs(r) for r in _triplet_residuals(x, 50.0, n, nu, 14.0, ratio)) < 1e-10
        assert t["d1"] + t["d2"] == pytest.approx(14.0)
        assert t["phi_b"] < 0 < min(t["phi_a"], t["phi_c"])
        # the thin lenses traced: the focal length is the one asked
        y, u = 1.0, 0.0
        for phi, gap in ((t["phi_a"], t["d1"]), (t["phi_b"], t["d2"]), (t["phi_c"], 0.0)):
            u -= y * phi
            y += gap * u
        assert -u == pytest.approx(1 / 50.0, rel=1e-10)
        if math.isfinite(ratio):
            assert -1 / sum(p / k for p, k in zip(x[:3], n)) == pytest.approx(-3.2 * 50.0, rel=1e-9)
    with pytest.raises(ValueError, match="three lenses"):
        thin_triplet(50.0, n[:2], nu, 14.0)
    with pytest.raises(ValueError, match="positive"):
        thin_triplet(50.0, n, nu, -1.0)
    with pytest.raises(ValueError, match="no thin triplet"):
        thin_triplet(50.0, n, nu, 0.5)
