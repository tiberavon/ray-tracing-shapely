"""
Python-specific module: test the moulding materials and tolerances -- Schaub Tables 4.1, 4.2, 5.5; a designed element and its material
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
Materials, tolerances, molded parts (`manufacturing`, `C-MFG-06`, `C-MFG-08`)
===============================================================================
- Table 4.1 cell by cell, against a second transcription typed by material
  (column by column) where the module's is typed by property (row by row);
  n_d and V_d from the glass code only.
- No proxy: a value the table leaves blank raises, naming the material, the
  constant and its unit; an override with its unit and source is kept and
  marked; an override in another unit is refused.
- Thermal properties: assumed for PMMA and PC, absent elsewhere.
- Cauchy coefficients reproduce n_d and the Abbe number.
- Table 4.2 as printed, with its modes (both radii together among them, and
  no element tilt); Table 5.5's three grades.
- A molded part: an element built at the material's n_d is accepted; one
  built at n = 1.5 is refused for PMMA, naming both indices, unless a reason
  is given, which is kept.
===============================================================================
"""

import math

import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.prisms.equilateral import EquilateralPrism

# Schaub Table 4.1, typed a second time, one material at a time:
# glass code, service temp, dn/dt, vis. trans., haze, water, birefringence, specific gravity, colour.
BOOK = {
    "PMMA": ("491.572", "92", "-85", "92", "1-2", "0.3", "4", "1.18", "Clear"),
    "COP": ("530.558", "130", "-80", "91", "1-2", "<0.01", "1", "1.01", "Clear"),
    "COC": ("530.580", "130", "-101", "91", "1-2", "<0.01", "1", "1.02", "Clear"),
    "PC": ("585.340", "124", "-130", "88", "2", "0.15", "7", "1.25", "Clear"),
    "PS": ("590.308", "82", "-120", "87", "3", "0.2", "10", "1.05", "Clear"),
    "NAS": ("564.334", "80", "-140", "90", "3", "0.15", "5", "1.09", "Clear"),
    "PMP": ("467.520", "", "", "90", "5", "", "", "", "Slight yellow"),
    "O-PET": ("602.270", "", "-130", "86", "", "0.15", "1", "1.22", "Clear"),
    "PEI": ("682.189", "170", "", "50", "", "0.25", "", "1.27", "Yellow"),
    "PES": ("633.230", "160", "", "70", "", "0.22", "", "1.24", "Yellow"),
}
ROWS = ("Glass code", "Service temp. (°C)", "dn/dt (e-6/C)", "Vis. trans. (%)", "Haze (%)",
        "Water absorp. (%)", "Birefringence", "Spec. gravity", "Color")


def test_table_4_1_cell_by_cell():
    assert list(mfg.MATERIALS) == list(BOOK)
    assert tuple(mfg.TABLE_4_1) == ROWS
    for key, cells in BOOK.items():
        m = mfg.MATERIALS[key]
        for row, cell in zip(ROWS, cells):
            assert m.cell(row) == cell, (key, row)


@pytest.mark.validation
def test_the_parsed_values_are_the_cells():
    for key, (code, svc, dndt, trans, haze, water, bire, sg, colour) in BOOK.items():
        m = mfg.MATERIALS[key]
        assert m.glass_code == code
        assert m.n_d == pytest.approx(1 + int(code[:3]) / 1000, abs=1e-12)
        assert m.V_d == pytest.approx(int(code[4:]) / 10, abs=1e-12)
        assert m.service_temp_C == (float(svc) if svc else None)
        assert m.dn_dt_ppm == (float(dndt) if dndt else None)
        assert m.visible_transmission_pct == float(trans)
        assert m.birefringence == (int(bire) if bire else None)
        assert m.specific_gravity == (float(sg) if sg else None)
        assert m.colour == colour
        assert (m.haze_pct.cell if m.haze_pct else "") == haze
        assert (m.water_absorption_pct.cell if m.water_absorption_pct else "") == water
    pmma, cop = mfg.MATERIALS["PMMA"], mfg.MATERIALS["COP"]
    assert (pmma.n_d, pmma.V_d) == (pytest.approx(1.491), pytest.approx(57.2))
    assert (pmma.haze_pct.low, pmma.haze_pct.high) == (1.0, 2.0)
    assert (cop.water_absorption_pct.low, cop.water_absorption_pct.high) == (0.0, 0.01)


