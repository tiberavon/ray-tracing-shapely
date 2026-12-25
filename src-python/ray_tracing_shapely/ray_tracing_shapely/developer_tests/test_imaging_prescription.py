"""
Python-specific module: test imaging prescription -- the lens record, its JSON form and its adapters: functional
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
The lens record (P-LENS-PRESCRIPTION): it round-trips and refuses
===============================================================================
Made-up lenses, no Optiland: every medium form, an asphere, a mirror, a
paraxial surface, a placed lens and a zoom round-trip through JSON (and
through ``json.dumps``, so infinity is written as text); the rows adapter
gives its rows back; a zoom listing's positions; a mirror system; a
decentred listing's planes that only re-point the axis left out; the
wire type parses both forms; and each malformed record is refused by name.
===============================================================================
"""

import json
import math

import pytest

from ray_tracing_shapely.blocks.types import LENS_PRESCRIPTION, BlockTypeError
from ray_tracing_shapely.optical_elements.imaging import ListingPosition, ZoomListing
from ray_tracing_shapely.optical_elements.imaging.decentred import DecentredSurface
from ray_tracing_shapely.optical_elements.imaging.mirrors import MirrorSystem
from ray_tracing_shapely.optical_elements.imaging.prescription import (LensPrescription, Medium, PrescriptionError,
                                                                       PrescriptionPosition, PrescriptionSurface)

GLASS = ("N-BK7", "schott")


def _json(p: LensPrescription) -> LensPrescription:
    return LensPrescription.from_dict(json.loads(json.dumps(p.to_dict())))


def test_every_medium_and_surface_kind_round_trips_through_json():
    media = [Medium(glass="N-BK7", catalogue="schott"), Medium(glass="ZnSe", reference="Made-up"),
             Medium(glass="F2", indices=((0.4861, 1.632), (0.5876, 1.62)), source="made-up"),
             Medium(n=1.6, v=40.0), Medium(n=1.5), Medium(sweatt=1.0e4)]
    surfaces = [PrescriptionSurface(radius=40.0 + 10 * i, thickness=3.0, medium=m) for i, m in enumerate(media)]
    surfaces += [PrescriptionSurface(radius=-60.0, thickness=5.0, conic=-0.8, aspheric=(0.0, 1e-6, -2e-9),
                                     semi_diameter=9.0),
                 PrescriptionSurface(thickness=20.0, focal_length=50.0),
                 PrescriptionSurface(radius=-200.0, thickness=-30.0, mirror=True)]
    p = LensPrescription(surfaces=tuple(surfaces), stop=2, aperture=("image_f_number", 4.0),
                         wavelengths_um=(0.4861, 0.5876, 0.6563), primary_um=0.5876, field_angles_deg=(0.0, 3.0, 5.0),
                         field_weights=(1.0, 2.0, 1.0), vignetting=((0.0, 0.0), (0.0, 0.1), (0.0, 0.2)),
                         wavelength_weights=(1.0, 2.0, 1.0), name="made-up")
    assert _json(p) == p
    assert p.to_dict()["object_distance"] == "inf" and p.to_dict()["format"] == "lens_prescription/1"
    assert [Medium.parse(m.to_dict()) for m in media] == media


def test_rows_give_their_rows_back_and_a_book_s_aspheric_terms_start_at_h4():
    rows = [(50.0, 5.0, GLASS), (-50.0, 2.0, None, -1.0), (30.0, 4.0, GLASS, 0.0, (1e-5, 2e-8)),
            (math.inf, 40.0, None)]
    p = LensPrescription.from_rows(rows, aperture=("epd", 10.0), wavelengths_um=(0.4861, 0.5876, 0.6563),
                                   field_angles_deg=(0.0, 5.0))
    assert p.primary_um == 0.5876 and p.surfaces[2].aspheric == (0.0, 1e-5, 2e-8)
    assert p.rows() == rows and _json(p) == p


def test_a_mirror_keeps_the_medium_before_it():
    p = LensPrescription.from_rows([(math.inf, 5.0, GLASS), (-200.0, -5.0, "mirror"), (math.inf, -80.0, None)],
                                   aperture=("epd", 20.0), wavelengths_um=(0.55,), field_angles_deg=(0.0,))
    assert p.surfaces[1].mirror and p.surfaces[1].medium == Medium(glass="N-BK7", catalogue="schott")
    assert p.rows()[1][2] == "mirror" and _json(p) == p
    with pytest.raises(PrescriptionError, match="mirror"):
        LensPrescription(surfaces=(PrescriptionSurface(radius=-100.0, thickness=-50.0, mirror=True, medium=Medium(n=1.5)),),
                         stop=1, aperture=("epd", 10.0), wavelengths_um=(0.55,), primary_um=0.55,
                         field_angles_deg=(0.0,))


