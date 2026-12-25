"""
Python-specific module: thin_doublet -- the thin achromatic doublet's structural coefficients and its aplanatic shapes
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
The thin achromatic doublet (Sasián, *Introduction to Lens Design*, §8.1, Table 8.1)
===============================================================================
Two thin lenses in contact, stop at the doublet. The element powers are the
achromat's (`chromatic.achromat_powers`). Each element is shaped by its own
shape factor X_i and works at its own conjugate factor Y_i.

- `element_conjugates(Y, rho1, rho2)`: Y₁ = (Y − ρ₂)/ρ₁, Y₂ = (Y + ρ₁)/ρ₂.
- `thin_doublet(...)`: the doublet's σ_I … σ_V, σ_L, σ_T (Table 8.1).
- `aplanatic_doublets(...)`: the shapes (X₁, X₂) with σ_I = σ_II = 0. Coma
  is linear in the shapes and spherical aberration quadratic, so a glass
  order has at most two solutions. Crown first and flint first give the
  book's four (Figure 8.1).
- `doublet_curvatures(...)`: the four curvatures of a solution.
- `cemented_partner(...)`: the second element's shape that cements it to the
  first (equal inner curvatures).
- `cemented_doublet(...)`: the coma-free cemented achromat of two glasses. A
  cemented doublet has one free shape, so its coma can always be corrected
  and its spherical aberration is what the glasses leave (Kidger §8.2).
- `zero_spherical_crown_indices(...)`: for a flint and a crown V, the crown
  indices at which the coma-free cemented doublet also has no spherical
  aberration: the locus of crown glasses for an aplanatic cemented doublet
  (Kidger, Fig. 8.2).

**Equation 8.2.** The book prints Y₂ = (Y − ρ₁)/ρ₂. Following the marginal
ray through two thin lenses in contact gives Y₂ = (Y + ρ₁)/ρ₂. With the
printed form, the second element of an objective (Y = 1) would see a
collimated beam, (1 − ρ₁)/ρ₂ = 1. The bridge's tests check the derived form
against Optiland's trace.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Tuple

from .chromatic import achromat_powers
from .structural import Structural, thin_lens, thin_lens_constants, thin_lens_curvatures


def element_conjugates(Y: float, rho1: float, rho2: float) -> Tuple[float, float]:
    """The elements' conjugate factors in a thin doublet working at Y: ((Y − ρ₂)/ρ₁, (Y + ρ₁)/ρ₂)."""
    return (Y - rho2) / rho1, (Y + rho1) / rho2


def thin_doublet(n1: float, v1: float, X1: float, n2: float, v2: float, X2: float, Y: float = 1.0) -> Structural:
    """The structural coefficients of a thin achromat, stop at the doublet (Table 8.1).

    Args:
        n1, v1, X1: the first element's index, Abbe number and shape factor.
        n2, v2, X2: the second's.
        Y: the doublet's conjugate factor (1 for an object at infinity).
    """
    rho1, rho2 = achromat_powers(1.0, v1, v2)
    Y1, Y2 = element_conjugates(Y, rho1, rho2)
    e1, e2 = thin_lens(n1, X1, Y1), thin_lens(n2, X2, Y2)
    return Structural(sigma_I=rho1 ** 3 * e1.sigma_I + rho2 ** 3 * e2.sigma_I,
                      sigma_II=rho1 ** 2 * e1.sigma_II + rho2 ** 2 * e2.sigma_II,
                      sigma_III=rho1 + rho2, sigma_IV=rho1 / n1 + rho2 / n2, sigma_V=0.0,
                      sigma_L=rho1 / v1 + rho2 / v2, sigma_T=0.0)


@dataclass(frozen=True)
class AplanaticDoublet:
    """A thin achromat with no spherical aberration and no coma: its glasses' numbers and shapes."""

    n1: float
    v1: float
    X1: float
    n2: float
    v2: float
    X2: float
    Y: float = 1.0

    @property
    def rho(self) -> Tuple[float, float]:
        return achromat_powers(1.0, self.v1, self.v2)

    def structural(self) -> Structural:
        return thin_doublet(self.n1, self.v1, self.X1, self.n2, self.v2, self.X2, self.Y)


def aplanatic_doublets(n1: float, v1: float, n2: float, v2: float, Y: float = 1.0) -> List[AplanaticDoublet]:
    """The thin achromats of this glass order with σ_I = σ_II = 0, the one with the smaller |X₁| first.

    Returns an empty list when spherical aberration cannot be corrected with these glasses.
    """
    rho1, rho2 = achromat_powers(1.0, v1, v2)
    Y1, Y2 = element_conjugates(Y, rho1, rho2)
    k1, k2 = thin_lens_constants(n1), thin_lens_constants(n2)
    # σ_II = 0 gives X₂ = a + b X₁.
    a = (rho1 ** 2 * k1["F"] * Y1 + rho2 ** 2 * k2["F"] * Y2) / (rho2 ** 2 * k2["E"])
    b = -(rho1 ** 2 * k1["E"]) / (rho2 ** 2 * k2["E"])
    # σ_I = ρ₁³(A₁X₁² − B₁X₁Y₁ + C₁Y₁² + D₁) + ρ₂³(A₂X₂² − B₂X₂Y₂ + C₂Y₂² + D₂) = 0, a quadratic in X₁.
    q2 = rho1 ** 3 * k1["A"] + rho2 ** 3 * k2["A"] * b * b
    q1 = -rho1 ** 3 * k1["B"] * Y1 + rho2 ** 3 * (2 * k2["A"] * a * b - k2["B"] * Y2 * b)
    q0 = (rho1 ** 3 * (k1["C"] * Y1 * Y1 + k1["D"])
          + rho2 ** 3 * (k2["A"] * a * a - k2["B"] * Y2 * a + k2["C"] * Y2 * Y2 + k2["D"]))
    disc = q1 * q1 - 4 * q2 * q0
    if disc < 0:
        return []
    roots = sorted({(-q1 + s * math.sqrt(disc)) / (2 * q2) for s in (1.0, -1.0)}, key=abs)
    return [AplanaticDoublet(n1, v1, X1, n2, v2, a + b * X1, Y) for X1 in roots]


