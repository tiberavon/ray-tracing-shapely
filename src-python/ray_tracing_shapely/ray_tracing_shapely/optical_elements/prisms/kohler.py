"""
Python-specific module: Köhler channels and the multichannel Köhler integrator lens (Chaves section 12.2)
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
KÖHLER CHANNELS -- an output that does not depend on where the source sits
===============================================================================
Chaves, Introduction to Nonimaging Optics, 2nd ed., section 12.2, Fig.
12.18, eq. 12.1-12.6, Example 12.1.

A Köhler channel is two lenticulations of one lens: P1P2 on the surface that
faces the emitter E1E2 (the integration area), Q1Q2 on the surface that faces
the receiver R1R2. P1P2 images the emitter's midpoint E onto Q, the middle of
Q1Q2; Q1Q2 images P, the middle of P1P2, onto the receiver's midpoint R. A
point of the emitter, wherever it is in E1E2, lights part of Q1Q2, and every
lit point of Q1Q2 sees the whole of P1P2 lit: it spreads over the whole
receiver.

**The channel.** Given P1 and Q1, the other ends P2 and Q2 are four
unknowns, and there are four equations (`kohler_channel`):

- the optical path from E to Q is the same through P1 and through P2
  (eq. 12.1), and from P to R through Q1 and through Q2 (eq. 12.2);
- the étendue is conserved through the channel, U1 = U2 = U3 (eq. 12.6):
  U1 from E1E2 to P1P2, U2 = n times the strings from P1P2 to Q1Q2 inside
  the glass, U3 from Q1Q2 to R1R2 (eq. 12.3-12.5).

They are solved by Newton's method with a central-difference Jacobian. The
system has spurious roots (`C-KOH-01`): the trivial channel (P2 = P1 or
Q2 = Q1, U = 0) and folded ones (U < 0). A root is kept only when its
étendue is positive and P2 and Q2 lie past P1 and Q1 in the march's
direction; otherwise the next start is tried, and the refusal names what
each start found.

**The integrator** (`march_channels`, Fig. 12.18): each channel's P2 and Q2
are the next channel's P1 and Q1. The channels' étendue falls as they go
(about half per channel in Example 12.1), and the march ends by itself:
it stops below a share of the first channel's étendue, past a
rim, or where no valid root is left, and says which.

**The lenticulations** are Cartesian ovals (eq. 12.17-12.20): E onto Q
through P1, and P onto R through Q1, with `ccoptpt`. Each passes through the
channel's other end to the solver's tolerance.

**The lens** (`KohlerLens`): the channels marched from a point on the axis
and mirrored. Where two lenticulations meet, their normals differ (by 10 to
40 degrees in Example 12.1). A ray meeting an outline vertex is traced with
the bisector of the two normals where they differ by at most 30 degrees and
absorbed, counted, at a sharper corner (`KW-CORE-06`): neither is the lens as
moulded, which has a tool radius. So each surface is one spline edge with no
vertex between lenticulations: over a width w at each junction the two ovals
are joined by the spline's own Hermite stretch, between a cut on each oval at
w/2 from the junction, with each oval's point and normal there. w is the tool radius of a moulded part, a physical dimension. Light
crossing a blend goes between channels; each blend's étendue is reported.
w = 0 keeps the exact corners as outline vertices, for comparison only.

**Channels on an existing optic** (`march_on_optic`, `KohlerChannelledLens`,
Fig. 12.19-12.20, 12.24): the channels' ends on a lens's own two surfaces,
two unknowns per channel, so only eq. 12.6 (placed by étendue) or the flow
lines (placed by flow lines, each taken as the ray through the emitter's or
the receiver's midpoint), or an SMS lens's own chains (section 12.6, placed
by SMS chains) fix them. The ovals then miss the next junction:
each ends on the ray through it, short of it or past it, a step. The lens
joins each step by a riser along that ray, its corners filleted (circular
arcs of the tool, sampled into the spline), and keeps the surface beyond the
channels as it was. The light a step takes is reported, from the emitter
onto the step's stretch of the surface, shaded by the rest (the strings of a
chord across a step cancel). The channels send their light to the receiver,
or onto a smooth optic's edge wavefronts (section 12.4, `kohler_irradiance`).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .base_prism import BasePrism
from .nonimaging_geometry import ccoptpt, rfnrm, rfr
from .sms_chain import SMSPoint

if TYPE_CHECKING:
    from ...core.scene import Scene
    from ..symmetry import SymmetrySet

Point = Tuple[float, float]
Segment = Tuple[Point, Point]


class KohlerError(ValueError):
    """A Köhler channel or lens that cannot be built as asked, with the reason."""


# --- small vector helpers -------------------------------------------------------------------------

def _nrm(v: Point) -> Point:
    m = math.hypot(v[0], v[1])
    return (v[0] / m, v[1] / m)


def _sub(a: Point, b: Point) -> Point:
    return (a[0] - b[0], a[1] - b[1])


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _mid(a: Point, b: Point) -> Point:
    return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)


def _pt(p: Sequence[float]) -> Point:
    return (float(p[0]), float(p[1]))


def strings(source: Segment, target: Segment, n: float = 1.0) -> float:
    """Hottel's crossed strings between two segments, n ([F, P2] + [G, P1] − [F, P1] − [G, P2]): the
    étendue from FG across P1P2 (Chaves eq. 12.3-12.5), signed by the segments' order. The
    construction computes it here so that it does not import ``analysis``; ``etendue_strings`` is its
    oracle in the tests."""
    (F, G), (P1, P2) = source, target
    d = math.dist
    return n * (d(F, P2) + d(G, P1) - d(F, P1) - d(G, P2))


# --- the channel ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class KohlerChannel:
    """One Köhler channel: its four edge points, its three étendues, how well its four equations
    hold, and its two lenticulations as exact oval points with their normals.

    Attributes:
        p1, p2: The ends of the lenticulation facing the emitter (P1 given, P2 solved).
        q1, q2: The ends of the lenticulation facing the receiver.
        u1, u2, u3: The étendues of eq. 12.3-12.5, positive in either direction (`_equations`).
        residual: The largest of the four equations' residuals (eq. 12.1, 12.2, U1 − U2, U2 − U3).
            On an existing optic (`march_on_optic`): the largest of U1 − U2 and U2 − U3, the
            equations solved there; for the flow-line placement, the mismatch it leaves.
        top: The oval E → Q from P1 to P2 (``SMSPoint``s, unit normals, pointing out of the glass).
            On an existing optic it ends on the ray from E through P2, not at P2.
        bottom: The oval P → R from Q1 to Q2 (on an existing optic: to the ray from P through Q2).
        step_top: On an existing optic, where the top oval ends past P2 along the ray from E: its
            distance from E less [E, P2] (eq. 12.1's residual over the index of air). 0 otherwise.
        step_bottom: Likewise the bottom oval's end past Q2 along the ray from P.
        image_q: Where the top lenticulation images the emitter's middle, when not at Q (a periodic
            channel's, `periodic_channel`); image_p likewise where the bottom one images its object, when
            not P.
    """
    p1: Point
    p2: Point
    q1: Point
    q2: Point
    u1: float
    u2: float
    u3: float
    residual: float
    top: Tuple[SMSPoint, ...]
    bottom: Tuple[SMSPoint, ...]
    step_top: float = 0.0
    step_bottom: float = 0.0
    image_q: Optional[Point] = None
    image_p: Optional[Point] = None

    @property
    def etendue(self) -> float:
        """The channel's étendue (U1, equal to U2 and U3 to the residual)."""
        return self.u1

    def as_dict(self) -> Dict[str, Any]:
        """JSON-ready."""
        return {"p1": list(self.p1), "p2": list(self.p2), "q1": list(self.q1), "q2": list(self.q2),
                "u1": self.u1, "u2": self.u2, "u3": self.u3, "residual": self.residual,
                "step_top": self.step_top, "step_bottom": self.step_bottom,
                **({"image_q": list(self.image_q), "image_p": list(self.image_p)} if self.image_q is not None else {}),
                "top": [[list(q.p), list(q.n)] for q in self.top],
                "bottom": [[list(q.p), list(q.n)] for q in self.bottom]}


def _equations(z: np.ndarray, E1: Point, E2: Point, R1: Point, R2: Point, n: float,
               P1: Point, Q1: Point, direction: int) -> Tuple[np.ndarray, Tuple[float, float, float]]:
    """Eq. 12.1, 12.2 and 12.6 at z = (P2x, P2y, Q2x, Q2y): the four residuals, and U1, U2, U3.

    The book writes the étendues with P2 and Q2 past P1 and Q1 along E1 -> E2. A channel grown the
    other way has its ends taken in that order (P2 first), so its three étendues are positive too:
    mirrored, U1 and U3 change sign and U2 does not, and the book's order keeps them equal."""
    d = math.dist
    P2, Q2 = (float(z[0]), float(z[1])), (float(z[2]), float(z[3]))
    E, R, P, Q = _mid(E1, E2), _mid(R1, R2), _mid(P1, P2), _mid(Q1, Q2)
    Ps, Qs = ((P1, P2), (Q1, Q2)) if direction > 0 else ((P2, P1), (Q2, Q1))
    U1 = strings((E1, E2), Ps)
    U2 = strings(Ps, Qs, n)
    U3 = strings(Qs, (R1, R2))
    f = np.array([d(E, P1) + n * d(P1, Q) - d(E, P2) - n * d(P2, Q),
                  n * d(P, Q1) + d(Q1, R) - n * d(P, Q2) - d(Q2, R),
                  U1 - U2, U2 - U3])
    return f, (U1, U2, U3)


def _newton(z0: Sequence[float], args: tuple, scale: float, tol: float, max_iter: int = 60,
            equations: Any = None, h: Optional[float] = None) -> Optional[np.ndarray]:
    """Damped Newton on ``equations`` (by default the channel's four, `_equations`) from z0, with a
    central-difference step ``h`` (by default 1e-7 of the layout's size); None when it does not
    converge."""
    equations = _equations if equations is None else equations
    z = np.array(z0, dtype=float)
    h = 1e-7 * scale if h is None else h
    dim = len(z)
    f, _ = equations(z, *args)
    for _ in range(max_iter):
        norm = float(np.max(np.abs(f)))
        if not math.isfinite(norm):
            return None
        if norm < tol:
            return z
        J = np.empty((dim, dim))
        for j in range(dim):
            dz = np.zeros(dim)
            dz[j] = h
            J[:, j] = (equations(z + dz, *args)[0] - equations(z - dz, *args)[0]) / (2.0 * h)
        try:
            step = np.linalg.solve(J, f)
        except np.linalg.LinAlgError:
            return None
        lam = 1.0
        while lam > 1e-4:                           # backtrack until the residual falls
            trial = z - lam * step
            ft, _ = equations(trial, *args)
            if float(np.max(np.abs(ft))) < norm:
                z, f = trial, ft
                break
            lam *= 0.5
        else:
            return None
    return z if float(np.max(np.abs(f))) < tol else None


class _Oval:
    """The Cartesian oval from the focus F (in index n1) to G (in index n2) at the optical path
    n1 [F, X] + n2 [X, G] = S, between the rays from F through two points A and B, by a parameter t
    in [0, 1] linear in the ray's angle."""

    def __init__(self, F: Point, n1: float, G: Point, n2: float, A: Point, B: Point) -> None:
        self.F, self.n1, self.G, self.n2 = F, n1, G, n2
        self.S = n1 * math.dist(F, A) + n2 * math.dist(A, G)
        self.A, self.B = A, B
        a, b = _nrm(_sub(A, F)), _nrm(_sub(B, F))
        self.phi_a = math.atan2(a[1], a[0])
        self.dphi = math.atan2(a[0] * b[1] - a[1] * b[0], _dot(a, b))

    def point(self, t: float) -> Point:
        if t == 0.0:
            return self.A
        phi = self.phi_a + t * self.dphi
        x, y = ccoptpt(self.F, self.n1, (math.cos(phi), math.sin(phi)), self.G, self.n2, self.S)
        return (float(x), float(y))

    def normal(self, t: float) -> Point:
        X = self.point(t)
        return _nrm(rfnrm(_nrm(_sub(X, self.F)), _nrm(_sub(self.G, X)), self.n1, self.n2))

    def sample(self, t0: float, t1: float, count: int) -> List[SMSPoint]:
        out = []
        for k in range(count):
            t = t0 + (t1 - t0) * k / (count - 1)
            out.append(SMSPoint(self.point(t), self.normal(t)))
        return out

    def cut(self, at_end: bool, half: float) -> float:
        """The parameter at chord distance ``half`` from the end at t = 1 (``at_end``) or t = 0."""
        J = self.point(1.0) if at_end else self.A

        def gap(t: float) -> float:
            return math.dist(self.point(t), J) - half

        lo, hi = (0.0, 1.0) if at_end else (1.0, 0.0)    # gap(lo) > 0 (far), gap(hi) < 0 (at J)
        for _ in range(80):
            m = 0.5 * (lo + hi)
            if gap(m) > 0.0:
                lo = m
            else:
                hi = m
        return 0.5 * (lo + hi)


def _ovals(E1: Point, E2: Point, R1: Point, R2: Point, n: float,
           P1: Point, P2: Point, Q1: Point, Q2: Point, image_q: Optional[Point] = None,
           image_p: Optional[Point] = None) -> Tuple[_Oval, _Oval]:
    """The channel's two lenticulations: E onto Q through P1 (air into the glass), and P onto R
    through Q1 (the glass into air); a periodic channel's onto its own image points."""
    E, R, P, Q = _mid(E1, E2), _mid(R1, R2), _mid(P1, P2), _mid(Q1, Q2)
    Q = Q if image_q is None else image_q
    P = P if image_p is None else image_p
    return _Oval(E, 1.0, Q, n, P1, P2), _Oval(P, n, R, 1.0, Q1, Q2)


def _check_layout(E1: Point, E2: Point, R1: Point, R2: Point, n: float) -> Point:
    if not n > 1.0:
        raise KohlerError(f"the lens's index n must exceed the air's 1, got {n}")
    for name, (a, b) in (("emitter", (E1, E2)), ("receiver", (R1, R2))):
        if math.dist(a, b) == 0.0:
            raise KohlerError(f"the {name}'s two ends coincide")
    e = _nrm(_sub(E2, E1))
    if _dot(_sub(R2, R1), e) <= 0.0:
        raise KohlerError("E1 and R1 lie on the same side (R1 toward E1 along E1E2): the channel's "
                          "étendues are written for that order")
    return e


def kohler_channel(emitter: Segment, receiver: Segment, p1: Point, q1: Point, n: float = 1.5, *,
                   direction: int = 1, guess: Optional[Sequence[float]] = None, min_etendue: float = 0.0,
                   oval_points: int = 24, tol: float = 1e-12) -> KohlerChannel:
    """One Köhler channel (Chaves section 12.2, eq. 12.1-12.6): P2 and Q2 from P1 and Q1.

    Args:
        emitter: (E1, E2), the integration area. The lens is in air; light goes from the emitter
            through the lenticulation at P to the one at Q, then to the receiver.
        receiver: (R1, R2), R1 on E1's side.
        p1, q1: The channel's given ends, on the emitter's and the receiver's side of the lens.
        n: The lens's index.
        direction: +1 to grow the channel toward E2 (along E1 → E2), −1 toward E1.
        guess: A start (P2x, P2y, Q2x, Q2y); other starts are tried after it.
        min_etendue: A root whose étendue is not above this is refused (the trivial root has 0).
        oval_points: Points on each lenticulation.
        tol: The residual a root must reach, relative to the layout's size.

    Raises:
        KohlerError: No start gives a channel with positive étendue whose ends lie past P1 and Q1
            in ``direction``; the message says what each start found.
    """
    E1, E2, R1, R2 = (_pt(p) for p in (*emitter, *receiver))
    P1, Q1 = _pt(p1), _pt(q1)
    if direction not in (1, -1):
        raise KohlerError(f"direction is +1 or -1, got {direction!r}")
    e = _check_layout(E1, E2, R1, R2, n)
    scale = max(math.dist(a, b) for a in (E1, E2, R1, R2, P1, Q1) for b in (E1, E2, R1, R2, P1, Q1))
    args = (E1, E2, R1, R2, n, P1, Q1, direction)
    starts: List[Sequence[float]] = [] if guess is None else [guess]
    width = math.dist(E1, E2)
    for f in (0.5, 0.25, 1.0, 0.125, 2.0, 0.0625):
        s = direction * f * width
        starts.append((P1[0] + s * e[0], P1[1] + s * e[1], Q1[0] + s * e[0], Q1[1] + s * e[1]))
    found = []
    floor = 1e-8 * scale            # below this a width or an étendue is the trivial root's round-off
    for z0 in starts:
        z = _newton(z0, args, scale, tol * scale)
        if z is None:
            found.append("no convergence")
            continue
        f, (U1, U2, U3) = _equations(z, *args)
        P2, Q2 = (float(z[0]), float(z[1])), (float(z[2]), float(z[3]))
        if abs(U1) <= floor or math.dist(P1, P2) <= floor or math.dist(Q1, Q2) <= floor:
            found.append("the trivial channel (U = 0)")
            continue
        if U1 <= min_etendue:
            found.append(f"U = {U1:.4g}")
            continue
        if direction * _dot(_sub(P2, P1), e) <= 0.0 or direction * _dot(_sub(Q2, Q1), e) <= 0.0:
            found.append("a folded channel (P2 or Q2 behind P1 or Q1)")
            continue
        top_oval, bottom_oval = _ovals(E1, E2, R1, R2, n, P1, P2, Q1, Q2)
        top, bottom = top_oval.sample(0.0, 1.0, oval_points), bottom_oval.sample(0.0, 1.0, oval_points)
        return KohlerChannel(P1, P2, Q1, Q2, U1, U2, U3,
                             float(np.max(np.abs(f))), tuple(top), tuple(bottom))
    raise KohlerError(f"no Köhler channel from P1 = {P1}, Q1 = {Q1} toward {'E2' if direction > 0 else 'E1'}: "
                      f"the starts found " + "; ".join(found))


@dataclass(frozen=True)
class KohlerMarch:
    """The channels marched from one pair of start points (Fig. 12.18), and why the march stopped.

    Attributes:
        channels: In order from the start.
        stopped: ``"min_share"``, ``"rim"``, ``"no_root"`` or ``"max_channels"``.
        detail: The stop in words (the étendue that fell below the floor, the refusal...).
        etendue: The channels' étendue together.
    """
    channels: Tuple[KohlerChannel, ...]
    stopped: str
    detail: str
    etendue: float

    def as_dict(self) -> Dict[str, Any]:
        """JSON-ready."""
        return {"channels": [c.as_dict() for c in self.channels], "stopped": self.stopped,
                "detail": self.detail, "etendue": self.etendue}


def march_channels(emitter: Segment, receiver: Segment, p1: Point, q1: Point, n: float = 1.5, *,
                   direction: int = 1, guess: Optional[Sequence[float]] = None, min_share: float = 0.01,
                   rim: Optional[float] = None, max_channels: int = 50, oval_points: int = 24,
                   tol: float = 1e-12) -> KohlerMarch:
    """The multichannel Köhler integrator (Fig. 12.18): channel after channel, each starting where the
    last ended, the next start the last channel extrapolated.

    Args:
        emitter, receiver, p1, q1, n, direction, guess, oval_points, tol: As ``kohler_channel``.
        min_share: The march stops before a channel whose étendue is below this share of the first's
            A channel below it is not kept.
        rim: The march stops before a channel whose P2 or Q2 lies farther than this from P1's line
            across E1E2 (the start's distance along E1 → E2), if given.
        max_channels: A bound on the channels.

    Raises:
        KohlerError: The first channel cannot be built.
    """
    E1, E2 = _pt(emitter[0]), _pt(emitter[1])
    e = _nrm(_sub(E2, E1))
    P1, Q1 = _pt(p1), _pt(q1)
    origin = _dot(P1, e)
    first = kohler_channel(emitter, receiver, P1, Q1, n, direction=direction, guess=guess,
                           oval_points=oval_points, tol=tol)
    channels = [first]
    floor = min_share * first.etendue
    stopped, detail = "max_channels", f"{max_channels} channels"
    while len(channels) < max_channels:
        last = channels[-1]
        z_last = np.array([*last.p2, *last.q2])
        nxt = z_last + (z_last - np.array([*last.p1, *last.q1]))
        try:
            ch = kohler_channel(emitter, receiver, last.p2, last.q2, n, direction=direction, guess=nxt,
                                min_etendue=floor, oval_points=oval_points, tol=tol)
        except KohlerError as exc:
            stopped, detail = ("min_share", f"no channel above {min_share:.3g} of the first's étendue "
                               f"({floor:.4g}): {exc}")
            if "trivial" not in str(exc) and "U = " not in str(exc):
                stopped = "no_root"
            break
        if rim is not None and max(abs(_dot(ch.p2, e) - origin), abs(_dot(ch.q2, e) - origin)) > rim:
            stopped, detail = "rim", f"the next channel would reach past the rim at {rim:.4g}"
            break
        channels.append(ch)
    return KohlerMarch(tuple(channels), stopped, detail, sum(c.etendue for c in channels))


# --- periodic channels ----------------------------------------------------------------------------

def _closing(f: Any, lo: float = 0.0, hi: float = 1.0, tol: float = 1e-15) -> Optional[float]:
    """The root of f in [lo, hi] by bisection, or None without a change of sign."""
    fa, fb = f(lo), f(hi)
    if fa == 0.0:
        return lo
    if fa * fb > 0.0:
        return None
    while hi - lo > tol:
        m = 0.5 * (lo + hi)
        fm = f(m)
        if (fm > 0.0) == (fa > 0.0):
            lo, fa = m, fm
        else:
            hi = m
    return 0.5 * (lo + hi)


def _chief(E: Point, P: Point, Q1: Point, e: Point, n: float) -> Point:
    """Where the chief ray from E through P, refracted at the top base (normal across E1E2), meets the bottom
    base (the line through Q1 along e)."""
    across = (-e[1], e[0])
    v = _nrm(_sub(P, E))
    t = rfr((-v[0], -v[1]), across if _dot(across, v) > 0 else (-across[0], -across[1]), 1.0, n)
    if t is None:
        raise KohlerError(f"the chief ray from E through {P} does not enter the glass")
    depth = _dot(_sub(P, Q1), across)                   # the bases' distance, P's base above Q's
    k = depth / -_dot(t, across)
    return (P[0] + k * t[0], P[1] + k * t[1])


def periodic_channel(emitter: Segment, receiver: Segment, p1: Point, q1: Point, pitch: float, n: float = 1.5, *,
                     direction: int = 1, oval_points: int = 24) -> KohlerChannel:
    """A channel of a periodic Köhler array: P2 one pitch past P1 along E1E2, every junction on two flat bases
    (the lines through P1 and Q1 along E1E2), as a microlens array is made. Q2 is where the chief ray from E's
    middle through P2, refracted at the top base, meets the bottom base: with a finite emitter the bottom
    array's pitch is the top's spread by the chief rays.

    With its four ends fixed, a lenticulation closes (eq. 12.1, 12.2) for one image point: the top's oval from
    E's middle through P1 and P2 images it at the point X of Q1Q2 where the optical paths through P1 and P2 are
    equal; the bottom's, from the point Y of P1P2, through Q1 and Q2, onto R's middle. On the axis of a
    symmetric layout X and Y are the middles, Chaves's channel; off it they shift. With a finite emitter or
    receiver they shift by about the channel's distance from the axis over the conjugate's, times the pitch: a
    channel beside the axis already images outside its partner, whatever the pitch (the book's channels narrow
    outward instead); with both at infinity (`PeriodicKohlerLens.for_beam`) every channel is the same. The étendues U1, U2, U3 are
    what the pitch and the bases give: their mismatch is light a channel sends past its partner lenticulation.

    Raises:
        KohlerError: A pitch that is not positive, or a lenticulation whose image point falls outside its
            partner (no closing point on it): fewer channels, or another pitch.
    """
    E1, E2, R1, R2 = (_pt(p) for p in (*emitter, *receiver))
    P1, Q1 = _pt(p1), _pt(q1)
    if not pitch > 0:
        raise KohlerError(f"the pitch must be positive, got {pitch}")
    if direction not in (1, -1):
        raise KohlerError(f"direction is +1 or -1, got {direction!r}")
    e = _check_layout(E1, E2, R1, R2, n)
    s_ = direction * pitch
    P2 = (P1[0] + s_ * e[0], P1[1] + s_ * e[1])
    E, R = _mid(E1, E2), _mid(R1, R2)
    d = math.dist
    Q2 = _chief(E, P2, Q1, e, n)

    def on(A: Point, B: Point, t: float) -> Point:
        return (A[0] + t * (B[0] - A[0]), A[1] + t * (B[1] - A[1]))

    t = _closing(lambda t: d(E, P1) + n * d(P1, on(Q1, Q2, t)) - d(E, P2) - n * d(P2, on(Q1, Q2, t)))
    u = _closing(lambda u: n * d(on(P1, P2, u), Q1) + d(Q1, R) - n * d(on(P1, P2, u), Q2) - d(Q2, R))
    for name, v in (("top", t), ("bottom", u)):
        if v is None:
            raise KohlerError(f"the {name} lenticulation of the channel of pitch {pitch:.4g} from P1 = {P1} images "
                              f"its object outside its partner: fewer channels, or another pitch")
    X, Y = on(Q1, Q2, t), on(P1, P2, u)
    _, (U1, U2, U3) = _equations(np.array([*P2, *Q2]), E1, E2, R1, R2, n, P1, Q1, direction)
    residual = max(abs(d(E, P1) + n * d(P1, X) - d(E, P2) - n * d(P2, X)),
                   abs(n * d(Y, Q1) + d(Q1, R) - n * d(Y, Q2) - d(Q2, R)))
    top_oval, bottom_oval = _ovals(E1, E2, R1, R2, n, P1, P2, Q1, Q2, X, Y)
    return KohlerChannel(P1, P2, Q1, Q2, U1, U2, U3, float(residual), tuple(top_oval.sample(0.0, 1.0, oval_points)),
                         tuple(bottom_oval.sample(0.0, 1.0, oval_points)), image_q=X, image_p=Y)


def periodic_march(emitter: Segment, receiver: Segment, p0: Point, q0: Point, pitch: float, count: int,
                   n: float = 1.5, *, direction: int = 1, oval_points: int = 24) -> KohlerMarch:
    """``count`` channels of one pitch, each starting where the last ended (`periodic_channel`)."""
    if count < 1:
        raise KohlerError(f"at least one channel, got {count}")
    channels = [periodic_channel(emitter, receiver, p0, q0, pitch, n, direction=direction, oval_points=oval_points)]
    while len(channels) < count:
        last = channels[-1]
        channels.append(periodic_channel(emitter, receiver, last.p2, last.q2, pitch, n, direction=direction,
                                         oval_points=oval_points))
    return KohlerMarch(tuple(channels), "count", f"{count} channels of pitch {pitch:.4g}",
                       sum(c.etendue for c in channels))


def matched_separation(emitter: Segment, receiver: Segment, p0: Point, pitch: float, n: float = 1.5, *,
                       lo: Optional[float] = None, hi: Optional[float] = None, tol: float = 1e-12) -> float:
    """The distance between the arrays (P0 to Q0, across E1E2) at which the first channel of the given pitch
    has U1 = U2: the emitter's light through P1P2 fills Q1Q2 inside the glass, no more (eq. 12.3-12.4). The
    distance is the one free length of a periodic array, and it grows with the pitch.

    The distances from ``lo`` to ``hi`` (by default a hundredth of the pitch and the distance from P0 to the
    receiver) are scanned geometrically, and the first change of sign of U2 − U1 among those that give a channel
    is bisected.

    Raises:
        KohlerError: No change of sign in the scan.
    """
    E1, E2, R1, R2 = (_pt(p) for p in (*emitter, *receiver))
    P0 = _pt(p0)
    e = _check_layout(E1, E2, R1, R2, n)
    across = (-e[1], e[0])
    to_r = abs(_dot(_sub(P0, _mid(R1, R2)), across))
    a = 0.01 * pitch if lo is None else lo
    b = 0.999 * to_r if hi is None else hi

    def gap(d: float) -> Optional[float]:
        Q0 = (P0[0] - d * across[0], P0[1] - d * across[1])
        try:
            c = periodic_channel((E1, E2), (R1, R2), P0, Q0, pitch, n, oval_points=2)
        except KohlerError:
            return None
        return c.u2 - c.u1

    grid = [a * (b / a) ** (k / 64) for k in range(65)]
    found, prev = None, None
    for d in grid:                                  # the first sign change among the distances that give a channel
        g = gap(d)
        if g is None:
            prev = None
            continue
        if prev is not None and (g > 0) != (prev[1] > 0):
            found = (prev, (d, g))
            break
        prev = (d, g)
    if found is None:
        raise KohlerError(f"no distance between {a:.4g} and {b:.4g} gives the first channel of pitch {pitch:.4g} "
                          f"U1 = U2")
    (a, ga), (b, _) = found
    while b - a > tol * max(1.0, b):
        m = 0.5 * (a + b)
        gm = gap(m)
        if gm is None:
            raise KohlerError(f"no channel of pitch {pitch:.4g} at the distance {m:.6g} between found ones")
        if (gm > 0) == (ga > 0):
            a, ga = m, gm
        else:
            b = m
    return 0.5 * (a + b)


# --- the lens -------------------------------------------------------------------------------------

def _check_blend(a: SMSPoint, b: SMSPoint, surface: str, k: int) -> None:
    """A blend is the spline's Hermite stretch from a to b. It stays a smooth arc, without a loop or
    a fold, when each end's tangent is within 60 degrees of the chord."""
    chord = _nrm(_sub(b.p, a.p))
    for q in (a, b):
        if abs(_dot(q.n, chord)) > math.sin(math.radians(60.0)):
            raise KohlerError(f"the {surface} blend at junction {k} would fold: its end's tangent is more than "
                              f"60 degrees off its chord; a wider blend_width")


def _outline(top: List[SMSPoint], bottom: List[SMSPoint],
             pieces: Optional[int] = None) -> Tuple[List[Dict[str, Any]], List[Point]]:
    """The outline, counter-clockwise, from each surface's points left to right: the top from the
    right rim to the left one, the left rim, the bottom from left to right, the right rim. Each
    surface is one spline edge, or ``pieces`` spline edges of equal point counts sharing their ends
    (exact corners)."""
    from ..lenses.collimator_design import spline_descriptor  # noqa: PLC0415
    size_ = max(math.dist(top[0].p, top[-1].p), math.dist(bottom[0].p, bottom[-1].p))
    wedge = (math.dist(top[0].p, bottom[0].p) <= 1e-9 * size_ and math.dist(top[-1].p, bottom[-1].p) <= 1e-9 * size_)
    path: List[Dict[str, Any]] = []
    for surface in (list(reversed(top)), bottom):
        if pieces is not None:
            size = (len(surface) - 1) // pieces              # each piece's points less its shared end
            parts = [surface[i * size: (i + 1) * size + 1] for i in range(pieces)]
        elif wedge and surface is bottom:
            # Rims of no thickness: the surfaces meet at both ends, and the outline would be two spline
            # edges between two vertices, which the renderer does not draw (KW-CORE-05). The bottom is
            # split at its axis point, the middle of the blend between its two middle points.
            m = len(surface) // 2
            a, b = surface[m - 1], surface[m]
            h = math.dist(a.p, b.p)
            ta, tb = _travel(a, b.p), _travel(b, (2 * b.p[0] - a.p[0], 2 * b.p[1] - a.p[1]))
            mid = (0.5 * (a.p[0] + b.p[0]) + h * (ta[0] - tb[0]) / 8.0,
                   0.5 * (a.p[1] + b.p[1]) + h * (ta[1] - tb[1]) / 8.0)
            tm = _nrm((1.5 * (b.p[0] - a.p[0]) - 0.25 * h * (ta[0] + tb[0]),
                       1.5 * (b.p[1] - a.p[1]) - 0.25 * h * (ta[1] + tb[1])))
            nm = (-tm[1], tm[0]) if _dot((-tm[1], tm[0]), a.n) > 0.0 else (tm[1], -tm[0])
            axis_pt = SMSPoint(mid, nm)
            parts = [surface[:m] + [axis_pt], [axis_pt] + surface[m:]]
        else:
            parts = [surface]
        for part in parts:
            path.append({"x": part[0].p[0], "y": part[0].p[1], "arc": False,
                         "curve": spline_descriptor([q.p for q in part], [q.n for q in part])})
        if not wedge:
            path.append({"x": surface[-1].p[0], "y": surface[-1].p[1], "arc": False})
    return path, [(v["x"], v["y"]) for v in path]


def _become_glass(lens: BasePrism, scene: 'Scene', n: float, path: List[Dict[str, Any]], vertices: List[Point],
                  top: List[SMSPoint], bottom: List[SMSPoint], name: Optional[str],
                  partial_reflect: bool = True, mirror_bottom: bool = False) -> None:
    """Make ``lens`` the glass of ``path``, its surfaces labelled ``KT`` (top), ``KB`` (bottom) and
    ``RIM``; with ``partial_reflect`` False, Fresnel reflection is off (a pattern compared with a
    prediction). With ``mirror_bottom``, KB is mirror-coated: it reflects (an RX's)."""
    from ...core.scene_objs.glass.glass import Glass  # noqa: PLC0415
    from ..roles import Mechanism, Role  # noqa: PLC0415
    from .sms_chain import SurfaceLabel, label_sms_edges  # noqa: PLC0415
    Glass.__init__(lens, scene, json_obj=None)
    lens.size = 0.0
    lens._position = (0.0, 0.0)
    lens._rotation = 0.0
    lens._anchor = 'centroid'
    lens.refIndex = float(n)
    lens.partialReflect = bool(partial_reflect)
    lens.path = path
    (lens._functional_labels, lens._edge_role_tags,
     lens._edge_mechanisms) = label_sms_edges(vertices, [
        SurfaceLabel("KT", "Köhler top (lenticulations facing the emitter)", Role.ENTRANCE, Mechanism.REFRACT,
                     [q.p for q in top]),
        SurfaceLabel("KB", "Köhler mirror (lenticulations reflecting onto the receiver)", Role.WALL,
                     Mechanism.REFLECT, [q.p for q in bottom]) if mirror_bottom else
        SurfaceLabel("KB", "Köhler bottom (lenticulations facing the receiver)", Role.EXIT, Mechanism.REFRACT,
                     [q.p for q in bottom]),
    ], rim=SurfaceLabel("RIM", "Rim", None, Mechanism.REFRACT, []))
    lens._vertex_labels = {i: (str(i), f"Vertex {i}") for i in range(len(vertices))}
    lens.auto_label_cardinal()
    if name is not None:
        lens.name = name


def _mirror(p: Point) -> Point:
    return (-p[0], p[1])


def _mirror_pt(q: SMSPoint) -> SMSPoint:
    return SMSPoint(_mirror(q.p), (-q.n[0], q.n[1]))


class KohlerLens(BasePrism):
    """
    A multichannel Köhler integrator lens (Chaves section 12.2, Fig. 12.18): Köhler channels marched
    outward from a start point on the lens's axis, mirrored to the other half.

    The layout is symmetric about a vertical line: the emitter E1E2 above, the receiver R1R2 below,
    both centred on it, and the start points P0 (top) and Q0 (bottom) on it. The channels are
    marched to the right (`march_channels`) and mirrored. Each surface is one spline edge through
    every lenticulation's exact oval points, the junctions blended over ``blend_width`` (module
    docstring, `KW-CORE-06`); the rims are straight. A lens in another orientation is this one
    turned (its placement).

    Args:
        scene: The scene.
        e1, e2: The emitter's ends, E1 left of E2, at one height above the lens.
        r1, r2: The receiver's ends, R1 left of R2, at one height below it.
        p0, q0: The first channel's ends on the axis: P0 on the top, Q0 on the bottom.
        blend_width: w, the width over which two lenticulations are joined (a tool radius: a
            physical dimension, in the scene's units). 0 keeps the exact corners as outline vertices,
            where a ray is traced with the bisector normal or, at a corner sharper than 30 degrees,
            absorbed and counted (`KW-CORE-06`): for comparison only.
        n: The lens's index.
        guess: A start for the first channel (P2x, P2y, Q2x, Q2y), as ``kohler_channel``.
        min_share, rim, max_channels: The march's stop (`march_channels`).
        oval_points: Points on each lenticulation between its blends.
        name: The element's name.
        partial_reflect: Fresnel reflection at the surfaces (off to compare a pattern with a
            prediction; set here, so a scene file keeps it).

    Attributes:
        march: The right half's channels (in the lens's own frame, x measured from its axis) and why
            the march stopped.
        etendue: The lens's étendue, both halves (2 × the march's).
        emitter_etendue: The emitter's 2D étendue, 2 [E1, E2].
        junctions: Per surface (``"top"``, ``"bottom"``), the junction points from the left rim to
            the right one, in the scene's frame (as built).
        blends: Per blend, its surface, junction, cut points and étendue (light the blend sends
            between channels, from Hottel's strings).

    Raises:
        KohlerError: A layout that is not symmetric, a first channel that cannot be built, a blend
            wider than a lenticulation can take, or one that would fold.

    Reference:
        Chaves, J., Introduction to Nonimaging Optics, 2nd ed., CRC Press, Ch. 12 "Köhler Optics and
        Color-Mixing", section 12.2, eq. 12.1-12.6 and 12.17-12.20, Fig. 12.18, Example 12.1.
    """

    _edge_roles: ClassVar[List[Tuple[str, str]]] = []
    _vertex_roles: ClassVar[List[Tuple[str, str]]] = []
    _apex_vertex_index: ClassVar[Optional[int]] = None
    _supports_refinement: ClassVar[bool] = False
    type = 'KohlerLens'
    #: The constructor's arguments that are positions: what moving the whole element shifts.
    placement_points = ('e1', 'e2', 'r1', 'r2', 'p0', 'q0')

    def __init__(self, scene: 'Scene', e1: Point, e2: Point, r1: Point, r2: Point, p0: Point, q0: Point,
                 blend_width: float, n: float = 1.5, guess: Optional[Sequence[float]] = None,
                 min_share: float = 0.01, rim: Optional[float] = None, max_channels: int = 50,
                 oval_points: int = 24, name: Optional[str] = None, partial_reflect: bool = True) -> None:
        e1, e2, r1, r2, p0, q0 = (_pt(p) for p in (e1, e2, r1, r2, p0, q0))
        self.e1, self.e2, self.r1, self.r2, self.p0, self.q0 = e1, e2, r1, r2, p0, q0
        x0 = 0.5 * (e1[0] + e2[0])
        tol = 1e-9 * max(1.0, math.dist(e1, r1))
        if (abs(e1[1] - e2[1]) > tol or abs(r1[1] - r2[1]) > tol or not e1[0] < e2[0] or not r1[0] < r2[0]
                or abs(0.5 * (r1[0] + r2[0]) - x0) > tol or abs(p0[0] - x0) > tol or abs(q0[0] - x0) > tol):
            raise KohlerError("KohlerLens: E1E2 and R1R2 level, each left to right, centred on one vertical "
                              "line, with P0 and Q0 on it")
        if not e1[1] > p0[1] > q0[1] > r1[1]:
            raise KohlerError("KohlerLens: the emitter above P0, P0 above Q0, the receiver below Q0")
        if not blend_width >= 0.0:
            raise KohlerError(f"blend_width must be 0 or positive, got {blend_width}")
        self.axis_x, self.n_lens, self.blend_width = x0, float(n), float(blend_width)
        loc = lambda p: (p[0] - x0, p[1])            # noqa: E731 -- the scene's frame to the lens's
        back = lambda p: (p[0] + x0, p[1])           # noqa: E731
        E1, E2, R1, R2, P0, Q0 = (loc(p) for p in (e1, e2, r1, r2, p0, q0))
        self.march = self._march((E1, E2), (R1, R2), P0, Q0, n, guess=guess, min_share=min_share, rim=rim,
                                 max_channels=max_channels, oval_points=oval_points)
        self.etendue = 2.0 * self.march.etendue
        self.emitter_etendue = 2.0 * math.dist(E1, E2)
        top_right, bottom_right, blends = self._surfaces(E1, E2, R1, R2, oval_points)
        # left rim -> right rim; with exact corners the axis point is the halves' shared junction
        shared = 1 if self.blend_width == 0.0 else 0
        top = [_mirror_pt(q) for q in reversed(top_right[shared:])] + list(top_right)
        bottom = [_mirror_pt(q) for q in reversed(bottom_right[shared:])] + list(bottom_right)
        self.blends = [dict(b, junction=list(back(b["junction"])), cuts=[list(back(c)) for c in b["cuts"]])
                       for b in blends]
        ch = self.march.channels
        jt = [c.p1 for c in ch]
        jb = [c.q1 for c in ch]
        self.junctions = {
            "top": [back(p) for p in [_mirror(p) for p in reversed(jt[1:])] + jt],
            "bottom": [back(p) for p in [_mirror(p) for p in reversed(jb[1:])] + jb],
        }
        path, vertices = self._path(top, bottom)

        path = [dict(v, x=v["x"] + x0) if "curve" not in v else
                dict(v, x=v["x"] + x0, curve=dict(v["curve"], points=[[p[0] + x0, p[1]] for p in
                                                                      v["curve"]["points"]]))
                for v in path]
        _become_glass(self, scene, n, path, vertices, top, bottom, name, partial_reflect)

    # --- the construction -------------------------------------------------------------------------

    def _march(self, emitter: Segment, receiver: Segment, P0: Point, Q0: Point, n: float, **kw: Any) -> "KohlerMarch":
        """The right half's channels, in the lens's frame: marched by étendue (`march_channels`)."""
        return march_channels(emitter, receiver, P0, Q0, n, **kw)

    def _surfaces(self, E1: Point, E2: Point, R1: Point, R2: Point,
                  oval_points: int) -> Tuple[List[SMSPoint], List[SMSPoint], List[Dict[str, Any]]]:
        """The right half's top and bottom, from the axis outward: each lenticulation's oval sampled
        between its cuts (a blend's half-width from each junction; the rim end uncut), and the blends'
        étendue. With w = 0, the exact ovals, the junction points shared."""
        n, w = self.n_lens, self.blend_width
        ch = self.march.channels
        ovals = [_ovals(E1, E2, R1, R2, n, c.p1, c.p2, c.q1, c.q2, c.image_q, c.image_p) for c in ch]
        top: List[SMSPoint] = []
        bottom: List[SMSPoint] = []
        cuts: Dict[Tuple[str, int], Tuple[float, float]] = {}
        for k, pair in enumerate(ovals):
            for s, (surface, oval) in enumerate((("top", pair[0]), ("bottom", pair[1]))):
                if w > 0.0:
                    length = math.dist(oval.A, oval.point(1.0))
                    inner_cut = 0.5 * w                       # every channel's inner end is a junction
                    outer_cut = 0.5 * w if k + 1 < len(ch) else 0.0
                    if inner_cut + outer_cut >= length:
                        raise KohlerError(f"blend_width {w:.4g} is too wide for channel {k + 1}'s {surface} "
                                          f"lenticulation ({length:.4g} long)")
                    t0 = oval.cut(False, inner_cut)
                    t1 = oval.cut(True, outer_cut) if outer_cut > 0.0 else 1.0
                else:
                    t0, t1 = 0.0, 1.0
                cuts[(surface, k)] = (t0, t1)
                pts = oval.sample(t0, t1, oval_points)
                target = top if s == 0 else bottom
                if w == 0.0 and target:
                    pts = pts[1:]                             # the junction is shared
                target.extend(pts)
        blends: List[Dict[str, Any]] = []
        if w > 0.0:
            _check_blend(top[0], _mirror_pt(top[0]), "top", 0)
            _check_blend(bottom[0], _mirror_pt(bottom[0]), "bottom", 0)
            for k in range(len(ch)):
                for s, surface in enumerate(("top", "bottom")):
                    oval = ovals[k][s]
                    inner = oval.point(cuts[(surface, k)][0])
                    outer_before = (_mirror(inner) if k == 0 else
                                    ovals[k - 1][s].point(cuts[(surface, k - 1)][1]))
                    if k > 0:
                        a_pt = SMSPoint(outer_before, ovals[k - 1][s].normal(cuts[(surface, k - 1)][1]))
                        b_pt = SMSPoint(inner, oval.normal(cuts[(surface, k)][0]))
                        _check_blend(a_pt, b_pt, surface, k)
                    J = oval.A
                    if surface == "top":
                        U = abs(strings((E1, E2), (outer_before, inner)))
                    else:
                        U = 0.0
                        for c, (a, b) in ((ch[k], (J, inner)),
                                          (ch[k - 1] if k > 0 else None, (outer_before, J))):
                            src = (c.p1, c.p2) if c is not None else (_mirror(ch[0].p1), _mirror(ch[0].p2))
                            U += abs(strings(src, (a, b), n))
                    blends.append({"surface": surface, "junction": J, "cuts": [outer_before, inner],
                                   "etendue": U})
        return top, bottom, blends

    def _path(self, top: List[SMSPoint], bottom: List[SMSPoint]) -> Tuple[List[Dict[str, Any]], List[Point]]:
        """The outline (`_outline`). Blended: each surface one spline edge. With w = 0: one spline
        edge per lenticulation, a vertex at each junction."""
        per = None if self.blend_width > 0.0 else 2 * len(self.march.channels)
        return _outline(top, bottom, per)

    # --- queries ----------------------------------------------------------------------------------

    def channel_of(self, point: Point, surface: str = "top") -> int:
        """The channel a point of the lens lies in, by its position across the axis between the
        junctions: 1, 2... to the right of the axis, -1, -2... to the left. A point in a
        blend counts for the channel whose junction side it is on."""
        if surface not in ("top", "bottom"):
            raise ValueError(f"surface is 'top' or 'bottom', got {surface!r}")
        x = abs(point[0] - self.axis_x)
        ends = [abs(c.p2[0] if surface == "top" else c.q2[0]) for c in self.march.channels]
        k = next((i + 1 for i, end in enumerate(ends) if x <= end), len(ends))
        return k if point[0] >= self.axis_x else -k

    def report(self) -> Dict[str, Any]:
        """The lens in numbers (JSON-ready): per channel its ends and étendues, why the march stopped,
        the lens's étendue against the emitter's, and the blends' étendue."""
        blended = sum(b["etendue"] for b in self.blends)
        return {"channels": [c.as_dict() | {"top": None, "bottom": None} for c in self.march.channels],
                "stopped": self.march.stopped, "detail": self.march.detail,
                "etendue": self.etendue, "emitter_etendue": self.emitter_etendue,
                "share_of_emitter": self.etendue / self.emitter_etendue,
                "blend_width": self.blend_width, "blends": self.blends,
                "blend_etendue": blended, "blend_share": blended / self.etendue if self.etendue else 0.0}

    def symmetry(self) -> "SymmetrySet":
        """The mirror symmetry the construction makes (`C-SYM-01`): the halves are mirror images about
        the vertical line through the emitter's middle. Blended, each surface is one spline whose
        Hermite point i and point m − 1 − i are mirror images; the vertices pair; the outline is
        symmetric as a whole.

        Raises:
            SymmetryError: The lens has no name.
        """
        from ..symmetry import bisector, mirrored_glass  # noqa: PLC0415
        if self.blend_width > 0.0:
            return mirrored_glass(self, bisector(self.e1, self.e2), point_pairs=(("KT", "KT"), ("KB", "KB")),
                                  edge_pairs=(("KT", "KT"), ("KB", "KB")))
        return mirrored_glass(self, bisector(self.e1, self.e2))


# --- channels on an existing optic ----------------------------------------------------------------

def _first_hit(curve: Any, origin: Point, direction: Point) -> Optional[float]:
    """The parameter of the first point of ``curve`` (its traversed part) ahead of ``origin`` along
    ``direction``; None when the line misses it."""
    eps = 1e-9 * curve.size
    hits = [p for t, p in curve.line_hits(origin, direction) if t > eps]
    return hits[0] if hits else None


def _into(normal: Point, travel: Point) -> Point:
    """``normal`` turned to point along ``travel``: into the medium a ray going that way enters."""
    return normal if _dot(normal, travel) > 0.0 else (-normal[0], -normal[1])


class _Walk:
    """A surface of the existing optic, walked from its start point toward E2 (``direction`` +1) or E1:
    the sign of the parameter's step outward, and its domain."""

    def __init__(self, curve: Any, s0: float, e: Point, direction: int) -> None:
        self.curve, self.s0 = curve, s0
        self.out = 1.0 if direction * _dot(curve.deriv(s0), e) > 0.0 else -1.0
        self.end = curve.hi if self.out > 0.0 else curve.lo
        self.slack = 1e-12 * curve.size

    def point(self, s: float) -> Point:
        return _pt(self.curve.point(s))

    def inside(self, s: float) -> bool:
        return self.curve.lo - self.slack <= s <= self.curve.hi + self.slack

    def normal(self, s: float) -> Point:
        return _pt(self.curve.left_normal(min(max(s, self.curve.lo), self.curve.hi)))


class _ToReceiver:
    """A channel's output onto the receiver R1R2 (Fig. 12.18-12.19): U3 the strings from Q1Q2 to it
    (eq. 12.5), the exit lenticulation the oval imaging P, the middle of P1P2, onto R, its middle.
    `kohler_irradiance.SmoothWavefronts` is the other output: onto a smooth optic's wavefronts
    (eq. 12.7)."""

    def __init__(self, R1: Point, R2: Point, n: float) -> None:
        self.R1, self.R2, self.n = R1, R2, n

    def u3(self, Qs: Segment) -> float:
        """U3 from Q1Q2 (ordered along E1 -> E2) onto the receiver, signed as `strings`."""
        return strings(Qs, (self.R1, self.R2))

    def exit_oval(self, Ps: Segment, Q1: Point, Q2: Point) -> "_Oval":
        """The exit lenticulation from Q1 toward Q2, Ps the entrance lenticulation's ends along E1 -> E2."""
        return _Oval(_mid(*Ps), self.n, _mid(self.R1, self.R2), 1.0, Q1, Q2)


def _optic_equations(z: np.ndarray, w1: _Walk, w2: _Walk, E1: Point, E2: Point, out: Any, n: float,
                     P1: Point, Q1: Point, direction: int) -> Tuple[np.ndarray, Tuple[float, float, float]]:
    """Eq. 12.6 with P2 = c1(z[0]) and Q2 = c2(z[1]): U1 − U2 and U2 − U3, and U1, U2, U3 (ordered as
    `_equations`); U3 from ``out`` (`_ToReceiver`, or a smooth optic's wavefronts)."""
    P2, Q2 = w1.point(float(z[0])), w2.point(float(z[1]))
    Ps, Qs = ((P1, P2), (Q1, Q2)) if direction > 0 else ((P2, P1), (Q2, Q1))
    U1 = strings((E1, E2), Ps)
    U2 = strings(Ps, Qs, n)
    U3 = out.u3(Qs)
    return np.array([U1 - U2, U2 - U3]), (U1, U2, U3)


def _optic_channel(E1: Point, E2: Point, out: Any, n: float, P1: Point, P2: Point, Q1: Point,
                   Q2: Point, oval_points: int, direction: int = 1) -> KohlerChannel:
    """The channel between ends found on an existing optic: its étendues, the ovals through P1 and Q1,
    and where they end against P2 and Q2."""
    Ps, Qs = ((P1, P2), (Q1, Q2)) if direction > 0 else ((P2, P1), (Q2, Q1))
    U1 = abs(strings((E1, E2), (P1, P2)))
    U2 = abs(strings((P1, P2), (Q1, Q2), n))
    U3 = abs(out.u3(Qs))
    E, P = _mid(E1, E2), _mid(P1, P2)
    top_oval = _Oval(E, 1.0, _mid(Q1, Q2), n, P1, P2)
    try:
        bottom_oval = out.exit_oval(Ps, Q1, Q2)
    except ValueError as exc:
        raise KohlerError(f"the exit lenticulation cannot be built ({exc})") from exc
    try:
        step_top = math.dist(E, top_oval.point(1.0)) - math.dist(E, P2)
        step_bottom = math.dist(P, bottom_oval.point(1.0)) - math.dist(P, Q2)
    except ValueError as exc:          # ccoptpt: the oval through P1 never reaches the ray through P2
        raise KohlerError(f"a lenticulation's oval does not reach the channel's other end ({exc})") from exc
    return KohlerChannel(P1, P2, Q1, Q2, U1, U2, U3, max(abs(U1 - U2), abs(U2 - U3)),
                         tuple(top_oval.sample(0.0, 1.0, oval_points)),
                         tuple(bottom_oval.sample(0.0, 1.0, oval_points)), step_top, step_bottom)


def _etendue_ends(w1: _Walk, w2: _Walk, s1: float, s2: float, layout: tuple, direction: int, e: Point,
                  guess: Optional[Sequence[float]], min_etendue: float, scale: float,
                  tol: float) -> Tuple[Optional[Tuple[float, float]], List[str]]:
    """P2's and Q2's parameters by eq. 12.6 alone (Fig. 12.19), from (s1, s2); or None and what each
    start found."""
    E1, E2, out, n = layout
    P1, Q1 = w1.point(s1), w2.point(s2)
    args = (w1, w2, E1, E2, out, n, P1, Q1, direction)
    starts: List[Sequence[float]] = [] if guess is None else [guess]
    for f in (0.5, 0.25, 0.75, 0.125, 1.0):
        starts.append((s1 + f * (w1.end - s1), s2 + f * (w2.end - s2)))
    h = 1e-7 * max(w1.curve.hi - w1.curve.lo, w2.curve.hi - w2.curve.lo)
    floor = 1e-8 * scale
    found: List[str] = []
    for z0 in starts:
        try:
            z = _newton(z0, args, scale, tol * scale, equations=_optic_equations, h=h)
        except ValueError:                 # a wavefront's eikonal not defined there (past the optic's rim)
            z = None
        if z is None:
            found.append("no convergence")
            continue
        _, (U1, _, _) = _optic_equations(z, *args)
        P2, Q2 = w1.point(float(z[0])), w2.point(float(z[1]))
        if abs(U1) <= floor or math.dist(P1, P2) <= floor or math.dist(Q1, Q2) <= floor:
            found.append("the trivial channel (U = 0)")
        elif not (w1.inside(float(z[0])) and w2.inside(float(z[1]))):
            found.append("a channel past the rim")
        elif U1 <= min_etendue:
            found.append(f"U = {U1:.4g}")
        elif direction * _dot(_sub(P2, P1), e) <= 0.0 or direction * _dot(_sub(Q2, Q1), e) <= 0.0:
            found.append("a folded channel (P2 or Q2 behind P1 or Q1)")
        else:
            return (float(z[0]), float(z[1])), found
    return None, found


def _flow_ends(w1: _Walk, w2: _Walk, s1: float, s2: float, layout: tuple,
               direction: int) -> Tuple[Optional[Tuple[float, float]], str]:
    """P2's and Q2's parameters by the flow lines of Fig. 12.20, each approximated by the ray through
    the emitter's or the receiver's midpoint (Fig. 12.20b); or None and why."""
    E1, E2, R1, R2, n = layout
    R = _mid(R1, R2)
    Ea, Eb = (E2, E1) if direction > 0 else (E1, E2)
    P1, Q1 = w1.point(s1), w2.point(s2)
    to_q1 = _nrm(_sub(Q1, P1))
    normal = rfnrm(_nrm(_sub(P1, Ea)), to_q1, 1.0, n)            # sends Ea's ray to Q1
    d = rfr(_nrm(_sub(Eb, P1)), _into(normal, to_q1), 1.0, n)    # Eb's ray through it
    if d is None:
        return None, "Eb's ray is reflected at P1"
    t2 = _first_hit(w2.curve, P1, d)
    if t2 is None:
        return None, "a channel past the rim"
    Q2 = w2.point(t2)
    up = _nrm(_sub(Q2, R))                                        # the flow line through Q2, from R
    d2 = rfr((-up[0], -up[1]), _into(w2.normal(t2), up), 1.0, n)
    if d2 is None:
        return None, "R's ray is reflected at Q2"
    t1 = _first_hit(w1.curve, Q2, d2)
    if t1 is None:
        return None, "a channel past the rim"
    return (t1, t2), ""


def _edge_ray_hit(curve_from: Any, s: float, source: Point, curve_to: Any, n: float) -> Optional[float]:
    """The ray from ``source`` refracted into the glass at ``curve_from``'s point s, and the parameter
    where it meets ``curve_to``; None when it is reflected or misses."""
    P = _pt(curve_from.point(s))
    travel = _nrm(_sub(P, source))
    normal = _pt(curve_from.left_normal(min(max(s, curve_from.lo), curve_from.hi)))
    d = rfr((-travel[0], -travel[1]), _into(normal, travel), 1.0, n)
    return None if d is None else _first_hit(curve_to, P, d)


def _sms_ends(w1: _Walk, w2: _Walk, s1: float, s2: float, layout: tuple,
              direction: int) -> Tuple[Optional[Tuple[float, float]], str]:
    """P2's and Q2's parameters from the SMS chains of the lens's own surfaces (section 12.6,
    Fig. 12.64-12.65): the chain through P1 (the ray from the emitter's edge Ea refracted at P1 meets
    c2, the ray from the receiver's edge Ra refracted there meets c1 at P2), and the chain through
    Q1 (Ra's ray at Q1 meets c1, Ea's ray there meets c2 at Q2). Ea and Ra are the edges the march
    moves away from; on an SMS lens the rays follow its chains to its interpolation's accuracy."""
    E1, E2, R1, R2, n = layout
    Ea, Ra = (E1, R1) if direction > 0 else (E2, R2)
    c1, c2 = w1.curve, w2.curve
    x = _edge_ray_hit(c1, s1, Ea, c2, n)
    t1 = None if x is None else _edge_ray_hit(c2, x, Ra, c1, n)
    m = _edge_ray_hit(c2, s2, Ra, c1, n)
    t2 = None if m is None else _edge_ray_hit(c1, m, Ea, c2, n)
    if t1 is None or t2 is None:
        return None, "a channel past the rim"
    return (t1, t2), ""


def march_on_optic(c1: Any, c2: Any, emitter: Segment, receiver: Segment, n: float = 1.5, *,
                   placement: str = "etendue", direction: int = 1, min_share: float = 0.01,
                   max_channels: int = 50, oval_points: int = 24, tol: float = 1e-12,
                   output: Any = None) -> KohlerMarch:
    """Köhler channels added to an existing optic (Chaves section 12.2, Fig. 12.19, 12.20, 12.24):
    the channels' ends are on the optic's own surfaces, c1 facing the emitter and c2 facing the
    receiver, marched from where the line from the emitter's midpoint E to the receiver's R crosses
    them.

    With two unknowns per channel (P2's place on c1, Q2's on c2) the four equations of a free channel
    cannot all hold. ``placement`` says which are kept:

    - ``"etendue"`` (Fig. 12.19): eq. 12.6, U1 = U2 = U3, solved to ``tol``. The ovals through P1
      and Q1 then miss P2 and Q2: each channel's ``step_top`` and ``step_bottom`` say by how much.
    - ``"flow_line"`` (Fig. 12.20a): the normal at P1 that sends E2's ray to Q1, E1's ray refracted
      by it meets c2 at Q2, and the flow line through Q2 meets c1 at P2. Between flow lines the
      étendue is conserved, but the flow lines are taken as the rays through E and R
      (Fig. 12.20b), which holds far from the emitter and the receiver; the mismatch is each
      channel's ``residual``. The first Q1 is where E's ray through P1 meets c2.
    - ``"sms_chains"`` (section 12.6, Fig. 12.64-12.66): on an SMS lens, the top's ends are the
      points of the SMS chain through the top's axis point, the bottom's those of the chain through
      the bottom's, each chain followed by the edge rays the lens was designed for, refracted at its
      own surfaces. Nothing conserves the étendue (the book: "this method does not guarantee
      étendue conservation"): the mismatch is each channel's ``residual``. Both chains start on
      the line E-R.

    Args:
        c1, c2: The optic's surfaces, as `glass_curves` curves (``curve_from_descriptor``), in the
            frame of the emitter and the receiver.
        emitter, receiver, n, direction, oval_points, tol: As ``kohler_channel``.
        placement: ``"etendue"``, ``"flow_line"`` or ``"sms_chains"``.
        min_share, max_channels: As ``march_channels``. The march also stops where the next channel
            would end past either surface's end (``"rim"``).
        output: Where the channels send their light: by default the receiver (U3 the strings from
            Q1Q2 to R1R2, eq. 12.5; the exit lenticulation images P onto R). A smooth optic's edge
            wavefronts (`kohler_irradiance.SmoothWavefronts`: U3 by eq. 12.7, the exit lenticulation
            an oval onto a wavefront, section 12.4) with the ``"etendue"`` placement only.

    Raises:
        KohlerError: The line E-R misses a surface, or the first channel cannot be built.
    """
    if placement not in ("etendue", "flow_line", "sms_chains"):
        raise KohlerError(f"placement is 'etendue', 'flow_line' or 'sms_chains', got {placement!r}")
    if output is not None and placement != "etendue":
        raise KohlerError("channels onto a smooth optic's wavefronts are placed by étendue (eq. 12.7): the flow "
                          "lines are written for a receiver")
    if direction not in (1, -1):
        raise KohlerError(f"direction is +1 or -1, got {direction!r}")
    E1, E2, R1, R2 = (_pt(p) for p in (*emitter, *receiver))
    e = _check_layout(E1, E2, R1, R2, n)
    E, R = _mid(E1, E2), _mid(R1, R2)
    axis = _nrm(_sub(R, E))
    s1 = _first_hit(c1, E, axis)
    if s1 is None:
        raise KohlerError("the line from the emitter's middle to the receiver's misses c1")
    w1 = _Walk(c1, s1, e, direction)
    if placement == "flow_line":
        d = rfr((-axis[0], -axis[1]), _into(w1.normal(s1), axis), 1.0, n)
        s2 = _first_hit(c2, w1.point(s1), d) if d is not None else None
    else:
        s2 = _first_hit(c2, E, axis)
    if s2 is None:
        raise KohlerError("the line from the emitter's middle to the receiver's misses c2")
    w2 = _Walk(c2, s2, e, direction)
    out = _ToReceiver(R1, R2, float(n)) if output is None else output
    layout = (E1, E2, out, float(n))
    points = [w1.point(s1), w2.point(s2), E1, E2, R1, R2]
    scale = max(math.dist(a, b) for a in points for b in points)
    channels: List[KohlerChannel] = []
    stopped, detail = "max_channels", f"{max_channels} channels"
    prev: Optional[Tuple[float, float]] = None
    while len(channels) < max_channels:
        floor = min_share * channels[0].etendue if channels else 0.0
        if placement == "etendue":
            guess = None if prev is None else (2 * s1 - prev[0], 2 * s2 - prev[1])
            ends, found = _etendue_ends(w1, w2, s1, s2, layout, direction, e, guess, floor, scale, tol)
            why = "the starts found " + "; ".join(found)
        elif placement == "sms_chains":
            ends, why = _sms_ends(w1, w2, s1, s2, (E1, E2, R1, R2, float(n)), direction)
            found = [why]
        else:
            ends, why = _flow_ends(w1, w2, s1, s2, (E1, E2, R1, R2, float(n)), direction)
            found = [why]
        if ends is not None:
            try:
                ch = _optic_channel(E1, E2, out, n, w1.point(s1), w1.point(ends[0]), w2.point(s2),
                                    w2.point(ends[1]), oval_points, direction)
            except KohlerError as exc:
                ends, found, why = None, [str(exc)], str(exc)
        if ends is not None:
            if not (w1.inside(ends[0]) and w2.inside(ends[1])):
                ends, found, why = None, ["a channel past the rim"], "a channel past the rim"
            elif ch.etendue <= floor:
                ends, found, why = None, [f"U = {ch.etendue:.4g}"], f"U = {ch.etendue:.4g}"
            elif direction * _dot(_sub(ch.p2, ch.p1), e) <= 0.0 or direction * _dot(_sub(ch.q2, ch.q1), e) <= 0.0:
                ends, found, why = None, ["a folded channel"], "a folded channel (P2 or Q2 behind P1 or Q1)"
        if ends is None:
            if not channels:
                raise KohlerError(f"no Köhler channel on the optic from P1 = {w1.point(s1)}, Q1 = {w2.point(s2)}: "
                                  f"{why}")
            if any("past the rim" in f for f in found):
                stopped, detail = "rim", f"the next channel would end past the optic's rim ({why})"
            elif any(f.startswith("U = ") or "trivial" in f for f in found):
                stopped, detail = "min_share", f"no channel above {min_share:.3g} of the first's étendue ({why})"
            else:
                stopped, detail = "no_root", why
            break
        channels.append(ch)
        prev, (s1, s2) = (s1, s2), ends
    return KohlerMarch(tuple(channels), stopped, detail, sum(c.etendue for c in channels))


def _fillet(A: SMSPoint, ta: Point, C: Point, u: Point) -> Optional[List[SMSPoint]]:
    """The circular arc from A, tangent there to the direction of travel ``ta``, to its tangent point
    on the line through C along ``u`` (the direction of travel after the corner): the arc's points
    after A, each with its normal on A's side, at most 15 degrees apart. None when the turn is under
    5 degrees (a Hermite blend takes it) or the arc would not meet the line ahead of A."""
    turn = math.atan2(ta[0] * u[1] - ta[1] * u[0], _dot(ta, u))
    if abs(turn) < math.radians(5.0):
        return None
    side = 1.0 if turn > 0.0 else -1.0
    m = (-side * ta[1], side * ta[0])                 # toward the arc's centre from A
    mL = (-side * u[1], side * u[0])                  # toward it from the line
    rho = _dot(_sub(A.p, C), mL) / (1.0 - _dot(m, mL))
    if not rho > 0.0:
        return None
    O = (A.p[0] + rho * m[0], A.p[1] + rho * m[1])
    sign = 1.0 if _dot(A.n, (-m[0], -m[1])) > 0.0 else -1.0
    count = max(2, math.ceil(abs(turn) / math.radians(15.0)))
    out = []
    for i in range(1, count + 1):
        th = turn * i / count
        c, s_ = math.cos(th), math.sin(th)
        r = (-m[0] * c + m[1] * s_, -m[0] * s_ - m[1] * c)    # -m turned by th
        out.append(SMSPoint((O[0] + rho * r[0], O[1] + rho * r[1]), (sign * r[0], sign * r[1])))
    return out


def _travel(q: SMSPoint, toward: Point) -> Point:
    """The tangent at q (its normal turned by 90 degrees) pointing toward ``toward``."""
    t = (-q.n[1], q.n[0])
    return t if _dot(t, _sub(toward, q.p)) > 0.0 else (-t[0], -t[1])


def _turn(o: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """(a − o) × (b − o), elementwise over broadcast arrays of points."""
    return (a[..., 0] - o[..., 0]) * (b[..., 1] - o[..., 1]) - (a[..., 1] - o[..., 1]) * (b[..., 0] - o[..., 0])


def _seen_etendue(stretch: np.ndarray, emitter: Segment, outline: np.ndarray, samples: int = 8,
                  emitter_samples: int = 400) -> float:
    """The étendue of the light from the emitter (a Lambertian segment in air) that reaches the
    polyline ``stretch`` directly on its front, the side to the left of its direction: the integral
    of cos θ cos θ' / r over the stretch and the emitter (2D), a pair kept only where the line between
    them crosses no edge of the polyline ``outline``. It is Hottel's strings for a stretch that the
    rest of the surface shades: across a step, the strings of a chord cancel."""
    E1, E2 = np.asarray(emitter[0], float), np.asarray(emitter[1], float)
    ts = (np.arange(emitter_samples) + 0.5) / emitter_samples
    es = E1 + ts[:, None] * (E2 - E1)
    de = float(np.hypot(*(E2 - E1))) / emitter_samples
    ne = np.array([-(E2 - E1)[1], (E2 - E1)[0]]) / np.hypot(*(E2 - E1))
    oa, ob = outline[:-1], outline[1:]
    total = 0.0
    for p, q in zip(stretch[:-1], stretch[1:]):
        d = q - p
        length = float(np.hypot(*d))
        if length == 0.0:
            continue
        nt = np.array([-d[1], d[0]]) / length
        for x in p + ((np.arange(samples) + 0.5) / samples)[:, None] * d:
            v = es - x
            r = np.hypot(v[:, 0], v[:, 1])
            ct = (v @ nt) / r
            ce = np.abs(v @ ne) / r
            start = x + 1e-9 * v
            # the line start -> e crosses an outline edge a -> b: both straddle tests
            s1 = _turn(start[:, None, :], es[:, None, :], oa[None, :, :])
            s2 = _turn(start[:, None, :], es[:, None, :], ob[None, :, :])
            s3 = _turn(oa[None, :, :], ob[None, :, :], start[:, None, :])
            s4 = _turn(oa[None, :, :], ob[None, :, :], es[:, None, :])
            blocked = ((s1 * s2 < 0.0) & (s3 * s4 < 0.0)).any(axis=1)
            keep = (ct > 0.0) & ~blocked
            total += float(np.sum(ct[keep] * ce[keep] / r[keep])) * de * length / samples
    return total


class _CurvePiece(_Oval):
    """A stretch of an existing optic's surface between its parameters a and b, read as an oval is
    (t in [0, 1] from a to b), its normals pointing out of the glass, toward ``outside``."""

    def __init__(self, walk: _Walk, a: float, b: float, outside: Point) -> None:
        self.walk, self.a, self.b, self.outside = walk, a, b, outside
        self.A = walk.point(a)

    def point(self, t: float) -> Point:
        return self.A if t == 0.0 else self.walk.point(self.a + t * (self.b - self.a))

    def normal(self, t: float) -> Point:
        X, m = self.point(t), self.walk.normal(self.a + t * (self.b - self.a))
        return m if _dot(m, _sub(self.outside, X)) > 0.0 else (-m[0], -m[1])


def _surface_curve(base: BasePrism, label: str) -> Any:
    """The curve of ``base``'s edge labelled ``label``, as traversed by its outline."""
    from ...core.glass_curves import curve_from_descriptor  # noqa: PLC0415
    i = base.find_edge_by_functional_label(label)
    if i is None:
        raise KohlerError(f"the base element has no edge labelled {label!r}")
    desc = base.get_span_curve(i)
    if desc is None or desc.get("type") not in ("spline", "conic"):
        raise KohlerError(f"the base element's {label!r} edge is not a curved one (a spline or a conic)")
    a, b = base.get_edge_endpoints(i)
    return curve_from_descriptor(desc, a, b)


class KohlerChannelledLens(BasePrism):
    """
    An existing lens with Köhler channels added (Chaves section 12.2, Fig. 12.19-12.20 and 12.24): its
    two surfaces, c1 facing the emitter and c2 facing the receiver, divided into channels by
    `march_on_optic` from the axis outward, each channel's stretch replaced by its two Cartesian
    ovals, the rest of each surface past the last channel kept as it was. The other half is the
    mirror image.

    On an existing optic the ovals do not close: a top oval ends on the ray from E through the next
    channel's start, short of it or past it (``step_top``), and likewise at the bottom. Each step is
    a riser along that ray, its two corners filleted: circular arcs tangent to the oval at a cut
    ``blend_width`` / 2 from the corner and to the riser (a sawtooth's corner turns by up to 165
    degrees, more than one Hermite stretch can take). A step no longer than the blend is blended
    over without a riser. Lenticulations overhang their steps, so a point's channel is read from
    the nearest stretch of the surface (`channel_of`, `join_of`), not from its x. Each surface is one spline edge, with no outline vertex
    between lenticulations (`KW-CORE-06`). Light entering a step or a blend goes between channels:
    each one's étendue is reported (``transitions``), as is the étendue of the surface left beyond
    the channels.

    The layout is symmetric about a vertical line: the emitter above, the receiver below, both
    centred on it, and the base lens symmetric about it.

    Args:
        scene: The scene.
        base: The existing lens, an element whose top and bottom surfaces are labelled curved edges
            (an `RRLens`: ``"N"`` and ``"X"``). It is read, not changed.
        e1, e2: The emitter's ends, E1 left of E2, at one height above the lens.
        r1, r2: The receiver's ends, R1 left of R2, at one height below it.
        blend_width: w, over which each step's corners and each junction are blended (a tool radius:
            in the scene's units). Positive.
        top, bottom: The labels of the base's surfaces facing the emitter and the receiver.
        placement: ``"etendue"`` (U1 = U2 = U3 per channel), ``"flow_line"`` or ``"sms_chains"``
            (`march_on_optic`).
        n: The lens's index; by default the base's.
        min_share, max_channels: The march's stop (`march_on_optic`).
        oval_points: Points on each lenticulation; also on each surface's stretch beyond the
            channels.
        name: The element's name.
        partial_reflect: Fresnel reflection at the surfaces, as `KohlerLens`'s.

    Attributes:
        march: The right half's channels (in the scene's frame) and why the march stopped.
        etendue: The channels' étendue, both halves.
        emitter_etendue: The emitter's 2D étendue, 2 [E1, E2].
        unchannelled_etendue: The étendue from the emitter onto the top surface left beyond the
            channels, both halves.
        junctions: Per surface, the channels' ends on the base's surfaces, left rim to right one.
        transitions: The right half's joins, from the axis outward, per surface: its junction, where
            the oval before it ends, the step between them, whether a riser was built, the cut points
            the join runs between, and the étendue of the light entering it. At the top, from the
            emitter onto the join's stretch of the surface, shaded by the rest of it; at the bottom,
            the strings across its cuts from the channel's own entrance lenticulation (an estimate).
            The join on the axis (``axis``) spans both halves; its étendue is both halves'.

    Raises:
        KohlerError: A layout or a base that is not symmetric, a base without the labelled surfaces,
            a first channel that cannot be built, a blend wider than a lenticulation can take, or one
            that would fold.

    Reference:
        Chaves, J., Introduction to Nonimaging Optics, 2nd ed., CRC Press, Ch. 12 "Köhler Optics and
        Color-Mixing", section 12.2, Fig. 12.19, 12.20 and 12.24.
    """

    _edge_roles: ClassVar[List[Tuple[str, str]]] = []
    _vertex_roles: ClassVar[List[Tuple[str, str]]] = []
    _apex_vertex_index: ClassVar[Optional[int]] = None
    _supports_refinement: ClassVar[bool] = False
    type = 'KohlerChannelledLens'
    #: Built from another element, it is placed by placing that element and the layout together.
    placement_points: ClassVar[Tuple[str, ...]] = ()

    def __init__(self, scene: 'Scene', base: BasePrism, e1: Point, e2: Point, r1: Point, r2: Point,
                 blend_width: float, *, top: str = "N", bottom: str = "X", placement: str = "etendue",
                 n: Optional[float] = None, min_share: float = 0.01, max_channels: int = 50,
                 oval_points: int = 24, name: Optional[str] = None, partial_reflect: bool = True) -> None:
        e1, e2, r1, r2 = (_pt(p) for p in (e1, e2, r1, r2))
        if not e1[1] > r1[1]:
            raise KohlerError("KohlerChannelledLens: E1E2 above R1R2, both level, each left to right, centred on "
                              "one vertical line")
        c1, c2 = _surface_curve(base, top), _surface_curve(base, bottom)
        self._build(scene, c1, c2, e1, e2, r1, r2, blend_width, (top, bottom), placement,
                    float(base.refIndex if n is None else n), None, min_share, max_channels, oval_points, name,
                    partial_reflect)

    def _build(self, scene: 'Scene', c1: Any, c2: Any, e1: Point, e2: Point, r1: Point, r2: Point,
               blend_width: float, labels: Tuple[str, str], placement: str, n: float, output: Any,
               min_share: float, max_channels: int, oval_points: int, name: Optional[str],
               partial_reflect: bool) -> None:
        """The construction from the base's two surfaces (c1 facing the emitter, c2 the receiver, as
        curves in the scene's frame) and where the channels send their light (``output``,
        `march_on_optic`). The emitter is above the lens or below it."""
        self.e1, self.e2, self.r1, self.r2 = e1, e2, r1, r2
        x0 = 0.5 * (e1[0] + e2[0])
        size = math.dist(e1, r1)
        tol = 1e-9 * max(1.0, size)
        if (abs(e1[1] - e2[1]) > tol or abs(r1[1] - r2[1]) > tol or not e1[0] < e2[0] or not r1[0] < r2[0]
                or abs(0.5 * (r1[0] + r2[0]) - x0) > tol or abs(e1[1] - r1[1]) <= tol):
            raise KohlerError(f"{type(self).__name__}: E1E2 and R1R2 level, each left to right, centred on one "
                              f"vertical line, on either side of the lens")
        if not blend_width > 0.0:
            raise KohlerError(f"blend_width must be positive (the steps are blended, KW-CORE-06), got {blend_width}")
        #: +1 with the emitter above the lens (Fig. 12.19), -1 below it (Fig. 12.38)
        self.up = 1 if e1[1] > r1[1] else -1
        self.axis_x, self.n_lens, self.blend_width, self.placement = x0, n, float(blend_width), placement
        for label, c in zip(labels, (c1, c2)):
            a, b = c.start, c.end
            if abs(abs(a[0] - x0) - abs(b[0] - x0)) > 1e-6 * size or abs(a[1] - b[1]) > 1e-6 * size:
                raise KohlerError(f"the base's {label!r} surface is not symmetric about the emitter's middle")
        self.march = march_on_optic(c1, c2, (e1, e2), (r1, r2), n, placement=placement, min_share=min_share,
                                    max_channels=max_channels, oval_points=oval_points, output=output)
        out = _ToReceiver(r1, r2, n) if output is None else output
        ch = self.march.channels
        self.etendue = 2.0 * self.march.etendue
        self.emitter_etendue = 2.0 * math.dist(e1, e2)
        E, R = _mid(e1, e2), _mid(r1, r2)
        right = (1.0, 0.0)
        pieces: Dict[str, List[_Oval]] = {"top": [], "bottom": []}
        for c in ch:
            pieces["top"].append(_Oval(E, 1.0, _mid(c.q1, c.q2), n, c.p1, c.p2))
            pieces["bottom"].append(out.exit_oval((c.p1, c.p2), c.q1, c.q2))
        rest_ends: Dict[str, Point] = {}
        for surface, c, last, outside in (("top", c1, ch[-1].p2, E), ("bottom", c2, ch[-1].q2, R)):
            s_last = c.nearest(last)[1]
            walk = _Walk(c, s_last, right, 1)
            pieces[surface].append(_CurvePiece(walk, s_last, walk.end, outside))
            rest_ends[surface] = walk.point(walk.end)
        self.unchannelled_etendue = 2.0 * abs(strings((e1, e2), (ch[-1].p2, rest_ends["top"])))
        self._joins: List[Dict[str, Any]] = []
        self._joins_seen = False                    # the top joins' étendues, computed when first read
        self._stretches: Dict[str, Tuple[np.ndarray, List[Tuple[str, int]]]] = {}
        right_half = {s: self._side(pieces[s], s, oval_points) for s in ("top", "bottom")}
        full = {s: [self._mirror_pt(q) for q in reversed(right_half[s])] + right_half[s] for s in right_half}
        jt = [c.p1 for c in ch] + [ch[-1].p2]
        jb = [c.q1 for c in ch] + [ch[-1].q2]
        self.junctions = {"top": [self._mirror(p) for p in reversed(jt[1:])] + jt,
                          "bottom": [self._mirror(p) for p in reversed(jb[1:])] + jb}
        upper, lower = (full["top"], full["bottom"]) if self.up > 0 else (full["bottom"], full["top"])
        path, vertices = _outline(upper, lower)
        _become_glass(self, scene, n, path, vertices, full["top"], full["bottom"], name, partial_reflect)

    def _mirror(self, p: Point) -> Point:
        return (2.0 * self.axis_x - p[0], p[1])

    def _mirror_pt(self, q: SMSPoint) -> SMSPoint:
        return SMSPoint(self._mirror(q.p), (-q.n[0], q.n[1]))

    def _side(self, pieces: List[_Oval], surface: str, count: int) -> List[SMSPoint]:
        """One surface's right half from the axis outward: each piece (the channels' ovals, then the
        base's surface beyond them) sampled between its cuts, a blend's half-width from each join (the
        rim end uncut), with a riser along each step longer than the blend. Records the joins."""
        w = self.blend_width
        half = 0.5 * w
        cuts = []
        for k, pc in enumerate(pieces):
            length = math.dist(pc.A, pc.point(1.0))
            outer = half if k + 1 < len(pieces) else 0.0
            if half + outer >= length:
                raise KohlerError(f"blend_width {w:.4g} is too wide for {self._piece_name(k)} {surface} "
                                  f"({length:.4g} long)")
            cuts.append((pc.cut(False, half), pc.cut(True, outer) if outer > 0.0 else 1.0))
        etendue = self._join_etendue

        first = SMSPoint(pieces[0].point(cuts[0][0]), pieces[0].normal(cuts[0][0]))
        _check_blend(self._mirror_pt(first), first, surface, 0)
        J0 = pieces[0].A
        axis_join = len(self._joins)
        self._joins.append({"surface": surface, "junction": J0, "oval_end": J0, "step": 0.0, "riser": False,
                                 "axis": True, "cuts": [self._mirror(first.p), first.p],
                                 "etendue": 2.0 * etendue(surface, 0, J0, first.p)})
        out: List[SMSPoint] = [self._mirror_pt(first)]          # the axis join's far end, dropped below
        tags: List[Tuple[str, int]] = []                        # per stretch between two points of ``out``
        for k, pc in enumerate(pieces):
            pts = pc.sample(cuts[k][0], cuts[k][1], count)
            if k == 0:
                tags.append(("join", axis_join))
            else:
                prev, a, b = pieces[k - 1], out[-1], pts[0]
                end, J = prev.point(1.0), pc.A
                gap = math.dist(end, J)
                riser = gap > w
                between = self._riser(a, b, end, J, surface, k) if riser else []
                if not riser:
                    _check_blend(a, b, surface, k)
                tags.extend([("join", len(self._joins))] * (len(between) + 1))
                self._joins.append({"surface": surface, "junction": J, "oval_end": end, "step": gap,
                                         "riser": riser, "axis": False, "cuts": [a.p, b.p],
                                         "etendue": etendue(surface, k - 1, a.p, b.p)})
                out.extend(between)
            tags.extend([("channel", self._piece_channel(k))] * (len(pts) - 1))
            out.extend(pts)
        self._stretches[surface] = (np.array([q.p for q in out]), tags)
        return out[1:]

    def _piece_name(self, k: int) -> str:
        """Piece k of a surface's right half (from the axis), in an error's words."""
        return f"channel {k + 1}'s" if k < len(self.march.channels) else "the surface beyond the channels, its"

    def _piece_channel(self, k: int) -> int:
        """The channel piece k is (1 from the axis outward), 0 for the base's surface beyond them."""
        return k + 1 if k < len(self.march.channels) else 0

    def _join_etendue(self, surface: str, k: int, a: Point, b: Point) -> float:
        """The étendue of a join between pieces k and k + 1 across its cuts a and b (the class
        docstring); the top's is refined when ``transitions`` is first read."""
        if surface == "top":
            return abs(strings((self.e1, self.e2), (a, b)))
        ch = self.march.channels[k]
        return self.n_lens * abs(strings((ch.p1, ch.p2), (a, b)))

    @property
    def transitions(self) -> List[Dict[str, Any]]:
        """The joins (class docstring). The top joins' étendues are integrated when first read: a scene
        copied for a trace rebuilds the lens and need not pay for them."""
        if not self._joins_seen:
            self._joins_seen = True
            self._top_join_etendues((self.e1, self.e2))
        return self._joins

    def _top_join_etendues(self, emitter: Segment) -> None:
        """Each top join's étendue, from the emitter onto its stretch of the surface, shaded by the rest
        of the top (`_seen_etendue`). The axis join's stretch spans both halves."""
        pts, tags = self._stretches["top"]
        outline = np.vstack([np.array([self._mirror(tuple(p)) for p in pts[::-1]]), pts])
        for i, t in enumerate(self._joins):
            if t["surface"] != "top":
                continue
            idx = [j for j, tag in enumerate(tags) if tag == ("join", i)]
            stretch = pts[idx[0]: idx[-1] + 2]           # walked outward: its left faces up
            t["etendue"] = _seen_etendue(stretch if self.up > 0 else stretch[::-1], emitter, outline)

    @staticmethod
    def _riser(a: SMSPoint, b: SMSPoint, end: Point, J: Point, surface: str, k: int) -> List[SMSPoint]:
        """The points from a (the last cut point before the step, on the oval ending at ``end``) to b
        (the first after it, past the junction J): a fillet onto the riser, which runs along the step
        from ``end`` to J, and a fillet off it. Each fillet is a circular arc tangent to the oval at
        its cut and to the riser, a tool radius's shape; where the corner turns under 5 degrees, the
        spline's Hermite stretch is the blend."""
        u = _nrm(_sub(J, end))
        on = _fillet(a, _travel(a, end), end, u)
        back = _fillet(b, _travel(b, J), J, (-u[0], -u[1]))        # the second corner, walked backward
        off = list(reversed(back[:-1])) + [b] if back is not None else None
        t1 = on[-1].p if on is not None else end
        t2 = off[0].p if off is not None else J
        if _dot(_sub(t2, t1), u) <= 0.0:
            raise KohlerError(f"blend_width is too wide for the {surface} step at junction {k} "
                              f"({math.dist(end, J):.4g} long)")
        pts = (on or []) + (off[:-1] if off is not None else [])
        if on is None:
            _check_blend(a, pts[0] if pts else b, surface, k)
        if off is None:
            _check_blend(pts[-1] if pts else a, b, surface, k)
        return pts

    # --- queries ----------------------------------------------------------------------------------

    def _locate(self, point: Point, surface: str) -> Tuple[Tuple[str, int], int]:
        """The stretch of the surface nearest ``point`` (``("channel", k)``, k = 0 beyond the channels,
        or ``("join", i)``, an index into ``transitions``), and the side of the axis (+1, -1). By the
        nearest stretch, not by x: the lenticulations overhang their steps."""
        if surface not in ("top", "bottom"):
            raise ValueError(f"surface is 'top' or 'bottom', got {surface!r}")
        side = 1 if point[0] >= self.axis_x else -1
        q = np.array([self.axis_x + abs(point[0] - self.axis_x), point[1]])
        pts, tags = self._stretches[surface]
        a, d = pts[:-1], pts[1:] - pts[:-1]
        t = np.clip(np.einsum("ij,ij->i", q - a, d) / np.maximum(np.einsum("ij,ij->i", d, d), 1e-300), 0.0, 1.0)
        dist = np.hypot(*(a + t[:, None] * d - q).T)
        return tags[int(np.argmin(dist))], side

    def channel_of(self, point: Point, surface: str = "top") -> Optional[int]:
        """The channel a point of the lens's surface lies in: 1, 2... to the right of the axis, -1, -2...
        to the left, 0 on the base's surface beyond the channels, None in a join (a step or a blend,
        `join_of`). By the stretch of the surface nearest the point."""
        (kind, k), side = self._locate(point, surface)
        return side * k if kind == "channel" else None

    def join_of(self, point: Point, surface: str = "top") -> Optional[int]:
        """The join (an index into ``transitions``, either half) a point of the lens's surface lies in, or
        None in a lenticulation or beyond the channels."""
        (kind, k), _ = self._locate(point, surface)
        return k if kind == "join" else None

    def report(self) -> Dict[str, Any]:
        """The lens in numbers (JSON-ready): per channel its ends, étendues, residual and steps, why the
        march stopped, the étendues of the channels, of the surface beyond them and of the joins (both
        halves), against the emitter's."""
        joins = sum(t["etendue"] * (1.0 if t["axis"] else 2.0) for t in self.transitions)
        return {"placement": self.placement,
                "channels": [c.as_dict() | {"top": None, "bottom": None} for c in self.march.channels],
                "stopped": self.march.stopped, "detail": self.march.detail,
                "etendue": self.etendue, "emitter_etendue": self.emitter_etendue,
                "share_of_emitter": self.etendue / self.emitter_etendue,
                "unchannelled_etendue": self.unchannelled_etendue, "blend_width": self.blend_width,
                "transitions": [dict(t, junction=list(t["junction"]), oval_end=list(t["oval_end"]),
                                     cuts=[list(c) for c in t["cuts"]]) for t in self.transitions],
                "transition_etendue": joins}

    def symmetry(self) -> "SymmetrySet":
        """The mirror symmetry the construction makes (`C-SYM-01`), as `KohlerLens`'s.

        Raises:
            SymmetryError: The lens has no name.
        """
        from ..symmetry import bisector, mirrored_glass  # noqa: PLC0415
        return mirrored_glass(self, bisector(self.e1, self.e2), point_pairs=(("KT", "KT"), ("KB", "KB")),
                              edge_pairs=(("KT", "KT"), ("KB", "KB")))


#: How far, in the layout's units, `PeriodicKohlerLens.for_beam` puts the emitter and the receiver: at
#: infinity to about the pitch over this.
FAR = 1e4


class PeriodicKohlerLens(KohlerLens):
    """
    A Köhler integrator of periodic channels: ``count`` channels of one ``pitch`` each side of the axis, the
    microlens array's case (`periodic_channel`). The lens's thickness then scales with the pitch: the distance
    between the arrays, by default `matched_separation` (the first channel's U1 = U2).

    Args:
        scene, e1, e2, r1, r2, p0: As `KohlerLens` (P0 the top's point on the axis).
        pitch: Each channel's width along E1E2.
        count: Channels each side of the axis.
        blend_width: As `KohlerLens`: the tool radius at each junction.
        separation: P0 to Q0, across E1E2; by default matched.
        n, oval_points, name, partial_reflect: As `KohlerLens`.

    Attributes:
        As `KohlerLens`'s; and ``pitch``, ``count``, ``separation``, ``mismatch`` (per channel, (U1 − U2) / U1:
        the share of a channel's light that misses its partner lenticulation inside the glass, when positive).
    """

    type = 'PeriodicKohlerLens'

    def __init__(self, scene: 'Scene', e1: Point, e2: Point, r1: Point, r2: Point, p0: Point, pitch: float,
                 count: int, blend_width: float, n: float = 1.5, separation: Optional[float] = None,
                 oval_points: int = 24, name: Optional[str] = None, partial_reflect: bool = True) -> None:
        e1, e2, r1, r2, p0 = (_pt(p) for p in (e1, e2, r1, r2, p0))
        x0 = 0.5 * (e1[0] + e2[0])
        loc = lambda p: (p[0] - x0, p[1])            # noqa: E731
        if separation is None:
            separation = matched_separation((loc(e1), loc(e2)), (loc(r1), loc(r2)), loc(p0), pitch, n)
        if not separation > 0:
            raise KohlerError(f"the distance between the arrays must be positive, got {separation}")
        self.pitch, self.count, self.separation = float(pitch), int(count), float(separation)
        q0 = (p0[0], p0[1] - self.separation)
        super().__init__(scene, e1, e2, r1, r2, p0, q0, blend_width, n=n, oval_points=oval_points, name=name,
                         partial_reflect=partial_reflect)
        self.mismatch = [(c.u1 - c.u2) / c.u1 for c in self.march.channels]

    @classmethod
    def for_beam(cls, scene: 'Scene', half_angle_deg: float, p0: Point, pitch: float, count: int, blend_width: float,
                 n: float = 1.5, *, far: float = FAR, separation: Optional[float] = None, oval_points: int = 24,
                 name: Optional[str] = None, partial_reflect: bool = True) -> "PeriodicKohlerLens":
        """The integrator for a beam of half-angle ``half_angle_deg`` (a collimated LED's, the sun's) into the
        same angles out, the microlens array's case: the emitter and the receiver at ``far`` times the
        layout's unit, above and below, so every channel is the same, its separation
        p (1 − s²) / (2 s) with s = sin(half angle) / n (U1 = U2: 2 p sin α = 2 n (√(p² + d²) − d)), to
        about pitch / far."""
        if not 0.0 < half_angle_deg < 90.0:
            raise KohlerError(f"the half-angle is between 0 and 90 degrees, got {half_angle_deg}")
        w = far * math.tan(math.radians(half_angle_deg))
        x0, y0 = float(p0[0]), float(p0[1])
        lens = cls(scene, (x0 - w, y0 + far), (x0 + w, y0 + far), (x0 - w, y0 - far), (x0 + w, y0 - far), p0, pitch,
                   count, blend_width, n=n, separation=separation, oval_points=oval_points, name=name,
                   partial_reflect=partial_reflect)
        lens.half_angle_deg = float(half_angle_deg)
        return lens

    def _march(self, emitter: Segment, receiver: Segment, P0: Point, Q0: Point, n: float, **kw: Any) -> KohlerMarch:
        return periodic_march(emitter, receiver, P0, Q0, self.pitch, self.count, n, oval_points=kw["oval_points"])

    def report(self) -> Dict[str, Any]:
        return super().report() | {"pitch": self.pitch, "count": self.count, "separation": self.separation,
                                   "mismatch": list(self.mismatch)}


__all__ = ["KohlerChannel", "KohlerChannelledLens", "KohlerError", "KohlerLens", "KohlerMarch", "PeriodicKohlerLens",
           "FAR", "kohler_channel", "matched_separation", "periodic_channel", "periodic_march",
           "march_channels", "march_on_optic", "strings"]
