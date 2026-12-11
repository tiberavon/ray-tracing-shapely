"""
Python-specific module: the points of a glass's curves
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
The points of a glass's curves
===============================================================================
A free-form face is a curve through points, and `SculptedGlass` edits it one
point at a time, by its face's name and its number. `curve_points` lists them:
for each such face, its points that can be moved, where each is and which way
is out of the glass there, as numbers and as a numbered picture.

An end of a face is a corner, shared with the next: it cannot be moved, and
is not listed. A glass with no such face is refused.
===============================================================================
"""

from __future__ import annotations

from typing import Any, Dict, List
from xml.sax.saxutils import escape

from .placing import _outline
from .registry import block
from .types import JSON, PICTURE, SCENE_ENTRY, BlockTypeError, Picture

#: The picture's longer side, pixels, and the least room between two numbers.
SIZE, ROOM = 640.0, 22.0


def _picture(outline: List[Any], faces: Dict[str, Any]) -> Picture:
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    k = (SIZE - 80) / max(max(xs) - min(xs), max(ys) - min(ys))
    wide, high = (max(xs) - min(xs)) * k + 80, (max(ys) - min(ys)) * k + 80

    def at(p: Any) -> Any:
        return 40 + (p[0] - min(xs)) * k, 40 + (max(ys) - p[1]) * k
    out = ['<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in map(at, outline))
           + '" fill="#e8f1f8" stroke="#567" stroke-width="1"/>']
    for name, face in faces.items():
        told = None                                   # where the last number was written
        points = face["points"]
        for i, p in enumerate(points):
            x, y = at(p["point"])
            nx, ny = p["outward"][0], -p["outward"][1]
            first, last = i == 0, i == len(points) - 1
            end = at(points[-1]["point"])
            near = (told is not None and (x - told[0]) ** 2 + (y - told[1]) ** 2 < ROOM ** 2
                    or not last and (x - end[0]) ** 2 + (y - end[1]) ** 2 < ROOM ** 2)
            said = first or last or not near
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{3 if said else 1.5}" fill="#c33"/>')
            if said:
                told = (x, y)
                out.append(f'<text x="{x + 12 * nx:.1f}" y="{y + 12 * ny + 4:.1f}" text-anchor="middle">{p["index"]}</text>')
        x, y = at(points[len(points) // 2]["point"])
        nx, ny = points[len(points) // 2]["outward"][0], -points[len(points) // 2]["outward"][1]
        out.append(f'<text x="{x + 28 * nx:.1f}" y="{y + 28 * ny + 4:.1f}" text-anchor="middle" font-weight="600" font-size="13">'
                   f'{escape(name)}</text>')
    return Picture(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide:.0f} {high:.0f}" width="{wide:.0f}" height="{high:.0f}" '
                   'style="max-width:100%;height:auto" font-family="sans-serif" font-size="11" fill="#222">'
                   '<rect width="100%" height="100%" fill="white"/>' + "".join(out) + "</svg>")


@block(inputs={"entry": (SCENE_ENTRY, "the glass: one to be the base of a SculptedGlass, or a SculptedGlass")},
       outputs={"points": (JSON, "for each curved face, by its name: how many points can be moved, and for each its index, where "
                                 "it is in mm, and the way out of the glass there"),
                "picture": (PICTURE, "the glass, its points dotted and some of them numbered")})
def curve_points(entry: Dict[str, Any]) -> Dict[str, Any]:
    """Which point of a glass's curves is which: the face and the index an edit of a SculptedGlass names.

    Raises:
        BlockTypeError: An element that is no glass, or a glass with no curve through points.
    """
    from ..analysis.first_order import _label  # noqa: PLC0415
    from ..analysis.glass_geometry import outline_coords  # noqa: PLC0415
    from ..core.glass_spans import glass_spans  # noqa: PLC0415
    glass = _outline(entry, "curve_points")
    faces: Dict[str, Any] = {}
    for span in glass_spans(glass.path):
        if span.kind != "spline":
            continue
        rows = []
        for i, p in list(enumerate(span.shape.points))[1:-1]:
            nx, ny = span.outward_normal_at(p)
            rows.append({"index": i, "point": [float(p[0]), float(p[1])], "outward": [float(nx), float(ny)]})
        if rows:
            faces[_label(glass, span.index) or str(span.index)] = {"count": len(rows), "points": rows}
    if not faces:
        kind = entry.get("recipe") or entry["object"]["type"]
        raise BlockTypeError(f"curve_points: a {kind} has no curve through points: a SculptedGlass cannot edit it")
    return {"points": faces, "picture": _picture(outline_coords(glass.path), faces)}


__all__ = ["curve_points"]
