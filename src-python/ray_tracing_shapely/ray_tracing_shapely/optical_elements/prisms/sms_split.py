"""
Python-specific module: sms split -- an RR lens cut in two across an air gap, the gap's two faces re-solved by SMS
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
PYTHON-SPECIFIC MODULE: sms split
===============================================================================
A thick lens cools slowly: its cycle time grows with the square of its
thickest wall. Cut in two parts with an air gap between them, each part is
thinner; but the cut adds two faces, and a flat cut would add their
aberration. Here the two new faces are designed, not cut: the outer faces
(top T, bottom B) are kept, and the gap's faces N1 (the upper part's
bottom) and N2 (the lower part's top) are an RR lens of air between two
glass media, solved by the SMS path length adjustment (`sms_adjust`).

Its fronts are the outer faces' eikonals: the input wavefronts w1, w2
refracted at T into the glass (`sms_chain.RefractedEikonal`), and the
output fronts R1, R2 traced back through B. The two-part assembly then
couples w1, w2 to R2, R1 as the one-piece lens did, each ray's optical
path S_A or S_B to the chain solver's tolerance (`SplitLens.residuals`).

The faces cover what the chain reaches from the seed inside the lens: a
gap front is not evaluated outside the one-piece lens's outline, so a chain
step that would leave the glass has no solution and the chain ends there.
The parts' rims join the outer faces' ends to the new faces' ends.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple

from .nonimaging_geometry import Point
from .sms_adjust import AdjustedChain, Front, PathAdjustError, _chain, adjust_path_lengths
from .sms_chain import RefractedEikonal, SMSPoint, curve_through


class SplitError(ValueError):
    """A split that cannot be made, with the reason."""


def _nrm(v: Point) -> Point:
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def _sin(d: Point, n: Point) -> float:
    """The sine of the angle between the direction d and the normal n (signed: d x n)."""
    return d[0] * n[1] - d[1] * n[0]


@dataclass(frozen=True)
class Link:
    """One ray of the gap's chain: from the input front w to the N1 point, across the gap to the N2 point,
    on to the output front r, with the optical path it must have (S) and has (path)."""
    front: str
    top: Point
    bottom: Point
    S: float
    path: float
    snell: float

    @property
    def error(self) -> float:
        return self.path - self.S


@dataclass(frozen=True)
class SplitLens:
    """A lens cut in two across an air gap, the gap's faces re-solved.

    Attributes:
        upper, lower: The two parts, each top and bottom with their SMS normals (`AdjustedChain`: ``outline``
            and ``glass`` build them).
        gap: The gap's RR chain (its ``top`` is N1, its ``bottom`` N2; S_A, S_B its optical paths across).
        links: Each chain ray, with its optical path and its refraction residuals.
        n: The glass's index; gap_index the gap's (air).
    """
    upper: AdjustedChain
    lower: AdjustedChain
    gap: AdjustedChain
    links: Tuple[Link, ...]
    n: float
    gap_index: float

    @property
    def residuals(self) -> Dict[str, float]:
        """The largest optical path error of a ray through the new faces (to its S_A or S_B), and the largest
        refraction residual at a new face (|n_in sin(in) - n_out sin(out)|)."""
        return {"path": max(abs(k.error) for k in self.links), "snell": max(k.snell for k in self.links)}

    def glasses(self, scene: Any, names: Tuple[str, str] = ("upper", "lower"), partial_reflect: bool = True):
        """The two parts as ``CurvedGlass`` in ``scene`` (not added to it)."""
        return (self.upper.glass(scene, self.n, names[0], partial_reflect),
                self.lower.glass(scene, self.n, names[1], partial_reflect))

    def as_dict(self) -> Dict[str, Any]:
        return {"S_A": self.gap.S_A, "S_B": self.gap.S_B, "beta_deg": self.gap.beta_deg,
                "N1": [list(q.p) for q in self.gap.top], "N2": [list(q.p) for q in self.gap.bottom],
                "residuals": self.residuals, "mismatch_deg": dict(self.gap.mismatch_deg), "n": self.n,
                "gap_index": self.gap_index}


def _surface(points: Sequence[SMSPoint]):
    return curve_through([q.p for q in points], [q.n for q in points])


def _eikonal(curve, front: Front, n_glass: float, inside: Point) -> RefractedEikonal:
    """The front's eikonal after the curve, into the glass on ``inside``'s side of the curve's chord."""
    a, b = curve.point(curve.p_start), curve.point(curve.p_end)
    left = (b[0] - a[0]) * (inside[1] - a[1]) - (b[1] - a[1]) * (inside[0] - a[0]) > 0.0
    source = ("point", front.at) if front.kind == "point" else ("plane", front.d)
    if front.kind not in ("point", "plane"):
        raise SplitError(f"split_lens: the outer fronts are points or planes, got {front.kind!r}")
    return RefractedEikonal(curve, source, front.n, n_glass, side=1.0 if left else -1.0)


def _inside(eikonal, glass):
    """The eikonal, refused (ValueError, which ends a chain step) at a point outside the glass."""
    from shapely.geometry import Point as _P  # noqa: PLC0415

    def call(P: Point, hint=None):
        if not glass.contains(_P(P[0], P[1])):
            raise ValueError("split_lens: outside the lens")
        return eikonal(P, hint)
    return call


