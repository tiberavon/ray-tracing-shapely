"""
Python-specific module: axis flux -- the net light crossing a symmetry axis, analytic and measured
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
PYTHON-SPECIFIC MODULE: axis flux
===============================================================================
In a scene symmetric about an axis, the axis is a flow line: **J** lies along
it, and no net light crosses it (Chaves §4.9). The net light crossing it
between two of its points is one number for the asymmetry of the light:

    Phi_axis = integral over the axis of J . N dl,

N the axis's right normal (the side a positive decenter is on). It is zero for
symmetric light, and first order in a small decenter: the share of the light
that has changed side.

- **Analytic** (`axis_flux`), for Lambertian sources: **J** = 2 (-dG/dx2,
  dG/dx1) (Chaves eq. 5.33), so the flux across a straight segment is a
  difference of the potential, Phi = -2 [G(end) - G(start)] (eq. 4.55), from
  `vector_flux.potential_G`. In etendue units: times L* it reads in power.
- **Measured** (`axis_flux_measured`), for any scene (lenses, mirrors): the
  signed power of the traced rays crossing the axis's segment, the
  detector's way (`measured_field.crossing_profile`), from two traces. Their
  difference is the noise.

The segment runs along the axis from ``start`` to ``end``, distances from the
axis's point along its direction.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Sequence, Tuple

XY = Tuple[float, float]


def _segment(axis: Any, start: float, end: float) -> Tuple[XY, XY, XY]:
    """The axis's segment from `start` to `end` along it, and its right normal."""
    p, u = axis.point, axis.direction
    m = math.hypot(*u)
    u = (u[0] / m, u[1] / m)
    if not (math.isfinite(start) and math.isfinite(end) and end > start):
        raise ValueError(f"the segment runs from start to end along the axis, end > start; got {start}, {end}")
    a = (p[0] + start * u[0], p[1] + start * u[1])
    b = (p[0] + end * u[0], p[1] + end * u[1])
    return a, b, (u[1], -u[0])


def axis_flux(field: Any, axis: Any, start: float, end: float) -> float:
    """The net etendue of a Lambertian field crossing the axis toward its right, between ``start`` and
    ``end`` along it: -2 [G(end) - G(start)] (Chaves eq. 4.55, 5.33). Zero for a field symmetric about
    the axis.

    Args:
        field: A `vector_flux.LambertianSegments`.
        axis: Anything with ``point`` and ``direction`` (a `SymmetryAxis`, a `MirrorLine`).
        start, end: The segment, as distances along the axis from its point.

    Raises:
        FieldError: The segment crosses a source, where G jumps.
    """
    from .vector_flux import potential_G  # noqa: PLC0415
    a, b, _ = _segment(axis, float(start), float(end))
    return -2.0 * potential_G(field, b, a)


@dataclass(frozen=True)
class AxisFlux:
    """The measured net power crossing the axis toward its right: the mean of the traces, each one's,
    and the noise (half their spread for two)."""
    value: float
    traces: Tuple[float, ...]
    noise: float
    segment: Tuple[XY, XY]

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def axis_flux_measured(scene: Any, axis: Any, start: float, end: float, seeds: Sequence[int] = (1, 2, 3, 4),
                       max_rays: int = 2_000_000) -> AxisFlux:
    """The net power crossing the axis toward its right between ``start`` and ``end`` along it, counted
    from the traced rays (any scene: lenses, mirrors), one trace per seed.

    Raises:
        ValueError: Fewer than two different seeds, or an empty segment.
    """
    from .measured_field import crossing_profile  # noqa: PLC0415
    seeds = tuple(int(s) for s in seeds)
    if len(seeds) < 2 or len(set(seeds)) != len(seeds):
        raise ValueError(f"at least two different seeds, for the noise; got {seeds}")
    a, b, _ = _segment(axis, float(start), float(end))
    length = math.dist(a, b)
    values = []
    for s in seeds:
        _, e = crossing_profile(scene, a, b, 1, seed=s, max_rays=max_rays)
        values.append(-float(e[0]) * length)          # crossing_profile counts across the left normal
    mean = sum(values) / len(values)
    k = len(values)
    noise = math.sqrt(sum((v - mean) ** 2 for v in values) / (k - 1) / k)
    return AxisFlux(mean, tuple(values), noise, (a, b))


__all__ = ["AxisFlux", "axis_flux", "axis_flux_measured"]
