"""
Python-specific module: making a moulded part thinner, the glass the design light does not use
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
PYTHON-SPECIFIC MODULE: dead glass, constrain then relax, layers (`C-MFG-03`)
===============================================================================
Cooling time grows with the square of the thickest wall, so glass that
carries no light costs cycle time for nothing. **Dead glass** is the glass
the design light does not cross.

**What the light uses.** A trace samples the light as rays, and between two
rays lies glass no ray crossed: the rays undersample the region they stand
for. So the used region is swept, as a flux tube is: the rays that reach the
target are grouped by where they start, ordered by direction, and two
neighbours whose brightest paths to the target took the same route (the same
faces, in order) bound a band of glass the light between them fills: the
union of the quadrilaterals between their corresponding segments. The used
region is the union of the bands, the design light's flux tubes, grown by a
``margin`` (the light a finer trace, a larger source or a tolerance would
add). Dead glass is the outline less the used region, cut into regions,
each with its area, its share of the section and of the volume (a revolved
part's, by Pappus), and the faces it touches.

**Dead to the design light, not to its ghosts.** A Fresnel reflection, a
path that misses the target and comes back, crosses every part of a moulded
optic: counted as use, they leave no glass dead. So each region also says
how much of the target's light crossed it on some other path (``stray``):
the change that removing it can make, and the scale of what the trace after
the cut finds.

**Removing it** (`remove_dead_glass`) keeps a ``skin`` along every curved
face, so that a cut trims only flat faces and every curved face stays
exact; the new outline is built from the element's profile, its spans kept
and trimmed, the new edges labelled ``CUT`` (role blocker). A region whose
cut would split the part (a bridge that holds it together) is kept, and so
is one inside the glass (cutting it leaves a void). The thinned part is
traced against the element (`C-MFG-03`): its share of the emitted power on
the target and its pattern change by no more than twice what tracing the
element at a second ray density changes, or the removal says it is not
invisible; the change is of the order of the light that crossed the glass
cut (``stray``). The cooling wall before and after, with a scale, says
whether removing it is worth a new mould.

**Constrain, then relax** (`design_sweep`, Schaub §4.4). A design code left
to itself "fills the world" with plastic, since a thicker part often scores
better. So a family of designs is built, each one's cooling wall, cycle band
and efficiency measured, the best within a wall picked and the best of all
set against it: what the extra wall buys, and what it costs in cycle.

**In layers** (`split_report`). A thick part moulded as a preform and two
skins has thinner walls to cool. The layers are one polymer, so an
interface bends no light; but where it meets a face it leaves a seam, and a
seam on a face that reflects (TIR, a mirror) scatters what that face turns:
the report flags it.

**In parts, as a module** (`split_assembly_cost`). A part cut in two across
an air gap (each half thinner, the gap's faces designed:
``optical_elements.prisms.sms_split``) is two mouldings, an assembly step
and one more coated face per part, against one moulding of the whole: each
part's wall, cycle band, mass and cost, and the module's (Mäkinen §8.8)
set against the one-piece part's.

**The pitch of a Köhler array** (`pitch_sweep`). A periodic Köhler
integrator (``PeriodicKohlerLens.for_beam``: a beam of half-angle α into the
same angles, every channel the same) is as thick as its pitch: the distance
between its arrays is p (1 − s²) / (2 s), s = sin α / n. A finer pitch makes
a thinner plate, a shorter cycle; but each junction between lenticulations
is rounded by the tool over a fixed width, and the light crossing it goes
between channels, a share that grows as the pitch falls. Per pitch: the
wall, the cycle band, that gap loss, and the far pattern's change of shape
against the first pitch's (`pattern_sweep`).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

XY = Tuple[float, float]

#: Ray density of the second trace, over the scene's: a change it makes is the trace noise.
NOISE_DENSITY_RATIO = 1.13

#: A path to the target that carries at least this share of its ray's power is design light; a dimmer one
#: (a Fresnel ghost, light that came back) is not.
DESIGN_SHARE = 0.5

#: The traces leave out rays dimmer than 10^-this: a ghost's ghost is in, the next order out. A floor of
#: 10^-8 changes each region's stray light by under 5 % and takes three times as long.
TRACE_FLOOR_EXP = 5

#: How many apertures below a Köhler array `pitch_sweep` puts its receiver: the far pattern, the angles.
FAR_RECEIVER = 100.0

#: A removal is invisible when each change is within this many times its noise.
COVERAGE = 2.0


class ThinningError(ValueError):
    """A thinning that cannot be made as asked, with the reason."""


# --- dead glass ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class DeadRegion:
    """One region of glass the design light does not cross.

    Attributes:
        polygon: Its outline, design units.
        area: Its area, design units squared.
        share: Its share of the section's area.
        volume_share: For a revolved part, its share of the volume; else None.
        centroid: Its centre.
        touches: The functional labels of the faces it touches (``""`` where it is inside the glass).
        stray: The share of the target's light that crossed it, on paths other than the design light's
            (ghosts, light that came back): what removing it can change.
    """

    polygon: Tuple[XY, ...]
    area: float
    share: float
    volume_share: Optional[float]
    centroid: XY
    touches: Tuple[str, ...]
    stray: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {"polygon": [list(p) for p in self.polygon], "area": self.area, "share": self.share,
                "volume_share": self.volume_share, "centroid": list(self.centroid), "touches": list(self.touches),
                "stray": self.stray}


@dataclass(frozen=True)
class DeadGlass:
    """The glass of an element the design light does not use.

    Attributes:
        element: The element's name.
        receiver: The target the light was traced to.
        margin: How far the used region was grown.
        delivered: The share of the emitted power that reached the target.
        bands: How many bands of light were swept.
        regions: The dead regions, largest first.
        outline: The element's outline as sampled.
        used: The used region (grown), as polygons.
        axis: The revolve axis (point, direction) the volume shares were taken about, or None.
    """

    element: str
    receiver: Tuple[XY, XY]
    margin: float
    delivered: float
    bands: int
    regions: Tuple[DeadRegion, ...]
    outline: Tuple[XY, ...]
    used: Tuple[Tuple[XY, ...], ...]
    axis: Optional[Tuple[XY, XY]] = None

    @property
    def share(self) -> float:
        """The dead glass's share of the section."""
        return float(sum(r.share for r in self.regions))

    @property
    def volume_share(self) -> Optional[float]:
        """Its share of a revolved part's volume."""
        if self.axis is None:
            return None
        return float(sum(r.volume_share or 0.0 for r in self.regions))

    def describe(self) -> str:
        vol = "" if self.volume_share is None else f", {self.volume_share:.1%} of the volume"
        lines = [f"{self.element}: dead glass {self.share:.1%} of the section{vol} (margin {self.margin:g}; "
                 f"{self.bands} bands of light, {self.delivered:.3f} of the emitted power on the target)"]
        for r in self.regions[:8]:
            lines.append(f"  {r.share:6.2%} at ({r.centroid[0]:.3g}, {r.centroid[1]:.3g}), touching "
                         f"{', '.join(t for t in r.touches if t) or 'no face'}; {r.stray:.1e} of the target's light "
                         "crosses it")
        if len(self.regions) > 8:
            lines.append(f"  and {len(self.regions) - 8} smaller")
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"element": self.element, "receiver": [list(p) for p in self.receiver], "margin": self.margin,
                "delivered": self.delivered, "bands": self.bands, "share": self.share,
                "volume_share": self.volume_share, "regions": [r.as_dict() for r in self.regions]}


