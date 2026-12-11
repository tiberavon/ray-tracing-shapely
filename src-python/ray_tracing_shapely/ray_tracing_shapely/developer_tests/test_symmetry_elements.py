"""
Python-specific module: test symmetry elements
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
The designed elements declare their symmetry (C-SYM-01), each on its book
example
===============================================================================
- each element declares what its construction makes, and it holds to
  round-off: the RX and the XR (Chaves ch. 9, an RX of 2 degrees), the RXI of
  Figure 9.70, the DTIRC and the RXI prism, the CPC, the trumpet and the CEC;
  each then offers a revolve about its declared line;
- the RX and the XR put a Hermite point on the axis (their counts are odd),
  which the RR lens never does: the sculpting rule for such a point applies;
- placed and turned, the DTIRC and the RXI prism keep their axis through their
  position, along the turned y-axis; a moved, truncated CPC keeps its own;
- a break is seen: a DTIRC vertex nudged reads its nudge; on a sculpted RX a
  symmetric edit holds, a declared break reads its delta, the point on the
  axis moves once and may not turn;
- a flow-line pair declares nothing (its field is the caller's);
- the angle transformer, plain mirrors, returns the symmetry its construction
  makes, which holds, is what inference finds, and keeps with the scene as
  the user's.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.analysis.flowline_pair import FlowLinePair
from ray_tracing_shapely.analysis.sculpted_glass import SculptError, SculptedGlass
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import generators as gn
from ray_tracing_shapely.optical_elements import symmetry as sym
from ray_tracing_shapely.optical_elements.flowline import CEC, CPC, Trumpet
from ray_tracing_shapely.optical_elements.prisms.angle_transformer import build_angle_transformer
from ray_tracing_shapely.optical_elements.prisms.dtirc import DTIRCPrism
from ray_tracing_shapely.optical_elements.prisms.rx_concentrator import RXConcentrator
from ray_tracing_shapely.optical_elements.prisms.dome_over_mirror import DomeOverMirror
from ray_tracing_shapely.optical_elements.prisms.rxi_direct import RXIOpticDirect
from ray_tracing_shapely.optical_elements.prisms.xr_concentrator import XRConcentrator

R1, R2 = (-0.5, 0.0), (0.5, 0.0)
RX = {"r1": [-0.5, 0.0], "r2": [0.5, 0.0], "theta_deg": 2.0, "n": 1.5}


def _named(obj, name):
    obj.name = name
    return obj


EXAMPLES = {
    "rx": (lambda s: RXConcentrator(s, R1, R2, theta_deg=2.0, n=1.5, name="rx"), 140),
    "xr": (lambda s: XRConcentrator(s, R1, R2, theta_deg=2.0, p0=(0.0, -4.0), n0=(0.0, -1.0), n=1.5, name="xr"), 51),
    "rxi": (lambda s: RXIOpticDirect(s, (-1.0, 0.0), (1.0, 0.0), theta_deg=10.0, n=1.5, name="rxi"), 81),
    "rxi_prism": (lambda s: _named(DomeOverMirror(s, n=1.5), "rxi_prism"), 11),
    "dtirc": (lambda s: _named(DTIRCPrism(s, theta_deg=10.0, n=1.5), "dtirc"), 22),
    "cpc": (lambda s: CPC(s, 1.0, 20.0, name="cpc"), 2),
    "trumpet": (lambda s: Trumpet(s, 2.0, 0.6, 3.0, name="trumpet"), 2),
    "cec": (lambda s: CEC(s, 1.0, 6.0, 8.0, name="cec"), 2),
}


def _scene_of(make):
    s = Scene()
    element = make(s)
    for o in (element.objects() if callable(getattr(element, "objects", None)) else [element]):
        if o not in s.objs:
            s.add_object(o)
    return s, element


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_each_element_declares_its_symmetry_and_it_holds(name):
    make, count = EXAMPLES[name]
    scene, element = _scene_of(make)
    own = sym.declared(element)
    assert own is not None and list(own.lines) == ["axis"]
    report = sym.scene_report(scene, owner=name).report
    assert len(report.entries) == count and report.all_hold, report.as_dict(top=3)
    assert all(e.distance < 1e-12 and e.angle_deg < 1e-9 for e in report.entries)
    first = gn.offers(element)[0]
    assert first["kind"] == "revolve" and "declared mirror line 'axis'" in first["why"]


def test_the_rx_and_the_xr_put_a_point_on_the_axis():
    for make, edge in ((EXAMPLES["rx"][0], "R"), (EXAMPLES["xr"][0], "R1")):
        own = sym.declared(make(Scene()))
        on_axis = [c for c in own.constraints if isinstance(c, sym.OnLine) and isinstance(c.a, sym.PointRef)]
        assert [c.a.edge for c in on_axis] == [edge]
        assert any(isinstance(c, sym.NormalAlong) and c.a == on_axis[0].a for c in own.constraints)


def test_placed_and_turned_the_axis_follows():
    for make, position, rotation in ((lambda s, **k: DTIRCPrism(s, theta_deg=10.0, n=1.5, **k), (2.0, -1.0), 33.0),
                                     (lambda s, **k: DomeOverMirror(s, n=1.5, **k), (1.0, 3.0), -20.0)):
        element = _named(make(Scene(), position=position, rotation=rotation), "turned")
        own = sym.declared(element)
        line = own.lines["axis"]
        t = math.radians(rotation)
        assert line.distance(position) < 1e-12
        assert abs(line.direction[0] * math.cos(t) + line.direction[1] * math.sin(t)) < 1e-12   # along the turned y
        assert sym.report_of(element).all_hold
    s, cpc = _scene_of(lambda sc: CPC(sc, 1.0, 15.0, truncation=0.6, position=(2.0, -1.0), name="cpc"))
    assert sym.declared(cpc).lines["axis"].point == (2.0, -1.0)
    assert sym.scene_report(s, owner="cpc").report.all_hold


def test_a_nudged_vertex_reads_its_nudge():
    dtirc = _named(DTIRCPrism(Scene(), theta_deg=10.0, n=1.5), "dtirc")
    dtirc.path[5]["x"] += 1e-4
    report = sym.report_of(dtirc)
    broken = {e.id: e.distance for e in report.entries if e.status == "broken"}
    pair = next(i for i in broken if i.startswith("symmetric:dtirc#v") and ("#v5~" in i or i.endswith("#v5@axis")))
    assert broken[pair] == pytest.approx(1e-4, rel=1e-6)
    assert "symmetric:dtirc~dtirc@axis" in broken


def test_a_sculpted_rx_keeps_or_breaks_its_symmetry_as_declared():
    def sculpted(edits):
        return SculptedGlass(Scene(), {"recipe": "RXConcentrator", "args": RX}, edits, name="rx")
    kept = sculpted([{"edge": "R", "index": 10, "kind": "position", "delta": 1e-3, "symmetric": True},
                     {"edge": "R", "index": 65, "kind": "position", "delta": 1e-3, "symmetric": True}])
    assert sym.report_of(kept).all_hold                    # the point on the axis moved once, along it
    assert kept.profile_symmetry()["kind"] == "revolve"
    broken = sculpted([{"edge": "X", "index": 20, "kind": "position", "delta": 2e-4, "symmetric": False}])
    worst = {e.id: e for e in sym.report_of(broken).entries}["symmetric:rx/X/20~rx/X/115@axis"]
    assert worst.status == "broken" and worst.distance == pytest.approx(2e-4, rel=1e-6)
    assert broken.profile_symmetry()["kind"] == "free"
    with pytest.raises(SculptError, match="on the mirror line"):
        sculpted([{"edge": "R", "index": 65, "kind": "normal", "delta": 0.5, "symmetric": True}])


def test_a_flow_line_pair_declares_nothing():
    tr = Trumpet(Scene(), 2.0, 0.6, 3.0)
    starts = [m.point_at(s) for m, s in zip(tr.mirrors, (-0.01, 0.01))]
    pair = FlowLinePair(Scene(), tr.design_field()["segments"], starts, max_length=3.5, name="pair")
    assert sym.declared(pair) is None
    with pytest.raises(sym.SymmetryError, match="declares no symmetry"):
        pair.symmetry()


def test_the_angle_transformer_returns_its_symmetry():
    scene = Scene()
    device = build_angle_transformer(scene, theta1_deg=30.0, theta2_deg=70.0, n_arc_segments=4)
    own = device["symmetry"]
    assert len(own.constraints) == 5
    report = sym.symmetry_report(scene, own)
    assert report.all_hold and all(e.distance < 1e-12 for e in report.entries)
    found = sym.infer_symmetry(scene, own.lines["axis"])
    assert {c.id for c in found.constraints} == {c.id for c in own.constraints}
    sym.set_user_symmetry(scene, own)                      # kept with the scene, as the user's
    assert sym.scene_report(scene, owner=sym.USER).report.all_hold
