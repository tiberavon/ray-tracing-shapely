"""
Python-specific module: CMEC and CMPC -- concentrators onto a tubular receiver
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
PYTHON-SPECIFIC MODULE: CMEC, CMPC
===============================================================================
Concentrators onto a circular (tubular) receiver of radius r (Chaves,
Introduction to Nonimaging Optics, Sec. 3.4-3.5, Examples 3.2 and 3.4). Each
arm is an involute of the receiver from its foot V, the bottom of the circle,
up to P, then a winding macrofocal conic (its macrofocus the receiver) from P
up to the aperture Q: it reflects the edge rays into lines tangent to the
receiver.

- `CMEC`: the edge rays come from the edges R, G of a source at a finite
  distance; the conic is a macrofocal ellipse (eqs. 3.7-3.17).
- `CMPC`: the edge rays are parallel, at ±θ; the conic is a macrofocal
  parabola (eqs. 3.25-3.31). Its aperture is the ideal 2 π r / sin θ.

At P the involute's normal and the conic's are the same (the edge ray
through P is the tangent from the source's edge to the receiver, and it
meets the involute along its normal), so each arm is one smooth curve: a
`SplineMirror` through exact points of the involute and of the conic, each
with its exact normal (the bisector of the edge ray and the tangent ray it
is reflected into). The left arm is the book's; the right arm its mirror
image about the vertical through the receiver's centre. The two arms meet
at V, under the receiver.

A truncated concentrator is cut at a fraction of its depth, measured from V
(the receiver's bottom) up to the aperture, as `CPC` and `CEC` are: it takes
all the light it lets in, and lets in less.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Callable, List, Optional, Sequence, Tuple

from ..mirrors.spline import SplineMirror
from ..roles import Role
from .base import FlowLineMirrors, position_of, positive

XY = Tuple[float, float]

#: Points of each arm's involute and of its conic.
ARM_POINTS = 65


def _ang(v1: XY, v2: XY) -> float:
    """The angle from v2 to v1, counter-clockwise, in [0, 2 pi) (the book's ``ang``)."""
    return (math.atan2(v1[1], v1[0]) - math.atan2(v2[1], v2[0])) % (2.0 * math.pi)


def _unit(x: float, y: float) -> XY:
    m = math.hypot(x, y)
    return x / m, y / m


def _involute(r: float, phi: float) -> XY:
    """The left arm's involute from V = (0, -r) (eq. 3.8), phi <= 0."""
    return r * (-phi * math.cos(phi) + math.sin(phi)), r * (-math.cos(phi) - phi * math.sin(phi))


def _involute_normal(phi: float) -> XY:
    """Its normal: along the tangent from the circle's point of contact, (cos(phi - pi), sin(phi - pi))
    (horizontal at V, where the involute leaves the circle square to it)."""
    return math.cos(phi - math.pi), math.sin(phi - math.pi)


def _macrofocal(r: float, alpha: float, rho: Callable[[float], float], phi: float) -> Tuple[XY, XY]:
    """A point of a winding macrofocal conic (eqs. 3.16, 3.30) and the direction of the ray it reflects, along
    its tangent to the receiver: the point is T + rho u, T = r (sin, -cos)(phi + alpha) on the circle and
    u = (cos, sin)(phi + alpha) tangent to it there; the reflected ray runs back along -u to T."""
    c, s = math.cos(phi + alpha), math.sin(phi + alpha)
    k = rho(phi)
    return (r * s + k * c, -r * c + k * s), (-c, -s)


def _arm(r: float, phi_p: float, conic: Callable[[float], Tuple[XY, XY, XY]], phi_lo: float, phi_hi: float,
         cut_y: Optional[float], count: int) -> Tuple[List[XY], List[XY], XY, XY]:
    """The left arm: the involute from V (phi = 0) to P (phi = phi_p < 0), then the conic from P (its parameter
    phi_hi) to the aperture (phi_lo), or to where it first reaches ``cut_y``. ``conic(phi)`` gives a point, the
    incoming edge ray's direction there and the reflected ray's. Returns the points, the normals, P and the
    arm's top."""
    pts, nrm = [], []
    for k in range(count):
        phi = phi_p * k / (count - 1)
        pts.append(_involute(r, phi))
        nrm.append(_involute_normal(phi))
    P = pts[-1]
    lo = phi_lo
    if cut_y is not None:
        if cut_y <= P[1]:
            raise ValueError(f"the truncation cuts below the involute's top (y = {P[1]:.6g}): keep more of it")
        if cut_y < conic(phi_lo)[0][1]:
            a, b = phi_lo, phi_hi            # the height falls from the aperture (phi_lo) down to P (phi_hi)
            for _ in range(200):
                mid = 0.5 * (a + b)
                if conic(mid)[0][1] > cut_y:
                    a = mid
                else:
                    b = mid
            lo = 0.5 * (a + b)
    for k in range(1, count):
        phi = phi_hi + (lo - phi_hi) * k / (count - 1)
        q, d_in, d_out = conic(phi)
        pts.append(q)
        nrm.append(_unit(d_out[0] - d_in[0], d_out[1] - d_in[1]))
    return pts, nrm, P, pts[-1]


def _mirrored(points: Sequence[XY], normals: Sequence[XY]) -> Tuple[List[XY], List[XY]]:
    return [(-x, y) for x, y in points], [(-x, y) for x, y in normals]


class _TubularConcentrator(FlowLineMirrors):
    """What the CMEC and the CMPC share: the arms built from the left one, placed, and their sizes."""

    radius: float
    receiver_diameter: float

    def _place(self, scene: Any, left: Tuple[List[XY], List[XY]], P: XY, top: XY, full_top: XY,
               px: float, py: float) -> None:
        pts, nrm = left
        rpts, rnrm = _mirrored(pts, nrm)
        shift = lambda ps: [(x + px, y + py) for x, y in ps]   # noqa: E731
        self.mirrors: List[Any] = [SplineMirror(scene, shift(pts), nrm, name="left", role=Role.WALL),
                                   SplineMirror(scene, shift(rpts), rnrm, name="right", role=Role.WALL)]
        self.position = (px, py)
        self.receiver: Tuple[XY, float] = ((px, py), self.radius)
        self.foot: XY = (px, py - self.radius)
        self.involute_ends: Tuple[XY, XY] = ((px + P[0], py + P[1]), (px - P[0], py + P[1]))
        self.aperture: Tuple[XY, XY] = ((px + top[0], py + top[1]), (px - top[0], py + top[1]))
        self.full_aperture: Tuple[XY, XY] = ((px + full_top[0], py + full_top[1]),
                                             (px - full_top[0], py + full_top[1]))
        self.full_height = full_top[1] + self.radius
        self.height = top[1] + self.radius

    @property
    def aperture_width(self) -> float:
        (C, D) = self.aperture
        return D[0] - C[0]

    @property
    def concentration(self) -> float:
        """The aperture over the receiver's perimeter (the ideal is 1 / sin θ)."""
        return self.aperture_width / (2.0 * math.pi * self.radius)

    def places(self) -> Any:
        """Its ``opening`` and its ``receiver``, the tube (`optical_elements.places`)."""
        from ..places import opening_and_receiver  # noqa: PLC0415
        return opening_and_receiver(self.aperture, self.position, 2.0 * self.radius)

    def _overlay_receiver(self, o: Any) -> Any:
        (c, r) = self.receiver
        ring = [(c[0] + r * math.cos(2 * math.pi * k / 48), c[1] + r * math.sin(2 * math.pi * k / 48))
                for k in range(49)]
        return o.line(ring, "key", label="receiver")


def _truncation(value: Any) -> float:
    t = float(value)
    if not (math.isfinite(t) and 0.0 < t <= 1.0):
        raise ValueError(f"truncation must be in (0, 1], got {value!r}")
    return t


class CMPC(_TubularConcentrator):
    """A compound macrofocal parabolic concentrator: light within ±θ onto a tubular receiver (Example 3.4).

    Args:
        scene: The scene its mirrors go into.
        receiver_diameter: The receiver's diameter, 2 r.
        half_angle_deg: The acceptance θ, in (0, 90) degrees.
        position: The receiver's centre.
        name: The element's name; its mirrors are its parts ``left`` and ``right``.
        truncation: The fraction of the full depth kept (from the receiver's bottom up), in (0, 1].

    Attributes:
        receiver: (centre, radius).
        foot: V, where the arms meet under the receiver.
        involute_ends: P on each arm, where the involute gives way to the parabola.
        aperture, full_aperture: (left, right) tops, as cut and as designed.
        height, full_height: The depth from V up to the aperture, as cut and as designed.

    Raises:
        ValueError: A diameter that is not positive, an angle outside (0, 90), a truncation outside (0, 1],
            or one that would cut into the involutes.
    """

    type = 'CMPC'

    def __init__(self, scene: Any, receiver_diameter: float, half_angle_deg: float,
                 position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None,
                 truncation: float = 1.0) -> None:
        super().__init__(scene, None)
        d = positive(receiver_diameter, "receiver_diameter")
        th_deg = float(half_angle_deg)
        if not (0.0 < th_deg < 90.0):
            raise ValueError(f"half_angle_deg must be in (0, 90), got {half_angle_deg!r}")
        t = _truncation(truncation)
        px, py = position_of(position)
        r, th = 0.5 * d, math.radians(th_deg)
        self.receiver_diameter, self.radius, self.half_angle_deg, self.truncation = d, r, th_deg, t
        alpha = 0.5 * math.pi - th
        K = r * (1.0 + 1.5 * math.pi + 2.0 * th)                                  # eq. 3.29

        def rho(phi: float) -> float:
            return (K - r * (phi - 0.5 * math.pi) - r * (1.0 - math.sin(phi))) / (1.0 - math.cos(phi))

        d_in = (-math.cos(alpha), -math.sin(alpha))                                # the edge ray at +θ, downwards

        def conic(phi: float) -> Tuple[XY, XY, XY]:
            q, d_out = _macrofocal(r, alpha, rho, phi)
            return q, d_in, d_out

        phi_p = -(0.5 * math.pi + th)
        full = _arm(r, phi_p, conic, 2.0 * th, math.pi, None, ARM_POINTS)
        cut = None if t == 1.0 else t * (full[3][1] + r) - r       # in the receiver's frame
        left_pts, left_nrm, P, top = _arm(r, phi_p, conic, 2.0 * th, math.pi, cut, ARM_POINTS)
        self._place(scene, (left_pts, left_nrm), P, top, full[3], px, py)
        self.name = name

    @property
    def ideal_aperture_width(self) -> float:
        """2 π r / sin θ: the receiver's étendue, 4 π r, over 2 sin θ."""
        return 2.0 * math.pi * self.radius / math.sin(math.radians(self.half_angle_deg))

    def parameter_overlays(self) -> dict:
        """What each argument did, drawn on the CMPC: the receiver, the edge rays and the aperture."""
        from ..overlays import Overlay

        (C, D), (P, _) = self.aperture, self.involute_ends
        th = math.radians(self.half_angle_deg)
        mid = self.mirrors[0].points[(3 * ARM_POINTS) // 2]
        out = {}
        o = Overlay("receiver_diameter: the tube the light is sent onto. Each arm is its involute from below up to "
                    "P, then a macrofocal parabola whose macrofocus is the tube.")
        self._overlay_receiver(o).line([self.foot, P], "guide")
        out["receiver_diameter"] = o.as_dict()
        o = Overlay("half_angle_deg: the acceptance ±θ. The left arm reflects the edge rays at +θ into lines "
                    "tangent to the receiver; the aperture is 2 π r / sin θ.")
        far = (mid[0] + 3 * self.radius * math.sin(th), mid[1] + 3 * self.radius * math.cos(th))
        o.ray([far, mid, self.receiver[0]]).line([C, D], "guide", label="aperture")
        out["half_angle_deg"] = o.as_dict()
        return out


class CMEC(_TubularConcentrator):
    """A compound macrofocal elliptical concentrator: a source of finite width onto a tubular receiver
    (Example 3.2).

    Args:
        scene: The scene its mirrors go into.
        receiver_diameter: The receiver's diameter, 2 r.
        source_width: The source RG's width.
        source_distance: How far above the receiver's centre the source is.
        position: The receiver's centre; the source above it.
        name: The element's name; its mirrors are its parts ``left`` and ``right``.
        truncation: The fraction of the full depth kept (from the receiver's bottom up), in (0, 1].

    Attributes:
        receiver, foot, involute_ends, aperture, full_aperture, height, full_height: as for `CMPC`.
        source: (R, G), the source's edges.
        gamma: The book's γ (eq. 3.10), the angle of the tangent from G to the receiver off the vertical.

    Raises:
        ValueError: A size or distance that is not positive, a source whose edge is inside the receiver, a
            truncation outside (0, 1], or one that would cut into the involutes.
    """

    type = 'CMEC'

    def __init__(self, scene: Any, receiver_diameter: float, source_width: float, source_distance: float,
                 position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None,
                 truncation: float = 1.0) -> None:
        super().__init__(scene, None)
        d = positive(receiver_diameter, "receiver_diameter")
        ws = positive(source_width, "source_width")
        H = positive(source_distance, "source_distance")
        t = _truncation(truncation)
        px, py = position_of(position)
        r = 0.5 * d
        self.receiver_diameter, self.radius, self.source_width, self.source_distance = d, r, ws, H
        self.truncation = t
        G, R = (0.5 * ws, H), (-0.5 * ws, H)
        f = math.hypot(*G)
        if f <= r:
            raise ValueError("the source's edge is inside the receiver")
        beta = math.acos(r / f)                                                     # eq. 3.9
        cb, sb = math.cos(beta), math.sin(beta)
        T = (r * (cb * G[0] - sb * G[1]) / f, r * (sb * G[0] + cb * G[1]) / f)
        gamma = math.atan2(1.0, 0.0) - math.atan2(G[1] - T[1], G[0] - T[0])         # eq. 3.10
        self.gamma = gamma
        phi_p = -(0.5 * math.pi + gamma)
        P = _involute(r, phi_p)
        alpha = math.atan2(G[1], G[0])                                              # eq. 3.11
        phi_P = _ang((P[0] - G[0], P[1] - G[1]), G)                                 # eq. 3.12
        t_p = math.sqrt(P[0] ** 2 + P[1] ** 2 - r * r)                              # eq. 3.13
        K = t_p + r * phi_P + math.sqrt(f * f + r * r + t_p * t_p
                                        - 2 * f * (t_p * math.cos(phi_P) + r * math.sin(phi_P)))  # eq. 3.15
        self.K = K

        def rho(phi: float) -> float:                                               # eq. 3.16
            return ((K - r * phi) ** 2 + 2 * f * r * math.sin(phi) - f * f - r * r) / \
                (2 * (K - r * phi - f * math.cos(phi)))

        def conic(phi: float) -> Tuple[XY, XY, XY]:
            q, d_out = _macrofocal(r, alpha, rho, phi)
            return q, _unit(q[0] - G[0], q[1] - G[1]), d_out

        S = (-P[0], P[1])
        phi_1 = _ang((R[0] - S[0], R[1] - S[1]), G)                                 # eq. 3.17
        self.phi_range = (phi_1, phi_P)
        full = _arm(r, phi_p, conic, phi_1, phi_P, None, ARM_POINTS)
        cut = None if t == 1.0 else t * (full[3][1] + r) - r
        left_pts, left_nrm, P_, top = _arm(r, phi_p, conic, phi_1, phi_P, cut, ARM_POINTS)
        self._place(scene, (left_pts, left_nrm), P_, top, full[3], px, py)
        self.source: Tuple[XY, XY] = ((px + R[0], py + R[1]), (px + G[0], py + G[1]))
        self.name = name

    def parameter_overlays(self) -> dict:
        """What each argument did, drawn on the CMEC: the source, its edge rays, the receiver, the aperture."""
        from ..overlays import Overlay

        (C, D), (R, G), (P, _) = self.aperture, self.source, self.involute_ends
        mid = self.mirrors[0].points[(3 * ARM_POINTS) // 2]
        out = {}
        o = Overlay("source_width: the source RG. The left arm reflects the rays from its edge G into lines tangent "
                    "to the receiver; the right arm those from R.")
        o.line([R, G], "key", label="RG").ray([G, mid, self.receiver[0]])
        out["source_width"] = o.as_dict()
        o = Overlay("source_distance: how far the source is above the receiver. As it goes to infinity the CMEC "
                    "becomes a CMPC.")
        o.line([self.receiver[0], ((R[0] + G[0]) / 2, R[1])], "guide", arrow=True)
        out["source_distance"] = o.as_dict()
        o = Overlay("receiver_diameter: the tube. Each arm is its involute from below up to P, where the tangent "
                    "from G meets it, then a macrofocal ellipse.")
        self._overlay_receiver(o).line([G, P], "guide").line([C, D], "guide", label="aperture")
        out["receiver_diameter"] = o.as_dict()
        return out


__all__ = ["CMEC", "CMPC"]
