"""
Python-specific module: test the SMS 3D Köhler lens (C-K3D-03)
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
Köhler channels cut into an SMS 3D lens (Chaves §12.6)
===============================================================================
- The channels' edges in the plane y = 0 conserve the étendue,
  U1 = U2 = U3, channel by channel.
- A Cartesian oval patch contains its curve and sends its front's rays
  through its target curve, every point at its g curve's optical path.
- Both constructions build; each face is one B-spline with a step at
  every channel edge but the axis.
===============================================================================
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.freeform import fit_height_field
from ray_tracing_shapely.optical_elements.prisms.sms_adjust import Front, adjust_path_lengths
from ray_tracing_shapely.optical_elements.prisms.sms_chain import SMSPoint
from ray_tracing_shapely.optical_elements.sms3d import (Front3D, IsoCurve, Kohler3DError, SeedCurve,
                                                       design_seeded_lens_3d, design_sms_kohler_3d, oval_patch, refract)

THETA, F, H, N, T = 5.0, 1.0, 6.0, 1.5, 0.6
RECT = ((-0.9, 0.9), (-0.85, 0.85))


def _d3(a):
    return (math.sin(math.radians(a)), 0.0, -math.cos(math.radians(a)))


def _d2(a):
    return (math.sin(math.radians(a)), -math.cos(math.radians(a)))


FRONTS = (Front3D.plane((0, 0, 10), _d3(THETA)), Front3D.plane((0, 0, 10), _d3(-THETA)),
          Front3D.point((-F / 2, 0, -H)), Front3D.point((F / 2, 0, -H)))


@pytest.fixture(scope="module")
def base():
    flat = adjust_path_lengths(Front.plane((0.0, 10.0), _d2(THETA)), Front.plane((0.0, 10.0), _d2(-THETA)),
                               Front.point((-F / 2, -H)), Front.point((F / 2, -H)), SMSPoint((0.0, 0.0), (0.0, 1.0)),
                               N, T, steps=60)
    seed = SeedCurve.from_2d([q.p for q in flat.top], [q.n for q in flat.top])
    lens = design_seeded_lens_3d(*FRONTS, N, seed, T, seeds=21, skin=8)
    faces = []
    for P, normals in (lens.top, lens.bottom):
        inside = (np.abs(P[:, 0]) <= RECT[0][1]) & (np.abs(P[:, 1]) <= RECT[1][1])
        faces.append(fit_height_field(P[inside], normals[inside], RECT, (24, 24)).surface)
    return faces


@pytest.fixture(scope="module")
def designs(base):
    return {m: design_sms_kohler_3d(*base, *FRONTS, N, m, rows=21, count=9) for m in ("edge", "mid")}


def test_c_k3d_03_the_channel_edges_conserve_the_etendue(designs):
    edges = designs["edge"].edges
    assert len(edges.top) - 1 == 13 and edges.top[0] == edges.bottom[0] == 0.0
    assert np.all(np.diff(edges.top) > 0.0) and np.all(np.diff(edges.bottom) > 0.0)
    U = edges.etendues
    assert np.abs(U - U[:, :1]).max() < 1e-10 * U.max()                     # U1 = U2 = U3, each channel
    assert np.all(np.diff(U[:, 0]) < 0.0)                                   # a little less outward
    assert np.array_equal(edges.top, designs["mid"].edges.top)


def test_c_k3d_03_an_oval_patch_contains_its_curve_and_sends_its_rays_through_its_target(base):
    top, bottom = base
    contain, target = IsoCurve(top, 0.2), IsoCurve(bottom, 0.25)
    ys = np.linspace(-0.6, 0.6, 7)
    patch = oval_patch(contain, FRONTS[0], N, target, (0.2, 0.27), ys, 5, (-0.85, 0.85))
    first = patch.points.reshape(7, 5, 3)[:, 0]
    assert np.allclose(first, contain.point(ys), atol=1e-12)                # the g curves start on c
    for Q, m, X in zip(patch.points, patch.normals, patch.targets):
        out = refract(FRONTS[0].d, m, 1.0, N)
        aim = (X - Q) / np.linalg.norm(X - Q)
        assert np.linalg.norm(out - aim) < 1e-9                             # on through X
    on_target = np.array([np.min(np.linalg.norm(target.point(np.linspace(-0.85, 0.85, 20001)) - X, axis=1))
                          for X in patch.targets[::5]])
    assert on_target.max() < 1e-4                                          # X on the target curve (the grid)
    S = FRONTS[0].n * (patch.points - FRONTS[0].at) @ FRONTS[0].d + N * np.linalg.norm(patch.targets - patch.points,
                                                                                         axis=1)
    assert np.abs(S - patch.paths).max() < 1e-12


def test_c_k3d_03_a_design_s_faces_fold_on_the_axis_and_what_cannot_be_built_is_refused(designs):
    design = designs["edge"]
    assert design.path_errors() < 1e-12
    for face in ("top", "bottom"):
        assert design.surface(face, (3, 12)) is not None
        steps = design.steps(face, (3, 12))
        assert steps[0, 0] == 0.0 and steps[0, 2] < 1e-9                     # the axis: a fold, no step
    with pytest.raises(Kohler3DError):
        design_sms_kohler_3d(*design.base, *FRONTS, N, "corner")
    with pytest.raises(Kohler3DError):
        design_sms_kohler_3d(*design.base, FRONTS[1], FRONTS[0], FRONTS[2], FRONTS[3], N)


@pytest.mark.validation
def test_c_k3d_03_both_constructions_build_faces_with_a_step_at_each_edge(designs):
    for method, design in designs.items():
        assert design.path_errors() < 1e-12
        for face in ("top", "bottom"):
            fit = design.surface(face, (3, 12))
            assert fit.normal_error_deg < 0.01
            steps = design.steps(face, (3, 12))
            assert steps[0, 0] == 0.0 and steps[0, 2] < 1e-9                 # the axis: a fold, no step
            assert 1e-3 < steps[1:, 2].max() < 0.01                       # one may vanish: they change sign
    with pytest.raises(Kohler3DError):
        design_sms_kohler_3d(*designs["edge"].base, *FRONTS, N, "corner")
    with pytest.raises(Kohler3DError):
        design_sms_kohler_3d(*designs["edge"].base, FRONTS[1], FRONTS[0], FRONTS[2], FRONTS[3], N)
