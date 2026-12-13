"""
Python-specific module: test the 3D SMS lens grown from a seed curve (C-SMS3D-04)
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
The RR SMS 3D lens grown from a seed curve (Chaves §9.9)
===============================================================================
- In the plane y = 0 the rib from the seed's centre is the 2D chain of
  ``sms_adjust`` at the same thickness: the same S, the same points.
- Every step is at S; the first bottom rib's normals are normal to it,
  though nothing imposes it but the equal paths.
- A seed from a 2D face passes through its points with their normals; a
  seed normal in the plane is refused.
===============================================================================
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.prisms.sms_adjust import Front, adjust_path_lengths
from ray_tracing_shapely.optical_elements.prisms.sms_chain import SMSPoint
from ray_tracing_shapely.optical_elements.sms3d import Front3D, SeedCurve, SeededLensError, design_seeded_lens_3d

THETA, F, H, N, T = 5.0, 1.0, 6.0, 1.5, 0.6


def _d3(a):
    return (math.sin(math.radians(a)), 0.0, -math.cos(math.radians(a)))


def _d2(a):
    return (math.sin(math.radians(a)), -math.cos(math.radians(a)))


FRONTS = (Front3D.plane((0, 0, 10), _d3(THETA)), Front3D.plane((0, 0, 10), _d3(-THETA)),
          Front3D.point((-F / 2, 0, -H)), Front3D.point((F / 2, 0, -H)))


@pytest.fixture(scope="module")
def flat():
    return adjust_path_lengths(Front.plane((0.0, 10.0), _d2(THETA)), Front.plane((0.0, 10.0), _d2(-THETA)),
                               Front.point((-F / 2, -H)), Front.point((F / 2, -H)), SMSPoint((0.0, 0.0), (0.0, 1.0)),
                               N, T, steps=60)


@pytest.fixture(scope="module")
def lens(flat):
    seed = SeedCurve.from_2d([q.p for q in flat.top], [q.n for q in flat.top])
    return design_seeded_lens_3d(*FRONTS, N, seed, T, seeds=5, skin=3)


@pytest.mark.validation
def test_c_sms3d_04_in_the_plane_y_0_the_centre_rib_is_the_2d_chain(lens, flat):
    assert lens.S == pytest.approx(flat.S_A, abs=1e-12) and flat.S_B == pytest.approx(flat.S_A, abs=1e-12)
    rib = lens.ribs[0]
    assert rib["y"] == 0.0
    for face, flat_face in (("top", flat.top), ("bottom", flat.bottom)):
        ours = np.array(rib[face])
        assert np.abs(ours[:, 1]).max() == 0.0
        theirs = np.array([q.p for q in flat_face])
        gap = np.min(np.linalg.norm(ours[:, None, [0, 2]] - theirs[None, :, :], axis=2), axis=1)
        assert gap.max() < 1e-12 and len(ours) >= 0.45 * len(theirs), face   # one side of the 2D chain


def test_c_sms3d_04_every_step_is_at_s_and_the_ribs_normals_are_normal_to_the_ribs(lens):
    assert lens.path_errors()["steps"] < 1e-12 * lens.S
    assert lens.rib_normal_error < 1e-7
    top, bottom = lens.top[0], lens.bottom[0]
    assert top[:, 2].max() <= 1e-12 and bottom[:, 2].max() < top[:, 2].min()  # with this seed the bottom is wholly below the top


def test_a_seed_from_a_2d_face_passes_through_it_and_a_flat_normal_is_refused(flat):
    seed = SeedCurve.from_2d([q.p for q in flat.top], [q.n for q in flat.top])
    for q in flat.top:
        P = seed.at(q.p[0])
        want = np.array([0.0, -q.n[0], -q.n[1]]) if q.n[1] < 0 else np.array([0.0, q.n[0], q.n[1]])
        assert abs(P.p[2] - q.p[1]) < 1e-12 and np.linalg.norm(P.n - want / np.linalg.norm(want)) < 1e-12
    line = SeedCurve.line(1.0, z=0.2)
    assert line.at(0.3).p.tolist() == [0.0, 0.3, 0.2] and line.at(0.3).n.tolist() == [0.0, 0.0, 1.0]
    with pytest.raises(SeededLensError, match="not a graph"):
        SeedCurve.from_2d([(0, 0), (1, 0)], [(1, 0), (0, 1)])
