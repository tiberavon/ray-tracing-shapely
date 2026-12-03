"""
Python-specific module: xtheta view -- the (x, theta) region a traced optic achieves, against the one prescribed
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
PYTHON-SPECIFIC MODULE: xtheta view
===============================================================================
The construction side (`optical_elements.prisms.xtheta`) gives the region a
prescribed intensity asks for. This is the measuring side: trace the optic
and read the region it achieves.

`achieved` counts the power of the traced rays crossing the aperture line
upward, per cell of (x along the aperture, theta from its normal): the
region the light actually fills, in the same diagram. Its sum over x, per
unit angle, is the intensity the optic emits (in 2D, power per radian);
`intensity_against` sets it beside the prescribed shape, both normalised to
the same total, and `outside_share` is the share of the power that fell
outside the prescribed region. `draw_regions` draws both regions as an SVG
chart.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, Sequence, Tuple

import numpy as np


@dataclass(frozen=True)
class AchievedRegion:
    """Power per (x, theta) cell of the rays crossing the aperture line upward.

    Attributes:
        x_edges, theta_edges: The cells' edges (scene units; degrees).
        power: (n_theta, n_x) power per cell, the mean over the seeds.
        total: The power that crossed the aperture, the mean over the seeds.
        per_seed_intensity: Per seed, the power per theta bin.
    """
    x_edges: np.ndarray
    theta_edges: np.ndarray
    power: np.ndarray
    total: float
    per_seed_intensity: Tuple[np.ndarray, ...]

    def intensity(self) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(bin centres in degrees, power per radian, its noise across seeds)."""
        width = np.radians(np.diff(self.theta_edges))
        per = np.array([p / width for p in self.per_seed_intensity])
        k = len(per)
        noise = per.std(axis=0, ddof=1) / math.sqrt(k) if k > 1 else np.zeros(per.shape[1])
        return 0.5 * (self.theta_edges[1:] + self.theta_edges[:-1]), per.mean(axis=0), noise


def achieved(scene: Any, aperture: Sequence[Sequence[float]], x_bins: int = 40, theta_bins: int = 40,
             theta_max_deg: float = 90.0, seeds: Sequence[int] = (1, 2, 3, 4), max_rays: int = 2_000_000) -> AchievedRegion:
    """The (x, theta) region the traced light fills where it crosses the aperture segment going up (across
    its left normal for a segment drawn left to right), one trace per seed.

    Args:
        scene: The optic and its emitter (random sources give the seeds their spread).
        aperture: The aperture segment [[x_L, y], [x_R, y]], horizontal.
        x_bins, theta_bins: Cells along the aperture and in angle.
        theta_max_deg: The angles counted, (-theta_max, theta_max).
        seeds: One trace per seed.
    """
    from .measured_field import _trace  # noqa: PLC0415
    (xl, y0), (xr, y1) = aperture
    if abs(y1 - y0) > 1e-12 or not xr > xl:
        raise ValueError("the aperture is a horizontal segment drawn left to right")
    xe = np.linspace(xl, xr, x_bins + 1)
    te = np.linspace(-theta_max_deg, theta_max_deg, theta_bins + 1)
    grids, totals, per = [], [], []
    for sd in seeds:
        segs, _ = _trace(scene, int(sd), max_rays)
        h = np.zeros((theta_bins, x_bins))
        for (px, py), (qx, qy), w in segs:
            if not (py < y0 <= qy) or qy == py:
                continue
            f = (y0 - py) / (qy - py)
            x = px + f * (qx - px)
            if not xl <= x <= xr:
                continue
            t = math.degrees(math.atan2(qx - px, qy - py))
            i = int((t + theta_max_deg) / (2 * theta_max_deg) * theta_bins)
            j = min(int((x - xl) / (xr - xl) * x_bins), x_bins - 1)
            if 0 <= i < theta_bins:
                h[i, j] += w
        grids.append(h)
        totals.append(h.sum())
        per.append(h.sum(axis=1))
    return AchievedRegion(xe, te, sum(grids) / len(grids), float(np.mean(totals)), tuple(per))