def _coords(g: Any) -> Tuple[XY, ...]:
    return tuple((float(x), float(y)) for x, y in g.exterior.coords)


def _polys(g: Any) -> List[Any]:
    if g.is_empty:
        return []
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 0]


def _axis_of(element: Any, axis: Any) -> Optional[Tuple[XY, XY]]:
    if axis is not None:
        (px, py), (dx, dy) = axis
        return (float(px), float(py)), (float(dx), float(dy))
    rev = getattr(element, "revolve_axis", None)
    if callable(rev):
        try:
            rev = rev()
        except Exception:  # noqa: BLE001 - an element whose axis is a method that needs more
            rev = None
    if isinstance(rev, dict):
        return (float(rev["point"][0]), float(rev["point"][1])), (float(rev["direction"][0]),
                                                                  float(rev["direction"][1]))
    from ..optical_elements.generators import Revolve, generator_of  # noqa: PLC0415
    g = generator_of(element)
    if isinstance(g, Revolve):
        return (float(g.point[0]), float(g.point[1])), (float(g.direction[0]), float(g.direction[1]))
    return None


def _pappus(poly: Any, axis: Tuple[XY, XY]) -> float:
    """The volume a polygon sweeps about the axis, per 2π (the half-section's moment): ∫ |r| dA."""
    from shapely.geometry import LineString  # noqa: PLC0415
    from shapely.ops import split  # noqa: PLC0415
    (px, py), (dx, dy) = axis
    n = math.hypot(dx, dy)
    nx, ny = -dy / n, dx / n
    span = 4.0 * (poly.length + math.hypot(*poly.centroid.coords[0]) + math.hypot(px, py))
    line = LineString([(px - dx / n * span, py - dy / n * span), (px + dx / n * span, py + dy / n * span)])
    total = 0.0
    for part in _polys(split(poly, line)) or [poly]:
        c = part.centroid
        total += part.area * abs((c.x - px) * nx + (c.y - py) * ny)
    return total


def _faces_touching(element: Any, region: Any, tol: float) -> Tuple[str, ...]:
    from shapely.geometry import LineString  # noqa: PLC0415
    from ..core.glass_spans import DEFAULT_MAX_SAG  # noqa: PLC0415
    out = []
    for sp in getattr(element, "spans", []):
        pts = sp.coords(DEFAULT_MAX_SAG)
        if len(pts) < 2:
            continue
        if LineString(pts).distance(region) < tol:
            lab = element.get_functional_label(sp.index)
            name = lab[0] if lab else f"#{sp.index}"
            if name not in out:
                out.append(name)
    return tuple(out)


def _bands(paths: Sequence[Tuple[float, List[Any]]]) -> Tuple[List[Any], int]:
    """The quadrilaterals between neighbouring delivering rays that took the same route, and each ray's
    brightest path (a ray whose route its neighbours do not share bounds no band)."""
    from shapely.geometry import LineString, MultiPoint  # noqa: PLC0415
    best: Dict[str, Tuple[float, List[Any]]] = {}
    for w, path in paths:
        root = path[0]
        if w < DESIGN_SHARE * float(root.brightness_s + root.brightness_p):
            continue                                       # a ghost: not the design light
        if w > best.get(root.uuid, (0.0, []))[0]:
            best[root.uuid] = (float(w), path)
    groups: Dict[XY, List[Tuple[float, List[Any]]]] = {}
    for _, path in best.values():
        p0 = path[0]
        key = (round(float(p0.p1["x"]), 9), round(float(p0.p1["y"]), 9))
        d = math.atan2(float(p0.p2["y"]) - float(p0.p1["y"]), float(p0.p2["x"]) - float(p0.p1["x"]))
        groups.setdefault(key, []).append((d, path))

    def route(path: List[Any]) -> Tuple[Any, ...]:
        return tuple((s.hit_surface_uuid, getattr(s, "hit_edge_index", None)) for s in path[:-1])

    quads: List[Any] = []
    bands = 0
    for _, path in best.values():
        for sg in path:
            p, q = (float(sg.p1["x"]), float(sg.p1["y"])), (float(sg.p2["x"]), float(sg.p2["y"]))
            if p != q:
                quads.append(LineString([p, q]))
    for lst in groups.values():
        lst.sort(key=lambda t: t[0])
        for (_, a), (_, b) in zip(lst, lst[1:]):
            if route(a) != route(b):
                continue
            bands += 1
            for sa, sb in zip(a, b):
                pts = [(sa.p1["x"], sa.p1["y"]), (sa.p2["x"], sa.p2["y"]), (sb.p2["x"], sb.p2["y"]),
                       (sb.p1["x"], sb.p1["y"])]
                q = MultiPoint([(float(x), float(y)) for x, y in pts]).convex_hull
                if q.area > 0:
                    quads.append(q)
    return quads, bands


def _crosses(path: List[Any], region: Any) -> bool:
    from shapely.geometry import LineString  # noqa: PLC0415
    for sg in path:
        p, q = (float(sg.p1["x"]), float(sg.p1["y"])), (float(sg.p2["x"]), float(sg.p2["y"]))
        if p != q and region.intersects(LineString([p, q])):
            return True
    return False


def dead_glass(scene: Any, element: str, receiver: Sequence[Sequence[float]], *, margin: float,
               axis: Any = None, min_share: float = 1e-4, seed: int = 0, max_rays: int = 1_000_000,
               min_brightness_exp: int = TRACE_FLOOR_EXP) -> DeadGlass:
    """The glass of an element the design light does not cross (see the module).

    Args:
        scene: The scene, traced as it is; not changed.
        element: The glass's name.
        receiver: The target, [[x, y], [x, y]]; light is counted across its left normal.
        margin: How far the used region is grown, design units (positive).
        axis: (point, direction) of a revolved part, if the element does not declare it; for the volume.
        min_share: Regions smaller than this share of the section are left out.
        min_brightness_exp: Rays dimmer than 10^-exp are not traced (the bands follow the brightest path,
            so this sets only how much of the ghosts' light ``stray`` counts).

    Raises:
        ThinningError: No such glass, a margin not positive, or no light on the target.
    """
    from shapely.geometry import Polygon  # noqa: PLC0415
    from shapely.ops import unary_union  # noqa: PLC0415
    from ..core.glass_spans import outline_coords  # noqa: PLC0415
    from .stray import _crossing, _receiver, _run  # noqa: PLC0415
    obj = scene.get_object_by_name(element) if hasattr(scene, "get_object_by_name") else None
    if obj is None or not hasattr(obj, "path"):
        raise ThinningError(f"no glass {element!r} in the scene")
    if not margin > 0:
        raise ThinningError(f"margin is positive, got {margin!r}")
    a, b = _receiver(receiver)
    sim, segments, emitted = _run(scene, seed, max_rays, record=True, floor_exp=min_brightness_exp)
    idx, flux = _crossing(segments, a, b)
    delivered = float(flux[flux > 0].sum()) / emitted if emitted else 0.0
    if not delivered > 0:
        raise ThinningError(f"no light reaches the target {receiver!r}")
    paths = [(float(w), sim.lineage.get_full_path(segments[int(i)].uuid)) for i, w in zip(idx, flux) if w > 0]
    quads, bands = _bands(paths)
    poly = Polygon(outline_coords(obj.path))
    if not poly.is_valid:
        raise ThinningError(f"{element!r}: its outline crosses itself")
    used = unary_union([q.intersection(poly) for q in quads]).buffer(margin)
    rev = _axis_of(obj, axis)
    whole = _pappus(poly, rev) if rev is not None else None
    regions = []
    for g in _polys(poly.difference(used)):
        share = g.area / poly.area
        if share < min_share:
            continue
        c = g.centroid
        from shapely.prepared import prep  # noqa: PLC0415
        inner = prep(g.buffer(-1e-6 * poly.length))
        stray = sum(w for w, path in paths if _crosses(path, inner)) / (delivered * emitted)
        regions.append(DeadRegion(_coords(g), float(g.area), float(share),
                                  None if rev is None else float(_pappus(g, rev) / whole), (float(c.x), float(c.y)),
                                  _faces_touching(obj, g, 1e-6 * poly.length), float(stray)))
    regions.sort(key=lambda r: -r.area)
    return DeadGlass(element, (a, b), float(margin), delivered, bands, tuple(regions), _coords(poly),
                     tuple(_coords(p) for p in _polys(used.intersection(poly))), rev)


