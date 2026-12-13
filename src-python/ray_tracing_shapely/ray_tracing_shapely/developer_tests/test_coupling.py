"""
Python-specific module: test coupling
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
Couples or shapes: the four étendues of Chaves section 10.4 (C-FIELD-10)
===============================================================================
- the Example 9.1 SMS lens couples: U1 = U2 = U3, its design étendue, through
  its entry and exit apertures (its thick rim), margin 0, light lost at first
  order; traced, it delivers U1 and fills the bundle toward the receiver;
- the prescribed-irradiance lens shapes: U1 is the étendue it was designed
  for, U2 > U1, a margin and second-order tolerance; traced, it delivers U1
  (U4 = U1 << U2) over the whole receiver, filling U1 / U2 of the bundle;
- a receiver too small for the light: "cannot"; bad input refused.
===============================================================================
"""

import copy

import pytest

from ray_tracing_shapely.analysis.coupling import CouplingError, apertures_of, coupling_report
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.curved_glass import CurvedGlass
from ray_tracing_shapely.optical_elements.prisms.irradiance_lens import design_irradiance_lens
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

E1, E2, R = (-1.0, 2.0), (1.0, 2.0), ((-0.5, -2.0), (0.5, -2.0))
EMITTER, RECEIVER, O1 = ((-0.25, 0.0), (0.25, 0.0)), ((-3.0, 6.0), (3.0, 6.0)), (-1.0, 0.5)


def _beam(s, p1, p2, name="E"):
    b = Beam(s, {"p1": {"x": p1[0], "y": p1[1]}, "p2": {"x": p2[0], "y": p2[1]}, "brightness": 1.0, "lambert": True,
                 "emisAngle": 179.9, "random": True})
    b.name = name
    s.add_object(b)


@pytest.fixture(scope="module")
def sms():
    return RRLens(Scene(), E1, E2, *R, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens")


@pytest.fixture(scope="module")
def shaping():
    return design_irradiance_lens(lambda x: 1.0, EMITTER, RECEIVER, O1, steps=200)


def test_the_sms_lens_couples_with_no_margin(sms):
    entry, exit_ = apertures_of(sms)
    assert entry[0][1] == pytest.approx(entry[1][1]) and exit_[0][1] < entry[0][1]       # a thick rim
    r = coupling_report((entry, exit_), (E1, E2), R)
    assert r.U1 == pytest.approx(sms.etendue, abs=1e-9) and r.U2 == pytest.approx(r.U1, abs=1e-9)
    assert r.U3 == r.U2 and r.U4 is None and r.fill is None and not r.measured
    assert r.kind == "couples" and r.margin == 0.0 and r.tolerance == "first order"


@pytest.mark.validation
def test_the_irradiance_lens_shapes_with_a_margin(shaping):
    r = coupling_report((O1, (-O1[0], O1[1])), EMITTER, RECEIVER)
    assert r.U1 == pytest.approx(shaping.etendue, rel=1e-12)
    assert r.kind == "shapes" and r.U2 > 2 * r.U1 and r.margin == pytest.approx(r.U2 / r.U1 - 1)
    assert r.tolerance == "second order"


def test_a_receiver_too_small_cannot_take_the_light_and_bad_input_is_refused():
    r = coupling_report(((-1.0, 1.0), (1.0, 1.0)), ((-1.0, 0.0), (1.0, 0.0)), ((-0.1, 3.0), (0.1, 3.0)))
    assert r.kind == "cannot" and r.margin < 0 and "misses" in r.note
    with pytest.raises(CouplingError, match="two distinct"):
        coupling_report(((0.0, 1.0), (0.0, 1.0)), EMITTER, RECEIVER)
    with pytest.raises(CouplingError, match="U1"):
        coupling_report(((-1.0, 0.0), (1.0, 0.0)), ((0.0, -1.0), (0.0, 1.0)), RECEIVER)


def test_a_bare_emitter_s_coarse_trace_is_measured_and_a_second_source_refused():
    s = Scene()
    s.ray_density = 0.5
    _beam(s, EMITTER[1], EMITTER[0])                                     # drawn right to left: it lights up
    aperture = ((-1.0, 1.0), (1.0, 1.0))
    r = coupling_report(aperture, EMITTER, RECEIVER, scene=s, seeds=(1, 2))
    assert r.measured and r.U4 > 0.0 and r.fill == r.U4 / r.U3 and "traced" in r.note
    (ax, ay), (bx, by) = r.lit
    assert ay == by == 6.0 and -3.0 <= ax <= bx <= 3.0                   # the lit stretch is on the receiver
    _beam(s, (2.5, 0.0), (2.0, 0.0), name="other")
    with pytest.raises(CouplingError, match="emitter alone"):
        coupling_report(aperture, EMITTER, RECEIVER, scene=s, seeds=(1, 2))
    dark = Scene()
    dark.ray_density = 0.5
    _beam(dark, *EMITTER)                                                # facing away from the receiver
    with pytest.raises(CouplingError, match="no light"):
        coupling_report(aperture, EMITTER, RECEIVER, scene=dark, seeds=(1, 2))


@pytest.mark.validation
def test_traced_the_sms_lens_delivers_its_etendue_and_fills_the_bundle(sms):
    s = Scene()
    s.ray_density = 6.0
    g = CurvedGlass(s, {"path": copy.deepcopy(sms.path), "refIndex": 1.5, "partialReflect": False})
    g.name = "lens"
    s.add_object(g)
    _beam(s, E1, E2)
    r = coupling_report(apertures_of(sms), (E1, E2), R, scene=s)
    # Measured 1.020 and 1.025 (seeds 1, 2): the Monte Carlo noise, and some light through the rim's face.
    assert r.measured and r.U4 == pytest.approx(r.U1, rel=0.05) and r.fill == pytest.approx(1.0, abs=0.05)
    assert r.lit[0][0] == pytest.approx(R[0][0], abs=0.02) and r.lit[1][0] == pytest.approx(R[1][0], abs=0.02)


@pytest.mark.validation
def test_traced_the_irradiance_lens_delivers_u1_over_the_whole_receiver(shaping):
    s = Scene()
    s.ray_density = 6.0
    s.add_object(shaping.glass(s, partial_reflect=False))
    _beam(s, EMITTER[1], EMITTER[0])
    r = coupling_report((O1, (-O1[0], O1[1])), EMITTER, RECEIVER, scene=s)
    assert r.U4 == pytest.approx(r.U1, rel=0.03)                        # U4 = U1 << U2 (measured 0.889 / 0.890)
    assert r.lit[0][0] == pytest.approx(-3.0, abs=0.05) and r.lit[1][0] == pytest.approx(3.0, abs=0.05)
    assert r.fill == pytest.approx(r.U1 / r.U2, rel=0.05) and r.fill < 0.5
    s2 = Scene()
    s2.add_object(shaping.glass(s2))
    _beam(s2, EMITTER[1], EMITTER[0])
    _beam(s2, (0.25, -0.1), (-0.25, -0.1), name="F")
    with pytest.raises(CouplingError, match="emitter alone"):
        coupling_report((O1, (-O1[0], O1[1])), EMITTER, RECEIVER, scene=s2, seeds=(1,))
