"""
Python-specific module: test imaging section -- a sequential prescription laid out and traced in the 2D scene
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
LensSection: functional checks
===============================================================================
A cemented doublet behind a stop of its own, and a singlet: the elements and
the stop it lays out, a ray through it, a face all but flat, its refusals; each
object and face as the lens's surface, and a traced run's paths named by the
surfaces they met, a ghost carrying the light Fresnel gives it. The 2D trace
against Optiland's is the bridge's test (`test_lens_section`).
===============================================================================
"""
import math

import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.imaging import FLAT_SAG_MM, LensSection
from ray_tracing_shapely.optical_elements.imaging.section import MIN_EDGE_MM

# a stop 5 mm before a cemented doublet (crown, then flint), image 95 mm behind
ROWS = [(math.inf, 5.0, 1.0), (61.07, 4.0, 1.5168), (-44.5, 2.5, 1.6200), (-128.7, 95.0, 1.0)]
DOUBLET = LensSection.from_rows(ROWS, [10.0, 11.0, 11.5, 11.0], stop=1)


def test_a_cemented_doublet_is_two_singlets_sharing_a_face_behind_two_blockers():
    scene = Scene()
    made = DOUBLET.build(scene)
    assert sorted(made) == ["E1", "E2", "stop_lower", "stop_upper"]
    e1, e2 = made["E1"], made["E2"]
    assert DOUBLET.groups() == [[1, 2, 3]] and DOUBLET.vertices == [0.0, 5.0, 9.0, 11.5]
    assert e1.radius_back == e2.radius_front == -44.5
    assert e1.back_vertex == e2.front_vertex == (9.0, 0.0)
    assert e1.semi_diameter == e2.semi_diameter == 11.5          # one rim for the group
    assert (e1.refIndex, e2.refIndex) == (1.5168, 1.62)
    upper = made["stop_upper"]
    assert upper.p1 == {"x": 0.0, "y": 10.0} and upper.p2["y"] > 10.0
    assert DOUBLET.image_x == 106.5


def test_a_ray_meets_the_three_faces_and_reaches_the_image_plane():
    on_axis = DOUBLET.trace((-1.0, 0.0), (1.0, 0.0))
    assert on_axis.height == 0.0 and not on_axis.blocked
    up, down = (DOUBLET.trace((-1.0, y), (1.0, 0.0)) for y in (5.0, -5.0))
    assert up.surfaces_met == 3 and math.isfinite(up.height) and up.height == pytest.approx(-down.height, abs=1e-12)
    assert up.height < 5.0                                        # a positive doublet bends it toward the axis
    stopped = DOUBLET.trace((-1.0, 10.5), (1.0, 0.0))
    assert stopped.blocked and math.isnan(stopped.height)
    assert DOUBLET.trace((-1.0, 10.5), (1.0, 0.0), stop=False).surfaces_met == 3


def test_a_face_all_but_flat_is_laid_flat():
    h, r = 12.0, 1e9                                              # sag 7.2e-8 mm at the rim
    sec = LensSection.from_rows([(50.0, 5.0, 1.5), (r, 95.0, 1.0)], [h, h])
    assert h * h / (2 * r) < FLAT_SAG_MM and sec.flattened == [2]
    assert math.isinf(sec.build(Scene())["E1"].radius_back)
    assert sec.trace((-1.0, 11.0), (1.0, 0.0), stop=False).surfaces_met == 2
    assert LensSection.from_rows([(50.0, 5.0, 1.5), (-1e4, 95.0, 1.0)], [h, h]).flattened == []


def test_a_lit_scene_has_a_beam_per_field_and_an_image_detector():
    scene = DOUBLET.lit_scene([0.0, 3.0, 5.0], 20.0, ray_density=1.0)
    names = [o.name for o in scene.objs]
    assert names == ["E1", "E2", "stop_upper", "stop_lower", "field_1", "field_2", "field_3", "image"]
    assert scene.ray_mode_density == 1.0
    beam = scene.get_object_by_name("field_1")
    assert math.dist((beam.p1["x"], beam.p1["y"]), (beam.p2["x"], beam.p2["y"])) == pytest.approx(20.0)
    assert scene.get_object_by_name("image").p1["x"] == DOUBLET.image_x


