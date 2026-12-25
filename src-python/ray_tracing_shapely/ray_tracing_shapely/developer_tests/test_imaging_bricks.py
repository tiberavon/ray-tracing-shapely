"""
Python-specific module: test imaging bricks -- lens fragments with a stated property, each property checked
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
Bricks: each one's property, on made-up cases
===============================================================================
Every kind of the catalogue made from made-up numbers, its checks holding,
its JSON form made again; each property then checked by a route the brick
does not use (the record's Seidel table, real rays to all orders) and shown
to fail when the rule that gives it is broken.
===============================================================================
"""
from __future__ import annotations

import math
import random

import pytest

from ray_tracing_shapely.optical_elements.imaging.bricks import (
    BRICKS, Beam, Brick, BrickError, brick, brick_catalogue, first_order, fragment_rays, fragment_terms, lens_terms,
)
from ray_tracing_shapely.optical_elements.imaging.prescription import PrescriptionSurface
from ray_tracing_shapely.optical_elements.imaging.seidel_tables import real_meridional, seidel_table_of

CROWN = {"n": 1.6, "v": 58.0}
FLINT = {"n": 1.65, "v": 33.0}
BEAM = {"y": 5.0, "u": -0.1, "ybar": -3.0, "ubar": 0.2, "medium": None}

CASES = {
    "concentric_surface": dict(beam=BEAM, medium=CROWN),
    "aplanatic_surface": dict(beam=BEAM, medium=CROWN),
    "aplanatic_meniscus": dict(beam={"y": 2.0, "u": 0.2, "ybar": 1.0, "ubar": 0.1, "medium": None}, medium=CROWN,
                               thickness=3.0),
    "buried_surface": dict(beam=dict(BEAM, medium=CROWN), medium={"n": 1.6, "v": 40.0}, centre="chief"),
    "field_lens": dict(beam={"y": 0.0, "u": -0.1, "ybar": 8.0, "ubar": 0.05, "medium": None}, medium=CROWN,
                       pupil_distance=100.0),
    "thin_lens": dict(focal_length=100.0, medium=CROWN, shape="zero_coma"),
    "achromat": dict(focal_length=100.0, crown=CROWN, flint=FLINT),
    "flattening_meniscus": dict(radius=-20.0, thickness=15.0, medium=CROWN),
    "telephoto": dict(focal_length=100.0, track=80.0),
    "retrofocus": dict(focal_length=50.0, back_focal_distance=80.0),
    "petzval_group": dict(focal_length=100.0),
    "symmetric_pair": dict(half=[[30.0, 6.0, CROWN], [-80.0, 0.0, None]], stop_space=8.0),
    "cooke_triplet": dict(focal_length=100.0, glasses=[{"n": 1.62, "v": 60.0}, {"n": 1.62, "v": 36.0},
                                                       {"n": 1.62, "v": 60.0}], petzval=-0.3),
    "schmidt_camera": dict(focal_length=200.0, medium={"n": 1.52, "v": 64.0}, plate_thickness=5.0),
    "paraboloid": dict(focal_length=500.0),
    "two_mirror": dict(form="ritchey_chretien", focal_length=2000.0, magnification=4.0, back_focal_distance=150.0),
}


def _zero(b: Brick, name: str) -> float:
    return next(c for c in b.checks if c.quantity == name).value


def _random_beams(seed: int, count: int = 12):
    rng = random.Random(seed)
    for _ in range(count):
        yield Beam(rng.uniform(1.0, 8.0) * rng.choice((-1, 1)), rng.uniform(-0.3, 0.3),
                   rng.uniform(-6.0, 6.0), rng.uniform(-0.3, 0.3)), {"n": rng.uniform(1.45, 1.9),
                                                                     "v": rng.uniform(25.0, 70.0)}


def _axis_crossing(surfaces, beam, slope: float) -> float:
    """Where a real meridional ray through the beam's marginal axis point, at real slope ``slope``, crosses the axis
    after the fragment (a plane dummy 10 mm behind gives its direction), from the first vertex."""
    z0 = -beam.y / beam.u
    curv = [s.curvature for s in surfaces] + [0.0]
    thick = [s.thickness for s in surfaces[:-1]] + [10.0]
    n = [1.0 if beam.medium is None else beam.medium.n] + [1.0 if s.medium is None else s.medium.n for s in surfaces]
    n = n + [n[-1]]
    zs = min(z0, 0.0) - 10.0
    hits = real_meridional(curv, thick, n, (slope * (zs - z0), zs), (slope, 1.0))
    (y1, z1), (y2, z2) = hits[-2], hits[-1]
    return z1 - y1 * (z2 - z1) / (y2 - y1)


