"""
Python-specific module: etendue -- how much light can pass between two curves, in 2D and for the same aperture in 3D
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
PYTHON-SPECIFIC MODULE: etendue
===============================================================================
The etendue U of the light that leaves a source and crosses a target is the
most an optic between them can deliver, whatever its shape: it is conserved
by any lossless optic and only grows in a real one (Chaves, Introduction to
Nonimaging Optics, Ch. 4). It answers "is this beam possible with this
source?" before any optic is drawn.

**Strings** (`etendue_strings`). In 2D, from a Lambertian segment FG to a
segment P1P2 in a medium of index n, U is Hottel's crossed strings minus the
uncrossed ones (Chaves eq. 4.48; 4.85-4.87):

    U = n ([F,P2] + [G,P1] - [F,P1] - [G,P2])

where the crossed pair is the one whose strings cross. The formula holds
when every point of each segment sees every point of the other: the target
in front of the source (on the side it emits to, the left of F->G) and
neither segment straddling the other's line. A configuration that would
make a string wrap around an end is refused with the reason; strings around
obstacles are not built here.

**Optical paths** (`etendue_optical`). Through glass the distances become
optical path lengths [[.,.]] to the source's two edges, and the same
expression holds (eq. 4.47-4.48). This is the form a trace can feed: the
optical path of an edge ray from F, or from G, to each end of the target.

**A beam's budget** (`etendue_of_beam`). A beam of half-angle theta through an
aperture of width a holds 2 n a sin(theta) in its 2D section, and
pi n^2 A sin^2(theta) through the same aperture as a solid, A its area
(pi a^2 / 4 for a round one). Both figures are always given: a design that
fits in 2D may not fit in 3D (`etendue_ceiling`). A Lambertian source is
the beam of half-angle 90 degrees through its own face.

Lengths are in scene units; a 2D etendue is a length (times n), a 3D one an
area times a solid angle.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional, Sequence, Tuple

XY = Tuple[float, float]
Segment = Tuple[XY, XY]

#: How far a point may be on the wrong side of a line, in scene units, and still count as on it.
_SIDE_TOL = 1e-12


class EtendueError(ValueError):
    """An etendue that cannot be computed from the arguments, with the reason."""


def _point(p: Any, what: str) -> XY:
    try:
        x, y = float(p[0]), float(p[1])
    except (TypeError, IndexError, ValueError) as exc:
        raise EtendueError(f"{what} is a point (x, y), got {p!r}") from exc
    if not (math.isfinite(x) and math.isfinite(y)):
        raise EtendueError(f"{what} is not finite: {p!r}")
    return x, y


def _segment(seg: Any, what: str) -> Segment:
    try:
        a, b = seg
    except (TypeError, ValueError) as exc:
        raise EtendueError(f"{what} is a segment ((x, y), (x, y)), got {seg!r}") from exc
    a, b = _point(a, f"{what}'s first end"), _point(b, f"{what}'s second end")
    if a == b:
        raise EtendueError(f"{what} has zero length: both ends at {a}")
    return a, b


def _index(n: Any) -> float:
    n = float(n)
    if not (math.isfinite(n) and n > 0.0):
        raise EtendueError(f"the refractive index must be a positive number, got {n!r}")
    return n


def _side(a: XY, b: XY, p: XY) -> float:
    """Signed distance of p from the line a->b, positive on its left."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    return (dx * (p[1] - a[1]) - dy * (p[0] - a[0])) / math.hypot(dx, dy)


