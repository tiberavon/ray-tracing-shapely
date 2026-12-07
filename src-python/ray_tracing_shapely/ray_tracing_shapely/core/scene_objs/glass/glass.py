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
from typing import Dict, Any, Optional, List, Union, TYPE_CHECKING

# Handle both relative imports (when used as a module) and absolute imports (when run as script)
if __name__ == "__main__":
    from ray_tracing_shapely.core.scene_objs.base_glass import BaseGlass
    from ray_tracing_shapely.core.constants import (MIN_RAY_SEGMENT_LENGTH, EDGE_DETECTION_THRESHOLD_SQUARED,
                                                    VERTEX_KINK_MAX_DEG, VERTEX_PROBE_OFFSET)
    from ray_tracing_shapely.core import geometry
else:
    from ..base_glass import BaseGlass
    from ...constants import (MIN_RAY_SEGMENT_LENGTH, EDGE_DETECTION_THRESHOLD_SQUARED, VERTEX_KINK_MAX_DEG,
                              VERTEX_PROBE_OFFSET)
    from ... import geometry

if TYPE_CHECKING:
    from ...ray import Ray
    from ...geometry import Point
    from ...scene import Scene

def _pxy(p):
    """A point (a Point or a dict) as a pair."""
    return (p.x, p.y) if hasattr(p, 'x') else (p['x'], p['y'])


