"""
Python-specific module: matrix_sheets -- a first-order layout drawn with its 2 x 2 matrices, as a block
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
A matrix sheet as a block
===============================================================================
`matrix_sheet` takes a system as numbers (powers or curvatures, the spaces,
the indices, the object and the stop), so no scene is needed, and gives the
sheet (`analysis.matrix_sheet`) as a picture with every number on it: the
steps, their product and what it says, the pupils, the ray table. It is the
agent's way to the sheet too: `block_run("matrix_sheet", ...)` keeps the
picture, and `block_value(ref, path)` writes it as an SVG file.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from ..analysis.matrix_sheet import VIEWS, draw_matrix_sheet
from ..optical_elements.imaging.layout import Layout
from ..optical_elements.imaging.matrices import MatrixError
from .registry import block
from .types import INTEGER, JSON, NUMBER, PICTURE, TEXT, BlockTypeError, Choice, Optional_, Picture


def _numbers(name: str, value: Any) -> Optional[List[float]]:
    if value is None:
        return None
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                                       for v in value):
        raise BlockTypeError(f"matrix_sheet: {name} is a list of numbers, got {value!r}")
    return [float(v) for v in value]


@block(inputs={"spaces": (JSON, "the distance after each surface (or thin lens), the last to the image plane, mm"),
               "powers": (Optional_(JSON), "each surface's or thin lens's power, 1/mm; or give curvatures"),
               "curvatures": (Optional_(JSON), "each surface's curvature, 1/mm, its power (n' - n) c from the "
                                               "indices; or give powers"),
               "indices": (Optional_(JSON), "the index after each surface; air if not given"),
               "object_distance": (Optional_(NUMBER), "from the object to the first surface, mm; at infinity if "
                                                      "not given"),
               "object_index": (NUMBER, "the object space's index"),
               "stop": (INTEGER, "the stop's surface, counted from 1"),
               "view": (Choice(list(VIEWS)), "system (object to image), entrance_pupil or exit_pupil (the stop "
                                             "seen through the surfaces on that side)"),
               "stop_semi": (NUMBER, "the stop's semi-diameter, mm: the marginal ray's height on it"),
               "object_height": (Optional_(NUMBER), "the chief ray's object height, mm (a finite object)"),
               "field_angle_deg": (Optional_(NUMBER), "the chief ray's field angle, degrees (an object at "
                                                      "infinity)"),
               "title": (Optional_(TEXT), "a title on top")},
       outputs={"picture": (PICTURE, "the sheet: the scene with its rays, a matrix under each gap and power, "
                                     "their product, what it says, the ray table"),
                "steps": (JSON, "each step: kind, name, distance and index or power, matrix on (y, n u)"),
                "product": (JSON, "the steps' product [[A, B], [C, D]]; null when there are no steps"),
                "reading": (JSON, "what the product says (conjugate, magnification, power, afocal, focal planes, "
                                  "statements), the pupils, the ray table and the notes")},
       either=[["powers"], ["curvatures"]])
def matrix_sheet(spaces: List[float], powers: Optional[List[float]] = None,
                 curvatures: Optional[List[float]] = None, indices: Optional[List[float]] = None,
                 object_distance: Optional[float] = None, object_index: float = 1.0, stop: int = 1,
                 view: str = "system", stop_semi: float = 1.0, object_height: Optional[float] = None,
                 field_angle_deg: Optional[float] = None, title: Optional[str] = None) -> Dict[str, Any]:
    """A paraxial system as a scene with one 2 x 2 matrix under each gap and power, their product and its meaning.

    Raises:
        BlockTypeError: Both or neither of powers and curvatures, curvatures with no indices, lists of the wrong
            length, or a system the sheet cannot be drawn for, with the reason.
    """
    p, c, t, n = (_numbers(k, v) for k, v in (("powers", powers), ("curvatures", curvatures), ("spaces", spaces),
                                              ("indices", indices)))
    if (p is None) == (c is None):
        raise BlockTypeError("matrix_sheet: give exactly one of powers and curvatures")
    distance = math.inf if object_distance is None else float(object_distance)
    try:
        if c is not None:
            if n is None:
                raise BlockTypeError("matrix_sheet: curvatures need the indices after each surface")
            layout = Layout.surfaces(c, t, n, object_distance=distance, object_index=object_index, stop=stop)
        else:
            layout = Layout(tuple(p), tuple(t), tuple(n or ()), distance, object_index, stop)
        sheet = draw_matrix_sheet(layout, view=view, stop_semi=stop_semi, object_height=object_height,
                                  field_angle_deg=field_angle_deg, title=title)
    except (MatrixError, ValueError) as exc:
        if isinstance(exc, BlockTypeError):
            raise
        raise BlockTypeError(f"matrix_sheet: {exc}") from None
    numbers = sheet.to_dict()
    reading = {"reading": numbers["reading"], "pupils": numbers["pupils"], "rays": numbers["rays"],
               "notes": numbers["notes"], "view": numbers["view"]}
    return {"picture": Picture(sheet.svg), "steps": numbers["steps"], "product": numbers["product"],
            "reading": reading}
