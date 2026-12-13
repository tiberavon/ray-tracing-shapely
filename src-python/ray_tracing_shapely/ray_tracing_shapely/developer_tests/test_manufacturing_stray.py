"""
Python-specific module: test stray light (C-MFG-09) and surface scatter (C-MFG-13)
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

What is checked:
- Schaub's worked example: b0 = 0.07906 sr^-1 (s = -1.5) and 0.79062 (s = -2.5), TIS = 0.0894 %; the
  Harvey BSDF integrates to its TIS; the ABg form is the same only at s = -2 (`C-MFG-13`).
- The finishes: AR raises the light through a face, black absorbs it, ground scatters it.
- A stray scan's paths add up to a plain trace's flux; with no partial reflection a singlet's light is
  all design light; with it, the ghost is a second-order path (`C-MFG-09`).
- A TIR collimator given a flange: its TIR path is found, ranked, flagged by ``FLANGE_TIR`` and removed
  by black paint.
- Critical and illuminated faces; an AR coating's gain and cost (eq. 8.9).
"""

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ray_tracing_shapely.analysis.stray import (Event, StrayError, add_lip, critical_illuminated,  # noqa: E402
                                                design_of, mitigate, stray_scan)
from ray_tracing_shapely.core.scene import Scene  # noqa: E402
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam  # noqa: E402
from ray_tracing_shapely.core.simulator import Simulator  # noqa: E402
from ray_tracing_shapely.optical_elements import manufacturing as mfg  # noqa: E402
from ray_tracing_shapely.optical_elements.lenses.tir_collimator import TIRCollimator  # noqa: E402
from ray_tracing_shapely.optical_elements.manufacturing.cost import coating_cost, cost_inputs  # noqa: E402
from ray_tracing_shapely.optical_elements.manufacturing.sourced import ManufacturingError  # noqa: E402
from test_manufacturing_process import _pc_scene  # noqa: E402

PC_RECEIVER = [[100.0, 40.0], [100.0, -40.0]]
TIR_RECEIVER = [[100.0, 60.0], [100.0, -60.0]]


# --- scatter (C-MFG-13) ---------------------------------------------------------------------------

@pytest.mark.validation
def test_schaubs_worked_example():
    t = mfg.tis(40.0, 0.45, 1.5354)
    assert round(100 * t, 4) == 0.0894
    assert mfg.harvey_b0(t, 0.01, -1.5) == pytest.approx(0.07906, rel=1e-4)
    assert mfg.harvey_b0(t, 0.01, -2.5) == pytest.approx(0.79062, rel=1e-4)    # Schaub §3.5.4's model
    assert mfg.harvey_tis(mfg.harvey_b0(t, 0.01, -1.5), 0.01, -1.5) == pytest.approx(t, rel=1e-12)
    assert mfg.harvey_b0(t, 0.01, -2.0) == pytest.approx(mfg.harvey_b0(t, 0.01, -2.0 + 1e-7), rel=1e-5)  # eq. 3.27
    assert mfg.tis(40.0, 0.45, -1.0) == pytest.approx(t * (2.0 / 0.5354) ** 2)    # a mirror: n = -1


def test_the_harvey_bsdf_integrates_to_its_tis():
    t = mfg.tis(40.0, 0.45, 1.5354)
    for s in (-1.5, -2.0, -2.5, -3.0):
        b0 = mfg.harvey_b0(t, 0.01, s)
        beta = np.logspace(-7, 0, 200001)
        radial = mfg.harvey_bsdf(beta, b0, 0.01, s) * 2 * math.pi * beta * beta
        integral = float(np.sum(0.5 * (radial[1:] + radial[:-1]) * np.diff(np.log(beta))))
        assert integral == pytest.approx(t, rel=1e-4)
        assert mfg.harvey_bsdf(0.0, b0, 0.01, s) == pytest.approx(b0)