def _paraxial_image(surfaces, beam) -> float:
    rays = fragment_rays(surfaces, beam)
    last = rays[-1]
    return sum(s.thickness for s in surfaces[:-1]) - last.y / last.u_prime


# --- the catalogue ------------------------------------------------------------------------------------------------

def test_every_kind_is_made_and_holds_its_checks():
    assert set(CASES) == set(BRICKS)
    assert [k["kind"] for k in brick_catalogue()] == list(BRICKS)
    for kind, args in CASES.items():
        b = brick(kind, **args)
        assert b.holds, (kind, [c.to_dict() for c in b.checks if not c.holds])
        assert b.checks and b.guarantees == BRICKS[kind].guarantees
        again = Brick.from_dict(b.to_dict())
        assert again.to_dict() == b.to_dict(), kind
        assert (b.lens is None) == (kind in ("concentric_surface", "aplanatic_surface", "aplanatic_meniscus",
                                             "buried_surface", "field_lens")), kind
    with pytest.raises(BrickError, match="takes"):
        brick("achromat", focal_length=100.0, crown=CROWN, flint=FLINT, colour="d")
    with pytest.raises(BrickError, match="no brick"):
        brick("doublet")
    with pytest.raises(BrickError, match="model glass"):
        brick("thin_lens", focal_length=100.0, medium=("N-BK7", "schott"))


def test_the_block_returns_the_brick_its_lens_and_its_checks():
    from ray_tracing_shapely.blocks import run_block
    from ray_tracing_shapely.blocks.types import LENS_BRICK, BlockTypeError
    out = run_block("brick", {"kind": "achromat", "arguments": CASES["achromat"]})
    assert out["check"]["holds"] and out["lens"]["format"] == "lens_prescription/1"
    assert LENS_BRICK.parse(out["brick"]).to_dict() == out["brick"]
    out = run_block("brick", {"kind": "concentric_surface", "arguments": CASES["concentric_surface"]})
    assert out["lens"] is None and out["brick"]["beam"]["ybar"] == -3.0
    with pytest.raises(BlockTypeError, match="takes"):
        run_block("brick", {"kind": "paraboloid", "arguments": {"focal_length": 100.0, "radius": 3.0}})
    tampered = dict(out["brick"], surfaces=[dict(out["brick"]["surfaces"][0], radius=99.0)])
    with pytest.raises(BlockTypeError, match="other surfaces"):
        LENS_BRICK.parse(tampered)


def test_a_check_fails_when_the_rule_that_gives_it_is_broken():
    b = brick("concentric_surface", **CASES["concentric_surface"])
    s = b.surfaces[0]
    moved = [PrescriptionSurface(radius=s.radius * 1.01, medium=s.medium)]
    tol = next(c for c in b.checks if c.quantity == "S_II").tolerance
    assert abs(sum(t.S_II for t in fragment_terms(moved, b.beam))) > 1e6 * tol


# --- surface rules, in a beam ---------------------------------------------------------------------------------------

def test_a_c_surface_adds_no_coma_astigmatism_distortion_or_lateral_colour():
    for beam, glass in _random_beams(1):
        if abs(beam.ybar) < 0.5 or abs(beam.ubar) < 0.02:
            continue
        b = brick("concentric_surface", beam=beam, medium=glass)
        assert b.holds
        assert abs(b.surfaces[0].radius + beam.ybar / beam.ubar) < 1e-12 * abs(b.surfaces[0].radius)
        assert dict(b.notes)["S_I"] != 0.0                       # its spherical aberration remains
    beam = Beam(2.0, 0.05, -4.0, 0.1)
    b = brick("concentric_surface", beam=beam, medium=CROWN)
    assert b.surfaces[0].radius == pytest.approx(40.0, rel=1e-12)    # the chief ray crosses the axis 40 mm on
    for tilt in (1.0, 3.0):                                       # real rays along that line, however steep: undeviated
        hits = real_meridional([b.surfaces[0].curvature, 0.0], [10.0], [1.0, 1.6, 1.6], (-4.0 * tilt, 0.0),
                               (0.1 * tilt, 1.0))
        (y1, z1), (y2, z2) = hits
        assert abs((y2 - y1) / (z2 - z1) - 0.1 * tilt) < 1e-12


def test_an_a_surface_adds_no_spherical_coma_or_astigmatism_to_all_orders():
    for beam, glass in _random_beams(2):
        if abs(beam.u) < 0.02:
            continue
        b = brick("aplanatic_surface", beam=beam, medium=glass)
        assert b.holds
    beam = Beam(5.0, -0.1, -3.0, 0.2)
    b = brick("aplanatic_surface", beam=beam, medium=CROWN)
    z_par = _paraxial_image(b.surfaces, beam)
    for share in (0.2, 0.6, 1.0, 1.5):                           # real rays at growing apertures meet at one point
        assert abs(_axis_crossing(b.surfaces, beam, beam.u * share) - z_par) < 1e-9 * abs(z_par)


