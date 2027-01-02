"""
Python-specific module: LED package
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
LED PACKAGE -- a synthetic LED from a datasheet's dimensions, as a rayfile
===============================================================================
A maker's rayfile is the maker's, and no shipped test, notebook output or
example may hold one. ``LedPackage`` is the stand-in: a square Lambertian
chip, bare or under a solid half-ball dome, written as the rays a
measurement would give, a ``Rayfile`` in the LED's frame (z along its
axis, the chip's top at z = 0, the dome centred on the axis there).

- **Bare:** the rays start on the chip, in air, a Lambertian hemisphere.
- **Under a dome:** the chip emits a Lambertian hemisphere into the dome's
  glass; each ray is followed to the sphere and refracted out (Snell), its
  flux times the Fresnel transmittance (unpolarised). What the sphere
  reflects, and what it totally reflects, is dropped: it goes back to the
  chip and the base, which are taken to absorb it (``base_reflectance``
  0, the only value written here). So the rays are exact for an absorbing
  base, and the flux leaving is less than the chip's by what the dome
  sends back (``transmitted_share``). The rays start on the dome, in air.
- **Placed:** the chip can sit off the dome's centre (``chip_offset_mm``),
  as one die of a multi-die package does.

The dome here is the same solid as the bridge's domed chip (a half-ball of
radius R and index n over a square chip at its centre); the bridge traces
that one in 3D, reflections included.

numpy only.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

from .rayfile import Rayfile


@dataclass(frozen=True)
class LedPackage:
    """A square Lambertian chip, bare or under a solid half-ball dome (the module docstring).

    Attributes:
        chip_side_mm: The chip's side.
        dome_radius_mm: The dome's radius, centred on the axis at the chip's top; None for a bare chip.
        dome_n: The dome's index.
        chip_offset_mm: The chip's centre from the axis, (x, y).
        base_reflectance: What the chip and the base send back of the light the dome reflects: 0 only.
        flux: The chip's flux, in ``flux_unit``.
        flux_unit: "W" or "lm".
        name: The product name the rayfile carries.
    """

    chip_side_mm: float = 1.0
    dome_radius_mm: Optional[float] = None
    dome_n: float = 1.41
    chip_offset_mm: Tuple[float, float] = (0.0, 0.0)
    base_reflectance: float = 0.0
    flux: float = 1.0
    flux_unit: str = "W"
    name: str = "synthetic LED"

    def __post_init__(self) -> None:
        if not self.chip_side_mm > 0.0:
            raise ValueError(f"LedPackage: the chip's side must be above 0, got {self.chip_side_mm!r}")
        if self.base_reflectance != 0.0:
            raise ValueError("LedPackage: only an absorbing base (base_reflectance 0) is written here; the bridge's "
                             "3D trace follows the light the dome sends back")
        if self.flux_unit not in ("W", "lm") or not self.flux > 0.0:
            raise ValueError(f"LedPackage: a flux above 0 in W or lm, got {self.flux!r} {self.flux_unit!r}")
        if self.dome_radius_mm is not None:
            ox, oy = self.chip_offset_mm
            far = math.hypot(abs(ox) + self.chip_side_mm / 2.0, abs(oy) + self.chip_side_mm / 2.0)
            if not self.dome_radius_mm > far:
                raise ValueError(f"LedPackage: a dome of {self.dome_radius_mm:g} mm does not cover the chip, whose "
                                 f"farthest corner is {far:.3g} mm from the axis")
            if not self.dome_n >= 1.0:
                raise ValueError(f"LedPackage: the dome's index must be at least 1, got {self.dome_n!r}")

    def _chip(self, count: int, rng: np.random.Generator) -> Tuple[np.ndarray, np.ndarray]:
        s = self.chip_side_mm
        p = np.c_[(rng.random(count) - 0.5) * s + self.chip_offset_mm[0],
                  (rng.random(count) - 0.5) * s + self.chip_offset_mm[1], np.zeros(count)]
        sin_t, phi = np.sqrt(rng.random(count)), 2.0 * np.pi * rng.random(count)
        d = np.c_[sin_t * np.cos(phi), sin_t * np.sin(phi), np.sqrt(1.0 - sin_t ** 2)]
        return p, d

    def rays_out(self, count: int, seed: int = 1) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """``count`` chip rays followed out: (positions, directions, flux), flux in ``flux_unit``.

        Each chip ray carries ``flux / count``; under a dome, what the dome sends back is dropped, so fewer rays
        and less flux leave.
        """
        p, d = self._chip(int(count), np.random.default_rng(seed))
        w = np.full(len(p), self.flux / len(p))
        if self.dome_radius_mm is None:
            return p, d, w
        n, r = self.dome_n, self.dome_radius_mm
        pd = np.einsum("ij,ij->i", p, d)
        t = -pd + np.sqrt(pd ** 2 - (np.einsum("ij,ij->i", p, p) - r * r))
        hit = p + t[:, None] * d
        normal = hit / r
        cos_i = np.einsum("ij,ij->i", d, normal)
        k = 1.0 - n * n * (1.0 - cos_i ** 2)
        out = k > 0.0
        cos_i, cos_t = cos_i[out], np.sqrt(k[out])
        rs = ((n * cos_i - cos_t) / (n * cos_i + cos_t)) ** 2
        rp = ((n * cos_t - cos_i) / (n * cos_t + cos_i)) ** 2
        direction = n * d[out] - (n * cos_i - cos_t)[:, None] * normal[out]
        direction /= np.linalg.norm(direction, axis=1)[:, None]
        return hit[out], direction, w[out] * (1.0 - 0.5 * (rs + rp))

    def transmitted_share(self, count: int = 200_000, seed: int = 1) -> float:
        """The share of the chip's flux that leaves the package (1 for a bare chip)."""
        return float(self.rays_out(count, seed)[2].sum() / self.flux)

    def to_rayfile(self, count: int = 100_000, seed: int = 1) -> Rayfile:
        """The rays leaving, as a ``Rayfile`` in the LED's frame (``write_tm25`` writes it to a file)."""
        p, d, w = self.rays_out(count, seed)
        header = {"radiant_flux_W": float(w.sum()) if self.flux_unit == "W" else 0.0,
                  "luminous_flux_lm": float(w.sum()) if self.flux_unit == "lm" else 0.0, "n_rays": int(len(w)),
                  "synthetic": {"chip_side_mm": self.chip_side_mm, "dome_radius_mm": self.dome_radius_mm,
                                "dome_n": self.dome_n, "chip_offset_mm": list(self.chip_offset_mm),
                                "chip_flux": self.flux}}
        return Rayfile(positions=p, directions=d, flux=w, flux_unit=self.flux_unit, name=self.name, header=header)


__all__ = ["LedPackage"]
