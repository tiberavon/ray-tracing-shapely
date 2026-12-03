"""
Python-specific module: xtheta -- the (x, theta) diagram of a prescribed intensity, and the output wavefronts it gives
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
PYTHON-SPECIFIC MODULE: xtheta
===============================================================================
Chaves, Introduction to Nonimaging Optics, 2nd ed., section 10.2:
wavefronts for a prescribed intensity.

An optic's exit aperture, from x_L to x_R on a line, emits at each position x
the light between two edge-ray angles to its normal, c1(x) and c2(x). In the
**(x, theta) diagram** that light fills the region between the two curves:

- its width at a height theta is the **lit area** a(theta), the part of the
  aperture seen lit from direction theta;
- its height at x is the cone leaving x;
- its area, integral of (sin c2 - sin c1) dx, is the étendue (eq. 10.1).

A uniform Lambertian emitter gives the optic's light one radiance L, so the
intensity in direction theta is I = L a cos(theta) (eq. 10.2). Prescribing
I(theta) is prescribing the étendue per unit angle v = a cos(theta) (eq.
10.3-10.4).

**From I(theta) to the region** (`XThetaDesign.from_intensity`). The shape
v_A(theta) is scaled to carry the emitter's étendue U (eq. 10.6-10.8), and
a(theta) = v / cos(theta) (eq. 10.9). Where along the aperture the lit area
sits is free: a **mid-curve** m(theta), the centre of the lit area, gives the
region's left and right ends, m -/+ a/2 (Fig. 10.10). Two choices:

- `centre_min_aperture`: lit from the left edge for theta > 0 and from the
  right edge for theta < 0 (Fig. 10.13). The aperture is then fully lit at
  theta = 0 and is the smallest possible, max a (Fig. 10.16a).
- `centre_from_edge`: lit from the edge -x_O down to an angle theta_J, then
  the mid-curve straight to (0, 0), and mirrored below (Fig. 10.9-10.10). A
  larger aperture, x_O given (Fig. 10.16b).

A symmetric target, I(theta) = I(-theta), gives mirror-image curves; the
region is built from both halves all the same.

**From the region to the wavefronts** (`wavefronts`). Each boundary curve is a
bundle of edge rays leaving the aperture line, normal to an output wavefront
(Fig. 10.5). The book builds the wavefront by marching from ray to ray
(Fig. 10.6). Here it is exact: along a curve the optical path across the
aperture grows as dS = n sin(theta) dx, so a wavefront point is
W = X + (C - S) d / n, with d the ray's direction and C the wavefront's
constant. Where a curve runs vertical in the diagram (one aperture point,
many angles), dx = 0 and W runs on a circle about that point: the CPC's w2
from W3 to W5, about the aperture's edge O2 (Fig. 10.15).

**The CPC** is the region of a constant a(theta): the rectangle
[x_L, x_R] x [-theta_R, theta_R], whose upper boundary gives a w2 that is flat,
then a circle about the right edge.

**The mirror optic for a region** (`design_reflector`, Chaves Fig. 10.14a,
10.15: the CPC-type optic). A Lambertian emitter E1E2 below the aperture, two
mirror arms between them. The left arm reflects the rays of the right emitter
edge E2 into the edge rays of c2, the right arm those of E1 into c1, each at a
constant optical path from its focus to its wavefront, anchored at the
aperture edge its curve starts or ends on (O1 for c2, O2 for c1). For an edge
ray of the curve leaving the aperture at X along d, the mirror point is
P = X - t d with |E P| + t = K, K the optical path from E to the anchor plus
the eikonal across the aperture from the anchor to X; so
t = (K^2 - |q|^2) / (2 (K - q.d)), q = X - E. The vertical stretches of the
curves are rays through the aperture's edges: they make no mirror (Fig.
10.15, from W3 to W5). The emitter is U / 2n wide (a Lambertian strip carries
2 n w), centred under the aperture, and its height is found so that each arm
ends on the near emitter edge. A constant lit area gives the CPC.

Angles are in degrees in the arguments, measured from the aperture's normal,
positive toward +x. Positions are along the aperture.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

Point = Tuple[float, float]


class XThetaError(ValueError):
    """A prescribed intensity or a placement that gives no region, with the reason."""


def _trapz(xs: Sequence[float], ys: Sequence[float]) -> float:
    return sum(0.5 * (ys[k] + ys[k + 1]) * (xs[k + 1] - xs[k]) for k in range(len(xs) - 1))


@dataclass(frozen=True)
class XThetaDesign:
    """A prescribed intensity's (x, theta) region: per angle (degrees, ascending), the lit area and
    where it sits along the aperture.

    Attributes:
        theta_deg: The angles, from -theta_R to theta_R.
        lit: The lit area a(theta) at each.
        left, right: The region's ends at each angle, along the aperture: right - left = lit.
        n: The index the optic emits into.
        etendue: The étendue the region carries, integral of v d(theta).
    """
    theta_deg: Tuple[float, ...]
    lit: Tuple[float, ...]
    left: Tuple[float, ...]
    right: Tuple[float, ...]
    n: float
    etendue: float

    # --- making one ----------------------------------------------------------------------------

    @staticmethod
    def lit_area(v_shape: Callable[[float], float], theta_max_deg: float, etendue: float, n: float = 1.0,
                 samples: int = 401) -> Tuple[List[float], List[float]]:
        """The angles and the lit area a(theta) = v(theta) / (n cos theta), v the shape scaled to carry
        ``etendue`` (Chaves eq. 10.6-10.9; n = 1 there, and the étendue of light in a medium of index
        n is n a cos(theta) d(theta))."""
        if not 0.0 < theta_max_deg < 90.0:
            raise XThetaError(f"theta_max_deg is in (0, 90), got {theta_max_deg}")
        if not (etendue > 0 and math.isfinite(etendue)):
            raise XThetaError(f"the étendue must be positive, got {etendue}")
        if samples < 3:
            raise XThetaError("at least 3 samples")
        th = [-theta_max_deg + 2 * theta_max_deg * k / (samples - 1) for k in range(samples)]
        va = [float(v_shape(t)) for t in th]
        if any(v < 0 or not math.isfinite(v) for v in va):
            raise XThetaError("the intensity shape must be finite and not negative")
        rad = [math.radians(t) for t in th]
        ua = _trapz(rad, va)
        if ua <= 0:
            raise XThetaError("the intensity shape carries no étendue")
        scale = etendue / ua
        lit = [scale * v / (n * math.cos(r)) for v, r in zip(va, rad)]
        return th, lit

    @classmethod
    def from_intensity(cls, v_shape: Callable[[float], float], theta_max_deg: float, etendue: float,
                       centre: Optional[Callable[[Sequence[float], Sequence[float]], Callable[[float, float], float]]] = None, n: float = 1.0,
                       samples: int = 401, aperture: Optional[Tuple[float, float]] = None) -> "XThetaDesign":
        """The region for a prescribed intensity shape over (-theta_max, theta_max).

        Args:
            v_shape: The intensity shape I(theta), theta in degrees, up to a factor (eq. 10.7 scales it).
            theta_max_deg: The largest emission angle, theta_R.
            etendue: The emitter's étendue U the optic must carry (2D: the strings between the emitter
                and the aperture, Chaves eq. 10.6's U = 2([E1, O2] - [E2, O2]) for a symmetric layout).
            centre: The placement: given the angles and the lit area, it returns the mid-curve m(theta_deg,
                a), where the lit area's centre sits along the aperture (`centre_min_aperture`, the default,
                or `centre_from_edge(x_o, theta_join_deg)`).
            n: The index the optic emits into.
            samples: Angles sampled.
            aperture: (x_L, x_R) the region must fit inside; refused, naming the angle, if it does not.

        Raises:
            XThetaError: A shape or a placement that gives no region.
        """
        th, lit = cls.lit_area(v_shape, theta_max_deg, etendue, n, samples)
        centre = (centre or centre_min_aperture)(th, lit)
        left, right = [], []
        for t, a in zip(th, lit):
            m = float(centre(t, a))
            left.append(m - a / 2)
            right.append(m + a / 2)
        if aperture is not None:
            xl, xr = aperture
            for t, lo, hi in zip(th, left, right):
                if lo < xl - 1e-12 or hi > xr + 1e-12:
                    raise XThetaError(f"at theta = {t:.4g} degrees the lit area [{lo:.6g}, {hi:.6g}] does not fit "
                                      f"in the aperture [{xl:.6g}, {xr:.6g}]")
        return cls(tuple(th), tuple(lit), tuple(left), tuple(right), float(n), float(etendue))

    # --- reading it ----------------------------------------------------------------------------

    @property
    def aperture(self) -> Tuple[float, float]:
        """The part of the aperture line the region uses: (min left, max right)."""
        return min(self.left), max(self.right)

    def region_etendue(self) -> float:
        """The region's étendue, read from its shape: integral of n a(theta) cos(theta) d(theta) (the
        area in (x, sin theta), eq. 10.1). Equal to ``etendue`` by construction, to the quadrature."""
        rad = [math.radians(t) for t in self.theta_deg]
        return _trapz(rad, [self.n * a * math.cos(r) for a, r in zip(self.lit, rad)])

    def intensity(self) -> List[Tuple[float, float]]:
        """(theta_deg, a cos theta): the intensity the region gives, per unit radiance."""
        return [(t, a * math.cos(math.radians(t))) for t, a in zip(self.theta_deg, self.lit)]

    def boundaries(self) -> Tuple[List[Point], List[Point]]:
        """The region's two boundary curves in the (x, theta_deg) plane, ``(c1, c2)``, both from its top-left
        corner (the leftmost point, the highest of them) to its bottom-right corner.

        c2, the upper edge rays, runs along the top and down the right side; c1, the lower, down the left
        side and along the bottom. A vertical stretch (one aperture point, many angles) belongs to c1 on the
        left and to c2 on the right: for a CPC's rectangle, c2 is the top and the right side (Chaves Fig.
        10.15), c1 the left side and the bottom.
        """
        outline = list(zip(self.left, self.theta_deg))[::-1] + list(zip(self.right, self.theta_deg))
        n = len(outline)
        start = min(range(n), key=lambda k: (outline[k][0], -outline[k][1]))
        end = max(range(n), key=lambda k: (outline[k][0], -outline[k][1]))
        forward = [outline[(start + k) % n] for k in range((end - start) % n + 1)]       # down the left side
        backward = [outline[(start - k) % n] for k in range((start - end) % n + 1)]      # across the top
        return _dedupe(forward), _dedupe(backward)

    def polygon(self) -> List[Point]:
        """The region's outline in (x, theta_deg), closed, for drawing."""
        out = list(zip(self.left, self.theta_deg))[::-1] + list(zip(self.right, self.theta_deg))
        return out + out[:1]


