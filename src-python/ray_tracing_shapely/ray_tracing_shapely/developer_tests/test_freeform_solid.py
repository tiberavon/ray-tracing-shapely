"""
Python-specific module: test a free-form part's volume and wall, measured in 3D, and their way to the estimate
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

`measure_plate` on plates whose volume and wall are known; `generators.Free` carrying them to `volume_mass`,
`cooling_wall` and the estimate; a free-form part without them still refused a volume.
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import generators as gn
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.curved_glass import CurvedGlass
from ray_tracing_shapely.optical_elements.freeform import measure_plate
from ray_tracing_shapely.optical_elements.manufacturing.geometry import cooling_wall, volume_mass


class _Plane:
    def __init__(self, a, bx=0.0, by=0.0):
        self.a, self.bx, self.by = a, bx, by

    def sag(self, x, y):
        return self.a + self.bx * np.asarray(x) + self.by * np.asarray(y)


class _Dome:
    def sag(self, x, y):
        return 1.0 - 0.1 * (np.asarray(x) ** 2 + np.asarray(y) ** 2)


def test_ff_01_a_flat_plate():
    m = measure_plate(_Plane(1.0), _Plane(0.0), ((0.0, 2.0), (0.0, 3.0)), samples=20)
    assert m.volume == pytest.approx(6.0) and m.wall == pytest.approx(1.0) and m.min_thickness == pytest.approx(1.0)


def test_ff_02_a_tilted_plate_its_wall_along_the_normal():
    m = measure_plate(_Plane(1.0, 0.5), _Plane(0.0, 0.5), ((0.0, 2.0), (0.0, 3.0)), samples=20)
    assert m.volume == pytest.approx(6.0)
    assert m.wall == pytest.approx(1.0 / math.sqrt(1.25))


@pytest.mark.validation
def test_ff_03_a_dome_its_volume_by_quadrature():
    m = measure_plate(_Dome(), _Plane(0.0), ((-1.0, 1.0), (-1.0, 1.0)), samples=200)
    exact = 4.0 - 0.1 * (2 * 2 * (2.0 / 3.0))          # ∫∫ 1 - 0.1 (x² + y²) over [-1, 1]²
    assert m.volume == pytest.approx(exact, rel=1e-4)
    assert m.wall_at == pytest.approx((0.0, 0.0), abs=0.01) and m.wall == pytest.approx(1.0, abs=1e-3)


def test_ff_04_refusals():
    with pytest.raises(ValueError, match="area"):
        measure_plate(_Plane(1.0), _Plane(0.0), ((0.0, 0.0), (0.0, 1.0)))
    with pytest.raises(ValueError, match="reaches the top"):
        measure_plate(_Plane(0.0), _Plane(1.0), ((0.0, 1.0), (0.0, 1.0)))
    with pytest.raises(gn.GeneratorError):
        gn.Free(volume_mm3=-1.0)


def _section():
    pts = [(-2.0, 0.0), (2.0, 0.0), (2.0, 1.0), (-2.0, 1.0)]
    glass = CurvedGlass(Scene(), {"path": [{"x": x, "y": y, "arc": False} for x, y in pts], "refIndex": 1.491})
    glass.name = "plate"
    return glass


def test_ff_05_a_measured_free_form_reaches_the_estimate():
    scale = mfg.PhysicalScale.from_lengths("width", "4 mm", 4.0)
    glass = _section()
    gn.declare(glass, gn.Free())
    with pytest.raises(mfg.ManufacturingError, match="measured in 3D"):
        volume_mass(glass, scale)
    free = gn.Free(volume_mm3=12.5, wall_mm=1.1, measured="test plate")
    gn.declare(glass, free)
    vm = volume_mass(mfg.MoldedPart(glass, "PMMA"), scale)
    assert vm.volume_mm3 == pytest.approx(12.5) and "measured in 3D" in vm.how
    assert vm.mass_g == pytest.approx(12.5e-3 * mfg.material("PMMA").constant("specific_gravity").value)
    cw = cooling_wall(glass, scale)
    assert cw.wall_mm == pytest.approx(1.1) and "test plate" in cw.note
    est = mfg.estimate_part(mfg.MoldedPart(glass, "PMMA"), scale, volume=100_000)
    assert est.mass.volume_mm3 == pytest.approx(12.5)
    assert gn.generator_from_dict(free.as_dict()) == free
