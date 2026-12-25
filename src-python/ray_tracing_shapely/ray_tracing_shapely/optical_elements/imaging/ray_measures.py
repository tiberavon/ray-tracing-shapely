"""
Python-specific module: ray_measures -- the wavefront from a ray fan, the geometric MTF by summation, Conrady's D minus D and the secondary spectrum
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
Aberrations measured from traced rays (Kidger, *Fundamental Optical Design*, ch. 4 and 5)
===============================================================================
What a ray trace gives (each ray's transverse error and its path through each
space) turned into the measures a designer reads:

- `wavefront_from_fan(rho, transverse, n_sin_u)`: the wavefront along a fan,
  W(ρ) = n′sinU′ ∫₀^ρ δ dρ, the transverse aberration δ integrated over the
  relative pupil coordinate (eq. 4.9), W(0) = 0. n′sinU′ is signed: negative
  for a converging beam above the axis, as u′ is.
- `equal_area_rings(n)`: the pupil sampled in n rings, ring k cut into 2k − 1
  segments of equal area on each half: n² rays a half, 2n² in all (Fig. 4.25).
- `geometric_mtf(deltas, frequencies, cutoff=)`: |Σ w exp(−2πi f δ)| / Σ w
  (eqs. 4.29-4.31; δ the transverse errors along the frequency's direction),
  times the aberration-free MTF when the cutoff 2NA/λ is given (eq. 4.32;
  `evaluation.cutoff_frequency`): right for large aberrations and for none,
  pessimistic between.
- `conrady_delta_w(dn, chief_lengths, ray_lengths)`: δW = Σ δn (D_chief − D),
  the change of the wavefront between two wavelengths from one wavelength's
  trace (eq. 5.20); spherochromatism included.
- `relative_partial_dispersion(n_d, n_F, n_C)`: p = (n_F − n_d)/(n_F − n_C)
  (eq. 5.11), minus `chromatic.partial_dispersion` at d.
- `secondary_spectrum_power(K, v1, v2, p1, p2)`: δK_{d−F} = K(p₁ − p₂)/(V₁ − V₂)
  of a thin achromat (eq. 5.15).

Units: lengths in the trace's unit; frequencies in cycles per that unit.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Optional, Sequence, Tuple

import numpy as np

from .image_quality import diffraction_transfer


def wavefront_from_fan(rho: Sequence[float], transverse: Sequence[float], n_sin_u: float) -> np.ndarray:
    """W(ρ) = n′sinU′ ∫₀^ρ δ dρ along a fan, by the trapezium rule from ρ = 0, at the given ρ (any order).

    Args:
        rho: relative pupil coordinates in [−1, 1], at least two, all different.
        transverse: the transverse aberration at each, along the fan's direction.
        n_sin_u: the image space's n′sinU′, signed as the marginal ray's slope.

    Raises:
        ValueError: fewer than two points, lists of different lengths, repeated ρ, or ρ outside [−1, 1].
    """
    r, d = np.asarray(rho, dtype=float), np.asarray(transverse, dtype=float)
    if r.ndim != 1 or r.size < 2 or r.shape != d.shape:
        raise ValueError("a fan needs at least two points, one transverse aberration each")
    if np.any(np.abs(r) > 1.0 + 1e-12):
        raise ValueError("relative pupil coordinates lie in [-1, 1]")
    order = np.argsort(r)
    rs, ds = r[order], d[order]
    if np.any(np.diff(rs) == 0.0):
        raise ValueError("each point of the fan needs its own pupil coordinate")
    cum = np.concatenate([[0.0], np.cumsum(0.5 * (ds[1:] + ds[:-1]) * np.diff(rs))])
    at0 = np.interp(0.0, rs, cum)
    out = np.empty_like(r)
    out[order] = float(n_sin_u) * (cum - at0)
    return out


def equal_area_rings(n: int) -> Tuple[np.ndarray, np.ndarray]:
    """The relative pupil coordinates (x, y) of n rings: ring k (1 … n) between radii (k − 1)/n and k/n, cut into
    2k − 1 segments of equal area on each half (x ≥ 0 and its mirror), each ray at its segment's mid-area radius
    and mid angle. Every ray stands for the same area; 2n² rays.

    Raises:
        ValueError: n < 1.
    """
    n = int(n)
    if n < 1:
        raise ValueError(f"at least one ring, got {n}")
    xs, ys = [], []
    for k in range(1, n + 1):
        r = math.sqrt(((k - 1) ** 2 + k ** 2) / 2.0) / n
        m = 2 * k - 1
        for j in range(m):
            a = -math.pi / 2 + (j + 0.5) * math.pi / m
            xs += [r * math.cos(a), -r * math.cos(a)]
            ys += [r * math.sin(a), r * math.sin(a)]
    return np.array(xs), np.array(ys)


def geometric_mtf(deltas: Sequence[float], frequencies: Sequence[float], *, weights: Optional[Sequence[float]] = None,
                  cutoff: Optional[float] = None) -> np.ndarray:
    """|Σ w exp(−2πi f δ)| / Σ w at each frequency, times the aberration-free MTF at f/cutoff when ``cutoff`` is
    given. A constant in δ (where the image is centred) does not change it.

    Args:
        deltas: each ray's transverse position along the frequency's direction (y: tangential, x: sagittal).
        frequencies: cycles per unit of ``deltas``.
        weights: each ray's weight (equal when None, as for `equal_area_rings`).
        cutoff: 2NA/λ; None leaves out the diffraction factor.

    Raises:
        ValueError: no rays, weights of another length or not positive in sum, or a cutoff that is not positive.
    """
    d = np.asarray(deltas, dtype=float)
    if d.size == 0:
        raise ValueError("no rays")
    w = np.ones_like(d) if weights is None else np.asarray(weights, dtype=float)
    if w.shape != d.shape or w.sum() <= 0.0:
        raise ValueError("one positive weight per ray")
    f = np.atleast_1d(np.asarray(frequencies, dtype=float))
    phase = np.exp(-2j * np.pi * np.outer(f, d - d.mean()))
    out = np.abs(phase @ w) / w.sum()
    if cutoff is not None:
        if cutoff <= 0.0:
            raise ValueError("the cutoff must be positive")
        out = out * np.array([diffraction_transfer(x / cutoff) for x in f])
    return out


def conrady_delta_w(dn: Sequence[float], chief_lengths: Sequence[float], ray_lengths) -> np.ndarray:
    """δW = Σ δn (D_chief − D): the change of the wavefront from one wavelength to another, from the geometric
    path in each space of one wavelength's trace.

    Args:
        dn: each space's index change between the two wavelengths.
        chief_lengths: the chief ray's path in each space.
        ray_lengths: the other rays' paths, one row per ray (or one ray), a column per space.

    Raises:
        ValueError: lengths that do not match the spaces.
    """
    n = np.asarray(dn, dtype=float)
    c = np.asarray(chief_lengths, dtype=float)
    r = np.atleast_2d(np.asarray(ray_lengths, dtype=float))
    if c.shape != n.shape or r.shape[1] != n.size:
        raise ValueError("one index change and one path per space")
    return (c[None, :] - r) @ n


def relative_partial_dispersion(n_d: float, n_F: float, n_C: float) -> float:
    """p = (n_F − n_d)/(n_F − n_C).

    Raises:
        ValueError: n_F = n_C.
    """
    if n_F == n_C:
        raise ValueError("no dispersion between F and C")
    return (n_F - n_d) / (n_F - n_C)


def secondary_spectrum_power(K: float, v1: float, v2: float, p1: float, p2: float) -> float:
    """δK_{d−F} = K(p₁ − p₂)/(V₁ − V₂): the power change from d to F of a thin achromat corrected for C and F.

    Raises:
        ValueError: equal V numbers.
    """
    if v1 == v2:
        raise ValueError("equal V numbers cannot make an achromat")
    return K * (p1 - p2) / (v1 - v2)


__all__ = ["conrady_delta_w", "equal_area_rings", "geometric_mtf", "relative_partial_dispersion",
           "secondary_spectrum_power", "wavefront_from_fan"]
