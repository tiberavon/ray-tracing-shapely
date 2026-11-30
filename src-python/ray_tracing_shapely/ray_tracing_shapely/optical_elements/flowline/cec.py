"""
Python-specific module: CEC -- the compound elliptical concentrator for a source at a finite distance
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
PYTHON-SPECIFIC MODULE: CEC
===============================================================================
The compound elliptical concentrator (Chaves, Introduction to Nonimaging
Optics, Sec. 3.2, Fig. 3.1) takes onto a receiver AB the light of a source
EF at a finite distance: the rays from the source's edge E are reflected to
the receiver's edge A, those from F to B. The right arm is the ellipse with
foci E and A through B, from B up to where it meets the line from A to F
(point D); the left arm, its mirror image, the ellipse with foci F and B
through A, up to the line from B to E (point C). As E and F go to infinity
the ellipses become the CPC's parabolas.

Each arm is an exact `ConicMirror` when it lies within one half of its
ellipse (a conic mirror is a graph z(s) from its vertex up to the equator).
An arm that crosses the equator is a `SplineMirror` through exact points of
the ellipse with its exact normals, and ``exact_conic`` says which.

The receiver is centred on `position`, the source above it (+y) at
`source_distance`, both symmetric about the vertical through `position`.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, List, Optional, Sequence, Tuple

from ..mirrors.conic import ConicMirror
from ..mirrors.spline import SplineMirror
from ..roles import Role
from .base import FlowLineMirrors, position_of, positive

XY = Tuple[float, float]


def _ellipse_arm(scene: Any, f1: XY, f2: XY, foot: XY, toward: XY, label: str) -> Tuple[Any, XY, bool]:
    """The arc of the ellipse with foci f1, f2 through `foot`, from `foot` to where it meets the
    ray from f2 through `toward`; a ConicMirror if the arc is within one half, else a spline."""
    k = math.dist(foot, f1) + math.dist(foot, f2)
    ce = 0.5 * math.dist(f1, f2)
    am = 0.5 * k
    b2 = am * am - ce * ce
    u = ((f1[0] - f2[0]) / (2 * ce), (f1[1] - f2[1]) / (2 * ce))
    M = (0.5 * (f1[0] + f2[0]), 0.5 * (f1[1] + f2[1]))
    # The top: on the ray from f2 through `toward`, where the sum of the focal distances is k.
    L = math.dist(f2, toward)
    d = ((toward[0] - f2[0]) / L, (toward[1] - f2[1]) / L)
    lo, hi = 0.0, 1.0
    while math.dist((f2[0] + hi * d[0], f2[1] + hi * d[1]), f1) + hi < k:
        hi *= 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if math.dist((f2[0] + mid * d[0], f2[1] + mid * d[1]), f1) + mid < k:
            lo = mid
        else:
            hi = mid
    top = (f2[0] + lo * d[0], f2[1] + lo * d[1])
    R, K = b2 / am, -(ce / am) ** 2
    for sign in (1.0, -1.0):
        vertex = (M[0] + sign * am * u[0], M[1] + sign * am * u[1])
        axis = (-sign * u[0], -sign * u[1])
        left = (-axis[1], axis[0])

        def local(p: XY) -> Tuple[float, float]:
            dx, dy = p[0] - vertex[0], p[1] - vertex[1]
            return dx * left[0] + dy * left[1], dx * axis[0] + dy * axis[1]

        (s0, z0), (s1, z1) = local(foot), local(top)
        if z0 <= am and z1 <= am:
            mirror = ConicMirror(scene, vertex, axis, R, K, extent=(min(s0, s1), max(s0, s1)), name=label,
                                 role=Role.WALL)
            return mirror, top, True
    # Across the equator: exact points by angle about the centre, exact normals (the bisector of
    # the focal radii, outward).
    def angle(p: XY) -> float:
        return math.atan2((p[0] - M[0]) * (-u[1]) + (p[1] - M[1]) * u[0], (p[0] - M[0]) * u[0] + (p[1] - M[1]) * u[1])
    t0, t1 = angle(foot), angle(top)
    if abs(t1 - t0) > math.pi:
        t1 += -2 * math.pi if t1 > t0 else 2 * math.pi
    bm = math.sqrt(b2)
    pts, normals = [], []
    for i in range(65):
        t = t0 + (t1 - t0) * i / 64
        x, y = am * math.cos(t), bm * math.sin(t)
        pts.append((M[0] + x * u[0] - y * u[1], M[1] + x * u[1] + y * u[0]))
        nx, ny = math.cos(t) / am, math.sin(t) / bm
        normals.append((nx * u[0] - ny * u[1], nx * u[1] + ny * u[0]))
    return SplineMirror(scene, pts, normals, name=label, role=Role.WALL), top, False


class CEC(FlowLineMirrors):
    """A compound elliptical concentrator: a source EF at a finite distance, onto a receiver AB.

    Args:
        scene: The scene its mirrors go into.
        receiver_width: The receiver AB's width.
        source_width: The source EF's width.
        source_distance: How far above the receiver the source is.
        position: The receiver's centre; the source above it.
        name: The element's name; its mirrors are its parts ``left`` and ``right``.

    Raises:
        ValueError: A width or distance that is not positive, or a position
            that is not a point.
    """

    type = 'CEC'

    def __init__(self, scene: Any, receiver_width: float, source_width: float, source_distance: float,
                 position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        w = positive(receiver_width, "receiver_width")
        ws = positive(source_width, "source_width")
        H = positive(source_distance, "source_distance")
        px, py = position_of(position)
        self.receiver_width, self.source_width, self.source_distance = w, ws, H
        self.position = (px, py)
        A, B = (px - 0.5 * w, py), (px + 0.5 * w, py)
        E, F = (px - 0.5 * ws, py + H), (px + 0.5 * ws, py + H)
        self.receiver: Tuple[XY, XY] = (A, B)
        self.source: Tuple[XY, XY] = (E, F)
        right, D, exact_r = _ellipse_arm(scene, E, A, B, F, "right")
        left, C, exact_l = _ellipse_arm(scene, F, B, A, E, "left")
        self.mirrors: List[Any] = [left, right]
        self.name = name                     # names the mirrors after the element
        self.aperture: Tuple[XY, XY] = (C, D)
        self.exact_conic = exact_l and exact_r

    @property
    def concentration(self) -> float:
        """Aperture over receiver width."""
        return math.dist(*self.aperture) / self.receiver_width

    def parameter_overlays(self) -> dict:
        """What each argument did, drawn on the CEC (`optical_elements.overlays`): the source and its
        edge rays, the receiver they are sent to, the aperture."""
        from ..overlays import Overlay

        (A, B), (E, F), (C, D) = self.receiver, self.source, self.aperture
        right, left = self.mirrors[1], self.mirrors[0]
        mid_r = right.sample_points(3)[1] if isinstance(right, ConicMirror) else right.points[32]
        mid_l = left.sample_points(3)[1] if isinstance(left, ConicMirror) else left.points[32]
        out = {}
        o = Overlay("source_width: the source EF. The rays from its edge E are sent to the receiver's "
                    "edge A by the right arm, an ellipse with foci E and A; those from F to B by the left.")
        o.line([E, F], "key", label="EF").ray([E, mid_r, A]).ray([F, mid_l, B])
        out["source_width"] = o.as_dict()
        o = Overlay("source_distance: how far the source is from the receiver. As it goes to infinity "
                    "the ellipses become a CPC's parabolas.")
        o.line([((A[0] + B[0]) / 2, A[1]), ((E[0] + F[0]) / 2, E[1])], "guide", arrow=True)
        out["source_distance"] = o.as_dict()
        o = Overlay("receiver_width: the receiver AB, each arm's foot at one edge and its focus at the other.")
        o.line([A, B], "key", label="AB").line([A, F], "guide").line([B, E], "guide").line([C, D], "guide")
        out["receiver_width"] = o.as_dict()
        return out


__all__ = ["CEC"]