def centre_min_aperture(theta_deg: Sequence[float], lit: Sequence[float]) -> Callable[[float, float], float]:
    """The mid-curve of the smallest aperture (Chaves Fig. 10.13, 10.16a): the aperture [0, A], A the
    largest lit area; for theta > 0 the lit area starts at the left edge, for theta < 0 it ends at the
    right edge (at theta = 0, A = a(0) when a peaks there: the aperture fully lit)."""
    A = max(lit)

    def m(t: float, a: float) -> float:
        return a / 2 if t > 0 else (A - a / 2 if t < 0 else A / 2)
    return m


def centre_from_edge(x_o: float, theta_join_deg: float) -> Callable[[Sequence[float], Sequence[float]], Callable]:
    """The mid-curve of Chaves Fig. 10.9-10.10, for the aperture [-x_o, x_o]: for theta from theta_R down to
    theta_join the lit area starts at the edge -x_o (its centre at -x_o + a/2); below theta_join the centre
    runs straight to (0, 0); mirrored for theta < 0. Returns a placement for `XThetaDesign.from_intensity`
    (it is given the angles and the lit area, and finds the centre at the join)."""
    if not (x_o > 0 and theta_join_deg > 0):
        raise XThetaError("x_o and theta_join_deg must be positive")

    def place(theta_deg: Sequence[float], lit: Sequence[float]) -> Callable[[float, float], float]:
        a_join = _interp(theta_deg, lit, theta_join_deg)
        m_join = -x_o + a_join / 2

        def m(t: float, a: float) -> float:
            s = 1.0 if t >= 0 else -1.0
            return s * (-x_o + a / 2) if abs(t) >= theta_join_deg else s * m_join * abs(t) / theta_join_deg
        return m
    return place


