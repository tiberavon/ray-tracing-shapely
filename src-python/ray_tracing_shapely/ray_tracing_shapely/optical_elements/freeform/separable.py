"""
Python-specific module: separable free-form surfaces and the separable Köhler array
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
Separable surfaces z = f_x(x) + f_y(y), and the separable Köhler array
===============================================================================
A 2D design's section, a Hermite curve through its points (the spline edge
of the 2D glass), is fitted once as a cubic B-spline graph z = f(x)
(`fit_section`). Two such sections make a separable surface exactly: with
f_x = sum a_i N_i and f_y = sum b_j M_j, the tensor-product B-spline of
heights a_i + b_j is f_x(x) + f_y(y), because each basis sums to one
(`separable_surface`). The fit is where the 3D surface departs from the 2D
curve, and it is measured: the largest sag and slope difference over the
section, sampled densely along the curve.

The knots. The Hermite curve is C1, its curvature jumping at every point
(most at a blend's cut points, where the lenticulation's oval meets the tool
radius). Each point's x is a double knot, so the fit is C1 there and can
follow the jump; each segment is cut into ``subdivisions`` spans. The curve
is not a polynomial in x (its parameter runs along the arc), so the fit is
not exact: for a plate of pitch 1 with blends 0.1 (alpha 5 degrees), 3 subdivisions leave
3e-7 in sag and 0.004 degrees in slope.

`SeparableKohlerArray` (C-K3D-01; Chaves section 12.2, the 3D proposal
section 4.4 route 1). A periodic Köhler lens (`PeriodicKohlerLens`) gives
the section in x, another (or the same) in y; both faces of the 3D plate
are separable, z = f_x(x) + f_y(y) - c, with c the y section's height at
its first cell's centre, so that across that centre the 3D faces are the
2D ones. Its cells are the channels in x times those in y, square for one
lens. On the planes through a cell row's centres, where the other
section's slope is nil, a ray stays in its plane and meets the 2D design:
there each cell keeps U1 = U2 = U3 as in 2D (C-KOH-01). Off those planes the
separable sag is not the 3D design, and the light a cell loses is measured,
not bounded (`cell_report`).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .bspline import BSplineSurface, basis

#: Spans per Hermite segment in a fitted section, by default.
SECTION_SUBDIVISIONS = 3
#: Samples per Hermite segment the fit is made and measured on.
SECTION_SAMPLES = 40

XY = Tuple[float, float]


@dataclass(frozen=True)
class SectionFit:
    """A 2D section as a cubic B-spline graph z = f(x).

    Attributes:
        knots: The clamped knot vector over the section's x range.
        coefficients: The control values a_i.
        degree: 3.
        sag_error: The largest |f(x) - z| over the dense samples.
        slope_error: The largest difference in the slope's angle, radians.
    """

    knots: np.ndarray
    coefficients: np.ndarray
    degree: int
    sag_error: float
    slope_error: float

    @property
    def domain(self) -> Tuple[float, float]:
        return float(self.knots[0]), float(self.knots[-1])

    def __call__(self, x, deriv: int = 0) -> np.ndarray:
        """f or its ``deriv``-th derivative at ``x``."""
        x = np.atleast_1d(np.asarray(x, dtype=float))
        return basis(self.knots, self.degree, x, deriv) @ self.coefficients


def _hermite_samples(points: Sequence[XY], tangents: Sequence[XY], samples: int
                     ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(x, z, dz/dx) along the curve, ``samples`` per segment and the last point; each tangent scaled
    by its segment's chord, as the 2D glass's spline edge (core.glass_curves.SplineCurve)."""
    pts = np.asarray(points, dtype=float)
    tans = np.asarray(tangents, dtype=float)
    tans = tans / np.linalg.norm(tans, axis=1, keepdims=True)
    xs, zs, ss = [], [], []
    for k in range(len(pts) - 1):
        p0, p1 = pts[k], pts[k + 1]
        h = float(np.linalg.norm(p1 - p0))
        m0, m1 = tans[k] * h, tans[k + 1] * h
        a, b, c, d = p0, m0, -3 * p0 - 2 * m0 + 3 * p1 - m1, 2 * p0 + m0 - 2 * p1 + m1
        u = np.linspace(0.0, 1.0, samples + 1)[:-1] if k + 2 < len(pts) else np.linspace(0.0, 1.0, samples + 1)
        u = u[:, None]
        pt = a + u * (b + u * (c + u * d))
        dv = b + u * (2 * c + 3 * u * d)
        xs.append(pt[:, 0])
        zs.append(pt[:, 1])
        with np.errstate(divide="ignore", invalid="ignore"):    # a vertical tangent: refused below
            ss.append(dv[:, 1] / dv[:, 0])
    return np.concatenate(xs), np.concatenate(zs), np.concatenate(ss)