def test_the_abg_form_at_slope_minus_two_and_its_lobe_elsewhere():
    t = mfg.tis(40.0, 0.45, 1.5354)
    same = mfg.abg_from_harvey(mfg.harvey_b0(t, 0.01, -2.0), 0.01, -2.0)
    assert same.max_ratio == pytest.approx(1.0, abs=1e-12)
    c = mfg.abg_from_harvey(mfg.harvey_b0(t, 0.01, -1.5), 0.01, -1.5)
    assert (c.l0, c.g) == (0.01, 1.5) and c.max_ratio > 1.0 and c.tis_abg < c.tis_harvey
    assert json.loads(json.dumps(c.as_dict()))["abg"]["g"] == 1.5

@pytest.mark.validation
def test_the_abg_form_is_harveys_only_at_slope_minus_two():
    t = mfg.tis(40.0, 0.45, 1.5354)
    same = mfg.abg_from_harvey(mfg.harvey_b0(t, 0.01, -2.0), 0.01, -2.0)
    assert same.max_ratio == pytest.approx(1.0, abs=1e-12)
    assert same.tis_abg == pytest.approx(same.tis_harvey, rel=1e-6)
    c = mfg.abg_from_harvey(mfg.harvey_b0(t, 0.01, -1.5), 0.01, -1.5)
    assert (c.l0, c.g) == (0.01, 1.5)
    assert c.max_ratio == pytest.approx(2 ** 0.75 / 2 ** 0.5, rel=1e-3) and c.at_beta == pytest.approx(0.01, rel=1e-2)
    assert c.tis_abg < c.tis_harvey
    json.dumps(c.as_dict())


def test_scatter_refusals_and_sources():
    for bad in [lambda: mfg.harvey_b0(1e-3, 0.0, -2), lambda: mfg.harvey_b0(1e-3, 0.01, 1.0),
                lambda: mfg.abg_from_harvey(0.1, 0.01, 0.0), lambda: mfg.tis(-1.0, 0.45, 1.5),
                lambda: mfg.tis(40.0, 0.0, 1.5)]:
        with pytest.raises(ManufacturingError):
            bad()
    assert (mfg.UNCOATED_TRANSMISSION.value, mfg.AR_TRANSMISSION.value) == (0.96, 0.99)
    assert mfg.AR_TRANSMISSION.mark == "cited" and "3.5.6.1" in mfg.AR_TRANSMISSION.source


# --- finishes and hit records ----------------------------------------------------------------------

def _flux(scene):
    sc = stray_scan(scene, PC_RECEIVER)
    return sc, sc.efficiency


def test_the_finishes():
    s = _pc_scene(1.0)
    lens = s.get_object_by_name("pc")
    _, bare = _flux(s)
    lens.set_finish("S2", "ar")
    _, ar = _flux(s)
    lens.set_finish("S2", "black")
    _, black = _flux(s)
    lens.set_finish("S2", "ground")
    ground, rough = _flux(s)
    lens.set_finish("S2", None)
    assert ar > bare and black == 0.0 and 0.0 < rough < bare
    assert any(e.kind == "scatter" and e.face == "S2" for p in ground.paths for e in p.events)
    assert ground.closes
    assert not lens.edge_finishes
    with pytest.raises(ValueError, match="finish"):
        lens.set_finish("S2", "matte")
    with pytest.raises(ValueError, match="no edge labelled"):
        lens.set_finish("S9", "black")


def test_an_edge_hit_is_recorded_with_the_records_only():
    s = _pc_scene(0.5)
    lens = s.get_object_by_name("pc")
    assert [lens.edge_label(i) for i in range(4)] == ["S1", "RIM", "S2", "S2"] and lens.edge_label(None) is None
    for record in (True, False):
        segs = Simulator(s, max_rays=100_000, record_surface_hits=record).run()
        hits = [r.hit_edge_index for r in segs if r.hit_surface_uuid == lens._uuid]
        if record:
            assert hits and all(i is not None for i in hits)
        else:
            assert all(r.hit_edge_index is None for r in segs)


# --- stray scan (C-MFG-09) -------------------------------------------------------------------------

