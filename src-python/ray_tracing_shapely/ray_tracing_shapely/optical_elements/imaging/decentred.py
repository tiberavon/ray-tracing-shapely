"""
Python-specific module: decentred -- decentred and tilted surfaces in a design program's convention (Kidger, chapter 10)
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
Decentred systems: where each surface is (Kidger, *Intermediate Optical Design*, chapter 10)
===============================================================================
A listing of decentred surfaces in SIGMA's convention gives each surface:
- a separation from the previous vertex along the current axis;
- decentres Dx, Dy across it;
- tilts α, β, γ.

Its "new-axis" surfaces re-point the axis that the following surfaces are listed along. This module turns
such a listing into each surface's place: its vertex and its frame (its local x, y and z axes, z the normal at the
vertex) in one global frame.

- `sigma_rotation(α, β, γ)`: the frame after the three tilts, in degrees. α turns about x so that the normal leans
  toward +y (a 45° plane mirror sends a ray along z toward −y). β turns about the new y′ so that the normal leans
  toward +x (Code V's β has the other sign). γ turns about the new z″, taking +y″ toward +x‴.
- `fixed_axis_angles(R)`: the same frame as turns about the fixed x, then y, then z axes (R = Rz·Ry·Rx), the form
  a ray tracer that applies x, y, z in turn takes.
- `DecentredSurface`: one row of the listing. Its separation and index are those of the space before it, as
  SIGMA prints them.
- `surface_frames(surfaces)`: each surface's `SurfaceFrame`. Without new-axis surfaces every decentre is from one
  common axis and the separations are differences of z. A new-axis surface's own frame (decentred, tilted) becomes
  the axis for the surfaces after it.
- `closest_approach(p1, d1, p2, d2)`: where two rays pass closest, which is how a decentred system's focus is found
  from two close real rays.

Angles in degrees except `fixed_axis_angles`, which returns radians; lengths in any one unit.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np


def sigma_rotation(alpha: float, beta: float, gamma: float = 0.0) -> np.ndarray:
    """The frame (columns: local x, y, z in the parent frame) after α about x, β about the new y′ and γ about the
    new z″, all in degrees, with SIGMA's signs: a positive α or β leans the normal toward +y or +x."""
    a, b, g = (math.radians(float(v)) for v in (alpha, beta, gamma))
    ca, sa, cb, sb, cg, sg = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(g), math.sin(g)
    Ra = np.array([[1.0, 0.0, 0.0], [0.0, ca, sa], [0.0, -sa, ca]])
    Rb = np.array([[cb, 0.0, sb], [0.0, 1.0, 0.0], [-sb, 0.0, cb]])
    Rg = np.array([[cg, -sg, 0.0], [sg, cg, 0.0], [0.0, 0.0, 1.0]])
    return Ra @ Rb @ Rg


def fixed_axis_angles(rotation) -> Tuple[float, float, float]:
    """The turns (rx, ry, rz), in radians, about the fixed x, then y, then z axes that give the frame ``rotation``:
    R = Rz(rz)·Ry(ry)·Rx(rx), each a right-handed turn.

    Raises:
        ValueError: a matrix that is not a rotation.
    """
    R = np.asarray(rotation, dtype=float)
    if R.shape != (3, 3) or not np.allclose(R.T @ R, np.eye(3), atol=1e-9) or np.linalg.det(R) < 0:
        raise ValueError("not a rotation matrix")
    ry = math.asin(max(-1.0, min(1.0, -R[2, 0])))
    if abs(R[2, 0]) < 1.0 - 1e-12:
        rx = math.atan2(R[2, 1], R[2, 2])
        rz = math.atan2(R[1, 0], R[0, 0])
    else:                                                         # ry = ±90°: only rx ∓ rz is fixed; take rz = 0
        rx = math.atan2(-R[1, 2], R[1, 1])
        rz = 0.0
    return rx, ry, rz


