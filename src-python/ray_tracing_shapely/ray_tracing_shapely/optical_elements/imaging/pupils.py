"""
Python-specific module: pupils -- pupil aberrations from a lens's first-order rays (Sasián, chapter 13, Appendix 2)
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
Pupil aberrations (Sasián, *Introduction to Lens Design*, chapter 13 and Appendix 2)
===============================================================================
The entrance and exit pupils are images of each other, and that image has
aberrations of its own: pupil spherical aberration, coma, astigmatism, field
curvature and distortion. They are read two ways here, from the same paraxial
rays (`stress.ParaxialSurface`):

- `seidel_sums(surfaces)`: the image Seidel sums surface by surface
  (Tables A1.1, A1.2), the chromatic sums too when the index changes are
  given; `seidel_terms(surfaces)` keeps each surface's terms apart.
- `exchanged(surfaces)`: the surfaces with the marginal and the chief ray
  exchanged, the rays of the pupil's own imaging. `pupil_seidel_sums` is
  `seidel_sums` of them: W̄040 = S̄_I/8, W̄131 = S̄_II/2, W̄222 = S̄_III/2,
  W̄220 = (S̄_III + S̄_IV)/4, W̄311 = S̄_V/2; `pupil_coefficients(surfaces,
  wavelength_um)` in waves, `pupil_coefficients_mm(surfaces)` as lengths.
- `pupil_from_image(W, K, ...)`: the same coefficients from the image ones
  and the slopes in object and image space (Table A2.1). W̄040 has no image
  partner among the primary coefficients (it is the image function's W400).
- `pupil_chromatic(surfaces, dn, dn_prime)`: C̄_L = ΣĀȳΔ(δn/n) and
  C̄_T = ΣAȳΔ(δn/n) (Table A2.2 prints C̄_T with C̄_L's summand; the exchange
  of the rays gives this one).
- `relative_illumination(H, ubar, W131_bar, K)`: eq. 13.6.

Sign: the book's (Table A1.1; a positive thin lens has positive spherical
aberration). Lengths in the rays' unit; waves for rays in mm, the wavelength
in µm (``wavelength_um``, checked as `structural.wavelength_mm` does). Slopes follow n′u′ = nu − yφ; Δ{x} is x in image space less x in
object space.
===============================================================================
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .stress import ParaxialSurface
from .structural import SeidelSums, wavelength_mm

#: The pupil coefficients, by name, and the image coefficients each is tied to by Table A2.1 (W̄040: none).
PUPIL_TERMS = ("W040", "W131", "W222", "W220", "W311")


def ubar_prime(s: ParaxialSurface) -> float:
    """The chief ray's slope after the surface: n′ū′ = nū − ȳ c (n′ − n)."""
    return (s.n * s.ubar - s.ybar * s.c * (s.n_prime - s.n)) / s.n_prime


def lagrange_invariant(surfaces: Sequence[ParaxialSurface]) -> float:
    """𝒦 = nūy − nuȳ (Table A1.2), at the first surface.

    Raises:
        ValueError: no surfaces.
    """
    if not surfaces:
        raise ValueError("no surfaces")
    s = surfaces[0]
    return s.n * s.ubar * s.y - s.n * s.u * s.ybar


