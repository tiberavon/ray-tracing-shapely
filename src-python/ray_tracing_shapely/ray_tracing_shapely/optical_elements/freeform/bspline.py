"""
Python-specific module: bspline -- a height field z = S(x, y) as a tensor-product B-spline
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
PYTHON-SPECIFIC MODULE: bspline
===============================================================================
A free-form optical face as a height field over a rectangle,

    S(x, y) = sum_ij c_ij N_i,p(x) N_j,q(y),

with N the B-spline basis of degree p (q) on a clamped knot vector in x (y),
and c_ij the control heights (Piegl & Tiller, The NURBS Book, 2nd ed., ch. 2
and 9). A height field rather than a parametric surface P(u, v): the sag is
linear in the control heights, so an optimiser moving them sees a closed-form
derivative, a thickness limit is a linear constraint, and the surface cannot
fold over itself. By the convex-hull property the surface lies between the
smallest and the largest control height.

The basis is evaluated by the Cox-de Boor recursion, densely (every basis
function at every point, ``basis``), with its derivatives from the same
recursion (The NURBS Book eq. 2.9); and locally (``local_basis``): at each
point only the p + 1 functions of its knot span (A2.2), each derivative
raising the degree by one (eq. 2.7). The surface is evaluated locally, so
its cost does not grow with the number of control heights. NumPy only: the
library does not depend on scipy.

``interpolate`` fits a grid of heights by collocation, with knots by averaging
(eq. 9.8): it reproduces any polynomial of degree up to (p, q) exactly, so a
paraboloid is exact at degree 2.

The surface is handed to a 3D engine as a plain dict (``to_dict``):

    {"type": "bspline_sag", "degree": [p, q], "knots_x": [...],
     "knots_y": [...], "heights": [[...], ...]}

which the Optiland bridge reads without importing this library
(C-FREEFORM-01).
===============================================================================
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Sequence, Tuple

import numpy as np

#: The dict's ``type``.
SURFACE_TYPE = "bspline_sag"


def _clamped(knots: np.ndarray, degree: int) -> None:
    if knots.ndim != 1 or len(knots) < 2 * degree + 2:
        raise ValueError(f"a degree-{degree} B-spline needs at least {2 * degree + 2} knots, got {len(knots)}.")
    if not np.all(np.isfinite(knots)) or np.any(np.diff(knots) < 0.0):
        raise ValueError("B-spline knots must be finite and non-decreasing.")
    if np.any(knots[: degree + 1] != knots[0]) or np.any(knots[-degree - 1:] != knots[-1]):
        raise ValueError(f"B-spline knots must be clamped: the first and last repeated {degree + 1} times.")
    if knots[-1] <= knots[0]:
        raise ValueError("B-spline knots must span a non-empty interval.")


def _ratio(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    """num / den, 0 where den is 0 (a repeated knot)."""
    safe = np.where(den != 0.0, den, 1.0)
    return np.where(den != 0.0, num / safe, 0.0)


def basis(knots: Sequence[float], degree: int, x, deriv: int = 0) -> np.ndarray:
    """The B-spline basis functions (or their ``deriv``-th derivatives) at ``x``.

    Args:
        knots: A clamped, non-decreasing knot vector.
        degree: The degree p.
        x: Points in the knots' range (the right end included).
        deriv: The order of derivative, 0 for the values.

    Returns:
        An array (len(x), n), n = len(knots) - p - 1: row k holds every basis
        function at x[k]; each row sums to 1 when ``deriv`` is 0.
    """
    t = np.asarray(knots, dtype=float)
    p = int(degree)
    x = np.atleast_1d(np.asarray(x, dtype=float))
    n = len(t) - p - 1
    if deriv > p:
        return np.zeros((x.size, n))
    xc = x[:, None]
    N = ((xc >= t[None, :-1]) & (xc < t[None, 1:])).astype(float)
    last = int(np.nonzero(t[:-1] < t[1:])[0][-1])            # the right end joins the last span
    at_end = x == t[-1]
    N[at_end] = 0.0
    N[at_end, last] = 1.0
    for k in range(1, p - deriv + 1):                         # values up to degree p - deriv
        i = np.arange(len(t) - k - 1)
        left = _ratio(xc - t[i], t[i + k] - t[i])
        right = _ratio(t[i + k + 1] - xc, t[i + k + 1] - t[i + 1])
        N = left * N[:, :-1] + right * N[:, 1:]
    for k in range(p - deriv + 1, p + 1):                     # then each derivative raises the degree by one
        i = np.arange(len(t) - k - 1)
        left = _ratio(np.full(i.size, float(k)), t[i + k] - t[i])
        right = _ratio(np.full(i.size, float(k)), t[i + k + 1] - t[i + 1])
        N = left * N[:, :-1] - right * N[:, 1:]
    return N


def local_basis(knots: Sequence[float], degree: int, x, deriv: int = 0) -> Tuple[np.ndarray, np.ndarray]:
    """The p + 1 basis functions nonzero at each ``x`` (or their ``deriv``-th derivatives).

    Args:
        knots: A clamped, non-decreasing knot vector.
        degree: The degree p.
        x: Points in the knots' range (the right end joins the last span).
        deriv: The order of derivative, 0 for the values.

    Returns:
        (first, values): first (len(x),) the index of the first function,
        values (len(x), p + 1) the functions first .. first + p: the
        columns ``basis`` gives there, the others being 0.
    """
    t = np.asarray(knots, dtype=float)
    p = int(degree)
    x = np.atleast_1d(np.asarray(x, dtype=float))
    n = len(t) - p - 1
    k = np.clip(np.searchsorted(t, x, side="right") - 1, p, n - 1)   # the span: t[k] <= x < t[k + 1]
    if deriv > p:
        return k - p, np.zeros((x.size, p + 1))
    d = np.zeros((x.size, p + 2))
    d[:, deriv:p + 1] = _local_values(t, p - deriv, x, k)               # the degree p - deriv functions
    for m in range(p - deriv + 1, p + 1):                               # raised to degree p (eq. 2.7)
        new = np.zeros_like(d)
        for col in range(p + 1):
            i = k - p + col
            new[:, col] = _ratio(np.full(x.size, float(m)), t[i + m] - t[i]) * d[:, col] \
                - _ratio(np.full(x.size, float(m)), t[i + m + 1] - t[i + 1]) * d[:, col + 1]
        d = new
    return k - p, d[:, :p + 1]


def _local_values(t: np.ndarray, p: int, x: np.ndarray, k: np.ndarray) -> np.ndarray:
    """The NURBS Book A2.2 at the spans k: the degree-p functions k - p .. k, (len(x), p + 1)."""
    values = np.ones((x.size, 1))
    left = np.zeros((x.size, p + 1))
    right = np.zeros((x.size, p + 1))
    for j in range(1, p + 1):
        left[:, j] = x - t[k + 1 - j]
        right[:, j] = t[k + j] - x
        saved = np.zeros(x.size)
        new = np.empty((x.size, j + 1))
        for r in range(j):
            temp = values[:, r] / (right[:, r + 1] + left[:, j - r])
            new[:, r] = saved + right[:, r + 1] * temp
            saved = left[:, j - r] * temp
        new[:, j] = saved
        values = new
    return values


def averaged_knots(u: Sequence[float], degree: int) -> np.ndarray:
    """Clamped knots for interpolating at the parameters ``u`` (The NURBS Book eq. 9.8)."""
    u = np.asarray(u, dtype=float)
    p = int(degree)
    if u.size < p + 1:
        raise ValueError(f"interpolating at degree {p} needs at least {p + 1} points, got {u.size}.")
    if np.any(np.diff(u) <= 0.0):
        raise ValueError("interpolation points must increase strictly.")
    inner = [float(np.mean(u[j:j + p])) for j in range(1, u.size - p)]
    return np.concatenate([np.full(p + 1, u[0]), inner, np.full(p + 1, u[-1])])


def creased_knots(lo: float, hi: float, spans: int, creases: Sequence[float] = (), degree: int = 3) -> np.ndarray:
    """Clamped knots over [lo, hi]: ``spans`` uniform spans in each piece between creases, each crease a knot
    of multiplicity ``degree``, where the curve is only C0 (a fold, as between a sectored face's sectors)."""
    p = int(degree)
    cuts = sorted(float(c) for c in creases)
    if spans < 1 or any(not lo < c < hi for c in cuts):
        raise ValueError(f"spans must be 1 or more and creases inside ({lo}, {hi}); got {spans}, {cuts}.")
    edges = [float(lo)] + cuts + [float(hi)]
    inner = [np.linspace(a, b, spans + 1)[1:-1] for a, b in zip(edges[:-1], edges[1:])]
    return np.sort(np.concatenate([np.full(p + 1, lo), np.full(p + 1, hi), np.repeat(cuts, p)] + inner))


class BSplineSurface:
    """A height field z = S(x, y), a tensor-product B-spline over a rectangle.

    Attributes:
        knots_x, knots_y: The clamped knot vectors.
        heights: The control heights, shape (n_x, n_y).
        degree: (p, q).
        domain: ((x0, x1), (y0, y1)), the rectangle the surface covers.
    """

    def __init__(self, knots_x: Sequence[float], knots_y: Sequence[float], heights,
                 degree: Tuple[int, int] = (3, 3)) -> None:
        p, q = (int(d) for d in degree)
        if p < 1 or q < 1:
            raise ValueError(f"a B-spline surface needs degrees of at least 1, got {degree!r}.")
        tx, ty = np.asarray(knots_x, dtype=float), np.asarray(knots_y, dtype=float)
        _clamped(tx, p)
        _clamped(ty, q)
        c = np.asarray(heights, dtype=float)
        shape = (len(tx) - p - 1, len(ty) - q - 1)
        if c.shape != shape:
            raise ValueError(f"the knots and degrees need {shape} control heights, got {c.shape}.")
        if not np.all(np.isfinite(c)):
            raise ValueError("control heights must be finite.")
        self.knots_x, self.knots_y, self.heights, self.degree = tx, ty, c, (p, q)
        self.domain = ((float(tx[0]), float(tx[-1])), (float(ty[0]), float(ty[-1])))

    def _inside(self, x: np.ndarray, y: np.ndarray, tol: float) -> None:
        (x0, x1), (y0, y1) = self.domain
        span = max(x1 - x0, y1 - y0)
        if np.any(x < x0 - tol * span) or np.any(x > x1 + tol * span) or \
                np.any(y < y0 - tol * span) or np.any(y > y1 + tol * span):
            raise ValueError(f"points outside the surface's domain {self.domain}.")

    def sag(self, x, y, dx: int = 0, dy: int = 0) -> np.ndarray:
        """S, or its partial derivative of order (dx, dy), at the points (x, y).

        Raises:
            ValueError: For a point outside the domain (beyond round-off).
        """
        x, y = np.broadcast_arrays(np.atleast_1d(np.asarray(x, dtype=float)),
                                   np.atleast_1d(np.asarray(y, dtype=float)))
        self._inside(x, y, 1e-12)
        (x0, x1), (y0, y1) = self.domain
        xs, ys = np.clip(x.ravel(), x0, x1), np.clip(y.ravel(), y0, y1)
        p, q = self.degree
        ix, bx = local_basis(self.knots_x, p, xs, dx)
        iy, by = local_basis(self.knots_y, q, ys, dy)
        block = self.heights[ix[:, None, None] + np.arange(p + 1)[None, :, None],
                             iy[:, None, None] + np.arange(q + 1)[None, None, :]]
        return np.einsum("ka,kab,kb->k", bx, block, by).reshape(x.shape)

    def normal(self, x, y) -> np.ndarray:
        """The unit normal (-S_x, -S_y, 1) / |.| at (x, y), towards +z; shape (..., 3)."""
        sx, sy = self.sag(x, y, 1, 0), self.sag(x, y, 0, 1)
        n = np.stack([-sx, -sy, np.ones_like(sx)], axis=-1)
        return n / np.linalg.norm(n, axis=-1, keepdims=True)

    def height_bounds(self) -> Tuple[float, float]:
        """The smallest and largest control height: the surface lies between them."""
        return float(self.heights.min()), float(self.heights.max())

    @classmethod
    def interpolate(cls, xs: Sequence[float], ys: Sequence[float], z, degree: Tuple[int, int] = (3, 3)
                    ) -> "BSplineSurface":
        """The surface through the grid of heights ``z[i, j]`` at (xs[i], ys[j]).

        Knots by averaging; exact for a polynomial of degree up to ``degree``.
        """
        xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
        z = np.asarray(z, dtype=float)
        if z.shape != (xs.size, ys.size):
            raise ValueError(f"heights of shape {(xs.size, ys.size)} expected, got {z.shape}.")
        tx, ty = averaged_knots(xs, degree[0]), averaged_knots(ys, degree[1])
        bx, by = basis(tx, degree[0], xs), basis(ty, degree[1], ys)
        c = np.linalg.solve(bx, z)                 # B_x C B_y^T = Z
        c = np.linalg.solve(by, c.T).T
        return cls(tx, ty, c, degree)

    @classmethod
    def from_function(cls, f: Callable[[np.ndarray, np.ndarray], np.ndarray],
                      domain: Tuple[Tuple[float, float], Tuple[float, float]],
                      counts: Tuple[int, int], degree: Tuple[int, int] = (3, 3)) -> "BSplineSurface":
        """The surface interpolating ``f(x, y)`` on an even grid of ``counts`` points over ``domain``."""
        xs = np.linspace(domain[0][0], domain[0][1], int(counts[0]))
        ys = np.linspace(domain[1][0], domain[1][1], int(counts[1]))
        gx, gy = np.meshgrid(xs, ys, indexing="ij")
        return cls.interpolate(xs, ys, np.asarray(f(gx, gy), dtype=float), degree)

    def to_dict(self) -> Dict[str, Any]:
        """The surface as plain data (C-FREEFORM-01)."""
        return {"type": SURFACE_TYPE, "degree": list(self.degree), "knots_x": self.knots_x.tolist(),
                "knots_y": self.knots_y.tolist(), "heights": self.heights.tolist()}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "BSplineSurface":
        if d.get("type") != SURFACE_TYPE:
            raise ValueError(f"not a {SURFACE_TYPE!r} surface: type {d.get('type')!r}.")
        return cls(d["knots_x"], d["knots_y"], d["heights"], tuple(d["degree"]))


__all__ = ["SURFACE_TYPE", "BSplineSurface", "averaged_knots", "basis", "creased_knots", "local_basis"]
