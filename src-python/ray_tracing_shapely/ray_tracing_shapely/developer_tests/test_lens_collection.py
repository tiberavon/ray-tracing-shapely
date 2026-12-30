"""
Python-specific module: test lens collection -- a published record converted into a lens record, and refused: functional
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
The formula medium, format 2, and the collection's converter
===============================================================================
No upstream data: the records here are made up, written in os-optics-lens's
schema (a lens component turned so its axis is the global x, a compound of a
stop and a singlet, a model glass named by its n_d and V_d, a catalogue
formula). They check that the converter puts the stop in air before the
glass it touches, starts the aspheric terms at r², takes the printed n_d and
V_d, matches the wavelengths by value, marks a placeholder glass, cites the
record, and refuses by code what it cannot hold; and that the index finds a
design by its numbers, leaves the flagged ones out unless asked, and opens
only for reading.
===============================================================================
"""

import json
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging.collection import (INDEX_TABLES, ConversionRefused, CollectionEntry,
                                                                     build_collection, build_index, convert,
                                                                     describe_index, entry, find, lens_fingerprint,
                                                                     load_collection, load_refusals, normal_patent,
                                                                     open_index, same_lens)
from ray_tracing_shapely.optical_elements.imaging.prescription import (FORMAT, FORMAT_2, LensPrescription, Medium,
                                                                       PrescriptionError, PrescriptionSurface,
                                                                       formula_index)

# Schott N-BK7 and Hikari J-F3, as their catalogues print them.
BK7 = ((1.03961212, 0.231792344, 1.01046945), (0.00600069867, 0.0200179144, 103.560653))
JF3 = ((2.5354736, -0.010429899, -0.0000900763853, 0.0222719327, 0.000443442601, 0.0000740581279,
        -0.00000690525545, 0.000000652621989), (0, 2, 4, -2, -4, -6, -8, -10))
D, F, C, AIR, SCALE = 0.5875618, 0.4861327, 0.6562725, 1.000277, 1.0002772


def test_formula_index_gives_the_catalogue_n_d():
    assert formula_index("sellmeier", *BK7, D) == pytest.approx(1.5168, abs=2e-5)
    assert formula_index("power_series", *JF3, D) == pytest.approx(1.61293, abs=2e-5)
    with pytest.raises(PrescriptionError):
        formula_index("conrady", (1.0,), (1.0,), D)


def test_a_formula_medium_round_trips_and_is_refused_when_malformed():
    m = Medium(glass="N-BK7", formula="sellmeier", coefficients=BK7[0], terms=BK7[1], range_um=(0.3, 2.5),
               source="Schott")
    assert m.kind == "formula" and Medium.parse(json.loads(json.dumps(m.to_dict()))) == m
    assert m.index_at(D) == pytest.approx(1.5168, abs=2e-5)
    with pytest.raises(PrescriptionError):
        Medium(formula="sellmeier", coefficients=(1.0, 2.0), terms=(0.01,))
    with pytest.raises(PrescriptionError):
        Medium(formula="power_series", coefficients=(2.0,), terms=(0.5,))
    with pytest.raises(PrescriptionError):
        Medium(n=1.5, coefficients=(1.0,))
    with pytest.raises(PrescriptionError):
        Medium(n=1.5, formula="sellmeier", coefficients=(1.0,), terms=(0.01,))


def _lens(medium, citation=None):
    return LensPrescription(surfaces=(PrescriptionSurface(50.0, 5.0, medium), PrescriptionSurface(-50.0, 45.0)),
                            stop=1, aperture=("epd", 10.0), wavelengths_um=(D,), primary_um=D,
                            field_angles_deg=(0.0,), citation=citation)


def test_format_2_is_written_only_when_a_record_needs_it():
    plain = _lens(Medium(n=1.5, v=60.0))
    assert plain.to_dict()["format"] == FORMAT and "citation" not in plain.to_dict()
    cited = _lens(Medium(n=1.5, v=60.0), citation="US 1,234,567, example 1")
    formula = _lens(Medium(glass="N-BK7", formula="sellmeier", coefficients=BK7[0], terms=BK7[1]))
    for lens in (cited, formula):
        d = json.loads(json.dumps(lens.to_dict()))
        assert d["format"] == FORMAT_2 and LensPrescription.from_dict(d) == lens
    with pytest.raises(PrescriptionError):
        LensPrescription.from_dict(dict(plain.to_dict(), format="lens_prescription/3"))


# --- made-up upstream records ------------------------------------------------------------------------------------

