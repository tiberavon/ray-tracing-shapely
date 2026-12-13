"""
Python-specific module: test obstacles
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
Obstacles: the field a point sees round them, the etendue past them, and two
applications, the Kohler shadow and the gap (C-ETENDUE-01)
===============================================================================
- the field: an obstacle splits a piece's interval into windows, each end
  named by the piece end or the obstacle corner that bounds it; a point inside
  an obstacle is refused;
- the etendue across a target with obstacles, integrated exactly by windows:
  without obstacles it is Hottel's strings to round-off; with them, the
  numeric flux of J across the target (a centred segment, a tilted
  quadrilateral, two obstacles) to 1e-9; a target the obstacles hide wholly is
  refused;
- against a trace (a Lambertian die sampled on a grid, blockers, the power
  crossing the target): the share is U / 2W, within 0.3 %;
- application 7.5, the Kohler shadow: the share a centred secondary takes
  from the primary's aperture, a curve in its width, borne out by a trace;
- application 7.3, the gap: a reflector that cannot touch the die starts at
  rim points; what leaves under them is the etendue through the window there,
  and the mirror starts on the flow line through the rim (a hyperbola).
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.analysis import etendue as et
from ray_tracing_shapely.analysis import measured_field as mf
from ray_tracing_shapely.analysis.vector_flux import FieldError, LambertianSegments, flow_line, vector_flux
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.blocker.blocker import Blocker
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam

F, G = (-1.0, 0.0), (1.0, 0.0)
TARGET = ((-1.0, 4.0), (1.0, 4.0))
CASES = {
    "centred segment": [[(-0.3, 2.0), (0.3, 2.0)]],
    "tilted quadrilateral": [[(-0.5, 1.0), (0.2, 1.5), (0.6, 1.2), (0.1, 0.8)]],
    "two obstacles": [[(-2.0, 2.0), (-0.2, 2.0)], [(0.5, 3.0), (1.5, 3.2)]],
}


def _flux_numeric(field, a, b, points=40_000):
    """The flux of J across a -> b (its left normal), by the midpoint rule."""
    tx, ty = b[0] - a[0], b[1] - a[1]
    length = math.hypot(tx, ty)
    nx, ny = -ty / length, tx / length
    total = 0.0
    for k in range(points):
        t = (k + 0.5) / points
        j = vector_flux(field, (a[0] + t * tx, a[1] + t * ty))
        total += j[0] * nx + j[1] * ny
    return abs(total) * length / points


def test_an_obstacle_splits_what_a_point_sees():
    field = LambertianSegments([[F, G]], obstacles=CASES["centred segment"])
    seen = field.intervals((0.0, 4.0))
    assert [(iv.edge_a, iv.edge_b) for iv in seen] == [("S0.A", "O0.v0"), ("O0.v1", "S0.B")]
    assert seen[0].point_b == (-0.3, 2.0) and seen[1].point_a == (0.3, 2.0)
    assert [(iv.edge_a, iv.edge_b) for iv in field.intervals((0.2, 3.0))] == [("O0.v1", "S0.B")]   # the left one hidden
    assert len(field.intervals((0.0, 1.0))) == 1                                                  # nearer than it
    with pytest.raises(FieldError, match="inside obstacle 0"):
        LambertianSegments([[F, G]], obstacles=CASES["tilted quadrilateral"]).intervals((0.2, 1.1))
    assert LambertianSegments.from_dict(field.as_dict()).obstacles == field.obstacles


def test_without_obstacles_the_windows_are_hottels_strings():
    for target in (TARGET, TARGET[::-1], ((0.5, 3.0), (2.5, 1.0))):
        strings = et.etendue_strings((F, G), target).U
        assert et._windows(F, G, target[0], target[1], 1.0, []).U == pytest.approx(strings, abs=1e-12)


@pytest.mark.parametrize("name", sorted(CASES))
def test_with_obstacles_the_etendue_is_the_flux_of_j(name):
    result = et.etendue_strings((F, G), TARGET, obstacles=CASES[name])
    field = LambertianSegments([[F, G]], obstacles=CASES[name])
    assert result.U == pytest.approx(_flux_numeric(field, *TARGET), abs=1e-9)
    assert result.crossed == () and result.windows
    assert all(w["U"] >= 0 for w in result.windows)


def test_a_hidden_target_is_refused():
    with pytest.raises(et.EtendueError, match="hide the whole target"):
        et.etendue_strings((F, G), TARGET, obstacles=[[(-5.0, 2.0), (5.0, 2.0)]])


def _traced_share(blockers, a, b, width=2.0, density=5.0):
    """The share of a Lambertian die's power that crosses a -> b, traced, past the blockers. The die
    samples its positions and angles on a grid, not at random: the share is then a quadrature,
    within 0.1 % at density 5 (0.7 % at 2, 0.02 % at 10) in under a second, where random sampling
    needs 800 000 rays for 1 %."""
    s = Scene()
    s.ray_density = density
    die = Beam(s, {"p1": {"x": width / 2, "y": 0.0}, "p2": {"x": -width / 2, "y": 0.0}, "brightness": 1.0,
                   "lambert": True, "emisAngle": 180})
    die.name = "die"
    s.add_object(die)
    for k, (p, q) in enumerate(blockers):
        b_ = Blocker(s, {"p1": {"x": p[0], "y": p[1]}, "p2": {"x": q[0], "y": q[1]}})
        b_.name = f"b{k}"
        s.add_object(b_)
    segments, emitted = mf._trace(s, 1, 4_000_000)
    ux, uy = b[0] - a[0], b[1] - a[1]
    crossed = 0.0
    for (px, py), (qx, qy), power in segments:
        dx, dy = qx - px, qy - py
        den = dx * uy - dy * ux
        if den == 0.0:
            continue
        t = ((a[0] - px) * uy - (a[1] - py) * ux) / den
        s_ = ((a[0] - px) * dy - (a[1] - py) * dx) / den
        if 0.0 <= t <= 1.0 and 0.0 <= s_ <= 1.0:
            crossed += power
    return crossed / emitted["die"]


@pytest.mark.validation
def test_the_etendue_past_an_obstacle_is_the_traced_share():
    U = et.etendue_strings((F, G), TARGET, obstacles=CASES["centred segment"]).U
    assert _traced_share([CASES["centred segment"][0]], *TARGET) == pytest.approx(U / 4.0, rel=0.003)


@pytest.mark.validation
def test_the_kohler_shadow():
    """Application 7.5: a die of 1, the primary's aperture of 6 at 5, a centred secondary at 4."""
    die, aperture = ((-0.5, 0.0), (0.5, 0.0)), ((-3.0, 5.0), (3.0, 5.0))
    total = et.etendue_strings(die, aperture).U
    shadow = {w: 1 - et.etendue_strings(die, aperture, obstacles=[[(-w / 2, 4.0), (w / 2, 4.0)]]).U / total
              for w in (0.25, 0.5, 1.0, 2.0)}
    widths = sorted(shadow)
    assert all(shadow[a] < shadow[b] for a, b in zip(widths, widths[1:]))
    assert shadow[1.0] == pytest.approx(0.2399, abs=1e-4)
    traced = _traced_share([((-0.5, 4.0), (0.5, 4.0))], *aperture, width=1.0)
    assert traced == pytest.approx(total * (1 - shadow[1.0]) / 2.0, rel=0.003)


@pytest.mark.validation
def test_the_gap():
    """Application 7.3: a die of 1; the reflector starts at rim points 0.3 out and 1 up; the light
    under them leaves through the windows there, and the mirror starts on the flow line through
    the rim, a hyperbola with its foci at the die's edges."""
    die, rim = ((-0.5, 0.0), (0.5, 0.0)), (0.8, 1.0)
    window = ((0.8, 0.0), rim)
    U = et.etendue_strings(die, window).U
    loss = 2 * U / 2.0                                       # both sides, over the die's 2nW
    assert loss == pytest.approx(0.4039, abs=1e-4)
    # a die of 1 at density 5 has five positions, and the window starts on its line (grazing light):
    # density 10 (25 000 rays) for the same 0.3 %
    assert _traced_share([], *window, width=1.0, density=10.0) == pytest.approx(U / 2.0, rel=0.003)
    field = LambertianSegments([list(die)])
    line = flow_line(field, rim, step=0.01, max_length=2.0)
    d = [abs((math.dist(p, die[1]) - math.dist(p, die[0])) - (math.dist(rim, die[1]) - math.dist(rim, die[0])))
         for p in line.points]
    assert max(d) < 1e-7                                     # |P F| - |P G| constant: a hyperbola
