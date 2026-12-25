"""
Python-specific module: test imaging triplet -- the thin triplet's starting point from its heights: functional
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
The thin triplet from its heights: it works
===============================================================================
Functional tests only, on made-up glasses: the two ways in describe the same
lens, the solved lens meets its four conditions, the core's simultaneous
solve is the same lens read from its heights, and bad inputs are refused. The book's spreadsheet
(Shannon, §7.1.2) is checked in the notebook
`notebooks/47_shannon_art_and_science/47_p7_doublets_and_triplets`. Then the shapes: the lens sums
add to the four conditions, bending the middle lens moves only S_I and S_II, the bendings zero
S_II, S_III and S_V, and the walk on the spare variable meets a wanted S_I or finds none. Kidger's
glasses (§10.1, §10.3) are in `notebooks/48_kidger_fundamental_optical_design/48_p6_triplets`.
===============================================================================
"""
import pytest

from ray_tracing_shapely.optical_elements.imaging.stress import thin_triplet
from ray_tracing_shapely.optical_elements.imaging.triplet import (solve_triplet, triplet_bendings,
                                                                  triplet_for_spherical, triplet_from_heights,
                                                                  triplet_from_spacings, triplet_lens_sums,
                                                                  triplet_spherical_scan)

N, NU = (1.6, 1.65, 1.6), (58.0, 34.0, 58.0)


def test_spacings_and_heights_describe_one_lens():
    a = triplet_from_spacings(0.2, 0.7, ratio=1.3, y_c=0.8, n=N, nu=NU)
    assert a["power"] == pytest.approx(1.0, abs=1e-14)
    assert a["u_c"] == pytest.approx(-1.0, abs=1e-14)
    assert a["back_focus"] == pytest.approx(0.8, abs=1e-14)
    b = triplet_from_heights(a["y_b"], a["y_c"], n=N, nu=NU, petzval=a["petzval"], axial=a["axial"])
    for key in ("phi_a", "phi_b", "phi_c", "t_a", "t_b", "lateral"):
        assert b[key] == pytest.approx(a[key], abs=1e-12)
    assert b["t_b"] / b["t_a"] == pytest.approx(1.3, abs=1e-12)


def test_the_solved_triplet_meets_its_four_conditions_as_the_simultaneous_solve_does():
    s = solve_triplet(n=N, nu=NU, petzval=-0.3)
    assert s["power"] == pytest.approx(1.0, abs=1e-13)
    assert s["axial"] == pytest.approx(0.0, abs=1e-13)
    assert s["lateral"] == pytest.approx(0.0, abs=1e-13)
    assert s["petzval"] == pytest.approx(-0.3, abs=1e-13)
    assert s["t_a"] == pytest.approx(s["t_b"], abs=1e-12)
    f = 50.0
    t = thin_triplet(f, N, NU, f * (s["t_a"] + s["t_b"]), petzval_ratio=-1 / 0.3)
    h = triplet_from_heights(t["y_b"], t["y_c"], n=N, nu=NU, petzval=-0.3)
    for key in ("phi_a", "phi_b", "phi_c"):
        assert t[key] * f == pytest.approx(h[key], abs=1e-9)
    assert t["d1"] / f == pytest.approx(h["t_a"], abs=1e-9)
    assert h["lateral"] == pytest.approx(0.0, abs=1e-12)
    r = solve_triplet(n=N, nu=NU, petzval=-0.3, ratio=1.5, axial=-0.002)
    assert r["t_b"] / r["t_a"] == pytest.approx(1.5, abs=1e-10)
    assert r["axial"] == pytest.approx(-0.002, abs=1e-13)


def test_bad_inputs_are_refused():
    with pytest.raises(ValueError, match="three lenses"):
        triplet_from_heights(0.7, 0.8, n=N[:2], nu=NU, petzval=-0.3)
    with pytest.raises(ValueError, match="positive"):
        triplet_from_spacings(-0.1, 0.7, y_c=0.8, n=N, nu=NU)
    with pytest.raises(ValueError, match="indices above 1"):
        triplet_from_spacings(0.1, 0.7, y_c=0.8, n=(1.0, 1.6, 1.6), nu=NU)


def test_lens_sums_carry_the_four_conditions_and_the_middle_bending_moves_only_spherical_and_coma():
    rec = solve_triplet(n=N, nu=NU, petzval=-0.3)
    lenses = triplet_lens_sums(rec, N, NU, (2.0, -2.0, 0.3))
    for s, p, k in zip(lenses, (rec["phi_a"], rec["phi_b"], rec["phi_c"]), N):
        assert s.S_IV == pytest.approx(p / k, rel=1e-12)
    assert sum(s.S_IV for s in lenses) == pytest.approx(0.3, abs=1e-12)
    assert sum(s.C_L for s in lenses) == pytest.approx(0.0, abs=1e-12)
    assert sum(s.C_T for s in lenses) == pytest.approx(0.0, abs=1e-12)
    bent = triplet_lens_sums(rec, N, NU, (2.0, -1.0, 0.3))
    assert bent[0] == lenses[0] and bent[2] == lenses[2]
    for name in ("S_III", "S_IV", "S_V", "C_L", "C_T"):
        assert getattr(bent[1], name) == pytest.approx(getattr(lenses[1], name), abs=1e-12)
    assert bent[1].S_II != pytest.approx(lenses[1].S_II)


def test_bendings_zero_coma_astigmatism_and_distortion():
    b = triplet_bendings(solve_triplet(n=N, nu=NU, petzval=-0.3), N, NU)
    assert abs(b["sums"].S_II) < 1e-10 and abs(b["sums"].S_III) < 1e-10 and abs(b["sums"].S_V) < 1e-10
    for c, cb, p, k in zip(b["front"], b["back"], (b["phi_a"], b["phi_b"], b["phi_c"]), N):
        assert (k - 1.0) * (c - cb) == pytest.approx(p, rel=1e-12)
    assert b["sums"].S_I == pytest.approx(sum(s.S_I for s in b["lenses"]), abs=1e-12)


def test_the_spare_variable_meets_a_wanted_spherical_or_finds_none():
    ratios = [0.3 * 1.1 ** k for k in range(30)]
    scan = triplet_spherical_scan(N, NU, petzval=-0.3, ratios=ratios)
    s1 = [r["sums"].S_I for r in scan]
    target = 0.5 * (min(s1) + max(s1))
    hits = triplet_for_spherical(N, NU, petzval=-0.3, spherical=target, ratios=ratios)
    assert hits
    for h in hits:
        assert h["sums"].S_I == pytest.approx(target, abs=1e-8)
        assert abs(h["sums"].S_II) < 1e-10 and abs(h["sums"].S_V) < 1e-10
    assert triplet_for_spherical(N, NU, petzval=-0.3, spherical=min(s1) - 1.0, ratios=ratios) == []
    with pytest.raises(ValueError):
        triplet_spherical_scan(N, NU, petzval=-0.3, ratios=[0.0, 1.0])
    with pytest.raises(ValueError):
        triplet_lens_sums(scan[0], N, NU, (1.0, 2.0))
