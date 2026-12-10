"""
Python-specific module: Köhler pair -- two separable lenslet plates across a gap, one shifted or turned, traced ray by ray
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
The periodic pair of lenslet plates, in 3D (C-K3D-06)
===============================================================================
`prisms.kohler_plates.periodic_plates` designs the pair in 2D. Here each
plate's lenslet face is that section in x and in y, z = f(x) + f(y) - c
(`separable_surface`), square cells, and its other face is flat. Plate 2 is
moved by (dx, dy) and turned about the axis by an angle.

The frame: z = 0 at plate 1's junctions, on the axis; the light comes down
from +z.

`trace` is exact geometry in NumPy: each lenslet face met by Newton's method
kept in a bracket (between the face's lowest and highest points a ray meets
it once, its slope being below the face's), Snell's law at the four faces,
no reflections. It knows which cell each ray enters and leaves by, so the
**crosstalk** (light leaving by a neighbour's lenslet) is counted, not
inferred. Optiland's trace of the same plates is the check
(`ray_tracing_shapely_optiland.kohler_pair`).

What a turn should do. A cell at (x, y) has its exit lenslet moved by about
phi (-y, x): its beam tilts by that over f. Cells tilted differently add up
to a wider beam. It is clean while no cell moves past the clean shift, which
for cells lit out to a half-width R is phi = (1 - c) p / (2 R).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import numpy as np

from .bspline import BSplineSurface, local_basis
from .separable import SECTION_SUBDIVISIONS, SectionFit, fit_section, separable_surface

#: A ray meets a lenslet face to this, in pitches.
_TOL = 1e-13


def _value(fit: SectionFit, x: np.ndarray, deriv: int = 0) -> np.ndarray:
    """``fit(x, deriv)``, by the few basis functions that are not zero at each x."""
    first, b = local_basis(fit.knots, fit.degree, x, deriv)
    return (fit.coefficients[first[:, None] + np.arange(fit.degree + 1)] * b).sum(axis=1)


def _refract(d: np.ndarray, m: np.ndarray, k: float) -> Tuple[np.ndarray, np.ndarray]:
    """Directions ``d`` refracted at unit normals ``m`` (either way round), k = n1 / n2; and where it can."""
    c = -np.sum(m * d, axis=1)
    m = np.where(c[:, None] < 0.0, -m, m)
    c = np.abs(c)
    under = 1.0 - k * k * (1.0 - c * c)
    return k * d + (k * c - np.sqrt(np.maximum(under, 0.0)))[:, None] * m, under >= 0.0


@dataclass(frozen=True)
class PairTrace:
    """Rays traced through a pair.

    Attributes:
        entry: (N, 3), where each met plate 1's lenslets.
        exit: (N, 3), where it left plate 2's; NaN for one that did not.
        direction: (N, 3) unit, as it left; NaN likewise.
        cell_in, cell_out: (N, 2), the cell (column, row from 0) it came in and went out by; -1 for none.
        weight: (N,), its power.
    """
    entry: np.ndarray
    exit: np.ndarray
    direction: np.ndarray
    cell_in: np.ndarray
    cell_out: np.ndarray
    weight: np.ndarray

    @property
    def through(self) -> np.ndarray:
        """The rays that left plate 2's lenslets."""
        return np.isfinite(self.direction[:, 0])

    @property
    def kept(self) -> np.ndarray:
        """The rays that left by the cell they came in by."""
        return self.through & (self.cell_in == self.cell_out).all(axis=1)

    def report(self) -> Dict[str, float]:
        """As shares of the light that came in: ``kept``, ``crosstalk`` (out by another cell) and ``lost`` (not
        out of plate 2's lenslets); and of all the light that left, its mean angles and its rms spread about
        them, in degrees (of the mean and rms of the tangents)."""
        total = float(self.weight.sum())
        out = {"kept": float(self.weight[self.kept].sum()) / total,
               "crosstalk": float(self.weight[self.through & ~self.kept].sum()) / total,
               "lost": float(self.weight[~self.through].sum()) / total}
        t = self.direction[self.through, :2] / -self.direction[self.through, 2:]
        w = self.weight[self.through]
        mean = np.average(t, axis=0, weights=w)
        rms = np.sqrt(np.average((t - mean) ** 2, axis=0, weights=w))
        deg = np.degrees(np.arctan(np.concatenate([mean, rms])))
        return out | dict(zip(("tilt_x_deg", "tilt_y_deg", "rms_x_deg", "rms_y_deg"), map(float, deg)))


