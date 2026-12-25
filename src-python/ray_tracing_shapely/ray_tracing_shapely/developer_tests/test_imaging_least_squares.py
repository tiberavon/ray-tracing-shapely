"""
Python-specific module: test imaging least squares -- the merit function, the damped step, exact constraints, bounds and the damping search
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
optical_elements/imaging/least_squares.py
===============================================================================
Exact cases on made-up problems:
- the merit function is eq. 5.1, the forward-difference derivatives the
  analytic ones;
- undamped, a linear problem is solved in one step; damping shortens the step
  and turns it toward the steepest descent;
- a linear constraint is met exactly at the constrained minimum (eq. 5.8), a
  nonlinear one to its tolerance;
- Rosenbrock's valley is followed to its minimum;
- bounds hold the answer on the boundary;
- multiplicative damping is additive damping on the variables scaled by their
  sensitivities, so it does not depend on the variables' units;
- the halving search halves while the merit function improves and doubles
  from a worse first trial;
- a glass's distances outside a polygon of glasses;
- the practical limits and the refusals.
===============================================================================
"""
import math

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.imaging import least_squares as ls


def test_the_merit_function_and_the_derivatives():
    assert ls.weighted_merit([3.0, 4.0]) == pytest.approx(5.0)
    assert ls.weighted_merit([1.0, 2.0], weights=[2.0, 1.0], targets=[0.0, 2.0]) == pytest.approx(2.0)
    f = lambda v: np.array([v[0] ** 2 * v[1], math.sin(v[1])])
    J = ls.jacobian(f, [1.5, 0.3], [1e-7, 1e-7])
    assert np.allclose(J, [[2 * 1.5 * 0.3, 1.5 ** 2], [0.0, math.cos(0.3)]], atol=1e-6)


def test_undamped_a_linear_problem_is_solved_in_one_step_and_damping_shortens_the_step():
    rng = np.random.default_rng(3)
    A, b = rng.normal(size=(6, 3)), rng.normal(size=6)
    x = ls.damped_step(A, -b, 0.0)
    assert np.allclose(x, np.linalg.lstsq(A, b, rcond=None)[0])
    lengths = [np.linalg.norm(ls.damped_step(A, -b, p)) for p in (0.0, 0.3, 1.0, 3.0, 30.0)]
    assert all(a > c for a, c in zip(lengths, lengths[1:]))
    far = ls.damped_step(A, -b, 1e4)                  # heavily damped: along −Aᵀα, the steepest descent
    g = A.T @ b
    assert far @ g / (np.linalg.norm(far) * np.linalg.norm(g)) == pytest.approx(1.0, abs=1e-6)
    result = ls.damped_least_squares(lambda v: A @ v - b, [0.0, 0.0, 0.0])
    assert np.allclose(result.x, x, atol=1e-7) and result.converged


def test_constraints_are_met_exactly_at_the_constrained_minimum():
    # Nearest point to (2, 1) on x + y = 1 is (1, 0); on the unit circle, nearest to (2, 2) is (1, 1)/√2.
    lin = ls.damped_least_squares(lambda v: [v[0] - 2.0, v[1] - 1.0], [0.0, 0.0], constraints=lambda v: [v[0] + v[1] - 1.0])
    assert np.allclose(lin.x, [1.0, 0.0], atol=1e-8) and lin.constraint_miss < 1e-9
    circ = ls.damped_least_squares(lambda v: [v[0] - 2.0, v[1] - 2.0], [1.0, 0.2],
                                   constraints=lambda v: [v[0] ** 2 + v[1] ** 2 - 1.0])
    assert np.allclose(circ.x, [1 / math.sqrt(2)] * 2, atol=1e-6) and circ.constraint_miss < 1e-8
    B, g = np.array([[1.0, 1.0]]), [1.0]
    step = ls.damped_step(np.eye(2), [-2.0, -1.0], 0.0, B, g)
    assert B @ step == pytest.approx(g)


def test_rosenbrocks_valley_and_the_record_of_iterations():
    result = ls.damped_least_squares(lambda v: [10.0 * (v[1] - v[0] ** 2), 1.0 - v[0]], [-1.2, 1.0], maxiter=200,
                                     tol=1e-12)
    assert np.allclose(result.x, [1.0, 1.0], atol=1e-6) and result.converged
    merits = [it.merit for it in result.iterations]
    assert all(a > b for a, b in zip(merits, merits[1:]))         # every kept step lowers the merit function
    assert any(it.damping > 0 for it in result.iterations)        # far from the minimum the step was damped


