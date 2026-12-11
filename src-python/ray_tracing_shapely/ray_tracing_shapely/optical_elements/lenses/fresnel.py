"""
Python-specific module: fresnel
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
A Fresnel collimator for a point source
===============================================================================
A flat plate with one grooved face: a curved central cap and straight facets
in equal-width zones, separated by risers. It collimates the light of a point
F on its axis, as the TIR collimator does, so the two can be compared.

Design, zone by zone, not by collapsing a base surface: collapsing moves each
zone along the axis, which changes the angle at which the light of F meets it,
so a collapsed lens is not exact even at a zone's middle. Instead:

- **the cap** is exact. Grooves facing F: the hyperbola K = -n^2 with
  R = (n - 1) d turns the light of F, d from its vertex, into a plane wave in
  the glass, which the flat face lets out unchanged. Grooves facing away: the
  Cartesian oval behind the flat face (collimator_design.collimating_face), a
  spline, or its best-fit conic (``cap="conic"``, for a model that takes a
  plain conic);
- **each facet** is a straight line through its zone's valley, tilted so that
  the ray of F through the facet's middle leaves along the axis (a fixed
  point: the middle moves as the tilt changes). Rays through the rest of the
  facet leave within a small angle, which shrinks with the zone width. With
  ``facets="conic"`` (grooves facing F) each facet is exact instead: the
  points where |P - F| - n x is the value at the zone's valley, a hyperbola
  of focus F like the cap (K = -n^2, R = (n - 1) times its vertex's
  distance), so every ray of F leaves along the axis, whatever the width;
- **each riser** rises from the valley at the zone's inner radius, leaning
  outwards by ``riser_draft_deg`` (0: parallel to the axis);
- **tips and troughs**, with ``tip_radius`` > 0, are rounded as a mould's
  tool leaves them: each corner between a riser and a facet becomes a
  circular arc of that radius, tangent to both. The light that meets an arc
  is not sent along the axis: a moulded Fresnel lens loses it (Mäkinen §8.10).
  Where an edge is too short for both its corners' arcs (an inner riser of
  many zones), their radius shrinks to fit (``design["tip_radius_reduced"]``
  names them). The corner between the cap and the first riser, and the
  rim's, are left sharp.

Conventions are the light's, as TIRCollimator's: the axis is +x rotated by
``rotation`` degrees, and ``position`` is F. ``focal_distance`` runs from F to
the face the light meets first (the cap's vertex, or the flat face).

Edges (labels; the lower half repeats them, mirrored):

    FLAT        the flat face                    refract
    CAP         the central cap                  refract
    F1 .. Fm    facets, inner to outer           refract
    R1 .. Rm    risers, inner to outer           refract (stray light, kept as glass)
    T1 .. Tm    rounded tips (riser k to facet k)  refract (stray light), with tip_radius
    V1 .. Vm-1  rounded troughs (facet k to riser k+1)  refract (stray light), with tip_radius
    RIM         the outer edge                   (none: absorbing in 3D)
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

from ...core.glass_curves import ConicCurve
from ..prisms.base_prism import BasePrism
from ..prisms.nonimaging_geometry import isl, rfnrm
from ..roles import Mechanism, Role
from .collimator_design import (AXIS, collimating_face, fit_conic, ray_through_flat_to,
                                spline_descriptor, unit)

if TYPE_CHECKING:
    from ...core.scene import Scene

XY = Tuple[float, float]


def _arc_middle(p: XY, m: XY, q: XY) -> XY:
    """The middle of the arc from p through m to q: its point on the chord's bisector, on m's side."""
    ax, ay = q[0] - p[0], q[1] - p[1]
    bx, by = m[0] - p[0], m[1] - p[1]
    d = 2.0 * (ax * by - ay * bx)
    if abs(d) < 1e-300:
        return m
    a2, b2 = ax * ax + ay * ay, bx * bx + by * by
    cx, cy = p[0] + (by * a2 - ay * b2) / d, p[1] + (ax * b2 - bx * a2) / d
    radius = math.hypot(p[0] - cx, p[1] - cy)
    hx, hy = 0.5 * (p[0] + q[0]) - cx, 0.5 * (p[1] + q[1]) - cy
    h = math.hypot(hx, hy)
    if h < 1e-300:
        return m
    side = 1.0 if (m[0] - cx) * hx + (m[1] - cy) * hy > 0.0 else -1.0
    return (cx + side * radius * hx / h, cy + side * radius * hy / h)


class FresnelLens(BasePrism):
    """A straight-facet Fresnel collimator for a point source F.

    Args:
        scene: The scene this lens belongs to.
        focal_distance: F to the first face the light meets, along the axis.
        semi_diameter: The lens's radius.
        zones: Number of zones, the cap included (at least 2).
        thickness: The plate's thickness at the valleys (flat face to the
            groove bottoms).
        grooves: ``"entrance"`` (the grooved face towards F) or ``"exit"``
            (the flat face towards F).
        riser_draft_deg: Risers lean outwards by this angle from the axis.
        tip_radius: The radius the tips and troughs are rounded to (0: sharp).
        facets: ``"flat"`` (straight facets) or ``"conic"`` (exact, grooves facing F only).
        cap: ``"exact"`` or ``"conic"``; only matters for ``grooves="exit"``,
            whose exact cap is a spline (``"entrance"``'s exact cap is a conic).
        points: Spline points for an exact ``"exit"`` cap.
        n: Refractive index.
        position: F.
        rotation: Direction of the optical axis, degrees counter-clockwise from +x.

    Attributes:
        design: ``cap_R``, ``cap_K`` (when the cap is a conic), ``depth`` (the
            deepest groove), ``facet_angles`` (each facet's tilt from the
            plate's plane, degrees, inner to outer).

    Raises:
        ValueError: For parameters out of range.
    """

    type = 'FresnelLens'

    _vertex_roles: List[Tuple[str, str]] = []
    _apex_vertex_index: Optional[int] = None

    def __init__(
        self,
        scene: 'Scene',
        *,
        focal_distance: float,
        semi_diameter: float,
        zones: int,
        thickness: float = 1.0,
        grooves: str = "entrance",
        riser_draft_deg: float = 0.0,
        tip_radius: float = 0.0,
        facets: str = "flat",
        cap: str = "exact",
        points: int = 17,
        n: float = 1.49,
        position: Tuple[float, float] = (0.0, 0.0),
        rotation: float = 0.0,
    ) -> None:
        if grooves not in ("entrance", "exit"):
            raise ValueError(f"grooves must be 'entrance' or 'exit', got {grooves!r}")
        if facets not in ("flat", "conic"):
            raise ValueError(f"facets must be 'flat' or 'conic', got {facets!r}")
        if facets == "conic" and grooves != "entrance":
            raise ValueError("conic facets need grooves='entrance' (the grooved face towards F)")
        self.facet_shape = facets
        self._facet_vertex: Dict[str, float] = {}
        if cap not in ("exact", "conic"):
            raise ValueError(f"cap must be 'exact' or 'conic', got {cap!r}")
        if zones < 2:
            raise ValueError(f"zones must be at least 2 (a cap and a facet), got {zones}")
        for name, value in (("focal_distance", focal_distance), ("semi_diameter", semi_diameter),
                            ("thickness", thickness)):
            if value <= 0.0:
                raise ValueError(f"{name} must be positive, got {value}")
        if not 0.0 <= riser_draft_deg < 45.0:
            raise ValueError(f"riser_draft_deg must lie in [0, 45), got {riser_draft_deg}")
        if not tip_radius >= 0.0:
            raise ValueError(f"tip_radius must not be negative, got {tip_radius}")
        self.tip_radius = float(tip_radius)
        self.focal_distance = float(focal_distance)
        self.semi_diameter = float(semi_diameter)
        self.zones = int(zones)
        self.thickness = float(thickness)
        self.grooves = grooves
        self.riser_draft_deg = float(riser_draft_deg)
        self.cap = cap
        self.points = int(points)
        self.design: Dict[str, Any] = {}
        self._n_design = float(n)
        labels = ["FLAT", "CAP", "RIM"] + [f"{p}{k}" for k in range(1, zones) for p in ("F", "R", "T", "V")]
        self._edge_mechanisms = {lab: (None if lab == "RIM" else Mechanism.REFRACT) for lab in labels}
        super().__init__(scene, size=2.0 * semi_diameter, position=position, rotation=rotation, n=n)

    # --- placement ---------------------------------------------------------------

    @property
    def axis_direction(self) -> XY:
        """Unit vector along the optical axis, the way the light travels."""
        theta = math.radians(self._rotation)
        return (math.cos(theta), math.sin(theta))

    @property
    def focal_point(self) -> XY:
        """F, the point the lens collimates."""
        return (float(self._position[0]), float(self._position[1]))

    def places(self) -> Dict[str, Any]:
        """Its ``focus``, where its LED goes (`optical_elements.places`)."""
        from ..places import Place  # noqa: PLC0415
        return {"focus": Place(self.focal_point, self.axis_direction)}

    def revolve_axis(self) -> Dict[str, List[float]]:
        """The optical axis as profile.json's ``symmetry.axis`` for a revolve export."""
        return {"point": list(self.focal_point), "direction": list(self.axis_direction)}

    def groove_light(self) -> Dict[str, Optional[float]]:
        """What the grooves do to the light of F, by the design, in the section and nothing reflected.

        Returns:
            ``half_angle_deg``, how far to each side the lens takes F's light; ``wasted``, the share of that
            (even over the angle) that meets a riser (None with the grooves on the far side: only a little of it
            does, what leaves a facet aslant, and it is not worked out); ``spread_deg``, how far from the axis the light of a
            straight facet's end leaves, at the most (0 for facets that are exact).
        """
        n, entrance = self._n_design, self.grooves == "entrance"

        def ray(p: XY) -> Tuple[float, XY]:            # of F's, to p: its angle at F, and its way as it meets p
            if entrance:
                return math.atan2(p[1], p[0]), unit(p)
            phi, _, inside = ray_through_flat_to(p, n, self.focal_distance)
            return phi, inside

        reach = ray(self._grooves[-1][2])[0]
        wasted = spread = 0.0
        for start, top, outer in self._grooves:
            first = top
            if entrance:                              # what passes over the valley and under the tip meets the riser
                wasted += max(0.0, ray(top)[0] - ray(start)[0])
            elif self.facet_shape == "flat":          # in the glass the ray over the valley meets the next facet
                first = isl(start, ray(start)[1], outer, unit((top[0] - outer[0], top[1] - outer[1])))
            if self.facet_shape == "conic":
                continue
            along = unit((top[0] - outer[0], top[1] - outer[1]))
            normal = (abs(along[1]), -along[0] * math.copysign(1.0, along[1]))
            for p in (first, outer):
                i = ray(p)[1]
                s = (i[0] * along[0] + i[1] * along[1]) * (1.0 / n if entrance else n)
                c = math.sqrt(max(0.0, 1.0 - s * s))
                y = s * along[1] + c * normal[1]       # entrance: in the glass, and n times it past the flat face
                spread = max(spread, abs(math.degrees(math.asin(max(-1.0, min(1.0, n * y if entrance else y))))))
        return {"half_angle_deg": math.degrees(reach), "wasted": wasted / reach if entrance else None, "spread_deg": spread}

    def _world(self, p: XY) -> XY:
        ux, uy = self.axis_direction
        fx, fy = self.focal_point
        return (fx + p[0] * ux - p[1] * uy, fy + p[0] * uy + p[1] * ux)

    def _world_vec(self, v: XY) -> XY:
        ux, uy = self.axis_direction
        return (v[0] * ux - v[1] * uy, v[0] * uy + v[1] * ux)

    # --- design ------------------------------------------------------------------

    def _cap(self, r1: float) -> Tuple[float, Dict[str, Any], XY, Optional[Tuple[List[XY], List[XY]]]]:
        """The cap out to r1: (the valley plane's x, its descriptor, its edge, its spline data)."""
        n, d = self._n_design, self.focal_distance
        if self.grooves == "entrance":
            big_r = (n - 1.0) * d
            curve = ConicCurve((d, 0.0), (1.0, 0.0), big_r, -n * n, 0.0, 1e-300)
            edge = curve.point(r1)                # s is the distance left of +x: y
            self.design.update(cap_R=big_r, cap_K=-n * n)
            desc = {"type": "conic", "vertex": list(self._world((d, 0.0))),
                    "axis": list(self._world_vec((1.0, 0.0))), "radius": big_r, "conic": -n * n}
            return edge[0], desc, edge, None
        # Exit grooves: the oval behind the flat face x = d, its edge on the valley
        # plane x = d + thickness, found by adjusting the cap's height.
        valley = d + self.thickness

        def oval(height: float) -> Tuple[List[XY], List[XY]]:
            lo, hi = 0.0, math.atan2(r1, d)
            for _ in range(64):                    # the ray whose oval point lies at radius r1
                mid = 0.5 * (lo + hi)
                pts, _ = collimating_face(n, d, self.thickness + height, mid, 2)
                if pts[-1][1] < r1:
                    lo = mid
                else:
                    hi = mid
            return collimating_face(n, d, self.thickness + height, 0.5 * (lo + hi), self.points)

        lo, hi = 0.0, r1                          # the cap's height above the valley plane
        for _ in range(64):                   # halvings past double precision
            mid = 0.5 * (lo + hi)
            if oval(mid)[0][-1][0] < valley:
                lo = mid
            else:
                hi = mid
        pts, nrms = oval(0.5 * (lo + hi))
        pts[-1] = (valley, r1)                    # the end on the valley plane, to the bisection's 1e-16
        if self.cap == "conic":
            big_r, big_k, err = fit_conic(pts, pts[0][0])
            self.design.update(cap_R=big_r, cap_K=big_k, cap_sag_error=err)
            curve = ConicCurve((pts[0][0], 0.0), (-1.0, 0.0), big_r, big_k, 0.0, 1e-300)
            desc = {"type": "conic", "vertex": list(self._world((pts[0][0], 0.0))),
                    "axis": list(self._world_vec((-1.0, 0.0))), "radius": big_r, "conic": big_k}
            return valley, desc, curve.point(-r1), None
        return valley, {}, (valley, r1), (pts, nrms)

    def _facet_normal(self, mid: XY) -> XY:
        """The facet normal at ``mid`` that sends the ray of F through it along the axis."""
        n = self._n_design
        if self.grooves == "entrance":
            return rfnrm(unit(mid), AXIS, 1.0, n)
        _, _, inside = ray_through_flat_to(mid, n, self.focal_distance)
        return rfnrm(inside, AXIS, n, 1.0)

    def _facets(self, valley_x: float, cap_edge: XY) -> List[Tuple[XY, XY]]:
        """Each facet's inner (riser top) and outer (valley) ends, inner zone first."""
        width = self.semi_diameter / self.zones
        sense = 1.0 if self.grooves == "exit" else -1.0      # the grooves rise along sense * x
        beta = math.radians(self.riser_draft_deg)
        riser = (sense * math.cos(beta), math.sin(beta))
        facets, angles = [], []
        start = cap_edge
        for k in range(1, self.zones):
            outer = (valley_x, (k + 1) * width)
            mid = (valley_x, (k + 0.5) * width)
            for _ in range(50):                   # the facet's middle depends on its tilt
                nrm = self._facet_normal(mid)
                along = unit((-nrm[1], nrm[0]))
                if along[1] > 0.0:
                    along = (-along[0], -along[1])  # from the valley inwards
                top = isl(outer, along, start, riser)
                new_mid = (0.5 * (top[0] + outer[0]), 0.5 * (top[1] + outer[1]))
                if math.dist(new_mid, mid) < 1e-13 * self.semi_diameter:
                    break
                mid = new_mid
            if self.facet_shape == "conic":
                top = self._conic_top(outer, start, riser, k)
            if sense * (top[0] - valley_x) <= 0.0 or top[1] < start[1]:  # a guard: a collimator's
                raise ValueError(f"FresnelLens: facet {k} does not rise from its valley.")  # facets rise
            facets.append((top, outer))
            angles.append(math.degrees(math.atan2(abs(top[0] - outer[0]), outer[1] - top[1])))
            start = outer
        self.design["facet_angles"] = angles
        self.design["depth"] = max(abs(top[0] - valley_x) for top, _ in facets)
        return facets

    def _compute_path(self) -> List[Dict[str, Any]]:
        width = self.semi_diameter / self.zones
        valley_x, cap_desc, cap_edge, spline = self._cap(width)
        facets = self._facets(valley_x, cap_edge)
        self._grooves = [(start, top, outer) for start, (top, outer) in zip([cap_edge, *(o for _, o in facets)], facets)]
        if spline is not None:
            pts, nrms = spline
            full_pts = [(x, -y) for x, y in reversed(pts[1:])] + pts
            full_nrms = [(nx, -ny) for nx, ny in reversed(nrms[1:])] + nrms
            cap_desc = spline_descriptor([self._world(p) for p in full_pts],
                                         [self._world_vec(v) for v in full_nrms])
        flat_x = self.focal_distance if self.grooves == "exit" else valley_x + self.thickness

        # The grooved face, upper half, from the cap's edge outwards: (vertex, label of the
        # edge that starts there).
        upper: List[Tuple[XY, Tuple[str, str, Role]]] = []
        face_role = Role.ENTRANCE if self.grooves == "entrance" else Role.EXIT
        prev = cap_edge
        for k, (top, outer) in enumerate(facets, start=1):
            upper.append((prev, (f"R{k}", f"Riser {k}", Role.WALL)))
            upper.append((top, (f"F{k}", f"Facet {k}", face_role)))
            prev = outer
        rim_corner = prev                          # the last valley, at the semi-diameter

        def low(p: XY) -> XY:
            return (p[0], -p[1])

        cap_role = ("CAP", "Central Cap", face_role)
        flat_role = ("FLAT", "Flat Face", Role.EXIT if self.grooves == "entrance" else Role.ENTRANCE)
        rim_role = ("RIM", "Edge", Role.BLOCKER)
        entries: List[Tuple[XY, Optional[Dict[str, Any]], Tuple[str, str, Role]]] = []
        if self.grooves == "exit":
            # Counter-clockwise: the flat face downwards, the grooved face upwards.
            entries.append(((flat_x, self.semi_diameter), None, flat_role))
            entries.append(((flat_x, -self.semi_diameter), None, rim_role))
            entries += self._lower_inwards(upper, rim_corner, low)
            entries.append((low(cap_edge), cap_desc, cap_role))
            entries += [(p, None, role) for p, role in upper]
            entries.append((rim_corner, None, rim_role))
        else:
            # Counter-clockwise: the grooved face downwards, the flat face upwards.
            entries += [(p, self._facet_desc(role[0]), role) for p, role in self._upper_inwards(upper, rim_corner)]
            entries.append((cap_edge, cap_desc, cap_role))
            entries += [(low(p), self._facet_desc(role[0]), role) for p, role in upper]
            entries.append((low(rim_corner), None, rim_role))
            entries.append(((flat_x, -self.semi_diameter), None, flat_role))
            entries.append(((flat_x, self.semi_diameter), None, rim_role))
        rounded = self._rounded(entries) if self.tip_radius > 0.0 else [(p, d, r, False) for p, d, r in entries]
        self._edge_roles = [role for _, _, role, arc in rounded if not arc]
        path = []
        for p, desc, _, arc in rounded:
            x, y = self._world(p)
            entry: Dict[str, Any] = {"x": x, "y": y, "arc": arc}
            if desc is not None:
                entry["curve"] = desc
            path.append(entry)
        return path

    def _conic_x(self, label: str, y: float) -> float:
        """The conic facet ``label``'s x at height y (local coordinates)."""
        xv = self._facet_vertex[label]
        big_r, k = (self._n_design - 1.0) * xv, -self._n_design ** 2
        return xv + y * y / (big_r * (1.0 + math.sqrt(1.0 - (1.0 + k) * y * y / (big_r * big_r))))

    def _conic_top(self, outer: XY, start: XY, riser: XY, k: int) -> XY:
        """The exact facet through the valley ``outer``, and where the riser from ``start`` meets it."""
        n = self._n_design
        c = math.hypot(*outer) - n * outer[0]
        label = f"F{k}"
        self._facet_vertex[label] = c / (1.0 - n)

        def gap(u: float) -> float:
            p = (start[0] + u * riser[0], start[1] + u * riser[1])
            return p[0] - self._conic_x(label, p[1])

        lo, hi = 0.0, 1e-3 * self.semi_diameter
        while gap(hi) * gap(lo) > 0.0 and hi < 10.0 * self.semi_diameter:
            hi *= 2.0
        if gap(hi) * gap(lo) > 0.0:
            raise ValueError(f"FresnelLens: riser {k} does not meet its conic facet.")
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            if gap(lo) * gap(mid) <= 0.0:
                hi = mid
            else:
                lo = mid
        u = 0.5 * (lo + hi)
        y = start[1] + u * riser[1]
        return (self._conic_x(label, y), y)

    def _facet_desc(self, label: str) -> Optional[Dict[str, Any]]:
        """A conic facet's curve descriptor (world coordinates), or None for a straight one."""
        if label not in self._facet_vertex:
            return None
        xv = self._facet_vertex[label]
        return {"type": "conic", "vertex": list(self._world((xv, 0.0))), "axis": list(self._world_vec((1.0, 0.0))),
                "radius": (self._n_design - 1.0) * xv, "conic": -self._n_design ** 2}

    def _rounded(self, entries: List[Tuple[XY, Optional[Dict[str, Any]], Tuple[str, str, Role]]]
                 ) -> List[Tuple[XY, Optional[Dict[str, Any]], Tuple[str, str, Role], bool]]:
        """The outline with each tip (a riser and its facet) and trough (a facet and the next riser)
        rounded to ``tip_radius``: the corner replaced by an arc's start, a point it passes through
        (flagged ``arc``) and its end, tangent to both edges."""
        r = self.tip_radius
        m = len(entries)

        def kind(a: str, b: str) -> Optional[Tuple[str, str, Role]]:
            pair = {a, b}
            for k in range(1, self.zones):
                if pair == {f"R{k}", f"F{k}"}:
                    return (f"T{k}", f"Tip {k}", Role.WALL)
                if pair == {f"F{k}", f"R{k + 1}"}:
                    return (f"V{k}", f"Trough {k}", Role.WALL)
            return None

        geo = {}
        for i in range(m):
            role = kind(entries[i - 1][2][0], entries[i][2][0])
            if role is None:
                continue
            p, v, q = entries[i - 1][0], entries[i][0], entries[(i + 1) % m][0]
            a = unit((p[0] - v[0], p[1] - v[1]))
            b = unit((q[0] - v[0], q[1] - v[1]))
            half = 0.5 * math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1])))
            if half < 1e-9 or math.pi / 2 - half < 1e-12:
                continue                                    # no corner to round
            geo[i] = (v, a, b, half, role)
        # each edge must hold both its trims: where it cannot, its corners' radius shrinks to fit
        fit = {i: 1.0 for i in geo}
        for i in range(m):
            j = (i + 1) % m
            trim = sum(r / math.tan(geo[k][3]) for k in (i, j) if k in geo)
            length = math.dist(entries[i][0], entries[j][0])
            if trim > 0.0 and trim > 0.98 * length:
                for k in (i, j):
                    if k in geo:
                        fit[k] = min(fit[k], 0.98 * length / trim)
        self.design["tip_radius_reduced"] = sorted(geo[k][4][0] for k in geo if fit[k] < 1.0)
        corners = {}
        for i, (v, a, b, half, role) in geo.items():
            rr = r * fit[i]
            t = rr / math.tan(half)
            bis = unit((a[0] + b[0], a[1] + b[1]))
            c = (v[0] + bis[0] * rr / math.sin(half), v[1] + bis[1] * rr / math.sin(half))
            t1, t2 = (v[0] + a[0] * t, v[1] + a[1] * t), (v[0] + b[0] * t, v[1] + b[1] * t)
            before, after = entries[i - 1][2][0], entries[i][2][0]
            if before in self._facet_vertex:                # the arc's ends on the conic facet itself
                t1 = (self._conic_x(before, t1[1]), t1[1])
            if after in self._facet_vertex:
                t2 = (self._conic_x(after, t2[1]), t2[1])
            corners[i] = (t1, _arc_middle(t1, (c[0] - bis[0] * rr, c[1] - bis[1] * rr), t2), t2, t, role)
        out = []
        for i, (p, desc, role) in enumerate(entries):
            if i not in corners:
                out.append((p, desc, role, False))
                continue
            t1, mid, t2, _, arc_role = corners[i]
            out += [(t1, None, arc_role, False), (mid, None, arc_role, True), (t2, desc, role, False)]
        return out

    @staticmethod
    def _upper_inwards(upper: List[Tuple[XY, Tuple[str, str, Role]]],
                       rim_corner: XY) -> List[Tuple[XY, Tuple[str, str, Role]]]:
        """The upper grooved face from the rim to the cap's edge: each vertex with the
        label of the edge that leaves it towards the axis."""
        verts = [p for p, _ in upper] + [rim_corner]       # inner to outer
        roles = [role for _, role in upper]                # roles[i]: edge verts[i] -> verts[i+1]
        return [(verts[i + 1], roles[i]) for i in reversed(range(len(roles)))]

    def _lower_inwards(self, upper, rim_corner, low):
        """The lower grooved face from the rim to the cap's edge, mirrored."""
        return [(low(p), None, role) for p, role in self._upper_inwards(upper, rim_corner)]

    def __repr__(self) -> str:
        return (f"FresnelLens(d={self.focal_distance:g}, D={self.semi_diameter:g}, "
                f"zones={self.zones}, grooves={self.grooves!r}, n={self.refIndex:g})")


__all__ = ["FresnelLens"]
