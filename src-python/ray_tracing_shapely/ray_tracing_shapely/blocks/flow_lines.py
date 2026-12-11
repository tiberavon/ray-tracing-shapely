"""
Python-specific module: block flow lines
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
The field of the light, as a block: its vectors and its flow lines
===============================================================================
    trace --+--> flow_lines
    axis ---+

`flow_lines` draws the vector flux **J** (Chaves ch. 4) of a trace: at each
place, which way the light goes on the whole, and how much of it.

- **The vectors** are J, measured from the rays that pass
  (`analysis.measured_field.track_length`), in a grid of square cells.
- **The flow lines** go along J everywhere. The same power runs between any
  two neighbours, so they crowd where the light is strong and spread where it
  is weak. They are found by counting, not by following J step by step: at
  each station along the axis, the light that crosses, forward less back, is
  added up from one side to the other; a line goes through the places with the
  same sum. No light crosses such a line, on the whole. Where light is taken
  out (a detector that absorbs), the lines stop.
- **A part of the scene.** It looks at a box along the axis, so one trace
  gives several views: at the lamp, in the lens, at the target.
- **In the plane.** It is the 2D light's field, that of a section.
===============================================================================
"""

from __future__ import annotations

import math
import warnings
from typing import Any, Dict, List, Tuple

import numpy as np

from ..analysis.measured_field import Grid, track_length
from .placing import _AXIS_INPUT, _MM
from .registry import block
from .types import BOOL, INTEGER, JSON, NUMBER, PICTURE, TRACE, BlockTypeError, BlockWarning, Optional_, Picture, Trace

#: The most flow lines, and the most vectors along the box's longer side.
MOST_LINES, MOST_VECTORS = 100, 80
#: How many stations along the box the lines go through.
STATIONS = 160
#: The colour's cells to one vector's.
_FINE = 3
#: The room the picture's line of text needs, in pixels.
_TEXT = 260
#: The colour of the strongest light; of none, white.
_STRONG = (43, 108, 176)
#: How many shades of it there are.
_SHADES = 24
#: A vector weaker than this part of the strongest is not drawn.
FAINT = 0.01
#: A ray's end this near a station, in mm, is on it.
_ON_IT = 1e-9


def _warn(message: str) -> None:
    warnings.warn(f"flow_lines: {message}", BlockWarning, stacklevel=3)


def _crossings(rays: np.ndarray, c: float) -> Tuple[np.ndarray, np.ndarray]:
    """Where the rays cross the line s = ``c``, in order across it, and the power each carries over, back as minus.

    Args:
        rays: Each (s1, t1, s2, t2, power), s along the axis and t across it.
        c: The station.
    """
    past1, past2 = rays[:, 0] > c + _ON_IT, rays[:, 2] > c + _ON_IT
    r, way = rays[past1 != past2], past2[past1 != past2]
    across = r[:, 1] + (c - r[:, 0]) / (r[:, 2] - r[:, 0]) * (r[:, 3] - r[:, 1])
    order = np.argsort(across, kind="stable")
    return across[order], np.where(way, r[:, 4], -r[:, 4])[order]


def _lines(rays: np.ndarray, stations: np.ndarray, half: float, count: int) -> Tuple[List[List[List[float]]], float]:
    """The flow lines within ``half`` of the axis, each its stretches of (s, t), and the power between neighbours."""
    found = [_crossings(rays, c) for c in stations]
    whole = float(found[0][1].sum())
    if not whole > 0.0:
        return [], 0.0
    step = whole / count
    levels = (np.arange(count) + 0.5) * step
    at = np.full((len(stations), count), np.nan)
    for row, (across, power) in zip(at, found):
        if len(across) > 1:
            upto = np.maximum.accumulate(np.cumsum(power) - 0.5 * power)
            row[:] = np.interp(levels, upto, across, left=np.nan, right=np.nan)
    at[~(np.abs(at) <= half)] = np.nan
    out: List[List[List[float]]] = []
    for line in at.T:
        stretch: List[List[float]] = []
        for s, t in zip(stations, line):
            if math.isnan(t):
                if len(stretch) > 1:
                    out.append(stretch)
                stretch = []
            else:
                stretch.append([float(s), float(t)])
        if len(stretch) > 1:
            out.append(stretch)
    return out, step


@block(inputs={"trace": (TRACE, "the trace to look at"), "axis": _AXIS_INPUT,
               "start": (_MM, "how far along the axis the view begins: at a lamp, or in front of it"),
               "end": (_MM, "how far along the axis it ends"),
               "width": (_MM, "how wide the view is, the axis in its middle"),
               "lines": (INTEGER, "how many parts the light is cut into by its flow lines: all the light that passes where the view "
                                  "begins, in view or not. 0: no lines"),
               "vectors": (INTEGER, "how many vectors along the view's longer side; 0: none"),
               "strength": (BOOL, "colour the view by how strong the light is, the darker the stronger"),
               "size": (INTEGER, "the picture's longer side, in pixels")},
       outputs={"picture": (PICTURE, "the scene's part, the light's vectors and its flow lines. A vector's length goes as the square root "
                                     "of the light's strength there"),
                "between": (NUMBER, "the light between two neighbouring flow lines: in mW where each lamp has a power, else as a part "
                                    "of all the light"),
                "lines": (JSON, "the flow lines, each a list of [along, across] in mm; across, plus is to the left of the light"),
                "vectors": (JSON, "the vectors: along and across (mm), forward and left (the light's two parts, in between's unit "
                                  "per mm of a line square to it)"),
                "strongest": (Optional_(NUMBER), "the longest vector, in the same unit")})
