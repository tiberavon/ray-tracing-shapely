"""
Python-specific module: kohler_shell -- the shell mixer, Köhler channels around the emitter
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
THE SHELL MIXER -- a non-uniform emitter seen as a uniform one (Chaves 12.5)
===============================================================================
Chaves, Introduction to Nonimaging Optics, 2nd ed., section 12.5, eq. 12.8-12.9,
Fig. 12.46-12.48.

A shell of glass around the emitter E1E2, its inner surface (facing the
emitter) and its outer surface made of Köhler channels. Each channel's inner
lenticulation P1P2 images the emitter's middle E onto the middle Q of its
outer lenticulation Q1Q2; the outer one makes a virtual image of P1P2 on top
of the emitter. Light from any point of E1E2 lights P1P2 (far from the
emitter, evenly), and leaves Q1Q2 appearing to come from the whole of E1E2.
Sources of different colours inside E1E2 then all appear as one emitter, and
are mixed.

**The channel** (`shell_channel`) is `kohler.kohler_channel`'s with the
receiver virtual and on the emitter, R1 = E1 and R2 = E2:

- the optical path from E to Q is the same through P1 and P2 (eq. 12.1);
- the outer lenticulation sends the rays from P, the middle of P1P2, out as
  if from E: n [P, Q1] - [Q1, E] = n [P, Q2] - [Q2, E] (eq. 12.8, the
  rays Q1E and Q2E virtual);
- U1 (E1E2 onto P1P2, eq. 12.3) = U2 (n times the strings from P1P2 to
  Q1Q2, eq. 12.4) = U3, the strings from Q1Q2 to E1E2 (eq. 12.9): the
  light leaving Q1Q2 as if from E1E2 is what a Lambertian E1E2 would send
  to Q1Q2.

The lenticulations: the inner one the Cartesian oval E -> Q (air into the
glass), the outer one the oval from P (in the glass) with a virtual focus at
E, n [P, X] - [X, E] = const (`_VirtualOval`).

**The march** (`march_shell`) goes around the emitter, from the top (the
axis, above E) toward E2's side and down: the direction is an angle about E,
not x. Each channel's étendue falls as it goes (the emitter seen at a
grazing angle), and the march stops below a share of the first channel's, or
past an angle from the axis (the shell's feet, toward the emitter's plane).
The light between the last channel and the emitter's plane leaves through the
shell's rim, not mixed: its share of the emitter's étendue is reported.

**The optic** (`ShellMixer`): the channels mirrored to E1's side, each
surface one spline edge, the junctions blended over ``blend_width`` as in
`kohler.KohlerLens` (`KW-CORE-06`), the rims straight. In 3D (Fig.
12.49-12.50) the lenticulations tile a dome; here it is the 2D section.
===============================================================================
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, ClassVar, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .base_prism import BasePrism
from .kohler import (KohlerChannel, KohlerError, KohlerMarch, _become_glass, _check_blend, _mid, _mirror_pt,
                     _newton, _nrm, _outline, _Oval, _pt, _sub, strings)
from .nonimaging_geometry import rfnrm
from .sms_chain import SMSPoint

if TYPE_CHECKING:
    from ...core.scene import Scene
    from ..symmetry import SymmetrySet

Point = Tuple[float, float]
Segment = Tuple[Point, Point]


class _VirtualOval(_Oval):
    """The oval from F (in glass of index n) whose refracted rays leave as if from the virtual focus G
    (in air): n [F, X] - [X, G] = S, between the rays from F through A and B (t in [0, 1], linear in
    the ray's angle). Eq. 12.8's surface."""

    def __init__(self, F: Point, n: float, G: Point, A: Point, B: Point) -> None:
        self.F, self.n1, self.G, self.n2 = F, n, G, 1.0
        self.S = n * math.dist(F, A) - math.dist(A, G)
        self.A, self.B = A, B
        a, b = _nrm(_sub(A, F)), _nrm(_sub(B, F))
        self.phi_a = math.atan2(a[1], a[0])
        self.dphi = math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])
        self._ra, self._rb = math.dist(F, A), math.dist(F, B)

    def point(self, t: float) -> Point:
        if t == 0.0:
            return self.A
        phi = self.phi_a + t * self.dphi
        u = (math.cos(phi), math.sin(phi))
        n, S = self.n1, self.S
        D = _sub(self.F, self.G)
        # |F + s u - G| = n s - S, squared: (n^2 - 1) s^2 - 2 (n S + u.D) s + S^2 - |D|^2 = 0
        a = n * n - 1.0
        b = -2.0 * (n * S + u[0] * D[0] + u[1] * D[1])
        c = S * S - (D[0] * D[0] + D[1] * D[1])
        disc = b * b - 4.0 * a * c
        if disc < 0.0:
            raise ValueError(f"the virtual oval has no point on the ray at {math.degrees(phi):.4g} degrees")
        r = math.sqrt(disc)
        roots = [s for s in ((-b + r) / (2 * a), (-b - r) / (2 * a)) if s > 0.0 and n * s - S >= 0.0]
        if not roots:
            raise ValueError(f"the virtual oval has no point on the ray at {math.degrees(phi):.4g} degrees")
        near = self._ra + t * (self._rb - self._ra)
        s = min(roots, key=lambda v: abs(v - near))
        return (self.F[0] + s * u[0], self.F[1] + s * u[1])

    def normal(self, t: float) -> Point:
        X = self.point(t)
        return _nrm(rfnrm(_nrm(_sub(X, self.F)), _nrm(_sub(X, self.G)), self.n1, 1.0))


def _angle(p: Point, centre: Point) -> float:
    """The angle of p about ``centre``, from straight up, clockwise positive (toward +x)."""
    return math.atan2(p[0] - centre[0], p[1] - centre[1])


def _equations(z: np.ndarray, E1: Point, E2: Point, n: float, P1: Point,
               Q1: Point) -> Tuple[np.ndarray, Tuple[float, float, float]]:
    """Eq. 12.1, 12.8 and U1 = U2 = U3 (eq. 12.3, 12.4, 12.9) at z = (P2x, P2y, Q2x, Q2y), the channel
    grown clockwise about E (from the top toward E2's side)."""
    d = math.dist
    P2, Q2 = (float(z[0]), float(z[1])), (float(z[2]), float(z[3]))
    E, P, Q = _mid(E1, E2), _mid(P1, P2), _mid(Q1, Q2)
    U1 = strings((E1, E2), (P1, P2))
    U2 = strings((P1, P2), (Q1, Q2), n)
    U3 = strings((Q1, Q2), (E1, E2))                    # eq. 12.9: [Q1,E2] + [Q2,E1] - [Q1,E1] - [Q2,E2]
    f = np.array([d(E, P1) + n * d(P1, Q) - d(E, P2) - n * d(P2, Q),
                  n * d(P, Q1) - d(Q1, E) - n * d(P, Q2) + d(Q2, E),
                  U1 - U2, U2 - U3])
    return f, (U1, U2, U3)


def _ovals(E1: Point, E2: Point, n: float, P1: Point, P2: Point, Q1: Point, Q2: Point) -> Tuple[_Oval, _Oval]:
    E, P, Q = _mid(E1, E2), _mid(P1, P2), _mid(Q1, Q2)
    return _Oval(E, 1.0, Q, n, P1, P2), _VirtualOval(P, n, E, Q1, Q2)


def _check_layout(E1: Point, E2: Point, n: float, P1: Point, Q1: Point) -> Point:
    if not n > 1.0:
        raise KohlerError(f"the shell's index n must exceed the air's 1, got {n}")
    if math.dist(E1, E2) == 0.0:
        raise KohlerError("the emitter's two ends coincide")
    E = _mid(E1, E2)
    if not (0.0 < math.dist(E, P1) < math.dist(E, Q1)):
        raise KohlerError("P1 (on the inner surface) lies between the emitter's middle and Q1 (on the outer)")
    return E


def shell_channel(emitter: Segment, p1: Point, q1: Point, n: float = 1.5, *,
                  guess: Optional[Sequence[float]] = None, min_etendue: float = 0.0, oval_points: int = 24,
                  tol: float = 1e-12) -> KohlerChannel:
    """One channel of a shell mixer (Chaves section 12.5, eq. 12.1, 12.8, 12.3, 12.4, 12.9): P2 and Q2
    from P1 and Q1, grown clockwise about the emitter's middle (from the top toward E2).

    Args:
        emitter: (E1, E2), E1 left of E2 seen from the shell: the integration area and, virtual, the
            receiver.
        p1, q1: The channel's given ends: P1 on the inner surface, Q1 on the outer.
        n: The shell's index.
        guess: A start (P2x, P2y, Q2x, Q2y); other starts are tried after it.
        min_etendue, oval_points, tol: As `kohler.kohler_channel`.

    Returns:
        A `KohlerChannel`: ``top`` the inner lenticulation (E onto Q), ``bottom`` the outer one (from
        P, as if from E), each as oval points with normals.

    Raises:
        KohlerError: No start gives a channel with positive étendue whose ends lie past P1 and Q1
            about E; the message says what each start found.
    """
    E1, E2, P1, Q1 = (_pt(p) for p in (*emitter, p1, q1))
    E = _check_layout(E1, E2, n, P1, Q1)
    scale = math.dist(E, Q1)
    args = (E1, E2, n, P1, Q1)
    starts: List[Sequence[float]] = [] if guess is None else [guess]
    for th in (0.2, 0.1, 0.4, 0.05, 0.025):            # P1 and Q1 turned about E by th radians
        c, s = math.cos(th), math.sin(th)

        def rot(p: Point) -> Point:
            x, y = p[0] - E[0], p[1] - E[1]
            return (E[0] + c * x + s * y, E[1] - s * x + c * y)
        starts.append((*rot(P1), *rot(Q1)))
    found = []
    floor = 1e-8 * scale
    for z0 in starts:
        z = _newton(z0, args, scale, tol * scale, equations=_equations)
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
        if _angle(P2, E) <= _angle(P1, E) or _angle(Q2, E) <= _angle(Q1, E):
            found.append("a folded channel (P2 or Q2 behind P1 or Q1 about E)")
            continue
        try:
            top_oval, bottom_oval = _ovals(E1, E2, n, P1, P2, Q1, Q2)
            top, bottom = top_oval.sample(0.0, 1.0, oval_points), bottom_oval.sample(0.0, 1.0, oval_points)
        except ValueError as exc:
            found.append(f"a lenticulation cannot be built ({exc})")
            continue
        return KohlerChannel(P1, P2, Q1, Q2, U1, U2, U3, float(np.max(np.abs(f))), tuple(top), tuple(bottom))
    raise KohlerError(f"no shell-mixer channel from P1 = {P1}, Q1 = {Q1}: the starts found " + "; ".join(found))


def march_shell(emitter: Segment, p0: Point, q0: Point, n: float = 1.5, *, min_share: float = 0.1,
                max_angle_deg: float = 80.0, max_channels: int = 60, oval_points: int = 24,
                tol: float = 1e-12) -> KohlerMarch:
    """The shell mixer's channels (Fig. 12.48) from P0 and Q0 above the emitter's middle, marched
    clockwise about it (toward E2's side), each starting where the last ended.

    Args:
        emitter, n, oval_points, tol: As `shell_channel`.
        p0, q0: The first channel's ends on the axis: P0 on the inner surface, Q0 on the outer.
        min_share: The march stops before a channel below this share of the first's étendue.
        max_angle_deg: ... or one whose P2 or Q2 lies farther than this from the axis about E.
        max_channels: A bound on the channels.

    Raises:
        KohlerError: The first channel cannot be built.
    """
    E1, E2 = _pt(emitter[0]), _pt(emitter[1])
    E = _mid(E1, E2)
    first = shell_channel((E1, E2), p0, q0, n, oval_points=oval_points, tol=tol)
    limit = math.radians(max_angle_deg)
    if max(_angle(first.p2, E), _angle(first.q2, E)) > limit:
        raise KohlerError(f"the first channel already reaches past {max_angle_deg} degrees from the axis")
    channels = [first]
    floor = min_share * first.etendue
    stopped, detail = "max_channels", f"{max_channels} channels"
    while len(channels) < max_channels:
        last = channels[-1]
        z = np.array([*last.p2, *last.q2])
        nxt = z + (z - np.array([*last.p1, *last.q1]))
        try:
            ch = shell_channel((E1, E2), last.p2, last.q2, n, guess=nxt, min_etendue=floor,
                               oval_points=oval_points, tol=tol)
        except KohlerError as exc:
            stopped = "min_share" if ("trivial" in str(exc) or "U = " in str(exc)) else "no_root"
            detail = f"no channel above {min_share:.3g} of the first's étendue ({floor:.4g}): {exc}"
            break
        if max(_angle(ch.p2, E), _angle(ch.q2, E)) > limit:
            stopped, detail = "angle", f"the next channel would reach past {max_angle_deg} degrees from the axis"
            break
        channels.append(ch)
    return KohlerMarch(tuple(channels), stopped, detail, sum(c.etendue for c in channels))


class ShellMixer(BasePrism):
    """
    A shell mixer (Chaves section 12.5, Fig. 12.46-12.50), its 2D section: a shell of glass over the
    emitter E1E2 whose inner and outer surfaces are Köhler channels (`march_shell`), mirrored about
    the emitter's bisector. Light from any point of E1E2 leaves the channels appearing to come from
    all of it.

    Each surface is one spline edge through every lenticulation's exact oval points, the junctions
    (the axis among them) blended over ``blend_width`` (`KW-CORE-06`); the rims, from the last
    channels' ends, straight.

    Args:
        scene: The scene.
        e1, e2: The emitter's ends, level, E1 left of E2; the shell is above it.
        p0, q0: The first channel's ends on the emitter's bisector: P0 on the inner surface, Q0 on the
            outer, above P0.
        blend_width: w, the width over which two lenticulations are joined (a tool radius; positive).
        n: The shell's index.
        min_share, max_angle_deg, max_channels, oval_points: As `march_shell`.
        name: The element's name.
        partial_reflect: Fresnel reflection at the surfaces.

    Attributes:
        march: The channels on E2's side, from the axis (`march_shell`).
        etendue: The channels' étendue, both sides.
        emitter_etendue: The emitter's 2D étendue into the half-plane above it, 2 [E1, E2].
        junctions: Per surface (``"inner"``, ``"outer"``), the junction points from E1's side to E2's.

    Raises:
        KohlerError: A layout that is not as described, a first channel that cannot be built, a blend
            too wide for a lenticulation or one that would fold.

    Reference:
        Chaves, J., Introduction to Nonimaging Optics, 2nd ed., CRC Press, Ch. 12 "Köhler Optics and
        Color-Mixing", section 12.5, eq. 12.8-12.9, Figures 12.46-12.50.
    """

    _edge_roles: ClassVar[List[Tuple[str, str]]] = []
    _vertex_roles: ClassVar[List[Tuple[str, str]]] = []
    _apex_vertex_index: ClassVar[Optional[int]] = None
    _supports_refinement: ClassVar[bool] = False
    type = 'ShellMixer'
    placement_points = ('e1', 'e2', 'p0', 'q0')

    def __init__(self, scene: 'Scene', e1: Point, e2: Point, p0: Point, q0: Point, blend_width: float,
                 n: float = 1.5, min_share: float = 0.1, max_angle_deg: float = 80.0, max_channels: int = 60,
                 oval_points: int = 24, name: Optional[str] = None, partial_reflect: bool = True) -> None:
        e1, e2, p0, q0 = (_pt(p) for p in (e1, e2, p0, q0))
        self.e1, self.e2, self.p0, self.q0 = e1, e2, p0, q0
        x0 = 0.5 * (e1[0] + e2[0])
        tol = 1e-9 * max(1.0, math.dist(e1, q0))
        if abs(e1[1] - e2[1]) > tol or not e1[0] < e2[0] or abs(p0[0] - x0) > tol or abs(q0[0] - x0) > tol:
            raise KohlerError("ShellMixer: E1E2 level, left to right, with P0 and Q0 on its bisector")
        if not q0[1] > p0[1] > e1[1]:
            raise KohlerError("ShellMixer: P0 above the emitter, Q0 above P0")
        if not blend_width > 0.0:
            raise KohlerError(f"blend_width must be positive, got {blend_width}")
        self.axis_x, self.n_lens, self.blend_width = x0, float(n), float(blend_width)
        y0 = e1[1]
        loc = lambda p: (p[0] - x0, p[1] - y0)        # noqa: E731 -- the scene's frame to the shell's
        E1, E2, P0, Q0 = (loc(p) for p in (e1, e2, p0, q0))
        self.march = march_shell((E1, E2), P0, Q0, n, min_share=min_share, max_angle_deg=max_angle_deg,
                                 max_channels=max_channels, oval_points=oval_points)
        self.etendue = 2.0 * self.march.etendue
        self.emitter_etendue = 2.0 * math.dist(E1, E2)
        inner_r, outer_r = self._surfaces(E1, E2, oval_points)
        inner = [_mirror_pt(q) for q in reversed(inner_r)] + inner_r      # E1's side -> E2's
        outer = [_mirror_pt(q) for q in reversed(outer_r)] + outer_r
        back = lambda p: (p[0] + x0, p[1] + y0)       # noqa: E731
        ch = self.march.channels
        jp, jq = [c.p1 for c in ch] + [ch[-1].p2], [c.q1 for c in ch] + [ch[-1].q2]
        self.junctions = {
            "inner": [back(p) for p in [(-p[0], p[1]) for p in reversed(jp[1:])] + jp],
            "outer": [back(p) for p in [(-p[0], p[1]) for p in reversed(jq[1:])] + jq],
        }

        def moved(q: SMSPoint) -> SMSPoint:
            return SMSPoint(back(q.p), q.n)
        inner, outer = [moved(q) for q in inner], [moved(q) for q in outer]
        path, vertices = _outline(outer, inner)        # the outer surface above, the inner below
        _become_glass(self, scene, n, path, vertices, inner, outer, name, partial_reflect)

    def _surfaces(self, E1: Point, E2: Point, oval_points: int) -> Tuple[List[SMSPoint], List[SMSPoint]]:
        """E2's half of the inner and the outer surface, from the axis outward: each lenticulation's
        oval between its cuts, a blend's half-width from each junction (the last one's outer end
        uncut)."""
        n, w = self.n_lens, self.blend_width
        ch = self.march.channels
        ovals = [_ovals(E1, E2, n, c.p1, c.p2, c.q1, c.q2) for c in ch]
        surfaces: Tuple[List[SMSPoint], List[SMSPoint]] = ([], [])
        ends: List[List[Tuple[SMSPoint, SMSPoint]]] = [[], []]
        for k, pair in enumerate(ovals):
            for s, oval in enumerate(pair):
                name = ("inner", "outer")[s]
                length = math.dist(oval.A, oval.point(1.0))
                outer_cut = 0.5 * w if k + 1 < len(ch) else 0.0
                if 0.5 * w + outer_cut >= length:
                    raise KohlerError(f"blend_width {w:.4g} is too wide for channel {k + 1}'s {name} "
                                      f"lenticulation ({length:.4g} long)")
                t0 = oval.cut(False, 0.5 * w)
                t1 = oval.cut(True, outer_cut) if outer_cut > 0.0 else 1.0
                pts = oval.sample(t0, t1, oval_points)
                ends[s].append((pts[0], pts[-1]))
                surfaces[s].extend(pts)
        for s, name in enumerate(("inner", "outer")):
            _check_blend(_mirror_pt(ends[s][0][0]), ends[s][0][0], name, 0)
            for k in range(1, len(ch)):
                _check_blend(ends[s][k - 1][1], ends[s][k][0], name, k)
        return surfaces

    def report(self) -> Dict[str, Any]:
        """The shell in numbers (JSON-ready): per channel its ends and étendues, why the march stopped,
        and the channels' étendue against the emitter's (the rest leaves through the rims, unmixed)."""
        return {"channels": [c.as_dict() | {"top": None, "bottom": None} for c in self.march.channels],
                "stopped": self.march.stopped, "detail": self.march.detail, "etendue": self.etendue,
                "emitter_etendue": self.emitter_etendue, "share_of_emitter": self.etendue / self.emitter_etendue,
                "blend_width": self.blend_width}

    def symmetry(self) -> "SymmetrySet":
        """The mirror symmetry the construction makes (`C-SYM-01`), about the emitter's bisector.

        Raises:
            SymmetryError: The shell has no name.
        """
        from ..symmetry import bisector, mirrored_glass  # noqa: PLC0415
        return mirrored_glass(self, bisector(self.e1, self.e2), point_pairs=(("KT", "KT"), ("KB", "KB")),
                              edge_pairs=(("KT", "KT"), ("KB", "KB")))


__all__ = ["ShellMixer", "march_shell", "shell_channel"]
