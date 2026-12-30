"""
Python-specific module: structural -- structural aberration coefficients, the thin lens, stop shifting and systems of thin components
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
Structural aberration coefficients (Sasián, *Introduction to Lens Design*, ch. 4 and App. 3)
===============================================================================
The primary aberrations of a lens split into two parts. One part is a few
first-order numbers: the power Φ, the marginal ray height y_P at the principal
planes, and the Lagrange invariant 𝒦. The other part is the **structural
coefficients** σ_I … σ_V, σ_L and σ_T, which depend only on the lens's
structure: its glass, its shape and the conjugates it works at. Not on the
field, the speed or the scale. That is what makes them a design tool: a lens
is chosen by its structure first, then scaled (Sasián Table 4.1).

- `Structural`: the seven coefficients; `.seidel_sums(...)` gives the Seidel
  sums (Table A3.1); `.stop_shifted(S̄σ)` moves the stop (Table A3.2).
- `SeidelSums`: S_I … S_V, C_L, C_T; `.wave_coefficients(wavelength_um)`
  gives W040, W131, W222, W220, W311 (and W220P, δW020, δW111) in waves
  (Table A1.1), `.wave_coefficients_mm()` the same as lengths;
  `.stop_shifted(S̄)` (Table A1.4). `wavelength_mm(wavelength_um)` converts
  a wavelength after checking it is light in µm (`WAVELENGTH_RANGE_UM`).
- `thin_lens(n, X, Y)`: a thin lens in air, stop at the lens (Table A3.6), from
  its shape factor X and conjugate factor Y; `thin_lens_curvatures`,
  `shape_factor`, `conjugate_factor` (and from a component's ray slopes) and
  the special shapes of Table 4.3.
- `reflecting_surface(K, Y)`: a mirror in air (Table A3.4).
- `combine(...)`: a system of k thin components (Table A3.7).
- `stop_shift_parameter`, `stop_shift_from_pupil`, `pupil_from_stop_shift`:
  the stop-shift parameter S̄σ from rays or from the pupil's distance.

**Sign.** The book's: a positive thin lens has positive σ_I and positive
spherical aberration W040. Optiland's own Seidel sums carry the opposite sign.

**Units.** The sums are lengths in the lens's unit. In waves they need that
unit to be mm: the wavelength is given in µm (``wavelength_um``) and a value
that is not light in µm (nm, mm) is refused, since it would give waves a
thousand times off with no error. A lens in another unit: take
`wave_coefficients_mm()` and divide by the wavelength in that unit.

**Two notes on the tables.** In Table A3.5 the thin-lens curvatures read
c₁ = Φ(X + 1)/(2n − 1). Only 2(n − 1) gives c₁ − c₂ = Φ/(n − 1), so
`thin_lens_curvatures` uses 2(n − 1). In Table A3.2 the n of
S̄σ = Φs̄ / ((Y − 1)Φs̄ − 2n) is the object space's index, not the lens's:
read so, it gives §4.2's stop at r₂/n.
===============================================================================
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Dict, List, Optional, Sequence, Tuple


#: The wavelengths `wavelength_mm` takes, µm: in nm (100 to 20000) or in mm (0.0001 to 0.02) none of them falls inside.
WAVELENGTH_RANGE_UM = (0.1, 20.0)


def wavelength_mm(wavelength_um: float) -> float:
    """A wavelength in µm as mm, after checking it is light in µm.

    Raises:
        ValueError: a value outside `WAVELENGTH_RANGE_UM` (a wavelength in nm or in mm, or none at all).
    """
    lo, hi = WAVELENGTH_RANGE_UM
    w = float(wavelength_um)
    if not lo <= w <= hi:
        raise ValueError(f"wavelength_um is in µm, {lo:g} to {hi:g}, got {w:g}: 587.6 nm is 0.5876, not 587.6 or "
                         "0.0005876; for lengths use wave_coefficients_mm()")
    return w * 1e-3


@dataclass(frozen=True)
class SeidelSums:
    """The Seidel sums S_I … S_V and the chromatic sums C_L, C_T, in the book's sign (Table A1.1)."""

    S_I: float
    S_II: float
    S_III: float
    S_IV: float
    S_V: float
    C_L: float = 0.0
    C_T: float = 0.0

    def wave_coefficients_mm(self) -> Dict[str, float]:
        """The wave coefficients as lengths, in the sums' unit (mm for a lens in mm).

        W040 = S_I/8, W131 = S_II/2, W222 = S_III/2, W220 = (S_III + S_IV)/4 (it holds half of W222), W311 = S_V/2,
        W220P = S_IV/4 (the Petzval part alone, already inside W220), δW020 = C_L/2, δW111 = C_T.
        """
        return self._coefficients(1.0)

    def wave_coefficients(self, wavelength_um: float) -> Dict[str, float]:
        """The wave coefficients in waves of ``wavelength_um`` (µm), for sums in mm (see `wave_coefficients_mm`).

        Raises:
            ValueError: a wavelength that is not light in µm (`WAVELENGTH_RANGE_UM`): 587.6 nm is 0.5876.
        """
        return self._coefficients(1.0 / wavelength_mm(wavelength_um))

    def _coefficients(self, k: float) -> Dict[str, float]:
        return {"W040": k * self.S_I / 8, "W131": k * self.S_II / 2, "W222": k * self.S_III / 2,
                "W220": k * (self.S_III + self.S_IV) / 4, "W311": k * self.S_V / 2, "W220P": k * self.S_IV / 4,
                "dW020": k * self.C_L / 2, "dW111": k * self.C_T}

    def stop_shifted(self, S_bar: float) -> "SeidelSums":
        """The sums after moving the stop, by S̄ = Δȳ/y at any surface (Table A1.4)."""
        s = float(S_bar)
        return SeidelSums(
            S_I=self.S_I,
            S_II=self.S_II + s * self.S_I,
            S_III=self.S_III + 2 * s * self.S_II + s * s * self.S_I,
            S_IV=self.S_IV,
            S_V=self.S_V + s * (self.S_IV + 3 * self.S_III) + 3 * s * s * self.S_II + s ** 3 * self.S_I,
            C_L=self.C_L,
            C_T=self.C_T + s * self.C_L)

    def as_tuple(self) -> Tuple[float, ...]:
        return tuple(getattr(self, f.name) for f in fields(self))


