"""
Python-specific module: rxi iterative -- the RXI's iterative calculation (Chaves section 9.6), run as a cross-check of the direct one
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
PYTHON-SPECIFIC MODULE: rxi iterative
===============================================================================
Chaves §9.6 designs an RXI by iteration: take a top curve s1, compute the
bottom s2 from it, recompute s1 from that s2, and repeat until s1 stops
changing. §9.7 (`rxi_direct.RXIOpticDirect`) builds the same kind of optic
directly, portion by portion. Two methods for one problem: each checks the
other.

The two steps, for the bundles of `RXIOpticDirect` (w1's rays, along v1,
to R2 with the optical path S14; w2's, along v2, to R1 with S23; the
receiver edges' wavefronts w4 and w3 carried through the cavity):

- **The bottom from the top** (Fig. 9.56, 9.60, eq. 9.41-9.42). A top point
  P: w1's ray refracted there travels along d, with the optical path
  S_P = S14 - v1.P still to go. For a point S(sigma) of the top, R2's ray
  reflected there travels along v(sigma); the point Q(sigma) on it at the
  optical path S_P - [R2, S] from the line w through P perpendicular to d
  is ``coptsl``'s (eq. 9.42). Q(sigma) is the bottom point when its foot on
  w is P: a root in sigma.
- **The top from the bottom** (Fig. 9.58). A bottom point Q: w2's ray
  refracted by the current top and reaching Q, reflected there, gives the
  new top point at the optical path S23 to R1.

The first is the book's own construction, which the direct method never
uses (it grows the bottom from R2's rays reflected at the top). So the
direct RXI as a fixed point of the first step is an independent check of
it, and a top perturbed and iterated back to the direct one checks that
the two methods find one optic.

Both run on the direct RXI's boundary: its rim seed (A, C and the straight
top AC; the oval DE of the bottom), its cavity, and its optical paths.
The book's §9.6 example starts from its own top (a line, an ellipse and a
cubic) over a receiver immersed in the glass, which is another optic: it
cannot be compared with the direct one.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple, TYPE_CHECKING

import numpy as np

from .nonimaging_geometry import rfr
from .sms_chain import RefractedEikonal, SMSPoint, _bisect, curve_through, eikonal_reflect_step, reflect

if TYPE_CHECKING:
    from .rxi_direct import RXIOpticDirect

Point = Tuple[float, float]


def _nrm(v: Point) -> Point:
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _curve(points: Sequence[SMSPoint]):
    return curve_through([q.p for q in points], [q.n for q in points])


def _up_normal(curve, s: float) -> Point:
    d = curve.deriv(s)
    m = _nrm((-d[1], d[0]))
    return m if m[1] > 0 else (-m[0], -m[1])


def bottom_from_top(rxi: "RXIOpticDirect", top: Sequence[SMSPoint], params: Optional[Sequence[float]] = None,
                    per_span: int = 2) -> List[Tuple[float, SMSPoint]]:
    """The bottom points of a top (Chaves Fig. 9.60, eq. 9.41-9.42): for each top parameter, w1's ray refracted
    there, reflected at the bottom point found, reflected again at the top toward R2 with the optical path S14.

    Args:
        rxi: The direct RXI whose bundles, paths and cavity are used.
        top: The top's points with their normals, from the rim inward (the curve through them is the top).
        params: The top parameters to start from (default: every half knot from the first).
        per_span: The scan of sigma, per knot span.

    Returns:
        ``(top parameter, bottom point)`` for each parameter that has one; a parameter whose ray meets no
        bottom (inside the cavity's reach) is left out.
    """
    n, v1 = rxi.n_lens, rxi.v1
    c = _curve(top)
    last = float(len(top) - 1)
    if params is None:
        params = [j / 2 for j in range(1, 2 * len(top) - 1)]
    out = []
    hint = rxi._s_M
    for sp in params:
        P, nP = c.point(sp), _up_normal(c, sp)
        d = rfr((-v1[0], -v1[1]), (-nP[0], -nP[1]), 1.0, n)            # into the glass
        if d is None:
            continue
        S_P = rxi.S14 - _dot(v1, P)
        t = (-d[1], d[0])

        def at(s: float, P=P, d=d, S_P=S_P, t=t):
            S = c.point(s)
            path, ray, _ = rxi.w4(S, hint=hint)
            m = _up_normal(c, s)
            v = reflect(ray, m if _dot(ray, m) > 0 else (-m[0], -m[1]))
            tau = ((S_P - path) / n - _dot((S[0] - P[0], S[1] - P[1]), d)) / (1.0 + _dot(v, d))
            Q = (S[0] + tau * v[0], S[1] + tau * v[1])
            return _dot((Q[0] - P[0], Q[1] - P[1]), t), Q, S, tau

        prev, root = None, None
        for j in range(int(math.floor(sp * per_span)), int(last * per_span) + 1):
            s = j / per_span
            try:
                m, _, _, tau = at(s)
            except ValueError:
                prev = None
                continue
            if prev is not None and (prev[1] > 0) != (m > 0) and tau > 0:
                root = _bisect(lambda x: at(x)[0], prev[0], s)
                break
            prev = (s, m)
        if root is None:
            continue
        _, Q, S, _ = at(root)
        u = _nrm((S[0] - Q[0], S[1] - Q[1]))
        out.append((sp, SMSPoint(Q, _nrm((u[0] - d[0], u[1] - d[1])))))
    return out


def top_from_bottom(rxi: "RXIOpticDirect", bottom: Sequence[SMSPoint], top: Sequence[SMSPoint]) -> List[SMSPoint]:
    """The new top points of a bottom (Chaves Fig. 9.58): w2's ray refracted by the current top and reaching each
    bottom point, reflected there, meets the new top at the optical path S23 to R1 (through the cavity)."""
    n = rxi.n_lens
    w2_in = RefractedEikonal(_curve(top), ("plane", rxi.v2), 1.0, n, side=1.0)
    out, hint = [], rxi._s_N
    for q in bottom:
        try:
            path, ray, _ = w2_in(q.p)
            P, hint = eikonal_reflect_step(q.p, q.n, ray, path, lambda X, h=hint: rxi.w3(X, hint=h), rxi.S23, n,
                                           4.0 * rxi.half_aperture)
        except ValueError:
            continue
        out.append(P)
    return out


def distance_to(points: Sequence[Point], surface: Sequence[SMSPoint], per_span: int = 50) -> float:
    """The largest distance from the points to the curve through ``surface`` (sampled ``per_span`` per knot span,
    the samples joined by straight lines)."""
    c = _curve(surface)
    m = int((len(surface) - 1) * per_span)
    poly = np.array([c.point(k / per_span) for k in range(m + 1)])
    a, ab = poly[:-1], poly[1:] - poly[:-1]
    worst = 0.0
    for p in points:
        ap = np.asarray(p) - a
        t = np.clip(np.einsum("ij,ij->i", ap, ab) / np.einsum("ij,ij->i", ab, ab), 0.0, 1.0)
        worst = max(worst, float(np.min(np.hypot(*(ap - t[:, None] * ab).T))))
    return worst


@dataclass
class RXIIteration:
    """The iteration's result: the last top and bottom (each from the rim inward), and per iteration the
    largest distance of the new top's points from the previous top (``changes``)."""
    top: List[SMSPoint]
    bottom: List[SMSPoint]
    changes: List[float] = field(default_factory=list)
    converged: bool = False


def iterate_rxi(rxi: "RXIOpticDirect", top: Sequence[SMSPoint], max_iter: int = 8, tol: float = 1e-6,
                merge: float = 1e-3) -> RXIIteration:
    """The iterative calculation (Chaves §9.6) on the direct RXI's boundary, from a starting top.

    Each iteration: the bottom is the rim oval DE and the bottom of the current top (``bottom_from_top``); the
    new top is the rim AC and the top of that bottom (``top_from_bottom``), its points ordered inward and those
    closer than ``merge`` taken once. It stops when the new top's points are within ``tol`` of the previous top,
    or after ``max_iter`` iterations.

    Args:
        rxi: The direct RXI: its rim, cavity, bundles and optical paths.
        top: The starting top's points with their normals, from A inward (A and C first, as the rim).
    """
    current = list(top)
    rim_top = [SMSPoint(rxi.A, rxi.ac_normal), SMSPoint(rxi.C, rxi.ac_normal)]
    out = RXIIteration(top=current, bottom=[])
    for _ in range(max_iter):
        bottom = list(rxi.DE) + [q for _, q in bottom_from_top(rxi, current)]
        new = [q for q in top_from_bottom(rxi, bottom, current) if q.p[0] < rxi.C[0] - 1e-9]
        new.sort(key=lambda q: -q.p[0])
        kept: List[SMSPoint] = []
        for q in new:
            if not kept or math.dist(q.p, kept[-1].p) > merge:
                kept.append(q)
        nxt = rim_top + kept
        out.changes.append(distance_to([q.p for q in nxt], current))
        out.top, out.bottom, current = nxt, bottom, nxt
        if out.changes[-1] < tol:
            out.converged = True
            break
    return out


__all__ = ["RXIIteration", "bottom_from_top", "distance_to", "iterate_rxi", "top_from_bottom"]
