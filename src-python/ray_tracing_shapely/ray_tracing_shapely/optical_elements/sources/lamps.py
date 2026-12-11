"""
Python-specific module: FlatLamp and RoundLamp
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
PYTHON-SPECIFIC MODULE: FlatLamp, RoundLamp
===============================================================================
Two lamps: surfaces that shine as a plain, diffuse (Lambertian) one does, the
same brightness from wherever they are seen. Their light leaves at every angle
to the surface, up to half of `emisAngle` (180 by default: all of them), dimmer
by the cosine.

- **`FlatLamp`**: a line that shines on one side, as a `Beam` with that spread
  and `lambert` on. It sends the very same rays.
- **`RoundLamp`**: a circle that shines outward all round, as a tube seen end
  on. It is that flat lamp, as long as its circumference, rolled up.

`brightness` is per length of surface, as a `Beam`'s: a lamp twice as big gives
twice the light. Neither is solid: light that comes back to it goes through.

**In milliwatts.** `power` is a lamp's radiant flux, in mW. It is not how much
light the rays carry (they keep their own unit) but what that light is worth:
a detector reads `power` times its share. Where several lamps have one, their
rays are dimmed so that each makes its part of the whole; then `brightness`
does not matter. `lamps_power` is a scene's whole, if each of its lights says.
===============================================================================
"""

import math
from typing import Any, Dict, List, Optional

from ...core import geometry
from ...core.scene_objs.light_source.beam import Beam
from ..centred_circle import CentredCircle

#: Some of what a lamp's rays carry, a length and brightness of 1: a common measure, below it so that none is brightened.
_LIGHT = 0.5
_SAVED = {**{k: v for k, v in Beam.serializable_defaults.items() if k != 'lambert'}, 'emisAngle': 180.0, 'power': None}


