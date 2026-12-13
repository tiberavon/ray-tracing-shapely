"""
Python-specific module: test the shell mixer in 3D -- a dome of Köhler cells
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
The 3D shell mixer (`freeform.ShellDome`, `kohler_view.apparent_origins_3d`, `C-KOH-08`)
===============================================================================
- through every cell, light from the emitter's middle goes to the cell's Q,
  and light through its P leaves as if from the middle;
- on a cell's meridian it is the 2D shell, traced by the 2D engine;
- both faces are whole: the nearest (farthest) of all the cells' ovals;
- an off-axis die appears as the whole emitter from every side, where a bare
  one stays in its place;
- what misses is counted, and what cannot be traced is refused.

An emitter 1 wide, the dome 2 to 3.2 above it: 15 rings, 499 cells.
===============================================================================
"""

import json
import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.kohler_view import apparent_origins_3d
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.simulator import Simulator
from ray_tracing_shapely.optical_elements.freeform import ShellDome
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerError
from ray_tracing_shapely.optical_elements.prisms.kohler_shell import ShellMixer
from ray_tracing_shapely.optical_elements.sources.ray_set_source import RaySetSource


@pytest.fixture(scope="module")
def dome():
    return ShellDome(1.0, 2.0, 3.2)


def _die(x, y, side, n, seed=1):
    """n Lambertian rays, up, from a square of the emitter's plane."""
    g = np.random.default_rng(seed)
    o = np.column_stack([x + side * (g.random(n) - 0.5), y + side * (g.random(n) - 0.5), np.zeros(n)])
    s, f = np.sqrt(g.random(n)), 2.0 * math.pi * g.random(n)
    return o, np.column_stack([s * np.cos(f), s * np.sin(f), np.sqrt(1.0 - s * s)])


def _from_line(point, direction, target):
    """How far the line passes from the target."""
    return np.linalg.norm(np.cross(target - point, direction), axis=1)


def test_c_koh_08_the_middle_s_light_goes_to_each_cells_q_and_p_s_leaves_as_if_from_the_middle(dome):
    o, d = _die(0.0, 0.0, 0.0, 2000)
    t = dome.trace(o, d)
    k = t.through
    assert t.kept[k].all() and len(set(t.cell_in[k])) > 400
    inside = t.points[k, 2] - t.points[k, 1]
    inside /= np.linalg.norm(inside, axis=1)[:, None]
    assert _from_line(t.points[k, 1], inside, dome.cells["Q"][t.cell_in[k]]).max() < 1e-9
    # from E through P exactly: on through Q, out along the line from E
    p = dome.cells["P"] / np.linalg.norm(dome.cells["P"], axis=1)[:, None]
    out = dome.trace(np.zeros_like(p), p)
    assert out.kept.all()
    # rays in the glass from each cell's P, by the outer face alone
    cell = np.arange(dome.count)
    aim = dome.cells["Q"] - dome.cells["P"] + 0.02 * np.array([[1.0, -0.7, 0.4]])
    aim /= np.linalg.norm(aim, axis=1)[:, None]
    far, at, m = dome.meet("outer", dome.cells["P"], aim)
    assert (at == cell).all()
    c = np.sum(m * aim, axis=1)[:, None]
    root = np.sqrt(1.0 - dome.n ** 2 * (1.0 - c * c))
    leaves = dome.n * aim + (root - dome.n * c) * m
    assert _from_line(dome.cells["P"] + far[:, None] * aim, leaves, np.zeros((1, 3))).max() < 1e-9


def test_c_koh_08_on_a_cells_meridian_the_dome_is_the_2d_shell(dome):
    first, count, polar = dome.rings[4]                            # an even ring: a cell on the azimuth 0
    assert abs(math.atan2(*dome.cells["P"][first][[1, 0]])) < 1e-12
    scene = Scene()
    scene.add_object(ShellMixer(scene, (-0.5, 0.0), (0.5, 0.0), (0.0, 2.0), (0.0, 3.2), 0.002,
                                partial_reflect=False))
    xs = [-0.4, -0.1, 0.0, 0.25, 0.35]
    goal = dome.cells["P"][first]
    rays = [(goal[0] + a - x, goal[2]) for x, a in zip(xs, (0.02, -0.03, 0.05, 0.0, -0.02))]
    scene.add_object(RaySetSource.from_rays(scene, [(x, 0.0) for x in xs], rays, [1.0] * len(xs)))
    sim = Simulator(scene)
    sim.run()
    flat = {}
    for r in sim.lineage.get_roots():
        last = sim.lineage.get_descendants(r.uuid)[-1]
        a = math.atan2(last.p2["x"] - last.p1["x"], last.p2["y"] - last.p1["y"])
        flat[r.p1["x"]] = (last.p1["x"], last.p1["y"], a)
    t = dome.trace([(x, 0.0, 0.0) for x in xs], [(a, 0.0, b) for a, b in rays])
    assert t.kept.all() and (t.cell_in == first).all()
    for x, q, d in zip(xs, t.points[:, 2], t.direction):
        assert (q[0], q[2], math.atan2(d[0], d[2])) == pytest.approx(flat[x], abs=2e-5)
        assert abs(q[1]) < 1e-12 and abs(d[1]) < 1e-12


