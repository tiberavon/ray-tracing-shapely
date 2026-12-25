"""
Python-specific module: sampling -- field, pupil and spectral sampling and the merit function by categories (Sasián, chapter 11)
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
What a lens program samples, and how it adds up (Sasián, chapter 11)
===============================================================================
A lens is only as good as the points it was judged at. Chapter 11 of
*Introduction to Lens Design* sets out the sampling and the merit function;
this module holds their arithmetic, without a ray tracer.

- **Field points.** `TRADITIONAL_FIELDS` (H = 0, √2/2, 1); `equal_area_fields`
  (n points from the axis to the edge, each standing for the same area of the
  field: at n = 3 they are the traditional three); `ring_fields` (the middle of
  n rings of equal area, none on the axis); `area_weights` (the share of the
  field's area each point stands for).
- **Pupil grids.** `square_pupil_grid` and `polar_pupil_grid` (Fig. 11.1):
  points in the unit pupil with their weights.
- **Enough samples.** `sample_until_converged`: the book's procedure, more
  samples until the answer no longer changes meaningfully.
- **Spectral weights.** `PHOTOPIC` and `SCOTOPIC`, the CIE luminous
  efficiency of the eye in daylight (CIE 1924) and in the dark (CIE 1951) from
  400 to 690 nm in steps of 10 nm, as the book's Table 11.1 gives them to two
  decimals; `spectral_weight` and `spectral_weights` read them at any
  wavelength in the range, `peak_wavelength` finds their peak (about 555 and
  507 nm).
- **The merit function.** `MeritTerm` (a category, a target, a value, a
  weight); `merit` (eq. 11.1: the weighted RMS of target minus value);
  `merit_by_category` (eq. 11.2: each category's own merit and its weight,
  and what each brings to the whole). With the category weights left out, each
  category weighs the sum of its terms' squared weights, and eq. 11.2 gives
  eq. 11.1's number.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

#: The traditional three field points (§11.1): the axis, √2/2 and the edge, as fractions of the half field.
TRADITIONAL_FIELDS: Tuple[float, ...] = (0.0, math.sqrt(0.5), 1.0)

#: The categories of eq. 11.2, in the book's order.
CATEGORIES: Tuple[str, ...] = ("image quality", "packaging", "distortion", "first order")

#: The wavelengths (nm) of `PHOTOPIC` and `SCOTOPIC`: 400 to 690 nm in steps of 10 nm, the range of Table 11.1.
SPECTRAL_NM: Tuple[int, ...] = tuple(range(400, 700, 10))

#: CIE 1924 photopic luminous efficiency V(λ), 400–690 nm in steps of 10 nm.
PHOTOPIC: Tuple[float, ...] = (
    0.0004, 0.0012, 0.0040, 0.0116, 0.0230, 0.0380, 0.0600, 0.0910, 0.1390, 0.2080,
    0.3230, 0.5030, 0.7100, 0.8620, 0.9540, 0.9950, 0.9950, 0.9520, 0.8700, 0.7570,
    0.6310, 0.5030, 0.3810, 0.2650, 0.1750, 0.1070, 0.0610, 0.0320, 0.0170, 0.0082)

#: CIE 1951 scotopic luminous efficiency V′(λ), 400–690 nm in steps of 10 nm.
SCOTOPIC: Tuple[float, ...] = (
    0.00929, 0.03484, 0.0966, 0.1998, 0.3281, 0.455, 0.567, 0.676, 0.793, 0.904,
    0.982, 0.997, 0.935, 0.811, 0.650, 0.481, 0.3288, 0.2076, 0.1212, 0.0655,
    0.03315, 0.01593, 0.00737, 0.003335, 0.001497, 0.000677, 0.0003129, 0.0001480, 0.0000715, 0.00003533)

_CURVES = {"photopic": PHOTOPIC, "scotopic": SCOTOPIC}


# --- field points ------------------------------------------------------------------------------------------

def equal_area_fields(n: int) -> List[float]:
    """``n`` field points from the axis to the edge, H_k = √(k/(n − 1)): between two neighbours lies the same area
    of the field. At n = 3: 0, √2/2, 1, the traditional points.

    Raises:
        ValueError: fewer than two points.
    """
    if n < 2:
        raise ValueError(f"at least two field points (the axis and the edge), got {n}")
    return [math.sqrt(k / (n - 1)) for k in range(n)]


def ring_fields(n: int) -> List[float]:
    """The middle (by area) of ``n`` rings of equal area covering the field: H_k = √((k + ½)/n), none on the axis
    and none at the edge.

    Raises:
        ValueError: fewer than one ring.
    """
    if n < 1:
        raise ValueError(f"at least one ring, got {n}")
    return [math.sqrt((k + 0.5) / n) for k in range(n)]


def area_weights(fields: Sequence[float]) -> List[float]:
    """The share of the field's area (a disc of radius 1) each field point stands for: the ring from the middle
    (in H²) to its inner neighbour to the middle to its outer one; the first reaches the axis, the last the edge.
    They add up to 1.

    Raises:
        ValueError: points not increasing, or outside 0..1.
    """
    h = [float(x) for x in fields]
    if not h or any(not 0.0 <= x <= 1.0 for x in h) or any(b <= a for a, b in zip(h, h[1:])):
        raise ValueError(f"field points must increase within 0..1, got {h}")
    q = [x * x for x in h]
    edges = [0.0] + [(a + b) / 2.0 for a, b in zip(q, q[1:])] + [1.0]
    return [b - a for a, b in zip(edges, edges[1:])]


# --- pupil grids -------------------------------------------------------------------------------------------

def square_pupil_grid(n: int) -> List[Tuple[float, float, float]]:
    """A square grid of ``n`` × ``n`` points across the pupil's diameter, those inside the unit circle kept, each
    with the same weight (they add up to 1): ``(px, py, weight)``.

    Raises:
        ValueError: fewer than two points across.
    """
    if n < 2:
        raise ValueError(f"at least two points across, got {n}")
    step = 2.0 / n
    pts = [(-1.0 + (i + 0.5) * step, -1.0 + (j + 0.5) * step) for i in range(n) for j in range(n)]
    inside = [(x, y) for x, y in pts if x * x + y * y <= 1.0 + 1e-12]
    w = 1.0 / len(inside)
    return [(x, y, w) for x, y in inside]


def polar_pupil_grid(rings: int, arms: int = 6) -> List[Tuple[float, float, float]]:
    """A polar grid: ``rings`` rings of equal area, each sampled at its middle radius √((i + ½)/rings) on ``arms``
    equally spaced arms, every point with the same weight (they add up to 1): ``(px, py, weight)``.

    Raises:
        ValueError: fewer than one ring or three arms.
    """
    if rings < 1 or arms < 3:
        raise ValueError(f"at least one ring and three arms, got {rings} and {arms}")
    w = 1.0 / (rings * arms)
    out = []
    for i in range(rings):
        r = math.sqrt((i + 0.5) / rings)
        out += [(r * math.sin(2 * math.pi * a / arms), r * math.cos(2 * math.pi * a / arms), w) for a in range(arms)]
    return out


def pupil_mean(f: Callable[[float, float], float], grid: Sequence[Tuple[float, float, float]]) -> float:
    """The weighted mean of ``f(px, py)`` over a grid."""
    return sum(w * f(x, y) for x, y, w in grid) / sum(w for _, _, w in grid)


# --- enough samples ----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Convergence:
    """The answer at each sampling tried, and the first sampling past which it no longer changed by more than the
    tolerance (None: it never settled)."""

    samplings: Tuple[Any, ...]
    values: Tuple[float, ...]
    settled_at: Optional[Any]
    rel_tol: float

    @property
    def settled(self) -> bool:
        return self.settled_at is not None

    @property
    def changes(self) -> List[float]:
        """Each step's relative change from the one before."""
        return [abs(b - a) / max(abs(b), 1e-300) for a, b in zip(self.values, self.values[1:])]


