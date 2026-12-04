"""
Python-specific module: kohler_rx -- Köhler channels on the aplanatic RX, the sun at infinity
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
KÖHLER RX -- the aplanatic RX made an integrator (Chaves 12.2-12.3 on Ch. 11)
===============================================================================
An aplanatic RX (`aplanatic.AplanaticOptic`, Chaves 11.3, Example 11.1)
focuses each direction of the sun onto one place of its receiver: the spot
moves as the sun does. Its two surfaces can be divided into Köhler channels
(Chaves Fig. 12.19, "start with an SMS (or aplanatic) optic"), as the XX's
mirrors are (`kohler_mirrors`, Fig. 12.27-12.28): each direction inside the
acceptance then lights the whole receiver.

**The channels** (`march_rx_channels`). P1P2 on the RX's top (refracting,
air into the glass), Q1Q2 on its mirror, two unknowns per channel fixed by
U1 = U2 = U3 (eq. 12.6):

- U1 the sun's étendue across P1P2 in air, 2 (P11 - P21) sin(theta)
  (`kohler_mirrors.etendue_of_directions`, Figs. 12.14-12.16);
- U2 = n times the strings from P1P2 down to Q1Q2, inside the glass;
- U3 = n times the strings from Q1Q2 up to the receiver R1R2.

As on the XX, the march starts at the rims and goes inward. It stops where
the next channel would cross the axis, or where the receiver (between the
surfaces, facing the mirror) would cut its strings. On Example 11.1's RX the
channels' étendue grows inward (the rim's are thin: the RX's surfaces turn
steeply there), 13 a side, and the next would need more than the stretch
left about the axis holds. That stretch keeps the RX's own surfaces: an
aplanat, whose middle is in the receiver's shadow, as the RX's is.

**The lenticulations.** The top's images the sun's middle direction (straight
down) onto Q, the middle of Q1Q2: the refracting oval from a plane wave,
n [X, Q] - y = const, along rays from Q at the distance (K + Qy)/(n - uy).
The mirror's images P, the middle of P1P2, onto R, the receiver's middle: an
ellipse with foci P and R (in one medium, the glass). Each passes exactly
through its channel's inner end (P2, Q2: the next channel's start, or the
central stretch's end) and ends on the ray through its outer end, short of it
or past it, a step: the vertical through P1 at the top (the sun's middle
direction sees the riser edge-on), the ray from P through Q1 on the mirror.
So the central stretch meets the innermost channel at an exact junction, and
the outer end of the rim channel is the glass's rim.

**The glass** (`KohlerRX`) is `kohler.KohlerChannelledLens`'s: one spline
edge per surface, risers along the steps with filleted corners, blends of the
tool's width, the mirror's coating the glass's own (KB reflects). A join's
étendue at the top is the sun's across its cuts' chord; at the mirror, the
strings from its top stretch, an estimate.
===============================================================================
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, ClassVar, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .kohler import (KohlerChannel, KohlerChannelledLens, KohlerError, KohlerMarch, _become_glass, _CurvePiece,
                     _newton, _Oval, _outline, _Walk, strings)
from .kohler_mirrors import _hidden, _rim_param, etendue_of_directions
from .nonimaging_geometry import rfnrm

if TYPE_CHECKING:
    from ...core.scene import Scene
    from ..symmetry import SymmetrySet

Point = Tuple[float, float]
Segment = Tuple[Point, Point]


def _nrm(v: Point) -> Point:
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def _sub(a: Point, b: Point) -> Point:
    return (a[0] - b[0], a[1] - b[1])


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _mid(a: Point, b: Point) -> Point:
    return (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))


def _pt(p: Sequence[float]) -> Point:
    return (float(p[0]), float(p[1]))


# --- the lenticulations ---------------------------------------------------------------------------

class _Lenticulation(_Oval):
    """A lenticulation drawn along rays from a centre C: the point at angle phi is C + r(u) u, u the unit
    vector at phi, from A (t = 0, exact) to the end at t = 1; t linear in the angle. Its normals point
    out of the glass."""

    def __init__(self, C: Point, A: Point, end_dir: Point) -> None:
        self.C, self.A = C, A
        a = _nrm(_sub(A, C))
        self.phi_a = math.atan2(a[1], a[0])
        self.dphi = math.atan2(a[0] * end_dir[1] - a[1] * end_dir[0], _dot(a, end_dir))

    def radius(self, u: Point) -> float:
        raise NotImplementedError

    def outward(self, X: Point) -> Point:
        raise NotImplementedError

    def point(self, t: float) -> Point:
        if t == 0.0:
            return self.A
        phi = self.phi_a + t * self.dphi
        u = (math.cos(phi), math.sin(phi))
        r = self.radius(u)
        return (self.C[0] + r * u[0], self.C[1] + r * u[1])

    def normal(self, t: float) -> Point:
        return self.outward(self.point(t))


class _TopLenticulation(_Lenticulation):
    """The top's: the sun's middle direction (straight down, in air) refracted onto Q in the glass of index
    n, n [X, Q] - X_y = K; through A, to the vertical x = x_end."""

    def __init__(self, Q: Point, n: float, A: Point, x_end: float) -> None:
        self.n = n
        self.K = n * math.dist(A, Q) - A[1]
        super().__init__(Q, A, _nrm(_sub(A, Q)))
        phi = self._phi_at_x(x_end)
        e = (math.cos(phi), math.sin(phi))
        a = _nrm(_sub(A, Q))
        self.dphi = math.atan2(a[0] * e[1] - a[1] * e[0], _dot(a, e))

    def radius(self, u: Point) -> float:
        return (self.K + self.C[1]) / (self.n - u[1])

    def _x(self, phi: float) -> float:
        u = (math.cos(phi), math.sin(phi))
        return self.C[0] + self.radius(u) * u[0]

    def _phi_at_x(self, x: float) -> float:
        """The ray's angle from Q at which the oval reaches x. Along the rays from Q its x is
        (K + Qy) cos(phi) / (n - sin(phi)), rightmost where sin(phi) = 1/n and leftmost where it is 1/n
        again past 90 degrees; between them, the oval's upper part (the lenticulation's), it falls
        monotonically, bisected there."""
        lo = math.asin(1.0 / self.n)
        hi = math.pi - lo                                      # x(lo) the oval's rightmost, x(hi) its leftmost
        if not self._x(hi) < x < self._x(lo):
            raise KohlerError(f"the top lenticulation through {self.A} does not reach x = {x}")
        for _ in range(200):
            m = 0.5 * (lo + hi)
            if self._x(m) > x:
                lo = m
            else:
                hi = m
        return 0.5 * (lo + hi)

    def outward(self, X: Point) -> Point:
        m = rfnrm((0.0, -1.0), _nrm(_sub(self.C, X)), 1.0, self.n)
        m = _nrm((float(m[0]), float(m[1])))
        return m if m[1] > 0.0 else (-m[0], -m[1])


class _MirrorLenticulation(_Lenticulation):
    """The mirror's: the ellipse with foci P and R through A, [X, P] + [X, R] = L, to the ray from P
    through ``toward``."""

    def __init__(self, P: Point, R: Point, A: Point, toward: Point) -> None:
        self.R = R
        self.L = math.dist(A, P) + math.dist(A, R)
        super().__init__(P, A, _nrm(_sub(toward, P)))

    def radius(self, u: Point) -> float:
        D = _sub(self.C, self.R)
        return (self.L * self.L - _dot(D, D)) / (2.0 * (_dot(u, D) + self.L))

    def outward(self, X: Point) -> Point:
        a, b = _nrm(_sub(self.C, X)), _nrm(_sub(self.R, X))
        return _nrm((-(a[0] + b[0]), -(a[1] + b[1])))


# --- the channels ---------------------------------------------------------------------------------

def _rx_equations(z: np.ndarray, c1: Any, c2: Any, P1: Point, Q1: Point, sin_t: float, n: float,
                  receiver: Segment) -> Tuple[np.ndarray, Tuple[float, float, float]]:
    P2, Q2 = _pt(c1.point(float(z[0]))), _pt(c2.point(float(z[1])))
    U1 = 2.0 * (P1[0] - P2[0]) * sin_t
    U2 = n * abs(strings((P1, P2), (Q1, Q2)))
    U3 = n * abs(strings((Q1, Q2), receiver))
    return np.array([U1 - U2, U2 - U3]), (U1, U2, U3)


def _rx_channel(P1: Point, P2: Point, Q1: Point, Q2: Point, theta_deg: float, n: float, receiver: Segment,
                count: int) -> Tuple[KohlerChannel, _TopLenticulation, _MirrorLenticulation]:
    U1 = etendue_of_directions((P2, P1), -theta_deg, theta_deg)
    U2 = n * abs(strings((P1, P2), (Q1, Q2)))
    U3 = n * abs(strings((Q1, Q2), receiver))
    P, Q, R = _mid(P1, P2), _mid(Q1, Q2), _mid(*receiver)
    top = _TopLenticulation(Q, n, P2, P1[0])
    bottom = _MirrorLenticulation(P, R, Q2, Q1)
    te, be = top.point(1.0), bottom.point(1.0)
    return (KohlerChannel(P1, P2, Q1, Q2, U1, U2, U3, max(abs(U1 - U2), abs(U2 - U3)),
                          tuple(top.sample(0.0, 1.0, count)), tuple(bottom.sample(0.0, 1.0, count)),
                          te[1] - P1[1], math.dist(P, be) - math.dist(P, Q1)), top, bottom)


def march_rx_channels(c1: Any, c2: Any, theta_deg: float, receiver: Segment, n: float = 1.5, *,
                      axis_x: float = 0.0, max_channels: int = 50, oval_points: int = 24,
                      tol: float = 1e-12) -> KohlerMarch:
    """Köhler channels on an RX's two surfaces with the sun at infinity (the module's notes): c1 the top
    (refracting), c2 the mirror, the half right of ``axis_x``, marched from the rims inward. Each
    channel's P2 on c1 and Q2 on c2 solve U1 = U2 = U3 (eq. 12.6) to ``tol`` (Newton, as
    `kohler_mirrors.march_mirror_channels`). In each channel P1 and Q1 are the outer ends.

    Args:
        c1, c2: The surfaces' curves (`aplanatic.surface_curves`), each across the axis.
        theta_deg: The acceptance half-angle; the beam is +-theta about straight down.
        receiver: R1R2, between the surfaces, facing the mirror.
        n: The glass's index.
        axis_x: The axis's x: the march does not cross it.
        max_channels: A bound on the channels.
        oval_points: Points kept on each lenticulation (``KohlerChannel.top``, ``bottom``).

    Returns:
        The channels from the rim (`kohler.KohlerMarch`), stopped at ``"receiver"``, ``"axis"``,
        ``"no_root"`` or ``"max_channels"``.

    Raises:
        KohlerError: Not even the first channel can be built.
    """
    R1, R2 = _pt(receiver[0]), _pt(receiver[1])
    rec = (R1, R2)
    sin_t = math.sin(math.radians(theta_deg))
    a, b = _rim_param(c1, 1.0), _rim_param(c2, 1.0)
    in1, in2 = 0.5 * (c1.lo + c1.hi), 0.5 * (c2.lo + c2.hi)      # about the axis: each curve spans both halves
    scale = max(abs(_pt(c1.point(a))[0] - axis_x), abs(_pt(c2.point(b))[0] - axis_x), math.dist(R1, R2))
    channels: List[KohlerChannel] = []
    stopped, detail = "max_channels", f"{max_channels} channels"
    prev: Optional[Tuple[float, float]] = None
    h = 1e-7 * max(c1.hi - c1.lo, c2.hi - c2.lo)
    while len(channels) < max_channels:
        P1, Q1 = _pt(c1.point(a)), _pt(c2.point(b))
        starts: List[Sequence[float]] = [] if prev is None else [(2 * a - prev[0], 2 * b - prev[1])]
        starts += [(a + f * (in1 - a), b + f * (in2 - b)) for f in (0.25, 0.1, 0.5, 0.05, 0.4)]
        found: List[str] = []
        ch = None
        for z0 in starts:
            z = _newton(z0, (c1, c2, P1, Q1, sin_t, n, rec), scale, tol * scale, equations=_rx_equations, h=h)
            if z is None:
                found.append("no convergence")
                continue
            if not (c1.lo <= z[0] <= c1.hi and c2.lo <= z[1] <= c2.hi):
                found.append("a channel past the surface's end")
                continue
            P2, Q2 = _pt(c1.point(float(z[0]))), _pt(c2.point(float(z[1])))
            if not (P2[0] < P1[0] - 1e-9 * scale and Q2[0] < Q1[0] - 1e-9 * scale):
                found.append("a folded channel")
                continue
            if P2[0] < axis_x or Q2[0] < axis_x:
                found.append("a channel across the axis")
                continue
            if _hidden((P1, P2), (Q1, Q2), rec):
                found.append("the receiver between P1P2 and Q1Q2")
                continue
            try:
                ch = _rx_channel(P1, P2, Q1, Q2, theta_deg, n, rec, oval_points)[0]
            except (KohlerError, ValueError, ZeroDivisionError) as exc:
                found.append(f"a lenticulation cannot be built ({exc})")
                continue
            prev, (a, b) = (a, b), (float(z[0]), float(z[1]))
            break
        if ch is None:
            why = "; ".join(found)
            if not channels:
                raise KohlerError(f"no Köhler channel on the RX from P1 = {P1}, Q1 = {Q1}: {why}")
            if any("axis" in f for f in found):
                stopped = "axis"
            elif any("receiver" in f for f in found):
                stopped = "receiver"
            else:
                stopped = "no_root"
            detail = why
            break
        channels.append(ch)
    return KohlerMarch(tuple(channels), stopped, detail, sum(c.etendue for c in channels))


# --- the element ----------------------------------------------------------------------------------

class KohlerRX(KohlerChannelledLens):
    """
    An aplanatic RX whose surfaces are Köhler channels (the module's notes): Example 11.1's construction
    (`aplanatic.AplanaticOptic`, kind ``"RX"``) built from the same arguments, channels marched on its two
    surfaces from the rims inward (`march_rx_channels`), the stretch about the axis the march leaves
    kept as the RX's own; the other half the mirror image. One glass: ``KT`` its top (refracting),
    ``KB`` its mirror (reflecting), ``RIM``.

    Args:
        scene: The scene.
        r, first, last, receiver_size, theta_deg, n: As `AplanaticOptic`: the receiver's middle (it
            faces down, the mirror), the top's and the mirror's vertices on the axis, the receiver's
            width, the acceptance half-angle, the glass's index.
        blend_width: w, over which each step's corners and each junction are blended (a tool radius, in
            the scene's units). Positive.
        alpha_max_deg, step_deg, sample_deg: The RX's march (`AplanaticOptic`).
        max_channels: A bound on the channels per half.
        oval_points: Points on each lenticulation, and on each half of the central stretch.
        name: The element's name.
        partial_reflect: Fresnel reflection at the top.

    Attributes:
        rx: The aplanatic RX the channels are put on (not in the scene).
        march: The right half's channels, from the rim (`kohler.KohlerMarch`).
        etendue: The channels' étendue, both halves.
        aperture_etendue: The sun's étendue across the RX's aperture, 2 (2 x_rim) sin(theta).
        unchannelled_etendue: The sun's across the central stretch, both halves.
        junctions: Per surface, the channels' ends, left rim to right one.
        transitions: The right half's joins from the axis outward (`KohlerChannelledLens`).

    Raises:
        KohlerError: A first channel that cannot be built, or a blend wider than a lenticulation can
            take or that would fold.
        AplanaticError: The RX cannot be built.
    """

    _edge_roles: ClassVar[List[Tuple[str, str]]] = []
    _vertex_roles: ClassVar[List[Tuple[str, str]]] = []
    _apex_vertex_index: ClassVar[Optional[int]] = None
    _supports_refinement: ClassVar[bool] = False
    type = 'KohlerRX'
    placement_points: ClassVar[Tuple[str, ...]] = ('r', 'first', 'last')

    def __init__(self, scene: 'Scene', r: Point, first: Point, last: Point, receiver_size: float,
                 theta_deg: float, n: float = 1.5, *, blend_width: float = 0.01, alpha_max_deg: float = 80.0,
                 step_deg: float = 0.05, sample_deg: float = 0.25, max_channels: int = 50, oval_points: int = 24,
                 name: Optional[str] = None, partial_reflect: bool = True) -> None:
        from ...core.scene import Scene as _Scene  # noqa: PLC0415
        from .aplanatic import AplanaticOptic, surface_curves  # noqa: PLC0415
        self.r, self.first, self.last = (_pt(p) for p in (r, first, last))
        self.receiver_size, self.theta_deg = float(receiver_size), float(theta_deg)
        if not blend_width > 0.0:
            raise KohlerError(f"blend_width must be positive (the steps are blended, KW-CORE-06), got {blend_width}")
        self.rx = AplanaticOptic(_Scene(), "RX", self.r, self.first, self.last, self.receiver_size,
                                 self.theta_deg, n, step_deg=step_deg, alpha_max_deg=alpha_max_deg,
                                 sample_deg=sample_deg, partial_reflect=partial_reflect)
        c1, c2 = surface_curves(self.rx, "R")[0], surface_curves(self.rx, "X")[0]
        x0, half = self.r[0], 0.5 * self.receiver_size
        r1, r2 = (x0 - half, self.r[1]), (x0 + half, self.r[1])
        self.r1, self.r2 = r1, r2
        self.axis_x, self.n_lens, self.blend_width, self.placement = x0, float(n), float(blend_width), "etendue"
        self.up = 1
        self.march = march_rx_channels(c1, c2, self.theta_deg, (r1, r2), self.n_lens, axis_x=x0,
                                       max_channels=max_channels, oval_points=oval_points)
        ch = self.march.channels
        sin_t = math.sin(math.radians(self.theta_deg))
        self.etendue = 2.0 * self.march.etendue
        x_rim = _pt(c1.point(_rim_param(c1, 1.0)))[0] - x0
        self.aperture_etendue = 4.0 * x_rim * sin_t
        self.emitter_etendue = self.aperture_etendue
        inner = ch[-1]
        self.unchannelled_etendue = 4.0 * (inner.p2[0] - x0) * sin_t
        # each surface's right half from the axis outward: the RX's central stretch, then the channels
        pieces: Dict[str, List[_Oval]] = {"top": [], "bottom": []}
        for surface, c, J, outside in (("top", c1, inner.p2, (x0, self.first[1] + 1e3)),
                                       ("bottom", c2, inner.q2, (x0, self.last[1] - 1e3))):
            s_axis = c.nearest((x0, self.first[1] if surface == "top" else self.last[1]))[1]
            walk = _Walk(c, s_axis, (1.0, 0.0), 1)
            pieces[surface].append(_CurvePiece(walk, s_axis, c.nearest(J)[1], outside))
        R = _mid(r1, r2)
        for c in reversed(ch):
            pieces["top"].append(_TopLenticulation(_mid(c.q1, c.q2), self.n_lens, c.p2, c.p1[0]))
            pieces["bottom"].append(_MirrorLenticulation(_mid(c.p1, c.p2), R, c.q2, c.q1))
        self._joins: List[Dict[str, Any]] = []
        self._joins_seen = True                     # the top joins' étendues are the chords' (exact at infinity)
        self._stretches: Dict[str, Tuple[np.ndarray, List[Tuple[str, int]]]] = {}
        right_half = {s: self._side(pieces[s], s, oval_points) for s in ("top", "bottom")}
        full = {s: [self._mirror_pt(q) for q in reversed(right_half[s])] + right_half[s] for s in right_half}
        jt = [inner.p2] + [c.p1 for c in reversed(ch)]
        jb = [inner.q2] + [c.q1 for c in reversed(ch)]
        self.junctions = {"top": [self._mirror(p) for p in reversed(jt)] + jt,
                          "bottom": [self._mirror(p) for p in reversed(jb)] + jb}
        path, vertices = _outline(full["top"], full["bottom"])
        from shapely.geometry import Polygon  # noqa: PLC0415
        if not Polygon([q.p for q in reversed(full["top"])] + [q.p for q in full["bottom"]]).is_valid:
            raise KohlerError("the Köhler RX's outline crosses itself (a narrower blend_width)")
        _become_glass(self, scene, self.n_lens, path, vertices, full["top"], full["bottom"], name, partial_reflect,
                      mirror_bottom=True)

    # --- the hooks of KohlerChannelledLens -------------------------------------------------------------

    def _channel_index(self, k: int) -> int:
        """The march's index (from the rim) of piece k > 0 of a right half (from the axis)."""
        return len(self.march.channels) - k

    def _piece_name(self, k: int) -> str:
        return "the RX's central stretch, its" if k == 0 else f"channel {self._channel_index(k) + 1}'s"

    def _piece_channel(self, k: int) -> int:
        """Channels numbered from the rim (1 the rim's), as marched; 0 the central stretch."""
        return 0 if k == 0 else self._channel_index(k) + 1

    def _join_etendue(self, surface: str, k: int, a: Point, b: Point) -> float:
        if surface == "top":
            lo, hi = sorted((a, b))
            return etendue_of_directions((lo, hi), -self.theta_deg, self.theta_deg) if hi[0] > lo[0] else 0.0
        if k == 0:
            src = (self._mirror(self.march.channels[-1].p2), self.march.channels[-1].p2)
        else:
            c = self.march.channels[self._channel_index(k)]
            src = (c.p2, c.p1)
        return self.n_lens * abs(strings(src, (a, b)))

    # --- queries ----------------------------------------------------------------------------------

    def report(self) -> Dict[str, Any]:
        """The optic in numbers (JSON-ready): per channel (from the rim) its ends, étendues, residual and
        steps, why the march stopped, the étendues of the channels, of the central stretch and of the
        joins (both halves), against the aperture's."""
        joins = sum(t["etendue"] * (1.0 if t["axis"] else 2.0) for t in self.transitions)
        return {"f": self.rx.f, "theta_deg": self.theta_deg, "receiver_size": self.receiver_size,
                "channels": [c.as_dict() | {"top": None, "bottom": None} for c in self.march.channels],
                "stopped": self.march.stopped, "detail": self.march.detail,
                "etendue": self.etendue, "aperture_etendue": self.aperture_etendue,
                "share_of_aperture": self.etendue / self.aperture_etendue,
                "unchannelled_etendue": self.unchannelled_etendue, "blend_width": self.blend_width,
                "transitions": [dict(t, junction=list(t["junction"]), oval_end=list(t["oval_end"]),
                                     cuts=[list(c) for c in t["cuts"]]) for t in self.transitions],
                "transition_etendue": joins}

    def symmetry(self) -> "SymmetrySet":
        """The mirror symmetry the construction makes (`C-SYM-01`), about the vertical through R.

        Raises:
            SymmetryError: The element has no name.
        """
        from ..symmetry import bisector, mirrored_glass  # noqa: PLC0415
        return mirrored_glass(self, bisector(self.r1, self.r2), point_pairs=(("KT", "KT"), ("KB", "KB")),
                              edge_pairs=(("KT", "KT"), ("KB", "KB")))


__all__ = ["KohlerRX", "march_rx_channels"]
