"""
Python-specific module: geometry measured on a designed optic, for moulding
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
Geometry measured on the optic (`manufacturability`, `C-MFG-01`, `C-MFG-12`)
===============================================================================
What a moulder asks of a part's shape, measured on the designed glass's outline
(its path, arcs and curves sampled by `outline_coords`), in mm through a
`PhysicalScale` that every measure requires:
- `cooling_wall`: the diameter and place of the largest inscribed circle, the
  wall cooling time goes with (Schaub, Molded Optics, Ch. 4); for a revolved
  part, where it sits against the axis, and the axial wall;
- `wall_map`: the wall along the inward normal around the outline, and its
  largest-to-smallest ratio;
- `volume_mass`: the solid's volume (Pappus for a revolved part, area × length
  for an extruded one) and its shot mass from the material's specific gravity;
- `planarity`: each face's sag over its chord (Schaub: near-flat faces warp);
- `demould`: whether the part leaves its mould along the pull direction, with
  each face's draft and mould half;
- `gate_edge`: the edge where the gate sits, the section the melt enters by;
- `flow_path_min_wall`: the thinnest wall the melt must pass to fill each
  region from the gate, against the region's own wall (Schaub Fig. 4.11).

Every measure first checks the outline is valid and refuses a self-crossing
one by name, with where it crosses (`C-MFG-12`): a crossing outline is not a
part, and shapely's measures of it are meaningless.
===============================================================================
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import polylabel
from shapely.validation import explain_validity

from ...core.glass_spans import glass_spans, outline_coords
from ..generators import Extrude, Free, Revolve, generator_of, offers
from .scale import PhysicalScale, require_scale
from .sourced import ManufacturingError

#: How finely arcs and curves are sampled, design units of sag (F9's measurement used 1e-4).
MAX_SAG = 1e-4

XY = Tuple[float, float]


# --- the outline, checked -------------------------------------------------------------------

def _element(obj: Any) -> Tuple[Any, Any]:
    """(element, material or None): a `MoldedPart` answers with both."""
    from .part import MoldedPart  # noqa: PLC0415 -- part imports nothing of this module; kept local for clarity
    if isinstance(obj, MoldedPart):
        return obj.element, obj.material
    return obj, None


def _label(element: Any) -> str:
    name = getattr(element, "name", None)
    return f"{type(element).__name__} {name!r}" if name else type(element).__name__


def outline_polygon(obj: Any, max_sag: float = MAX_SAG) -> Polygon:
    """The element's outline as a valid polygon, counter-clockwise; an invalid one is refused.

    Raises:
        ManufacturingError: An element with no glass outline (a mirror), or an outline that
            crosses itself, named with where (`C-MFG-12`).
    """
    element, _ = _element(obj)
    path = getattr(element, "path", None)
    if not path or len(path) < 3:
        raise ManufacturingError(f"{_label(element)} has no glass outline to measure (a mirror, or a part of "
                                 "several pieces): the geometry measures are of a moulded glass")
    ring = outline_coords(path, max_sag=max_sag)
    poly = Polygon(ring)
    if not poly.is_valid:
        raise ManufacturingError(
            f"{_label(element)}: its outline is not a valid polygon ({explain_validity(poly)}), so it is not "
            "measured: a self-crossing outline is not a part. Check the design's parameters; buffer(0) would "
            "split it into pieces that are not the design either")
    return orient(poly, 1.0)


def _revolve(element: Any, generator: Any) -> Optional[Revolve]:
    g = generator if generator is not None else generator_of(element)
    if isinstance(g, dict):
        from ..generators import generator_from_dict  # noqa: PLC0415
        g = generator_from_dict(g)
    return g if isinstance(g, Revolve) else None


def _generator(element: Any, generator: Any) -> Any:
    g = generator if generator is not None else generator_of(element)
    if isinstance(g, dict):
        from ..generators import generator_from_dict  # noqa: PLC0415
        g = generator_from_dict(g)
    return g


def _axis_frame(rev: Revolve) -> Tuple[XY, XY, XY]:
    """(point, direction, normal) of a revolve axis."""
    (px, py), (dx, dy) = rev.point, rev.direction
    return (px, py), (dx, dy), (-dy, dx)


def _span_of(poly: Polygon) -> float:
    x0, y0, x1, y1 = poly.bounds
    return math.hypot(x1 - x0, y1 - y0)


def _chord_through(poly: Polygon, point: XY, direction: XY, reach: float) -> Tuple[float, Optional[XY], Optional[XY]]:
    """The piece of the line through ``point`` along ``direction`` inside ``poly`` that contains the
    point (or is nearest it): its length and ends."""
    (x, y), (dx, dy) = point, direction
    line = LineString([(x - reach * dx, y - reach * dy), (x + reach * dx, y + reach * dy)])
    cut = poly.intersection(line)
    pieces = [g for g in getattr(cut, "geoms", [cut]) if isinstance(g, LineString) and g.length > 0]
    if not pieces:
        return 0.0, None, None
    p = Point(point)
    best = min(pieces, key=lambda g: g.distance(p))
    a, b = best.coords[0], best.coords[-1]
    return best.length, (a[0], a[1]), (b[0], b[1])


# --- the cooling wall (C-MFG-01) --------------------------------------------------------------

@dataclass(frozen=True)
class CoolingWall:
    """The largest inscribed circle of the section: the wall cooling time goes with.

    Attributes:
        wall_mm: Its diameter, mm (for an extruded part, no more than the length).
        diameter: Its diameter, design units.
        centre: Where it is, design units (one of two places, mirrored, in a symmetric part).
        scale: The scale it was measured at.
        generator: ``"revolve"``, ``"extrude"``, ``"free"`` or ``"none"`` (the section alone).
        axis_distance: For a revolved part, the centre's distance from the axis, design units.
        on_axis: For a revolved part, whether the circle reaches the axis: the thickest wall is the
            centre, not a ring.
        axial_wall_mm: For a revolved part, the section's chord along the axis, mm.
        note: What the measure means for this generator.
    """

    wall_mm: float
    diameter: float
    centre: XY
    scale: PhysicalScale
    generator: str
    axis_distance: Optional[float] = None
    on_axis: Optional[bool] = None
    axial_wall_mm: Optional[float] = None
    note: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"wall_mm": self.wall_mm, "diameter": self.diameter, "centre": list(self.centre),
                "generator": self.generator, "axis_distance": self.axis_distance, "on_axis": self.on_axis,
                "axial_wall_mm": self.axial_wall_mm, "note": self.note, "scale": self.scale.describe()}


def cooling_wall(obj: Any, scale: PhysicalScale, *, generator: Any = None, max_sag: float = MAX_SAG,
                 precision: Optional[float] = None) -> CoolingWall:
    """The part's cooling wall: the diameter and place of the largest circle inscribed in its section.

    A slab of thickness t gives t, a disc of radius r gives 2r, an RXI its ring (`C-MFG-01`). The
    vertical chord a sag table gives overstates it where the faces slope (F9's RXI: 2.48 against
    2.285).

    For a revolved part the section is the whole meridian section, both sides of the axis. The
    largest sphere inscribed in the solid then has the circle's diameter wherever the circle sits: a
    sphere's meridian section is the circle, and revolving a point moves it no closer to the section's
    boundary. What changes on the axis is the shape of the thick region (a lump rather than a ring),
    so the result says where the circle sits, and gives the axial wall to compare.

    Args:
        obj: A designed glass, or a `MoldedPart`.
        scale: mm per design unit (`PhysicalScale`); required.
        generator: How the section makes the solid; by default the one declared on the element.
        max_sag: How finely curves are sampled, design units.
        precision: polylabel's tolerance, design units; by default 1e-6 of the outline's size.
    """
    scale = require_scale(scale, what="cooling_wall")
    element, _ = _element(obj)
    poly = outline_polygon(element, max_sag)
    tol = precision if precision is not None else 1e-6 * _span_of(poly)
    c = polylabel(poly, tol)
    diameter = 2.0 * poly.exterior.distance(c)
    wall = diameter
    g = _generator(element, generator)
    kind = getattr(g, "kind", "none") if g is not None else "none"
    out: Dict[str, Any] = {}
    note = "the section's largest inscribed circle"
    if isinstance(g, Revolve):
        (px, py), (dx, dy), (nx, ny) = _axis_frame(g)
        dist = abs((c.x - px) * nx + (c.y - py) * ny)
        # The largest circle need not be unique (a flat slab's slides along its mid-line), and polylabel's
        # choice among equals depends on the shapely version: test the circle at c's foot on the axis.
        foot = Point(c.x - dist * math.copysign(1.0, (c.x - px) * nx + (c.y - py) * ny) * nx,
                     c.y - dist * math.copysign(1.0, (c.x - px) * nx + (c.y - py) * ny) * ny)
        if dist >= 0.5 * diameter and poly.contains(foot) and \
                poly.exterior.distance(foot) >= 0.5 * diameter - 2.0 * tol:
            c, dist = foot, 0.0
        axial, _, _ = _chord_through(poly, (px, py), (dx, dy), 4.0 * _span_of(poly) + math.hypot(px, py))
        out = {"axis_distance": dist, "on_axis": dist < 0.5 * diameter, "axial_wall_mm": scale.mm(axial)}
        note = ("the inscribed sphere, centred on the axis: a lump at the centre" if out["on_axis"] else
                "the inscribed sphere, off the axis: a ring of that wall around it")
    elif isinstance(g, Extrude):
        wall = min(diameter, g.length)
        note = ("the section's inscribed circle" if wall == diameter else
                "the extrusion's length, shorter than the section's inscribed circle")
    elif isinstance(g, Free) and g.wall_mm is not None:
        wall = g.wall_mm / scale.mm_per_unit
        note = f"measured in 3D: {g.measured}" if g.measured else "measured in 3D"
    elif isinstance(g, Free):
        note = "the section's inscribed circle only: a free-form solid needs a distance field (3D)"
    return CoolingWall(scale.mm(wall), diameter, (c.x, c.y), scale, kind, note=note, **out)


# --- the wall around the outline ------------------------------------------------------------

@dataclass(frozen=True)
class WallMap:
    """The wall along the inward normal at points around the outline.

    Attributes:
        points: The boundary points, design units.
        normals: The inward normals there.
        walls_mm: The wall at each, mm: the chord from the point along its inward normal.
        min_mm, max_mm: The smallest and largest wall, and where (``argmin``, ``argmax``).
        ratio: max / min, the wall ratio Schaub's Fig. 4.10 warns of.
    """

    points: List[XY]
    normals: List[XY]
    walls_mm: List[float]
    min_mm: float
    max_mm: float
    argmin: int
    argmax: int
    scale: PhysicalScale

    @property
    def ratio(self) -> float:
        return self.max_mm / self.min_mm if self.min_mm > 0 else math.inf

    def as_dict(self) -> Dict[str, Any]:
        return {"points": [list(p) for p in self.points], "walls_mm": list(self.walls_mm), "min_mm": self.min_mm,
                "max_mm": self.max_mm, "where_min": list(self.points[self.argmin]),
                "where_max": list(self.points[self.argmax]), "ratio": self.ratio, "scale": self.scale.describe()}


def _boundary_samples(poly: Polygon, samples: int) -> Tuple[List[XY], List[XY]]:
    """Points evenly along the (counter-clockwise) boundary and their inward normals."""
    ring = poly.exterior
    length = ring.length
    ds = 1e-4 * length
    pts, normals = [], []
    for i in range(samples):
        s = (i + 0.5) * length / samples
        p = ring.interpolate(s)
        a, b = ring.interpolate((s - ds) % length), ring.interpolate((s + ds) % length)
        tx, ty = b.x - a.x, b.y - a.y
        m = math.hypot(tx, ty) or 1.0
        pts.append((p.x, p.y))
        normals.append((-ty / m, tx / m))               # left of a counter-clockwise boundary: inward
    return pts, normals


def _inward_wall(poly: Polygon, p: XY, n: XY, reach: float) -> float:
    eps = 1e-9 * reach
    start = (p[0] + eps * n[0], p[1] + eps * n[1])
    line = LineString([start, (p[0] + reach * n[0], p[1] + reach * n[1])])
    hit = poly.boundary.intersection(line)
    pts = [g for g in getattr(hit, "geoms", [hit]) if not g.is_empty]
    if not pts:
        return 0.0
    return min(Point(p).distance(g) for g in pts)


def wall_map(obj: Any, scale: PhysicalScale, *, samples: int = 400, corner: float = 0.02,
             max_sag: float = MAX_SAG) -> WallMap:
    """The wall along the inward normal at ``samples`` points evenly around the outline, in mm.

    Points closer to a corner (a span's end) than ``corner`` × the outline's size are left out: at a
    corner the normal is the bisector's and the chord there runs into the next face, which measures
    the corner's angle, not a wall. So are points on the straight spans an element names in its
    ``cut_ends`` (a reflector shell's two ends, `shell.reflector_shell`): there the inward normal runs
    along the wall, and the chord measures the wall's length, not its thickness.
    """
    scale = require_scale(scale, what="wall_map")
    element, _ = _element(obj)
    poly = outline_polygon(element, max_sag)
    size = _span_of(poly)
    reach = 2.0 * size
    spans = glass_spans(element.path)
    ends = [span.start for span in spans]
    cuts = [LineString([spans[i].start, spans[i].end])
            for i in getattr(element, "cut_ends", ()) if 0 <= i < len(spans)]
    keep = [(p, n) for p, n in zip(*_boundary_samples(poly, int(samples)))
            if min(math.dist(p, e) for e in ends) >= corner * size
            and all(c.distance(Point(p)) > 1e-6 * size for c in cuts)]
    if not keep:
        raise ManufacturingError(f"{_label(element)}: every sample is within a corner's reach; take a smaller corner")
    pts, normals = [p for p, _ in keep], [n for _, n in keep]
    walls = [scale.mm(_inward_wall(poly, p, n, reach)) for p, n in zip(pts, normals)]
    lo = min(range(len(walls)), key=walls.__getitem__)
    hi = max(range(len(walls)), key=walls.__getitem__)
    return WallMap(pts, normals, walls, walls[lo], walls[hi], lo, hi, scale)


# --- volume and mass --------------------------------------------------------------------------

@dataclass(frozen=True)
class VolumeMass:
    """The solid's volume, and its shot mass when the material is known.

    Attributes:
        volume_mm3: The volume, mm³.
        area_mm2: The section's area, mm² (for a revolved part, the half revolved).
        how: ``"pappus"`` or ``"area x length"``.
        mass_g: The shot mass, g, or None without a material.
        specific_gravity: The `Constant` it used (with its source), as a dict, or None.
    """

    volume_mm3: float
    area_mm2: float
    how: str
    scale: PhysicalScale
    mass_g: Optional[float] = None
    specific_gravity: Optional[Dict[str, Any]] = None
    material: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"volume_mm3": self.volume_mm3, "area_mm2": self.area_mm2, "how": self.how, "mass_g": self.mass_g,
                "specific_gravity": self.specific_gravity, "material": self.material,
                "scale": self.scale.describe()}


def _half_section(poly: Polygon, rev: Revolve) -> Polygon:
    """The section's part on one side of the axis, joined with the mirror of the other side's: the
    region that, revolved, makes the solid."""
    from shapely import affinity  # noqa: PLC0415
    (px, py), (dx, dy), (nx, ny) = _axis_frame(rev)
    # Into the axis frame: u along the axis, v across it.
    m = [dx, dy, nx, ny, -(px * dx + py * dy), -(px * nx + py * ny)]
    local = affinity.affine_transform(poly, m)
    x0, y0, x1, y1 = local.bounds
    big = 10.0 * (abs(x0) + abs(x1) + abs(y0) + abs(y1) + 1.0)
    upper = local.intersection(Polygon([(-big, 0), (big, 0), (big, big), (-big, big)]))
    lower = local.intersection(Polygon([(-big, 0), (big, 0), (big, -big), (-big, -big)]))
    return upper.union(affinity.scale(lower, 1.0, -1.0, origin=(0, 0)))


def volume_mass(obj: Any, scale: PhysicalScale, *, material: Any = None, generator: Any = None,
                max_sag: float = MAX_SAG) -> VolumeMass:
    """The solid's volume, by Pappus for a revolved part (V = 2π·A·ȳ of the half-section) or area ×
    length for an extruded one, and its shot mass from the material's specific gravity (Table 4.1).

    Args:
        obj: A designed glass, or a `MoldedPart` (whose material is used).
        scale: mm per design unit; required.
        material: A `MoldingMaterial` or its key, when ``obj`` is not a `MoldedPart`; without one, no
            mass.
        generator: How the section makes the solid; by default the one declared on the element.

    Raises:
        ManufacturingError: No generator, a free-form one without a volume measured in 3D (`Free`), or a
            material whose specific gravity the table leaves blank (no proxy, `C-MFG-08`).
    """
    scale = require_scale(scale, what="volume_mass")
    element, mat = _element(obj)
    poly = outline_polygon(element, max_sag)
    g = _generator(element, generator)
    if isinstance(g, Revolve):
        half = _half_section(poly, g)
        area = half.area
        volume = 2.0 * math.pi * area * half.centroid.y
        how = "pappus"
    elif isinstance(g, Extrude):
        area = poly.area
        volume = area * g.length
        how = "area x length"
    elif isinstance(g, Free) and g.volume_mm3 is not None:
        area = poly.area
        volume = g.volume_mm3 / scale.mm_per_unit ** 3
        how = f"measured in 3D: {g.measured}" if g.measured else "measured in 3D"
    else:
        kinds = ", ".join(o["kind"] for o in offers(element))
        raise ManufacturingError(f"{_label(element)}: a volume needs the solid's generator, a revolve or an "
                                 f"extrusion (declared on the element, or passed); it offers {kinds}"
                                 + ("; a free-form solid is measured in 3D" if isinstance(g, Free) else ""))
    out = VolumeMass(scale.mm3(volume), scale.mm2(area), how, scale)
    if material is not None and mat is None:
        from .materials import MoldingMaterial, material as lookup  # noqa: PLC0415
        mat = material if isinstance(material, MoldingMaterial) else lookup(material)
    if mat is None:
        return out
    sg = mat.constant("specific_gravity")                        # g/cm³; raises where the table is blank
    mass = out.volume_mm3 * 1e-3 * sg.value
    return VolumeMass(out.volume_mm3, out.area_mm2, how, scale, mass, sg.as_dict(), mat.key)


# --- planarity --------------------------------------------------------------------------------

@dataclass(frozen=True)
class FacePlanarity:
    """One face's departure from flat: its sag over its chord.

    Attributes:
        index: The span (the edge index the analysis layer reports).
        kind: ``"line"``, ``"arc"``, ``"spline"``, ...
        chord_mm: The straight distance between its ends, mm.
        sag_mm: Its largest distance from that chord, mm.
        ratio: sag / chord; 0 for a flat face.
    """

    index: int
    kind: str
    chord_mm: float
    sag_mm: float
    ratio: float
    label: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"index": self.index, "kind": self.kind, "label": self.label, "chord_mm": self.chord_mm,
                "sag_mm": self.sag_mm, "ratio": self.ratio}


def _edge_label(element: Any, index: int) -> str:
    get = getattr(element, "get_edge_label", None)
    if callable(get):
        try:
            got = get(index)
        except (IndexError, KeyError, TypeError, ValueError):
            return ""
        return got[1] if got else ""
    return ""


def planarity(obj: Any, scale: PhysicalScale, *, max_sag: float = MAX_SAG) -> List[FacePlanarity]:
    """Each face's sag over its chord, in path order. Schaub warns that near-flat faces of a moulded
    part sink and warp; the threshold is a rule's (later), not this measure's."""
    scale = require_scale(scale, what="planarity")
    element, _ = _element(obj)
    outline_polygon(element, max_sag)                             # validity first (C-MFG-12)
    out = []
    for span in glass_spans(element.path):
        pts = span.coords(max_sag)
        (ax, ay), (bx, by) = span.start, span.end
        chord = math.hypot(bx - ax, by - ay)
        if span.kind == "line" or chord == 0:
            sag = 0.0
        else:
            sag = max(abs((x - ax) * (by - ay) - (y - ay) * (bx - ax)) / chord for x, y in pts)
        out.append(FacePlanarity(span.index, span.kind, scale.mm(chord), scale.mm(sag),
                                 sag / chord if chord else 0.0, _edge_label(element, span.index)))
    return out


# --- demould ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class FaceDraft:
    """One face against the pull: its smallest draft and which mould half forms it.

    Attributes:
        index: The span.
        min_draft_deg: The smallest angle between the face and the pull direction, degrees: 0 for a
            face parallel to the pull, 90 for one across it.
        half: ``"pull"`` (outward normal along the pull: the half that moves), ``"fixed"`` (against
            it), or ``"both"`` (the face turns over: the parting line is on it).
    """

    index: int
    min_draft_deg: float
    half: str
    label: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"index": self.index, "label": self.label, "min_draft_deg": self.min_draft_deg, "half": self.half}


@dataclass(frozen=True)
class Demould:
    """Whether the part leaves a two-part mould along ``pull``.

    Attributes:
        pull: The pull direction (unit), design plane.
        single_valued: Whether every line along the pull meets the part once: no undercut.
        undercuts: Where a line along the pull meets it more than once, as [from, to] offsets across
            the pull, design units.
        faces: Each face's draft and mould half.
    """

    pull: XY
    single_valued: bool
    undercuts: List[Tuple[float, float]]
    faces: List[FaceDraft]

    def as_dict(self) -> Dict[str, Any]:
        return {"pull": list(self.pull), "single_valued": self.single_valued,
                "undercuts": [list(u) for u in self.undercuts], "faces": [f.as_dict() for f in self.faces]}


def demould(obj: Any, pull: Optional[Sequence[float]] = None, *, samples: int = 400, max_sag: float = MAX_SAG,
            generator: Any = None) -> Demould:
    """Whether the section leaves its mould along ``pull``, and each face's draft (the sign of
    normal·pull gives its mould half). By default the pull is a revolved part's axis.

    A scale is not needed: angles and whether a line meets the part twice have no length.
    """
    element, _ = _element(obj)
    poly = outline_polygon(element, max_sag)
    if pull is None:
        rev = _revolve(element, generator)
        if rev is None:
            raise ManufacturingError(f"{_label(element)}: give the pull direction (no revolve axis is declared "
                                     "to take it from)")
        pull = rev.direction
    px, py = float(pull[0]), float(pull[1])
    m = math.hypot(px, py)
    if not (m > 0 and math.isfinite(m)):
        raise ManufacturingError(f"pull must be a non-zero direction, got {pull!r}")
    px, py = px / m, py / m
    qx, qy = -py, px
    xs = [x * qx + y * qy for x, y in poly.exterior.coords]
    lo, hi = min(xs), max(xs)
    reach = 2.0 * _span_of(poly)
    cx, cy = poly.centroid.x, poly.centroid.y
    c_along = cx * px + cy * py
    bad: List[float] = []
    step = (hi - lo) / samples
    for i in range(samples):
        t = lo + (i + 0.5) * step
        ox, oy = t * qx + c_along * px, t * qy + c_along * py
        line = LineString([(ox - reach * px, oy - reach * py), (ox + reach * px, oy + reach * py)])
        cut = poly.intersection(line)
        pieces = [g for g in getattr(cut, "geoms", [cut]) if isinstance(g, LineString) and g.length > 1e-12]
        if len(pieces) > 1:
            bad.append(t)
    undercuts: List[Tuple[float, float]] = []
    for t in bad:
        if undercuts and t - undercuts[-1][1] <= 1.5 * step:
            undercuts[-1] = (undercuts[-1][0], t)
        else:
            undercuts.append((t, t))
    ccw = _signed_area(element.path, max_sag) > 0
    faces = []
    for span in glass_spans(element.path):
        pts = span.coords(max_sag)
        drafts, signs = [], set()
        for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
            tx, ty = x1 - x0, y1 - y0
            ln = math.hypot(tx, ty)
            if ln == 0:
                continue
            nx, ny = (ty / ln, -tx / ln) if ccw else (-ty / ln, tx / ln)          # outward
            d = nx * px + ny * py
            drafts.append(math.degrees(math.asin(min(1.0, abs(d)))))
            if abs(d) > 1e-9:
                signs.add(d > 0)
        half = "both" if len(signs) == 2 else ("pull" if signs == {True} else "fixed" if signs else "both")
        faces.append(FaceDraft(span.index, min(drafts) if drafts else 0.0, half, _edge_label(element, span.index)))
    return Demould((px, py), not undercuts, undercuts, faces)


def _signed_area(path: Sequence[Dict[str, Any]], max_sag: float) -> float:
    ring = outline_coords(path, max_sag=max_sag)
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]))


# --- the gate and the flow path ---------------------------------------------------------------

@dataclass(frozen=True)
class GateEdge:
    """The section the melt enters by: the part's width across the inflow at the gate.

    Attributes:
        edge_mm: The width, mm.
        point: The gate, snapped to the outline, design units.
        inward: The inflow direction (the inward normal there).
        ends: The section's ends, design units.
        min_mm: The minimum asked for (the moulder's value), or None.
        meets: Whether ``edge_mm >= min_mm``, or None.
    """

    edge_mm: float
    point: XY
    inward: XY
    ends: Tuple[XY, XY]
    scale: PhysicalScale
    min_mm: Optional[float] = None
    meets: Optional[bool] = None
    min_source: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"edge_mm": self.edge_mm, "point": list(self.point), "inward": list(self.inward),
                "ends": [list(e) for e in self.ends], "min_mm": self.min_mm, "meets": self.meets,
                "min_source": self.min_source, "scale": self.scale.describe()}


def _snap(poly: Polygon, at: Sequence[float]) -> Tuple[XY, XY]:
    """The outline point nearest ``at`` and its inward normal."""
    ring = poly.exterior
    s = ring.project(Point(float(at[0]), float(at[1])))
    length = ring.length
    ds = 1e-5 * length
    p = ring.interpolate(s)
    a, b = ring.interpolate((s - ds) % length), ring.interpolate((s + ds) % length)
    tx, ty = b.x - a.x, b.y - a.y
    m = math.hypot(tx, ty) or 1.0
    return (p.x, p.y), (-ty / m, tx / m)


def gate_edge(obj: Any, scale: PhysicalScale, gate_at: Sequence[float], *, min_mm: Optional[float] = None,
              min_source: str = "", depth: Optional[float] = None, max_sag: float = MAX_SAG) -> GateEdge:
    """The part's width across the inflow where the gate sits: the section the melt enters by.

    Args:
        obj: A designed glass, or a `MoldedPart`.
        scale: mm per design unit; required.
        gate_at: Where the gate is, design units (snapped to the outline).
        min_mm: The smallest edge the moulder accepts there, if known. No default: the value is the
            moulder's (`KD1`), and ``min_source`` says whose.
        depth: How far inside the outline the section is taken, design units; by default 0.5 % of
            the outline's size (past the rounding of a corner).
    """
    scale = require_scale(scale, what="gate_edge")
    element, _ = _element(obj)
    poly = outline_polygon(element, max_sag)
    if min_mm is not None and not min_source.strip():
        raise ManufacturingError("gate_edge: a min_mm needs its source (min_source): whose value is it?")
    p, n = _snap(poly, gate_at)
    size = _span_of(poly)
    d = depth if depth is not None else 0.005 * size
    q = (p[0] + d * n[0], p[1] + d * n[1])
    width, a, b = _chord_through(poly, q, (-n[1], n[0]), 2.0 * size)
    if a is None:
        raise ManufacturingError(f"{_label(element)}: no section at the gate {tuple(gate_at)!r}: take a smaller depth")
    edge = scale.mm(width)
    meets = None if min_mm is None else edge >= float(min_mm)
    return GateEdge(edge, p, n, (a, b), scale, None if min_mm is None else float(min_mm), meets, min_source)


@dataclass(frozen=True)
class FlowPath:
    """The thinnest wall on the melt's way from the gate, against the wall of the region it fills.

    The melt reaches each region by the widest way there is; the narrowest wall on that way is the
    region's bottleneck. A thick region filled through a thinner bottleneck is Schaub's flow
    restriction (Fig. 4.11): the front goes round it and leaves a flow line.

    Attributes:
        bottleneck_mm: The thinnest wall on the way to the worst region, mm.
        behind_mm: The worst region's own wall, mm.
        ratio: bottleneck / behind, ≤ 1; 1 when the part is filled thick to thin.
        bottleneck_at: Where the bottleneck is, design units.
        region_at: Where the worst region is.
        gate: The gate, snapped to the outline.
        cell: The grid's cell size, design units.
    """

    bottleneck_mm: float
    behind_mm: float
    ratio: float
    bottleneck_at: XY
    region_at: XY
    gate: XY
    cell: float
    scale: PhysicalScale

    def as_dict(self) -> Dict[str, Any]:
        return {"bottleneck_mm": self.bottleneck_mm, "behind_mm": self.behind_mm, "ratio": self.ratio,
                "bottleneck_at": list(self.bottleneck_at), "region_at": list(self.region_at),
                "gate": list(self.gate), "cell": self.cell, "scale": self.scale.describe()}


def flow_path_min_wall(obj: Any, scale: PhysicalScale, gate_at: Sequence[float], *, cells: int = 200,
                       generator: Any = None, max_sag: float = MAX_SAG) -> FlowPath:
    """The flow restriction from a gate: for every region of the section, the widest way the melt can
    reach it from the gate and the thinnest wall on that way; the worst region is the one whose
    bottleneck is thinnest against its own wall.

    The wall at a point is twice its distance to the outline (the inscribed circle there). The ways
    are taken on a grid of ``cells`` along the outline's longer side, by a widest-path search.

    For a revolved part the search is on the half of the section on the gate's side: the melt reaches
    the other side round the ring, not across the axis, so a thin centre is a region to fill (thin
    itself), not a bottleneck on the way to the far side.
    """
    import numpy as np  # noqa: PLC0415
    import shapely  # noqa: PLC0415

    scale = require_scale(scale, what="flow_path_min_wall")
    element, _ = _element(obj)
    poly = outline_polygon(element, max_sag)
    full = poly
    rev = _revolve(element, generator)
    if rev is not None:
        poly = _gate_side(poly, rev, gate_at)
    x0, y0, x1, y1 = poly.bounds
    h = max(x1 - x0, y1 - y0) / float(cells)
    xs = np.arange(x0 + 0.5 * h, x1, h)
    ys = np.arange(y0 + 0.5 * h, y1, h)
    gx, gy = np.meshgrid(xs, ys)
    pts = shapely.points(gx.ravel(), gy.ravel())
    inside = shapely.contains(poly, pts).reshape(gx.shape)
    rim = full.exterior if rev is not None else poly.exterior     # the wall is the part's, not the cut's
    wall = np.zeros(gx.shape)
    wall[inside] = 2.0 * shapely.distance(rim, pts.reshape(gx.shape)[inside])
    gate, _ = _snap(full, gate_at)
    gate_w = gate_edge(element, scale, gate_at, max_sag=max_sag).edge_mm / scale.mm_per_unit
    d_gate = np.hypot(gx - gate[0], gy - gate[1])
    seeds = inside & (d_gate <= max(0.5 * gate_w, 1.5 * h))
    if not seeds.any():
        seeds = inside & (d_gate == d_gate[inside].min())
    best = np.full(gx.shape, -1.0)
    where = np.full(gx.shape + (2,), -1, dtype=int)
    heap: List[Tuple[float, int, int]] = []
    for i, j in zip(*np.nonzero(seeds)):
        best[i, j] = wall[i, j]
        where[i, j] = (i, j)
        heapq.heappush(heap, (-wall[i, j], i, j))
    rows, cols = gx.shape
    done = np.zeros(gx.shape, dtype=bool)
    while heap:
        nb, i, j = heapq.heappop(heap)
        if done[i, j]:
            continue
        done[i, j] = True
        b = -nb
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                k, m = i + di, j + dj
                if (di or dj) and 0 <= k < rows and 0 <= m < cols and inside[k, m] and not done[k, m]:
                    cand = min(b, wall[k, m])
                    if cand > best[k, m]:
                        best[k, m] = cand
                        where[k, m] = where[i, j] if b <= wall[k, m] else (k, m)
                        heapq.heappush(heap, (-cand, k, m))
    reached = inside & done & (wall > 0)
    ratio = np.where(reached, best / np.where(wall > 0, wall, 1.0), np.inf)
    i, j = np.unravel_index(int(np.argmin(ratio)), ratio.shape)
    bi, bj = where[i, j]
    return FlowPath(scale.mm(best[i, j]), scale.mm(wall[i, j]), float(ratio[i, j]),
                    (float(gx[bi, bj]), float(gy[bi, bj])), (float(gx[i, j]), float(gy[i, j])), gate, h, scale)


def _gate_side(poly: Polygon, rev: Revolve, gate_at: Sequence[float]) -> Polygon:
    """The section's part on the gate's side of the axis."""
    (px, py), (dx, dy), (nx, ny) = _axis_frame(rev)
    side = 1.0 if (float(gate_at[0]) - px) * nx + (float(gate_at[1]) - py) * ny >= 0 else -1.0
    big = 10.0 * (_span_of(poly) + abs(px) + abs(py) + 1.0)
    a, b = (px - big * dx, py - big * dy), (px + big * dx, py + big * dy)
    half = Polygon([a, b, (b[0] + side * big * nx, b[1] + side * big * ny),
                    (a[0] + side * big * nx, a[1] + side * big * ny)])
    cut = poly.intersection(half)
    if not isinstance(cut, Polygon) or cut.is_empty:
        raise ManufacturingError("flow_path_min_wall: the section on the gate's side of the axis is not one piece")
    return cut


__all__ = ["MAX_SAG", "CoolingWall", "Demould", "FaceDraft", "FacePlanarity", "FlowPath", "GateEdge", "VolumeMass",
           "WallMap", "cooling_wall", "demould", "flow_path_min_wall", "gate_edge", "outline_polygon", "planarity",
           "volume_mass", "wall_map"]
