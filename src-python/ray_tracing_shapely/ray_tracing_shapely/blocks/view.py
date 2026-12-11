"""
Python-specific module: block scene view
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
A scene seen, as a block
===============================================================================
    assemble ---------> scene_view
        +--> trace ------^           (its rays, if given)

A graph of blocks says what is joined to what, not where things are.
`scene_view` draws the scene: every object, and some of the rays, as a
`picture`. On the graph canvas its node shows it.

- **Which rays.** The trace's, if one is wired; else a quick trace of its own,
  of a copy. A trace made to measure has too many to draw, so ``rays`` of
  those its sources launched are drawn, evenly spread, each whole: with all
  the reflections and refractions it led to. The brightest is drawn at full
  strength.
- **Nothing is changed.** The scene is drawn from a copy.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, List, Optional

from .registry import block
from .types import BOOL, INTEGER, PICTURE, SCENE, TEXT, TRACE, BlockTypeError, Optional_, Picture, Trace

#: The most segments `scene_view` traces by itself.
QUICK_SEGMENTS = 5000
_GOLDEN = (math.sqrt(5.0) - 1.0) / 2.0


def _some_rays(segments: List[Any], rays: int) -> List[Any]:
    """The segments of ``rays`` of the launched rays, evenly spread, each with all it led to."""
    launched = [s for s in segments if s.parent_uuid is None]
    roots = [s.uuid for s in launched]
    if rays >= len(roots):
        return list(segments)
    if rays <= 0:
        return []
    places = {(round(s.p1["x"], 9), round(s.p1["y"], 9)) for s in launched}
    ways = {round(math.atan2(s.p2["y"] - s.p1["y"], s.p2["x"] - s.p1["x"]), 9) for s in launched}
    # a fan of directions from each of many places: an even step would meet the same direction at every place
    uneven = 1 < len(places) < len(roots) and 1 < len(ways) < len(roots)
    kept = {roots[int((k + ((k * _GOLDEN) % 1.0 if uneven else 0.5)) * len(roots) / rays)] for k in range(rays)}
    out = []
    for s in segments:                                # a segment comes after the one it came from
        if s.uuid in kept or s.parent_uuid in kept:
            kept.add(s.uuid)
            out.append(s)
    return out


def _in_sight(segments: List[Any]) -> List[Any]:
    """The same segments, the brightest one launched at 1. A ray is drawn as faint as it is bright, and a dense
    trace's are too faint to see; among themselves they stay as they are. (A glass face may follow one weak
    reflection for many, at their strength together, far above any ray launched.)"""
    top = max((s.total_brightness for s in segments if s.parent_uuid is None), default=0.0)
    if top <= 0.0:
        return segments
    out = []
    for s in segments:
        c = s.copy()
        scale = 1.0 / max(top, s.total_brightness)
        c.brightness_s, c.brightness_p = s.brightness_s * scale, s.brightness_p * scale
        out.append(c)
    return out


@block(inputs={"scene": (SCENE, "the scene to draw"),
               "trace": (Optional_(TRACE), "this scene's trace, to draw its rays; without it, a quick one is made"),
               "rays": (INTEGER, "how many of the rays launched are drawn, each to its end; 0: none"),
               "width": (INTEGER, "the picture's width, in pixels"),
               "height": (INTEGER, "the picture's height, in pixels"),
               "names": (BOOL, "write the objects' names"),
               "show": (Optional_(TEXT), "the name of the object to fill the picture with, where it is small in the "
                                         "scene; without it, the whole scene")},
       outputs={"picture": PICTURE})
def scene_view(scene: Any, trace: Optional[Trace] = None, rays: int = 40, width: int = 640,
               height: int = 400, names: bool = True,
               show: Optional[str] = None) -> Picture:
    """A picture of a scene: its objects, and some of its rays.

    Args:
        scene: The scene; it is not changed.
        trace: Its trace. One read back from its folder has no rays left: a quick one is made.
        rays: How many launched rays are drawn.
        width, height: The picture's size, pixels.
        names: Whether the objects' names are written.
        show: The object the picture is fitted to, or an element by the name its parts start with.

    Returns:
        The picture, fitted to the objects.

    Raises:
        BlockTypeError: A size under 50 pixels, a negative number of rays, a trace of another scene, an object
            that is not in it.
    """
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..builder.editor import SceneEditor  # noqa: PLC0415
    from ..core.simulator import Simulator  # noqa: PLC0415
    if min(width, height) < 50:
        raise BlockTypeError(f"scene_view: a picture is at least 50 pixels each way, got {width} by {height}")
    if rays < 0:
        raise BlockTypeError(f"scene_view: rays is 0 or more, got {rays}")
    data = sf.scene_to_dict(scene)
    if trace is not None and trace.scene is not scene and sf.scene_to_dict(trace.scene) != data:
        raise BlockTypeError("scene_view: the trace is another scene's: wire it from a trace block fed by this scene")
    drawn = sf.scene_from_dict(data)
    segments: List[Any] = []
    if rays > 0:
        result = None if trace is None else trace.result
        segments = result.segments if result is not None else Simulator(drawn, max_rays=QUICK_SEGMENTS).run()
    shown = _in_sight(_some_rays(segments, rays))
    editor = SceneEditor(drawn, width=width, height=height, quick_max_rays=0)
    if show is None:
        editor.fit()
    else:
        of = [o for o in drawn.objs if o.name == show or (o.name or "").startswith(f"{show}_")]
        if not of:
            raise BlockTypeError(f"scene_view: show: no object is named {show!r}; the scene's: "
                                 f"{', '.join(o.name for o in drawn.objs if o.name)}")
        editor.fit(of)
    return Picture(editor.svg(segments=shown, names=names))


__all__ = ["QUICK_SEGMENTS", "scene_view"]
