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

from typing import Any, Dict, Optional

if __name__ == "__main__":
    from ray_tracing_shapely.core.scene_objs.base_grin_glass import BaseGrinGlass, _pt, _wavelength, _xy
    from ray_tracing_shapely.core.scene_objs.circle_obj_mixin import CircleObjMixin
    from ray_tracing_shapely.core import geometry
else:
    from ..base_grin_glass import BaseGrinGlass, _pt, _wavelength, _xy
    from ..circle_obj_mixin import CircleObjMixin
    from ... import geometry


class CircleGrinGlass(CircleObjMixin, BaseGrinGlass):
    """
    GRIN Glass of the shape of a circle.

    Attributes:
        p1: The center of the circle.
        p2: A point on the boundary of the circle.
        refIndexFn: The refractive index function in x and y in LaTeX format.
        origin: The origin of the (x,y) coordinates used in the refractive index function.
        stepSize: The step size for the ray trajectory equation.
        intersectTol: The epsilon for the intersection calculations.

    PYTHON-SPECIFIC: ``method`` selects the stepper ('rk4' by default, 'euler' upstream's; see
    `BaseGrinGlass`). Drawing and the construction tools are not translated.
    """

    type = 'CircleGrinGlass'
    is_optical = True
    merges_with_glass = True
    serializable_defaults = {
        'p1': None,
        'p2': None,
        'refIndexFn': '1+e^{-\\frac{x^2+y^2}{50^2}}',
        'absorptionFn': '0',
        'plotFns': False,
        'origin': {'x': 0, 'y': 0},
        'stepSize': 1,
        'intersectTol': 1e-3,
        'partialReflect': True
    }

    def __init__(self, scene, json_obj: Optional[Dict[str, Any]] = None):
        super().__init__(scene, json_obj)

    @classmethod
    def property_schema(cls, obj_data=None, scene=None):
        """Upstream CircleGrinGlass: the circle, BaseGrinGlass's, and the coordinate origin."""
        from ray_tracing_shapely.core.scene_objs.base_scene_obj import schema_entry as e
        return [*super().property_schema(obj_data, scene), e('origin', 'point', 'Coordinate Origin')]

    def move(self, diff_x, diff_y):
        super().move(diff_x, diff_y)
        return False  # By the current design the origin is not moved. This may need to be changed in the future.

    def rotate(self, angle, center=None):
        super().rotate(angle, center)
        return False  # By the current design the origin is not moved. This may need to be changed in the future.

    def scale(self, scale, center=None):
        super().scale(scale, center)
        return False  # By the current design the origin is not moved. This may need to be changed in the future.

    def check_ray_intersects(self, ray):
        if getattr(self, 'notDone', False):
            return None
        if not self.fn_p:
            self.init_fns()
        # If the first point of the ray is inside the circle, or on its boundary: the step's end
        # (PYTHON-SPECIFIC: an RK4 step's, or where its curve leaves the circle; see BaseGrinGlass).
        step_end = self._grin_intersects(ray)
        if step_end is not None:
            return step_end
        return self.check_ray_intersects_shape(ray)

    def on_ray_incident(self, ray, ray_index, incident_point, surface_merging_objs, verbose=0):
        if not self.fn_p:
            # This means that some error has been occuring eariler in parsing the equation.
            return {'isAbsorbed': True}
        incident_point = _pt(incident_point)
        try:
            self.error = None
            p1 = _pt(ray.p1)
            if (self.is_inside_glass(p1) or self.is_outside_glass(p1)) and self.is_on_boundary(incident_point):
                # The ray hits the circle from the outside, or from the inside
                r_body_merging_obj = getattr(ray, 'body_merging_obj', None)  # passed to the reflected ray in refract
                exit_state = self._grin_exit_state(ray, incident_point)

                midpoint = geometry.segment_midpoint(geometry.line(p1, incident_point))
                center, on_circle = _pt(self.p1), _pt(self.p2)
                d = geometry.distance_squared(center, on_circle) - geometry.distance_squared(center, midpoint)
                if d > 0:
                    # From inside to outside
                    incident_type = 1
                    n1 = self.get_ref_index_at(incident_point, ray)
                    normal = {'x': center.x - incident_point.x, 'y': center.y - incident_point.y}
                    # PYTHON-SPECIFIC: the index the ray leaves (P-RAY-LINEAGE), from its merged medium
                    if r_body_merging_obj:
                        x, y = _xy(incident_point)
                        ray.medium_index = r_body_merging_obj['fn_p'](x=x, y=y, z=_wavelength(ray))
                    self.on_ray_exit(ray)
                elif d < 0:
                    # From outside to inside
                    incident_type = -1
                    n1 = 1 / self.get_ref_index_at(incident_point, ray)
                    normal = {'x': incident_point.x - center.x, 'y': incident_point.y - center.y}
                    self.on_ray_enter(ray)
                else:
                    # The situation that may cause bugs (e.g. incident on an edge point)
                    # To prevent shooting the ray to a wrong direction, absorb the ray
                    return {'isAbsorbed': True, 'isUndefinedBehavior': True}
                if exit_state is not None:
                    self._grin_arrive(ray, exit_state, incident_point, r_body_merging_obj)
                result = self.refract(ray, ray_index, incident_point, normal, n1, surface_merging_objs,
                                      r_body_merging_obj, verbose=verbose)
                return self._grin_start(result, ray, incident_type, r_body_merging_obj)
            self._grin_step(ray, incident_point)
        except Exception as e:
            self.error = str(e)
            return {'isAbsorbed': True}
        return None

    def get_incident_type(self, ray):
        midpoint = geometry.segment_midpoint(geometry.line(_pt(ray.p1), self.check_ray_intersects_shape(ray)))
        center, on_circle = _pt(self.p1), _pt(self.p2)
        d = geometry.distance_squared(center, on_circle) - geometry.distance_squared(center, midpoint)
        if d > 0:
            return 1  # From inside to outside
        if d < 0:
            return -1  # From outside to inside
        return float('nan')

    def is_outside_glass(self, point):
        center = _pt(self.p1)
        r_squared = geometry.distance_squared(center, _pt(self.p2))
        d = geometry.distance_squared(center, _pt(point)) - r_squared
        return d - self.intersectTol > 0 and d + self.intersectTol > 0

    def is_inside_glass(self, point):
        center = _pt(self.p1)
        r_squared = geometry.distance_squared(center, _pt(self.p2))
        d = geometry.distance_squared(center, _pt(point)) - r_squared
        return d - self.intersectTol < 0 and d + self.intersectTol < 0

    def is_on_boundary(self, point):
        center = _pt(self.p1)
        r_squared = geometry.distance_squared(center, _pt(self.p2))
        d = geometry.distance_squared(center, _pt(point)) - r_squared
        return d - self.intersectTol < 0 and d + self.intersectTol > 0

    def _side(self, point):
        """PYTHON-SPECIFIC: |point − center|² − R² (negative inside)."""
        center = _pt(self.p1)
        return geometry.distance_squared(center, _pt(point)) - geometry.distance_squared(center, _pt(self.p2))
