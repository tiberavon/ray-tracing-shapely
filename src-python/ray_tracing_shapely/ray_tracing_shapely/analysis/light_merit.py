"""
Python-specific module: light merit -- designing on the light that is there: its share in a target, its evenness, and an optimiser that never returns worse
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
LIGHT MERIT -- a design scored on traced light (`C-LIGHT-06`, `C-LIGHT-07`)
===============================================================================
Every optimiser of the imaging side scores sharpness. Behind a nonimaging
optic what matters is where the light goes: how much of it lands in a beam
or a spot, and how evenly. This module scores that, from rays.

**The merit.** `LightMerit` takes the rays leaving a design (places,
directions, power) and a target, a beam of half-angle β or a spot of radius ρ
at a distance (several distances averaged), and returns the share of the
power inside, less ``evenness_weight`` times the unevenness: the standard
deviation over the mean of the power in rings of equal area across the target
(0 is even). A share counted with a hard edge jumps as rays cross it, which
gradient methods handle badly; ``softness`` (degrees, or mm for a spot) gives
the edge a logistic step of that width, so the merit is smooth.

**The optimiser.** `optimise_on_light(score, x0, bounds)` maximises any
score of a parameter vector: Powell's method (no derivatives) from ``x0``, or
differential evolution over ``bounds`` (``method="global"``). The result is
the best design it scored, so never worse than the start: if nothing scored
above ``x0``, ``x0`` is returned and said so (``kept_start``). Powell keeps to
the bounds by refusing a point outside them, not by scipy's bounded line
search: that one searches each line over an interval and may step to a point
worse than the one it left (on a ridge with refused designs on both sides it
leaves the ridge for a lower plateau), where an open line search brackets
from the point it is at and never goes down.

**First order.** To first order a ray at height x and slope u leaves a train
of thin lenses with slope u′ = C x + D u, C and D entries of the train's ray
matrix (`ray_matrix`). C = 0 is afocal (the beam is the light's own angles,
scaled), D = 0 images the plane (the beam is the plane's image), both non-zero
a blend. Zooming is changing C and D. One thin lens moving behind a
collimated beam keeps C = −1/f wherever it is, and D only scales the light's
own small cone: it cannot zoom, and `light_zoom_layout` refuses it, saying so.

**The layout.** `light_zoom_layout(light, beams_deg, signs)` chooses the
focal lengths of thin lenses (shared) and their gaps (one set per beam) for
the most light inside each beam, by differential evolution on the merit
above, with every lens's rim (``lens_radius``, one for all or one per lens)
cutting the rays and the length beyond ``max_length`` penalised. No focus
condition is imposed: C and D are free. A position's target may instead be
any `LightMerit` (``targets``): a spot's distances are then from the light's
plane, and each position reads its spot at that distance less its own
length, where the light leaves its last lens (`at_length`).

Units: mm and degrees; power in its own unit.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Callable, Optional, Sequence, Tuple

import numpy as np

#: The default weight of the unevenness against the share.
EVENNESS_WEIGHT = 0.25
#: Rings of equal area for the unevenness.
EVEN_RINGS = 8


class LightDesignError(ValueError):
    """A merit or a layout that cannot be made: a target that is not one, a layout that cannot zoom."""


def _logistic(z: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + np.tanh(0.5 * z))


def _inside(value: np.ndarray, edge: float, softness: float) -> np.ndarray:
    """1 inside, 0 outside; a logistic step of width ``softness`` (10 % to 90 % over about 4.4 widths / 4.4)."""
    if softness <= 0.0:
        return (value <= edge).astype(float)
    return _logistic((edge - value) / (softness / 4.4))


def ring_powers(radial: np.ndarray, power: np.ndarray, edge: float, rings: int = EVEN_RINGS) -> np.ndarray:
    """The power in ``rings`` rings of equal area out to ``edge`` (``radial``: each ray's distance from the
    target's centre, in the target's own measure)."""
    edges = edge * np.sqrt(np.linspace(0.0, 1.0, rings + 1))
    h, _ = np.histogram(radial, edges, weights=power)
    return h


def unevenness(radial: np.ndarray, power: np.ndarray, edge: float, rings: int = EVEN_RINGS) -> float:
    """Standard deviation over mean of the power in rings of equal area within 0.95 of ``edge`` (1 if none)."""
    h = ring_powers(radial, power, 0.95 * edge, rings)
    return float(h.std() / h.mean()) if h.sum() > 0 else 1.0


@dataclass(frozen=True)
class MeritValue:
    share: float
    unevenness: float
    value: float


@dataclass(frozen=True)
class LightMerit:
    """The light inside a target, less ``evenness_weight`` × its unevenness (the module docstring).

    Attributes:
        half_angle_deg: A beam's half-angle (``kind`` "beam").
        spot_radius_mm, distances_mm: A spot's radius and the distances it is read at (``kind`` "spot").
        evenness_weight: The unevenness's weight (0: share only).
        softness: The edge's width: degrees (beam) or mm (spot); 0 a hard edge.
        rings: Rings of equal area for the unevenness.
    """

    half_angle_deg: Optional[float] = None
    spot_radius_mm: Optional[float] = None
    distances_mm: Tuple[float, ...] = ()
    evenness_weight: float = EVENNESS_WEIGHT
    softness: float = 0.0
    rings: int = EVEN_RINGS

    def __post_init__(self) -> None:
        beam = self.half_angle_deg is not None
        spot = self.spot_radius_mm is not None
        if beam == spot:
            raise LightDesignError("a merit needs a beam's half-angle or a spot's radius, one of the two")
        if beam and not 0.0 < self.half_angle_deg < 90.0:
            raise LightDesignError(f"half_angle_deg must be in (0, 90), got {self.half_angle_deg!r}")
        if spot and (not self.spot_radius_mm > 0.0 or not self.distances_mm
                     or any(not d > 0.0 for d in self.distances_mm)):
            raise LightDesignError("a spot needs a positive radius and one or more positive distances")
        if self.softness < 0.0 or self.evenness_weight < 0.0:
            raise LightDesignError("softness and evenness_weight must not be negative")

    @property
    def kind(self) -> str:
        return "beam" if self.half_angle_deg is not None else "spot"

    def inside(self, points: Any, directions: Any) -> np.ndarray:
        """Each ray's weight inside the target (1 inside, 0 outside, the soft edge between): one row per distance
        of a spot, one row for a beam; (rows, k). The share is ``(inside @ power) / total``, averaged over the
        rows; a ray going backwards counts 0. ``points`` (k, 2) on the plane (a spot), ``directions`` (k, 3)."""
        d = np.asarray(directions, float)
        good = np.all(np.isfinite(d), axis=1) & (d[:, 2] > 0)
        out = np.zeros((len(self.distances_mm) if self.kind == "spot" else 1, len(d)))
        if self.kind == "beam":
            ang = np.degrees(np.arccos(np.clip(d[good, 2], -1.0, 1.0)))
            out[0, good] = _inside(ang, self.half_angle_deg, self.softness)
            return out
        p = np.asarray(points, float)[good]
        slopes = d[good, :2] / d[good, 2:]
        for i, L in enumerate(self.distances_mm):
            out[i, good] = _inside(np.hypot(*(p + L * slopes).T), self.spot_radius_mm, self.softness)
        return out

    def __call__(self, points: Any, directions: Any, power: Any, ok: Any = None) -> MeritValue:
        """Score rays leaving a design: ``points`` (k, 2) on a plane normal to the axis (a spot only),
        ``directions`` (k, 3) unit, N along the axis, ``power`` (k,); ``ok`` the rays that got through (default
        all). Shares are of the power given."""
        d = np.asarray(directions, float)
        w = np.asarray(power, float)
        good = np.ones(len(w), bool) if ok is None else np.asarray(ok, bool)
        good &= np.all(np.isfinite(d), axis=1) & (d[:, 2] > 0)
        total = float(w.sum())
        if total <= 0.0:
            raise LightDesignError("no power to score")
        if self.kind == "beam":
            ang = np.degrees(np.arccos(np.clip(d[good, 2], -1.0, 1.0)))
            share = float((w[good] * _inside(ang, self.half_angle_deg, self.softness)).sum() / total)
            tan = np.tan(np.radians(ang))
            uneven = unevenness(tan, w[good], math.tan(math.radians(self.half_angle_deg)), self.rings)
            return MeritValue(share, uneven, share - self.evenness_weight * uneven)
        p = np.asarray(points, float)
        slopes = d[good, :2] / d[good, 2:]
        shares, unevens = [], []
        for L in self.distances_mm:
            r = np.hypot(*(p[good] + L * slopes).T)
            shares.append(float((w[good] * _inside(r, self.spot_radius_mm, self.softness)).sum() / total))
            unevens.append(unevenness(r, w[good], self.spot_radius_mm, self.rings))
        share, uneven = float(np.mean(shares)), float(np.mean(unevens))
        return MeritValue(share, uneven, share - self.evenness_weight * uneven)


def at_length(merit: LightMerit, length: float) -> LightMerit:
    """``merit`` read ``length`` further along: a spot's distances shortened by it (the light now leaves a plane
    that far from the one the distances were given from); a beam unchanged.

    Raises:
        LightDesignError: a spot that would be at or behind the new plane."""
    if merit.kind == "beam" or length == 0.0:
        return merit
    return replace(merit, distances_mm=tuple(float(d) - float(length) for d in merit.distances_mm))


@dataclass(frozen=True)
class LightOptimum:
    x: np.ndarray
    value: float
    start_value: float
    evaluations: int
    kept_start: bool
    method: str


def optimise_on_light(score: Callable[[np.ndarray], float], x0: Any, bounds: Optional[Sequence[Tuple[float, float]]]
                      = None, *, method: str = "local", maxfev: int = 4000, seed: int = 1,
                      maxiter: int = 200, popsize: int = 12) -> LightOptimum:
    """Maximise ``score(x)`` (the module docstring); never return worse than ``x0``.

    Args:
        score: The value to maximise (a `LightMerit` value of the design ``x`` makes, for instance).
        x0: The start.
        bounds: (low, high) per variable: required by "global", a box for "local" (Powell refuses a point
            outside it; the start must be inside).
        method: "local" (Powell from ``x0``) or "global" (differential evolution over ``bounds``, ``x0`` in
            its first population).
    """
    from scipy.optimize import differential_evolution, minimize  # noqa: PLC0415

    x0 = np.asarray(x0, float)
    if method not in ("local", "global"):
        raise LightDesignError(f"method must be 'local' or 'global', got {method!r}")
    if method == "global" and bounds is None:
        raise LightDesignError("a global search needs bounds")
    lo, hi = (np.array(bounds, float).T if bounds is not None else (None, None))
    count = [0]
    best = [x0, -math.inf]                       # the best design scored, and its score

    def cost(x: np.ndarray) -> float:
        x = np.asarray(x, float)
        if lo is not None and method == "local" and (np.any(x < lo) or np.any(x > hi)):
            return 1e9                           # outside the box: refused, no score asked
        count[0] += 1
        v = score(x)
        if not math.isfinite(v):
            return 1e9
        if v > best[1]:
            best[0], best[1] = x.copy(), v
        return -v

    start = -cost(x0)
    if method == "local":
        minimize(cost, x0, method="Powell", options={"maxfev": maxfev, "xtol": 1e-4, "ftol": 1e-6})
    else:
        rng = np.random.default_rng(seed)
        pop = lo + (hi - lo) * rng.random((popsize * len(x0), len(x0)))
        pop[0] = np.clip(x0, lo, hi)
        differential_evolution(cost, bounds, seed=seed, maxiter=maxiter, init=pop, tol=1e-6, polish=False)
    if not best[1] > start:
        return LightOptimum(x0, start, start, count[0], True, method)
    return LightOptimum(np.asarray(best[0], float), float(best[1]), start, count[0], False, method)


# --- first order ---------------------------------------------------------------------------------------------

def ray_matrix(lenses: Sequence[Tuple[float, float]]) -> np.ndarray:
    """The 2 × 2 ray matrix [[A, B], [C, D]] from the plane to just after the last thin lens, acting on
    (x, u): each lens (f, gap before it). u′ = C x + D u."""
    m = np.eye(2)
    for f, gap in lenses:
        if f == 0.0:
            raise LightDesignError("a focal length of 0 is no lens")
        m = np.array([[1.0, 0.0], [-1.0 / f, 1.0]]) @ np.array([[1.0, gap], [0.0, 1.0]]) @ m
    return m


def thin_trace(points: np.ndarray, slopes: np.ndarray, lenses: Sequence[Tuple[float, float]],
               lens_radius: Any) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rays (places, slopes (k, 2)) through thin lenses (f, gap before), each rim cutting: ``lens_radius`` one
    for every lens, or one per lens. Returns places at the last lens, slopes after it, and the rays that passed
    every rim."""
    x, u = np.array(points, float), np.array(slopes, float)
    ok = np.ones(len(x), bool)
    radii = _radii(lens_radius, len(lenses))
    for (f, gap), radius in zip(lenses, radii):
        x = x + gap * u
        ok &= np.hypot(*x.T) <= radius
        u = u - x / f
    return x, u, ok


