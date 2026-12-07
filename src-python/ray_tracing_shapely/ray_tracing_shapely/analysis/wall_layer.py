"""
Python-specific module: the wall layer, a molded part's local wall drawn on its outline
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
PYTHON-SPECIFIC MODULE: wall layer
===============================================================================
A `manufacturing.WallMap`'s samples drawn as dots on the outline, coloured
from the thinnest wall (blue) to the thickest (amber), and the cooling wall
as its inscribed circle (red). Each dot carries ``data-wall-mm``; the circle
``data-cooling-wall-mm``. The layer is ``id="layer-walls"``, a group of its
own, so a view can hide it.
===============================================================================
"""

from __future__ import annotations

from typing import Any, Optional, Tuple

THIN, THICK = (43, 108, 176), (214, 158, 46)
CIRCLE = "#c53030"


def _colour(t: float) -> str:
    t = min(1.0, max(0.0, t))
    r, g, b = (round(a + t * (z - a)) for a, z in zip(THIN, THICK))
    return f"rgb({r},{g},{b})"


def _pt(p: Tuple[float, float]) -> Tuple[float, float]:
    return (round(float(p[0]), 9), round(float(p[1]), 9))


def draw_wall_layer(renderer: Any, walls: Any, cooling: Any = None, *, pixel: Optional[float] = None) -> Any:
    """Draw a wall map (and the cooling wall's circle) onto ``renderer``.

    Args:
        renderer: An `SVGRenderer`.
        walls: A `manufacturing.WallMap`.
        cooling: A `manufacturing.CoolingWall`, drawn as its circle.
        pixel: One screen pixel in scene units (default: from the renderer's view).

    Returns:
        The layer group.
    """
    vb = renderer.viewbox
    px = pixel if pixel is not None else vb[2] / renderer.width
    dwg = renderer.dwg
    layer = renderer.dwg.add(dwg.g(id="layer-walls", transform="scale(1, -1)",
                                   **{"inkscape:groupmode": "layer", "inkscape:label": "Walls"}))
    lo, hi = walls.min_mm, walls.max_mm
    span = hi - lo if hi > lo else 1.0
    for p, w in zip(walls.points, walls.walls_mm):
        dot = dwg.circle(center=_pt(p), r=2.5 * px, fill=_colour((w - lo) / span))
        dot["data-wall-mm"] = f"{w:.4g}"
        layer.add(dot)
    if cooling is not None:
        c = cooling.centre
        ring = dwg.circle(center=_pt(c), r=cooling.diameter / 2, fill="none", stroke=CIRCLE,
                          stroke_width=1.5 * px)
        ring["data-cooling-wall-mm"] = f"{cooling.wall_mm:.4g}"
        layer.add(ring)
    return layer


__all__ = ["draw_wall_layer"]
