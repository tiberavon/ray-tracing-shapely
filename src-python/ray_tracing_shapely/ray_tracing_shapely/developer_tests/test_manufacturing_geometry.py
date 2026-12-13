"""
Python-specific module: test the physical scale and the geometry measured on a designed optic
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
Scale and geometry (`manufacturing`, `C-MFG-01`, `C-MFG-12`, `C-MFG-14`)
===============================================================================
- The scale: from the source and from the target of one design it agrees to
  1e-12; two lengths that disagree are refused, naming both; a source or target
  at infinity has no length; a bare number, a wrong dimension and a missing
  scale are refused; the scene's beam, detector and unit give the same scale.
- The cooling wall: a slab of thickness t gives t, a disc of radius r gives 2r,
  the RXI at 10 degrees its ring, 2.285 at x = +-2.56 (the stream's F9); a
  revolved part's inscribed sphere has the circle's diameter, on and off the
  axis.
- An invalid outline (the RXI at 5 degrees) is refused by every measure, by
  name, with where it crosses.
- Pappus against a disc and a ring in closed form; area x length; the shot
  mass from Table 4.1's specific gravity, and none where the table is blank.
- Planarity, demould (an undercut found), the gate edge and the flow path.
===============================================================================
"""

import math

import numpy as np
import pytest
from shapely.geometry import Point

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.core.scene_objs.other.detector import Detector
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.flowline.cec import CEC
from ray_tracing_shapely.optical_elements.flowline.cpc import CPC
from ray_tracing_shapely.optical_elements.generators import Extrude, Revolve, declare, offers
from ray_tracing_shapely.optical_elements.lenses.singlet import SingletLens
from ray_tracing_shapely.optical_elements.physical_scene import PhysicalScene
from ray_tracing_shapely.optical_elements.prisms.equilateral import EquilateralPrism
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens
from ray_tracing_shapely.optical_elements.prisms.rxi_direct import RXIOpticDirect

# Chaves Example 9.1's RR lens: the emitter 2 wide, the receiver 1, their middles 4 apart.
E1, E2, R1, R2 = (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0)


@pytest.fixture(scope="module")
def rr():
    return RRLens(Scene(), E1, E2, R1, R2, seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="rr")


@pytest.fixture(scope="module")
def rxi():
    return RXIOpticDirect(Scene(), (-1.0, 0.0), (1.0, 0.0), theta_deg=10.0, n=1.5, name="rxi")


class Outline:
    """A glass outline alone: a path, as a designed glass has one."""

    def __init__(self, path, name="outline"):
        self.path, self.name = path, name


def _pts(*xy):
    return [{"x": x, "y": y, "arc": False} for x, y in xy]


def _disc(r):
    return Outline([{"x": r, "y": 0.0, "arc": False}, {"x": 0.0, "y": r, "arc": True},
                    {"x": -r, "y": 0.0, "arc": False}, {"x": 0.0, "y": -r, "arc": True}], "disc")


def _slab(t, half=5.0):
    s = SingletLens(Scene(), radius_front=None, radius_back=None, thickness=t, semi_diameter=half)
    declare(s, offers(s)[0])                       # revolved about its optical axis, the x axis
    return s


MM = mfg.PhysicalScale.from_lengths("unit", "1 mm", 1.0)


# --- the scale --------------------------------------------------------------------------------

def test_characteristic_lengths_of_a_design_with_both_ends_finite(rr):
    L = mfg.characteristic_lengths(rr)
    assert {k: L[k].value for k in ("source", "target", "distance", "emitter", "receiver")} == \
        {"source": 2.0, "target": 1.0, "distance": 4.0, "emitter": 2.0, "receiver": 1.0}
    assert L["source"].ends == (E1, E2)


