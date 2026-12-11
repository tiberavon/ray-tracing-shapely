"""
Python-specific module: phase space -- the region of it some rays cover, and its area, their etendue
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
The etendue of some rays: the region of phase space they cover
===============================================================================
In 2D a ray crossing a line is a point (x, p) of its phase space: x along the
line, p = n sin(theta), theta from the line's normal (`analysis.dilution`
draws the same plane). The area the rays cover there is the beam's etendue
where it crosses the line, a length. A lossless optic keeps it: it makes the
region narrower and taller, or bends it, but its area stays (Chaves,
Introduction to Nonimaging Optics, Ch. 4).

`covered` finds the region from the points. Not by their outer hull, which
counts the bays and the gaps: part of the way down a concentrator it reads
some 20 % too much. The points are joined into triangles (Delaunay), and those
with a side longer than `REACH` times the usual distance to the
`NEIGHBOURS`-th nearest point are left out, as spanning a gap. Distances are
taken with x and p each scaled to its own range.

- **What it reads low.** The region ends at the outermost rays, not at the
  half-step beyond them: some 7 % low for 1300 rays, 2 % for 20 000. Compared
  with one another, at places along one beam, areas are closer than that.
- **No area.** Rays along a curve in the plane have none: a collimated beam,
  or a point source's.
- **Weight.** Every ray counts the same however weak. Leave out first those
  too weak to matter: a faint reflection widens the region as a bright ray does.
===============================================================================
"""

from __future__ import annotations

from typing import Any

import numpy as np

#: Which nearest point tells how far apart the points are.
NEIGHBOURS = 16
#: How many times that distance a triangle's side may be.
REACH = 3.0
#: More points than this are thinned out.
MOST_POINTS = 3000
#: A range of x or p below this is none: the rays are on a line.
_FLAT = 1e-6


def covered(points: Any) -> Any:
    """The region of the plane some points cover: a shapely polygon, or several; empty for points on a line.

    Args:
        points: An N x 2 array: each ray's place x along the line it crosses, and its p = n sin(theta).

    Returns:
        The region. Its ``area`` is the rays' etendue, in x's unit.
    """
    import shapely  # noqa: PLC0415
    from shapely.affinity import affine_transform  # noqa: PLC0415
    points = np.asarray(points, dtype=float).reshape(-1, 2)
    empty = shapely.Polygon()
    if len(points) < 3:
        return empty
    low, span = points.min(axis=0), np.ptp(points, axis=0)
    if span.min() < _FLAT:
        return empty
    at = np.unique(np.round((points - low) / span, 7), axis=0)
    if len(at) > MOST_POINTS:
        at = at[np.sort(np.random.default_rng(0).choice(len(at), MOST_POINTS, replace=False))]
    if len(at) < 3:
        return empty
    k = min(NEIGHBOURS, len(at) - 1)
    square = (at ** 2).sum(axis=1)
    apart = np.partition(np.maximum(square[:, None] + square[None, :] - 2.0 * at @ at.T, 0.0), k, axis=1)[:, k]
    reach = REACH * float(np.median(np.sqrt(apart)))
    triangles = np.array(shapely.get_parts(shapely.delaunay_triangles(shapely.MultiPoint(at))))
    if len(triangles) == 0:
        return empty
    corners = shapely.get_coordinates(triangles).reshape(-1, 4, 2)
    longest = np.sqrt((np.diff(corners, axis=1) ** 2).sum(axis=2)).max(axis=1)
    region = shapely.union_all(triangles[longest <= reach])
    return affine_transform(region, [span[0], 0.0, 0.0, span[1], low[0], low[1]])


__all__ = ["MOST_POINTS", "NEIGHBOURS", "REACH", "covered"]
