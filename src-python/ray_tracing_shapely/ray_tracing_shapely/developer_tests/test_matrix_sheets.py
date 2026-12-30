"""
Python-specific module: test matrix sheets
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
MATRIX SHEETS -- a layout's 2 x 2 matrices, its pupils, and the sheet that draws them
===============================================================================
The matrices against the layout's own trace and `abcd_matrix`; the pupils
from the chief ray against the stop imaged through each side; the eye's
entrance pupil against the one-surface formula; the cases a general sheet
must not fail on (a pupil at infinity, a stop with no surface in front); the
sheet's SVG; the block, and a picture written by `block_value` as SVG.
Shannon's projector (his printed numbers) is checked in the notebook
45_p10_matrix_sheets, as the stream's book checks are.
===============================================================================
"""

import json
import math
import random
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from ray_tracing_shapely.analysis.matrix_sheet import draw_matrix_sheet
from ray_tracing_shapely.optical_elements.imaging.gaussian_beam import abcd_matrix
from ray_tracing_shapely.optical_elements.imaging.layout import Layout, trace_layout
from ray_tracing_shapely.optical_elements.imaging.matrices import (MatrixError, layout_pupils, layout_steps,
                                                                   pupil_layout, read_matrix, system_matrix,
                                                                   trace_steps)

EYE = Layout((0.043, 0.0), (3.6, 20.0), (1.336, 1.336), stop=2)


def _random_layouts(count, seed):
    rng = random.Random(seed)
    for _ in range(count):
        k = rng.randint(2, 5)
        yield Layout(tuple(rng.uniform(-0.05, 0.05) for _ in range(k)), tuple(rng.uniform(2, 40) for _ in range(k)),
                     tuple(rng.choice([1.0, 1.5, 1.7]) for _ in range(k)),
                     object_distance=rng.choice([math.inf, rng.uniform(50, 300)]),
                     object_index=rng.choice([1.0, 1.33]), stop=rng.randint(1, k))


def test_the_matrices_are_the_layouts_own_trace_and_unimodular():
    """Every step has determinant 1, and a ray through the steps is the y-nu trace, plane by plane."""
    for lay in _random_layouts(100, 1):
        steps = layout_steps(lay)
        assert all(abs(np.linalg.det(s.array) - 1.0) < 1e-12 for s in steps)
        ray = trace_layout(lay, 0.3 if lay.finite else 1.0, 0.02)
        start = 0 if lay.finite else 1
        through = trace_steps(steps, ray.heights[start], ray.slopes[0])
        gaps = [i + 1 for i, s in enumerate(steps) if s.kind == "gap"]
        assert [through[i][0] for i in gaps] == pytest.approx(list(ray.heights[start + 1:]), rel=1e-12, abs=1e-12)
        assert through[-1][1] == pytest.approx(ray.slopes[-1], rel=1e-12, abs=1e-14)


def test_the_steps_between_the_surfaces_are_abcd_matrix():
    """From the first surface to the last, the product is gaussian_beam.abcd_matrix's."""
    lay = Layout.surfaces((1 / 50, -1 / 80, 1 / 120), (6.0, 4.0, 40.0), (1.5, 1.7, 1.0))
    between = layout_steps(lay)[:-1]
    assert system_matrix(between) == pytest.approx(abcd_matrix((1 / 50, -1 / 80, 1 / 120), (6.0, 4.0),
                                                               (1.0, 1.5, 1.7, 1.0)), abs=1e-15)


def test_the_eyes_entrance_pupil():
    """The iris seen through the cornea: 3.048 mm behind it, magnified 1.1311, the product's D = 1/A."""
    p = layout_pupils(EYE, stop_semi=2.0)
    assert p.entrance_distance == pytest.approx(3.047748, abs=1e-6)
    assert p.entrance_radius == pytest.approx(2.0 * 1.131053, abs=1e-5)
    assert p.exit_distance == 0.0 and p.exit_radius == pytest.approx(2.0)          # the stop is the last surface
    walk = pupil_layout(EYE, "entrance")
    assert walk.spaces[-1] == pytest.approx(-p.entrance_distance, abs=1e-12)        # walked backwards: virtual
    M = system_matrix(layout_steps(walk))
    reading = read_matrix(M, n_in=1.336, n_out=1.0)
    assert reading.conjugate and reading.magnification == pytest.approx(1.131053, abs=1e-6)
    assert M[1][1] == pytest.approx(1 / M[0][0]) and reading.determinant == pytest.approx(1.0)
    assert pupil_layout(EYE, "exit") is None                                       # nothing behind the stop