def _interp(xs: Sequence[float], ys: Sequence[float], x: float) -> float:
    for k in range(len(xs) - 1):
        if xs[k] <= x <= xs[k + 1]:
            f = (x - xs[k]) / (xs[k + 1] - xs[k])
            return ys[k] + f * (ys[k + 1] - ys[k])
    raise XThetaError(f"{x} is outside the sampled angles")


def wavefront_of(curve: Sequence[Point], n: float = 1.0, y0: float = 0.0, distance: float = 1.0
                 ) -> Tuple[List[Point], List[Point]]:
    """The output wavefront of a bundle of edge rays given as a curve in the (x, theta_deg) diagram, the
    rays leaving the aperture line y = y0 upward at theta from its normal.

    The optical path across the aperture grows along the curve as dS = n sin(theta) dx (exactly: where
    theta changes along a step, its sine is averaged by the trapezoid; where x does not change, nothing
    is added). The wavefront point of each ray is W = X + (C - S) d / n, C chosen so every point is at
    least ``distance`` beyond its aperture point. A vertical stretch of the curve (one x, many angles)
    gives an exact circle about that aperture point.

    Returns:
        (points, unit normals) of the wavefront, the normals along the rays.
    """
    S = [0.0]
    for k in range(1, len(curve)):
        (xp, tp), (x, t) = curve[k - 1], curve[k]
        S.append(S[-1] + n * 0.5 * (math.sin(math.radians(t)) + math.sin(math.radians(tp))) * (x - xp))
    C = max(S) + n * distance                    # every point at least `distance` beyond the aperture
    pts, nrm = [], []
    for (x, t), s_k in zip(curve, S):
        d = (math.sin(math.radians(t)), math.cos(math.radians(t)))
        r = (C - s_k) / n
        pts.append((x + r * d[0], y0 + r * d[1]))
        nrm.append(d)
    return pts, nrm


