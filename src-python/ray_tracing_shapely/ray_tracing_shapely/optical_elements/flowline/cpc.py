"""
Python-specific module: CPC -- the compound parabolic concentrator, two parabolic mirrors on two flow lines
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
PYTHON-SPECIFIC MODULE: CPC
===============================================================================
The 2D compound parabolic concentrator (Chaves, Introduction to Nonimaging
Optics, Ch. 2): a receiver AB of width 2a and two parabolic arms that take
every ray entering the aperture within +-theta of the axis onto the
receiver, and none outside. The right arm is the parabola with focus A whose
axis is tilted by theta, through B; the left arm is its mirror image (focus
B). The full CPC's aperture is 2a / sin(theta) wide (eq. 2.3, 2.11: the ideal
concentration 1/sin(theta)) and (a + a') cot(theta) tall (eq. 2.4, a' the
aperture's half-width); its arms are vertical at the aperture.

As flow lines (Chaves Figs. 5.20-5.21): the arms are flow lines of a
Lambertian source made of the receiver AB and two half-lines leaving A and
B downward, outward at theta to the axis. Inside the CPC, near an arm, the
light seen is bounded by one receiver edge and the direction at infinity
along the opposite half-line: the flow lines there are parabolas with focus
at that edge, tilted by theta. The arm ends where the other half-line comes
into view, which is the aperture. `design_field` gives that source.

The arms are exact `ConicMirror`s (conic -1), each focus at the opposite
receiver edge. `truncation` keeps that fraction of the full height: a
shorter CPC, with a smaller aperture, that no longer takes every ray within
+-theta. The CPC sits with its receiver centred on `position`, the aperture
above it (+y).
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..mirrors.conic import ConicMirror
from ..roles import Role
from .base import FlowLineMirrors, position_of, positive

XY = Tuple[float, float]


def _parabola(focus: XY, w: XY, p: float) -> Tuple[XY, XY, float]:
    """The parabola |P - F| + (P - F) . w = p: its vertex, its axis (vertex toward focus), its
    vertex radius. Rays travelling along +w meet at F."""
    vertex = (focus[0] + 0.5 * p * w[0], focus[1] + 0.5 * p * w[1])
    return vertex, (-w[0], -w[1]), p


def _local(p: XY, vertex: XY, axis: XY) -> Tuple[float, float]:
    left = (-axis[1], axis[0])
    dx, dy = p[0] - vertex[0], p[1] - vertex[1]
    return dx * left[0] + dy * left[1], dx * axis[0] + dy * axis[1]


def _scene(s: float, vertex: XY, axis: XY, R: float) -> XY:
    left = (-axis[1], axis[0])
    z = s * s / (2.0 * R)
    return (vertex[0] + s * left[0] + z * axis[0], vertex[1] + s * left[1] + z * axis[1])


class CPC(FlowLineMirrors):
    """A 2D CPC: two parabolic mirrors over a receiver, for an acceptance half-angle.

    Args:
        scene: The scene its mirrors go into.
        receiver_width: The receiver's width 2a, scene units.
        half_angle_deg: The acceptance half-angle theta, degrees, in (0, 90).
        truncation: The fraction of the full height kept, in (0, 1]; 1 is the full CPC.
        position: The receiver's centre; the aperture is above it.
        name: The element's name; its mirrors are its parts ``left`` and ``right``.

    Raises:
        ValueError: A width that is not positive, an angle outside (0, 90), a
            truncation outside (0, 1], or a position that is not a point.
    """

    type = 'CPC'

    def __init__(self, scene: Any, receiver_width: float, half_angle_deg: float, truncation: float = 1.0,
                 position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        w = positive(receiver_width, "receiver_width")
        theta = float(half_angle_deg)
        if not (math.isfinite(theta) and 0.0 < theta < 90.0):
            raise ValueError(f"half_angle_deg must be in (0, 90), got {half_angle_deg!r}")
        t = float(truncation)
        if not (math.isfinite(t) and 0.0 < t <= 1.0):
            raise ValueError(f"truncation must be in (0, 1], got {truncation!r}")
        px, py = position_of(position)
        self.receiver_width, self.half_angle_deg, self.truncation = w, theta, t
        self.position = (px, py)
        th = math.radians(theta)
        a = 0.5 * w
        a_full = a / math.sin(th)
        self.full_height = (a + a_full) / math.tan(th)
        self.height = t * self.full_height
        A, B = (px - a, py), (px + a, py)
        self.receiver: Tuple[XY, XY] = (A, B)
        p = 2.0 * a * (1.0 + math.sin(th))

        def arm(focus: XY, w_dir: XY, foot: XY, top: XY, label: str) -> Tuple[ConicMirror, XY]:
            vertex, axis, R = _parabola(focus, w_dir, p)
            s_foot, s_top = _local(foot, vertex, axis)[0], _local(top, vertex, axis)[0]
            y_cut = py + self.height
            lo, hi = s_foot, s_top               # the height rises from the foot to the top
            for _ in range(100):
                mid = 0.5 * (lo + hi)
                if _scene(mid, vertex, axis, R)[1] < y_cut:
                    lo = mid
                else:
                    hi = mid
            s_cut = s_top if t == 1.0 else 0.5 * (lo + hi)
            mirror = ConicMirror(scene, vertex, axis, R, -1.0, extent=tuple(sorted((s_foot, s_cut))),
                                 name=label, role=Role.WALL)
            return mirror, _scene(s_cut, vertex, axis, R)

        right, right_top = arm(A, (math.sin(th), -math.cos(th)), B, (px + a_full, py + self.full_height), "right")
        left, left_top = arm(B, (-math.sin(th), -math.cos(th)), A, (px - a_full, py + self.full_height), "left")
        self.mirrors: List[ConicMirror] = [left, right]
        self.name = name                     # names the mirrors after the element
        self.aperture: Tuple[XY, XY] = (left_top, right_top)

    @property
    def aperture_width(self) -> float:
        return self.aperture[1][0] - self.aperture[0][0]

    @property
    def concentration(self) -> float:
        """Aperture over receiver: 1/sin(theta) for the full CPC, less when truncated."""
        return self.aperture_width / self.receiver_width

    @property
    def ideal_concentration(self) -> float:
        return 1.0 / math.sin(math.radians(self.half_angle_deg))

    def places(self) -> Dict[str, Any]:
        """Its ``opening`` and its ``receiver`` (`optical_elements.places`)."""
        from ..places import opening_and_receiver  # noqa: PLC0415
        return opening_and_receiver(self.aperture, self.position, self.receiver_width)

    def design_field(self) -> Dict[str, Any]:
        """The receiver and the two half-lines leaving its edges, outward at theta (Chaves Fig. 5.21)."""
        th = math.radians(self.half_angle_deg)
        (A, B) = self.receiver
        return {"segments": [[{"toward": [-math.sin(th), -math.cos(th)]}, list(A)], [list(A), list(B)],
                             [list(B), {"toward": [math.sin(th), -math.cos(th)]}]],
                "n": 1.0, "labels": ["F2A", "AB", "BF3"]}

    def parameter_overlays(self) -> dict:
        """What each argument did, drawn on the CPC (`optical_elements.overlays`): the receiver and
        the foci, the tilted axes and the acceptance cone, the cut of a truncated CPC."""
        from ..overlays import Overlay, extent, size_of

        th = math.radians(self.half_angle_deg)
        (A, B), (D, C) = self.receiver, self.aperture
        box = extent([A, B, C, D], grow=0.15)
        L = size_of(box)
        out = {}
        o = Overlay("receiver_width: the receiver AB. Each arm is a parabola whose focus is the "
                    "receiver's opposite edge: the right arm's is A, the left arm's B.")
        o.line([A, B], "key", label="AB").point(A, "A").point(B, "B")
        o.line([A, C], "guide").line([B, D], "guide")
        out["receiver_width"] = o.as_dict()
        o = Overlay(f"half_angle_deg: rays entering within +-{self.half_angle_deg:g} degrees of the axis reach "
                    "the receiver. Each arm's parabola has its axis tilted by that angle, and the "
                    "extreme rays entering at the aperture's edges go to the receiver's far edge.")
        for top, sign in ((C, -1.0), (D, 1.0)):
            d = (sign * math.sin(th), -math.cos(th))
            o.ray([(top[0] - 2 * L * d[0], top[1] - 2 * L * d[1]), top])
        o.ray([D, B]).ray([C, A])
        o.point(A, "A").point(B, "B")
        out["half_angle_deg"] = o.as_dict()
        o = Overlay(f"truncation: {self.truncation:g} of the full height ({self.full_height:.4g}) is kept. "
                    f"The concentration is {self.concentration:.4g} against the ideal {self.ideal_concentration:.4g}; "
                    "a truncated CPC no longer takes every ray within the acceptance angle.")
        o.line([D, C], "key", label="aperture")
        if self.truncation < 1.0:                 # the part cut away: each parabola on to the full top
            a_full = 0.5 * self.receiver_width / math.sin(th)
            top_y = self.position[1] + self.full_height
            tops = ((self.position[0] - a_full, top_y), (self.position[0] + a_full, top_y))
            for mirror, cut, top in zip(self.mirrors, (D, C), tops):
                s0, s1 = mirror.to_local(cut)[0], mirror.to_local(top)[0]
                o.line([mirror.point_at(s0 + (s1 - s0) * k / 24) for k in range(25)], "faint")
            o.line(list(tops), "guide")
        out["truncation"] = o.as_dict()
        return out


__all__ = ["CPC"]
