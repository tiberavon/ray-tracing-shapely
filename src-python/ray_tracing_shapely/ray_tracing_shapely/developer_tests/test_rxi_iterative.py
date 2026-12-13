"""
Python-specific module: test rxi iterative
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
The RXI's iterative calculation against its direct one (Chaves sections
9.6-9.7; C-SMS-08)
===============================================================================
- the direct RXI is a fixed point of the book's bottom-from-top step (eq.
  9.41-9.42), which the direct method never uses: from each of its top
  points, w1's ray lands on its bottom;
- a top perturbed by 0.01 and iterated comes back to the direct RXI: the
  two methods find one optic, within the stated tolerance.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.prisms.rxi_direct import RXIOpticDirect
from ray_tracing_shapely.optical_elements.prisms.rxi_iterative import bottom_from_top, distance_to, iterate_rxi
from ray_tracing_shapely.optical_elements.prisms.sms_chain import SMSPoint

#: How far apart the two methods' surfaces may be: the iteration's points are not the direct chain's, and
#: each surface is the spline through its own points.
AGREE = 1e-3


@pytest.fixture(scope="module")
def rxi():
    return RXIOpticDirect(Scene(), (-1.0, 0.0), (1.0, 0.0), theta_deg=10.0, n=1.5)


def test_the_direct_rxi_is_a_fixed_point_of_the_books_bottom_step(rxi):
    top = rxi.top_points
    found = bottom_from_top(rxi, top, params=[float(k) for k in range(1, len(top))])
    # every top point from C to x = 1.72 has its bottom point; nearer the axis there is no root
    assert len(found) == 13 and all(math.isclose(s, k + 1) for k, (s, _) in enumerate(found))
    # measured 3.1e-5 (the spline through the direct bottom's points)
    assert distance_to([q.p for _, q in found], rxi.bottom_points) < 1e-4


@pytest.mark.validation
def test_a_perturbed_top_iterates_back_to_the_direct_rxi(rxi):
    top, x0, xc = rxi.top_points, rxi.top_points[-1].p[0], rxi.C[0]

    def bump(x):
        return 0.01 * math.sin(math.pi * (x - x0) / (xc - x0)) ** 2 if x0 < x < xc else 0.0
    start = [SMSPoint((q.p[0] + bump(q.p[0]) * q.n[0], q.p[1] + bump(q.p[0]) * q.n[1]), q.n) for q in top]
    assert distance_to([q.p for q in start], top) > 0.009
    r = iterate_rxi(rxi, start, max_iter=8, tol=1e-9)
    assert r.converged and r.changes[-1] < 1e-9
    # measured 3.6e-4 (top) and 5.4e-4 (bottom), over the direct design's extent
    assert distance_to([q.p for q in r.top if q.p[0] >= x0 - 1e-9], top) < AGREE
    assert distance_to([q.p for q in r.bottom if q.p[0] >= rxi.bottom_points[-1].p[0]], rxi.bottom_points) < AGREE