def test_glass_codes_are_parsed_or_refused():
    assert mfg.parse_glass_code("585.340") == (pytest.approx(1.585), pytest.approx(34.0))
    for bad in ("1.585", "585340", "58.5340", "abc.def"):
        with pytest.raises(mfg.ManufacturingError, match="not of the form"):
            mfg.parse_glass_code(bad)


def test_materials_are_found_by_key():
    assert mfg.material("pmma") is mfg.MATERIALS["PMMA"]
    assert mfg.material("opet") is mfg.MATERIALS["O-PET"]
    with pytest.raises(mfg.ManufacturingError, match="PMMA, COP"):
        mfg.material("acrylic")
    listed = {row["key"]: row for row in mfg.list_materials()}
    assert listed["PMP"]["not_given"] == ["service_temp", "dn_dt", "water_absorption", "birefringence",
                                         "specific_gravity"]
    assert listed["PMMA"]["not_given"] == [] and listed["PMMA"]["thermal"]


@pytest.mark.validation
def test_a_constant_carries_its_source_and_mark():
    c = mfg.material("PC").constant("dn_dt")
    assert (c.value, c.unit, c.mark) == (-130.0, "ppm/°C", "cited")
    assert c.source == "Schaub, Molded Optics, Table 4.1"
    assert mfg.material("PMMA").constant("n_d").value == pytest.approx(1.491)


def test_no_proxy_for_a_missing_value():
    pmp = mfg.material("PMP")
    with pytest.raises(mfg.ManufacturingError, match=r"PMP: .*gives no dn_dt.*'ppm/°C'"):
        pmp.constant("dn_dt")
    over = pmp.constant("dn_dt", mfg.Override(-100.0, "ppm/°C", "supplier datasheet, grade RT18"))
    assert (over.value, over.mark, over.source) == (-100.0, "override", "supplier datasheet, grade RT18")
    with pytest.raises(mfg.ManufacturingError, match="kept in 'ppm/°C'; the override is in '1/K'"):
        pmp.constant("dn_dt", mfg.Override(-1e-4, "1/K", "datasheet"))
    with pytest.raises(mfg.ManufacturingError, match="needs a source"):
        mfg.Override(-100.0, "ppm/°C", " ")
    with pytest.raises(mfg.ManufacturingError, match="no constant 'refractive_index'"):
        pmp.constant("refractive_index")


def test_thermal_properties_are_assumed_where_given_and_absent_elsewhere():
    alpha = mfg.material("PMMA").constant("thermal_diffusivity")
    assert (alpha.value, alpha.unit, alpha.mark) == (0.11, "mm²/s", "assumed")
    assert "not from Schaub" in alpha.source
    assert mfg.material("PC").constant("eject_temp").value == 130.0
    with pytest.raises(mfg.ManufacturingError, match="NAS: .*no ThermalBlock"):
        mfg.material("NAS").constant("thermal_diffusivity")
    block = mfg.ThermalBlock(0.10, 260.0, 60.0, 90.0, "moulder's process sheet", mark="override")
    nas = mfg.material("NAS").with_thermal(block)
    assert nas.constant("mould_temp").as_dict()["source"] == "moulder's process sheet"
    with pytest.raises(mfg.ManufacturingError, match="above the mould's"):
        mfg.ThermalBlock(0.1, 250.0, 90.0, 80.0, "x")


