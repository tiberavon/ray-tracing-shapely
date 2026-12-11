"""
Original work Copyright 2024 The Ray Optics Simulation authors and contributors
Python translation Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
"""

import math
import sympy as sp
from typing import Any, Callable, Dict, Optional

# Handle both relative imports (when used as a module) and absolute imports (when run as script)
if __name__ == "__main__":
    from ray_tracing_shapely.core.scene_objs.base_glass import BaseGlass
    from ray_tracing_shapely.core import geometry
    from ray_tracing_shapely.core.equation import latex_to_sympy, sympy_to_function
    from ray_tracing_shapely.core.constants import GREEN_WAVELENGTH
else:
    from .base_glass import BaseGlass
    from .. import geometry
    from ..equation import latex_to_sympy, sympy_to_function
    from ..constants import GREEN_WAVELENGTH

_X, _Y = sp.Symbol('x'), sp.Symbol('y')


def _xy(p):
    """A point (a Point, a dict or a pair) as a pair of floats."""
    if hasattr(p, 'x'):
        return (p.x, p.y)
    if isinstance(p, dict):
        return (p['x'], p['y'])
    return (p[0], p[1])


def _pt(p):
    """A point as a geometry Point."""
    return p if hasattr(p, 'x') else geometry.point(*_xy(p))


def _sign(v):
    """JavaScript's Math.sign (0 at 0)."""
    return 1 if v > 0 else (-1 if v < 0 else 0)


def _wavelength(ray):
    """``ray.wavelength || GREEN_WAVELENGTH``."""
    return getattr(ray, 'wavelength', None) or GREEN_WAVELENGTH


def euler_step(pos, tan, h, n_fn, grad_fn):
    """Upstream's step (BaseGrinGlass.step), in the stepper interface.

    The tangent t turns by h (∇n − (∇n·t) t) / n, both evaluated at ``pos``, and the point moves h
    along the new tangent (not renormalized, as upstream's). The step's optical path is n(pos) times
    its length.

    PYTHON-SPECIFIC: the stepper interface, stepper(pos, tan, h, n_fn, grad_fn) -> (pos_new, tan_new,
    opl), with n_fn(x, y) the index and grad_fn(x, y) its gradient; other steppers are registered by
    name (`BaseGrinGlass.register_stepper`).
    """
    x, y = pos
    tx, ty = tan
    n = n_fn(x, y)
    nx, ny = grad_fn(x, y)
    tx_new = tx + h * (nx * (1 - tx ** 2) - ny * tx * ty) / n
    ty_new = ty + h * (ny * (1 - ty ** 2) - nx * tx * ty) / n
    x_new = x + h * tx_new
    y_new = y + h * ty_new
    opl = n * h * (tx_new * tx_new + ty_new * ty_new) ** 0.5
    return (x_new, y_new), (tx_new, ty_new), opl