AXIS_X = [0.5, 0.5, 0.5, 0.5]            # turns the local z onto the global x


def _model_glass(nd, vd):
    """An upstream model glass: absolute, in vacuum, through (n_d, V_d) by a Cauchy curve, as a three-pole
    Sellmeier solved exactly at the d, F and C lines."""
    b = (nd - 1.0) / vd / (1.0 / F ** 2 - 1.0 / C ** 2)
    a = nd - b / D ** 2
    poles = (0.0035, 0.0125, 90.0)
    rows, rhs = [], []
    for w in (D, F, C):
        lv = w * AIR
        rows.append([lv ** 2 / (lv ** 2 - c) for c in poles])
        rhs.append(((a + b / w ** 2) * SCALE) ** 2 - 1.0)
    # Cramer's rule on the 3 x 3 system.
    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    d0 = det(rows)
    bs = [det([[rhs[r] if c == k else rows[r][c] for c in range(3)] for r in range(3)]) / d0 for k in range(3)]
    return {"material_id": f"M-{nd:.4f}-{vd:.2f}", "display_name": f"M-{nd:.4f}-{vd:.2f}",
            "dispersion": {"kind": "SELLMEIER", "b": [str(x) for x in bs], "c_um2": [str(c) for c in poles]},
            "valid_band_nm": {"min_nm": "400", "max_nm": "700"}, "basis": "ND_VD_CAUCHY_SELLMEIER"}


def _record(rid="lens-test0001", *, stop=True, configurations=1, half_field=10.0, conjugate="infinite_to_finite",
            glass=None, field=None):
    glass = glass or _model_glass(1.5168, 64.17)
    surfaces = [{"surface_id": "S1", "vertex_z_mm": "0", "radius_mm": "50", "clear_radius_mm": "6",
                 "traced": "TRANSMITTED", "status": "SPECIFIED"},
                {"surface_id": "S2", "vertex_z_mm": "5", "radius_mm": "-50", "clear_radius_mm": "6",
                 "traced": "TRANSMITTED", "status": "SPECIFIED", "conic": "-1",
                 "aspheric_coefficients": ["1e-6", "-2e-9"]}]
    members = [{"member_id": "L1", "model_id": "LENS-L1", "pose": {"position_mm": [0, 0, 0],
                                                                    "quaternion_wxyz": [1, 0, 0, 0]}}]
    models = [{"model_id": "LENS-L1", "model": {"model_kind": "SURFACE_SEQUENCE", "surfaces": surfaces,
                                                 "media": [glass["material_id"]]}}]
    if stop:
        # The stop touches the first surface: it must stand in the air before it.
        members.insert(0, {"member_id": "STOP", "model_id": "LENS-STOP",
                           "pose": {"position_mm": [0, 0, 0], "quaternion_wxyz": [1, 0, 0, 0]}})
        models.append({"model_id": "LENS-STOP", "model": {"model_kind": "APERTURE_STOP", "opening_radius_mm": "5",
                                                           "edge_radius_mm": "5", "plane_z_mm": "0"}})
    models.insert(0, {"model_id": "LENS", "model": {"model_kind": "COMPOUND", "members": members}})
    project = {"components": [
        {"instance_id": "LENS", "optical_role": "lens", "optical_model_id": "LENS",
         "nominal_pose": {"position_mm": [10.0, 0, 0], "quaternion_wxyz": AXIS_X}},
        {"instance_id": "SRC", "optical_role": "source", "source_model": {"waist_position_mm": 0.0},
         "nominal_pose": {"position_mm": [-90.0, 0, 0], "quaternion_wxyz": AXIS_X}}],
        "observations": [{"observation_id": "image_plane",
                          "pose": {"position_mm": [10.0 + 5.0 + 47.0, 0, 0], "quaternion_wxyz": AXIS_X}}],
        "optical_models": models, "model_materials": [glass]}
    if configurations > 1:
        project["configurations"] = [{}] * configurations
    record = {"record_id": rid, "record_revision": 3, "title": "A made-up singlet",
              "design": {"lens_type": "camera_lens", "conjugate": conjugate, "configuration_count": configurations,
                         "powered_element_count": 1, "aspheric_element_count": 1},
              # The air list in the opposite order to the vacuum one, as some records have it.
              "spectrum": {"sampling_wavelengths_nm": [486.2661, 587.7244, 656.4543],
                           "sampling_wavelengths_air_nm": [656.2725, 587.5618, 486.1327],
                           "primary_wavelength_nm": 587.7244},
              "field": field if field is not None else {"kind": "angular", "half_field_deg": half_field},
              "first_order": {"effective_focal_length_mm": {"value": 48.9}},
              "aperture": {"f_number": {"value": 4.9}},
              "approximations": [{"code": "ND_VD_DISPERSION_MODEL"}, {"code": "ABSOLUTE_INDEX_CONVENTION"}]}
    return record, project


