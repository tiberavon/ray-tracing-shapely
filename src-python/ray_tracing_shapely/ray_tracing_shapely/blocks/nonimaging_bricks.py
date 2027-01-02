"""
Python-specific module: nonimaging_bricks -- the faces of a nonimaging optic, each with its property, as blocks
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
Nonimaging bricks as blocks
===============================================================================
- `face_brick`: one face (`optical_elements.nonimaging_bricks`): a flat face,
  a refracting wall, a collimating face or a TIR face, its property checked
  when it is made; a face whose checks do not hold is refused.
- `tir_cup_faces`: the TIR cup's faces from its free proportions, as
  `tir_cup_free` takes them, each made by its brick.
- `join_faces`: the upper half's faces, in order from the axis back to it,
  closed into one glass (`FacesGlass`), placed on an axis.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from ..optical_elements.nonimaging_bricks import BRICKS, TIR_CUP_PATHS, BrickError, make
from .registry import block
from .types import AXIS, JSON, NONIMAGING_FACE, NUMBER, SCENE_ENTRY, TEXT, BlockTypeError, Choice, ListOf, Optional_
from .types import Quantity

_MM, _DEG = Quantity("mm"), Quantity("deg")


@block(inputs={"kind": (Choice(list(BRICKS)), "which face: flat_face (a floor, an exit, a mount), refracting_wall "
                                              "(light from F enters it), collimating_face (F's light leaves it "
                                              "parallel, behind a flat face), tir_face (F's light, after a wall, "
                                              "reflects totally and leaves parallel after a flat exit)"),
               "arguments": (JSON, "the kind's arguments by name: points as [x, r] in mm with F at the origin and "
                                   "the axis along +x; n the glass's index; angles in degrees")},
       outputs={"face": (NONIMAGING_FACE, "the face, the property it guarantees and that property checked"),
                "check": (JSON, "what it guarantees, each check (quantity, value, target, tolerance, holds), and what "
                                "the making found (notes)")})
def face_brick(kind: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A face of a nonimaging optic with a stated property, the property checked when it is made.

    Raises:
        BlockTypeError: An unknown kind or argument, arguments that make no such face, or a check that does not hold.
    """
    try:
        made = make(kind, **dict(arguments or {}))
    except BrickError as exc:
        raise BlockTypeError(f"face_brick: {exc}") from None
    failed = [c.quantity for c in made.checks if not c.holds]
    if failed:
        raise BlockTypeError(f"face_brick: the {kind} made from these arguments fails its own checks: "
                             f"{', '.join(failed)}")
    return {"face": made, "check": {"guarantees": made.guarantees, "checks": [c.to_dict() for c in made.checks],
                                    "holds": made.holds, "notes": dict(made.notes)}}


@block(inputs={"lens_distance": (_MM, "F to the central lens's flat rear face"),
               "cavity_radius": (_MM, "the hollow's radius at its front"),
               "cavity_depth": (_MM, "how deep the hollow is, from its rear end"),
               "center_thickness": (_MM, "the central lens's thickness on the axis"),
               "exit_tilt": (_DEG, "the ring's exit face, tilted"),
               "cavity_draft": (_DEG, "the hollow's wall, its draft"),
               "n": (NUMBER, "the glass's refractive index"),
               "mount_length": (_MM, "how long the mount is"),
               "mount_radius": (Optional_(_MM), "the mount's radius; null: just outside the hollow's rear end, as "
                                                "tir_cup_free puts it"),
               "outer_radius": (Optional_(_MM), "how far out the TIR face goes; null: to the ray from the hollow's "
                                                "rear end, so the ring takes all of the hollow's light")},
       outputs={"faces": (ListOf(NONIMAGING_FACE), "the cup's upper half, from the axis: 12b, 22b, 22d-back, "
                                                    "22d-side, 22c, 22a, 12a"),
                "paths": (JSON, "the light's paths through the faces, by label: the central lens, the ring")})
