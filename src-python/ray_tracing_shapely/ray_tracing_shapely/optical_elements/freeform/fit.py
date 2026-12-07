"""
Python-specific module: a height field fitted to points and normals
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
A B-spline height field fitted to a design's points AND normals
===============================================================================
An SMS design gives points with their normals; a face fitted to the points
alone can lose what the normals carry (the 2D finding F116: between the
design rays the pair images only as well as the normals are held). Here both
are fitted at once, by least squares, linear in the control heights:

    S(x_i, y_i) = z_i,   S_x = -n_x / n_z,   S_y = -n_y / n_z

the slope rows weighted by ``slope_weight`` (a length: a slope error of e
counts as a sag error of e times it), plus a small penalty on the heights'
second differences in x and in y (``smoothing``), which holds the control
heights the data does not reach (a lens's rectangle beyond its round edge).
Each point touches (p + 1)(q + 1) heights only, so the normal equations are
accumulated from those (summed by index pair), and solved once.

The residuals are measured at the data, in sag and in the normal's angle.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

from .bspline import BSplineSurface, local_basis

_CHUNK = 4000


@dataclass(frozen=True)
class HeightFieldFit:
    """A fitted surface and how well it holds its data.

    Attributes:
        surface: The ``BSplineSurface``.
        sag_error: The largest |S(x, y) - z| over the points (rms in ``sag_rms``).
        normal_error_deg: The largest angle between the surface's normal and the data's (rms in
            ``normal_rms_deg``).
    """
    surface: BSplineSurface
    sag_error: float
    sag_rms: float
    normal_error_deg: float
    normal_rms_deg: float

    def report(self) -> Dict[str, float]:
        return {"sag_error": self.sag_error, "sag_rms": self.sag_rms, "normal_error_deg": self.normal_error_deg,
                "normal_rms_deg": self.normal_rms_deg, "controls": list(self.surface.heights.shape)}


def _local(knots: np.ndarray, p: int, x: np.ndarray, deriv: int) -> Tuple[np.ndarray, np.ndarray]:
    """Each point's first nonzero basis index and its p + 1 values (or derivatives)."""
    return local_basis(knots, p, x, deriv)


def _second_differences(m: int) -> np.ndarray:
    d = np.zeros((max(m - 2, 0), m))
    for i in range(m - 2):
        d[i, i:i + 3] = (1.0, -2.0, 1.0)
    return d


