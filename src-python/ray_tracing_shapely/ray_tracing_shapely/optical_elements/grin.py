"""
Python-specific module: grin -- rays in a medium of varying index, integrated in (x, p)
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
PYTHON-SPECIFIC MODULE: grin
===============================================================================
A ray in a medium of index n(x) obeys d/ds (n dx/ds) = ∇n (Chaves, Introduction to Nonimaging Optics,
2nd ed., Ch. 14). With the optical momentum p = n t and a parameter σ such that dx/dσ = p, it becomes

    dx/dσ = p,      dp/dσ = n ∇n = ½ ∇(n²),       |p|² = n²  (a constant of motion: H = 0)

(so ds = n dσ and the optical path is ∫ n² dσ). The right-hand sides need only n² and half its
gradient, which stay finite where n² does: the form a **reduced** medium needs.

**The reduced medium of a skew ray.** In a medium of revolution n(ρ, z), a ray with skew invariant
h = ρ p_φ (conserved by the symmetry) moves in its meridian half-plane (ρ, z) as a 2D ray in a medium of
index n*(ρ, z) = √(n² − h²/ρ²), turning back where its meridian momentum vanishes, never inside
ρ = |h|/n (`reduced_medium`). The 2D trace of a skew ray needs only that.

- **Media**: `uniform_medium`, `medium_from_index` (n and its gradient, or the gradient by central
  differences), `maxwell_fish_eye` (n₀ / (1 + r²/R²): every ray from a point passes through its inverse
  point −R² P / |P|², Chaves §14.5), `parabolic_medium` (n² = n₀² (1 − g² ρ²): sine rays, exact), and
  `reduced_medium`.
- **`trace_grin`**: classical RK4 in σ (`grin_steppers.rk4`, the scene's GRIN glasses' too) with steps of about ``ds`` in arc length, carrying the optical path
  and the arc length; stops at ``s_max`` or where an event function changes sign (refined by bisection,
  for a boundary where refraction takes over). Exact for a uniform medium; elsewhere its error falls as
  ds⁴, and the drift of |p| from n is reported.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence

import numpy as np

from .grin_steppers import rk4

Vector = np.ndarray


class GrinError(ValueError):
    """A medium or a ray that cannot be traced, with the reason."""


@dataclass(frozen=True)
class Medium:
    """A medium through n² and half its gradient, functions of one point (a (d,) array).

    Attributes:
        n2: x -> n(x)², a float.
        half_grad_n2: x -> ½ ∇(n²) = n ∇n, a (d,) array.
        dim: 2 or 3.
        name: What it is, for a report.
    """

    n2: Callable[[Vector], float]
    half_grad_n2: Callable[[Vector], Vector]
    dim: int
    name: str = "medium"

    def n(self, x: Any) -> float:
        """The index at ``x`` (0 where n² ≤ 0, a reduced medium's forbidden zone)."""
        return math.sqrt(max(float(self.n2(np.asarray(x, dtype=float))), 0.0))


def _dim(dim: Any) -> int:
    if dim not in (2, 3):
        raise GrinError(f"dim is 2 or 3, got {dim!r}")
    return int(dim)


def _positive(v: Any, what: str) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError) as exc:
        raise GrinError(f"{what} is a number, got {v!r}") from exc
    if not (math.isfinite(x) and x > 0.0):
        raise GrinError(f"{what} must be positive and finite, got {v!r}")
    return x


def uniform_medium(n: float, dim: int = 2) -> Medium:
    """A medium of constant index ``n``: rays are straight lines."""
    n, d = _positive(n, "n"), _dim(dim)
    zero = np.zeros(d)
    return Medium(lambda x: n * n, lambda x: zero, d, f"uniform n = {n:g}")


def medium_from_index(n_fn: Callable[[Vector], float], grad_fn: Optional[Callable[[Vector], Vector]] = None,
                      dim: int = 2, *, step: float = 1e-6, name: str = "n(x)") -> Medium:
    """A medium from its index ``n_fn(x)`` and gradient ``grad_fn(x)``; without a gradient, central
    differences of n with steps ``step`` × (1 + |x|) (accurate to about step² relative)."""
    d = _dim(dim)
    step = _positive(step, "step")

    def grad(x: Vector) -> Vector:
        if grad_fn is not None:
            return np.asarray(grad_fn(x), dtype=float)
        e = step * (1.0 + float(np.abs(x).max()))
        g = np.empty(d)
        for k in range(d):
            dx = np.zeros(d)
            dx[k] = e
            g[k] = (float(n_fn(x + dx)) - float(n_fn(x - dx))) / (2.0 * e)
        return g

    return Medium(lambda x: float(n_fn(x)) ** 2, lambda x: float(n_fn(x)) * grad(x), d, name)