@dataclass(frozen=True)
class Structural:
    """The structural aberration coefficients σ_I … σ_V, σ_L, σ_T of a lens or a system (book sign)."""

    sigma_I: float
    sigma_II: float
    sigma_III: float
    sigma_IV: float
    sigma_V: float
    sigma_L: float = 0.0
    sigma_T: float = 0.0

    def seidel_sums(self, *, y_p: float, phi: float, K: float) -> SeidelSums:
        """The Seidel sums, the pupils at the principal planes (Table A3.1).

        Args:
            y_p: the marginal ray's height at the principal planes.
            phi: the power Φ.
            K: the Lagrange invariant 𝒦 = n ū y − n u ȳ.
        """
        y2 = y_p * y_p
        return SeidelSums(S_I=0.25 * y2 * y2 * phi ** 3 * self.sigma_I,
                          S_II=0.5 * K * y2 * phi * phi * self.sigma_II,
                          S_III=K * K * phi * self.sigma_III,
                          S_IV=K * K * phi * self.sigma_IV,
                          S_V=2 * K ** 3 * self.sigma_V / y2,
                          C_L=y2 * phi * self.sigma_L,
                          C_T=2 * K * self.sigma_T)

    def stop_shifted(self, S_sigma: float) -> "Structural":
        """The coefficients after moving the stop by the stop-shift parameter S̄σ (Table A3.2)."""
        s = float(S_sigma)
        return Structural(
            sigma_I=self.sigma_I,
            sigma_II=self.sigma_II + s * self.sigma_I,
            sigma_III=self.sigma_III + 2 * s * self.sigma_II + s * s * self.sigma_I,
            sigma_IV=self.sigma_IV,
            sigma_V=(self.sigma_V + s * (self.sigma_IV + 3 * self.sigma_III) + 3 * s * s * self.sigma_II
                     + s ** 3 * self.sigma_I),
            sigma_L=self.sigma_L,
            sigma_T=self.sigma_T + s * self.sigma_L)

    def as_tuple(self) -> Tuple[float, ...]:
        return tuple(getattr(self, f.name) for f in fields(self))