def test_an_aplanatic_meniscus_divides_the_slope_by_n_to_all_orders():
    beam = Beam(2.0, 0.2, 1.0, 0.1)
    b = brick("aplanatic_meniscus", beam=beam, medium=CROWN, thickness=3.0)
    assert b.holds and abs(_zero(b, "marginal_slope_ratio") - 1.0 / 1.6) < 1e-12
    z_par = _paraxial_image(b.surfaces, beam)
    for share in (0.3, 0.7, 1.2):
        assert abs(_axis_crossing(b.surfaces, beam, beam.u * share) - z_par) < 1e-9 * abs(z_par)
    with pytest.raises(BrickError, match="converging or diverging"):
        brick("aplanatic_meniscus", beam=Beam(2.0, 0.0, 1.0, 0.1), medium=CROWN, thickness=3.0)


def test_a_buried_surface_is_invisible_at_d_and_adds_one_colour():
    glass = {"n": 1.6, "v": 58.0}
    for beam, _ in _random_beams(3):
        if min(abs(beam.y), abs(beam.u), abs(beam.ybar), abs(beam.ubar)) < 0.02:
            continue
        beam = Beam(beam.y, beam.u, beam.ybar, beam.ubar, medium=None)
        inside = Beam(beam.y, beam.u, beam.ybar, beam.ubar, glass)          # the light in the first glass
        chief = brick("buried_surface", beam=inside, medium={"n": 1.6, "v": 40.0}, centre="chief")
        marginal = brick("buried_surface", beam=inside, medium={"n": 1.6, "v": 40.0}, centre="marginal")
        assert chief.holds and marginal.holds
        assert dict(chief.notes)["C_L"] != 0.0 and dict(marginal.notes)["C_T"] != 0.0
    with pytest.raises(BrickError, match="one index"):
        brick("buried_surface", beam=dict(BEAM, medium=glass), medium={"n": 1.61, "v": 40.0}, centre="chief")
    either = brick("buried_surface", beam=dict(BEAM, medium=glass), medium={"n": 1.6, "v": 40.0}, radius=25.0)
    assert either.holds and set(dict(either.notes)) == {"C_L", "C_T"}


def test_a_field_lens_at_an_image_moves_the_pupil_alone():
    beam = {"y": 0.0, "u": -0.1, "ybar": 8.0, "ubar": 0.05, "medium": None}
    for zp in (100.0, -60.0, "inf"):
        b = brick("field_lens", beam=beam, medium=CROWN, pupil_distance=zp)
        assert b.holds, zp
    assert abs(_zero(brick("field_lens", beam=beam, medium=CROWN), "chief_slope_after")) < 1e-15
    with pytest.raises(BrickError, match="sits at an image"):
        brick("field_lens", beam=dict(beam, y=0.5), medium=CROWN)


# --- elements standing alone, first-order groups ---------------------------------------------------------------------

def test_thin_lens_shapes_and_the_record_route():
    for n, y_c in ((1.5, 1.0), (1.8, 1.0), (1.6, -0.5), (1.6, 2.0)):
        glass = {"n": n, "v": 50.0}
        coma = brick("thin_lens", focal_length=80.0, medium=glass, shape="zero_coma", conjugate=y_c)
        least = brick("thin_lens", focal_length=80.0, medium=glass, shape="min_spherical", conjugate=y_c)
        assert coma.holds and least.holds
        x = dict(least.notes)["shape_factor"]
        s_i = [sum(t.S_I for t in fragment_terms(brick("thin_lens", focal_length=80.0, medium=glass, shape=xx,
                                                       conjugate=y_c).surfaces, least.beam)) for xx in (x - 0.3, x,
                                                                                                         x + 0.3)]
        assert s_i[1] < s_i[0] and s_i[1] < s_i[2]
    b = brick("thin_lens", focal_length=80.0, medium=CROWN, shape="zero_coma")
    table = seidel_table_of(b.lens)                               # the record's route: mirrors.trace, the stop at it
    assert abs(table.sums.S_II) < 1e-9 * abs(table.sums.S_I)
    assert brick("thin_lens", focal_length=80.0, medium=CROWN, shape="zero_coma", conjugate=2.0).lens is None


