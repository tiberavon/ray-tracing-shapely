"""
Python-specific module: field layer -- the vector flux drawn: its half-angle, its arrows, its zones, its flow lines, a disturbance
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
PYTHON-SPECIFIC MODULE: field layer
===============================================================================
A Lambertian field (`vector_flux.LambertianSegments`) drawn as one more layer
of an `SVGRenderer`'s drawing (``layer-field``, under the sculpt layer):

- **The half-angle background**: a cell per grid point, coloured by
  |**J**|/2n on the sequential scale, 0 to 1. With one window of light it is
  sin θ, θ the half-angle of the light there (Chaves eq. 5.23, 5.39).
- **Arrows**: **J** on a coarser grid, each scaled to the largest.
- **Zone boundaries**: between neighbouring cells whose zones differ (the
  edges bounding the light, `vector_flux.zone`): where the field changes law
  (Chaves Figs. 4.41-4.42, 5.20).
- **Flow lines**: polylines, from `flow_lines_by_etendue`'s cut (equal
  etendue between neighbours) or any `FlowLine`.
- **A disturbance** (`measured_field.mirror_disturbance`): each cell inside
  its region coloured by the measured field's difference from the design, in
  units of the noise, on the sculpt layer's fixed residual scale (green at 0,
  amber at 1, red at 10).

Every element carries what it stands for and the value its colour shows
(`KB6`): ``data-sin`` (a background cell), ``data-jx``/``data-jy``/
``data-magnitude`` (an arrow), ``data-zones`` (a boundary: the two zones,
``|``-separated, each its edges ``+``-joined), ``data-line``/``data-etendue``
(a flow line), ``data-ratio`` (a disturbance cell), so a caller that cannot
see the colours reads the numbers.

The field is evaluated on the grid at once (`vector_flux.vector_flux_grid`).
The zones are found point by point, on the background's cells.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Sequence, Tuple

XY = Tuple[float, float]
Box = Tuple[float, float, float, float]


def _layer(renderer: Any) -> Any:
    if not hasattr(renderer, "layer_field"):
        renderer.layer_field = renderer.dwg.add(renderer.dwg.g(
            id="layer-field", transform="scale(1, -1)",
            **{"inkscape:groupmode": "layer", "inkscape:label": "Field"}))
    return renderer.layer_field


def _pt(p: XY) -> XY:
    return (round(p[0], 9), round(p[1], 9))


def _zone_text(z: Sequence[str]) -> str:
    return "+".join(z) if z else "-"


def draw_field_layer(renderer: Any, field: Any, box: Box, *, cells: Tuple[int, int] = (48, 32),
                     background: bool = True, arrows: Optional[Tuple[int, int]] = (16, 11), zones: bool = True,
                     lines: Optional[Any] = None, disturbance: Optional[Any] = None,
                     pixel: Optional[float] = None) -> Dict[str, int]:
    """Draw a field onto ``renderer`` (an `SVGRenderer`) over ``box`` = (xmin, ymin, xmax, ymax).

    Args:
        renderer: The drawing.
        field: A `vector_flux.LambertianSegments`.
        box: Where to draw it.
        cells: The background's cells, (nx, ny); also where the zones are found.
        background: Draw the half-angle background.
        arrows: The arrows' grid, (nx, ny), or None for none.
        zones: Draw the zone boundaries.
        lines: Flow lines: an `EtendueCut` (its lines, with the etendue from the cut's first end
            to each), or a sequence of `FlowLine`.
        disturbance: A `measured_field.Disturbance` with its map, drawn cell by cell.
        pixel: One screen pixel in scene units (stroke widths); the renderer's view if not given.

    Returns:
        How many of each element were drawn: ``{"background", "arrows", "zones", "lines",
        "disturbance"}``.
    """
    import numpy as np  # noqa: PLC0415
    from .sculpt_layer import residual_color, sequential_color  # noqa: PLC0415
    from .vector_flux import FieldError, vector_flux_grid, zone  # noqa: PLC0415
    x0, y0, x1, y1 = box
    if not (x1 > x0 and y1 > y0):
        raise FieldError(f"a box is (xmin, ymin, xmax, ymax) with xmax > xmin and ymax > ymin, got {box}")
    px = pixel if pixel is not None else renderer.user_viewbox[2] / renderer.width
    dwg, layer = renderer.dwg, _layer(renderer)
    counts = {"background": 0, "arrows": 0, "zones": 0, "lines": 0, "disturbance": 0}
    nx, ny = cells
    dx, dy = (x1 - x0) / nx, (y1 - y0) / ny
    X, Y = np.meshgrid(x0 + (np.arange(nx) + 0.5) * dx, y0 + (np.arange(ny) + 0.5) * dy)
    if background:
        group = layer.add(dwg.g(id="field-half-angle", opacity=0.75))      # the scene's objects show through
        group["shape-rendering"] = "crispEdges"                             # no seams between cells
        jx, jy = vector_flux_grid(field, X, Y)
        sin = np.hypot(jx, jy) / (2.0 * field.n)
        for i in range(ny):
            for j in range(nx):
                v = sin[i, j]
                if not math.isfinite(v):
                    continue
                r = dwg.rect(insert=_pt((x0 + j * dx, y0 + i * dy)), size=(dx, dy), fill=sequential_color(min(v, 1.0)),
                             stroke="none")
                r["class"] = "field-half-angle"
                r["data-sin"] = f"{v:.6g}"
                group.add(r)
                counts["background"] += 1
    if zones:
        group = layer.add(dwg.g(id="field-zones"))
        z = [[None] * nx for _ in range(ny)]
        for i in range(ny):
            for j in range(nx):
                try:
                    z[i][j] = zone(field, (float(X[i, j]), float(Y[i, j])))
                except FieldError:
                    z[i][j] = None
        for i in range(ny):
            for j in range(nx):
                for di, dj in ((0, 1), (1, 0)):
                    k, m = i + di, j + dj
                    if k >= ny or m >= nx or z[i][j] is None or z[k][m] is None or z[i][j] == z[k][m]:
                        continue
                    if dj:                                   # the shared vertical cell edge
                        xe = x0 + (j + 1) * dx
                        a, b = (xe, y0 + i * dy), (xe, y0 + (i + 1) * dy)
                    else:
                        ye = y0 + (i + 1) * dy
                        a, b = (x0 + j * dx, ye), (x0 + (j + 1) * dx, ye)
                    seg = dwg.line(start=_pt(a), end=_pt(b), stroke="#1a202c", stroke_width=1.2 * px)
                    seg["class"] = "field-zone-boundary"
                    seg["data-zones"] = f"{_zone_text(z[i][j])}|{_zone_text(z[k][m])}"
                    group.add(seg)
                    counts["zones"] += 1
    if arrows is not None:
        group = layer.add(dwg.g(id="field-arrows"))
        ax_n, ay_n = arrows
        adx, ady = (x1 - x0) / ax_n, (y1 - y0) / ay_n
        AX, AY = np.meshgrid(x0 + (np.arange(ax_n) + 0.5) * adx, y0 + (np.arange(ay_n) + 0.5) * ady)
        jx, jy = vector_flux_grid(field, AX, AY)
        mag = np.hypot(jx, jy)
        top = np.nanmax(mag) if np.isfinite(mag).any() else 0.0
        length = 0.8 * min(adx, ady)
        for i in range(ay_n):
            for j in range(ax_n):
                m = mag[i, j]
                if not math.isfinite(m) or m <= 0.0 or top <= 0.0:
                    continue
                s = length * m / top
                ux, uy = jx[i, j] / m, jy[i, j] / m
                cx, cy = float(AX[i, j]), float(AY[i, j])
                tail, head = (cx - 0.5 * s * ux, cy - 0.5 * s * uy), (cx + 0.5 * s * ux, cy + 0.5 * s * uy)
                g = dwg.g(class_="field-arrow")
                g["data-jx"], g["data-jy"], g["data-magnitude"] = f"{jx[i, j]:.6g}", f"{jy[i, j]:.6g}", f"{m:.6g}"
                g.add(dwg.line(start=_pt(tail), end=_pt(head), stroke="#2d3748", stroke_width=1.0 * px))
                hl = 0.3 * s
                for turn in (2.6, -2.6):                   # the head's two barbs
                    cs, sn = math.cos(turn), math.sin(turn)
                    g.add(dwg.line(start=_pt(head), end=_pt((head[0] + hl * (ux * cs - uy * sn),
                                                             head[1] + hl * (ux * sn + uy * cs))),
                                   stroke="#2d3748", stroke_width=1.0 * px))
                group.add(g)
                counts["arrows"] += 1
    if lines is not None:
        group = layer.add(dwg.g(id="field-lines"))
        flow = list(getattr(lines, "lines", lines))
        etendue = list(getattr(lines, "etendue", [None] * len(flow)))
        for k, (line, u) in enumerate(zip(flow, etendue)):
            pts = [_pt(tuple(p)) for p in line.points]
            if len(pts) < 2:
                continue
            pl = dwg.polyline(pts, fill="none", stroke="#c05621", stroke_width=1.4 * px)
            pl["class"] = "field-line"
            pl["data-line"] = str(k)
            if u is not None:
                pl["data-etendue"] = f"{u:.6g}"
            group.add(pl)
            counts["lines"] += 1
    if disturbance is not None and getattr(disturbance, "map", None) is not None:
        group = layer.add(dwg.g(id="field-disturbance"))
        g_ = disturbance.grid
        for i in range(g_.ny):
            for j in range(g_.nx):
                v = disturbance.map[i, j]
                if not math.isfinite(v):
                    continue
                cx0, cy0, cx1, cy1 = g_.cell_box(i, j)
                r = dwg.rect(insert=_pt((cx0, cy0)), size=(cx1 - cx0, cy1 - cy0), fill=residual_color(v),
                             fill_opacity=0.6, stroke="none")
                r["class"] = "field-disturbance"
                r["data-ratio"] = f"{v:.4g}"
                group.add(r)
                counts["disturbance"] += 1
    return counts


__all__ = ["draw_field_layer"]
