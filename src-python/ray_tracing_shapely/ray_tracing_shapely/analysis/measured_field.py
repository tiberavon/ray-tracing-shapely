"""
Python-specific module: measured field -- the vector flux J of a traced scene, and how far a design's mirrors disturb it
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
PYTHON-SPECIFIC MODULE: measured field
===============================================================================
`vector_flux` gives the analytic **J** of Lambertian segments. Here it is
measured from a trace, with nothing added to the scene.

**The track-length estimator** (Monte Carlo transport): over a cell of area
A, **J** ≈ Σ Pᵢ ℓᵢ **t**ᵢ / A, summed over the pieces of the traced segments
inside it (Pᵢ a segment's power, s + p, ℓᵢ the piece's length, **t**ᵢ its unit
direction). Each segment is cut exactly at the grid's lines. A uniform beam
of power P and width W reads P/W, its irradiance. One trace serves any grid.

**Every ray is traced.** The copy's weak-ray threshold is explicit and low
(`MIN_BRIGHTNESS_EXP`): under the automatic one the dimmest rays are dropped,
their power counted as emitted and missing from the grid.

**The noise floor** comes from two independent traces (`seeds`): a beam in
random mode draws its rays from Python's `random`, seeded for each trace, on a
fresh copy of the scene (a beam caches its draws). The estimate is the mean
of the two, and its standard error per cell is |J₁ − J₂| / 2. A scene with no
random source traces the same rays twice: its noise floor is then 0, and the
field's error is the sampling's quadrature, which the report says.

**Units.** The analytic **J** is in units of the basic radiance L* (Chaves
eq. 5.20), the measured one in power per length. They meet through
L* = P / U: a source's power over its étendue, 2 n W sin α for a strip of width
W emitting into ±α (`lstar_of_beam`).

**What is checked against it:**

- ∇·**J** = 0 in a lossless medium (`divergence`), within the noise;
- the irradiance on a line is **J**·**N** there (`crossing_profile` counts the
  rays crossing it, the detector's way; Field Theory Fig. 3.15);
- `mirror_disturbance`: the measured **J** against an element's *design field*
  (its `design_field()`, the Lambertian segments whose flow lines its mirrors
  are on, edges at infinity included), cell by cell inside a region, in units
  of the noise. A mirror on a flow line leaves the field undisturbed; one off
  it does not (`C-FIELD-04`).
===============================================================================
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

XY = Tuple[float, float]


#: The traces' weak-ray threshold, 10^-exp: explicit and low. Under the automatic one the dimmest
#: rays (a Lambertian beam's grazing ones) are dropped: their power counts as emitted and never
#: reaches the grid, a bias of 0.5 % on the ideal CPC.
MIN_BRIGHTNESS_EXP = 12


class MeasuredFieldError(ValueError):
    """A grid, a scene or a comparison the field cannot be measured on, with the reason."""


@dataclass(frozen=True)
class Grid:
    """A rectangle cut into nx × ny cells: x from x0 to x1, y from y0 to y1."""

    x0: float
    x1: float
    y0: float
    y1: float
    nx: int
    ny: int

    def __post_init__(self) -> None:
        if not (self.x1 > self.x0 and self.y1 > self.y0 and self.nx >= 1 and self.ny >= 1):
            raise MeasuredFieldError(f"a grid needs x1 > x0, y1 > y0 and at least one cell each way, got {self}")

    @property
    def dx(self) -> float:
        return (self.x1 - self.x0) / self.nx

    @property
    def dy(self) -> float:
        return (self.y1 - self.y0) / self.ny

    def centres(self) -> Tuple[np.ndarray, np.ndarray]:
        """Cell centres, as (ny, nx) arrays X and Y."""
        xs = self.x0 + (np.arange(self.nx) + 0.5) * self.dx
        ys = self.y0 + (np.arange(self.ny) + 0.5) * self.dy
        return np.meshgrid(xs, ys)

    def cell_box(self, i: int, j: int) -> Tuple[float, float, float, float]:
        """Cell (row i, column j) as (x0, y0, x1, y1)."""
        return (self.x0 + j * self.dx, self.y0 + i * self.dy, self.x0 + (j + 1) * self.dx, self.y0 + (i + 1) * self.dy)


def _clip(x1: float, y1: float, x2: float, y2: float, g: Grid) -> Optional[Tuple[float, float]]:
    """Liang-Barsky: the parameter range [t0, t1] of a segment inside the grid's rectangle, or None."""
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - g.x0), (dx, g.x1 - x1), (-dy, y1 - g.y0), (dy, g.y1 - y1)):
        if p == 0.0:
            if q < 0.0:
                return None
            continue
        r = q / p
        if p < 0.0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 >= t1:
            return None
    return t0, t1