class Glass(BaseGlass):
    """
    Glass of arbitrary shape consisting of line segments, circular arcs, and
    exact conic or spline edges.

    Edges are straight lines and circular arcs, as upstream's. A path entry
    with a ``curve`` descriptor is refused; a glass whose edges are exact
    conics, aspheres or splines is a `CurvedGlass` (optical_elements).

    The glass shape is defined by a path of points. Each point has coordinates (x, y)
    and an 'arc' flag. If path[i].arc is True, then the segment path[i-1]→path[i]→path[i+1]
    forms a circular arc. Otherwise, path[i-1]→path[i] and path[i]→path[i+1] are line segments.

    Attributes:
        path: List of points defining the glass boundary. Each point is a dict with:
              - x, y: Coordinates
              - arc: Boolean flag (True = circular arc, False = line segment)
        notDone: Whether the user is still drawing the glass (UI construction mode).
        refIndex: The refractive index, or Cauchy coefficient A if "Simulate Colors" is on.
        cauchyB: The Cauchy coefficient B if "Simulate Colors" is on (in μm²).

    Usage:
        Glass objects are useful for:
        - Prisms with arbitrary polygon shapes
        - Lenses with curved surfaces (circular arcs)
        - Complex optical elements combining straight and curved surfaces
        - Custom glass shapes for specific optical designs

    Notes:
        - The path forms a closed polygon when notDone=False
        - Circular arcs are defined by three consecutive points
        - Supports surface merging with other glass objects
        - Refractive index can be wavelength-dependent (Cauchy equation)
    """

    type = 'Glass'
    is_optical = True
    merges_with_glass = True
    serializable_defaults = {
        'path': [],
        'notDone': False,
        'refIndex': 1.5,
        'cauchyB': 0.004,
        'partialReflect': True,
    }
    legacy_keys = {'cauchy_b': 'cauchyB', 'not_done': 'notDone'}

    #: Not drawing. A subclass with defaults of its own (SphericalLens) has no
    #: ``notDone`` key, as upstream's has none: it reads False.
    notDone = False

    @classmethod
    def property_schema(cls, obj_data=None, scene=None):
        """Upstream Glass: the vertices (each a point, and whether it is an arc's through-point), then BaseGlass's."""
        from ray_tracing_shapely.core.scene_objs.base_scene_obj import schema_entry as e
        return [e('path', 'array', 'Vertices', itemSchema=cls._path_item_schema()),
                *super().property_schema(obj_data, scene)]

    @classmethod
    def _path_item_schema(cls):
        """One path entry's properties (upstream's itemSchema)."""
        from ray_tracing_shapely.core.scene_objs.base_scene_obj import schema_entry as e
        return [e('', 'point', 'Vertex'), e('arc', 'boolean', 'Circular arc')]
    def __init__(self, scene: 'Scene', json_obj: Optional[Dict[str, Any]] = None) -> None:
        """
        Initialize the glass object.

        Args:
            scene: The scene this glass belongs to.
            json_obj: Optional JSON object with glass properties.
        """
        super().__init__(scene, json_obj)

        # Ensure path points have proper structure
        if hasattr(self, 'path') and self.path:
            for point in self.path:
                if 'arc' not in point:
                    point['arc'] = False

    def populate_obj_bar(self, obj_bar: Any) -> None:
        """
        Populate the object bar with glass controls.

        Args:
            obj_bar: The object bar to populate.
        """
        obj_bar.set_title('Glass')
        super().populate_obj_bar(obj_bar)
        return True

    def draw(self, canvas_renderer, is_above_light, is_hovered):
        """
        Draw the glass on the canvas.

        Args:
            canvas_renderer: The canvas renderer.
            is_above_light: Whether rendering above the light layer.
            is_hovered: Whether the glass is hovered by the mouse.
        """
        if not self.path:
            return

        if self.notDone:
            # Still under construction - draw partial path
            self._draw_path(canvas_renderer, is_hovered, closed=False)
        else:
            # Completed glass - draw filled shape
            self._draw_path(canvas_renderer, is_hovered, closed=True)
            self.fill_glass(canvas_renderer, is_above_light, is_hovered)

        # Draw control points if hovered
        if is_hovered:
            for point in self.path:
                if 'arc' in point:
                    color = [255, 0, 255, 255] if point['arc'] else [255, 0, 0, 255]
                    canvas_renderer.draw_rect(
                        point['x'] - 1.5 * canvas_renderer.length_scale,
                        point['y'] - 1.5 * canvas_renderer.length_scale,
                        3 * canvas_renderer.length_scale,
                        3 * canvas_renderer.length_scale,
                        color
                    )

    def _draw_path(self, canvas_renderer, is_hovered, closed=True):
        """
        Helper method to draw the glass path.

        Args:
            canvas_renderer: The canvas renderer.
            is_hovered: Whether the glass is hovered.
            closed: Whether to close the path (connect last to first point).
        """
        if len(self.path) < 2:
            return

        # Implementation would use canvas_renderer to draw lines and arcs
        # For now, this is a placeholder for the complex drawing logic
        pass

    def move(self, diff_x, diff_y):
        """
        Move the glass.

        Args:
            diff_x: X displacement.
            diff_y: Y displacement.

        Returns:
            True to indicate the move was successful.
        """
        for point in self.path:
            point['x'] += diff_x
            point['y'] += diff_y
        return True

    def rotate(self, angle, center=None):
        """
        Rotate the glass around a center.

        Args:
            angle: Rotation angle in radians.
            center: Center of rotation (defaults to geometric center).

        Returns:
            True to indicate the rotation was successful.
        """
        if center is None:
            center = self.get_default_center()

        cos_a = math.cos(angle)
        sin_a = math.sin(angle)

        def turn(q):
            dx, dy = q[0] - center['x'], q[1] - center['y']
            return (center['x'] + dx * cos_a - dy * sin_a, center['y'] + dx * sin_a + dy * cos_a)

        for point in self.path:
            point['x'], point['y'] = turn((point['x'], point['y']))

        return True

    def scale(self, scale_factor, center=None):
        """
        Scale the glass relative to a center.

        Args:
            scale_factor: The scale factor.
            center: Center of scaling (defaults to geometric center).

        Returns:
            True to indicate the scaling was successful.
        """
        if center is None:
            center = self.get_default_center()

        def stretch(q):
            return (center['x'] + (q[0] - center['x']) * scale_factor,
                    center['y'] + (q[1] - center['y']) * scale_factor)

        for point in self.path:
            point['x'], point['y'] = stretch((point['x'], point['y']))

        return True

    # =========================================================================
    # Editing hooks (Glass.js): construction by clicks, drags of a vertex or
    # of the whole polygon. Points from the mouse are core.mouse.MousePoint.
    # =========================================================================

    def on_construct_mouse_down(self, mouse, ctrl, shift):
        """A click while constructing: start the polygon, or fix the point being placed.

        A click on the first point, with at least three placed, closes it.
        """
        mouse_pos = mouse.get_pos_snapped_to_grid()
        if not self.notDone:
            self.notDone = True
            self.path = [{'x': mouse_pos.x, 'y': mouse_pos.y, 'arc': False}]
        if len(self.path) > 1:
            if len(self.path) > 3 and mouse.snaps_on_point(self.path[0]):
                self.path.pop()                      # clicked the first point: closed
                self.notDone = False
                return None
            self.path[-1] = {'x': mouse_pos.x, 'y': mouse_pos.y, 'arc': True}   # the last point
        return None

    def on_construct_mouse_move(self, mouse, ctrl, shift):
        """The pointer moving while constructing: the point being placed follows it.

        Moved far enough from a point just pressed, an arc's through-point is
        left behind and a new point follows.
        """
        if not self.notDone:
            return None
        mouse_pos = mouse.get_pos_snapped_to_grid()
        last = self.path[-1]
        if 'arc' in last:
            if last['arc'] and math.hypot(last['x'] - mouse_pos.x, last['y'] - mouse_pos.y) >= 5 * self.scene.length_scale:
                self.path.append({'x': mouse_pos.x, 'y': mouse_pos.y})
        else:
            self.path[-1] = {'x': mouse_pos.x, 'y': mouse_pos.y}
        return None

    def on_construct_mouse_up(self, mouse, ctrl, shift):
        """A release while constructing: a straight point, or the arc's end point."""
        if not self.notDone:
            return {'isDone': True}
        if len(self.path) > 3 and mouse.snaps_on_point(self.path[0]):
            self.path.pop()                          # released on the first point: closed
            self.notDone = False
            return {'isDone': True}
        if (len(self.path) >= 2 and not self.path[-2].get('arc')
                and mouse.snaps_on_point(self.path[-2])):
            self.path[-1].pop('arc', None)
        else:
            mouse_pos = mouse.get_pos_snapped_to_grid()
            self.path[-1] = {'x': mouse_pos.x, 'y': mouse_pos.y, 'arc': False}
            self.path.append({'x': mouse_pos.x, 'y': mouse_pos.y})
        return None

    def on_construct_undo(self):
        """Undo the last point placed; with too few left, cancel the construction."""
        if len(self.path) <= 2:
            return {'isCancelled': True}
        self.path.pop()
        if self.path[-2].get('arc'):
            self.path.pop()
        self.path[-1].pop('arc', None)
        return None

    def check_mouse_over(self, mouse):
        """The part under the pointer: a vertex (part 1, its index), or an edge (part 0)."""
        n = len(self.path)
        best, target = math.inf, -1
        for i in range(n):
            if mouse.is_on_point(self.path[i]):
                d = (mouse.pos.x - self.path[i]['x']) ** 2 + (mouse.pos.y - self.path[i]['y']) ** 2
                if d <= best:
                    best, target = d, i
        if target != -1:
            return {'part': 1, 'index': target,
                    'targetPoint': geometry.point(self.path[target]['x'], self.path[target]['y'])}

        def whole():
            mouse_pos = mouse.get_pos_snapped_to_grid()
            return {'part': 0, 'mousePos0': mouse_pos, 'mousePos1': mouse_pos, 'snapContext': {}}

        for i in range(n):
            a, b = self.path[i % n], self.path[(i + 1) % n]
            if b.get('arc') and not a.get('arc'):
                p1 = geometry.point(a['x'], a['y'])
                p2 = geometry.point(self.path[(i + 2) % n]['x'], self.path[(i + 2) % n]['y'])
                p3 = geometry.point(b['x'], b['y'])
                center = geometry.lines_intersection(
                    geometry.perpendicular_bisector(geometry.line(p1, p3)),
                    geometry.perpendicular_bisector(geometry.line(p2, p3)))
                if math.isfinite(center.x) and math.isfinite(center.y):
                    r = geometry.distance(center, p3)
                    a1 = math.atan2(p1.y - center.y, p1.x - center.x)
                    a2 = math.atan2(p2.y - center.y, p2.x - center.x)
                    a3 = math.atan2(p3.y - center.y, p3.x - center.x)
                    a_m = math.atan2(mouse.pos.y - center.y, mouse.pos.x - center.x)
                    on_arc = ((a2 < a3 < a1) or (a1 < a2 < a3) or (a3 < a1 < a2)) == \
                        ((a2 < a_m < a1) or (a1 < a2 < a_m) or (a_m < a1 < a2))
                    if abs(geometry.distance(center, mouse.pos) - r) < mouse.get_click_extent() and on_arc:
                        return whole()
                elif mouse.is_on_segment(geometry.line(p1, p2)):
                    return whole()                   # a collinear arc: its chord
            elif not b.get('arc') and not a.get('arc'):
                if mouse.is_on_segment(geometry.line(geometry.point(a['x'], a['y']),
                                                     geometry.point(b['x'], b['y']))):
                    return whole()
        return None

    def on_drag(self, mouse, drag_context, ctrl, shift):
        """Move the vertex dragged (part 1) or the whole polygon (part 0)."""
        mouse_pos = mouse.get_pos_snapped_to_grid()
        if drag_context['part'] == 1:
            self.path[drag_context['index']]['x'] = mouse_pos.x
            self.path[drag_context['index']]['y'] = mouse_pos.y
        if drag_context['part'] == 0:
            if shift:
                snapped = mouse.get_pos_snapped_to_direction(
                    drag_context['mousePos0'], [{'x': 1, 'y': 0}, {'x': 0, 'y': 1}],
                    drag_context['snapContext'])
            else:
                snapped = mouse.get_pos_snapped_to_grid()
                drag_context['snapContext'] = {}
            self.move(snapped.x - drag_context['mousePos1']['x'], snapped.y - drag_context['mousePos1']['y'])
            drag_context['mousePos1'] = snapped

    def get_default_center(self):
        """
        Get the default center for rotation/scaling.

        Returns:
            The geometric center (average of all path points).
        """
        if not self.path:
            return {'x': 0, 'y': 0}

        sum_x = sum(p['x'] for p in self.path)
        sum_y = sum(p['y'] for p in self.path)

        return {
            'x': sum_x / len(self.path),
            'y': sum_y / len(self.path)
        }

    def check_ray_intersects(self, ray):
        """
        Check if a ray intersects with the glass.

        Args:
            ray: The ray to check.

        Returns:
            The nearest intersection point, or None if no intersection.
        """
        if self.notDone or self.refIndex <= 0 or not self.path:
            return None

        # Convert ray points to Point objects if they're dicts
        ray_p1 = geometry.point(ray.p1['x'], ray.p1['y']) if isinstance(ray.p1, dict) else ray.p1

        min_distance_sq = float('inf')
        nearest_point = None

        # Check each segment (line or arc) in the path
        for i in range(len(self.path)):
            intersection = self._check_segment_intersection(ray, i)
            if intersection:
                dist_sq = geometry.distance_squared(ray_p1, intersection)
                threshold_sq = MIN_RAY_SEGMENT_LENGTH ** 2 * self.scene.length_scale ** 2
                if dist_sq < min_distance_sq and dist_sq > threshold_sq:
                    min_distance_sq = dist_sq
                    nearest_point = intersection

        return nearest_point

    def _check_segment_intersection(self, ray, i):
        """
        Check intersection with a single segment of the path.

        Args:
            ray: The ray to check.
            i: Index of the current path segment.

        Returns:
            Intersection point or None.
        """
        next_i = (i + 1) % len(self.path)
        next_next_i = (i + 2) % len(self.path)

        if self.path[i].get('curve') and not self.path[i].get('arc'):
            self._refuse_curve(i)
        if self.path[next_i].get('arc') and not self.path[i].get('arc'):
            # Circular arc from path[i] through path[i+1] to path[i+2]
            return self._check_arc_intersection(ray, i, next_i, next_next_i)
        elif not self.path[next_i].get('arc') and not self.path[i].get('arc'):
            # Line segment from path[i] to path[i+1]
            return self._check_line_segment_intersection(ray, i, next_i)

        return None

    def _refuse_curve(self, i):
        """PYTHON-SPECIFIC: a ``curve`` entry is not upstream's Glass format."""
        raise ValueError(
            f"{self.get_display_name() if hasattr(self, 'get_display_name') else 'Glass'}: path "
            f"entry {i} has a 'curve', which a Glass does not read (the JavaScript simulator's "
            "Glass has straight edges and arcs only). Use "
            "ray_tracing_shapely.optical_elements.curved_glass.CurvedGlass")

    def _check_line_segment_intersection(self, ray, i, next_i):
        """
        Check intersection with a line segment.

        Args:
            ray: The ray to check.
            i: Start point index.
            next_i: End point index.

        Returns:
            Intersection point or None.
        """
        p1 = geometry.point(self.path[i]['x'], self.path[i]['y'])
        p2 = geometry.point(self.path[next_i]['x'], self.path[next_i]['y'])

        # Convert ray points to Point objects if they're dicts
        ray_p1 = geometry.point(ray.p1['x'], ray.p1['y']) if isinstance(ray.p1, dict) else ray.p1
        ray_p2 = geometry.point(ray.p2['x'], ray.p2['y']) if isinstance(ray.p2, dict) else ray.p2

        intersection = geometry.lines_intersection(
            geometry.line(ray_p1, ray_p2),
            geometry.line(p1, p2)
        )

        # Create a ray object with Point objects for geometry functions
        ray_line = geometry.line(ray_p1, ray_p2)

        if (geometry.intersection_is_on_segment(intersection, geometry.line(p1, p2)) and
            geometry.intersection_is_on_ray(intersection, ray_line)):
            return intersection

        return None

    def _check_arc_intersection(self, ray, i, mid_i, next_i):
        """
        Check intersection with a circular arc.

        Args:
            ray: The ray to check.
            i: First point index.
            mid_i: Middle point index (defines the arc).
            next_i: Last point index.

        Returns:
            Nearest valid intersection point or None.
        """
        p1 = geometry.point(self.path[i]['x'], self.path[i]['y'])
        p2 = geometry.point(self.path[next_i]['x'], self.path[next_i]['y'])
        p3 = geometry.point(self.path[mid_i]['x'], self.path[mid_i]['y'])

        # Find center of circle passing through p1, p3, p2
        center = geometry.lines_intersection(
            geometry.perpendicular_bisector(geometry.line(p1, p3)),
            geometry.perpendicular_bisector(geometry.line(p2, p3))
        )

        if not (math.isfinite(center.x) and math.isfinite(center.y)):
            # Collinear points - treat as line segment
            return self._check_line_segment_intersection(ray, i, next_i)

        # Convert ray points to Point objects if they're dicts
        ray_p1 = geometry.point(ray.p1['x'], ray.p1['y']) if isinstance(ray.p1, dict) else ray.p1
        ray_p2 = geometry.point(ray.p2['x'], ray.p2['y']) if isinstance(ray.p2, dict) else ray.p2

        # The centre is equidistant from p1, p2 and p3 (it is where the
        # perpendicular bisectors of p1-p3 and p2-p3 meet), so the circle
        # through any one of them is the same circle.
        intersections = geometry.line_circle_intersections(
            geometry.line(ray_p1, ray_p2),
            geometry.circle(center, p2)
        )

        # Check if there are any intersections
        if not intersections or len(intersections) < 3:
            # No intersections or invalid result
            return None

        # Create a ray object with Point objects for geometry functions
        ray_line = geometry.line(ray_p1, ray_p2)

        # Find nearest valid intersection on the arc. A root at the ray's own
        # start (a ray that has just entered or left through this arc) is
        # skipped here, root by root, as _process_arc_segment does: returning
        # it as "the nearest" would make check_ray_intersects discard it as
        # too short and lose the other root -- the arc's far side, where the
        # ray really leaves. Whether that start root counts as on the ray is
        # decided by rounding, so the loss came and went with the coordinates.
        nearest = None
        min_dist_sq = float('inf')
        min_seg_len_sq = MIN_RAY_SEGMENT_LENGTH ** 2 * self.scene.length_scale ** 2

        for intersection in [intersections[1], intersections[2]]:
            if self._point_is_on_arc(intersection, center, p1, p2, p3):
                if geometry.intersection_is_on_ray(intersection, ray_line):
                    dist_sq = geometry.distance_squared(ray_p1, intersection)
                    if min_seg_len_sq < dist_sq < min_dist_sq:
                        min_dist_sq = dist_sq
                        nearest = intersection

        return nearest

    def _point_is_on_arc(self, point, center, p1, p2, p3):
        """
        Check if a point is on the arc defined by p1→p3→p2.

        Args:
            point: Point to check.
            center: Center of the circle.
            p1: Start point of arc.
            p2: End point of arc.
            p3: Middle point defining the arc.

        Returns:
            True if point is on the arc.
        """
        # PYTHON-SPECIFIC (KW-CORE-06): the arc's own ends are on it. Upstream's test below
        # excludes them, so a ray through the joint of two arcs met neither and crossed the
        # glass untouched; it now meets the joint, a vertex hit (`_resolve_vertex_hit`).
        ends_sq = EDGE_DETECTION_THRESHOLD_SQUARED * self.scene.length_scale ** 2
        if geometry.distance_squared(point, p1) < ends_sq or geometry.distance_squared(point, p2) < ends_sq:
            return True
        # Check if the intersection point is actually part of the arc segment
        # This uses the logic from the JavaScript: the point should not be on the line p1-p2
        line_p1_p2 = geometry.line(p1, p2)
        line_p3_point = geometry.line(p3, point)
        test_intersection = geometry.lines_intersection(line_p1_p2, line_p3_point)

        return not geometry.intersection_is_on_segment(test_intersection, line_p3_point)

    def on_ray_incident(
        self,
        ray: 'Ray',
        ray_index: int,
        incident_point: Union['Point', Dict[str, float]],
        surface_merging_objs: Optional[List['BaseGlass']] = None,
        verbose: int = 0
    ) -> Optional[Dict[str, Any]]:
        """
        Handle ray incidence on the glass.

        Args:
            ray: The incident ray.
            ray_index: Index of the ray.
            incident_point: The point where the ray hits the glass.
            surface_merging_objs: List of glass objects to merge with.
            verbose: Verbosity level (0=silent, 1=verbose, 2=debug)

        Returns:
            Dict with ray behavior (refracted, reflected, or absorbed).
        """
        if verbose >= 1:
            print("\n=== GLASS on_ray_incident CALLED ===")
            print(f"  Ray: p1=({ray.p1['x'] if isinstance(ray.p1, dict) else ray.p1.x:.4f}, {ray.p1['y'] if isinstance(ray.p1, dict) else ray.p1.y:.4f})")
            print(f"  Ray: p2=({ray.p2['x'] if isinstance(ray.p2, dict) else ray.p2.x:.4f}, {ray.p2['y'] if isinstance(ray.p2, dict) else ray.p2.y:.4f})")
            print(f"  surface_merging_objs: {len(surface_merging_objs) if surface_merging_objs else 0} objects")

        if self.notDone:
            return None

        # NOTE: No offset workaround needed! The JavaScript version doesn't have it.
        # Self-intersection is already prevented by MIN_RAY_SEGMENT_LENGTH checks
        # in both check_ray_intersects() and get_incident_data().
        incident_data = self.get_incident_data(ray, verbose=verbose)

        # If there's no intersection point, return None (ray doesn't intersect)
        if incident_data['s_point'] is None:
            if verbose >= 1:
                print("  No intersection found, returning None")
            return None

        incident_type = incident_data['incident_type']
        if verbose >= 1:
            print(f"  incident_type={incident_type}")

        if incident_type == 1:
            # From inside to outside
            n1 = self.get_ref_index_at(incident_point, ray)
            if verbose >= 1:
                print(f"  Inside to outside, n1={n1:.4f}")
        elif incident_type == -1:
            # From outside to inside
            n1 = 1 / self.get_ref_index_at(incident_point, ray)
            if verbose >= 1:
                print(f"  Outside to inside, n1={n1:.4f}")
        elif incident_type == 0:
            # Equivalent to not intersecting (e.g., overlapping interfaces)
            n1 = 1
            if verbose >= 1:
                print("  Overlapping surfaces, n1=1")
        else:
            # Undefined behavior (e.g., incident on edge point)
            if verbose >= 1:
                print(f"  Undefined behavior (incident_type={incident_type}), absorbing")
            # PYTHON-SPECIFIC (KW-CORE-06): say why, so the simulator can report it
            return {
                'isAbsorbed': True,
                'isUndefinedBehavior': True,
                'undefinedReason': incident_data.get('vertex_reason', 'incident on an edge point'),
            }

        # PYTHON-SPECIFIC: with hit records on, the edge hit (the path entry it starts at), so a
        # path's faces can be named (functional labels, finishes)
        if getattr(ray, 'record_surface_hits', False):
            ray.hit_edge_index = incident_data.get('edge_index')

        # PYTHON-SPECIFIC (KW-CORE-06): a vertex hit resolved by its probes is traced, and marked
        if incident_data.get('vertex_kink_deg') is not None:
            ray.hit_vertex_kink_deg = incident_data['vertex_kink_deg']

        # PYTHON-SPECIFIC: scatter in the glass's bulk (``bulk_scatter``, e.g. haze): a segment that
        # ends on the boundary from inside loses its share, re-emitted as rays of its own.
        bulk = getattr(self, 'bulk_scatter', None)
        extra = bulk.emit(self, ray, incident_point) if (bulk is not None and incident_type == 1) else []
        result = self._face_interaction(ray, ray_index, incident_point, incident_data, incident_type, n1,
                                        surface_merging_objs, verbose)
        return self._with_extra_rays(result, ray, extra)

    def _face_interaction(self, ray, ray_index, incident_point, incident_data, incident_type, n1,
                          surface_merging_objs, verbose):
        """What the edge does with the ray: its coating or finish, else refraction (upstream's)."""
        # PYTHON-SPECIFIC: a mirror-coated edge reflects, from either side, at its exact
        # normal, with no Fresnel split and no refraction: the glass handles its own
        # coating, so no separate mirror object lies on the edge (one would tie with it).
        if incident_type in (1, -1) and self.edge_reflects(incident_data.get('edge_index')):
            return self._reflect_at(ray, incident_point, incident_data['normal'])

        # PYTHON-SPECIFIC: a surface finish on the edge (``edge_finish``): black paint absorbs,
        # a ground face scatters, an AR coating lowers the Fresnel reflection; a finish object
        # (one with a ``scatter`` method, e.g. a Harvey scatterer) does what it does.
        finish = self.edge_finish(incident_data.get('edge_index')) if incident_type in (1, -1) else None
        if finish == 'black':
            self._record_hit(ray, incident_point, incident_data['normal'])
            return {'newRays': [], 'isAbsorbed': True}
        if finish == 'ground':
            return self._scatter_at(ray, incident_point, incident_data['normal'], n1)
        if finish is not None and not isinstance(finish, str):
            return finish.scatter(self, ray, ray_index, incident_point, incident_data['normal'], n1,
                                  surface_merging_objs, verbose=verbose)

        body_merging_obj = ray.body_merging_obj if hasattr(ray, 'body_merging_obj') else None
        return self.refract(
            ray, ray_index, incident_point, incident_data['normal'],
            n1, surface_merging_objs, body_merging_obj, verbose=verbose,
            reflect_scale=self.AR_REFLECT_SCALE if finish == 'ar' else 1.0
        )

    @staticmethod
    def _with_extra_rays(result, ray, extra):
        """PYTHON-SPECIFIC: ``result`` with ``extra`` rays added. A ray changed in place (``None``: a
        TIR, a coated edge) goes on as a new ray of its own beside them."""
        if not extra:
            return result
        if result is None:
            on = geometry.line(geometry.point(*_pxy(ray.p1)), geometry.point(*_pxy(ray.p2)))
            for attr in ('brightness_s', 'brightness_p', 'wavelength', 'medium_index', 'gap',
                         'body_merging_obj', 'is_tir_result', 'tir_count'):
                if hasattr(ray, attr):
                    setattr(on, attr, getattr(ray, attr))
            on.interaction_type = 'tir' if getattr(ray, 'is_tir_result', False) else 'reflect'
            return {'newRays': [on] + list(extra)}
        result.setdefault('newRays', [])
        result['newRays'] = list(result['newRays']) + list(extra)
        return result

    # =====================================================================================
    # PYTHON-SPECIFIC: surface finishes. An edge can be AR-coated, painted black or ground
    # (roughened), as a moulded part's faces are to control stray light (Schaub et al., Molded
    # Optics, section 3.5.6). The finish is the glass's own, keyed by the path entry its edge
    # starts at, as a mirror coating is; it is not written to a scene file.
    # =====================================================================================

    #: The finishes an edge can have by name; a finish object with a ``scatter`` method is also one
    #: (``optical_elements/manufacturing/finishes.py``).
    FINISHES = ('ar', 'black', 'ground')

    #: An AR coating's reflectance over the bare surface's: Schaub section 3.5.6.1 models a visible AR
    #: coating as 99 % transmission against 96 % uncoated, 1 % reflected against 4 %.
    AR_REFLECT_SCALE = 0.25

    #: Rays a ground face scatters into, on each side.
    GROUND_RAYS = 9

    def edge_finish(self, edge_index: Optional[int]) -> Any:
        """PYTHON-SPECIFIC: the finish of the edge starting at path entry ``edge_index``
        (``'ar'``, ``'black'``, ``'ground'``, or an object with a ``scatter`` method, such as
        ``optical_elements.manufacturing.finishes.HarveyFinish``), or None for a bare polished edge."""
        finishes = getattr(self, 'edge_finishes', None)
        if not finishes or edge_index is None:
            return None
        return finishes.get(edge_index)

    def _record_hit(self, ray: 'Ray', incident_point: Union['Point', Dict[str, float]],
                    normal: Union['Point', Dict[str, float]]) -> None:
        """PYTHON-SPECIFIC: record the hit on the ray, as the other interactions do."""
        if not getattr(ray, 'record_surface_hits', False):
            return
        px = incident_point['x'] if isinstance(incident_point, dict) else incident_point.x
        py = incident_point['y'] if isinstance(incident_point, dict) else incident_point.y
        nx = normal['x'] if isinstance(normal, dict) else normal.x
        ny = normal['y'] if isinstance(normal, dict) else normal.y
        p1x = ray.p1['x'] if isinstance(ray.p1, dict) else ray.p1.x
        p1y = ray.p1['y'] if isinstance(ray.p1, dict) else ray.p1.y
        dx, dy = px - p1x, py - p1y
        nlen, dlen = math.hypot(nx, ny), math.hypot(dx, dy)
        ray.hit_surface_uuid = self._uuid
        ray.hit_point = {'x': px, 'y': py}
        ray.hit_normal = {'x': nx / nlen, 'y': ny / nlen}
        ray.incident_angle = (math.acos(max(-1.0, min(1.0, abs(dx * nx + dy * ny) / (nlen * dlen))))
                              if dlen > 0 else 0.0)

    def _scatter_at(self, ray: 'Ray', incident_point: Union['Point', Dict[str, float]],
                    normal: Union['Point', Dict[str, float]], n1: float) -> Dict[str, Any]:
        """PYTHON-SPECIFIC: a ground (roughened) face. The share that crosses is an isotropic
        diffuser's estimate [assumed]: (1 - R0) of it from the lower index, (1 - R0) / n² from
        the higher, R0 the normal Fresnel reflectance of the index ratio n. It is scattered,
        Lambertian, into ``GROUND_RAYS`` directions at equal angles with cosine weights. The rest
        goes back as one ray along the face's normal [assumed]: scattered back as a fan, it would
        meet the face again and branch without end."""
        self._record_hit(ray, incident_point, normal)
        px = incident_point['x'] if isinstance(incident_point, dict) else incident_point.x
        py = incident_point['y'] if isinstance(incident_point, dict) else incident_point.y
        nx = normal['x'] if isinstance(normal, dict) else normal.x
        ny = normal['y'] if isinstance(normal, dict) else normal.y
        p1x = ray.p1['x'] if isinstance(ray.p1, dict) else ray.p1.x
        p1y = ray.p1['y'] if isinstance(ray.p1, dict) else ray.p1.y
        nlen = math.hypot(nx, ny)
        nx, ny = nx / nlen, ny / nlen
        if (px - p1x) * nx + (py - p1y) * ny < 0:          # n along the ray: towards the far side
            nx, ny = -nx, -ny
        r0 = ((n1 - 1.0) / (n1 + 1.0)) ** 2
        crossing = (1.0 - r0) / (n1 * n1 if n1 > 1.0 else 1.0)
        k = self.GROUND_RAYS
        angles = [(j + 0.5) / k * math.pi - math.pi / 2.0 for j in range(k)]
        weights = [math.cos(a) for a in angles]
        total = sum(weights)
        medium = getattr(ray, 'medium_index', 1.0)
        threshold = self.scene.get_min_brightness_threshold()
        new_rays = []
        for side, share, index, fan in ((1.0, crossing, medium / n1, zip(angles, weights)),
                                        (-1.0, 1.0 - crossing, medium, [(0.0, total)])):
            bx, by = side * nx, side * ny
            for a, w in fan:
                c, s = math.cos(a), math.sin(a)
                dx, dy = bx * c - by * s, bx * s + by * c
                out = geometry.line(geometry.point(px, py), geometry.point(px + dx, py + dy))
                out.brightness_s = ray.brightness_s * share * w / total
                out.brightness_p = ray.brightness_p * share * w / total
                out.wavelength = ray.wavelength
                out.medium_index = index
                out.gap = True
                out.interaction_type = 'scatter'
                if out.brightness_s + out.brightness_p > threshold:
                    new_rays.append(out)
        return {'newRays': new_rays, 'isAbsorbed': True}

    def edge_reflects(self, edge_index: Optional[int]) -> bool:
        """PYTHON-SPECIFIC: whether the edge starting at path index ``edge_index`` is
        mirror-coated. Plain glass has no coated edge; an element whose edges carry
        mechanisms (``BasePrism``) overrides this."""
        return False

    def _reflect_at(self, ray: 'Ray', incident_point: Union['Point', Dict[str, float]],
                    normal: Union['Point', Dict[str, float]]) -> None:
        """PYTHON-SPECIFIC: reflect ``ray`` in place about ``normal`` at ``incident_point``,
        as a perfect mirror: the direction d becomes d - 2 (d.n) n, the brightness unchanged.
        The hit is recorded as the glass's other interactions are."""
        px = incident_point['x'] if isinstance(incident_point, dict) else incident_point.x
        py = incident_point['y'] if isinstance(incident_point, dict) else incident_point.y
        nx = normal['x'] if isinstance(normal, dict) else normal.x
        ny = normal['y'] if isinstance(normal, dict) else normal.y
        p1x = ray.p1['x'] if isinstance(ray.p1, dict) else ray.p1.x
        p1y = ray.p1['y'] if isinstance(ray.p1, dict) else ray.p1.y
        dx, dy = px - p1x, py - p1y
        nlen, dlen = math.hypot(nx, ny), math.hypot(dx, dy)
        nx, ny = nx / nlen, ny / nlen
        dot = dx * nx + dy * ny
        if getattr(ray, 'record_surface_hits', False):
            ray.hit_surface_uuid = self._uuid
            ray.hit_point = {'x': px, 'y': py}
            ray.hit_normal = {'x': nx, 'y': ny}
            ray.incident_angle = math.acos(max(-1.0, min(1.0, abs(dot) / dlen))) if dlen > 0 else 0.0
        ray.p1 = {'x': px, 'y': py}
        ray.p2 = {'x': px + dx - 2.0 * dot * nx, 'y': py + dy - 2.0 * dot * ny}
        return None

    def get_incident_type(self, ray: 'Ray') -> float:
        """
        Get the incident type for a ray.

        Args:
            ray: The ray.

        Returns:
            Incident type: 1 (inside to outside), -1 (outside to inside),
            0 (overlapping surfaces), or NaN (edge incident).
        """
        incident_data = self.get_incident_data(ray, verbose=0)
        # If there's no intersection point, return 0 (no intersection)
        if incident_data['s_point'] is None:
            return 0
        return incident_data['incident_type']

    def get_incident_data(self, ray: 'Ray', verbose: int = 0) -> Dict[str, Any]:
        """
        Get detailed incident data for a ray.

        This method determines:
        - The intersection point
        - The surface normal at the intersection
        - The incident type (inside/outside/edge)

        Args:
            ray: The ray to analyze.

        Returns:
            Dict with keys: s_point, normal, incident_type
        """
        if not self.path:
            return {'s_point': None, 'normal': {'x': 0, 'y': 0}, 'incident_type': 0}

        min_distance_sq = float('inf')
        nearest_point = None
        normal_x = 0
        normal_y = 0
        near_edge = False
        surface_multiplicity = 1
        nearest_edge = None  # PYTHON-SPECIFIC: which edge, for a mirror-coated one

        # Convert ray points to Point objects if they're dicts
        ray_p1 = geometry.point(ray.p1['x'], ray.p1['y']) if isinstance(ray.p1, dict) else ray.p1
        ray_p2 = geometry.point(ray.p2['x'], ray.p2['y']) if isinstance(ray.p2, dict) else ray.p2

        # Create a test ray with slight perturbation for inside/outside test
        ray2 = geometry.line(
            ray_p1,
            geometry.point(
                ray_p2.x + self.scene.rng() * 1e-5,
                ray_p2.y + self.scene.rng() * 1e-5
            )
        )
        ray_intersect_count = 0

        # Check each segment
        for i in range(len(self.path)):
            segment_data = self._get_segment_incident_data(ray, ray2, i)

            if segment_data['point']:
                if (nearest_point and
                    geometry.distance_squared(segment_data['point'], nearest_point) <
                    MIN_RAY_SEGMENT_LENGTH ** 2 * self.scene.length_scale ** 2):
                    # Self surface merging
                    surface_multiplicity += 1
                elif segment_data['distance_sq'] < min_distance_sq:
                    min_distance_sq = segment_data['distance_sq']
                    nearest_point = segment_data['point']
                    normal_x = segment_data['normal_x']
                    normal_y = segment_data['normal_y']
                    near_edge = segment_data['near_edge']
                    surface_multiplicity = 1
                    nearest_edge = i

            ray_intersect_count += segment_data['ray2_intersect_count']

        # PYTHON-SPECIFIC (KW-CORE-06): a vertex hit is probed on either side; a smooth joint or a
        # shallow kink is traced with the bisector normal, a true corner stays undefined (below).
        vertex = None
        if near_edge and nearest_point is not None and not getattr(self, '_probing_vertex', False):
            vertex = self._resolve_vertex_hit(ray, nearest_point)
            if vertex.get('normal') is not None:
                near_edge = False
                normal_x, normal_y = vertex['normal']

        # Determine incident type
        if near_edge:
            incident_type = float('nan')  # Incident on an edge point
        elif vertex is not None:
            incident_type = vertex['incident_type']
        elif surface_multiplicity % 2 == 0:
            incident_type = 0  # Overlapping surfaces
        elif ray_intersect_count % 2 == 1:
            incident_type = 1  # From inside to outside
        else:
            incident_type = -1  # From outside to inside

        # DEBUG: Print incident type calculation details
        if verbose >= 2 and (surface_multiplicity != 1 or ray_intersect_count != 0):
            print(f"DEBUG get_incident_data: surface_multiplicity={surface_multiplicity}, ray_intersect_count={ray_intersect_count}, incident_type={incident_type}, ray.p1=({ray.p1.x if hasattr(ray.p1, 'x') else ray.p1['x']:.2f}, {ray.p1.y if hasattr(ray.p1, 'y') else ray.p1['y']:.2f})")

        if verbose >= 2 and nearest_point is None:
            print(f"DEBUG get_incident_data: nearest_point is None! ray.p1=({ray.p1.x if hasattr(ray.p1, 'x') else ray.p1['x']:.2f}, {ray.p1.y if hasattr(ray.p1, 'y') else ray.p1['y']:.2f}), min_distance_sq={min_distance_sq}")

        out = {
            's_point': nearest_point,
            'normal': {'x': normal_x, 'y': normal_y},
            'incident_type': incident_type,
            'edge_index': nearest_edge,
        }
        if vertex is not None:
            out['vertex_kink_deg'] = vertex.get('kink_deg')
            out['vertex_reason'] = vertex.get('reason')
            if vertex.get('normal') is not None:
                out['edge_index'] = vertex['edge_index']
        return out

    def _resolve_vertex_hit(self, ray: 'Ray', vertex: 'Point') -> Dict[str, Any]:
        """PYTHON-SPECIFIC (KW-CORE-06): how a ray meeting the outline at a vertex is traced.

        Upstream absorbs every hit within ``EDGE_DETECTION_THRESHOLD`` of a vertex, where the
        normal is taken to be undefined. It is defined wherever the two edges join smoothly, and
        nearly so where a polyline approximates a curve. Two probe rays, the ray shifted by
        ``VERTEX_PROBE_OFFSET`` (times ``length_scale``) to either side, meet the two edges just
        off the vertex. If both meet the glass the same way (both entering or both leaving) and
        their normals differ by at most ``VERTEX_KINK_MAX_DEG``, the ray is traced at the vertex
        with the bisector of the two normals (the limit of an infinitesimal rounding, taken at its
        middle). Otherwise the vertex is a true corner and stays undefined.

        Returns:
            ``{'normal', 'incident_type', 'kink_deg', 'edge_index', 'reason'}``; ``normal`` is None
            when the hit stays undefined, ``reason`` then saying why.
        """
        p1 = ray.p1 if isinstance(ray.p1, dict) else {'x': ray.p1.x, 'y': ray.p1.y}
        p2 = ray.p2 if isinstance(ray.p2, dict) else {'x': ray.p2.x, 'y': ray.p2.y}
        dx, dy = p2['x'] - p1['x'], p2['y'] - p1['y']
        length = math.hypot(dx, dy)
        if length == 0:
            return {'normal': None, 'kink_deg': None, 'reason': 'incident on an edge point (a ray of no length)'}
        ux, uy = dx / length, dy / length
        offset = VERTEX_PROBE_OFFSET * self.scene.length_scale
        probes = []
        self._probing_vertex = True
        try:
            for side in (1.0, -1.0):
                sx, sy = -uy * offset * side, ux * offset * side
                probe = type('ProbeRay', (), {})()
                probe.p1 = {'x': p1['x'] + sx, 'y': p1['y'] + sy}
                probe.p2 = {'x': p2['x'] + sx, 'y': p2['y'] + sy}
                probes.append(self.get_incident_data(probe))
        finally:
            self._probing_vertex = False
        far = 1e3 * offset
        for d in probes:
            pt = d['s_point']
            if (pt is None or d['incident_type'] not in (1, -1)
                    or math.hypot(pt.x - vertex.x, pt.y - vertex.y) > far):
                return {'normal': None, 'kink_deg': None,
                        'reason': 'incident on an outline vertex (a corner: the light on its two sides meets '
                                  'the glass differently)'}
        if probes[0]['incident_type'] != probes[1]['incident_type']:
            return {'normal': None, 'kink_deg': None,
                    'reason': 'incident on an outline vertex (a corner: one side enters, the other leaves)'}
        normals = []
        for d in probes:
            nx, ny = d['normal']['x'], d['normal']['y']
            nlen = math.hypot(nx, ny)
            if nlen == 0:
                return {'normal': None, 'kink_deg': None, 'reason': 'incident on an outline vertex (no normal)'}
            normals.append((nx / nlen, ny / nlen))
        (ax, ay), (bx, by) = normals
        kink = math.degrees(math.acos(max(-1.0, min(1.0, ax * bx + ay * by))))
        if kink > VERTEX_KINK_MAX_DEG:
            return {'normal': None, 'kink_deg': kink,
                    'reason': f'incident on an outline corner (the edges turn by {kink:.3g} degrees there, more '
                              f'than {VERTEX_KINK_MAX_DEG:g})'}
        mx, my = ax + bx, ay + by
        mlen = math.hypot(mx, my)
        return {'normal': (mx / mlen, my / mlen), 'incident_type': probes[0]['incident_type'], 'kink_deg': kink,
                'edge_index': probes[0]['edge_index'], 'reason': None}

    def _get_segment_incident_data(self, ray, ray2, i):
        """
        Get incident data for a single segment.

        Args:
            ray: The main ray.
            ray2: The test ray for inside/outside determination.
            i: Segment index.

        Returns:
            Dict with segment incident data.
        """
        next_i = (i + 1) % len(self.path)
        next_next_i = (i + 2) % len(self.path)

        result = {
            'point': None,
            'distance_sq': float('inf'),
            'normal_x': 0,
            'normal_y': 0,
            'near_edge': False,
            'ray2_intersect_count': 0
        }

        if self.path[i].get('curve') and not self.path[i].get('arc'):
            self._refuse_curve(i)
        elif self.path[next_i].get('arc') and not self.path[i].get('arc'):
            # Circular arc
            self._process_arc_segment(ray, ray2, i, next_i, next_next_i, result)
        elif not self.path[next_i].get('arc') and not self.path[i].get('arc'):
            # Line segment
            self._process_line_segment(ray, ray2, i, next_i, result)

        return result

    def _process_line_segment(self, ray, ray2, i, next_i, result):
        """Process a line segment for incident data."""
        p1 = self.path[i]
        p2 = self.path[next_i]

        # Convert ray points to Point objects if they're dicts
        ray_p1 = geometry.point(ray.p1['x'], ray.p1['y']) if isinstance(ray.p1, dict) else ray.p1
        ray_p2 = geometry.point(ray.p2['x'], ray.p2['y']) if isinstance(ray.p2, dict) else ray.p2

        # Check main ray intersection
        rp = geometry.lines_intersection(
            geometry.line(ray_p1, ray_p2),
            geometry.line(geometry.point(p1['x'], p1['y']), geometry.point(p2['x'], p2['y']))
        )

        seg_line = geometry.line(geometry.point(p1['x'], p1['y']), geometry.point(p2['x'], p2['y']))
        ray_line = geometry.line(ray_p1, ray_p2)
        min_seg_len_sq = MIN_RAY_SEGMENT_LENGTH ** 2 * self.scene.length_scale ** 2

        if (geometry.intersection_is_on_segment(rp, seg_line) and
            geometry.intersection_is_on_ray(rp, ray_line) and
            geometry.distance_squared(ray_p1, rp) > min_seg_len_sq):

            result['point'] = rp
            result['distance_sq'] = geometry.distance_squared(ray_p1, rp)

            # Calculate normal
            dx = p2['x'] - p1['x']
            dy = p2['y'] - p1['y']
            rdot = (ray_p2.x - ray_p1.x) * dx + (ray_p2.y - ray_p1.y) * dy
            ssq = dx * dx + dy * dy

            result['normal_x'] = rdot * dx - ssq * (ray_p2.x - ray_p1.x)
            result['normal_y'] = rdot * dy - ssq * (ray_p2.y - ray_p1.y)

            # Check if near edge (use smaller threshold for actual vertex hits)
            edge_threshold_sq = EDGE_DETECTION_THRESHOLD_SQUARED * self.scene.length_scale ** 2
            if (geometry.distance_squared(rp, geometry.point(p1['x'], p1['y'])) < edge_threshold_sq or
                geometry.distance_squared(rp, geometry.point(p2['x'], p2['y'])) < edge_threshold_sq):
                result['near_edge'] = True

        # Check test ray intersection for inside/outside determination
        rp2 = geometry.lines_intersection(
            geometry.line(ray2.p1, ray2.p2),
            geometry.line(geometry.point(p1['x'], p1['y']), geometry.point(p2['x'], p2['y']))
        )

        if (geometry.intersection_is_on_segment(rp2, seg_line) and
            geometry.intersection_is_on_ray(rp2, ray2) and
            geometry.distance_squared(ray2.p1, rp2) > min_seg_len_sq):
            result['ray2_intersect_count'] = 1

    def _process_arc_segment(self, ray, ray2, i, mid_i, next_i, result):
        """Process a circular arc segment for incident data."""
        p1 = geometry.point(self.path[i]['x'], self.path[i]['y'])
        p2 = geometry.point(self.path[next_i]['x'], self.path[next_i]['y'])
        p3 = geometry.point(self.path[mid_i]['x'], self.path[mid_i]['y'])

        # Convert ray points to Point objects if they're dicts
        ray_p1 = geometry.point(ray.p1['x'], ray.p1['y']) if isinstance(ray.p1, dict) else ray.p1
        ray_p2 = geometry.point(ray.p2['x'], ray.p2['y']) if isinstance(ray.p2, dict) else ray.p2

        center = geometry.lines_intersection(
            geometry.perpendicular_bisector(geometry.line(p1, p3)),
            geometry.perpendicular_bisector(geometry.line(p2, p3))
        )

        if not (math.isfinite(center.x) and math.isfinite(center.y)):
            # Collinear - treat as line segment
            self._process_line_segment(ray, ray2, i, next_i, result)
            return

        # Find intersections with circle
        rp_temp = geometry.line_circle_intersections(
            geometry.line(ray_p1, ray_p2),
            geometry.circle(center, p2)
        )
        rp2_temp = geometry.line_circle_intersections(
            geometry.line(ray2.p1, ray2.p2),
            geometry.circle(center, p2)
        )

        # Check if there are any intersections
        if not rp_temp or len(rp_temp) < 3:
            return

        ray_line = geometry.line(ray_p1, ray_p2)
        min_seg_len_sq = MIN_RAY_SEGMENT_LENGTH ** 2 * self.scene.length_scale ** 2

        # Check both intersection points
        for ii in [1, 2]:
            rp = rp_temp[ii]
            if (self._point_is_on_arc(rp, center, p1, p2, p3) and
                geometry.intersection_is_on_ray(rp, ray_line) and
                geometry.distance_squared(ray_p1, rp) > min_seg_len_sq):

                dist_sq = geometry.distance_squared(ray_p1, rp)
                if dist_sq < result['distance_sq']:
                    result['point'] = rp
                    result['distance_sq'] = dist_sq

                    # Determine normal direction based on ray direction relative to arc
                    other_ii = 2 if ii == 1 else 1
                    rp_other = rp_temp[other_ii]
                    dist_sq_other = geometry.distance_squared(ray_p1, rp_other)

                    if (geometry.intersection_is_on_ray(rp_other, ray_line) and
                        dist_sq < dist_sq_other):
                        # From outside to inside
                        result['normal_x'] = rp.x - center.x
                        result['normal_y'] = rp.y - center.y
                    else:
                        # From inside to outside
                        result['normal_x'] = center.x - rp.x
                        result['normal_y'] = center.y - rp.y

                    # Check if near edge (use smaller threshold for actual vertex hits)
                    edge_threshold_sq = EDGE_DETECTION_THRESHOLD_SQUARED * self.scene.length_scale ** 2
                    if (geometry.distance_squared(rp, p1) < edge_threshold_sq or
                        geometry.distance_squared(rp, p2) < edge_threshold_sq):
                        result['near_edge'] = True

            # Check test ray
            rp2 = rp2_temp[ii]
            if (self._point_is_on_arc(rp2, center, p1, p2, p3) and
                geometry.intersection_is_on_ray(rp2, ray2) and
                geometry.distance_squared(ray2.p1, rp2) > min_seg_len_sq):
                result['ray2_intersect_count'] += 1