def _radii(lens_radius: Any, k: int) -> Tuple[float, ...]:
    radii = tuple(float(r) for r in (lens_radius if np.ndim(lens_radius) else [lens_radius] * k))
    if len(radii) != k or any(not r > 0.0 for r in radii):
        raise LightDesignError(f"one positive lens radius, or one per lens ({k}), got {lens_radius!r}")
    return radii


def _directions(u: np.ndarray) -> np.ndarray:
    d = np.c_[u, np.ones(len(u))]
    return d / np.linalg.norm(d, axis=1)[:, None]


@dataclass(frozen=True)
class ZoomLayout:
    """A thin-lens zoom chosen on the light (`light_zoom_layout`)."""

    focal_lengths: Tuple[float, ...]
    gaps: Tuple[Tuple[float, ...], ...]
    beams_deg: Tuple[float, ...]
    shares: Tuple[float, ...]
    unevenness: Tuple[float, ...]
    C: Tuple[float, ...]
    D: Tuple[float, ...]
    lengths: Tuple[float, ...]
    value: float
    targets: Tuple[LightMerit, ...] = ()


def one_lens_cannot_zoom(light: Any, beams_deg: Sequence[float], collimated_deg: float = 10.0) -> Optional[str]:
    """The reason one moving thin lens cannot give these beams from this light, or None if it might."""
    cone = light.describe().cone_deg
    if cone > collimated_deg or len(beams_deg) < 2:
        return None
    return (f"one thin lens behind collimated light (±{cone:.1f}°) cannot zoom: its C = −1/f is the same wherever "
            f"it is, and D = 1 − gap/f acts only on the light's own ±{cone:.1f}°, so the beam hardly changes as it "
            "moves; a torch zooms with one lens because its LED is not collimated first. Use two lenses, one "
            "positive and one negative")