def track_length(segments: Sequence[Tuple[XY, XY, float]], grid: Grid, block: int = 20_000) -> Tuple[np.ndarray, np.ndarray]:
    """**J** per cell, (Jx, Jy) as (ny, nx) arrays: Σ P ℓ **t** / A over each segment ``(p1, p2, P)``,
    cut exactly at the grid's lines (vectorised, ``block`` segments at a time)."""
    jx = np.zeros((grid.ny, grid.nx))
    jy = np.zeros((grid.ny, grid.nx))
    if not segments:
        return jx, jy
    arr = np.array([(a[0], a[1], b[0], b[1], p) for a, b, p in segments], dtype=float)
    xl = grid.x0 + np.arange(grid.nx + 1) * grid.dx
    yl = grid.y0 + np.arange(grid.ny + 1) * grid.dy
    area = grid.dx * grid.dy
    for k in range(0, len(arr), block):
        ax, ay, bx, by, pw = arr[k:k + block].T
        dx, dy = bx - ax, by - ay
        length = np.hypot(dx, dy)
        ok = (pw != 0.0) & (length > 0.0)
        # Liang-Barsky, vectorised: the parameter range inside the rectangle
        with np.errstate(divide="ignore", invalid="ignore"):
            tx0, tx1 = (grid.x0 - ax) / dx, (grid.x1 - ax) / dx
            ty0, ty1 = (grid.y0 - ay) / dy, (grid.y1 - ay) / dy
        lo = np.maximum.reduce([np.zeros_like(ax),
                                np.where(dx != 0, np.minimum(tx0, tx1), np.where((ax >= grid.x0) & (ax <= grid.x1), -np.inf, np.inf)),
                                np.where(dy != 0, np.minimum(ty0, ty1), np.where((ay >= grid.y0) & (ay <= grid.y1), -np.inf, np.inf))])
        hi = np.minimum.reduce([np.ones_like(ax),
                                np.where(dx != 0, np.maximum(tx0, tx1), np.where((ax >= grid.x0) & (ax <= grid.x1), np.inf, -np.inf)),
                                np.where(dy != 0, np.maximum(ty0, ty1), np.where((ay >= grid.y0) & (ay <= grid.y1), np.inf, -np.inf))])
        ok &= hi > lo
        if not ok.any():
            continue
        ax, ay, dx, dy, pw, length, lo, hi = (v[ok] for v in (ax, ay, dx, dy, pw, length, lo, hi))
        with np.errstate(divide="ignore", invalid="ignore"):
            tx = (xl[None, :] - ax[:, None]) / dx[:, None]
            ty = (yl[None, :] - ay[:, None]) / dy[:, None]
        ts = np.concatenate([lo[:, None], hi[:, None], tx, ty], axis=1)
        ts = np.where(np.isfinite(ts) & (ts >= lo[:, None]) & (ts <= hi[:, None]), ts, hi[:, None])
        ts.sort(axis=1)
        t_a, t_b = ts[:, :-1], ts[:, 1:]
        lens = (t_b - t_a) * length[:, None]
        mids = (t_a + t_b) / 2
        keep = lens > 0
        cols = np.clip(((ax[:, None] + mids * dx[:, None] - grid.x0) / grid.dx).astype(int), 0, grid.nx - 1)[keep]
        rows = np.clip(((ay[:, None] + mids * dy[:, None] - grid.y0) / grid.dy).astype(int), 0, grid.ny - 1)[keep]
        w = (pw[:, None] * lens / area / length[:, None])
        np.add.at(jx, (rows, cols), (w * dx[:, None])[keep])
        np.add.at(jy, (rows, cols), (w * dy[:, None])[keep])
    return jx, jy


def _segments(sim_segments: Sequence[Any]) -> List[Tuple[XY, XY, float]]:
    out = []
    for r in sim_segments:
        p1, p2 = r.p1, r.p2
        out.append(((float(p1["x"]), float(p1["y"])), (float(p2["x"]), float(p2["y"])),
                    float(r.brightness_s + r.brightness_p)))
    return out


def _random_sources(scene: Any) -> List[Any]:
    return [o for o in getattr(scene, "objs", []) if getattr(o, "random", False) is True]