@dataclass(frozen=True)
class EtendueResult:
    """The etendue from a source segment FG across a target segment P1P2.

    ``U`` is n times crossed minus uncrossed; ``crossed`` and ``uncrossed``
    are the two pairs of string lengths (geometric, before n), each pair as
    ((end of the source, end of the target), length). With obstacles the
    strings bend at their corners and the pairs are empty: ``windows`` gives,
    per stretch of the target between two events, the edges bounding each
    window of the source seen from it, and its etendue.
    """
    U: float
    n: float
    crossed: Tuple[Tuple[str, float], ...]
    uncrossed: Tuple[Tuple[str, float], ...]
    windows: Tuple[Dict[str, Any], ...] = ()

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def etendue_strings(source: Segment, target: Segment, n: float = 1.0,
                    obstacles: Sequence[Sequence[Sequence[float]]] = ()) -> EtendueResult:
    """The 2D etendue of a Lambertian segment's light crossing a target segment (Chaves eq. 4.48).

    Args:
        source: The emitter FG; it emits to the left of F->G.
        target: P1P2, anywhere in front of the source.
        n: The index of the medium between them, uniform.
        obstacles: Opaque objects in between, each a list of points (two: a segment; three or
            more: a polygon). The strings then bend round their corners: the etendue is the flux
            of J across the target with the obstacles in the way, integrated exactly (`_windows`).

    Returns:
        The etendue and its strings.

    Raises:
        EtendueError: A segment of zero length or not finite, an index that is
            not positive, a target behind the source, or a source and target
            that straddle each other's lines (the strings would wrap around an
            end: not a case the plain formula covers), or obstacles that hide
            the whole target.
    """
    F, G = _segment(source, "source")
    P1, P2 = _segment(target, "target")
    n = _index(n)

    behind = [name for name, p in (("P1", P1), ("P2", P2)) if _side(F, G, p) < -_SIDE_TOL]
    if behind:
        raise EtendueError(f"target end {' and '.join(behind)} is behind the source (it emits to the left "
                           f"of F->G, from {F} to {G}): no light of the source reaches it in a straight line")
    if not any(_side(F, G, p) > _SIDE_TOL for p in (P1, P2)):
        raise EtendueError("the target lies on the source's own line: no light crosses it")
    sides = [_side(P1, P2, p) for p in (F, G)]
    if sides[0] * sides[1] < 0.0 and min(abs(s) for s in sides) > _SIDE_TOL:
        raise EtendueError("the source straddles the target's line: light crosses the target from both "
                           "sides and the strings would wrap around its ends; split the target where the "
                           "source's line meets it, or the source where the target's line meets it")

    if obstacles:
        return _windows(F, G, P1, P2, n, obstacles)

    d = {("F", "P1"): math.dist(F, P1), ("F", "P2"): math.dist(F, P2),
         ("G", "P1"): math.dist(G, P1), ("G", "P2"): math.dist(G, P2)}
    pair_a = ((("F", "P2"), d["F", "P2"]), (("G", "P1"), d["G", "P1"]))
    pair_b = ((("F", "P1"), d["F", "P1"]), (("G", "P2"), d["G", "P2"]))
    sum_a = pair_a[0][1] + pair_a[1][1]
    sum_b = pair_b[0][1] + pair_b[1][1]
    # The crossed strings are the diagonals of the quadrilateral the two segments span, and the
    # diagonals of a convex quadrilateral are longer than either pair of opposite sides.
    crossed, uncrossed = (pair_a, pair_b) if sum_a >= sum_b else (pair_b, pair_a)

    def named(pair):
        return tuple((f"{a}-{b}", length) for (a, b), length in pair)

    return EtendueResult(U=n * abs(sum_a - sum_b), n=n, crossed=named(crossed), uncrossed=named(uncrossed))


def _windows(F: XY, G: XY, P1: XY, P2: XY, n: float, obstacles: Sequence[Sequence[Sequence[float]]]) -> EtendueResult:
    """The etendue across P1P2 with obstacles, exactly: the flux of J across the target.

    Seen from a point P of the target, the source shows windows, each bounded by two edge points
    (a source end, or an obstacle corner). Which points bound them changes only where P lines up
    with two of these points; between two such events each bound Q is fixed, and the integral of
    J.N along the target is a sum of distances: for a window bounded by Qa and Qb, from X0 to X1,
    (|X1 Qa| - |X0 Qa|) - (|X1 Qb| - |X0 Qb|) (eq. 4.48's strings, bending at the corners).
    """
    from .vector_flux import FieldError, LambertianSegments  # noqa: PLC0415
    try:
        field = LambertianSegments([[F, G]], n=n, obstacles=obstacles)
    except FieldError as exc:
        raise EtendueError(str(exc)) from None
    points = [F, G] + [q for ob in field.obstacles for q in ob]
    T = (P2[0] - P1[0], P2[1] - P1[1])
    ts = {0.0, 1.0}
    for i in range(len(points)):
        for j in range(i + 1, len(points)):
            vi, vj = points[i], points[j]
            e = (vj[0] - vi[0], vj[1] - vi[1])
            den = e[0] * T[1] - e[1] * T[0]
            if den == 0.0:
                continue
            t = (e[0] * (vi[1] - P1[1]) - e[1] * (vi[0] - P1[0])) / den   # where P1 + tT meets the line vi vj
            if 1e-12 < t < 1 - 1e-12:
                ts.add(t)
    order = sorted(ts)
    total, windows = 0.0, []
    for t0, t1 in zip(order, order[1:]):
        if t1 - t0 <= 1e-12:
            continue
        X0 = (P1[0] + t0 * T[0], P1[1] + t0 * T[1])
        X1 = (P1[0] + t1 * T[0], P1[1] + t1 * T[1])
        mid = (0.5 * (X0[0] + X1[0]), 0.5 * (X0[1] + X1[1]))
        try:
            seen = field.intervals(mid)
        except FieldError as exc:
            raise EtendueError(str(exc)) from None
        for iv in seen:
            qa, qb = iv.point_a, iv.point_b
            part = ((math.dist(X1, qa) - math.dist(X0, qa)) - (math.dist(X1, qb) - math.dist(X0, qb))) * iv.radiance
            total += part
            windows.append({"from": t0, "to": t1, "edges": [iv.edge_a, iv.edge_b], "U": n * abs(part)})
    U = n * abs(total)
    if U <= 1e-15 * max(math.dist(F, G), 1.0):
        raise EtendueError("the obstacles hide the whole target from the source: no light crosses it")
    return EtendueResult(U=U, n=n, crossed=(), uncrossed=(), windows=tuple(windows))


