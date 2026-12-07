"""
Python-specific module: sms3d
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
SMS 3D -- free-form lenses designed by chains of rays in space (Chaves ch. 9)
===============================================================================
- ``vec3``: points with normals, Snell's law in vector form, wavefronts
  (a point or a plane) and the chain step at a fixed optical path.
- ``thin_edge3d``: the RR lens whose two faces meet on a thin edge
  (§9.11), the 2D thin-edge lens in its plane of symmetry.
- ``seeded3d``: the RR lens grown from a seed curve across its plane of
  symmetry (§9.9): ribs, then skin from a trial surface between the first
  two; the 2D centre-seeded chain in that plane.
- ``kohler3d``: Köhler channels cut into an SMS 3D lens (§12.6): the
  channels' edges by étendue in its plane of symmetry, each lenticulation a
  Cartesian oval surface containing one curve and sending a front's rays
  through another; a one-directional integrator.

The design is a cloud of points with normals on each face; a face for
tracing is fitted to it (``freeform.fit_height_field``).
===============================================================================
"""

from .kohler3d import (
    METHODS,
    ChannelEdges,
    IsoCurve,
    Kohler3DError,
    OvalPatch,
    SMSKohler3D,
    design_sms_kohler_3d,
    march_channel_edges,
    oval_patch,
)
from .seeded3d import GROWTH, SeedCurve, SeededLens3D, SeededLensError, design_seeded_lens_3d, symmetric_path
from .thin_edge3d import (
    ThinEdge3DError,
    ThinEdgeLens3D,
    chain_paths,
    design_thin_edge_lens_3d,
    edge_normals,
    edge_point,
    edge_tangent,
    path_difference,
)
from .vec3 import ChainError, Front3D, SMSPoint3D, chain_step, nrm, refract, refraction_normal

__all__ = [
    "GROWTH",
    "METHODS",
    "ChainError",
    "ChannelEdges",
    "Front3D",
    "IsoCurve",
    "Kohler3DError",
    "OvalPatch",
    "SMSKohler3D",
    "SMSPoint3D",
    "SeedCurve",
    "SeededLens3D",
    "SeededLensError",
    "ThinEdge3DError",
    "ThinEdgeLens3D",
    "chain_paths",
    "chain_step",
    "design_seeded_lens_3d",
    "design_sms_kohler_3d",
    "design_thin_edge_lens_3d",
    "edge_normals",
    "edge_point",
    "edge_tangent",
    "march_channel_edges",
    "nrm",
    "oval_patch",
    "path_difference",
    "refract",
    "refraction_normal",
    "symmetric_path",
]
