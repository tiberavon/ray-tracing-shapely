"""
Python-specific module: test a mirror made a moulded part, its shell metallised (C-MFG-20)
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

What is checked (C-MFG-20):
- a conical reflector's shell, revolved: its volume is Pappus's closed form (2π · L · t · the band's centroid
  radius), its cooling wall the wall; extruded, the band's area times the length; the shell lies behind the face,
  away from the light;
- it is costed as a part with one metallisation (eq. 8.9's coating cost), and without it when the coating is taken
  away; the CPC's shell runs through the report with its faces as two curves and two ends;
- the wall map reads the shell's wall, not its ends: the CPC's shell has no WALL_RATIO finding (its ends, where
  the inward normal runs along the wall, are left out);
- a revolved filled back: the face buffered away from the light (a cone's is Pappus's band; a bend tighter
  than the wall solid behind it, where the offset is refused);
- refused: a wall that folds behind a mirror bending tighter than it, a revolved curve crossing its axis, a
  reflectance outside (0, 1], something that is not a mirror's curve.
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.flowline import CMPC, CPC
from ray_tracing_shapely.optical_elements.generators import Extrude, Revolve
from ray_tracing_shapely.optical_elements.manufacturing.shell import REFLECTANCE, curve_points, reflector_shell

SCALE = mfg.PhysicalScale.from_lengths("receiver", "3 mm", 3.0)
AXIS = Revolve((0.0, 0.0), (0.0, 1.0))
A, B = np.array([1.5, 0.0]), np.array([4.5, 8.0])
CONE = np.linspace(A, B, 21)


@pytest.mark.validation
def test_c_mfg_20_a_conical_shell_is_pappus_closed_form():
    shell = reflector_shell(CONE, SCALE, light_point=(0.0, 4.0), generator=AXIS, wall_mm=2.0)
    length = float(np.linalg.norm(B - A))
    out = np.array([B[1] - A[1], -(B[0] - A[0])]) / length          # the side away from the axis
    r_c = 0.5 * (A[0] + B[0]) + 1.0 * out[0]                        # the band's centroid, t/2 behind the face
    vm = mfg.volume_mass(shell.part(), SCALE)
    assert vm.volume_mm3 == pytest.approx(2 * math.pi * length * 2.0 * r_c, rel=1e-6)
    assert vm.mass_g == pytest.approx(vm.volume_mm3 * 1e-3 * 1.25)   # PC, Table 4.1
    assert mfg.cooling_wall(shell.part(), SCALE).wall_mm == pytest.approx(2.0, rel=1e-3)
    back = np.array([[p["x"], p["y"]] for p in shell.element.path])[2:]
    assert np.all(back[:, 0] > np.array([B[0], A[0]]))                 # behind the face, away from the light
    flat = reflector_shell(CONE, SCALE, light_point=(0.0, 4.0), generator=Extrude(60.0), wall_mm=2.0)
    assert mfg.volume_mass(flat.part(), SCALE).volume_mm3 == pytest.approx(length * 2.0 * 60.0, rel=1e-6)


def test_c_mfg_20_a_shell_is_costed_with_its_metallisation():
    shell = reflector_shell(CONE, SCALE, light_point=(0.0, 4.0), generator=AXIS)
    assert shell.reflectance is REFLECTANCE and shell.reflectance.mark == "assumed"
    coated = mfg.estimate_part(shell.part(), SCALE, inputs=shell.inputs(), volume=100_000)
    bare = mfg.estimate_part(shell.part(), SCALE, inputs=shell.inputs(coatings=mfg.Constant(
        "coatings", 0.0, "1", "no coating", "override")), volume=100_000)
    expected = 250.0 / 1600.0 / 0.95 + coated.cost_low.moulding.total * 0.05     # eq. 8.9, Table 8.1's run
    assert coated.cost_low.coating == pytest.approx(expected)
    assert bare.cost_low.coating == 0.0 and coated.cost_low.total > bare.cost_low.total
    cpc = CPC(Scene(), 3.0, 30.0)
    report = mfg.manufacturability_report(reflector_shell([cpc.mirrors[1]], SCALE, light_point=(0.0, 4.0),
                                                          generator=AXIS).part(), SCALE, volume=100_000)
    planar = [f for f in report.dfm.findings if f.rule == "PLANAR_FACE"]
    assert len(planar) == 2                                           # the two ends; the face and back are curves


@pytest.mark.validation
def test_c_mfg_20_the_wall_map_leaves_the_shells_ends_out():
    cpc = CPC(Scene(), 3.0, 30.0)
    shell = reflector_shell([cpc.mirrors[1]], SCALE, light_point=(0.0, 4.0), generator=AXIS, wall_mm=2.0)
    assert shell.element.cut_ends == (1, 3)
    wmap = mfg.wall_map(shell.part(), SCALE)
    assert wmap.ratio == pytest.approx(1.0, abs=0.05) and wmap.max_mm == pytest.approx(2.0, rel=0.03)
    report = mfg.manufacturability_report(shell.part(), SCALE, volume=100_000)
    assert not [f for f in report.dfm.findings if f.rule == "WALL_RATIO"]
    shell.element.cut_ends = ()                                       # the ends read as walls: the old reading
    assert mfg.wall_map(shell.part(), SCALE).ratio > 2.0


def test_c_mfg_20_refusals():
    arc = np.array([[math.cos(a), math.sin(a)] for a in np.linspace(math.radians(30), math.radians(150), 41)])
    with pytest.raises(mfg.ManufacturingError, match="folds"):
        reflector_shell(arc, SCALE, light_point=(0.0, 5.0), generator=Extrude(10.0), wall_mm=2.0)
    reflector_shell(arc, SCALE, light_point=(0.0, 0.0), generator=Extrude(10.0), wall_mm=2.0)   # concave: fine
    dish = np.array([[x, x * x / 200.0] for x in np.linspace(-30, 30, 41)])
    with pytest.raises(mfg.ManufacturingError, match="crosses"):
        reflector_shell(dish, SCALE, light_point=(0.0, 50.0), generator=AXIS)
    reflector_shell(dish[20:], SCALE, light_point=(0.0, 50.0), generator=AXIS)                 # half of it
    with pytest.raises(mfg.ManufacturingError, match="reflectance"):
        reflector_shell(CONE, SCALE, light_point=(0.0, 4.0), generator=AXIS,
                        reflectance=mfg.Override(1.2, "1", "a typo"))
    kept = reflector_shell(CONE, SCALE, light_point=(0.0, 4.0), generator=AXIS,
                           reflectance=mfg.Override(0.94, "1", "the coater's enhanced aluminium"))
    assert kept.reflectance.value == 0.94 and kept.reflectance.mark == "override"
    with pytest.raises(mfg.ManufacturingError, match="not a mirror"):
        curve_points([object()])


def test_c_mfg_20_a_filled_back_takes_a_trough_or_a_cusp_and_refuses_the_rest():
    t = np.linspace(math.pi, 2 * math.pi, 31)
    trough = np.c_[5.0 * np.cos(t), 5.0 + 5.0 * np.sin(t)]
    shell = reflector_shell(trough, SCALE, light_point=(0.0, 5.0), generator=Extrude(60.0), wall_mm=2.0, back="filled")
    assert mfg.volume_mass(shell.part(), SCALE).volume_mm3 > 0
    cusp = np.array([[-5.0, 10.0], [-1.0, 0.0], [0.0, 3.0], [1.0, 0.0], [5.0, 10.0]])
    with pytest.raises(mfg.ManufacturingError, match="folds"):
        reflector_shell(cusp, SCALE, light_point=(0.0, 8.0), generator=Extrude(60.0), wall_mm=2.0)
    filled = reflector_shell(cusp, SCALE, light_point=(0.0, 8.0), generator=Extrude(60.0), wall_mm=2.0,
                             back="filled")
    assert mfg.volume_mass(filled.part(), SCALE).volume_mm3 > 0
    with pytest.raises(mfg.ManufacturingError, match="'offset' or 'filled'"):
        reflector_shell(cusp, SCALE, light_point=(0.0, 8.0), generator=Extrude(60.0), back="solid")
    with pytest.raises(mfg.ManufacturingError, match="do not enclose a region"):
        reflector_shell(np.array([[-5.0, 0.0], [0.0, 0.0], [5.0, 0.0]]), SCALE, light_point=(0.0, 5.0),
                        generator=Extrude(60.0), back="filled")


@pytest.mark.validation
def test_c_mfg_20_a_filled_back_is_the_trough_grown_by_its_wall():
    t = np.linspace(math.pi, 2 * math.pi, 181)
    trough = np.c_[5.0 * np.cos(t), 5.0 + 5.0 * np.sin(t)]            # a half circle, open at the top
    shell = reflector_shell(trough, SCALE, light_point=(0.0, 5.0), generator=Extrude(60.0), wall_mm=2.0, back="filled")
    area = math.pi * (7.0 ** 2 - 5.0 ** 2) / 2                         # a half annulus, cut along the chord
    assert mfg.volume_mass(shell.part(), SCALE).volume_mm3 == pytest.approx(area * 60.0, rel=2e-3)
    assert mfg.cooling_wall(shell.part(), SCALE).wall_mm == pytest.approx(2.0, rel=2e-2)
    cusp = np.array([[-5.0, 10.0], [-1.0, 0.0], [0.0, 3.0], [1.0, 0.0], [5.0, 10.0]])
    cusp = np.vstack([np.linspace(cusp[i], cusp[i + 1], 21)[:-1] for i in range(4)] + [cusp[-1:]])
    with pytest.raises(mfg.ManufacturingError, match="folds"):
        reflector_shell(cusp, SCALE, light_point=(0.0, 8.0), generator=Extrude(60.0), wall_mm=2.0)
    filled = reflector_shell(cusp, SCALE, light_point=(0.0, 8.0), generator=Extrude(60.0), wall_mm=2.0,
                             back="filled")
    assert mfg.volume_mass(filled.part(), SCALE).volume_mm3 > 0
    with pytest.raises(mfg.ManufacturingError, match="'offset' or 'filled'"):
        reflector_shell(cusp, SCALE, light_point=(0.0, 8.0), generator=Extrude(60.0), back="solid")


def test_c_mfg_20_a_revolved_filled_back_is_the_face_buffered_away_from_the_light():
    cone = np.linspace((1.0, 0.0), (5.0, 4.0), 41)                    # no bend: filled is the offset band
    offset = reflector_shell(cone, SCALE, light_point=(0.0, 2.0), generator=AXIS, wall_mm=1.0)
    filled = reflector_shell(cone, SCALE, light_point=(0.0, 2.0), generator=AXIS, wall_mm=1.0, back="filled")
    pappus = 2 * math.pi * math.hypot(4.0, 4.0) * 1.0 * (3.0 + 0.5 / math.sqrt(2))
    assert mfg.volume_mass(filled.part(), SCALE).volume_mm3 == pytest.approx(pappus, rel=1e-6)
    assert mfg.volume_mass(offset.part(), SCALE).volume_mm3 == pytest.approx(pappus, rel=1e-6)
    bend = np.vstack([np.linspace((2.0, 3.0), (3.0, 0.0), 21)[:-1], np.linspace((3.0, 0.0), (6.0, 3.0), 21)])
    with pytest.raises(mfg.ManufacturingError, match="folds"):          # the back on the corner's inside
        reflector_shell(bend, SCALE, light_point=(3.0, -1.0), generator=AXIS, wall_mm=1.0)
    solid = reflector_shell(bend, SCALE, light_point=(3.0, -1.0), generator=AXIS, wall_mm=1.0, back="filled")
    assert mfg.volume_mass(solid.part(), SCALE).volume_mm3 > 0
    with pytest.raises(mfg.ManufacturingError, match="crosses the axis"):
        reflector_shell(np.linspace((0.5, 0.0), (0.5, 4.0), 21), SCALE, light_point=(3.0, 2.0), generator=AXIS,
                        wall_mm=1.0, back="filled")


def test_c_mfg_20_a_spline_mirror_is_sampled_through_its_knots():
    arm = CMPC(Scene(), 3.0, 40.0).mirrors[1]
    pts = curve_points([arm], 41)
    knots = np.array([tuple(p)[:2] for p in arm.curve.points], float)
    assert len(pts) >= 4 * (len(knots) - 1) + 1
    for k in knots:
        assert np.min(np.linalg.norm(pts - k, axis=1)) < 1e-12