def test_a_scan_closes_and_names_the_ghost():
    s = _pc_scene(1.0)
    sc = stray_scan(s, PC_RECEIVER)
    assert sc.closes and sc.total == pytest.approx(sc.plain, rel=1e-12)
    assert sc.paths[0].kind == "design" and [str(e) for e in sc.paths[0].events] == ["pc:S1 refract", "pc:S2 refract"]
    ghost = [p for p in sc.stray(2) if [e.kind for e in p.events] == ["refract", "reflect", "reflect", "refract"]]
    assert ghost and [e.face for e in ghost[0].events] == ["S1", "S2", "S1", "S2"]
    assert sum(sc.by_order().values()) == pytest.approx(sc.total)
    json.dumps(sc.as_dict())
    assert "closes" in sc.describe()


def test_without_partial_reflection_the_design_carries_it_all():
    s = _pc_scene(1.0)
    s.get_object_by_name("pc").partialReflect = False
    sc = stray_scan(s, PC_RECEIVER)
    assert len(sc.paths) == 1 and sc.paths[0].kind == "design"
    assert sc.flux_of("design") == pytest.approx(sc.plain, rel=1e-12) and sc.stray_share == 0.0


def test_design_paths_and_refusals():
    s = _pc_scene(0.5)
    assert design_of(s) == ((Event("pc", "S1", "refract"), Event("pc", "S2", "refract")),)
    t = TIRCollimator(Scene())
    assert t.design_paths()[1] == (("22b", "refract"), ("22c", "tir"), ("22a", "refract"))
    with pytest.raises(ValueError, match="no edge labelled"):
        t.set_design_paths([[("XX", "refract")]])
    with pytest.raises(ValueError, match="kind"):
        t.set_design_paths([[("12b", "bounce")]])
    explicit = stray_scan(s, PC_RECEIVER, design=[[("pc", "S1", "refract"), ("pc", "S2", "refract")]])
    assert explicit.paths[0].kind == "design"
    with pytest.raises(StrayError, match="receiver"):
        stray_scan(s, [[1, 2]])
    empty = Scene()
    with pytest.raises(StrayError, match="declares"):
        design_of(empty)
    s.add_object(TIRCollimator(s))
    with pytest.raises(StrayError, match="pass design"):
        design_of(s)


# --- a flange's TIR path, found, ranked, flagged and removed ---------------------------------------

def _tir_scene(lip=None, density=0.5):
    s = Scene()
    t = TIRCollimator(s)
    t.name = "tir"
    if lip:
        t = add_lip(t, "22a", scene=s, **lip)
    s.add_object(t)
    b = Beam(s, {"p1": {"x": 0.0, "y": -0.5}, "p2": {"x": 0.0, "y": 0.5}, "emisAngle": 180.0, "lambert": True})
    b.name = "led"
    s.add_object(b)
    s.ray_density = density
    return s


@pytest.fixture(scope="module")
def flange():
    s = _tir_scene(dict(fraction=0.4, depth=3.0))
    return s, stray_scan(s, TIR_RECEIVER)


@pytest.mark.validation
def test_the_flange_tir_path_is_found_and_ranked(flange):
    s, sc = flange
    assert sc.closes
    top = sc.stray()[0]
    assert [str(e) for e in top.events] == ["tir:22b refract", "tir:22c tir", "tir:FL-out tir", "tir:22a-lip refract"]
    assert top.order == 1 and top.share > 0.005
    labels = {s.get_object_by_name("tir").get_functional_label(sp.index)[0] for sp in s.get_object_by_name("tir").spans}
    assert {"FL-in", "FL-out", "22a-lip"} <= labels


