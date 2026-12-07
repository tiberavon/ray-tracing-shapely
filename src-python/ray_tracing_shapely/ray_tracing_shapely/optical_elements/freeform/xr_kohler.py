"""
Python-specific module: the XR Köhler concentrator (Chaves §12.3)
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
An XR Köhler concentrator: four mirror sectors, four refractive sectors
===============================================================================
Chaves §12.3, Figs. 12.30-12.32. Sunlight falls along -z on a square primary
mirror of half-width a, centre C at the origin, made of four quadrants p_k.
Above it a glass secondary, a square of half-width w, carries the receiver
(a square of half-width r) on its flat top at z_R; its lower face is four
quadrants s_k. Quadrant k has signs (s_x, s_y):

- p_k is a paraboloid with a vertical axis through (s_x d, s_y d), its focus
  F_k = (s_x d, s_y d, f) on s_k: it images the sun onto s_k.
- s_k is a Cartesian oval of revolution about the line P_k R_k, P_k the
  primary's outer corner (s_x a, s_y a, z_p) and R_k the receiver's opposite
  corner (-s_x r, -s_y r, z_R): |X - P_k| + n |X - R_k| = S_k, through F_k.
  It images p_k onto the receiver, P_k sharply onto R_k.

The oval's vertex is on its axis, and the sector must face the primary, so
F_k is placed ON the line P_k R_k (at height f: one fixed point in d, since
P_k depends on d). The thickness t = z_R - f is then the root that sends the
ray from C, refracted at F_k, to the receiver's near corner (s_x r, s_y r):
the image of the quadrant's inner corner. The secondary's half-width is a
fraction ``SECONDARY_FILL`` of the largest square its oval sectors cover
below z_R (beyond it an oval meets the receiver's plane).

Neighbouring sectors are mirror images, so both faces are continuous with a
fold on x = 0 and y = 0: each is fitted as one B-spline with a C0 crease
there (``creased_knots``); a paraboloid quadrant is a polynomial, exact.

``trace`` is a reference trace through the closed forms (sun disc uniform in
solid angle, tilted (tx, ty)); ``spot_report`` measures a spot against the
receiver (C-K3D-02).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import numpy as np

from .bspline import creased_knots
from .fit import HeightFieldFit, fit_height_field

#: The sun's angular radius [deg].
SUN_HALF_DEG = 0.265
#: The secondary's half-width, as a fraction of the largest square its sectors cover.
SECONDARY_FILL = 0.92
#: Samples along the ray (and along z) before the first crossing of an oval is bisected.
_SCAN = 129
#: Bisection steps.
_BISECT = 60
#: Quadrants as signs (s_x, s_y).
QUADRANTS = ((1, 1), (-1, 1), (-1, -1), (1, -1))


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def _refract(d: np.ndarray, m: np.ndarray, k: float) -> np.ndarray:
    """Directions ``d`` refracted at unit normals ``m`` (either orientation), index ratio k = n1 / n2."""
    c = -np.sum(m * d, axis=-1)
    m = np.where(c[..., None] < 0.0, -m, m)
    c = np.abs(c)
    root = np.sqrt(np.maximum(1.0 - k * k * (1.0 - c * c), 0.0))
    return k * d + (k * c - root)[..., None] * m


@dataclass(frozen=True)
class XRTrace:
    """A reference trace: ``points`` (k, 2) on the receiver's plane, of rays that met their own mirror and
    oval sectors; the fractions of all rays shaded by the secondary, missing the mirror and missing the
    secondary."""
    points: np.ndarray
    kept: float
    shaded: float
    missed_primary: float
    missed_secondary: float


@dataclass(frozen=True)
class XRKohler:
    """An XR Köhler concentrator (module docstring); lengths in the primary's units.

    Attributes:
        half_width: a, the primary's half-width.
        focal: f, the foci's height (the paraboloids' vertices are at z = 0).
        receiver: r, the receiver's half-width.
        n: The secondary's index.
        offset: d, the paraboloids' axes at (±d, ±d).
        thickness: t = z_R - f.
        secondary: w, the secondary's half-width.
    """
    half_width: float
    focal: float
    receiver: float
    n: float
    offset: float
    thickness: float
    secondary: float

    @property
    def receiver_z(self) -> float:
        return self.focal + self.thickness

    # -- closed forms ------------------------------------------------------------------------------------------
    def corner(self, sx: int, sy: int) -> np.ndarray:
        """P_k, the primary's outer corner."""
        a = self.half_width
        return np.array([sx * a, sy * a, self._paraboloid(sx * a, sy * a, sx, sy)])

    def target(self, sx: int, sy: int) -> np.ndarray:
        """R_k, the receiver's corner opposite the quadrant."""
        return np.array([-sx * self.receiver, -sy * self.receiver, self.receiver_z])

    def focus(self, sx: int, sy: int) -> np.ndarray:
        """F_k."""
        return np.array([sx * self.offset, sy * self.offset, self.focal])

    def path(self, sx: int, sy: int) -> float:
        """S_k, the oval's optical path from P_k to R_k."""
        F = self.focus(sx, sy)
        return float(np.linalg.norm(F - self.corner(sx, sy)) + self.n * np.linalg.norm(F - self.target(sx, sy)))

    def _paraboloid(self, x, y, sx, sy):
        d = self.offset
        return ((x - sx * d) ** 2 + (y - sy * d) ** 2) / (4.0 * self.focal)

    def _oval(self, X: np.ndarray, sx: int, sy: int) -> np.ndarray:
        P, R = self.corner(sx, sy), self.target(sx, sy)
        return np.linalg.norm(X - P, axis=-1) + self.n * np.linalg.norm(X - R, axis=-1) - self.path(sx, sy)

    def oval_normal(self, X: np.ndarray, sx: int, sy: int) -> np.ndarray:
        """The oval's unit normal at points X (the gradient of its path)."""
        P, R = self.corner(sx, sy), self.target(sx, sy)
        return _unit(_unit(X - P) + self.n * _unit(X - R))

    @staticmethod
    def _signs(x, y) -> Tuple[np.ndarray, np.ndarray]:
        return np.where(np.asarray(x) >= 0.0, 1, -1), np.where(np.asarray(y) >= 0.0, 1, -1)

    def primary_sag(self, x, y) -> np.ndarray:
        """The mirror's height at (x, y), each point on its own quadrant's paraboloid."""
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        sx, sy = self._signs(x, y)
        return self._paraboloid(x, y, sx, sy)

    def primary_normal(self, x, y) -> np.ndarray:
        """The mirror's unit normal, upward."""
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        sx, sy = self._signs(x, y)
        d, f2 = self.offset, 2.0 * self.focal
        return _unit(np.stack([-(x - sx * d) / f2, -(y - sy * d) / f2, np.ones(np.shape(x))], axis=-1))

    def _sector_sag(self, x: np.ndarray, y: np.ndarray, sx: int, sy: int) -> Tuple[np.ndarray, np.ndarray]:
        """The lowest crossing of oval k on each vertical line below z_R, and whether there is one."""
        zg = np.linspace(self.focal - 2.0 * self.thickness - self.half_width, self.receiver_z, _SCAN)

        def g(z):
            return self._oval(np.stack([x, y, np.broadcast_to(z, x.shape)], axis=-1), sx, sy)

        values = np.array([g(z) for z in zg])
        change = np.sign(values[1:]) != np.sign(values[:-1])
        has = change.any(axis=0)
        i = np.argmax(change, axis=0)
        lo, hi = zg[i], zg[i + 1]
        glo = g(lo)
        for _ in range(_BISECT):
            mid = 0.5 * (lo + hi)
            gm = g(mid)
            same = np.sign(gm) == np.sign(glo)
            lo, glo, hi = np.where(same, mid, lo), np.where(same, gm, glo), np.where(same, hi, mid)
        return 0.5 * (lo + hi), has

    def secondary_sag(self, x, y) -> np.ndarray:
        """The secondary's lower face at (x, y), each point on its own quadrant's oval; NaN where the oval
        does not pass below z_R."""
        x, y = np.atleast_1d(np.asarray(x, dtype=float)), np.atleast_1d(np.asarray(y, dtype=float))
        x, y = np.broadcast_arrays(x, y)
        out = np.full(x.shape, np.nan)
        sx, sy = self._signs(x, y)
        for qx, qy in QUADRANTS:
            sel = (sx == qx) & (sy == qy)
            if sel.any():
                z, has = self._sector_sag(x[sel], y[sel], qx, qy)
                out[sel] = np.where(has, z, np.nan)
        return out

    def secondary_normal(self, x, y) -> np.ndarray:
        """The secondary's unit normal at (x, y), downward (toward the primary)."""
        x, y = np.atleast_1d(np.asarray(x, dtype=float)), np.atleast_1d(np.asarray(y, dtype=float))
        x, y = np.broadcast_arrays(x, y)
        X = np.stack([x, y, self.secondary_sag(x, y)], axis=-1)
        out = np.full(X.shape, np.nan)
        sx, sy = self._signs(x, y)
        for qx, qy in QUADRANTS:
            sel = (sx == qx) & (sy == qy)
            m = self.oval_normal(X[sel], qx, qy)
            out[sel] = np.where(m[:, 2:3] > 0.0, -m, m)
        return out

    # -- the reference trace -----------------------------------------------------------------------------------
    def trace(self, n_rays: int, tilt_deg: Tuple[float, float] = (0.0, 0.0), sun_half_deg: float = SUN_HALF_DEG,
              seed: int = 0) -> XRTrace:
        """Sunlight on the whole primary square, tilted ``tilt_deg`` (toward +x, +y), through the closed forms
        to the receiver's plane."""
        a, w, zR = self.half_width, self.secondary, self.receiver_z
        rng = np.random.default_rng(seed)
        x0, y0 = rng.uniform(-a, a, n_rays), rng.uniform(-a, a, n_rays)
        cos_max = math.cos(math.radians(sun_half_deg))
        ct = 1.0 - rng.uniform(0.0, 1.0, n_rays) * (1.0 - cos_max)
        st, ph = np.sqrt(np.maximum(1.0 - ct * ct, 0.0)), rng.uniform(0.0, 2.0 * math.pi, n_rays)
        local = np.stack([st * np.cos(ph), st * np.sin(ph), -ct], axis=-1)
        tx, ty = (math.radians(v) for v in tilt_deg)
        axis = _unit(np.array([math.tan(tx), math.tan(ty), -1.0]))
        e1 = _unit(np.cross(axis, [0.0, 1.0, 0.0]) if abs(axis[1]) < 0.9 else np.cross(axis, [1.0, 0.0, 0.0]))
        e2 = np.cross(e1, axis)
        e1 = np.cross(axis, e2)
        D = local[:, :1] * e1 + local[:, 1:2] * e2 - local[:, 2:3] * axis
        # Rays aimed at (x0, y0) on z = 0, started above the receiver.
        top = zR + 1.0
        O = np.stack([x0, y0, np.zeros(n_rays)], axis=-1) - (top / -D[:, 2])[:, None] * D
        at_r = O + ((zR - O[:, 2]) / D[:, 2])[:, None] * D
        shaded = (np.abs(at_r[:, 0]) <= w) & (np.abs(at_r[:, 1]) <= w)
        # The mirror: the nearest root of each quadrant's paraboloid that lies in that quadrant.
        best, X, Nm = np.full(n_rays, np.inf), np.zeros((n_rays, 3)), np.zeros((n_rays, 3))
        for qx, qy in QUADRANTS:
            cx, cy, f4 = qx * self.offset, qy * self.offset, 4.0 * self.focal
            ox, oy, oz = O[:, 0] - cx, O[:, 1] - cy, O[:, 2]
            A = D[:, 0] ** 2 + D[:, 1] ** 2
            B = 2.0 * (ox * D[:, 0] + oy * D[:, 1]) - f4 * D[:, 2]
            Cc = ox ** 2 + oy ** 2 - f4 * oz
            disc = np.maximum(B * B - 4.0 * A * Cc, 0.0)
            safe = np.where(A > 1e-14, A, 1.0)
            roots = np.stack([np.where(A > 1e-14, (-B - np.sqrt(disc)) / (2 * safe), -Cc / B),
                              np.where(A > 1e-14, (-B + np.sqrt(disc)) / (2 * safe), np.inf)])
            roots = np.where(roots > 0.0, roots, np.inf)
            t = roots.min(axis=0)
            H = O + np.where(np.isfinite(t), t, 0.0)[:, None] * D
            own = (np.isfinite(t) & (np.sign(H[:, 0]) == qx) & (np.sign(H[:, 1]) == qy)
                   & (np.abs(H[:, 0]) <= a) & (np.abs(H[:, 1]) <= a))
            take = own & (t < best)
            best = np.where(take, t, best)
            X[take] = H[take]
        hit_primary = np.isfinite(best) & ~shaded
        Nm[hit_primary] = self.primary_normal(X[hit_primary, 0], X[hit_primary, 1])
        Dr = D - 2.0 * np.sum(D * Nm, axis=1)[:, None] * Nm
        # The secondary: the first crossing of each oval below z_R that lies in its own sector.
        idx = np.flatnonzero(hit_primary)
        Xs, Ds = X[idx], Dr[idx]
        t_top = (zR - Xs[:, 2]) / Ds[:, 2]
        best2, Y, K = np.full(idx.size, np.inf), np.zeros((idx.size, 3)), np.zeros((idx.size, 2), dtype=int)
        for qx, qy in QUADRANTS:
            def h(tt, qx=qx, qy=qy):
                return self._oval(Xs + tt[:, None] * Ds, qx, qy)
            ts = np.linspace(0.0, 1.0, _SCAN)[:, None] * t_top[None, :]
            hs = np.array([h(t) for t in ts])
            change = np.sign(hs[1:]) != np.sign(hs[:-1])
            has = change.any(axis=0) & (t_top > 0.0)
            i = np.argmax(change, axis=0)
            cols = np.arange(idx.size)
            lo, hi = ts[i, cols], ts[i + 1, cols]
            hlo = h(lo)
            for _ in range(_BISECT):
                mid = 0.5 * (lo + hi)
                hm = h(mid)
                same = np.sign(hm) == np.sign(hlo)
                lo, hlo, hi = np.where(same, mid, lo), np.where(same, hm, hlo), np.where(same, hi, mid)
            Q = Xs + hi[:, None] * Ds
            own = (has & (np.sign(Q[:, 0]) == qx) & (np.sign(Q[:, 1]) == qy)
                   & (np.abs(Q[:, 0]) <= w) & (np.abs(Q[:, 1]) <= w))
            take = own & (hi < best2)
            best2 = np.where(take, hi, best2)
            Y[take], K[take] = Q[take], (qx, qy)
        hit_secondary = np.isfinite(best2)
        points = np.zeros((idx.size, 2))
        for qx, qy in QUADRANTS:
            sel = hit_secondary & (K[:, 0] == qx) & (K[:, 1] == qy)
            if sel.any():
                Dg = _refract(Ds[sel], self.oval_normal(Y[sel], qx, qy), 1.0 / self.n)
                points[sel] = (Y[sel] + ((zR - Y[sel, 2]) / Dg[:, 2])[:, None] * Dg)[:, :2]
        n = float(n_rays)
        return XRTrace(points[hit_secondary], hit_secondary.sum() / n, shaded.sum() / n,
                       (~shaded & ~np.isfinite(best)).sum() / n, (~hit_secondary).sum() / n)

    # -- the faces as B-splines --------------------------------------------------------------------------------
    def _grid(self, half: float, samples: int) -> Tuple[np.ndarray, np.ndarray]:
        g = (np.arange(samples) + 0.5) / samples * half             # cell centres: none on the fold
        g = np.concatenate([-g[::-1], g])
        X, Y = np.meshgrid(g, g)
        return X.ravel(), Y.ravel()

    def primary_surface(self, spans: int = 2, samples: int = 24) -> HeightFieldFit:
        """The mirror as one B-spline over its square, folded on x = 0 and y = 0 (exact: each quadrant is a
        paraboloid)."""
        a = self.half_width
        x, y = self._grid(a, samples)
        P = np.stack([x, y, self.primary_sag(x, y)], axis=-1)
        k = creased_knots(-a, a, spans, (0.0,))
        return fit_height_field(P, self.primary_normal(x, y), ((-a, a), (-a, a)), None, knots=(k, k),
                                smoothing=0.0)

    def secondary_surface(self, spans: int = 8, samples: int = 40) -> HeightFieldFit:
        """The secondary's lower face as one folded B-spline, as the glass's thickness below the receiver's
        plane: h(x, y) = z_R - z, the face a plate turned upside down at z_R carries (``rx = pi``; the face is
        symmetric in y)."""
        w = self.secondary
        x, y = self._grid(w, samples)
        z = self.secondary_sag(x, y)
        m = self.secondary_normal(x, y)
        P = np.stack([x, y, self.receiver_z - z], axis=-1)
        normals = np.stack([m[:, 0], m[:, 1], -m[:, 2]], axis=-1)       # h = z_R - z: the slopes change sign
        k = creased_knots(-w, w, spans, (0.0,))
        return fit_height_field(P, normals, ((-w, w), (-w, w)), None, knots=(k, k), smoothing=0.0)

    def to_dict(self) -> Dict[str, Any]:
        return {"half_width": self.half_width, "focal": self.focal, "receiver": self.receiver, "n": self.n,
                "offset": self.offset, "thickness": self.thickness, "secondary": self.secondary,
                "receiver_z": self.receiver_z}


