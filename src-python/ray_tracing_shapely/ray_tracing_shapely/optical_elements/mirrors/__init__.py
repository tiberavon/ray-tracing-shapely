"""
Python-specific module: mirrors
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

Exact curved mirrors: ConicMirror and its circle case CircularArcMirror, SplineMirror
on a curve through designed points and normals; the 2D mirrors a sheet
profile is the half-section of (mirrors_from_sheet_profile); and a reflector
in nested sections that slide for a zoom (NestedReflector, C-ZOOM-01); the edge-ray walls of a CPC and an
angle transformer as its sections (edge_ray_walls, C-ZOOM-02).
"""

from .conic import CircularArcMirror, ConicMirror, conic_sag, max_single_valued_s
from .nested_reflector import NestedReflector, NestingError, Placement, Section, sections_from_profile
from .edge_ray_walls import EdgeRayWall, angle_transformer_wall, cpc_wall
from .sheet_profile import mirrors_from_sheet_profile
from .spline import SplineMirror

__all__ = ["ConicMirror", "CircularArcMirror", "SplineMirror", "conic_sag", "max_single_valued_s", "mirrors_from_sheet_profile",
           "NestedReflector", "NestingError", "Placement", "Section", "sections_from_profile",
           "EdgeRayWall", "angle_transformer_wall", "cpc_wall"]


def __getattr__(name):
    if name == "ArcMirror":         # the old name of CircularArcMirror, with a warning
        from . import conic
        return conic.__getattr__(name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