# Example usage and testing
if __name__ == "__main__":
    print("Testing Glass class...\n")

    # Mock scene
    class MockScene:
        def __init__(self):
            self.error = None
            self.simulate_colors = False
            self.length_scale = 1.0
            self._rng_counter = 0

        def rng(self):
            """Simple random number generator for testing."""
            self._rng_counter += 1
            return (self._rng_counter * 0.123456789) % 1.0

    # Test 1: Create a simple triangular prism
    print("Test 1: Triangular prism")
    scene = MockScene()
    prism = Glass(scene, {
        'path': [
            {'x': 0, 'y': 0, 'arc': False},
            {'x': 100, 'y': 0, 'arc': False},
            {'x': 50, 'y': 86.6, 'arc': False}  # Equilateral triangle
        ],
        'notDone': False,
        'refIndex': 1.5,
        'cauchyB': 0.004
    })

    print(f"  Number of points: {len(prism.path)}")
    print(f"  Refractive index: {prism.refIndex}")
    print(f"  Construction complete: {not prism.notDone}")

    center = prism.get_default_center()
    print(f"  Geometric center: ({center['x']:.1f}, {center['y']:.1f})")

    # Test 2: Transformations
    print("\nTest 2: Transformations")
    prism_test = Glass(scene, {
        'path': [
            {'x': 0, 'y': 0, 'arc': False},
            {'x': 10, 'y': 0, 'arc': False},
            {'x': 10, 'y': 10, 'arc': False},
            {'x': 0, 'y': 10, 'arc': False}
        ],
        'notDone': False,
        'refIndex': 1.5
    })

    print("  Initial path:")
    for i, p in enumerate(prism_test.path):
        print(f"    Point {i}: ({p['x']}, {p['y']})")

    # Move
    prism_test.move(5, 5)
    print("  After move(5, 5):")
    for i, p in enumerate(prism_test.path):
        print(f"    Point {i}: ({p['x']}, {p['y']})")

    # Test 3: Ray intersection with simple rectangle
    print("\nTest 3: Ray intersection")
    rect_glass = Glass(scene, {
        'path': [
            {'x': 10, 'y': 10, 'arc': False},
            {'x': 20, 'y': 10, 'arc': False},
            {'x': 20, 'y': 20, 'arc': False},
            {'x': 10, 'y': 20, 'arc': False}
        ],
        'notDone': False,
        'refIndex': 1.5
    })

    # Create a mock ray
    class MockRay:
        def __init__(self, p1, p2):
            self.p1 = geometry.point(p1['x'], p1['y'])
            self.p2 = geometry.point(p2['x'], p2['y'])

    ray = MockRay({'x': 0, 'y': 15}, {'x': 30, 'y': 15})
    intersection = rect_glass.check_ray_intersects(ray)

    if intersection:
        print(f"  Ray intersects at: ({intersection.x:.2f}, {intersection.y:.2f})")
    else:
        print("  No intersection found")

    # Test 4: Scale
    print("\nTest 4: Scale transformation")
    prism_scale = Glass(scene, {
        'path': [
            {'x': 0, 'y': 0, 'arc': False},
            {'x': 10, 'y': 0, 'arc': False},
            {'x': 5, 'y': 10, 'arc': False}
        ],
        'notDone': False
    })

    print("  Before scale:")
    for i, p in enumerate(prism_scale.path):
        print(f"    Point {i}: ({p['x']}, {p['y']})")

    prism_scale.scale(2.0)
    print("  After scale(2.0):")
    for i, p in enumerate(prism_scale.path):
        print(f"    Point {i}: ({p['x']:.1f}, {p['y']:.1f})")

    # Test 5: Rotate
    print("\nTest 5: Rotation transformation")
    prism_rotate = Glass(scene, {
        'path': [
            {'x': 10, 'y': 0, 'arc': False},
            {'x': 20, 'y': 0, 'arc': False},
            {'x': 15, 'y': 10, 'arc': False}
        ],
        'notDone': False
    })

    center_before = prism_rotate.get_default_center()
    print(f"  Center before: ({center_before['x']:.1f}, {center_before['y']:.1f})")

    prism_rotate.rotate(math.pi / 2)  # 90 degrees
    print("  After 90° rotation:")
    for i, p in enumerate(prism_rotate.path):
        print(f"    Point {i}: ({p['x']:.1f}, {p['y']:.1f})")

    center_after = prism_rotate.get_default_center()
    print(f"  Center after: ({center_after['x']:.1f}, {center_after['y']:.1f})")
    print(f"  Center preserved: {abs(center_before['x'] - center_after['x']) < 0.1 and abs(center_before['y'] - center_after['y']) < 0.1}")

    print("\nGlass test completed successfully!")
