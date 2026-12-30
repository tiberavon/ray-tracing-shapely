"""
Python-specific module: matrices -- a first-order layout as a chain of 2 x 2 matrices, one for each gap and each power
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
A layout's matrices (the ABCD form of the y-nu trace)
===============================================================================
A paraxial ray is two numbers, its height y and n u, and every gap and every
power changes them linearly:

    gap t in index n:   [1  t/n]       power phi:   [ 1    0]
                        [0    1]                    [-phi  1]

so a layout is a product of 2 x 2 matrices, each of determinant 1 (the
Lagrange invariant in another form). The variables are (y, n u), the
layout's own and `gaussian_beam.abcd_matrix`'s, so a surface and a thin lens
have the same matrix and every product is unimodular.

- `MatrixStep`, `layout_steps(layout)`: one step per gap and power, from the
  object plane (or the first surface, the object at infinity) to the image
  plane; `system_matrix(steps)` their product, each new step from the left;
  `trace_steps(steps, y, nu)` a ray through them, plane by plane.
- `read_matrix(M)`: what [A B; C D] says between its two planes: B = 0
  object and image (magnification A, D = 1/A), C = 0 afocal, A = 0 the end
  plane the back focal plane, D = 0 the start plane the front focal plane;
  and where the start plane's image lies (`zoom.conjugates`); and the six
  cardinal points (`cardinal`), from the start and the end plane.
- `layout_pupils(layout, stop_semi)`: the entrance and exit pupils, where
  the chief ray crosses the axis in object and image space, and their radii
  from the marginal ray; at infinity, the system telecentric on that side.
- `pupil_layout(layout, side)`: the stop as an object, seen through the
  surfaces on one side of it, as a layout of its own whose last space ends
  at the pupil (the entrance side walked backwards); None where no surface
  is on that side (the pupil is the stop).

Why the matrices beside a ray drawing: the drawing shows the shape of the
light, but a page cuts it short. In Shannon's projector (Fig. 2.18) the
marginal ray leaves lens 3 at 5.43 mm, 0.41 degrees down, and seems never to
return; the last gap's matrix says y' = y + t u = 5.43 - 759.09 x 0.00715 = 0,
on the screen. A power changes the angle and keeps the height, a gap does the
opposite, so each step says what it is responsible for; and the product's
B = 0 says it for every ray at once: the screen height does not depend on the
angle a ray leaves the slide at.

Paraxial and centred: no aberrations, no mirrors. Lengths in any one unit.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .cardinal import CardinalError, CardinalPoints, cardinal_points_of_matrix
from .layout import Layout, LayoutRay, layout_chief, layout_marginal
from .zoom import conjugates

__all__ = ["MatrixError", "MatrixReading", "MatrixStep", "Pupils", "layout_pupils", "layout_steps", "pupil_layout",
           "read_matrix", "system_matrix", "trace_steps"]

Matrix = Tuple[Tuple[float, float], Tuple[float, float]]


class MatrixError(ValueError):
    """A layout the matrices cannot be built or read for, with the reason."""


@dataclass(frozen=True)
class MatrixStep:
    """One step of a layout: a gap or a power, and its matrix on (y, n u).

    Attributes:
        kind: "gap" or "power".
        name: "gap 1", "surface 1", ... in the order of the light.
        value: The gap's length t, or the power phi.
        index: The gap's index; for a power, the index after it.
        matrix: ((A, B), (C, D)).
    """

    kind: str
    name: str
    value: float
    index: float
    matrix: Matrix

    @property
    def array(self) -> np.ndarray:
        """The matrix as a 2 x 2 array."""
        return np.array(self.matrix, dtype=float)

    def to_dict(self) -> Dict[str, Any]:
        """Its JSON form: a gap's distance and index, or a power."""
        out: Dict[str, Any] = {"kind": self.kind, "name": self.name}
        if self.kind == "gap":
            out.update(distance=self.value, index=self.index)
        else:
            out.update(power=self.value, index_after=self.index)
        out["matrix"] = [list(row) for row in self.matrix]
        return out


def _gap(name: str, t: float, n: float) -> MatrixStep:
    if not math.isfinite(t):
        raise MatrixError(f"{name} is not finite ({t}): a matrix needs a finite gap")
    return MatrixStep("gap", name, float(t), float(n), ((1.0, float(t) / float(n)), (0.0, 1.0)))


def layout_steps(layout: Layout) -> List[MatrixStep]:
    """Every step of ``layout``: the object's gap (a finite object), then each surface's power and the gap after it.

    Raises:
        MatrixError: A gap that is not finite.
    """
    steps: List[MatrixStep] = []
    gaps = 0
    if layout.finite:
        gaps += 1
        steps.append(_gap(f"gap {gaps}", layout.object_distance, layout.object_index))
    for k, (phi, t, n) in enumerate(zip(layout.powers, layout.spaces, layout.indices), 1):
        steps.append(MatrixStep("power", f"surface {k}", float(phi), float(n), ((1.0, 0.0), (-float(phi), 1.0))))
        gaps += 1
        steps.append(_gap(f"gap {gaps}", t, n))
    return steps


