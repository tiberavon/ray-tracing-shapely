"""
Python-specific module: grin_steppers -- integrators of the ray equation in a graded index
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
PYTHON-SPECIFIC MODULE: grin_steppers
===============================================================================
The steppers a GRIN glass of the scene (`BaseGrinGlass`) can take, other than upstream's Euler step
(which stays in core, `base_grin_glass.euler_step`). Each has the stepper interface core fixes:

    stepper(pos, tan, h, n_fn, grad_fn) -> (pos_new, tan_new, opl)

pos and tan are (x, y) pairs (tan a unit tangent), h the step in arc length, n_fn(x, y) the index and
grad_fn(x, y) its gradient (a pair); it returns the point and the unit tangent a step on, and the step's
optical path ∫ n ds. A glass selects one by name (``method``); this module registers its own with
`register` (the package's ``__init__`` does so lazily, on the first step taken).

- **`rk4`**: the generic classical Runge-Kutta step of y' = f(y) (also `grin.trace_grin`'s).
- **`rk4_step`**: the ray equation in arc length, dx/ds = p/|p|, dp/ds = ∇n, d(opl)/ds = n, with
  p = n t the optical momentum, one RK4 step: error per unit length O(h⁴), the step's arc length exactly h,
  and |p| = n kept to that order.

The arithmetic is operators and a square root as a power, with no branch on a ray's values: the same code
runs on floats, NumPy arrays or torch tensors (a ray bundle, or a differentiable trace).
===============================================================================
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Tuple

Pair = Tuple[Any, Any]


def rk4(rhs: Callable[[Any], Any], y: Any, h: Any) -> Any:
    """One classical Runge-Kutta step of y' = rhs(y) (autonomous), of size ``h``: y is an array."""
    k1 = rhs(y)
    k2 = rhs(y + 0.5 * h * k1)
    k3 = rhs(y + 0.5 * h * k2)
    k4 = rhs(y + h * k3)
    return y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def rk4_step(pos: Pair, tan: Pair, h: Any, n_fn: Callable[[Any, Any], Any],
             grad_fn: Callable[[Any, Any], Pair]) -> Tuple[Pair, Pair, Any]:
    """One RK4 step of the ray equation in arc length (the stepper interface).

    The state is (x, y, p_x, p_y, opl), with p = n t; |p| is n to the step's order, and the returned
    tangent is p / |p|.
    """
    def f(x, y, px, py):
        n = n_fn(x, y)
        gx, gy = grad_fn(x, y)
        inv = (px * px + py * py) ** -0.5
        return px * inv, py * inv, gx, gy, n

    x0, y0 = pos
    n0 = n_fn(x0, y0)
    px0, py0 = n0 * tan[0], n0 * tan[1]
    a = f(x0, y0, px0, py0)
    b = f(x0 + 0.5 * h * a[0], y0 + 0.5 * h * a[1], px0 + 0.5 * h * a[2], py0 + 0.5 * h * a[3])
    c = f(x0 + 0.5 * h * b[0], y0 + 0.5 * h * b[1], px0 + 0.5 * h * b[2], py0 + 0.5 * h * b[3])
    d = f(x0 + h * c[0], y0 + h * c[1], px0 + h * c[2], py0 + h * c[3])
    w = h / 6.0
    x1 = x0 + w * (a[0] + 2.0 * b[0] + 2.0 * c[0] + d[0])
    y1 = y0 + w * (a[1] + 2.0 * b[1] + 2.0 * c[1] + d[1])
    px1 = px0 + w * (a[2] + 2.0 * b[2] + 2.0 * c[2] + d[2])
    py1 = py0 + w * (a[3] + 2.0 * b[3] + 2.0 * c[3] + d[3])
    opl = w * (a[4] + 2.0 * b[4] + 2.0 * c[4] + d[4])
    inv = (px1 * px1 + py1 * py1) ** -0.5
    return (x1, y1), (px1 * inv, py1 * inv), opl


#: This module's steppers, by the name a glass selects them with.
STEPPERS: Dict[str, Callable] = {"rk4": rk4_step}


def register() -> None:
    """Register this module's steppers on `BaseGrinGlass` (replacing the lazy entries)."""
    from ..core.scene_objs.base_grin_glass import BaseGrinGlass
    for name, fn in STEPPERS.items():
        BaseGrinGlass.register_stepper(name, fn)


__all__ = ["STEPPERS", "register", "rk4", "rk4_step"]