def flow_lines(trace: Trace, axis: Any, end: float, width: float, start: float = 0.0, lines: int = 20, vectors: int = 24,
               strength: bool = True, size: int = 640) -> Dict[str, Any]:
    """The light as a field: vectors that show which way it goes and how strong it is, and flow lines with equal light between them.

    It is measured from the trace's rays, and nothing is traced again: several of these can look at parts of one trace.

    Args:
        trace: The trace, with its rays.
        axis: The axis the view lies along, pointing the way the light goes.
        end, start: Where along it the view ends and begins, mm.
        width: The view's width, mm, about the axis.
        lines: The parts the light is cut into.
        vectors: The vectors along the view's longer side.
        strength: Whether the view is coloured.
        size: The picture's longer side, pixels.

    Returns:
        ``picture``, ``between``, ``lines``, ``vectors`` and ``strongest``.

    Raises:
        BlockTypeError: An end not beyond the start, a size or a count out of range, a trace read back from its
            folder (it keeps no rays).
    """
    if end <= start:
        raise BlockTypeError(f"flow_lines: end is further along the axis than start, got {end} mm and {start} mm")
    if not width > 0.0:
        raise BlockTypeError(f"flow_lines: width is positive, got {width} mm")
    for name, value, most in (("lines", lines, MOST_LINES), ("vectors", vectors, MOST_VECTORS)):
        if not 0 <= value <= most:
            raise BlockTypeError(f"flow_lines: {name} is from 0 to {most}, got {value}")
    if size < 50:
        raise BlockTypeError(f"flow_lines: a picture is at least 50 pixels, got {size}")
    if trace.result is None:
        raise BlockTypeError("flow_lines: this trace was read back from its folder, which keeps no rays: trace the scene again")
    from ..optical_elements.sources import lamps_power  # noqa: PLC0415
    segments = trace.result.segments
    (px, py), (ux, uy) = axis.point, axis.direction
    ends = np.array([[s.p1["x"], s.p1["y"], s.p2["x"], s.p2["y"], s.brightness_s + s.brightness_p] for s in segments],
                    dtype=float).reshape(-1, 5)
    emitted = float(sum(p for p, s in zip(ends[:, 4], segments) if s.parent_uuid is None))
    if not emitted > 0.0:
        raise BlockTypeError("flow_lines: the trace has no light")
    total_mw = lamps_power(trace.scene)
    unit = (total_mw or 1.0) / emitted
    dx, dy = ends[:, [0, 2]] - px, ends[:, [1, 3]] - py
    along, across = dx * ux + dy * uy, dy * ux - dx * uy
    rays = np.column_stack([along[:, 0], across[:, 0], along[:, 1], across[:, 1], ends[:, 4] * unit])
    half = 0.5 * width
    found, between = _lines(rays, np.linspace(start, end, STATIONS), half, lines) if lines else ([], 0.0)
    if lines and not found:
        _warn("no light goes along the axis in this view, so it has no flow lines. Its axis points the way the light goes, and start "
              "is after the light")
    if trace.result.hit_ray_limit:
        _warn("the trace was stopped at its max_rays, so some of the light is missing here. Raise max_rays, or lower assemble's "
              "ray_density")
    step = max(end - start, width) / (vectors or 24)
    nx, ny = max(1, round((end - start) / step)), max(1, round(width / step))
    path = [((r[0], r[1]), (r[2], r[3]), r[4]) for r in rays.tolist()]

    def field(k: int) -> Any:
        grid = Grid(start, end, -half, half, nx * k, ny * k)
        return grid, track_length(path, grid)

    grid, (jx, jy) = field(1)
    mag = np.hypot(jx, jy)
    top = float(mag.max())
    X, Y = grid.centres()
    told = [{"along": float(x), "across": float(y), "forward": float(a), "left": float(b)}
            for x, y, a, b, m in zip(X.flat, Y.flat, jx.flat, jy.flat, mag.flat) if m > 0.0]
    picture = _drawn(trace.scene, axis, (start, end, half), size, field(_FINE) if strength else None,
                     (grid, jx, jy, top) if vectors and top > 0.0 else None, found,
                     f"{between:.3g} mW between neighbouring lines" if total_mw else
                     f"{between:.2%} of the light between neighbouring lines")
    return {"picture": picture, "between": between, "lines": found, "vectors": told if vectors else [],
            "strongest": top if vectors else None}