class SeparableKohlerPair:
    """The 3D pair of a 2D one (module docstring).

    Args:
        plate1, plate2: `kohler_plates.periodic_plates`' pair: its entrance plate, then its exit plate.
        subdivisions: Spans per Hermite segment in each section's fit.

    Attributes:
        entrance, exit: The lenslet faces, `BSplineSurface`s over one square, in the frame above.
        faces: The flat faces' heights, plate 1's then plate 2's.
        n, pitch, count, focal_length, fill, clean_shift: The 2D pair's.

    Raises:
        ValueError: Not such a pair.
    """

    def __init__(self, plate1: Any, plate2: Any, subdivisions: int = SECTION_SUBDIVISIONS) -> None:
        from ..prisms.kohler_plates import PeriodicKohlerPlate  # noqa: PLC0415
        for p, which in ((plate1, "entrance"), (plate2, "exit")):
            if not isinstance(p, PeriodicKohlerPlate) or p.which != which:
                raise ValueError("SeparableKohlerPair takes a periodic pair: its entrance plate, then its exit plate")
        same = ("pitch", "count", "faces", "half_angle_deg", "n_lens", "p0")
        if any(getattr(plate1, k) != getattr(plate2, k) for k in same):
            raise ValueError("the two plates are not of one design")
        self.plate1, self.plate2 = plate1, plate2
        x0, z0 = plate1.p0
        self.n, self.pitch, self.count = plate1.n_lens, plate1.pitch, plate1.count
        self.focal_length, self.fill, self.clean_shift = plate1.focal_length, plate1.fill, plate1.clean_shift
        self.half_angle_deg, self.beam_half_angle_deg = plate1.half_angle_deg, plate1.beam_half_angle_deg
        self.faces = (plate1.faces[0] - z0, plate1.faces[1] - z0)
        self.half_width = self.count * self.pitch
        self.fits: Dict[str, SectionFit] = {}
        self.offset: Dict[str, float] = {}
        for key, p in (("entrance", plate1), ("exit", plate2)):
            # its lenslets' edge, not the flat one (two points): of the plate as built, wherever it now is
            c = max((v["curve"] for v in p.as_built().path if "curve" in v), key=lambda c: len(c["points"]))
            self.fits[key] = fit_section([(q[0] - x0, q[1] - z0) for q in c["points"]], c["tangents"],
                                         (-self.half_width, self.half_width), subdivisions)
            self.offset[key] = float(self.fits[key](0.5 * self.pitch)[0])
        self.entrance, self.exit = (self._surface(k) for k in ("entrance", "exit"))

    def _surface(self, key: str) -> BSplineSurface:
        return separable_surface(self.fits[key], self.fits[key], self.offset[key])

    def clean_turn_deg(self, lit: Optional[int] = None) -> float:
        """The turn up to which no light crosses to a neighbour, the cells lit out to ``lit`` from the axis
        (default all but each side's last): (1 - c) p / (2 R)."""
        cells = max(1, self.count - 1) if lit is None else int(lit)
        return math.degrees(0.5 * (1.0 - self.fill) / cells)

    def cell_of(self, xy: np.ndarray) -> np.ndarray:
        """The cell (column, row) of points in a plate's own frame, from 0; -1 outside."""
        k = np.floor((np.asarray(xy, dtype=float) + self.half_width) / self.pitch).astype(int)
        inside = (np.abs(xy) <= self.half_width).all(axis=1)
        return np.where(inside[:, None], np.clip(k, 0, 2 * self.count - 1), -1)

    # --- rays ---------------------------------------------------------------------------------------

    def beam(self, rays: int, half_angle_deg: Optional[float] = None, lit: Optional[int] = None
             ) -> Tuple[np.ndarray, np.ndarray]:
        """(points, directions) of a round beam straight down, even in étendue, aimed at plate 1's junctions'
        level over a square of ``lit`` cells each side of the axis (default all but the last). The points are
        spread evenly, not at random: the same call gives the same rays."""
        beta = self.beam_half_angle_deg if half_angle_deg is None else float(half_angle_deg)
        cells = max(1, self.count - 1) if lit is None else int(lit)
        if not 0.0 < beta < 90.0 or not 1 <= cells <= self.count or rays < 1:
            raise ValueError(f"a beam of one ray or more, between 0 and 90 degrees, on 1 to {self.count} cells a "
                             f"side; got {rays} rays of {beta} degrees on {cells}")
        g = 1.1673039782614187                                  # the R4 sequence's: g^5 = g + 1
        k = np.arange(1, rays + 1)
        u = (0.5 + k[:, None] / g ** np.arange(1, 5)) % 1.0
        across = 2 * cells                                      # each cell in turn: the sequence is one cell's
        cell = np.stack([k % across, (k // across) % across], axis=1)
        xy = self.pitch * (cell + u[:, :2] - cells)
        s, phi = math.sin(math.radians(beta)) * np.sqrt(u[:, 2]), 2.0 * math.pi * u[:, 3]
        d = np.stack([s * np.cos(phi), s * np.sin(phi), -np.sqrt(1.0 - s * s)], axis=1)
        start = self.pitch
        return np.column_stack([xy - start * d[:, :2] / -d[:, 2:], np.full(rays, start)]), d

    def _meet(self, key: str, o: np.ndarray, d: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Where rays going down meet a lenslet face over its square, and its unit normals; a ray that meets
        it outside the square is given where it would meet the face's edge carried on."""
        fit, w = self.fits[key], self.half_width
        lo, hi = fit.coefficients.min() * 2.0 - self.offset[key], fit.coefficients.max() * 2.0 - self.offset[key]
        t0, t1 = (hi + 1e-9 - o[:, 2]) / d[:, 2], (lo - 1e-9 - o[:, 2]) / d[:, 2]
        t = 0.5 * (t0 + t1)

        def at(t: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
            p = o + t[:, None] * d
            x, y = np.clip(p[:, 0], -w, w), np.clip(p[:, 1], -w, w)
            return p, x, y

        for _ in range(60):
            p, x, y = at(t)
            above = p[:, 2] - (_value(fit, x) + _value(fit, y) - self.offset[key])
            t0, t1 = np.where(above > 0.0, t, t0), np.where(above > 0.0, t1, t)
            slope = d[:, 2] - _value(fit, x, 1) * d[:, 0] - _value(fit, y, 1) * d[:, 1]
            new = t - above / np.where(slope < 0.0, slope, -1.0)
            new = np.where((new > t0) & (new < t1), new, 0.5 * (t0 + t1))
            done = np.abs(new - t).max(initial=0.0) <= _TOL * self.pitch
            t = new
            if done:
                break
        p, x, y = at(t)
        m = np.stack([-_value(fit, x, 1), -_value(fit, y, 1), np.ones(len(x))], axis=1)
        return p, m / np.linalg.norm(m, axis=1, keepdims=True)

    def trace(self, points: np.ndarray, directions: np.ndarray, shift: Tuple[float, float] = (0.0, 0.0),
              turn_deg: float = 0.0, weight: Optional[np.ndarray] = None) -> PairTrace:
        """Rays going down, from above plate 1, through both plates: plate 2 turned by ``turn_deg`` about the
        axis (from x towards y), then moved by ``shift``. A ray that meets a lenslet face past its edge, or
        is reflected whole, is lost; Fresnel reflections and the sides are not traced."""
        o, d = (np.atleast_2d(np.asarray(a, dtype=float)) for a in (points, directions))
        d = d / np.linalg.norm(d, axis=1, keepdims=True)
        if o.shape != d.shape or o.shape[1] != 3 or not (d[:, 2] < 0.0).all():
            raise ValueError("as many points as directions, (N, 3) each, every direction going down")
        w = np.ones(len(o)) if weight is None else np.asarray(weight, dtype=float)
        up = np.tile([0.0, 0.0, 1.0], (len(o), 1))
        entry, m = self._meet("entrance", o, d)
        cell_in = self.cell_of(entry[:, :2])
        ok = (cell_in >= 0).all(axis=1)
        d, can = _refract(d, m, 1.0 / self.n)
        ok &= can
        p = entry
        for z, k in zip(self.faces, (self.n, 1.0 / self.n)):    # the two flat faces
            p = p + ((z - p[:, 2]) / d[:, 2])[:, None] * d
            ok &= (np.abs(p[:, :2]) <= self.half_width).all(axis=1) if k > 1.0 else True
            new, can = _refract(d, up, k)
            ok &= can
            d = np.where(can[:, None], new, d)
        c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
        turn = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        move = np.array([float(shift[0]), float(shift[1]), 0.0])
        at, along = (p - move) @ turn, d @ turn                 # in plate 2's frame
        ok &= (np.abs(at[:, :2]) <= self.half_width).all(axis=1)
        q, m = self._meet("exit", at, along)
        cell_out = self.cell_of(q[:, :2])
        ok &= (cell_out >= 0).all(axis=1)
        out, can = _refract(along, m, self.n)
        ok &= can
        nan = np.where(ok, 0.0, np.nan)[:, None]
        return PairTrace(entry, q @ turn.T + move + nan, out @ turn.T + nan, cell_in,
                         np.where(ok[:, None], cell_out, -1), w)

    def report(self) -> Dict[str, Any]:
        """The pair in numbers (JSON-ready): its fits' residuals and its ranges."""
        return {"pitch": self.pitch, "count": self.count, "n": self.n, "faces": list(self.faces),
                "focal_length": self.focal_length, "fill": self.fill, "clean_shift": self.clean_shift,
                "clean_turn_deg": self.clean_turn_deg(),
                "fits": {k: {"sag_error": f.sag_error, "slope_error_deg": math.degrees(f.slope_error)}
                         for k, f in self.fits.items()}}


__all__ = ["PairTrace", "SeparableKohlerPair"]
