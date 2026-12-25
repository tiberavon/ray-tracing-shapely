"""
Python-specific module: seidel_tables -- a lens listing's paraxial table and its Seidel sums surface by surface, the chief ray through the paraxial stop's centre or aimed at the real one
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
Seidel tables (Kidger, *Fundamental Optical Design*, §6.2; Welford)
===============================================================================
A design program prints, for each surface, the paraxial marginal and chief
rays and the seven Seidel sums. Which chief ray it traces is a choice:

- through the centre of the paraxial stop, the textbook's definition and the
  one `mirrors.trace` uses;
- aimed: the paraxial chief ray follows, in object space, the line of the
  *real* chief ray that crosses the stop's centre at the listed field. Some
  programs print this one. Its coma, astigmatism, distortion and lateral colour
  are those of a slightly shifted stop. S_I, S_IV and C_L do not depend on the
  chief ray at all.

The two tables differ by a stop shift, S̄ = Δȳ/y at the first surface, so
`SeidelSums.stop_shifted` takes one to the other: a second route.

- `paraxial_surfaces(curvatures, thicknesses, indices, marginal=, chief=)`:
  the paraxial rays from given starts at the first surface's vertex plane.
- `real_meridional(...)`: a real meridional ray through spheres, conics and
  even aspheres, lenses and mirrors (the index after a mirror is minus the one
  before, as in `mirrors.trace`).
- `aimed_chief_start(...)`: the real chief ray's crossing of the first vertex
  plane and its object-space slope.
- `seidel_table(...)`: the paraxial surfaces, the sums per surface (the base
  sphere's and the asphere's apart, as listings print them) and in total, the
  invariant, and the stop shift from the paraxial chief ray to the one used.
- `seidel_table_of(prescription, ...)`: the same from a lens's record, the
  indices signed after each mirror.

Units: lengths in the listing's unit; slopes are paraxial (tangents).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

from .mirrors import aspheric_sums, trace
from .pupils import lagrange_invariant, seidel_terms
from .stress import ParaxialSurface
from .structural import SeidelSums

Start = Tuple[float, float]


def _check(curvatures: Sequence[float], thicknesses: Sequence[float], indices: Sequence[float]) -> int:
    k = len(curvatures)
    if k == 0:
        raise ValueError("no surfaces")
    if len(thicknesses) != k - 1 or len(indices) != k + 1:
        raise ValueError(f"{k} surfaces need {k - 1} thicknesses and {k + 1} indices")
    return k


def paraxial_surfaces(curvatures: Sequence[float], thicknesses: Sequence[float], indices: Sequence[float], *,
                      marginal: Start, chief: Start) -> List[ParaxialSurface]:
    """Each surface's paraxial marginal and chief rays, each started at the first surface as (height, slope).

    Args:
        curvatures: each surface's, 1/mm (0 for a plane).
        thicknesses: from each surface to the next, ``len(curvatures) - 1`` of them, negative after a reflection.
        indices: ``len(curvatures) + 1``, the object space's first, negative after an odd number of reflections.
        marginal: the marginal ray's height and slope at the first surface, before it refracts.
        chief: the chief ray's.

    Raises:
        ValueError: lists of the wrong lengths.
    """
    k = _check(curvatures, thicknesses, indices)
    out: List[ParaxialSurface] = []
    (y, u), (yb, ub) = (float(marginal[0]), float(marginal[1])), (float(chief[0]), float(chief[1]))
    for i in range(k):
        c, n, n2 = float(curvatures[i]), float(indices[i]), float(indices[i + 1])
        u2 = (n * u - y * c * (n2 - n)) / n2
        ub2 = (n * ub - yb * c * (n2 - n)) / n2
        out.append(ParaxialSurface(c=c, n=n, n_prime=n2, y=y, u=u, u_prime=u2, ybar=yb, ubar=ub))
        if i < k - 1:
            t = float(thicknesses[i])
            y, u, yb, ub = y + t * u2, u2, yb + t * ub2, ub2
    return out


def _sag(c: float, k: float, a: Sequence[float], h: float) -> Tuple[float, float]:
    """The sag and its slope at height h: conic c, k plus a[0]h⁴ + a[1]h⁶ + …"""
    q = 1.0 - (1.0 + k) * c * c * h * h
    if q < 0.0:
        raise ValueError(f"a ray at height {h:g} misses a conic surface (curvature {c:g}, conic {k:g})")
    r = math.sqrt(q)
    z = c * h * h / (1.0 + r)
    dz = c * h / r
    for j, aj in enumerate(a):
        p = 4 + 2 * j
        z += aj * h ** p
        dz += p * aj * h ** (p - 1)
    return z, dz


def _conic_hit(c: float, k: float, y: float, z0: float, L: float, M: float, i: int, far: bool) -> float:
    """The ray's path length to the conic c(h² + (1 + k)Z²) = 2Z, from (y, z0) in the vertex's frame: of its
    roots, the one nearest the ray's crossing of the vertex plane. With ``far`` False only the vertex's branch
    counts ((1 + k)cZ ≤ 1, where the sag is defined: an asphere's terms are added to it); with ``far`` True a
    steep ray may meet a sphere beyond its equator, as in a hyper-hemispherical lens."""
    a = c * (L * L + (1.0 + k) * M * M)
    b = 2.0 * c * (y * L + (1.0 + k) * z0 * M) - 2.0 * M
    q = c * (y * y + (1.0 + k) * z0 * z0) - 2.0 * z0
    if a == 0.0:
        if b == 0.0:
            raise ValueError(f"surface {i}: the ray runs across the axis and never meets it")
        roots = [-q / b]
    else:
        disc = b * b - 4.0 * a * q
        if disc < 0.0:
            raise ValueError(f"surface {i}: the ray misses the surface (curvature {c:g}, conic {k:g})")
        den = b + math.copysign(math.sqrt(disc), b)
        roots = [-2.0 * q / den, -den / (2.0 * a)] if den != 0.0 else [0.0]
    branch = roots if far else [s for s in roots if (1.0 + k) * c * (z0 + s * M) <= 1.0 + 1e-12]
    if not branch:
        raise ValueError(f"surface {i}: the ray meets only the far side of the surface (curvature {c:g})")
    near = -z0 / M if M != 0.0 else 0.0
    return min(branch, key=lambda s: abs(s - near))


def real_meridional(curvatures: Sequence[float], thicknesses: Sequence[float], indices: Sequence[float],
                    point: Tuple[float, float], direction: Tuple[float, float], *,
                    conics: Optional[Sequence[float]] = None,
                    aspherics: Optional[Sequence[Sequence[float]]] = None,
                    last: Optional[int] = None) -> List[Tuple[float, float]]:
    """A real meridional ray's crossing (height, axial position) at each surface, the first vertex at 0.

    Args:
        curvatures, thicknesses, indices: as `paraxial_surfaces`.
        point: a point on the ray, (height, axial position).
        direction: its direction, (height, axial) components, any length.
        conics: one conic constant per surface, or None for spheres.
        aspherics: one tuple of even-asphere coefficients per surface, from h⁴ (a4, a6, …), or None.
        last: the last surface to reach, counted from 0; all of them when None.

    Raises:
        ValueError: lists of the wrong lengths, a ray that misses a surface or is totally reflected.
    """
    k = _check(curvatures, thicknesses, indices)
    conics = [0.0] * k if conics is None else [float(x) for x in conics]
    aspherics = [()] * k if aspherics is None else [tuple(float(a) for a in x) for x in aspherics]
    if len(conics) != k or len(aspherics) != k:
        raise ValueError(f"{k} surfaces need {k} conics and {k} aspheric tuples")
    end = k - 1 if last is None else int(last)
    if not 0 <= end < k:
        raise ValueError(f"the last surface is {end}, outside 0..{k - 1}")
    y, z = float(point[0]), float(point[1])
    L, M = float(direction[0]), float(direction[1])
    norm = math.hypot(L, M)
    if norm == 0.0:
        raise ValueError("a ray needs a direction")
    L, M = L / norm, M / norm
    zv = 0.0
    hits: List[Tuple[float, float]] = []
    for i in range(end + 1):
        c, kk, a = float(curvatures[i]), conics[i], aspherics[i]
        if M == 0.0:
            raise ValueError(f"surface {i}: the ray runs across the axis and never meets it")
        s = _conic_hit(c, kk, y, z - zv, L, M, i, not any(a))  # the conic exactly, Newton for the even terms
        for _ in range(60 if any(a) else 0):
            h = y + s * L
            sag, dz = _sag(c, kk, a, h)
            f = z + s * M - zv - sag
            fp = M - dz * L
            if fp == 0.0:
                raise ValueError(f"surface {i}: the ray grazes the surface")
            ds = f / fp
            s -= ds
            if abs(ds) < 1e-13 * (1.0 + abs(s)):
                break
        y, z = y + s * L, z + s * M
        hits.append((y, z))
        if i == end:
            break
        if any(a):
            _, dz = _sag(c, kk, a, y)
            ny, nz = -dz, 1.0
        else:                                              # the conic's own normal, on either side of it
            ny, nz = c * y, c * (1.0 + kk) * (z - zv) - 1.0
        nn = math.hypot(ny, nz)
        ny, nz = ny / nn, nz / nn
        cos_i = L * ny + M * nz
        if cos_i < 0.0:
            ny, nz, cos_i = -ny, -nz, -cos_i
        n, n2 = float(indices[i]), float(indices[i + 1])
        if n2 == -n:                                       # a mirror
            L, M = L - 2.0 * cos_i * ny, M - 2.0 * cos_i * nz
        else:
            mu = abs(n) / abs(n2)
            disc = 1.0 - mu * mu * (1.0 - cos_i * cos_i)
            if disc < 0.0:
                raise ValueError(f"surface {i}: the ray is totally reflected")
            g = math.sqrt(disc) - mu * cos_i
            L, M = mu * L + g * ny, mu * M + g * nz
        zv += float(thicknesses[i])
    return hits


def aimed_chief_start(curvatures: Sequence[float], thicknesses: Sequence[float], indices: Sequence[float],
                      stop: int, *, field: float, object_distance: float = math.inf,
                      conics: Optional[Sequence[float]] = None,
                      aspherics: Optional[Sequence[Sequence[float]]] = None, tol: float = 1e-11) -> Start:
    """The aimed chief ray's start at the first vertex plane: (height, slope).

    The real chief ray at the field crosses the stop surface at the axis. Its object-space line crosses the first
    vertex plane at the returned height; the slope is that line's tangent (tan θ for an object at infinity; from
    the object point to that height otherwise). The search runs on the height for an object at infinity and on the
    slope for one at a finite distance, which may be right at the first surface.

    Args:
        curvatures, thicknesses, indices: as `paraxial_surfaces`.
        stop: the stop surface, counted from 0.
        field: the field angle, degrees, for an object at infinity; the object height otherwise.
        object_distance: from the object to the first surface; ``math.inf`` for an object at infinity.
        conics, aspherics: as `real_meridional`.
        tol: the stop height to reach, in the listing's unit.

    Raises:
        ValueError: a stop outside the surfaces, a field of 90° or more, or a chief ray that cannot be found.
    """
    k = _check(curvatures, thicknesses, indices)
    if not 0 <= stop < k:
        raise ValueError(f"the stop is surface {stop}, outside 0..{k - 1}")
    finite = math.isfinite(object_distance)
    if not finite and not abs(field) < 90.0:
        raise ValueError(f"a field angle of {field:g}° does not enter the lens")
    d = float(object_distance)
    tan_f = math.tan(math.radians(field)) if not finite else 0.0

    def line(p: float) -> Tuple[Tuple[float, float], Tuple[float, float], float]:
        """The ray for parameter p: its vertex-plane height at infinity, its slope from a near object."""
        if finite:
            return (field, -d), (p, 1.0), p
        return (p, 0.0), (tan_f, 1.0), tan_f

    def at_stop(p: float) -> float:
        pt, dr, _ = line(p)
        return real_meridional(curvatures, thicknesses, indices, pt, dr, conics=conics, aspherics=aspherics,
                               last=stop)[-1][0]

    if finite:
        par = trace(curvatures, thicknesses, indices, stop, field=field, object_distance=d, object_slope=1e-3)
    else:
        par = trace(curvatures, thicknesses, indices, stop, field=tan_f, epd=1.0)
    p0 = par[0].ubar if finite else par[0].ybar
    scale = max(1.0, abs(p0)) if finite else max(1.0, abs(p0), abs(par[0].y))
    p1 = p0 + 1e-3 * scale
    f0, f1 = at_stop(p0), at_stop(p1)
    for _ in range(100):                                   # secant from the paraxial start
        if abs(f1) < tol:
            break
        if f1 == f0:
            raise ValueError("the chief ray's stop height does not change with its start")
        step = -f1 * (p1 - p0) / (f1 - f0)
        for _ in range(40):                                # a step that loses the ray is halved
            try:
                f2 = at_stop(p1 + step)
                break
            except ValueError:
                step *= 0.5
        else:
            raise ValueError("the aimed chief ray leaves the lens near its paraxial start")
        p0, f0, p1, f1 = p1, f1, p1 + step, f2
    else:
        raise ValueError("the aimed chief ray did not converge")
    return (field + d * p1, p1) if finite else (p1, tan_f)


@dataclass(frozen=True)
class SeidelTable:
    """A listing's paraxial rays and Seidel sums.

    Attributes:
        surfaces: each surface's paraxial rays.
        terms: each surface's sums from its base sphere (C_L, C_T included when index changes were given).
        aspheric: each surface's sums from its conic and fourth-order term (zero for a sphere).
        sums: the totals, spheres and aspheres.
        invariant: 𝒦 = nūy − nuȳ at the first surface (`pupils.lagrange_invariant`).
        aimed: whether the chief ray was aimed at the real stop (here or by a given start).
        stop_shift: S̄ = Δȳ/y at the first surface, from the paraxial chief ray to the one used (0 if not aimed).
    """

    surfaces: List[ParaxialSurface]
    terms: List[SeidelSums]
    aspheric: List[SeidelSums]
    sums: SeidelSums
    invariant: float
    aimed: bool
    stop_shift: float


def seidel_table(curvatures: Sequence[float], thicknesses: Sequence[float], indices: Sequence[float], stop: int, *,
                 field: float, epd: Optional[float] = None, object_distance: float = math.inf,
                 object_slope: Optional[float] = None, dn: Optional[Sequence[float]] = None,
                 conics: Optional[Sequence[float]] = None,
                 aspherics: Optional[Sequence[Sequence[float]]] = None, aimed: bool = False,
                 chief: Optional[Start] = None) -> SeidelTable:
    """A listing's Seidel table, the chief ray through the paraxial stop's centre or aimed at the real stop.

    Args:
        curvatures, thicknesses, indices: as `paraxial_surfaces`; ``curvatures`` are the paraxial ones (a sag term
            in h² belongs in the curvature, c = 2·A2 on a plane base).
        stop: the stop surface, counted from 0.
        field: the field angle, degrees, for an object at infinity; the object height otherwise.
        epd: the entrance pupil's diameter, for an object at infinity.
        object_distance: from the object to the first surface.
        object_slope: for an object at a finite distance, the marginal ray's slope leaving the object's axis point.
        dn: the index change across the wavelengths in each space, ``len(curvatures) + 1`` of them (0 in air and
            after a mirror), for C_L and C_T.
        conics: one conic constant per surface, or None.
        aspherics: one tuple of even-asphere coefficients per surface from h⁴, or None; only a4 enters the sums,
            the rest the aimed chief ray's real trace.
        aimed: start the chief ray where the real chief ray crosses the first vertex plane (`aimed_chief_start`).
        chief: or start it at this (height, slope), found by another route (the bridge's Optiland trace).

    Raises:
        ValueError: lists of the wrong lengths, a field of 90° or more, a missing pupil or slope, both ``aimed`` and
            ``chief``.
    """
    if aimed and chief is not None:
        raise ValueError("aim the chief ray here or give its start, not both")
    k = _check(curvatures, thicknesses, indices)
    if dn is not None and len(dn) != k + 1:
        raise ValueError(f"{k} surfaces need {k + 1} index changes, one per space")
    if math.isfinite(object_distance):
        par = trace(curvatures, thicknesses, indices, stop, field=field, object_distance=object_distance,
                    object_slope=object_slope)
    else:
        if not abs(field) < 90.0:
            raise ValueError(f"a field angle of {field:g}° does not enter the lens")
        par = trace(curvatures, thicknesses, indices, stop, field=math.tan(math.radians(field)), epd=epd)
    shift = 0.0
    surfaces = par
    if aimed or chief is not None:
        if chief is not None:
            yb, ub = float(chief[0]), float(chief[1])
        else:
            yb, ub = aimed_chief_start(curvatures, thicknesses, indices, stop, field=field,
                                       object_distance=object_distance, conics=conics, aspherics=aspherics)
        first = par[0]
        surfaces = paraxial_surfaces(curvatures, thicknesses, indices, marginal=(first.y, first.u), chief=(yb, ub))
        shift = (yb - first.ybar) / first.y
    terms = seidel_terms(surfaces, dn=None if dn is None else list(dn[:-1]),
                         dn_prime=None if dn is None else list(dn[1:]))
    a4 = None if aspherics is None else [x[0] if len(x) else 0.0 for x in aspherics]
    asph = [aspheric_sums([s], None if conics is None else [conics[i]], None if a4 is None else [a4[i]])
            for i, s in enumerate(surfaces)]
    total = [sum(getattr(t, f) for t in terms) + sum(getattr(t, f) for t in asph)
             for f in ("S_I", "S_II", "S_III", "S_IV", "S_V", "C_L", "C_T")]
    return SeidelTable(surfaces=surfaces, terms=terms, aspheric=asph, sums=SeidelSums(*total),
                       invariant=lagrange_invariant(surfaces), aimed=bool(aimed or chief is not None),
                       stop_shift=shift)


def seidel_table_of(prescription: Any, *, field_index: Optional[int] = None, indices: Optional[Sequence[float]] = None,
                    dn: Optional[Sequence[float]] = None, aimed: bool = False) -> SeidelTable:
    """A lens record's Seidel table (`prescription.LensPrescription`), by `seidel_table`.

    Args:
        prescription: a coaxial record, its aperture an entrance-pupil diameter for an object at infinity or an
            object-side NA for one at a distance.
        field_index: which of the record's fields (from 0) the chief ray is traced at; the largest by default.
        indices: the object space's index and the one after each surface, ``len(surfaces) + 1``, without sign, at
            the wavelength wanted (the bridge reads them from Optiland's glasses). None: from the record's media,
            where each is an index or a model glass (its n_d).
        dn: the index change across the wavelengths in each space, without sign, for C_L and C_T.
        aimed: aim the chief ray at the real stop.

    The signs are set here: after each mirror the index (and ``dn``) changes sign. An r² aspheric term is put in
    the curvature (c + 2·A₂), as `seidel_table` takes it.

    Raises:
        ValueError: a placed lens, a paraxial surface, another aperture, a medium with no index of its own and no
            ``indices``, lists of the wrong length, or a field the record does not have.
    """
    p = prescription
    if p.placed:
        raise ValueError("a Seidel table needs a coaxial lens: this one is placed off its axis")
    if any(s.focal_length is not None for s in p.surfaces):
        raise ValueError("a paraxial surface has no Seidel table here")
    k = len(p.surfaces)
    values = list(p.fields)
    if field_index is None:
        at = max(values, key=abs)
    elif 0 <= field_index < len(values):
        at = values[field_index]
    else:
        raise ValueError(f"the lens has fields 0..{len(values) - 1}, got {field_index}")
    if indices is None:
        media = [p.object_medium] + [s.medium for s in p.surfaces]
        if any(m is not None and m.n is None for m in media):
            raise ValueError("give indices: a catalogue or printed glass has no index of its own in the record")
        indices = [1.0 if m is None else float(m.n) for m in media]
    if len(indices) != k + 1 or (dn is not None and len(dn) != k + 1):
        raise ValueError(f"{k} surfaces need {k + 1} indices (and index changes), the object space's first")
    sign, signed, signed_dn = 1.0, [float(indices[0])], [0.0 if dn is None else float(dn[0])]
    for i, s in enumerate(p.surfaces, start=1):
        if s.mirror:
            sign = -sign
        signed.append(sign * float(indices[i]))
        signed_dn.append(0.0 if dn is None else sign * float(dn[i]))
    curvatures = [s.curvature + (2.0 * s.aspheric[0] if s.aspheric else 0.0) for s in p.surfaces]
    kind, value = p.aperture
    kw: dict = {}
    if math.isfinite(p.object_distance):
        if kind != "object_na":
            raise ValueError("a Seidel table at a finite object takes an object-side NA")
        kw.update(object_distance=float(p.object_distance),
                  object_slope=math.tan(math.asin(float(value) / abs(signed[0]))))
    elif kind != "epd":
        raise ValueError("a Seidel table at infinity takes an entrance-pupil diameter")
    else:
        kw["epd"] = float(value)
    return seidel_table(curvatures, [s.thickness for s in p.surfaces[:-1]], signed, p.stop - 1, field=float(at),
                        dn=None if dn is None else signed_dn, conics=[s.conic for s in p.surfaces],
                        aspherics=[tuple(s.aspheric[1:]) for s in p.surfaces], aimed=aimed, **kw)


__all__ = ["SeidelTable", "aimed_chief_start", "paraxial_surfaces", "real_meridional", "seidel_table", "seidel_table_of"]