def test_the_scale_from_the_source_and_from_the_target_agree(rr):
    a = mfg.scale_from_source(rr, "3 mm")
    b = mfg.scale_from_target(rr, "1.5 mm")
    c = mfg.scale_from_distance(rr, "0.6 cm")
    assert a.mm_per_unit == 1.5
    assert abs(b.mm_per_unit / a.mm_per_unit - 1) < 1e-12 and abs(c.mm_per_unit / a.mm_per_unit - 1) < 1e-12
    both = mfg.scale_from(rr, source="3 mm", target="1.5 mm", distance="6 mm")
    assert both.confirmed and [o.name for o in both.confirmed_by] == ["target", "distance"]
    assert both.describe().startswith("scale: 1 design unit = 1.5 mm, from the source")


def test_two_lengths_that_disagree_are_refused_naming_both(rr):
    with pytest.raises(mfg.ManufacturingError, match=r"the source \(2 design units = 3 mm\).*the target "
                                                     r"\(1 design unit = 1200 mm\).*apart"):
        mfg.scale_from(rr, source="3 mm", target="1.2 m")
    assert mfg.scale_from(rr, source="3 mm", target="1.51 mm").confirmed          # 0.7 %, within 1 %
    with pytest.raises(mfg.ManufacturingError):
        mfg.scale_from(rr, source="3 mm", target="1.51 mm", tolerance=1e-3)


def test_a_source_at_infinity_has_no_length(rxi):
    L = mfg.characteristic_lengths(rxi)
    assert set(L) == {"receiver", "source"} and L["receiver"].value == 2.0
    assert "collimator" in L["source"].what
    with pytest.raises(mfg.ManufacturingError, match="has no 'target'.*it has: receiver, source"):
        mfg.scale_from_target(rxi, "3 mm")
    with pytest.raises(mfg.ManufacturingError, match="has no 'distance'"):
        mfg.scale_from_distance(rxi, "3 mm")
    assert set(mfg.characteristic_lengths(CPC(Scene(), 1.0, 30.0))) == {"receiver", "source"}
    cec = mfg.characteristic_lengths(CEC(Scene(), 1.0, 2.0, 5.0))
    assert (cec["source"].value, cec["target"].value, cec["distance"].value) == (2.0, 1.0, 5.0)


def test_lengths_need_units_and_measures_need_a_scale(rxi):
    with pytest.raises(mfg.ManufacturingError, match="has no unit"):
        mfg.scale_from_source(rxi, 3.0)
    with pytest.raises(mfg.ManufacturingError, match="dimensionality"):
        mfg.scale_from_source(rxi, "3 W")
    for measure in (mfg.cooling_wall, mfg.wall_map, mfg.volume_mass, mfg.planarity):
        with pytest.raises(mfg.ManufacturingError, match="needs a PhysicalScale"):
            measure(rxi, 1.5)
    with pytest.raises(mfg.ManufacturingError, match="no characteristic lengths are known for EquilateralPrism"):
        mfg.characteristic_lengths(EquilateralPrism(Scene(), 10.0))
    with pytest.raises(mfg.ManufacturingError, match="records no construction arguments"):
        mfg.characteristic_lengths(Outline(_pts((0, 0), (1, 0), (1, 1))))


def test_the_scale_from_the_scene(rr):
    scene = PhysicalScene("mm")
    led = Beam(scene, {"p1": {"x": -1.0, "y": 2.0}, "p2": {"x": 1.0, "y": 2.0}})
    det = Detector(scene, {"p1": {"x": -0.5, "y": -2.0}, "p2": {"x": 0.5, "y": -2.0}})
    scene.objs.extend([led, det])
    s = mfg.scale_from_scene(scene, rr, source="2 mm", target="1 mm", distance="4 mm")
    assert s.mm_per_unit == 1.0 and [o.name for o in s.confirmed_by] == ["target", "distance", "scene_unit"]
    assert s.notes == ()
    with pytest.raises(mfg.ManufacturingError, match="scene_unit"):
        mfg.scale_from_scene(scene, rr, source="3 mm")                # the scene says 1 mm per unit
    plain = Scene()
    plain.objs.extend([Beam(plain, {"p1": {"x": 0.0, "y": 0.0}, "p2": {"x": 4.0, "y": 0.0}})])
    s = mfg.scale_from_scene(plain, rr, source="3 mm")
    assert s.mm_per_unit == 0.75 and "lights the element with another source" in s.notes[0]


