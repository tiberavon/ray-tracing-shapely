"""
Python-specific module: prescribed-irradiance Köhler optics -- Köhler channels on the lens of section 10.3 (Chaves section 12.4)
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
PRESCRIBED-IRRADIANCE KÖHLER -- the pattern made by the lenticulations, not the emitter
===============================================================================
Chaves, Introduction to Nonimaging Optics, 2nd ed., section 12.4, Fig.
12.37-12.44, eq. 12.7.

A smooth lens O1O2 designed for an emitter E1E2 and a prescribed irradiance on
a receiver R1R2 (section 10.3, `irradiance_lens`) lights each receiver point
with the cone between two edge rays, normal to two wavefronts w1 and w2: the
rays from E1 and from E2 through the lens. The pattern is made by the emitter.
Köhler channels on the lens's two surfaces make the same edge rays leave from
the lenticulations instead, so a smaller source, or one moved inside E1E2,
gives (approximately) the same pattern (Fig. 12.43-12.44).

**The channels' ends** (Fig. 12.38): P1P2 on the bottom c1, Q1Q2 on the top c2,
by U1 = U2 = U3, with U3 the étendue from Q1Q2 onto the wavefronts (eq. 12.7).
The string from Q to w_i is w_i's constant less S_i(Q), the optical path from
E_i to Q through the lens, so U3 = S1(Q2) + S2(Q1) - S1(Q1) - S2(Q2): Hottel's
strings through the lens (`SmoothWavefronts.u3`).

**The lenticulations** (Fig. 12.40-12.42): the bottom one l2 is the oval
imaging E, the middle of E1E2, onto the middle of the top one; the top one l3
is the oval from the middle of the bottom one onto the bisector wavefront w_B,
whose rays bisect the edge rays (``exit_oval="bisector"``), or from the bottom
one's end onto w1 (``"w1"``). In 2D any one-parameter family of straight rays
has orthogonal curves; w_B's optical path along c2 is the integral of
b . dc2, b the bisector (`_RayFamily`).

The lens is `KohlerChannelledLens`'s construction on the smooth lens's two
surfaces, the emitter below the lens: steps between lenticulations as risers,
the surfaces beyond the channels as designed.
===============================================================================
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, ClassVar, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .kohler import KohlerChannelledLens, KohlerError, _dot, _mid, _nrm, _Oval, _pt, _sub
from .nonimaging_geometry import rfnrm, rfr

if TYPE_CHECKING:
    from ...core.scene import Scene

Point = Tuple[float, float]
Segment = Tuple[Point, Point]

#: Gauss-Legendre nodes and weights on [0, 1], for w_B's path along c2
_GL_X, _GL_W = np.polynomial.legendre.leggauss(8)
_GL_X, _GL_W = 0.5 * (_GL_X + 1.0), 0.5 * _GL_W


class SmoothWavefronts:
    """
    The edge wavefronts w1 and w2 of a smooth optic past its second surface (Chaves section 12.4,
    Fig. 12.37-12.38): the rays from the emitter's ends E1 and E2, refracted into the optic (index
    n) by its first surface c1 and out of it by c2. A channel's output onto them, for
    `march_on_optic`.

    Their eikonals at a point Q of c2 are S1(Q) and S2(Q), the optical paths from E1 and E2 through
    c1 (`RefractedEikonal`; a flat c1, the lens of section 10.3's, solved along its line).

    Args:
        c1, c2: The optic's surfaces facing the emitter and away from it (`glass_curves` curves).
        emitter: (E1, E2), in air on c1's side.
        n: The optic's index.
        exit_oval: The exit lenticulation (`exit_oval`): ``"bisector"``, the oval from the middle of
            the entrance lenticulation onto the bisector wavefront w_B (Fig. 12.42); ``"w1"``, from
            its end on E1's side onto w1 (Fig. 12.40).
    """

    def __init__(self, c1: Any, c2: Any, emitter: Segment, n: float, exit_oval: str = "bisector") -> None:
        if exit_oval not in ("bisector", "w1"):
            raise KohlerError(f"exit_oval is 'bisector' or 'w1', got {exit_oval!r}")
        self.c1, self.c2, self.n, self.kind = c1, c2, float(n), exit_oval
        self.emitter = (_pt(emitter[0]), _pt(emitter[1]))
        from .sms_chain import RefractedEikonal  # noqa: PLC0415
        s = 0.5 * (c1.lo + c1.hi)
        t, X = c1.deriv(s), _pt(c1.point(s))
        # the glass on the side of c1 away from the emitter: right of its traversal if E1 is on the left
        side = -1.0 if (t[0] * (self.emitter[0][1] - X[1]) - t[1] * (self.emitter[0][0] - X[0])) > 0 else 1.0
        self._eik = [RefractedEikonal(c1, ("point", E), 1.0, self.n, side=side) for E in self.emitter]
        self.families: Dict[str, _RayFamily] = {}

    # --- the eikonals ------------------------------------------------------------------------------

    def edge(self, i: int, Q: Point) -> Tuple[float, Point]:
        """S_i(Q), the optical path from E_i (i = 0 for E1, 1 for E2) to Q, and the ray's direction
        inside the optic at Q.

        Raises:
            ValueError: No ray from E_i reaches Q through c1.
        """
        S, d, _ = self._eik[i](Q)
        return S, d

    def u3(self, Qs: Segment) -> float:
        """Eq. 12.7: the étendue from Q1Q2 (on c2, ordered along E1 -> E2) onto w1 and w2, the crossed
        optical paths S1(Q2) + S2(Q1) - S1(Q1) - S2(Q2)."""
        Qa, Qb = Qs
        return self.edge(0, Qb)[0] + self.edge(1, Qa)[0] - self.edge(0, Qa)[0] - self.edge(1, Qb)[0]

    def exit_rays(self, s: float) -> Tuple[Point, Point, Point]:
        """At c2(s): the point, and w1's and w2's rays there, out of the optic (unit directions).

        Raises:
            ValueError: An edge ray does not reach c2(s), or is reflected there.
        """
        Q = _pt(self.c2.point(s))
        m = _pt(self.c2.left_normal(s))
        out = []
        for i in (0, 1):
            d = self.edge(i, Q)[1]
            m_out = m if _dot(m, d) > 0.0 else (-m[0], -m[1])
            r = rfr((-d[0], -d[1]), m_out, self.n, 1.0)
            if r is None:
                raise ValueError(f"E{i + 1}'s ray is reflected at c2 ({Q[0]:.6g}, {Q[1]:.6g})")
            out.append(_pt(r))
        return Q, out[0], out[1]

    def family(self, kind: str) -> "_RayFamily":
        """The rays of w1, w2 or their bisectors past c2 (``"w1"``, ``"w2"``, ``"bisector"``)."""
        if kind not in self.families:
            self.families[kind] = _RayFamily(self, kind)
        return self.families[kind]

    def exit_oval(self, Ps: Segment, Q1: Point, Q2: Point) -> "_WavefrontOval":
        """The exit lenticulation from Q1 toward Q2 (Fig. 12.40-12.42), Ps the entrance one's ends
        along E1 -> E2: from its middle onto w_B, or from its end on E1's side onto w1 (that end's
        ray leaves as E1's did: the channel keeps the order of the edges)."""
        if self.kind == "bisector":
            return _WavefrontOval(_mid(*Ps), self.n, self.family("bisector"), Q1, Q2)
        return _WavefrontOval(Ps[0], self.n, self.family("w1"), Q1, Q2)


class _RayFamily:
    """Straight rays leaving c2 into the air, one from each point c2(s): w1's, w2's, or their
    bisectors'. A one-parameter family of straight rays in 2D has orthogonal curves, its wavefronts;
    their optical path at c2(s) is S(s), and at a point X it is S(s) + d(s) . (X - c2(s)), s the ray
    through X. w1 and w2 take S from their eikonals; w_B's is the integral of b . dc2 along c2, from
    its middle (a constant that cancels in an oval's path)."""

    def __init__(self, wf: SmoothWavefronts, kind: str) -> None:
        if kind not in ("w1", "w2", "bisector"):
            raise ValueError(f"a family is 'w1', 'w2' or 'bisector', got {kind!r}")
        self.wf, self.kind, self.c2 = wf, kind, wf.c2
        # w_B's path from the middle of c2 (the lens's axis: away from a rim, where an edge ray grazes c1)
        self._ref = int(round(0.5 * (wf.c2.hi - wf.c2.lo)))
        self._prefix: Dict[int, float] = {self._ref: 0.0}

    def direction(self, s: float) -> Tuple[Point, Point]:
        """c2(s) and the family's ray there."""
        Q, d1, d2 = self.wf.exit_rays(s)
        if self.kind == "w1":
            return Q, d1
        if self.kind == "w2":
            return Q, d2
        return Q, _nrm((d1[0] + d2[0], d1[1] + d2[1]))

    def _integrand(self, s: float) -> float:
        return _dot(self.direction(s)[1], _pt(self.c2.deriv(s)))

    def _gl(self, a: float, b: float) -> float:
        return (b - a) * sum(w * self._integrand(a + (b - a) * x) for x, w in zip(_GL_X, _GL_W))

    def _whole(self, k: int) -> float:
        """w_B's path from the reference parameter lo + k_ref to lo + k (the spline's knot spans, or
        unit steps), integrated outward from the reference."""
        lo = self.c2.lo
        step = 1 if k > self._ref else -1
        j = k
        while j not in self._prefix:
            j -= step
        while j != k:
            self._prefix[j + step] = self._prefix[j] + self._gl(lo + j, lo + j + step)
            j += step
        return self._prefix[k]

    def path(self, s: float) -> float:
        """The family's optical path at c2(s)."""
        if self.kind in ("w1", "w2"):
            return self.wf.edge(0 if self.kind == "w1" else 1, _pt(self.c2.point(s)))[0]
        lo = self.c2.lo
        k = int(round(s - lo))
        return self._whole(k) + self._gl(lo + k, s)

    def at(self, X: Point, hint: Optional[float] = None) -> Tuple[float, Point, float]:
        """The wavefronts' optical path at X, the ray through it, and its parameter s on c2.

        Raises:
            ValueError: No ray of the family through X within c2.
        """
        c2 = self.c2
        lo, hi = c2.lo, c2.hi

        def h(s: float) -> float:
            Q, d = self.direction(s)
            v = _sub(X, Q)
            return d[0] * v[1] - d[1] * v[0]

        # The miss changes sign across the ray through X. Bracket it from the start, widening the step;
        # then the Illinois method inside the bracket. Where c2 turns sharply (the smooth lens's top
        # has a 21 degree turn within one knot span, at the end of its first oval) the rays sweep the
        # turn within that span: a secant without a bracket steps across it.
        s0 = min(max(c2.nearest(X)[1] if hint is None else hint, lo), hi)
        f0 = h(s0)
        a = b = s0
        fa = fb = f0
        width = 0.25
        while f0 != 0.0:
            a, b = max(s0 - width, lo), min(s0 + width, hi)
            fa, fb = h(a), h(b)
            if (fa > 0.0) != (f0 > 0.0):
                b, fb = s0, f0
                break
            if (fb > 0.0) != (f0 > 0.0):
                a, fa = s0, f0
                break
            if a == lo and b == hi:
                raise ValueError(f"no ray of {self.kind} passes through ({X[0]:.6g}, {X[1]:.6g}) from c2")
            width *= 2.0
        side = 0
        s = s0
        for _ in range(200):
            if f0 == 0.0 or abs(b - a) <= 1e-14 * (hi - lo):
                break
            s = b - fb * (b - a) / (fb - fa)
            f = h(s)
            if f == 0.0:
                break
            if (f > 0.0) == (fa > 0.0):
                a, fa = s, f
                if side == -1:
                    fb *= 0.5
                side = -1
            else:
                b, fb = s, f
                if side == 1:
                    fa *= 0.5
                side = 1
        Q, d = self.direction(s)
        return self.path(s) + _dot(d, _sub(X, Q)), d, s


class _WavefrontOval(_Oval):
    """The Cartesian oval from the focus F inside the glass (index n) out onto a family's
    wavefronts: n [F, X] - S(X) constant, between the rays from F through A and B, by a parameter t
    in [0, 1] linear in the ray's angle (as `_Oval`). Along a ray from F the path grows by
    n - d . u >= n - 1 > 0 per unit, so each ray meets the oval once."""

    def __init__(self, F: Point, n: float, family: _RayFamily, A: Point, B: Point) -> None:
        self.F, self.n1, self.n2, self.family = F, n, 1.0, family
        self.A, self.B = A, B
        a, b = _nrm(_sub(A, F)), _nrm(_sub(B, F))
        self.phi_a = math.atan2(a[1], a[0])
        self.dphi = math.atan2(a[0] * b[1] - a[1] * b[0], _dot(a, b))
        S_A, _, s_A = family.at(A)
        self.S = n * math.dist(F, A) - S_A
        self._hint = (s_A, math.dist(F, A))
        self._cache: Dict[float, Tuple[Point, Point, Point]] = {}

    def _solve(self, t: float) -> Tuple[Point, Point, Point]:
        """X at t, the family's ray there, and the ray from F (unit)."""
        if t in self._cache:
            return self._cache[t]
        phi = self.phi_a + t * self.dphi
        u = (math.cos(phi), math.sin(phi))
        F, n = self.F, self.n1
        # start where the ray from F meets c2, which the oval stays near
        hits = [(tau, s) for tau, s in self.family.c2.line_hits(F, u) if tau > 0.0]
        s, tau = (hits[0][1], hits[0][0]) if hits else self._hint
        for _ in range(60):
            X = (F[0] + tau * u[0], F[1] + tau * u[1])
            S, d, s = self.family.at(X, s)
            g = n * tau - S - self.S
            step = g / (n - _dot(d, u))
            tau -= step
            if abs(step) < 1e-14 * tau:
                break
        else:
            raise KohlerError("an exit lenticulation's oval did not converge")
        X = (F[0] + tau * u[0], F[1] + tau * u[1])
        S, d, s = self.family.at(X, s)
        self._hint = (s, tau)
        self._cache[t] = (X, d, u)
        return X, d, u

    def point(self, t: float) -> Point:
        if t == 0.0:
            return self.A
        return self._solve(t)[0]

    def cut(self, at_end: bool, half: float) -> float:
        """As `_Oval.cut`, by the Illinois method (regula falsi) on the chord's length, which grows
        monotonically from the end: each point here costs an oval solve."""
        J = self.point(1.0) if at_end else self.A

        def gap(t: float) -> float:
            return math.dist(self.point(t), J) - half

        a, b = (0.0, 1.0) if at_end else (1.0, 0.0)    # gap(a) > 0 (far), gap(b) < 0 (at J)
        fa, fb = gap(a), -half
        side = 0
        for _ in range(100):
            c = b - fb * (b - a) / (fb - fa)
            fc = gap(c)
            if abs(fc) <= 1e-15 * max(1.0, half) or abs(b - a) <= 1e-15:
                return c
            if (fc > 0.0) == (fa > 0.0):
                a, fa = c, fc
                if side == -1:
                    fb *= 0.5
                side = -1
            else:
                b, fb = c, fc
                if side == 1:
                    fa *= 0.5
                side = 1
        return c

    def normal(self, t: float) -> Point:
        X, d, u = self._solve(t)
        return _nrm(rfnrm(u, d, self.n1, 1.0))


def _shape(irradiance: Optional[Sequence[Sequence[float]]], x0: float) -> Any:
    """The prescribed irradiance as a function of x in the lens's own frame (axis at 0): linear between
    the samples [[x, u], ...] (the scene's x), held at the ends; uniform when None."""
    if irradiance is None:
        return lambda x: 1.0
    pts = sorted((float(p[0]) - x0, float(p[1])) for p in irradiance)
    if len(pts) < 2 or any(b[0] <= a[0] for a, b in zip(pts, pts[1:])) or any(v < 0.0 for _, v in pts):
        raise KohlerError("irradiance is 2 or more samples [[x, u], ...] at distinct x, u not negative, or None")
    xs, us = [p[0] for p in pts], [p[1] for p in pts]
    return lambda x: float(np.interp(x, xs, us))


class KohlerIrradianceLens(KohlerChannelledLens):
    """
    A lens for a prescribed irradiance with Köhler channels (Chaves section 12.4, Fig. 12.37-12.44):
    the smooth lens of section 10.3 (`design_irradiance_lens`: a flat bottom O1O2 over the emitter,
    a top built point by point), its two surfaces divided into channels from the axis outward by
    U1 = U2 = U3, U3 onto the smooth lens's edge wavefronts (eq. 12.7, `SmoothWavefronts`), each
    channel's stretch replaced by its lenticulations, the rest of each surface beyond the channels
    as designed, the other half the mirror image.

    The smooth lens's pattern is made by the emitter: its edge rays come from E1 and E2. The Köhler
    lens's edge rays come from the lenticulations, so its pattern holds (approximately) for a source
    smaller than E1E2, or moved inside it (Fig. 12.43-12.44), with the channels' artefacts.

    The steps between lenticulations are risers with filleted corners, as `KohlerChannelledLens`'s
    (whose joins, ``transitions`` and queries this lens shares: ``"top"`` there is the surface facing
    the emitter, here the bottom). The smooth lens's rims have no thickness: the outline is the two
    surfaces, the one away from the emitter split at the axis (`KW-CORE-05`).

    Args:
        scene: The scene.
        e1, e2: The emitter's ends, E1 left of E2, at one height below the lens: the integration area.
        r1, r2: The receiver's ends, R1 left of R2, at one height above it.
        o1: The smooth lens's left edge O1 (its flat bottom runs to O1's mirror image).
        blend_width: w, the tool radius the steps' corners and the junctions are blended over.
        irradiance: The prescribed irradiance on the receiver, samples [[x, u], ...] (the scene's x;
            only the shape counts, linear between samples); the left half is designed and mirrored.
            None for a uniform irradiance.
        n: The lens's index.
        steps: How finely `design_irradiance_lens` walks the emitter.
        exit_oval: ``"bisector"`` (Fig. 12.42) or ``"w1"`` (Fig. 12.40) (`SmoothWavefronts`).
        min_share, max_channels: The march's stop (`march_on_optic`). Toward the rim each channel
            takes about half the étendue of the one before and its lenticulations narrow: 0.05 keeps
            them wider than a few blend widths (at 0.01 the outer blends fold).
        oval_points: Points on each lenticulation, and on each surface's stretch beyond the channels.
        name: The element's name.
        partial_reflect: Fresnel reflection at the surfaces.

    Attributes:
        smooth: The smooth lens's design (`IrradianceLens`, in its own frame: axis at x = 0).
        wavefronts: Its edge wavefronts (`SmoothWavefronts`, in the scene's frame).
        Others as `KohlerChannelledLens`'s.

    Raises:
        KohlerError: A layout that is not symmetric, or one `design_irradiance_lens` refuses, a first
            channel that cannot be built, a blend too wide.

    Reference:
        Chaves, J., Introduction to Nonimaging Optics, 2nd ed., CRC Press, Ch. 12 "Köhler Optics and
        Color-Mixing", section 12.4, eq. 12.7, Fig. 12.37-12.44; section 10.3 for the smooth lens.
    """

    type = 'KohlerIrradianceLens'
    #: The constructor's arguments that are positions: what moving the whole element shifts.
    placement_points: ClassVar[Tuple[str, ...]] = ('e1', 'e2', 'r1', 'r2', 'o1')

    def __init__(self, scene: 'Scene', e1: Point, e2: Point, r1: Point, r2: Point, o1: Point, blend_width: float,
                 *, irradiance: Optional[List[List[float]]] = None, n: float = 1.5, steps: int = 400,
                 exit_oval: str = "bisector", min_share: float = 0.05, max_channels: int = 50,
                 oval_points: int = 24, name: Optional[str] = None, partial_reflect: bool = True) -> None:
        from ...core.glass_curves import SplineCurve, curve_from_descriptor  # noqa: PLC0415
        from .irradiance_lens import IrradianceLensError, design_irradiance_lens  # noqa: PLC0415
        e1, e2, r1, r2, o1 = (_pt(p) for p in (e1, e2, r1, r2, o1))
        if not e1[1] < r1[1]:
            raise KohlerError("KohlerIrradianceLens: the emitter E1E2 below the lens, the receiver R1R2 above it")
        x0 = 0.5 * (e1[0] + e2[0])
        loc = lambda p: (p[0] - x0, p[1])            # noqa: E731 -- the scene's frame to the lens's
        try:
            self.smooth = design_irradiance_lens(_shape(irradiance, x0), (loc(e1), loc(e2)), (loc(r1), loc(r2)),
                                                 loc(o1), n=n, steps=steps)
        except IrradianceLensError as exc:
            raise KohlerError(f"the smooth lens cannot be designed: {exc}") from exc
        o2 = (2.0 * x0 - o1[0], o1[1])
        c1 = SplineCurve([o1, o2], [(1.0, 0.0), (1.0, 0.0)], 0.0, 1.0)
        entry = next(v for v in self.smooth.path if "curve" in v)
        desc = dict(entry["curve"], points=[[p[0] + x0, p[1]] for p in entry["curve"]["points"]])
        c2 = curve_from_descriptor(desc, o1, o2)
        self.wavefronts = SmoothWavefronts(c1, c2, (e1, e2), n, exit_oval)
        self.exit_oval = exit_oval
        self._build(scene, c1, c2, e1, e2, r1, r2, blend_width, ("bottom", "top"), "etendue", float(n),
                    self.wavefronts, min_share, max_channels, oval_points, name, partial_reflect)

    def smooth_glass(self, scene: 'Scene', name: str = "smooth", partial_reflect: bool = True) -> Any:
        """The smooth lens it was built on, as a ``CurvedGlass`` in ``scene``'s frame (not added to it):
        the lens to compare it with."""
        g = self.smooth.glass(scene, name=name, partial_reflect=partial_reflect)
        x0 = self.axis_x
        g.path = [dict(v, x=v["x"] + x0) if "curve" not in v else
                  dict(v, x=v["x"] + x0, curve=dict(v["curve"], points=[[p[0] + x0, p[1]] for p in
                                                                        v["curve"]["points"]]))
                  for v in g.path]
        return g

    def report(self) -> Dict[str, Any]:
        """As `KohlerChannelledLens.report`, with the smooth lens's étendue and the exit oval's kind."""
        return super().report() | {"exit_oval": self.exit_oval, "smooth_etendue": self.smooth.etendue,
                                   "share_of_smooth": self.etendue / self.smooth.etendue}


__all__ = ["KohlerIrradianceLens", "SmoothWavefronts"]