def intensity_against(region: AchievedRegion, shape: Callable[[float], float]) -> Dict[str, Any]:
    """The traced intensity beside the prescribed shape, both normalised to the same total over the bins:
    per bin, the angle, the two, and the traced one's noise."""
    t, traced, noise = region.intensity()
    width = np.radians(np.diff(region.theta_edges))
    target = np.array([shape(x) for x in t], dtype=float)
    scale = (traced * width).sum() / (target * width).sum() if (target * width).sum() > 0 else 0.0
    return {"theta_deg": t.tolist(), "traced": traced.tolist(), "target": (target * scale).tolist(),
            "noise": noise.tolist()}


def outside_share(region: AchievedRegion, design: Any) -> float:
    """The share of the crossing power in cells wholly outside the prescribed region (`XThetaDesign`)."""
    th = np.asarray(design.theta_deg)
    left, right = np.asarray(design.left), np.asarray(design.right)
    out = 0.0
    xe, te = region.x_edges, region.theta_edges
    for i in range(len(te) - 1):
        lo_t, hi_t = te[i], te[i + 1]
        sel = (th >= lo_t) & (th <= hi_t)
        if not sel.any():
            mid = 0.5 * (lo_t + hi_t)
            if mid < th.min() or mid > th.max():
                out += region.power[i].sum()
            continue
        lo_x, hi_x = left[sel].min(), right[sel].max()
        for j in range(len(xe) - 1):
            if xe[j + 1] < lo_x or xe[j] > hi_x:
                out += region.power[i, j]
    return out / region.total if region.total > 0 else 0.0


def draw_regions(region: AchievedRegion, design: Any, width: int = 520, height: int = 360) -> str:
    """The achieved region (cells shaded by power) and the prescribed one (its outline), in (x, theta), as an
    SVG chart."""
    pad = 46
    xe, te = region.x_edges, region.theta_edges
    x0, x1 = min(xe[0], min(design.left)), max(xe[-1], max(design.right))
    t0, t1 = te[0], te[-1]

    def X(x: float) -> float:
        return pad + (x - x0) / (x1 - x0) * (width - 2 * pad)

    def T(t: float) -> float:
        return height - pad - (t - t0) / (t1 - t0) * (height - 2 * pad)
    peak = region.power.max() or 1.0
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="sans-serif" '
           f'font-size="11"><rect width="{width}" height="{height}" fill="white"/>']
    for i in range(len(te) - 1):
        for j in range(len(xe) - 1):
            v = region.power[i, j] / peak
            if v <= 0:
                continue
            out.append(f'<rect class="achieved-cell" x="{X(xe[j]):.2f}" y="{T(te[i + 1]):.2f}" '
                       f'width="{X(xe[j + 1]) - X(xe[j]):.2f}" height="{T(te[i]) - T(te[i + 1]):.2f}" '
                       f'fill="#2b6cb0" fill-opacity="{0.08 + 0.8 * v:.3f}" data-power="{region.power[i, j]:.4g}"/>')
    pts = " ".join(f"{X(x):.2f},{T(t):.2f}" for x, t in design.polygon())
    out.append(f'<polyline class="prescribed" points="{pts}" fill="none" stroke="#c05621" stroke-width="1.6"/>')
    out.append(f'<text x="{width / 2}" y="{height - 10}" text-anchor="middle">x along the aperture</text>')
    out.append(f'<text x="12" y="{pad - 12}">theta (deg)</text>')
    for t in (t0, 0.0, t1):
        out.append(f'<text x="{pad - 6}" y="{T(t) + 4:.2f}" text-anchor="end">{t:g}</text>')
    out.append("</svg>")
    return "\n".join(out)


__all__ = ["AchievedRegion", "achieved", "draw_regions", "intensity_against", "outside_share"]