# --- removing it ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class Removal:
    """Dead glass cut away, and what that did.

    Attributes:
        element: The element's name.
        removed_share: The share of the section cut away.
        removed_volume_share: For a revolved part, of the volume.
        profile: The thinned glass's profile (`BasePrism.from_profile` builds it).
        wall_before_mm, wall_after_mm: The cooling wall, with a scale.
        power_ratio: The target's power, thinned over the element.
        shape: The largest change of the pattern (normalised to its mean).
        noise_power, noise_shape: Those changes' trace noise (their change at the second density).
        invisible: Both changes within `COVERAGE` times their noise (`C-MFG-03`).
        cut: The indices of the dead regions cut.
        kept: The regions not cut, each with why (one that would split the part holds it together).
        stray: The share of the target's light that crossed the glass cut on its way (`DeadRegion.stray`).
    """

    element: str
    removed_share: float
    removed_volume_share: Optional[float]
    profile: Dict[str, Any]
    wall_before_mm: Optional[float]
    wall_after_mm: Optional[float]
    power_ratio: float
    shape: float
    noise_power: float
    noise_shape: float
    invisible: bool
    cut: Tuple[int, ...] = ()
    kept: Tuple[Tuple[int, str], ...] = ()
    stray: float = 0.0

    def build(self, scene: Any, n: float) -> Any:
        """The thinned glass, in ``scene``."""
        from ..optical_elements.prisms.base_prism import BasePrism  # noqa: PLC0415
        glass = BasePrism.from_profile(scene, self.profile, n=n)
        glass.name = self.element
        return glass

    def describe(self) -> str:
        vol = "" if self.removed_volume_share is None else f" ({self.removed_volume_share:.1%} of the volume)"
        wall = ("" if self.wall_before_mm is None else
                f"; cooling wall {self.wall_before_mm:.2f} → {self.wall_after_mm:.2f} mm")
        verdict = "invisible" if self.invisible else "NOT invisible"
        out = (f"{self.element}: {self.removed_share:.1%} of the section cut{vol}{wall}; on the target power "
               f"× {self.power_ratio:.4f} (noise {self.noise_power:.1e}), pattern change {self.shape:.3f} "
               f"(noise {self.noise_shape:.3f}): {verdict}; {self.stray:.1e} of the target's light crossed the "
               "glass cut")
        return "\n".join([out] + [f"  region {i} kept: {why}" for i, why in self.kept])

    def as_dict(self) -> Dict[str, Any]:
        return {"element": self.element, "removed_share": self.removed_share,
                "removed_volume_share": self.removed_volume_share, "wall_before_mm": self.wall_before_mm,
                "wall_after_mm": self.wall_after_mm, "power_ratio": self.power_ratio, "shape": self.shape,
                "noise": {"power": self.noise_power, "shape": self.noise_shape}, "invisible": self.invisible,
                "cut": list(self.cut), "kept": [list(k) for k in self.kept], "stray": self.stray,
                "profile": self.profile}


def _is_line(span: Dict[str, Any]) -> bool:
    curve = span.get("curve")
    kind = curve.get("type", "line") if isinstance(curve, dict) else "line"
    return kind == "line" and span["index_end"] - span["index_start"] == 2


def _signed(points: Sequence[XY]) -> float:
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, list(points[1:]) + [points[0]]))


def cut_profile(element: Any, regions: Sequence[DeadRegion], *, skin: float) -> Tuple[Dict[str, Any], float]:
    """The element's profile with the regions cut away, a ``skin`` kept along every curved face.

    Returns:
        The profile, and the area cut.

    Raises:
        ThinningError: The cut splits the part, or leaves a curved face trimmed.
    """
    profile, cut = _cut(element, regions, skin=skin)
    return profile, float(cut.area)