def test_flange_tir_rule(flange):
    _, sc = flange
    res = mfg.dfm_check(mfg.Measures("geometry", "tir", stray=sc), rules=["FLANGE_TIR"])
    hits = [f for f in res.findings if f.rule == "FLANGE_TIR"]
    assert hits and hits[0].measured["face"] == "FL-out" and hits[0].severity == "warn"
    plain = stray_scan(_tir_scene(), TIR_RECEIVER)
    assert not mfg.dfm_check(mfg.Measures("geometry", "tir", stray=plain), rules=["FLANGE_TIR"]).findings
    none = mfg.dfm_check(mfg.Measures("geometry", "tir"), rules=["FLANGE_TIR"])
    assert "stray_scan" in none.not_checked["FLANGE_TIR"]


def test_black_paint_removes_it(flange):
    s, sc = flange
    m = mitigate(s, TIR_RECEIVER, "tir", ("FL-in", "FL-out"), "black", before=sc)
    assert m.after.closes and m.after.flux_through("tir", "FL-out", "tir") == 0.0
    assert sc.stray()[0] in m.removed
    assert m.after.flux_of("stray") < sc.flux_of("stray")
    assert not s.get_object_by_name("tir").edge_finishes
    json.dumps(m.as_dict())


def test_add_lip_refusals():
    t = TIRCollimator(Scene())
    for kw, match in [(dict(fraction=0.0, depth=1.0), "fraction"), (dict(fraction=0.5, depth=0.0), "depth")]:
        with pytest.raises(StrayError, match=match):
            add_lip(t, "22a", **kw)
    with pytest.raises(StrayError, match="no flat face"):
        add_lip(t, "22c", fraction=0.5, depth=1.0)
    lipped = add_lip(t, "22a", fraction=0.5, depth=1.0)
    assert lipped.design_paths() == t.design_paths() + ((("22b", "refract"), ("22c", "tir"), ("22a-lip", "refract")),)


# --- critical and illuminated; an AR coating ------------------------------------------------------

def test_critical_and_illuminated_faces():
    s = _pc_scene(1.0)
    before = (list(s.objs), s.ray_density)
    ci = critical_illuminated(s, PC_RECEIVER, backward_density=0.2)
    both = {(f.element, f.face) for f in ci.critical_and_illuminated}
    assert {("pc", "S1"), ("pc", "S2")} <= both
    assert (list(s.objs), s.ray_density) == before
    json.dumps(ci.as_dict())
    with pytest.raises(StrayError, match="field_deg"):
        critical_illuminated(s, PC_RECEIVER, field_deg=0.0)



def test_an_ar_coating_is_costed_and_the_finishes_restored():
    s = _pc_scene(0.5)
    lens = s.get_object_by_name("pc")
    saved = dict(getattr(lens, "edge_finishes", None) or {})
    m = mitigate(s, PC_RECEIVER, "pc", ("S1", "S2"), "ar", moulding=0.5)
    assert m.coating["eur_per_piece"] == pytest.approx(coating_cost(0.5, cost_inputs()), rel=1e-12)
    assert "8.9" in m.coating["source"] and "ar on pc" in m.describe() and "coating:" in m.describe()
    assert dict(lens.edge_finishes or {}) == saved and m.as_dict()["coating"] == m.coating
    assert m.removed and f"  {len(m.removed)} stray paths removed, each below" in m.describe(top=0)
    assert mitigate(s, PC_RECEIVER, "pc", "S1", "ar", before=m.before).coating is None    # no moulding: no cost
    with pytest.raises(StrayError, match="no element"):
        mitigate(s, PC_RECEIVER, "nope", "S1", "black")


@pytest.mark.validation
def test_an_ar_coating_with_its_gain_and_cost():
    s = _pc_scene(1.0)
    m = mitigate(s, PC_RECEIVER, "pc", ("S1", "S2"), "ar", moulding=0.5)
    assert m.power_gain > 0.03
    assert m.after.flux_of("stray") < m.before.flux_of("stray")
    assert m.coating["eur_per_piece"] == pytest.approx(coating_cost(0.5, cost_inputs()))
    assert "8.9" in m.coating["source"]
    assert "ar on pc" in m.describe()
    with pytest.raises(StrayError, match="no element"):
        mitigate(s, PC_RECEIVER, "nope", "S1", "black")
