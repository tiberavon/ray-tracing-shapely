"""
Python-specific module: two-stage concentrators -- a parabolic primary and a flow-line secondary at its focus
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
PYTHON-SPECIFIC MODULE: two-stage concentrators
===============================================================================
Chaves, Introduction to Nonimaging Optics, Ch. 6 (Examples 6.1-6.4): a
parabolic primary of rim angle φ and a secondary near its focus, together a
concentrator of acceptance ±θ. Seen from its focus the primary is a Lambertian
source P1P2 (the light within ±θ it reflects), and the secondary is designed
for it:

- `CECSecondary` (6.1): a CEC whose source is P1P2 (the library's `CEC`,
  turned to face the primary). Its entrance is XY, where the primary's edge
  rays cross (eq. 6.78); its receiver is the étendue's,
  U / 2 = [P1P2] sin θ / cos φ (eqs. 6.79-6.80).
- `TrumpetSecondary` (6.2): a trumpet with its foci at X and Y (the library's
  `Trumpet`, turned), the receiver as the CEC's, cut at the hyperbola's
  parameter ``cut_deg`` (eq. 6.87); the light it loses there, its
  concentration (eqs. 6.88-6.93).
- `TERC` (6.3, 6.4): a tailored edge-ray concentrator, each arm built by a
  constant optical path from the primary's edge rays (``coptpt``): onto a flat
  receiver [P1P2] sin θ wide (eqs. 6.95-6.108), or onto a tube of perimeter
  [P1P2] sin θ, an involute of the tube then the tailored curve (eqs.
  6.113-6.132), cut where the primary's parameter reaches ``truncation_deg``;
  the light it captures (eqs. 6.109-6.112).

The book's frame has the focus at the origin, f = 1, the primary
P(α) = −2 / (1 + cos α) (cos α, sin α), −φ ≤ α ≤ φ, and the light arriving
from +x1. Here the focus is at ``position``, the light travels down (−y) and
the primary is below: a book point (x1, x2) is ``position`` + f (x2, x1),
f = ``aperture_width`` / (4 tan(φ / 2)). Each secondary's arms are exact: the
CEC's and the trumpet's conics, the TERC's a spline through 65 of its points
(and 65 of its involute's) with their exact normals. The mirrors are
``[primary, left, right]``.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Dict, Any, Callable, List, Optional, Sequence, Tuple

from ..mirrors.conic import ConicMirror
from ..mirrors.spline import SplineMirror
from ..roles import Role
from .base import FlowLineMirrors, position_of, positive
from .cec import CEC
from .trumpet import Trumpet

XY = Tuple[float, float]

#: Points of a TERC arm's tailored curve, and of its involute.
ARM_POINTS = 65
#: The mirrors' parts, in order.
PARTS = ("primary", "left", "right")


# --- the book's frame (f = 1) --------------------------------------------------------------------------------

def _P(a: float) -> XY:
    """The primary, eq. 6.113: its focus at the origin, its vertex at (-1, 0)."""
    k = -2.0 / (1.0 + math.cos(a))
    return k * math.cos(a), k * math.sin(a)


def _dP(a: float) -> XY:
    """dP/dα."""
    c, s = math.cos(a), math.sin(a)
    k = -2.0 / (1.0 + c)
    dk = -2.0 * s / (1.0 + c) ** 2
    return dk * c - k * s, dk * s + k * c


def _unit(x: float, y: float) -> XY:
    m = math.hypot(x, y)
    return x / m, y / m


def _isl(p: XY, v: XY, q: XY, u: XY) -> XY:
    """Where the line through p along v meets the line through q along u (the book's ``isl``)."""
    det = v[0] * (-u[1]) - v[1] * (-u[0])
    t = ((q[0] - p[0]) * (-u[1]) - (q[1] - p[1]) * (-u[0])) / det
    return p[0] + t * v[0], p[1] + t * v[1]


def _rot(a: float, v: XY) -> XY:
    c, s = math.cos(a), math.sin(a)
    return c * v[0] - s * v[1], s * v[0] + c * v[1]


def _ang(v1: XY, v2: XY) -> float:
    """The angle from v2 to v1, counter-clockwise, in [0, 2 pi) (the book's ``ang``)."""
    return (math.atan2(v1[1], v1[0]) - math.atan2(v2[1], v2[0])) % (2.0 * math.pi)


def _edge_ray(a: float, th: float) -> XY:
    """The edge ray at +θ after reflection at P(α): −R(−θ)·P(α), normalised (eq. 6.107)."""
    p = _rot(-th, _P(a))
    return _unit(-p[0], -p[1])


def _coptpt(p: XY, u: XY, r: XY, s: float) -> XY:
    """The point Q = p + t u with t + |Q − r| = s (the book's ``coptpt``, n = 1)."""
    w = (p[0] - r[0], p[1] - r[1])
    t = (s * s - (w[0] * w[0] + w[1] * w[1])) / (2.0 * (s + u[0] * w[0] + u[1] * w[1]))
    return p[0] + t * u[0], p[1] + t * u[1]


def _bisect(f: Callable[[float], float], lo: float, hi: float) -> float:
    flo = f(lo)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if (fm < 0) == (flo < 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _crossing(th: float, phi: float) -> XY:
    """X: where the primary's edge rays through its rims cross (eq. 6.78)."""
    c = math.cos(phi)
    k = 1.0 / (c + c * c)
    return -2.0 * math.sin(th) ** 2 * k, math.sin(2.0 * th) * k


def _angles(rim_angle_deg: Any, half_angle_deg: Any) -> Tuple[float, float]:
    phi, th = float(rim_angle_deg), float(half_angle_deg)
    if not (0.0 < phi < 90.0):
        raise ValueError(f"rim_angle_deg must be in (0, 90), got {rim_angle_deg!r}")
    if not (0.0 < th < 45.0):
        raise ValueError(f"half_angle_deg must be in (0, 45), got {half_angle_deg!r}")
    return math.radians(phi), math.radians(th)


class _TwoStage(FlowLineMirrors):
    """The primary, the frame, and what every two-stage concentrator reports.

    Attributes:
        focal_length: The primary's, f = ``aperture_width`` / (4 tan(φ / 2)).
        primary_edges: (P1, P2), the primary's rims (left, right).
        secondary_aperture: (left, right), the secondary's widest opening toward the primary.
        shading: The share of the primary's aperture the secondary hides, its widest span over the aperture.
    """

    def _frame(self, scene: Any, aperture_width: Any, rim_angle_deg: Any, half_angle_deg: Any,
               position: Sequence[float]) -> None:
        w = positive(aperture_width, "aperture_width")
        self.phi, self.theta = _angles(rim_angle_deg, half_angle_deg)
        self.aperture_width, self.rim_angle_deg, self.half_angle_deg = w, float(rim_angle_deg), float(half_angle_deg)
        self.position = position_of(position)
        self.focal_length = f = w / (4.0 * math.tan(0.5 * self.phi))
        px, py = self.position
        self.primary = ConicMirror(scene, (px, py - f), (0.0, 1.0), 2.0 * f, -1.0, extent=(-0.5 * w, 0.5 * w),
                                   name="primary", role=Role.WALL)
        self.primary_edges: Tuple[XY, XY] = (self.at(_P(self.phi)), self.at(_P(-self.phi)))

    def at(self, q: XY) -> XY:
        """A book point (x1, x2), f = 1, in the scene."""
        px, py = self.position
        f = self.focal_length
        return px + f * q[1], py + f * q[0]

    def _turned(self, element: FlowLineMirrors) -> List[Any]:
        """A flow-line secondary built with its source above, turned to face the primary below."""
        element.rotate(math.pi)
        left, right = sorted(element.mirrors, key=lambda m: _xmid(m))
        for mirror in (left, right):  # parts of this element, kept in its mirrors, so a scene file rebuilds them
            mirror._built_inside = self
        return [left, right]

    def _finish(self, left: Any, right: Any, name: Optional[str]) -> None:
        self.mirrors: List[Any] = [self.primary, left, right]
        self.name = name
        xs = [x for m in (left, right) for x, _ in _samples(m)]
        span = max(xs) - min(xs)
        self.shading = span / self.aperture_width

    def places(self) -> Dict[str, Any]:
        """Its ``opening``, the dish's, the light coming down; and its ``receiver``, the light coming up from the
        dish (`optical_elements.places`)."""
        from ..places import Place  # noqa: PLC0415
        (ax, ay), (bx, by) = self.primary_edges
        out = {"opening": Place(((ax + bx) / 2, (ay + by) / 2), (0.0, -1.0), self.aperture_width)}
        first, second = self.receiver
        if isinstance(second, tuple):
            out["receiver"] = Place(((first[0] + second[0]) / 2, (first[1] + second[1]) / 2), (0.0, 1.0),
                                    math.dist(first, second))
        else:                                                 # a tube: its centre and its radius
            out["receiver"] = Place(first, (0.0, 1.0), 2.0 * second)
        return out

    @property
    def name(self) -> Optional[str]:
        return self._name

    @name.setter
    def name(self, value: Optional[str]) -> None:
        """The element's name; its mirrors are ``<name>_primary``, ``_left`` and ``_right``."""
        self._name = value
        for mirror, part in zip(getattr(self, "mirrors", ()), PARTS):
            mirror.name = f"{value}_{part}" if value else part

    @property
    def concentration(self) -> float:
        """The primary's aperture over the receiver's width (its perimeter, for a tube)."""
        return self.aperture_width / self.receiver_size

    def symmetry(self) -> Any:
        """Symmetric about the primary's axis: a revolved dish and secondary, or an extruded trough."""
        return None


def _samples(m: Any, n: int = 33) -> List[XY]:
    if hasattr(m, "curve"):
        c = m.curve
        return [c.point(c.p_start + (c.p_end - c.p_start) * k / (n - 1)) for k in range(n)]
    s0, s1 = m.extent
    return [m.point_at(s0 + (s1 - s0) * k / (n - 1)) for k in range(n)]


def _unfolded(pts: List[XY], nrm: List[XY]) -> Tuple[List[XY], List[XY], int]:
    """The arm's knots without the few that fold back: where a tailored curve starts (at the flat receiver's edge,
    at the involute's end I) it turns back by a few µm, a cusp where the edge rays from the rim cross; a spline
    through those knots would have the cusp, a face could not be built on it. Each knot is kept if it lies ahead
    of the last one kept along that one's tangent (oriented by continuity along the arm); the count left out is
    returned too."""
    def tangent(n: XY, ref: XY) -> XY:
        t = (-n[1], n[0])
        return t if t[0] * ref[0] + t[1] * ref[1] >= 0 else (-t[0], -t[1])

    ahead = (pts[len(pts) // 4][0] - pts[0][0], pts[len(pts) // 4][1] - pts[0][1])
    keep_p, keep_n = [pts[0]], [nrm[0]]
    t_last = tangent(nrm[0], ahead)
    t_prev = t_last
    for p, n in zip(pts[1:], nrm[1:]):
        t_prev = tangent(n, t_prev)
        q = keep_p[-1]
        if (p[0] - q[0]) * t_last[0] + (p[1] - q[1]) * t_last[1] > 0:
            keep_p.append(p)
            keep_n.append(n)
            t_last = t_prev
    return keep_p, keep_n, len(pts) - len(keep_p)


def _xmid(m: Any) -> float:
    pts = _samples(m, 5)
    return sum(x for x, _ in pts) / len(pts)


class CECSecondary(_TwoStage):
    """A parabolic primary with a CEC secondary (Example 6.1).

    Args:
        scene: The scene its mirrors go into.
        aperture_width: The primary's aperture [P1P2].
        rim_angle_deg: The primary's rim angle φ, in (0, 90).
        half_angle_deg: The system's acceptance θ, in (0, 45).
        position: The primary's focus.
        name: The element's name; its mirrors are ``primary``, ``left`` and ``right``.

    Attributes:
        receiver: (left, right), flat, facing the primary, U / 2 = [P1P2] sin θ / cos φ wide (eq. 6.80).
        crossing: X, where the primary's edge rays cross (eq. 6.78): the CEC's entrance is XY.
        etendue: U, the primary's light within ±θ seen from the focus (eq. 6.79).
        cec: The CEC, its source the primary's rims (its ``source``, ``aperture``, ``exact_conic``).
    """

    type = 'CECSecondary'

    def __init__(self, scene: Any, aperture_width: float, rim_angle_deg: float, half_angle_deg: float,
                 position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        self._frame(scene, aperture_width, rim_angle_deg, half_angle_deg, position)
        phi, th, f = self.phi, self.theta, self.focal_length
        P1 = _P(-phi)
        X = _crossing(th, phi)
        U = 8.0 * math.sin(th) * math.tan(0.5 * phi) / math.cos(phi)
        width = 0.5 * U
        R1 = _isl(X, (X[0] - P1[0], X[1] - P1[1]), (0.0, -0.5 * width), (1.0, 0.0))
        self.etendue = U * f
        self.receiver_size = width * f
        self.crossing = self.at(X)
        self.cec = CEC(scene, width * f, 2.0 * P1[1] * f, (R1[0] - P1[0]) * f, position=self.at((R1[0], 0.0)))
        left, right = self._turned(self.cec)
        c = self.at((R1[0], 0.0))
        self.receiver: Tuple[XY, XY] = ((c[0] - 0.5 * width * f, c[1]), (c[0] + 0.5 * width * f, c[1]))
        self.secondary_aperture: Tuple[XY, XY] = (self.at((X[0], -X[1])), self.at(X))
        self._finish(left, right, name)

    @staticmethod
    def half_angle_for(aperture_width: float, rim_angle_deg: float, receiver_width: float) -> float:
        """The acceptance θ (degrees) at which the receiver is ``receiver_width``: sin θ = w cos φ / [P1P2]."""
        return math.degrees(math.asin(receiver_width * math.cos(math.radians(rim_angle_deg)) / aperture_width))


class TrumpetSecondary(_TwoStage):
    """A parabolic primary with a truncated trumpet secondary (Example 6.2).

    Args:
        scene: The scene its mirrors go into.
        aperture_width: The primary's aperture [P1P2].
        rim_angle_deg: The primary's rim angle φ, in (0, 90).
        half_angle_deg: The system's acceptance θ, in (0, 45).
        cut_deg: The hyperbola's parameter φ where the trumpet is cut (eq. 6.87), in (0, 180).
        position: The primary's focus.
        name: The element's name; its mirrors are ``primary``, ``left`` and ``right``.

    Attributes:
        receiver: (left, right), on XY, [P1P2] sin θ / cos φ wide (eq. 6.86).
        crossing: X (eq. 6.84); the hyperbolas' foci are X and its image Y.
        cut: K, where the right arm ends (eq. 6.87), in the scene.
        etendue, etendue_lost: The primary's light within ±θ seen from XY (U_LS), and what the cut loses
            (U_L, eq. 6.89).
        captured: c_U = 1 − U_L / U_LS (eq. 6.90).
        illuminated: I_L = 1 − [K, L] / [P1, P2], the primary's share the trumpet does not shade (eq. 6.91).
        trumpet: The trumpet.

    Raises:
        ValueError: A cut outside (0, 180), or one that does not reach past XY towards the primary.
    """

    type = 'TrumpetSecondary'

    def __init__(self, scene: Any, aperture_width: float, rim_angle_deg: float, half_angle_deg: float,
                 cut_deg: float = 62.0, position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        self._frame(scene, aperture_width, rim_angle_deg, half_angle_deg, position)
        cut = float(cut_deg)
        if not (0.0 < cut < 180.0):
            raise ValueError(f"cut_deg must be in (0, 180), got {cut_deg!r}")
        phi, th, f = self.phi, self.theta, self.focal_length
        self.cut_deg = cut
        P1, P2 = _P(-phi), _P(phi)
        X = _crossing(th, phi)
        Y = (X[0], -X[1])
        width = 4.0 * math.sin(th) * math.tan(0.5 * phi) / math.cos(phi)
        fxy = 2.0 * X[1]
        c = math.radians(cut)
        k = (width * width - fxy * fxy) / (2.0 * width - 2.0 * fxy * math.cos(c))
        K = (k * math.cos(c + 0.5 * math.pi) + Y[0], k * math.sin(c + 0.5 * math.pi) + Y[1])
        if not (K[0] < X[0]):
            raise ValueError(f"a trumpet cut at {cut:g} degrees does not reach past XY toward the primary")
        T = _isl(K, (K[0] - X[0], K[1] - X[1]), P2, (0.0, 1.0))
        d = math.dist
        U_LS = 8.0 * math.sin(th) * math.tan(0.5 * phi) / math.cos(phi)
        U_L = 2.0 * (d(T, X) - d(T, K) + d(P1, K) - d(P1, X))
        self.receiver_size = width * f
        self.etendue, self.etendue_lost = U_LS * f, U_L * f
        self.captured = 1.0 - U_L / U_LS
        self.illuminated = 1.0 - 2.0 * K[1] / d(P1, P2)
        self.crossing, self.cut = self.at(X), self.at(K)
        self.trumpet = Trumpet(scene, fxy * f, width * f, (X[0] - K[0]) * f, position=self.at((X[0], 0.0)))
        left, right = self._turned(self.trumpet)
        cx, cy = self.at((X[0], 0.0))
        self.receiver: Tuple[XY, XY] = ((cx - 0.5 * width * f, cy), (cx + 0.5 * width * f, cy))
        self.secondary_aperture: Tuple[XY, XY] = (self.at((K[0], -K[1])), self.at(K))
        self._finish(left, right, name)

    @property
    def system_concentration(self) -> float:
        """C = [P1P2] / receiver × I_L × c_U (eq. 6.92)."""
        return self.concentration * self.illuminated * self.captured

    @staticmethod
    def half_angle_for(aperture_width: float, rim_angle_deg: float, receiver_width: float) -> float:
        """As `CECSecondary.half_angle_for`: the receiver is [P1P2] sin θ / cos φ."""
        return CECSecondary.half_angle_for(aperture_width, rim_angle_deg, receiver_width)


class TERC(_TwoStage):
    """A parabolic primary with a tailored edge-ray concentrator (Examples 6.3, 6.4).

    Args:
        scene: The scene its mirrors go into.
        aperture_width: The primary's aperture [P1P2].
        rim_angle_deg: The primary's rim angle φ, in (0, 90).
        half_angle_deg: The system's acceptance θ, in (0, 45).
        receiver: ``"flat"`` (6.3), [P1P2] sin θ wide; or ``"tube"`` (6.4), of perimeter [P1P2] sin θ.
        truncation_deg: Where each arm ends: the primary's parameter α (degrees, in (−φ, φ)) whose edge ray the
            arm's last point reflects. The book's flat example is cut at 20°; its light is greatest near 28.5°.
        position: The primary's focus.
        name: The element's name; its mirrors are ``primary``, ``left`` and ``right``.

    Attributes:
        receiver: Flat: (left, right), facing the primary. Tube: (centre, radius).
        receiver_size: The receiver's width, or its perimeter.
        path_length: S, the optical path of the edge rays from the wavefront to the receiver (eqs. 6.103, 6.125).
        involute_ends: Tube: where each arm's involute gives way to the tailored curve (I, eq. 6.121).
        tip: Q, where the left arm ends (Q4 at the truncation, eq. 6.108).

    Raises:
        ValueError: A receiver that is neither, or a truncation outside (−φ, φ).
    """

    type = 'TERC'

    def __init__(self, scene: Any, aperture_width: float, rim_angle_deg: float, half_angle_deg: float,
                 receiver: str = "flat", truncation_deg: float = 20.0, position: Sequence[float] = (0.0, 0.0),
                 name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        self._frame(scene, aperture_width, rim_angle_deg, half_angle_deg, position)
        if receiver not in ("flat", "tube"):
            raise ValueError(f"receiver is 'flat' or 'tube', got {receiver!r}")
        aT = math.radians(float(truncation_deg))
        if not (-self.phi < aT < self.phi):
            raise ValueError(f"truncation_deg must be in (-{self.rim_angle_deg:g}, {self.rim_angle_deg:g}), "
                             f"got {truncation_deg!r}")
        self.kind, self.truncation_deg = receiver, float(truncation_deg)
        phi, th = self.phi, self.theta
        P1, P2 = _P(-phi), _P(phi)
        self._chord = math.dist(P1, P2)
        v1, v2 = (math.cos(th), math.sin(th)), (-math.sin(th), math.cos(th))
        if receiver == "flat":
            pts, nrm = self._flat(P1, P2, v1, v2, aT)
        else:
            pts, nrm = self._tube(P1, v1, v2, aT)
        pts, nrm, self.folded_knots = _unfolded(pts, nrm)
        self.tip = self.at(pts[-1])
        left = SplineMirror(scene, [self.at(p) for p in pts], [(n[1], n[0]) for n in nrm], name="left",
                            role=Role.WALL)
        px = self.position[0]
        right = SplineMirror(scene, [(2 * px - x, y) for x, y in (self.at(p) for p in pts)],
                             [(-n[1], n[0]) for n in nrm], name="right", role=Role.WALL)
        self._arm = pts
        self.secondary_aperture = ((2 * px - self.tip[0], self.tip[1]), self.tip)
        self._finish(left, right, name)

    # -- the flat receiver (Example 6.3) --
    def _flat(self, P1: XY, P2: XY, v1: XY, v2: XY, aT: float):
        th, f = self.theta, self.focal_length
        width = self._chord * math.sin(th)
        R2 = _isl(P1, _rot(-th, (-P1[0], -P1[1])), (0.0, -0.5 * width), (1.0, 0.0))
        R1 = (R2[0], -R2[1])
        W2 = (P2[0] + 0.2 * v1[0], P2[1] + 0.2 * v1[1])
        W1 = _isl(W2, v2, P1, v1)
        S = math.dist(W1, P1) + math.dist(P1, R2) + math.dist(R2, R1)
        self.path_length = S * f
        self.receiver_size = width * f
        self.receiver = (self.at(R2), self.at(R1))
        self._edge = lambda a: _coptpt(_P(a), _edge_ray(a, th), R1,
                                       S - math.dist(_isl(W2, v2, _P(a), v1), _P(a)))
        pts, nrm = [], []
        for k in range(ARM_POINTS):
            a = -self.phi + (aT + self.phi) * k / (ARM_POINTS - 1)
            q = R2 if k == 0 else self._edge(a)
            d_in = _edge_ray(a, th)
            d_out = _unit(R1[0] - q[0], R1[1] - q[1])
            pts.append(q)
            nrm.append(_unit(d_out[0] - d_in[0], d_out[1] - d_in[1]))
        return pts, nrm

    # -- the tube (Example 6.4) --
    def _tube(self, P1: XY, v1: XY, v2: XY, aT: float):
        th, phi, f = self.theta, self.phi, self.focal_length
        R = self._chord * math.sin(th) / (2.0 * math.pi)       # eq. 6.118's number (its printed 2 is not in it)
        sg = phi + th
        v = (math.cos(-sg), math.sin(-sg))
        X = _isl(P1, v, (0.0, 0.0), (1.0, 0.0))
        A = (X[0] + R / math.sin(sg), 0.0)

        def inv(g: float) -> XY:
            return (R * math.cos(g) + R * g * math.sin(g) + A[0], R * math.sin(g) - R * g * math.cos(g) + A[1])

        g_end = -0.5 * math.pi - sg
        I = inv(g_end)
        t = (-math.sin(sg), -math.cos(sg))
        T = (A[0] + R * t[0], A[1] + R * t[1])
        e2 = (0.0, 1.0)
        W1 = (P1[0] + 0.1 * v1[0], P1[1] + 0.1 * v1[1])
        delta_T = _ang(t, e2)
        S = math.dist(W1, P1) + math.dist(P1, I) + math.dist(I, T) + R * delta_T
        self.path_length = S * f
        self.receiver_size = 2.0 * math.pi * R * f
        self.receiver = (self.at(A), R * f)
        self.involute_ends = (self.at(I), self.at((I[0], -I[1])))

        def tangent(q: XY) -> XY:
            b = math.acos(min(1.0, R / math.dist(A, q)))
            tq = _rot(-b, _unit(q[0] - A[0], q[1] - A[1]))
            return A[0] + R * tq[0], A[1] + R * tq[1]

        def point(a: float) -> Tuple[XY, XY, XY]:
            p = _P(a)
            W = _isl(W1, v2, p, v1)
            u = _edge_ray(a, th)

            def g(x: float) -> float:
                q = (p[0] + x * u[0], p[1] + x * u[1])
                T4 = tangent(q)
                w = (T4[0] - A[0], T4[1] - A[1])      # δ4 = ang(T4 - A, e2), unwrapped from T's: the turn from t
                turn = math.atan2(t[0] * w[1] - t[1] * w[0], t[0] * w[0] + t[1] * w[1])
                return math.dist(W, p) + x + math.dist(q, T4) + R * (delta_T + turn) - S

            hi = math.dist(p, A) + 4.0 * R                 # past the tube: the first rise through zero is the point
            grid = [hi * k / 400 for k in range(401)]
            vals = [g(x) for x in grid]
            k = next(i for i in range(400) if vals[i] < 0.0 <= vals[i + 1])
            x = _bisect(g, grid[k], grid[k + 1])
            q = (p[0] + x * u[0], p[1] + x * u[1])
            return q, u, tangent(q)

        self._edge = lambda a: point(a)[0]
        pts, nrm = [], []
        for k in range(ARM_POINTS):
            g = g_end * k / (ARM_POINTS - 1)
            pts.append(inv(g))
            nrm.append((-math.sin(g), math.cos(g)) if g != 0.0 else (0.0, 1.0))
        q0, u0, T0 = point(-phi)
        n0 = _unit(_unit(T0[0] - q0[0], T0[1] - q0[1])[0] - u0[0], _unit(T0[0] - q0[0], T0[1] - q0[1])[1] - u0[1])
        if nrm[-1][0] * n0[0] + nrm[-1][1] * n0[1] < 0:
            nrm = [(-a, -b) for a, b in nrm]
        for k in range(1, ARM_POINTS):
            a = -phi + (aT + phi) * k / (ARM_POINTS - 1)
            q, u, T4 = point(a)
            d_out = _unit(T4[0] - q[0], T4[1] - q[1])
            pts.append(q)
            nrm.append(_unit(d_out[0] - u[0], d_out[1] - u[1]))
        return pts, nrm

    def captured_share(self, samples: int = 4001) -> float:
        """L_R, the share of the light within ±θ on the primary that reaches the receiver: one less the
        secondary's shade, less the light that passes outside each arm's tip (eqs. 6.109-6.112)."""
        th, phi = self.theta, self.phi
        q = self._arm[-1]
        aT = math.radians(self.truncation_deg)
        n = samples if samples % 2 else samples + 1
        h = (phi - aT) / (n - 1)
        total = 0.0
        for k in range(n):
            a = aT + k * h
            p = _P(a)
            vr = _edge_ray(a, th)
            v4 = _unit(q[0] - p[0], q[1] - p[1])
            dp = _dP(a)
            val = (vr[0] - v4[0]) * dp[0] + (vr[1] - v4[1]) * dp[1]
            total += val * (1 if k in (0, n - 1) else (4 if k % 2 else 2))
        U_L = total * h / 3.0
        return 1.0 - self.shading - 2.0 * U_L / (2.0 * self._chord * math.sin(th))

    @staticmethod
    def half_angle_for(aperture_width: float, receiver_size: float) -> float:
        """The acceptance θ (degrees) at which a flat receiver's width, or a tube's perimeter, is
        ``receiver_size``: sin θ = receiver_size / [P1P2]."""
        return math.degrees(math.asin(receiver_size / aperture_width))


__all__ = ["CECSecondary", "TERC", "TrumpetSecondary"]