def _cut(element: Any, regions: Sequence[DeadRegion], *, skin: float) -> Tuple[Dict[str, Any], Any]:
    from shapely.geometry import LineString, Point, Polygon  # noqa: PLC0415
    from shapely.ops import unary_union  # noqa: PLC0415
    from ..core.glass_spans import outline_coords  # noqa: PLC0415
    from ..optical_elements.manufacturing.perturb import profile_of  # noqa: PLC0415
    prof = profile_of(element)
    pts = [tuple(map(float, p)) for p in prof["points"]]
    spans = prof["spans"]
    poly = Polygon(outline_coords(element.path))
    curved = [s for s in spans if not _is_line(s)]
    keep_off = unary_union([LineString(_curve_samples(prof, s)).buffer(skin) for s in curved]) if curved else None
    inside = [r for r in regions if not any(r.touches)]
    if inside:
        raise ThinningError(f"a dead region at ({inside[0].centroid[0]:.3g}, {inside[0].centroid[1]:.3g}) touches "
                            "no face: cutting it leaves a void, not a thinner part")
    cut = unary_union([Polygon(r.polygon) for r in regions])
    if keep_off is not None:
        cut = cut.difference(keep_off)
    cut = unary_union([p.simplify(0.1 * skin) for p in _polys(cut) if p.area > 1e-9 * poly.area])
    if cut.is_empty:
        return prof, cut
    kept = poly.difference(cut)
    parts = sorted(_polys(kept), key=lambda p: -p.area)
    if len(parts) > 1 and parts[1].area > 1e-6 * poly.area:
        raise ThinningError(f"cutting the dead glass splits {getattr(element, 'name', element)!r} in "
                            f"{len(parts)} parts")
    parts[0] = Polygon(parts[0].exterior)                 # a hole the skin leaves is not cut
    ring = list(parts[0].exterior.coords)[:-1]
    if (_signed(ring) > 0) != (_signed(pts) > 0):
        ring.reverse()
    tol = 1e-7 * poly.length

    def at(p: XY) -> int:
        d = [math.dist(p, q) for q in ring]
        k = int(np.argmin(d))
        if d[k] > 1e3 * tol:
            raise ThinningError(f"a curved face's end {p} is not on the thinned outline: the cut reached it")
        return k

    # the curved spans, kept whole: their ends on the ring
    anchors = []
    for s in curved:
        i0, i1 = at(pts[s["index_start"]]), at(pts[s["index_end"] - 1])
        anchors.append((i0, i1, s))
    lines = [s for s in spans if _is_line(s)]
    out_pts: List[XY] = []
    out_nrm: List[Any] = []
    out_spans: List[Dict[str, Any]] = []

    def put(seg_pts: List[XY], normals: List[Any], span: Dict[str, Any]) -> None:
        span = {k: v for k, v in span.items() if k not in ("index_start", "index_end")}
        span["index_start"] = len(out_pts)
        out_pts.extend(seg_pts)
        out_nrm.extend(normals)
        span["index_end"] = len(out_pts)
        out_spans.append(span)

    def line_span(p: XY, q: XY) -> Dict[str, Any]:
        mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        for s in lines:
            a, b = pts[s["index_start"]], pts[s["index_start"] + 1]
            seg = LineString([a, b])
            if seg.distance(Point(p)) < 1e3 * tol and seg.distance(Point(q)) < 1e3 * tol \
                    and seg.distance(Point(mid)) < 1e3 * tol:
                return s
        return {"short_label": "CUT", "long_label": "Dead glass cut", "role": "blocker", "mechanism": None,
                "curve": {"type": "line"}}

    def straight(k0: int, k1: int) -> None:
        """The ring's straight run from vertex k0 to k1 (forward), as line spans, merged by label."""
        run = [ring[k0 % len(ring)]]
        for k in range(k0 + 1, k1 + 1):                 # k1 > k0: once round the ring at most
            run.append(ring[k % len(ring)])
        merged: List[Tuple[List[XY], Dict[str, Any]]] = []
        for p, q in zip(run, run[1:]):
            if math.dist(p, q) <= tol:
                continue
            span = line_span(p, q)
            if merged and merged[-1][1] is span and span.get("short_label") != "CUT" or (
                    merged and merged[-1][1].get("short_label") == "CUT" and span.get("short_label") == "CUT"
                    and abs(_cross(merged[-1][0][0], merged[-1][0][-1], q)) < tol * math.dist(p, q)):
                merged[-1][0][-1] = q
            else:
                merged.append(([p, q], span))
        for seg, span in merged:
            (ax, ay), (bx, by) = seg
            ln = math.hypot(bx - ax, by - ay)
            put(list(seg), [[(by - ay) / ln, -(bx - ax) / ln]] * 2, dict(span, curve={"type": "line"}))

    if not anchors:
        straight(0, len(ring))
    else:
        anchors.sort(key=lambda t: t[0])
        for j, (i0, i1, s) in enumerate(anchors):
            put([pts[k] for k in range(s["index_start"], s["index_end"])],
                [list(map(float, prof["normals"][k])) for k in range(s["index_start"], s["index_end"])], dict(s))
            nxt = anchors[(j + 1) % len(anchors)][0]
            if i1 % len(ring) != nxt % len(ring):
                straight(i1, nxt if nxt > i1 else nxt + len(ring))
    new = dict(prof, points=[list(p) for p in out_pts], normals=out_nrm, spans=out_spans)
    return new, poly.difference(parts[0])


def _cross(a: XY, b: XY, c: XY) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _curve_samples(prof: Dict[str, Any], span: Dict[str, Any]) -> List[XY]:
    return [tuple(map(float, p)) for p in prof["points"][span["index_start"]:span["index_end"]]]


def _efficiency(scene: Any, element: str, build: Any, receiver: Tuple[XY, XY], density: float,
                bins: int, seed: int, max_rays: int) -> Tuple[float, np.ndarray]:
    """The share of the emitted power on the target, and its pattern over the target normalised to its
    mean (a Gaussian kernel a bin wide), with ``build(scene)`` in the element's place if given. The scene
    itself is traced (any glass, a profile's too) and left as it was. Rays dimmer than
    10^-`TRACE_FLOOR_EXP` are not traced."""
    from .stray import _run  # noqa: PLC0415
    from .tolerance_mc import _crossings  # noqa: PLC0415
    had = scene.ray_density
    lists = (list(scene.objs), list(scene.optical_objs))
    if build is not None:
        old = scene.get_object_by_name(element)
        new = build(scene)
        scene.objs[:] = [new if o is old else o for o in lists[0]]
        scene.optical_objs[:] = [new if o is old else o for o in lists[1]]
    scene.ray_density = float(density)
    try:
        _, rays, total = _run(scene, seed, max_rays, record=False, floor_exp=TRACE_FLOOR_EXP)
    finally:
        scene.ray_density = had
        scene.objs[:], scene.optical_objs[:] = lists
    segs = [((float(r.p1["x"]), float(r.p1["y"])), (float(r.p2["x"]), float(r.p2["y"])),
             float(r.brightness_s + r.brightness_p)) for r in rays]
    a, b = receiver
    pos, w = _crossings(segs, a, b)
    if not len(pos) or not total > 0:
        return 0.0, np.zeros(bins)
    length = math.dist(a, b)
    h = length / bins
    centres = (np.arange(bins) + 0.5) * h
    inside = (pos >= 0) & (pos <= length)
    e = np.exp(-0.5 * ((centres[:, None] - pos[None, :]) / h) ** 2) @ w
    mean = float(np.mean(e))
    return float(np.sum(w[inside])) / total, (e / mean if mean > 0 else np.zeros(bins))


def remove_dead_glass(scene: Any, element: str, dead: DeadGlass, *, skin: Optional[float] = None,
                      regions: Optional[Sequence[int]] = None, scale: Any = None, bins: int = 40, seed: int = 0,
                      max_rays: int = 2_000_000) -> Removal:
    """Cut dead glass away, and trace the thinned part against the element (`C-MFG-03`).

    Three traces: the element and the thinned part at the scene's ray density, and the element at
    `NOISE_DENSITY_RATIO` times it. The last one's change of the element's light is the trace noise:
    the removal is invisible when its changes of the target's power and pattern are within `COVERAGE`
    times that.

    Args:
        scene: The scene with the element (not changed).
        element: The glass's name.
        dead: `dead_glass` of it.
        skin: The glass kept along every curved face (default: the dead glass's margin).
        regions: The indices of ``dead.regions`` to cut (default: every one whose cut, alone, leaves the
            part whole; the others are kept, with why).
        scale: A `PhysicalScale`, for the cooling wall before and after.
        bins: The pattern's bins along the target.

    Raises:
        ThinningError: Nothing to cut, a cut that splits the part or trims a curved face, or no element.
    """
    from ..optical_elements.manufacturing.geometry import cooling_wall  # noqa: PLC0415
    from ..optical_elements.generators import generator_of  # noqa: PLC0415
    from ..optical_elements.prisms.base_prism import BasePrism  # noqa: PLC0415
    obj = scene.get_object_by_name(element) if hasattr(scene, "get_object_by_name") else None
    if obj is None:
        raise ThinningError(f"no element {element!r} in the scene")
    skin = dead.margin if skin is None else float(skin)
    kept: List[Tuple[int, str]] = []
    if regions is None:
        picked = []
        for i, r in enumerate(dead.regions):
            try:
                _cut(obj, [r], skin=skin)
                picked.append(i)
            except ThinningError as exc:
                kept.append((i, str(exc)))
    else:
        picked = [int(i) for i in regions]
    chosen = [dead.regions[i] for i in picked]
    if not chosen:
        raise ThinningError("no dead region to cut" + (f": {kept[0][1]}" if kept else ""))
    profile, cut = _cut(obj, chosen, skin=skin)
    if cut.is_empty:
        raise ThinningError("the skin along the curved faces leaves nothing to cut")
    from shapely.geometry import Polygon  # noqa: PLC0415
    whole = Polygon(dead.outline)
    n = float(obj.refIndex)
    vol_share = None if dead.axis is None else float(_pappus(cut, dead.axis) / _pappus(whole, dead.axis))
    w0 = w1 = None
    if scale is not None:
        g = generator_of(obj)
        w0 = cooling_wall(obj, scale, generator=g).wall_mm
        from ..core.scene import Scene  # noqa: PLC0415
        w1 = cooling_wall(BasePrism.from_profile(Scene(), profile, n=n), scale, generator=g).wall_mm

    def build(sc: Any) -> Any:
        glass = BasePrism.from_profile(sc, profile, n=n)
        glass.name = element
        return glass

    d = float(getattr(scene, "ray_density", 1.0))
    eta0, e0 = _efficiency(scene, element, None, dead.receiver, d, bins, seed, max_rays)
    if not eta0 > 0:
        raise ThinningError(f"no light reaches the target {dead.receiver!r}")
    eta1, e1 = _efficiency(scene, element, build, dead.receiver, d, bins, seed, max_rays)
    eta0b, e0b = _efficiency(scene, element, None, dead.receiver, d * NOISE_DENSITY_RATIO, bins, seed, max_rays)
    dp, shape = eta1 / eta0 - 1.0, float(np.max(np.abs(e1 - e0)))
    noise_p, noise_s = abs(eta0b / eta0 - 1.0), float(np.max(np.abs(e0b - e0)))
    invisible = abs(dp) <= COVERAGE * noise_p + 1e-12 and shape <= COVERAGE * noise_s + 1e-12
    return Removal(element, float(cut.area / whole.area), vol_share, profile, w0, w1, float(1.0 + dp), shape,
                   float(noise_p), noise_s, bool(invisible), tuple(picked), tuple(kept),
                   float(sum(r.stray for r in chosen)))