def system_matrix(steps: Sequence[MatrixStep]) -> np.ndarray:
    """The product of ``steps``, the first step rightmost (each new step multiplies from the left)."""
    M = np.eye(2)
    for s in steps:
        M = s.array @ M
    return M


def trace_steps(steps: Sequence[MatrixStep], y: float, nu: float) -> List[Tuple[float, float]]:
    """A ray (y, n u) on the start plane and after each step: one pair more than there are steps."""
    v = np.array([float(y), float(nu)])
    out = [(float(v[0]), float(v[1]))]
    for s in steps:
        v = s.array @ v
        out.append((float(v[0]), float(v[1])))
    return out


@dataclass(frozen=True)
class MatrixReading:
    """What [A B; C D] says between its start and end planes.

    Attributes:
        A, B, C, D: The entries, on (y, n u).
        determinant: AD - BC, 1 for any chain of gaps and powers.
        power: -C; ``focal_length`` 1/power (inf for an afocal system).
        conjugate: B = 0: the start and end planes are object and image; ``magnification`` A then (and D = 1/A).
        afocal: C = 0; ``angular_magnification`` the slopes' ratio u'/u then, D n/n'.
        end_is_back_focal: A = 0. ``start_is_front_focal``: D = 0.
        image_distance: Where the start plane is imaged, from the end plane (positive after it), in the end index;
            inf when the start plane is the front focal plane.
        image_magnification: The start plane's image's magnification, 1/D.
        statements: The above in words.
        cardinal: The six cardinal points (`cardinal.cardinal_points_of_matrix`), the unprimed from the start
            plane and the primed from the end plane; None for an afocal system.
    """

    A: float
    B: float
    C: float
    D: float
    determinant: float
    power: float
    focal_length: float
    conjugate: bool
    magnification: Optional[float]
    afocal: bool
    angular_magnification: Optional[float]
    end_is_back_focal: bool
    start_is_front_focal: bool
    image_distance: float
    image_magnification: float
    statements: Tuple[str, ...] = field(default_factory=tuple)
    cardinal: Optional[CardinalPoints] = None

    def to_dict(self) -> Dict[str, Any]:
        """Its JSON form (an infinity as the string "inf"; the cardinal points from the start and end planes)."""
        def j(v: Any) -> Any:
            if isinstance(v, float) and math.isinf(v):
                return "inf" if v > 0 else "-inf"
            if isinstance(v, CardinalPoints):
                return {**v.positions(), "reference": "unprimed from the start plane, primed from the end plane"}
            return v
        return {k: (list(v) if isinstance(v, tuple) else j(v)) for k, v in self.__dict__.items()}


def read_matrix(M: Any, *, n_in: float = 1.0, n_out: float = 1.0, tol: float = 1e-9) -> MatrixReading:
    """Read a (y, n u) matrix between two planes, in index ``n_in`` before and ``n_out`` after.

    An entry counts as zero within ``tol`` times the largest entry (and at least ``tol``).
    """
    (A, B), (C, D) = (tuple(float(v) for v in row) for row in np.asarray(M, dtype=float))
    eps = tol * max(1.0, abs(A), abs(B), abs(C), abs(D))
    zero = {k: abs(v) <= eps for k, v in (("A", A), ("B", B), ("C", C), ("D", D))}
    words: List[str] = []
    conjugate, afocal = zero["B"], zero["C"]
    if conjugate:
        words.append(f"B = 0: the start and end planes are object and image, magnification A = {A:.6g} (D = 1/A)")
    else:
        words.append(f"B = {B:.6g}: the end plane is not the start plane's image")
    if afocal:
        words.append(f"C = 0: the system is afocal; the slopes change by D n/n' = {D * n_in / n_out:.6g}")
    else:
        words.append(f"C = {C:.6g}: the power is {-C:.6g}, the focal length {-1.0 / C:.6g}")
    if zero["A"]:
        words.append("A = 0: the end plane is the back focal plane")
    if zero["D"]:
        words.append("D = 0: the start plane is the front focal plane; its image is at infinity")
        image_distance, image_m = math.inf, math.inf
    else:
        image_m, image_distance = conjugates(((A, B), (C, D)), 0.0, n_in, n_out)
        if not conjugate:
            side = "after" if image_distance > 0 else "before"
            words.append(f"the start plane is imaged {abs(image_distance):.6g} {side} the end plane, magnification "
                         f"{image_m:.6g}")
    return MatrixReading(A=A, B=B, C=C, D=D, determinant=A * D - B * C, power=-C,
                         focal_length=math.inf if afocal else -1.0 / C, conjugate=conjugate,
                         magnification=A if conjugate else None, afocal=afocal,
                         angular_magnification=D * n_in / n_out if afocal else None,
                         end_is_back_focal=zero["A"], start_is_front_focal=zero["D"],
                         image_distance=0.0 if conjugate else image_distance, image_magnification=image_m,
                         statements=tuple(words),
                         cardinal=None if afocal else _cardinal(((A, B), (C, D)), n_in, n_out))