def test_a_zoom_listing_keeps_its_positions_and_at_picks_one():
    z = ZoomListing(radii=(80.0, 20.0, 30.0, -60.0), thicknesses=(2.0, 30.0, 4.0, 40.0), indices=(1.6, 1.0, 1.5, 1.0),
                    stop=3, abbe=(40.0, 0.0, 0.0, 0.0), conics={1: -1.0}, aspherics={1: (1e-6,)},
                    clear=(12.0, 9.0, 8.0, 8.0), positions=(ListingPosition({2: 30.0}), ListingPosition({2: 10.0, 4: 55.0}),
                                                            ListingPosition({0: 500.0, 2: 10.0})))
    p = LensPrescription.from_listing(z, field_angles_deg=(0.0, 1.0))
    assert len(p.positions) == 3 and _json(p) == p
    assert p.aperture == ("stop_diameter", 16.0)
    assert p.surfaces[0].medium == Medium(n=1.6, v=40.0) and p.surfaces[2].medium == Medium(n=1.5)
    assert p.surfaces[0].aspheric == (0.0, 1e-6) and p.surfaces[0].conic == -1.0
    one = p.at(1)
    assert [s.thickness for s in one.surfaces] == [2.0, 10.0, 4.0, 55.0] and not one.positions
    near = p.at(2)
    assert near.object_distance == 500.0 and near.field_heights == (0.0, 1.0) and not near.field_angles_deg
    with pytest.raises(PrescriptionError, match="positions 0..2"):
        p.at(3)


def test_a_mirror_system_and_a_decentred_listing():
    m = MirrorSystem(radii=(-400.0, -150.0), thicknesses=(-150.0,), conics=(-1.0, -3.0), stop=0, image_distance=250.0,
                     a4=(0.0, 1e-9))
    p = LensPrescription.from_mirror_system(m, epd=80.0, field_angles_deg=(0.0, 0.2))
    assert [s.mirror for s in p.surfaces] == [True, True] and p.stop == 1
    assert p.surfaces[1].aspheric == (0.0, 1e-9) and p.surfaces[1].thickness == 250.0 and _json(p) == p
    S = DecentredSurface
    listing = [S(0.0, 10.0, mirror=True, alpha=45.0), S(0.0, 5.0), S(1 / 50.0, 5.0, dy=-2.0),
               S(-1 / 50.0, 6.0, index=1.5), S(0.0, 40.0)]
    d = LensPrescription.from_decentred(listing, epd=10.0, stop=3)
    assert d.placed and len(d.surfaces) == 3 and d.image is not None      # the plane at 2 re-points nothing: dropped
    assert d.stop == 2 and d.surfaces[2].medium is None and d.surfaces[1].medium == Medium(n=1.5)
    assert abs(d.surfaces[0].placement[3]) == pytest.approx(45.0) and _json(d) == d       # Optiland's fixed axes, degrees
    assert len(LensPrescription.from_decentred(listing, epd=10.0, stop=3, keep_dummies=True).surfaces) == 4


def test_the_wire_type_takes_the_record_or_its_json():
    p = LensPrescription.from_rows([(50.0, 5.0, GLASS), (-50.0, 45.0, None)], aperture=("epd", 10.0),
                                   wavelengths_um=(0.5876,), field_heights=(0.0, 2.0), object_distance=300.0)
    assert LENS_PRESCRIPTION.parse(p) is p and LENS_PRESCRIPTION.parse(LENS_PRESCRIPTION.format(p)) == p
    with pytest.raises(BlockTypeError):
        LENS_PRESCRIPTION.parse({"format": "lens_prescription/1"})
    with pytest.raises(BlockTypeError):
        LENS_PRESCRIPTION.parse([1, 2])


@pytest.mark.parametrize("kwargs, match", [
    (dict(surfaces=()), "at least one surface"),
    (dict(stop=3), "outside 1..2"),
    (dict(aperture=("f_number", 4.0)), "aperture"),
    (dict(aperture=("epd", 0.0)), "aperture"),
    (dict(primary_um=0.6), "primary wavelength"),
    (dict(field_angles_deg=(), field_heights=(1.0,)), "infinity takes field_angles_deg"),
    (dict(object_distance=100.0), "finite distance takes field_heights"),
    (dict(field_weights=(1.0,)), "one per field"),
    (dict(wavelength_weights=(1.0, 1.0)), "one per wavelength"),
    (dict(positions=(PrescriptionPosition(((5, 1.0),)),)), "outside 0..2"),
])
def test_a_malformed_record_is_refused_by_name(kwargs, match):
    base = dict(surfaces=(PrescriptionSurface(radius=50.0, thickness=5.0, medium=Medium(n=1.5)),
                          PrescriptionSurface(radius=-50.0, thickness=45.0)),
                stop=1, aperture=("epd", 10.0), wavelengths_um=(0.55,), primary_um=0.55, field_angles_deg=(0.0, 5.0))
    with pytest.raises(PrescriptionError, match=match):
        LensPrescription(**{**base, **kwargs})


