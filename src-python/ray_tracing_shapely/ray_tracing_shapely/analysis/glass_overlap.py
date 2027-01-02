"""
Python-specific module: glass overlap -- two glasses of a scene whose bodies cross, found when one is added or moved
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
PYTHON-SPECIFIC MODULE: glasses that overlap (`C-SCENE-02`)
===============================================================================
The simulator traces overlapping glasses (upstream's rule: where glasses
overlap, the indices multiply), so two lenses pushed into each other trace
without complaint, as glass that cannot be made. This module finds them:

- `glass_overlaps(scene, obj=None)`: every pair of glasses whose bodies
  cross, or every glass ``obj`` crosses. Each `GlassOverlap` names the two,
  the area they share, its depth (twice the area over its perimeter: the
  width of a thin sliver) and a point inside it.
- What is not an overlap: glasses that only touch (a cemented doublet's
  shared face, within ``tolerance`` of depth: arcs are followed as polylines
  within 1e-5); one glass wholly inside another (upstream's way to give a
  glass an index relative to its surroundings); GRIN glasses when the scene
  merges them (``symbolic_body_merging``).
- `warn_glass_overlaps(scene, objs)`: a `GlassOverlapWarning` for each
  overlap of ``objs``. The scene calls it when a glass is added
  (`Scene.add_object`) and when a glass in it is moved, turned or scaled
  (`BaseGlass`'s ``move``, ``rotate`` and ``scale``): once, after the
  outermost of those calls, so a group that moves its parts one at a time is
  judged where it ends. ``scene.check_glass_overlaps = False`` turns it off.

A glass's outline is kept per scene and measured again when the glass is
added or moved through those methods. A path edited by hand is not seen
until the next of them; `glass_overlaps` with ``fresh=True`` measures every
glass anew.

Mirrors and other objects are not checked here: the simulator already
reports a ray that meets an incompatible overlap.
===============================================================================
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

import shapely

from ..core.scene_objs.base_glass import BaseGlass

__all__ = ["DEPTH_TOLERANCE", "GlassOverlap", "GlassOverlapWarning", "glass_outline", "glass_overlaps",
           "warn_glass_overlaps"]

#: An overlap no deeper than this (scene units) is a touch: a shared face followed by two polylines.
DEPTH_TOLERANCE = 1e-4


class GlassOverlapWarning(UserWarning):
    """Two glasses of a scene overlap: glass that cannot be made, though it traces."""


@dataclass(frozen=True)
class GlassOverlap:
    """Two glasses whose bodies cross (`glass_overlaps`)."""

    first: Any
    second: Any
    area: float
    depth: float
    where: Tuple[float, float]

    def __str__(self) -> str:
        return (f"{_label(self.first)} and {_label(self.second)} overlap: {self.area:.4g} square units, "
                f"{self.depth:.3g} deep, around ({self.where[0]:.4g}, {self.where[1]:.4g})")


def _label(obj: Any) -> str:
    name = getattr(obj, "name", None)
    return f"{type(obj).__name__} {name!r}" if name else type(obj).__name__


def _is_glass(obj: Any) -> bool:
    return isinstance(obj, BaseGlass)


def glass_outline(obj: Any) -> Optional[Any]:
    """The glass's body as a valid shapely polygon: its path (arcs followed), or its circle; None for a glass with
    neither, or a path too short to enclose anything."""
    from shapely.geometry import Point, Polygon  # noqa: PLC0415
    from shapely.validation import make_valid  # noqa: PLC0415

    from ..core.glass_spans import outline_coords  # noqa: PLC0415
    from ..core.scene_objs.circle_obj_mixin import CircleObjMixin  # noqa: PLC0415

    path = getattr(obj, "path", None)
    if isinstance(obj, CircleObjMixin):
        c, e = _xy(getattr(obj, "p1", None)), _xy(getattr(obj, "p2", None))
        if c is None or e is None:
            return None
        r = ((e[0] - c[0]) ** 2 + (e[1] - c[1]) ** 2) ** 0.5
        if r <= 0:
            return None
        poly = Point(*c).buffer(r, 256)
    elif isinstance(path, list) and len(path) >= 3:
        poly = Polygon(outline_coords(path))
    else:
        return None
    if poly.is_empty:
        return None
    return poly if poly.is_valid else make_valid(poly)


def _xy(p: Any) -> Optional[Tuple[float, float]]:
    if isinstance(p, dict) and "x" in p and "y" in p:
        return float(p["x"]), float(p["y"])
    if hasattr(p, "x") and hasattr(p, "y"):
        return float(p.x), float(p.y)
    return None


def _outlines(scene: Any) -> Dict[int, Any]:
    cache = getattr(scene, "_glass_outlines", None)
    if cache is None:
        cache = {}
        scene._glass_outlines = cache
    return cache


def _outline(scene: Any, obj: Any, fresh: bool = False) -> Optional[Any]:
    cache = _outlines(scene)
    key = id(obj)
    if fresh or key not in cache or cache[key][0] is not obj:
        cache[key] = (obj, glass_outline(obj))
    return cache[key][1]


def forget(scene: Any, obj: Any) -> None:
    """Drop ``obj``'s kept outline (it moved, or left the scene)."""
    _outlines(scene).pop(id(obj), None)


