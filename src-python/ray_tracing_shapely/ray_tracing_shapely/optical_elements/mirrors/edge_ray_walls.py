"""
Python-specific module: the exact walls of a CPC and an angle transformer, as sections of a nested reflector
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
PYTHON-SPECIFIC MODULE: edge-ray walls (C-ZOOM-02)
===============================================================================
The edge-ray designs of Chaves, ch. 3, as one wall each, from the small
aperture up: points and exact slopes, ready to be a `Section` of a
`NestedReflector`.

An angle transformer between a wide half-angle at its small aperture and a
narrow one at its big aperture (Example 3.3, eqs. 3.22-3.23): from the small
aperture's edge E a flat mirror at 90 deg minus the wide angle to the axis, to
P, then the parabola with its focus at the small aperture's other edge F and
its axis tilted by the narrow angle, to A. Light within the wide angle at the
small aperture leaves the big one within the narrow angle, and back. Étendue
fixes the big aperture: w' = w sin(wide) / sin(narrow). With the wide angle
90 deg the flat mirror vanishes and the wall is a CPC's: a Lambertian source
filling the small aperture leaves within the narrow angle.

Points are placed on the flat mirror by length and on the parabola by its
polar angle, the slopes dr/dz taken from the parabola's exact derivative. The
library's `build_angle_transformer` gives the same E, P and A (its parabola as
chords).

Used here as the patent's first embodiment (US 8,075,162 B2, FIG. 1-4): a CPC
from 90 deg to theta1, then a theta1-theta2 and a theta2-theta3 transformer,
each starting where the one below ends.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Tuple

from .nested_reflector import Section


@dataclass(frozen=True)
class EdgeRayWall:
    """One wall from its small aperture (z = 0) to its big one: heights, radii, slopes dr/dz.

    Attributes:
        small_width, big_width: The apertures' full widths.
        wide_deg, narrow_deg: The half-angles at the small and at the big aperture.
        z, r, slope: The wall's points and its exact slopes, z increasing.
        flat_points: How many of the points lie on the flat mirror (E to P), P included.
    """

    small_width: float
    big_width: float
    wide_deg: float
    narrow_deg: float
    z: Tuple[float, ...]
    r: Tuple[float, ...]
    slope: Tuple[float, ...]
    flat_points: int

    @property
    def length(self) -> float:
        return self.z[-1]

    def truncated(self, length: float) -> "EdgeRayWall":
        """The wall cut at ``length`` from its small aperture (a truncated CPC or transformer): its
        points up to there, and the cut point on the wall, found by cubic Hermite interpolation on
        the exact slopes of the samples either side. Its big aperture is the cut's width; its
        angles stay the design's (a truncated wall no longer meets them exactly).

        Raises:
            ValueError: For a length not within (0, the wall's length].
        """
        if not 0.0 < length <= self.length:
            raise ValueError(f"a truncation within (0, {self.length:.6g}] mm, got {length}")
        if length == self.length:
            return self
        k = next(i for i, z in enumerate(self.z) if z >= length)
        z0, z1, r0, r1, m0, m1 = self.z[k - 1], self.z[k], self.r[k - 1], self.r[k], self.slope[k - 1], self.slope[k]
        h = z1 - z0
        s = (length - z0) / h
        r = ((2 * s ** 3 - 3 * s ** 2 + 1) * r0 + (s ** 3 - 2 * s ** 2 + s) * h * m0
             + (-2 * s ** 3 + 3 * s ** 2) * r1 + (s ** 3 - s ** 2) * h * m1)
        m = ((6 * s ** 2 - 6 * s) * r0 + (3 * s ** 2 - 4 * s + 1) * h * m0
             + (-6 * s ** 2 + 6 * s) * r1 + (3 * s ** 2 - 2 * s) * h * m1) / h
        keep = k if self.z[k - 1] < length else k - 1
        return EdgeRayWall(self.small_width, 2.0 * r, self.wide_deg, self.narrow_deg,
                           self.z[:keep] + (length,), self.r[:keep] + (r,), self.slope[:keep] + (m,),
                           min(self.flat_points, keep + 1))

    def section(self, name: str, *, exit_half_angle_deg: Optional[float] = None) -> Section:
        """The wall as a `Section` carrying its exact slopes; its exit half-angle the narrow one."""
        return Section(name, tuple(zip(self.z, self.r)),
                       exit_half_angle_deg=self.narrow_deg if exit_half_angle_deg is None else exit_half_angle_deg,
                       slopes=self.slope)


def angle_transformer_wall(small_width: float, narrow_deg: float, wide_deg: float = 90.0, *,
                           samples: int = 64, flat_samples: int = 8) -> EdgeRayWall:
    """The wall of an angle transformer (a CPC when ``wide_deg`` is 90) from its small aperture of
    ``small_width``, light within ``wide_deg`` there and within ``narrow_deg`` at its big aperture.

    Raises:
        ValueError: For a width not positive, angles outside 0 < narrow < wide <= 90, or fewer than
            four samples on the parabola.
    """
    if not small_width > 0:
        raise ValueError(f"the small aperture's width must be positive, got {small_width}")
    if not 0.0 < narrow_deg < wide_deg <= 90.0:
        raise ValueError(f"the angles must be 0 < narrow < wide <= 90, got narrow {narrow_deg}, wide {wide_deg}")
    if samples < 4:
        raise ValueError("at least four samples on the parabola")
    t1, t2 = math.radians(narrow_deg), math.radians(wide_deg)
    half = small_width / 2.0
    E, F = (half, 0.0), (-half, 0.0)
    u = (math.cos(math.pi / 2 - t2), math.sin(math.pi / 2 - t2))       # the flat mirror's direction
    alpha = math.pi / 2 + t1                                             # the parabola's axis
    v = (math.cos(alpha), math.sin(alpha))
    tx, ty = u[0] + v[0], u[1] + v[1]
    tn = math.hypot(tx, ty)
    t = (tx / tn, ty / tn)
    # P: where the line from F along u meets the line from E along t (eq. 3.22)
    det = u[0] * (-t[1]) - u[1] * (-t[0])
    k = ((E[0] - F[0]) * (-t[1]) - (E[1] - F[1]) * (-t[0])) / det
    P = (F[0] + k * u[0], F[1] + k * u[1])
    dx, dy = P[0] - F[0], P[1] - F[1]
    K = math.hypot(dx, dy) - (dx * v[0] + dy * v[1])
    phi_p, phi_a = math.atan2(dy, dx) - alpha, -2.0 * t1

    def point(phi: float) -> Tuple[float, float]:
        rho = K / (1.0 - math.cos(phi))
        return F[0] + rho * math.cos(phi + alpha), F[1] + rho * math.sin(phi + alpha)

    def slope(phi: float) -> float:
        rho = K / (1.0 - math.cos(phi))
        drho = -K * math.sin(phi) / (1.0 - math.cos(phi)) ** 2
        ddx = drho * math.cos(phi + alpha) - rho * math.sin(phi + alpha)
        ddy = drho * math.sin(phi + alpha) + rho * math.cos(phi + alpha)
        return ddx / ddy

    zs, rs, ks = [], [], []
    flat = math.hypot(P[0] - E[0], P[1] - E[1]) > 1e-12 * small_width
    n_flat = 0
    if flat:
        k_flat = (P[0] - E[0]) / (P[1] - E[1])
        for j in range(flat_samples):
            f = j / flat_samples
            zs.append(E[1] + f * (P[1] - E[1]))
            rs.append(E[0] + f * (P[0] - E[0]))
            ks.append(k_flat)
        n_flat = flat_samples + 1                 # with P, the parabola's first point
    for j in range(samples):
        phi = phi_p + (phi_a - phi_p) * j / (samples - 1)
        x, y = point(phi)
        zs.append(y)
        rs.append(x)
        ks.append(slope(phi))
    zs[0], rs[0] = 0.0, half                       # E exactly
    big = 2.0 * rs[-1]
    return EdgeRayWall(float(small_width), big, float(wide_deg), float(narrow_deg), tuple(zs), tuple(rs), tuple(ks),
                       n_flat)


def cpc_wall(source_width: float, half_angle_deg: float, *, samples: int = 64) -> EdgeRayWall:
    """A CPC's wall from a Lambertian source filling its small aperture to its big one, the light leaving
    within ``half_angle_deg`` (the transformer with the wide angle 90 deg)."""
    return angle_transformer_wall(source_width, half_angle_deg, 90.0, samples=samples)


__all__ = ["EdgeRayWall", "angle_transformer_wall", "cpc_wall"]
