"""
Python-specific module: test a part read back from its drawing (C-DRW-07)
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
- C-DRW-07: a singlet read back from its drawing is the design (spheres signed by their sag, to round-off) and
  traces as it; a table face is a spline through its points, checked between them, and a coarse table is refused;
  a face across the axis read back from its half table, the table holding a spline's joins; a wrong radius is
  refused; an extruded part's asphere (no vertex on the drawing) is refused.
"""

import numpy as np
import pytest

from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements import generators
from ray_tracing_shapely.optical_elements import manufacturing as mfg
from ray_tracing_shapely.optical_elements.lenses import TIRCollimator
from ray_tracing_shapely.optical_elements.lenses.singlet import SingletLens
from ray_tracing_shapely.optical_elements.manufacturing import drawing_spec as ds
from ray_tracing_shapely.optical_elements.manufacturing.read_back import read_back
from ray_tracing_shapely.optical_elements.prisms.profile_export import export_profile

SCALE = mfg.PhysicalScale.from_lengths("aperture", "48 mm", 24.0)        # 2 mm per design unit
PART = ds.PartInfo("read back", "RTS-0007", "A")


def _biconvex(scene=None):
    return SingletLens(scene or Scene(), radius_front=60.0, radius_back=-90.0, thickness=8.0, semi_diameter=12.0)


def _write(tmp_path, element, surfaces=None, symmetry=None, scale=SCALE):
    sym = symmetry or generators.offers(element)[0]
    prof = export_profile(element, symmetry=sym, physical_params={}, numerical_params={})
    if surfaces is None:
        surfaces = [ds.SurfaceCallout(s["short_label"], ds.Prescription.for_span(element, prof, s["short_label"],
                                                                                 scale))
                    for s in ds.optical_spans(prof)]
    return ds.PartDrawingSpec(PART, prof, scale, ds.MaterialCallout("PMMA", "Evonik", "Plexiglas 8N"),
                              surfaces).write(tmp_path)


@pytest.mark.validation
def test_c_drw_07_a_singlet_read_back_is_the_design_and_traces_as_it(tmp_path):
    from ray_tracing_shapely.analysis.misalignment import pattern_sweep
    from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
    path = _write(tmp_path, _biconvex())
    rb = read_back(path, _biconvex())
    assert rb.ok and {f["label"] for f in rb.faces} == {"S1", "S2"}
    assert all(f["max_distance_um"] < 1e-6 and f["max_angle_urad"] < 1e-3 for f in rb.faces)

    def scene(which):
        s = Scene()
        s.add_object(_biconvex(s) if which == "design" else read_back(path, _biconvex(), s).glass)
        s.add_object(Beam(s, {"p1": {"x": -5.0, "y": -10.0}, "p2": {"x": -5.0, "y": 10.0}, "emisAngle": 0.0}))
        s.ray_density = 1.0
        return s

    sw = pattern_sweep(scene, ["design", "read back"], [[100.0, 20.0], [100.0, -20.0]], bins=8, seeds=(1, 2),
                       copy_scene=False)
    assert sw.rows[1].power == pytest.approx(sw.rows[0].power, rel=1e-9)
    assert sw.shape_difference(1)["max"] < 1e-6


def test_c_drw_07_a_table_is_read_between_its_points(tmp_path):
    tir = TIRCollimator(Scene())
    scale = mfg.PhysicalScale.from_lengths("l", "25.9 mm", 25.9)
    rb = read_back(_write(tmp_path / "fine", tir, scale=scale), TIRCollimator(Scene()))
    table = next(f for f in rb.faces if f["kind"] == "table")
    assert rb.ok and table["max_distance_um"] < table["sag_budget_um"]
    prof = export_profile(tir, symmetry=generators.offers(tir)[0], physical_params={}, numerical_params={})
    span = next(s for s in prof["spans"] if s["short_label"] == table["label"])
    P, N = ds._span_samples(prof, span, 5)                              # 5 points along the spline, not at its joins
    k = scale.mm_per_unit
    sparse = ds.Prescription.table(ds.section_frame(P, prof, k), ds.section_frame(N, prof, 1.0, vector=True),
                                   sag_um=0.01, slope_urad=10.0)              # it misses by about 0.06 µm
    sparse = ds.Prescription("table", dict(sparse.data, frame="axial_radial"), None, "designer")
    coarse = [ds.SurfaceCallout(s["short_label"], sparse if s["short_label"] == table["label"]
                                else ds.Prescription.for_span(tir, prof, s["short_label"], scale))
              for s in ds.optical_spans(prof)]
    with pytest.raises(ds.DrawingError, match=f"C-DRW-07.*{table['label']} misses by"):
        read_back(_write(tmp_path / "coarse", tir, coarse, scale=scale), TIRCollimator(Scene()))



def test_c_drw_07_a_table_across_the_axis_and_a_splines_joins(tmp_path):
    """An RR lens: each SMS face one span across the axis, read back from its half table mirrored; the table holds
    the chain's joins, where its curvature jumps, so the face reads back to round-off in slope too."""
    from ray_tracing_shapely.optical_elements.generators import Revolve, declare
    from ray_tracing_shapely.optical_elements.manufacturing.perturb import profile_of
    from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

    def rr():
        lens = RRLens(Scene(), (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0), seed_n_angle_deg=303.3,
                      seed_x_angle_deg=42.7, n=1.491, name="rr")
        declare(lens, Revolve((0.0, 0.0), (0.0, 1.0)))
        return lens

    rb = read_back(_write(tmp_path, rr(), scale=mfg.PhysicalScale.from_lengths("e", "3 mm", 2.0)), rr())
    assert rb.ok and all(f["kind"] == "table" and f["max_angle_urad"] < 1.0 for f in rb.faces)
    design, back = profile_of(rr()), profile_of(rb.glass)
    ends = lambda p: np.array([p["points"][i] for s in p["spans"] for i in (s["index_start"], s["index_end"] - 1)])  # noqa: E731
    assert np.abs(ends(design) - ends(back)).max() < 1e-9               # each span starts and ends where it did


def test_c_drw_07_a_wrong_radius_and_an_unplaced_asphere_are_refused(tmp_path):
    wrong = [ds.SurfaceCallout("S1", ds.Prescription.sphere(118.0)), ds.SurfaceCallout("S2", ds.Prescription.sphere(180.0))]
    with pytest.raises(ds.DrawingError, match="S1 misses by"):
        read_back(_write(tmp_path / "wrong", _biconvex(), wrong), _biconvex())
    lens = _biconvex()
    extrude = dict(next(g for g in generators.offers(lens) if g["kind"] == "extrude"), length=10.0)
    with pytest.raises(ds.DrawingError, match="extruded part has no vertex or axis"):
        read_back(_write(tmp_path / "extruded", lens, symmetry=extrude), _biconvex())
    rb = read_back(_write(tmp_path / "right", _biconvex()), _biconvex())
    assert np.isfinite(rb.faces[0]["max_distance_um"]) and rb.as_dict()["contract"] == "C-DRW-07"
