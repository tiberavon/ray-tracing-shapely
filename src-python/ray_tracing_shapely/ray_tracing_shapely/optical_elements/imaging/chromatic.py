"""
Python-specific module: chromatic -- thin-lens constructions for colour and temperature: achromat, apochromat, athermal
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
Colour and temperature as thin-lens constructions (Sasián, *Introduction to Lens Design*, ch. 7, §8.2)
===============================================================================
Each construction is algebra on a few numbers per glass: n, the Abbe number
v, a partial dispersion P, and the opto-thermal coefficient γ. The bridge
reads them from the catalogue.

- `achromat_powers(phi, v1, v2)`: the element powers of a thin achromat,
  ρ₁ = v₁/(v₁ − v₂), ρ₂ = −v₂/(v₁ − v₂) (eqs. 7.8–7.10).
- `doublet_petzval_radius(...)`: its Petzval radius (eq. 8.3).
- `chromatic_focal_shift(powers, n_ref, n_at)`: a thin contact system's focal
  length at another wavelength, less the reference's.
- `secondary_spectrum(f, v1, v2, P1, P2)`: an achromat's focal shift at the
  wavelength of P, −f(P₁ − P₂)/(v₁ − v₂) (eq. 7.12). Zero when P₁ = P₂: the
  apochromat condition.
- `apochromat_rescale(f_A, sag_A, f_B, sag_B)`: the focal length doublet B
  must take so that its secondary spectrum cancels doublet A's (§7.4).
- `opto_thermal_coefficient(n, dn_dT, alpha)`: γ = (dn/dT)/(n − 1) − α (eq. 7.16).
- `doublet_opto_thermal(v1, g1, v2, g2)`: an achromat's γ (eq. 7.21);
  `athermal_focal_ratio(gA, gB)`: f_A/f_B = −γ_A/γ_B for an athermal pair
  of doublets (eq. 7.22).
- `achromatic_athermal_powers(phi, v, gamma)`: three thin lenses with power
  Φ, no colour and no thermal change of focus (§7.6).
- `band_abbe(n_mid, n_long, n_short)`: a material's V over any band,
  (n_mid − 1)/(n_short − n_long), as Kidger tabulates infrared materials
  (Tables 12.2, 12.3); `axial_colour_blur(height, v)`: the transverse axial
  colour h/V of a thin lens or a group of one material at the stop (eq. 12.3).

Secondary spectrum (Kidger, *Intermediate Optical Design*, ch. 5):

- `indices_from_partial(n_mid, v, p)`: the indices at the two ends of the
  band (n_F, n_C) from a glass's middle index, Abbe number and partial
  dispersion P = (n_mid − n_F)/(n_F − n_C), for a glass the catalogue no
  longer lists.
- `normal_line(v, ref_a, ref_b)`: P on the line through two glasses (v, P),
  Abbe's "normal" glasses; the offset of a glass's P from it is what a
  doublet's secondary spectrum depends on.
- `apochromat_triplet_powers(phi, v, p)`: three thin lenses in contact with
  power Φ, no primary colour and no secondary spectrum
  (Σφ/v = 0, Σφp/v = 0).
- `separated_colour_quadratic(a, b, d)`: d·a·b, the quadratic term in λ of
  K = K₁ + K₂ − dK₁K₂ when K₁ = aλ and K₂ = K₀ − bλ (McCarthy, eq. 5.8.3);
  Wynne's pair (K₂ = −K₁) is d·K₁².

**Sign.** A focal shift is f(λ) − f(λ_ref), so a positive one focuses longer.
P_λ = (n_λ − n_F)/(n_F − n_C), as the book defines it.
===============================================================================
"""
from __future__ import annotations

from typing import List, Sequence, Tuple

import numpy as np


def achromat_powers(phi: float, v1: float, v2: float) -> Tuple[float, float]:
    """The powers φ₁, φ₂ of a thin achromat of power Φ, from the elements' Abbe numbers (eqs. 7.8, 7.9).

    Raises:
        ValueError: equal Abbe numbers (no achromat).
    """
    if v1 == v2:
        raise ValueError("equal Abbe numbers: no thin achromat")
    return phi * v1 / (v1 - v2), -phi * v2 / (v1 - v2)


