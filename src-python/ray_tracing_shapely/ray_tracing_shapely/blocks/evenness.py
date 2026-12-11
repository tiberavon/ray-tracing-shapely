"""
Python-specific module: block evenness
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
How even the light on a detector is, as a block
===============================================================================
    trace --> detector_reading      (how much light)
        +---> evenness              (how it lies along the detector)

`evenness` cuts a detector's length into equal parts, adds up each one's
light, and compares them: the darkest over the brightest, the spread about the
mean, and a picture.

- **Too few rays make any light look uneven**, and the more so the more parts
  it is cut into: each part's light is a count of rays, and the darkest of ten
  is picked out of ten. So it warns when its parts were met by few.
- **Only the light that lands is compared.** A detector lit evenly by a tenth
  of the light is even: how much lands is `detector_reading`'s to tell.
===============================================================================
"""

from __future__ import annotations

import math
import warnings
from typing import Any, Dict, List

from .chain import _detectors
from .registry import block
from .types import INTEGER, JSON, NUMBER, PICTURE, TEXT, TRACE, BlockTypeError, BlockWarning, Optional_, Picture, Trace

#: A part met by fewer rays than this, on average, is too rough to compare: it is warned about.
FEW_HITS_PER_PART = 30
#: And one met in fewer places than this: a source's rays start from few places, and may be pictured in as few.
FEW_PLACES_PER_PART = 4
#: The most parts: a picture with more is a smear.
MOST_PARTS = 200


def _warn(message: str) -> None:
    warnings.warn(f"evenness: {message}", BlockWarning, stacklevel=3)


def _drawn(light: List[float], length: float, text: str, round_: bool = False) -> Picture:
    """Each part's light as a bar, with a dashed line at the mean (``light`` is relative to it)."""
    left, top, wide, high = 46, 30, 420, 150
    floor, most = min(0.0, *light), max(1.0, *light) * 1.05
    scale = high / (most - floor)

    def y(value: float) -> float:
        return top + (most - value) * scale

    step, out = wide / len(light), []
    gap = min(2.0, 0.15 * step)
    for i, value in enumerate(light):
        out.append(f'<rect x="{left + i * step + gap / 2:.2f}" y="{min(y(value), y(0)):.2f}" width="{step - gap:.2f}" '
                   f'height="{abs(value) * scale:.2f}" fill="#4a7fb5"/>')
    end = left + wide
    return Picture(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {end + 24} {top + high + 44}" width="{end + 24}" '
        f'height="{top + high + 44}" font-family="sans-serif" font-size="12" fill="#333">'
        f'<rect width="100%" height="100%" fill="white"/><text x="{left}" y="18" font-size="13">{text}</text>'
        + "".join(out) +
        f'<line x1="{left}" y1="{y(0):.2f}" x2="{end}" y2="{y(0):.2f}" stroke="#666"/>'
        f'<line x1="{left}" y1="{y(1):.2f}" x2="{end}" y2="{y(1):.2f}" stroke="#222" stroke-dasharray="5 4"/>'
        f'<text x="{left - 6}" y="{y(1) + 4:.2f}" text-anchor="end">mean</text>'
        f'<text x="{left - 6}" y="{y(0) + 4:.2f}" text-anchor="end">0</text>'
        f'<text x="{left}" y="{top + high + 18}">{"0°" if round_ else "p1"}</text>'
        f'<text x="{(left + end) / 2}" y="{top + high + 34}" text-anchor="middle">{"round" if round_ else "along"} the detector, {length:.4g} mm</text>'
        f'<text x="{end}" y="{top + high + 18}" text-anchor="end">{"360°" if round_ else "p2"}</text></svg>')


