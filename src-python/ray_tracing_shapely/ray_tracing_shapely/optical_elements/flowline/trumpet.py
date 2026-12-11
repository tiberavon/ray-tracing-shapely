"""
Python-specific module: trumpet -- two hyperbolic mirrors on the flow lines of a flat Lambertian source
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
PYTHON-SPECIFIC MODULE: trumpet
===============================================================================
The flow lines of a flat Lambertian source AB are hyperbolas with foci A and
B (Chaves, Introduction to Nonimaging Optics, Fig. 4.36). Two of them, from
the points Q1 and Q2 of AB up to P1 and P2, made mirrors, leave the field as
it is: light emitted from P1P2 toward AB bounces between them and ends on
Q1Q2, where it becomes fully Lambertian (Sec. 4.10, Figs. 4.39-4.40). That
is the trumpet concentrator. Each mirror is the hyperbola branch through its
end of the receiver, |P - A| - |P - B| = +-2q (q the receiver's half-width),
an exact `ConicMirror`; the trumpet is cut at a height, P1P2 its entrance.

The source AB is virtual (the light appears to come from it, or to head for
it) and wider than the receiver. It is centred on `position`, the receiver
on it, the entrance above (+y). `design_field` gives AB.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..mirrors.conic import ConicMirror
from ..roles import Role
from .base import FlowLineMirrors, position_of, positive

XY = Tuple[float, float]


class Trumpet(FlowLineMirrors):
    """A trumpet concentrator: two hyperbolic mirrors with foci at the edges of a flat Lambertian source.

    Args:
        scene: The scene its mirrors go into.
        source_width: The width 2c of the virtual source AB, the hyperbolas' foci at its edges.
        receiver_width: The width 2q of the receiver Q1Q2, on AB, narrower than it.
        height: How far above AB the mirrors reach: the entrance P1P2.
        position: The centre of AB and of the receiver.
        name: The element's name; its mirrors are its parts ``left`` and ``right``.

    Raises:
        ValueError: A width or height that is not positive, a receiver not
            narrower than the source, or a position that is not a point.
    """

    type = 'Trumpet'

    def __init__(self, scene: Any, source_width: float, receiver_width: float, height: float,
                 position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        two_c = positive(source_width, "source_width")
        two_q = positive(receiver_width, "receiver_width")
        H = positive(height, "height")
        if two_q >= two_c:
            raise ValueError(f"the receiver ({two_q}) must be narrower than the source ({two_c}): the "
                             "hyperbolas' vertices lie between their foci")
        px, py = position_of(position)
        self.source_width, self.receiver_width, self.height = two_c, two_q, H
        self.position = (px, py)
        c, q = 0.5 * two_c, 0.5 * two_q
        b2 = c * c - q * q
        self.source: Tuple[XY, XY] = ((px - c, py), (px + c, py))
        self.receiver: Tuple[XY, XY] = ((px - q, py), (px + q, py))
        radius, conic = b2 / q, -(c / q) ** 2
        right = ConicMirror(scene, (px + q, py), (1.0, 0.0), radius, conic, extent=(0.0, H),
                            name="right", role=Role.WALL)
        left = ConicMirror(scene, (px - q, py), (-1.0, 0.0), radius, conic, extent=(-H, 0.0),
                           name="left", role=Role.WALL)
        self.mirrors: List[ConicMirror] = [left, right]
        self.name = name                     # names the mirrors after the element
        x_top = q * math.sqrt(1.0 + H * H / b2)
        self.entrance: Tuple[XY, XY] = ((px - x_top, py + H), (px + x_top, py + H))

    def places(self) -> Dict[str, Any]:
        """Its ``opening``, its ``receiver``, and the ``target`` in the receiver's plane: the light it takes heads
        for the target (`optical_elements.places`)."""
        from ..places import Place, opening_and_receiver  # noqa: PLC0415
        return {**opening_and_receiver(self.entrance, self.position, self.receiver_width),
                "target": Place(self.position, (0.0, -1.0), self.source_width)}

    @property
    def concentration(self) -> float:
        """Entrance over receiver width."""
        return (self.entrance[1][0] - self.entrance[0][0]) / self.receiver_width

    def design_field(self) -> Dict[str, Any]:
        """The flat Lambertian source AB, emitting toward the entrance."""
        A, B = self.source
        return {"segments": [[list(A), list(B)]], "n": 1.0, "labels": ["AB"]}

    def parameter_overlays(self) -> dict:
        """What each argument did, drawn on the trumpet (`optical_elements.overlays`): the virtual
        source and the hyperbolas' foci, the receiver at their vertices, the entrance."""
        from ..overlays import Overlay

        (A, B), (Q1, Q2), (P1, P2) = self.source, self.receiver, self.entrance
        out = {}
        o = Overlay("source_width: the virtual Lambertian source AB. Its flow lines are hyperbolas with "
                    "foci A and B; the mirrors are two of them.")
        o.line([A, B], "key", label="AB").point(A, "A").point(B, "B")
        out["source_width"] = o.as_dict()
        o = Overlay("receiver_width: the receiver Q1Q2 on AB, at the hyperbolas' vertices, where the "
                    "light arrives fully Lambertian.")
        o.line([Q1, Q2], "key", label="Q1Q2").point(Q1, "Q1").point(Q2, "Q2")
        out["receiver_width"] = o.as_dict()
        o = Overlay("height: the entrance P1P2, where the mirrors end. Light entering it toward AB "
                    "reaches the receiver.")
        o.line([P1, P2], "key", label="P1P2").ray([P1, B]).ray([P2, A])
        out["height"] = o.as_dict()
        return out


__all__ = ["Trumpet"]