def _trace(scene: Any, seed: int, max_rays: int,
           copy_scene: bool = True) -> Tuple[List[Tuple[XY, XY, float]], Dict[str, float]]:
    """One trace of a fresh copy of the scene (or of the scene itself, ``copy_scene=False``, for a scene built
    for this trace alone), the global random seeded (and restored after)."""
    from ..core.simulator import Simulator  # noqa: PLC0415
    from . import scene_file as sf  # noqa: PLC0415
    copy = sf.scene_from_dict(sf.scene_to_dict(scene)) if copy_scene else scene
    copy.min_brightness_exp = MIN_BRIGHTNESS_EXP          # every ray traced: none dropped for being dim
    state = random.getstate()
    try:
        random.seed(seed)
        sim = Simulator(copy, max_rays=max_rays)
        segments = sim.run()
    finally:
        random.setstate(state)
    if len(segments) >= max_rays:
        raise MeasuredFieldError(f"the trace reached max_rays ({max_rays}): raise it, or lower the ray density")
    emitted: Dict[str, float] = {}
    for root in sim.lineage.get_roots():
        label = root.source_label or "?"
        emitted[label] = emitted.get(label, 0.0) + float(root.brightness_s + root.brightness_p)
    return _segments(segments), emitted


@dataclass(frozen=True)
class MeasuredField:
    """**J** measured on a grid: the mean of the traces, each trace's, and the noise.

    Attributes:
        grid: The cells.
        jx, jy: The mean of the traces, power per length, (ny, nx).
        traces: Each trace's (jx, jy).
        noise: The standard error of the mean per cell, |J₁ − J₂| / 2 for two traces (its
            magnitude), (ny, nx); 0 where the traces agree exactly.
        emitted: Per source, the power its rays carried out (the mean of the traces).
        random_sources: Whether any source draws its rays at random: if not, the noise is 0 and
            the field's error is its sampling's quadrature.
        seeds: The seeds.
    """

    grid: Grid
    jx: np.ndarray
    jy: np.ndarray
    traces: Tuple[Tuple[np.ndarray, np.ndarray], ...]
    noise: np.ndarray
    emitted: Dict[str, float]
    random_sources: bool
    seeds: Tuple[int, ...]

    def at(self, x: float, y: float) -> Tuple[float, float]:
        """**J** of the cell holding (x, y)."""
        g = self.grid
        j, i = int((x - g.x0) / g.dx), int((y - g.y0) / g.dy)
        if not (0 <= i < g.ny and 0 <= j < g.nx):
            raise MeasuredFieldError(f"({x}, {y}) is outside the grid")
        return float(self.jx[i, j]), float(self.jy[i, j])


def measure_vector_flux(scene: Any, grid: Grid, seeds: Sequence[int] = (1, 2), max_rays: int = 2_000_000) -> MeasuredField:
    """**J** of ``scene`` on ``grid`` by the track-length estimator, from one trace per seed.

    Args:
        scene: The scene; copied for each trace, not changed.
        grid: The cells.
        seeds: At least two, for the noise floor.
        max_rays: The trace's segment cap; reaching it is refused.
    """
    seeds = tuple(int(s) for s in seeds)
    if len(seeds) < 2 or len(set(seeds)) != len(seeds):
        raise MeasuredFieldError(f"at least two different seeds, for the noise floor; got {seeds}")
    traces, emitted = [], []
    for s in seeds:
        segs, em = _trace(scene, s, max_rays)
        traces.append(track_length(segs, grid))
        emitted.append(em)
    jx = sum(t[0] for t in traces) / len(traces)
    jy = sum(t[1] for t in traces) / len(traces)
    k = len(traces)
    var_x = sum((t[0] - jx) ** 2 for t in traces) / (k - 1)
    var_y = sum((t[1] - jy) ** 2 for t in traces) / (k - 1)
    noise = np.sqrt((var_x + var_y) / k)
    labels = set().union(*emitted)
    mean_emitted = {lab: sum(e.get(lab, 0.0) for e in emitted) / k for lab in labels}
    return MeasuredField(grid, jx, jy, tuple(traces), noise, mean_emitted, bool(_random_sources(scene)), seeds)


def lstar_of_beam(power: float, width: float, half_angle_deg: float = 90.0, n: float = 1.0) -> float:
    """L* = P / U for a Lambertian strip of ``width`` emitting ``power`` into ±``half_angle_deg``
    (U = 2 n W sin α): what the analytic **J** (in units of L*) is multiplied by to read in power."""
    if not (power > 0 and width > 0 and 0 < half_angle_deg <= 90 and n > 0):
        raise MeasuredFieldError("power, width and n must be positive, and the half-angle in (0, 90]")
    return power / (2.0 * n * width * math.sin(math.radians(half_angle_deg)))