# --- the thin lens ---------------------------------------------------------------------------------------------

def thin_lens_constants(n: float) -> Dict[str, float]:
    """A … F of a thin lens of index ``n`` (Table A3.6)."""
    n = float(n)
    if n <= 1.0:
        raise ValueError(f"a thin lens in air needs n > 1, got {n}")
    return {"A": (n + 2) / (n * (n - 1) ** 2), "B": 4 * (n + 1) / (n * (n - 1)), "C": (3 * n + 2) / n,
            "D": n * n / (n - 1) ** 2, "E": (n + 1) / (n * (n - 1)), "F": (2 * n + 1) / n}


def thin_lens(n: float, X: float, Y: float, v: Optional[float] = None) -> Structural:
    """A thin lens in air with the stop at the lens (Table A3.6).

    Args:
        n: the index.
        X: the shape factor, (c₁ + c₂)/(c₁ − c₂).
        Y: the conjugate factor, (1 + m)/(1 − m); 1 for an object at infinity.
        v: the Abbe number, for σ_L = 1/v; None leaves σ_L at 0.
    """
    k = thin_lens_constants(n)
    return Structural(sigma_I=k["A"] * X * X - k["B"] * X * Y + k["C"] * Y * Y + k["D"],
                      sigma_II=k["E"] * X - k["F"] * Y, sigma_III=1.0, sigma_IV=1.0 / n, sigma_V=0.0,
                      sigma_L=0.0 if v is None else 1.0 / float(v), sigma_T=0.0)


def shape_factor(r1: float, r2: float) -> float:
    """X = (c₁ + c₂)/(c₁ − c₂), from the radii (``math.inf`` is a plane)."""
    c1, c2 = 1.0 / r1, 1.0 / r2
    if c1 == c2:
        raise ValueError("equal curvatures: the shape factor is not defined")
    return (c1 + c2) / (c1 - c2)


def conjugate_factor(m: float) -> float:
    """Y = (1 + m)/(1 − m), from the transverse magnification ``m`` (0 for an object at infinity)."""
    if m == 1.0:
        raise ValueError("m = 1: the conjugate factor is not defined")
    return (1.0 + m) / (1.0 - m)


def conjugate_factor_from_slopes(u: float, u_prime: float) -> float:
    """Y of a thin component in air from the marginal ray's slopes before and after it: m = u/u′.

    Raises:
        ValueError: u = u′ (a component of no power).
    """
    if u == u_prime:
        raise ValueError("u = u': the component has no power, so no conjugate factor")
    return (u_prime + u) / (u_prime - u)


def thin_lens_power(n: float, r1: float, r2: float) -> float:
    """Φ = (n − 1)(1/r₁ − 1/r₂)."""
    return (n - 1.0) * (1.0 / r1 - 1.0 / r2)


def thin_lens_curvatures(phi: float, n: float, X: float) -> Tuple[float, float]:
    """The curvatures c₁, c₂ of a thin lens of power Φ, index n and shape X: Φ(X ± 1)/(2(n − 1))."""
    k = phi / (2.0 * (n - 1.0))
    return k * (X + 1.0), k * (X - 1.0)


def min_spherical_shape(n: float, Y: float = 1.0) -> float:
    """The shape of least spherical aberration, X = 2(n² − 1)Y/(n + 2) (eq. 4.3)."""
    return 2.0 * (n * n - 1.0) * Y / (n + 2.0)


def zero_coma_shape(n: float, Y: float = 1.0) -> float:
    """The shape with no coma, stop at the lens, X = (2n + 1)(n − 1)Y/(n + 1) (eq. 4.5)."""
    return (2.0 * n + 1.0) * (n - 1.0) * Y / (n + 1.0)