def etendue_optical(s_f_p1: float, s_f_p2: float, s_g_p1: float, s_g_p2: float) -> float:
    """The 2D etendue from the optical path lengths to a source's two edges (Chaves eq. 4.48).

    Args:
        s_f_p1, s_f_p2: The optical path length [[F, P]] from the source's edge F
            to each end of the target, through whatever lies between.
        s_g_p1, s_g_p2: The same from the other edge G.

    Returns:
        ``|[[F,P2]] + [[G,P1]] - [[F,P1]] - [[G,P2]]|``: the etendue, whichever way
        the ends are named.

    Raises:
        EtendueError: A path length that is not a finite, non-negative number.
    """
    values = []
    for name, s in (("s_f_p1", s_f_p1), ("s_f_p2", s_f_p2), ("s_g_p1", s_g_p1), ("s_g_p2", s_g_p2)):
        try:
            s = float(s)
        except (TypeError, ValueError) as exc:
            raise EtendueError(f"{name} is an optical path length, got {s!r}") from exc
        if not (math.isfinite(s) and s >= 0.0):
            raise EtendueError(f"{name} must be a finite, non-negative length, got {s!r}")
        values.append(s)
    f1, f2, g1, g2 = values
    return abs(f2 + g1 - f1 - g2)


@dataclass(frozen=True)
class EtendueBudget:
    """What a beam (or a Lambertian source) holds: in its 2D section and as a solid.

    ``u_2d`` = 2 n a sin(theta); ``u_3d`` = pi n^2 A sin^2(theta), with ``area`` A
    the aperture's (pi a^2 / 4 unless given).
    """
    aperture: float
    half_angle_deg: float
    n: float
    area: float
    u_2d: float
    u_3d: float

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def etendue_of_beam(aperture: float, half_angle_deg: float, n: float = 1.0,
                    area: Optional[float] = None) -> EtendueBudget:
    """The etendue a beam of a given half-angle holds through an aperture.

    Args:
        aperture: The aperture's width in the 2D section, scene units.
        half_angle_deg: The beam's half-angle, degrees, in (0, 90]. A
            Lambertian source is the beam of 90 degrees through its own face.
        n: The index of the medium the beam is in.
        area: The aperture's area for the 3D figure; default a round aperture
            of diameter ``aperture``. A square die of side s is ``area=s*s``.

    Returns:
        Both figures, the 2D and the 3D.

    Raises:
        EtendueError: An aperture or area that is not positive, an angle
            outside (0, 90], or an index that is not positive.
    """
    a = float(aperture)
    theta = float(half_angle_deg)
    n = _index(n)
    if not (math.isfinite(a) and a > 0.0):
        raise EtendueError(f"aperture must be a positive width, got {aperture!r}")
    if not (math.isfinite(theta) and 0.0 < theta <= 90.0):
        raise EtendueError(f"half_angle_deg must be in (0, 90], got {half_angle_deg!r}")
    A = math.pi * a * a / 4.0 if area is None else float(area)
    if not (math.isfinite(A) and A > 0.0):
        raise EtendueError(f"area must be a positive number, got {area!r}")
    s = math.sin(math.radians(theta))
    return EtendueBudget(aperture=a, half_angle_deg=theta, n=n, area=A,
                         u_2d=2.0 * n * a * s, u_3d=math.pi * n * n * A * s * s)


def etendue_ceiling(source: EtendueBudget, beam: EtendueBudget) -> Dict[str, Any]:
    """The largest share of a source's light a beam can hold, in 2D and in 3D.

    Args:
        source: The source's budget (`etendue_of_beam` at 90 degrees, its face).
        beam: The beam's.

    Returns:
        ``{"fraction_2d", "fraction_3d", "fits_2d", "fits_3d", "ceiling"}``:
        each fraction is min(1, U_beam / U_source). ``ceiling`` is the 3D
        fraction, the bound for an optic that is a solid of revolution; the 2D
        one bounds the section only, and a design that fits in 2D but not in
        3D is said so in ``note``.
    """
    f2 = min(1.0, beam.u_2d / source.u_2d)
    f3 = min(1.0, beam.u_3d / source.u_3d)
    out: Dict[str, Any] = {"fraction_2d": f2, "fraction_3d": f3,
                           "fits_2d": beam.u_2d >= source.u_2d, "fits_3d": beam.u_3d >= source.u_3d,
                           "ceiling": f3}
    if out["fits_2d"] and not out["fits_3d"]:
        out["note"] = (f"the beam holds the source's 2D etendue but only {f3:.1%} of its 3D etendue: "
                       "a design that fits in the section cannot put more than that into the beam as a solid")
    return out


__all__ = ["EtendueBudget", "EtendueError", "EtendueResult", "etendue_ceiling", "etendue_of_beam",
           "etendue_optical", "etendue_strings"]
