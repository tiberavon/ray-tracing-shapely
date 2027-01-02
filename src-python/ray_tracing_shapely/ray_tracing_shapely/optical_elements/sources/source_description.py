"""
Python-specific module: source description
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
SOURCE DESCRIPTION -- what a rayfile's light is, in optical terms
===============================================================================
A maker's rayfile gives rays where its measurement put them: on the
package's surface, on a sphere about it, below the emission window. Where
they start says little about the source an optic sees. ``describe`` says
what the light seems to come from, whatever the start points:

- **The apparent source.** Each ray leaving forward (along +z, the file's
  axis) is followed back and forth along its line. At each plane z = h the
  rays cross a disc holding a share (``QUANTILE``, 90 %) of their flux,
  centred on their flux-weighted median there (a mean would follow the
  few grazing rays that cross the plane far out). The plane where that disc is
  smallest is the apparent source: its height (``apparent_height_mm``),
  its diameter (``apparent_diameter_mm``), its centre's offset from the
  file's axis (``offset_mm``). A chip of side s at z = 0, Lambertian,
  reads z = 0 and the disc that covers 90 % of the square, 1.12 s; under a
  half-ball dome centred on it, the chip's image, magnified by the dome's
  index, at the same plane.
- **The angle.** The angle from +z within which half the flux leaves
  (``half_flux_deg``): 45 deg for a Lambertian source, all rays counted.
- **What the file says of itself.** The flux and its unit, the rays' flux
  checked against the header (``Rayfile.flux_check``), where the rays
  start along z, and the share leaving forward.
- **Against a stated focus.** A maker may state where the light seems to
  come from (a "virtual focus"); given it, ``describe`` reports how far the
  apparent source is from it, along z and across. A disagreement is
  reported, not reconciled (read, then trusted).

**Placing.** An optic is placed against the apparent source, not against
the file's origin, which is wherever the measurement put it (the board, the
window, the chip). ``placement_shift`` gives the point of the file's frame a
placement puts where the source is placed (``PLACEMENTS``): the origin; the
apparent source's height on the file's axis (``apparent_height``: an LED
whose chip is off its package's axis stays off it, as it is mounted); or the
apparent source itself (``apparent_source``: the chip moved onto the axis).

Only rays with a positive z direction are followed back: the apparent
source of the light an optic above the LED receives. The search over h
runs over a span of the start points' extent each side of them, on a grid
then by golden section; at most ``SEARCH_RAYS`` rays are used for it (a
fixed sample), all of them for the disc at the plane found.

numpy only.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

#: The share of the flux the apparent disc holds.
QUANTILE = 0.9
#: The most rays the search over the plane uses (a fixed sample of them).
SEARCH_RAYS = 50_000
#: Where a placed rayfile's position is (the module docstring, Placing).
PLACEMENTS = ("origin", "apparent_height", "apparent_source")
#: Grid points over the search span, then golden-section steps.
_GRID, _GOLDEN = 61, 40


@dataclass(frozen=True)
class SourceDescription:
    """What ``describe`` reads (the module docstring). Lengths in mm, in the file's frame."""

    name: str
    n_rays: int
    flux: float
    flux_unit: str
    flux_check: Optional[Dict[str, Any]]
    forward_share: float
    start_z_mm: Tuple[float, float]
    quantile: float
    apparent_height_mm: float
    apparent_diameter_mm: float
    offset_mm: Tuple[float, float]
    half_flux_deg: float
    stated_focus_mm: Optional[Tuple[float, float, float]] = None
    from_stated_mm: Optional[Dict[str, float]] = None

    @property
    def offset_from_axis_mm(self) -> float:
        """How far the apparent source's centre is from the file's axis."""
        return float(math.hypot(*self.offset_mm))

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["offset_from_axis_mm"] = self.offset_from_axis_mm
        return out


def _weighted_quantile(values: np.ndarray, weights: np.ndarray, share: float) -> float:
    order = np.argsort(values)
    cum = np.cumsum(weights[order])
    return float(values[order][min(int(np.searchsorted(cum, share * cum[-1])), len(order) - 1)])


def disc_at(positions: np.ndarray, directions: np.ndarray, flux: np.ndarray, h: float,
            quantile: float = QUANTILE) -> Tuple[float, Tuple[float, float]]:
    """The radius of the disc holding ``quantile`` of the flux where forward rays cross z = ``h``, and its centre
    (the flux-weighted median of x and of y there).

    Args:
        positions, directions, flux: Rays with a positive z direction.
        h: The plane, mm along z.
    """
    t = (h - positions[:, 2]) / directions[:, 2]
    xy = positions[:, :2] + t[:, None] * directions[:, :2]
    centre = np.array([_weighted_quantile(xy[:, 0], flux, 0.5), _weighted_quantile(xy[:, 1], flux, 0.5)])
    return _weighted_quantile(np.hypot(*(xy - centre).T), flux, quantile), (float(centre[0]), float(centre[1]))