def seidel_terms(surfaces: Sequence[ParaxialSurface], *, dn: Optional[Sequence[float]] = None,
                 dn_prime: Optional[Sequence[float]] = None) -> List[SeidelSums]:
    """Each surface's Seidel terms S_I … S_V (Table A1.1, book sign), and C_L, C_T when ``dn`` and ``dn_prime``
    (each surface's index change across the wavelengths, before and after it) are given. `seidel_sums` adds them.

    Raises:
        ValueError: ``dn`` without ``dn_prime``, or either not one per surface.
    """
    _check_dn(surfaces, dn, dn_prime)
    K = lagrange_invariant(surfaces)
    out: List[SeidelSums] = []
    for i, s in enumerate(surfaces):
        A = s.n * s.u + s.n * s.y * s.c
        Ab = s.n * s.ubar + s.n * s.ybar * s.c
        du = s.u_prime / s.n_prime - s.u / s.n
        P = s.c * (1.0 / s.n_prime - 1.0 / s.n)
        cl = ct = 0.0
        if dn is not None:
            d = dn_prime[i] / s.n_prime - dn[i] / s.n
            cl, ct = A * s.y * d, Ab * s.y * d
        out.append(SeidelSums(-A * A * s.y * du, -A * Ab * s.y * du, -Ab * Ab * s.y * du, -K * K * P,
                              -Ab * (Ab * Ab * (1.0 / s.n_prime ** 2 - 1.0 / s.n ** 2) * s.y
                                     - (K + Ab * s.y) * s.ybar * P), cl, ct))
    return out


def seidel_sums(surfaces: Sequence[ParaxialSurface], *, dn: Optional[Sequence[float]] = None,
                dn_prime: Optional[Sequence[float]] = None) -> SeidelSums:
    """The Seidel sums S_I … S_V (Table A1.1, book sign), and C_L, C_T when ``dn`` and ``dn_prime`` (each
    surface's index change across the wavelengths, before and after it) are given: `seidel_terms` added.

    Raises:
        ValueError: ``dn`` without ``dn_prime``, or either not one per surface.
    """
    s1 = s2 = s3 = s4 = s5 = cl = ct = 0.0
    for t in seidel_terms(surfaces, dn=dn, dn_prime=dn_prime):
        s1 += t.S_I
        s2 += t.S_II
        s3 += t.S_III
        s4 += t.S_IV
        s5 += t.S_V
        cl += t.C_L
        ct += t.C_T
    return SeidelSums(s1, s2, s3, s4, s5, cl, ct)


def exchanged(surfaces: Sequence[ParaxialSurface]) -> List[ParaxialSurface]:
    """The surfaces with the marginal and chief rays exchanged: the rays of the pupil's imaging, whose marginal
    ray is the chief ray (from the pupil's centre to the field's edge) and whose chief ray is the marginal ray."""
    return [ParaxialSurface(c=s.c, n=s.n, n_prime=s.n_prime, y=s.ybar, u=s.ubar, u_prime=ubar_prime(s), ybar=s.y,
                            ubar=s.u) for s in surfaces]


def pupil_seidel_sums(surfaces: Sequence[ParaxialSurface]) -> SeidelSums:
    """The pupil's Seidel sums S̄_I … S̄_V: `seidel_sums` of the `exchanged` rays."""
    return seidel_sums(exchanged(surfaces))


def pupil_coefficients(surfaces: Sequence[ParaxialSurface], wavelength_um: float) -> Dict[str, float]:
    """W̄040, W̄131, W̄222, W̄220, W̄311 from the exchanged rays, in waves of ``wavelength_um`` (µm; rays in mm).

    Raises:
        ValueError: a wavelength that is not light in µm (`structural.wavelength_mm`).
    """
    w = pupil_seidel_sums(surfaces).wave_coefficients(wavelength_um)
    return {k: w[k] for k in PUPIL_TERMS}


def pupil_coefficients_mm(surfaces: Sequence[ParaxialSurface]) -> Dict[str, float]:
    """W̄040, W̄131, W̄222, W̄220, W̄311 from the exchanged rays, as lengths in the rays' unit."""
    w = pupil_seidel_sums(surfaces).wave_coefficients_mm()
    return {k: w[k] for k in PUPIL_TERMS}


def slopes(surfaces: Sequence[ParaxialSurface]) -> Dict[str, float]:
    """The marginal and chief rays' slopes in object space (``u``, ``ubar``) and image space (``u_prime``,
    ``ubar_prime``)."""
    first, last = surfaces[0], surfaces[-1]
    return {"u": first.u, "ubar": first.ubar, "u_prime": last.u_prime, "ubar_prime": ubar_prime(last)}