def test_bounds_hold_the_answer_on_the_boundary():
    result = ls.damped_least_squares(lambda v: [v[0] - 3.0, v[1] + 1.0], [0.0, 0.0], bounds=[(None, 1.0), (0.0, None)])
    assert np.allclose(result.x, [1.0, 0.0]) and result.converged


def test_practical_limits_and_refusals():
    assert ls.thickness_range(36.0) == pytest.approx((3.6, 9.0))
    assert ls.steepest_radius(25.0) == 100.0 and ls.steepest_radius(25.0, 5.0) == 125.0
    with pytest.raises(ValueError):
        ls.thickness_range(0.0)
    with pytest.raises(ValueError):
        ls.weighted_merit([1.0, 2.0], weights=[1.0])
    with pytest.raises(ValueError):
        ls.jacobian(lambda v: v, [1.0, 2.0], [1e-6, 0.0])
    with pytest.raises(ValueError):
        ls.damped_step(np.eye(2), [1.0, 1.0], 0.0, np.ones((1, 3)), [0.0])
    with pytest.raises(ValueError):
        ls.damped_least_squares(lambda v: v, [1.0], bounds=[(0, 1), (0, 1)])
    with pytest.raises(ValueError):
        ls.damped_least_squares(lambda v: v, [1.0], dampings=())


def test_multiplicative_damping_is_additive_damping_on_scaled_variables():
    rng = np.random.default_rng(3)
    A = rng.normal(size=(9, 4)) * np.array([1.0, 30.0, 0.2, 5.0])
    a = rng.normal(size=9)
    d = np.sqrt(np.diag(A.T @ A))
    for p in (0.0, 0.3, 2.0):
        xm = ls.damped_step(A, a, p, form="multiplicative")
        xa = ls.damped_step(A / d, a, p) / d
        assert np.allclose(xm, xa, atol=1e-12)
    # a variable measured in other units gets the same change in those units
    k = np.array([1.0, 1000.0, 1.0, 1.0])
    assert np.allclose(ls.damped_step(A / k, a, 0.5, form="multiplicative") / k,
                       ls.damped_step(A, a, 0.5, form="multiplicative"), atol=1e-12)
    assert not np.allclose(ls.damped_step(A / k, a, 0.5) / k, ls.damped_step(A, a, 0.5), atol=1e-6)
    res = ls.damped_least_squares(lambda x: [10.0 * (x[1] - x[0] ** 2), 1.0 - x[0]], [-1.2, 1.0], maxiter=500,
                                  dampings=(1e-3, 1e-2, 0.1, 1.0, 10.0), form="multiplicative")
    assert np.allclose(res.x, [1.0, 1.0], atol=1e-6)
    with pytest.raises(ValueError):
        ls.damped_step(A, a, 0.1, form="geometric")


def test_the_halving_search():
    best, trials = ls.halving_search(lambda p: ((math.log2(p / 0.0025)) ** 2, p), 0.01, current=50.0)
    assert [t.damping for t in trials] == [0.01, 0.005, 0.0025, 0.00125]
    assert best.damping == 0.0025 and best.payload == 0.0025
    # a first trial worse than the lens: p is doubled until a trial is better
    best, trials = ls.halving_search(lambda p: (10.0 if p < 0.05 else 4.0, None), 0.01, current=5.0)
    assert [t.damping for t in trials] == [0.01, 0.02, 0.04, 0.08] and best.merit == 4.0
    best, trials = ls.halving_search(lambda p: (10.0, None), 0.01, current=5.0, tries=3)
    assert len(trials) == 3 and best.merit == 10.0
    with pytest.raises(ValueError):
        ls.halving_search(lambda p: (0.0, None), 0.0, current=1.0)


def test_a_glass_outside_a_polygon_of_glasses():
    square = [(0.0, 1.5), (0.02, 1.5), (0.02, 1.7), (0.0, 1.7)]
    assert np.allclose(ls.glass_boundary(1.6, 0.01, square), 0.0)
    out = ls.glass_boundary(1.75, 0.01, square)
    assert np.isclose(out.max(), 0.05) and np.count_nonzero(out) == 1
    corner = ls.glass_boundary(1.8, 0.03, square[::-1])          # either sense; outside two edges
    assert np.count_nonzero(corner) == 2 and np.isclose(sorted(corner)[-2], 0.01) and np.isclose(corner.max(), 0.1)
    with pytest.raises(ValueError):
        ls.glass_boundary(1.6, 0.01, [(0.0, 1.5), (0.01, 1.6), (0.02, 1.7)])