def test_malformed_surfaces_media_and_json_are_refused():
    with pytest.raises(PrescriptionError, match="radius of 0"):
        PrescriptionSurface(radius=0.0)
    with pytest.raises(PrescriptionError, match="paraxial"):
        PrescriptionSurface(radius=50.0, focal_length=20.0)
    with pytest.raises(PrescriptionError, match="one of"):
        Medium(glass="N-BK7")
    with pytest.raises(PrescriptionError, match="catalogue"):
        Medium.parse("N-BK7")
    with pytest.raises(PrescriptionError, match="printed"):
        Medium(glass="F2", indices=((0.5, 1.6),), source="made-up")
    with pytest.raises(PrescriptionError, match="format"):
        LensPrescription.from_dict({"surfaces": []})
    with pytest.raises(PrescriptionError, match="has no"):
        LensPrescription.from_dict({"format": "lens_prescription/1", "solves": []})
    placed = PrescriptionSurface(thickness=5.0, placement=(0.0, 0.0, 0.0, 0.0, 0.0, 0.0))
    with pytest.raises(PrescriptionError, match="placement"):
        LensPrescription(surfaces=(placed, PrescriptionSurface(radius=-50.0, thickness=40.0)), stop=1,
                         aperture=("epd", 10.0), wavelengths_um=(0.55,), primary_um=0.55, field_angles_deg=(0.0,))
    with pytest.raises(PrescriptionError, match="catalogue glass"):
        LensPrescription.from_rows([(50.0, 5.0, Medium(n=1.5)), (-50.0, 45.0, None)], aperture=("epd", 10.0),
                                   wavelengths_um=(0.55,), field_angles_deg=(0.0,)).rows()


def test_the_record_s_seidel_table_is_the_listing_s_table_with_its_signs_set():
    from ray_tracing_shapely.optical_elements.imaging.seidel_tables import seidel_table, seidel_table_of
    p = LensPrescription(surfaces=(PrescriptionSurface(radius=60.0, thickness=4.0, medium=Medium(n=1.6, v=50.0),
                                                       conic=-0.5, aspheric=(1e-4, 2e-6)),
                                   PrescriptionSurface(radius=-80.0, thickness=30.0),
                                   PrescriptionSurface(radius=-200.0, thickness=-50.0, mirror=True)),
                         stop=1, aperture=("epd", 10.0), wavelengths_um=(0.5876,), primary_um=0.5876, field_angles_deg=(0.0, 2.0, -3.0))
    got = seidel_table_of(p)
    want = seidel_table([1 / 60.0 + 2e-4, -1 / 80.0, -1 / 200.0], [4.0, 30.0], [1.0, 1.6, 1.0, -1.0], 0, field=-3.0,
                        epd=10.0, conics=[-0.5, 0.0, 0.0], aspherics=[(2e-6,), (), ()])
    assert got.sums == want.sums
    assert seidel_table_of(p, field_index=1).sums == seidel_table([1 / 60.0 + 2e-4, -1 / 80.0, -1 / 200.0], [4.0, 30.0],
                                                                  [1.0, 1.6, 1.0, -1.0], 0, field=2.0, epd=10.0,
                                                                  conics=[-0.5, 0.0, 0.0],
                                                                  aspherics=[(2e-6,), (), ()]).sums
    with pytest.raises(ValueError, match="fields 0..2"):
        seidel_table_of(p, field_index=3)
    with pytest.raises(ValueError, match="give indices"):
        seidel_table_of(LensPrescription.from_rows([(50.0, 5.0, GLASS), (-50.0, 40.0, None)], aperture=("epd", 10.0),
                                                   wavelengths_um=(0.5876,), field_angles_deg=(0.0, 5.0)))
    with pytest.raises(ValueError, match="entrance-pupil"):
        seidel_table_of(LensPrescription(surfaces=p.surfaces, stop=1, aperture=("image_f_number", 4.0),
                                         wavelengths_um=(0.5876,), primary_um=0.5876, field_angles_deg=(0.0, 2.0)))
