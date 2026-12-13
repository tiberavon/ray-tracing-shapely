"""
Python-specific module: test vector flux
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
The vector flux of a Lambertian segment, its potential and flow lines, against Chaves
===============================================================================
- KD5, Chaves eq. 5.43: J's components at arbitrary points in front of a
  source F1 F2 = (-d, 0) (d, 0);
- C-FIELD-01 (eq. 5.23, 5.39): on the axis J = (0, 2 n sin theta), away from
  the source; off it, J bisects the edge rays and |J| = 2 n sin theta;
- eq. 5.34: div J = 0 away from the source, by finite differences;
- eq. 5.33: J = 2 (-dG/dx2, dG/dx1), with potential_G against the closed form
  G = (n/2)([P, F1] - [P, F2]);
- C-FIELD-02: a flow line stays on hyp(F1, F2, U, n), the hyperbola that
  seeds the RR lens;
- C-ETENDUE-01 (eq. 4.48, 4.55, 5.27): the etendue across a segment from the
  strings, from the potential (the flux of J) and from the optical paths;
- flow lines at equal etendue: neighbours hold total / k between them;
- zones and refusals: a line stops where the edges a point sees change; two
  segments one behind the other, a line through the source, a point on it.
===============================================================================
"""

import json
import math

import pytest

from ray_tracing_shapely.analysis.etendue import etendue_optical, etendue_strings
from ray_tracing_shapely.analysis.vector_flux import (
    FieldError, LambertianSegments, flow_line, flow_lines_by_etendue, half_angle_deg, potential_G,
    vector_flux, zone,
)
from ray_tracing_shapely.optical_elements.prisms.nonimaging_geometry import hyp

D = 0.5
F1, F2 = (-D, 0.0), (D, 0.0)
POINTS = [(0.0, 1.0), (0.7, 0.3), (-2.0, 1.5), (3.0, 0.05), (0.2, 4.0)]


def strip(n=1.0):
    return LambertianSegments([(F1, F2)], n=n)


def test_components_equal_chaves_5_43():
    for n in (1.0, 1.5):
        f = strip(n)
        for x1, x2 in POINTS:
            r1, r2 = math.hypot(x1 + D, x2), math.hypot(x1 - D, x2)
            J1 = n * (x2 / r2 - x2 / r1)
            J2 = n * ((x1 + D) / r1 - (x1 - D) / r2)
            j = vector_flux(f, (x1, x2))
            assert j == pytest.approx((J1, J2), abs=1e-14)


def test_on_the_axis_and_the_bisector():
    n, h = 1.5, 0.8
    theta = math.atan2(D, h)
    assert vector_flux(strip(n), (0.0, h)) == pytest.approx((0.0, 2 * n * math.sin(theta)), abs=1e-14)
    for P in POINTS:
        j = vector_flux(strip(n), P)
        ta = math.atan2(P[1] - F1[1], P[0] - F1[0])
        tb = math.atan2(P[1] - F2[1], P[0] - F2[0])
        bisector = math.atan2(math.sin(ta) + math.sin(tb), math.cos(ta) + math.cos(tb))
        assert math.atan2(j[1], j[0]) == pytest.approx(bisector, abs=1e-12)
        half = 0.5 * abs(tb - ta)
        assert math.hypot(*j) == pytest.approx(2 * n * math.sin(half), rel=1e-12)
        assert half_angle_deg(strip(n), P) == pytest.approx(math.degrees(half), abs=1e-9)


def test_divergence_is_zero():
    f, e = strip(), 1e-4
    for x, y in POINTS:
        div = ((vector_flux(f, (x + e, y))[0] - vector_flux(f, (x - e, y))[0])
               + (vector_flux(f, (x, y + e))[1] - vector_flux(f, (x, y - e))[1])) / (2 * e)
        assert abs(div) < 1e-6


def closed_G(P, n=1.0):
    return 0.5 * n * (math.dist(P, F1) - math.dist(P, F2))


def test_potential_and_its_gradient():
    n, e = 1.5, 1e-5
    f = strip(n)
    ref = (0.0, 2.0)
    for P in POINTS:
        if P[1] < 0.1:
            continue
        assert potential_G(f, P, ref) == pytest.approx(closed_G(P, n) - closed_G(ref, n), abs=1e-10)
        gx = (closed_G((P[0] + e, P[1]), n) - closed_G((P[0] - e, P[1]), n)) / (2 * e)
        gy = (closed_G((P[0], P[1] + e), n) - closed_G((P[0], P[1] - e), n)) / (2 * e)
        assert vector_flux(f, P) == pytest.approx((-2 * gy, 2 * gx), abs=1e-8)


def on_hyp(P, n=1.0):
    """The point of hyp(F1, F2, U, n) in P's direction from F1, U taken at P."""
    U = 2 * n * (math.dist(P, F1) - math.dist(P, F2))
    alpha = math.atan2(F2[1] - F1[1], F2[0] - F1[0])
    phi = math.atan2(P[1] - F1[1], P[0] - F1[0]) - alpha
    return hyp(F1, F2, U, n)(phi), U