@block(inputs={"trace": (TRACE, "the trace it is in"), "detector": (TEXT, "the detector's name"),
               "parts": (INTEGER, "how many equal parts the detector's length is cut into. More parts show finer "
                                  "unevenness, and need more rays")},
       outputs={"evenness": (NUMBER, "the darkest part's light over the brightest's: 1 is perfectly even, 0 has a dark part"),
                "variation": (Optional_(NUMBER), "how far the parts stray from their mean, as a part of it (rms): 0 is perfectly even. "
                                            "Nothing with no light"),
                "parts": (JSON, "each part, from p1 to p2 (a round detector's: round it counter-clockwise from its rightmost point): from and to (mm), light (the mean is 1), and rays (how many met it)"),
                "picture": (PICTURE, "each part's light, as a bar; the dashed line is the mean")})
def evenness(trace: Trace, detector: str, parts: int = 10) -> Dict[str, Any]:
    """How even the light is along a detector: its parts compared, and a picture of them.

    Only the light that lands on it is compared; how much that is, `detector_reading` tells.
    Warns (`BlockWarning`) when no light reached it, or the parts were met by too few rays to tell.

    Args:
        trace: The trace the detector is in, with its rays.
        detector: The detector's name.
        parts: How many equal parts its length is cut into.

    Returns:
        ``evenness``, ``variation``, ``parts`` and ``picture``.

    Raises:
        BlockTypeError: An unknown detector, a number of parts out of range, a trace read back from its
            folder (it keeps no rays).
    """
    if detector not in trace.readings:
        raise BlockTypeError(f"evenness: no detector named {detector!r}; "
                             f"detectors: {', '.join(sorted(trace.readings)) or 'none'}")
    if not 2 <= parts <= MOST_PARTS:
        raise BlockTypeError(f"evenness: parts is from 2 to {MOST_PARTS}, got {parts}")
    if trace.result is None:
        raise BlockTypeError("evenness: this trace was read back from its folder, which keeps no rays: trace the scene again")
    det = next(d for d in _detectors(trace.scene) if d.name == detector)
    length, round_ = det.length, hasattr(det, "radius")
    light, rays, places = [0.0] * parts, [0] * parts, set()
    for hit in trace.result.detector_hits.get(det.uuid, []):
        i = min(max(int(hit["position"] / length * parts), 0), parts - 1)
        light[i] += det._counted(hit["sign"]) * hit["brightness_total"]
        rays[i] += 1
        places.add(round(hit["position"] / length, 6))
    mean, met = sum(light) / parts, sum(rays)
    dark = abs(mean) * parts <= 1e-12 * sum(abs(v) for v in light)     # no light, or as much one way as the other
    relative = [0.0] * parts if dark else [v / mean for v in light]    # over the mean, so a detector lit from its back compares the same
    if dark:
        _warn(f"no light to compare on {detector!r}: none reached it, or as much crosses it one way as the other")
    elif met < FEW_HITS_PER_PART * parts:
        _warn(f"{detector!r} was met by {met} rays, about {met / parts:.0f} for each of its {parts} parts: too few to tell, and the "
              "light looks less even than it is. Raise assemble's ray_density, or use fewer parts")
    elif len(places) < FEW_PLACES_PER_PART * parts:
        _warn(f"all the rays that met {detector!r} met it in {len(places)} places, too few for {parts} parts, and the light looks less "
              "even than it is. Raise assemble's ray_density, or use fewer parts")
    even = 0.0 if dark else max(0.0, min(relative)) / max(relative)
    variation = None if dark else math.sqrt(sum((v - 1.0) ** 2 for v in relative) / parts)
    told = "no light" if dark else f"evenness {even:.2f}, variation {variation:.0%}"
    return {"evenness": even, "variation": variation,
            "parts": [{"from": length * i / parts, "to": length * (i + 1) / parts, "light": relative[i], "rays": rays[i]}
                      for i in range(parts)],
            "picture": _drawn(relative, length, told, round_)}


__all__ = ["FEW_HITS_PER_PART", "FEW_PLACES_PER_PART", "MOST_PARTS", "evenness"]