def test_the_achromat_has_no_axial_colour_or_coma_by_the_record_route():
    for crown, flint in ((CROWN, FLINT), ({"n": 1.5, "v": 64.0}, {"n": 1.72, "v": 29.0})):
        b = brick("achromat", focal_length=150.0, crown=crown, flint=flint)
        assert b.holds
        sums = lens_terms(b.lens)
        scale = max(abs(v) for t in sums for v in t.as_tuple())
        assert abs(sum(t.C_L for t in sums)) < 1e-9 * scale and abs(sum(t.S_II for t in sums)) < 1e-9 * scale
        assert abs(first_order(list(b.lens.surfaces))["focal_length"] - 150.0) < 1e-9
    with pytest.raises(BrickError, match="Abbe"):
        brick("achromat", focal_length=100.0, crown={"n": 1.5}, flint=FLINT)


def test_the_flattening_meniscus_has_no_petzval_sum():
    for r, d, n in ((-20.0, 15.0, 1.6), (35.0, 8.0, 1.8)):
        b = brick("flattening_meniscus", radius=r, thickness=d, medium={"n": n, "v": 50.0})
        assert b.holds
        assert abs(first_order(list(b.lens.surfaces))["petzval"]) < 1e-15
        assert first_order(list(b.lens.surfaces))["focal_length"] > 0.0


def test_first_order_groups_meet_their_numbers():
    tele = brick("telephoto", focal_length=200.0, track=160.0)
    retro = brick("retrofocus", focal_length=35.0, back_focal_distance=50.0)
    petz = brick("petzval_group", focal_length=100.0)
    assert tele.holds and retro.holds and petz.holds
    assert sum(s.thickness for s in tele.lens.surfaces) == pytest.approx(160.0, rel=1e-12)
    assert retro.lens.surfaces[-1].thickness == pytest.approx(50.0, rel=1e-12)
    assert dict(petz.notes)["separation"] == 100.0
    with pytest.raises(BrickError, match="3f/4"):
        brick("telephoto", focal_length=200.0, track=120.0)


# --- whole systems ------------------------------------------------------------------------------------------------------

def test_a_symmetric_pair_cancels_coma_distortion_and_lateral_colour_at_unit_magnification_only():
    halves = ([[30.0, 6.0, CROWN], [-80.0, 0.0, None]],
              [[25.0, 5.0, {"n": 1.7, "v": 48.0}], [-40.0, 2.0, FLINT], [-120.0, 0.0, None]])
    for half in halves:
        b = brick("symmetric_pair", half=half, stop_space=6.0)
        assert b.holds
        assert b.lens.object_distance == pytest.approx(b.lens.surfaces[-1].thickness, rel=1e-12)
    from dataclasses import replace
    far = replace(b.lens, object_distance=2.0 * b.lens.object_distance)        # off 1:1 the symmetry no longer cancels
    terms = lens_terms(far)
    scale = max(abs(v) for t in terms for v in t.as_tuple())
    assert abs(sum(t.S_II for t in terms)) > 1e-4 * scale


def test_the_cooke_triplet_meets_its_petzval_sum_with_no_colour_coma_astigmatism_or_distortion():
    for p in (-0.25, -0.35):
        b = brick("cooke_triplet", focal_length=75.0, glasses=CASES["cooke_triplet"]["glasses"], petzval=p)
        assert b.holds
        assert b.lens.stop == 3 and b.lens.surfaces[2].thickness == 0.0
        assert first_order(list(b.lens.surfaces))["petzval"] == pytest.approx(p / 75.0, rel=1e-9)


def test_the_schmidt_camera_and_the_paraboloid():
    b = brick("schmidt_camera", **CASES["schmidt_camera"])
    assert b.holds and dict(b.notes)["S_IV"] != 0.0
    from dataclasses import replace
    moved = list(b.lens.surfaces)                                  # the plate and stop off the centre: coma returns
    moved[1] = replace(moved[1], thickness=moved[1].thickness * 0.8)
    terms = lens_terms(replace(b.lens, surfaces=tuple(moved)))
    assert abs(sum(t.S_II for t in terms)) > 1e-3 * max(abs(t.S_I) for t in terms)
    assert brick("paraboloid", focal_length=300.0, f_number=4.0).holds


def test_two_mirror_forms_free_of_spherical_aberration_and_the_rc_of_coma():
    for form in ("cassegrain", "dall_kirkham", "pressman_carmichel", "ritchey_chretien"):
        b = brick("two_mirror", form=form, focal_length=1500.0, magnification=5.0, back_focal_distance=120.0)
        assert b.holds, form
        terms = lens_terms(b.lens)
        if form != "ritchey_chretien":
            assert abs(sum(t.S_II for t in terms)) > 1e-6 * max(abs(t.S_I) for t in terms), form
    with pytest.raises(BrickError, match="one of"):
        brick("two_mirror", form="gregorian", focal_length=1500.0, magnification=5.0, back_focal_distance=120.0)
    assert math.isclose(brick("two_mirror", form="cassegrain", focal_length=1500.0, magnification=5.0,
                              back_focal_distance=120.0).lens.surfaces[0].conic, -1.0)
