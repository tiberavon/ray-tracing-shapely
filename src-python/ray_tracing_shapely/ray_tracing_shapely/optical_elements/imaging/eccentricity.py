"""
Python-specific module: eccentricity -- the chief ray from the marginal ray, the stop shift and the conjugate shift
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
The eccentricity, the stop shift and the conjugate shift (Kidger, *Fundamental Optical Design*, §2.9, §6.3, §6.10-6.11; Wynne 1952)
===============================================================================
Two paraxial rays describe a system: the marginal ray (y, u) and the chief ray
(ȳ, ū). Their ratio at a surface, 𝒦E = ȳ/y, is the **eccentricity** E. It is
zero at the stop and changes from surface to surface by a step that depends on
the marginal ray alone:

    E_{i+1} − E_i = d / (n′ y_i y_{i+1})

So the chief ray follows from the marginal ray without being traced, and a
stop moved to another surface changes E by the same amount everywhere: the
stop shift S̄ = Δȳ/y = 𝒦ΔE of `SeidelSums.stop_shifted`.

- `eccentricity(surfaces)`: E at each surface.
- `chief_from_eccentricity(surfaces, thicknesses, stop, invariant)`: the chief
  ray from the marginal ray, with E = 0 at the stop.
- `stop_shift_to(surfaces, stop)`: the S̄ that moves the stop to a surface.
- `wynne_pupil_sums(surfaces)`: the pupil's Seidel sums from the image's,
  by Wynne's relations: S̄_I = Σ(ȳ/y)[S_V − 𝒦Āȳ cΔ(1/n)], S̄_II = S_V + 𝒦ΣΔ(ū²),
  S̄_III = S_III + 𝒦ΣΔ(uū), S̄_IV = S_IV, S̄_V = S_II + 𝒦ΣΔ(u²).
- `conjugate_shifted(surfaces, kappa)`: the sums after the object moves so that
  the marginal ray becomes y + κȳ (the chief ray kept), by Wynne's
  conjugate-shift equations: a polynomial in κ with the pupil's spherical
  aberration S̄_I as its last coefficient. `shift_marginal` makes the moved
  rays, for the sums by a fresh summation: the second route.
- `conjugate_shift_for_object(surfaces, object_distance)`: the κ that moves
  the object to a distance before the first surface.

**Sign.** The core's (Welford's, as `pupils.seidel_terms`), with
𝒦 = nūy − nuȳ. Kidger writes H = −𝒦, so his E is −E, his H dE is 𝒦 dE, and
his −Hδ(·) is +𝒦Δ(·). His H̄ΔĒ in the conjugate-shift equations is κ.
===============================================================================
"""
from __future__ import annotations

import math
from typing import List, Sequence

from .pupils import lagrange_invariant, pupil_seidel_sums, seidel_terms, ubar_prime
from .stress import ParaxialSurface
from .structural import SeidelSums


def _needs_heights(surfaces: Sequence[ParaxialSurface]) -> None:
    if not surfaces:
        raise ValueError("no surfaces")
    for i, s in enumerate(surfaces):
        if s.y == 0.0:
            raise ValueError(f"surface {i}: the marginal ray crosses the axis there, so E is not defined")


def eccentricity(surfaces: Sequence[ParaxialSurface]) -> List[float]:
    """E = ȳ/(𝒦y) at each surface (Kidger's E is minus this, his H being −𝒦).

    Raises:
        ValueError: no surfaces, a marginal ray height of zero, or no field (𝒦 = 0).
    """
    _needs_heights(surfaces)
    K = lagrange_invariant(surfaces)
    if K == 0.0:
        raise ValueError("the invariant is zero: there is no field")
    return [s.ybar / (K * s.y) for s in surfaces]


