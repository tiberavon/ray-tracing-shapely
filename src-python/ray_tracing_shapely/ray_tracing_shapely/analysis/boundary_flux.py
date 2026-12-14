"""
Python-specific module: where a 2D trace's light ends, and the flux out through each edge of a glass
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
PYTHON-SPECIFIC MODULE: boundary flux (C-FLUX-01)
===============================================================================
Where the light of a 2D trace ends, read from the trace itself: no detectors
hugging the walls, no ring of detectors far away.

`boundary_flux(scene, segments)` reads a trace made with surface hits
recorded (``Simulator(record_surface_hits=True)``; `trace_boundary_flux` makes
one) and books every watt the sources launched under one end:

- **escaped**: the ray met nothing and left the scene (its segment runs to the
  simulator's far point);
- **absorbed**, by object: a blocker, or a glass edge painted black, or any
  object that kept part of what arrived;
- **dropped**: at a glass hit, the part of the arriving light that no ray goes
  on with, because the rays it would make fall below the run's brightness floor
  (or the glass sampled weak rays away);
- **depth limit**: the ray reached the scene's ``max_ray_depth`` at a hit and
  was not continued.

The four add up to what was launched (``closes``), to rounding. Beside them,
**the flux out through each edge** of each glass: at a hit from inside the
glass, the light of the rays that cross to the outside (refracted, or
scattered to the far side), told by the edge's outward normal at the hit (a
source inside a glass does not mark its rays' medium), by the edge's label (its functional label, else
``S<span index>``, as `profile_export` names a plain glass's spans).

`far_field_2d` bins the escaped rays by their angle from an axis over the
whole circle, -180 to 180 deg, in W per bin: the 2D far field, front and back,
with no detector ring.

A segment's brightness is its ``total_brightness`` (s + p); the sources' launch
is the brightness of the segments with no parent.
===============================================================================
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..core.glass_spans import glass_spans

#: How far the simulator extends a ray that meets nothing (core/simulator.py's 10 000 units).
FAR_POINT = 10000.0


@dataclass(frozen=True)
class BoundaryFlux:
    """Where a 2D trace's light ended, in the sources' brightness units (W for a 1 W source).

    Attributes:
        launched: The brightness the sources launched.
        escaped: Left the scene.
        absorbed: By the name of the object that kept it (a glass's edge painted black: the glass's name).
        dropped: Lost at glass hits under the brightness floor.
        depth_limited: Stopped at the scene's ray depth.
        out_through: The flux crossing out of each glass, {glass name: {edge label: flux}}.
        escaped_rays: The escaped segments (their direction gives the far field).
        stopped_at_max_rays: The trace stopped at its ray limit: the rays still queued were never traced,
            and their light is in ``dropped``.
    """

    launched: float
    escaped: float
    absorbed: Dict[str, float]
    dropped: float
    depth_limited: float
    out_through: Dict[str, Dict[str, float]]
    escaped_rays: Tuple[Any, ...] = field(repr=False, default=())
    stopped_at_max_rays: bool = False

    @property
    def absorbed_total(self) -> float:
        return float(sum(self.absorbed.values()))

    @property
    def accounted(self) -> float:
        return self.escaped + self.absorbed_total + self.dropped + self.depth_limited

    @property
    def closes(self) -> bool:
        """The ends add up to what was launched, to rounding."""
        return abs(self.accounted - self.launched) <= 1e-9 * max(self.launched, 1e-300)

    def shares(self) -> Dict[str, float]:
        """Each end over the launched brightness."""
        if self.launched <= 0:
            return {}
        out = {"escaped": self.escaped, "dropped": self.dropped, "depth_limited": self.depth_limited}
        out.update({f"absorbed {k}": v for k, v in self.absorbed.items()})
        return {k: v / self.launched for k, v in out.items()}

    def as_dict(self) -> Dict[str, Any]:
        return {"launched": self.launched, "escaped": self.escaped, "absorbed": dict(self.absorbed),
                "dropped": self.dropped, "depth_limited": self.depth_limited,
                "out_through": {g: dict(e) for g, e in self.out_through.items()}, "closes": self.closes,
                "stopped_at_max_rays": self.stopped_at_max_rays}


def _xy(p: Any) -> Tuple[float, float]:
    return (p["x"], p["y"]) if isinstance(p, dict) else (p.x, p.y)


def _escaped(seg: Any) -> bool:
    return getattr(seg, "met_uuid", None) is None and abs(math.dist(_xy(seg.p1), _xy(seg.p2)) - FAR_POINT) < 1e-6


def _name(obj: Any) -> str:
    return str(getattr(obj, "name", None) or f"{type(obj).__name__} {getattr(obj, 'uuid', '')}")


def _span_of(glass: Any, edge_index: Optional[int]) -> Tuple[str, Any]:
    """The span holding path entry ``edge_index`` and its label: its functional label, else ``S<span index>``."""
    for sp in glass_spans(glass.path) if edge_index is not None else ():
        if edge_index in sp.path_indices[:-1]:
            get = getattr(glass, "get_functional_label", None)
            label = get(sp.index) if get is not None else None
            return (label[0] if label else f"S{sp.index}"), sp
    return f"S?{edge_index}", None


def _direction(seg: Any) -> Tuple[float, float]:
    (x1, y1), (x2, y2) = _xy(seg.p1), _xy(seg.p2)
    m = math.hypot(x2 - x1, y2 - y1) or 1.0
    return (x2 - x1) / m, (y2 - y1) / m


def _ccw(glass: Any) -> float:
    """+1 for a counter-clockwise outline, -1 for a clockwise one (whose spans' outward normals point in)."""
    from ..core.glass_spans import outline_coords  # noqa: PLC0415

    ring = outline_coords(glass.path)
    area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))
    return 1.0 if area > 0 else -1.0


