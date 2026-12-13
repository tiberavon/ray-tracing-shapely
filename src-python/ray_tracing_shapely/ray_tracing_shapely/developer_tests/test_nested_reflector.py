"""
Python-specific module: tests of the nested reflector (C-ZOOM-01)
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

The placement rule, the lit test against its closed form for two cones, the
nesting refusals, the mirrors through a sheet profile, and claim 2 of the
zoom luminaire's patent in a 2D trace: retracted, the parked sections change
nothing.
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis.common_setups import IlluminatorSetup, trace_setup_2d
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.mirrors.nested_reflector import (NestedReflector, NestingError, Section,
                                                                            sections_from_profile)
from ray_tracing_shapely.optical_elements.mirrors.sheet_profile import mirrors_from_sheet_profile
from ray_tracing_shapely.optical_elements.mirrors.spline import SplineMirror
from ray_tracing_shapely.optical_elements.prisms.profile_export import export_sheet_profile

AXIS = {"kind": "revolve", "axis": {"point": [0.0, 0.0], "direction": [0.0, 1.0]}}


def _three() -> NestedReflector:
    """Three cones, each section's entry its inner neighbour's exit: one cone when extended."""
    return NestedReflector((Section.cone("a", 4.0, 1.5, 3.0), Section.cone("b", 6.0, 3.0, 5.0),
                            Section.cone("c", 10.0, 5.0, 8.0)), source_radius=1.0)


def test_c_zoom_01_extended_the_sections_meet_end_to_end():
    r = _three()
    p = r.placement(0.0)
    assert r.travel_max == 16.0 and p.exit_z == pytest.approx(20.0) and p.outer == 2 and p.inserted == 0.0
    zs = [(s.z_entry, s.z_exit) for s in p.sections]
    assert zs == [(0.0, 4.0), (4.0, 10.0), (10.0, 20.0)]
    assert [s.state for s in p.sections] == ["chain", "chain", "outer"]


def test_c_zoom_01_retracted_every_section_is_on_the_exit_plane_round_the_innermost():
    r = _three()
    p = r.placement(r.travel_max)
    assert p.exit_z == pytest.approx(4.0) and p.outer == 1 and p.inserted == pytest.approx(6.0)
    assert [s.state for s in p.sections] == ["chain", "outer", "parked"]
    assert all(s.z_exit == pytest.approx(4.0) for s in p.sections)
    assert not p.lit                                        # the chain's top is on the exit plane


def test_c_zoom_01_the_placement_is_continuous_across_a_stage_s_end():
    r = _three()
    a, b = r.placement(10.0 - 1e-9), r.placement(10.0 + 1e-9)
    assert a.outer == 2 and b.outer == 1
    for sa, sb in zip(a.sections, b.sections):
        assert sa.z_entry == pytest.approx(sb.z_entry, abs=1e-6) and sa.z_exit == pytest.approx(sb.z_exit, abs=1e-6)
    stages = r.stage_travels()
    assert stages == [(2, 0.0, 10.0), (1, 10.0, 16.0)]


def test_c_zoom_01_a_coarse_scan_finds_the_lost_travel_and_one_section_loses_none():
    theta = 40.0
    r = NestedReflector((Section.cone("in", 3.0, 1.0, 2.0, exit_half_angle_deg=theta),
                         Section.cone("out", 5.0, 2.2, 4.0)), source_radius=1.0)
    ((t0, t1, k),) = r.lost_travel(step=0.05)
    assert k == 1 and t1 == 5.0 and not r.placement(t0).lit and r.placement(t0 - 0.05).lit
    one = NestedReflector((Section.cone("in", 3.0, 1.0, 2.0),), source_radius=1.0)
    assert one.lost_travel() == [] and one.placement(0.0).outer == 0
    with pytest.raises(ValueError, match="one slope a profile point"):
        Section("w", ((0.0, 1.0), (1.0, 2.0)), slopes=(1.0,))
    assert Section("w", ((0.0, 1.0), (1.0, 2.0)), slopes=(1, 1)).slopes == (1.0, 1.0)


@pytest.mark.validation
def test_c_zoom_01_the_lost_travel_against_its_closed_form():
    # two cones, the chain's angle given: the steepest ray from the chain's rim r1, at θ, reaches the outer
    # cone's wall before the exit plane while the gap g ≥ (r2 − r1') ... for tan θ above the wall's slope:
    # lit iff g ≥ (r_exit − r1) / tan θ, so the lost travel starts at L1 − (r_exit − r1) / tan θ
    theta = 40.0
    r = NestedReflector((Section.cone("in", 3.0, 1.0, 2.0, exit_half_angle_deg=theta),
                         Section.cone("out", 5.0, 2.2, 4.0)), source_radius=1.0)
    expect = 5.0 - (4.0 - 2.0) / math.tan(math.radians(theta))
    ((t0, t1, k),) = r.lost_travel(step=1e-3)
    assert k == 1 and t1 == pytest.approx(5.0) and t0 == pytest.approx(expect, abs=2e-3)
    assert r.placement(expect - 0.01).lit and not r.placement(expect + 0.01).lit


def test_c_zoom_01_the_chain_s_angle_by_default():
    r = NestedReflector((Section.cone("in", 4.0, 1.0, 2.0), Section.cone("out", 5.0, 2.0, 4.0)), source_radius=1.0)
    # the larger of the steepest direct ray, atan((2 + 1) / 4), and the étendue's angle, asin(1 / 2)
    assert r.placement(1.0).chain_half_angle_deg == pytest.approx(max(math.degrees(math.atan(0.75)), 30.0))
    r2 = NestedReflector((Section.cone("in", 40.0, 1.0, 2.0), Section.cone("out", 5.0, 2.0, 4.0)), source_radius=1.0)
    assert r2.placement(1.0).chain_half_angle_deg == pytest.approx(30.0)


def test_c_zoom_01_refusals():
    with pytest.raises(ValueError):
        Section("x", ((0.0, 1.0),))
    with pytest.raises(ValueError):
        Section("x", ((0.5, 1.0), (1.0, 2.0)))
    with pytest.raises(ValueError):
        Section("x", ((0.0, 1.0), (0.0, 2.0)))
    with pytest.raises(ValueError):
        Section("x", ((0.0, 0.0), (1.0, 2.0)))
    with pytest.raises(ValueError):
        NestedReflector((), source_radius=1.0)
    with pytest.raises(ValueError):
        NestedReflector((Section.cone("a", 1, 1, 2), Section.cone("a", 1, 2, 3)), source_radius=1.0)
    r = _three()
    with pytest.raises(NestingError):
        r.placement(-0.1)
    with pytest.raises(NestingError):
        r.placement(r.travel_max + 0.1)
    # an outer section narrower than the chain it must hold: it would cut through it once slid down
    bad = NestedReflector((Section.cone("a", 4.0, 1.5, 3.0), Section.cone("b", 6.0, 2.0, 2.5)), source_radius=1.0)
    bad.placement(0.0)                                      # end to end, nothing shares a height
    with pytest.raises(NestingError, match="cuts through"):
        bad.placement(3.0)


def test_c_zoom_01_the_mirrors_go_through_a_sheet_profile():
    smooth = sections_from_profile("s", [0.0, 1.0, 2.0, 3.0, 4.0], [3.0, 3.4, 3.9, 4.5, 5.2])
    r = NestedReflector((Section.cone("a", 4.0, 1.5, 3.0), smooth), source_radius=1.0)
    scene = Scene()
    mirrors = r.mirrors_2d(scene, 1.0)
    assert [m.name for m in mirrors] == ["a", "a (image)", "s", "s (image)"]
    assert isinstance(mirrors[2], SplineMirror)
    profile = export_sheet_profile(mirrors, symmetry=AXIS, physical_params={}, numerical_params={})
    assert [s["short_label"] for s in profile["spans"]] == ["a", "s"]
    back = mirrors_from_sheet_profile(Scene(), profile)
    assert sorted(m.name for m in back) == ["a", "a", "s", "s"]          # the smooth wall a zone: span and image
    zone = [m for m in back if m.name == "s"]
    left = min(zone, key=lambda m: m.curve.points[0][0])
    right = max(zone, key=lambda m: m.curve.points[0][0])
    for p, q in zip(left.curve.points, right.curve.points):
        assert p[0] == pytest.approx(-q[0]) and p[1] == pytest.approx(q[1])
    walls = r.wall_points(1.0)
    assert walls["s"][0] == pytest.approx((3.0, 4.0 - 1.0))     # the outer section's entry, slid 1 mm down


def test_c_zoom_01_retracted_the_parked_sections_change_nothing():
    """Claim 2: retracted, the light sees only the innermost section, so the parked ones may be there or not."""
    r = NestedReflector((Section.cone("a", 4.0, 1.5, 3.0), Section.cone("b", 6.0, 3.1, 5.0)), source_radius=1.5)
    rays = IlluminatorSetup().rays((0.0, 0.0), 90.0, n_rays=2000, dim=2, seed=3)
    out = {}
    for parked in (True, False):
        scene = Scene()
        for m in r.mirrors_2d(scene, r.travel_max, include_parked=parked):
            scene.add_object(m)
        p, d, f = trace_setup_2d(scene, rays)
        up = d[:, 1] > 0
        out[parked] = np.sort(np.degrees(np.arctan2(d[up, 0], d[up, 1])))
    assert len(out[True]) == len(out[False]) and np.allclose(out[True], out[False])