def test_c_koh_08_the_faces_are_the_envelopes_of_all_the_ovals(dome):
    g = np.random.default_rng(0)
    z, phi = g.uniform(math.cos(dome.foot), 1.0, 300), g.uniform(-math.pi, math.pi, 300)
    u = np.column_stack([np.sqrt(1.0 - z * z) * np.cos(phi), np.sqrt(1.0 - z * z) * np.sin(phi), z])
    for face in ("inner", "outer"):
        r, _ = dome.radius(face, u)
        x = np.repeat((u * r[:, None])[:, None, :], dome.count, axis=1)
        every = dome._level(face, x, np.arange(dome.count)[None, :])[0]
        assert np.abs(every.min(axis=1)).max() < 1e-9               # on the nearest oval, past none
        # no step anywhere: a nearby direction's face is nearby
        near = u + 1e-6 * np.array([0.3, -0.8, 0.5])
        near /= np.linalg.norm(near, axis=1)[:, None]
        assert np.abs(dome.radius(face, near)[0] - r).max() < 5e-6


def test_c_koh_08_rays_from_one_point_appear_at_it_from_every_side():
    """One ray to each view from (0.3, 0.2), cut anywhere along its line: each view sees that point, and only it;
    a ray that did not leave (NaN) is not counted."""
    s, c = math.sin(math.radians(30.0)), math.cos(math.radians(30.0))
    d = np.array([(0, 0, 1), (s, 0, c), (-s, 0, c), (0, s, c), (0, -s, c), (np.nan, np.nan, np.nan)], float)
    o = np.array([0.3, 0.2, 0.0])
    p = o + np.array([2.0, 1.0, 3.0, 1.5, 0.5, 0.0])[:, None] * np.nan_to_num(d)
    p[-1] = np.nan
    seen = apparent_origins_3d(p, d, 1.0)
    assert set(seen) == {"top", "+x", "-x", "+y", "-y"}
    for v in seen.values():
        assert v["rays"] == 1 and v["inside"] == 1.0
        assert v["mean_x"] == pytest.approx(0.3, abs=1e-12) and v["mean_y"] == pytest.approx(0.2, abs=1e-12)
        assert v["spread_x"] == pytest.approx(0.0, abs=1e-12) and v["spread_y"] == pytest.approx(0.0, abs=1e-12)
    with pytest.raises(ValueError, match="no ray leaves towards"):
        apparent_origins_3d(p[:1], d[:1], 1.0)


@pytest.mark.validation
def test_c_koh_08_a_die_off_the_axis_appears_as_the_whole_emitter_from_every_side(dome):
    o, d = _die(0.3, 0.0, 0.02, 20_000)
    t = dome.trace(o, d)
    bare = apparent_origins_3d(o, d, 1.0)
    assert all(v["mean_x"] == pytest.approx(0.3, abs=1e-3) and v["spread_x"] < 0.01 for v in bare.values())
    seen = apparent_origins_3d(t.points[:, 2], t.direction, 1.0)
    assert set(seen) == {"top", "+x", "-x", "+y", "-y"}
    for name, v in seen.items():
        along, across = (v["mean_y"], v["mean_x"]) if "y" in name else (v["mean_x"], v["mean_y"])
        assert abs(along) < 0.12 and abs(across) < 0.04
        assert all(0.24 < v[k] < 0.35 for k in ("spread_x", "spread_y"))          # uniform: 0.289
        assert v["inside"] > 0.8
    with pytest.raises(ValueError, match="no ray leaves"):
        apparent_origins_3d([(0.0, 0.0, 1.0)], [(0.0, 0.0, 1.0)], 1.0)


@pytest.mark.validation
def test_c_koh_08_what_misses_is_counted_and_what_cannot_be_is_refused(dome):
    r = dome.trace(*_die(0.0, 0.0, 0.0, 20_000)).report()
    assert r["missed"] == pytest.approx(dome.report()["under_the_foot"], abs=0.01)
    assert r["crosstalk"] == 0.0 and sum(r.values()) == pytest.approx(1.0)
    # the emitter is a disc: clean to about 0.8 of its radius, some crossing at the rim, much past it
    clean, rim, corner = (dome.trace(*_die(x, y, 0.02, 5000)).report()["crosstalk"]
                          for x, y in ((0.4, 0.0), (0.5, 0.0), (0.5, 0.5)))
    assert clean == 0.0 and 0.03 < rim < 0.12 and corner > 0.5
    assert json.dumps(dome.report()) and dome.count == sum(c for _, c, _ in dome.rings)
    for args in ((0.0, 2.0, 3.0), (1.0, 3.0, 2.0)):
        with pytest.raises(ValueError, match="dome over an emitter"):
            ShellDome(*args)
    with pytest.raises(KohlerError):
        ShellDome(1.0, 2.0, 3.2, n=0.9)
    with pytest.raises(ValueError, match="outside the dome's hollow"):
        dome.trace([(0.0, 0.0, 2.5)], [(0.0, 0.0, 1.0)])