# --- constrain, then relax ------------------------------------------------------------------------

@dataclass(frozen=True)
class SweepRow:
    """One design of a sweep.

    Attributes:
        value: The parameter it was built with.
        wall_mm: Its cooling wall.
        cycle_s: Its cycle band (low, high), s, with a material; else None.
        efficiency: The share of the emitted power on the target.
        within: Its wall is within the constraint (True when there is none).
    """

    value: Any
    wall_mm: float
    cycle_s: Optional[Tuple[float, float]]
    efficiency: float
    within: bool

    def as_dict(self) -> Dict[str, Any]:
        return {"value": self.value, "wall_mm": self.wall_mm,
                "cycle_s": None if self.cycle_s is None else list(self.cycle_s), "efficiency": self.efficiency,
                "within": self.within}


@dataclass(frozen=True)
class DesignSweep:
    """A design swept over a parameter, with its wall constrained and then relaxed.

    Attributes:
        rows: Each design, in the order swept.
        max_cooling_wall: The constraint, mm (None: none).
        constrained: The index of the most efficient design within it (None if no design is).
        relaxed: The index of the most efficient design of all.
        skipped: The values whose design is not a part (its outline crosses itself), with why.
    """

    rows: Tuple[SweepRow, ...]
    max_cooling_wall: Optional[float]
    constrained: Optional[int]
    relaxed: int
    skipped: Tuple[Tuple[Any, str], ...] = ()

    @property
    def gain(self) -> Optional[float]:
        """What relaxing the constraint buys: the relaxed design's efficiency over the constrained one's, less 1."""
        if self.constrained is None:
            return None
        return self.rows[self.relaxed].efficiency / self.rows[self.constrained].efficiency - 1.0

    def describe(self) -> str:
        lines = []
        for i, r in enumerate(self.rows):
            cyc = "" if r.cycle_s is None else f", cycle {r.cycle_s[0]:.3g}–{r.cycle_s[1]:.3g} s"
            mark = (" ← constrained" if i == self.constrained else "") + (" ← relaxed" if i == self.relaxed else "")
            lines.append(f"  {r.value!s:>10}: wall {r.wall_mm:.2f} mm{cyc}, efficiency {r.efficiency:.4f}"
                         f"{'' if r.within else ' (over the wall)'}{mark}")
        head = ("no constraint" if self.max_cooling_wall is None else f"wall at most {self.max_cooling_wall:g} mm")
        if self.gain is not None and self.constrained != self.relaxed:
            c, x = self.rows[self.constrained], self.rows[self.relaxed]
            head += (f": relaxing it buys {self.gain:+.1%} efficiency for {x.wall_mm - c.wall_mm:+.2f} mm of wall"
                     + ("" if c.cycle_s is None or x.cycle_s is None else
                        f" ({x.cycle_s[0] - c.cycle_s[0]:+.3g} to {x.cycle_s[1] - c.cycle_s[1]:+.3g} s of cycle)"))
        elif self.constrained is None:
            head += ": no design is within it"
        else:
            head += ": the best design is within it"
        lines += [f"  {v!s:>10}: not a part ({why.split(': ', 1)[-1].split(' (')[0]})" for v, why in self.skipped]
        return "\n".join([head] + lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"rows": [r.as_dict() for r in self.rows], "max_cooling_wall": self.max_cooling_wall,
                "constrained": self.constrained, "relaxed": self.relaxed, "gain": self.gain,
                "skipped": [[v, why] for v, why in self.skipped]}


def design_sweep(builder: Any, params: Sequence[Any], *, element: str, receiver: Sequence[Sequence[float]],
                 scale: Any, max_cooling_wall: Optional[float] = None, material: Any = None,
                 grade: str = "commercial", bins: int = 40, seed: int = 0,
                 max_rays: int = 2_000_000) -> DesignSweep:
    """Schaub's "constrain, then relax": the most efficient design whose cooling wall is within
    ``max_cooling_wall``, and what relaxing the constraint buys.

    A design code left to itself "fills the world" with plastic (Schaub §4.4): a thicker part often
    scores better. So the designs are built, each one's cooling wall measured and its efficiency on
    the target traced, the best within the wall picked, and the best of all set against it, with the
    wall and cycle it costs.

    Args:
        builder: ``builder(value)`` returns a scene holding the glass ``element`` and its source.
        params: The values to build with.
        element: The glass's name in each scene.
        receiver: The target, [[x, y], [x, y]].
        scale: A `PhysicalScale`, for the walls.
        max_cooling_wall: The constraint, mm; None for none.
        material: A material (or its key), for each design's cycle band.
        grade: The cycle's grade (`cycle_estimate`).

    Raises:
        ThinningError: No values, a scene without the element, or no light on the target in any design.
    """
    from ..optical_elements.manufacturing.geometry import cooling_wall  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    from ..optical_elements.manufacturing.thermal import cycle_estimate  # noqa: PLC0415
    from ..optical_elements.generators import generator_of  # noqa: PLC0415
    from .stray import _receiver  # noqa: PLC0415
    values = list(params)
    if not values:
        raise ThinningError("at least one value to sweep")
    if max_cooling_wall is not None and not max_cooling_wall > 0:
        raise ThinningError(f"max_cooling_wall is positive, mm, got {max_cooling_wall!r}")
    rec = _receiver(receiver)
    rows: List[SweepRow] = []
    skipped: List[Tuple[Any, str]] = []
    for v in values:
        scene = builder(v)
        obj = scene.get_object_by_name(element) if hasattr(scene, "get_object_by_name") else None
        if obj is None:
            raise ThinningError(f"builder({v!r}) gives no glass {element!r}")
        try:
            wall = float(cooling_wall(obj, scale, generator=generator_of(obj)).wall_mm)
        except ManufacturingError as exc:
            skipped.append((v, str(exc)))
            continue
        cyc = None
        if material is not None:
            band = cycle_estimate(wall, material, grade).cycle
            cyc = (float(band.low), float(band.high))
        eta, _ = _efficiency(scene, element, None, rec,
                             float(getattr(scene, "ray_density", 1.0)), bins, seed, max_rays)
        rows.append(SweepRow(v, wall, cyc, float(eta), max_cooling_wall is None or wall <= max_cooling_wall))
    if not any(r.efficiency > 0 for r in rows):
        raise ThinningError(f"no design sends light to the target {receiver!r}"
                            + (f" ({len(skipped)} not a part: {skipped[0][1]})" if skipped else ""))
    within = [i for i, r in enumerate(rows) if r.within]
    best = max(range(len(rows)), key=lambda i: rows[i].efficiency)
    con = max(within, key=lambda i: rows[i].efficiency) if within else None
    return DesignSweep(tuple(rows), None if max_cooling_wall is None else float(max_cooling_wall), con, best,
                       tuple(skipped))


