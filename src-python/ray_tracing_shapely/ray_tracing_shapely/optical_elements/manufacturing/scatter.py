"""
Python-specific module: surface scatter and coatings of a moulded optic, from Schaub's stray-light chapter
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
PYTHON-SPECIFIC MODULE: scatter and coatings (`C-MFG-13`)
===============================================================================
A moulded face is as rough as its mould, and it scatters. Schaub (Molded
Optics, section 3.4.2) models a polished face with the **Harvey** BSDF

    BSDF = b0 [1 + (|sin θi - sin θs| / l)^2]^(s/2)            (eq. 3.24)

where b0 is the peak, l the roll-off (typically 0.01 rad) and s the slope
(-2 to -3 for most optical faces). From an RMS roughness σ, the total
integrated scatter of a refracting face of index n at wavelength λ is

    TIS = [2π (n - 1) σ / λ]^2                                  (eq. 3.28)

(n = -1 for a mirror), and b0 follows from it and l, s (eq. 3.26, eq. 3.27
for s = -2): `harvey_b0`. Schaub's worked example, a 40 Å moulded face at
0.45 µm, n = 1.5354, l = 0.01, s = -1.5, gives b0 = 0.07906 sr^-1 and
TIS = 0.0894 %; with s = -2.5 it gives b0 = 0.79062 sr^-1. Both are checked
(`C-MFG-13`).

**Not the ABg form.** Non-sequential tracers, Optiland's `HarveyShackBSDF`
among them, evaluate b0 / (1 + (|β - β0| / l0)^g) with g > 0. With the same
peak and the same far slope (`abg_from_harvey`: l0 = l, g = -s), the two
agree far from the specular direction and at it, and differ near the
roll-off, where much of the scatter is: by 1.19 times at |β - β0| = l for
s = -1.5. They are the same only for s = -2. The conversion reports its
largest ratio and both TIS values, so that Schaub's coefficients are not
passed on as if they were ABg ones.

**Coatings** (section 3.5.6.1): the simplest model of an AR coating raises a
face's transmittance from 96 % to 99 % in the visible. A glass edge with the
``"ar"`` finish (a designed element's `set_finish`) reflects a
quarter of its Fresnel share, which is that model at normal incidence.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict

import numpy as np

from .sourced import Constant, ManufacturingError

_SCHAUB = "Schaub, Molded Optics, section 3.4.2.3"

#: Schaub section 3.5.6.1: an uncoated face's transmittance in the visible.
UNCOATED_TRANSMISSION = Constant("uncoated_transmission", 0.96, "1",
                                 "Schaub, Molded Optics, section 3.5.6.1: 'changing the transmittance from 96% to "
                                 "99%' models an AR coating in the visible", "cited")

#: Schaub section 3.5.6.1: an AR-coated face's transmittance in the visible.
AR_TRANSMISSION = Constant("ar_transmission", 0.99, "1", UNCOATED_TRANSMISSION.source, "cited")

#: Schaub section 3.4.2.3: the typical roll-off of a polished face.
HARVEY_L_TYPICAL = Constant("harvey_l", 0.01, "rad", f"{_SCHAUB}: 'a typical value of l is 0.01 rad'", "cited")

#: Schaub section 3.4.2.3: the roughness of an optical face, from to.
ROUGHNESS_RANGE_A = Constant("roughness", (10.0, 50.0), "Å",
                             f"{_SCHAUB}: 'typically varies from 10 to 50 Angstroms'", "cited")


def tis(sigma_angstrom: float, wavelength_um: float, n: float) -> float:
    """The total integrated scatter of a rough face (Schaub eq. 3.28): [2π (n - 1) σ / λ]^2.

    Args:
        sigma_angstrom: The RMS roughness σ, in Å.
        wavelength_um: The wavelength λ, in µm.
        n: The face's index (-1 for a mirror).
    """
    if sigma_angstrom < 0 or wavelength_um <= 0:
        raise ManufacturingError(f"σ ≥ 0 and λ > 0, got σ = {sigma_angstrom!r} Å, λ = {wavelength_um!r} µm")
    return (2.0 * math.pi * (n - 1.0) * sigma_angstrom * 1e-4 / wavelength_um) ** 2


def _check(l: float, s: float) -> None:
    if l <= 0:
        raise ManufacturingError(f"the roll-off l is positive, got {l!r}")
    if s > 0:
        raise ManufacturingError(f"Schaub's Harvey slope s is zero or negative (-2 to -3 for a polished face), got {s!r}")


def _harvey_integral(l: float, s: float) -> float:
    """∫ [1 + (β/l)^2]^(s/2) 2π β dβ over β in [0, 1]: TIS per unit b0 (the hemisphere at normal incidence)."""
    if abs(s + 2.0) < 1e-12:
        return math.pi * l * l * math.log(1.0 + 1.0 / (l * l))
    return 2.0 * math.pi * ((l * l + 1.0) ** ((s + 2.0) / 2.0) - (l * l) ** ((s + 2.0) / 2.0)) / ((s + 2.0) * l ** s)


def harvey_b0(tis_value: float, l: float, s: float) -> float:
    """The Harvey peak b0 (sr^-1) that scatters ``tis_value`` (Schaub eq. 3.26; eq. 3.27 for s = -2)."""
    _check(l, s)
    return float(tis_value) / _harvey_integral(l, s)


def harvey_tis(b0: float, l: float, s: float) -> float:
    """The total integrated scatter of a Harvey BSDF (the inverse of `harvey_b0`)."""
    _check(l, s)
    return float(b0) * _harvey_integral(l, s)


def harvey_bsdf(beta: Any, b0: float, l: float, s: float) -> Any:
    """Schaub eq. 3.24 at |β - β0| = ``beta`` (|sin θi - sin θs|), in sr^-1."""
    _check(l, s)
    return b0 * (1.0 + (np.abs(beta) / l) ** 2) ** (s / 2.0)


def abg_bsdf(beta: Any, b0: float, l0: float, g: float) -> Any:
    """The ABg form non-sequential tracers evaluate: b0 / (1 + (|β - β0| / l0)^g)."""
    return b0 / (1.0 + (np.abs(beta) / l0) ** g)


@dataclass(frozen=True)
class AbgConversion:
    """Schaub's Harvey coefficients as ABg ones, and how far the two forms are apart.

    Attributes:
        b0, l0, g: The ABg coefficients (the same peak and the same far slope: l0 = l, g = -s).
        harvey: The Harvey coefficients converted, {"b0", "l", "s"}.
        max_ratio: The largest of Harvey / ABg and ABg / Harvey over |β - β0| in (0, 1].
        at_beta: Where it is.
        tis_harvey, tis_abg: Each form's TIS over the hemisphere at normal incidence (|β - β0| ≤ 1).
    """

    b0: float
    l0: float
    g: float
    harvey: Dict[str, float]
    max_ratio: float
    at_beta: float
    tis_harvey: float
    tis_abg: float

    def as_dict(self) -> Dict[str, Any]:
        return {"abg": {"b0": self.b0, "l0": self.l0, "g": self.g}, "harvey": dict(self.harvey),
                "max_ratio": self.max_ratio, "at_beta": self.at_beta,
                "tis": {"harvey": self.tis_harvey, "abg": self.tis_abg}}


def abg_from_harvey(b0: float, l: float, s: float, *, points: int = 20001) -> AbgConversion:
    """Schaub's Harvey coefficients as ABg ones (Optiland's ``HarveyShackBSDF(b0, l0, s)`` takes b0, l0, g).

    The same peak and far slope: l0 = l, g = -s. The two forms are the same only for s = -2; otherwise the
    result says how far apart they are, at most and in TIS, so the caller can decide.
    """
    _check(l, s)
    if s == 0:
        raise ManufacturingError("s = 0 is Lambertian: there is no ABg roll-off to match")
    beta = np.logspace(math.log10(l) - 4.0, 0.0, points)
    h, a = harvey_bsdf(beta, b0, l, s), abg_bsdf(beta, b0, l, -s)
    ratio = np.maximum(h / a, a / h)
    i = int(np.argmax(ratio))
    u = np.log(beta)
    radial = a * 2.0 * np.pi * beta * beta                               # dβ = β du
    tis_abg = float(np.sum(0.5 * (radial[1:] + radial[:-1]) * np.diff(u)) + abg_bsdf(0.0, b0, l, -s) * math.pi
                    * beta[0] ** 2)
    return AbgConversion(float(b0), float(l), float(-s), {"b0": float(b0), "l": float(l), "s": float(s)},
                         float(ratio[i]), float(beta[i]), harvey_tis(b0, l, s), tis_abg)


__all__ = ["AR_TRANSMISSION", "AbgConversion", "HARVEY_L_TYPICAL", "ROUGHNESS_RANGE_A", "UNCOATED_TRANSMISSION",
           "abg_bsdf", "abg_from_harvey", "harvey_b0", "harvey_bsdf", "harvey_tis", "tis"]