def sample_until_converged(evaluate: Callable[[Any], float], samplings: Sequence[Any], *, rel_tol: float = 0.01,
                           abs_tol: float = 0.0) -> Convergence:
    """The book's procedure (§11.1): evaluate at increasing sampling until the answer no longer changes by more
    than ``rel_tol`` (relative) or ``abs_tol``; the sampling where it settled is the one before the small step.

    Raises:
        ValueError: fewer than two samplings.
    """
    if len(samplings) < 2:
        raise ValueError("at least two samplings, to see a change")
    values: List[float] = []
    tried: List[Any] = []
    for s in samplings:
        values.append(float(evaluate(s)))
        tried.append(s)
        if len(values) >= 2:
            a, b = values[-2], values[-1]
            if abs(b - a) <= max(abs_tol, rel_tol * abs(b)):
                return Convergence(tuple(tried), tuple(values), tried[-2], rel_tol)
    return Convergence(tuple(tried), tuple(values), None, rel_tol)


# --- spectral weights --------------------------------------------------------------------------------------

def spectral_weight(wavelength_nm: float, curve: str = "photopic") -> float:
    """The eye's relative sensitivity at a wavelength, by straight lines between the table's 10 nm points.

    Raises:
        ValueError: an unknown curve, or a wavelength outside 400–690 nm.
    """
    if curve not in _CURVES:
        raise ValueError(f"curve is one of {sorted(_CURVES)}, got {curve!r}")
    x = float(wavelength_nm)
    if not SPECTRAL_NM[0] <= x <= SPECTRAL_NM[-1]:
        raise ValueError(f"{x:g} nm is outside the table's {SPECTRAL_NM[0]}–{SPECTRAL_NM[-1]} nm")
    v = _CURVES[curve]
    k = min(int((x - SPECTRAL_NM[0]) // 10), len(SPECTRAL_NM) - 2)
    t = (x - SPECTRAL_NM[k]) / 10.0
    return (1.0 - t) * v[k] + t * v[k + 1]


def spectral_weights(wavelengths_nm: Sequence[float], curve: str = "photopic", *, normalise: bool = True) -> List[float]:
    """The weights of design wavelengths from the eye's sensitivity, adding up to 1 when ``normalise``."""
    w = [spectral_weight(x, curve) for x in wavelengths_nm]
    if normalise:
        s = sum(w)
        w = [x / s for x in w]
    return w


def peak_wavelength(curve: str = "photopic") -> float:
    """Where the curve peaks (nm), from the parabola through the largest tabulated value and its neighbours."""
    if curve not in _CURVES:
        raise ValueError(f"curve is one of {sorted(_CURVES)}, got {curve!r}")
    v = _CURVES[curve]
    k = max(range(1, len(v) - 1), key=lambda i: v[i])
    a, b, c = v[k - 1], v[k], v[k + 1]
    return SPECTRAL_NM[k] + 5.0 * (a - c) / (a - 2.0 * b + c)


# --- the merit function ------------------------------------------------------------------------------------

@dataclass(frozen=True)
class MeritTerm:
    """One metric in the merit function: its category (eq. 11.2), target T, value A and weight W."""

    category: str
    target: float
    value: float
    weight: float = 1.0
    name: str = ""

    @property
    def miss(self) -> float:
        return self.target - self.value


def merit(terms: Sequence[MeritTerm]) -> float:
    """Eq. 11.1: MF = √(Σ W²(T − A)² / Σ W²).

    Raises:
        ValueError: no terms, or every weight zero.
    """
    den = sum(t.weight ** 2 for t in terms)
    if not terms or den == 0.0:
        raise ValueError("the merit function needs at least one term of non-zero weight")
    return math.sqrt(sum(t.weight ** 2 * t.miss ** 2 for t in terms) / den)


def merit_by_category(terms: Sequence[MeritTerm], category_weights: Optional[Mapping[str, float]] = None
                      ) -> Dict[str, Any]:
    """Eq. 11.2: each category's own merit (eq. 11.1 over its terms), weighed by its category weight.

    Args:
        terms: the metrics.
        category_weights: one weight per category present; left out, a category weighs √(Σ W²) of its terms, and
            the total is eq. 11.1's over all terms.

    Returns:
        ``{"merit": MF, "categories": {name: {"merit", "weight", "terms", "share"}}}``, ``share`` the category's
        part of MF² (they add up to 1), in the book's order of categories, then any others.

    Raises:
        ValueError: no terms, a category weight missing, or every weight zero.
    """
    if not terms:
        raise ValueError("the merit function needs at least one term")
    names = [c for c in CATEGORIES if any(t.category == c for t in terms)]
    names += sorted({t.category for t in terms} - set(names))
    groups = {c: [t for t in terms if t.category == c] for c in names}
    if category_weights is None:
        cw = {c: math.sqrt(sum(t.weight ** 2 for t in g)) for c, g in groups.items()}
    else:
        missing = [c for c in names if c not in category_weights]
        if missing:
            raise ValueError(f"no weight for the categories {missing}")
        cw = {c: float(category_weights[c]) for c in names}
    sub = {c: merit(g) if any(t.weight for t in g) else 0.0 for c, g in groups.items()}
    den = sum(w ** 2 for w in cw.values())
    if den == 0.0:
        raise ValueError("every category weight is zero")
    num = {c: cw[c] ** 2 * sub[c] ** 2 for c in names}
    total = sum(num.values())
    return {"merit": math.sqrt(total / den),
            "categories": {c: {"merit": sub[c], "weight": cw[c], "terms": len(groups[c]),
                               "share": num[c] / total if total else 0.0} for c in names}}


__all__ = ["CATEGORIES", "Convergence", "MeritTerm", "PHOTOPIC", "SCOTOPIC", "SPECTRAL_NM", "TRADITIONAL_FIELDS",
           "area_weights", "equal_area_fields", "merit", "merit_by_category", "peak_wavelength", "polar_pupil_grid",
           "pupil_mean", "ring_fields", "sample_until_converged", "spectral_weight", "spectral_weights",
           "square_pupil_grid"]
