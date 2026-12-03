"""
Python-specific module: xx concentrator -- the two-mirror SMS optic (Chaves Ch. 9 section 9.4, eq. 9.35)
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
XX CONCENTRATOR -- two mirrors, designed by SMS (Chaves Ch. 9, section 9.4)
===============================================================================
The XX: a primary mirror below (the first X) and a secondary mirror above it
(the second X), both in air. The receiver R1R2 faces up, between them. Light
from above passes beside the secondary, reflects off the primary up to the
secondary, and off the secondary down onto the receiver. Rays perpendicular
to wavefront w2 are concentrated onto R1, those perpendicular to w1 onto R2.
The secondary shades the primary's centre; the design ignores it, as the
book's does (Fig. 9.40), and `shadow` measures it.

The construction (Fig. 9.43-9.44, eq. 9.35), as the XR's (Example 9.2) with
both surfaces reflecting:

- P0 on the axis, on the secondary, its normal along the axis (``p0``,
  ``n0``). The ray from R2 reflects there; P1 on it (``p1_extension`` along)
  is the primary's seed point, its normal reflecting the ray perpendicular to
  w1. The optical path from R2 to w1, eq. 9.35:
  S = [R2, P0] + [P0, P1] + [P1, W1].
- The seed: a circle Q1P1 on the primary, about where P1's normal meets the
  axis.
- One SMS chain from every point of the circle: on the primary, a ray of w2
  reflects and fixes the secondary's next point, which reflects it to R1; on
  the secondary, a ray from R2 reflects and fixes the primary's next point,
  which reflects it perpendicular to w1.
- The primary ends at ``primary_half_width`` from the axis; the secondary at
  the last point a chain gave it from within that.

This is the optic of a two-mirror Köhler reflector's channel. It is built
about its own axis, the perpendicular bisector of R1R2, and declares that
symmetry; attached to a scene axis (`symmetry.attach`) its secondary's
decenter is one parameter.

Three objects: this element (not traced) and its two mirrors, ``primary`` and
``secondary`` (`SplineMirror`s): ``self.objects()``.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from ...core.scene_objs.base_scene_obj import BaseSceneObj
from .nonimaging_geometry import Point, isl, rfxnrm
from .sms_chain import SMSPoint, grow_sms_chains, seed_arc, sms_chain_step


def _nrm(v: Point) -> Point:
    m = math.hypot(v[0], v[1])
    return (v[0] / m, v[1] / m)


def _reflect(v: Point, n: Point) -> Point:
    d = v[0] * n[0] + v[1] * n[1]
    return (v[0] - 2.0 * d * n[0], v[1] - 2.0 * d * n[1])


class XXConcentrator(BaseSceneObj):
    """
    XX SMS optic (Chaves Ch. 9 section 9.4, eq. 9.35, Fig. 9.40-9.44): a primary mirror below and a
    secondary above, the receiver R1R2 between them facing up.

    Args:
        r1, r2: The receiver's edges (r1 left of r2, at one height), facing up.
        theta_deg: The acceptance half-angle.
        p0: The secondary's point on the axis, above the receiver.
        p1_extension: How far P1, the primary's seed point, lies from P0 along the ray from R2 reflected
            there (eq. 9.35's free choice of P1).
        primary_half_width: How far from the axis the primary reaches.
        wavefront_offset: How far from P1 the wavefront w1 passes (any value: it only fixes S's constant).
        n_points_on_seed_circle: Points on the seed circle Q1P1, both ends included: one chain from each.
        max_steps: A safety bound on each chain's length.
        secondary_decenter: The secondary moved across the axis after the design (positive: +x), the
            primary left where it is: a deliberate misalignment as a number. The design and its symmetry
            are the centred one's; the secondary's own constraint then reads the decenter.
        name: The element's name; its mirrors are ``<name>_primary`` and ``<name>_secondary``.

    Reference:
        Chaves, J., Introduction to Nonimaging Optics, 2nd ed., CRC Press, Ch. 9 "Miñano-Benítez Design
        Method", section 9.4, eq. 9.35, Figures 9.40-9.44.
    """

    type = 'XXConcentrator'
    is_optical = False
    merges_with_glass = False
    serializable_defaults: Dict[str, Any] = {}
    #: The constructor's arguments that are positions: what moving the whole element shifts.
    placement_points = ('r1', 'r2', 'p0')

    def __init__(self, scene: Any, r1: Point, r2: Point, theta_deg: float, p0: Point,
                 p1_extension: float = 4.0, primary_half_width: float = 3.0, wavefront_offset: float = 10.0,
                 n_points_on_seed_circle: int = 8, max_steps: int = 1000, secondary_decenter: float = 0.0,
                 name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        r1, r2, p0 = tuple(map(float, r1)), tuple(map(float, r2)), tuple(map(float, p0))
        if abs(r1[1] - r2[1]) > 1e-12 or r1[0] >= r2[0]:
            raise ValueError("XXConcentrator: r1 and r2 at one height, r1 left of r2")
        cx = 0.5 * (r1[0] + r2[0])
        if abs(p0[0] - cx) > 1e-12 or p0[1] <= r1[1]:
            raise ValueError("XXConcentrator: p0 on the receiver's bisector, above the receiver")
        if not 0.0 < theta_deg < 90.0:
            raise ValueError(f"theta_deg is in (0, 90), got {theta_deg}")
        if not primary_half_width > 0.5 * (r2[0] - r1[0]):
            raise ValueError("XXConcentrator: the primary must reach beyond the receiver")
        self.r1, self.r2, self.p0 = r1, r2, p0
        self.theta_deg = float(theta_deg)
        self.primary_half_width = float(primary_half_width)
        self._build(float(p1_extension), float(wavefront_offset), int(n_points_on_seed_circle), int(max_steps))
        from ..mirrors.spline import SplineMirror  # noqa: PLC0415
        from ..roles import Role  # noqa: PLC0415
        self.primary = SplineMirror(scene, *self._full(self.primary_points), name="primary", role=Role.WALL)
        self.secondary = SplineMirror(scene, *self._full(self.secondary_points), name="secondary", role=Role.WALL)
        self.secondary_decenter = float(secondary_decenter)
        if self.secondary_decenter:
            self.secondary.move(self.secondary_decenter, 0.0)   # a deliberate misalignment: a number, not a shape
        self.mirrors = [self.primary, self.secondary]
        self.name = name

    # --- the construction -----------------------------------------------------------------------

    def _build(self, p1_extension: float, wavefront_offset: float, n_seed: int, max_steps: int) -> None:
        r1, r2, p0 = self.r1, self.r2, self.p0
        th = math.radians(self.theta_deg)
        cx = 0.5 * (r1[0] + r2[0])
        n0 = (0.0, -1.0)                                    # the secondary faces down, at the axis

        # eq. 9.35: the ray from R2 reflected at P0, P1 along it and its normal, the wavefronts, S
        t = _reflect(_nrm((p0[0] - r2[0], p0[1] - r2[1])), n0)
        p1 = (p0[0] + p1_extension * t[0], p0[1] + p1_extension * t[1])
        if p1[1] >= r1[1]:
            raise ValueError("XXConcentrator: P1 must lie below the receiver: lengthen p1_extension or raise p0")
        s1 = (math.cos(math.pi / 2 + th), math.sin(math.pi / 2 + th))     # w1's rays leave up and to the left
        n1 = rfxnrm(t, s1)
        w1 = (p1[0] + wavefront_offset * s1[0], p1[1] + wavefront_offset * s1[1])
        w2 = (2.0 * cx - w1[0], w1[1])
        v2 = (math.cos(-th), math.sin(-th))
        s2 = (-v2[1], v2[0])
        S = (math.hypot(r2[0] - p0[0], r2[1] - p0[1]) + math.hypot(p1[0] - p0[0], p1[1] - p0[1])
             + wavefront_offset)
        self.C = isl((cx, 0.0), (0.0, 1.0), p1, n1)
        self.W1, self.W2, self.S, self.P1, self.n1 = w1, w2, S, p1, n1

        q1 = (2.0 * cx - p1[0], p1[1])
        seed = seed_arc(q1, (-n1[0], n1[1]), p1, n1, n_seed)

        def primary_step(X: SMSPoint) -> Optional[SMSPoint]:
            # a ray of w2 reflects at X; the secondary's point reflects it to R1
            src = isl(X.p, s2, w2, v2)
            return sms_chain_step(X.p, X.n, src, 1.0, 1.0, r1, None, 1.0,
                                  S - math.hypot(X.p[0] - src[0], X.p[1] - src[1]), 'reflect', 'reflect')

        def secondary_step(L: SMSPoint) -> Optional[SMSPoint]:
            # a ray from R2 reflects at L; the primary's point reflects it perpendicular to w1
            q = sms_chain_step(L.p, L.n, r2, 1.0, 1.0, w1, s1, 1.0,
                               S - math.hypot(r2[0] - L.p[0], r2[1] - L.p[1]), 'reflect', 'reflect')
            return q if abs(q.p[0] - cx) <= self.primary_half_width else None

        primary, secondary = grow_sms_chains(seed, primary_step, secondary_step, max_steps=max_steps,
                                             outward=lambda new, old: abs(new.p[0] - cx) > abs(old.p[0] - cx))
        self.seed_points = seed
        self.S_check = S
        self.primary_points = self._left_half(primary)
        # the secondary as far as the primary's last point sends light to it
        sec = self._left_half(secondary)
        if not sec or abs(sec[0].p[0] - cx) > 1e-9:
            sec.insert(0, SMSPoint(p0, n0))
        self.secondary_points = self._one_sign(sec)
        radius = math.hypot(p1[0] - self.C[0], p1[1] - self.C[1])
        if abs(self.primary_points[0].p[0] - cx) > 1e-9:
            self.primary_points.insert(0, SMSPoint((cx, self.C[1] - radius), (0.0, 1.0)))
        self.primary_points = self._one_sign(self.primary_points)

    @staticmethod
    def _one_sign(points: List[SMSPoint]) -> List[SMSPoint]:
        """The normals turned to one side along the mirror (a reflection does not care which; a spline
        through the points, which takes its tangents from them, does)."""
        out = [points[-1]]
        for q in reversed(points[:-1]):
            prev = out[-1].n
            out.append(q if q.n[0] * prev[0] + q.n[1] * prev[1] >= 0.0 else SMSPoint(q.p, (-q.n[0], -q.n[1])))
        return out[::-1]

    def _left_half(self, points: List[SMSPoint]) -> List[SMSPoint]:
        """The points left of the axis (or on it), each once, from the axis outward."""
        cx = 0.5 * (self.r1[0] + self.r2[0])
        kept: List[SMSPoint] = []
        for q in sorted((q for q in points if q.p[0] <= cx + 1e-9), key=lambda q: cx - q.p[0]):
            if not kept or math.hypot(q.p[0] - kept[-1].p[0], q.p[1] - kept[-1].p[1]) > 1e-7:
                kept.append(q)
        return kept

    def _full(self, left: List[SMSPoint]) -> Tuple[List[Point], List[Point]]:
        """The whole mirror from its left half: left end to right end, the mirror image added."""
        cx = 0.5 * (self.r1[0] + self.r2[0])
        half = [q for q in left if q.p[0] < cx - 1e-9]
        axis = [q for q in left if abs(q.p[0] - cx) <= 1e-9]
        pts = [q.p for q in reversed(half)] + [q.p for q in axis] + [(2.0 * cx - q.p[0], q.p[1]) for q in half]
        nrm = [q.n for q in reversed(half)] + [q.n for q in axis] + [(-q.n[0], q.n[1]) for q in half]
        return pts, nrm

    # --- what it is -------------------------------------------------------------------------------

    @property
    def name(self) -> Optional[str]:
        return self._name

    @name.setter
    def name(self, value: Optional[str]) -> None:
        """The element's name; its mirrors are named after it (``<name>_primary``, ``<name>_secondary``)."""
        self._name = value
        for mirror, part in ((getattr(self, "primary", None), "primary"), (getattr(self, "secondary", None), "secondary")):
            if mirror is not None:
                mirror.name = f"{value}_{part}" if value else part

    @property
    def receiver(self) -> Tuple[Point, Point]:
        return self.r1, self.r2

    @property
    def aperture_width(self) -> float:
        return 2.0 * abs(self.primary_points[-1].p[0] - 0.5 * (self.r1[0] + self.r2[0]))

    @property
    def secondary_width(self) -> float:
        return 2.0 * abs(self.secondary_points[-1].p[0] - 0.5 * (self.r1[0] + self.r2[0]))

    def objects(self) -> List[Any]:
        """The element and its two mirrors: everything it puts into a scene."""
        return [self] + list(self.mirrors)

    def serialize(self) -> Dict[str, Any]:
        import json  # noqa: PLC0415
        args = dict(self._construction_args or {})
        args.pop("name", None)
        return {"type": self.type, **json.loads(json.dumps(args))}

    def shadow(self) -> Dict[str, float]:
        """What the secondary shades of the light the primary would collect, in the section: the etendue of a
        beam of +-theta across the aperture, 2 a sin(theta), and the part of it the secondary's chord hides,
        the integral over the beam's directions of its projected width, 2 w sin(theta) (exact for a flat
        obstacle of width w; the secondary is nearly flat across its chord). As built, before any placement."""
        th = math.radians(self.theta_deg)
        u_ap = 2.0 * self.aperture_width * math.sin(th)           # a beam of +-theta across the aperture
        u_sec = 2.0 * self.secondary_width * math.sin(th)
        return {"aperture_etendue": u_ap, "shaded_etendue": u_sec, "shaded_share": u_sec / u_ap}

    def symmetry(self) -> Any:
        """The mirror symmetry the construction makes (`optical_elements.symmetry`, `C-SYM-01`): each mirror
        is its own mirror image about ``axis``, the perpendicular bisector of R1R2, and the element is
        symmetric as a whole.

        Raises:
            SymmetryError: The element has no name.
        """
        from ..symmetry import ObjectRef, Symmetric, SymmetryError, SymmetrySet, axis_line  # noqa: PLC0415
        if not self.name:
            raise SymmetryError("name the XXConcentrator first: its symmetry's constraints name its mirrors")
        cx = 0.5 * (self.r1[0] + self.r2[0])
        line = axis_line((cx, self.r1[1]), (0.0, 1.0))
        out = SymmetrySet().add_line(line)
        for part in (self.primary, self.secondary, self):
            out.add(Symmetric(ObjectRef(part.name), ObjectRef(part.name), line.name))
        return out

    # --- moved and turned as a whole (`placement`) -----------------------------------------------

    def move(self, diff_x: float, diff_y: float) -> bool:
        from ..placement import Placement, record  # noqa: PLC0415
        for mirror in self.mirrors:
            mirror.move(diff_x, diff_y)
        record(self, Placement.moved(diff_x, diff_y))
        return True

    def rotate(self, angle: float, center: Any = None) -> bool:
        from ..placement import Placement, _Center, _xy, record, to_scene  # noqa: PLC0415
        c = _xy(center) if center is not None else to_scene(self, self.r1)
        for mirror in self.mirrors:
            mirror.rotate(angle, _Center(*c))
        record(self, Placement.turned(math.degrees(angle), c))
        return True

    def get_default_center(self):
        from ..placement import _Center, to_scene  # noqa: PLC0415
        cx = 0.5 * (self.r1[0] + self.r2[0])
        return _Center(*to_scene(self, (cx, self.r1[1])))


__all__ = ["XXConcentrator"]
