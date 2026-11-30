"""
Python-specific module: flow-line mirror pairs -- what the Winston-Welford designs have in common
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
PYTHON-SPECIFIC MODULE: flow-line mirror pairs
===============================================================================
A Winston-Welford design is two mirrors placed along two flow lines of a
light field: the light between them is guided, its etendue kept (Chaves,
Introduction to Nonimaging Optics, Sec. 4.10). The element is the pair: it
is built from its requirements (`KC2`), puts its two mirrors into a scene as
its parts (``mirrors``, listed by ``objects()``), and is itself no optical
surface: it holds the design, the mirrors do the reflecting. Its
``serialize()`` is its arguments, so a scene file rebuilds it from them.

``design_field()`` describes, as plain data, the Lambertian source whose flow
lines the mirrors lie on: ``{"segments": [[end, end], ...], "n": n}``, an end
a point or ``{"toward": [dx, dy]}`` at infinity. It is the field a mirror is
compared against (its disturbance), built by `analysis.vector_flux`'s
``LambertianSegments.from_dict``.
===============================================================================
"""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ...core.scene_objs.base_scene_obj import BaseSceneObj

XY = Tuple[float, float]


def _plain(value: Any) -> Any:
    """A JSON value: tuples as lists, numbers as floats where they were."""
    return json.loads(json.dumps(value))


def position_of(position: Sequence[float]) -> XY:
    """A position argument as a finite point, or ValueError."""
    try:
        x, y = float(position[0]), float(position[1])
    except (TypeError, IndexError, ValueError) as exc:
        raise ValueError(f"position is a point (x, y), got {position!r}") from exc
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError(f"position must be finite, got {position!r}")
    return x, y


def positive(value: Any, what: str) -> float:
    """A finite positive number, or ValueError naming it."""
    v = float(value)
    if not (math.isfinite(v) and v > 0.0):
        raise ValueError(f"{what} must be a positive number, got {value!r}")
    return v


class FlowLineMirrors(BaseSceneObj):
    """Two mirrors along two flow lines: the parts ``mirrors`` = [left, right]."""

    is_optical = False
    merges_with_glass = False
    serializable_defaults: Dict[str, Any] = {}
    #: The constructor's arguments that are positions: what moving the whole element shifts.
    placement_points = ('position',)

    mirrors: List[Any]

    @property
    def name(self) -> Optional[str]:
        return self._name

    @name.setter
    def name(self, value: Optional[str]) -> None:
        """The element's name; its mirrors are named after it, ``<name>_left`` and ``<name>_right``
        (as a scene file opens them), so two pairs in one scene never share a name (`C-LABEL-01`)."""
        self._name = value
        for mirror, side in zip(getattr(self, "mirrors", ()), ("left", "right")):
            mirror.name = f"{value}_{side}" if value else side

    def objects(self) -> List[Any]:
        """The element and its two mirrors: everything it puts into a scene."""
        return [self] + list(self.mirrors)

    def serialize(self) -> Dict[str, Any]:
        args = dict(self._construction_args or {})
        args.pop("name", None)
        return {"type": self.type, **_plain(args)}

    def design_field(self) -> Optional[Dict[str, Any]]:
        """The Lambertian source whose flow lines the mirrors are on, as plain data, or None."""
        return None

    def symmetry(self) -> Any:
        """The mirror symmetry the design makes (`optical_elements.symmetry`, `C-SYM-01`): the right
        mirror is the left one's image about ``axis``, the vertical through ``position`` (the receiver's
        centre), and the element is symmetric as a whole. A CPC, a trumpet and a CEC are built so.

        Raises:
            SymmetryError: The element has no name.
        """
        from ..symmetry import axis_line, mirrored_pair  # noqa: PLC0415
        left, right = self.mirrors
        return mirrored_pair(self, left, right, axis_line(tuple(self.position), (0.0, 1.0)))


__all__ = ["FlowLineMirrors", "position_of", "positive"]
