"""
Python-specific module: test the two-plate Köhler integrator -- the channel split across an air gap, each plate a glass attached to the scene axis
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
The two-plate Köhler channel (`kohler_plates`, `C-KOH-01`)
===============================================================================
No example of the book checks this channel. It is checked by:

- the path across the gap: Fermat's (the least over the crossing points) and
  Snell's at both flat faces;
- each channel's own equations (eq. 12.1-12.6 with that path), and its
  lenticulations sending E to Q and P to R through the faces;
- the limit: as the gap closes, the channel is the book's one-piece channel
  (`kohler.kohler_channel`, Example 12.1's layout);
- the plates: one spline per lenticulated face, labelled, symmetric, each a
  recipe; attached to the scene axis, plate 2's shift is one number;
- traced (`pattern_sweep`): the pattern against the shift.

The layout is Example 12.1's (E1E2 0.8 wide at y = 2, R1R2 1 wide at
y = -2.5, P0 at 0.6, Q0 at -0.6, n = 1.5), the flat faces at y = 0.1 and -0.1.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.glass_geometry import glass_to_polygon
from ray_tracing_shapely.analysis.misalignment import pattern_sweep
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.blocker.blocker import Blocker
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerError, kohler_channel
from ray_tracing_shapely.optical_elements.prisms.kohler_plates import (KohlerPlate, LayeredPath, kohler_plates,
                                                                       march_plates, plate_channel)
from ray_tracing_shapely.optical_elements.prisms.nonimaging_geometry import rfr

E1, E2, R1, R2 = (-0.4, 2.0), (0.4, 2.0), (-0.5, -2.5), (0.5, -2.5)
P0, Q0 = (0.0, 0.6), (0.0, -0.6)
FACES = (0.1, -0.1)
N = 1.5


def _mid(a, b):
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def _unit(v):
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def test_the_path_across_the_gap_is_fermats_and_refracts_by_snell():
    layers = LayeredPath(N, *FACES)
    P, Q = (0.1, 0.5), (0.7, -0.35)
    d = layers.direction(P, Q)
    a = (P[0] + d[0] * (P[1] - FACES[0]) / -d[1], FACES[0])            # where it leaves plate 1
    sin_b = N * d[0]
    b_dir = (sin_b, -math.sqrt(1 - sin_b * sin_b))
    b = (a[0] + b_dir[0] * (FACES[0] - FACES[1]) / -b_dir[1], FACES[1])  # where it enters plate 2
    assert b[0] + d[0] * (FACES[1] - Q[1]) / -d[1] == pytest.approx(Q[0], abs=1e-12)  # same angle in both plates
    total = N * math.dist(P, a) + math.dist(a, b) + N * math.dist(b, Q)
    assert layers.path(P, Q) == pytest.approx(total, abs=1e-12)

    def through(xa, xb):
        return N * math.dist(P, (xa, FACES[0])) + math.dist((xa, FACES[0]), (xb, FACES[1])) \
            + N * math.dist((xb, FACES[1]), Q)
    best = min(_least(lambda xb: through(xa, xb), -1.0, 2.0) for xa in np.linspace(a[0] - 0.05, a[0] + 0.05, 201))
    assert layers.path(P, Q) <= best + 1e-9 and layers.path(P, Q) == pytest.approx(best, abs=1e-6)
    with pytest.raises(KohlerError):
        LayeredPath(N, -0.1, 0.1)


def _least(f, lo, hi, tol=1e-12):
    """The least of a unimodal f on [lo, hi], by golden section (numpy only: scipy is not a dependency)."""
    g = (math.sqrt(5.0) - 1.0) / 2.0
    c, d = hi - g * (hi - lo), lo + g * (hi - lo)
    while hi - lo > tol:
        if f(c) < f(d):
            hi, d = d, c
            c = hi - g * (hi - lo)
        else:
            lo, c = c, d
            d = lo + g * (hi - lo)
    return f(0.5 * (lo + hi))


def test_each_channel_keeps_its_paths_and_three_equal_etendues():
    march = march_plates((E1, E2), (R1, R2), P0, Q0, FACES, N)
    layers, d = LayeredPath(N, *FACES), math.dist
    W = layers.path
    for ch in march.channels:
        E, R, P, Q = _mid(E1, E2), _mid(R1, R2), _mid(ch.p1, ch.p2), _mid(ch.q1, ch.q2)
        assert ch.residual < 1e-12
        assert d(E, ch.p1) + W(ch.p1, Q) == pytest.approx(d(E, ch.p2) + W(ch.p2, Q), abs=1e-12)
        assert W(P, ch.q1) + d(ch.q1, R) == pytest.approx(W(P, ch.q2) + d(ch.q2, R), abs=1e-12)
        assert ch.u1 == pytest.approx(ch.u2, abs=1e-12) and ch.u2 == pytest.approx(ch.u3, abs=1e-12)
        for q in ch.top:                           # the entrance oval: E's ray refracted onto the path to Q
            inc = _unit((q.p[0] - E[0], q.p[1] - E[1]))
            out = rfr((-inc[0], -inc[1]), (-q.n[0], -q.n[1]) if q.n[1] > 0 else q.n, 1.0, N)
            assert out == pytest.approx(layers.direction(q.p, Q), abs=1e-10)
        for q in ch.bottom:                        # the exit oval: P's path refracted toward R
            inc = layers.direction(P, q.p)
            out = rfr((-inc[0], -inc[1]), (-q.n[0], -q.n[1]) if q.n[1] > 0 else q.n, N, 1.0)
            assert out == pytest.approx(_unit((R[0] - q.p[0], R[1] - q.p[1])), abs=1e-10)
    chs = march.channels
    assert march.stopped == "face" and len(chs) == 3
    assert [c.etendue for c in chs] == pytest.approx([0.19815, 0.08944, 0.04222], abs=1e-5)
    assert all(min(q.p[1] for q in c.top) - FACES[0] >= 0.05 for c in chs)


def test_as_the_gap_closes_the_channel_is_the_books_one_piece_channel():
    one = kohler_channel((E1, E2), (R1, R2), P0, Q0, N)                # Example 12.1's first channel
    for gap, tol in ((2e-3, 5e-3), (2e-7, 1e-6)):
        two = plate_channel((E1, E2), (R1, R2), P0, Q0, (gap / 2, -gap / 2), N)
        assert math.dist(two.p2, one.p2) < tol and math.dist(two.q2, one.q2) < tol
        assert two.etendue == pytest.approx(one.etendue, abs=tol)
    with pytest.raises(KohlerError, match="flat face"):
        plate_channel((E1, E2), (R1, R2), P0, Q0, (0.7, -0.1), N)


def _plates(scene=None, **kw):
    scene = scene or Scene()
    a, b = kohler_plates(scene, E1, E2, R1, R2, P0, Q0, FACES, 0.02, **kw)
    scene.add_object(a)
    scene.add_object(b)
    return scene, a, b


def test_the_plates_are_labelled_symmetric_recipes_and_plate_two_shifts_on_the_axis():
    scene, a, b = _plates()
    for p, lent in ((a, "KT"), (b, "KB")):
        assert len(p.path) == 4
        assert {p._functional_labels[i][0] for i in range(4)} == {lent, "FLAT", "RIM"}
        assert glass_to_polygon(p).is_valid
        assert sym.report_of(p).all_hold
        assert p.report()["share_of_emitter"] == pytest.approx(2 * sum((0.19815, 0.08944, 0.04222)) / 1.6,
                                                               abs=1e-4)
    ya = [v["y"] for v in a.path]
    yb = [v["y"] for v in b.path]
    assert min(ya) == pytest.approx(FACES[0]) and max(yb) == pytest.approx(FACES[1])
    back = sf.scene_from_dict(sf.scene_to_dict(scene))
    assert back.objs[0].path == a.path and back.objs[1].path == b.path
    sym.add_axis(scene)
    sym.attach(scene, "plate1")
    sym.attach(scene, "plate2")
    before = glass_to_polygon(b).centroid
    sym.set_attachment(scene, "plate2", decenter=0.1)
    after = glass_to_polygon(b).centroid
    assert abs(after.x - before.x) == pytest.approx(0.1, abs=1e-9) and after.y == pytest.approx(before.y)
    assert glass_to_polygon(a).centroid.x == pytest.approx(0.0, abs=1e-9)
    with pytest.raises(KohlerError, match="too wide"):
        KohlerPlate(Scene(), E1, E2, R1, R2, P0, Q0, FACES, 0.3)
    with pytest.raises(KohlerError, match="'entrance' or 'exit'"):
        KohlerPlate(Scene(), E1, E2, R1, R2, P0, Q0, FACES, 0.02, which="middle")


RECEIVER = ((2.5, -2.5), (-2.5, -2.5))                 # counted going down: bin 0 at x = +2.5


def _scene(shift, density):
    scene, a, _ = _plates(partial_reflect=False)
    sym.add_axis(scene)
    sym.attach(scene, "plate1")
    sym.attach(scene, "plate2", decenter=shift)
    x_out = max(abs(v["x"]) for v in a.path)
    for s in (-1, 1):                                  # only light through plate 1 reaches the receiver
        scene.add_object(Blocker(scene, {"p1": {"x": s * x_out, "y": 0.7}, "p2": {"x": s * 8.0, "y": 0.7}}))
    scene.add_object(Beam(scene, {"p1": {"x": E1[0], "y": E1[1]}, "p2": {"x": E2[0], "y": E2[1]},
                                  "brightness": 1.0, "lambert": True, "emisAngle": 179.9, "random": True}))
    scene.ray_density = density
    return scene


def _centroid(profile):
    p = np.asarray(profile, float)
    x = 2.5 - (np.arange(len(p)) + 0.5) * 5.0 / len(p)
    return float((p * x).sum() / p.sum())


def test_traced_the_shift_moves_the_pattern_and_breaks_its_shape():
    """Traced only (no book check): the emitter's light through both plates onto a line 5 wide at the
    receiver's level. Centred, the pattern is R1R2's top hat. Plate 2 shifted 0.2 either way, the
    pattern moves the shift's way but does not keep its shape: these channels are not periodic (P's
    pitch 0.40, 0.25, 0.16), so a shifted exit lenticulation takes light from its neighbour's entrance.

    Measured at density 4 (seeds 1, 2; 25 bins): shape change 0.37 rms at a shift of 0.02, 0.72 at 0.05,
    0.83-0.99 at 0.1-0.3, its noise 0.20-0.24; the centroid moves 0.03-0.11; the power unchanged within 6%.
    Opening the gap by 0.1-0.8 keeps the centroid (within 0.005) and changes the shape by 0.32-0.77."""
    sw = pattern_sweep(lambda v: _scene(v, 3.0), (0.0, -0.2, 0.2), RECEIVER, bins=25, seeds=(1, 2))
    c = [_centroid(r.profile) for r in sw.rows]
    assert abs(c[0]) < 0.1
    assert c[1] < c[0] - 0.05 and c[2] > c[0] + 0.05
    for i in (1, 2):
        d = sw.shape_difference(i)
        assert d["rms"] > 1.5 * d["rms_noise"], d
    assert [r.power for r in sw.rows] == pytest.approx([sw.rows[0].power] * 3, rel=0.1)
