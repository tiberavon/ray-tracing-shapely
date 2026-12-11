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
from typing import Dict, Any, Optional, Union, TYPE_CHECKING

from ..base_filter import BaseFilter
from ..line_obj_mixin import LineObjMixin
from ...constants import GREEN_WAVELENGTH
from ...geometry import geometry

if TYPE_CHECKING:
    from ...ray import Ray
    from ...geometry import Point


class BeamSplitter(LineObjMixin, BaseFilter):
    """
    Beam splitter: a line that lets a share of the light through and reflects the rest.

    Tools -> Mirror -> Beam splitter

    A ray weaker than the scene's brightness threshold is dropped after the split, as upstream does (0.01 in the
    default colour mode, unless the scene's ``min_brightness_exp`` is set): a dense source's rays are weak, so set it.

    Attributes:
        p1 (dict): The first endpoint.
        p2 (dict): The second endpoint.
        transRatio (float): The transmission ratio.
        filter (bool): Whether it is a dichroic beam splitter.
        invert (bool): If True, the ray with wavelength outside the bandwidth interacts with the beam splitter.
            If False, the ray with wavelength inside the bandwidth does.
        wavelength (float): The target wavelength if dichroic is enabled (nm).
        bandwidth (float): The bandwidth if dichroic is enabled (nm).
    """

    type = 'BeamSplitter'
    is_optical = True

    serializable_defaults = {
        'p1': None,
        'p2': None,
        'transRatio': 0.5,
        'filter': False,
        'invert': False,
        'wavelength': GREEN_WAVELENGTH,
        'bandwidth': 10
    }

    @classmethod
    def property_schema(cls, obj_data=None, scene=None):
        """Upstream BeamSplitter: the endpoints and filter, then the transmission ratio."""
        from ray_tracing_shapely.core.scene_objs.base_scene_obj import schema_entry as e
        return [*super().property_schema(obj_data, scene), e('transRatio', 'number', 'Transmission ratio')]

    def populate_obj_bar(self, obj_bar: Any) -> bool:
        """
        Populate the object properties bar in the UI.

        Args:
            obj_bar: The UI object bar to populate

        Returns:
            True when complete
        """
        obj_bar.set_title("Beam Splitter")
        obj_bar.create_number("Transmission ratio", 0, 1, 0.01, self.transRatio,
                              lambda obj, value: setattr(obj, 'transRatio', value))
        super().populate_obj_bar(obj_bar)
        return True

    def draw(self, canvas_renderer: Any, is_above_light: bool, is_hovered: bool) -> bool:
        """
        Draw the beam splitter on the canvas.

        Args:
            canvas_renderer: The canvas rendering context
            is_above_light: Whether this object is above the light layer
            is_hovered: Whether the mouse is hovering over this object

        Returns:
            True when complete
        """
        ctx: Any = canvas_renderer.ctx
        ls: float = canvas_renderer.length_scale

        if self.p1['x'] == self.p2['x'] and self.p1['y'] == self.p2['y']:
            ctx.fillStyle = 'rgb(128,128,128)'
            ctx.fillRect(self.p1['x'] - 1.5 * ls, self.p1['y'] - 1.5 * ls, 3 * ls, 3 * ls)
            return True

        def stroke() -> None:
            ctx.beginPath()
            ctx.moveTo(self.p1['x'], self.p1['y'])
            ctx.lineTo(self.p2['x'], self.p2['y'])
            ctx.stroke()

        ctx.strokeStyle = (self.scene.highlight_color_css if is_hovered
                           else canvas_renderer.rgba_to_css_color(self.scene.theme.beam_splitter['color']))
        ctx.lineWidth = self.scene.theme.beam_splitter['width'] * ls
        stroke()

        if self.scene.simulate_colors and self.wavelength and self.filter:
            from ...simulator import Simulator
            color_array = Simulator.wavelength_to_color(self.wavelength or GREEN_WAVELENGTH, 1)
            ctx.strokeStyle = (self.scene.highlight_color_css if is_hovered
                               else canvas_renderer.rgba_to_css_color(color_array))
            ctx.setLineDash([15 * ls, 15 * ls])
            stroke()
        ctx.setLineDash([])
        return True

    def check_ray_intersects(self, ray: 'Ray') -> Optional['Point']:
        """
        Check if a ray intersects this beam splitter.

        Args:
            ray: The ray to check for intersection

        Returns:
            The intersection point, or None if no intersection or filtered out
        """
        if self.check_ray_intersect_filter(ray):
            return self.check_ray_intersects_shape(ray)
        return None

    def on_ray_incident(
        self,
        ray: 'Ray',
        ray_index: int,
        incident_point: Union['Point', Dict[str, float]],
        surface_merging_objs: Optional[list] = None,
        verbose: int = 0
    ) -> Dict[str, Any]:
        """
        Split a ray: ``transRatio`` of it goes straight on, the rest is reflected.

        Upstream turns the incident ray into the reflected one and returns the transmitted one. Here both are
        returned, and the reflected one is marked as the ray that goes on (``goes_on``), so the simulator's queue
        keeps upstream's order.

        Args:
            ray: The incident ray
            ray_index: Index of the ray in the simulation
            incident_point: The point where the ray hits the beam splitter
            surface_merging_objs: Unused
            verbose: Verbosity level for debugging

        Returns:
            The rays after it (``newRays``) and the brightness dropped (``truncation``); or ``isAbsorbed`` if both
            are too weak to keep.
        """
        x: float = incident_point['x']
        y: float = incident_point['y']
        rx: float = ray.p1['x'] - x
        ry: float = ray.p1['y'] - y
        mx: float = self.p2['x'] - self.p1['x']
        my: float = self.p2['y'] - self.p1['y']

        # PYTHON-SPECIFIC FEATURE: Surface Hit Records (opt-in), as Mirror's
        if getattr(ray, 'record_surface_hits', False):
            m_len: float = math.hypot(mx, my)
            di_len: float = math.hypot(rx, ry)
            if m_len > 0 and di_len > 0:
                nx: float = -my / m_len
                ny: float = mx / m_len
                cos_inc: float = abs((-rx * nx - ry * ny) / di_len)
                ray.hit_surface_uuid = self._uuid
                ray.hit_point = {'x': x, 'y': y}
                ray.hit_normal = {'x': nx, 'y': ny}
                ray.incident_angle = math.acos(max(-1.0, min(1.0, cos_inc)))

        transmission: float = self.transRatio

        reflected = geometry.line(
            geometry.point(x, y),
            geometry.point(x + rx * (my * my - mx * mx) - 2 * ry * mx * my,
                           y + ry * (mx * mx - my * my) - 2 * rx * mx * my))
        reflected.brightness_s = ray.brightness_s * (1 - transmission)
        reflected.brightness_p = ray.brightness_p * (1 - transmission)
        reflected.wavelength = ray.wavelength
        reflected.gap = getattr(ray, 'gap', False)
        reflected.body_merging_obj = getattr(ray, 'body_merging_obj', None)
        reflected.interaction_type = 'reflect'
        reflected.goes_on = True

        transmitted = geometry.line(geometry.point(x, y), geometry.point(x - rx, y - ry))
        transmitted.brightness_s = ray.brightness_s * transmission
        transmitted.brightness_p = ray.brightness_p * transmission
        transmitted.wavelength = ray.wavelength
        transmitted.interaction_type = 'transmit'

        through: float = transmitted.brightness_s + transmitted.brightness_p
        back: float = reflected.brightness_s + reflected.brightness_p
        threshold: float = self.scene.get_min_brightness_threshold()
        if through > threshold:
            return {'newRays': [reflected, transmitted]}
        if back > threshold:
            return {'newRays': [reflected], 'truncation': through}
        return {'isAbsorbed': True, 'truncation': through + back, 'newRays': []}


__all__ = ['BeamSplitter']