@pytest.mark.parametrize("kwargs, words", [
    (dict(radii=(50.0,), thicknesses=(5.0,), indices=(1.5,), semi_diameters=(5.0,)), "image space"),
    (dict(radii=(50.0, -50.0), thicknesses=(0.0, 90.0), indices=(1.5, 1.0), semi_diameters=(5.0, 5.0)), "0 mm thick"),
    (dict(radii=(50.0, -50.0), thicknesses=(5.0,), indices=(1.5, 1.0), semi_diameters=(5.0, 5.0)), "one radius"),
    (dict(radii=(50.0, -50.0), thicknesses=(5.0, 90.0), indices=(1.5, 1.0), semi_diameters=(5.0, 5.0), stop=3),
     "outside"),
])
def test_refusals(kwargs, words):
    with pytest.raises(ValueError, match=words):
        LensSection(**kwargs)


def test_an_element_its_rows_cannot_make_is_named():
    sec = LensSection.from_rows([(20.0, 1.0, 1.5), (-20.0, 90.0, 1.0)], [15.0, 15.0])
    with pytest.raises(ValueError, match=r"element E1 \(surfaces 1 and 2\)"):
        sec.build(Scene())


def test_fitted_lowers_a_rim_where_the_faces_cross_and_names_the_element():
    sec = LensSection.from_rows([(math.inf, 2.0, 1.0), (20.0, 1.0, 1.5), (-20.0, 90.0, 1.0)], [8.0, 15.0, 15.0])
    fit, clipped = sec.fitted()
    assert clipped == [1] and fit.semi_diameters[0] == 8.0
    h = fit.semi_diameters[1]
    assert h == fit.semi_diameters[2] < 15.0
    assert fit._edge(1, h) == pytest.approx(MIN_EDGE_MM, abs=1e-9)
    assert fit.build(Scene())["E1"].edge_thickness > 0.0
    assert DOUBLET.fitted() == (DOUBLET, [])


def test_fitted_lowers_two_glasses_whose_air_space_closes():
    # 0.1 mm of air between faces of 94 and 109 mm: it closes 11.8 mm from the axis
    rows = [(-146.6, 1.5, 1.52), (94.1, 0.1, 1.0), (108.9, 6.0, 1.67), (363.8, 100.0, 1.0)]
    fit, clipped = LensSection.from_rows(rows, [20.0] * 4).fitted()
    assert clipped == [1, 2]
    h = fit.semi_diameters[1]
    assert 11.0 < h < 12.0 and fit._edge(1, h) == pytest.approx(MIN_EDGE_MM, abs=1e-9)
    assert fit.semi_diameters == (h, h, h, h)


def test_the_lens_declares_its_axis_and_each_glass_is_measured_on_it():
    from ray_tracing_shapely.optical_elements.symmetry import coaxial_offsets, misalignment, scene_axes
    scene = Scene()
    DOUBLET.build(scene)
    axis = scene_axes(scene)["axis"]
    assert axis.point == (0.0, 0.0) and axis.direction == (1.0, 0.0) and axis.generator == "revolve"
    assert {m.element: m.status for m in misalignment(scene)} == {"E1": "holds", "E2": "holds"}
    off = LensSection(DOUBLET.radii, DOUBLET.thicknesses, DOUBLET.indices, DOUBLET.semi_diameters, 1, (0.0, 0.25))
    with pytest.raises(ValueError, match="axis='axis'"):
        off.build(scene)                                         # not on the scene's axis, and not told to be
    moved = Scene()
    off.build(moved)
    assert scene_axes(moved)["axis"].point == (0.0, 0.25)       # its own axis goes through it