def boundary_flux(scene: Any, segments: Sequence[Any], stopped_at_max_rays: bool = False) -> BoundaryFlux:
    """Book every watt of a 2D trace under how it ended (see the module's docstring).

    Args:
        scene: The traced scene (its objects name what the segments met, its ``max_ray_depth``).
        segments: The trace's segments, made with ``record_surface_hits=True``.
        stopped_at_max_rays: Whether the trace stopped at its ray limit (recorded, see `BoundaryFlux`).

    Raises:
        ValueError: A hit with no object recorded (the trace was made without surface hits).
    """
    objects = {getattr(o, "uuid", None): o for o in scene.optical_objs}
    children: Dict[Any, List[Any]] = defaultdict(list)
    for s in segments:
        if getattr(s, "parent_uuid", None) is not None:
            children[s.parent_uuid].append(s)
    max_depth = getattr(scene, "max_ray_depth", math.inf)
    launched = escaped = dropped = depth = 0.0
    absorbed: Dict[str, float] = defaultdict(float)
    out_through: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    gone: List[Any] = []
    sense: Dict[Any, float] = {}
    for s in segments:
        b = float(s.total_brightness)
        if getattr(s, "parent_uuid", None) is None:
            launched += b
        if _escaped(s):
            escaped += b
            gone.append(s)
            continue
        kids = children.get(s.uuid, [])
        if not kids and s.depth + 1 > max_depth:           # stopped before its object answered
            depth += b
            continue
        obj = objects.get(getattr(s, "met_uuid", None))
        if obj is None:
            raise ValueError("a segment ends on a hit with no object recorded: trace with record_surface_hits=True "
                             "(trace_boundary_flux does)")
        lost = b - float(sum(k.total_brightness for k in kids))
        is_glass = hasattr(obj, "path") and hasattr(obj, "refIndex")
        if is_glass:
            label, span = _span_of(obj, getattr(s, "hit_edge_index", None))
            if span is not None:
                if obj not in sense:
                    sense[obj] = _ccw(obj)
                nx, ny = span.outward_normal_at(_xy(s.p2))
                nx, ny = sense[obj] * nx, sense[obj] * ny
                dx, dy = _direction(s)
                if dx * nx + dy * ny > 0.0:                         # arriving from inside the glass
                    for k in kids:
                        kx, ky = _direction(k)
                        if kx * nx + ky * ny > 0.0:                 # going on outside: crossed out
                            out_through[_name(obj)][label] += float(k.total_brightness)
            finish = obj.edge_finish(getattr(s, "hit_edge_index", None)) if hasattr(obj, "edge_finish") else None
            if finish == "black":
                absorbed[_name(obj)] += lost
            else:
                dropped += lost
        elif lost > 0.0:
            absorbed[_name(obj)] += lost
    return BoundaryFlux(launched, escaped, dict(absorbed), dropped, depth,
                        {g: dict(e) for g, e in out_through.items()}, tuple(gone), stopped_at_max_rays)


def trace_boundary_flux(scene: Any, max_rays: int = 200_000) -> Tuple[List[Any], BoundaryFlux]:
    """Trace ``scene`` with surface hits recorded; its segments and its `BoundaryFlux`."""
    from ..core.simulator import Simulator  # noqa: PLC0415

    sim = Simulator(scene, max_rays=max_rays, record_surface_hits=True)
    segments = sim.run()
    return segments, boundary_flux(scene, segments, sim.processed_ray_count >= max_rays)


def far_field_2d(flux: BoundaryFlux, axis_deg: float = 0.0, bin_deg: float = 5.0) -> Tuple[np.ndarray, np.ndarray]:
    """The escaped light by its angle from the axis, over the whole circle: (bin centres in deg, from -180
    to 180, and the brightness in each bin). Counter-clockwise angles are positive."""
    n = 360.0 / bin_deg
    if bin_deg <= 0 or abs(n - round(n)) > 1e-9:
        raise ValueError(f"bin_deg must divide 360, got {bin_deg}")
    edges = np.linspace(-180.0, 180.0, round(n) + 1)
    out = np.zeros(round(n))
    for s in flux.escaped_rays:
        (x1, y1), (x2, y2) = _xy(s.p1), _xy(s.p2)
        a = (math.degrees(math.atan2(y2 - y1, x2 - x1)) - axis_deg + 180.0) % 360.0 - 180.0
        out[min(int((a + 180.0) / bin_deg), len(out) - 1)] += float(s.total_brightness)
    return (edges[:-1] + edges[1:]) / 2.0, out


__all__ = ["BoundaryFlux", "FAR_POINT", "boundary_flux", "far_field_2d", "trace_boundary_flux"]