def chief_from_eccentricity(surfaces: Sequence[ParaxialSurface], thicknesses: Sequence[float], stop: int,
                            invariant: float) -> List[ParaxialSurface]:
    """The surfaces with the chief ray made from the marginal ray: E = 0 at the stop, the steps
    d/(n′ y_i y_{i+1}) from it, ȳ = 𝒦Ey and ū = (𝒦/n + uȳ)/y. The chief ray already in ``surfaces`` is not read.

    Args:
        surfaces: the marginal ray at each surface (as `stress.ParaxialSurface`).
        thicknesses: from each surface to the next, ``len(surfaces) - 1`` of them.
        stop: the stop surface, counted from 0.
        invariant: 𝒦 = nūy − nuȳ, which sets the field.

    Raises:
        ValueError: the wrong number of thicknesses, a stop outside the surfaces, or a marginal ray height of zero.
    """
    _needs_heights(surfaces)
    k = len(surfaces)
    if len(thicknesses) != k - 1:
        raise ValueError(f"{k} surfaces need {k - 1} thicknesses")
    if not 0 <= stop < k:
        raise ValueError(f"the stop is surface {stop}, outside 0..{k - 1}")
    K = float(invariant)
    E = [0.0] * k
    for i in range(stop, k - 1):
        s = surfaces[i]
        E[i + 1] = E[i] + thicknesses[i] / (s.n_prime * s.y * surfaces[i + 1].y)
    for i in range(stop, 0, -1):
        s = surfaces[i - 1]
        E[i - 1] = E[i] - thicknesses[i - 1] / (s.n_prime * s.y * surfaces[i].y)
    out = []
    for s, e in zip(surfaces, E):
        yb = K * e * s.y
        out.append(ParaxialSurface(c=s.c, n=s.n, n_prime=s.n_prime, y=s.y, u=s.u, u_prime=s.u_prime, ybar=yb,
                                   ubar=(K / s.n + s.u * yb) / s.y))
    return out


def stop_shift_to(surfaces: Sequence[ParaxialSurface], stop: int) -> float:
    """S̄ = 𝒦ΔE = −ȳ/y at the new stop: the stop shift that moves the stop to surface ``stop``.

    Raises:
        ValueError: a stop outside the surfaces, or a marginal ray height of zero there.
    """
    if not 0 <= stop < len(surfaces):
        raise ValueError(f"the stop is surface {stop}, outside 0..{len(surfaces) - 1}")
    s = surfaces[stop]
    if s.y == 0.0:
        raise ValueError(f"surface {stop}: the marginal ray crosses the axis there")
    return -s.ybar / s.y


def _delta_terms(surfaces: Sequence[ParaxialSurface]):
    du2 = duub = dub2 = 0.0
    for s in surfaces:
        ub2 = ubar_prime(s)
        du2 += s.u_prime ** 2 - s.u ** 2
        duub += s.u_prime * ub2 - s.u * s.ubar
        dub2 += ub2 ** 2 - s.ubar ** 2
    return du2, duub, dub2


def wynne_pupil_sums(surfaces: Sequence[ParaxialSurface]) -> SeidelSums:
    """The pupil's Seidel sums S̄_I … S̄_V from the image's terms, by Wynne's relations (see the module).
    `pupils.pupil_seidel_sums` gives the same by exchanging the rays.

    Raises:
        ValueError: no surfaces, or a marginal ray height of zero (S̄_I needs ȳ/y).
    """
    _needs_heights(surfaces)
    K = lagrange_invariant(surfaces)
    terms = seidel_terms(surfaces)
    s1 = 0.0
    for s, t in zip(surfaces, terms):
        Ab = s.n * s.ubar + s.n * s.ybar * s.c
        s1 += (s.ybar / s.y) * (t.S_V - K * Ab * s.ybar * s.c * (1.0 / s.n_prime - 1.0 / s.n))
    S = _summed(terms)
    du2, duub, dub2 = _delta_terms(surfaces)
    return SeidelSums(S_I=s1, S_II=S.S_V + K * dub2, S_III=S.S_III + K * duub, S_IV=S.S_IV,
                      S_V=S.S_II + K * du2)


