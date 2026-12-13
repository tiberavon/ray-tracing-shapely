"""
Python-specific module: test the XR Köhler concentrator (C-K3D-02)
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
The XR Köhler concentrator (Chaves §12.3)
===============================================================================
- The design: each focus on its oval's axis P_k R_k, each oval sector at
  its path S_k, the centre's ray through F_k on the receiver's near corner;
  the faces continuous across the folds.
- The reference trace: a square spot on the receiver, its edges held under
  a 0.7° tilt (C-K3D-02).
- The faces as folded B-splines: the mirror exact, the secondary to its
  residual; a fold where no knot is, or a secondary wider than its ovals,
  refused.
===============================================================================
"""

from __future__ import annotations

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.freeform import creased_knots, design_xr_kohler, spot_report
from ray_tracing_shapely.optical_elements.freeform.xr_kohler import QUADRANTS


@pytest.fixture(scope="module")
def xr():
    return design_xr_kohler()


def test_c_k3d_02_each_focus_lies_on_its_ovals_axis_and_each_sector_keeps_its_path(xr):
    for sx, sy in QUADRANTS:
        P, R, F = xr.corner(sx, sy), xr.target(sx, sy), xr.focus(sx, sy)
        assert np.linalg.norm(np.cross(F - P, R - P)) < 1e-12 * np.linalg.norm(R - P) ** 2
        g = (np.arange(12) + 0.5) / 12 * xr.secondary
        x, y = np.meshgrid(sx * g, sy * g)
        X = np.stack([x.ravel(), y.ravel(), xr.secondary_sag(x.ravel(), y.ravel())], axis=-1)
        assert np.all(np.isfinite(X[:, 2])) and np.all(X[:, 2] < xr.receiver_z)
        paths = np.linalg.norm(X - P, axis=1) + xr.n * np.linalg.norm(X - R, axis=1)
        assert np.abs(paths - xr.path(sx, sy)).max() < 1e-12
    # The centre's ray through F_1, refracted, lands on the receiver's near corner (r, r).
    F = xr.focus(1, 1)
    C = np.array([0.0, 0.0, float(xr.primary_sag(0.0, 0.0))])
    d = (F - C) / np.linalg.norm(F - C)
    m = xr.oval_normal(F[None, :], 1, 1)[0]
    m = m if np.dot(m, d) < 0 else -m
    k, c = 1.0 / xr.n, -np.dot(m, d)
    out = k * d + (k * c - np.sqrt(1 - k * k * (1 - c * c))) * m
    land = F + out * (xr.receiver_z - F[2]) / out[2]
    assert np.allclose(land[:2], [xr.receiver, xr.receiver], atol=1e-10)
    # Neighbouring sectors are mirror images: both faces continuous across the folds.
    y = np.linspace(-0.9, 0.9, 7) * xr.secondary
    assert np.allclose(xr.secondary_sag(np.full(7, 1e-12), y), xr.secondary_sag(np.full(7, -1e-12), y), atol=1e-9)
    assert np.allclose(xr.primary_sag(1e-12, y), xr.primary_sag(-1e-12, y), atol=1e-9)


def test_c_k3d_02_a_coarse_trace_accounts_for_every_ray_and_the_primary_is_its_paraboloids(xr):
    """The exact parts (the spot's share and edges are the validation tests'): every ray kept, shaded or missed,
    the spot's report, each quadrant of the primary a paraboloid, and the knots and refusals."""
    flat = xr.trace(300, (0.0, 0.0), seed=2)
    assert abs(flat.kept + flat.shaded + flat.missed_primary + flat.missed_secondary - 1.0) < 1e-12
    a = spot_report(flat.points, xr.receiver)
    assert {"inside", "edge_offset", "x0", "x1", "y0", "y1"} <= set(a) and 0.0 <= a["inside"] <= 1.0
    primary = xr.primary_surface()
    assert primary.sag_error < 1e-12 and primary.normal_error_deg < 1e-9
    k = creased_knots(-1.0, 1.0, 2, (0.0,))
    assert np.count_nonzero(k == 0.0) == 3 and len(k) == 4 + 4 + 3 + 2
    with pytest.raises(ValueError):
        creased_knots(-1.0, 1.0, 2, (1.5,))
    with pytest.raises(ValueError):
        design_xr_kohler(secondary=1.0)


@pytest.mark.validation
def test_c_k3d_02_the_spot_is_the_receiver_and_its_edges_hold_under_a_07_degree_tilt(xr):
    flat = xr.trace(12000, (0.0, 0.0), seed=2)
    assert flat.kept > 0.97
    assert abs(flat.kept + flat.shaded + flat.missed_primary + flat.missed_secondary - 1.0) < 1e-12
    a = spot_report(flat.points, xr.receiver)
    assert a["inside"] > 0.97 and a["edge_offset"] < 0.02 * xr.receiver       # square, on the receiver
    tilted = xr.trace(12000, (0.7, 0.0), seed=2)
    b = spot_report(tilted.points, xr.receiver)
    assert tilted.kept > 0.9 and b["inside"] > 0.97
    for edge in ("x0", "x1", "y0", "y1"):
        assert abs(b[edge] - a[edge]) < 0.05 * 2.0 * xr.receiver                # each edge moves < 5 % of 2r


@pytest.mark.validation
def test_the_faces_fit_as_folded_b_splines_and_bad_layouts_are_refused(xr):
    primary = xr.primary_surface()
    assert primary.sag_error < 1e-12 and primary.normal_error_deg < 1e-9      # each quadrant a paraboloid
    secondary = xr.secondary_surface()
    assert secondary.normal_rms_deg < 0.02 and secondary.normal_error_deg < 0.2
    assert secondary.surface.heights.min() > 0.0                                # glass under the receiver
    k = creased_knots(-1.0, 1.0, 2, (0.0,))
    assert np.count_nonzero(k == 0.0) == 3 and len(k) == 4 + 4 + 3 + 2
    with pytest.raises(ValueError):
        creased_knots(-1.0, 1.0, 2, (1.5,))
    with pytest.raises(ValueError):
        design_xr_kohler(secondary=1.0)
