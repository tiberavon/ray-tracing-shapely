"""
Python-specific module: radiometry -- a lens's image irradiance: E = pi t L u'^2, the T-number, cos^4, the uncoated transmission, and the relative illumination from measured power and the image's local scale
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
Image radiometry (Shannon, *The Art and Science of Optical Design*, §2.1.4)
===============================================================================
The closed forms a lens's image irradiance is first estimated by, and the
arithmetic that turns a measured power into a relative illumination:

- `image_irradiance(radiance, f_number, transmission)`: E′ = πtL u′² =
  πtL/(4F²) (eqs. 2.49, 2.125), for a Lambertian object and a lens meeting the
  sine condition; F the working F-number at the conjugate in use
  (`layout.working_f_number`).
- `t_number(f_number, transmission)`: F/√t (eq. 2.130).
- `cos4(theta_deg)`: the flat-field law E_θ = E₀cos⁴θ (eq. 2.131), with no
  vignetting, no pupil aberration and no distortion.
- `uncoated_transmission(indices)`: the product of the normal-incidence
  Fresnel transmissions 1 − ((n₁ − n₂)/(n₁ + n₂))² along a path through the
  media given in order, air first and last.
- `area_jacobian(angles_deg, heights)`: the image area per unit solid angle of
  the object at infinity, dA′/dΩ = y′(dy′/dθ)/sin θ from the real chief ray's
  height y′(θ), and (dy′/dθ)² on the axis. Distortion changes it; for
  y′ = f tan θ it is f²/cos³θ.
- `illumination_from_power(powers, jacobians)`: the relative illumination
  (P/P₀)(J₀/J): the power a lens passes from a parallel beam of fixed
  cross-section at each field angle (its pupil's projected area, its
  vignetting and its transmission together), over the image area that field's
  solid angle covers. A distortion-free lens with an unvignetted pupil that
  foreshortens by cos θ gives cos⁴θ.

Photon radiometry of a black body (Kidger, *Fundamental Optical Design*,
§12.1), for a thermal imager that counts photons:

- `photon_emittance(wavelength_um, temperature_k)`: M = 2πc/[λ⁴(exp(c₂/λT) − 1)]
  (eq. 12.1), photons per second per cm² per cm of wavelength, c in cm/s and
  λ in cm, c₂ the second radiation constant.
- `photon_signal(wavelength_um, temperature_k)`: ∂M/∂T, the signal per kelvin
  of a scene against its background (eq. 12.2), M·x·eˣ/[(eˣ − 1)T] with
  x = c₂/λT.
- `band_photons(lo_um, hi_um, temperature_k, signal=False)`: M (or ∂M/∂T)
  over a band, by Simpson's rule: the total, photons per second per cm², and
  the mean per cm of wavelength. Two bands compare differently by the one and
  by the other: a wide band's total grows with its width.

Angles in degrees; lengths in any one unit; radiance and irradiance in any
consistent units. Only numpy.
===============================================================================
"""
from __future__ import annotations

import math
from typing import List, Sequence

import numpy as np

__all__ = ["LIGHT_SPEED_CM_S", "SECOND_RADIATION_CONSTANT_CM_K", "area_jacobian", "band_photons", "cos4",
           "illumination_from_power", "image_irradiance", "photon_emittance", "photon_signal", "t_number",
           "uncoated_transmission"]

#: The speed of light in vacuum, cm/s (exact).
LIGHT_SPEED_CM_S = 2.99792458e10
#: The second radiation constant c₂ = hc/k, cm·K (CODATA 2018).
SECOND_RADIATION_CONSTANT_CM_K = 1.438776877


def _transmission(t: float) -> float:
    if not 0.0 < t <= 1.0:
        raise ValueError(f"the transmission is in (0, 1], got {t}")
    return float(t)


def image_irradiance(radiance: float, f_number: float, transmission: float = 1.0) -> float:
    """E′ = πtL/(4F²) (eq. 2.125): the axial image irradiance of a Lambertian object of radiance ``radiance``
    through a lens of working F-number ``f_number`` and transmission ``transmission``.

    Raises:
        ValueError: a radiance below zero, an F-number not positive, a transmission outside (0, 1].
    """
    if radiance < 0.0:
        raise ValueError(f"the radiance must not be negative, got {radiance}")
    if not f_number > 0.0:
        raise ValueError(f"the F-number must be positive, got {f_number}")
    return math.pi * _transmission(transmission) * float(radiance) / (4.0 * float(f_number) ** 2)


def t_number(f_number: float, transmission: float) -> float:
    """The T-number F/√t (eq. 2.130): the F-number a perfectly transmitting lens would need for the same
    irradiance.

    Raises:
        ValueError: an F-number not positive or a transmission outside (0, 1].
    """
    if not f_number > 0.0:
        raise ValueError(f"the F-number must be positive, got {f_number}")
    return float(f_number) / math.sqrt(_transmission(transmission))


def cos4(theta_deg: float) -> float:
    """cos⁴θ (eq. 2.131).

    Raises:
        ValueError: |θ| of 90° or more.
    """
    if not abs(theta_deg) < 90.0:
        raise ValueError(f"the field angle must be under 90 deg, got {theta_deg}")
    return math.cos(math.radians(theta_deg)) ** 4