def test_along_a_turned_axis_the_whole_section_is_turned_with_it():
    from ray_tracing_shapely.optical_elements.symmetry import SymmetryAxis, coaxial_offsets
    t = math.radians(30.0)
    axis = SymmetryAxis("tube", (10.0, 5.0), (math.cos(t), math.sin(t)))
    off = LensSection(DOUBLET.radii, DOUBLET.thicknesses, DOUBLET.indices, DOUBLET.semi_diameters, 1, (2.0, 0.25))
    scene = Scene()
    made = off.build(scene, axis=axis)
    x, y = made["E1"].front_vertex                                # 5 + 2 mm along it, 0.25 mm to its left
    assert x == pytest.approx(10.0 + 7.0 * math.cos(t) - 0.25 * math.sin(t), abs=1e-12)
    assert y == pytest.approx(5.0 + 7.0 * math.sin(t) + 0.25 * math.cos(t), abs=1e-12)
    for e in ("E1", "E2"):                                         # decenter is positive on the axis's right
        dec, tilt = coaxial_offsets(scene, e, "tube")
        assert dec == pytest.approx(-0.25, abs=1e-12) and tilt == pytest.approx(0.0, abs=1e-12)
    up, low = made["stop_upper"], made["stop_lower"]               # the stop across the axis, about it
    mid = ((up.p1["x"] + low.p1["x"]) / 2, (up.p1["y"] + low.p1["y"]) / 2)
    assert mid == pytest.approx((10.0 + 2.0 * math.cos(t) - 0.25 * math.sin(t), 5.0 + 2.0 * math.sin(t) + 0.25 * math.cos(t)))
    lit = off.lit_scene([0.0], 10.0, axis=axis)
    image = next(o for o in lit.objs if getattr(o, "name", None) == "image")
    ix = (image.p1["x"] + image.p2["x"]) / 2 - 10.0
    iy = (image.p1["y"] + image.p2["y"]) / 2 - 5.0
    assert ix * math.cos(t) + iy * math.sin(t) == pytest.approx(off.image_x, abs=1e-9)   # the image plane along it


def test_a_group_moved_turns_about_its_pivot_with_its_stop():
    from ray_tracing_shapely.optical_elements.symmetry import coaxial_offsets
    sec = LensSection.from_rows([(61.07, 4.0, 1.5168), (-44.5, 2.5, 1.62), (-128.7, 95.0, 1.0)], [11.0, 11.5, 11.0],
                                stop=1)
    assert sec.group_of(2) == 0 and sec.pivot(0) == 3.25
    moved = sec.moved([(0.1, 0.0)])
    scene = Scene()
    made = moved.build(scene)
    assert [coaxial_offsets(scene, e) for e in ("E1", "E2")] == [pytest.approx((0.1, 0.0), abs=1e-12)] * 2
    assert made["stop_upper"].p1["y"] == pytest.approx(11.0 - 0.1)          # the stop on E1's face moves with it
    turned = Scene()
    sec.moved([(0.0, 1.0)]).build(turned)
    assert coaxial_offsets(turned, "E2")[1] == pytest.approx(1.0, abs=1e-12)
    assert sec.trace((-1.0, 3.0), (1.0, 0.0)).height != moved.trace((-1.0, 3.0), (1.0, 0.0)).height
    with pytest.raises(ValueError, match="one \\(decenter, tilt\\) per group"):
        sec.moved([(0.1, 0.0), (0.0, 0.0)])
    with pytest.raises(ValueError, match="within ±90"):
        sec.moved([(0.0, 90.0)])


def test_a_beam_given_by_its_pupil_lies_between_its_two_lines():
    scene = DOUBLET.lit_scene([10.0], 0.0, pupils=[(-2.0, 4.0)], ahead=10.0)
    beam = next(o for o in scene.objs if getattr(o, "name", None) == "field_1")
    t = math.radians(10.0)
    for p in (beam.p1, beam.p2):                                  # each end on one edge line, the plane x=0 crossed
        assert p["x"] == pytest.approx(-10.0, abs=1.0)
    heights = sorted(p["y"] + (0.0 - p["x"]) * math.tan(t) for p in (beam.p1, beam.p2))
    assert heights == pytest.approx([-2.0, 4.0], abs=1e-9)
    with pytest.raises(ValueError, match="one pupil"):
        DOUBLET.lit_scene([0.0, 1.0], 0.0, pupils=[(-1.0, 1.0)])
    with pytest.raises(ValueError, match="no width"):
        DOUBLET.lit_scene([0.0], 0.0, pupils=[(1.0, 1.0)])
    deep = DOUBLET.lit_scene([0.0, 10.0], 20.0, depths=[20.0, 21.0])
    assert [o.depth_3d for o in deep.objs if str(getattr(o, "name", "")).startswith("field_")] == [20.0, 21.0]
    assert getattr(scene.objs[-2], "depth_3d", None) is None                    # none given, none set
    with pytest.raises(ValueError, match="one depth per field"):
        DOUBLET.lit_scene([0.0], 20.0, depths=[1.0, 2.0])
    with pytest.raises(ValueError, match="positive number"):
        DOUBLET.lit_scene([0.0], 20.0, depths=[0.0])


