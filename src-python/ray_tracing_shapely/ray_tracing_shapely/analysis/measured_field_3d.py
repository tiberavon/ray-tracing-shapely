"""
Python-specific module: measured field 3D -- the vector flux J and the density u of light in 3D, measured from rays on a meridional section, with their error and the rays it takes to resolve them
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
PYTHON-SPECIFIC MODULE: measured field in 3D (`C-FIELD-06`)
===============================================================================
`field_3d` gives the analytic **J** of Lambertian discs and polygons;
`measured_field` measures **J** from a 2D trace. This module measures it from
3D rays, for optics revolved about an axis (z): on a meridional section of
ring-shaped cells (ρ from ``rho_edges``, z from ``z_edges``, any spacing),
each cell the volume V = π (ρ₂² − ρ₁²)(z₂ − z₁), the field averaged around
the axis.

**The track-length estimator.** Each straight segment (from p₀ to p₁, power
P, its axis the third coordinate) is cut exactly where it crosses a cell's
planes (z) and cylinders (ρ: a quadratic in the segment's parameter). Over a
piece inside one cell, ∫ **t**·ρ̂ ds = ρ_end − ρ_start and ∫ t_z ds =
z_end − z_start, so a cell's sums are exact:

    J_ρ = Σ P (ρ_b − ρ_a) / V,  J_z = Σ P (z_b − z_a) / V,  u = Σ P ℓ / V.

**J** is power per area (the rays' unit per mm²) and u, the scalar density,
power per area too (Σ P ℓ / V); |**J**| / u is 1 for a collimated beam and
falls as the light's cone widens (a Lambertian half-space gives 1/2), so it
shows the light's cone at each point, inside glass too.

**The error, and enough rays.** The rays come in independent groups (each a
batch traced with its own seed); a cell's value is the groups' mean and its
standard error their spread over √G. The map is **resolved** when the
relative error of |**J**| is under ``tol`` (2 %) in every cell of the
smallest set that carries ``cover`` (90 %) of the light (cells ranked by
their u V, the power-length in them). `resolve_rz` adds groups until that
holds or ``max_groups`` is spent, and says which. A fixed set of rays (a ray
file) cannot be added to: `finest_supported` merges cells until the set
resolves them and gives that cell size; `measure_rz` with ``fixed=True``
refuses a grid finer than it, saying so.

**What is checked against it:** a Lambertian disc's rays in free space give
`field_3d.disk_vector_flux` times its basic radiance (`lambertian_disc_rays`,
L* = P / (π² r²)), averaged over each cell as the estimator averages it
(`analytic_on_rz`); the flux through a plane (`flux_through_plane`, Σ J_z
over a row of rings) is the power the rays carry across it; in a lossless
medium the flux leaving a closed region is zero (`divergence_rz`, within
the noise, where the field is smooth over three cells).

**Flow lines** (`flow_lines_rz`) follow the measured **J** (bilinear between
cell centres, a midpoint step); `equal_flux_starts` places their starts so
that equal power flows between neighbours, as the field theory draws them.

Units: mm; power in the rays' unit.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

import numpy as np

#: A map is resolved at this relative error of |J| ...
TOLERANCE = 0.02
#: ... in the cells that carry this share of the light.
COVER = 0.90


class FieldResolutionError(ValueError):
    """A grid, a set of rays or a request the 3D field cannot be measured on, with the reason."""


@dataclass(frozen=True)
class RZGrid:
    """Ring cells about the z axis: radii ``rho_edges`` (from 0 or more, increasing) and heights ``z_edges``."""

    rho_edges: Tuple[float, ...]
    z_edges: Tuple[float, ...]

    def __post_init__(self) -> None:
        r, z = np.asarray(self.rho_edges, float), np.asarray(self.z_edges, float)
        if len(r) < 2 or len(z) < 2 or r[0] < 0.0 or np.any(np.diff(r) <= 0.0) or np.any(np.diff(z) <= 0.0):
            raise FieldResolutionError("a grid needs two or more increasing edges each way, its radii from 0 or more")

    @classmethod
    def uniform(cls, rho_max: float, z0: float, z1: float, nr: int, nz: int, rho_min: float = 0.0) -> "RZGrid":
        return cls(tuple(np.linspace(rho_min, rho_max, nr + 1)), tuple(np.linspace(z0, z1, nz + 1)))

    @property
    def shape(self) -> Tuple[int, int]:
        """(nz, nr): rows are heights, columns radii."""
        return len(self.z_edges) - 1, len(self.rho_edges) - 1

    def volumes(self) -> np.ndarray:
        r, z = np.asarray(self.rho_edges), np.asarray(self.z_edges)
        return np.outer(np.diff(z), math.pi * np.diff(r * r))

    def centres(self) -> Tuple[np.ndarray, np.ndarray]:
        """Cell centres as (nz, nr) arrays R and Z."""
        r, z = np.asarray(self.rho_edges), np.asarray(self.z_edges)
        return np.meshgrid(0.5 * (r[1:] + r[:-1]), 0.5 * (z[1:] + z[:-1]))

    def coarsened(self, k: int) -> "RZGrid":
        """Every ``k`` cells merged each way (the last ones as many as are left)."""
        r, z = list(self.rho_edges), list(self.z_edges)
        return RZGrid(tuple(r[::k] if (len(r) - 1) % k == 0 else r[::k] + [r[-1]]),
                      tuple(z[::k] if (len(z) - 1) % k == 0 else z[::k] + [z[-1]]))

    def as_dict(self) -> dict:
        return {"rho_edges": list(self.rho_edges), "z_edges": list(self.z_edges)}


def track_sums_rz(p0: np.ndarray, p1: np.ndarray, power: np.ndarray, grid: RZGrid,
                  block: int = 4000) -> np.ndarray:
    """The power-length sums of segments (``p0`` to ``p1``, (k, 3), the axis the third coordinate; ``power`` (k,))
    over each cell: an array (3, nz, nr) of Σ P Δρ, Σ P Δz and Σ P ℓ (divide by the volumes for J_ρ, J_z, u)."""
    p0, p1, w = np.asarray(p0, float), np.asarray(p1, float), np.asarray(power, float)
    nz, nr = grid.shape
    out = np.zeros((3, nz, nr))
    re, ze = np.asarray(grid.rho_edges), np.asarray(grid.z_edges)
    keep = (w != 0.0) & np.all(np.isfinite(p0), axis=1) & np.all(np.isfinite(p1), axis=1)
    p0, p1, w = p0[keep], p1[keep], w[keep]
    for k in range(0, len(w), block):
        a, b, pw = p0[k:k + block], p1[k:k + block], w[k:k + block]
        d = b - a
        length = np.linalg.norm(d, axis=1)
        q0, dq = a[:, :2], d[:, :2]
        aa = (dq * dq).sum(axis=1)
        bb = 2.0 * (q0 * dq).sum(axis=1)
        cc = (q0 * q0).sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            tz = (ze[None, :] - a[:, 2:3]) / d[:, 2:3]
            disc = bb[:, None] ** 2 - 4.0 * aa[:, None] * (cc[:, None] - re[None, :] ** 2)
            root = np.sqrt(np.where(disc > 0.0, disc, np.nan))
            t1 = (-bb[:, None] - root) / (2.0 * aa[:, None])
            t2 = (-bb[:, None] + root) / (2.0 * aa[:, None])
        cuts = np.concatenate([tz, t1, t2], axis=1)
        cuts = np.where(np.isfinite(cuts) & (cuts > 0.0) & (cuts < 1.0), cuts, 1.0)
        ts = np.concatenate([np.zeros((len(pw), 1)), np.sort(cuts, axis=1), np.ones((len(pw), 1))], axis=1)
        ta, tb = ts[:, :-1], ts[:, 1:]
        use = tb > ta
        pa = a[:, None, :] + ta[..., None] * d[:, None, :]
        pb = a[:, None, :] + tb[..., None] * d[:, None, :]
        pm = 0.5 * (pa + pb)
        rm, zm = np.hypot(pm[..., 0], pm[..., 1]), pm[..., 2]
        col = np.searchsorted(re, rm, side="right") - 1
        row = np.searchsorted(ze, zm, side="right") - 1
        use &= (col >= 0) & (col < nr) & (row >= 0) & (row < nz)
        if not use.any():
            continue
        P = np.broadcast_to(pw[:, None], ta.shape)[use]
        dr = (np.hypot(pb[..., 0], pb[..., 1]) - np.hypot(pa[..., 0], pa[..., 1]))[use]
        dz = (pb[..., 2] - pa[..., 2])[use]
        dl = ((tb - ta) * length[:, None])[use]
        idx = (row[use], col[use])
        np.add.at(out[0], idx, P * dr)
        np.add.at(out[1], idx, P * dz)
        np.add.at(out[2], idx, P * dl)
    return out


@dataclass
class FieldRZ:
    """The measured field on a grid, from G groups of rays (`FieldAccumulator.field`).

    Attributes:
        grid: The cells.
        J_rho, J_z, u: The groups' mean, power per mm², (nz, nr).
        se_rho, se_z, se_u: Their standard errors (the groups' spread over √G; NaN for one group).
        groups, rays: The groups and the rays in all of them.
        sums: Each group's power-length sums (G, 3, nz, nr), so cells can be merged (`finest_supported`).
    """

    grid: RZGrid
    J_rho: np.ndarray
    J_z: np.ndarray
    u: np.ndarray
    se_rho: np.ndarray
    se_z: np.ndarray
    se_u: np.ndarray
    groups: int
    rays: int
    sums: np.ndarray = field(repr=False)

    @property
    def magnitude(self) -> np.ndarray:
        return np.hypot(self.J_rho, self.J_z)

    @property
    def se_magnitude(self) -> np.ndarray:
        m = self.magnitude
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(m > 0.0, np.hypot(self.J_rho * self.se_rho, self.J_z * self.se_z) / m,
                            np.hypot(self.se_rho, self.se_z))

    @property
    def relative_error(self) -> np.ndarray:
        """se(|J|) / |J| (inf where |J| is 0)."""
        m = self.magnitude
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(m > 0.0, self.se_magnitude / m, np.inf)

    @property
    def cone_ratio(self) -> np.ndarray:
        """|J| / u: 1 for a collimated beam, lower as the cone widens (NaN where no light)."""
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(self.u > 0.0, self.magnitude / self.u, np.nan)

    def carrying(self, cover: float = COVER) -> np.ndarray:
        """The smallest set of cells that carries ``cover`` of the light (ranked by u V), as a mask."""
        uv = (self.u * self.grid.volumes()).ravel()
        order = np.argsort(uv)[::-1]
        total = uv.sum()
        mask = np.zeros(uv.shape, bool)
        if total <= 0.0:
            return mask.reshape(self.u.shape)
        n = int(np.searchsorted(np.cumsum(uv[order]), cover * total) + 1)
        mask[order[:n]] = True
        return mask.reshape(self.u.shape)

    def resolution(self, tol: float = TOLERANCE, cover: float = COVER) -> "Resolution":
        """Whether the map is resolved: the relative error of |J| in the cells carrying ``cover`` of the light."""
        m = self.carrying(cover)
        rel = self.relative_error[m]
        worst = float(rel.max()) if rel.size else math.inf
        return Resolution(bool(rel.size) and worst <= tol, worst, float(np.quantile(rel, 0.5)) if rel.size else math.inf,
                          int(m.sum()), tol, cover, self.groups, self.rays)

    def as_dict(self) -> dict:
        """Plain numbers (JSON), without the groups' sums."""
        return {"grid": self.grid.as_dict(), "groups": self.groups, "rays": self.rays,
                **{k: getattr(self, k).tolist() for k in ("J_rho", "J_z", "u", "se_rho", "se_z", "se_u")}}

    @classmethod
    def from_dict(cls, d: dict) -> "FieldRZ":
        arr = {k: np.asarray(d[k], float) for k in ("J_rho", "J_z", "u", "se_rho", "se_z", "se_u")}
        return cls(RZGrid(**d["grid"]), groups=int(d["groups"]), rays=int(d["rays"]), sums=np.zeros((0,)), **arr)


@dataclass(frozen=True)
class Resolution:
    """How well a map is resolved (`FieldRZ.resolution`): whether every cell carrying ``cover`` of the light has a
    relative error of |J| under ``tol``, the worst and the median of those cells, how many they are, and the groups
    and rays it took."""

    resolved: bool
    worst: float
    median: float
    cells: int
    tol: float
    cover: float
    groups: int
    rays: int

    def groups_needed(self) -> int:
        """The groups the worst cell would need to reach ``tol`` (its error falls as 1/√G): an estimate."""
        if not math.isfinite(self.worst):
            raise FieldResolutionError("no cell carries light: the groups needed cannot be estimated")
        return max(self.groups, math.ceil(self.groups * (self.worst / self.tol) ** 2))


class FieldAccumulator:
    """Groups of rays added one at a time on one grid (memory bounded by the grid, not by the rays)."""

    def __init__(self, grid: RZGrid) -> None:
        self.grid = grid
        self._sums: List[np.ndarray] = []
        self.rays = 0

    def add(self, p0: np.ndarray, p1: np.ndarray, power: np.ndarray, rays: int) -> None:
        """One independent group: its segments, and the rays they came from."""
        self._sums.append(track_sums_rz(p0, p1, power, self.grid))
        self.rays += int(rays)

    def field(self) -> FieldRZ:
        if not self._sums:
            raise FieldResolutionError("no rays added")
        return field_from_sums(self.grid, np.array(self._sums), self.rays)


def field_from_sums(grid: RZGrid, sums: np.ndarray, rays: int) -> FieldRZ:
    """The field of groups' power-length sums (G, 3, nz, nr) on ``grid``."""
    g = len(sums)
    v = grid.volumes()
    per = sums / v[None, None]
    mean = per.mean(axis=0)
    se = per.std(axis=0, ddof=1) / math.sqrt(g) if g > 1 else np.full_like(mean, np.nan)
    return FieldRZ(grid, mean[0], mean[1], mean[2], se[0], se[1], se[2], g, int(rays), sums)


def _merge(grid: RZGrid, sums: np.ndarray, k: int) -> Tuple[RZGrid, np.ndarray]:
    coarse = grid.coarsened(k)
    nz, nr = grid.shape
    rows = np.minimum(np.arange(nz) // k, coarse.shape[0] - 1)
    cols = np.minimum(np.arange(nr) // k, coarse.shape[1] - 1)
    out = np.zeros(sums.shape[:2] + coarse.shape)
    np.add.at(out, (slice(None), slice(None), rows[:, None], cols[None, :]), sums)
    return coarse, out


def finest_supported(f: FieldRZ, tol: float = TOLERANCE, cover: float = COVER,
                     factors: Sequence[int] = (1, 2, 3, 4, 6, 8, 12, 16)) -> Tuple[Optional[int], Optional[FieldRZ]]:
    """The least merging factor at which a fixed set of rays resolves the map, and the merged field (None, None
    if none does)."""
    if f.sums.size == 0:
        raise FieldResolutionError("this field keeps no groups' sums to merge")
    for k in factors:
        grid, sums = _merge(f.grid, f.sums, k) if k > 1 else (f.grid, f.sums)
        merged = field_from_sums(grid, sums, f.rays)
        if merged.resolution(tol, cover).resolved:
            return k, merged
    return None, None


def measure_rz(groups: Sequence[Tuple[np.ndarray, np.ndarray, np.ndarray, int]], grid: RZGrid, *,
               tol: float = TOLERANCE, cover: float = COVER, fixed: bool = False) -> FieldRZ:
    """The field of given groups of rays (each ``(p0, p1, power, rays)``). With ``fixed`` (a ray file: no more rays
    can be drawn) a grid the set does not resolve is refused, with the finest cells it does resolve.

    Raises:
        FieldResolutionError: ``fixed`` and the grid not resolved.
    """
    acc = FieldAccumulator(grid)
    for p0, p1, w, n in groups:
        acc.add(p0, p1, w, n)
    f = acc.field()
    if fixed and not f.resolution(tol, cover).resolved:
        k, merged = finest_supported(f, tol, cover)
        if k is None:
            raise FieldResolutionError(f"these {f.rays} rays resolve no merging of this grid to {tol:.0%} in the cells "
                                       f"that carry {cover:.0%} of the light")
        dr = float(np.max(np.diff(merged.grid.rho_edges)))
        dz = float(np.max(np.diff(merged.grid.z_edges)))
        raise FieldResolutionError(f"these {f.rays} rays resolve cells of {dr:.3g} × {dz:.3g} mm (ρ × z, {k} × the "
                                   f"grid's) to {tol:.0%} in the cells that carry {cover:.0%} of the light, not finer")
    return f


def resolve_rz(group: Callable[[int], Tuple[np.ndarray, np.ndarray, np.ndarray, int]], grid: RZGrid, *,
               tol: float = TOLERANCE, cover: float = COVER, min_groups: int = 8, max_groups: int = 64,
               extra: Sequence[RZGrid] = (), progress: Optional[Callable[[int, "Resolution"], None]] = None
               ) -> Tuple[FieldRZ, List[FieldRZ], Resolution]:
    """Groups of rays drawn (``group(k)``: the k-th group's segments, from 0) until ``grid``'s map is resolved,
    at least ``min_groups`` and at most ``max_groups``. ``extra`` grids are filled from the same rays. Returns the
    field, the extra grids' fields and the resolution reached (``resolved`` False if the budget ended first)."""
    if min_groups < 2 or max_groups < min_groups:
        raise FieldResolutionError("at least two groups, and max_groups at least min_groups")
    main, more = FieldAccumulator(grid), [FieldAccumulator(g) for g in extra]
    res = None
    for k in range(max_groups):
        p0, p1, w, n = group(k)
        main.add(p0, p1, w, n)
        for acc in more:
            acc.add(p0, p1, w, n)
        if k + 1 >= min_groups:
            res = main.field().resolution(tol, cover)
            if progress is not None:
                progress(k + 1, res)
            if res.resolved:
                break
    return main.field(), [a.field() for a in more], res


def flux_through_plane(f: FieldRZ, z: float, radius: Optional[float] = None) -> Tuple[float, float]:
    """The power through the plane at height ``z``, within ``radius`` (one of the grid's radii; None: the grid's
    own): Σ J_z × ring area over the row of cells that holds ``z`` (the flux averaged over the row's height), and
    its standard error (the groups' spread)."""
    ze, re = np.asarray(f.grid.z_edges), np.asarray(f.grid.rho_edges)
    row = int(np.searchsorted(ze, z, side="right") - 1)
    if not 0 <= row < f.grid.shape[0]:
        raise FieldResolutionError(f"z = {z} is outside the grid")
    cols = len(re) - 1
    if radius is not None:
        hit = np.flatnonzero(np.isclose(re, radius, rtol=0.0, atol=1e-9 * max(1.0, abs(radius))))
        if not hit.size or hit[0] == 0:
            raise FieldResolutionError(f"radius {radius} is not one of the grid's radii")
        cols = int(hit[0])
    area = math.pi * np.diff(re[:cols + 1] ** 2)
    if f.sums.size and len(f.sums) > 1:
        per = f.sums[:, 1, row, :cols].sum(axis=1) / float(np.diff(ze)[row])
        spread = float(per.std(ddof=1) / math.sqrt(len(per)))
    else:
        spread = math.nan
    return float((f.J_z[row, :cols] * area).sum()), spread


def divergence_rz(f: FieldRZ) -> Tuple[np.ndarray, np.ndarray]:
    """The net flux out of each cell over its volume, from the measured J at the cell faces (the neighbours'
    mean), and its standard error: ∇·J, which is 0 in a lossless medium. Edge cells are NaN. The faces' flux is
    the neighbours' mean, so the estimate holds where J is smooth over three cells: not at a source's edge or at an
    interface (its tangential flux jumps), where it is not 0 however many rays."""
    R, _ = f.grid.centres()
    re, ze = np.asarray(f.grid.rho_edges), np.asarray(f.grid.z_edges)
    v = f.grid.volumes()
    nz, nr = f.grid.shape
    out, err = np.full((nz, nr), np.nan), np.full((nz, nr), np.nan)
    jr, jz, sr, sz = f.J_rho, f.J_z, f.se_rho, f.se_z
    for i in range(1, nz - 1):
        for j in range(1, nr - 1):
            a_in, a_out = 2 * math.pi * re[j] * (ze[i + 1] - ze[i]), 2 * math.pi * re[j + 1] * (ze[i + 1] - ze[i])
            a_z = math.pi * (re[j + 1] ** 2 - re[j] ** 2)
            fr_out, fr_in = 0.5 * (jr[i, j] + jr[i, j + 1]), 0.5 * (jr[i, j] + jr[i, j - 1])
            fz_out, fz_in = 0.5 * (jz[i, j] + jz[i + 1, j]), 0.5 * (jz[i, j] + jz[i - 1, j])
            out[i, j] = (a_out * fr_out - a_in * fr_in + a_z * (fz_out - fz_in)) / v[i, j]
            err[i, j] = 0.5 * math.sqrt((a_out * sr[i, j + 1]) ** 2 + (a_in * sr[i, j - 1]) ** 2
                                        + ((a_out - a_in) * sr[i, j]) ** 2
                                        + (a_z * sz[i + 1, j]) ** 2 + (a_z * sz[i - 1, j]) ** 2) / v[i, j]
    return out, err


def _bilinear(f: FieldRZ, r: float, z: float) -> Optional[Tuple[float, float]]:
    R, Z = f.grid.centres()
    rc, zc = R[0], Z[:, 0]
    if not (rc[0] <= r <= rc[-1] and zc[0] <= z <= zc[-1]) and not (r < rc[0] and zc[0] <= z <= zc[-1]):
        return None
    j = int(np.clip(np.searchsorted(rc, r) - 1, 0, len(rc) - 2))
    i = int(np.clip(np.searchsorted(zc, z) - 1, 0, len(zc) - 2))
    s = float(np.clip((r - rc[j]) / (rc[j + 1] - rc[j]), 0.0, 1.0))
    t = float(np.clip((z - zc[i]) / (zc[i + 1] - zc[i]), 0.0, 1.0))

    def lerp(a: np.ndarray) -> float:
        return float((1 - t) * ((1 - s) * a[i, j] + s * a[i, j + 1]) + t * ((1 - s) * a[i + 1, j] + s * a[i + 1, j + 1]))
    return lerp(f.J_rho), lerp(f.J_z)


def flow_lines_rz(f: FieldRZ, starts: Sequence[Tuple[float, float]], step: float, max_steps: int = 4000
                  ) -> List[np.ndarray]:
    """Lines along the measured J from each start (ρ, z): midpoint steps of ``step`` mm, ending where the field
    ends (outside the cell centres, or no light) or at the axis. Each line is an (m, 2) array of (ρ, z)."""
    lines = []
    for r0, z0 in starts:
        pts = [(float(r0), float(z0))]
        r, z = pts[0]
        for _ in range(max_steps):
            a = _bilinear(f, r, z)
            if a is None or math.hypot(*a) == 0.0:
                break
            n = math.hypot(*a)
            rm, zm = r + 0.5 * step * a[0] / n, z + 0.5 * step * a[1] / n
            b = _bilinear(f, max(rm, 0.0), zm)
            if b is None or math.hypot(*b) == 0.0:
                break
            m = math.hypot(*b)
            r, z = r + step * b[0] / m, z + step * b[1] / m
            if r < 0.0:                 # it reaches the axis, where J_ρ is 0 by symmetry: it ends there
                pts.append((0.0, z))
                break
            pts.append((r, z))
        lines.append(np.array(pts))
    return lines


def equal_flux_starts(f: FieldRZ, z: float, lines: int) -> List[Tuple[float, float]]:
    """Starts on the plane at ``z`` placed so that equal power flows between neighbouring lines (and inside the
    first): the radii where the flux through the plane, from the axis out, reaches k / (lines + 1) of it."""
    ze = np.asarray(f.grid.z_edges)
    row = int(np.searchsorted(ze, z, side="right") - 1)
    re = np.asarray(f.grid.rho_edges)
    flux = np.clip(f.J_z[row], 0.0, None) * math.pi * np.diff(re ** 2)
    cum = np.concatenate([[0.0], np.cumsum(flux)])
    if cum[-1] <= 0.0:
        return []
    return [(float(np.interp(k / (lines + 1) * cum[-1], cum, re)), float(z)) for k in range(1, lines + 1)]


def analytic_on_rz(field_fn: Callable[[np.ndarray, np.ndarray], Tuple[np.ndarray, np.ndarray]], grid: RZGrid,
                   sub: int = 8) -> Tuple[np.ndarray, np.ndarray]:
    """A known field (``field_fn(rho, z)`` -> (J_ρ, J_z)) averaged over each ring cell as the estimator averages
    it (``sub`` × ``sub`` points a cell, each weighted by its radius): what a measured map is compared with. A
    cell's centre value differs from its average where the field bends within the cell."""
    re, ze = np.asarray(grid.rho_edges), np.asarray(grid.z_edges)
    s = (np.arange(sub) + 0.5) / sub
    rr = (re[:-1, None] + s[None, :] * np.diff(re)[:, None]).ravel()
    zz = (ze[:-1, None] + s[None, :] * np.diff(ze)[:, None]).ravel()
    R, Z = np.meshgrid(rr, zz)
    jr, jz = (np.asarray(a, float) for a in field_fn(R, Z))
    nz, nr = grid.shape

    def avg(a: np.ndarray) -> np.ndarray:
        return (a * R).reshape(nz, sub, nr, sub).sum(axis=(1, 3)) / R.reshape(nz, sub, nr, sub).sum(axis=(1, 3))
    return avg(jr), avg(jz)


def lambertian_disc_rays(radius: float, rays: int, *, power: float = 1.0, seed: int = 1, length: float = 1.0
                         ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """A Lambertian disc of ``radius`` at z = 0 emitting towards +z: each ray a segment of ``length`` mm from the
    disc, the power shared evenly; and its basic radiance L* = P / (π² r²), by which `field_3d.disk_vector_flux`
    is multiplied to compare."""
    g = np.random.default_rng(seed)
    r, phi = radius * np.sqrt(g.random(rays)), 2.0 * math.pi * g.random(rays)
    s, psi = np.sqrt(g.random(rays)), 2.0 * math.pi * g.random(rays)
    d = np.c_[s * np.cos(psi), s * np.sin(psi), np.sqrt(1.0 - s * s)]
    p0 = np.c_[r * np.cos(phi), r * np.sin(phi), np.zeros(rays)]
    return p0, p0 + length * d, np.full(rays, power / rays), power / (math.pi ** 2 * radius ** 2)


__all__ = ["COVER", "analytic_on_rz", "FieldAccumulator", "FieldRZ", "FieldResolutionError", "RZGrid", "Resolution", "TOLERANCE",
           "divergence_rz", "equal_flux_starts", "field_from_sums", "finest_supported", "flow_lines_rz",
           "flux_through_plane", "lambertian_disc_rays", "measure_rz", "resolve_rz", "track_sums_rz"]
