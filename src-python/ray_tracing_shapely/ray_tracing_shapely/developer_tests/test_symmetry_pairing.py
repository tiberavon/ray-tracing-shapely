"""
Python-specific module: test symmetry pairing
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
Pairs about the scene axis, and an assembly revolved about it (C-SYM-11, C-SYM-03)
===============================================================================
- which axis: the one an element is bound to, the scene's one bound axis;
- tube pairs about the scene axis: an RR lens decentred by delta under a
  centred LED pairs its tubes about the axis, lists itself misaligned, and
  Map B's pair differences read the decenter (zero at zero, odd in delta).
  About the lens's own line the same light does not pair: that pairing would
  hide the decenter behind a refusal;
- the assembly's revolve export: an RR lens and a CPC on one axis export
  revolved about it, and are refused, naming the worst, once one is off it.
===============================================================================
"""

import pytest

from ray_tracing_shapely.analysis import flux_tubes as ft
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.flowline import CPC
from ray_tracing_shapely.optical_elements.prisms.profile_export import export_assembly
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens


def _scene(decenter=None, axis=True):
    s = Scene()
    s.ray_density = 2.0
    s.add_object(RRLens(s, (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                        seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens"))
    src = PointSource(s, {"x": 0.0, "y": 2.0, "brightness": 0.5})
    src.name = "LED"
    s.add_object(src)
    det = Detector(s, {"p1": {"x": -0.6, "y": -2.0}, "p2": {"x": 0.6, "y": -2.0}})
    det.name = "R"
    s.add_object(det)
    if axis:
        sym.add_axis(s, point=(0.0, 0.0))
        if decenter is not None:
            sym.attach(s, "lens", decenter=decenter)
    elif decenter:
        s.objs[0].move(decenter, 0.0)
    return s


def test_the_pairing_axis_is_the_one_an_element_is_bound_to():
    s = _scene()
    assert sym.pairing_axis(s) is None and sym.pairing_axis(s, "lens") is None     # an axis, nothing bound
    sym.bind(s, "lens")
    assert sym.pairing_axis(s).name == "axis" and sym.pairing_axis(s, "lens").name == "axis"
    assert sym.pairing_axis(s, "LED") is None
    sym.add_axis(s, name="other", point=(5.0, 0.0))
    s.add_object(RRLens(s, (4.0, 2.0), (6.0, 2.0), (4.5, -2.0), (5.5, -2.0),
                        seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens2"))
    sym.attach(s, "lens2", "other")
    assert sym.pairing_axis(s) is None                                               # two bound: name one
    assert sym.bound_axis(s, "lens2") == "other" and sym.pairing_axis(s, "lens2").name == "other"


def _differences(delta):
    s = _scene(decenter=delta)
    cut = ft.partition(s, "R", ft.TubeSettings(tubes=8))
    pairs = ft.pair_tubes(s, cut)
    return pairs, [d["difference"] for d in ft.tube_pair_differences(pairs, cut)]


@pytest.mark.validation
def test_tubes_pair_about_the_scene_axis_and_read_the_decenter():
    """C-SYM-11: about the axis, a decentred lens pairs and its differences read the decenter."""
    centred, d0 = _differences(0.0)
    assert centred.axis == "axis" and centred.misaligned == () and centred.unpaired == {}
    assert max(abs(d) for d in d0) < 1e-5
    plus, dp = _differences(0.003)
    minus, dm = _differences(-0.003)
    assert plus.axis == "axis" and plus.unpaired == {} and len(plus.pairs) == 4
    assert [m.element for m in plus.misaligned] == ["lens"]
    assert plus.misaligned[0].decenter == pytest.approx(0.003)
    assert max(abs(d) for d in dp) > 1e-3                         # the decenter shows
    assert dp == pytest.approx([-d for d in dm], abs=2e-4)        # odd in delta, to first order
    own = _scene(decenter=0.003, axis=False)                      # about the lens's own line: no pairs at all
    off = ft.pair_tubes(own, ft.partition(own, "R", ft.TubeSettings(tubes=8)))
    assert off.axis is None and off.pairs == () and "not symmetric" in off.unpaired["LED"]


def test_the_assembly_exports_revolved_about_the_axis_and_is_refused_off_it():
    s = Scene()
    s.add_object(RRLens(s, (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                        seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens"))
    cpc = CPC(s, 1.0, 20.0, position=(0.0, 3.0), name="cpc")
    s.add_object(cpc)
    for m in cpc.mirrors:
        s.add_object(m)
    sym.add_axis(s, point=(0.0, 0.0))
    with pytest.raises(ValueError, match="no element is bound"):
        export_assembly(s, physical_params={}, numerical_params={})
    sym.attach(s, "lens")
    sym.attach(s, "cpc")
    out = export_assembly(s, physical_params={}, numerical_params={})
    assert sorted(out) == ["cpc", "lens"]
    for profile in out.values():
        assert profile["symmetry"]["kind"] == "revolve"
        assert profile["axis_ref"] == "axis" and profile["attachment"]["decenter"] == 0.0
        assert profile["symmetry"]["axis"]["point"] == pytest.approx([0.0, 0.0], abs=1e-12)
    sym.set_attachment(s, "cpc", decenter=0.01)
    sym.set_attachment(s, "lens", decenter=0.002)
    with pytest.raises(ValueError, match=r"2 of its 2 elements.*the worst, 'cpc': decenter \+0.01"):
        export_assembly(s, physical_params={}, numerical_params={})
    with pytest.raises(ValueError, match="no scene axis"):
        export_assembly(s, "nope", physical_params={}, numerical_params={})