def fit_section(points: Sequence[XY], tangents: Sequence[XY], x_range: Optional[Tuple[float, float]] = None,
                subdivisions: int = SECTION_SUBDIVISIONS) -> SectionFit:
    """The Hermite curve through ``points`` (x, z) with ``tangents``, as a cubic B-spline z = f(x).

    Args:
        points, tangents: The curve, as a spline edge's descriptor holds it; in either direction.
        x_range: The fit's domain, inside the curve's x range; by default all of it.
        subdivisions: Spans per segment (module docstring).

    Raises:
        ValueError: If the curve is not a graph over x (x not strictly monotonic along it), or the
            range is not inside it.
    """
    if subdivisions < 1:
        raise ValueError(f"subdivisions must be 1 or more, got {subdivisions}.")
    pts = np.asarray(points, dtype=float)
    if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 2 or len(tangents) != len(pts):
        raise ValueError("a section needs at least 2 (x, z) points and one tangent per point.")
    x, z, slope = _hermite_samples(points, tangents, SECTION_SAMPLES)
    if x[0] > x[-1]:
        x, z, slope = x[::-1], z[::-1], slope[::-1]
        pts = pts[::-1]
    if not (np.all(np.diff(x) > 0.0) and np.all(np.isfinite(slope))):
        raise ValueError("the section is not a graph z = f(x): x does not increase strictly along it.")
    lo, hi = (float(x[0]), float(x[-1])) if x_range is None else (float(x_range[0]), float(x_range[1]))
    tol = 1e-12 * max(1.0, abs(x[0]), abs(x[-1]))
    if not (x[0] - tol <= lo < hi <= x[-1] + tol):
        raise ValueError(f"x_range {x_range} is not inside the section's [{x[0]}, {x[-1]}].")
    keep = (x >= lo) & (x <= hi)
    x, z, slope = x[keep], z[keep], slope[keep]
    breaks = pts[:, 0]
    inner = breaks[(breaks > lo + 1e-9 * (hi - lo)) & (breaks < hi - 1e-9 * (hi - lo))]
    edges = np.concatenate([[lo], inner, [hi]])
    sub = np.concatenate([np.linspace(a, b, subdivisions + 1)[1:-1] for a, b in zip(edges[:-1], edges[1:])])
    knots = np.sort(np.concatenate([np.full(4, lo), np.repeat(inner, 2), sub, np.full(4, hi)]))
    rows = basis(knots, 3, x)
    coef, *_ = np.linalg.lstsq(rows, z, rcond=None)
    sag_error = float(np.abs(rows @ coef - z).max())
    slope_error = float(np.abs(np.arctan(basis(knots, 3, x, 1) @ coef) - np.arctan(slope)).max())
    return SectionFit(knots, coef, 3, sag_error, slope_error)


def separable_surface(fx: SectionFit, fy: SectionFit, offset: float = 0.0) -> BSplineSurface:
    """The surface z = f_x(x) + f_y(y) - offset, exactly: heights a_i + b_j - offset."""
    return BSplineSurface(fx.knots, fy.knots, fx.coefficients[:, None] + fy.coefficients[None, :] - offset,
                          (fx.degree, fy.degree))


def _faces(lens: Any) -> Dict[str, Dict[str, Any]]:
    """The lens's two spline edges, by surface, in its own frame (x from its axis)."""
    curves = [v["curve"] for v in lens.path if "curve" in v]
    if len(curves) != 2:
        raise ValueError(f"a blended Köhler lens has one spline edge per surface; this one has {len(curves)} "
                         f"(a lens with exact corners, blend_width 0, is not a graph to fit).")
    x0 = lens.axis_x
    faces = [{"points": [(p[0] - x0, p[1]) for p in c["points"]], "tangents": c["tangents"]} for c in curves]
    faces.sort(key=lambda c: -np.mean([p[1] for p in c["points"]]))
    return {"top": faces[0], "bottom": faces[1]}


def _cell_edges(lens: Any, surface: str, lo: float, hi: float) -> np.ndarray:
    js = [p[0] - lens.axis_x for p in lens.junctions[surface]]
    return np.array([lo] + [j for j in js if lo < j < hi] + [hi])