def doublet_curvatures(phi: float, d: "AplanaticDoublet | CementedDoublet") -> Tuple[float, float, float, float]:
    """The four curvatures of a thin doublet of power Φ (aplanatic or cemented): the first element's two, then the
    second's."""
    rho1, rho2 = d.rho
    return (*thin_lens_curvatures(rho1 * phi, d.n1, d.X1), *thin_lens_curvatures(rho2 * phi, d.n2, d.X2))


def cemented_partner(n1: float, v1: float, n2: float, v2: float, X1: float) -> float:
    """The second element's shape X₂ that cements it to a first of shape X₁: the first's back curvature
    ρ₁(X₁ − 1)/(2(n₁ − 1)) equal to the second's front ρ₂(X₂ + 1)/(2(n₂ − 1)), the powers the achromat's."""
    rho1, rho2 = achromat_powers(1.0, v1, v2)
    g = rho1 * (n2 - 1.0) / (rho2 * (n1 - 1.0))
    return g * (X1 - 1.0) - 1.0


@dataclass(frozen=True)
class CementedDoublet:
    """A thin cemented achromat with no coma: its glasses' numbers and shapes, and the spherical aberration they
    leave (``structural().sigma_I``)."""

    n1: float
    v1: float
    X1: float
    n2: float
    v2: float
    X2: float
    Y: float = 1.0

    @property
    def rho(self) -> Tuple[float, float]:
        return achromat_powers(1.0, self.v1, self.v2)

    def structural(self) -> Structural:
        return thin_doublet(self.n1, self.v1, self.X1, self.n2, self.v2, self.X2, self.Y)


def cemented_doublet(n1: float, v1: float, n2: float, v2: float, Y: float = 1.0) -> CementedDoublet:
    """The coma-free thin cemented achromat of these glasses, in this order: σ_II = 0 and the inner curvatures
    equal, both linear in X₁, so there is one solution.

    Raises:
        ValueError: glasses for which cementing and coma fix no shape (parallel conditions).
    """
    rho1, rho2 = achromat_powers(1.0, v1, v2)
    Y1, Y2 = element_conjugates(Y, rho1, rho2)
    k1, k2 = thin_lens_constants(n1), thin_lens_constants(n2)
    g = rho1 * (n2 - 1.0) / (rho2 * (n1 - 1.0))
    # σ_II = ρ₁²(E₁X₁ − F₁Y₁) + ρ₂²(E₂X₂ − F₂Y₂) with X₂ = g(X₁ − 1) − 1.
    den = rho1 ** 2 * k1["E"] + rho2 ** 2 * k2["E"] * g
    if abs(den) < 1e-15:
        raise ValueError("cementing and zero coma do not fix a shape for these glasses")
    X1 = (rho1 ** 2 * k1["F"] * Y1 + rho2 ** 2 * k2["F"] * Y2 + rho2 ** 2 * k2["E"] * (g + 1.0)) / den
    return CementedDoublet(n1, v1, X1, n2, v2, cemented_partner(n1, v1, n2, v2, X1), Y)


def zero_spherical_crown_indices(v1: float, n2: float, v2: float, *, Y: float = 1.0,
                                 bracket: Tuple[float, float] = (1.43, 2.05), samples: int = 400) -> List[float]:
    """The crown indices n₁ in ``bracket`` at which the coma-free cemented doublet (crown V₁ first, then the flint
    n₂, V₂) has σ_I = 0: a scan for changes of sign, each refined by bisection. Empty when there is none.

    Raises:
        ValueError: a bracket that does not lie above 1 and increase.
    """
    lo, hi = float(bracket[0]), float(bracket[1])
    if not 1.0 < lo < hi:
        raise ValueError(f"the bracket must lie above 1 and increase, got {bracket}")

    def f(n1: float) -> float:
        return cemented_doublet(n1, v1, n2, v2, Y).structural().sigma_I

    grid = [lo + (hi - lo) * k / samples for k in range(samples + 1)]
    vals = [f(x) for x in grid]
    roots = []
    for a, b, fa, fb in zip(grid, grid[1:], vals, vals[1:]):
        if fa == 0.0:
            roots.append(a)
        elif fa * fb < 0.0:
            for _ in range(80):
                m = 0.5 * (a + b)
                fm = f(m)
                if fa * fm <= 0.0:
                    b = m
                else:
                    a, fa = m, fm
            roots.append(0.5 * (a + b))
    return roots


__all__ = ["AplanaticDoublet", "CementedDoublet", "aplanatic_doublets", "cemented_doublet", "cemented_partner",
           "doublet_curvatures", "element_conjugates", "thin_doublet", "zero_spherical_crown_indices"]
