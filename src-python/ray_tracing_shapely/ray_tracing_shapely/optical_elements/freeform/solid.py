"""
Python-specific module: a free-form plate's volume and cooling wall, measured in 3D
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
PYTHON-SPECIFIC MODULE: a free-form plate, measured
===============================================================================
A plate closed between two height fields over a rectangle (the faces z =
top(x, y) and z = bottom(x, y), flat sides: the bridge's
`FreeformPlateSolid`) is no sweep of a section, so the estimate cannot take
its volume or its wall from one (`C-MFG-02`). `measure_plate` measures them
on a grid:

- the **volume**, the integral of top − bottom over the rectangle (the
  midpoint rule on ``samples`` × ``samples`` cells);
- the **cooling wall**, the largest sphere inside: where the faces are
  nearly parallel (a lens whose thickness is small against its width) it is
  the thickness along the mid-surface's normal, (top − bottom) / √(1 + |∇m|²),
  m = (top + bottom) / 2; its largest value, and no more than the
  rectangle's shorter side.

`generators.Free(volume_mm3=..., wall_mm=..., measured=...)` carries them to
the estimate.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Sequence, Tuple

import numpy as np


@dataclass(frozen=True)
class PlateMeasure:
    """A plate's volume and cooling wall, in the faces' units (³ and ¹).

    Attributes:
        volume: The integral of top − bottom over the rectangle.
        wall: The largest thickness along the mid-surface's normal (no more than the rectangle's shorter side).
        wall_at: (x, y) where it is.
        min_thickness: The smallest top − bottom on the grid.
        samples: The grid's cells along each side.
    """

    volume: float
    wall: float
    wall_at: Tuple[float, float]
    min_thickness: float
    samples: int

    def how(self) -> str:
        return (f"the plate between its faces, integrated on {self.samples} × {self.samples} cells; the wall the "
                "largest thickness along the mid-surface's normal")

    def as_dict(self) -> Dict[str, Any]:
        return {"volume": self.volume, "wall": self.wall, "wall_at": list(self.wall_at),
                "min_thickness": self.min_thickness, "samples": self.samples, "how": self.how()}


def measure_plate(top: Any, bottom: Any, rect: Sequence[Sequence[float]], samples: int = 200) -> PlateMeasure:
    """Measure the plate between two height fields (each with ``sag(x, y)``) over ``rect`` ((x0, x1), (y0, y1)).

    Raises:
        ValueError: A rectangle with no area, fewer than 2 samples, or a bottom above the top anywhere on the grid.
    """
    (x0, x1), (y0, y1) = (float(rect[0][0]), float(rect[0][1])), (float(rect[1][0]), float(rect[1][1]))
    if not (x1 > x0 and y1 > y0):
        raise ValueError(f"the rectangle must have an area, got {rect!r}")
    n = int(samples)
    if n < 2:
        raise ValueError(f"samples must be at least 2, got {samples!r}")
    hx, hy = (x1 - x0) / n, (y1 - y0) / n
    xs = x0 + hx * (np.arange(n) + 0.5)
    ys = y0 + hy * (np.arange(n) + 0.5)
    X, Y = np.meshgrid(xs, ys)
    zt = np.asarray(top.sag(X.ravel(), Y.ravel()), float).reshape(X.shape)
    zb = np.asarray(bottom.sag(X.ravel(), Y.ravel()), float).reshape(X.shape)
    t = zt - zb
    if np.any(t <= 0.0):
        raise ValueError(f"the bottom reaches the top on the grid (thinnest {float(t.min()):.3g})")
    m = 0.5 * (zt + zb)
    gy, gx = np.gradient(m, hy, hx)
    along = t / np.sqrt(1.0 + gx * gx + gy * gy)
    k = int(np.argmax(along))
    wall = min(float(along.flat[k]), x1 - x0, y1 - y0)
    return PlateMeasure(float(t.sum() * hx * hy), wall, (float(X.flat[k]), float(Y.flat[k])), float(t.min()), n)


__all__ = ["PlateMeasure", "measure_plate"]
