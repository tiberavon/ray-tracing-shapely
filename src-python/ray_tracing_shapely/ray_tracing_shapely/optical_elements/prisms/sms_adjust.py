"""
Python-specific module: sms adjust -- the SMS optical path length adjustment, for wavefronts not symmetric about the optic (Chaves section 9.8)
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
PYTHON-SPECIFIC MODULE: sms adjust
===============================================================================
An RR lens couples two input wavefronts w1, w2 (index n1) to two output
wavefronts R1, R2 (index n3) through glass of index n2: w2's light to R1
with the optical path S_A, w1's to R2 with S_B (Chaves §9.8, Fig. 9.72).
When the layout is symmetric about the lens, S_A = S_B. When it is not
(a tilted beam, an off-axis receiver), S_B is not known in advance.

**The chain from one point.** From a seed P0 on the top surface, with its
normal n0, the SMS step (`sms_chain.sms_chain_step`) gives a chain both
ways:

- P side: w2's ray refracted at P0 with the path S_A to R1 gives P1 on the
  bottom; R2's ray (traced back) through P1 with the path S_B to w1 gives
  P2 on the top; and so on;
- Q side: w1's ray at P0 with S_B to R2 gives Q1; R1's ray through Q1 with
  S_A to w2 gives Q2; and so on.

Each chain converges toward the rim, where the edge rays meet, its steps
shrinking; it ends at the first step that grows (past the rim), or that has
no solution.

**The adjustment.** For an arbitrary S_B, the curve through the top points
alone (..., P4, P2, P0, Q2, Q4, ...) is smooth, but its normal m0 at P0
is not the SMS normal n0: the chain's normals undulate (Fig. 9.72b-9.73).
The angle beta between n0 and m0 is a function of S_B; the S_B with
beta(S_B) = 0 makes the points and the normals agree (Fig. 9.74), and an
optic built through them works. Here the curve is fitted to the top points
in a frame at P0 (points only, as the book interpolates),
and the root is bracketed around the symmetric guess and bisected. The
curve through a point is the exact quartic through it and its four
nearest neighbours: an interpolation of the points alone, local, as a
spline is (a single polynomial through all of them strays from a surface
this curved).

A front is a point (`Front.point`) or a flat wavefront (`Front.plane`,
through Q with the light's direction d), in the medium of its index; or,
on either side, the eikonal of one of those after a refracting curve
(`Front.eikonal`, a `RefractedEikonal`): the wavefront inside a glass whose
outer face is already designed, which is how the two faces of an air gap
cut through an optic are solved between the outer faces it keeps.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np

from .nonimaging_geometry import rfr
from .sms_chain import EikonalTarget, PlaneTarget, PointTarget, SMSPoint, _orient_toward_travel, sms_chain_step

Point = Tuple[float, float]


class PathAdjustError(ValueError):
    """An adjustment with no solution in reach, with the reason."""


def _nrm(v: Point) -> Point:
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


@dataclass(frozen=True)
class Front:
    """A wavefront an RR lens couples: a point G, or a flat wavefront through Q with the light's unit
    direction d, in a medium of index n."""
    kind: str
    at: Point
    n: float = 1.0
    d: Optional[Point] = None
    target: Optional[object] = None

    @classmethod
    def wavefront(cls, target) -> "Front":
        """An output front that is any SMS target (``sms_chain.Target``: a sampled wavefront, an eikonal):
        the light goes to it, so only the output side's methods (``path_to``, ``source_out``, ``forward``)
        apply."""
        return cls("target", (0.0, 0.0), float(target.n), None, target)

    @classmethod
    def eikonal(cls, eikonal, n: float) -> "Front":
        """A front known by its eikonal after a refracting curve (a ``sms_chain.RefractedEikonal``, or any
        callable P -> (optical path, unit direction at P, ...)), in the medium of index n behind the curve.
        As an input front, the light comes from it along the eikonal's direction; as an output front, the
        eikonal is that of the output traced back (light is reversible), and the light goes to it."""
        return cls("eikonal", (0.0, 0.0), float(n), None, EikonalTarget(eikonal, n))

    @classmethod
    def point(cls, G: Point, n: float = 1.0) -> "Front":
        return cls("point", (float(G[0]), float(G[1])), float(n))

    @classmethod
    def plane(cls, Q: Point, d: Point, n: float = 1.0) -> "Front":
        return cls("plane", (float(Q[0]), float(Q[1])), float(n), _nrm(d))

    def _input(self) -> None:
        if self.kind == "target":
            raise ValueError("Front.wavefront is an output front: the light goes to it, not from it")

    def path_from(self, P: Point) -> float:
        """The optical path of the light from this (input) front to P."""
        self._input()
        if self.kind == "eikonal":
            return self.target.path(P)
        if self.kind == "point":
            return self.n * math.dist(self.at, P)
        return self.n * _dot((P[0] - self.at[0], P[1] - self.at[1]), self.d)

    def path_to(self, P: Point) -> float:
        """The optical path of the light from P to this (output) front."""
        if self.kind in ("target", "eikonal"):
            return self.target.path(P)
        if self.kind == "point":
            return self.n * math.dist(self.at, P)
        return self.n * _dot((self.at[0] - P[0], self.at[1] - P[1]), self.d)

    def source_in(self, P: Point) -> Point:
        """A point the light arriving at P from this (input) front comes from."""
        self._input()
        if self.kind == "eikonal":
            d = self.target.direction(P)                 # back toward the source
            return (P[0] + d[0], P[1] + d[1])
        return self.at if self.kind == "point" else (P[0] - self.d[0], P[1] - self.d[1])

    def source_out(self, P: Point) -> Point:
        """A point the light traced back from this (output) front to P comes from."""
        if self.kind in ("target", "eikonal"):
            d = self.target.direction(P)
            return (P[0] + d[0], P[1] + d[1])
        return self.at if self.kind == "point" else (P[0] + self.d[0], P[1] + self.d[1])

    def forward(self):
        """The target of light going to this (output) front."""
        if self.kind in ("target", "eikonal"):
            return self.target
        return PointTarget(self.at, self.n) if self.kind == "point" else PlaneTarget(self.at, self.d, self.n)

    def backward(self):
        """The target of light traced back to this (input) front."""
        self._input()
        if self.kind == "eikonal":
            return self.target
        if self.kind == "point":
            return PointTarget(self.at, self.n)
        return PlaneTarget(self.at, (-self.d[0], -self.d[1]), self.n)


@dataclass(frozen=True)
class AdjustedChain:
    """The SMS chain from P0 at the adjusted path lengths.

    Attributes:
        S_A: w2 to R1 (as given). S_B: w1 to R2, adjusted.
        beta_deg: The angle between the SMS normal at P0 and the normal of the curve through the top points,
            at the adjusted S_B (0 to the bisection's tolerance).
        beta_unadjusted_deg: The same angle at the symmetric guess for S_B, for comparison.
        top, bottom: The two surfaces' points with their SMS normals, ordered along the surface (Q side, P0,
            P side for the top).
        mismatch_deg: Per surface, the largest angle between an SMS normal and the normal of the curve fitted
            through that surface's points: small when the chain is smooth.
    """
    S_A: float
    S_B: float
    beta_deg: float
    beta_unadjusted_deg: float
    top: Tuple[SMSPoint, ...]
    bottom: Tuple[SMSPoint, ...]
    mismatch_deg: dict = field(default_factory=dict)

    def outline(self) -> List[dict]:
        """The lens as a glass path: the top through its points, the bottom back, each a spline with the
        chain's normals (turned to one side: the top's away from the bottom), the rims straight."""
        from .sms_chain import spline_outline  # noqa: PLC0415
        mid_top = self.top[len(self.top) // 2].p
        mid_bot = self.bottom[len(self.bottom) // 2].p
        up = _nrm((mid_top[0] - mid_bot[0], mid_top[1] - mid_bot[1]))

        def one_sign(points, out):
            return [q if _dot(q.n, out) > 0 else SMSPoint(q.p, (-q.n[0], -q.n[1])) for q in points]
        top = one_sign(self.top, up)
        last = top[-1].p
        bottom = one_sign(self.bottom, (-up[0], -up[1]))
        if math.dist(bottom[0].p, last) > math.dist(bottom[-1].p, last):   # the outline turns at the top's end
            bottom = bottom[::-1]
        return spline_outline([q.p for q in top] + [q.p for q in bottom], [top, bottom],
                              axis_x=self.top[len(self.top) // 2].p[0])

    def glass(self, scene, n: float, name: str = "lens", partial_reflect: bool = True):
        """The lens as a ``CurvedGlass`` in ``scene`` (not added to it)."""
        from ..curved_glass import CurvedGlass  # noqa: PLC0415
        g = CurvedGlass(scene, {"path": self.outline(), "refIndex": float(n), "partialReflect": bool(partial_reflect)})
        g.name = name
        return g


def _chain(w1: Front, w2: Front, r1: Front, r2: Front, p0: SMSPoint, n2: float, S_A: float, S_B: float,
           steps: int) -> Tuple[List[SMSPoint], List[SMSPoint], List[SMSPoint], List[SMSPoint]]:
    """The P and Q chains from P0: (top P, bottom P, top Q, bottom Q), each from P0 outward."""
    def down(q: SMSPoint, w: Front, r: Front, S: float) -> SMSPoint:      # top point, w's ray, to r
        return sms_chain_step(q.p, q.n, w.source_in(q.p), w.n, n2, r.forward(), None, r.n,
                              S - w.path_from(q.p), "refract", "refract")

    def up(q: SMSPoint, r: Front, w: Front, S: float) -> SMSPoint:        # bottom point, r's ray back, to w
        return sms_chain_step(q.p, q.n, r.source_out(q.p), r.n, n2, w.backward(), None, w.n,
                              S - r.path_to(q.p), "refract", "refract")

    out = []
    for (wa, ra, Sa), (rb, wb, Sb) in (((w2, r1, S_A), (r2, w1, S_B)), ((w1, r2, S_B), (r1, w2, S_A))):
        tops, bots = [], []
        q = p0
        for _ in range(steps):
            try:
                b = down(q, wa, ra, Sa)
                if _grows(bots, b):
                    break
                bots.append(b)
                q = up(b, rb, wb, Sb)
                if _grows([p0] + tops, q):
                    break
                tops.append(q)
            except ValueError:
                break
        out += [tops, bots]
    return out[0], out[1], out[2], out[3]


#: A chain converges toward the rim, where the edge rays meet, its steps shrinking; a step that grows by more
#: than this has gone past it.
GROWTH = 1.5


def _grows(chain: List[SMSPoint], new: SMSPoint) -> bool:
    """Whether the new point's step is longer than GROWTH times the chain's last step on that surface."""
    if len(chain) < 2:
        return False
    return math.dist(chain[-1].p, new.p) > GROWTH * math.dist(chain[-2].p, chain[-1].p)


def _frame(p0: SMSPoint) -> Tuple[Point, Point]:
    n0 = _nrm(p0.n)
    return (-n0[1], n0[0]), n0


#: How many neighbouring points the curve through a point interpolates: the exact quartic through five.
WINDOW = 5


def _slope(points: List[Point], k: int, frame: Tuple[Point, Point]) -> float:
    """The slope dv/du at points[k] of the polynomial through it and its nearest neighbours (WINDOW of them),
    in the frame (t, nv) at points[k]: the curve through the points alone, as the book interpolates."""
    lo = max(0, min(k - WINDOW // 2, len(points) - WINDOW))
    near = points[lo:lo + WINDOW]
    t, nv = frame
    o = points[k]
    u = np.array([_dot((p[0] - o[0], p[1] - o[1]), t) for p in near])
    v = np.array([_dot((p[0] - o[0], p[1] - o[1]), nv) for p in near])
    c = np.polyfit(u, v, len(near) - 1)
    return float(np.polyval(np.polyder(c), 0.0))


def _beta(top: List[Point], k: int, p0: SMSPoint) -> float:
    """The signed angle (radians) between the SMS normal at P0 (top[k]) and the normal of the curve through
    the top points there."""
    return math.atan(_slope(top, k, _frame(p0)))


def _mismatch(points: List[SMSPoint]) -> float:
    """The largest angle (degrees) between a point's SMS normal and the normal of the curve through the points."""
    pts = [q.p for q in points]
    return max(abs(math.degrees(math.atan(_slope(pts, k, _frame(q))))) for k, q in enumerate(points))


