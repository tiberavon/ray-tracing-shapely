"""
Python-specific module: cardinal_points -- a centred lens's six cardinal points, as a block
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
Cardinal points as a block
===============================================================================
`cardinal_points` takes a lens as numbers (curvatures or radii, the
thicknesses between the surfaces, the indices in front, between and behind)
and gives its focal, principal and nodal points, each from the first surface,
with what they mean (`imaging.cardinal`), and the lens drawn with them
(`analysis.cardinal_drawing`). It is the agent's way to them too:
`block_run("cardinal_points", ...)` gives the numbers, and `block_value(ref,
path)` writes the picture as an SVG file.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from ..analysis.cardinal_drawing import FAMILIES, draw_cardinal_diagram
from .registry import block
from .types import JSON, NUMBER, PICTURE, TEXT, BlockTypeError, Optional_, Picture


def _numbers(name: str, value: Any) -> Optional[List[float]]:
    if value is None:
        return None
    if not isinstance(value, (list, tuple)) or not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                                       for v in value):
        raise BlockTypeError(f"cardinal_points: {name} is a list of numbers, got {value!r}")
    return [float(v) for v in value]


@block(inputs={"thicknesses": (JSON, "the distances between the surfaces, one fewer than the surfaces, mm"),
               "indices": (JSON, "the index in front of the lens, after each surface but the last, and behind it: "
                                 "one more than the surfaces (water behind: end with 1.333)"),
               "curvatures": (Optional_(JSON), "each surface's curvature, 1/mm; or give radii"),
               "radii": (Optional_(JSON), "each surface's radius, mm (a plane: null or 0 is refused, give a very "
                                          "large number or use curvatures); or give curvatures"),
               "show": (Optional_(JSON), "which points to draw: any of \"F\", \"P\", \"N\" (default all)"),
               "semi_diameter": (Optional_(NUMBER), "the surfaces' half-height drawn, mm (default: from the lens)"),
               "title": (Optional_(TEXT), "a title on top of the picture")},
       outputs={"points": (JSON, "F, F_prime, P, P_prime, N, N_prime from the first surface (positive to the right), "
                                 "the power, the focal lengths (1/power, n'/power, -n/power), the back focal "
                                 "distance, the media and what they mean"),
                "picture": (PICTURE, "the lens to scale with its points marked and their values")},
       either=[["curvatures"], ["radii"]])
def cardinal_points(thicknesses: List[float], indices: List[float], curvatures: Optional[List[float]] = None,
                    radii: Optional[List[float]] = None, show: Optional[List[str]] = None,
                    semi_diameter: Optional[float] = None, title: Optional[str] = None) -> Dict[str, Any]:
    """Find the focal, principal and nodal points of a centred lens from its surfaces, with any medium on each side.

    Use it to replace a thick lens or a group with its equivalent thin lens, to measure object and image distances,
    or to find an image size from an angle (from N'). Paraxial only: it shows no aberrations.

    Raises:
        BlockTypeError: Both or neither of curvatures and radii, a radius of 0, lists of the wrong length, an
            unknown point family, or an afocal lens (its points are at infinity), with the reason.
    """
    c, r, t, n = (_numbers(k, v) for k, v in (("curvatures", curvatures), ("radii", radii),
                                              ("thicknesses", thicknesses), ("indices", indices)))
    if (c is None) == (r is None):
        raise BlockTypeError("cardinal_points: give exactly one of curvatures and radii")
    if r is not None:
        if any(v == 0.0 for v in r):
            raise BlockTypeError("cardinal_points: a radius of 0; a plane is a curvature of 0")
        c = [0.0 if math.isinf(v) else 1.0 / v for v in r]
    families = tuple(show) if show is not None else FAMILIES
    try:
        diagram = draw_cardinal_diagram(c, t, n, semi_diameter=semi_diameter, show=families, title=title)
    except ValueError as exc:
        raise BlockTypeError(f"cardinal_points: {exc}") from None
    return {"points": diagram.points.to_dict(), "picture": Picture(diagram.svg)}