def test_per_face_each_face_reaches_its_own_aperture_and_stops_rays_outside_it():
    from dataclasses import replace
    narrow = replace(LensSection.from_rows(ROWS, [10.0, 11.0, 11.5, 6.0], stop=None), per_face=True)
    made = narrow.build(Scene())
    e1, e2 = made["E1"], made["E2"]
    assert (e1.semi_diameter, e1.back_semi_diameter) == (11.0, 11.5)
    assert (e2.semi_diameter, e2.back_semi_diameter) == (11.5, 6.0)
    ray = ((-1.0, 9.0), (1.0, 0.0))                      # meets the last face above its 6 mm
    assert narrow.trace(*ray).blocked
    wide = replace(narrow, per_face=False)              # one rim for the group, 11.5 mm
    assert math.isfinite(wide.trace(*ray).height)


def test_the_face_map_gives_each_object_and_face_its_surface():
    from ray_tracing_shapely.optical_elements.imaging.section import BARREL_NAMES
    got = {(f["object"], f["label"]): (f["surface"], f["kind"]) for f in DOUBLET.face_map()}
    assert got[("E1", "S1")] == (2, "face") and got[("E1", "S2")] == (3, "face")
    assert got[("E2", "S1")] == (3, "face") and got[("E2", "S2")] == (4, "face")     # the cemented face, twice
    assert got[("E1", "RIM")] == (None, "rim") and got[("E2", "RIM")] == (None, "rim")
    assert got[("stop_upper", None)] == got[("stop_lower", None)] == (1, "stop")
    assert got[("image", None)] == (5, "image")
    assert {got[(n, None)] for n in BARREL_NAMES} == {(None, "barrel")}
    assert {n: got[(n, None)] for n in ("mount_2_upper", "mount_4_lower")} == {
        "mount_2_upper": (2, "mount"), "mount_4_lower": (4, "mount")}   # a ring at each rim, none at the stop
    assert ("mount_1_upper", None) not in got


def test_a_traced_doublet_s_paths_name_the_surfaces_they_met():
    from ray_tracing_shapely.analysis.agentic_db import create_database, populate_surface_tables
    from ray_tracing_shapely.core.simulator import Simulator
    from ray_tracing_shapely.optical_elements.imaging.section import BARREL_NAMES
    scene = DOUBLET.lit_scene([0.0], 0.0, ray_density=2.0, pupils=[(-12.0, 12.0)])   # wider than the 10 mm stop
    made = DOUBLET.add_barrel(scene)
    assert set(BARREL_NAMES) <= set(made) and "mount_2_upper" in made and "mount_1_upper" not in made
    scene.min_brightness_exp = 4
    run = Simulator(scene, max_rays=50000, record_surface_hits=True).run_with_result()
    conn = create_database(scene, run.segments)
    counts = populate_surface_tables(conn, scene, run.segments, DOUBLET.face_map())
    q = lambda sql: conn.execute(sql).fetchall()                                        # noqa: E731
    assert counts["surface_map"] == len(DOUBLET.face_map()) and counts["image_paths"] > 0
    assert q("SELECT DISTINCT surfaces FROM image_paths WHERE reflections = 0") == [("2 3 4",)]
    pairs = {p for (p,) in q("SELECT DISTINCT reflected_at FROM image_paths WHERE reflections = 2")}
    assert "4,2" in pairs and all(int(a) > int(b) for a, b in (p.split(",") for p in pairs))
    assert q("SELECT DISTINCT outcome FROM surface_hits WHERE kind = 'stop'") == [("",)]  # stopped there
    assert q("SELECT DISTINCT outcome FROM surface_hits WHERE kind = 'image'") == [("detected",)]  # let through
    # the light a ghost carries beside its own image: both cross faces 2 and 4 once, the ghost reflects
    # there and crosses the cemented face 3 twice more
    r2, r4 = (((n - 1.0) / (n + 1.0)) ** 2 for n in (1.5168, 1.62))
    t3 = 1.0 - ((1.62 - 1.5168) / (1.62 + 1.5168)) ** 2
    want = r2 * r4 * t3 ** 2
    ratios = sorted(g / p for g, p in q("""SELECT g.brightness_total, p.brightness_total FROM image_paths g
        JOIN image_paths p ON p.root_uuid = g.root_uuid AND p.reflections = 0
        WHERE g.reflected_at = '4,2'"""))
    assert ratios and ratios[len(ratios) // 2] == pytest.approx(want, rel=0.01)
