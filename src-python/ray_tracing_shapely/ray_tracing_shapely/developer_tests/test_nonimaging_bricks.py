"""
Python-specific module: test nonimaging bricks -- the faces of a nonimaging optic, each property checked, and the join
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
Nonimaging bricks: the TIR cup recomposed, each face's property, the refusals
===============================================================================
- The TIR cup's faces, each made by its brick and joined, are its
  constructor's section: the same outline, to the last bit, the same labels
  and mechanisms, at the library's proportions and at a searched cup's.
- Every face's property holds; its JSON form is made again from its
  arguments, and a form whose points were changed is refused.
- What cannot be built is refused with the reason: a face short of total
  internal reflection, a cup whose ring sends light into its central lens,
  faces that cross, a first face off the axis, an unknown brick; a wall F
  lies behind fails its own check, and the block refuses it.
- Joined on an axis, the glass stands at F, turned as the axis is.
===============================================================================
"""
from __future__ import annotations

import math

import pytest

from ray_tracing_shapely.blocks import BlockTypeError, call_block
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.optical_elements.lenses.tir_collimator import TIRCollimator
from ray_tracing_shapely.optical_elements.nonimaging_bricks import (
    TIR_CUP_PATHS, BrickError, Face, FacesGlass, flat_face, make, refracting_wall, tir_cup_faces, tir_face,
)

SEARCHED = dict(lens_distance=19.6413, cavity_radius=14.3321, cavity_depth=2.562, center_thickness=15.4978,
                exit_tilt_deg=0.0219, cavity_draft_deg=5.8039, mount_length=0.3, outer_radius=None)


def _mount(p):
    rear = p["cavity_radius"] + (p["lens_distance"] - p["cavity_depth"]) * math.tan(math.radians(p["cavity_draft_deg"]))
    return 1.02 * rear + 0.05


@pytest.mark.parametrize("proportions", [{}, {**SEARCHED, "mount_radius": _mount(SEARCHED)}],
                         ids=["the library's cup", "a searched cup"])
def test_the_cup_s_bricks_joined_are_its_constructor_s_section(proportions):
    faces = tir_cup_faces(**proportions)
    made = TIRCollimator(Scene(), rotation=90.0, position=(3.0, -2.0), **proportions)
    joined = FacesGlass(Scene(), [f.to_dict() for f in faces], paths=TIR_CUP_PATHS, rotation=90.0,
                        position=(3.0, -2.0))
    assert joined.path == made.path
    assert [r[:2] for r in joined._edge_roles] == [r[:2] for r in made._edge_roles]
    assert [r[2] for r in joined._edge_roles] == [r[2] for r in made._edge_roles]
    assert {k: joined._edge_mechanisms[k] for k in made._edge_mechanisms} == dict(made._edge_mechanisms)
    assert joined.design_paths() == made.design_paths()
    assert joined.places()["focus"].point == made.places()["focus"].point


def test_every_face_s_property_holds_and_its_form_is_made_again():
    for face in tir_cup_faces():
        assert face.holds, face.label
        again = Face.from_dict(face.to_dict())
        assert again.points == face.points and again.normals == face.normals
    ring = tir_cup_faces()[4]
    assert ring.notes["tir_margin_deg"] > 0.0 and ring.checks[0].value <= 1e-12
    form = ring.to_dict()
    form["points"][3][1] += 1e-6
    with pytest.raises(BrickError, match="other points than the form's"):
        Face.from_dict(form)


def test_what_cannot_be_built_is_refused_with_the_reason():
    with pytest.raises(BrickError, match="short of total internal reflection"):
        tir_face(1.05, (5.35, 19.7), (25.9, 18.2), (8.3, 21.8), 14.0)
    with pytest.raises(BrickError, match="inside 12a's rim"):
        tir_cup_faces(exit_tilt_deg=30.0)
    with pytest.raises(BrickError, match="inside 12a's rim"):
        tir_cup_faces(**{**SEARCHED, "mount_radius": 16.0})
    crossing = [flat_face((10.0, 0.0), (10.0, 5.0), "a"), flat_face((10.0, 5.0), (14.0, 1.0), "b"),
                flat_face((14.0, 1.0), (8.0, 1.0), "c"), flat_face((8.0, 1.0), (12.0, 0.0), "d")]
    with pytest.raises(BrickError, match="do not make one closed outline"):
        FacesGlass(Scene(), [f.to_dict() for f in crossing])
    off = [flat_face((10.0, 2.0), (10.0, 5.0), "a"), flat_face((10.0, 5.0), (12.0, 0.0), "b")]
    with pytest.raises(BrickError, match="must start on the axis"):
        FacesGlass(Scene(), [f.to_dict() for f in off])
    with pytest.raises(BrickError, match="no brick 'cpc_face'"):
        make("cpc_face")
    behind = refracting_wall(1.49, (25.0, 18.0), (5.0, 20.0))
    assert not behind.holds
    with pytest.raises(BlockTypeError, match="fails its own checks: F on the air side"):
        call_block("face_brick", {"kind": "refracting_wall",
                                  "arguments": {"n": 1.49, "start": [25.0, 18.0], "end": [5.0, 20.0]}})
    pmma = call_block("tir_cup_faces", {})["faces"]
    with pytest.raises(BlockTypeError, match="designed for n = 1.49, not the n = 1.59 given"):
        call_block("join_faces", {}, {"faces": pmma, "n": 1.59})
    pc = call_block("tir_cup_faces", {}, {"n": 1.59})["faces"]
    with pytest.raises(BlockTypeError, match="designed for different glasses"):
        call_block("join_faces", {}, {"faces": pmma[:4] + pc[4:]})


def test_joined_on_an_axis_the_glass_stands_at_f_turned_as_the_axis():
    got = call_block("tir_cup_faces", {})
    axis = call_block("axis", {"point": [4.0, 1.0], "direction": [0.0, 1.0]})["axis"]
    joined = call_block("join_faces", {}, {"faces": got["faces"], "paths": got["paths"], "axis": axis})
    from ray_tracing_shapely.analysis import scene_file as sf
    glass = sf.assemble([joined["entry"]]).objs[0]
    focus = glass.places()["focus"]
    assert tuple(focus.point) == (4.0, 1.0) and tuple(focus.direction) == pytest.approx((0.0, 1.0), abs=1e-15)
    assert [f["label"] for f in joined["faces"]][:3] == ["12b", "22b", "22d-back"]
