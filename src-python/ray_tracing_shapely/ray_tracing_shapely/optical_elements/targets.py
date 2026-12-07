"""
Python-specific module: targets -- the intensity a source needs to light a plane, in 2D and in 3D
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
PYTHON-SPECIFIC MODULE: targets
===============================================================================
A small source at distance D from a plane, facing it, lights the point x = D tan θ of the plane through
the rays it sends at θ from the normal (Chaves, Introduction to Nonimaging Optics, 2nd ed., §20.6). The
irradiance there and the source's intensity I(θ) are tied by the geometry alone:

    3D:  E = I(θ) cos³θ / D²     (I in power per steradian)     eq. 20.63-20.65
    2D:  E = I(θ) cos²θ / D      (I in power per radian)        eq. 20.69-20.70

so a Lambertian source (I = I₀ cos θ) gives E₀ cos⁴θ in 3D (eq. 20.62) and E₀ cos³θ in 2D, and a uniform
plane needs I₀ / cos³θ in 3D (eq. 20.66) and I₀ / cos²θ in 2D (eq. 20.71). D drops out of E/E₀, so the
laws hold for a plane at any distance, at infinity, and for a source small against D.

**The exponent is the dimension's.** A 2D design is a section of an extruded (trough) optic, whose
intensity is per radian in the section; fed the 3D law (1/cos³θ), its line gets E ∝ 1/cos θ, about 15%
too bright at 30°. `check_uniform_plane` fits the exponent of an intensity and says when it is the other
dimension's law.
===============================================================================
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np


class TargetError(ValueError):
    """A plane target that cannot be computed from the arguments, with the reason."""


class PlaneLawWarning(UserWarning):
    """An intensity that follows the other dimension's uniform-plane law."""


_EXPONENT = {2: 2.0, 3: 3.0}      # E = I cos^k θ / D^(dim-1)


def _dim(dim: Any) -> int:
    if dim not in (2, 3):
        raise TargetError(f"dim is 2 or 3, got {dim!r}")
    return int(dim)


def _angles(theta: Any) -> np.ndarray:
    t = np.asarray(theta, dtype=float)
    if np.any(~np.isfinite(t)) or np.any(np.abs(t) >= math.pi / 2):
        raise TargetError("theta must be finite and within (-90°, 90°), in radians")
    return t


def _out(v: np.ndarray, like: Any) -> Any:
    return float(v) if np.ndim(like) == 0 else v


def irradiance_from_lambertian(theta: Any, dim: int = 3) -> Any:
    """E/E₀ on a plane facing a small Lambertian source, at the point seen at ``theta`` (radians) from the
    normal: cos⁴θ in 3D (eq. 20.62), cos³θ in 2D.

    Raises:
        TargetError: ``dim`` not 2 or 3, or ``theta`` outside (−π/2, π/2).
    """
    k = _EXPONENT[_dim(dim)] + 1.0
    return _out(np.cos(_angles(theta)) ** k, theta)


def intensity_for_uniform_plane(theta: Any, dim: int = 3) -> Any:
    """I/I₀ that lights a plane uniformly: 1/cos³θ in 3D (eq. 20.66), 1/cos²θ in 2D (eq. 20.71).

    Raises:
        TargetError: ``dim`` not 2 or 3, or ``theta`` outside (−π/2, π/2).
    """
    k = _EXPONENT[_dim(dim)]
    return _out(np.cos(_angles(theta)) ** -k, theta)


def irradiance_from_intensity(intensity: Callable[[np.ndarray], Any], x: Any, D: float, dim: int = 3) -> Any:
    """E at ``x`` (the distance from the foot of the normal, in the plane) of a source of intensity
    ``intensity(θ)`` at distance ``D``: I cos³θ / D² in 3D, I cos²θ / D in 2D, θ = atan(x / D).

    Raises:
        TargetError: ``dim`` not 2 or 3, or ``D`` not positive.
    """
    k, D = _EXPONENT[_dim(dim)], _distance(D)
    t = np.arctan(np.asarray(x, dtype=float) / D)
    E = np.asarray(intensity(t), dtype=float) * np.cos(t) ** k / D ** (_dim(dim) - 1)
    return _out(E, x)


def target_from_irradiance(irradiance: Callable[[np.ndarray], Any], D: float,
                           dim: int = 3) -> Callable[[Any], Any]:
    """The intensity I(θ) that gives ``irradiance(x)`` on a plane at distance ``D``: E(D tan θ) D² / cos³θ
    in 3D (E a function of the distance from the foot of the normal: a round target), E D / cos²θ in 2D
    (eq. 20.63-20.65, 20.69-20.70 solved for I). A constant E gives ``intensity_for_uniform_plane`` times
    E D² (3D) or E D (2D).

    Raises:
        TargetError: ``dim`` not 2 or 3, or ``D`` not positive; the returned function raises it for
            ``theta`` outside (−π/2, π/2).
    """
    k, D, d = _EXPONENT[_dim(dim)], _distance(D), _dim(dim)

    def intensity(theta: Any) -> Any:
        t = _angles(theta)
        I = np.asarray(irradiance(D * np.tan(t)), dtype=float) * D ** (d - 1) / np.cos(t) ** k
        return _out(I, theta)

    return intensity


def _distance(D: Any) -> float:
    try:
        d = float(D)
    except (TypeError, ValueError) as exc:
        raise TargetError(f"D is a distance, got {D!r}") from exc
    if not (math.isfinite(d) and d > 0.0):
        raise TargetError(f"D must be positive and finite, got {D!r}")
    return d