def _drawn(scene: Any, axis: Any, view: Any, size: int, colour: Any, arrows: Any, lines: List[List[List[float]]],
           text: str) -> Picture:
    """The scene's part, with the field over it."""
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..analysis.field_layer import _layer  # noqa: PLC0415
    from ..core.svg_renderer import SVGRenderer  # noqa: PLC0415
    start, end, half = view
    (px, py), (ux, uy) = axis.point, axis.direction

    def at(s: float, t: float) -> Tuple[float, float]:
        return (round(px + s * ux - t * uy, 6), round(py + s * uy + t * ux, 6))

    def drawing(figures: Any, closed: bool = False) -> str:
        return "".join("M" + "L".join("{:.5g},{:.5g}".format(*at(*p)) for p in f) + ("Z" if closed else "") for f in figures)

    corners = [at(s, t) for s in (start, end) for t in (-half, half)]
    x0, y0 = (min(c[i] for c in corners) for i in (0, 1))
    wide, high = (max(c[i] for c in corners) - m for i, m in ((0, x0), (1, y0)))
    px_ = max(wide, high) / (size - 24)                          # a pixel, in scene units
    foot = 20 * px_ if lines else 0.0
    margin = 8 * px_
    box = (x0 - margin, y0 - margin - foot, max(wide + 2 * margin, (_TEXT if lines else 0) * px_), high + 2 * margin + foot)
    drawn = sf.scene_from_dict(sf.scene_to_dict(scene))
    drawn.scale = 1.0 / px_
    renderer = SVGRenderer(width=max(50, round(box[2] / px_)), height=max(50, round(box[3] / px_)), viewbox=box)
    renderer.draw_scene(drawn, [], draw_rays=False, draw_edge_labels=False, draw_obj_labels=False, edge_stroke_width=2 * px_,
                        point_radius=4 * px_)
    dwg, layer = renderer.dwg, _layer(renderer)
    if colour is not None:
        grid, (jx, jy) = colour
        strong = np.sqrt(np.hypot(jx, jy))
        strong /= strong.max() or 1.0
        shade = np.ceil(strong * _SHADES - 1e-9).astype(int)
        group = layer.add(dwg.g(id="field-strength", opacity=0.75))         # the scene's objects show through
        group["shape-rendering"] = "crispEdges"
        for k in range(1, _SHADES + 1):
            cells: List[List[float]] = []                                    # neighbours along a row as one
            last = (-1, -2)
            for i, j in zip(*(v.tolist() for v in np.nonzero(shade == k))):
                a, b, c, d = grid.cell_box(i, j)
                if last == (i, j - 1):
                    cells[-1][2] = c
                else:
                    cells.append([a, b, c, d])
                last = (i, j)
            if cells:
                fill = "#" + "".join(f"{round(255 + (v - 255) * k / _SHADES):02x}" for v in _STRONG)
                group.add(dwg.path(d=drawing([[(a, b), (c, b), (c, d), (a, d)] for a, b, c, d in cells], closed=True), fill=fill,
                                   stroke=fill, stroke_width=0.6 * px_))
    if lines:
        group = layer.add(dwg.g(id="field-lines"))
        for line in lines:
            group.add(dwg.path(d=drawing([line]), fill="none", stroke="#c05621", stroke_width=1.4 * px_))
    if arrows is not None:
        grid, jx, jy, top = arrows
        group = layer.add(dwg.g(id="field-arrows"))
        shafts, heads = [], []
        longest = 0.95 * min(grid.dx, grid.dy)
        X, Y = grid.centres()
        for x, y, a, b in zip(X.flat, Y.flat, jx.flat, jy.flat):
            m = math.hypot(a, b)
            if m < FAINT * top:
                continue
            size_, c, d = longest * math.sqrt(m / top), a / m, b / m
            head, tail = (x + 0.5 * size_ * c, y + 0.5 * size_ * d), (x - 0.5 * size_ * c, y - 0.5 * size_ * d)
            neck = (head[0] - 0.35 * size_ * c, head[1] - 0.35 * size_ * d)
            wing = 0.17 * size_
            shafts.append([tail, neck])
            heads.append([head, (neck[0] - wing * d, neck[1] + wing * c), (neck[0] + wing * d, neck[1] - wing * c)])
        group.add(dwg.path(d=drawing(shafts), fill="none", stroke="#1a202c", stroke_width=1.0 * px_))
        group.add(dwg.path(d=drawing(heads, closed=True), fill="#1a202c", stroke="none"))
    if lines:
        dwg.add(dwg.text(text, insert=(x0, -(y0 - margin - foot) - 8 * px_), font_size=f"{12 * px_:.6g}px", font_family="sans-serif",
                         fill="#333"))
    return Picture(renderer.to_string())


__all__ = ["FAINT", "MOST_LINES", "MOST_VECTORS", "STATIONS", "flow_lines"]