def wavefronts(design: XThetaDesign, y0: float = 0.0, distance: float = 1.0, n_points: Optional[int] = None):
    """The two output wavefronts of a region (Chaves Fig. 10.8): w1 of the lower boundary c1, w2 of the
    upper c2, as `sms_chain.SampledWavefront` targets (in the index the optic emits into), ready to be
    aimed at by an SMS step.

    Args:
        design: The region.
        y0: The aperture line's height.
        distance: How far beyond the aperture each wavefront starts (its constant).
        n_points: Resample each boundary to this many points (default: as built).
    """
    from .sms_chain import SampledWavefront  # noqa: PLC0415
    lower, upper = design.boundaries()
    out = []
    for curve in (lower, upper):
        if n_points is not None:
            curve = _resample(curve, n_points)
        pts, nrm = wavefront_of(curve, design.n, y0, distance)
        pts, nrm = _distinct(pts, nrm)
        out.append(SampledWavefront(pts, nrm, path=0.0, n=design.n))
    return tuple(out)


def _dedupe(curve: Sequence[Point]) -> List[Point]:
    out: List[Point] = []
    for p in curve:
        if not out or abs(p[0] - out[-1][0]) > 1e-12 or abs(p[1] - out[-1][1]) > 1e-12:
            out.append(p)
    return out


def _distinct(pts: List[Point], nrm: List[Point]) -> Tuple[List[Point], List[Point]]:
    """Drop wavefront points that coincide with the one before (a corner of the region: one ray)."""
    op, on = [pts[0]], [nrm[0]]
    for p, nk in zip(pts[1:], nrm[1:]):
        if math.dist(p, op[-1]) > 1e-12:
            op.append(p)
            on.append(nk)
    return op, on


