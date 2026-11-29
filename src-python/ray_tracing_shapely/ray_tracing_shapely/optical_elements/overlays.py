"""
Python-specific module: parameter overlays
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
PARAMETER OVERLAYS -- what a designed element's argument did, drawn on it
===============================================================================
A designed element's arguments are numbers whose meaning is in its
construction: an RR lens's seed angle is a point on a hyperbola, its etendue
the hyperbolas' shape, its points per section the first points of each
surface. A class that can show this defines

    def parameter_overlays(self) -> Dict[str, dict]

returning, for each argument it can draw, an overlay made with `Overlay`:
a caption, and shapes in scene coordinates (y up), taken from what the
construction computed and kept. An argument with nothing to draw is left
out. The overlay is a view's to draw over the element (the scene builder
shows one at a time, from a button by the argument); it is never saved and
never traced.

Shapes (JSON):

- ``{"kind": "point", "at": [x, y], "label"?, "style"}``: a marked point.
- ``{"kind": "line", "points": [[x, y], ...], "style", "arrow"?, "label"?}``:
  a polyline; ``arrow`` puts an arrowhead at its last point.

Styles: ``"key"`` (what the argument sets), ``"ray"`` (a design ray),
``"normal"`` (a surface normal), ``"locus"`` (a curve a point is chosen on),
``"guide"`` (a reference: an axis, a direction, a dimension), ``"faint"``
(context: the points grown from the key ones).
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

Point = Tuple[float, float]


def _xy(p: Any) -> List[float]:
    p = getattr(p, "p", p)                     # an SMSPoint, or a point
    return [float(p[0]), float(p[1])]


class Overlay:
    """One argument's overlay: a caption and its shapes, built by chaining."""

    def __init__(self, caption: str) -> None:
        self.caption = caption
        self.shapes: List[Dict[str, Any]] = []

    def point(self, at: Any, label: Optional[str] = None, style: str = "key") -> "Overlay":
        shape = {"kind": "point", "at": _xy(at), "style": style}
        if label:
            shape["label"] = label
        self.shapes.append(shape)
        return self

    def points(self, pts: Iterable[Any], style: str = "key", labels: bool = False) -> "Overlay":
        for i, p in enumerate(pts):
            self.point(p, str(i) if labels else None, style)
        return self

    def line(self, pts: Sequence[Any], style: str = "guide", arrow: bool = False,
             label: Optional[str] = None) -> "Overlay":
        shape: Dict[str, Any] = {"kind": "line", "points": [_xy(p) for p in pts], "style": style}
        if arrow:
            shape["arrow"] = True
        if label:
            shape["label"] = label
        self.shapes.append(shape)
        return self

    def ray(self, pts: Sequence[Any], label: Optional[str] = None) -> "Overlay":
        return self.line(pts, "ray", arrow=True, label=label)

    def normal(self, at: Any, direction: Point, length: float) -> "Overlay":
        """A surface normal at a point, both ways, as long as `length` each side."""
        (x, y), (dx, dy) = _xy(at), direction
        d = math.hypot(dx, dy) or 1.0
        dx, dy = dx / d * length, dy / d * length
        return self.line([(x - dx, y - dy), (x + dx, y + dy)], "normal")

    def curve(self, f: Callable[[float], Point], t0: float, t1: float, box: Sequence[float],
              style: str = "locus", samples: int = 360) -> "Overlay":
        """A parametric curve sampled from t0 to t1, kept inside `box` (xmin, ymin, xmax, ymax)
        and broken where it leaves it or jumps (a hyperbola's branches)."""
        xmin, ymin, xmax, ymax = box
        jump = 0.25 * math.hypot(xmax - xmin, ymax - ymin)
        run: List[Point] = []
        for i in range(samples + 1):
            try:
                p = f(t0 + (t1 - t0) * i / samples)
            except (ZeroDivisionError, ValueError):
                p = None
            inside = p is not None and all(map(math.isfinite, p)) and xmin <= p[0] <= xmax and ymin <= p[1] <= ymax
            if not inside or (run and math.dist(run[-1], p) > jump):
                if len(run) > 1:
                    self.line(run, style)
                run = [p] if inside else []
                continue
            run.append(p)
        if len(run) > 1:
            self.line(run, style)
        return self

    def as_dict(self) -> Dict[str, Any]:
        return {"caption": self.caption, "shapes": self.shapes}


def extent(points: Iterable[Any], grow: float = 0.0) -> Tuple[float, float, float, float]:
    """The box around some points, grown by `grow` times its diagonal each side."""
    xs, ys = zip(*(_xy(p) for p in points))
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    g = grow * math.hypot(xmax - xmin, ymax - ymin)
    return (xmin - g, ymin - g, xmax + g, ymax + g)


def size_of(box: Sequence[float]) -> float:
    """A length for normals and arrows: a tenth of the box's diagonal."""
    return 0.1 * math.hypot(box[2] - box[0], box[3] - box[1])


def outline_overlay(obj: Any) -> Overlay:
    """The `edges` argument: the polyline through the designed points under the spline drawn."""
    o = Overlay('edges: "spline" draws each designed surface as one smooth curve through its '
                'points, with their normals; "polyline" joins the same points with straight '
                'segments. The straight segments are drawn dashed, the points marked.')
    vertices = list(getattr(obj, "polyline_vertices", []))
    if vertices:
        o.line(vertices + vertices[:1], "guide")
        o.points(vertices, "faint")
    return o


def edge_bundles(o: Overlay, targets: Sequence[Any], directions: Sequence[Point], length: float) -> Overlay:
    """An edge bundle per direction: parallel arrows along it, `length` long, each ending at one
    of the targets (points on the surface the bundle falls on)."""
    for (dx, dy) in directions:
        d = math.hypot(dx, dy) or 1.0
        dx, dy = dx / d, dy / d
        for p in targets:
            x, y = _xy(p)
            o.line([(x - length * dx, y - length * dy), (x, y)], "ray", arrow=True)
    return o


__all__ = ["Overlay", "edge_bundles", "extent", "outline_overlay", "size_of"]
