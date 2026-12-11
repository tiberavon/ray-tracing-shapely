"""
Python-specific module: where the light seems to come from, as a block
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
Where the light seems to come from
===============================================================================
An eye follows the light it gets straight back, whatever bent it on the way: it
sees a lamp behind a lens where the lamp is not. `seems_from` does the same.

                 at (the lamp)          seen_from (the eye)
    axis  -------|----------------------|------->
                 each ray that passes the eye is carried straight back to here

- **Which light.** What passes the line at ``seen_from``, going the axis's way,
  within ``angle`` of it, and within the eye's width if it is given one.
- **Across**, at the lamp: how much seems to come from the lamp's own width,
  and how wide the light's origin seems. A `ShellMixer` makes every point of
  its lamp seem as wide as the whole.
- **Along**: where the light carried back is narrowest. That is the picture of
  the lamp an eye sees: in front of the lamp, or behind it.

`analysis.kohler_view.apparent_origins` is the same for a scene's light in
all, out to infinity, by a trace of its own.
===============================================================================
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional

import numpy as np

from .chain import FEW_HITS, _warn
from .flow_lines import _drawn as _scene
from .placing import _AXIS_INPUT, _MM
from .registry import block
from .types import INTEGER, JSON, NUMBER, PICTURE, TRACE, BlockTypeError, Optional_, Picture, Quantity, Trace

#: The most parts the lamp's width is cut into.
MOST_PARTS = 100
#: How many of the rays are drawn.
_RAYS = 40


def _bars(light: List[float], width: float, text: str, y: float, wide: float) -> str:
    """The light's origins over twice the lamp's width, a bar each part; the lamp's own edges dashed."""
    left, top, high = 16.0, y + 26.0, 100.0
    span = wide - 2 * left
    most, step = max(light) or 1.0, span / len(light)
    out = [f'<text x="{left}" y="{y + 16}">{text}</text>']
    out += [f'<rect x="{left + i * step:.2f}" y="{top + high * (1 - v / most):.2f}" width="{0.92 * step:.2f}" height="{high * v / most:.2f}" '
            'fill="#4a7fb5"/>' for i, v in enumerate(light)]
    out.append(f'<line x1="{left}" y1="{top + high}" x2="{left + span}" y2="{top + high}" stroke="#666"/>')
    for f, told in ((0.0, -width), (0.25, -0.5 * width), (0.5, 0.0), (0.75, 0.5 * width), (1.0, width)):
        x = left + f * span
        if f in (0.25, 0.75):
            out.append(f'<line x1="{x}" y1="{top}" x2="{x}" y2="{top + high}" stroke="#222" stroke-dasharray="5 4"/>')
        anchor = {0.0: "start", 1.0: "end"}.get(f, "middle")
        out.append(f'<text x="{x}" y="{top + high + 16}" text-anchor="{anchor}">{told:.3g}{" mm" if f == 1.0 else ""}</text>')
    return "".join(out)


@block(inputs={"trace": (TRACE, "the trace to look at"), "axis": _AXIS_INPUT,
               "seen_from": (_MM, "how far along the axis the eye is: past the lamp and what is on it"),
               "width": (_MM, "how wide the lamp is, the axis in its middle"),
               "at": (_MM, "how far along the axis the lamp is"),
               "eye": (Optional_(_MM), "how wide the eye is, the axis in its middle; without it, all the light that passes there is seen"),
               "angle": (Quantity("deg"), "only light that goes within this angle of the axis is seen: the light that leaks out at a lamp's "
                                          "sides is left out"),
               "parts": (INTEGER, "how many parts the lamp's width is cut into, to tell how evenly it seems to shine")},
       outputs={"inside": (NUMBER, "how much of the light seen seems to come from the lamp's own width: from 0 to 1"),
                "middle": (Optional_(NUMBER), "where the middle of the light's origin seems to be at the lamp, mm from the axis: plus is to "
                                              "the right of the light"),
                "wide": (Optional_(NUMBER), "how wide the light's origin seems there: the width, in mm, of an even lamp as spread out"),
                "nearest": (Optional_(NUMBER), "where along the axis, in mm, the light carried back is narrowest: where the lamp seems to "
                                               "be. Nothing for parallel light, which seems to come from far away"),
                "seen": (NUMBER, "the share of all the scene's light that is seen"),
                "parts": (JSON, "each part of the lamp's width, from its left: from and to (mm, plus is to the right of the light), and light (the mean is 1)"),
                "picture": (PICTURE, "above, some of the rays carried straight back from the eye; below, where they meet the lamp, from its "
                                     "left to its right, its edges dashed")})