def _resample(curve: Sequence[Point], k: int) -> List[Point]:
    """The curve resampled at k points evenly along its length in (x, theta in radians)."""
    seg = [math.hypot(curve[j + 1][0] - curve[j][0], math.radians(curve[j + 1][1] - curve[j][1]))
           for j in range(len(curve) - 1)]
    total = sum(seg)
    out, acc, j = [], 0.0, 0
    for i in range(k):
        s = total * i / (k - 1)
        while j < len(seg) - 1 and acc + seg[j] < s:
            acc += seg[j]
            j += 1
        f = 0.0 if seg[j] == 0 else min(1.0, (s - acc) / seg[j])
        a, b = curve[j], curve[j + 1]
        out.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])))
    return out


def _eikonal(curve: Sequence[Point], n: float) -> List[float]:
    S = [0.0]
    for k in range(1, len(curve)):
        (xp, tp), (x, t) = curve[k - 1], curve[k]
        S.append(S[-1] + n * 0.5 * (math.sin(math.radians(t)) + math.sin(math.radians(tp))) * (x - xp))
    return S


def _arm(curve: Sequence[Point], anchor: int, E: Point, y0: float, n: float, x_edges: Tuple[float, float]
         ) -> Tuple[List[Point], List[Point]]:
    """The mirror points reflecting the rays of the focus E into the edge rays of ``curve``, anchored at the
    aperture point of ``curve[anchor]`` (its first or last point), in the order of the curve: from the anchor
    to where the curve first reaches the opposite aperture edge. Beyond it the curve runs vertical on that
    edge, rays through the edge, which make no mirror."""
    S = _eikonal(curve, n)
    xa = curve[anchor][0]
    Oa = (xa, y0)
    base = n * math.dist(E, Oa)
    pts, nrm = [], []
    far = x_edges[1] if abs(xa - x_edges[0]) < abs(xa - x_edges[1]) else x_edges[0]
    step = 1 if anchor == 0 else -1
    ks = []
    k = anchor
    while 0 <= k < len(curve):                    # from the anchor to where the curve first reaches the far edge
        ks.append(k)
        if abs(curve[k][0] - far) < 1e-12:
            break
        k += step
    for k in sorted(ks):
        x, t = curve[k]
        d = (math.sin(math.radians(t)), math.cos(math.radians(t)))
        X = (x, y0)
        K = base + S[k] - S[anchor]
        q = (X[0] - E[0], X[1] - E[1])
        # n |q - t d| + n t = K, P - E = q - t d:  t = (K^2 - n^2 q.q) / (2 n (K - n q.d))
        tt = (K * K - n * n * (q[0] ** 2 + q[1] ** 2)) / (2.0 * n * (K - n * (q[0] * d[0] + q[1] * d[1])))
        P = (X[0] - tt * d[0], X[1] - tt * d[1])
        inc = (P[0] - E[0], P[1] - E[1])
        m = math.hypot(*inc)
        if m == 0.0:
            continue
        inc = (inc[0] / m, inc[1] / m)
        nn = (d[0] - inc[0], d[1] - inc[1])                    # the bisector: out minus in
        mm = math.hypot(*nn)
        pts.append(P)
        nrm.append((nn[0] / mm, nn[1] / mm))
    return pts, nrm


@dataclass(frozen=True)
class ReflectorDesign:
    """The CPC-type mirror optic of a region (Chaves Fig. 10.14a): its emitter and its two arms.

    Attributes:
        emitter: (E1, E2), left and right, a Lambertian strip emitting upward.
        aperture: (O1, O2), the aperture's ends on the line y0.
        left, right: Each arm's points and unit normals, from the aperture edge down toward the emitter.
        height: The aperture line above the emitter.
        end_offset: Where the left arm ends on the emitter's line, from E1 (round-off: it ends on the edge).
        tail_error_deg: Past the left arm's end, the largest gap between the region's c2 and E1's direct rays,
            which are the edge rays there: zero for a region the optic realises exactly (the CPC); otherwise
            the measure of how far it does not.
    """
    emitter: Tuple[Point, Point]
    aperture: Tuple[Point, Point]
    left: Tuple[Tuple[Point, ...], Tuple[Point, ...]]
    right: Tuple[Tuple[Point, ...], Tuple[Point, ...]]
    height: float
    end_offset: float = 0.0
    tail_error_deg: float = 0.0

    def mirrors(self, scene, names: Tuple[str, str] = ("left", "right")) -> List:
        """The two arms as `SplineMirror`s in ``scene`` (not added to it)."""
        from ..mirrors.spline import SplineMirror  # noqa: PLC0415
        return [SplineMirror(scene, list(p), list(nk), name=nm) for (p, nk), nm in zip((self.left, self.right), names)]


