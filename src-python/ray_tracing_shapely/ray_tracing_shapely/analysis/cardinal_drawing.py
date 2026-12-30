"""
Python-specific module: cardinal_drawing -- a lens's cardinal points drawn: marks and labels on any SVGRenderer
picture, and a picture of a lens with its points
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
Drawing the cardinal points
===============================================================================
- `draw_cardinal_points(renderer, points, ...)`: on a picture already
  drawn, a dashed line at P and P', a dot at N and N', a ring at F and F',
  each labelled. Points at the same place share one label ("P = N"); labels
  that would overlap go on rows of their own; a point outside the picture's
  range gets an arrow at the border and its distance. Returns what it drew.
- `draw_cardinal_diagram(curvatures, thicknesses, indices, ...)`: a picture
  of its own: the lens's surfaces to scale, its glass and the media on each
  side shaded, the axis, the points, and their values written under it.

The matrix sheet draws the same marks (`draw_matrix_sheet(...,
show_cardinal=True)`), through `draw_cardinal_points`.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

from ..core.svg_renderer import SVGRenderer
from ..optical_elements.imaging.cardinal import POINT_NAMES, CardinalPoints, cardinal_points

__all__ = ["CardinalDiagram", "FAMILIES", "draw_cardinal_diagram", "draw_cardinal_points"]

FAMILIES = ("F", "P", "N")
_LABELS = {"F": "F", "F_prime": "F′", "P": "P", "P_prime": "P′", "N": "N", "N_prime": "N′"}
_COLOURS = {"F": "#2ca02c", "P": "#d62728", "N": "#6a3d9a"}
_CHAR = 0.6                     # a character's width, in font sizes (as the renderer's estimate)


def _fmt(v: float, digits: int) -> str:
    return "0" if v == 0.0 else f"{v:.{digits}g}"


def draw_cardinal_points(renderer: SVGRenderer, points: Union[CardinalPoints, Mapping[str, float]], *,
                         z: float = 0.0, scale: float = 1.0, x_of: Optional[Callable[[float], float]] = None,
                         axis_y: float = 0.0, height: float = 1.0, show: Sequence[str] = FAMILIES,
                         font_size: float = 1.0, x_range: Optional[Tuple[float, float]] = None,
                         digits: int = 4) -> List[Dict[str, Any]]:
    """Mark and label the cardinal points on ``renderer``'s picture, in its scene coordinates.

    Args:
        renderer: The picture.
        points: A `CardinalPoints` (each from the first surface) or positions by name (``F``, ``F_prime``, ...).
        z, scale: A position is drawn at x = z + scale * position, unless ``x_of`` maps it.
        axis_y: The axis's y.
        height: The half-height of the principal planes' lines.
        show: Which families: any of "F", "P", "N".
        font_size: The labels' size; the marks are sized from it.
        x_range: The picture's x range: a point outside it gets an arrow at the border with its distance.
        digits: Significant digits of a distance written.

    Returns:
        One entry per label drawn: ``names``, ``label``, ``value`` (the position), ``x``, ``inside``, ``row``.

    Raises:
        ValueError: An unknown family in ``show``.
    """
    bad = [s for s in show if s not in FAMILIES]
    if bad:
        raise ValueError(f"show is any of {FAMILIES}, not {bad}")
    where = points.positions() if isinstance(points, CardinalPoints) else dict(points)
    fs = float(font_size)

    def x_at(v: float) -> float:
        return float(x_of(v)) if x_of is not None else float(z) + float(scale) * v

    names = [k for k in POINT_NAMES if k[0] in show and k in where and math.isfinite(where[k])]
    reach = max([abs(where[k]) for k in names] + [1.0])
    # the points at one place share a label, in the order F, P, N, unprimed first
    groups: List[List[str]] = []
    for k in sorted(names, key=lambda k: (where[k], FAMILIES.index(k[0]), k.endswith("prime"))):
        if groups and abs(where[k] - where[groups[-1][0]]) <= 1e-9 * reach:
            groups[-1].append(k)
        else:
            groups.append([k])
    lo, hi = x_range if x_range is not None else (-math.inf, math.inf)
    marks: List[Dict[str, Any]] = []
    for g in groups:
        x = x_at(where[g[0]])
        inside = lo <= x <= hi
        label = " = ".join(_LABELS[k] for k in sorted(g, key=lambda k: (FAMILIES.index(k[0]), k.endswith("prime"))))
        above = any(k[0] == "P" for k in g)
        if not inside:
            label = f"{label} at {_fmt(where[g[0]], digits)}"
        marks.append({"names": list(g), "label": label, "value": where[g[0]], "x": x, "inside": inside,
                      "above": above})
    # the marks
    for m in marks:
        if not m["inside"]:
            edge = hi if m["x"] > hi else lo
            sign = 1.0 if m["x"] > hi else -1.0
            renderer.draw_annotation_vector({"x": edge - sign * 1.6 * fs, "y": axis_y}, (sign, 0.0), 1.4 * fs,
                                            color=_COLOURS[m["names"][0][0]], arrowhead_size=0.45 * fs,
                                            stroke_width=0.12 * fs)
            m["x_label"] = edge - sign * 1.8 * fs
            m["anchor"] = "end" if sign > 0 else "start"
            continue
        m["x_label"], m["anchor"] = m["x"], "middle"
        for k in m["names"]:
            family, x = k[0], m["x"]
            colour = _COLOURS[family]
            if family == "P":
                line = renderer.dwg.line(start=(x, axis_y - height), end=(x, axis_y + height), stroke=colour,
                                         stroke_width=0.12 * fs)
                line["stroke-dasharray"] = f"{0.5 * fs:.3g},{0.3 * fs:.3g}"
                line["class"] = "cardinal-plane"
                renderer.layer_diagram_annotations.add(line)
            elif family == "N":
                dot = renderer.dwg.circle(center=(x, axis_y), r=0.28 * fs, fill=colour)
                dot["class"] = "cardinal-nodal"
                renderer.layer_diagram_annotations.add(dot)
            else:
                ring = renderer.dwg.circle(center=(x, axis_y), r=0.42 * fs, fill="none", stroke=colour,
                                           stroke_width=0.12 * fs)
                ring["class"] = "cardinal-focal"
                renderer.layer_diagram_annotations.add(ring)
    # the labels: P's above its line, the others under the axis; one that would overlap goes a row further out
    for above in (True, False):
        row_right: List[float] = []
        for m in sorted((m for m in marks if m["above"] == above), key=lambda m: m["x_label"]):
            w = len(m["label"]) * _CHAR * fs
            left = {"middle": m["x_label"] - w / 2, "start": m["x_label"], "end": m["x_label"] - w}[m["anchor"]]
            row = next((i for i, r in enumerate(row_right) if left > r + 0.4 * fs), len(row_right))
            if row == len(row_right):
                row_right.append(-math.inf)
            row_right[row] = left + w
            m["row"] = row
            if above:
                y = axis_y + height + 0.5 * fs + row * 1.25 * fs
            else:
                y = axis_y - 1.5 * fs - row * 1.25 * fs
            renderer.draw_text({"x": m["x_label"], "y": y}, m["label"], anchor=m["anchor"], font_size=fs,
                               color=_COLOURS[m["names"][0][0]])
    return [{k: m[k] for k in ("names", "label", "value", "x", "inside", "row")} for m in marks]


@dataclass(frozen=True)
class CardinalDiagram:
    """A lens drawn with its cardinal points.

    Attributes:
        svg: The drawing.
        points: The points (`cardinal.CardinalPoints`).
        marks: What `draw_cardinal_points` drew (one entry per label).
        semi_diameter: The surfaces' semi-diameter drawn.
        window: The x range drawn, from the first surface.
    """

    svg: str
    points: CardinalPoints
    marks: Tuple[Dict[str, Any], ...]
    semi_diameter: float
    window: Tuple[float, float]

    def _repr_svg_(self) -> str:
        return self.svg

    def to_dict(self) -> Dict[str, Any]:
        """Its numbers as JSON (the SVG left out)."""
        return {"points": self.points.to_dict(), "marks": list(self.marks), "semi_diameter": self.semi_diameter,
                "window": list(self.window)}


def _sag(c: float, h: float) -> float:
    return 0.0 if c == 0.0 else c * h * h / (1.0 + math.sqrt(max(0.0, 1.0 - c * c * h * h)))


def _semi(curvatures: Sequence[float], thicknesses: Sequence[float], cp: CardinalPoints) -> float:
    """A semi-diameter that keeps every surface a cap and every glass at least a twentieth of its gap thick at the
    edge."""
    radii = [abs(1.0 / c) for c in curvatures if c != 0.0]
    h = 0.8 * max(cp.length, 0.3 * abs(cp.focal_length))
    if radii:
        h = min(h, 0.9 * min(radii))
    for _ in range(60):
        ok = all(t + _sag(curvatures[i + 1], h) - _sag(curvatures[i], h) >= 0.05 * abs(t)
                 for i, t in enumerate(thicknesses))
        if ok:
            break
        h *= 0.9
    return h


def draw_cardinal_diagram(curvatures: Sequence[float], thicknesses: Sequence[float], indices: Sequence[float], *,
                          semi_diameter: Optional[float] = None, show: Sequence[str] = FAMILIES,
                          window: Optional[Tuple[float, float]] = None, width: float = 900.0,
                          title: Optional[str] = None, digits: int = 4) -> CardinalDiagram:
    """Draw a lens to scale with its cardinal points, the media on each side shaded and the values written under.

    Args:
        curvatures, thicknesses, indices: The lens, as `cardinal.cardinal_points` takes it.
        semi_diameter: The surfaces' half-height drawn (default: from the lens, a cap on each surface).
        show: Which families: any of "F", "P", "N".
        window: The x range to draw, from the first surface (default: the lens and every point, up to three lens
            sizes either side; a point beyond is an arrow at the border).
        width: The drawing's width in pixels; everything is sized from it.
        title: A title on top.
        digits: Significant digits of the values written.

    Raises:
        ValueError: Lengths that do not agree, an unknown family; CardinalError an afocal lens.
    """
    c = [float(v) for v in curvatures]
    t = [float(v) for v in thicknesses]
    n = [float(v) for v in indices]
    cp = cardinal_points(c, t, n)
    h = float(semi_diameter) if semi_diameter is not None else _semi(c, t, cp)
    L = cp.length
    shown = [v for k, v in cp.positions().items() if k[0] in show]
    if window is None:
        size = max(L, 2.0 * h)
        lo = max(min(shown + [0.0]), -3.0 * size)
        hi = min(max(shown + [L]), L + 3.0 * size)
        pad = 0.08 * (hi - lo) + 0.1 * size
        lo, hi = lo - pad, hi + pad
    else:
        lo, hi = (float(v) for v in window)
    W = float(width)
    fs = W / 70.0
    margin = 0.05 * W
    k = (W - 2 * margin) / max(hi - lo, 1e-12)
    half = h * k
    top = 3.2 * fs if title else 1.2 * fs
    above_room, below_room = 4.5 * fs, 4.5 * fs
    values = [f"{_LABELS[q]} = {_fmt(v, digits)}" for q, v in cp.positions().items() if q[0] in show]
    lines = [";  ".join(values),
             f"focal length 1/power = {_fmt(cp.focal_length, digits)};  P′ to F′ = n′/power = "
             f"{_fmt(cp.rear_focal_length, digits)};  back focal distance = {_fmt(cp.back_focal_distance, digits)}"]
    lines += cp.reading()
    lines.append("distances from the first surface, positive to the right")
    axis_down = top + above_room + 1.15 * half
    H = axis_down + 1.15 * half + below_room + (len(lines) + 0.5) * 1.5 * fs
    r = SVGRenderer(width=W, height=H, viewbox=(0, 0, W, H), metadata_level="standard")
    ay = H - axis_down

    def X(v: float) -> float:
        return margin + (v - lo) * k

    if title:
        r.draw_text({"x": W / 2, "y": H - 0.8 * fs}, title, anchor="middle", valign="top", font_size=1.4 * fs,
                    font_weight="bold")
    vertex = [0.0]
    for th in t:
        vertex.append(vertex[-1] + th)

    def surface_path(i: int, top_first: bool) -> List[Dict[str, Any]]:
        xe = X(vertex[i] + _sag(c[i], h))
        ends = [{"x": xe, "y": ay + half, "arc": False}, {"x": xe, "y": ay - half, "arc": False}]
        if not top_first:
            ends.reverse()
        if c[i] == 0.0:
            return ends
        return [ends[0], {"x": X(vertex[i]), "y": ay, "arc": True}, ends[1]]

    # the media: in front and behind out to the border, glass between the surfaces
    for i in range(len(n)):
        if n[i] == 1.0:
            continue
        if i == 0:
            path = [{"x": X(lo), "y": ay + half, "arc": False}] + surface_path(0, True) + \
                   [{"x": X(lo), "y": ay - half, "arc": False}]
            fill, opacity, where = "#6baed6", 0.18, (X(lo) + X(0.0)) / 2
        elif i == len(n) - 1:
            path = surface_path(i - 1, False) + [{"x": X(hi), "y": ay + half, "arc": False},
                                                 {"x": X(hi), "y": ay - half, "arc": False}]
            fill, opacity, where = "#6baed6", 0.18, (X(vertex[-1]) + X(hi)) / 2
        else:
            path = surface_path(i - 1, True) + surface_path(i, False)
            fill, opacity, where = "#9ecae1", 0.45, None
        r.draw_glass_path(path, fill=fill, fill_opacity=opacity, stroke="none", stroke_width=0)
        if where is not None:
            r.draw_text({"x": where, "y": ay - half - 1.2 * fs}, f"n = {n[i]:g}", anchor="middle",
                        font_size=0.85 * fs, color="#08519c")
    # the surfaces, sampled
    for i, ci in enumerate(c):
        pts = [{"x": X(vertex[i] + _sag(ci, y)), "y": ay + y * k} for y in
               (h * (j / 24.0 - 1.0) * 1.0 for j in range(49))]
        r.draw_polyline(pts, color="#08519c", stroke_width=0.16 * fs)
    r.draw_centerline_segment({"x": X(lo), "y": ay}, {"x": X(hi), "y": ay}, id_str="axis", stroke_width=0.06 * fs)
    marks = draw_cardinal_points(r, cp, x_of=X, axis_y=ay, height=1.08 * half, show=show, font_size=fs,
                                 x_range=(X(lo), X(hi)), digits=digits)
    y0 = ay - 1.15 * half - below_room
    for j, line in enumerate(lines):
        r.draw_text({"x": margin, "y": y0 - j * 1.5 * fs}, line, font_size=0.9 * fs)
    return CardinalDiagram(svg=r.to_string(), points=cp, marks=tuple(marks), semi_diameter=h, window=(lo, hi))
