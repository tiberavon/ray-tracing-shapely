"""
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
PYTHON-SPECIFIC MODULE: Ground Glass Diffuser
===============================================================================
This module is a Python-specific addition and does NOT exist in the original
JavaScript Ray Optics Simulation codebase. It provides a ground glass (diffuser)
optical element that scatters incident light according to configurable patterns.

Features:
- Configurable number of scatter rays
- Multiple scatter modes: deterministic (uniform), pseudorandom (hash-based)
- Adjustable scatter angle range
- Energy conservation with optional reflection
- Two-sided operation support
===============================================================================
"""

import math
import hashlib
from typing import Dict, Any, Optional, List

from ..core import geometry
from ..core.scene_objs.base_scene_obj import BaseSceneObj, SimulationReturn
from ..core.scene_objs.line_obj_mixin import LineObjMixin


class GroundGlass(LineObjMixin, BaseSceneObj):
    """
    Ground glass diffuser that scatters incident light.

    A ground glass surface scatters incoming light into multiple directions
    within a configurable angular range. This simulates the behavior of
    frosted glass or other diffusing optical elements.

    Attributes:
        p1 (dict): First endpoint of the diffuser line {'x': float, 'y': float}
        p2 (dict): Second endpoint of the diffuser line {'x': float, 'y': float}
        scatter_rays (int): Number of scattered rays to generate (default: 5)
        scatter_angle (float): Half-angle of scatter cone in degrees (default: 30)
        scatter_mode (str): 'deterministic' for uniform distribution,
                           'pseudorandom' for hash-based pseudo-random scatter
        reflection_fraction (float): Fraction of energy reflected (0.0 to 1.0, default: 0.0)
        two_sided (bool): Whether the surface scatters from both sides (default: True)

    Example:
        >>> from ray_tracing_shapely.core import Scene
        >>> scene = Scene()
        >>> diffuser = scene.add_object('GroundGlass', {
        ...     'p1': {'x': 100, 'y': 0},
        ...     'p2': {'x': 100, 'y': 100},
        ...     'scatter_rays': 7,
        ...     'scatter_angle': 45
        ... })
    """

    type = 'GroundGlass'
    serializable_defaults = {
        'p1': {'x': 0, 'y': 0},
        'p2': {'x': 100, 'y': 0},
        'scatter_rays': 5,
        'scatter_angle': 30.0,
        'scatter_mode': 'deterministic',
        'reflection_fraction': 0.0,
        'two_sided': True,
    }
    is_optical = True

    @classmethod
    def property_schema(cls, obj_data=None, scene=None):
        """The endpoints, then the diffuser's own properties (all Python-only)."""
        from ray_tracing_shapely.core.scene_objs.base_scene_obj import schema_entry as e
        return [*super().property_schema(obj_data, scene),
                e('scatter_rays', 'number', 'Scattered rays', python_only=True),
                e('scatter_angle', 'number', 'Scatter half-angle', unit='°', python_only=True),
                e('scatter_mode', 'dropdown', 'Scatter mode', python_only=True,
                  options={'deterministic': 'Deterministic (uniform)', 'pseudorandom': 'Pseudorandom'}),
                e('reflection_fraction', 'number', 'Reflected fraction', python_only=True),
                e('two_sided', 'boolean', 'Two-sided', python_only=True)]

    def __init__(self, scene, json_obj: Optional[Dict[str, Any]] = None):
        """
        Initialize the ground glass diffuser.

        Args:
            scene: The scene the object belongs to.
            json_obj: The JSON object to be deserialized, if any.

        Raises:
            ValueError: a reflected fraction that is not from 0 to 1.
        """
        super().__init__(scene, json_obj)
        if not 0.0 <= self.reflection_fraction <= 1.0:
            raise ValueError(f"reflection_fraction is a share of the light, from 0 to 1, got {self.reflection_fraction}")

    def check_ray_intersects(self, ray) -> Optional[Any]:
        """
        Check if a ray intersects this diffuser surface.

        Args:
            ray: The ray to check for intersection.

        Returns:
            Intersection point if hit, None otherwise.
        """
        return self.check_ray_intersects_shape(ray)

    def on_ray_incident(
        self,
        ray,
        ray_index: int,
        incident_point,
        surface_merging_objs: Optional[List] = None,
        verbose: int = 0
    ) -> SimulationReturn:
        """
        Scatter the ray that meets the glass.

        The light not sent back is shared evenly between ``scatter_rays`` rays, spread about the ray's own
        direction; the light sent back leaves as one ray, at the mirror's angle.

        Args:
            ray: The ray that meets the glass.
            ray_index: Index of the ray in the simulation.
            incident_point: Where it meets it.
            surface_merging_objs: Glass objects merged at this surface (unused).
            verbose: Unused.

        Returns:
            The rays that leave, and the brightness of those too weak to follow.
        """
        if hasattr(incident_point, 'x'):
            x, y = incident_point.x, incident_point.y
        else:
            x, y = incident_point['x'], incident_point['y']

        line_x, line_y = self.p2['x'] - self.p1['x'], self.p2['y'] - self.p1['y']
        ray_x, ray_y = ray.p2['x'] - ray.p1['x'], ray.p2['y'] - ray.p1['y']
        heading = math.atan2(ray_y, ray_x)

        def leaving(angle: float, share: float, how: str) -> Any:
            out = geometry.line(geometry.point(x, y), geometry.point(x + math.cos(angle), y + math.sin(angle)))
            out.brightness_s = ray.brightness_s * share
            out.brightness_p = ray.brightness_p * share
            out.wavelength = ray.wavelength
            out.body_merging_obj = getattr(ray, 'body_merging_obj', None)
            out.interaction_type = how
            out.gap = getattr(ray, 'gap', False)
            return out

        if not self.two_sided and line_x * ray_y - line_y * ray_x > 0:
            return {'newRays': [leaving(heading, 1.0, 'transmit')]}   # from its other side it is clear

        angles = self._generate_scatter_angles(heading, ray_index, x, y)
        through = (1.0 - self.reflection_fraction) / len(angles)
        rays = [leaving(angle, through, 'transmit') for angle in angles]
        if self.reflection_fraction > 0:
            rays.append(leaving(2 * math.atan2(line_y, line_x) - heading, self.reflection_fraction, 'reflect'))

        threshold = self.scene.get_min_brightness_threshold()
        kept = [r for r in rays if r.brightness_s + r.brightness_p > threshold]
        truncation = sum(r.brightness_s + r.brightness_p for r in rays) - sum(
            r.brightness_s + r.brightness_p for r in kept)
        if not kept:
            return {'isAbsorbed': True, 'truncation': truncation, 'newRays': []}
        kept[0].goes_on = True          # the queue follows one ray; image detection cannot follow several
        for r in kept:
            r.gap = r.gap or len(kept) > 1
        return {'newRays': kept, 'truncation': truncation}

    def _generate_scatter_angles(
        self,
        center_angle: float,
        ray_index: int,
        x: float,
        y: float
    ) -> List[float]:
        """
        Generate scatter angles based on the configured mode.

        Args:
            center_angle: The center direction for scattering (radians).
            ray_index: Index of the ray (used for pseudorandom seeding).
            x: X coordinate of intersection (used for pseudorandom seeding).
            y: Y coordinate of intersection (used for pseudorandom seeding).

        Returns:
            List of scatter angles in radians.
        """
        scatter_rad = math.radians(self.scatter_angle)
        num_rays = max(1, int(self.scatter_rays))

        if self.scatter_mode == 'pseudorandom':
            return self._generate_pseudorandom_angles(
                center_angle, scatter_rad, num_rays, ray_index, x, y
            )
        else:
            # Deterministic uniform distribution
            return self._generate_deterministic_angles(
                center_angle, scatter_rad, num_rays
            )

    def _generate_deterministic_angles(
        self,
        center_angle: float,
        scatter_rad: float,
        num_rays: int
    ) -> List[float]:
        """
        Generate uniformly distributed scatter angles.

        Args:
            center_angle: Center direction for scattering (radians).
            scatter_rad: Half-angle of scatter cone (radians).
            num_rays: Number of rays to generate.

        Returns:
            List of scatter angles in radians.
        """
        if num_rays == 1:
            return [center_angle]

        angles = []
        for i in range(num_rays):
            # Uniform distribution from -scatter_rad to +scatter_rad
            fraction = (i / (num_rays - 1)) * 2 - 1  # -1 to +1
            angle = center_angle + fraction * scatter_rad
            angles.append(angle)

        return angles

    def _generate_pseudorandom_angles(
        self,
        center_angle: float,
        scatter_rad: float,
        num_rays: int,
        ray_index: int,
        x: float,
        y: float
    ) -> List[float]:
        """
        Generate pseudo-random scatter angles using hash-based seeding.

        The angles are deterministic for a given ray position and index,
        ensuring reproducible simulations while appearing random.

        Args:
            center_angle: Center direction for scattering (radians).
            scatter_rad: Half-angle of scatter cone (radians).
            num_rays: Number of rays to generate.
            ray_index: Index of the ray.
            x: X coordinate of intersection.
            y: Y coordinate of intersection.

        Returns:
            List of scatter angles in radians.
        """
        angles = []

        for i in range(num_rays):
            # Create deterministic hash from position and indices
            seed_string = f"{x:.6f}:{y:.6f}:{ray_index}:{i}"
            hash_value = hashlib.md5(seed_string.encode()).hexdigest()

            # Convert first 8 hex chars to float in [0, 1)
            hash_int = int(hash_value[:8], 16)
            random_value = hash_int / 0xFFFFFFFF

            # Map to scatter range [-scatter_rad, +scatter_rad]
            offset = (random_value * 2 - 1) * scatter_rad
            angles.append(center_angle + offset)

        return angles
