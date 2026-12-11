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
from typing import Any, Dict, Optional

if __name__ == "__main__":
    from ray_tracing_shapely.core.scene_objs.base_grin_glass import BaseGrinGlass, _pt, _wavelength, _xy
    from ray_tracing_shapely.core.constants import MIN_RAY_SEGMENT_LENGTH_SQUARED
    from ray_tracing_shapely.core import geometry
else:
    from ..base_grin_glass import BaseGrinGlass, _pt, _wavelength, _xy
    from ...constants import MIN_RAY_SEGMENT_LENGTH_SQUARED
    from ... import geometry


class GrinGlass(BaseGrinGlass):
    """
    GRIN Glass of the shape of a polygon (line segments only).

    Attributes:
        path: The path of the glass (each entry a dict with x and y).
        notDone: Whether the user is still drawing the glass.
        refIndexFn: The refractive index function in x and y in LaTeX format.
        origin: The origin of the (x,y) coordinates used in the refractive index function.
        stepSize: The step size for the ray trajectory equation.
        intersectTol: The epsilon for the intersection calculations.

    PYTHON-SPECIFIC: ``method`` selects the stepper ('rk4' by default, 'euler' upstream's; see
    `BaseGrinGlass`). Drawing and the construction tools are not translated.
    """

    type = 'GrinGlass'
    is_optical = True
    merges_with_glass = True
    serializable_defaults = {
        'path': [],
        'notDone': False,
        'refIndexFn': '1.1+0.1\\cdot\\cos\\left(0.1\\cdot y\\right)',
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
        """Upstream GrinGlass: the vertices, the coordinate origin, and BaseGrinGlass's."""
        from ray_tracing_shapely.core.scene_objs.base_scene_obj import schema_entry as e
        return [e('path', 'array', 'Vertices', itemSchema=[e('', 'point', 'Vertex')]),
                e('origin', 'point', 'Coordinate Origin'), *super().property_schema(obj_data, scene)]

    def move(self, diff_x, diff_y):
        for point in self.path:
            point['x'] += diff_x
            point['y'] += diff_y
        return False  # By the current design the origin is not moved. This may need to be changed in the future.

    def rotate(self, angle, center=None):
        # Use the calculated center of the glass if none provided
        cx, cy = _xy(center or self.get_default_center())
        cos, sin = math.cos(angle), math.sin(angle)
        for point in self.path:
            dx, dy = point['x'] - cx, point['y'] - cy
            point['x'] = cx + dx * cos - dy * sin
            point['y'] = cy + dx * sin + dy * cos
        return False  # By the current design the origin is not moved. This may need to be changed in the future.

    def scale(self, scale, center=None):
        cx, cy = _xy(center or self.get_default_center())
        for point in self.path:
            point['x'] = cx + (point['x'] - cx) * scale
            point['y'] = cy + (point['y'] - cy) * scale
        return False  # By the current design the origin is not moved. This may need to be changed in the future.

    def get_default_center(self):
        # The center point (average of all points)
        if not self.path:
            return {'x': 0, 'y': 0}  # Fallback if no points exist
        n = len(self.path)
        return {'x': sum(p['x'] for p in self.path) / n, 'y': sum(p['y'] for p in self.path) / n}

    def _edge(self, i):
        return _pt(self.path[i % len(self.path)]), _pt(self.path[(i + 1) % len(self.path)])

    def _min_len_sq(self):
        return MIN_RAY_SEGMENT_LENGTH_SQUARED * self.scene.length_scale * self.scene.length_scale

    def check_ray_intersects(self, ray):
        if self.notDone:
            return None
        if not self.fn_p:
            self.init_fns()
        # If the first point of the ray is inside the glass, or on its boundary: the step's end
        # (PYTHON-SPECIFIC: an RK4 step's, or where its curve leaves the glass; see BaseGrinGlass).
        step_end = self._grin_intersects(ray)
        if step_end is not None:
            return step_end

        ray_line = geometry.line(_pt(ray.p1), _pt(ray.p2))
        s_lensq = math.inf
        s_point = None
        for i in range(len(self.path)):
            a, b = self._edge(i)
            rp_temp = geometry.lines_intersection(ray_line, geometry.line(a, b))
            if (geometry.intersection_is_on_segment(rp_temp, geometry.line(a, b))
                    and geometry.intersection_is_on_ray(rp_temp, ray_line)
                    and geometry.distance_squared(ray_line.p1, rp_temp) > self._min_len_sq()):
                s_lensq_temp = geometry.distance_squared(ray_line.p1, rp_temp)
                if s_lensq_temp < s_lensq:
                    s_lensq = s_lensq_temp
                    s_point = rp_temp
        return s_point

    def on_ray_incident(self, ray, ray_index, incident_point, surface_merging_objs, verbose=0):
        if not self.fn_p:
            # This means that some error has been occuring eariler in parsing the equation.
            return {'isAbsorbed': True}
        incident_point = _pt(incident_point)
        try:
            self.error = None
            p1 = _pt(ray.p1)
            if (self.is_inside_glass(p1) or self.is_outside_glass(p1)) and self.is_on_boundary(incident_point):
                # The ray hits the glass from the outside, or from the inside
                r_body_merging_obj = getattr(ray, 'body_merging_obj', None)  # passed to the reflected ray in refract
                exit_state = self._grin_exit_state(ray, incident_point)
                if exit_state is not None:
                    ray.p2 = incident_point  # PYTHON-SPECIFIC: the chord to the exit on the curve

                incident_data = self.get_incident_data(ray)
                incident_type = incident_data['incidentType']
                if incident_type == 1:
                    # From inside to outside
                    n1 = self.get_ref_index_at(incident_point, ray)
                    # PYTHON-SPECIFIC: the index the ray leaves (P-RAY-LINEAGE), from its merged medium
                    if r_body_merging_obj:
                        x, y = _xy(incident_point)
                        ray.medium_index = r_body_merging_obj['fn_p'](x=x, y=y, z=_wavelength(ray))
                    self.on_ray_exit(ray)
                elif incident_type == -1:
                    # From outside to inside
                    n1 = 1 / self.get_ref_index_at(incident_point, ray)
                    self.on_ray_enter(ray)
                elif incident_type == 0:
                    # Equivalent to not intersecting with the object (e.g. two interfaces overlap)
                    n1 = 1
                else:
                    # The situation that may cause bugs (e.g. incident on an edge point)
                    # To prevent shooting the ray to a wrong direction, absorb the ray
                    return {'isAbsorbed': True, 'isUndefinedBehavior': True}
                if exit_state is not None:
                    self._grin_arrive(ray, exit_state, incident_point, r_body_merging_obj)
                result = self.refract(ray, ray_index, incident_data['s_point'], incident_data['normal'], n1,
                                      surface_merging_objs, r_body_merging_obj, verbose=verbose)
                return self._grin_start(result, ray, incident_type, r_body_merging_obj)
            self._grin_step(ray, incident_point)
        except Exception as e:
            self.error = str(e)
            return {'isAbsorbed': True}
        return None

    def get_incident_type(self, ray):
        return self.get_incident_data(ray)['incidentType']

    def is_outside_glass(self, point):
        return not self.is_on_boundary(point) and self.count_intersections(point) % 2 == 0

    def is_inside_glass(self, point):
        return not self.is_on_boundary(point) and self.count_intersections(point) % 2 == 1

    def is_on_boundary(self, p3):
        p3 = _pt(p3)
        for i in range(len(self.path)):
            p1, p2 = self._edge(i)
            p1_p2 = geometry.point(p2.x - p1.x, p2.y - p1.y)
            p1_p3 = geometry.point(p3.x - p1.x, p3.y - p1.y)
            cross = geometry.cross(p1_p2, p1_p3)
            if cross - self.intersectTol < 0 and cross + self.intersectTol > 0:  # p1_p2 and p1_p3 are collinear
                dot_p2_p3 = geometry.dot(p1_p2, p1_p3)
                p1_p2_squared = geometry.distance_squared(p1, p2)
                # the projection of the segment p1_p3 onto the segment p1_p2 is contained in the segment p1_p2
                if p1_p2_squared - dot_p2_p3 + self.intersectTol >= 0 and dot_p2_p3 + self.intersectTol >= 0:
                    return True
        return False

    # Utility methods

    def get_incident_data(self, ray):
        s_lensq = math.inf
        s_point = None
        normal_x = normal_y = None
        near_edge = False
        surface_multiplicity = 1  # How many time the surfaces coincide

        r1, r2 = _pt(ray.p1), _pt(ray.p2)
        ray_line = geometry.line(r1, r2)
        # The ray to test the inside/outside (the test ray)
        ray2 = geometry.line(r1, geometry.point(r2.x + self.scene.rng() * 1e-5, r2.y + self.scene.rng() * 1e-5))
        ray_intersect_count = 0  # The intersection count (odd means from outside)
        min_len_sq = self._min_len_sq()

        for i in range(len(self.path)):
            s_point_temp = None
            near_edge_temp = False
            a, b = self._edge(i)
            edge = geometry.line(a, b)
            rp_temp = geometry.lines_intersection(ray_line, edge)
            rp2_temp = geometry.lines_intersection(ray2, edge)
            if (geometry.intersection_is_on_segment(rp_temp, edge) and geometry.intersection_is_on_ray(rp_temp, ray_line)
                    and geometry.distance_squared(r1, rp_temp) > min_len_sq):
                s_lensq_temp = geometry.distance_squared(r1, rp_temp)
                s_point_temp = rp_temp
                ex, ey = b.x - a.x, b.y - a.y
                rdots = (r2.x - r1.x) * ex + (r2.y - r1.y) * ey
                ssq = ex * ex + ey * ey
                normal_x_temp = rdots * ex - ssq * (r2.x - r1.x)
                normal_y_temp = rdots * ey - ssq * (r2.y - r1.y)

            if (geometry.intersection_is_on_segment(rp2_temp, edge) and geometry.intersection_is_on_ray(rp2_temp, ray2)
                    and geometry.distance_squared(ray2.p1, rp2_temp) > min_len_sq):
                ray_intersect_count += 1

            # Test if too close to an edge
            if s_point_temp and (geometry.distance_squared(s_point_temp, a) < min_len_sq
                                 or geometry.distance_squared(s_point_temp, b) < min_len_sq):
                near_edge_temp = True

            if s_point_temp:
                if s_point and geometry.distance_squared(s_point_temp, s_point) < min_len_sq:
                    # Self surface merging
                    surface_multiplicity += 1
                elif s_lensq_temp < s_lensq:
                    s_lensq = s_lensq_temp
                    s_point = s_point_temp
                    normal_x = normal_x_temp
                    normal_y = normal_y_temp
                    near_edge = near_edge_temp
                    surface_multiplicity = 1

        if near_edge:
            incident_type = float('nan')  # Incident on an edge point
        elif surface_multiplicity % 2 == 0:
            incident_type = 0  # Equivalent to not intersecting with the object
        elif ray_intersect_count % 2 == 1:
            incident_type = 1  # From inside to outside
        else:
            incident_type = -1  # From outside to inside

        return {'s_point': s_point, 'normal': {'x': normal_x, 'y': normal_y}, 'incidentType': incident_type}

    def count_intersections(self, p3):
        """The crossings of a horizontal ray from p3 with the path (the crossing number algorithm,
        https://en.wikipedia.org/wiki/Point_in_polygon)."""
        p3 = _pt(p3)
        tol = self.intersectTol
        cnt = 0
        for i in range(len(self.path)):
            p1, p2 = self._edge(i)
            y_max, y_min = max(p1.y, p2.y), min(p1.y, p2.y)
            if (y_max - p3.y - tol > 0 and y_max - p3.y + tol > 0) and (y_min - p3.y - tol < 0 and y_min - p3.y + tol < 0):
                if p1.x == p2.x and (p1.x - p3.x + tol > 0 and p1.x - p3.x - tol > 0):  # the current segment is vertical
                    cnt += 1
                elif ((p1.x + ((p3.y - p1.y) / (p2.y - p1.y)) * (p2.x - p1.x)) - p3.x - tol > 0
                      and (p1.x + ((p3.y - p1.y) / (p2.y - p1.y)) * (p2.x - p1.x)) - p3.x + tol > 0):
                    cnt += 1
        return cnt

    def _side(self, point):
        """PYTHON-SPECIFIC: the distance to the path, negative inside (parity of crossings, no tolerance)."""
        x, y = _xy(point)
        d2 = math.inf
        inside = False
        for i in range(len(self.path)):
            a, b = self._edge(i)
            ex, ey = b.x - a.x, b.y - a.y
            L2 = ex * ex + ey * ey
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - a.x) * ex + (y - a.y) * ey) / L2))
            dx, dy = x - (a.x + t * ex), y - (a.y + t * ey)
            d2 = min(d2, dx * dx + dy * dy)
            if (a.y > y) != (b.y > y) and x < a.x + (y - a.y) / (b.y - a.y) * ex:
                inside = not inside
        d = math.sqrt(d2)
        return -d if inside else d
