"""
Python-specific module: kohler patches 3d -- a separable Köhler plate's irradiance as a sum of lit patches, one per cell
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
PYTHON-SPECIFIC MODULE: kohler patches 3d
===============================================================================
The 3D form of `kohler_view.patch_prediction`, for a
`SeparableKohlerArray` of a `PeriodicKohlerLens` (its emitter and its
receiver both far away).

A lens of the entrance face makes a picture of the source on its partner of
the exit face: the **lit patch**, a rectangle, as bright as the source (L*).
The exit lens makes a picture of the entrance lens far away. So each point
of the patch shines over one window of directions, a rectangle of slopes,
the same for every point. At a point of a plane below, the part of the patch
that can be seen through that window is the patch cut by a rectangle; its
irradiance is L* times that rectangle's vector flux across the plane. The
plate's is the sum over its cells.

It is the plate with perfect lenses. A real one loses some light off its
cells' centre planes, so the sum is **returned with a traced map, never alone**
(`C-K3D-05`). The bridge traces it: `ray_tracing_shapely_optiland.kohler_patches`.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from .kohler_view import _channels, lit_part

#: A (low, high) pair.
Range = Tuple[float, float]


@dataclass(frozen=True)
class CellPatch:
    """One cell's lit patch.

    Attributes:
        cell: (i, j), from the left and the front, as `SeparableKohlerArray.cell_of`.
        x, y: The patch's ranges on the exit face.
        z: Its height: the middle of the exit lenticulations.
        window_x, window_y: The slopes dx/|dz| it shines over.
        share: The part of the exit lenticulation that is lit.
    """
    cell: Tuple[int, int]
    x: Range
    y: Range
    z: float
    window_x: Range
    window_y: Range
    share: float

    @property
    def corners(self) -> np.ndarray:
        """(4, 3), so that it emits down (-z)."""
        (a, b), (c, d) = self.x, self.y
        return np.array([[a, c, self.z], [a, d, self.z], [b, d, self.z], [b, c, self.z]])


def _axis(lens: Any, angles: Range) -> List[Dict[str, Any]]:
    """One section's cells, left to right: the lit range of each, its height, its share, its window."""
    if not hasattr(lens, "half_angle_deg"):
        raise ValueError("the patch sum is for a plate of PeriodicKohlerLens.for_beam, its source and its "
                         "receiver far away")
    lo, hi = (math.radians(float(a)) for a in angles)
    if not -0.5 * math.pi < lo < hi < 0.5 * math.pi:
        raise ValueError(f"the source's angles are (low, high) within 90 degrees, got {angles}")
    x0 = float(lens.axis_x)
    top = lens.march.channels[0].top[0].p[1]
    far = 1000.0 * float(lens.pitch) * float(lens.count)
    source = tuple((x0 - far * math.tan(a), top + far) for a in (lo, hi))     # light that goes towards +x
    lit = lit_part(lens, source)                                              # comes from the left
    slope = math.tan(math.radians(lens.half_angle_deg))
    rows = []
    for c in sorted(_channels(lens), key=lambda c: c.p1[0] + c.p2[0]):
        xs = [q[0][0] - x0 for q in c.bottom]
        zs = [q[0][1] for q in c.bottom]
        seg = lit[c.k]
        span = None if seg is None else tuple(sorted((seg[0][0] - x0, seg[1][0] - x0)))
        rows.append({"span": span, "z": 0.5 * (min(zs) + max(zs)), "window": (-slope, slope),
                     "share": 0.0 if span is None else (span[1] - span[0]) / (max(xs) - min(xs))})
    return rows


def cell_patches(array: Any, angles_x: Range, angles_y: Range) -> List[CellPatch]:
    """The lit patch of every cell of ``array`` that has one, under a far source.

    Args:
        array: A `SeparableKohlerArray` of `PeriodicKohlerLens.for_beam` sections, the light coming down.
        angles_x, angles_y: The source's light, (low, high) degrees from the axis towards +x and +y: every
            direction of the rectangle, over the whole plate, equally bright.

    Raises:
        ValueError: A lens not made by `for_beam`, or angles out of order.
    """
    out = []
    for i, a in enumerate(_axis(array.lens_x, angles_x)):
        for j, b in enumerate(_axis(array.lens_y, angles_y)):
            if a["span"] is None or b["span"] is None:
                continue
            out.append(CellPatch((i, j), a["span"], b["span"], 0.5 * (a["z"] + b["z"]), a["window"], b["window"],
                                 a["share"] * b["share"]))
    return out


def _rectangle_flux(x0: np.ndarray, x1: np.ndarray, y0: np.ndarray, y1: np.ndarray, h: float) -> np.ndarray:
    """The flux across a plane ``h`` from a rectangle parallel to it, from the plane's point at (0, 0), in
    units of L*: `polygon_vector_flux`'s normal component, many rectangles at once."""
    total = np.zeros(np.broadcast(x0, y0).shape)
    for x, sx in ((x1, 1.0), (x0, -1.0)):
        for y, sy in ((y1, 1.0), (y0, -1.0)):
            p, q = np.hypot(x, h), np.hypot(y, h)
            total = total + sx * sy * 0.5 * (x / p * np.arctan(y / p) + y / q * np.arctan(x / q))
    return total