@dataclass(frozen=True)
class DecentredSurface:
    """One surface of a decentred listing, as SIGMA prints it.

    Attributes:
        curvature: in the surface's own frame (negative: centre of curvature toward −z there).
        separation: from the previous vertex, along the current axis (for the first surface, from the origin).
        index: the medium before the surface.
        mirror: reflects.
        new_axis: its frame becomes the axis for the surfaces after it.
        dx, dy: decentres across the current axis.
        alpha, beta, gamma: tilts, degrees (`sigma_rotation`).
        conic: conic constant.
        clear: clear radius, or None.
        dispersion: n_F − n_C of the medium before the surface (0: none given).
    """

    curvature: float
    separation: float
    index: float = 1.0
    mirror: bool = False
    new_axis: bool = False
    dx: float = 0.0
    dy: float = 0.0
    alpha: float = 0.0
    beta: float = 0.0
    gamma: float = 0.0
    conic: float = 0.0
    clear: Optional[float] = None
    dispersion: float = 0.0


@dataclass(frozen=True)
class SurfaceFrame:
    """A surface's vertex and frame (columns: its local x, y, z axes) in the global frame."""

    vertex: np.ndarray
    rotation: np.ndarray

    @property
    def normal(self) -> np.ndarray:
        """The local z axis: the normal at the vertex."""
        return self.rotation[:, 2]

    def to_local(self, point) -> np.ndarray:
        """A global point in this surface's frame."""
        return self.rotation.T @ (np.asarray(point, dtype=float) - self.vertex)

    def direction_to_local(self, direction) -> np.ndarray:
        """A global direction in this surface's frame."""
        return self.rotation.T @ np.asarray(direction, dtype=float)

    def centre_of_curvature(self, curvature: float) -> Optional[np.ndarray]:
        """The centre of curvature of a surface of ``curvature`` in this frame (None for a plane)."""
        return None if curvature == 0.0 else self.vertex + self.normal / float(curvature)


def surface_frames(surfaces: Sequence[DecentredSurface]) -> List[SurfaceFrame]:
    """Each surface's vertex and frame in the global frame (the first axis along global z).

    A surface sits at (dx, dy, z) on the current axis, z the previous vertex's z plus its separation; its tilts turn
    it about its own vertex. A new-axis surface's decentred, tilted frame becomes the current axis, its vertex z = 0.
    """
    origin, axes = np.zeros(3), np.eye(3)
    z = 0.0
    out = []
    for s in surfaces:
        z += float(s.separation)
        vertex = origin + axes @ np.array([float(s.dx), float(s.dy), z])
        rotation = axes @ sigma_rotation(s.alpha, s.beta, s.gamma)
        out.append(SurfaceFrame(vertex, rotation))
        if s.new_axis:
            origin, axes, z = vertex, rotation, 0.0
    return out


def closest_approach(p1, d1, p2, d2) -> Tuple[np.ndarray, float, float]:
    """Two rays (points p and directions d): the middle of the shortest segment between their lines, that segment's
    length, and how far along the first ray (in units of |d1|) its end lies.

    Raises:
        ValueError: parallel rays.
    """
    p1, d1, p2, d2 = (np.asarray(v, dtype=float) for v in (p1, d1, p2, d2))
    w0 = p1 - p2
    a, b, c, d, e = d1 @ d1, d1 @ d2, d2 @ d2, d1 @ w0, d2 @ w0
    den = a * c - b * b
    if den <= 1e-30 * a * c:
        raise ValueError("parallel rays do not meet")
    t, s = (b * e - c * d) / den, (a * e - b * d) / den
    q1, q2 = p1 + t * d1, p2 + s * d2
    return 0.5 * (q1 + q2), float(np.linalg.norm(q1 - q2)), float(t)


__all__ = ["DecentredSurface", "SurfaceFrame", "closest_approach", "fixed_axis_angles", "sigma_rotation",
           "surface_frames"]