ATTRIBUTION = {"attribution": "Prescription from lens-designs.com (photographic-primes), file US02683396-1.zmx.",
               "redistribution": "The upstream file is distributed under the licence described in its accompanying "
                                 "notice.", "notice_paths": ["LICENSE", "licenses/notice-02.txt",
                                                              "licenses/notice-08.txt"]}
NOTICES = {"notice-02.txt": "lens-designs.com", "notice-08.txt": "Input prescription file credit\n\nPrepared and "
                                                                  "converted by A. Person.\n"}


def test_a_record_converts_with_its_stop_glass_asphere_wavelengths_and_citation():
    e = convert(*_record(), attribution=ATTRIBUTION, notice_texts=NOTICES)
    lens = e.lens
    assert lens.stop == 1 and lens.surfaces[0].radius == math.inf and lens.surfaces[0].medium is None
    assert lens.surfaces[0].thickness == 0.0 and lens.aperture == ("stop_diameter", 10.0)
    s1, s2 = lens.surfaces[1], lens.surfaces[2]
    assert (s1.radius, s1.thickness, s1.medium) == (50.0, 5.0, Medium(n=1.5168, v=64.17))
    assert (s2.radius, s2.thickness, s2.medium, s2.conic) == (-50.0, 47.0, None, -1.0)
    assert s2.aspheric == (0.0, 1e-6, -2e-9)                 # upstream's terms start at r⁴, the record's at r²
    assert lens.wavelengths_um == (F, D, C) and lens.primary_um == D
    assert lens.field_angles_deg == (0.0, 7.0, 10.0) and math.isinf(lens.object_distance)
    assert e.licence == "MIT (site default)" and e.notices == ("notice-02.txt", "notice-08.txt")
    assert e.credit == "A. Person" and e.patents == ("US02683396-1",)
    assert lens.citation == e.citation and "record lens-test0001, revision 3" in e.citation
    assert e.citation.startswith("Prescription from lens-designs.com") and e.citation.endswith("Credit: A. Person.")
    assert any("as upstream's glass name prints them" in n for n in e.notes)
    assert e.stated["efl_mm"] == 48.9 and e.stated["f_number"] == 4.9
    assert CollectionEntry.from_dict(json.loads(json.dumps(e.to_dict()))) == e


def test_a_catalogue_formula_is_kept_and_a_placeholder_glass_marked():
    jf3 = {"material_id": "HIKARI_J-F3", "display_name": "HIKARI J-F3",
           "dispersion": {"kind": "POWER_SERIES", "coefficients": [str(x) for x in JF3[0]], "exponents": list(JF3[1])},
           "valid_band_nm": {"min_nm": "389", "max_nm": "2059"}, "basis": "the Hikari catalogue",
           "index_reference": {"wavelength": "AIR", "index": "RELATIVE_TO_AIR"}}
    m = convert(*_record(glass=jf3)).lens.surfaces[1].medium
    assert m.kind == "formula" and m.glass == "HIKARI J-F3" and m.index_at(D) == pytest.approx(1.61293, abs=2e-5)
    blank = {"material_id": "MODEL_BSC7_ND1P5_VD40P0", "display_name": "BSC7",
             "dispersion": {"kind": "SELLMEIER", "b": ["1"], "c_um2": ["0.01"]},
             "basis": "nd 1.5 vd 40 solved to the vacuum C, d and F lines"}
    e = convert(*_record(glass=blank))
    assert e.lens.surfaces[1].medium == Medium(n=1.5, v=40.0) and e.stated["placeholder_glasses"] == 1


def test_other_sites_model_glasses_are_read_from_their_printed_numbers():
    # A glass whose basis prints n_d and V_d, under a name of another site's form.
    sig = dict(_model_glass(1.85451, 25.15), material_id="SIG-1.85451-25.15", display_name="SIG-1.85451-25.15",
               basis="nd 1.85451 vd 25.15; shape donor OHARA_S-NBH56, affine-corrected")
    assert convert(*_record(glass=sig)).lens.surfaces[1].medium == Medium(n=1.85451, v=25.15)
    # A glass whose numbers only its name prints, in a record that does not say its indices are absolute.
    ll = dict(_model_glass(1.62004, 36.37), material_id="LL-MODEL-1.62004-36.37",
              display_name="LL-MODEL-1.62004-36.37", basis="3-term Sellmeier with fixed poles [0.0035, 0.0125, 90.0]")
    record, project = _record(glass=ll)
    record["approximations"] = []
    assert convert(record, project).lens.surfaces[1].medium == Medium(n=1.62004, v=36.37)


