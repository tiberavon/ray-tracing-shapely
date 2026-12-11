"""
Python-specific module: the stepped flow-line concentrator -- small CPCs over one tilted parabola (Chaves Ex. 7.1)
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
PYTHON-SPECIFIC MODULE: the stepped flow-line concentrator
===============================================================================
Chaves, Introduction to Nonimaging Optics, Sec. 7.2 and Example 7.1. Inside a
CPC for a tilted receiver the flow lines are parabolas with one focus; a
stepped line along them (its risers on flow lines, its treads across them)
divides the receiver's light into small "sources", each emitting within ±α
of the tilt, α = arcsin(√sin θ) (eq. 7.5). Turned round, as a concentrator:

- the **lower optic**, one parabola AC with its focus at B and its axis at
  π − 2α (eq. 7.6), takes the light crossing AB within ±α of that axis onto
  the receiver BC, of width [AB] sin θ, tilted;
- AB is divided into ``cells``; over each cell A_iB_i an **upper optic**: a
  parabola A_iE_i with a horizontal axis and its focus at F_i (eq. 7.8), a
  flat mirror F_iB_i, and a CPC of acceptance θ on the exit E_iF_i (eqs. 7.9,
  7.10), F_i where the line from B_i at −α meets the line from A_i at −2α
  (eq. 7.7).

Light within ±θ through the CPCs' apertures reaches BC, none from outside
it: the concentration 1 / sin θ of a CPC, in a height that shrinks with the
number of cells (the lower optic is as deep as the CPC for one cell, the
upper optics scale down). The element is its mirrors: the lower parabola,
then for each cell its parabola, flat and CPC arms. ``position`` is A, the
dividing line's left end; the light comes from above (+y).
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ...core.scene_objs.mirror.mirror import Mirror
from ..mirrors.conic import ConicMirror
from ..roles import Role
from .base import FlowLineMirrors, position_of, positive
from .cpc import CPC

XY = Tuple[float, float]


def _isl(p: XY, u: XY, q: XY, v: XY) -> XY:
    """Where the line through p along u meets the line through q along v."""
    den = u[0] * v[1] - u[1] * v[0]
    t = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / den
    return p[0] + t * u[0], p[1] + t * u[1]


def _par(scene: Any, beta: float, F: XY, P: XY, Q: XY, name: str) -> Tuple[ConicMirror, float]:
    """The book's par(β, F, P) as an exact `ConicMirror` from P to Q: the parabola whose axis points along β, its
    focus F, through P (Chaves ch. 21); and its d (= 2 × the focal length)."""
    u = (math.cos(beta), math.sin(beta))
    t = (-u[1], u[0])
    w = (P[0] - F[0], P[1] - F[1])
    d = math.hypot(*w) - (w[0] * u[0] + w[1] * u[1])
    V = (F[0] - 0.5 * d * u[0], F[1] - 0.5 * d * u[1])

    def s(X: XY) -> float:
        return (X[0] - V[0]) * t[0] + (X[1] - V[1]) * t[1]

    a, b = sorted((s(P), s(Q)))
    return ConicMirror(scene, V, u, d, -1.0, extent=(a, b), name=name, role=Role.WALL), d


class SteppedFlowLine(FlowLineMirrors):
    """A stepped flow-line concentrator (Example 7.1): ``cells`` small CPCs over one tilted parabola.

    Args:
        scene: The scene its mirrors go into.
        receiver_width: [BC], the tilted receiver; the aperture is ``receiver_width`` / sin θ wide.
        half_angle_deg: θ, the acceptance, in (0, 90).
        cells: How many upper optics divide AB (the book's figure 7.24 has 10).
        position: A, the left end of the line AB between the upper and the lower optics.
        name: The element's name; its mirrors are ``lower``, then ``cell<i>_parabola``, ``_flat``, ``_left``
            and ``_right``.

    Attributes:
        alpha_deg: α = arcsin(√sin θ) (eq. 7.5).
        cell_width: [A_iB_i], [AB] / ``cells``.
        receiver: (B, C), tilted; the light reaches it travelling to its right.
        aperture: (G_0, H_last), the CPCs' apertures' outer ends, at ``top``.
        top: The apertures' height; ``height`` from C up to it.
        cells_points: Each cell's A, B, E, F (``{"A": ..., ...}``).
        cpcs: Each cell's CPC.

    Raises:
        ValueError: A receiver that is not positive, θ outside (0, 90), fewer than one cell.
    """

    type = 'SteppedFlowLine'

    def __init__(self, scene: Any, receiver_width: float, half_angle_deg: float, cells: int = 10,
                 position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        w = positive(receiver_width, "receiver_width")
        theta = float(half_angle_deg)
        if not (math.isfinite(theta) and 0.0 < theta < 90.0):
            raise ValueError(f"half_angle_deg must be in (0, 90), got {half_angle_deg!r}")
        n = int(cells)
        if n != cells or n < 1:
            raise ValueError(f"cells must be a whole number of at least 1, got {cells!r}")
        th = math.radians(theta)
        al = math.asin(math.sqrt(math.sin(th)))
        self.receiver_width, self.half_angle_deg, self.cells = w, theta, n
        self.alpha_deg = math.degrees(al)
        self.position = position_of(position)
        ax, ay = self.position
        L = w / (n * math.sin(th))
        self.cell_width = L
        A, B = (ax, ay), (ax + n * L, ay)
        beta = math.pi - 2.0 * al
        u = (math.cos(beta), math.sin(beta))
        d = math.hypot(A[0] - B[0], A[1] - B[1]) - ((A[0] - B[0]) * u[0] + (A[1] - B[1]) * u[1])
        C = (B[0] - 0.5 * d * u[0], B[1] - 0.5 * d * u[1])
        lower, _ = _par(scene, beta, B, A, C, "lower")
        self.receiver: Tuple[XY, XY] = (B, C)
        mirrors: List[Any] = [lower]
        self.cells_points: List[Dict[str, XY]] = []
        self.cpcs: List[CPC] = []
        for i in range(n):
            Ai, Bi = (ax + i * L, ay), (ax + (i + 1) * L, ay)
            Fi = _isl(Bi, (math.cos(-al), math.sin(-al)), Ai, (math.cos(-2 * al), math.sin(-2 * al)))
            db = math.hypot(Ai[0] - Fi[0], Ai[1] - Fi[1]) - (Ai[0] - Fi[0])
            Ei = (Fi[0] - 0.5 * db, Fi[1])
            parabola, _ = _par(scene, 0.0, Fi, Ai, Ei, f"cell{i}_parabola")
            flat = Mirror(scene, {"p1": {"x": Fi[0], "y": Fi[1]}, "p2": {"x": Bi[0], "y": Bi[1]}})
            cpc = CPC(scene, Fi[0] - Ei[0], theta, position=(0.5 * (Ei[0] + Fi[0]), Fi[1]))
            for m in [parabola, flat] + list(cpc.mirrors):    # parts of this element, kept in its mirrors
                m._built_inside = self
            mirrors += [parabola, flat] + list(cpc.mirrors)
            self.cpcs.append(cpc)
            self.cells_points.append({"A": Ai, "B": Bi, "E": Ei, "F": Fi})
        self.mirrors = mirrors
        self.aperture: Tuple[XY, XY] = (self.cpcs[0].aperture[0], self.cpcs[-1].aperture[1])
        self.top = self.aperture[0][1]
        self.height = self.top - C[1]
        self.name = name

    def places(self) -> Dict[str, Any]:
        """Its ``opening`` and its tilted ``receiver``, which the light reaches from its left
        (`optical_elements.places`)."""
        from ..places import Place, opening_and_receiver  # noqa: PLC0415
        (bx, by), (cx, cy) = self.receiver
        w = self.receiver_width
        side = 1.0 if by > cy else -1.0
        return {"opening": opening_and_receiver(self.aperture, (bx, by), w)["opening"],
                "receiver": Place(((bx + cx) / 2, (by + cy) / 2), (side * (by - cy) / w, side * (cx - bx) / w), w)}

    @property
    def name(self) -> Optional[str]:
        return self._name

    @name.setter
    def name(self, value: Optional[str]) -> None:
        """The element's name; its mirrors are ``<name>_lower``, ``<name>_cell<i>_parabola`` and so on."""
        self._name = value
        parts = ["lower"] + [f"cell{i}_{p}" for i in range(len(getattr(self, "cpcs", ())))
                             for p in ("parabola", "flat", "left", "right")]
        for mirror, part in zip(getattr(self, "mirrors", ()), parts):
            mirror.name = f"{value}_{part}" if value else part

    @property
    def aperture_width(self) -> float:
        return self.aperture[1][0] - self.aperture[0][0]

    @property
    def concentration(self) -> float:
        """The aperture over the receiver: 1 / sin θ, a CPC's."""
        return self.aperture_width / self.receiver_width

    def teeth(self, samples: int = 41) -> List[List[XY]]:
        """The solid between neighbouring cells, each a closed outline along its mirrors: CPC i's right arm down
        from H_i to F_i, the flat F_iB_i, cell i+1's parabola up from B_i (= A_i+1) to E_i+1, CPC i+1's left
        arm up to G_i+1 (= H_i). In the section they are islands, touching nothing: a moulded comb holds them by
        its ends."""
        def pts(m: Any) -> List[XY]:
            if isinstance(m, Mirror):
                return [(m.p1["x"], m.p1["y"]), (m.p2["x"], m.p2["y"])]
            s0, s1 = m.extent
            return [m.point_at(s0 + (s1 - s0) * k / (samples - 1)) for k in range(samples)]

        out = []
        for i in range(len(self.cpcs) - 1):
            right = max(self.cpcs[i].mirrors, key=lambda m: m.point_at(sum(m.extent) / 2)[0])
            left = min(self.cpcs[i + 1].mirrors, key=lambda m: m.point_at(sum(m.extent) / 2)[0])
            chain = [pts(right), pts(self.mirrors[1 + 4 * i + 1]), pts(self.mirrors[1 + 4 * (i + 1)]), pts(left)]
            ring = list(chain[0])
            if ring[0][1] < ring[-1][1]:                   # start at the top, H_i
                ring.reverse()
            for c in chain[1:]:
                if math.dist(c[-1], ring[-1]) < math.dist(c[0], ring[-1]):
                    c = c[::-1]
                ring += c[1:]
            out.append(ring[:-1] if math.dist(ring[0], ring[-1]) < 1e-9 else ring)
        return out

    @staticmethod
    def height_for(receiver_width: float, half_angle_deg: float, cells: int) -> float:
        """The height, C to the apertures, of the design with these arguments."""
        from ...core.scene import Scene  # noqa: PLC0415
        return SteppedFlowLine(Scene(), receiver_width, half_angle_deg, cells).height

    def symmetry(self) -> Any:
        """None: the design is asymmetric (its receiver tilted to one side)."""
        return None