# --- a part moulded in layers --------------------------------------------------------------------

@dataclass(frozen=True)
class Seam:
    """Where a layer interface meets the outline.

    Attributes:
        point: The point, design units.
        face: The face's functional label.
        mechanism: What the face does to the light there (``"refract"``, ``"reflect"``, ``"tir"``, None).
        flagged: The face reflects (TIR or a mirror): a seam on it scatters the light it turns.
    """

    point: XY
    face: str
    mechanism: Optional[str]
    flagged: bool

    def as_dict(self) -> Dict[str, Any]:
        return {"point": list(self.point), "face": self.face, "mechanism": self.mechanism, "flagged": self.flagged}


@dataclass(frozen=True)
class SplitReport:
    """A part moulded in layers stacked along a direction (`split_report`).

    Attributes:
        element: The element's name.
        direction: The stacking direction (the pull, or the revolve axis).
        fractions: Each layer's share of the part's height along it.
        interfaces: Each interface's position along the direction and its seams.
        walls_mm: Each layer's cooling wall.
        single_wall_mm: The part's cooling wall, moulded in one shot.
        cooling_s: The longest layer's cooling band against the single shot's, (low, high) each, with a
            material; else None.
    """

    element: str
    direction: XY
    fractions: Tuple[float, ...]
    interfaces: Tuple[Tuple[float, Tuple[Seam, ...]], ...]
    walls_mm: Tuple[float, ...]
    single_wall_mm: float
    cooling_s: Optional[Dict[str, Tuple[float, float]]] = None

    @property
    def flagged(self) -> List[Seam]:
        return [s for _, seams in self.interfaces for s in seams if s.flagged]

    def describe(self) -> str:
        lines = [f"{self.element} in {len(self.fractions)} layers along ({self.direction[0]:.3g}, "
                 f"{self.direction[1]:.3g}): walls {', '.join(f'{w:.2f}' for w in self.walls_mm)} mm against "
                 f"{self.single_wall_mm:.2f} mm in one shot; same polymer, so the interfaces bend no light"]
        if self.cooling_s:
            one, lay = self.cooling_s["single"], self.cooling_s["longest_layer"]
            lines.append(f"  cooling: the thickest layer {lay[0]:.3g}–{lay[1]:.3g} s against {one[0]:.3g}–{one[1]:.3g} s")
        for at, seams in self.interfaces:
            faces = ", ".join(f"{s.face} ({s.mechanism or 'no mechanism'})" + (" FLAGGED" if s.flagged else "")
                              for s in seams)
            lines.append(f"  interface at {at:.3g}: meets {faces}")
        if self.flagged:
            lines.append(f"  {len(self.flagged)} seam(s) on a reflecting face: move the interface, or keep that "
                         "face in one layer")
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"element": self.element, "direction": list(self.direction), "fractions": list(self.fractions),
                "interfaces": [{"at": at, "seams": [s.as_dict() for s in seams]} for at, seams in self.interfaces],
                "walls_mm": list(self.walls_mm), "single_wall_mm": self.single_wall_mm,
                "cooling_s": None if self.cooling_s is None else {k: list(v) for k, v in self.cooling_s.items()},
                "flagged": len(self.flagged)}


def split_report(element: Any, scale: Any, *, direction: Optional[Sequence[float]] = None,
                 fractions: Optional[Sequence[float]] = None, material: Any = None) -> SplitReport:
    """A part moulded in layers: where the interfaces meet its faces, and each layer's wall.

    The layers are stacked along ``direction`` (by default the revolve axis, else +y), each a share
    of the part's height along it (by default `thermal.LAYERS`: a skin, the preform, a skin). They are
    one polymer, so an interface bends no light; but where it reaches a face it leaves a seam, and a
    seam on a face that reflects the light (TIR, a mirror) scatters what that face turns: it is flagged.

    Raises:
        ThinningError: Fractions that are not positive or do not sum to 1, or no direction.
    """
    from shapely.geometry import LineString, Point, Polygon, box  # noqa: PLC0415
    from shapely import affinity  # noqa: PLC0415
    from ..core.glass_spans import outline_coords  # noqa: PLC0415
    from ..optical_elements.manufacturing.thermal import LAYERS, cooling_estimate  # noqa: PLC0415
    from ..optical_elements.manufacturing.scale import require_scale  # noqa: PLC0415
    scale = require_scale(scale, what="split_report")
    f = tuple(float(x) for x in (LAYERS if fractions is None else fractions))
    if len(f) < 2 or any(x <= 0 for x in f) or abs(sum(f) - 1.0) > 1e-9:
        raise ThinningError(f"layer fractions are at least two, positive, and sum to 1; got {fractions!r}")
    if direction is None:
        ax = _axis_of(element, None)
        direction = ax[1] if ax is not None else (0.0, 1.0)
    dx, dy = float(direction[0]), float(direction[1])
    nd = math.hypot(dx, dy)
    if not nd > 0:
        raise ThinningError("the stacking direction has no length")
    dx, dy = dx / nd, dy / nd
    poly = Polygon(outline_coords(element.path))
    # in a frame whose y is the direction: the layers are horizontal strips
    ang = math.degrees(math.atan2(dy, dx)) - 90.0
    rot = affinity.rotate(poly, -ang, origin=(0, 0))
    x0, y0, x1, y1 = rot.bounds
    cuts = [y0 + (y1 - y0) * c for c in np.cumsum(f)[:-1]]
    edges = [y0] + cuts + [y1]

    def wall_of(g: Any) -> float:
        from shapely.ops import polylabel  # noqa: PLC0415
        best = 0.0
        for part in _polys(g):
            c = polylabel(part, 1e-6 * (y1 - y0))
            best = max(best, 2.0 * part.exterior.distance(c))
        return best

    walls = tuple(float(scale.mm(wall_of(rot.intersection(box(x0 - 1, lo, x1 + 1, hi)))))
                  for lo, hi in zip(edges, edges[1:]))
    from ..optical_elements.manufacturing.perturb import profile_of  # noqa: PLC0415
    prof = profile_of(element)
    spans = [(sp, LineString([tuple(map(float, q)) for q in prof["points"][sp["index_start"]:sp["index_end"]]]))
             for sp in prof["spans"] if sp["index_end"] - sp["index_start"] >= 2]
    interfaces = []
    for c in cuts:
        line = affinity.rotate(LineString([(x0 - 1, c), (x1 + 1, c)]), ang, origin=(0, 0))
        hit = line.intersection(poly.exterior)
        pts = [hit] if hit.geom_type == "Point" else [g for g in getattr(hit, "geoms", []) if g.geom_type == "Point"]
        seams = []
        for p in sorted(pts, key=lambda q: (q.x, q.y)):
            sp = min(spans, key=lambda t: t[1].distance(Point(p.x, p.y)))[0]
            name, mech = str(sp.get("short_label") or "?"), sp.get("mechanism")
            seams.append(Seam((float(p.x), float(p.y)), name, mech, mech in ("tir", "reflect")))
        at = float(c - y0) / (y1 - y0) if y1 > y0 else 0.0
        interfaces.append((at, tuple(seams)))
    single = float(scale.mm(wall_of(poly)))
    cool = None
    if material is not None:
        one, lay = cooling_estimate(single, material), cooling_estimate(max(walls), material)
        cool = {"single": (float(one.low), float(one.high)), "longest_layer": (float(lay.low), float(lay.high))}
    return SplitReport(str(getattr(element, "name", "")), (dx, dy), f, tuple(interfaces), walls, single, cool)


