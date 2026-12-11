"""
Python-specific module: RoundDetector -- a tube or wire that absorbs the light it reads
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
PYTHON-SPECIFIC MODULE: RoundDetector
===============================================================================
A `Photodetector` bent into a circle: a solar collector's tube, a round
absorber. It is solid: the light that meets its front is counted and ends
there. Its front is the outside (`absorbingSide` +1, the default) or the inside
(-1: a round wall that reads the light of what stands in it); light on the other
face ends there too, uncounted.

`position` along it, its bins and its profile run counter-clockwise round it
from its rightmost point, so its `length` is its circumference. It is saved as
its `center` and `radius`; `p1` and `p2`, the centre and that rightmost point,
are read from them (the JavaScript simulator's way to give a circle).
===============================================================================
"""

import math
from typing import Any, Tuple

from ..centred_circle import CentredCircle
from .photodetector import Photodetector


class RoundDetector(CentredCircle, Photodetector):
    """A circle that counts and absorbs the light that meets it.

    Args:
        scene: The scene it belongs to.
        json_obj: Its `serialize()` dict: ``center`` ({"x", "y"}), ``radius``, and `Detector`'s
            ``irradMap``, ``binSize`` and ``absorbingSide``.

    Raises:
        ValueError: A radius below 0, or ``absorbingSide`` is not +1 or -1.
    """

    type = 'RoundDetector'
    absorbs = True
    serializable_defaults = {
        'center': None,
        'radius': 1.0,
        **{k: v for k, v in Photodetector.serializable_defaults.items() if k not in ('p1', 'p2', 'absorbs')},
    }

    @classmethod
    def property_schema(cls, obj_data=None, scene=None):
        """Its circle, then `Photodetector`'s without the ends."""
        from ...core.scene_objs.base_scene_obj import schema_entry as e  # noqa: PLC0415
        out = [e('center', 'point', 'Center', python_only=True), e('radius', 'number', 'Radius', python_only=True)]
        for x in Photodetector.property_schema(obj_data, scene):
            if x['key'] not in ('p1', 'p2', 'absorbs'):
                out.append({**x, 'options': {1: 'The outside (+1)', -1: 'The inside (−1)'},
                            'info': 'Which face counts the light it stops.'} if x['key'] == 'absorbingSide' else x)
        return out

    def scale(self, scale: float, center: Any = None) -> bool:
        """Scale it; False, as `Detector`'s: whether its bins should be scaled is not settled."""
        super().scale(scale, center)
        self.radius *= abs(scale)
        return False

    def _tangent(self, point: Any) -> Tuple[float, float]:
        """Clockwise, so light that comes in from the outside is positive."""
        return point['y'] - self.center['y'], self.center['x'] - point['x']

    def _position(self, point: Any) -> float:
        turn = math.atan2(point['y'] - self.center['y'], point['x'] - self.center['x']) % (2.0 * math.pi)
        return self.radius * turn


__all__ = ["RoundDetector"]