def _cut(pts: List[Point], nrm: List[Point], y_line: float, from_end: bool = False
         ) -> Tuple[List[Point], List[Point]]:
    """An arm's points down to where it meets the emitter line y_line (that point found on the chord), in the
    arm's order from its anchor; ``from_end``: the anchor is the last point."""
    if from_end:
        pts, nrm = pts[::-1], nrm[::-1]
    out_p, out_n = [], []
    for k, (p, nk) in enumerate(zip(pts, nrm)):
        if p[1] >= y_line:
            out_p.append(p)
            out_n.append(nk)
            continue
        if out_p:
            a = out_p[-1]
            f = (a[1] - y_line) / (a[1] - p[1])
            out_p.append((a[0] + f * (p[0] - a[0]), y_line))
            m = (out_n[-1][0] + f * (nk[0] - out_n[-1][0]), out_n[-1][1] + f * (nk[1] - out_n[-1][1]))
            mm = math.hypot(*m)
            out_n.append((m[0] / mm, m[1] / mm))
        break
    if from_end:
        out_p, out_n = out_p[::-1], out_n[::-1]
    return out_p, out_n


def _densify(curve: Sequence[Point], step: float) -> List[Point]:
    """The curve with points added along each stretch that moves along the aperture, at most ``step`` apart
    in x (a CPC's flat top is two corners)."""
    out: List[Point] = [curve[0]]
    for a, b in zip(curve[:-1], curve[1:]):
        k = max(1, int(math.ceil(abs(b[0] - a[0]) / step)))
        for j in range(1, k + 1):
            out.append((a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k))
    return out


