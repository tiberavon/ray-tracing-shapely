"""
Python-specific module: the clear aperture of a designed glass, from a trace of its light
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
The clear aperture, traced (`manufacturability`, `C-MFG-16`)
===============================================================================
Schaub (§4.4) asks for a 1 mm band between the clear aperture (where the
surface must meet its specification) and the end of the optical surface,
where it breaks. The clear aperture is where the design's light meets the
surface, so it is traced, not read off the outline:

- the scene (its sources, the element, a receiver) is traced through a copy,
  recording every hit;
- a path counts if it keeps at least ``min_fraction`` of its ray's power (a
  partial reflection does not), and, where given, crosses the ``receiver`` or
  leaves within ``within_deg`` of ``direction``;
- its hits on the element are located on the outline's spans. A *surface* is
  a run of spans that meet without a corner (an RXI's top, cut at its mirror,
  is one surface); its ends are the corners, where the surface breaks;
- each surface's used stretch, and its edge break: the distance along the
  surface from the light to the nearer end, in mm.

For a revolved part the clear aperture's radius (the farthest hit from the
axis) is set against the part's (Pfeffer's 90 %).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.glass_spans import glass_spans

# The manufacturing package is imported where it is used: `optical_elements` needs the radiometry extra
# (pint) on import, and this module imports in the bare core.

#: The angle under which two spans meet smoothly (one surface): numerical, not a rule.
SMOOTH_DEG = 1.0
#: How far from a span a hit may lie and still be on it, design units.
ON_SPAN = 1e-6


@dataclass(frozen=True)
class SurfaceUse:
    """One optical surface and the light on it.

    Attributes:
        label: Its spans' names.
        spans: The spans it is made of, in path order.
        length_mm: Its length along the section.
        used_from_mm, used_to_mm: The stretch the light meets, from its start; None if unused.
        hits: How many hits.
        break_start_mm, break_end_mm: From the light to the surface's start and end.
        edge_break_mm: The smaller of the two (inf where no light meets it).
    """

    label: str
    spans: Tuple[int, ...]
    length_mm: float
    used_from_mm: Optional[float]
    used_to_mm: Optional[float]
    hits: int
    break_start_mm: float
    break_end_mm: float

    @property
    def edge_break_mm(self) -> float:
        return min(self.break_start_mm, self.break_end_mm)

    def as_dict(self) -> Dict[str, Any]:
        return {"label": self.label, "spans": list(self.spans), "length_mm": self.length_mm,
                "used_from_mm": self.used_from_mm, "used_to_mm": self.used_to_mm, "hits": self.hits,
                "break_start_mm": self.break_start_mm if self.hits else None,
                "break_end_mm": self.break_end_mm if self.hits else None,
                "edge_break_mm": self.edge_break_mm if self.hits else None}


@dataclass(frozen=True)
class ClearAperture:
    """The light on each surface of a glass, traced."""

    element: str
    scale: Any
    surfaces: List[SurfaceUse]
    paths: int
    kept: int
    radius_mm: Optional[float]
    physical_radius_mm: Optional[float]
    how: str

    @property
    def ratio(self) -> Optional[float]:
        if self.radius_mm is None or not self.physical_radius_mm:
            return None
        return self.radius_mm / self.physical_radius_mm

    @property
    def edge_break_mm(self) -> Optional[float]:
        used = [s.edge_break_mm for s in self.surfaces if s.hits]
        return min(used) if used else None

    def describe(self) -> str:
        lines = [f"{self.element}: {self.kept} of {self.paths} paths kept ({self.how})"]
        if self.ratio is not None:
            lines.append(f"clear aperture {2 * self.radius_mm:.2f} of {2 * self.physical_radius_mm:.2f} mm "
                         f"({self.ratio:.0%})")
        for s in self.surfaces:
            if s.hits:
                lines.append(f"  {s.label}: light over {s.used_from_mm:.2f}-{s.used_to_mm:.2f} of {s.length_mm:.2f} "
                             f"mm ({s.hits} hits); edge break {s.break_start_mm:.2f} / {s.break_end_mm:.2f} mm")
            else:
                lines.append(f"  {s.label}: no light ({s.length_mm:.2f} mm)")
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"element": self.element, "scale": self.scale.as_dict(),
                "surfaces": [s.as_dict() for s in self.surfaces], "paths": self.paths, "kept": self.kept,
                "radius_mm": self.radius_mm, "physical_radius_mm": self.physical_radius_mm, "ratio": self.ratio,
                "edge_break_mm": self.edge_break_mm, "how": self.how, "describe": self.describe()}


def _surfaces(element: Any) -> List[List[Any]]:
    """The outline's spans grouped into surfaces: runs that meet without a corner."""
    spans = glass_spans(element.path)
    n = len(spans)

    def corner(i: int) -> bool:                    # between span i and span i + 1
        a, b = spans[i], spans[(i + 1) % n]
        na, nb = a.normal_at(a.end), b.normal_at(b.start)
        c = max(-1.0, min(1.0, na[0] * nb[0] + na[1] * nb[1]))
        return math.degrees(math.acos(c)) >= SMOOTH_DEG
    corners = [i for i in range(n) if corner(i)]
    if not corners:
        return [spans]
    start = (corners[0] + 1) % n
    groups: List[List[Any]] = [[]]
    for k in range(n):
        i = (start + k) % n
        groups[-1].append(spans[i])
        if corner(i) and k < n - 1:
            groups.append([])
    return groups