class FlatLamp(Beam):
    """A flat lamp: a line that shines to the right of the way from ``p1`` to ``p2``.

    Args:
        scene: The scene it belongs to.
        json_obj: Its `serialize()` dict: `Beam`'s keys, but for ``lambert``, which is always on, and ``power``, mW.

    Raises:
        ValueError: ``emisAngle`` is not from 0 to 180, or a ``power`` not above 0.
    """

    type = 'FlatLamp'
    lambert = True
    legacy_keys: Dict[str, str] = {}
    serializable_defaults = dict(_SAVED)

    def __init__(self, scene: Any, json_obj: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(scene, json_obj)
        if not 0.0 <= self.emisAngle <= 180.0:
            raise ValueError(f"a {self.type}'s emisAngle must be from 0 to 180 degrees, got {self.emisAngle!r}")
        if self.power is not None and not (math.isfinite(self.power) and self.power > 0.0):
            raise ValueError(f"a {self.type}'s power must be above 0 mW, got {self.power!r}")

    @classmethod
    def property_schema(cls, obj_data: Any = None, scene: Any = None) -> List[Dict[str, Any]]:
        """`Beam`'s, without ``lambert``, and its power."""
        from ...core.scene_objs.base_scene_obj import schema_entry as e  # noqa: PLC0415
        return [*(x for x in super().property_schema(obj_data, scene) if x['key'] != 'lambert'),
                e('power', 'number', 'Power', unit='mW', python_only=True)]

    @property
    def size(self) -> float:
        """How long the surface that shines is."""
        return self.length if hasattr(self, 'radius') else math.hypot(self.p2['x'] - self.p1['x'], self.p2['y'] - self.p1['y'])

    def on_simulation_start(self) -> Dict[str, Any]:
        """Its rays: a Lambertian `Beam`'s."""
        return self._share_of_the_power(super().on_simulation_start())

    def _share_of_the_power(self, out: Dict[str, Any]) -> Dict[str, Any]:
        """Its rays, dimmed so that it and the scene's other lamps give light as their powers are."""
        lamps = [o for o in self.scene.objs if isinstance(o, FlatLamp) and o.power is not None and o.size * o.brightness > 0.0]
        made = sum(r.brightness_s + r.brightness_p for r in out['newRays'])
        if self.power is None or len(lamps) < 2 or not made > 0.0:
            return out                                       # one lamp's light is all of it, whatever it is
        unit = _LIGHT * min(o.size * o.brightness / o.power for o in lamps)
        for r in out['newRays']:
            r.brightness_s, r.brightness_p = (v * unit * self.power / made for v in (r.brightness_s, r.brightness_p))
        return out


class RoundLamp(CentredCircle, FlatLamp):
    """A round lamp, as a tube seen end on: a circle that shines outward.

    Args:
        scene: The scene it belongs to.
        json_obj: Its `serialize()` dict: ``center`` ({"x", "y"}), ``radius``, and `FlatLamp`'s keys but its ends.

    Raises:
        ValueError: A radius below 0, or ``emisAngle`` not from 0 to 180.
    """

    type = 'RoundLamp'
    serializable_defaults = {'center': None, 'radius': 1.0,
                             **{k: v for k, v in _SAVED.items() if k not in ('p1', 'p2')}}

    @classmethod
    def property_schema(cls, obj_data: Any = None, scene: Any = None) -> List[Dict[str, Any]]:
        """Its circle, then `FlatLamp`'s without the ends."""
        from ...core.scene_objs.base_scene_obj import schema_entry as e  # noqa: PLC0415
        return [e('center', 'point', 'Center', python_only=True), e('radius', 'number', 'Radius', python_only=True),
                *(x for x in FlatLamp.property_schema(obj_data, scene) if x['key'] not in ('p1', 'p2'))]

    def scale(self, scale_factor: float, center: Any = None) -> bool:
        """Scale it, its light in all the same, as a `Beam`'s."""
        CentredCircle.scale(self, scale_factor, center)
        self.radius *= abs(scale_factor)
        self.brightness /= abs(scale_factor)
        return True

    def on_simulation_start(self) -> Dict[str, Any]:
        """Its rays: a flat lamp's, as long as its circumference, each carried to its place round the circle.

        Raises:
            ValueError: ``emisAngle`` is negative (as a `Beam`'s).
        """
        if not self.radius > 0.0:
            self.warning = 'A round lamp with no radius emits no ray'
            return {'newRays': [], 'brightnessScale': 1.0}
        flat = FlatLamp(self.scene, {'p1': {'x': 0.0, 'y': 0.0}, 'p2': {'x': self.length, 'y': 0.0},
                                     'brightness': self.brightness, 'wavelength': self.wavelength,
                                     'emisAngle': self.emisAngle, 'random': self.random})
        flat.random_numbers = self.random_numbers
        out = flat.on_simulation_start()
        self.warning, self.random_numbers = flat.warning, flat.random_numbers
        for ray in out['newRays']:
            at, along, outward = ray.p1.x / self.radius, ray.p2.x - ray.p1.x, ray.p1.y - ray.p2.y
            ux, uy = math.cos(at), math.sin(at)                 # out from the centre; the way round is (-uy, ux)
            x, y = self.center['x'] + self.radius * ux, self.center['y'] + self.radius * uy
            ray.p1 = geometry.point(x, y)
            ray.source_uuid, ray.source_label = self.uuid, self.name
            ray.p2 = geometry.point(x + outward * ux - along * uy, y + outward * uy + along * ux)
        return self._share_of_the_power(out)


def lamps_power(scene: Any) -> Optional[float]:
    """What a scene's light is worth in all, mW: its lamps' powers, or None if any of its lights has none."""
    from ..generators import _is_light  # noqa: PLC0415
    powers = [getattr(o, 'power', None) for o in scene.objs if _is_light(o) and not hasattr(o, 'get_hit_records')]
    return None if None in powers or not powers else float(sum(powers))


__all__ = ["FlatLamp", "RoundLamp", "lamps_power"]