def seems_from(trace: Trace, axis: Any, seen_from: float, width: float, at: float = 0.0, eye: Optional[float] = None,
               angle: float = 60.0, parts: int = 10) -> Dict[str, Any]:
    """Where the light seems to come from, seen from along an axis: each ray that passes the eye, carried straight back to the lamp.

    Args:
        trace: The trace, with its rays.
        axis: The axis looked back along, pointing the way the light goes.
        seen_from: Where the eye is, mm along it.
        width: The lamp's width, mm, about the axis.
        at: Where the lamp is, mm along it.
        eye: The eye's width, mm, about the axis; None: no ends.
        angle: The widest angle to the axis seen, degrees.
        parts: The parts of the lamp's width.

    Returns:
        ``inside``, ``middle``, ``wide``, ``nearest``, ``seen``, ``parts`` and ``picture``.

    Raises:
        BlockTypeError: An eye not past the lamp, a width, an angle or a count out of range, a trace read
            back from its folder (it keeps no rays).
    """
    if seen_from <= at:
        raise BlockTypeError(f"seems_from: seen_from is further along the axis than the lamp, got {seen_from:g} mm and {at:g} mm")
    for name, value in (("width", width), ("eye", eye)):
        if value is not None and not value > 0.0:
            raise BlockTypeError(f"seems_from: {name} is positive, got {value:g} mm")
    if not 0.0 < angle < 90.0:
        raise BlockTypeError(f"seems_from: angle is between 0 and 90 degrees, got {angle:g}")
    if not 1 <= parts <= MOST_PARTS:
        raise BlockTypeError(f"seems_from: parts is from 1 to {MOST_PARTS}, got {parts}")
    if trace.result is None:
        raise BlockTypeError("seems_from: this trace was read back from its folder, which keeps no rays: trace the scene again")
    segments = trace.result.segments
    (px, py), (ux, uy) = axis.point, axis.direction
    ends = np.array([[s.p1["x"], s.p1["y"], s.p2["x"], s.p2["y"], s.total_brightness] for s in segments], dtype=float).reshape(-1, 5)
    emitted = float(sum(v for v, s in zip(ends[:, 4], segments) if s.parent_uuid is None))
    s1, s2 = ((ends[:, i] - px) * ux + (ends[:, i + 1] - py) * uy for i in (0, 2))       # along the axis
    t1, t2 = ((ends[:, i] - px) * uy - (ends[:, i + 1] - py) * ux for i in (0, 2))       # to the right of it
    passes = (s1 <= seen_from) & (s2 > seen_from)
    slope = (t2 - t1)[passes] / (s2 - s1)[passes]
    there = t1[passes] + (seen_from - s1[passes]) * slope                                # where it passes the eye
    seen = np.abs(slope) <= math.tan(math.radians(angle))
    if eye is not None:
        seen &= np.abs(there) <= 0.5 * eye
    slope, there, light = slope[seen], there[seen], ends[passes, 4][seen]
    total = float(light.sum())
    origin = there + (at - seen_from) * slope
    if not total > 0.0:
        _warn("seems_from: no light passes the eye. The axis points the way the light goes, and seen_from is past the lamp")
    elif len(light) < FEW_HITS:
        _warn(f"seems_from: the eye sees only {len(light)} rays, so this is rough. Raise assemble's ray_density, or make the eye wider")
    if trace.result.hit_ray_limit:
        _warn("seems_from: the trace was stopped at its max_rays, so some of the light is missing here")

    def wide_of(values: np.ndarray) -> float:
        return math.sqrt(12.0 * float(np.average((values - np.average(values, weights=light)) ** 2, weights=light)))

    middle = wide = nearest = None
    inside, shape = 0.0, np.zeros(2 * parts)
    if total > 0.0:
        middle, wide = float(np.average(origin, weights=light)), wide_of(origin)
        inside = float(light[np.abs(origin) <= 0.5 * width].sum()) / total
        shape, _ = np.histogram(origin, bins=2 * parts, range=(-width, width), weights=light)
        turned = slope - np.average(slope, weights=light)
        spread = float(np.average(turned ** 2, weights=light))
        if spread > 1e-12:
            nearest = at - float(np.average(turned * origin, weights=light)) / spread
    edges = np.linspace(-0.5 * width, 0.5 * width, parts + 1)
    own, _ = np.histogram(origin, bins=edges, weights=light)
    mean = float(own.mean()) or 1.0
    pick = np.linspace(0, len(light) - 1, min(len(light), _RAYS)).round().astype(int) if len(light) else []
    back = [[[at, -float(origin[i])], [seen_from, -float(there[i])]] for i in np.argsort(there, kind="stable")[pick]] if len(light) else []
    reach = max([0.75 * width, *(abs(p[1]) for line in back for p in line if line)], default=width)
    half = min(1.1 * reach, 1.5 * (seen_from - at) + width)
    back = [[p, q] for p, q in back if max(abs(p[1]), abs(q[1])) <= half]
    margin = 0.05 * (seen_from - at)
    above = _scene(trace.scene, axis, (at - margin, seen_from, half), 480, None, None, back, "the rays, carried straight back").svg
    tall, across = (float(re.search(rf'<svg [^>]*\b{k}="([\d.]+)', above).group(1)) for k in ("height", "width"))
    frame = max(across, 480.0)
    above = re.sub(r"^.*?<svg ", f'<svg x="{(frame - across) / 2:g}" ', above, count=1, flags=re.S)
    told = (f"{inside:.0%} of the light seen seems to come from the lamp's width" if total > 0.0 else "no light is seen")
    picture = Picture(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {frame:g} {tall + 160:g}" '
                      f'width="{frame:g}" height="{tall + 160:g}" font-family="sans-serif" font-size="12" fill="#333">'
                      f'<rect width="100%" height="100%" fill="white"/>{above}{_bars(shape.tolist(), width, told, tall, frame)}</svg>')
    return {"inside": inside, "middle": middle, "wide": wide, "nearest": nearest, "seen": total / emitted if emitted else 0.0,
            "parts": [{"from": float(a), "to": float(b), "light": float(v) / mean} for a, b, v in zip(edges, edges[1:], own)],
            "picture": picture}


__all__ = ["MOST_PARTS", "seems_from"]
