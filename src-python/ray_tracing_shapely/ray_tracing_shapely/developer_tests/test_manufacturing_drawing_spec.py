"""
Python-specific module: test the part drawing's specification and drawing.json (C-DRW-02, -03, -05, -06, -08)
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

What is checked, on a biconvex singlet whose faces are known spheres:
- The spec written and read back is the spec: drawing.json, profile.json and the data files, each named by
  its digest; a file changed after writing is refused; the JSON Schema accepts what is written.
- C-DRW-02: every optical span has a prescription, and only optical spans; a sphere exports as a sphere, a
  parabola as a conic, a fit outside its tolerance is refused; a NURBS net goes to a data file, in mm only.
- C-DRW-03: a tolerance from a set carries its set, source and cell; the designer's needs a reason; a bare
  number is refused.
- C-DRW-05: a material without its manufacturer or grade is refused; the fixed notes are always there.
- C-DRW-06: no drawing without a scale.
- C-DRW-08: the module imports no CAD and not Optiland.
"""

import json
import subprocess
import sys

import numpy as np
import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import generators
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.freeform import BSplineSurface
from ray_tracing_shapely.optical_elements.freeform.export import nurbs_net
from ray_tracing_shapely.optical_elements.lenses import profile_scan as ps
from ray_tracing_shapely.optical_elements.lenses.singlet import SingletLens
from ray_tracing_shapely.optical_elements.manufacturing import drawing_spec as ds
from ray_tracing_shapely.optical_elements.manufacturing.perturb import profile_of, replace_faces
from ray_tracing_shapely.optical_elements.prisms.base_prism import BasePrism
from ray_tracing_shapely.optical_elements.prisms.profile_export import export_profile

R = 60.0
SCALE = mfg.PhysicalScale.from_lengths("aperture", "48 mm", 24.0)        # 2 mm per design unit
PART = ds.PartInfo("biconvex singlet", "RTS-0001", "A")


def _singlet():
    return SingletLens(Scene(), radius_front=R, radius_back=-R, thickness=8.0, semi_diameter=12.0)


def _profile(lens):
    return export_profile(lens, symmetry=generators.offers(lens)[0], physical_params={}, numerical_params={})


def _material():
    return ds.MaterialCallout("PMMA", "Evonik", "Plexiglas 8N")


def _spec(lens=None, **kw):
    lens = lens or _singlet()
    faces = kw.pop("faces", ("S1", "S2"))
    surfaces = kw.pop("surfaces", None) or [
        ds.SurfaceCallout(f, ds.Prescription.from_export(ps.export_surface(lens, f, SCALE)),
                          (ds.Sourced.from_set("molded_standard", "radius"),), clear_aperture_mm=44.0)
        for f in faces]
    args = dict(part=PART, profile=_profile(lens), scale=SCALE, material=_material(), surfaces=surfaces,
                tolerances=(ds.Sourced.from_set("molded_standard", "thickness"),
                            ds.Sourced.from_set("molded_standard", "diameter")))
    args.update(kw)
    return ds.PartDrawingSpec(**args)


def test_written_and_read_back_with_digests(tmp_path):
    spec = _spec(datums=({"letter": "A", "span": "RIM", "what": "edge cylinder"},))
    path = spec.write(tmp_path)
    d = ds.read_drawing(path)
    assert d == json.loads(json.dumps(spec.to_dict()))
    assert d["units"] == "mm" and d["standard"] == "ISO" and d["geometry"]["scale"]["mm_per_unit"] == 2.0
    assert d["geometry"]["generator"]["kind"] == "revolve" and d["geometry"]["body"] == "solid"
    assert json.loads((tmp_path / "profile.json").read_text()) == spec.profile
    by = {s["label"]: s for s in d["surfaces"]}
    assert by["S1"]["prescription"]["kind"] == "sphere" and by["S1"]["mechanism"] == "refract"
    assert abs(by["S1"]["prescription"]["radius_mm"]) == pytest.approx(2 * R, rel=1e-9)
    # a file changed after writing is refused
    prof = tmp_path / "profile.json"
    prof.write_text(prof.read_text().replace('"S2"', '"S2x"'))
    with pytest.raises(ds.DrawingError, match="changed since"):
        ds.read_drawing(path)


def test_the_json_schema_accepts_what_is_written(tmp_path):
    jsonschema = pytest.importorskip("jsonschema")
    tols = (ds.Sourced.from_set("molded_standard", "thickness"), ds.Sourced.from_set("molded_standard", "surface_quality"),
            ds.Sourced.from_set("plastic_commercial", "radius", end="loose"))
    d = json.loads(_spec(tolerances=tols).write(tmp_path).read_text())
    jsonschema.validate(d, ds.DRAWING_SCHEMA)
    assert [t["kind"] for t in d["tolerances"]] == ["plus_minus", "grade", "plus_minus"]
    bad = json.loads(json.dumps(d))
    bad["tolerances"][0] = {"name": "thickness", "kind": "plus_minus", "low": 0, "high": 20, "unit": "µm",
                            "origin": "designer", "reason": " "}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, ds.DRAWING_SCHEMA)