# --- the cooling wall (C-MFG-01) --------------------------------------------------------------

def test_a_slab_gives_its_thickness_and_a_disc_its_diameter():
    for t in (0.5, 2.0, 3.0):
        w = mfg.cooling_wall(_slab(t), MM)
        assert w.wall_mm == pytest.approx(t, rel=1e-5)
        assert (w.generator, w.on_axis, w.axial_wall_mm) == ("revolve", True, pytest.approx(t))
    for r in (1.0, 2.5):
        w = mfg.cooling_wall(_disc(r), MM, max_sag=1e-6)
        assert w.wall_mm == pytest.approx(2 * r, rel=1e-5) and math.hypot(*w.centre) < 1e-4 * r
    two = mfg.PhysicalScale.from_lengths("unit", "2 mm", 1.0)
    assert mfg.cooling_wall(_disc(1.0), two, max_sag=1e-6).wall_mm == pytest.approx(4.0, rel=1e-5)


@pytest.mark.validation
def test_the_rxi_cooling_wall_is_its_ring(rxi):
    w = mfg.cooling_wall(rxi, MM)
    assert round(w.diameter, 3) == 2.285 and round(abs(w.centre[0]), 2) == 2.56          # F9
    declare(rxi, Revolve((0.0, 0.0), (0.0, 1.0)))
    try:
        w = mfg.cooling_wall(rxi, mfg.scale_from_source(rxi, "3 mm"))
        assert w.on_axis is False and w.wall_mm == pytest.approx(1.5 * 2.285, abs=2e-3)
        assert w.axial_wall_mm < 0.5 * w.wall_mm                       # a thin centre inside a thick ring
    finally:
        declare(rxi, None)
    # an extrusion shorter than the circle limits the wall
    assert mfg.cooling_wall(rxi, MM, generator=Extrude(1.0)).wall_mm == 1.0


def _revolved_inside(poly, axis_point, c3, radius, n=2000):
    """Whether a sphere of ``radius`` about ``c3`` (axis along z, through ``axis_point``) lies in the solid."""
    rng = np.random.default_rng(1)
    v = rng.normal(size=(n, 3))
    v /= np.linalg.norm(v, axis=1)[:, None]
    p = c3 + radius * v
    rho, z = np.hypot(p[:, 0], p[:, 1]), p[:, 2]
    return all(poly.covers(Point(axis_point[0] + r_, axis_point[1] + z_)) for r_, z_ in zip(rho, z))


@pytest.mark.parametrize("which", ["on the axis", "off the axis"])
def test_a_revolved_parts_inscribed_sphere_is_the_circle(rxi, which):
    # the RXI revolved about x = 0 (vertical axis): its thickest circle is a ring, off the axis;
    # a slab section revolved about its middle (the x axis of a singlet): on the axis.
    if which == "off the axis":
        poly, axis = mfg.outline_polygon(rxi), (0.0, 0.0)
        w = mfg.cooling_wall(rxi, MM)
        cx, cy = w.centre
        c3 = np.array([abs(cx), 0.0, cy])
    else:
        poly = mfg.outline_polygon(Outline(_pts((-2, -1), (2, -1), (2, 1), (-2, 1))))
        axis = (0.0, 0.0)
        w = mfg.cooling_wall(Outline(_pts((-2, -1), (2, -1), (2, 1), (-2, 1))), MM, generator=Revolve((0, 0), (0, 1)))
        assert w.on_axis
        c3 = np.array([w.centre[0], 0.0, w.centre[1]])
    r = 0.5 * w.diameter
    assert _revolved_inside(poly, axis, c3, r * (1 - 1e-3))
    assert not _revolved_inside(poly, axis, c3, r * (1 + 1e-2))


