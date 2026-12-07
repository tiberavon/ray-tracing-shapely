"""
Python-specific module: test the 3D SMS lens with a thin edge (C-SMS3D-01, C-SMS3D-02, C-SMS3D-03)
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
The RR SMS 3D lens with a thin edge, and the face fitted to its points
===============================================================================
- In the plane y = 0 the 3D design is the 2D one: the chains from the edge
  point at phi = 0 stay in the plane, on the 2D design's points, with its
  wedge (C-SMS3D-01).
- Every chain step is at the edge's optical path; the edge is the ellipse
  of eq. 9.54, its semi-axes c of eq. 9.55 and c cos theta (C-SMS3D-02).
- A height field fitted to points and normals reproduces a cubic exactly;
  a normal in the plane or a point off the rectangle is refused; the local
  basis is the dense one's nonzero columns (C-SMS3D-03).
===============================================================================
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.freeform import fit_height_field
from ray_tracing_shapely.optical_elements.freeform.bspline import basis, local_basis
from ray_tracing_shapely.optical_elements.prisms.sms_adjust import Front
from ray_tracing_shapely.optical_elements.prisms.thin_edge import design_thin_edge_lens
from ray_tracing_shapely.optical_elements.sms3d import Front3D, design_thin_edge_lens_3d, path_difference

THETA, N, F, H = 5.0, 1.5, 1.0, 3.0         # inputs at +-5 deg, receivers 1 apart, 3 below the edge plane


def _d3(a):
    return (math.sin(math.radians(a)), 0.0, -math.cos(math.radians(a)))


def _d2(a):
    return (math.sin(math.radians(a)), -math.cos(math.radians(a)))


FRONTS = (Front3D.plane((0, 0, 10), _d3(THETA)), Front3D.plane((0, 0, 10), _d3(-THETA)),
          Front3D.point((-F / 2, 0, -H)), Front3D.point((F / 2, 0, -H)))


@pytest.fixture(scope="module")
def lens():
    return design_thin_edge_lens_3d(*FRONTS, N, h=0.0, reach=20.0, edge_points=4, seeds=3)


def test_c_sms3d_01_in_the_plane_y_0_the_design_is_the_2d_one(lens):
    plane = [c for c in lens.chains if c["phi"] == 0.0]
    pts = np.array([p for c in plane for p in c["top"] + c["bottom"]])
    assert np.abs(pts[:, 1]).max() < 1e-12
    fronts_2d = (Front.plane((0.0, 10.0), _d2(THETA)), Front.plane((0.0, 10.0), _d2(-THETA)),
                 Front.point((-F / 2, -H)), Front.point((F / 2, -H)))
    flat = design_thin_edge_lens(*fronts_2d, N, float(lens.edge[0][0]), edge_y=0.0, seeds=3, delta=lens.delta)
    n_T, n_B = lens.edge_normals[0]
    assert np.hypot(n_T[0] - flat.n_T[0], n_T[2] - flat.n_T[1]) < 1e-9 and abs(n_T[1]) < 1e-12
    assert np.hypot(n_B[0] - flat.n_B[0], n_B[2] - flat.n_B[1]) < 1e-9
    for face, flat_face in (("top", flat.top), ("bottom", flat.bottom)):
        ours = np.array([p[[0, 2]] for c in plane for p in c[face]])
        theirs = np.array([q.p for q in flat_face if q.p[0] > 0.0])
        gap = np.min(np.linalg.norm(ours[:, None, :] - theirs[None, :, :], axis=2), axis=1)
        assert gap.max() < 1e-9, face


def test_c_sms3d_02_every_step_is_at_the_edge_path_and_the_edge_is_the_ellipse_of_eq_9_54(lens):
    assert lens.path_errors()["steps"] < 1e-12 * lens.S
    t = math.radians(THETA)
    c = math.sqrt(F ** 2 - 4 * H ** 2 * math.tan(t) ** 2) / (2 * math.sin(t))      # eq. 9.55, h above R1R2
    outline = lens.edge_outline(48)
    assert np.abs((outline[:, 0] / c) ** 2 + (outline[:, 1] / (c * math.cos(t))) ** 2 - 1.0).max() < 1e-12
    for P in lens.edge:
        assert abs(path_difference(P, *FRONTS)) < 1e-12 * lens.S
    # Both faces meet on the edge, their normals there making the wedge; the top is above the bottom inside.
    assert np.abs(lens.top[0][:, 2]).min() == 0.0 and lens.top[0][:, 2].max() > 1.0
    assert lens.bottom[0][:, 2].min() < 0.0


def test_c_sms3d_03_a_height_field_fitted_to_points_and_normals_reproduces_a_cubic():
    rng = np.random.default_rng(1)
    x, y = rng.uniform(-2, 2, 3000), rng.uniform(-1, 1, 3000)

    def z(x, y):
        return 0.1 * x ** 3 - 0.2 * x * y ** 2 + 0.3 * y ** 2 - x

    pts = np.column_stack([x, y, z(x, y)])
    nrm = np.column_stack([-(0.3 * x ** 2 - 0.2 * y ** 2 - 1.0), -(-0.4 * x * y + 0.6 * y), np.ones_like(x)])
    fit = fit_height_field(pts, -nrm, ((-2, 2), (-1, 1)), (7, 5), smoothing=0.0)   # either orientation
    assert fit.sag_error < 1e-10 and fit.normal_error_deg < 1e-8
    xs, ys = np.linspace(-2, 2, 9), np.linspace(-1, 1, 9)
    assert np.abs(fit.surface.sag(xs, ys) - z(xs, ys)).max() < 1e-10
    with pytest.raises(ValueError, match="in the plane"):
        fit_height_field(pts, np.column_stack([nrm[:, :2], np.zeros_like(x)]), ((-2, 2), (-1, 1)), (7, 5))
    with pytest.raises(ValueError, match="outside the domain"):
        fit_height_field(pts, nrm, ((-1, 1), (-1, 1)), (7, 5))


def test_the_local_basis_is_the_dense_one_s_nonzero_columns():
    rng = np.random.default_rng(2)
    for t, p in ((np.r_[0, 0, 0, 0, .3, .3, .5, .8, 1, 1, 1, 1], 3), (np.r_[0, 0, .2, .2, .7, 1, 1], 1)):
        x = np.r_[rng.uniform(0, 1, 200), 0.0, 1.0, 0.3, 0.5]
        for deriv in range(p + 2):
            first, values = local_basis(t, p, x, deriv)
            rebuilt = np.zeros((x.size, len(t) - p - 1))
            np.put_along_axis(rebuilt, first[:, None] + np.arange(p + 1), values, axis=1)
            assert np.abs(rebuilt - basis(t, p, x, deriv)).max() < 1e-12 * max(1.0, np.abs(values).max())