def _named(scene: Any, name: str) -> Any:
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    found = [o for o in scene.objs if getattr(o, "name", None) == name]
    if len(found) != 1:
        names = ", ".join(sorted(str(o.name) for o in scene.objs if getattr(o, "name", None)))
        raise ManufacturingError(f"{'no' if not found else 'more than one'} object named {name!r} in the scene; "
                                 f"named: {names or 'none'}")
    return found[0]


def _crosses(path: Sequence[Any], a: Tuple[float, float], b: Tuple[float, float]) -> bool:
    from shapely.geometry import LineString  # noqa: PLC0415
    line = LineString([a, b])
    for seg in path:
        if seg.p1 is None or seg.p2 is None:
            continue
        if LineString([(seg.p1["x"], seg.p1["y"]), (seg.p2["x"], seg.p2["y"])]).intersects(line):
            return True
    return False


def clear_aperture(scene: Any, element: str, scale: Any, *, receiver: Optional[str] = None,
                   direction: Optional[Sequence[float]] = None, within_deg: Optional[float] = None,
                   min_fraction: float = 0.2, max_rays: int = 200_000, generator: Any = None) -> ClearAperture:
    """Trace the scene and measure where its light meets each surface of ``element``.

    Args:
        scene: The scene, with its sources (the design's emitter: a Lambertian beam over an LED, say).
        element: The glass's name.
        scale: mm per design unit; required.
        receiver: A line object's name: only paths crossing it count.
        direction, within_deg: Only paths whose last segment leaves within ``within_deg`` of
            ``direction`` count (a collimator's beam).
        min_fraction: A path counts if its last segment keeps this share of its ray's power.
        max_rays: The trace's limit, segments.
        generator: How the section makes the solid, if not declared on the element (for the radius).

    Raises:
        ManufacturingError: No such element; an invalid outline (`C-MFG-12`); a trace that reached
            max_rays; no path kept.
    """
    from ..core.simulator import Simulator  # noqa: PLC0415
    from ..optical_elements.manufacturing.geometry import _element, _revolve, outline_polygon  # noqa: PLC0415
    from ..optical_elements.manufacturing.rules import face_name  # noqa: PLC0415
    from ..optical_elements.manufacturing.scale import require_scale  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    from . import scene_file as sf  # noqa: PLC0415
    scale = require_scale(scale, what="clear_aperture")
    glass = _named(scene, element)
    glass, _ = _element(glass)
    outline_polygon(glass)
    if (direction is None) != (within_deg is None):
        raise ManufacturingError("give direction and within_deg together")
    copy = sf.scene_from_dict(sf.scene_to_dict(scene))
    target = _named(copy, element)
    rx = None
    if receiver is not None:
        r = _named(copy, receiver)
        rx = ((r.p1["x"], r.p1["y"]), (r.p2["x"], r.p2["y"]))
    sim = Simulator(copy, max_rays=max_rays, record_surface_hits=True)
    sim.run()
    if sim.processed_ray_count >= max_rays:
        raise ManufacturingError(f"the trace stopped at max_rays={max_rays} segments; raise max_rays")
    if direction is not None:
        m = math.hypot(direction[0], direction[1])
        d0 = (direction[0] / m, direction[1] / m)
        cos_lim = math.cos(math.radians(within_deg))
    groups = _surfaces(glass)
    where: Dict[int, Tuple[int, float]] = {}            # span index -> (surface, offset of the span in it)
    for g, spans in enumerate(groups):
        off = 0.0
        for sp in spans:
            where[sp.index] = (g, off)
            off += sp.length
    used: Dict[int, List[float]] = {g: [] for g in range(len(groups))}
    all_spans = [sp for spans in groups for sp in spans]
    rev = _revolve(glass, generator)
    radii: List[float] = []
    paths = kept = 0
    for leaf in sim.lineage.get_leaves():
        path = sim.lineage.get_full_path(leaf.uuid)
        paths += 1
        root, last = path[0], path[-1]
        if root.total_brightness <= 0 or last.total_brightness < min_fraction * root.total_brightness:
            continue
        if rx is not None and not _crosses(path, *rx):
            continue
        if direction is not None:
            dx, dy = last.p2["x"] - last.p1["x"], last.p2["y"] - last.p1["y"]
            n = math.hypot(dx, dy)
            if n == 0 or (dx * d0[0] + dy * d0[1]) / n < cos_lim:
                continue
        hits = [(s.hit_point["x"], s.hit_point["y"]) for s in path
                if s.hit_surface_uuid == target._uuid and s.hit_point is not None]
        if not hits:
            continue
        kept += 1
        for p in hits:
            dist, best = min(((sp.locate(p)[0], sp) for sp in all_spans), key=lambda t: t[0])
            if dist > max(ON_SPAN, 1e-6 * best.length):
                continue
            g, off = where[best.index]
            used[g].append(off + best.locate(p)[1])
            if rev is not None:
                (px, py), (ax, ay) = rev.point, rev.direction
                a = math.hypot(ax, ay)
                radii.append(abs((p[0] - px) * ay - (p[1] - py) * ax) / a)
    if kept == 0:
        raise ManufacturingError(f"no path met {element!r} and passed the filters ({paths} traced): check the "
                                 "sources, the receiver or the direction")
    surfaces = []
    for g, spans in enumerate(groups):
        length = sum(sp.length for sp in spans)
        label = "+".join(face_name(glass, sp.index) for sp in spans)
        s = used[g]
        if s:
            lo, hi = min(s), max(s)
            surfaces.append(SurfaceUse(label, tuple(sp.index for sp in spans), scale.mm(length), scale.mm(lo),
                                       scale.mm(hi), len(s), scale.mm(lo), scale.mm(length - hi)))
        else:
            surfaces.append(SurfaceUse(label, tuple(sp.index for sp in spans), scale.mm(length), None, None, 0,
                                       math.inf, math.inf))
    radius = phys = None
    if rev is not None:
        (px, py), (ax, ay) = rev.point, rev.direction
        a = math.hypot(ax, ay)
        poly = outline_polygon(glass)
        phys = scale.mm(max(abs((x - px) * ay - (y - py) * ax) / a for x, y in poly.exterior.coords))
        radius = scale.mm(max(radii)) if radii else None
    how = "paths keeping {:.0%} of their power".format(min_fraction)
    if receiver is not None:
        how += f", crossing {receiver!r}"
    if direction is not None:
        how += f", leaving within {within_deg:g}° of ({d0[0]:.3g}, {d0[1]:.3g})"
    return ClearAperture(str(element), scale, surfaces, paths, kept, radius, phys, how)


__all__ = ["ClearAperture", "SMOOTH_DEG", "SurfaceUse", "clear_aperture"]