# --- invalid outlines (C-MFG-12) ------------------------------------------------------------

def test_an_invalid_outline_is_refused_by_every_measure():
    bad = RXIOpticDirect(Scene(), (-1.0, 0.0), (1.0, 0.0), theta_deg=5.0, n=1.5, name="rxi5")
    calls = [lambda: mfg.cooling_wall(bad, MM), lambda: mfg.wall_map(bad, MM), lambda: mfg.planarity(bad, MM),
             lambda: mfg.volume_mass(bad, MM, generator=Extrude(1.0)), lambda: mfg.demould(bad, (0, 1)),
             lambda: mfg.gate_edge(bad, MM, (11.0, 1.0)), lambda: mfg.flow_path_min_wall(bad, MM, (11.0, 1.0))]
    for call in calls:
        with pytest.raises(mfg.ManufacturingError, match=r"RXIOpticDirect 'rxi5'.*Self-intersection\[-0\.94"):
            call()
    bowtie = Outline(_pts((0, 0), (2, 2), (2, 0), (0, 2)), "bowtie")
    with pytest.raises(mfg.ManufacturingError, match="'bowtie'.*not a valid polygon"):
        mfg.cooling_wall(bowtie, MM)
    with pytest.raises(mfg.ManufacturingError, match="no glass outline"):
        mfg.cooling_wall(CPC(Scene(), 1.0, 30.0), MM)


# --- volume and mass ------------------------------------------------------------------------

def test_pappus_against_a_disc_and_a_ring():
    r, t = 5.0, 2.0
    v = mfg.volume_mass(_slab(t, r), MM)
    assert v.how == "pappus" and v.volume_mm3 == pytest.approx(math.pi * r * r * t, rel=1e-12)
    a, b = 1.5, 4.0                                            # a ring: the section off the axis
    ring = Outline(_pts((0, a), (t, a), (t, b), (0, b)))
    v = mfg.volume_mass(ring, MM, generator=Revolve((0, 0), (1, 0)))
    assert v.volume_mm3 == pytest.approx(math.pi * (b * b - a * a) * t, rel=1e-12)
    # a section unequal on the two sides of the axis: the solid is the larger side's revolution
    lopsided = Outline(_pts((0, -a), (t, -a), (t, b), (0, b)))
    v = mfg.volume_mass(lopsided, MM, generator=Revolve((0, 0), (1, 0)))
    assert v.volume_mm3 == pytest.approx(math.pi * b * b * t, rel=1e-12)
    # scaled: lengths by s, volumes by s cubed
    s3 = mfg.volume_mass(_slab(t, r), mfg.PhysicalScale.from_lengths("unit", "3 mm", 1.0))
    assert s3.volume_mm3 == pytest.approx(27 * math.pi * r * r * t, rel=1e-12)


def test_area_times_length_and_the_shot_mass():
    box = Outline(_pts((0, 0), (4, 0), (4, 2), (0, 2)))
    v = mfg.volume_mass(box, MM, generator=Extrude(10.0), material="PC")
    assert (v.how, v.volume_mm3) == ("area x length", pytest.approx(80.0))
    assert v.mass_g == pytest.approx(0.080 * 1.25) and v.specific_gravity["source"].endswith("Table 4.1")
    pmma = mfg.material("PMMA")
    part = mfg.MoldedPart(SingletLens(Scene(), radius_front=None, radius_back=None, thickness=2.0, semi_diameter=5.0,
                                      n=pmma.n_d), pmma)
    declare(part.element, offers(part.element)[0])
    assert mfg.volume_mass(part, MM).mass_g == pytest.approx(math.pi * 50 * 1e-3 * 1.18)
    with pytest.raises(mfg.ManufacturingError, match="PMP: .*gives no specific_gravity"):
        mfg.volume_mass(box, MM, generator=Extrude(10.0), material="PMP")
    with pytest.raises(mfg.ManufacturingError, match="needs the solid's generator.*offers"):
        mfg.volume_mass(RXIOpticDirect(Scene(), (-1.0, 0.0), (1.0, 0.0), theta_deg=10.0, n=1.5), MM)