def spot_report(points, receiver: float, quantile: float = 0.005) -> Dict[str, float]:
    """A spot on the receiver's plane: the fraction inside the receiver's square, and its edges (the
    ``quantile`` and 1 - ``quantile`` points in x and in y) against ±receiver."""
    P = np.asarray(points, dtype=float)
    inside = (np.abs(P[:, 0]) <= receiver) & (np.abs(P[:, 1]) <= receiver)
    (x0, x1), (y0, y1) = (np.quantile(P[:, i], [quantile, 1.0 - quantile]) for i in (0, 1))
    return {"inside": float(inside.mean()), "x0": float(x0), "x1": float(x1), "y0": float(y0), "y1": float(y1),
            "edge_offset": float(max(abs(abs(v) - receiver) for v in (x0, x1, y0, y1))),
            "centroid": tuple(float(v) for v in P.mean(axis=0))}


def _dome(design: XRKohler) -> float:
    """The largest square (half-width) on which every sector's oval passes below z_R."""
    lo, hi = 0.0, design.half_width
    for _ in range(30):
        w = 0.5 * (lo + hi)
        g = np.linspace(0.0, w, 33)
        X, Y = np.meshgrid(g, g)
        z, has = design._sector_sag(X.ravel(), Y.ravel(), 1, 1)
        ok = bool(np.all(has)) and bool(np.all(design.receiver_z - z > 1e-9))
        lo, hi = (w, hi) if ok else (lo, w)
    return lo