def describe(rayfile: Any, *, quantile: float = QUANTILE,
             stated_focus_mm: Optional[Sequence[float]] = None) -> SourceDescription:
    """What a rayfile's light is (the module docstring).

    Args:
        rayfile: A ``Rayfile`` (or anything with ``positions``, ``directions``, ``flux``, ``flux_unit``).
        quantile: The share of the flux the apparent disc holds.
        stated_focus_mm: Where the maker states the light seems to come from, (x, y, z) in the file's frame.

    Raises:
        ValueError: If no ray leaves forward, or the quantile is not in (0, 1).
    """
    if not 0.0 < quantile < 1.0:
        raise ValueError(f"describe: quantile must be in (0, 1), got {quantile!r}")
    pos, d, w = (np.asarray(a, float) for a in (rayfile.positions, rayfile.directions, rayfile.flux))
    total = float(w.sum())
    fwd = d[:, 2] > 1e-9
    if not fwd.any() or not w[fwd].sum() > 0.0:
        raise ValueError("describe: no ray leaves forward (+z), so there is no apparent source to find")
    p, u, f = pos[fwd], d[fwd], w[fwd]
    if len(f) > SEARCH_RAYS:
        pick = np.random.default_rng(0).choice(len(f), SEARCH_RAYS, replace=False)
        ps, us, fs = p[pick], u[pick], f[pick]
    else:
        ps, us, fs = p, u, f
    z0, z1 = float(pos[:, 2].min()), float(pos[:, 2].max())
    span = max(float(np.ptp(pos[:, 0])), float(np.ptp(pos[:, 1])), z1 - z0, 1e-6)
    grid = np.linspace(z0 - span, z1 + span, _GRID)
    radii = [disc_at(ps, us, fs, h, quantile)[0] for h in grid]
    k = int(np.argmin(radii))
    a, b = grid[max(k - 1, 0)], grid[min(k + 1, _GRID - 1)]
    g = (math.sqrt(5.0) - 1.0) / 2.0
    c, e = b - g * (b - a), a + g * (b - a)
    rc, re = disc_at(ps, us, fs, c, quantile)[0], disc_at(ps, us, fs, e, quantile)[0]
    for _ in range(_GOLDEN):
        if rc < re:
            b, e, re = e, c, rc
            c = b - g * (b - a)
            rc = disc_at(ps, us, fs, c, quantile)[0]
        else:
            a, c, rc = c, e, re
            e = a + g * (b - a)
            re = disc_at(ps, us, fs, e, quantile)[0]
    h = 0.5 * (a + b)
    radius, centre = disc_at(p, u, f, h, quantile)
    theta = np.degrees(np.arccos(np.clip(d[:, 2], -1.0, 1.0)))
    stated = from_stated = None
    if stated_focus_mm is not None:
        sx, sy, sz = (float(v) for v in stated_focus_mm)
        stated = (sx, sy, sz)
        from_stated = {"along_z_mm": float(h - sz), "across_mm": float(math.hypot(centre[0] - sx, centre[1] - sy))}
    return SourceDescription(
        name=str(getattr(rayfile, "name", "")), n_rays=int(len(w)), flux=total,
        flux_unit=str(getattr(rayfile, "flux_unit", "")), flux_check=getattr(rayfile, "flux_check", None),
        forward_share=float(f.sum() / total) if total > 0 else 0.0, start_z_mm=(z0, z1), quantile=quantile,
        apparent_height_mm=float(h), apparent_diameter_mm=2.0 * radius, offset_mm=centre,
        half_flux_deg=_weighted_quantile(theta, w, 0.5), stated_focus_mm=stated, from_stated_mm=from_stated)


def placement_shift(description: Optional[SourceDescription], place: str) -> Tuple[float, float, float]:
    """The point of the file's frame, mm, that a placement puts where the source is placed.

    Args:
        description: The file's description (``describe``); None only for ``"origin"``.
        place: One of ``PLACEMENTS``: ``"origin"`` (0, 0, 0); ``"apparent_height"`` (0, 0, the apparent
            height); ``"apparent_source"`` (the apparent source's centre: its offset and height).

    Raises:
        ValueError: An unknown placement, or none of the description it needs.
    """
    if place not in PLACEMENTS:
        raise ValueError(f"place is one of {PLACEMENTS}, got {place!r}")
    if place == "origin":
        return (0.0, 0.0, 0.0)
    if description is None:
        raise ValueError(f"placing by {place} needs the file's description (describe)")
    h = float(description.apparent_height_mm)
    if place == "apparent_height":
        return (0.0, 0.0, h)
    return (float(description.offset_mm[0]), float(description.offset_mm[1]), h)


__all__ = ["PLACEMENTS", "QUANTILE", "SEARCH_RAYS", "SourceDescription", "describe", "disc_at", "placement_shift"]