def symmetric_guess(w: Front, r: Front, p0: SMSPoint, n2: float, thickness: float) -> float:
    """The optical path from w to r of w's ray refracted at P0, run ``thickness`` into the glass and then
    straight to r: S_A from a thickness, and the starting guess for S_B."""
    if w.kind == "point":
        d = _nrm((p0.p[0] - w.at[0], p0.p[1] - w.at[1]))
    elif w.kind == "eikonal":
        d = w.target.eikonal(p0.p)[1]
    else:
        d = w.d
    nn = _orient_toward_travel(p0.n, d)
    t = rfr((-d[0], -d[1]), nn, w.n, n2)
    if t is None:
        raise PathAdjustError("symmetric_guess: total internal reflection at P0")
    B = (p0.p[0] + thickness * t[0], p0.p[1] + thickness * t[1])
    return w.path_from(p0.p) + n2 * thickness + r.path_to(B)


#: A beta (radians) this small at the guess is zero: the chain's own rounding. Bracketing from it would find
#: whichever root is nearest in the search, not the guess (a symmetric gap's chain, 1e-14 at the guess, gave
#: a second root 0.0017 away).
BETA_ZERO = 1e-12


def adjust_path_lengths(w1: Front, w2: Front, r1: Front, r2: Front, p0: SMSPoint, n2: float, thickness: float,
                        steps: int = 8, tol: float = 1e-12, search: int = 60) -> AdjustedChain:
    """The SMS optical path length adjustment (Chaves §9.8): S_A from the thickness at P0, and the S_B at which
    the curve through the chain's top points has the SMS normal at P0.

    Args:
        w1, w2: The input fronts (light from them): w1's goes to R2, w2's to R1.
        r1, r2: The output fronts.
        p0: The seed on the top surface, with its normal.
        n2: The lens's index.
        thickness: How far w2's ray at P0 runs in the glass to the bottom: sets S_A.
        steps: Chain steps each way from P0 (each gives one bottom and one top point).
        tol: The bisection's tolerance on S_B.
        search: How many steps of the bracket search either side of the guess.

    Raises:
        PathAdjustError: No S_B within the search where beta changes sign.
    """
    S_A = symmetric_guess(w2, r1, p0, n2, thickness)
    guess = symmetric_guess(w1, r2, p0, n2, thickness)

    def beta(S_B: float) -> Optional[float]:
        tp, _, tq, _ = _chain(w1, w2, r1, r2, p0, n2, S_A, S_B, steps)
        if len(tp) < 2 or len(tq) < 2:
            return None
        return _beta([q.p for q in tq[::-1]] + [p0.p] + [q.p for q in tp], len(tq), p0)

    b0 = beta(guess)
    if b0 is None:
        raise PathAdjustError("adjust_path_lengths: the chain at the symmetric guess has fewer than two points "
                              "each side: a thicker or thinner lens, or fewer steps")
    h = 0.01 * n2 * thickness
    lo = hi = None
    if abs(b0) < BETA_ZERO:
        lo = hi = guess
    else:
        for k in range(1, search + 1):
            for s in (guess + k * h, guess - k * h):
                b = beta(s)
                if b is not None and b * b0 <= 0:
                    lo, hi = (guess, s) if s > guess else (s, guess)
                    break
            if lo is not None:
                break
    if lo is None:
        raise PathAdjustError(f"adjust_path_lengths: beta keeps its sign ({math.degrees(b0):.4g} degrees at the "
                              f"guess) within +-{search * h:.4g} of S_B = {guess:.6g}")
    blo = beta(lo)
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        bm = beta(mid)
        if bm is None:
            raise PathAdjustError(f"adjust_path_lengths: the chain fails at S_B = {mid:.12g}")
        if (bm < 0) == (blo < 0):
            lo, blo = mid, bm
        else:
            hi = mid
    S_B = 0.5 * (lo + hi)
    tp, bp, tq, bq = _chain(w1, w2, r1, r2, p0, n2, S_A, S_B, steps)
    top = tuple(tq[::-1] + [p0] + tp)
    bottom = tuple(bq[::-1] + bp)
    return AdjustedChain(S_A=S_A, S_B=S_B, beta_deg=math.degrees(beta(S_B)), beta_unadjusted_deg=math.degrees(b0),
                         top=top, bottom=bottom, mismatch_deg={"top": _mismatch(list(top)), "bottom": _mismatch(list(bottom))})


def chain_at(w1: Front, w2: Front, r1: Front, r2: Front, p0: SMSPoint, n2: float, S_A: float, S_B: float,
             steps: int = 8) -> AdjustedChain:
    """The chain at given path lengths, unadjusted: its beta and its mismatch (Fig. 9.72-9.73)."""
    tp, bp, tq, bq = _chain(w1, w2, r1, r2, p0, n2, S_A, S_B, steps)
    top = tuple(tq[::-1] + [p0] + tp)
    bottom = tuple(bq[::-1] + bp)
    b = math.degrees(_beta([q.p for q in top], len(tq), p0))
    return AdjustedChain(S_A=S_A, S_B=S_B, beta_deg=b, beta_unadjusted_deg=b, top=top, bottom=bottom,
                         mismatch_deg={"top": _mismatch(list(top)), "bottom": _mismatch(list(bottom))})


__all__ = ["BETA_ZERO", "AdjustedChain", "Front", "PathAdjustError", "adjust_path_lengths", "chain_at", "symmetric_guess"]