def design_reflector(design: XThetaDesign, y0: float = 0.0, emitter_n: float = 1.0,
                     tol: float = 1e-12, samples: int = 400) -> ReflectorDesign:
    """The CPC-type mirror optic for a region (Chaves Fig. 10.14a, 10.15): a Lambertian emitter of width
    U / (2 n_e), centred under the aperture, and two mirror arms that reflect its edges' rays into the
    region's edge rays (module docstring). As Fig. 10.14a's, each arm ends on the emitter's near edge (the
    left, focus E2, wavefront of c2, on E1); the emitter's depth is the one that puts it there. Past the arm's
    end, c2's edge rays are E1's direct rays, and must agree with them: of the depths that end the arm on E1,
    the one with the smallest gap is kept, and the gap reported (``tail_error_deg``). Zero, the region is
    realised exactly (the CPC); otherwise only approximately (`analysis.xtheta_view` measures by how much).

    The region's boundaries must run monotonically along the aperture: a lit area that grows away from
    theta = 0 (a batwing) folds c1 or c2 back on the smallest-aperture placement, and folded edge rays give
    no single mirror.

    Raises:
        XThetaError: A boundary folds back, naming the angle; or no depth makes the arms end on the emitter.
    """
    lower, upper = design.boundaries()
    xl, xr = design.aperture
    for name, curve in (("c1", lower), ("c2", upper)):     # edge rays that fold back give no single mirror
        for (xa, ta), (xb, tb) in zip(curve[:-1], curve[1:]):
            if xb < xa - 1e-12:
                raise XThetaError(f"design_reflector: {name} folds back along the aperture at theta = {tb:.4g} "
                                  f"degrees (x {xa:.6g} -> {xb:.6g}): its edge rays give no single mirror. The lit "
                                  f"area must not grow away from theta = 0 on this placement (Chaves Fig. 10.13)")
    lower, upper = _densify(lower, (xr - xl) / samples), _densify(upper, (xr - xl) / samples)
    xc = 0.5 * (xl + xr)
    w = design.etendue / (2.0 * emitter_n)
    n = design.n

    def arms(depth: float):
        E1, E2 = (xc - w / 2, y0 - depth), (xc + w / 2, y0 - depth)
        left = _cut(*_arm(upper, 0, E2, y0, n, (xl, xr)), y0 - depth)
        right = _cut(*_arm(lower, len(lower) - 1, E1, y0, n, (xl, xr))[::1], y0 - depth, from_end=True)
        return E1, E2, left, right

    def miss(depth: float) -> float:
        """Where the left arm meets the emitter line, from E1 (inf: it does not reach the line)."""
        E1, _, left, _ = arms(depth)
        if not left[0] or left[0][-1][1] > E1[1] + 1e-12:
            return math.inf
        return left[0][-1][0] - E1[0]

    def tail_error(depth: float) -> float:
        """Past the left arm's end, the largest gap (degrees) between c2's edge rays and E1's direct rays to the
        same aperture points (the far edge's vertical stretch, rays through O2, left out)."""
        E1, E2 = (xc - w / 2, y0 - depth), (xc + w / 2, y0 - depth)
        raw = _arm(upper, 0, E2, y0, n, (xl, xr))[0]
        used = sum(1 for p in raw if p[1] >= E1[1])          # the arm's points down to the emitter line
        worst = 0.0
        for k in range(used, len(raw)):
            x, t = upper[k]
            direct = math.degrees(math.atan2(x - E1[0], y0 - E1[1]))
            worst = max(worst, abs(direct - t))
        return worst

    W = xr - xl
    grid = [W * 1e-3 * (1e6 ** (k / 400)) for k in range(401)]
    values = [miss(g) for g in grid]
    roots = []
    for (a, va), (b, vb) in zip(zip(grid[:-1], values[:-1]), zip(grid[1:], values[1:])):
        if va < 0 <= vb or va == 0.0:
            lo, hi = a, b
            for _ in range(200):
                mid = 0.5 * (lo + hi)
                if miss(mid) < 0:
                    lo = mid
                else:
                    hi = mid
                if hi - lo < tol * W:
                    break
            if math.isfinite(vb) or abs(miss(lo)) < 1e-6 * W:    # the edge of reaching counts if it ends on E1
                roots.append(lo)
    if not roots:
        raise XThetaError("design_reflector: no depth puts the left arm's end on the emitter's near edge")
    # near a root the end stays on E1 over a band of depths (the arm meets the emitter line at a grazing
    # angle): within it, the depth whose tail agrees best with E1's direct rays
    def cost(depth: float) -> float:
        m = miss(depth)
        return tail_error(depth) + (1e3 * abs(m) / W if math.isfinite(m) else math.inf)

    best = []
    for r0 in roots:
        a, b = 0.97 * r0, 1.03 * r0
        g = (math.sqrt(5.0) - 1.0) / 2.0
        c, d = b - g * (b - a), a + g * (b - a)
        fc, fd = cost(c), cost(d)
        for _ in range(60):
            if fc <= fd:
                b, d, fd = d, c, fc
                c = b - g * (b - a)
                fc = cost(c)
            else:
                a, c, fc = c, d, fd
                d = a + g * (b - a)
                fd = cost(d)
        best.append(min((cost(r0), r0), (fc, c), (fd, d)))
    lo = min(best)[1]
    depth = lo
    E1, E2, left, right = arms(depth)
    right = (right[0][::-1], right[1][::-1])                # both from the aperture edge down
    offset = left[0][-1][0] - E1[0]
    tail = tail_error(depth)
    return ReflectorDesign((E1, E2), ((xl, y0), (xr, y0)), (tuple(left[0]), tuple(left[1])),
                           (tuple(right[0]), tuple(right[1])), depth, offset, tail)


__all__ = ["ReflectorDesign", "XThetaDesign", "XThetaError", "centre_from_edge", "centre_min_aperture",
           "design_reflector", "wavefront_of", "wavefronts"]