def drift(start, step):
    """How far a flow line through start strays from its hyperbola: off the curve, and in U."""
    line = flow_line(strip(), start, step=step, max_length=5.0, direction="both")
    _, U0 = on_hyp(start)
    worst = 0.0
    for P in line.points:
        Q, U = on_hyp(P)
        worst = max(worst, math.dist(P, Q), abs(U - U0))
    return line, worst


@pytest.mark.validation
def test_a_flow_line_stays_on_its_hyperbola():
    for start in ((0.3, 0.4), (-0.6, 0.2), (1.5, 1.0)):
        line, worst = drift(start, 0.01)
        # Backward, every flow line of the strip ends on it, between its edges: where it begins.
        assert line.stopped == "source/length"
        assert -D < line.points[0][0] < D and 0.0 <= line.points[0][1] < 0.011
        # Measured: at most 1e-7 for a step of 1/100 of the source, in the last steps before the
        # source where the hyperbola turns fastest, and fourth order in the step (RK4).
        assert worst < 2e-7
        _, half = drift(start, 0.005)
        assert worst / half > 12.0
        # Along J: the line goes away from the source.
        assert line.points[-1][1] > line.points[0][1]


def test_etendue_three_ways():
    n = 1.5
    f = strip(n)
    P1, P2 = (1.2, 0.9), (-0.4, 2.2)
    strings = etendue_strings((F1, F2), (P1, P2), n=n).U
    flux = 2.0 * abs(potential_G(f, P2, P1))
    optical = etendue_optical(*(n * math.dist(a, b) for a, b in ((F1, P1), (F1, P2), (F2, P1), (F2, P2))))
    assert flux == pytest.approx(strings, rel=1e-10)
    assert optical == pytest.approx(strings, rel=1e-13)


def test_flow_lines_at_equal_etendue():
    f = strip()
    cut = flow_lines_by_etendue(f, ((-3.0, 1.0), (3.0, 1.0)), k=4, max_length=2.0)
    assert len(cut.starts) == len(cut.lines) == 5
    assert cut.total == pytest.approx(etendue_strings((F1, F2), ((3.0, 1.0), (-3.0, 1.0))).U, rel=1e-9)
    for a, b in zip(cut.starts, cut.starts[1:]):
        part = etendue_strings((F1, F2), (b, a)).U
        assert part == pytest.approx(cut.total / 4, rel=1e-8)
    # The middle line is the axis, by symmetry.
    assert all(abs(x) < 1e-9 for x, _ in cut.lines[2].points)
    json.dumps(cut.lines[0].as_dict())


@pytest.mark.validation
def test_zones_and_the_crossing_of_a_boundary():
    # A second facet, rising from F2: points to the right of its line do not see it. Seen from a
    # point that sees both, the facets meet at F2, so the light's edges are F1 and the wall's top.
    f = LambertianSegments([(F1, F2), (F2, (1.5, 1.0))], labels=["floor", "wall"])
    assert zone(f, (0.0, 1.0)) == ("floor.A", "wall.B")
    assert zone(f, (3.0, 0.5)) == ("floor.A", "floor.B")
    # From (5, 4), right of the wall's line, the line runs back toward the floor and crosses the
    # wall's line beyond its top end, into the zone that sees the wall.
    stopped = flow_line(f, (5.0, 4.0), step=0.02, max_length=10.0, direction="backward", stop_at_zone=True)
    assert stopped.stopped == "zone"
    Z = stopped.points[-1]
    assert stopped.boundaries == [Z]
    assert abs(Z[1] - (Z[0] - 0.5)) < 1e-8 and Z[0] > 1.5      # on the wall's line, past its end
    # Without stopping, the line goes on into the next zone (J is continuous there) to the source.
    on = flow_line(f, (5.0, 4.0), step=0.02, max_length=10.0, direction="backward")
    assert on.stopped == "source" and len(on.boundaries) == 1
    assert on.boundaries[0] == pytest.approx(Z, abs=1e-12)
    assert on.zones[0] == ("floor.A", "floor.B") and on.zones[-1] == ("floor.A", "wall.B")


def test_refusals():
    behind = LambertianSegments([(F1, F2), ((-0.5, -1.0), (0.5, -1.0))])
    with pytest.raises(FieldError, match="hides"):
        vector_flux(behind, (0.0, 1.0))
    with pytest.raises(FieldError, match="crosses source segment"):
        potential_G(strip(), (0.0, -1.0), (0.0, 1.0))
    with pytest.raises(FieldError, match="lies on segment"):
        vector_flux(strip(), (0.1, 0.0))
    with pytest.raises(FieldError, match="at least one"):
        LambertianSegments([])
    # A second strip, above and to the right, shining down: across y = 1.5, J goes up near the
    # first strip and down under the second.
    facing = LambertianSegments([(F1, F2), ((3.0, 4.0), (2.0, 4.0))])
    with pytest.raises(FieldError, match="both ways"):
        flow_lines_by_etendue(facing, ((-1.0, 1.5), (4.0, 1.5)), k=2)