def divergence(field: MeasuredField) -> Tuple[np.ndarray, np.ndarray]:
    """∇·**J** at the interior cells by central differences, and its noise (the cells' noise
    carried through the same differences), each (ny − 2, nx − 2)."""
    g = field.grid
    div = ((field.jx[1:-1, 2:] - field.jx[1:-1, :-2]) / (2 * g.dx)
           + (field.jy[2:, 1:-1] - field.jy[:-2, 1:-1]) / (2 * g.dy))
    s = field.noise / math.sqrt(2)                     # per component
    sig = np.sqrt((s[1:-1, 2:] ** 2 + s[1:-1, :-2] ** 2) / (2 * g.dx) ** 2
                  + (s[2:, 1:-1] ** 2 + s[:-2, 1:-1] ** 2) / (2 * g.dy) ** 2)
    return div, sig


def analytic_on(grid: Grid, field_fn: Callable[[XY], Tuple[float, float]], sub: int = 4) -> Tuple[np.ndarray, np.ndarray]:
    """An analytic field averaged over each cell (``sub`` × ``sub`` points), as the estimator averages."""
    jx = np.zeros((grid.ny, grid.nx))
    jy = np.zeros((grid.ny, grid.nx))
    for i in range(grid.ny):
        for j in range(grid.nx):
            x0, y0, x1, y1 = grid.cell_box(i, j)
            sx = sy = 0.0
            for a in range(sub):
                for b in range(sub):
                    vx, vy = field_fn((x0 + (a + 0.5) * (x1 - x0) / sub, y0 + (b + 0.5) * (y1 - y0) / sub))
                    sx, sy = sx + vx, sy + vy
            jx[i, j], jy[i, j] = sx / sub ** 2, sy / sub ** 2
    return jx, jy


def crossing_profile(scene: Any, a: XY, b: XY, bins: int, seed: int = 1,
                     max_rays: int = 2_000_000, *, copy_scene: bool = True) -> Tuple[np.ndarray, np.ndarray]:
    """The irradiance on the segment ``a``–``b`` counted from the rays crossing it, the detector's way:
    per bin, the signed power crossing it (positive across its left normal) over the bin's length.
    ``copy_scene=False`` traces the scene itself (one built for this trace, whose elements a scene file
    need not hold).

    Returns:
        (centres along the segment from ``a``, irradiance), each (bins,).
    """
    segs, _ = _trace(scene, seed, max_rays, copy_scene)
    return _crossings(segs, a, b, bins)