def aplanatic_thin_lens(n: float) -> List[Tuple[float, float]]:
    """The two (X, Y) with σ_I = σ_II = 0: X = ±(2n + 1), Y = ±(n + 1)/(n − 1) (Table 4.3)."""
    X, Y = 2.0 * n + 1.0, (n + 1.0) / (n - 1.0)
    return [(X, Y), (-X, -Y)]


# --- a mirror --------------------------------------------------------------------------------------------------

def reflecting_surface(K: float, Y: float, S_sigma: float = 0.0) -> Structural:
    """A reflecting surface in air of conic constant ``K`` (Table A3.4), the stop shifted by S̄σ."""
    at_surface = Structural(sigma_I=Y * Y + K, sigma_II=-Y, sigma_III=1.0, sigma_IV=-1.0, sigma_V=0.0)
    return at_surface.stop_shifted(S_sigma) if S_sigma else at_surface


# --- the stop --------------------------------------------------------------------------------------------------

def stop_shift_parameter(y_p: float, ybar_p: float, phi: float, K: float) -> float:
    """S̄σ = y_P ȳ_P Φ / (2𝒦) (Table A3.2)."""
    return y_p * ybar_p * phi / (2.0 * K)


def stop_shift_from_pupil(phi: float, s_bar: float, Y: float, n_object: float = 1.0) -> float:
    """S̄σ from s̄, the distance from the front principal point to the entrance pupil (Table A3.2).

    ``n_object`` is the object space's index (the table's n).
    """
    return phi * s_bar / ((Y - 1.0) * phi * s_bar - 2.0 * n_object)


def pupil_from_stop_shift(phi: float, S_sigma: float, Y: float, n_object: float = 1.0) -> float:
    """The inverse of `stop_shift_from_pupil`: s̄ for a wanted S̄σ."""
    den = phi * (S_sigma * (Y - 1.0) - 1.0)
    if den == 0.0:
        raise ValueError("no finite entrance pupil gives this stop shift")
    return 2.0 * n_object * S_sigma / den


def stop_shift_for_zero_coma(s: Structural) -> float:
    """The S̄σ that removes coma, −σ_II/σ_I (eq. 4.7)."""
    if s.sigma_I == 0.0:
        raise ValueError("no spherical aberration: moving the stop does not change coma")
    return -s.sigma_II / s.sigma_I


# --- a system of thin components -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Component:
    """A thin component in a system: its coefficients with the stop at it, its power and its ray heights."""

    structural: Structural
    phi: float
    y_p: float
    ybar_p: float


def combine(components: Sequence[Component], *, phi: float, y_p: float, K: float) -> Structural:
    """A system of k thin components as one set of structural coefficients (Table A3.7).

    Args:
        components: each component's coefficients with its stop at it, its power Φ_k, and the marginal and chief
            ray heights y_P,k and ȳ_P,k at it (the system's rays).
        phi: the system's power Φ.
        y_p: the system's marginal ray height at its principal planes.
        K: the Lagrange invariant.
    """
    total = [0.0] * 7
    for c in components:
        shifted = c.structural.stop_shifted(stop_shift_parameter(c.y_p, c.ybar_p, c.phi, K))
        p, h = c.phi / phi, c.y_p / y_p
        weights = (p ** 3 * h ** 4, p * p * h * h, p, p, 1.0 / (h * h), p * h * h, 1.0)
        for i, (w, v) in enumerate(zip(weights, shifted.as_tuple())):
            total[i] += w * v
    return Structural(*total)


__all__ = ["WAVELENGTH_RANGE_UM", "Component", "SeidelSums", "Structural", "aplanatic_thin_lens", "combine", "conjugate_factor",
           "conjugate_factor_from_slopes", "min_spherical_shape", "pupil_from_stop_shift", "reflecting_surface", "shape_factor",
           "stop_shift_for_zero_coma", "stop_shift_from_pupil", "stop_shift_parameter", "thin_lens",
           "thin_lens_constants", "thin_lens_curvatures", "thin_lens_power", "wavelength_mm", "zero_coma_shape"]