def light_zoom_layout(light: Any, beams_deg: Sequence[float], signs: Sequence[int], *, lens_radius: Any,
                      max_length: float, focal_range: Tuple[float, float] = (25.0, 150.0),
                      gap_range: Tuple[float, float] = (5.0, 60.0), rays: int = 4000,
                      evenness_weight: float = EVENNESS_WEIGHT, seed: int = 1, maxiter: int = 200,
                      popsize: int = 12, targets: Sequence[LightMerit] = ()) -> ZoomLayout:
    """Thin lenses of the given ``signs`` (shared focal lengths), gaps per beam, chosen for the light inside each
    beam (the module docstring). ``light`` is a `plane_light.PlaneLight`; the first ``rays`` of it are used.
    ``lens_radius``: one rim for every lens, or one per lens.

    ``targets``: instead of ``beams_deg`` (then empty), one `LightMerit` per position, a beam or a spot; a spot's
    distances are from the light's plane, each read at that distance less the position's length (`at_length`).
    ``evenness_weight`` applies to beams only: a target carries its own.

    Raises:
        LightDesignError: one lens behind collimated light (`one_lens_cannot_zoom`), no beams, beams and targets
            both given, a sign not ±1, a lens radius not one per lens.
    """
    if beams_deg and targets:
        raise LightDesignError("give beams_deg or targets, not both")
    if not beams_deg and not targets:
        raise LightDesignError("no beams to give")
    if any(s not in (1, -1) for s in signs) or not signs:
        raise LightDesignError(f"signs must be +1 or -1, one per lens, got {signs!r}")
    if len(signs) == 1 and beams_deg:
        reason = one_lens_cannot_zoom(light, beams_deg)
        if reason:
            raise LightDesignError(reason)
    k = len(signs)
    _radii(lens_radius, k)
    x, u, w = light.points[:rays], light.slopes[:rays], light.power[:rays]
    merits = list(targets) or [LightMerit(half_angle_deg=b, evenness_weight=evenness_weight) for b in beams_deg]
    lo, hi = focal_range
    bounds = [(lo, hi) if s > 0 else (-hi, -lo) for s in signs] + [gap_range] * (k * len(merits))

    def parts(p: np.ndarray):
        f = p[:k]
        gaps = [p[k + j * k: k + (j + 1) * k] for j in range(len(merits))]
        return f, gaps

    def score(p: np.ndarray) -> float:
        f, gaps = parts(p)
        total = 0.0
        for m, g in zip(merits, gaps):
            at, out, ok = thin_trace(x, u, list(zip(f, g)), lens_radius)
            total += (_read(m, at, out, w, ok, float(sum(g))).value
                      - 0.05 * max(0.0, float(sum(g)) - max_length))
        return total / len(merits)

    x0 = np.array([0.5 * (a + b) for a, b in bounds])
    best = optimise_on_light(score, x0, bounds, method="global", seed=seed, maxiter=maxiter, popsize=popsize)
    f, gaps = parts(best.x)
    shares, uneven, C, D = [], [], [], []
    for m, g in zip(merits, gaps):
        at, out, ok = thin_trace(x, u, list(zip(f, g)), lens_radius)
        v = _read(m, at, out, w, ok, float(sum(g)))
        shares.append(v.share)
        uneven.append(v.unevenness)
        mat = ray_matrix(list(zip(f, g)))
        C.append(float(mat[1, 0]))
        D.append(float(mat[1, 1]))
    return ZoomLayout(tuple(float(v) for v in f), tuple(tuple(float(v) for v in g) for g in gaps),
                      tuple(float(b) for b in beams_deg), tuple(shares), tuple(uneven), tuple(C), tuple(D),
                      tuple(float(sum(g)) for g in gaps), best.value, tuple(targets))


def _read(merit: LightMerit, at: np.ndarray, slopes: np.ndarray, w: np.ndarray, ok: np.ndarray,
          length: float) -> MeritValue:
    """A thin train's light (places at its last lens, slopes after it) on ``merit``, read past its length."""
    if merit.kind == "beam":
        return merit(None, _directions(slopes), w, ok)
    return at_length(merit, length)(at, _directions(slopes), w, ok)


__all__ = ["EVENNESS_WEIGHT", "EVEN_RINGS", "LightDesignError", "LightMerit", "LightOptimum", "MeritValue",
           "ZoomLayout", "at_length", "light_zoom_layout", "one_lens_cannot_zoom", "optimise_on_light", "ray_matrix",
           "ring_powers", "thin_trace", "unevenness"]