def uncoated_transmission(indices: Sequence[float]) -> float:
    """The product of the normal-incidence Fresnel transmissions through the media ``indices`` in order (air
    first and last for a lens in air; a cemented interface is a pair of glasses side by side).

    Raises:
        ValueError: fewer than two media, or an index below 1.
    """
    n = [float(v) for v in indices]
    if len(n) < 2:
        raise ValueError("at least two media make an interface")
    if any(v < 1.0 for v in n):
        raise ValueError(f"an index below 1: {n}")
    t = 1.0
    for a, b in zip(n, n[1:]):
        t *= 1.0 - ((a - b) / (a + b)) ** 2
    return t


def area_jacobian(angles_deg: Sequence[float], heights: Sequence[float]) -> List[float]:
    """dA′/dΩ at each angle, from the real chief ray's image heights at the angles (increasing, the first 0):
    y′(dy′/dθ)/sin θ, and (dy′/dθ)² at 0; dy′/dθ by second-order differences (θ in radians).

    Raises:
        ValueError: fewer than three angles, angles not increasing from 0, or heights not one per angle.
    """
    a = np.radians(np.asarray(angles_deg, dtype=float))
    y = np.asarray(heights, dtype=float)
    if a.size < 3:
        raise ValueError("at least three angles")
    if a[0] != 0.0 or np.any(np.diff(a) <= 0.0):
        raise ValueError("the angles must increase from 0")
    if y.shape != a.shape:
        raise ValueError(f"one height per angle ({a.size}), got {y.size}")
    dy = np.gradient(y, a, edge_order=2)
    out = np.empty_like(a)
    out[0] = dy[0] ** 2
    out[1:] = y[1:] * dy[1:] / np.sin(a[1:])
    return [float(v) for v in out]


def illumination_from_power(powers: Sequence[float], jacobians: Sequence[float]) -> List[float]:
    """The relative illumination at each field, (P/P₀)(J₀/J): ``powers`` passed from a parallel beam of one
    cross-section at each field angle, the first on the axis; ``jacobians`` the image area per solid angle there
    (`area_jacobian`).

    Raises:
        ValueError: lengths that differ, an axial power or a Jacobian not positive.
    """
    p = [float(v) for v in powers]
    j = [float(v) for v in jacobians]
    if len(p) != len(j) or not p:
        raise ValueError(f"one Jacobian per power: {len(p)} powers, {len(j)} Jacobians")
    if not p[0] > 0.0:
        raise ValueError("the axial power must be positive")
    if any(not v > 0.0 for v in j):
        raise ValueError("every Jacobian must be positive")
    return [(pi / p[0]) * (j[0] / ji) for pi, ji in zip(p, j)]


def _photon_args(wavelength_um: float, temperature_k: float) -> tuple:
    lam = float(wavelength_um)
    T = float(temperature_k)
    if not (lam > 0.0 and math.isfinite(lam)):
        raise ValueError(f"the wavelength must be positive and finite, got {wavelength_um} µm")
    if not (T > 0.0 and math.isfinite(T)):
        raise ValueError(f"the temperature must be positive and finite, got {temperature_k} K")
    lam_cm = lam * 1e-4
    return lam_cm, T, SECOND_RADIATION_CONSTANT_CM_K / (lam_cm * T)


def photon_emittance(wavelength_um: float, temperature_k: float) -> float:
    """A black body's photon emittance M = 2πc/[λ⁴(exp(c₂/λT) − 1)] (Kidger eq. 12.1): photons per second per cm²
    per cm of wavelength.

    Raises:
        ValueError: a wavelength or temperature not positive and finite.
    """
    lam_cm, _, x = _photon_args(wavelength_um, temperature_k)
    return 2.0 * math.pi * LIGHT_SPEED_CM_S / (lam_cm ** 4 * math.expm1(x))


def photon_signal(wavelength_um: float, temperature_k: float) -> float:
    """∂M/∂T, the photon signal per kelvin (Kidger eq. 12.2): M·x·eˣ/[(eˣ − 1)T], x = c₂/λT; photons per second
    per cm² per cm of wavelength per kelvin.

    Raises:
        ValueError: a wavelength or temperature not positive and finite.
    """
    _, T, x = _photon_args(wavelength_um, temperature_k)
    return photon_emittance(wavelength_um, temperature_k) * x * math.exp(x) / (math.expm1(x) * T)


def band_photons(lo_um: float, hi_um: float, temperature_k: float, *, signal: bool = False,
                 nodes: int = 401) -> dict:
    """M (or ∂M/∂T when ``signal``) over the band ``lo_um`` to ``hi_um``, by Simpson's rule on ``nodes`` points.

    Returns:
        ``total``: the integral over the band, photons per second per cm² (per kelvin for the signal);
        ``mean``: the total over the band's width, per cm of wavelength, as `photon_emittance` gives it.

    Raises:
        ValueError: a band not lo < hi, fewer than three nodes, or a temperature not positive.
    """
    lo, hi = float(lo_um), float(hi_um)
    if not (0.0 < lo < hi and math.isfinite(hi)):
        raise ValueError(f"a band runs from a positive lo to a larger hi, got {lo_um} to {hi_um} µm")
    n = int(nodes)
    if n < 3:
        raise ValueError(f"Simpson's rule needs at least three nodes, got {nodes}")
    if n % 2 == 0:
        n += 1
    f = photon_signal if signal else photon_emittance
    lam = np.linspace(lo, hi, n)
    v = np.array([f(w, temperature_k) for w in lam])
    h_cm = (hi - lo) * 1e-4 / (n - 1)
    total = h_cm / 3.0 * float(v[0] + v[-1] + 4.0 * v[1:-1:2].sum() + 2.0 * v[2:-1:2].sum())
    return {"total": total, "mean": total / ((hi - lo) * 1e-4)}
