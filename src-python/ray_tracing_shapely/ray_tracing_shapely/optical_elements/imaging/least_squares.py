"""
Python-specific module: damped least squares -- the optimisation step of lens design programs, its exact constraints, its damping search and the practical bounds on a lens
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
Damped least squares (Shannon, *The Art and Science of Optical Design*, ch. 5)
===============================================================================
The step a lens design program takes, written out so that each part can be seen
and changed: the merit function, the derivative matrix by finite differences,
the damped normal equations, exact constraints by Lagrange multipliers, and a
search over the damping for the step that lowers the merit function most.

- `weighted_merit`: ψ = √Σ ω_j²(α_j − α_jt)² (eq. 5.1).
- `jacobian`: the derivative matrix by forward differences, one step per
  variable.
- `damped_step`: (AᵀA + p²I)x = −Aᵀα (eq. 5.6), and with exact constraints
  Bx = γ the joint system of eq. 5.8.
- `damped_least_squares`: the iteration. Derivatives at the current point, a
  step for each trial damping, the best step kept, until the merit function
  stops falling. Bounds are kept by clipping each step. Every iteration is
  recorded (`Iteration`).
- `thickness_range`, `steepest_radius`: Shannon's practical limits on a
  lens element (§5.2.2).

Kidger (*Intermediate Optical Design*, ch. 1) adds two variants:

- multiplicative damping (``form="multiplicative"``): the diagonal of AᵀA
  multiplied by 1 + p², so each variable is damped in proportion to its own
  sensitivity, in place of the additive AᵀA + p²I;
- `halving_search`: his program's search for the damping in one iteration.
  Start from the last iteration's p; while the merit function improves,
  halve p; if the first trial is worse than the current lens, double p until
  one is better. The best trial is kept.
- `glass_boundary`: the distances by which a glass (index, dispersion) lies
  outside a polygon of available glasses, the defects his program adds to
  the merit function when glasses vary (§1.4.7).

numpy only. Residuals and constraints are any functions of the variables; the
Optiland bridge's `lens_staged` builds them from a lens.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional, Sequence, Tuple

import numpy as np

__all__ = [
    "weighted_merit", "jacobian", "damped_step", "Iteration", "LeastSquaresResult", "damped_least_squares", "DAMPINGS",
    "thickness_range", "steepest_radius", "halving_search", "Trial", "glass_boundary", "FORMS",
]

#: The damping forms: AᵀA + p²I, or AᵀA with its diagonal multiplied by 1 + p².
FORMS: Tuple[str, ...] = ("additive", "multiplicative")

#: The trial dampings, relative to the root-mean-square diagonal of AᵀA (and absolute when that is 0).
DAMPINGS: Tuple[float, ...] = (0.0, 1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0)

Vector = Callable[[np.ndarray], Sequence[float]]


def weighted_merit(residuals: Sequence[float], weights: Optional[Sequence[float]] = None,
          targets: Optional[Sequence[float]] = None) -> float:
    """ψ = √Σ ω_j²(α_j − α_jt)² (Shannon eq. 5.1). Weights default to 1, targets to 0."""
    a = np.asarray(residuals, dtype=float).ravel()
    if targets is not None:
        a = a - np.asarray(targets, dtype=float).ravel()
    if weights is not None:
        w = np.asarray(weights, dtype=float).ravel()
        if w.shape != a.shape:
            raise ValueError(f"one weight per defect: {a.size} defects, {w.size} weights")
        a = a * w
    return float(math.sqrt(float(a @ a)))


def jacobian(fun: Vector, x: Sequence[float], steps: Sequence[float], f0: Optional[Sequence[float]] = None
             ) -> np.ndarray:
    """∂f_i/∂x_j by forward differences, x_j moved by ``steps[j]``. Rows: the defects; columns: the variables."""
    x = np.asarray(x, dtype=float)
    h = np.asarray(steps, dtype=float).ravel()
    if h.shape != x.shape or np.any(h == 0.0):
        raise ValueError("one nonzero step per variable")
    base = np.asarray(fun(x) if f0 is None else f0, dtype=float).ravel()
    cols = []
    for j in range(x.size):
        xj = x.copy()
        xj[j] += h[j]
        cols.append((np.asarray(fun(xj), dtype=float).ravel() - base) / h[j])
    return np.column_stack(cols) if cols else np.zeros((base.size, 0))


def _damped_matrix(AtA: np.ndarray, damping: float, form: str) -> np.ndarray:
    if form == "additive":
        return AtA + (float(damping) ** 2) * np.eye(AtA.shape[0])
    if form == "multiplicative":
        return AtA + (float(damping) ** 2) * np.diag(np.diag(AtA))
    raise ValueError(f"form is one of {FORMS}, got {form!r}")


def damped_step(A: np.ndarray, alpha: Sequence[float], damping: float = 0.0, B: Optional[np.ndarray] = None,
                gamma: Optional[Sequence[float]] = None, form: str = "additive") -> np.ndarray:
    """The change of variables x of one damped-least-squares step.

    Without constraints, (AᵀA + p²I)x = −Aᵀα (eq. 5.6), p = ``damping``; p = 0 gives the plain normal equations
    (5.4). ``form="multiplicative"``: AᵀA with its diagonal multiplied by 1 + p² in place of AᵀA + p²I (Kidger's
    multiplicative damping), so a variable with no effect is not damped at all. With constraints Bx = γ (eq. 5.7), the joint system of eq. 5.8: [[AᵀA + p²I, Bᵀ], [B, 0]] [x, λ] =
    [−Aᵀα, γ], solved for x (λ, the multipliers, are not needed). A singular system is solved by least squares.
    """
    A = np.atleast_2d(np.asarray(A, dtype=float))
    a = np.asarray(alpha, dtype=float).ravel()
    n = A.shape[1]
    M = _damped_matrix(A.T @ A, damping, form)
    rhs = -A.T @ a
    if B is None or np.size(B) == 0:
        return np.linalg.lstsq(M, rhs, rcond=None)[0]
    B = np.atleast_2d(np.asarray(B, dtype=float))
    g = np.asarray(gamma, dtype=float).ravel()
    if B.shape != (g.size, n):
        raise ValueError(f"B must be {g.size} x {n}, got {B.shape}")
    K = np.block([[M, B.T], [B, np.zeros((g.size, g.size))]])
    return np.linalg.lstsq(K, np.concatenate([rhs, g]), rcond=None)[0][:n]


@dataclass
class Iteration:
    """One step: the merit function after it, the damping chosen, the step's length and the constraints' miss."""

    merit: float
    damping: float
    step: float
    constraint_miss: float = 0.0


@dataclass
class LeastSquaresResult:
    """Where damped least squares stopped, and how it got there."""

    x: np.ndarray
    merit: float
    residuals: np.ndarray
    constraint_miss: float
    iterations: List[Iteration] = field(default_factory=list)
    reason: str = ""

    @property
    def converged(self) -> bool:
        """The merit function stopped falling (or reached ``tol``), with the constraints held."""
        return self.reason in ("tolerance", "stalled")


def _clip(x: np.ndarray, bounds: Optional[Sequence[Tuple[float, float]]]) -> np.ndarray:
    if bounds is None:
        return x
    lo = np.array([-np.inf if b[0] is None else b[0] for b in bounds], dtype=float)
    hi = np.array([np.inf if b[1] is None else b[1] for b in bounds], dtype=float)
    return np.minimum(np.maximum(x, lo), hi)


def damped_least_squares(residuals: Vector, x0: Sequence[float], *, constraints: Optional[Vector] = None,
                         steps: Optional[Sequence[float]] = None, dampings: Sequence[float] = DAMPINGS,
                         bounds: Optional[Sequence[Tuple[Optional[float], Optional[float]]]] = None,
                         maxiter: int = 50, tol: float = 0.0, rtol: float = 1e-10,
                         constraint_tol: float = 1e-9, form: str = "additive") -> LeastSquaresResult:
    """Minimise the merit function of ``residuals`` (weighted defects α, eq. 5.1) by damped least squares.

    Each iteration computes the derivative matrix A at x (`jacobian`), takes the step of `damped_step` for every
    damping in ``dampings`` (each times the root-mean-square diagonal of AᵀA, so that one list serves any scale),
    clips it to ``bounds`` and keeps the step that leaves the lowest merit function: Shannon's "trial values ... which
    minimize the size of the subsequent merit function" (§5.4.1.1). ``constraints``: defects to be met exactly
    (eqs. 5.7-5.8), linearised at each iteration (γ = −c(x)); each trial step is brought back onto them by a few
    chord-Newton corrections with the same B, as a program's solves would, and is kept only if it does not leave
    them missed by more than before (or by more than ``constraint_tol``).

    Stops when the merit function reaches ``tol`` ("tolerance"), when no damping lowers it by more than ``rtol`` of
    its value ("stalled"), or after ``maxiter`` iterations ("maxiter").

    Args:
        steps: the finite-difference step per variable (default 1e-6 of max(1, |x_j|)). Shannon: steps that change
            the defects by similar amounts.
        form: "additive" or "multiplicative" damping (`damped_step`); multiplicative dampings are not rescaled.
        bounds: (low, high) per variable, None for no limit.
    """
    x = np.asarray(x0, dtype=float).ravel().copy()
    if maxiter < 0:
        raise ValueError(f"maxiter must be at least 0, got {maxiter}")
    if not dampings:
        raise ValueError("at least one trial damping")
    if form not in FORMS:
        raise ValueError(f"form is one of {FORMS}, got {form!r}")
    if bounds is not None and len(bounds) != x.size:
        raise ValueError(f"one bound per variable: {x.size} variables, {len(bounds)} bounds")
    x = _clip(x, bounds)
    h = (np.asarray(steps, dtype=float).ravel() if steps is not None
         else 1e-6 * np.maximum(1.0, np.abs(x)))

    def miss(v: np.ndarray) -> Tuple[np.ndarray, float]:
        if constraints is None:
            return np.zeros(0), 0.0
        c = np.asarray(constraints(v), dtype=float).ravel()
        return c, float(np.sqrt(c @ c))

    r = np.asarray(residuals(x), dtype=float).ravel()
    psi = float(np.sqrt(r @ r))
    c, cm = miss(x)
    history: List[Iteration] = []
    reason = "maxiter"
    for _ in range(maxiter):
        if psi <= tol and cm <= constraint_tol:
            reason = "tolerance"
            break
        A = jacobian(residuals, x, h, r)
        B = jacobian(constraints, x, h, c) if constraints is not None else None
        scale = math.sqrt(float(np.mean(np.diag(A.T @ A)))) if A.size else 0.0
        scale = scale if scale > 0.0 and form == "additive" else 1.0
        best = None
        for p in dampings:
            dx = damped_step(A, r, p * scale, B, -c if B is not None else None, form)
            xn = _clip(x + dx, bounds)
            cn, cmn = miss(xn)
            for _ in range(8 if B is not None else 0):       # back onto curved constraints (chord Newton, B kept)
                if cmn <= constraint_tol:
                    break
                xt = _clip(xn - np.linalg.lstsq(B, cn, rcond=None)[0], bounds)
                ct, cmt = miss(xt)
                if cmt >= cmn:
                    break
                xn, cn, cmn = xt, ct, cmt
            rn = np.asarray(residuals(xn), dtype=float).ravel()
            pn = float(np.sqrt(rn @ rn))
            if cmn > max(cm, constraint_tol) * (1.0 + 1e-6):
                continue
            # With constraints still missed, the step that meets them best comes first.
            key = (round(cmn / constraint_tol) if cm > constraint_tol else 0, pn)
            if best is None or key < best[0]:
                best = (key, p, xn, rn, pn, cn, cmn)
        if best is None:
            reason = "stalled"
            break
        _, p, xn, rn, pn, cn, cmn = best
        if pn >= psi * (1.0 - rtol) and not (cm > constraint_tol and cmn < cm):
            reason = "stalled"
            break
        history.append(Iteration(pn, p * scale, float(np.linalg.norm(xn - x)), cmn))
        x, r, psi, c, cm = xn, rn, pn, cn, cmn
    else:
        reason = "tolerance" if (psi <= tol and cm <= constraint_tol) else "maxiter"
    residuals(x)                     # leave whatever the residuals set up (a lens) at the answer
    return LeastSquaresResult(x, psi, r, cm, history, reason)


@dataclass(frozen=True)
class Trial:
    """One damping tried in an iteration: p, the merit function found, and whatever the evaluation returned."""

    damping: float
    merit: float
    payload: Any = None


def halving_search(evaluate: Callable[[float], Tuple[float, Any]], damping: float, current: float, *,
                   factor: float = 2.0, tries: int = 8, smallest: float = 1e-12) -> Tuple[Trial, List[Trial]]:
    """Kidger's search for the damping in one iteration: the best trial, and every trial in the order made.

    ``evaluate(p)`` returns (merit function, payload) for the step damped by p; ``current`` is the merit function
    before the step. The first trial uses ``damping`` (the last iteration's). If it is better than ``current``, p is
    divided by ``factor`` while each trial improves on the last; otherwise p is multiplied by ``factor`` until a trial
    is better than ``current`` (at most ``tries`` trials in all). The best trial is returned even if it is worse than
    ``current``: the caller decides whether to stop.
    """
    if not damping > 0.0 or not factor > 1.0 or tries < 1:
        raise ValueError(f"need damping > 0, factor > 1 and tries >= 1, got {damping}, {factor}, {tries}")
    trials: List[Trial] = []

    def run(p: float) -> Trial:
        m, payload = evaluate(p)
        trials.append(Trial(float(p), float(m), payload))
        return trials[-1]

    t = run(damping)
    if t.merit < current:
        while len(trials) < tries and t.damping / factor >= smallest:
            n = run(t.damping / factor)
            if not n.merit < t.merit:
                break
            t = n
    else:
        p = damping
        while len(trials) < tries:
            p *= factor
            if run(p).merit < current:
                break
    return min(trials, key=lambda q: q.merit), trials


def glass_boundary(index: float, dispersion: float, vertices: Sequence[Tuple[float, float]]) -> np.ndarray:
    """How far a glass lies outside each edge of a convex polygon of available glasses, 0 for the edges it is inside.

    ``vertices``: the corner glasses as (dispersion, index), e.g. (n_F − n_C, n_d), in order around the polygon (either
    sense). Each distance is measured in the (dispersion, index) plane as given, so scale the axes first if they
    should count alike. Kidger's program adds these to the merit function when glasses vary: a glass outside one
    edge is drawn back to it, outside two to their corner (§1.4.7).
    """
    v = np.asarray(vertices, dtype=float)
    if v.ndim != 2 or v.shape[0] < 3 or v.shape[1] != 2:
        raise ValueError("at least three (dispersion, index) vertices")
    p = np.array([float(dispersion), float(index)])
    edges = np.roll(v, -1, axis=0) - v
    area = 0.5 * float(np.sum(v[:, 0] * np.roll(v[:, 1], -1) - np.roll(v[:, 0], -1) * v[:, 1]))
    if area == 0.0:
        raise ValueError("the vertices enclose no area")
    sense = 1.0 if area > 0 else -1.0
    # outward normal of each edge for a polygon in the given sense
    normals = sense * np.column_stack([edges[:, 1], -edges[:, 0]]) / np.linalg.norm(edges, axis=1)[:, None]
    return np.maximum(0.0, np.sum((p - v) * normals, axis=1))


def thickness_range(diameter: float) -> Tuple[float, float]:
    """Shannon's buildable centre thickness for a glass element: one tenth to one quarter of its diameter (§5.1.1)."""
    if not diameter > 0:
        raise ValueError(f"the diameter must be positive, got {diameter}")
    return diameter / 10.0, diameter / 4.0


def steepest_radius(diameter: float, ratio: float = 4.0) -> float:
    """The smallest |radius| Shannon's practical limit allows: radius over diameter greater than ``ratio``, "four or
    five" (§5.2.2). A limit for a cost-driven element, not a law: a fast cemented achromat cannot meet it."""
    if not diameter > 0 or not ratio > 0:
        raise ValueError(f"the diameter and the ratio must be positive, got {diameter}, {ratio}")
    return ratio * diameter