def maxwell_fish_eye(n0: float = 2.0, radius: float = 1.0, dim: int = 2) -> Medium:
    """Maxwell's fish-eye, n = n₀ / (1 + r²/R²) about the origin: the rays from P are circles through
    its inverse point −R² P / |P|² (Chaves §14.5)."""
    n0, R, d = _positive(n0, "n0"), _positive(radius, "radius"), _dim(dim)

    def n2(x: Vector) -> float:
        return (n0 / (1.0 + float(x @ x) / (R * R))) ** 2

    def half_grad(x: Vector) -> Vector:
        q = 1.0 + float(x @ x) / (R * R)
        return -2.0 * n0 * n0 * x / (R * R * q ** 3)          # n ∇n, ∇n = −2 n₀ x / (R² q²)

    return Medium(n2, half_grad, d, f"Maxwell fish-eye n0 = {n0:g}, R = {R:g}")


def parabolic_medium(n0: float, g: float, axis: Sequence[float] = None, dim: int = 2) -> Medium:
    """n² = n₀² (1 − g² ρ²), ρ the distance from the line through the origin along ``axis`` (by default
    the last coordinate: y in 2D, z in 3D). Rays are exact sines: a ray leaving the axis with axial
    momentum p_a crosses it every π p_a / (n₀ g), every π / g when paraxial."""
    n0, g, d = _positive(n0, "n0"), _positive(g, "g"), _dim(dim)
    a = np.zeros(d)
    if axis is None:
        a[-1] = 1.0
    else:
        a = np.asarray(axis, dtype=float)
        if a.shape != (d,) or not np.linalg.norm(a) > 0.0:
            raise GrinError(f"axis is a non-zero {d}-vector, got {axis!r}")
        a = a / np.linalg.norm(a)

    def n2(x: Vector) -> float:
        r = x - (x @ a) * a
        return n0 * n0 * (1.0 - g * g * float(r @ r))

    def half_grad(x: Vector) -> Vector:
        return -n0 * n0 * g * g * (x - (x @ a) * a)

    return Medium(n2, half_grad, d, f"parabolic n0 = {n0:g}, g = {g:g}")


def reduced_medium(meridian: Medium, h: float) -> Medium:
    """The 2D medium in which a ray of skew invariant ``h`` moves in its meridian half-plane (ρ, z), ρ > 0
    the first coordinate: n*² = n² − h²/ρ², with ``meridian`` the medium of revolution's n in (ρ, z).

    Raises:
        GrinError: ``meridian`` not 2D.
    """
    if meridian.dim != 2:
        raise GrinError("a reduced medium is 2D: the meridian half-plane (rho, z)")
    h2 = float(h) ** 2
    if h2 == 0.0:
        return meridian

    def n2(x: Vector) -> float:
        rho = float(x[0])
        return meridian.n2(x) - (h2 / (rho * rho) if rho != 0.0 else math.inf)

    def half_grad(x: Vector) -> Vector:
        g = np.array(meridian.half_grad_n2(x), dtype=float)
        g[0] += h2 / float(x[0]) ** 3
        return g

    return Medium(n2, half_grad, 2, f"{meridian.name}, reduced for h = {float(h):g}")


@dataclass(frozen=True)
class GrinPath:
    """A traced ray.

    Attributes:
        points: (k, d) the ray's points, one per step, the first the start.
        momenta: (k, d) its optical momenta p there.
        opl: (k,) the optical path from the start, ∫ n ds.
        s: (k,) the arc length from the start.
        sigma: (k,) the parameter σ (dx/dσ = p) from the start: the same for a skew ray in 3D and in its
            reduced medium, so the two are compared at equal σ. In a reduced medium ``s`` and ``opl`` are
            the meridian half-plane's; the 3D ray's optical path is ∫ n² dσ = opl + h² ∫ dσ / ρ².
        ended: "s_max" (the length asked for), "event" (the event function changed sign: the last point
            is on it), or "steps" (``max_steps`` reached).
        max_drift: The largest | |p| − n | along the path: the integrator's own check.
    """

    points: np.ndarray
    momenta: np.ndarray
    opl: np.ndarray
    s: np.ndarray
    sigma: np.ndarray
    ended: str
    max_drift: float

    @property
    def end(self) -> np.ndarray:
        return self.points[-1]

    @property
    def end_momentum(self) -> np.ndarray:
        return self.momenta[-1]