class SeparableKohlerArray:
    """A Köhler integrator plate with both faces separable, z = f_x(x) + f_y(y) - c (module docstring).

    The frame: x and y across the plate, z along its axis (the 2D lens's y), the origin on the axis at
    the 2D lens's height origin; the emitter (the beam's side) towards +z.

    Args:
        lens_x: The periodic Köhler lens whose section is the plate's in x (a ``PeriodicKohlerLens``,
            blended).
        lens_y: The section in y; by default ``lens_x`` (square cells).
        subdivisions: Spans per Hermite segment in each fit.

    Attributes:
        top, bottom: The faces, ``BSplineSurface``s over one rectangle.
        fits: Per surface and axis (``("top", "x")``...), the ``SectionFit``.
        cells_x, cells_y: Per surface, the cell edges along each axis: the rims and the junctions.
        offset: Per surface, c.
        etendue_x, etendue_y: The 2D channels' étendues from left to right (U1; the lens's mirror
            half first).
    """

    def __init__(self, lens_x: Any, lens_y: Any = None, subdivisions: int = SECTION_SUBDIVISIONS) -> None:
        lens_y = lens_x if lens_y is None else lens_y
        self.lens_x, self.lens_y = lens_x, lens_y
        faces = {axis: _faces(lens) for axis, lens in (("x", lens_x), ("y", lens_y))}
        self.domain: Dict[str, Tuple[float, float]] = {}
        for axis in ("x", "y"):
            spans = [(min(p[0] for p in f["points"]), max(p[0] for p in f["points"])) for f in faces[axis].values()]
            self.domain[axis] = (max(s[0] for s in spans), min(s[1] for s in spans))
        self.fits: Dict[Tuple[str, str], SectionFit] = {
            (surface, axis): fit_section(faces[axis][surface]["points"], faces[axis][surface]["tangents"],
                                         self.domain[axis], subdivisions)
            for surface in ("top", "bottom") for axis in ("x", "y")}
        self.cells_x = {s: _cell_edges(lens_x, s, *self.domain["x"]) for s in ("top", "bottom")}
        self.cells_y = {s: _cell_edges(lens_y, s, *self.domain["y"]) for s in ("top", "bottom")}
        self.offset: Dict[str, float] = {}
        for surface in ("top", "bottom"):
            edges = self.cells_y[surface]
            right = int(np.searchsorted(edges, 0.0, side="right"))       # the first cell right of the axis
            centre = 0.5 * (edges[right - 1] + edges[right]) if right < len(edges) else 0.0
            self.offset[surface] = float(self.fits[(surface, "y")](centre)[0])
        self.top = separable_surface(self.fits[("top", "x")], self.fits[("top", "y")], self.offset["top"])
        self.bottom = separable_surface(self.fits[("bottom", "x")], self.fits[("bottom", "y")],
                                        self.offset["bottom"])
        self.etendue_x = _etendues(lens_x)
        self.etendue_y = _etendues(lens_y)

    # --- queries ----------------------------------------------------------------------------------

    def centres(self, axis: str, surface: str = "top") -> np.ndarray:
        """The cells' centres along ``axis``, left to right."""
        edges = (self.cells_x if axis == "x" else self.cells_y)[surface]
        return 0.5 * (edges[:-1] + edges[1:])

    def cell_of(self, x, y, surface: str = "top") -> Tuple[np.ndarray, np.ndarray]:
        """The cell (i, j) of each point (x, y), counted from 0 at the left and the front; -1 outside."""
        if surface not in ("top", "bottom"):
            raise ValueError(f"surface is 'top' or 'bottom', got {surface!r}")
        out = []
        for v, edges in ((x, self.cells_x[surface]), (y, self.cells_y[surface])):
            v = np.atleast_1d(np.asarray(v, dtype=float))
            k = np.searchsorted(edges, v, side="right") - 1
            k = np.where(v == edges[-1], len(edges) - 2, k)
            out.append(np.where((v < edges[0]) | (v > edges[-1]), -1, k))
        return out[0], out[1]

    def on_axis_slope(self) -> float:
        """The largest |df_y/dy| (and |df_x/dx|) at the cells' centres, both faces: how far a ray in a
        centre plane is pushed out of it."""
        worst = 0.0
        for surface in ("top", "bottom"):
            for axis in ("x", "y"):
                worst = max(worst, float(np.abs(self.fits[(surface, axis)](self.centres(axis, surface), 1)).max()))
        return worst

    def cell_report(self, entry_xy, exit_xy, weights=None, axis_loss=None) -> Dict[str, Any]:
        """Where the light that entered each cell left: per top cell (i, j), the flux that entered, the
        share that left through the bottom cell (i, j), and its loss; with ``axis_loss``, beside it the
        separable prediction 1 - (1 - L_x[i])(1 - L_y[j]) and the excess over it (the off-axis loss).

        Args:
            entry_xy: (N, 2) where each ray entered the top.
            exit_xy: (N, 2) where it left the bottom; NaN for a ray that did not.
            weights: Each ray's flux; by default 1.
            axis_loss: (L_x, L_y): each column's and each row's loss in 2D (a 2D channel's crosstalk
                under the same beam's angle in that plane, `kohler_view.channel_report`), left to right.
        """
        entry_xy = np.asarray(entry_xy, dtype=float)
        exit_xy = np.asarray(exit_xy, dtype=float)
        w = np.ones(len(entry_xy)) if weights is None else np.asarray(weights, dtype=float)
        ti, tj = self.cell_of(entry_xy[:, 0], entry_xy[:, 1], "top")
        ok = np.all(np.isfinite(exit_xy), axis=1)
        bi, bj = self.cell_of(np.where(ok, exit_xy[:, 0], np.inf), np.where(ok, exit_xy[:, 1], np.inf), "bottom")
        kept = ok & (ti == bi) & (tj == bj) & (ti >= 0) & (tj >= 0)
        nx, ny = len(self.cells_x["top"]) - 1, len(self.cells_y["top"]) - 1
        entered = np.zeros((nx, ny))
        stayed = np.zeros((nx, ny))
        inside = (ti >= 0) & (tj >= 0)
        np.add.at(entered, (ti[inside], tj[inside]), w[inside])
        np.add.at(stayed, (ti[kept], tj[kept]), w[kept])
        with np.errstate(invalid="ignore", divide="ignore"):
            share = np.where(entered > 0, stayed / entered, np.nan)
        cells: List[Dict[str, Any]] = [{"cell": [i, j], "entered": float(entered[i, j]),
                                        "kept": float(share[i, j]), "loss": float(1.0 - share[i, j])}
                                       for i in range(nx) for j in range(ny) if entered[i, j] > 0]
        total = float(entered.sum())
        out = {"cells": cells, "entered": total, "kept": float(stayed.sum() / total) if total else float("nan")}
        if axis_loss is not None:
            lx, ly = (np.asarray(v, dtype=float) for v in axis_loss)
            if lx.shape != (nx,) or ly.shape != (ny,):
                raise ValueError(f"axis_loss needs {nx} column and {ny} row losses, got {lx.shape} and {ly.shape}.")
            for c in cells:
                i, j = c["cell"]
                c["predicted"] = float(1.0 - (1.0 - lx[i]) * (1.0 - ly[j]))
                c["excess"] = c["loss"] - c["predicted"]
            predicted = sum(c["entered"] * c["predicted"] for c in cells) / total if total else float("nan")
            out |= {"predicted_loss": predicted, "excess": (1.0 - out["kept"]) - predicted}
        return out

    def report(self) -> Dict[str, Any]:
        """The array in numbers (JSON-ready): the fits' residuals, the cells, the 2D étendues and the
        cells' 3D étendue U_x U_y (the separable product, in the cells' order)."""
        return {
            "domain": {k: list(v) for k, v in self.domain.items()},
            "fits": {f"{s}_{a}": {"sag_error": f.sag_error, "slope_error_deg": math.degrees(f.slope_error),
                                  "controls": int(f.coefficients.size)} for (s, a), f in self.fits.items()},
            "cells_x": {s: v.tolist() for s, v in self.cells_x.items()},
            "cells_y": {s: v.tolist() for s, v in self.cells_y.items()},
            "offset": dict(self.offset), "on_axis_slope": self.on_axis_slope(),
            "etendue_x": list(self.etendue_x), "etendue_y": list(self.etendue_y),
            "cell_etendue": [[ux * uy for uy in self.etendue_y] for ux in self.etendue_x],
        }

    def to_dict(self) -> Dict[str, Any]:
        """The plate as plain data: both faces (C-FREEFORM-01) and the cells."""
        return {"type": "separable_kohler", "top": self.top.to_dict(), "bottom": self.bottom.to_dict(),
                "cells_x": {s: v.tolist() for s, v in self.cells_x.items()},
                "cells_y": {s: v.tolist() for s, v in self.cells_y.items()}}


def _etendues(lens: Any) -> List[float]:
    right = [c.u1 for c in lens.march.channels]
    return list(reversed(right)) + right


__all__ = ["SECTION_SAMPLES", "SECTION_SUBDIVISIONS", "SectionFit", "SeparableKohlerArray", "fit_section",
           "separable_surface"]
