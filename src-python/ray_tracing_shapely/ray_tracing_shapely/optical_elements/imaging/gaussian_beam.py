"""
Python-specific module: gaussian_beam -- a Gaussian beam's waist, radius, wavefront radius and divergence, carried through a paraxial system by its q parameter, and the 1/e² aperture rule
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
Gaussian beams (Kidger, *Intermediate Optical Design*, §6.1; Kogelnik and Li, 1966)
===============================================================================
A beam's radius w is where its amplitude falls to 1/e of the axis value, its
irradiance to 1/e². Lengths are in one unit (mm), the wavelength in the same
unit, in vacuum; n is the medium's index.

- `rayleigh_range(w0, wavelength, n)`: z_R = π w₀² n/λ.
- `beam_radius(w0, z, wavelength, n)`: w(z) = w₀ √(1 + (z/z_R)²), z from the
  waist.
- `wavefront_radius(w0, z, wavelength, n)`: R(z) = z (1 + (z_R/z)²); infinite
  at the waist.
- `divergence(w0, wavelength, n)`: the far-field half-angle θ = λ/(π w₀ n).
- `q_parameter(w0, z, wavelength, n)`: q = z + i z_R, the complex beam
  parameter, 1/q = 1/R − iλ/(π n w²).
- `transform_q(q, abcd, n_in, n_out)`: the ABCD law, q′/n′ = (A q/n + B)/(C q/n + D),
  for a matrix acting on (y, n u) as the core's y-nu trace builds it.
- `abcd_matrix(curvatures, thicknesses, indices)`: that matrix from the first
  surface to the last, the reduced thicknesses t/n between.
- `beam_from_q(q, wavelength, n)`: the beam a q describes: `Beam` (w, R, w₀,
  the distance to the waist, z_R).
- `aperture_transmission(radius, w)`: the power a centred circular aperture
  passes, 1 − exp(−2a²/w²): 86.5 % when the aperture's radius is w, the book's
  minimum (§6.1).

**Sign.** z is positive after the waist; the distance to the waist that
`Beam` gives is positive when the waist lies ahead (a converging beam).
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np


def _check(w0: float, wavelength: float, n: float) -> None:
    if not w0 > 0.0:
        raise ValueError(f"the waist radius must be positive, got {w0}")
    if not wavelength > 0.0:
        raise ValueError(f"the wavelength must be positive, got {wavelength}")
    if not n > 0.0:
        raise ValueError(f"the index must be positive, got {n}")


def rayleigh_range(w0: float, wavelength: float, n: float = 1.0) -> float:
    """z_R = π w₀² n/λ (λ in vacuum).

    Raises:
        ValueError: a waist, wavelength or index not positive.
    """
    _check(w0, wavelength, n)
    return math.pi * w0 * w0 * n / wavelength


def beam_radius(w0: float, z: float, wavelength: float, n: float = 1.0) -> float:
    """The 1/e² radius at a distance z from the waist: w₀ √(1 + (z/z_R)²)."""
    zr = rayleigh_range(w0, wavelength, n)
    return w0 * math.sqrt(1.0 + (z / zr) ** 2)


def wavefront_radius(w0: float, z: float, wavelength: float, n: float = 1.0) -> float:
    """The wavefront's radius of curvature at z from the waist: z (1 + (z_R/z)²), infinite at the waist; 2z_R at
    z = z_R, its smallest."""
    zr = rayleigh_range(w0, wavelength, n)
    if z == 0.0:
        return math.inf
    return z * (1.0 + (zr / z) ** 2)


def divergence(w0: float, wavelength: float, n: float = 1.0) -> float:
    """The far-field half-angle, radians: λ/(π w₀ n)."""
    _check(w0, wavelength, n)
    return wavelength / (math.pi * w0 * n)


def q_parameter(w0: float, z: float, wavelength: float, n: float = 1.0) -> complex:
    """q = z + i z_R at a distance z from the waist."""
    return complex(z, rayleigh_range(w0, wavelength, n))


def transform_q(q: complex, abcd, n_in: float = 1.0, n_out: float = 1.0) -> complex:
    """q after a paraxial system whose matrix acts on (y, n u): q′/n′ = (A q/n + B)/(C q/n + D).

    Raises:
        ValueError: a matrix that is not 2 × 2.
    """
    M = np.asarray(abcd, dtype=float)
    if M.shape != (2, 2):
        raise ValueError(f"an ABCD matrix is 2 x 2, got shape {M.shape}")
    (A, B), (C, D) = M
    qr = q / n_in
    return n_out * (A * qr + B) / (C * qr + D)


def abcd_matrix(curvatures: Sequence[float], thicknesses: Sequence[float], indices: Sequence[float]) -> np.ndarray:
    """The (y, n u) matrix from the first surface to the last: ``curvatures`` one per surface, ``thicknesses`` the
    spaces between them (one fewer), ``indices`` the media before the first surface and after each (one more).

    Raises:
        ValueError: lengths that do not agree.
    """
    k = len(curvatures)
    if len(thicknesses) != k - 1 or len(indices) != k + 1:
        raise ValueError("need one thickness fewer and one index more than there are surfaces")
    M = np.eye(2)
    for i, c in enumerate(curvatures):
        M = np.array([[1.0, 0.0], [-(indices[i + 1] - indices[i]) * c, 1.0]]) @ M
        if i < k - 1:
            M = np.array([[1.0, thicknesses[i] / indices[i + 1]], [0.0, 1.0]]) @ M
    return M


@dataclass(frozen=True)
class Beam:
    """A Gaussian beam at one plane: its 1/e² radius ``w``, wavefront radius ``R`` (infinite at a waist), waist
    radius ``w0``, the distance ``to_waist`` (positive when the waist lies ahead) and Rayleigh range ``z_r``."""
    w: float
    R: float
    w0: float
    to_waist: float
    z_r: float


def beam_from_q(q: complex, wavelength: float, n: float = 1.0) -> Beam:
    """The beam whose parameter at this plane is q (q = z + i z_R, z measured from the waist).

    Raises:
        ValueError: a q with no positive imaginary part (not a beam).
    """
    if not q.imag > 0.0:
        raise ValueError(f"a beam's q has a positive imaginary part, got {q}")
    z, zr = q.real, q.imag
    w0 = math.sqrt(zr * wavelength / (math.pi * n))
    inv = 1.0 / q
    w = math.sqrt(-wavelength / (math.pi * n * inv.imag))
    R = math.inf if inv.real == 0.0 else 1.0 / inv.real
    return Beam(w=w, R=R, w0=w0, to_waist=-z, z_r=zr)


def aperture_transmission(radius: float, w: float) -> float:
    """The power fraction a centred circular aperture of radius ``radius`` passes of a beam of 1/e² radius w:
    1 − exp(−2a²/w²).

    Raises:
        ValueError: a beam radius not positive.
    """
    if not w > 0.0:
        raise ValueError(f"the beam radius must be positive, got {w}")
    return 1.0 - math.exp(-2.0 * radius * radius / (w * w))


__all__ = ["Beam", "abcd_matrix", "aperture_transmission", "beam_from_q", "beam_radius", "divergence",
           "q_parameter", "rayleigh_range", "transform_q", "wavefront_radius"]