def test_c_drw_02_every_optical_face_and_only_those():
    with pytest.raises(ds.DrawingError, match="no prescription: S2"):
        _spec(faces=("S1",))
    rim = ds.SurfaceCallout("RIM", ds.Prescription.plane())
    lens = _singlet()
    surfaces = [ds.SurfaceCallout(f, ds.Prescription.sphere(120.0)) for f in ("S1", "S2")] + [rim]
    with pytest.raises(ds.DrawingError, match="not an optical span of the profile: RIM"):
        _spec(lens, surfaces=surfaces)
    with pytest.raises(ds.DrawingError, match="called out twice"):
        _spec(lens, surfaces=[ds.SurfaceCallout(f, ds.Prescription.sphere(120.0)) for f in ("S1", "S1", "S2")])
    with pytest.raises(ds.DrawingError, match="datum B: no span"):
        _spec(lens, datums=({"letter": "B", "span": "FLANGE"},))


@pytest.mark.validation
def test_c_drw_02_the_simplest_kind_and_a_fit_outside_refused():
    prof = profile_of(_singlet())
    z = 12.0 ** 2 / (2 * R)
    replace_faces(prof, {0: ((z, 12.0), (z, -12.0), {"type": "conic", "vertex": [0.0, 0.0], "axis": [1.0, 0.0],
                                                     "radius": R, "conic": -1.0})})
    parabola = BasePrism.from_profile(Scene(), prof, n=1.5, normal_tol=1e-4, sag_tol=1e-6)
    face = next(lab for lab in ("S1", "S2") if abs(ps.export_surface(parabola, lab, SCALE).conic + 1) < 1e-3)
    e = ps.export_surface(parabola, face, SCALE, terms=0)
    p = ds.Prescription.from_export(e)
    assert p.kind == "conic" and p.data["conic"] == pytest.approx(-1.0, abs=1e-6)
    assert p.residual["sag_max_um"] < 1e-3
    # a sphere forced onto the parabola: accepted by the export, refused by the drawing
    off = ps.export_surface(parabola, face, SCALE, terms=0, conic=0.0, accept=True)
    assert not off.within
    with pytest.raises(ds.DrawingError, match="outside its tolerance"):
        ds.Prescription.from_export(off)
    with pytest.raises(ds.DrawingError, match="not one of"):
        ds.Prescription("spline", {})


def test_c_drw_02_forbes_and_nurbs_prescriptions(tmp_path):
    forbes = {"type": "forbes_q2d", "face": "S1", "units": "mm", "radius": 120.0, "conic": 0.0,
              "norm_radius": 24.0, "coefficients": [[[0, 0], 1e-3]], "vertex": [0, 0, 0], "axis": [0, 0, 1],
              "residual": {"sag_max_um": 0.1}, "tolerance": {"sag_um": 1.0, "slope_urad": 200.0}, "within": True}
    p = ds.Prescription.from_forbes(forbes)
    assert p.kind == "forbes_q2d" and p.data["norm_radius"] == 24.0 and p.residual["tolerance"]["sag_um"] == 1.0
    with pytest.raises(ds.DrawingError, match="outside its tolerance"):
        ds.Prescription.from_forbes(dict(forbes, within=False))
    with pytest.raises(ds.DrawingError, match="in mm"):
        ds.Prescription.from_forbes(dict(forbes, units="design"))
    surface = BSplineSurface.from_function(lambda x, y: 0.01 * (x ** 2 + 2 * y ** 2), ((-12.0, 12.0), (-12.0, 12.0)),
                                           (6, 6), (2, 2))
    with pytest.raises(ds.DrawingError, match="in mm"):
        ds.Prescription.from_nurbs(nurbs_net(surface))
    net = ds.Prescription.from_nurbs(nurbs_net(surface, scale=SCALE))
    assert net.kind == "nurbs" and net.residual is None
    lens = _singlet()
    surfaces = [ds.SurfaceCallout("S1", net), ds.SurfaceCallout("S2", ds.Prescription.sphere(-120.0))]
    path = _spec(lens, surfaces=surfaces).write(tmp_path)
    d = ds.read_drawing(path)
    ref = d["surfaces"][0]["prescription"]["file"]
    stored = json.loads((tmp_path / ref["path"]).read_text())
    assert stored["units"] == "mm" and np.array(stored["weights"]).min() == 1.0
    (tmp_path / ref["path"]).write_text("{}")
    with pytest.raises(ds.DrawingError, match="S1's data file"):
        ds.read_drawing(path)
    with pytest.raises(ds.DrawingError, match="budget"):
        ds.Prescription.table([[0, 0], [1, 0]], [[0, 1], [0, 1]], sag_um=0, slope_urad=100)