def test_an_image_plane_on_the_last_vertex_moves_to_the_stated_back_focus():
    record, project = _record()
    project["observations"][0]["pose"]["position_mm"][0] = 15.0      # the last vertex
    record["first_order"]["back_focal_length_mm"] = {"value": 46.5}
    e = convert(record, project)
    assert e.lens.surfaces[-1].thickness == pytest.approx(46.5)
    assert any("stated back focus" in n for n in e.notes)


@pytest.mark.parametrize("kw, code", [({"stop": False}, "no_stop"), ({"configurations": 2}, "several_configurations"),
                                      ({"half_field": 95.0}, "field_beyond_90"),
                                      ({"conjugate": "finite_to_infinite"}, "image_at_infinity"),
                                      ({"conjugate": None}, "conjugate_not_stated"),
                                      ({"conjugate": "finite_to_finite"}, "finite_object_angle_field")])
def test_what_the_converter_cannot_hold_is_refused_by_code(kw, code):
    with pytest.raises(ConversionRefused) as exc:
        convert(*_record(**kw))
    assert exc.value.code == code


def test_a_finite_object_takes_its_heights_and_its_distance_from_the_source():
    record, project = _record(conjugate="finite_to_finite",
                              field={"kind": "OBJECT_HEIGHT", "field_points_mm": [0.0, 1.0, 2.0]})
    lens = convert(record, project).lens
    assert lens.field_heights == (0.0, 1.0, 2.0) and lens.object_distance == pytest.approx(100.0)


