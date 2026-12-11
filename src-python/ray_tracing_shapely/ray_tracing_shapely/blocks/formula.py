"""
Python-specific module: block formulas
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
A formula an input is given as, checked before it is used
===============================================================================
The glasses whose index changes from place to place (`GrinGlass`,
`CircleGrinGlass`) take it as a formula in x and y, in mm from their `origin`:
``1.5 - 0.001 y^2``. LaTeX is read too, as the JavaScript simulator writes it.

Given one it cannot read, such a glass absorbs all its light and says nothing;
a misspelt function is read as a product of letters. So a block checks:

- **`check_formula`**: that it is made of numbers, x, y, the wavelength and
  known functions. Nothing else reaches the parser, which runs what it reads.
- **`check_glass`**: that it has a value, and the index a slope, over the glass.
===============================================================================
"""

from __future__ import annotations

import math
import re
import warnings
from typing import Any, Iterator, List, Tuple

from .types import BlockTypeError, BlockWarning

#: The functions an index's formula may use: those whose slope is known.
FUNCTIONS = ("sqrt", "exp", "log", "ln", "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh", "sech")
#: LaTeX's commands that are read, but for the functions'.
_LATEX = ("cdot", "times", "pi", "frac", "left", "right", "lambda", "mathrm", "arcsin", "arccos", "arctan")
#: How many points each way a formula is tried at.
_TRIED = 15


def check_formula(who: str, name: str, text: str) -> str:
    """The formula as the glass reads it.

    Args:
        who: The block, and ``name`` its input, for the message.
        text: The formula, plain or in LaTeX.

    Raises:
        BlockTypeError: An empty formula, a name or a sign that is not known.
    """
    asking = f"{who}: {name}"
    if not text.strip():
        raise BlockTypeError(f"{asking} is empty: give a formula in x and y, e.g. 1.5 - 0.001 y^2")
    odd = re.search(r"[^0-9A-Za-z+\-*/^().\s\\{}\[\]]", text)
    if odd:
        raise BlockTypeError(f"{asking}: {odd.group()!r} cannot be in a formula: it is numbers, x, y, + - * / ^ ( ) and functions, "
                             "e.g. 1.5 - 0.001 y^2")
    for latex, word in re.findall(r"(\\?)([A-Za-z]+)", text):
        if word in FUNCTIONS or (latex and word in _LATEX) or word in ("pi", "e", "lambda", "E") or set(word) <= {"x", "y"}:
            continue
        if word.startswith("arc") and word[2:] and "a" + word[3:] in FUNCTIONS:
            raise BlockTypeError(f"{asking}: write a{word[3:]}, not {word}")
        raise BlockTypeError(f"{asking}: {word!r} is not known: a formula has x and y, lambda (the wavelength, nm), pi, e and "
                             f"{', '.join(FUNCTIONS)}")
    return re.sub(r"(?<!\\)\blambda\b", r"\\lambda", text)


def _points(obj: Any) -> Iterator[Tuple[float, float]]:
    """Places all over a glass, its edge included."""
    from shapely.geometry import Point, Polygon  # noqa: PLC0415
    if getattr(obj, "path", None):
        corners = [(p["x"], p["y"]) for p in obj.path]
        shape = Polygon(corners)
        yield from corners
    else:
        (cx, cy), (px, py) = ((p["x"], p["y"]) if isinstance(p, dict) else (p.x, p.y) for p in (obj.p1, obj.p2))
        radius = math.hypot(px - cx, py - cy)
        shape = Point(cx, cy).buffer(radius)
        yield from ((cx + radius * math.cos(a), cy + radius * math.sin(a)) for a in (k * math.pi / 12 for k in range(24)))
    x0, y0, x1, y1 = shape.bounds
    for i in range(_TRIED):
        for j in range(_TRIED):
            x, y = x0 + (x1 - x0) * i / (_TRIED - 1), y0 + (y1 - y0) * j / (_TRIED - 1)
            if shape.covers(Point(x, y)):
                yield x, y


def check_glass(who: str, obj: Any) -> None:
    """Check a glass's formulas over the glass.

    Raises:
        BlockTypeError: One that cannot be read; an index with no value or no slope, or not above 0, somewhere in the
            glass; an absorption with none, or below 0; a step that is not above 0.
    """
    if obj.fn_p is None:
        raise BlockTypeError(f"{who}: its formulas cannot be read: {obj.error}")
    if not obj.stepSize > 0.0:
        raise BlockTypeError(f"{who}: stepSize must be above 0, got {obj.stepSize:g} mm")
    z, low = 540.0, math.inf
    origin = obj.origin if isinstance(obj.origin, dict) else {"x": obj.origin.x, "y": obj.origin.y}
    for x, y in _points(obj):
        at = f"at x = {x - origin['x']:.4g}, y = {y - origin['y']:.4g} (in the glass, from its origin)"
        values: List[float] = []
        for fn, what in ((obj.fn_p, "refIndexFn has no value"), (obj.fn_p_der_x, "refIndexFn has no slope"),
                         (obj.fn_p_der_y, "refIndexFn has no slope"), (obj.fn_alpha, "absorptionFn has no value")):
            try:
                values.append(float(fn(x=x, y=y, z=z)))
            except (ArithmeticError, TypeError, ValueError):
                values.append(math.nan)
            if not math.isfinite(values[-1]):
                raise BlockTypeError(f"{who}: {what} {at}")
        if not values[0] > 0.0:
            raise BlockTypeError(f"{who}: refIndexFn is {values[0]:.4g} {at}: an index is above 0")
        if values[3] < 0.0:
            raise BlockTypeError(f"{who}: absorptionFn is {values[3]:.4g} {at}: it is 0 or more")
        low = min(low, values[0])
    if low < 1.0 - 1e-9:
        warnings.warn(f"{who}: refIndexFn goes down to {low:.4g}; no glass in air has an index below 1", BlockWarning, stacklevel=2)


__all__ = ["FUNCTIONS", "check_formula", "check_glass"]