def _crossing(scene: Any, a: Any, b: Any, pa: Any, pb: Any, tolerance: float) -> Optional[GlassOverlap]:
    """The overlap of two glasses whose outlines intersect, or None."""
    from ..core.scene_objs.base_grin_glass import BaseGrinGlass  # noqa: PLC0415
    if getattr(scene, "symbolic_body_merging", False) and isinstance(a, BaseGrinGlass) and \
            isinstance(b, BaseGrinGlass):
        return None                                         # GRIN glasses the scene merges
    if pa.buffer(tolerance).contains(pb) or pb.buffer(tolerance).contains(pa):
        return None                                         # one inside the other: an index relative to it
    inter = pa.intersection(pb)
    area = float(inter.area)
    if area <= 0.0:
        return None
    depth = 2.0 * area / float(inter.length) if inter.length > 0 else 0.0
    if depth <= tolerance:
        return None                                         # a shared face
    p = inter.representative_point()
    return GlassOverlap(a, b, area, depth, (float(p.x), float(p.y)))


def glass_overlaps(scene: Any, obj: Any = None, *, tolerance: float = DEPTH_TOLERANCE,
                   fresh: bool = False) -> List[GlassOverlap]:
    """Every pair of the scene's glasses whose bodies cross deeper than ``tolerance`` (scene units), or every
    glass ``obj`` crosses; neither a touch, nor one glass wholly inside another, nor GRIN glasses the scene
    merges. ``fresh`` measures every outline anew (after paths were edited by hand)."""
    if obj is not None and not _is_glass(obj):
        return []
    glasses = [o for o in scene.objs if _is_glass(o)]
    outlines = [(g, _outline(scene, g, fresh)) for g in glasses]
    outlines = [(g, p) for g, p in outlines if p is not None]
    found = []
    if obj is not None:
        mine = _outline(scene, obj, fresh)
        if mine is None:
            return []
        others = [(g, p) for g, p in outlines if g is not obj]
        if not others:
            return []
        hits = shapely.intersects(mine, [p for _, p in others])
        for (g, p), hit in zip(others, hits):
            c = _crossing(scene, obj, g, mine, p, tolerance) if hit else None
            if c is not None:
                found.append(c)
        return found
    if len(outlines) < 2:
        return []
    tree = shapely.STRtree([p for _, p in outlines])
    left, right = tree.query([p for _, p in outlines], predicate="intersects")
    for i, j in zip(left, right):
        if i < j:
            (a, pa), (b, pb) = outlines[i], outlines[j]
            c = _crossing(scene, a, b, pa, pb, tolerance)
            if c is not None:
                found.append(c)
    return found


def warn_glass_overlaps(scene: Any, objs: Iterable[Any], stacklevel: int = 3) -> List[GlassOverlap]:
    """A `GlassOverlapWarning` for each overlap of a glass of ``objs`` that is in ``scene`` (each pair once);
    nothing when ``scene.check_glass_overlaps`` is False. Returns the overlaps warned of."""
    if not getattr(scene, "check_glass_overlaps", True):
        return []
    found, seen = [], set()
    members = {id(o) for o in scene.objs}
    for obj in objs:
        if id(obj) not in members:
            continue
        for c in glass_overlaps(scene, obj):
            pair = frozenset((id(c.first), id(c.second)))
            if pair in seen:
                continue
            seen.add(pair)
            found.append(c)
            warnings.warn(f"{c}. Glass that overlaps traces, but cannot be made: move one, or set "
                          "scene.check_glass_overlaps = False if it is meant", GlassOverlapWarning,
                          stacklevel=stacklevel)
    return found
