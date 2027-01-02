"""
Python-specific module: test measured field 3d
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
J and u measured from 3D rays on ring cells about an axis (C-FIELD-15)
===============================================================================
- by hand: a segment along the axis reads P dz / V in J_z and in u; a
  segment past the axis is cut where it crosses each cylinder, its rises in
  radius summing to its ends' and its lengths to its own; a parallel beam's
  |J| / u is 1;
- a Lambertian disc's rays give its exact field (`disk_vector_flux` times
  L*, averaged over each cell) within 3 standard errors in 95 % of the cells that carry the light; the
  flux through a plane is the power the rays carry across it; ∇·J is 0 within
  its noise away from the disc; `resolve_rz` stops when the map is resolved;
- a fixed set of rays refuses a grid finer than it resolves, naming the cells
  it does; merging those cells resolves the map;
- refused, with the reason: a bad grid, a radius not on the grid, one group,
  a plane outside the grid.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.field_3d import disk_vector_flux
from ray_tracing_shapely.analysis.measured_field_3d import (FieldAccumulator, analytic_on_rz, FieldResolutionError, RZGrid,
                                                            divergence_rz, equal_flux_starts, finest_supported,
                                                            flow_lines_rz, flux_through_plane, lambertian_disc_rays,
                                                            measure_rz, resolve_rz, track_sums_rz)

GRID = RZGrid.uniform(3.0, 0.0, 3.0, 15, 15)


def _disc_group(k, rays=40_000):
    p0, p1, w, _ = lambertian_disc_rays(1.0, rays, seed=k + 1, length=20.0)
    return p0, p1, w, rays


@pytest.fixture(scope="module")
def disc():
    f, _, res = resolve_rz(_disc_group, GRID, min_groups=8, max_groups=24)
    return f, res


def test_c_field_15_segments_by_hand_are_cut_at_every_plane_and_cylinder():
    g = RZGrid((0.0, 1.0, 2.0), (0.0, 1.0, 2.0))
    v = g.volumes()
    s = track_sums_rz(np.array([[0.5, 0.0, -1.0]]), np.array([[0.5, 0.0, 3.0]]), np.array([2.0]), g)
    assert np.allclose(s[1][:, 0] / v[:, 0], 2.0 / v[:, 0] * 1.0) and np.allclose(s[1][:, 1], 0.0)
    assert np.allclose(s[2], s[1]) and np.allclose(s[0], 0.0)
    a, b = np.array([[-1.8, 0.5, 0.5]]), np.array([[1.8, 0.5, 0.5]])
    s = track_sums_rz(a, b, np.array([1.0]), g)
    assert s[2].sum() == pytest.approx(3.6, abs=1e-12)
    assert s[0].sum() == pytest.approx(0.0, abs=1e-12)
    assert s[0][0, 0] == pytest.approx(0.0, abs=1e-12)
    assert s[0][0, 1] == pytest.approx(0.0, abs=1e-12)      # in, then out by as much
    assert s[2][0, 0] == pytest.approx(2 * math.sqrt(1 - 0.25), abs=1e-12)
    acc = FieldAccumulator(g)
    for k in range(3):
        rng = np.random.default_rng(k)
        p = np.c_[rng.uniform(-1.3, 1.3, 400), rng.uniform(-1.3, 1.3, 400), np.full(400, -1.0)]
        acc.add(p, p + [0.0, 0.0, 4.0], np.full(400, 1.0 / 400), 400)
    f = acc.field()
    lit = f.u > 0
    assert np.allclose(f.cone_ratio[lit], 1.0)


def test_c_field_15_a_lambertian_disc_is_its_exact_field(disc):
    f, res = disc
    assert res.resolved and res.worst <= 0.02 and res.groups <= 24
    L = 1.0 / math.pi ** 2
    jr, jz = analytic_on_rz(lambda r, z: disk_vector_flux(1.0, r, z), GRID)
    m = f.carrying()
    within = (np.abs(f.J_rho - L * jr) <= 3 * f.se_rho) & (np.abs(f.J_z - L * jz) <= 3 * f.se_z)
    assert np.mean(within[m]) >= 0.95
    assert np.median(np.abs(f.magnitude / (L * np.hypot(jr, jz)) - 1)[m]) < 0.01
    p0, p1, w, _ = _disc_group(0)
    for z in (0.5, 1.5, 2.5):
        q = p0 + (z / (p1[:, 2] - p0[:, 2]))[:, None] * (p1 - p0)
        crossing = w[np.hypot(q[:, 0], q[:, 1]) <= 3.0].sum()
        flux, se = flux_through_plane(f, z)
        assert flux == pytest.approx(crossing, abs=0.006) and se < 0.003
    inner, _ = flux_through_plane(f, 1.5, radius=1.0)
    assert 0.0 < inner < flux_through_plane(f, 1.5)[0]
    d, e = divergence_rz(f)
    _, Z = GRID.centres()
    use = np.isfinite(d) & (f.u > 0) & (e > 0) & (Z > 0.6)          # away from the disc's edge, where J jumps
    assert np.mean(np.abs(d[use] / e[use]) <= 3.0) >= 0.95
    lines = flow_lines_rz(f, equal_flux_starts(f, 0.1, 5), 0.05)
    assert len(lines) == 5 and all(max(line[-1]) > 2.5 for line in lines)     # each runs out of the grid
    assert all(np.all(np.diff(line[:, 0]) >= -1e-9) for line in lines)   # outwards, as from the disc


def test_c_field_15_a_fixed_set_refuses_a_finer_grid_and_names_what_it_resolves():
    groups = [_disc_group(k, 5000) for k in range(6)]
    fine = RZGrid.uniform(3.0, 0.0, 3.0, 60, 60)
    with pytest.raises(FieldResolutionError, match="resolve cells of"):
        measure_rz(groups, fine, fixed=True)
    k, merged = finest_supported(measure_rz(groups, fine))
    assert k is not None and k > 1 and merged.resolution().resolved
    assert merged.grid.shape == (math.ceil(60 / k), math.ceil(60 / k))
    assert measure_rz(groups, merged.grid, fixed=True).resolution().resolved


def test_c_field_15_what_cannot_be_measured_is_refused():
    with pytest.raises(FieldResolutionError):
        RZGrid((0.0,), (0.0, 1.0))
    with pytest.raises(FieldResolutionError):
        RZGrid((-1.0, 1.0), (0.0, 1.0))
    acc = FieldAccumulator(GRID)
    with pytest.raises(FieldResolutionError):
        acc.field()
    acc.add(*_disc_group(0, 2000))
    f = acc.field()
    assert np.all(np.isnan(f.se_z))
    with pytest.raises(FieldResolutionError, match="not one of the grid"):
        flux_through_plane(f, 1.0, radius=1.1)
    with pytest.raises(FieldResolutionError, match="outside the grid"):
        flux_through_plane(f, 5.0)
    with pytest.raises(FieldResolutionError):
        resolve_rz(_disc_group, GRID, min_groups=1)