def _rk4(medium: Medium, y: np.ndarray, dsig: float, d: int) -> np.ndarray:
    def f(y):
        x, p = y[:d], y[d:2 * d]
        return np.concatenate([p, medium.half_grad_n2(x), [medium.n2(x), math.sqrt(float(p @ p)), 1.0]])

    return rk4(f, y, dsig)


def trace_grin(medium: Medium, x0: Sequence[float], p0: Sequence[float], *, ds: float, s_max: float,
               stop: Optional[Callable[[Vector, Vector], float]] = None, stop_direction: int = 0,
               max_steps: int = 1_000_000) -> GrinPath:
    """Trace a ray through ``medium`` from ``x0`` along ``p0`` (its direction; scaled to |p| = n(x0)).

    Args:
        ds: The step, in arc length (the step in σ is ds / |p|).
        s_max: The arc length to stop at (the last step is shortened to land on it).
        stop: An event function g(x, p): the trace stops where it changes sign, the crossing refined by
            bisection on the step to 1e-13 of it. A glass boundary is one: its signed distance.
        stop_direction: 0 for any change of sign, +1 only from negative to positive, −1 the reverse.
        max_steps: A bound on the steps.

    Raises:
        GrinError: Points of the wrong dimension, a zero direction, n(x0)² ≤ 0, ds or s_max not positive.
    """
    d = medium.dim
    x = np.asarray(x0, dtype=float)
    u = np.asarray(p0, dtype=float)
    if x.shape != (d,) or u.shape != (d,):
        raise GrinError(f"x0 and p0 are {d}-vectors for this medium, got shapes {x.shape} and {u.shape}")
    if not np.linalg.norm(u) > 0.0:
        raise GrinError("p0 is a direction: not zero")
    n_start2 = float(medium.n2(x))
    if not n_start2 > 0.0:
        raise GrinError(f"n² = {n_start2:g} at x0: no ray starts there")
    ds, s_max = _positive(ds, "ds"), _positive(s_max, "s_max")
    if stop_direction not in (-1, 0, 1):
        raise GrinError(f"stop_direction is -1, 0 or 1, got {stop_direction!r}")
    p = u / np.linalg.norm(u) * math.sqrt(n_start2)
    floor = 1e-6 * math.sqrt(n_start2)
    y = np.concatenate([x, p, [0.0, 0.0, 0.0]])
    rows = [y]
    g_prev = float(stop(x, p)) if stop is not None else 0.0
    ended = "steps"

    def crossed(g0: float, g1: float) -> bool:
        if stop_direction == 1:
            return g0 < 0.0 <= g1
        if stop_direction == -1:
            return g0 > 0.0 >= g1
        return (g0 < 0.0 <= g1) or (g0 > 0.0 >= g1)

    for _ in range(max_steps):
        speed = max(math.sqrt(float(y[d:2 * d] @ y[d:2 * d])), floor)
        dsig = ds / speed
        left = s_max - y[2 * d + 1]
        last = left <= ds * (1.0 + 1e-12)
        if last:
            dsig = left / speed
        y_new = _rk4(medium, y, dsig, d)
        if last and abs(y_new[2 * d + 1] - s_max) > 1e-12 * s_max:     # land on s_max (the speed varies)
            dsig *= left / max(y_new[2 * d + 1] - y[2 * d + 1], 1e-300)
            y_new = _rk4(medium, y, dsig, d)
        if stop is not None:
            g_new = float(stop(y_new[:d], y_new[d:2 * d]))
            if crossed(g_prev, g_new):
                lo, hi = 0.0, 1.0
                for _ in range(200):
                    mid = 0.5 * (lo + hi)
                    y_mid = _rk4(medium, y, mid * dsig, d)
                    if crossed(g_prev, float(stop(y_mid[:d], y_mid[d:2 * d]))):
                        hi = mid
                    else:
                        lo = mid
                    if hi - lo < 1e-13:
                        break
                rows.append(_rk4(medium, y, hi * dsig, d))
                ended = "event"
                break
            g_prev = g_new
        rows.append(y_new)
        y = y_new
        if last:
            ended = "s_max"
            break
    Y = np.array(rows)
    pts, mom = Y[:, :d], Y[:, d:2 * d]
    n_along = np.sqrt(np.maximum([medium.n2(q) for q in pts], 0.0))
    drift = float(np.abs(np.linalg.norm(mom, axis=1) - n_along).max())
    return GrinPath(pts, mom, Y[:, 2 * d], Y[:, 2 * d + 1], Y[:, 2 * d + 2], ended, drift)


__all__ = ["GrinError", "GrinPath", "Medium", "maxwell_fish_eye", "medium_from_index", "parabolic_medium",
           "reduced_medium", "trace_grin", "uniform_medium"]