def doublet_petzval_radius(phi: float, v1: float, v2: float, n1: float, n2: float) -> float:
    """The Petzval radius of a thin achromat: 1/ρ = −Φ(v₁/n₁ − v₂/n₂)/(v₁ − v₂) (eq. 8.3)."""
    p1, p2 = achromat_powers(phi, v1, v2)
    return -1.0 / (p1 / n1 + p2 / n2)


def chromatic_focal_shift(powers: Sequence[float], n_ref: Sequence[float], n_at: Sequence[float]) -> float:
    """f(λ) − f(λ_ref) of thin lenses in contact: each power scales as (n(λ) − 1)/(n(λ_ref) − 1).

    Args:
        powers: the elements' powers at the reference wavelength.
        n_ref: their indices at the reference wavelength.
        n_at: their indices at λ.
    """
    phi_ref = float(sum(powers))
    phi_at = float(sum(p * (n - 1.0) / (r - 1.0) for p, r, n in zip(powers, n_ref, n_at)))
    return 1.0 / phi_at - 1.0 / phi_ref


def partial_dispersion(n_lambda: float, n_F: float, n_C: float) -> float:
    """P_λ = (n_λ − n_F)/(n_F − n_C)."""
    return (n_lambda - n_F) / (n_F - n_C)


def secondary_spectrum(f: float, v1: float, v2: float, P1: float, P2: float) -> float:
    """A thin achromat's focal shift at λ from its F (and C) focus: −f(P₁ − P₂)/(v₁ − v₂) (from eq. 7.12)."""
    return -f * (P1 - P2) / (v1 - v2)


def apochromat_rescale(f_A: float, sag_A: float, f_B: float, sag_B: float) -> float:
    """The focal length doublet B must take so that its secondary spectrum cancels doublet A's (§7.4).

    Each doublet's sag, its largest focal shift from its F and C focus, scales with its focal length: sag = −k f.
    Their powers then cancel the shift when φ_A k_A + φ_B k_B = 0.

    Args:
        f_A, sag_A: doublet A's focal length and the sag of its focal-shift curve, kept.
        f_B, sag_B: doublet B's, at the focal length its sag was found at.
    """
    if sag_A == 0.0:
        raise ValueError("doublet A has no secondary spectrum to cancel")
    return -f_A * f_A * sag_B / (f_B * sag_A)


def opto_thermal_coefficient(n: float, dn_dT: float, alpha: float) -> float:
    """γ = (dn/dT)/(n − 1) − α (eq. 7.16), with dn/dT relative to the surrounding air."""
    return dn_dT / (n - 1.0) - alpha


def band_abbe(n_mid: float, n_long: float, n_short: float) -> float:
    """A material's V over a band: (n_mid − 1)/(n_short − n_long), the indices at the band's middle, long and short
    wavelengths (in the visible n_d, n_C, n_F).

    Raises:
        ValueError: no dispersion across the band (n_short = n_long).
    """
    dn = float(n_short) - float(n_long)
    if dn == 0.0:
        raise ValueError("no dispersion across the band: V is infinite")
    return (float(n_mid) - 1.0) / dn


def axial_colour_blur(height: float, v: float) -> float:
    """The transverse axial colour across a band, δη′ = C₁/u′ = h²K/(u′V) = h/V (Kidger eq. 12.3), for a thin
    lens, or lenses of one material, at the stop: ``height`` the marginal ray's at the lens; the image's width
    between the band's two ends.

    Raises:
        ValueError: V zero.
    """
    if float(v) == 0.0:
        raise ValueError("V is zero")
    return abs(float(height)) / abs(float(v))


def doublet_opto_thermal(v1: float, g1: float, v2: float, g2: float) -> float:
    """The opto-thermal coefficient of a thin achromat, (v₁γ₁ − v₂γ₂)/(v₁ − v₂) (eq. 7.21); 0 when athermal."""
    return (v1 * g1 - v2 * g2) / (v1 - v2)