def test_build_writes_entries_refusals_and_the_manifest(tmp_path):
    root = tmp_path / "corpus"
    for rid, kw in (("lens-a", {}), ("lens-b", {"stop": False})):
        folder = root / "records" / "00" / rid
        folder.mkdir(parents=True)
        record, project = _record(rid, **kw)
        (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")
        (folder / "project.json").write_text(json.dumps(project), encoding="utf-8")
    (root / "licenses").mkdir()
    (root / "licenses" / "attributions.json").write_text(json.dumps({"lens-a": ATTRIBUTION}), encoding="utf-8")
    for name, text in NOTICES.items():
        (root / "licenses" / name).write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        build_collection(root, tmp_path / "out", version="9.9.9")
    m = build_collection(root, tmp_path / "out", version="9.9.9", allow_other_version=True)
    assert (m["converted"], m["refused"], m["refused_by_code"]) == (1, 1, {"no_stop": 1})
    assert [e.id for e in load_collection(tmp_path / "out")] == ["lens-a"]
    assert load_refusals(tmp_path / "out")[0]["code"] == "no_stop"
    assert (tmp_path / "out" / "licenses" / "notice-08.txt").exists()
    # A record with no attribution entry has unknown terms, and says so.
    e = convert(*_record("lens-c"))
    assert e.licence == "unknown" and e.terms == "no attribution entry"


def _corpus(root, records):
    for rid, kw in records:
        folder = root / "records" / "00" / rid
        folder.mkdir(parents=True)
        record, project = _record(rid, **kw)
        (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")
        (folder / "project.json").write_text(json.dumps(project), encoding="utf-8")
    (root / "licenses").mkdir()
    (root / "licenses" / "attributions.json").write_text(json.dumps(
        {rid: ATTRIBUTION for rid, _ in records}), encoding="utf-8")
    for name, text in NOTICES.items():
        (root / "licenses" / name).write_text(text, encoding="utf-8")


def test_the_index_finds_a_design_by_its_numbers_and_only_reads(tmp_path):
    import sqlite3
    _corpus(tmp_path / "corpus", [("lens-a", {}), ("lens-b", {}), ("lens-c", {"half_field": 20.0}),
                                  ("lens-x", {"stop": False})])
    out = tmp_path / "out"
    build_collection(tmp_path / "corpus", out, version="9.9.9", allow_other_version=True)
    # As the bridge's check leaves them: a and c within 1 %, b off by 3 %.
    lines = []
    for e in load_collection(out):
        rel = 0.03 if e.id == "lens-b" else 1e-4
        lines.append(json.dumps(e.with_checks({"opened": True, "efl_mm": 48.9 * (1 + rel), "efl_rel_diff": rel,
                                               "within_1pct": rel <= 0.01}).to_dict()))
    (out / "designs.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    build_index(out)
    assert set(describe_index()) == set(INDEX_TABLES) == {"designs", "glasses", "notes", "refused"}
    # The three are one singlet (lens-c differs only in its field): found once, unless every variant is asked.
    assert [r["id"] for r in find(focal_length_mm=(45, 55), f_number_max=5.0, elements_max=6, path=out)] == \
        ["lens-a"]
    assert [r["id"] for r in find(every_variant=True, path=out)] == ["lens-a", "lens-c"]
    assert [r["id"] for r in find(half_field_min_deg=15.0, path=out)] == ["lens-c"]
    assert find(f_number_max=4.0, path=out) == [] and find(title="singlet", path=out, limit=1)[0]["id"] == "lens-a"
    flagged = find(include_flagged=True, every_variant=True, path=out)
    assert [r["id"] for r in flagged] == ["lens-a", "lens-b", "lens-c"]
    b = next(r for r in flagged if r["id"] == "lens-b")
    assert (b["within_1pct"], b["in_default_search"], b["elements"], b["licence"]) == (0, 0, 1, "MIT (site default)")
    assert b["citation"].endswith("Credit: A. Person.") and b["patents"] == "US02683396-1"
    assert entry("lens-c", out).stated["half_field_deg"] == 20.0
    with pytest.raises(KeyError, match="refused .no_stop"):
        entry("lens-x", out)
    conn = open_index(out)
    try:
        assert conn.execute("SELECT glass, n_d, v_d, medium_kind FROM glasses WHERE id = 'lens-a'").fetchall() == \
            [(None, 1.5168, 64.17, "model")]
        assert conn.execute("SELECT code FROM refused").fetchall() == [("no_stop",)]
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM designs")
    finally:
        conn.close()


def test_the_same_lens_published_twice_is_found_once(tmp_path):
    import dataclasses
    a = convert(*_record("lens-a"), attribution=ATTRIBUTION, notice_texts=NOTICES)
    checks = {"opened": True, "efl_mm": 48.9, "efl_rel_diff": 1e-4, "within_1pct": True}

    def variant(rid, scale=1.0, bend=1.0, patents=a.patents):
        lens = dataclasses.replace(a.lens, surfaces=tuple(
            dataclasses.replace(sf, radius=sf.radius * scale * (bend if k == 1 else 1.0),
                                thickness=sf.thickness * scale) for k, sf in enumerate(a.lens.surfaces)))
        return dataclasses.replace(a, id=rid, lens=lens, patents=patents,
                                   stated={**a.stated, "efl_mm": a.stated["efl_mm"] * scale}).with_checks(checks)
    entries = [a.with_checks(checks), variant("lens-b", patents=("US 2683396 A",)), variant("lens-c", scale=2.0),
               variant("lens-d", bend=1.3)]
    assert normal_patent("US002683396") == normal_patent("US 2683396 A") == "US2683396"
    assert normal_patent("US 2025/0258361") == normal_patent("US20250258361A1") == "US20250258361"
    assert normal_patent("JP2004-101880") == "JP2004101880" and normal_patent("US02683396-1") == "US2683396"
    prints = {e.id: lens_fingerprint(e) for e in entries}
    assert same_lens(prints["lens-a"], prints["lens-b"]) and same_lens(prints["lens-a"], prints["lens-c"])
    assert not same_lens(prints["lens-a"], prints["lens-d"])       # the patent's other example
    out = tmp_path / "out"
    out.mkdir()
    (out / "designs.jsonl").write_text("".join(json.dumps(e.to_dict()) + "\n" for e in entries), encoding="utf-8")
    (out / "refused.jsonl").write_text("", encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps({"source": "os-optics-lens", "version": "9.9.9"}), encoding="utf-8")
    build_index(out)
    found = find(path=out)
    assert sorted(r["id"] for r in found) == ["lens-a", "lens-d"]
    assert {r["id"]: (r["group_id"], r["group_size"]) for r in find(every_variant=True, path=out)} == {
        "lens-a": ("lens-a", 3), "lens-b": ("lens-a", 3), "lens-c": ("lens-a", 3), "lens-d": ("lens-d", 1)}
    # The filter first, then each lens once: the scaled copy alone falls in 90-100 mm, and is found.
    assert [r["id"] for r in find(focal_length_mm=(90, 100), path=out)] == ["lens-c"]