def _cardinal(M: Matrix, n_in: float, n_out: float) -> Optional[CardinalPoints]:
    try:
        return cardinal_points_of_matrix(M, 0.0, n_in, n_out)
    except CardinalError:
        return None


@dataclass(frozen=True)
class Pupils:
    """A layout's pupils, for a stop of semi-diameter ``stop_semi``.

    Attributes:
        entrance_distance: From the first surface, positive behind it (in the light's direction); inf when the
            system is telecentric in object space.
        entrance_radius: The entrance pupil's semi-diameter (inf when telecentric).
        exit_distance: From the last surface, positive after it; inf when telecentric in image space.
        exit_radius: The exit pupil's semi-diameter (inf when telecentric).
        stop_semi: The stop's semi-diameter they were found for.
    """

    entrance_distance: float
    entrance_radius: float
    exit_distance: float
    exit_radius: float
    stop_semi: float

    @property
    def entrance_telecentric(self) -> bool:
        """The entrance pupil at infinity."""
        return math.isinf(self.entrance_distance)

    @property
    def exit_telecentric(self) -> bool:
        """The exit pupil at infinity."""
        return math.isinf(self.exit_distance)


def _rays(layout: Layout, stop_semi: float) -> Tuple[LayoutRay, LayoutRay]:
    try:
        marginal = layout_marginal(layout, stop_semi=stop_semi)
        chief = layout_chief(layout, height=1.0) if layout.finite else layout_chief(layout, nu_bar=0.1)
    except ValueError as exc:
        raise MatrixError(f"no pupils: {exc}") from None
    return marginal, chief


def layout_pupils(layout: Layout, stop_semi: float = 1.0) -> Pupils:
    """The entrance and exit pupils: where the chief ray crosses the axis in object and in image space, each as
    wide as the marginal ray (through the stop's rim) is there.

    Raises:
        MatrixError: A stop no marginal or chief ray can be aimed at (the stop on the object or the image).
    """
    marginal, chief = _rays(layout, float(stop_semi))
    k = len(layout.powers)
    n0, nk = layout.object_index, layout.indices[-1]
    # object space: heights on the first surface, slopes before it
    if chief.slopes[0] == 0.0:
        ent, ent_r = math.inf, math.inf
    else:
        ent = -chief.heights[1] * n0 / chief.slopes[0]
        ent_r = abs(marginal.heights[1] + ent * marginal.slopes[0] / n0)
    if chief.slopes[-1] == 0.0:
        ex, ex_r = math.inf, math.inf
    else:
        ex = -chief.heights[k] * nk / chief.slopes[-1]
        ex_r = abs(marginal.heights[k] + ex * marginal.slopes[-1] / nk)
    return Pupils(ent + 0.0, ent_r, ex + 0.0, ex_r, float(stop_semi))  # + 0.0: no -0.0


def pupil_layout(layout: Layout, side: str = "entrance") -> Optional[Layout]:
    """The stop as an object, seen through the surfaces on one ``side`` of it ("entrance": those in front of it,
    walked from the stop towards the object; "exit": those behind it). Its last space ends at the pupil: negative
    for a virtual pupil, ``math.inf`` for a pupil at infinity (telecentric on that side).

    Returns:
        The layout, or None when no surface is on that side (the pupil is the stop itself).

    Raises:
        MatrixError: An unknown side.
    """
    if side not in ("entrance", "exit"):
        raise MatrixError(f"side is 'entrance' or 'exit', not {side!r}")
    k = layout.stop - 1
    n = [layout.object_index, *layout.indices]
    if side == "entrance":
        powers, spaces, media = layout.powers[:k][::-1], layout.spaces[:k][::-1], n[:k + 1][::-1]
    else:
        powers, spaces, media = layout.powers[k + 1:], layout.spaces[k:-1], n[k + 1:]
    if not powers:
        return None
    reached = Layout(powers, (*spaces[1:], 0.0), tuple(media[1:]), object_distance=spaces[0],
                     object_index=media[0])
    ray = layout_marginal(reached, nu0=0.1)
    last = ray.slopes[-1]
    pupil = math.inf if last == 0.0 else -ray.heights[len(powers)] * reached.indices[-1] / last
    return reached.replace(spaces=(*reached.spaces[:-1], pupil))