def test_c_drw_02_a_free_form_part_its_outline_and_its_nets(tmp_path):
    k = np.array([-1.0] * 4 + [0.0] + [1.0] * 4)
    top = BSplineSurface(k, k, np.full((5, 5), 0.5))
    bottom = BSplineSurface(k, k, np.zeros((5, 5)))
    square = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
    prof = ds.freeform_profile(square)
    assert prof["symmetry"]["kind"] == "freeform" and [s["short_label"] for s in ds.optical_spans(prof)] == \
        ["TOP", "BOTTOM"]
    nets = [ds.SurfaceCallout(f, ds.Prescription.from_nurbs(nurbs_net(s, scale=SCALE)))
            for f, s in (("TOP", top), ("BOTTOM", bottom))]
    path = ds.PartDrawingSpec(PART, prof, SCALE, _material(), nets).write(tmp_path / "plate")
    d = ds.read_drawing(path)
    assert d["geometry"]["generator"]["outline"] == [list(q) for q in square]
    assert (path.parent / "face_TOP.json").exists()
    with pytest.raises(ds.DrawingError, match="free-form face TOP: prescription 'plane'"):
        ds.PartDrawingSpec(PART, prof, SCALE, _material(), [ds.SurfaceCallout("TOP", ds.Prescription.plane()), nets[1]])
    with pytest.raises(ds.DrawingError, match="three or more"):
        ds.freeform_profile(square[:2])


def test_c_drw_03_every_tolerance_names_its_source():
    with pytest.raises(ds.DrawingError, match="is a span"):
        ds.Sourced.from_set("plastic_commercial", "radius")        # ±2–3 %: one end goes on the drawing
    loose, tight = (ds.Sourced.from_set("plastic_commercial", "radius", end=e) for e in ("loose", "tight"))
    assert (loose.kind, loose.high, tight.high) == ("plus_minus", 3.0, 2.0)
    d = loose.as_dict()
    assert d["origin"] == "set" and d["set"] == "plastic_commercial" and d["cell"] == "±2–3" and d["end"] == "loose"
    assert "Table 2.3" in d["source"] and "loose end" in loose.describe()
    form = ds.Sourced.from_set("molded_standard", "surface_form", end="tight")
    assert (form.kind, form.high) == ("limit", 1.0)
    grade = ds.Sourced.from_set("molded_standard", "surface_quality")
    assert grade.kind == "grade" and grade.as_dict()["value"] == grade.cell
    with pytest.raises(ds.DrawingError, match="has no 'flatness'"):
        ds.Sourced.from_set("molded_standard", "flatness")
    with pytest.raises(ds.DrawingError, match="needs a reason"):
        ds.Sourced.designer("thickness", "plus_minus", 0, 10, "µm", "  ")
    ok = ds.Sourced.designer("thickness", "plus_minus", 0, 10, "µm", "the moulder's quote, 2026-12")
    assert ok.as_dict()["reason"].startswith("the moulder")
    with pytest.raises(ds.DrawingError, match="bare value 0.02"):
        _spec(tolerances=(0.02,))
    with pytest.raises(ds.DrawingError, match="no source"):
        _spec(tolerances=({"name": "x", "kind": "limit", "low": 0, "high": 1, "unit": "mm"},))
    d = _spec().to_dict()
    d["surfaces"][0]["tolerances"][0].pop("cell")
    with pytest.raises(ds.DrawingError, match="cell is missing"):
        ds.validate_drawing(d)


def test_c_drw_05_the_material_callout_is_complete():
    with pytest.raises(ds.DrawingError, match="grade"):
        ds.MaterialCallout("PMMA", "Evonik", "")
    with pytest.raises(ds.DrawingError, match="manufacturer and grade"):
        ds.MaterialCallout("PC", " ", None)
    m = _material().as_dict()
    assert m["type"] == "PMMA" and m["grade"] == "Plexiglas 8N"
    assert all(n in m["notes"] for n in ds.FIXED_MATERIAL_NOTES)
    d = _spec().to_dict()
    d["material"]["notes"] = []
    with pytest.raises(ds.DrawingError, match="No regrind"):
        ds.validate_drawing(d)


def test_c_drw_06_no_drawing_without_a_scale():
    with pytest.raises(ds.DrawingError, match="physical scale"):
        _spec(scale=None)
    d = _spec().to_dict()
    d["geometry"]["scale"]["mm_per_unit"] = 0
    with pytest.raises(ds.DrawingError, match="C-DRW-06"):
        ds.validate_drawing(d)
    with pytest.raises(ds.DrawingError, match="standard"):
        _spec(standard="DIN")


def test_c_drw_08_no_cad_and_no_optiland_imported():
    code = ("import sys; from ray_tracing_shapely.optical_elements.manufacturing import drawing_spec; "
            "bad = [m for m in sys.modules if m.split('.')[0] in ('FreeCAD', 'OCP', 'ezdxf', 'optiland', 'cadquery')]; "
            "print(bad)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "[]"