def athermal_focal_ratio(g_A: float, g_B: float) -> float:
    """f_A/f_B for two achromats whose combination is athermal: −γ_A/γ_B (eq. 7.22)."""
    return -g_A / g_B


def achromatic_athermal_powers(phi: float, v: Sequence[float], gamma: Sequence[float]) -> List[float]:
    """The powers of three thin lenses: total Φ, Σφ/v = 0 (no colour), Σφγ = 0 (no thermal focus) (§7.6).

    Raises:
        ValueError: not three lenses, or a singular system (the glasses cannot do both).
    """
    if len(v) != 3 or len(gamma) != 3:
        raise ValueError("three lenses: three Abbe numbers and three opto-thermal coefficients")
    A = np.array([[1.0, 1.0, 1.0], [1.0 / v[0], 1.0 / v[1], 1.0 / v[2]], [float(g) for g in gamma]])
    try:
        return [float(x) for x in np.linalg.solve(A, [phi, 0.0, 0.0])]
    except np.linalg.LinAlgError:
        raise ValueError("these glasses cannot make a thin lens both achromatic and athermal") from None


def indices_from_partial(n_mid: float, v: float, p: float) -> Tuple[float, float]:
    """(n_F, n_C) of a glass from its middle index, Abbe number and P = (n_mid − n_F)/(n_F − n_C).

    With D = n_F − n_C = (n_mid − 1)/v: n_F = n_mid − pD and n_C = n_F − D.

    Raises:
        ValueError: v zero.
    """
    if float(v) == 0.0:
        raise ValueError("V is zero")
    D = (float(n_mid) - 1.0) / float(v)
    n_F = float(n_mid) - float(p) * D
    return n_F, n_F - D


def normal_line(v: float, ref_a: Tuple[float, float], ref_b: Tuple[float, float]) -> float:
    """P at Abbe number v on the straight line through two glasses ``ref_a``, ``ref_b`` given as (v, P).

    Raises:
        ValueError: the two glasses have the same Abbe number.
    """
    (va, pa), (vb, pb) = ref_a, ref_b
    if va == vb:
        raise ValueError("the two glasses have the same Abbe number: no line")
    return pa + (float(v) - va) * (pb - pa) / (vb - va)


def apochromat_triplet_powers(phi: float, v: Sequence[float], p: Sequence[float]) -> List[float]:
    """The powers of three thin lenses in contact: total Φ, Σφ/v = 0 and Σφp/v = 0 (no primary colour and no
    secondary spectrum at the wavelength of p).

    Raises:
        ValueError: not three glasses, or three glasses on one line in the (v, P) plane (no apochromat).
    """
    if len(v) != 3 or len(p) != 3:
        raise ValueError("three lenses: three Abbe numbers and three partial dispersions")
    A = np.array([[1.0, 1.0, 1.0], [1.0 / x for x in v], [pi / vi for pi, vi in zip(p, v)]], dtype=float)
    if abs(np.linalg.det(A)) < 1e-12 * max(1.0, float(np.abs(A).max()) ** 3):
        raise ValueError("the three glasses lie on one line in the (V, P) plane: no apochromat")
    return [float(x) for x in np.linalg.solve(A, [phi, 0.0, 0.0])]


def separated_colour_quadratic(a: float, b: float, d: float) -> float:
    """The quadratic coefficient in λ of K = K₁ + K₂ − dK₁K₂ for K₁ = aλ, K₂ = K₀ − bλ: d·a·b.

    Positive for positive a, b and d: of the opposite sign to an achromat's secondary spectrum. Two doublets with
    K₂ = −K₁ = −aλ (b = a) give d·a².
    """
    return float(d) * float(a) * float(b)


__all__ = ["achromat_powers", "achromatic_athermal_powers", "apochromat_rescale", "athermal_focal_ratio",
           "chromatic_focal_shift", "doublet_opto_thermal", "doublet_petzval_radius", "opto_thermal_coefficient",
           "partial_dispersion", "secondary_spectrum", "band_abbe", "axial_colour_blur",
           "indices_from_partial", "normal_line", "apochromat_triplet_powers", "separated_colour_quadratic"]
