"""
Python-specific module: test freeform export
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
A height-field face as a NURBS control net (C-FREEFORM-02)
===============================================================================
- the net's point at parameters (u, v) is the face's point at the matching
  (x, y), to rounding: on uneven knots, with a fold (multiplicity p) and with
  a jump (p + 1), on a domain off the origin; in mm at a scale, every length
  times the scale;
- the folds and jumps are named; a vertex outside the face is refused.
===============================================================================
"""

from __future__ import annotations

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.freeform import BSplineSurface, creases, nurbs_net


def _face(knots_x, knots_y, seed=0):
    rng = np.random.default_rng(seed)
    shape = (len(knots_x) - 4, len(knots_y) - 4)
    return BSplineSurface(knots_x, knots_y, rng.normal(scale=0.1, size=shape))


def _check(face, net, k=1.0):
    (x0, x1), (y0, y1) = face.domain
    u, v = np.meshgrid(np.linspace(0, 1, 53), np.linspace(0, 1, 47), indexing="ij")
    P = net.evaluate(u, v)
    vx, vy, vz = (c / k for c in net.vertex)
    x, y = x0 + u * (x1 - x0), y0 + v * (y1 - y0)
    assert np.abs(P[..., 0] / k + vx - x).max() < 1e-13
    assert np.abs(P[..., 1] / k + vy - y).max() < 1e-13
    assert np.abs(P[..., 2] / k + vz - face.sag(x, y)).max() < 1e-13


def test_c_freeform_02_the_net_is_the_face():
    uneven = [-0.4, -0.4, -0.4, -0.4, -0.1, 0.25, 0.3, 0.9, 1.3, 1.3, 1.3, 1.3]
    fold = [-1.0] * 4 + [-0.5, 0.0, 0.0, 0.0, 0.5] + [1.0] * 4
    jump = [-1.0] * 4 + [-0.37, 0.11, 0.11, 0.11, 0.11, 0.6] + [1.0] * 4
    for kx, ky in ((uneven, fold), (fold, uneven), (jump, uneven)):
        face = _face(kx, ky)
        _check(face, nurbs_net(face))
    face = _face(uneven, fold, seed=3)
    scale = mfg.PhysicalScale.from_lengths("aperture", "20 mm", 2.0)       # 10 mm per unit
    net = nurbs_net(face, scale=scale)
    assert net.units == "mm" and net.mm_per_unit == pytest.approx(10.0)
    _check(face, net, 10.0)
    d = net.to_dict()
    assert d["type"] == "nurbs" and np.allclose(d["weights"], 1.0) and len(d["u_knots"]) == len(uneven)


def test_c_freeform_02_the_vertex_and_the_creases():
    off = _face([0.5] * 4 + [1.0] + [2.0] * 4, [0.0] * 4 + [1.0] * 4)
    net = nurbs_net(off)
    assert net.vertex[:2] == (1.25, 0.5)                                    # (0, 0) outside: the centre
    assert net.vertex[2] == pytest.approx(off.sag(1.25, 0.5)[0])
    assert nurbs_net(off, vertex=(0.6, 0.1)).vertex[:2] == (0.6, 0.1)
    with pytest.raises(ValueError, match="outside the face's domain"):
        nurbs_net(off, vertex=(0.0, 0.0))
    fold = [-1.0] * 4 + [0.0] * 3 + [1.0] * 4
    jump = [-1.0] * 4 + [0.25] * 4 + [1.0] * 4
    c = creases(_face(fold, jump))
    assert [(e["axis"], e["at"], e["kind"]) for e in c] == [("x", 0.0, "fold"), ("y", 0.25, "jump")]
    assert creases(_face([0.0] * 4 + [0.5] + [1.0] * 4, [0.0] * 4 + [1.0] * 4)) == []
    assert nurbs_net(_face(fold, jump)).creases == tuple(c)