# --- a part cut in two, as a module -----------------------------------------------------------

@dataclass(frozen=True)
class AssemblyPart:
    """One moulding of a split assembly (or the one-piece part): its wall, cycle band, mass, coatings and cost
    per piece (tooling, moulding, coating) at the cycle band's ends."""

    name: str
    wall_mm: float
    cycle_s: Tuple[float, float]
    mass_g: float
    coatings: float
    cost_eur: Tuple[float, float]

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "wall_mm": self.wall_mm, "cycle_s": list(self.cycle_s), "mass_g": self.mass_g,
                "coatings": self.coatings, "cost_eur": list(self.cost_eur)}


@dataclass(frozen=True)
class AssemblyCost:
    """A part cut in two parts against the part in one (`split_assembly_cost`).

    Attributes:
        one: The one-piece part.
        parts: The split assembly's parts.
        assembly_s: The time to assemble the parts, s; assembly_eur its cost at the operator's rate.
        module_eur: The split module's cost (its parts, the assembly), € per piece at the cycle band's ends.
    """

    one: AssemblyPart
    parts: Tuple[AssemblyPart, ...]
    assembly_s: float
    assembly_eur: float
    module_eur: Tuple[float, float]

    @property
    def change(self) -> Tuple[float, float]:
        """The module's cost over the one-piece part's, less 1, at each end of the band."""
        return tuple(m / o - 1.0 for m, o in zip(self.module_eur, self.one.cost_eur))

    def describe(self) -> str:
        rows = [self.one] + list(self.parts)
        lines = ["  part        wall mm   cycle s      mass g  coatings  € per piece"]
        lines += [f"  {r.name:<10} {r.wall_mm:7.2f}   {r.cycle_s[0]:4.0f}–{r.cycle_s[1]:<4.0f}  {r.mass_g:8.2f}  "
                  f"{r.coatings:8.0f}  {r.cost_eur[0]:.3f}–{r.cost_eur[1]:.3f}" for r in rows]
        lo, hi = self.change
        lines.append(f"  in {len(self.parts)} parts: {self.module_eur[0]:.3f}–{self.module_eur[1]:.3f} € with "
                     f"{self.assembly_s:.0f} s of assembly ({self.assembly_eur:.3f} €), {100 * lo:+.1f}% to "
                     f"{100 * hi:+.1f}% against one part")
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"one": self.one.as_dict(), "parts": [p.as_dict() for p in self.parts], "assembly_s": self.assembly_s,
                "assembly_eur": self.assembly_eur, "module_eur": list(self.module_eur), "change": list(self.change)}


def split_assembly_cost(one: Any, parts: Sequence[Any], scale: Any, *, material: Any, assembly_s: float,
                        extra_coatings: float = 1.0, generator: Any = None, grade: str = "commercial",
                        inputs: Any = None, volume: Optional[float] = None) -> AssemblyCost:
    """A part cut in parts, costed as a module against the part in one.

    Each glass's cooling wall gives its cycle band (`cycle_estimate`), its section its mass; its cost per piece
    is `part_cost` at each end of the band. A part of the split carries ``extra_coatings`` more coatings than
    the one-piece part (its face on the gap, coated against the gap's two Fresnel reflections); the module adds
    ``assembly_s`` at the operator's rate (`module_cost`).

    Args:
        one: The one-piece glass. parts: The split's glasses.
        scale: mm per design unit. material: The material (a key or a `MoldingMaterial`).
        assembly_s: Seconds to assemble the parts. extra_coatings: Coatings each part adds.
        generator: How a section makes the solid (by default each element's own).
        inputs: Cost inputs (`cost_inputs`); their ``coatings`` is the one-piece part's.

    Raises:
        ThinningError: No parts, or a negative assembly time or coating count.
    """
    from ..optical_elements import manufacturing as mfg  # noqa: PLC0415
    if not parts:
        raise ThinningError("split_assembly_cost: no parts")
    if assembly_s < 0 or extra_coatings < 0:
        raise ThinningError("split_assembly_cost: the assembly time and the extra coatings are not negative")
    mat = mfg.material(material) if isinstance(material, str) else material
    price = mfg.material_price(mat)
    base = inputs if inputs is not None else mfg.cost_inputs()

    def row(g: Any, name: str, coatings: float) -> Tuple[AssemblyPart, Tuple[Any, Any]]:
        c = base.with_(coatings=mfg.Override(coatings, "1", "the split's coated faces")) if coatings != base["coatings"] else base
        wall = float(mfg.cooling_wall(g, scale, generator=generator).wall_mm)
        cyc = mfg.cycle_estimate(wall, mat, grade).cycle
        mass = float(mfg.volume_mass(g, scale, material=mat, generator=generator).mass_g)
        costs = tuple(mfg.part_cost(t, mass, price, c, volume) for t in (cyc.low, cyc.high))
        return AssemblyPart(name, wall, (float(cyc.low), float(cyc.high)), mass, float(coatings),
                            tuple(float(k.total) for k in costs)), costs

    one_row, _ = row(one, str(getattr(one, "name", "") or "one piece"), base["coatings"])
    rows, costs = [], []
    for i, g in enumerate(parts):
        r, k = row(g, str(getattr(g, "name", "") or f"part {i + 1}"), base["coatings"] + extra_coatings)
        rows.append(r)
        costs.append(k)
    modules = [mfg.module_cost([(k[end], 1) for k in costs], assembly_s=assembly_s, inputs=base) for end in (0, 1)]
    return AssemblyCost(one_row, tuple(rows), float(assembly_s), float(modules[0]["assembly"]),
                        tuple(float(m["total"]) for m in modules))


# --- the pitch of a periodic Köhler array ---------------------------------------------------------

