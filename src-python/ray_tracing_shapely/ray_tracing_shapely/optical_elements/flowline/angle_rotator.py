"""
Python-specific module: AngleRotator -- light turned by an angle, its spread kept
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
PYTHON-SPECIFIC MODULE: AngleRotator
===============================================================================
The angle rotator of Chaves, Introduction to Nonimaging Optics, Sec. 3.3,
Figs. 3.19 and 3.29-3.31, Example 3.5: light entering an aperture GQ within
±θ of its normal leaves the aperture FQ' within ±θ of a direction turned by
β, through an aperture of the same size (étendue kept, C = 1).

Three flat mirrors and an elliptical arc. With A the middle of FG:
G = A + (c, 0) and F = A - (c, 0); Q = G + d (cos, sin)(π/2 - β/2), so that
the entrance GQ is tilted by β/2 and the exit FQ' (Q' the image of Q about
the vertical through A) by -β/2. P is where the line from G at -θ - β/2
meets the line from Q at -β/2 (eq. 3.35); the arc PR, R the image of P, is
the ellipse with foci F and G through P (eq. 3.36): it sends the edge rays
from G to F. The mirrors: FG (the floor), QP, the arc PR, and RQ'. The
lengths b and c come from eq. 3.34:

    b sin(θ - β/2) = d cos(β/2),    c cos(β/2) = b cos θ.

The arc lies over the ellipse's minor vertex, within its upper half: it is an
exact `ConicMirror` with its vertex there (R = a² / b, K = a² / b² - 1).
===============================================================================
"""

from __future__ import annotations

import math
from typing import Dict, Any, List, Optional, Sequence, Tuple

from ...core.scene_objs.mirror.mirror import Mirror
from ..mirrors.conic import ConicMirror
from ..roles import Role
from .base import FlowLineMirrors, position_of, positive

XY = Tuple[float, float]

#: The mirrors' parts, in order.
PARTS = ("floor", "right", "arc", "left")


def _line_mirror(scene: Any, a: XY, b: XY) -> Mirror:
    return Mirror(scene, {"p1": {"x": a[0], "y": a[1]}, "p2": {"x": b[0], "y": b[1]}})