def fit_height_field(points, normals, domain: Tuple[Tuple[float, float], Tuple[float, float]],
                     counts: Optional[Tuple[int, int]], degree: Tuple[int, int] = (3, 3), slope_weight: float = 1.0,
                     smoothing: float = 1e-8, knots: Optional[Tuple[Sequence[float], Sequence[float]]] = None
                     ) -> HeightFieldFit:
    """The B-spline height field over ``domain`` with ``counts`` control heights a side (uniform clamped knots)
    nearest the points and their normals (module docstring).

    Args:
        points: (N, 3) points inside the domain.
        normals: (N, 3) their normals (either orientation; n_z must not vanish).
        domain: ((x0, x1), (y0, y1)).
        counts: Control heights along x and along y (uniform clamped knots); None with ``knots``.
        degree: (p, q).
        slope_weight: The slope rows' weight, a length.
        smoothing: The second-difference penalty, relative to the data's own weight per height.
        knots: Clamped knot vectors (x, y) over ``domain`` in place of the uniform ones, e.g. with a crease
            (``creased_knots``) where the face has one; ``counts`` is then ignored.

    Raises:
        ValueError: A point outside the domain, a normal lying in the plane, too few controls for the degree,
            knots not spanning the domain.
    """
    P = np.asarray(points, dtype=float)
    Nv = np.asarray(normals, dtype=float)
    if P.ndim != 2 or P.shape[1] != 3 or Nv.shape != P.shape:
        raise ValueError("points and normals must be (N, 3) arrays of the same length.")
    (x0, x1), (y0, y1) = domain
    if np.any(P[:, 0] < x0) or np.any(P[:, 0] > x1) or np.any(P[:, 1] < y0) or np.any(P[:, 1] > y1):
        raise ValueError(f"points outside the domain {domain}.")
    if np.any(np.abs(Nv[:, 2]) < 1e-9 * np.linalg.norm(Nv, axis=1)):
        raise ValueError("a normal lies in the plane: the face is not a height field there.")
    p, q = (int(v) for v in degree)
    if knots is None:
        nx, ny = (int(v) for v in counts)
        if nx < p + 1 or ny < q + 1:
            raise ValueError(f"at least {p + 1} x {q + 1} controls for degree {degree}, got {counts}.")
        tx = np.concatenate([np.full(p, x0), np.linspace(x0, x1, nx - p + 1), np.full(p, x1)])
        ty = np.concatenate([np.full(q, y0), np.linspace(y0, y1, ny - q + 1), np.full(q, y1)])
    else:
        tx, ty = (np.asarray(k, dtype=float) for k in knots)
        for t, lo, hi in ((tx, x0, x1), (ty, y0, y1)):
            if not (math.isclose(t[0], lo, abs_tol=1e-12) and math.isclose(t[-1], hi, abs_tol=1e-12)):
                raise ValueError(f"the knots run from {t[0]} to {t[-1]}, the domain from {lo} to {hi}.")
        nx, ny = len(tx) - p - 1, len(ty) - q - 1
    m = nx * ny
    G = np.zeros((m, m))
    rhs = np.zeros(m)
    sx_data = -Nv[:, 0] / Nv[:, 2]
    sy_data = -Nv[:, 1] / Nv[:, 2]
    for lo in range(0, len(P), _CHUNK):
        sl = slice(lo, lo + _CHUNK)
        x, y = P[sl, 0], P[sl, 1]
        ix, vx0 = _local(tx, p, x, 0)
        iy, vy0 = _local(ty, q, y, 0)
        _, vx1 = _local(tx, p, x, 1)
        _, vy1 = _local(ty, q, y, 1)
        idx = ((ix[:, None, None] + np.arange(p + 1)[None, :, None]) * ny
               + (iy[:, None, None] + np.arange(q + 1)[None, None, :])).reshape(len(x), -1)
        for rows, target, w in ((np.einsum("ka,kb->kab", vx0, vy0), P[sl, 2], 1.0),
                                (np.einsum("ka,kb->kab", vx1, vy0), sx_data[sl], slope_weight),
                                (np.einsum("ka,kb->kab", vx0, vy1), sy_data[sl], slope_weight)):
            r = rows.reshape(len(x), -1) * w
            pairs = (idx[:, :, None] * m + idx[:, None, :]).ravel()
            G += np.bincount(pairs, weights=(r[:, :, None] * r[:, None, :]).ravel(), minlength=m * m).reshape(m, m)
            rhs += np.bincount(idx.ravel(), weights=(r * (target * w)[:, None]).ravel(), minlength=m)
    if smoothing > 0.0:
        scale = smoothing * max(float(np.trace(G)) / m, 1e-300)
        dx, dy = _second_differences(nx), _second_differences(ny)
        G += scale * (np.kron(dx.T @ dx, np.eye(ny)) + np.kron(np.eye(nx), dy.T @ dy))
    heights = np.linalg.solve(G, rhs).reshape(nx, ny)
    surface = BSplineSurface(tx, ty, heights, (p, q))
    err = surface.sag(P[:, 0], P[:, 1]) - P[:, 2]
    fitted = surface.normal(P[:, 0], P[:, 1])
    data = Nv / np.linalg.norm(Nv, axis=1, keepdims=True) * np.sign(Nv[:, 2:3])
    ang = np.degrees(np.arctan2(np.linalg.norm(np.cross(fitted, data), axis=1), np.sum(fitted * data, axis=1)))
    return HeightFieldFit(surface, float(np.abs(err).max()), float(math.sqrt(np.mean(err ** 2))),
                          float(ang.max()), float(math.sqrt(np.mean(ang ** 2))))


