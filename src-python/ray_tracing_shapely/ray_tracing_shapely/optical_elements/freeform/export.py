"""
Python-specific module: a free-form face as a NURBS control net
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
A height-field B-spline as a parametric NURBS, exactly
===============================================================================
A height field z = S(x, y) = sum_ij N_i(x) M_j(y) h_ij is the parametric
B-spline surface with control points (xi_i, eta_j, h_ij), xi and eta the
Greville abscissae (each the mean of p consecutive interior knots): a clamped
B-spline reproduces a linear function, sum_i xi_i N_i(x) = x (Marsden's
identity), so the surface's point at parameter x has x as its first
coordinate, and the same height. With the knots mapped onto [0, 1] (what a
CAD exchange or Optiland's ``NurbsGeometry`` expects) and unit weights, the
NURBS is the height field to rounding. This holds with any knot
multiplicity: a fold (multiplicity p) or a jump (p + 1) is carried into the
net as it is.

``creases`` names a face's folds and jumps: a polynomial fit (a Forbes
surface) cannot hold them, a NURBS does.

The net is given relative to a vertex (the face's point at (0, 0), or at the
domain's centre if (0, 0) is outside it), so a sequential system places the
face at the vertex's height; in mm with a ``PhysicalScale``.
===============================================================================
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .bspline import BSplineSurface, basis

__all__ = ["NurbsNet", "creases", "greville", "nurbs_net"]


def greville(knots, degree: int) -> np.ndarray:
    """The Greville abscissae of a knot vector: each the mean of ``degree`` consecutive knots after the first."""
    t = np.asarray(knots, dtype=float)
    p = int(degree)
    return np.array([t[i + 1:i + p + 1].mean() for i in range(len(t) - p - 1)])


def creases(surface: BSplineSurface) -> List[Dict[str, Any]]:
    """The face's interior knots of multiplicity p (a fold: continuous, its slope not) or p + 1 (a jump), in x
    and in y, each as ``{"axis", "at", "multiplicity", "kind"}``."""
    out = []
    for axis, knots, p in (("x", surface.knots_x, surface.degree[0]), ("y", surface.knots_y, surface.degree[1])):
        inner = knots[p + 1:len(knots) - p - 1]
        values, counts = np.unique(inner, return_counts=True)
        for v, m in zip(values, counts):
            if m >= p:
                out.append({"axis": axis, "at": float(v), "multiplicity": int(m),
                            "kind": "fold" if m == p else "jump"})
    return out


@dataclass(frozen=True)
class NurbsNet:
    """A height-field face as a NURBS with unit weights (a B-spline in parametric form).

    Attributes:
        control_points: (3, n, m): x, y, z of each control point, relative to ``vertex``.
        degree: (p, q).
        u_knots, v_knots: The knots mapped onto [0, 1] (u along x, v along y).
        domain: The face's rectangle ((x0, x1), (y0, y1)), in the net's units, relative to ``vertex``.
        vertex: The point the net is given from (x, y, z), in the net's units.
        units: "design" or "mm"; mm_per_unit: The scale (1 in design units).
        creases: The face's folds and jumps (``creases``).
    """

    control_points: np.ndarray
    degree: Tuple[int, int]
    u_knots: np.ndarray
    v_knots: np.ndarray
    domain: Tuple[Tuple[float, float], Tuple[float, float]]
    vertex: Tuple[float, float, float]
    units: str
    mm_per_unit: float
    creases: Tuple[Dict[str, Any], ...]

    def evaluate(self, u, v) -> np.ndarray:
        """The surface's points at parameters (u, v) in [0, 1]², relative to the vertex; shape (..., 3)."""
        u, v = np.broadcast_arrays(np.asarray(u, dtype=float), np.asarray(v, dtype=float))
        bu = basis(self.u_knots, self.degree[0], u.ravel())
        bv = basis(self.v_knots, self.degree[1], v.ravel())
        pts = np.einsum("ka,cab,kb->kc", bu, self.control_points, bv)
        return pts.reshape(u.shape + (3,))

    def optiland_kwargs(self) -> Dict[str, Any]:
        """The arguments of Optiland's ``surface_type="nurbs"`` (``NurbsGeometry``), placed at ``z=vertex[2]``."""
        return {"control_points": self.control_points, "u_degree": self.degree[0], "v_degree": self.degree[1],
                "u_knots": self.u_knots, "v_knots": self.v_knots}

    def to_dict(self) -> Dict[str, Any]:
        """The net as plain data."""
        return {"type": "nurbs", "units": self.units, "mm_per_unit": self.mm_per_unit, "vertex": list(self.vertex),
                "degree": list(self.degree), "u_knots": self.u_knots.tolist(), "v_knots": self.v_knots.tolist(),
                "weights": np.ones(self.control_points.shape[1:]).tolist(),
                "control_points": self.control_points.tolist(), "domain": [list(d) for d in self.domain],
                "creases": [dict(c) for c in self.creases]}


def nurbs_net(surface: BSplineSurface, *, vertex: Optional[Tuple[float, float]] = None,
              scale: Any = None) -> NurbsNet:
    """The face as a NURBS control net, exactly (module docstring).

    Args:
        surface: The height field.
        vertex: (x, y) of the point the net is given from; by default (0, 0), or the domain's centre if (0, 0)
            is outside it. Its height is the face's there.
        scale: A ``PhysicalScale`` (C-MFG-14) for a net in mm; None for design units.

    Raises:
        ValueError: A vertex outside the face's domain.
    """
    (x0, x1), (y0, y1) = surface.domain
    if vertex is None:
        vertex = (0.0, 0.0) if (x0 <= 0.0 <= x1 and y0 <= 0.0 <= y1) else (0.5 * (x0 + x1), 0.5 * (y0 + y1))
    vx, vy = (float(c) for c in vertex)
    if not (x0 <= vx <= x1 and y0 <= vy <= y1):
        raise ValueError(f"the vertex ({vx}, {vy}) is outside the face's domain {surface.domain}.")
    vz = float(surface.sag(vx, vy)[0])
    k, units = 1.0, "design"
    if scale is not None:
        from ..manufacturing.scale import require_scale  # noqa: PLC0415
        k, units = float(require_scale(scale, what="nurbs_net").mm(1.0)), "mm"
    p, q = surface.degree
    gx, gy = np.meshgrid(greville(surface.knots_x, p), greville(surface.knots_y, q), indexing="ij")
    net = np.stack([gx - vx, gy - vy, surface.heights - vz]) * k
    u = (surface.knots_x - x0) / (x1 - x0)
    v = (surface.knots_y - y0) / (y1 - y0)
    domain = (((x0 - vx) * k, (x1 - vx) * k), ((y0 - vy) * k, (y1 - vy) * k))
    return NurbsNet(net, (p, q), u, v, domain, (vx * k, vy * k, vz * k), units, k, tuple(creases(surface)))
