"""
Python-specific module: CentredCircle (what a round lamp and a round detector share)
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
PYTHON-SPECIFIC MODULE: CentredCircle
===============================================================================
A circle saved as its `center` and `radius`. The JavaScript simulator gives a
circle by two points, `p1` its centre and `p2` a point on it; both are read
from these, so what reads a circle's points reads this one's.
===============================================================================
"""

import math
from typing import Any, Dict, Optional

from ..core.scene_objs.circle_obj_mixin import CircleObjMixin


class CentredCircle(CircleObjMixin):
    """A scene object's circle, given by ``center`` ({"x", "y"}) and ``radius``. A mixin, named before the object's
    own class; that class saves the two.

    Raises:
        ValueError: A radius below 0.
    """

    def __init__(self, scene: Any, json_obj: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(scene, json_obj)
        if self.radius < 0:
            raise ValueError(f"a {self.type}'s radius must be positive, got {self.radius!r}")

    @property
    def p1(self) -> Optional[Dict[str, float]]:
        """The centre."""
        return self.center

    @p1.setter
    def p1(self, point: Any) -> None:
        self.center = {'x': float(point['x']), 'y': float(point['y'])}

    @property
    def p2(self) -> Optional[Dict[str, float]]:
        """Its rightmost point, where positions along it start. Set, it is a point the circle goes through."""
        return None if self.center is None else {'x': self.center['x'] + self.radius, 'y': self.center['y']}

    @p2.setter
    def p2(self, point: Any) -> None:
        self.radius = math.hypot(point['x'] - self.center['x'], point['y'] - self.center['y'])

    @property
    def length(self) -> float:
        """Its circumference."""
        return 2.0 * math.pi * self.radius


__all__ = ["CentredCircle"]