def fit_cut_height_field(strips: Sequence[Tuple[Any, Any]], cuts: Sequence[float], y_range: Tuple[float, float],
                         spans: Tuple[int, int], degree: Tuple[int, int] = (3, 3), slope_weight: float = 1.0,
                         smoothing: float = 1e-8) -> HeightFieldFit:
    """A height field with a step at each of ``cuts`` (x values, increasing, the first and last the domain's
    ends): strip k, between cuts k and k + 1, fitted on its own to its own points and normals ``strips[k]``
    (``fit_height_field``, ``spans`` uniform spans in x and y), the strips joined into one B-spline by knots of
    multiplicity p + 1 at the cuts, where it may jump (a Köhler face's lenticulations, each its own surface).
    A strip's points on a cut stay its own. The residuals are over all the strips.

    Raises:
        ValueError: Cuts not increasing, a strip count that is not the cuts', a point outside its strip, or a
            strip with too few points to fit.
    """
    cuts = np.asarray(cuts, dtype=float)
    if cuts.ndim != 1 or len(cuts) < 2 or np.any(np.diff(cuts) <= 0.0):
        raise ValueError("cuts must be at least two increasing x values.")
    if len(strips) != len(cuts) - 1:
        raise ValueError(f"{len(cuts) - 1} strips between {len(cuts)} cuts, got {len(strips)}.")
    p, q = (int(v) for v in degree)
    sx, sy = (int(v) for v in spans)
    ty = np.concatenate([np.full(q, y_range[0]), np.linspace(y_range[0], y_range[1], sy + 1), np.full(q, y_range[1])])
    knots, heights, all_p, all_n = [], [], [], []
    for k, ((points, normals), a, b) in enumerate(zip(strips, cuts[:-1], cuts[1:])):
        P = np.asarray(points, dtype=float)
        Nv = np.asarray(normals, dtype=float)
        tol = 1e-9 * max(1.0, abs(a), abs(b))
        if np.any(P[:, 0] < a - tol) or np.any(P[:, 0] > b + tol):
            raise ValueError(f"strip {k} has points outside [{a:.6g}, {b:.6g}].")
        if len(P) < (sx + p) * (sy + q):                    # each point: a height and two slopes
            raise ValueError(f"strip {k}, [{a:.6g}, {b:.6g}], holds {len(P)} points: too few to fit "
                             f"{sx + p} x {sy + q} heights.")
        P = P.copy()
        P[:, 0] = np.clip(P[:, 0], a, b)
        tx = np.concatenate([np.full(p, a), np.linspace(a, b, sx + 1), np.full(p, b)])
        fit = fit_height_field(P, Nv, ((a, b), (float(y_range[0]), float(y_range[1]))), None,
                               degree, slope_weight, smoothing, knots=(tx, ty))
        knots.append(tx if k == 0 else tx[p + 1:])
        heights.append(fit.surface.heights)
        all_p.append(P)
        all_n.append(Nv)
    surface = BSplineSurface(np.concatenate(knots), ty, np.vstack(heights), (p, q))
    errs, angs = [], []
    for k, (P, Nv) in enumerate(zip(all_p, all_n)):
        # A strip's own points on its right cut are judged against its own polynomial, just left of the cut.
        x = np.where(P[:, 0] >= cuts[k + 1], np.nextafter(cuts[k + 1], -np.inf), P[:, 0])
        errs.append(surface.sag(x, P[:, 1]) - P[:, 2])
        fitted = surface.normal(x, P[:, 1])
        data = Nv / np.linalg.norm(Nv, axis=1, keepdims=True) * np.sign(Nv[:, 2:3])
        angs.append(np.degrees(np.arctan2(np.linalg.norm(np.cross(fitted, data), axis=1),
                                          np.sum(fitted * data, axis=1))))
    err, ang = np.concatenate(errs), np.concatenate(angs)
    return HeightFieldFit(surface, float(np.abs(err).max()), float(math.sqrt(np.mean(err ** 2))),
                          float(ang.max()), float(math.sqrt(np.mean(ang ** 2))))


__all__ = ["HeightFieldFit", "fit_cut_height_field", "fit_height_field"]
