"""
Python-specific module: Photodetector -- a detector that reads the power it absorbs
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
PYTHON-SPECIFIC MODULE: Photodetector
===============================================================================
`Detector` is a flux probe: a line anywhere in a design whose `power` is the
light crossing it with the crossing's sign, so it tells how much light goes
one way and how much the other (C-DET-01). A sensor reads something else: the
light it absorbs on its front face, which is never negative, whichever way the
line is drawn.

`Photodetector` is that sensor, built on `Detector`. It is always one-sided:
`absorbingSide` says which face is its front (+1, the default, or -1) and
`twoSided` is false by default and refused if true. Every counted crossing adds its brightness to `power`
and to the bins with a plus sign. The hit records, the normal and shear forces
and the ray's passage are `Detector`'s: the ray goes on (C-CORE-02), unless
`absorbs` is true. Then the line is solid: light that meets its front is counted
and ends there, and light that meets its back ends there uncounted, as at a
`Blocker` laid behind the sensor.
===============================================================================
"""

import math
from typing import Any, Dict, Optional

from ...core.scene_objs.other.detector import Detector


class Photodetector(Detector):
    """A one-sided detector whose `power` is the light absorbed on its front face.

    Args:
        scene: The scene it belongs to.
        json_obj: Its `serialize()` dict, as `Detector`'s; ``twoSided`` must be false.

    Raises:
        ValueError: ``twoSided`` is true, or ``absorbingSide`` is not +1 or -1.
    """

    type = 'Photodetector'
    serializable_defaults = {**Detector.serializable_defaults, 'twoSided': False, 'absorbs': False}

    @classmethod
    def property_schema(cls, obj_data=None, scene=None):
        """Detector's, without two-sided: a Photodetector is one-sided always."""
        from ...core.scene_objs.base_scene_obj import schema_entry as e  # noqa: PLC0415
        return [*(x for x in super().property_schema(obj_data, scene) if x['key'] != 'twoSided'),
                e('absorbs', 'boolean', 'Absorbs', python_only=True,
                  info='Solid: the light that meets it ends there, counted if on its front.')]

    def __init__(self, scene: Any, json_obj: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(scene, json_obj)
        if self.twoSided:
            raise ValueError("a Photodetector absorbs on one face: twoSided is not allowed (use Detector "
                             "for signed net flux)")
        if self.absorbingSide not in (1, -1):
            raise ValueError(f"absorbingSide is +1 or -1, got {self.absorbingSide!r}")

    def check_ray_intersects(self, ray: Any) -> Optional[Any]:
        """As `Detector`'s; one that absorbs is met from its back too, where it stops the light."""
        return self.check_ray_intersects_shape(ray) if self.absorbs else super().check_ray_intersects(ray)

    def on_ray_incident(self, ray: Any, ray_index: int, incident_point: Any, surface_merging_objs: Any = None,
                        verbose: int = 0) -> Optional[Dict[str, Any]]:
        """As `Detector`'s (a ray on the back is not counted); one that absorbs ends the ray."""
        dx, dy = ray.p2['x'] - ray.p1['x'], ray.p2['y'] - ray.p1['y']
        super().on_ray_incident(ray, ray_index, incident_point, surface_merging_objs or [], verbose)
        if not self.absorbs:
            return None
        if getattr(ray, 'record_surface_hits', False):     # as Blocker: the path ends here, not nowhere
            tx, ty = self._tangent(incident_point)
            size, length = math.hypot(tx, ty), math.hypot(dx, dy)
            if size > 0 and length > 0:
                ray.hit_surface_uuid = self._uuid
                ray.hit_point = {'x': incident_point['x'], 'y': incident_point['y']}
                ray.hit_normal = {'x': -ty / size, 'y': tx / size}
                cos = abs(dy * tx - dx * ty) / (size * length)
                ray.incident_angle = math.acos(max(-1.0, min(1.0, cos)))
        return {'isAbsorbed': True}

    def _counted(self, sign: int) -> int:
        """Every absorbed crossing counts as absorbed power, whichever way the line is drawn."""
        return 1