def design_xr_kohler(half_width: float = 1.0, focal: float = 2.0, receiver: float = 0.06, n: float = 1.5,
                     secondary: Optional[float] = None) -> XRKohler:
    """Place the foci on the ovals' axes and solve the thickness (module docstring).

    Args:
        half_width: The primary's half-width a.
        focal: The foci's height f above the paraboloids' vertices.
        receiver: The receiver's half-width r.
        n: The secondary's index.
        secondary: The secondary's half-width; by default ``SECONDARY_FILL`` of the largest square its
            sectors cover.

    Raises:
        ValueError: If no thickness sends C's ray through F_1 to the receiver's near corner, or ``secondary``
            leaves the sectors' square.
    """
    a, f, r = float(half_width), float(focal), float(receiver)

    def place(t: float) -> XRKohler:
        d = 0.0
        for _ in range(200):
            trial = XRKohler(a, f, r, n, d, t, 0.0)
            P, R = trial.corner(1, 1), trial.target(1, 1)
            u = (f - P[2]) / (R[2] - P[2])
            d_new = float(P[0] + u * (R[0] - P[0]))
            if abs(d_new - d) <= 1e-15 * max(1.0, a):
                break
            d = d_new
        return XRKohler(a, f, r, n, d_new, t, 0.0)

    def miss(t: float) -> float:
        trial = place(t)
        F = trial.focus(1, 1)
        C = np.array([0.0, 0.0, float(trial.primary_sag(0.0, 0.0))])
        out = _refract(_unit(F - C)[None, :], trial.oval_normal(F[None, :], 1, 1), 1.0 / n)[0]
        return float((F + out * (trial.receiver_z - F[2]) / out[2])[0] - r)

    ts = np.linspace(1e-3 * a, a, 400)
    values = [miss(t) for t in ts]
    for i in range(len(ts) - 1):
        if values[i] * values[i + 1] < 0.0:
            lo, hi = ts[i], ts[i + 1]
            flo = values[i]
            for _ in range(200):
                mid = 0.5 * (lo + hi)
                fm = miss(mid)
                if fm * flo > 0.0:
                    lo, flo = mid, fm
                else:
                    hi = mid
                if hi - lo < 1e-15 * a:
                    break
            design = place(0.5 * (lo + hi))
            break
    else:
        raise ValueError(f"no thickness sends the centre's ray to the receiver's corner (miss {values[0]:.3g} "
                         f"to {values[-1]:.3g}).")
    dome = _dome(design)
    w = SECONDARY_FILL * dome if secondary is None else float(secondary)
    if not 0.0 < w <= dome:
        raise ValueError(f"the secondary's half-width {w} leaves the sectors' square (half-width {dome:.6g}).")
    return XRKohler(a, f, r, n, design.offset, design.thickness, w)


__all__ = ["QUADRANTS", "SECONDARY_FILL", "SUN_HALF_DEG", "XRKohler", "XRTrace", "design_xr_kohler",
           "spot_report"]