class BaseGrinGlass(BaseGlass):
    """
    The base class for GRIN (Gradient-Index) glasses.

    GRIN glasses have a spatially varying refractive index n(x, y) instead of a uniform
    refractive index. Rays propagating through GRIN media follow curved paths according
    to the ray trajectory equation.

    Attributes:
        refIndexFn: The refractive index function n(x,y) in LaTeX format.
        absorptionFn: The absorption coefficient α(x,y) in LaTeX format.
        origin: The origin point for the (x,y) coordinate system used in equations.
        stepSize: The step size for numerical integration of ray trajectory equation.
        intersectTol: Tolerance for intersection calculations (epsilon).

        p: The refractive index function as a SymPy expression string.
        p_der_x: The x-derivative of p as a SymPy expression string.
        p_der_y: The y-derivative of p as a SymPy expression string.
        p_der_x_tex: The x-derivative in LaTeX format.
        p_der_y_tex: The y-derivative in LaTeX format.

        fn_p: Evaluatable function for n(x,y,λ).
        fn_p_der_x: Evaluatable function for ∂n/∂x.
        fn_p_der_y: Evaluatable function for ∂n/∂y.
        fn_alpha: Evaluatable function for α(x,y,λ).

    Notes:
        - Ray trajectories in GRIN media are computed by a stepper selected by ``method``:
          'rk4' (PYTHON-SPECIFIC, the default) or 'euler' (upstream's)
        - Supports body merging: overlapping GRIN glasses combine multiplicatively
        - Uses symbolic differentiation via SymPy for computing gradients
        - Based on: https://doi.org/10.1007/BFb0012092 (sections 11.1 and 11.2)

    Body Merging:
        When multiple GRIN glasses overlap, a temporary "body_merging_obj" is attached
        to each ray. This object stores the combined refractive index function and
        its derivatives for the overlapping region. The functions are combined as:
        - Refractive index: multiplied (n_combined = n1 * n2 * ...)
        - Absorption: added (α_combined = α1 + α2 + ...)
    """

    merges_with_glass = True

    def __init__(self, scene, json_obj: Optional[Dict[str, Any]] = None):
        """
        Initialize the GRIN glass.

        Args:
            scene: The scene the object belongs to.
            json_obj: The JSON object to be deserialized, if any.
        """
        super().__init__(scene, json_obj)
        self.init_fns()

    @classmethod
    def property_schema(cls, obj_data=None, scene=None):
        """Upstream BaseGrinGlass: the index and the absorption, as functions, and the steps."""
        from ray_tracing_shapely.core.scene_objs.base_scene_obj import schema_entry as e
        return [e('refIndexFn', 'equation', 'n(x,y)', variables=['x', 'y', 'lambda'], differentiable=True),
                e('absorptionFn', 'equation', 'α(x,y)', variables=['x', 'y', 'lambda']),
                e('plotFns', 'boolean', 'Plot the functions'),
                e('stepSize', 'number', 'Step size'),
                e('intersectTol', 'number', 'Intersection tolerance'),
                e('partialReflect', 'boolean', 'Simulate partial reflections')]

    def populate_obj_bar(self, obj_bar):
        """
        Populate the object bar with GRIN glass controls.

        Args:
            obj_bar: The object bar to populate.
        """
        if not hasattr(self, 'fn_p') or self.fn_p is None:
            self.init_fns()

        # Refractive index function
        obj_bar.create_equation(
            'n(x,y) = ',
            self.refIndexFn,
            lambda obj, value: self._update_ref_index_fn(obj, value),
            "GRIN refractive index function. Use 'lambda' for wavelength."
        )

        # Absorption function
        obj_bar.create_equation(
            'α(x,y) = ',
            self.absorptionFn,
            lambda obj, value: self._update_absorption_fn(obj, value),
            "Absorption coefficient function (Beta version)"
        )

        # Origin (not for ParamGrinGlass)
        if self.type != 'ParamGrinGlass':
            obj_bar.create_tuple(
                'Coordinate Origin',
                '({},{})'.format(*_xy(self.origin)),
                lambda obj, value: self._update_origin(obj, value)
            )

        # Advanced: Step size
        if obj_bar.show_advanced(not self.are_properties_default(['stepSize'])):
            obj_bar.create_number(
                'Step Size',
                0.1 * self.scene.length_scale,
                1 * self.scene.length_scale,
                0.1 * self.scene.length_scale,
                self.stepSize,
                lambda obj, value: setattr(obj, 'stepSize', float(value)),
                'Step size for numerical integration of ray trajectory',
                True
            )

        # Advanced: Intersection tolerance
        if obj_bar.show_advanced(not self.are_properties_default(['intersectTol'])):
            obj_bar.create_number(
                'Intersection Tolerance',
                1e-3,
                1e-2,
                1e-3,
                self.intersectTol,
                lambda obj, value: setattr(obj, 'intersectTol', float(value)),
                'Epsilon for intersection calculations',
                True
            )

        # Advanced: Symbolic body merging
        if obj_bar.show_advanced(self.scene.symbolic_body_merging):
            obj_bar.create_boolean(
                'Symbolic Body Merging',
                self.scene.symbolic_body_merging,
                lambda obj, value: setattr(obj.scene, 'symbolic_body_merging', value),
                'Use symbolic computation for body merging (slower but more accurate)'
            )

    def _update_ref_index_fn(self, obj, value):
        """Helper to update refractive index function."""
        obj.refIndexFn = value
        obj.init_fns()

    def _update_absorption_fn(self, obj, value):
        """Helper to update absorption function."""
        obj.absorptionFn = value
        obj.init_fns()

    def _update_origin(self, obj, value):
        """Helper to update origin."""
        comma_pos = value.find(',')
        if comma_pos != -1:
            n_origin_x = float(value[1:comma_pos])
            n_origin_y = float(value[comma_pos + 1:-1])
            obj.origin = geometry.point(n_origin_x, n_origin_y)
            obj.init_fns()

    def get_z_index(self):
        """Get the z-index for rendering order."""
        return 0

    def fill_glass(self, canvas_renderer, is_above_light, is_hovered):
        """
        Fill the glass with the GRIN glass color.

        Args:
            canvas_renderer: The canvas renderer.
            is_above_light: Whether rendering above the light layer.
            is_hovered: Whether the object is hovered.
        """
        ctx = canvas_renderer.ctx

        if is_above_light:
            # Draw the highlight only
            ctx.globalAlpha = 0.1
            ctx.fillStyle = self.scene.highlight_color_css if is_hovered else 'transparent'
            ctx.fill('evenodd')
            ctx.globalAlpha = 1
            return

        # Draw GRIN glass with specific color
        ctx.fillStyle = canvas_renderer.rgba_to_css_color(self.scene.theme.grin_glass.color)
        ctx.fill('evenodd')
        ctx.globalAlpha = 1

    def get_ref_index_at(self, point, ray):
        """
        Get the refractive index at a point for a ray.

        Args:
            point: The point to get the refractive index.
            ray: The ray (for wavelength information).

        Returns:
            The refractive index at the point.
        """
        x, y = _xy(point)
        return self.fn_p(x=x, y=y, z=_wavelength(ray))

    def on_ray_enter(self, ray):
        """
        Handle the event when a ray enters the GRIN glass.

        Updates the ray's body_merging_obj to include this glass's refractive index.

        Args:
            ray: The ray that enters the glass.
        """
        if not getattr(ray, 'body_merging_obj', None):
            ray.body_merging_obj = self.init_ref_index(ray)
        ray.body_merging_obj = self.mult_ref_index(ray.body_merging_obj)

    def on_ray_exit(self, ray):
        """
        Handle the event when a ray exits the GRIN glass.

        Updates the ray's body_merging_obj to remove this glass's refractive index.

        Args:
            ray: The ray that exits the glass.
        """
        if not getattr(ray, 'body_merging_obj', None):
            ray.body_merging_obj = self.init_ref_index(ray)
        ray.body_merging_obj = self.dev_ref_index(ray.body_merging_obj)

    # Utility Methods

    def init_fns(self):
        """
        Compute partial derivatives and parse the refractive index function.

        This method:
        1. Parses the LaTeX refractive index function
        2. Computes symbolic derivatives ∂n/∂x and ∂n/∂y using SymPy
        3. Creates evaluatable functions for n, ∂n/∂x, ∂n/∂y, and α
        """
        self.error = None
        try:
            # PYTHON-SPECIFIC: upstream parses the LaTeX with tex-math-parser, differentiates with
            # math.js and evaluates `shiftOrigin` of the LaTeX strings; here one SymPy expression is
            # parsed (as `evaluate_latex` parses), differentiated, and moved to absolute coordinates
            # by substitution, which no function name's letters (\exp, \max) can upset.
            p_expr = latex_to_sympy(self.refIndexFn.replace("\\lambda", "(z)").replace("\\log", "\\ln"))
            self.p = str(p_expr)
            p_der_x_expr = sp.diff(p_expr, _X)
            p_der_y_expr = sp.diff(p_expr, _Y)
            self.p_der_x = str(p_der_x_expr)
            self.p_der_y = str(p_der_y_expr)
            self.p_der_x_tex = sp.latex(p_der_x_expr).replace("{+", "{")
            self.p_der_y_tex = sp.latex(p_der_y_expr).replace("{+", "{")

            self._p_abs = self._shifted(p_expr)
            self.fn_p = sympy_to_function(self._p_abs)
            self.fn_p_der_x = sympy_to_function(self._shifted(p_der_x_expr))
            self.fn_p_der_y = sympy_to_function(self._shifted(p_der_y_expr))

            self._alpha_abs = self._shifted(latex_to_sympy(self.absorptionFn.replace("\\lambda", "(z)")))
            self.fn_alpha = sympy_to_function(self._alpha_abs)
        except Exception as e:
            # Clear functions on error
            self.fn_p = None
            self.fn_p_der_x = None
            self.fn_p_der_y = None
            self.fn_alpha = None
            self.error = str(e)

    def _shifted(self, expr):
        """PYTHON-SPECIFIC: ``expr`` in (x, y) relative to `origin`, as a function of absolute (x, y)."""
        ox, oy = _xy(self.origin)
        return expr.subs({_X: _X - ox, _Y: _Y - oy}, simultaneous=True)

    def shift_origin(self, equation: str) -> str:
        """
        Shift the x and y variables in the equation from relative to origin to absolute.

        Args:
            equation: The equation string (in LaTeX or standard notation).

        Returns:
            The equation with shifted coordinates.
        """
        ox, oy = _xy(self.origin)
        # Protect `\exp` and `\max` so their `x` is not replaced; restore them after.
        return (equation
                .replace("\\exp", "\\EXP")
                .replace("\\max", "\\MAX")
                .replace("x", f"(x-{ox})")
                .replace("\\EXP", "\\exp")
                .replace("\\MAX", "\\max")
                .replace("y", f"(y-{oy})"))

    def _merged(self, p_expr, alpha_expr) -> Dict[str, Any]:
        """PYTHON-SPECIFIC: a symbolic body merging object from its (absolute) n and α expressions."""
        return {
            'p': p_expr,
            'fn_p': sympy_to_function(p_expr),
            'fn_p_der_x': sympy_to_function(sp.diff(p_expr, _X)),
            'fn_p_der_y': sympy_to_function(sp.diff(p_expr, _Y)),
            'alpha': alpha_expr,
            'fn_alpha': sympy_to_function(alpha_expr),
        }

    def mult_ref_index(self, body_merging_obj: Dict[str, Any]) -> Dict[str, Any]:
        """
        Combine this GRIN glass with an existing body merging object.

        The refractive indices are multiplied: n_combined = n_existing * n_this
        The absorptions are added: α_combined = α_existing + α_this

        Args:
            body_merging_obj: The existing body merging object.

        Returns:
            A new body merging object for the overlapping region.
        """
        if getattr(self.scene, 'symbolic_body_merging', False):
            # Symbolic mode: the product differentiated exactly (upstream simplifies it with math.js;
            # PYTHON-SPECIFIC: the SymPy expressions are kept, not strings).
            return self._merged(sp.sympify(body_merging_obj['p']) * self._p_abs,
                                sp.sympify(body_merging_obj['alpha']) + self._alpha_abs)
        # Numerical mode: compose functions directly
        fn_p, fn_p_der_x, fn_p_der_y = self.fn_p, self.fn_p_der_x, self.fn_p_der_y
        new_fn_p = body_merging_obj['fn_p']
        new_fn_p_der_x = body_merging_obj['fn_p_der_x']
        new_fn_p_der_y = body_merging_obj['fn_p_der_y']

        def mul_fn_p(**kwargs):
            return fn_p(**kwargs) * new_fn_p(**kwargs)

        # Product rule: (f * g)' = f * g' + f' * g
        def mul_fn_p_der_x(**kwargs):
            return fn_p(**kwargs) * new_fn_p_der_x(**kwargs) + fn_p_der_x(**kwargs) * new_fn_p(**kwargs)

        def mul_fn_p_der_y(**kwargs):
            return fn_p(**kwargs) * new_fn_p_der_y(**kwargs) + fn_p_der_y(**kwargs) * new_fn_p(**kwargs)

        fn_alpha, new_fn_alpha = self.fn_alpha, body_merging_obj['fn_alpha']

        def sum_fn_alpha(**kwargs):
            return fn_alpha(**kwargs) + new_fn_alpha(**kwargs)

        return {'fn_p': mul_fn_p, 'fn_p_der_x': mul_fn_p_der_x, 'fn_p_der_y': mul_fn_p_der_y,
                'fn_alpha': sum_fn_alpha}

    def dev_ref_index(self, body_merging_obj: Dict[str, Any]) -> Dict[str, Any]:
        """
        Remove this GRIN glass from a body merging object.

        The refractive indices are divided: n_result = n_existing / n_this
        The absorptions are subtracted: α_result = α_existing - α_this

        Args:
            body_merging_obj: The existing body merging object.

        Returns:
            A new body merging object with this glass removed.
        """
        if getattr(self.scene, 'symbolic_body_merging', False):
            return self._merged(sp.sympify(body_merging_obj['p']) / self._p_abs,
                                sp.sympify(body_merging_obj['alpha']) - self._alpha_abs)
        fn_p, fn_p_der_x, fn_p_der_y = self.fn_p, self.fn_p_der_x, self.fn_p_der_y
        new_fn_p = body_merging_obj['fn_p']
        new_fn_p_der_x = body_merging_obj['fn_p_der_x']
        new_fn_p_der_y = body_merging_obj['fn_p_der_y']

        def dev_fn_p(**kwargs):
            return new_fn_p(**kwargs) / fn_p(**kwargs)

        # Quotient rule: (g / f)' = g' / f - g f' / f²
        def dev_fn_p_der_x(**kwargs):
            f_val = fn_p(**kwargs)
            return new_fn_p_der_x(**kwargs) / f_val - new_fn_p(**kwargs) * fn_p_der_x(**kwargs) / (f_val ** 2)

        def dev_fn_p_der_y(**kwargs):
            f_val = fn_p(**kwargs)
            return new_fn_p_der_y(**kwargs) / f_val - new_fn_p(**kwargs) * fn_p_der_y(**kwargs) / (f_val ** 2)

        fn_alpha, new_fn_alpha = self.fn_alpha, body_merging_obj['fn_alpha']

        def diff_fn_alpha(**kwargs):
            return new_fn_alpha(**kwargs) - fn_alpha(**kwargs)

        return {'fn_p': dev_fn_p, 'fn_p_der_x': dev_fn_p_der_x, 'fn_p_der_y': dev_fn_p_der_y,
                'fn_alpha': diff_fn_alpha}

    def init_ref_index(self, ray) -> Dict[str, Any]:
        """
        Initialize a body merging object for a ray at position ray.p1.

        This finds all GRIN glasses that contain the point ray.p1 and combines them.

        Args:
            ray: The ray to initialize the body merging object for.

        Returns:
            A body merging object representing the combined refractive index at ray.p1.
        """
        obj_tmp = None
        p1 = _pt(ray.p1)
        for obj in self.scene.optical_objs:
            if isinstance(obj, BaseGrinGlass) and (obj.is_on_boundary(p1) or obj.is_inside_glass(p1)):
                if obj_tmp is None:
                    obj_tmp = {
                        'p': obj._p_abs,
                        'fn_p': obj.fn_p,
                        'fn_p_der_x': obj.fn_p_der_x,
                        'fn_p_der_y': obj.fn_p_der_y,
                        'alpha': obj._alpha_abs,
                        'fn_alpha': obj.fn_alpha
                    }
                else:
                    obj_tmp = obj.mult_ref_index(obj_tmp)

        if obj_tmp is None:
            # No GRIN glass found - identity (n=1, α=0)
            obj_tmp = {
                'p': sp.Integer(1),
                'fn_p': lambda **kwargs: 1.0,
                'fn_p_der_x': lambda **kwargs: 0.0,
                'fn_p_der_y': lambda **kwargs: 0.0,
                'alpha': sp.Integer(0),
                'fn_alpha': lambda **kwargs: 0.0
            }
        return obj_tmp

    def step(self, p1, p2, ray):
        """
        Compute the next point in the ray trajectory using Euler's method.

        This implements equation 11.1 from https://doi.org/10.1007/BFb0012092
        (sections 11.1 and 11.2): the tangent is the chord p1 -> p2's, the step
        `euler_step` from p2.

        Args:
            p1: The previous point on the ray path.
            p2: The current point on the ray path.
            ray: The ray object (its body_merging_obj holds the refractive index).

        Returns:
            The next point on the ray path.
        """
        length = geometry.distance(_pt(p1), _pt(p2))
        x, y = _xy(p2)
        x1, y1 = _xy(p1)
        x_der_s_prev = (x - x1) / length
        # Math.sign: 0 for a horizontal chord
        y_der_s_prev = _sign(y - y1) * math.sqrt(max(0.0, 1 - x_der_s_prev ** 2))

        n_fn, grad_fn = self._fns(ray)
        (x_new, y_new), _, _ = euler_step((x, y), (x_der_s_prev, y_der_s_prev), self.stepSize, n_fn, grad_fn)

        # Absorption
        alpha = ray.body_merging_obj['fn_alpha'](x=x, y=y, z=_wavelength(ray))
        absorption = math.exp(-alpha * self.stepSize)
        ray.brightness_s *= absorption
        ray.brightness_p *= absorption

        return geometry.point(x_new, y_new)

    # =====================================================================================
    # PYTHON-SPECIFIC: the stepper (``method``). Upstream steps by Euler from the incident point
    # along the chord just travelled; a glass here selects its stepper by name: 'euler', that step
    # (`euler_step`), or one registered from outside core ('rk4' by default,
    # optical_elements/grin_steppers.py). An RK4 ray carries its state (``ray.grin_state``): the
    # point it left, the exact point a step on (the segment's end, so the segment is the chord of
    # the curve), the tangents at both and the step's optical path. Its segments' medium_index is
    # that optical path over the chord, so the lineage's optical path is the integral's; its exit is
    # found on the curve, and it refracts along the curve's tangent there.
    # =====================================================================================

    #: Steppers by name: stepper(pos, tan, h, n_fn, grad_fn) -> (pos_new, tan_new, opl).
    steppers: Dict[str, Callable] = {'euler': euler_step}

    @classmethod
    def register_stepper(cls, name: str, fn: Callable) -> None:
        """Make ``fn`` (the stepper interface) selectable as ``method=name`` on every GRIN glass."""
        BaseGrinGlass.steppers[name] = fn

    @property
    def method(self) -> str:
        """The stepper: 'rk4' (the default) or 'euler' (upstream's), or another registered one."""
        return self.__dict__.get('_method', 'rk4')

    @method.setter
    def method(self, name: str) -> None:
        if name not in BaseGrinGlass.steppers:
            raise ValueError(f"no GRIN stepper {name!r}: the registered ones are "
                             f"{sorted(BaseGrinGlass.steppers)}")
        self.__dict__['_method'] = name

    def _fns(self, ray):
        """n(x, y) and ∇n(x, y) of the medium the ray is in (its body merging object)."""
        bmo = ray.body_merging_obj
        z = _wavelength(ray)
        fn_p, fn_x, fn_y = bmo['fn_p'], bmo['fn_p_der_x'], bmo['fn_p_der_y']
        return ((lambda X, Y: fn_p(x=X, y=Y, z=z)),
                (lambda X, Y: (fn_x(x=X, y=Y, z=z), fn_y(x=X, y=Y, z=z))))

    def _take(self, ray, pos, tan, h=None) -> Dict[str, Any]:
        """One step of the glass's stepper from ``pos`` along ``tan``: the ray's new state."""
        n_fn, grad_fn = self._fns(ray)
        new, t1, opl = BaseGrinGlass.steppers[self.method](pos, tan, self.stepSize if h is None else h,
                                                           n_fn, grad_fn)
        return {'origin': pos, 'next': (float(new[0]), float(new[1])), 't0': tan,
                't1': (float(t1[0]), float(t1[1])), 'opl': float(opl), 'exit': None}

    def _launch(self, ray, state) -> None:
        """Set the ray on the step ``state``: its segment is the chord, its index the mean along it."""
        ray.p1 = {'x': state['origin'][0], 'y': state['origin'][1]}
        ray.p2 = {'x': state['next'][0], 'y': state['next'][1]}
        ray.grin_state = state
        chord = math.dist(state['origin'], state['next'])
        if chord > 0:
            ray.medium_index = state['opl'] / chord

    def _absorb(self, ray, a, b, length, medium=None) -> None:
        """Absorption over a step from a to b of arc length ``length`` (Simpson's rule), in ``medium`` (the ray's)."""
        fn_alpha = (medium or ray.body_merging_obj)['fn_alpha']
        z = _wavelength(ray)
        mid = (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))
        alpha = (fn_alpha(x=a[0], y=a[1], z=z) + 4 * fn_alpha(x=mid[0], y=mid[1], z=z)
                 + fn_alpha(x=b[0], y=b[1], z=z)) / 6
        absorption = math.exp(-alpha * length)
        ray.brightness_s *= absorption
        ray.brightness_p *= absorption

    @staticmethod
    def _state_of(ray, p1, p2=None):
        """The ray's state if it is the step from p1 (to p2, or toward p2: the simulator lengthens the
        ray for its intersection tests), else None."""
        state = getattr(ray, 'grin_state', None)
        if state is None or state['origin'] != _xy(p1):
            return None
        if p2 is not None and state['next'] != _xy(p2):
            (ax, ay), (bx, by) = state['origin'], state['next']
            cx, cy = _xy(p2)
            u, v = (bx - ax, by - ay), (cx - ax, cy - ay)
            norms = math.hypot(*u) * math.hypot(*v)
            if not (norms > 0 and u[0] * v[0] + u[1] * v[1] > 0 and abs(u[0] * v[1] - u[1] * v[0]) <= 1e-9 * norms):
                return None
        return state

    def _grin_intersects(self, ray):
        """The step's end for a ray from inside or on the boundary, or None (the shape's intersection then).

        'euler' and a ray with no state: upstream's straight step of stepSize along the ray. Else the
        state's next point, or where the curve leaves the glass.
        """
        p1 = _pt(ray.p1)
        if not (self.is_inside_glass(p1) or self.is_on_boundary(p1)):
            return None
        state = None if self.method == 'euler' else self._state_of(ray, ray.p1, ray.p2)
        if state is None:
            p2 = _pt(ray.p2)
            length = geometry.distance(p1, p2)
            x = p1.x + (self.stepSize / length) * (p2.x - p1.x)
            y = p1.y + (self.stepSize / length) * (p2.y - p1.y)
            intersection_point = geometry.point(x, y)
            return intersection_point if self.is_inside_glass(intersection_point) else None
        nxt = geometry.point(*state['next'])
        if self.is_inside_glass(nxt):
            return nxt
        found = self._exit_on_curve(ray, state)
        if found is None:
            return None
        state['exit'] = found
        return geometry.point(*found['next'])

    def _exit_on_curve(self, ray, state):
        """The step that ends on the boundary (regula falsi, Illinois, on its length), or None."""
        h_full = self.stepSize
        g_full = self._side(geometry.point(*state['next']))
        if g_full <= 0.0:
            return dict(state, h=h_full)
        lo, g_lo = h_full, g_full
        while lo > 1e-9 * h_full:
            lo *= 0.5
            trial = self._take(ray, state['origin'], state['t0'], lo)
            g_lo = self._side(geometry.point(*trial['next']))
            if g_lo < 0.0:
                break
        if not g_lo < 0.0:
            return None
        hi, g_hi = h_full, g_full
        side = 0
        best = None
        for _ in range(100):
            h = (lo * g_hi - hi * g_lo) / (g_hi - g_lo)
            trial = self._take(ray, state['origin'], state['t0'], h)
            g = self._side(geometry.point(*trial['next']))
            best = dict(trial, h=h)
            if abs(g) < 1e-13 * max(1.0, h_full) or hi - lo < 1e-15 * h_full:
                break
            if g < 0.0:
                lo, g_lo = h, g
                if side == -1:
                    g_hi *= 0.5
                side = -1
            else:
                hi, g_hi = h, g
                if side == 1:
                    g_lo *= 0.5
                side = 1
        return best

    def _grin_step(self, ray, incident_point) -> None:
        """A step inside the glass (upstream's else branch): the ray moves on from ``incident_point``."""
        if getattr(ray, 'body_merging_obj', None) is None:
            ray.body_merging_obj = self.init_ref_index(ray)  # Initialize the body merging object of the ray
        ray.interaction_type = 'grin'
        if self.method == 'euler':
            next_point = self.step(ray.p1, incident_point, ray)
            x, y = _xy(incident_point)
            ray.medium_index = ray.body_merging_obj['fn_p'](x=x, y=y, z=_wavelength(ray))
            ray.p1 = incident_point
            ray.p2 = next_point
            return
        here = _xy(incident_point)
        state = self._state_of(ray, ray.p1, incident_point)
        if state is not None:
            self._absorb(ray, state['origin'], here, self.stepSize)
            tan = state['t1']
        else:
            start = _xy(ray.p1)
            length = math.dist(start, here)
            self._absorb(ray, start, here, length)
            tan = ((here[0] - start[0]) / length, (here[1] - start[1]) / length)
        self._launch(ray, self._take(ray, here, tan))

    def _grin_exit_state(self, ray, incident_point):
        """The RK4 exit the ray arrives at (its state's), or None."""
        if self.method == 'euler':
            return None
        state = self._state_of(ray, ray.p1)
        if state is None or state.get('exit') is None or state['exit']['next'] != _xy(incident_point):
            return None
        return state['exit']

    def _grin_arrive(self, ray, exit_state, incident_point, medium) -> None:
        """An RK4 ray at the boundary it left the glass by: its last segment's index and absorption (in
        ``medium``, the one it leaves), and the curve's tangent as its direction (for refract)."""
        here = _xy(incident_point)
        chord = math.dist(exit_state['origin'], here)
        if chord > 0:
            ray.incident_medium_index = exit_state['opl'] / chord
        self._absorb(ray, exit_state['origin'], here, exit_state['h'], medium)
        tx, ty = exit_state['t1']
        ray.p1 = geometry.point(here[0] - tx, here[1] - ty)
        ray.p2 = geometry.point(*here)

    def _grin_start(self, result, ray, incident_type, saved_body_merging_obj):
        """RK4 rays going into the glass from its boundary take their first step from there."""
        if self.method == 'euler' or incident_type not in (1, -1):
            return result
        if result is None:
            rays = [ray] if incident_type == 1 else []                       # TIR, inside
        else:
            kind = 'refract' if incident_type == -1 else 'reflect'
            rays = [r for r in result.get('newRays', []) if getattr(r, 'interaction_type', None) == kind]
        for r in rays:
            if incident_type == 1 and saved_body_merging_obj is None:
                r.body_merging_obj = None
            if getattr(r, 'body_merging_obj', None) is None:
                r.body_merging_obj = self.init_ref_index(r)
            start, toward = _xy(r.p1), _xy(r.p2)
            length = math.dist(start, toward)
            tan = ((toward[0] - start[0]) / length, (toward[1] - start[1]) / length)
            self._launch(r, self._take(r, start, tan))
        return result

    def _side(self, point) -> float:
        """PYTHON-SPECIFIC: negative inside the glass, positive outside, zero on the boundary."""
        raise NotImplementedError("Subclasses must implement _side()")

    # Abstract methods (to be implemented in subclasses)

    def is_outside_glass(self, point):
        """
        Check if a point is outside the glass.

        Args:
            point: The point to check.

        Returns:
            True if the point is outside the glass, False otherwise.
        """
        raise NotImplementedError("Subclasses must implement is_outside_glass()")

    def is_inside_glass(self, point):
        """
        Check if a point is inside the glass.

        Args:
            point: The point to check.

        Returns:
            True if the point is inside the glass, False otherwise.
        """
        raise NotImplementedError("Subclasses must implement is_inside_glass()")

    def is_on_boundary(self, point):
        """
        Check if a point is on the boundary of the glass.

        Args:
            point: The point to check.

        Returns:
            True if the point is on the boundary, False otherwise.
        """
        raise NotImplementedError("Subclasses must implement is_on_boundary()")
