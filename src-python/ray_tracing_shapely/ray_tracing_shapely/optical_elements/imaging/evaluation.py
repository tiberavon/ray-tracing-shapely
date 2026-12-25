"""
Python-specific module: evaluation -- how good an image is: the Airy pattern, the Strehl ratio, the MTF, resolving power and depth of focus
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
Image evaluation (Sasián, *Introduction to Lens Design*, chapter 9, Appendix 5)
===============================================================================
The closed forms a lens's image is measured against, and the image quality its
wave coefficients give before any real ray is traced:

- `airy_intensity(rho)` and `airy_encircled_energy(rho)`: the aberration-free
  point image of a circular pupil (eq. 9.1), ρ in units of λ·F/#;
  `airy_zero(k)`: its k-th dark ring (1.22, 2.23, 3.24); `airy_radius_um`.
- `strehl_from_rms(sigma)` (Shack, eq. 9.2) and `rms_for_strehl(R)`;
  `wavefront_rms(W, H, remove_tilt, remove_focus)`: the RMS of the primary
  wavefront at field H (eq. 9.3), with the tilt (the image point's shift) and
  the focus taken out or kept; `aberration_for_rms(term, sigma)` and
  `aberration_for_strehl(term, R)`: how much of one aberration alone gives
  that RMS or Strehl ratio (Table 9.1, at Maréchal's λ/14).
- `resolving_power` and `depth_of_focus` (eqs. 9.4, 9.5);
  `numerical_aperture(f_number)`.
- `cutoff_frequency`, `diffraction_mtf` (eqs. 9.10, 9.11) and
  `nyquist_frequency`: the MTF of an aberration-free lens and what a sensor's
  pixels can recover (§17.1).
- `sine_condition_offence`: a real ray's departure from the sine condition
  (eq. A5.2; A5.5 for an object at infinity).

Wave coefficients are in waves, with the book's sign and the keys of
`structural.SeidelSums.wave_coefficients` (W220 = W220P + W222/2). Lengths are
in µm where a wavelength is, frequencies in line pairs per mm.

Only numpy: the Bessel functions are their integrals, summed by the trapezoid
rule, which converges geometrically for a periodic integrand.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Mapping, Optional

import numpy as np

#: Rayleigh's two-point criterion, k₁ in eq. 9.4: the peak of one image on the first zero of the other.
RAYLEIGH_K1 = 0.61
#: λ/4 of defocus tolerated, k₂ in eq. 9.5.
QUARTER_WAVE_K2 = 0.5
#: Below this Strehl ratio Shack's exponential (eq. 9.2) no longer approximates the peak (§9.1).
SHACK_VALID_MIN = 0.1
#: The Strehl ratio from which a lens is called diffraction limited (§9.1).
DIFFRACTION_LIMITED_STREHL = 0.8

#: Maréchal's criterion, λ/14 RMS: the "σ_W ≅ 0.07λ" of a diffraction-limited lens (§9.1). Shack's formula gives it
#: R = 0.818; Maréchal's own, 1 − (2πσ)², gives 0.80.
MARECHAL_RMS = 1.0 / 14.0

#: The primary terms of the wavefront, as `wavefront_rms` reads them.
PRIMARY_TERMS = ("W020", "W040", "W131", "W222", "W220", "W311")


def bessel_j(n: int, x: float) -> float:
    """The Bessel function of the first kind J_n(x), integer n ≥ 0: (1/2π)∫cos(nτ − x sin τ)dτ over a period."""
    if n < 0:
        raise ValueError(f"the order is a whole number ≥ 0, got {n}")
    m = 64 + 2 * int(abs(x)) + 2 * n
    tau = np.arange(m) * (2.0 * math.pi / m)
    return float(np.mean(np.cos(n * tau - x * np.sin(tau))))


def airy_intensity(rho: float) -> float:
    """The Airy pattern A(ρ) = (2J₁(πρ)/(πρ))², 1 at its centre (eq. 9.1); ρ in units of λ·F/#."""
    v = math.pi * abs(rho)
    if v < 1e-12:
        return 1.0
    return (2.0 * bessel_j(1, v) / v) ** 2


def airy_encircled_energy(rho: float) -> float:
    """The share of the Airy pattern's energy within radius ρ (units of λ·F/#): 1 − J₀(πρ)² − J₁(πρ)²."""
    v = math.pi * abs(rho)
    return 1.0 - bessel_j(0, v) ** 2 - bessel_j(1, v) ** 2