@dataclass(frozen=True)
class PatchIrradiance:
    """The patch sum on a plane, with the traced irradiance (`C-K3D-05`: never one without the other).

    Attributes:
        x, y: The bins' centres.
        z: The plane's height.
        predicted, traced, noise: (len(y), len(x)), power per area; the noise is one standard error.
        lstar: The source's basic radiance.
        patches: The patches summed.

    Raises:
        ValueError: The traced map missing, of another shape, or holding a number that is not finite.
    """
    x: np.ndarray
    y: np.ndarray
    z: float
    predicted: np.ndarray
    traced: np.ndarray
    noise: np.ndarray
    lstar: float
    patches: Tuple[CellPatch, ...] = ()

    def __post_init__(self) -> None:
        if self.traced is None or self.predicted is None or self.noise is None:
            raise ValueError("a patch sum is returned with its traced irradiance, never alone (C-K3D-05)")
        shape = (len(self.y), len(self.x))
        for name in ("predicted", "traced", "noise"):
            v = np.asarray(getattr(self, name))
            if v.shape != shape:
                raise ValueError(f"the {name} irradiance is {v.shape}, the plane's bins are {shape}")
            if not np.all(np.isfinite(v)):
                raise ValueError(f"the {name} irradiance holds a number that is not finite")

    @property
    def difference(self) -> np.ndarray:
        """traced - predicted."""
        return self.traced - self.predicted

    @property
    def power_ratio(self) -> float:
        """The traced power over the predicted, on this window of the plane."""
        return float(self.traced.sum() / self.predicted.sum())

    @property
    def difference_share(self) -> float:
        """sum |traced - predicted| over sum predicted."""
        return float(np.abs(self.difference).sum() / self.predicted.sum())

    @property
    def noise_share(self) -> float:
        """What the noise alone would give ``difference_share``."""
        return float(math.sqrt(2.0 / math.pi) * self.noise.sum() / self.predicted.sum())

    def as_dict(self) -> Dict[str, Any]:
        return {"z": self.z, "lstar": self.lstar, "cells": len(self.patches), "power_ratio": self.power_ratio,
                "difference_share": self.difference_share, "noise_share": self.noise_share}


def patch_irradiance(patches: Sequence[CellPatch], x_edges: Any, y_edges: Any, z: float, lstar: float,
                     traced: Any, noise: Any, sub: int = 3) -> PatchIrradiance:
    """The patches' irradiance on the plane at height ``z``, binned as the traced map it comes with.

    Args:
        patches: `cell_patches`'s.
        x_edges, y_edges: The bins.
        z: Below every patch.
        lstar: The source's basic radiance: its power over its étendue.
        traced, noise: The traced irradiance, (len(y bins), len(x bins)), and its standard error.
        sub: Points per bin, each way.

    Raises:
        ValueError: No traced map; no patches; a plane not below them.
    """
    if traced is None or noise is None:
        raise ValueError("a patch sum is returned with its traced irradiance, never alone (C-K3D-05)")
    patches = tuple(patches)
    if not patches:
        raise ValueError("no cell is lit")
    X, Y = np.asarray(x_edges, dtype=float), np.asarray(y_edges, dtype=float)
    f = (np.arange(sub) + 0.5) / sub
    xs = (X[:-1, None] + f * np.diff(X)[:, None]).ravel()
    ys = (Y[:-1, None] + f * np.diff(Y)[:, None]).ravel()
    E = np.zeros((len(ys), len(xs)))
    for c in patches:
        h = c.z - float(z)
        if not h > 0.0:
            raise ValueError(f"the plane z = {z} is not below the patch at {c.z}")
        ranges = []
        for v, span, window in ((xs, c.x, c.window_x), (ys, c.y, c.window_y)):
            # a point of the patch at p sends light to v if (v - p) / h is in the window
            lo = np.maximum(span[0], v - h * window[1])
            hi = np.maximum(lo, np.minimum(span[1], v - h * window[0]))
            ranges.append((lo - v, hi - v))
        (a, b), (p, q) = ranges
        E += lstar * _rectangle_flux(a[None, :], b[None, :], p[:, None], q[:, None], h)
    E = E.reshape(len(Y) - 1, sub, len(X) - 1, sub).mean(axis=(1, 3))
    return PatchIrradiance(0.5 * (X[1:] + X[:-1]), 0.5 * (Y[1:] + Y[:-1]), float(z), E, np.asarray(traced, dtype=float),
                           np.asarray(noise, dtype=float), float(lstar), patches)


__all__ = ["CellPatch", "PatchIrradiance", "cell_patches", "patch_irradiance"]