@dataclass(frozen=True)
class PitchRow:
    """One pitch of a periodic Köhler array.

    Attributes:
        pitch: The channel pitch, design units; pitch_mm, mm. channels: Across the aperture.
        separation_mm: The distance between the arrays. thickness_mm: The plate's, its outline's height.
        wall_mm, cycle_s: Its cooling wall and cycle band.
        gap_loss: The junctions' share of the lens's étendue (light the tool's rounding sends between
            channels). mismatch: The largest (U1 − U2) / U1 of a channel (0 for a matched array).
        power, shape: When traced, the share of the beam on the far receiver and the pattern's shape
            difference from the first pitch's (``max``, ``rms``, ``rms_noise``: `PatternSweep`).
    """

    pitch: float
    pitch_mm: float
    channels: int
    separation_mm: float
    thickness_mm: float
    wall_mm: float
    cycle_s: Tuple[float, float]
    gap_loss: float
    mismatch: float
    power: Optional[float] = None
    shape: Optional[Dict[str, float]] = None

    def as_dict(self) -> Dict[str, Any]:
        return {k: (list(v) if isinstance(v, tuple) else v) for k, v in self.__dict__.items()}


@dataclass(frozen=True)
class PitchSweep:
    """A periodic Köhler array's pitch swept (`pitch_sweep`)."""

    rows: Tuple[PitchRow, ...]
    aperture_mm: float
    half_angle_deg: float
    blend_mm: float

    def describe(self) -> str:
        lines = [f"Köhler array {self.aperture_mm:.3g} mm across, ±{self.half_angle_deg:.3g}°, junctions rounded over "
                 f"{self.blend_mm:.3g} mm",
                 "  pitch mm  channels  thickness  wall mm  cycle s    gap loss   shape change (noise)"]
        for r in self.rows:
            shape = "—" if r.shape is None else f"{r.shape['rms']:.3f} ({r.shape['rms_noise']:.3f})"
            lines.append(f"  {r.pitch_mm:8.3g}  {r.channels:8d}  {r.thickness_mm:7.2f}    {r.wall_mm:6.2f}  "
                         f"{r.cycle_s[0]:4.0f}–{r.cycle_s[1]:<4.0f}  {100 * r.gap_loss:7.2f}%   {shape}")
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"rows": [r.as_dict() for r in self.rows], "aperture_mm": self.aperture_mm,
                "half_angle_deg": self.half_angle_deg, "blend_mm": self.blend_mm}


def pitch_sweep(pitches: Sequence[float], *, aperture: float, half_angle_deg: float, blend_width: float, scale: Any,
                material: Any, n: Optional[float] = None, generator: Any = None, grade: str = "commercial",
                trace: bool = True, bins: int = 24, seeds: Sequence[int] = (1, 2, 3), density: float = 5.0,
                max_rays: int = 2_000_000) -> PitchSweep:
    """A periodic Köhler array (`PeriodicKohlerLens.for_beam`) at each pitch: its wall, cycle band, gap loss and,
    traced, its far pattern's shape against the first pitch's.

    Args:
        pitches: Channel pitches, design units; each must divide half the aperture (the axis is a junction).
        aperture: The array's width, design units. half_angle_deg: The beam's half-angle in air.
        blend_width: The tool's rounding at each junction, design units (`KohlerLens`'s ``blend_width``).
        scale: mm per design unit. material: The material (its index, unless ``n`` is given; its cycle).
        generator: How the section makes the solid; by default extruded the aperture's length (a square plate).
        trace: Trace each array (Fresnel reflection off) under a beam of the half-angle filling the aperture,
            onto a receiver ten apertures below, ``bins`` bins, one trace per seed (`pattern_sweep`).

    Raises:
        ThinningError: No pitches, or a pitch that does not divide half the aperture.
    """
    from ..core.scene import Scene  # noqa: PLC0415
    from ..core.scene_objs.light_source.beam import Beam  # noqa: PLC0415
    from ..optical_elements import manufacturing as mfg  # noqa: PLC0415
    from ..optical_elements.generators import Extrude  # noqa: PLC0415
    from ..optical_elements.prisms.kohler import PeriodicKohlerLens  # noqa: PLC0415
    from .misalignment import pattern_sweep as _pattern_sweep  # noqa: PLC0415
    if not pitches:
        raise ThinningError("pitch_sweep: at least one pitch")
    mat = mfg.material(material) if isinstance(material, str) else material
    n = float(mat.n_d) if n is None else float(n)
    gen = generator if generator is not None else Extrude(float(aperture))
    counts = []
    for p in pitches:
        c = aperture / (2.0 * p)
        if not p > 0 or abs(c - round(c)) > 1e-9 * max(1.0, c) or round(c) < 1:
            raise ThinningError(f"pitch_sweep: the pitch {p} does not divide half the aperture {aperture / 2}")
        counts.append(int(round(c)))

    def lens(scene: Any, k: int) -> Any:
        return PeriodicKohlerLens.for_beam(scene, half_angle_deg, (0.0, 0.0), pitches[k], counts[k], blend_width, n,
                                           name="array", partial_reflect=False)

    rows = []
    for k, p in enumerate(pitches):
        g = lens(Scene(), k)
        xs, ys = zip(*_coords_of(g))
        wall = float(mfg.cooling_wall(g, scale, generator=gen).wall_mm)
        cyc = mfg.cycle_estimate(wall, mat, grade).cycle
        r = g.report()
        rows.append(PitchRow(float(p), float(scale.mm(p)), 2 * counts[k], float(scale.mm(g.separation)),
                             float(scale.mm(max(ys) - min(ys))), wall, (float(cyc.low), float(cyc.high)),
                             float(r["blend_share"]), float(max(abs(m) for m in g.mismatch))))
    if trace:
        depth = FAR_RECEIVER * aperture
        half = depth * math.tan(math.radians(half_angle_deg)) * 1.5 + aperture

        def scene_of(k: int) -> Any:
            s = Scene()
            s.add_object(lens(s, k))
            top = 0.5 * aperture
            s.add_object(Beam(s, {"p1": {"x": -0.5 * aperture, "y": top}, "p2": {"x": 0.5 * aperture, "y": top},
                                  "emisAngle": 2.0 * half_angle_deg, "random": True}))
            s.ray_density = float(density)
            return s

        sw = _pattern_sweep(scene_of, list(range(len(pitches))), [[half, -depth], [-half, -depth]], bins=bins,
                            seeds=seeds, reference=0, max_rays=max_rays)
        total = sw.rows[0].power
        rows = [PitchRow(**{**r.__dict__, "power": float(sw.rows[k].power / total),
                            "shape": sw.shape_difference(k)}) for k, r in enumerate(rows)]
    return PitchSweep(tuple(rows), float(scale.mm(aperture)), float(half_angle_deg), float(scale.mm(blend_width)))


def _coords_of(g: Any) -> List[XY]:
    from ..core.glass_spans import outline_coords  # noqa: PLC0415
    return [tuple(map(float, q)) for q in outline_coords(g.path, max_sag=1e-4)]


__all__ = ["COVERAGE", "DESIGN_SHARE", "FAR_RECEIVER", "NOISE_DENSITY_RATIO", "TRACE_FLOOR_EXP", "AssemblyCost", "AssemblyPart", "DeadGlass", "DeadRegion", "DesignSweep", "PitchRow", "PitchSweep", "Removal",
           "Seam", "SplitReport", "SweepRow", "ThinningError", "cut_profile", "dead_glass", "design_sweep",
           "pitch_sweep", "remove_dead_glass", "split_assembly_cost", "split_report"]
