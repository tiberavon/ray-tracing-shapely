"""
Python-specific module: triplet -- the thin triplet's starting point from its marginal ray heights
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
The thin triplet's starting point (Shannon, *The Art and Science of Optical Design*, §7.1.2)
===============================================================================
Three thin lenses a, b, c, the stop at b, the object at infinity, the focal
length 1 and the marginal ray entering at height y_a = 1. Four conditions
hold the lens (Shannon's eq. 73):

    y_a φ_a + y_b φ_b + y_c φ_c = 1                  (the power)
    Σ y² φ / V                                       (the axial colour)
    Σ y ȳ φ / V,  ȳ_b = 0                            (the lateral colour)
    P = −Σ φ / n                                     (the Petzval curvature)

Two ways in, as a spreadsheet would take them:

- `triplet_from_spacings(t_a, y_b, ratio, y_c)`: the spaces and two heights
  give the powers by the paraxial trace; the four sums are what results.
- `triplet_from_heights(y_b, y_c, petzval, axial)`: the heights give the
  power, axial colour and Petzval equations as a linear set in the powers;
  the spaces follow from the trace, and the lateral colour is what results.
- `solve_triplet(petzval, axial, lateral, ratio)`: the heights moved until
  the lateral colour is met with the two spaces in a given ratio (Newton's
  method on y_b and y_c), "changing the y height parameters and recomputing".

Each returns the same record: the powers, heights, spaces, the marginal ray's
slopes after each lens, the back focus and the four sums. The chief ray has
unit slope through the stop, so ȳ_a = −t_a and ȳ_c = t_b. Scale by the focal
length f: powers by 1/f, spaces and back focus by f.

The core's `stress.thin_triplet` solves the same four equations for a given
total length at once; the two agree where their inputs do.

The shapes (Kidger, *Fundamental Optical Design*, §10.1). The four equations
above use five of the eight variables (three powers, two spaces); the three
shapes are left for S_I, S_II, S_III and S_V. Bending the outer lenses moves
all four, bending the middle one (at the stop) only S_I and S_II:

- `triplet_lens_sums(record, n, nu, front)`: each thin lens's Seidel sums for
  given front curvatures (the back ones follow from the powers).
- `triplet_bendings(record, n, nu)`: the three shapes that zero S_II, S_III
  and S_V (Newton's method); S_I is what results.
- `triplet_spherical_scan(n, nu, petzval, ratios)`: the spare variable, the
  ratio of the spaces, walked with the shapes followed along the way: S_I as
  a function of it.
- `triplet_for_spherical(n, nu, petzval, spherical, ratios)`: the ratios at
  which S_I takes a given value, every one found along the walk (none when
  the glasses cannot reach it).

Sums are for y_a = 1, the focal length 1 and the chief ray entering at
slope ū = 1 (𝒦 = 1), through the stop at b: S_I scales by y⁴/f³, S_II by 𝒦 y²/f², S_III and S_IV by 𝒦²/f,
S_V by 𝒦³/y², the zeros by none of them.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

from .pupils import seidel_terms
from .seidel_tables import paraxial_surfaces
from .structural import SeidelSums

__all__ = ["solve_triplet", "triplet_bendings", "triplet_for_spherical", "triplet_from_heights",
           "triplet_from_spacings", "triplet_lens_sums", "triplet_spherical_scan"]


def _check_glass(n: Sequence[float], nu: Sequence[float]) -> None:
    if len(n) != 3 or len(nu) != 3:
        raise ValueError("a triplet has three lenses: three indices and three Abbe numbers")
    if any(k <= 1.0 for k in n) or any(v <= 0.0 for v in nu):
        raise ValueError("indices above 1 and positive Abbe numbers")


def _record(y: Tuple[float, float, float], phi: Tuple[float, float, float], t_a: float, t_b: float,
            n: Sequence[float], nu: Sequence[float]) -> Dict[str, float]:
    u_a = -y[0] * phi[0]
    u_b = u_a - y[1] * phi[1]
    u_c = u_b - y[2] * phi[2]
    ybar = (-t_a, 0.0, t_b)
    return {"phi_a": phi[0], "phi_b": phi[1], "phi_c": phi[2], "y_a": y[0], "y_b": y[1], "y_c": y[2],
            "t_a": t_a, "t_b": t_b, "u_a": u_a, "u_b": u_b, "u_c": u_c,
            "back_focus": -y[2] / u_c if u_c else math.inf,
            "power": sum(h * p for h, p in zip(y, phi)),
            "axial": sum(h * h * p / v for h, p, v in zip(y, phi, nu)),
            "lateral": sum(h * hb * p / v for h, hb, p, v in zip(y, ybar, phi, nu)),
            "petzval": -sum(p / k for p, k in zip(phi, n))}


def triplet_from_spacings(t_a: float, y_b: float, *, ratio: float = 1.0, y_c: float, n: Sequence[float],
                          nu: Sequence[float]) -> Dict[str, float]:
    """The thin triplet whose first space is ``t_a``, second ``ratio``·t_a, with the marginal ray at heights 1,
    ``y_b``, ``y_c`` and leaving at slope −1 (focal length 1): φ_a = (1 − y_b)/t_a, then φ_b and φ_c from the
    slopes. The four sums are what results.

    Raises:
        ValueError: a space not positive, a height zero, or not three glasses.
    """
    _check_glass(n, nu)
    t_b = ratio * t_a
    if not (t_a > 0 and t_b > 0):
        raise ValueError(f"the spaces must be positive, got {t_a}, {t_b}")
    if y_b == 0 or y_c == 0:
        raise ValueError("the marginal ray's heights at b and c must not be zero")
    phi_a = (1.0 - y_b) / t_a
    u_a = -phi_a
    u_b = (y_c - y_b) / t_b
    return _record((1.0, y_b, y_c), (phi_a, (u_a - u_b) / y_b, (u_b + 1.0) / y_c), t_a, t_b, n, nu)


def _solve3(a, b):
    m = [list(row) + [bi] for row, bi in zip(a, b)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-300:
            raise ZeroDivisionError("singular")
        m[col], m[piv] = m[piv], m[col]
        for r in range(3):
            if r != col:
                k = m[r][col] / m[col][col]
                m[r] = [x - k * w for x, w in zip(m[r], m[col])]
    return [m[i][3] / m[i][i] for i in range(3)]


def triplet_from_heights(y_b: float, y_c: float, *, n: Sequence[float], nu: Sequence[float], petzval: float,
                         axial: float = 0.0) -> Dict[str, float]:
    """The thin triplet whose marginal ray is at heights 1, ``y_b``, ``y_c``: the power (1), the axial colour
    (``axial``, Σ y²φ/V) and the Petzval curvature (``petzval``, −Σφ/n; −1/3.5 for a Petzval radius of −3.5 f) as
    a linear set in the three powers; then the spaces from the paraxial trace. The lateral colour is what results.

    Raises:
        ValueError: not three glasses, heights giving no solution, or a space with no finite value.
    """
    _check_glass(n, nu)
    y = (1.0, float(y_b), float(y_c))
    a = [list(y), [h * h / v for h, v in zip(y, nu)], [-1.0 / k for k in n]]
    try:
        phi = _solve3(a, [1.0, float(axial), float(petzval)])
    except ZeroDivisionError:
        raise ValueError(f"no powers for heights {y_b}, {y_c}: the three equations are dependent") from None
    u_b = -phi[0] - y_b * phi[1]
    if phi[0] == 0 or u_b == 0:
        raise ValueError(f"heights {y_b}, {y_c} put a ray parallel to the axis: no finite space")
    return _record(y, tuple(phi), (1.0 - y_b) / phi[0], (y_c - y_b) / u_b, n, nu)


def solve_triplet(*, n: Sequence[float], nu: Sequence[float], petzval: float, axial: float = 0.0,
                  lateral: float = 0.0, ratio: float = 1.0, start: Tuple[float, float] = (0.75, 0.85),
                  tol: float = 1e-13, max_iter: int = 60) -> Dict[str, float]:
    """The thin triplet with the power, ``axial`` colour and ``petzval`` curvature met by `triplet_from_heights`,
    and its heights y_b, y_c moved by Newton's method until the ``lateral`` colour is met with the spaces in the
    ``ratio`` t_b/t_a (1: equal spaces, Shannon's suggestion).

    Raises:
        ValueError: no convergence from ``start``, or a solution with a space not positive.
    """
    def residual(x):
        r = triplet_from_heights(x[0], x[1], n=n, nu=nu, petzval=petzval, axial=axial)
        return [r["lateral"] - lateral, r["t_b"] - ratio * r["t_a"]]

    x = [float(start[0]), float(start[1])]
    for _ in range(max_iter):
        try:
            r = residual(x)
        except ValueError:
            break
        if max(abs(v) for v in r) < tol:
            out = triplet_from_heights(x[0], x[1], n=n, nu=nu, petzval=petzval, axial=axial)
            if out["t_a"] <= 0 or out["t_b"] <= 0:
                raise ValueError(f"the solution from {start} has a space not positive: {out['t_a']}, {out['t_b']}")
            return out
        h = 1e-7
        cols = []
        for j in range(2):
            xp = list(x)
            xp[j] += h
            cols.append([(a - b) / h for a, b in zip(residual(xp), r)])
        det = cols[0][0] * cols[1][1] - cols[1][0] * cols[0][1]
        if det == 0:
            break
        x = [x[0] - (r[0] * cols[1][1] - r[1] * cols[1][0]) / det,
             x[1] - (cols[0][0] * r[1] - cols[0][1] * r[0]) / det]
    raise ValueError(f"no thin triplet found from the heights {start}")



# --- the shapes (Kidger §10.1) ----------------------------------------------------------------------------------

def triplet_lens_sums(record: Dict[str, float], n: Sequence[float], nu: Sequence[float],
                      front: Sequence[float]) -> List[SeidelSums]:
    """Each thin lens's Seidel sums (S_I … S_V, C_L, C_T) for the ``front`` curvatures of lenses a, b, c; the back
    curvatures are c − φ/(n − 1). The marginal ray enters at height 1 and the chief ray at slope 1 (𝒦 = 1), aimed
    through the stop at b; the record's spaces between the lenses.

    Raises:
        ValueError: not three glasses or not three curvatures.
    """
    _check_glass(n, nu)
    if len(front) != 3:
        raise ValueError(f"three front curvatures, got {len(front)}")
    phi = (record["phi_a"], record["phi_b"], record["phi_c"])
    curv: List[float] = []
    for c, p, k in zip(front, phi, n):
        curv += [float(c), float(c) - p / (k - 1.0)]
    idx = [1.0, n[0], 1.0, n[1], 1.0, n[2], 1.0]
    ybar_a = -record["t_a"] / (1.0 - record["t_a"] * phi[0])
    surf = paraxial_surfaces(curv, [0.0, record["t_a"], 0.0, record["t_b"], 0.0], idx, marginal=(1.0, 0.0),
                             chief=(ybar_a, 1.0))
    dn = [0.0, (n[0] - 1.0) / nu[0], 0.0, (n[1] - 1.0) / nu[1], 0.0, (n[2] - 1.0) / nu[2], 0.0]
    terms = seidel_terms(surf, dn=dn[:-1], dn_prime=dn[1:])
    return [SeidelSums(*(a + b for a, b in zip(terms[2 * k].as_tuple(), terms[2 * k + 1].as_tuple())))
            for k in range(3)]


def _total(lenses: Sequence[SeidelSums]) -> SeidelSums:
    return SeidelSums(*(sum(v) for v in zip(*(s.as_tuple() for s in lenses))))


def _bend(record, n, nu, start, tol, max_iter):
    def f(x):
        t = _total(triplet_lens_sums(record, n, nu, x))
        return [t.S_II, t.S_III, t.S_V]

    x = [float(v) for v in start]
    for _ in range(max_iter):
        r = f(x)
        if not all(math.isfinite(v) for v in r):
            return None
        if max(abs(v) for v in r) < tol:
            return x
        h = 1e-7
        cols = []
        for j in range(3):
            xp = list(x)
            xp[j] += h
            cols.append([(a - b) / h for a, b in zip(f(xp), r)])
        try:
            dx = _solve3([[cols[j][i] for j in range(3)] for i in range(3)], r)
        except ZeroDivisionError:
            return None
        x = [a - b for a, b in zip(x, dx)]
    return None


def triplet_bendings(record: Dict[str, float], n: Sequence[float], nu: Sequence[float], *,
                     start: Sequence[float] = (2.5, -2.0, 0.5), tol: float = 1e-12,
                     max_iter: int = 60) -> Dict[str, Any]:
    """The thin triplet's three shapes with S_II, S_III and S_V zero (Newton's method on the front curvatures from
    ``start``, then from a small grid of starts if that fails); S_I, S_IV and the colours are what results.

    Returns:
        the ``record``'s entries and ``front``, ``back`` (each lens's curvatures, focal length 1), ``lenses`` (each
        lens's `SeidelSums`) and ``sums`` (their total).

    Raises:
        ValueError: no shapes found.
    """
    _check_glass(n, nu)
    starts = [tuple(start)] + [(a, b, c) for a in (1.0, 2.5, 4.0) for b in (-3.0, -1.0, 1.0) for c in (-1.0, 0.5, 2.0)]
    for s0 in starts:
        x = _bend(record, n, nu, s0, tol, max_iter)
        if x is not None:
            break
    else:
        raise ValueError("no shapes give zero coma, astigmatism and distortion for these powers")
    lenses = triplet_lens_sums(record, n, nu, x)
    phi = (record["phi_a"], record["phi_b"], record["phi_c"])
    out: Dict[str, Any] = dict(record)
    out.update(front=tuple(x), back=tuple(c - p / (k - 1.0) for c, p, k in zip(x, phi, n)), lenses=lenses,
               sums=_total(lenses))
    return out


def _first_triplet(n, nu, petzval, axial, lateral, ratio, start):
    starts = [tuple(start)] + [(a, b) for a in (0.6, 0.75, 0.9) for b in (0.6, 0.85, 1.1)]
    for s0 in starts:
        try:
            rec = solve_triplet(n=n, nu=nu, petzval=petzval, axial=axial, lateral=lateral, ratio=ratio, start=s0)
        except ValueError:
            continue
        if rec["t_a"] > 1e-9 and rec["t_b"] > 1e-9 and 0.0 < rec["y_b"]:
            return rec
    raise ValueError(f"no thin triplet with positive spaces at the ratio {ratio}")


def _step(n, nu, petzval, axial, lateral, ratio, prev):
    rec = solve_triplet(n=n, nu=nu, petzval=petzval, axial=axial, lateral=lateral, ratio=ratio,
                        start=(prev["y_b"], prev["y_c"]))
    return triplet_bendings(rec, n, nu, start=prev["front"])


def triplet_spherical_scan(n: Sequence[float], nu: Sequence[float], *, petzval: float,
                           ratios: Sequence[float], axial: float = 0.0, lateral: float = 0.0,
                           start: Tuple[float, float] = (0.75, 0.85)) -> List[Dict[str, Any]]:
    """The thin triplet (`solve_triplet`) with its shapes (`triplet_bendings`) at each ratio t_b/t_a of
    ``ratios``, walked outward from the ratio nearest 1, each solution started from its neighbour's. The walk stops,
    on either side, at the first ratio with no triplet or no shapes.

    Returns:
        the records with shapes found, in the order of ``ratios``.

    Raises:
        ValueError: no ratios, or none positive.
    """
    rs = [float(r) for r in ratios]
    if not rs or min(rs) <= 0.0:
        raise ValueError("the ratios of the spaces must be positive")
    i0 = min(range(len(rs)), key=lambda i: abs(math.log(rs[i])))
    first = triplet_bendings(_first_triplet(n, nu, petzval, axial, lateral, rs[i0], start), n, nu)
    found = {i0: first}
    for direction in (-1, 1):
        prev, i = first, i0 + direction
        while 0 <= i < len(rs):
            try:
                prev = _step(n, nu, petzval, axial, lateral, rs[i], prev)
            except ValueError:
                break
            found[i] = prev
            i += direction
    return [found[i] for i in sorted(found)]


def triplet_for_spherical(n: Sequence[float], nu: Sequence[float], *, petzval: float, spherical: float = 0.0,
                          ratios: Sequence[float] = tuple(0.2 * 1.08 ** k for k in range(42)), axial: float = 0.0,
                          lateral: float = 0.0, start: Tuple[float, float] = (0.75, 0.85),
                          tol: float = 1e-10) -> List[Dict[str, Any]]:
    """Kidger's procedure: the thin triplets with all four equations met, S_II = S_III = S_V = 0 and S_I equal to
    ``spherical``, by "returning to the first four equations and using the spare variable": `triplet_spherical_scan`
    over ``ratios``, then bisection on the ratio inside each interval where S_I − ``spherical`` changes sign.

    Returns:
        one record (as `triplet_bendings`) per crossing, by ratio; empty when S_I does not reach ``spherical``
        anywhere on the walk.
    """
    scan = triplet_spherical_scan(n, nu, petzval=petzval, ratios=ratios, axial=axial, lateral=lateral, start=start)
    out = []
    for a, b in zip(scan, scan[1:]):
        fa, fb = a["sums"].S_I - spherical, b["sums"].S_I - spherical
        if fa == 0.0:
            out.append(a)
            continue
        if fa * fb > 0.0:
            continue
        lo, hi, flo = a, b, fa
        for _ in range(200):
            mid_ratio = 0.5 * (lo["t_b"] / lo["t_a"] + hi["t_b"] / hi["t_a"])
            mid = _step(n, nu, petzval, axial, lateral, mid_ratio, lo)
            fm = mid["sums"].S_I - spherical
            if abs(fm) < tol or abs(hi["t_b"] / hi["t_a"] - lo["t_b"] / lo["t_a"]) < 1e-14:
                break
            if fm * flo > 0.0:
                lo, flo = mid, fm
            else:
                hi = mid
        out.append(mid)
    if scan and scan[-1]["sums"].S_I == spherical:
        out.append(scan[-1])
    return out