def split_lens(lens: AdjustedChain, fronts: Sequence[Front], n: float, *, seed: Point, gap: float,
               gap_index: float = 1.0, steps: int = 12, tol: float = 1e-10) -> SplitLens:
    """Cut ``lens`` across an air gap at ``seed``, and solve the gap's two faces.

    Args:
        lens: The one-piece RR lens (``adjust_path_lengths``'s result): its top and bottom are kept.
        fronts: (w1, w2, r1, r2), as the lens was designed with: points or flat wavefronts outside the glass.
        n: The glass's index.
        seed: A point of N1, inside the lens; N1's normal there is the lens's axis (from the middle of the
            bottom's ends to the middle of the top's).
        gap: How far w2's ray at the seed runs in the gap: sets the gap's S_A.
        gap_index: The gap's index (1, air).
        steps: Chain steps each way from the seed.
        tol: The adjustment's tolerance on S_B.

    Raises:
        SplitError: The seed is outside the lens, the gap is not positive, or the gap's chain has no
            adjustment in reach.
    """
    if gap <= 0:
        raise SplitError(f"split_lens: the gap must be positive, got {gap}")
    w1, w2, r1, r2 = fronts
    from shapely.geometry import Point as _P, Polygon  # noqa: PLC0415
    from shapely.prepared import prep  # noqa: PLC0415
    from ...core.glass_spans import outline_coords  # noqa: PLC0415
    top, bottom = list(lens.top), list(lens.bottom)
    T, B = _surface(top), _surface(bottom)
    ct = ((top[0].p[0] + top[-1].p[0]) / 2, (top[0].p[1] + top[-1].p[1]) / 2)      # the middles of the faces' ends
    cb = ((bottom[0].p[0] + bottom[-1].p[0]) / 2, (bottom[0].p[1] + bottom[-1].p[1]) / 2)
    axis = _nrm((ct[0] - cb[0], ct[1] - cb[1]))                                   # bottom to top
    outline = Polygon(outline_coords(lens.outline(), max_sag=1e-4)).buffer(0)
    if not outline.contains(_P(seed[0], seed[1])):
        raise SplitError(f"split_lens: the seed {tuple(seed)} is not inside the lens")
    glass = prep(outline)
    W1, W2 = (Front.eikonal(_inside(_eikonal(T, w, n, cb), glass), n) for w in (w1, w2))
    O1, O2 = (Front.eikonal(_inside(_eikonal(B, r, n, ct), glass), n) for r in (r1, r2))
    p0 = SMSPoint((float(seed[0]), float(seed[1])), axis)
    try:
        g = adjust_path_lengths(W1, W2, O1, O2, p0, gap_index, gap, steps=steps, tol=tol)
    except PathAdjustError as e:
        raise SplitError(f"split_lens: {e}") from None
    links = _links(W1, W2, O1, O2, p0, g, gap_index, steps)
    upper = AdjustedChain(lens.S_A, lens.S_B, 0.0, 0.0, tuple(top), g.top)
    lower = AdjustedChain(lens.S_A, lens.S_B, 0.0, 0.0, g.bottom, tuple(bottom))
    return SplitLens(upper, lower, g, tuple(links), float(n), float(gap_index))


def _link(name: str, w: Front, r: Front, a: SMSPoint, b: SMSPoint, S: float, m: float) -> Link:
    """The ray from w through a (N1) and b (N2) to r: its optical path, and Snell's law at a and b."""
    across = _nrm((b.p[0] - a.p[0], b.p[1] - a.p[1]))
    d_in = w.target.eikonal(a.p)[1]                                   # arriving at a in the glass
    d_out = r.target.direction(b.p)                                   # leaving b in the glass, toward r
    snell = max(abs(w.n * _sin(d_in, a.n) - m * _sin(across, a.n)),
                abs(m * _sin(across, b.n) - r.n * _sin(d_out, b.n)))
    path = w.path_from(a.p) + m * math.dist(a.p, b.p) + r.path_to(b.p)
    return Link(name, a.p, b.p, S, path, snell)


def _links(W1: Front, W2: Front, O1: Front, O2: Front, p0: SMSPoint, g: AdjustedChain, m: float,
           steps: int) -> List[Link]:
    """Every ray of the chain at its adjusted paths: P side w2 -> R1 (S_A) down, w1 -> R2 (S_B) up; Q side
    the other way round (as ``sms_adjust._chain`` builds it)."""
    tp, bp, tq, bq = _chain(W1, W2, O1, O2, p0, m, g.S_A, g.S_B, steps)
    out = []
    for tops, bots, (down, wd, rd, Sd), (up, wu, ru, Su) in (
            (tp, bp, ("w2-R1", W2, O1, g.S_A), ("w1-R2", W1, O2, g.S_B)),
            (tq, bq, ("w1-R2", W1, O2, g.S_B), ("w2-R1", W2, O1, g.S_A))):
        prev = p0
        for i, b in enumerate(bots):
            out.append(_link(down, wd, rd, prev, b, Sd, m))
            if i < len(tops):
                out.append(_link(up, wu, ru, tops[i], b, Su, m))
                prev = tops[i]
    return out


__all__ = ["Link", "SplitError", "SplitLens", "split_lens"]