def airy_zero(k: int = 1) -> float:
    """The radius of the Airy pattern's k-th dark ring, in units of λ·F/# (1.22, 2.23, 3.24 for k = 1, 2, 3).

    Raises:
        ValueError: k below 1.
    """
    if k < 1:
        raise ValueError(f"the dark rings are counted from 1, got {k}")
    lo, hi = k + 0.15, k + 0.3          # the k-th zero of J₁(πρ) lies near k + 0.22
    flo = bessel_j(1, math.pi * lo)
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        fm = bessel_j(1, math.pi * mid)
        if (fm > 0.0) == (flo > 0.0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def airy_radius_um(wavelength_um: float, f_number: float, k: int = 1) -> float:
    """The radius of the Airy pattern's k-th dark ring, µm: ρ_k·λ·F/# (1.22 λF/# for the first)."""
    return airy_zero(k) * wavelength_um * f_number


def strehl_from_rms(sigma_waves: float) -> float:
    """The Strehl ratio from the wavefront's RMS, in waves: R = exp(−(2πσ)²) (Shack, eq. 9.2).

    The approximation holds while R ≥ `SHACK_VALID_MIN` (§9.1).
    """
    return math.exp(-(2.0 * math.pi * sigma_waves) ** 2)


def rms_for_strehl(R: float) -> float:
    """The wavefront RMS, in waves, that gives Strehl ratio R by Shack's formula (0.0752 waves for R = 0.8).

    Raises:
        ValueError: R outside (0, 1].
    """
    if not 0.0 < R <= 1.0:
        raise ValueError(f"a Strehl ratio is in (0, 1], got {R}")
    return math.sqrt(-math.log(R)) / (2.0 * math.pi)


def _w(W: Mapping[str, float], key: str) -> float:
    return float(W.get(key, 0.0))


def wavefront_rms(W: Mapping[str, float], H: float = 1.0, *, remove_tilt: bool = True,
                  remove_focus: bool = False) -> float:
    """The RMS of the primary wavefront at normalised field H, in W's unit (eq. 9.3, eq. 4.21).

    Its five parts are the focus (all that varies as ρ²: W020, W040's share, the field curvature), spherical
    aberration about it, astigmatism about it, the tilt (the image point's shift from the chief ray: coma's share
    and distortion) and coma about it. ``remove_tilt`` measures about the image's best point, as a Strehl ratio
    does (a tilt moves the peak, it does not lower it); ``remove_focus`` measures at the best focus as well.
    With neither, it is √(`field_curves.wavefront_variance`).

    Raises:
        ValueError: an unknown term in ``W``.
    """
    unknown = sorted(set(W) - set(PRIMARY_TERMS) - {"W220P"})
    if unknown:
        raise ValueError(f"unknown wave terms {unknown}; the primary ones are {list(PRIMARY_TERMS)}")
    H2 = H * H
    focus = _w(W, "W020") + _w(W, "W040") + (_w(W, "W220") + 0.5 * _w(W, "W222")) * H2
    tilt = 2.0 / 3.0 * _w(W, "W131") * abs(H) + _w(W, "W311") * H2 * abs(H)
    var = (_w(W, "W040") ** 2 / 180.0 + _w(W, "W222") ** 2 * H2 * H2 / 24.0 + _w(W, "W131") ** 2 * H2 / 72.0
           + (0.0 if remove_focus else focus ** 2 / 12.0) + (0.0 if remove_tilt else 0.25 * tilt ** 2))
    return math.sqrt(var)


def aberration_for_rms(term: str, sigma_waves: float = MARECHAL_RMS, H: float = 1.0, *,
                       remove_tilt: bool = True, remove_focus: bool = False) -> float:
    """How much of ``term`` alone, in waves, makes the wavefront's RMS ``sigma_waves`` at field H (Table 9.1 at
    λ/14 and H = 1). The RMS is linear in a single coefficient.

    Raises:
        ValueError: an unknown term, a negative RMS, or a term that leaves no RMS as read (W311 with the tilt
            removed, any field term on axis).
    """
    if term not in PRIMARY_TERMS:
        raise ValueError(f"term is one of {list(PRIMARY_TERMS)}, got {term!r}")
    if sigma_waves < 0.0:
        raise ValueError(f"an RMS is ≥ 0, got {sigma_waves}")
    per_wave = wavefront_rms({term: 1.0}, H, remove_tilt=remove_tilt, remove_focus=remove_focus)
    if per_wave == 0.0:
        raise ValueError(f"{term} alone leaves no wavefront error at H = {H} as read "
                         f"(remove_tilt={remove_tilt}, remove_focus={remove_focus})")
    return sigma_waves / per_wave


def aberration_for_strehl(term: str, R: float = DIFFRACTION_LIMITED_STREHL, H: float = 1.0, *,
                          remove_tilt: bool = True, remove_focus: bool = False) -> float:
    """How much of ``term`` alone, in waves, gives Strehl ratio R at field H by Shack's formula (`rms_for_strehl`).

    Raises:
        ValueError: as `aberration_for_rms`, or R outside (0, 1].
    """
    return aberration_for_rms(term, rms_for_strehl(R), H, remove_tilt=remove_tilt, remove_focus=remove_focus)


def numerical_aperture(f_number: float, n: float = 1.0) -> float:
    """The image-space numerical aperture of a lens working at F/# in a medium of index n: n/(2F/#)."""
    if f_number <= 0.0:
        raise ValueError(f"an F-number is positive, got {f_number}")
    return n / (2.0 * f_number)


def resolving_power(wavelength_um: float, NA: float, k1: float = RAYLEIGH_K1) -> float:
    """The smallest separation of two resolved points, µm: k₁λ/NA (eq. 9.4; Rayleigh's k₁ = 0.61)."""
    return k1 * wavelength_um / NA


def depth_of_focus(wavelength_um: float, NA: float, n: float = 1.0, k2: float = QUARTER_WAVE_K2) -> float:
    """The half-depth of focus, µm: the focus may move ± k₂nλ/NA² (eq. 9.5; k₂ = 0.5 for λ/4 of defocus)."""
    return k2 * n * wavelength_um / (NA * NA)


def cutoff_frequency(wavelength_um: float, f_number: float) -> float:
    """The highest spatial frequency an aberration-free lens images, lp/mm: 2NA/λ = 1/(λF/#) (eq. 9.11)."""
    return 1.0 / (wavelength_um * 1e-3 * f_number)


def diffraction_mtf(frequency: float, wavelength_um: float, f_number: float) -> float:
    """The MTF of an aberration-free lens with a circular pupil at ``frequency`` lp/mm (eqs. 9.10, 9.11): 0 beyond
    the cut-off."""
    x = abs(frequency) / cutoff_frequency(wavelength_um, f_number)
    if x >= 1.0:
        return 0.0
    psi = math.acos(x)
    return 2.0 / math.pi * (psi - math.cos(psi) * math.sin(psi))


def nyquist_frequency(pixel_um: float) -> float:
    """The highest frequency a sensor of square pixels recovers, lp/mm: 1/(2 × pixel) (§17.1)."""
    if pixel_um <= 0.0:
        raise ValueError(f"a pixel is larger than 0, got {pixel_um}")
    return 1.0 / (2.0 * pixel_um * 1e-3)


def sine_condition_offence(sin_U_image: float, u_image: float, sin_U_object: Optional[float] = None,
                           u_object: Optional[float] = None) -> float:
    """A real marginal ray's offence against the sine condition, (sin U′/u′)(u/sin U) − 1 (eq. A5.2).

    ``u`` are the paraxial slopes of the ray of the same pupil height, ``U`` the real ray's angles. For an object at
    infinity leave the object's pair out: then sin U/u → 1 and the condition is sin U′/u′ = 1 (eq. A5.5). Zero for
    an aplanatic lens free of spherical aberration; its sign and size say how far the lens is from aplanatic.

    Raises:
        ValueError: only one of the object's pair given, or a zero paraxial slope.
    """
    if (sin_U_object is None) != (u_object is None):
        raise ValueError("give both of the object's sin U and u, or neither (an object at infinity)")
    if u_image == 0.0 or (sin_U_object is not None and sin_U_object == 0.0):
        raise ValueError("the slopes must not be zero: the ray is the marginal ray, not the axis")
    ratio = 1.0 if sin_U_object is None else u_object / sin_U_object
    return sin_U_image / u_image * ratio - 1.0


__all__ = ["DIFFRACTION_LIMITED_STREHL", "MARECHAL_RMS", "PRIMARY_TERMS", "QUARTER_WAVE_K2", "RAYLEIGH_K1", "SHACK_VALID_MIN",
           "aberration_for_rms", "aberration_for_strehl", "airy_encircled_energy", "airy_intensity", "airy_radius_um", "airy_zero",
           "bessel_j", "cutoff_frequency", "depth_of_focus", "diffraction_mtf", "numerical_aperture",
           "nyquist_frequency", "resolving_power", "rms_for_strehl", "sine_condition_offence", "strehl_from_rms",
           "wavefront_rms"]