def test_the_pupils_from_the_chief_ray_are_the_stop_imaged():
    """layout_pupils (where the chief ray crosses the axis) and pupil_layout (the stop imaged) agree, both sides."""
    for lay in _random_layouts(150, 2):
        p = layout_pupils(lay)
        ent, ex = pupil_layout(lay, "entrance"), pupil_layout(lay, "exit")
        if ent is not None and not math.isinf(ent.spaces[-1]):
            assert -ent.spaces[-1] == pytest.approx(p.entrance_distance, rel=1e-9, abs=1e-9)
        if ex is not None and not math.isinf(ex.spaces[-1]):
            assert ex.spaces[-1] == pytest.approx(p.exit_distance, rel=1e-9, abs=1e-9)


def test_the_reading_names_the_special_planes():
    """Afocal (C = 0), the end plane the back focal plane (A = 0), the start the front focal plane (D = 0)."""
    afocal = read_matrix(system_matrix(layout_steps(Layout((0.02, 0.1), (60.0, 0.0)))))
    assert afocal.afocal and afocal.angular_magnification == pytest.approx(-5.0)     # -f1/f2 = -50/10
    back = read_matrix(system_matrix(layout_steps(Layout((0.02,), (50.0,)))))
    assert back.end_is_back_focal and back.power == pytest.approx(0.02)
    front = read_matrix(system_matrix(layout_steps(Layout((0.02,), (0.0,), object_distance=50.0))))
    assert front.start_is_front_focal and math.isinf(front.image_distance)


def test_a_stop_at_the_focus_is_telecentric_and_a_bare_stop_is_its_own_pupil():
    """The stop at the lens's back focus (a near object, so the stop is not on its image): the entrance pupil at
    infinity, said, not raised. No surface in front of the stop: no sheet, the note that the pupil is the stop."""
    lay = Layout((0.02, 0.0), (50.0, 30.0), object_distance=200.0, stop=2)
    assert layout_pupils(lay).entrance_telecentric
    assert math.isinf(pupil_layout(lay, "entrance").spaces[-1])
    sheet = draw_matrix_sheet(lay, view="entrance_pupil")
    assert any("telecentric" in n for n in sheet.notes) and sheet.reading is not None
    bare = draw_matrix_sheet(Layout((0.02,), (50.0,), stop=1), view="entrance_pupil")
    assert bare.steps == () and "the entrance pupil is the stop itself" in bare.notes[0]


def test_the_sheet_draws_a_matrix_for_every_step_inside_its_frame():
    """Valid SVG; one matrix group per step and one for the product; every text inside the frame; a long gap cut."""
    lay = Layout((0.0121, 0.009382, -0.02132), (100.0, 50.0, 759.091), object_distance=90.909)
    sheet = draw_matrix_sheet(lay, stop_semi=10.0, object_height=-5.0, width=1200, title="Shannon")
    root = ET.fromstring(sheet.svg)
    width = float(root.get("width").removesuffix("px"))
    groups = [g for g in root.iter("{http://www.w3.org/2000/svg}g") if g.get("class") == "matrix"]
    assert len(groups) == len(sheet.steps) + 1 == 8
    xs = [float(t.get("x")) for t in root.iter("{http://www.w3.org/2000/svg}text")]
    assert min(xs) >= 0.0 and max(xs) <= width
    assert any("gap 4 is drawn cut" in n for n in sheet.notes)
    assert np.array(json.loads(json.dumps(sheet.to_dict()))["product"]) == pytest.approx(np.array(sheet.product))


def test_the_sheet_refuses_an_unknown_view():
    with pytest.raises(MatrixError):
        draw_matrix_sheet(EYE, view="side")


def test_the_block_gives_the_sheet_and_block_value_writes_it_as_svg(tmp_path):
    from ray_tracing_shapely.blocks import agentic as tools
    from ray_tracing_shapely.blocks import run_block
    from ray_tracing_shapely.blocks.types import BlockTypeError
    eye = {"spaces": [3.6, 20], "indices": [1.336, 1.336], "stop": 2, "stop_semi": 2.0, "view": "entrance_pupil"}
    out = run_block("matrix_sheet", {**eye, "powers": [0.043, 0]})
    assert out["reading"]["reading"]["magnification"] == pytest.approx(1.131053, abs=1e-6)
    same = run_block("matrix_sheet", {**eye, "curvatures": [0.043 / 0.336, 0]})
    assert np.array(same["product"]) == pytest.approx(np.array(out["product"]))
    with pytest.raises(BlockTypeError):
        run_block("matrix_sheet", {**eye, "powers": [0.043, 0], "curvatures": [0.1, 0]})
    tools.clear_values()
    try:
        reply = tools.block_run("matrix_sheet", {**eye, "powers": [0.043, 0]})
        assert reply["status"] == "ok", reply
        ref = reply["data"]["outputs"]["picture"]["ref"]
        path = tmp_path / "eye.svg"
        assert tools.block_value(ref, str(path))["status"] == "ok"
        assert ET.fromstring(path.read_text(encoding="utf-8")).tag.endswith("svg")
    finally:
        tools.clear_values()