class AngleRotator(FlowLineMirrors):
    """An angle rotator: light within ±θ through GQ leaves through FQ' turned by β (Example 3.5).

    Args:
        scene: The scene its mirrors go into.
        aperture_width: d, the entrance's and the exit's width.
        half_angle_deg: θ, the light's half-angle, in (β/2, 90) degrees.
        rotation_deg: β, the turn, in (0, 180) degrees.
        position: A, the middle of the floor FG.
        name: The element's name; its mirrors are its parts ``floor``, ``right``, ``arc`` and ``left``.

    Attributes:
        entrance: (G, Q), the right-hand aperture.
        exit: (Q', F), the left-hand aperture.
        entrance_axis_deg, exit_axis_deg: The direction the light travels along each aperture's axis, from +x:
            180 - β/2 going in, 180 + β/2 coming out (turned by β).
        b, c: The book's lengths (eq. 3.34).
        P, R: Where the arc meets the flat mirrors.

    Raises:
        ValueError: A width that is not positive, a turn outside (0, 180), or a half-angle not above β/2
            or not below 90.
    """

    type = 'AngleRotator'

    def __init__(self, scene: Any, aperture_width: float, half_angle_deg: float, rotation_deg: float,
                 position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        d = positive(aperture_width, "aperture_width")
        th_deg, be_deg = float(half_angle_deg), float(rotation_deg)
        if not (0.0 < be_deg < 180.0):
            raise ValueError(f"rotation_deg must be in (0, 180), got {rotation_deg!r}")
        if not (0.5 * be_deg < th_deg < 90.0):
            raise ValueError(f"half_angle_deg must be in (rotation_deg / 2, 90), got {half_angle_deg!r}")
        ax, ay = position_of(position)
        th, be = math.radians(th_deg), math.radians(be_deg)
        self.aperture_width, self.half_angle_deg, self.rotation_deg = d, th_deg, be_deg
        self.position = (ax, ay)
        b = d * math.sin(0.5 * math.pi - 0.5 * be) / math.sin(th - 0.5 * be)          # eq. 3.34
        c = b * math.cos(th) / math.cos(0.5 * be)
        self.b, self.c = b, c
        G, F = (c, 0.0), (-c, 0.0)
        Q = (G[0] + d * math.cos(0.5 * math.pi - 0.5 * be), d * math.sin(0.5 * math.pi - 0.5 * be))
        v = (math.cos(-th - 0.5 * be), math.sin(-th - 0.5 * be))
        u = (math.cos(-0.5 * be), math.sin(-0.5 * be))
        det = v[0] * (-u[1]) - v[1] * (-u[0])                                          # eq. 3.35: isl(G, v, Q, u)
        s = ((Q[0] - G[0]) * (-u[1]) - (Q[1] - G[1]) * (-u[0])) / det
        P = (G[0] + s * v[0], G[1] + s * v[1])
        R, Qm = (-P[0], P[1]), (-Q[0], Q[1])
        a_ = 0.5 * (math.dist(P, F) + math.dist(P, G))                                 # the semi-major axis
        bm = math.sqrt(a_ * a_ - c * c)
        self.K = 2.0 * a_
        at = lambda p: (ax + p[0], ay + p[1])                                          # noqa: E731
        self.P, self.R = at(P), at(R)
        self.entrance: Tuple[XY, XY] = (at(G), at(Q))
        self.exit: Tuple[XY, XY] = (at(Qm), at(F))
        self.foci: Tuple[XY, XY] = (at(F), at(G))
        self.entrance_axis_deg = 180.0 - 0.5 * be_deg
        self.exit_axis_deg = 180.0 + 0.5 * be_deg
        arc = ConicMirror(scene, at((0.0, bm)), (0.0, -1.0), a_ * a_ / bm, (a_ / bm) ** 2 - 1.0,
                          extent=(-P[0], P[0]), name="arc", role=Role.WALL)
        floor, right, left = _line_mirror(scene, at(F), at(G)), _line_mirror(scene, at(Q), at(P)), \
            _line_mirror(scene, at(R), at(Qm))
        for m, part in ((floor, "floor"), (right, "right"), (left, "left")):
            m.name, m.role = part, Role.WALL
        self.mirrors: List[Any] = [floor, right, arc, left]
        self.name = name

    def places(self) -> Dict[str, Any]:
        """Its ``opening`` and its ``exit`` (`optical_elements.places`)."""
        from ..places import Place  # noqa: PLC0415

        def place(ends: Tuple[XY, XY], way_deg: float) -> Place:
            (ax, ay), (bx, by) = ends
            a = math.radians(way_deg)
            return Place(((ax + bx) / 2, (ay + by) / 2), (math.cos(a), math.sin(a)), self.aperture_width)
        return {"opening": place(self.entrance, self.entrance_axis_deg), "exit": place(self.exit, self.exit_axis_deg)}

    @property
    def name(self) -> Optional[str]:
        return self._name

    @name.setter
    def name(self, value: Optional[str]) -> None:
        """The element's name; its mirrors are ``<name>_floor``, ``_right``, ``_arc`` and ``_left``."""
        self._name = value
        for mirror, part in zip(getattr(self, "mirrors", ()), PARTS):
            mirror.name = f"{value}_{part}" if value else part

    @property
    def outline(self) -> List[XY]:
        """The section's closed outline, counter-clockwise from F: F, G, Q, P, the arc, R, Q'."""
        arc = self.mirrors[2]
        s0, s1 = arc.extent
        pts = [arc.point_at(s1 - (s1 - s0) * k / 32) for k in range(1, 32)]
        return [self.foci[0], self.foci[1], self.entrance[1], self.P, *pts, self.R, self.exit[0]]

    def symmetry(self) -> Any:
        """The mirrors are symmetric about the vertical through A, the light is not: no declared symmetry."""
        return None

    def parameter_overlays(self) -> dict:
        """What each argument did, drawn on the rotator: the apertures, the edge rays, the arc's foci."""
        from ..overlays import Overlay

        (G, Q), (Qm, F) = self.entrance, self.exit
        mid = self.mirrors[2].point_at(0.0)
        out = {}
        o = Overlay("aperture_width: d, the entrance GQ and the exit Q'F, the same size: the étendue is kept.")
        o.line([G, Q], "key", label="GQ").line([Qm, F], "key", label="Q'F")
        out["aperture_width"] = o.as_dict()
        o = Overlay("half_angle_deg: θ. The edge rays from G are sent by the elliptical arc (foci F and G) to F.")
        o.ray([G, mid, F])
        out["half_angle_deg"] = o.as_dict()
        o = Overlay("rotation_deg: β. The entrance is tilted by β/2 one way and the exit by β/2 the other.")
        o.line([G, self.P], "guide").line([self.position, mid], "guide")
        out["rotation_deg"] = o.as_dict()
        return out


__all__ = ["AngleRotator"]
