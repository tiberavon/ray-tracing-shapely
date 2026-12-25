"""
Python-specific module: lens_forms -- transverse aberrations from the Seidel sums, the thick lens, aplanatic conjugates and the axicon conic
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
Classical lens forms (Kidger, *Fundamental Optical Design*, ch. 1, 2, 6 and 7)
===============================================================================
Short closed forms a designer reads off the paraxial rays and the Seidel sums:

- `transverse_aberrations(sums, n_prime=, u_prime=, invariant=)`: each Seidel
  sum as a transverse aberration at the edge of the aperture and the field,
  W differentiated (W = S_Iρ⁴/8 + …; δη′ = (∂W/∂ρ)/(n′u′)):
  spherical S_I/(2n′u′), tangential coma 3S_II/(2n′u′), tangential and sagittal
  field (3S_III + S_IV)/(2n′u′) and (S_III + S_IV)/(2n′u′), distortion
  S_V/(2n′u′) and as a fraction of the image height −S_V/(2𝒦), axial colour
  C_L/(n′u′), lateral colour C_T/(n′u′); and the Petzval surface's curvature
  −n′S_IV/𝒦².
- `angular_aberrations(sums, pupil_height=, n_prime=, u_prime=)`: the same for
  an image at infinity (an afocal system, an eyepiece or a magnifier judged
  from the eye), as angles in image space at the edge of the exit pupil, of
  height y there: W differentiated across the pupil, δθ = −(∂W/∂h)/n′:
  spherical −S_I/(2n′y), tangential coma −3S_II/(2n′y), tangential and
  sagittal field −(3S_III + S_IV)/(2n′y) and −(S_III + S_IV)/(2n′y),
  distortion −S_V/(2n′y), axial colour −C_L/(n′y), lateral colour −C_T/(n′y);
  and the paraxial defocus, the marginal ray's own slope u′ when the image is
  not quite at infinity.
- `vergence_diopters(delta_theta, height_mm)`: an angular aberration δθ of a
  ray at height h in the pupil as the vergence it stands for, −δθ/h in
  metres⁻¹ (diopters): negative when the rays diverge from a point in front of
  the eye. Kidger's 0.002 rad at 2 mm is 1 D.
- `thick_lens(n, c1, c2, d)`: a thick lens in air: its power and its principal
  points, δ from the first vertex and δ′ from the second.
- `aplanatic_conjugates(radius, n, n_prime)`: l = R(n′ + n)/n, l′ = R(n′ + n)/n′,
  the conjugates with S_I = S_II = S_III = 0, free of spherical aberration to
  every order.
- `axicon_conic(half_angle_deg)`: k = −1/cos²θ, the hyperboloid whose
  asymptote is a cone of half-angle θ about the axis.
- `shape_conjugate_from_kidger(B, C)` and back: Kidger's thin-lens shape B is
  the core's X; his conjugate C = (m + 1)/(m − 1) is −Y.

**Sign.** The core's: a positive thin lens has positive S_I, and its
spherical aberration is negative transverse (u′ < 0). 𝒦 = nūy − nuȳ, minus
Kidger's H; the forms above are his with H = −𝒦.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Dict, Tuple

from .structural import SeidelSums


def transverse_aberrations(sums: SeidelSums, *, n_prime: float, u_prime: float, invariant: float) -> Dict[str, float]:
    """The Seidel sums as transverse aberrations at the edge of the aperture and the field (see the module).

    Args:
        sums: the Seidel sums, in lengths.
        n_prime: the image space's index.
        u_prime: the marginal ray's slope in image space.
        invariant: 𝒦 = nūy − nuȳ.

    Returns:
        ``spherical``, ``coma``, ``tangential``, ``sagittal``, ``distortion``, ``axial_colour``, ``lateral_colour``
        (lengths in the image); ``distortion_fraction`` (of the image height); ``petzval_curvature`` (1/length,
        positive when the surface's centre lies to the right).

    Raises:
        ValueError: an afocal image (u′ = 0), or no field (𝒦 = 0).
    """
    nu = float(n_prime) * float(u_prime)
    K = float(invariant)
    if nu == 0.0:
        raise ValueError("u' = 0: the image is at infinity; judge it in angle")
    if K == 0.0:
        raise ValueError("the invariant is zero: there is no field")
    s = sums
    return {"spherical": s.S_I / (2 * nu), "coma": 3 * s.S_II / (2 * nu),
            "tangential": (3 * s.S_III + s.S_IV) / (2 * nu), "sagittal": (s.S_III + s.S_IV) / (2 * nu),
            "distortion": s.S_V / (2 * nu), "distortion_fraction": -s.S_V / (2 * K),
            "axial_colour": s.C_L / nu, "lateral_colour": s.C_T / nu,
            "petzval_curvature": -float(n_prime) * s.S_IV / (K * K)}


def angular_aberrations(sums: SeidelSums, *, pupil_height: float, n_prime: float = 1.0,
                        u_prime: float = 0.0) -> Dict[str, float]:
    """The Seidel sums as angular aberrations in image space, at the edge of the exit pupil (height ``pupil_height``,
    the paraxial marginal ray's there) and of the field: for an image at infinity (see the module). A perfect lens of
    any focal length F behind turns them into `transverse_aberrations` times F.

    Returns:
        ``spherical``, ``coma``, ``tangential``, ``sagittal``, ``distortion``, ``axial_colour``, ``lateral_colour``
        (radians, from the chief ray of the same colour and field; the colours from the primary's), and ``defocus``
        (``u_prime``: the paraxial marginal ray's own angle, zero for an afocal image).

    Raises:
        ValueError: a pupil height of zero.
    """
    y = float(n_prime) * float(pupil_height)
    if y == 0.0:
        raise ValueError("the pupil height is zero: no aperture to judge the angles over")
    s = sums
    return {"spherical": -s.S_I / (2 * y), "coma": -3 * s.S_II / (2 * y),
            "tangential": -(3 * s.S_III + s.S_IV) / (2 * y), "sagittal": -(s.S_III + s.S_IV) / (2 * y),
            "distortion": -s.S_V / (2 * y), "axial_colour": -s.C_L / y, "lateral_colour": -s.C_T / y,
            "defocus": float(u_prime)}


def vergence_diopters(delta_theta: float, height_mm: float) -> float:
    """The vergence, in diopters, that an angular aberration ``delta_theta`` (radians) of a ray at ``height_mm`` in
    the pupil stands for: −δθ/h with h in metres. Negative: the rays diverge from a point in front of the eye, at
    1/|D| metres.

    Raises:
        ValueError: a height of zero.
    """
    h = float(height_mm)
    if h == 0.0:
        raise ValueError("a ray at the pupil's centre has no vergence to read")
    return -1000.0 * float(delta_theta) / h


def thick_lens(n: float, c1: float, c2: float, d: float) -> Dict[str, float]:
    """A thick lens in air: K = (n − 1)[c₁ − c₂ + (n − 1)dc₁c₂/n], δ = −dc₂(n − 1)f′/n from the first vertex to the
    first principal point, δ′ = −dc₁(n − 1)f′/n from the second vertex to the second, and PP′ = d + δ′ − δ.

    Raises:
        ValueError: n ≤ 1, a negative thickness, or no power.
    """
    n, c1, c2, d = float(n), float(c1), float(c2), float(d)
    if n <= 1.0:
        raise ValueError(f"a lens in air needs n > 1, got {n}")
    if d < 0.0:
        raise ValueError(f"a thickness cannot be negative, got {d}")
    K = (n - 1.0) * (c1 - c2 + (n - 1.0) * d * c1 * c2 / n)
    if K == 0.0:
        raise ValueError("the lens has no power, so no principal points")
    f = 1.0 / K
    delta = -d * c2 * (n - 1.0) * f / n
    delta_p = -d * c1 * (n - 1.0) * f / n
    return {"power": K, "delta": delta, "delta_prime": delta_p, "principal_separation": d + delta_p - delta}


def aplanatic_conjugates(radius: float, n: float, n_prime: float) -> Tuple[float, float]:
    """The aplanatic conjugates of a refracting sphere: l = R(n′ + n)/n before it and l′ = R(n′ + n)/n′ after it,
    both from the vertex (positive to the right). They have the same sign: one of them is virtual.

    Raises:
        ValueError: a plane, or no change of index.
    """
    R = float(radius)
    if math.isinf(R) or R == 0.0:
        raise ValueError("a plane has no aplanatic conjugates")
    if n == n_prime:
        raise ValueError("no change of index: the surface does not refract")
    return R * (n_prime + n) / n, R * (n_prime + n) / n_prime


def axicon_conic(half_angle_deg: float) -> float:
    """k = −1/cos²θ: the conic constant whose hyperboloid, at a large vertex curvature, is a cone of half-angle θ
    (the angle between the cone's side and the axis; tan θ = r/z on the asymptote).

    Raises:
        ValueError: θ outside (0°, 90°).
    """
    t = float(half_angle_deg)
    if not 0.0 < t < 90.0:
        raise ValueError(f"a cone's half-angle lies between 0 and 90 degrees, got {t}")
    return -1.0 / math.cos(math.radians(t)) ** 2


def shape_conjugate_from_kidger(B: float, C: float) -> Tuple[float, float]:
    """(X, Y) from Kidger's shape B = (c₁ + c₂)/(c₁ − c₂) and conjugate C = (m + 1)/(m − 1): X = B, Y = −C."""
    return float(B), -float(C)


def shape_conjugate_to_kidger(X: float, Y: float) -> Tuple[float, float]:
    """Kidger's (B, C) from the core's shape and conjugate factors: B = X, C = −Y."""
    return float(X), -float(Y)


__all__ = ["angular_aberrations", "aplanatic_conjugates", "axicon_conic", "shape_conjugate_from_kidger", "shape_conjugate_to_kidger",
           "thick_lens", "transverse_aberrations", "vergence_diopters"]