def tir_cup_faces(lens_distance: float = 25.9, cavity_radius: float = 18.2, cavity_depth: float = 4.0,
                  center_thickness: float = 15.8, exit_tilt: float = 0.0, cavity_draft: float = 4.2, n: float = 1.49,
                  mount_length: float = 0.3, mount_radius: Optional[float] = None,
                  outer_radius: Optional[float] = None) -> Dict[str, Any]:
    """The TIR cup's faces from its free proportions, each made by its brick.

    The central lens is a collimating face behind a flat one; the ring a wall, a TIR face and a flat exit; the mount
    two flat faces.

    Raises:
        BlockTypeError: What a face refuses, with its reason.
    """
    from ..optical_elements.lenses.tir_collimator import TIRCollimator  # noqa: PLC0415
    from ..optical_elements.nonimaging_bricks import tir_cup_faces as faces_of  # noqa: PLC0415
    if mount_radius is None:
        rear = cavity_radius + (lens_distance - cavity_depth) * math.tan(math.radians(cavity_draft))
        share, length = TIRCollimator.MOUNT_MARGIN
        mount_radius = (1.0 + share) * rear + length
    try:
        faces = faces_of(n=n, lens_distance=lens_distance, cavity_radius=cavity_radius, cavity_draft_deg=cavity_draft,
                         cavity_depth=cavity_depth, center_thickness=center_thickness, mount_radius=mount_radius,
                         mount_length=mount_length, exit_tilt_deg=exit_tilt, outer_radius=outer_radius)
    except BrickError as exc:
        raise BlockTypeError(f"tir_cup_faces: {exc}") from None
    return {"faces": faces, "paths": [[list(step) for step in p] for p in TIR_CUP_PATHS]}


@block(inputs={"faces": (ListOf(NONIMAGING_FACE), "the upper half's faces in order, from the axis back to the "
                                                  "axis: the first and the last meet it"),
               "n": (Optional_(NUMBER), "the glass's refractive index; null: the index the faces were designed for"),
               "paths": (Optional_(JSON), "the light's paths through the faces, each a list of [label, mechanism]: "
                                          "how light_by_face books them"),
               "axis": (Optional_(AXIS), "where F is and the way the light leaves; null: F at the origin, along +x"),
               "name": (Optional_(TEXT), "the glass's name in the scene")},
       outputs={"entry": SCENE_ENTRY,
                "faces": (JSON, "each edge of the section, in order: its label and its role; a step where two faces "
                                "do not meet is labelled ST")})
def join_faces(faces: List[Any], n: Optional[float] = None, paths: Optional[List[Any]] = None, axis: Any = None,
               name: Optional[str] = None) -> Dict[str, Any]:
    """Faces joined into one glass, its faces keeping their labels.

    The upper half is mirrored about the axis, a face meeting the axis made one face across it, and a step put where
    two faces do not meet.

    Raises:
        BlockTypeError: Faces designed for different glasses, or for another index than ``n``; a first or last face
            off the axis; faces that cross each other; no index given or designed for.
    """
    from ..analysis import scene_file as sf  # noqa: PLC0415
    designed = {float(f.arguments["n"]) for f in faces if "n" in f.arguments}
    if len(designed) > 1:
        raise BlockTypeError(f"join_faces: the faces were designed for different glasses, n = "
                             f"{', '.join(f'{v:g}' for v in sorted(designed))}")
    if n is None:
        if not designed:
            raise BlockTypeError("join_faces: no face was designed for a glass: give n")
        n = designed.pop()
    elif designed and abs(float(n) - next(iter(designed))) > 1e-12:
        raise BlockTypeError(f"join_faces: the faces were designed for n = {next(iter(designed)):g}, "
                             f"not the n = {float(n):g} given; make them again for it, or leave n out")
    if axis is not None:
        a = axis.as_dict()
        position = [float(v) for v in a["point"]]
        rotation = math.degrees(math.atan2(a["direction"][1], a["direction"][0]))
    else:
        position, rotation = [0.0, 0.0], 0.0
    args = {"faces": [f.to_dict() for f in faces], "n": float(n), "paths": paths, "position": position,
            "rotation": rotation}
    entry = {"recipe": "FacesGlass", "args": args, **({"name": name} if name else {})}
    try:
        scene = sf.assemble([entry])
    except (sf.SceneFileError, BrickError) as exc:
        raise BlockTypeError(f"join_faces: {exc}") from None
    glass = scene.objs[0]
    return {"entry": entry, "faces": [{"label": r[0], "role": r[2].value if r[2] is not None else None}
                                      for r in glass._edge_roles]}


__all__ = ["face_brick", "join_faces", "tir_cup_faces"]