def _summed(terms: Sequence[SeidelSums]) -> SeidelSums:
    a = [0.0] * 7
    for t in terms:
        for j, v in enumerate(t.as_tuple()):
            a[j] += v
    return SeidelSums(*a)


def conjugate_shifted(surfaces: Sequence[ParaxialSurface], kappa: float) -> SeidelSums:
    """S_I … S_V after the object moves so that the marginal ray becomes y + κȳ, the chief ray kept (Wynne's
    conjugate-shift equations; Kidger eqs. 6.111-6.115 with H̄ΔĒ = κ and −Hδ = 𝒦Δ):

    - S_I + κ[4S_II + 𝒦Δ(u²)] + κ²[6S_III + 3𝒦Δ(uū) + 2S_IV] + κ³[4S_V + 3𝒦Δ(ū²)] + κ⁴S̄_I
    - S_II + κ[3S_III + S_IV + 𝒦Δ(uū)] + κ²[3S_V + 2𝒦Δ(ū²)] + κ³S̄_I
    - S_III + κ[2S_V + 𝒦Δ(ū²)] + κ²S̄_I
    - S_IV
    - S_V + κS̄_I

    The Δ terms are summed over the surfaces; S̄_I is the pupil's spherical aberration. The chromatic sums are
    not moved (0 in the result).

    Raises:
        ValueError: no surfaces.
    """
    if not surfaces:
        raise ValueError("no surfaces")
    K = lagrange_invariant(surfaces)
    S = _summed(seidel_terms(surfaces))
    p1 = pupil_seidel_sums(surfaces).S_I
    du2, duub, dub2 = (K * x for x in _delta_terms(surfaces))
    t = float(kappa)
    return SeidelSums(
        S_I=(S.S_I + t * (4 * S.S_II + du2) + t * t * (6 * S.S_III + 3 * duub + 2 * S.S_IV)
             + t ** 3 * (4 * S.S_V + 3 * dub2) + t ** 4 * p1),
        S_II=S.S_II + t * (3 * S.S_III + S.S_IV + duub) + t * t * (3 * S.S_V + 2 * dub2) + t ** 3 * p1,
        S_III=S.S_III + t * (2 * S.S_V + dub2) + t * t * p1,
        S_IV=S.S_IV,
        S_V=S.S_V + t * p1)


def shift_marginal(surfaces: Sequence[ParaxialSurface], kappa: float) -> List[ParaxialSurface]:
    """The surfaces with the marginal ray y + κȳ, u + κū (the chief ray kept): the rays after a conjugate shift.
    The invariant does not change."""
    t = float(kappa)
    return [ParaxialSurface(c=s.c, n=s.n, n_prime=s.n_prime, y=s.y + t * s.ybar, u=s.u + t * s.ubar,
                            u_prime=s.u_prime + t * ubar_prime(s), ybar=s.ybar, ubar=s.ubar) for s in surfaces]


def conjugate_shift_for_object(surfaces: Sequence[ParaxialSurface], object_distance: float) -> float:
    """The κ that moves the axial object to ``object_distance`` before the first surface (``math.inf``: to
    infinity): the moved marginal ray, y + κȳ, is zero there.

    Raises:
        ValueError: no surfaces, or the chief ray crossing the axis at that plane (the object would be at the
            entrance pupil).
    """
    if not surfaces:
        raise ValueError("no surfaces")
    s = surfaces[0]
    if math.isinf(object_distance):
        y, yb = s.u, s.ubar
    else:
        L = float(object_distance)
        y, yb = s.y - L * s.u, s.ybar - L * s.ubar
    if yb == 0.0:
        raise ValueError("the object would sit at the entrance pupil, where the chief ray crosses the axis")
    return -y / yb


__all__ = ["chief_from_eccentricity", "conjugate_shift_for_object", "conjugate_shifted", "eccentricity",
           "shift_marginal", "stop_shift_to", "wynne_pupil_sums"]