def rays_for_intensity(intensity: Callable[[np.ndarray], Any], theta_max: float, n: int, dim: int = 3, *,
                       total_flux: float = 1.0, seed: Any = None):
    """The rays of a point source at the origin with intensity ``intensity(θ)`` out to ``theta_max``
    (radians) from its axis, each carrying the flux of its share of the solid angle (3D) or of the angle
    (2D): (directions, flux), the flux summing to ``total_flux``.

    3D: about +z, on a spiral over the cap (cos θ in equal steps, the azimuth turned by the golden angle),
    or at random with ``seed``; each ray has equal solid angle, so its flux is ∝ I(θ). 2D: about +y, a
    fan at the mid-points of equal steps in θ, or at random with ``seed``; flux ∝ I(θ) likewise.

    Returns:
        (directions, flux): (n, 3) or (n, 2) unit vectors, and (n,).

    Raises:
        TargetError: ``dim`` not 2 or 3, ``theta_max`` not in (0, π/2), ``n`` < 1, a negative intensity or
            none at all, ``total_flux`` not positive.
    """
    d = _dim(dim)
    tm = float(theta_max)
    if not 0.0 < tm < math.pi / 2:
        raise TargetError(f"theta_max must be in (0, π/2) radians, got {theta_max!r}")
    if int(n) < 1:
        raise TargetError(f"n is at least 1, got {n!r}")
    if not (math.isfinite(float(total_flux)) and float(total_flux) > 0.0):
        raise TargetError(f"total_flux must be positive, got {total_flux!r}")
    n = int(n)
    rng = np.random.default_rng(seed) if seed is not None else None
    u = (np.arange(n) + 0.5) / n if rng is None else rng.random(n)
    if d == 3:
        c = 1.0 - u * (1.0 - math.cos(tm))
        t = np.arccos(c)
        phi = np.arange(n) * math.pi * (3.0 - math.sqrt(5.0)) if rng is None else 2.0 * math.pi * rng.random(n)
        sn = np.sqrt(1.0 - c * c)
        directions = np.c_[sn * np.cos(phi), sn * np.sin(phi), c]
    else:
        t = (2.0 * u - 1.0) * tm
        directions = np.c_[np.sin(t), np.cos(t)]
    w = np.asarray(intensity(t), dtype=float) * np.ones(n)
    if np.any(~np.isfinite(w)) or np.any(w < 0.0) or not w.sum() > 0.0:
        raise TargetError("the intensity must be finite, at least 0, and not 0 everywhere within theta_max")
    return directions, w * (float(total_flux) / w.sum())


@dataclass(frozen=True)
class PlaneLawCheck:
    """An intensity checked against the uniform-plane law of a dimension.

    Attributes:
        dim: The dimension the design is in.
        exponent: k fitted to I ∝ 1/cosᵏθ (least squares on log I against −log cos θ).
        expected: The dimension's k: 3 in 3D, 2 in 2D.
        uniform: Whether ``exponent`` is ``expected`` within the tolerance.
        wrong_dimension: Whether ``exponent`` is the other dimension's k within the tolerance (the
            likeliest mistake: a 2D design given the 3D law, or the reverse).
        spread: max/min − 1 of the irradiance the intensity gives on the plane, at the given angles.
        message: What the check found, in a sentence.
    """

    dim: int
    exponent: float
    expected: float
    uniform: bool
    wrong_dimension: bool
    spread: float
    message: str


def check_uniform_plane(theta: Any, intensity: Any, dim: int, *, tol: float = 0.1) -> PlaneLawCheck:
    """Check that ``intensity`` (samples at ``theta``, radians) lights a plane uniformly in ``dim``
    dimensions, and flag the other dimension's law with a `PlaneLawWarning`.

    Args:
        theta: Angles from the plane's normal, at least two distinct |θ| > 0.
        intensity: I at those angles, positive (any unit: only its shape counts).
        dim: 2 or 3.
        tol: How close the fitted exponent must be to a law's.

    Raises:
        TargetError: ``dim`` not 2 or 3; fewer than two angles, none off the normal, or intensities not
            positive; mismatched lengths.
    """
    d = _dim(dim)
    t = np.ravel(_angles(theta))
    I = np.ravel(np.asarray(intensity, dtype=float))
    if t.shape != I.shape or len(t) < 2:
        raise TargetError("theta and intensity are two sequences of one length, at least 2")
    if np.any(~(I > 0.0)):
        raise TargetError("intensities must be positive")
    u = -np.log(np.cos(t))
    if np.ptp(u) <= 0.0:
        raise TargetError("theta needs at least two distinct |θ|, one of them off the normal")
    A = np.c_[np.ones_like(u), u]
    k = float(np.linalg.lstsq(A, np.log(I), rcond=None)[0][1])
    expected, other = _EXPONENT[d], _EXPONENT[5 - d]
    E = I * np.cos(t) ** expected
    spread = float(E.max() / E.min() - 1.0)
    uniform = abs(k - expected) <= tol
    wrong = abs(k - other) <= tol
    if uniform:
        message = f"I ∝ 1/cos^{k:.3f}θ: the {d}D uniform-plane law (k = {expected:g})"
    elif wrong:
        message = (f"I ∝ 1/cos^{k:.3f}θ is the {5 - d}D law; a {d}D design needs 1/cos^{expected:g}θ, "
                   f"and this one lights the plane {spread:.1%} unevenly")
        warnings.warn(message, PlaneLawWarning, stacklevel=2)
    else:
        message = (f"I ∝ 1/cos^{k:.3f}θ: neither law; the {d}D one is k = {expected:g} "
                   f"(irradiance spread {spread:.1%})")
    return PlaneLawCheck(d, k, expected, uniform, wrong, spread, message)