# --- planarity, demould, the gate and the flow ------------------------------------------------

def test_planarity_is_sag_over_chord():
    faces = mfg.planarity(_disc(1.0), MM, max_sag=1e-6)
    assert [f.kind for f in faces] == ["arc", "arc"]
    assert all(f.chord_mm == pytest.approx(2.0) and f.sag_mm == pytest.approx(1.0, rel=1e-5) for f in faces)
    flat = mfg.planarity(_slab(2.0), MM)
    assert all(f.ratio == 0.0 for f in flat) and {f.label for f in flat} >= {"West Edge", "East Edge"}


@pytest.mark.validation
def test_demould_finds_an_undercut_and_the_mould_halves():
    box = Outline(_pts((0, 0), (4, 0), (4, 2), (0, 2)))
    d = mfg.demould(box, (0, 1))
    assert d.single_valued and d.undercuts == []
    halves = {f.index: (f.half, round(f.min_draft_deg, 6)) for f in d.faces}
    assert sorted(halves.values()) == [("both", 0.0), ("both", 0.0), ("fixed", 90.0), ("pull", 90.0)]
    # a C, open to the right: a vertical pull meets it twice where the opening is
    c = Outline(_pts((0, 0), (4, 0), (4, 1), (1, 1), (1, 2), (4, 2), (4, 3), (0, 3)), "C")
    d = mfg.demould(c, (0, 1))
    assert not d.single_valued and len(d.undercuts) == 1
    lo, hi = d.undercuts[0]
    assert lo == pytest.approx(-4.0, abs=0.02) and hi == pytest.approx(-1.0, abs=0.02)
    assert mfg.demould(c, (1, 0)).single_valued                       # pulled sideways, out of the C
    with pytest.raises(mfg.ManufacturingError, match="give the pull direction"):
        mfg.demould(c)


@pytest.mark.validation
def test_the_gate_edge_and_the_flow_restriction(rxi):
    slab = _slab(2.0)
    g = mfg.gate_edge(slab, MM, (1.0, 5.0))
    assert g.edge_mm == pytest.approx(2.0) and g.meets is None
    g = mfg.gate_edge(slab, MM, (1.0, 5.0), min_mm=1.0, min_source="moulder's sheet")
    assert g.meets is True
    with pytest.raises(mfg.ManufacturingError, match="needs its source"):
        mfg.gate_edge(slab, MM, (1.0, 5.0), min_mm=1.0)
    # a slab fills thick to thin from its rim: no restriction
    f = mfg.flow_path_min_wall(slab, MM, (1.0, 5.0))
    assert f.ratio > 0.95
    # a thick block behind a thin neck, gated at the thin end: the neck restricts the flow
    neck = Outline(_pts((0, 0), (4, 0), (4, 0.4), (5, 0.4), (5, -1.5), (8, -1.5), (8, 2.5), (5, 2.5), (5, 0.8),
                        (4, 0.8), (4, 1.2), (0, 1.2)), "neck")
    f = mfg.flow_path_min_wall(neck, MM, (0.0, 0.6))
    assert f.ratio == pytest.approx(0.4 / 3.0, rel=0.1) and 4.0 <= f.bottleneck_at[0] <= 5.0
    assert f.behind_mm == pytest.approx(3.0 * 1.0, rel=0.05)
    # the RXI gated at its rim: its thin rim feeds its thick ring
    declare(rxi, Revolve((0.0, 0.0), (0.0, 1.0)))
    try:
        f = mfg.flow_path_min_wall(rxi, MM, (6.1, 1.3))
        assert f.ratio < 0.5 and f.region_at[0] > 0                   # the ring on the gate's side
    finally:
        declare(rxi, None)