def _crossings(segs: Sequence[Tuple[XY, XY, float]], a: XY, b: XY, bins: int) -> Tuple[np.ndarray, np.ndarray]:
    """`crossing_profile`'s count, of segments already traced."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(ux, uy)
    nx_, ny_ = -uy / length, ux / length
    out = np.zeros(bins)
    for (px, py), (qx, qy), power in segs:
        dx, dy = qx - px, qy - py
        den = dx * uy - dy * ux
        if den == 0.0:
            continue
        t = ((a[0] - px) * uy - (a[1] - py) * ux) / den        # along the ray
        s = ((a[0] - px) * dy - (a[1] - py) * dx) / den        # along the segment
        if 0.0 <= t <= 1.0 and 0.0 <= s <= 1.0:
            k = min(int(s * bins), bins - 1)
            out[k] += power * (1.0 if dx * nx_ + dy * ny_ > 0 else -1.0)
    centres = (np.arange(bins) + 0.5) * length / bins
    return centres, out / (length / bins)


def crossing_power(scene: Any, a: XY, b: XY, seed: int = 1,
                   max_rays: int = 2_000_000) -> Tuple[float, Dict[str, float], np.ndarray]:
    """The power crossing the segment ``a``–``b`` across its left normal (less what crosses back), the power
    each source emitted, and where along the segment the crossings fell (their parameters in [0, 1],
    one per crossing ray, for a lit stretch), from one trace.
    """
    segs, emitted = _trace(scene, seed, max_rays)
    ux, uy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(ux, uy)
    nx_, ny_ = -uy / length, ux / length
    total = 0.0
    where = []
    for (px, py), (qx, qy), power in segs:
        dx, dy = qx - px, qy - py
        den = dx * uy - dy * ux
        if den == 0.0:
            continue
        t = ((a[0] - px) * uy - (a[1] - py) * ux) / den
        s = ((a[0] - px) * dy - (a[1] - py) * dx) / den
        if 0.0 <= t <= 1.0 and 0.0 <= s <= 1.0:
            sign = 1.0 if dx * nx_ + dy * ny_ > 0 else -1.0
            total += sign * power
            if sign > 0 and power > 0:
                where.append(s)
    return total, emitted, np.array(where)


@dataclass(frozen=True)
class Disturbance:
    """A measured field against a design field, inside a region.

    Attributes:
        cells: How many cells lie wholly inside the region.
        rms: The RMS over those cells of |J_measured − L* J_design|, power per length.
        noise_rms: The RMS of the measured field's noise over the same cells.
        ratio: rms / noise_rms: about 1 for an undisturbed field (the difference is the noise),
            larger where the mirrors disturb it.
        worst: The cell with the largest difference, in units of the noise's RMS (a cell's own noise,
            from two traces, can be near 0 by chance), (x, y, that ratio).
        lstar: The L* the design field was scaled by.
        relative: The RMS difference over the RMS of the design field there.
        grid: The cells.
        map: Per cell, the difference in units of the RMS noise, NaN outside the region (ny, nx),
            for drawing.
    """

    cells: int
    rms: float
    noise_rms: float
    ratio: float
    worst: Tuple[float, float, float]
    lstar: float
    relative: float
    grid: Optional[Grid] = None
    map: Optional[np.ndarray] = None

    def as_dict(self) -> Dict[str, Any]:
        return {"cells": self.cells, "rms": self.rms, "noise_rms": self.noise_rms, "ratio": self.ratio,
                "worst": list(self.worst), "lstar": self.lstar, "relative": self.relative}


def mirror_disturbance(field: MeasuredField, design: Any, region: Sequence[XY], lstar: float,
                       sub: int = 4) -> Disturbance:
    """The measured **J** against ``design`` (a `vector_flux.LambertianSegments`, an element's
    ``design_field()``) times ``lstar``, over the cells wholly inside the polygon ``region``.

    Raises:
        MeasuredFieldError: No cell lies inside the region, or the field has no noise (no random
            source), so there is nothing to measure the difference against.
    """
    from shapely.geometry import Polygon, box  # noqa: PLC0415
    from .vector_flux import vector_flux  # noqa: PLC0415
    if not field.random_sources:
        raise MeasuredFieldError("the scene has no random source: two traces are the same, so there is no noise "
                                 "floor to measure a disturbance against (set the beam's random mode)")
    poly = Polygon(region)
    g = field.grid
    inside = np.zeros((g.ny, g.nx), dtype=bool)
    for i in range(g.ny):
        for j in range(g.nx):
            inside[i, j] = poly.contains(box(*g.cell_box(i, j)))
    if not inside.any():
        raise MeasuredFieldError("no cell of the grid lies wholly inside the region: a finer grid, or a larger region")

    def fn(p: XY) -> Tuple[float, float]:
        v = vector_flux(design, p)
        return float(v[0]), float(v[1])
    ax, ay = analytic_on(g, fn, sub)
    dx_, dy_ = field.jx - lstar * ax, field.jy - lstar * ay
    diff = np.hypot(dx_, dy_)[inside]
    noise = field.noise[inside]
    rms, noise_rms = float(np.sqrt(np.mean(diff ** 2))), float(np.sqrt(np.mean(noise ** 2)))
    design_rms = float(np.sqrt(np.mean((lstar ** 2) * (ax[inside] ** 2 + ay[inside] ** 2))))
    per = np.where(inside, np.hypot(dx_, dy_) / max(noise_rms, 1e-300), 0.0)
    i, j = np.unravel_index(int(np.argmax(per)), per.shape)
    X, Y = g.centres()
    return Disturbance(int(inside.sum()), rms, noise_rms, rms / noise_rms if noise_rms > 0 else math.inf,
                       (float(X[i, j]), float(Y[i, j]), float(per[i, j])), lstar,
                       rms / design_rms if design_rms > 0 else math.inf, g, np.where(inside, per, np.nan))


__all__ = ["Disturbance", "Grid", "MIN_BRIGHTNESS_EXP", "MeasuredField", "MeasuredFieldError", "analytic_on", "crossing_power",
           "crossing_profile",
           "divergence", "lstar_of_beam", "measure_vector_flux", "mirror_disturbance", "track_length"]
