"""
Python-specific module: field_curves -- field curves from structural coefficients, and the criterion for flattening the field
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
Field curves and artificial flattening (Sasián, *Introduction to Lens Design*, §4.3, §4.7)
===============================================================================
Without astigmatism, a lens images on its Petzval surface. With astigmatism,
meridional rays focus on the tangential field curve and sagittal rays on the
sagittal one. A field is **artificially flattened** by adding negative
astigmatism against the Petzval curvature.

- `field_curvatures(s, phi, n_image)`: the vertex curvatures of the Petzval,
  sagittal, medial and tangential curves (Table 4.5).
- `petzval_radius(...)`: 1/ρ = −Σ φ_i/n_i for thin lenses in air (eq. 4.16);
  ρ = −nf′ for a single thin lens.
- `wavefront_variance(W, H)` and `mean_square_spot(W, H, nu)`: equations 4.21
  and 4.23, for the primary aberrations at normalised field H.
- `flattening_astigmatism(W220P, criterion)`: the astigmatism that minimises
  either one, W222 = −⅔ W220P for the variance (a flat tangential field) and
  −⅘ W220P for the spot.

The wave coefficients are those of `structural.SeidelSums.wave_coefficients`,
with W220 = W220P + W222/2.
===============================================================================
"""
from __future__ import annotations

from typing import Dict, Mapping, Sequence

from .structural import Structural

#: W222 / W220P that minimises each criterion (§4.7).
FLATTENING_RATIO: Dict[str, float] = {"variance": -2.0 / 3.0, "spot": -4.0 / 5.0}


def field_curvatures(s: Structural, phi: float, n_image: float = 1.0) -> Dict[str, float]:
    """The vertex curvatures of the field curves (Table 4.5): −n′Φ(σ_IV + kσ_III), k = 0, 1, 2, 3."""
    base = -n_image * phi
    return {"petzval": base * s.sigma_IV, "sagittal": base * (s.sigma_IV + s.sigma_III),
            "medial": base * (s.sigma_IV + 2 * s.sigma_III), "tangential": base * (s.sigma_IV + 3 * s.sigma_III)}


def petzval_radius(powers: Sequence[float], indices: Sequence[float]) -> float:
    """The Petzval radius ρ of thin lenses in air: 1/ρ = −Σ φ_i/n_i (eq. 4.16).

    Raises:
        ValueError: a Petzval sum of zero (a flat Petzval surface), or lists of different lengths.
    """
    if len(powers) != len(indices):
        raise ValueError("one index per power")
    total = sum(p / n for p, n in zip(powers, indices))
    if total == 0.0:
        raise ValueError("the Petzval sum is zero: the Petzval surface is flat")
    return -1.0 / total


def _w(W: Mapping[str, float], key: str) -> float:
    return float(W.get(key, 0.0))


def wavefront_variance(W: Mapping[str, float], H: float = 1.0) -> float:
    """The wavefront variance σ_W² at normalised field H (eq. 4.21), in W's unit squared.

    ``W`` holds any of W020, W040, W131, W222, W220, W311; those missing are 0.
    """
    H2 = H * H
    defocus = _w(W, "W020") + _w(W, "W040") + (_w(W, "W220") + 0.5 * _w(W, "W222")) * H2
    return (defocus ** 2 / 12.0 + _w(W, "W040") ** 2 / 180.0 + _w(W, "W222") ** 2 * H2 * H2 / 24.0
            + 0.25 * (2.0 / 3.0 * _w(W, "W131") * abs(H) + _w(W, "W311") * H2 * abs(H)) ** 2
            + _w(W, "W131") ** 2 * H2 / 72.0)


def mean_square_spot(W: Mapping[str, float], H: float = 1.0, nu: float = 1.0) -> float:
    """The mean square spot size at normalised field H (eq. 4.23).

    ``nu`` is n′u′, the image-space marginal slope times the index; W in a length unit gives the spot in it.
    """
    H2 = H * H
    defocus = _w(W, "W020") + 4.0 / 3.0 * _w(W, "W040") + (_w(W, "W220") + 0.5 * _w(W, "W222")) * H2
    inner = (2.0 * defocus ** 2 + 4.0 / 9.0 * _w(W, "W040") ** 2 + 0.5 * _w(W, "W222") ** 2 * H2 * H2
             + (_w(W, "W131") * abs(H) + _w(W, "W311") * H2 * abs(H)) ** 2 + 2.0 / 3.0 * _w(W, "W131") ** 2 * H2)
    return inner / (nu * nu)


def flattening_astigmatism(W220P: float, criterion: str = "variance") -> float:
    """The W222 that flattens the field best for ``criterion``: ``"variance"`` (−⅔ W220P) or ``"spot"`` (−⅘ W220P)."""
    try:
        return FLATTENING_RATIO[criterion] * W220P
    except KeyError:
        raise ValueError(f"criterion is 'variance' or 'spot', got {criterion!r}") from None


__all__ = ["FLATTENING_RATIO", "field_curvatures", "flattening_astigmatism", "mean_square_spot", "petzval_radius",
           "wavefront_variance"]