def test_cauchy_reproduces_n_d_and_the_abbe_number():
    for m in mfg.MATERIALS.values():
        a, b = m.cauchy()
        n = lambda nm: a + b / (nm / 1000.0) ** 2   # noqa: E731
        assert n(587.56) == pytest.approx(m.n_d, abs=1e-12)
        assert (n(587.56) - 1) / (n(486.13) - n(656.27)) == pytest.approx(m.V_d, rel=1e-12)
    a, b = mfg.material("PMMA").cauchy()
    assert (a, b) == (pytest.approx(1.47798, abs=1e-5), pytest.approx(0.004495, abs=1e-6))


def test_molded_glass_index_shift():
    shifted = mfg.as_molded_glass(1.583, 59.4)
    assert shifted["n_d"] == (pytest.approx(1.578), pytest.approx(1.581))
    assert shifted["V_d"] == (pytest.approx(59.1), pytest.approx(59.3))


def test_table_4_2_as_printed_with_its_modes():
    t = mfg.MOLDED_STANDARD
    assert t.source == "Schaub, Molded Optics, Table 4.2"
    cells = {e.name: e.cell for e in t.entries}
    assert cells == {"radius": "±0.5", "focal_length": "±1", "diameter": "±20", "thickness": "±20",
                     "surface_form": "1–4", "surface_irregularity": "0.5–2", "surface_roughness": "20–40",
                     "surface_radial_decenter": "20", "surface_quality": "40/20", "doe_depth": "±0.1"}
    assert t.get("radius").modes == ("each_face_scale", "both_faces_scale")
    assert t.get("surface_radial_decenter").high == 20.0
    assert "632.8 nm" in t.note and "Tighter tolerances achievable" in t.note
    with pytest.raises(mfg.ManufacturingError, match="has no 'element_tilt'"):
        t.get("element_tilt")
    assert mfg.RECOMMENDED_DISTRIBUTIONS == ("end_point", "parabolic")


def test_table_5_5_grades():
    assert mfg.tolerance_set_names()[:4] == ["molded_standard", "molded_glass_commercial", "molded_glass_precision",
                                             "molded_glass_manufacturing_limits"]
    pr = mfg.tolerance_set("molded_glass_precision")
    assert [pr.get(n).cell for n in ("thickness", "decentration", "wedge", "power", "surface_quality")] == \
        ["±0.025", "±0.010", "±3", "3/1", "40-20"]
    assert (pr.get("power").high, pr.get("irregularity").high) == (3.0, 1.0)
    limits = mfg.MOLDED_GLASS["manufacturing_limits"]
    assert limits.get("diameter").high == 0.005 and limits.get("surface_roughness").high == 5.0
    with pytest.raises(mfg.ManufacturingError, match="no tolerance set 'glass'"):
        mfg.tolerance_set("glass")


def _prism(n):
    return EquilateralPrism(Scene(), 10.0, n=n)


def test_a_molded_part_checks_its_index():
    pmma = mfg.material("PMMA")
    part = mfg.MoldedPart(_prism(pmma.n_d), "PMMA")
    assert part.material is pmma and part.warnings == []
    assert part.as_dict()["material"]["glass_code"] == "491.572"
    with pytest.raises(mfg.ManufacturingError, match=r"n = 1\.5000 at the d line; PMMA has n_d = 1\.491"):
        mfg.MoldedPart(_prism(1.5), pmma)
    kept = mfg.MoldedPart(_prism(1.5), pmma, index_reason="the book's example, at n = 1.5")
    assert "kept because: the book's example" in kept.warnings[0]
    with pytest.raises(mfg.ManufacturingError, match="has no refractive index"):
        mfg.MoldedPart(object(), pmma)


def test_a_molded_part_reads_the_cauchy_index_when_colours_are_simulated():
    pc = mfg.material("PC")
    a, b = pc.cauchy()
    prism = _prism(a)
    prism.cauchyB = b
    with pytest.raises(mfg.ManufacturingError):
        mfg.MoldedPart(prism, pc)                      # without colours its index is A, not n_d
    prism.scene.simulate_colors = True
    part = mfg.MoldedPart(prism, pc)
    assert math.isclose(part.index, pc.n_d, abs_tol=1e-12)
