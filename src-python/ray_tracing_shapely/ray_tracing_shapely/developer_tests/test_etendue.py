"""
Python-specific module: test etendue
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
Etendue from strings, from optical paths, and a beam's budget, against Chaves
===============================================================================
- KD5, Chaves eq. 4.48: a Lambertian strip of width a radiates 2 n a into the
  half-plane in front of it (a target wide enough to take it all); two equal
  facing strips a apart at distance d exchange 2 (sqrt(a^2 + d^2) - d);
- the strings do not depend on which end of the target is named first, scale
  with n, and name the crossed pair;
- the optical form equals the strings for the same lengths;
- the beam budget of a 1 mm die and a 60 mm, +-1 degree beam: 2.0 against
  2.094 in 2D (fits), pi against 2.705 in 3D (at most 86 %), said so;
- the refusals say why: a target behind the source, on its line, straddled;
  a zero-length segment; an index, an angle, a length out of range.
===============================================================================
"""

import json
import math

import pytest

from ray_tracing_shapely.analysis.etendue import (
    EtendueError, etendue_ceiling, etendue_of_beam, etendue_optical, etendue_strings,
)

STRIP = ((-0.5, 0.0), (0.5, 0.0))     # emits upward: the left of F -> G


def test_a_strip_radiates_2a_into_the_half_plane():
    for L in (1e3, 1e5):
        r = etendue_strings(STRIP, ((L, 1.0), (-L, 1.0)))
        assert r.U == pytest.approx(2.0, rel=1e-5)


def test_two_facing_strips():
    a, d = 1.0, 2.0
    r = etendue_strings(STRIP, ((0.5, d), (-0.5, d)))
    assert r.U == pytest.approx(2.0 * (math.hypot(a, d) - d), rel=1e-13)
    assert {name for name, _ in r.crossed} == {"F-P1", "G-P2"}   # P1 = (0.5, d) lies over G


def test_order_of_the_target_ends_and_the_index():
    a = etendue_strings(STRIP, ((0.3, 2.0), (-1.1, 1.4)))
    b = etendue_strings(STRIP, ((-1.1, 1.4), (0.3, 2.0)))
    assert a.U == pytest.approx(b.U, rel=1e-14)
    c = etendue_strings(STRIP, ((0.3, 2.0), (-1.1, 1.4)), n=1.5)
    assert c.U == pytest.approx(1.5 * a.U, rel=1e-14)
    assert json.loads(json.dumps(c.as_dict()))["n"] == 1.5


def test_the_optical_form_equals_the_strings():
    F, G = STRIP
    P1, P2 = (0.3, 2.0), (-1.1, 1.4)
    strings = etendue_strings(STRIP, (P1, P2), n=1.3).U
    optical = etendue_optical(1.3 * math.dist(F, P1), 1.3 * math.dist(F, P2),
                              1.3 * math.dist(G, P1), 1.3 * math.dist(G, P2))
    assert optical == pytest.approx(strings, rel=1e-14)


@pytest.mark.validation
def test_the_led_budget_of_the_proposal():
    die = etendue_of_beam(1.0, 90.0, area=1.0)
    beam = etendue_of_beam(60.0, 1.0)
    assert die.u_2d == pytest.approx(2.0)
    assert die.u_3d == pytest.approx(math.pi)
    assert beam.u_2d == pytest.approx(2.0 * 60.0 * math.sin(math.radians(1.0)))
    assert beam.u_2d == pytest.approx(2.0943, abs=1e-4)
    assert beam.u_3d == pytest.approx(math.pi * math.pi * 30.0 ** 2 * math.sin(math.radians(1.0)) ** 2)
    assert beam.u_3d == pytest.approx(2.705, abs=1e-3)
    c = etendue_ceiling(die, beam)
    assert c["fits_2d"] and not c["fits_3d"]
    assert c["fraction_2d"] == 1.0
    assert c["ceiling"] == pytest.approx(0.861, abs=1e-3)
    assert "86.1%" in c["note"]


@pytest.mark.parametrize("target, words", [
    (((0.0, -1.0), (1.0, -2.0)), "behind the source"),
    (((1.0, 0.0), (2.0, 0.0)), "source's own line"),
    (((0.0, 1.0), (0.0, 2.0)), "straddles"),
    (((0.0, 1.0), (0.0, 1.0)), "zero length"),
])
def test_refusals_of_the_strings(target, words):
    with pytest.raises(EtendueError, match=words):
        etendue_strings(STRIP, target)


def test_refusals_of_the_numbers():
    with pytest.raises(EtendueError, match="positive number"):
        etendue_strings(STRIP, ((1, 1), (-1, 1)), n=0.0)
    with pytest.raises(EtendueError, match="non-negative"):
        etendue_optical(1.0, -1.0, 1.0, 1.0)
    with pytest.raises(EtendueError, match=r"\(0, 90\]"):
        etendue_of_beam(1.0, 95.0)
    with pytest.raises(EtendueError, match="positive width"):
        etendue_of_beam(0.0, 10.0)