def pupil_from_image(W: Dict[str, float], K: float, *, u: float, ubar: float, u_prime: float, ubar_prime: float,
                     wavelength_um: Optional[float] = None) -> Dict[str, float]:
    """W̄131, W̄222, W̄220, W̄311 from the image coefficients ``W`` (W131, W222, W220, W311) and the slopes in object
    and image space (Table A2.1); ``W`` and the result in waves of ``wavelength_um`` (µm, 𝒦 in mm), or lengths in
    𝒦's unit when it is None:

        W̄131 = W311 + ½𝒦Δ{ū²},  W̄222 = W222 + ½𝒦Δ{uū},  W̄220 = W220 + ¼𝒦Δ{uū},  W̄311 = W131 + ½𝒦Δ{u²}.

    The slopes are reduced (n·u) where the media differ; a lens in air reads them as they are.

    Raises:
        ValueError: a wavelength that is not light in µm (`structural.wavelength_mm`).
    """
    k = K if wavelength_um is None else K / wavelength_mm(wavelength_um)
    d_ubar2 = ubar_prime ** 2 - ubar ** 2
    d_uubar = u_prime * ubar_prime - u * ubar
    d_u2 = u_prime ** 2 - u ** 2
    return {"W131": W["W311"] + 0.5 * k * d_ubar2, "W222": W["W222"] + 0.5 * k * d_uubar,
            "W220": W["W220"] + 0.25 * k * d_uubar, "W311": W["W131"] + 0.5 * k * d_u2}


def pupil_chromatic(surfaces: Sequence[ParaxialSurface], dn: Sequence[float],
                    dn_prime: Sequence[float]) -> Dict[str, float]:
    """The pupil's chromatic sums C̄_L = Σ Ā ȳ Δ(δn/n) and C̄_T = Σ A ȳ Δ(δn/n) (Table A2.2, its C̄_T read from the
    exchange of the rays), and δW̄020 = C̄_L/2, δW̄111 = C̄_T, in lengths.

    Raises:
        ValueError: as `seidel_sums`.
    """
    s = seidel_sums(exchanged(surfaces), dn=dn, dn_prime=dn_prime)
    return {"C_L": s.C_L, "C_T": s.C_T, "dW020": s.C_L / 2.0, "dW111": s.C_T}


def relative_illumination(H: float, ubar: float, W131_bar: float, K: float) -> float:
    """RI(H) = 1 − (2ū² − 4W̄131/𝒦) H² (eq. 13.6): the illumination at the fractional field ``H`` relative to the
    axis, from the chief ray's slope and the pupil coma (W̄131 and 𝒦 in the same length unit).

    Raises:
        ValueError: 𝒦 = 0 (no field).
    """
    if K == 0.0:
        raise ValueError("𝒦 = 0: a lens with no field has no relative illumination to read")
    return 1.0 - (2.0 * ubar * ubar - 4.0 * W131_bar / K) * H * H


def _check_dn(surfaces: Sequence[ParaxialSurface], dn: Optional[Sequence[float]],
              dn_prime: Optional[Sequence[float]]) -> None:
    if (dn is None) != (dn_prime is None):
        raise ValueError("give both dn and dn_prime, or neither")
    if dn is not None and not (len(dn) == len(dn_prime) == len(surfaces)):
        raise ValueError(f"one dn and one dn_prime per surface: {len(surfaces)} surfaces, "
                         f"{len(dn)} and {len(dn_prime)} given")


__all__ = ["PUPIL_TERMS", "exchanged", "lagrange_invariant", "pupil_chromatic", "pupil_coefficients", "pupil_coefficients_mm",
           "pupil_from_image", "pupil_seidel_sums", "relative_illumination", "seidel_sums", "seidel_terms", "slopes",
           "ubar_prime"]

