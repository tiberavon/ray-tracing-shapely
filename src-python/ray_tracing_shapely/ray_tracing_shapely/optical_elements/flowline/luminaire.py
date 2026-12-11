"""
Python-specific module: edge-ray luminaires for a uniformly lit distant plane (Chaves ch. 8, Examples 8.1-8.3)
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
PYTHON-SPECIFIC MODULE: edge-ray luminaires
===============================================================================
Chaves, Introduction to Nonimaging Optics, Secs. 8.3-8.5 and Examples 8.1-8.3.
A source OQ of width s (Lambertian, emitting upwards) and a mirror on each
side; each mirror is designed so that the source and its image on the mirror
together give the intensity I(θ) = s / cos²θ, which lights a distant plane
evenly, for |θ| up to θ_m. θ is a ray's angle from the vertical, positive to
the left (the book's convention: a ray at θ goes along (-sin θ, cos θ)). With the
edge O whose rays the mirror reflects, at R0 = O + r0 (sin φ0, -cos φ0)
(φ0 measured from (0, -1)):

    p(θ) = -s / cos²θ + r0 sin(φ0 - θ) + s cos θ,     P = ∫ p
    C_m  = P(0) - p(0) / tan(φ0 / 2)
    α(θ) = atan(p / (P - C_m))
    R(θ) = O + p / sin 2α · (sin(2α + θ), -cos(2α + θ))

with the ray from O leaving R0 vertically (θ0 = 0). The right mirror is
designed, the left is its image:

- **far-edge converging** (8.1): O is the far edge (-s/2, 0); θ runs from 0
  down to θ_m < 0, the mirror sending the light across the axis; it ends at
  R_m on the line Q R0, beyond which it would shade the source (eq. 8.87).
- **near-edge diverging** (8.2): O is the near edge (s/2, 0); θ runs up to
  θ_m > 0 and the mirror ends on the source's line, where 2α + θ = π/2
  (eq. 8.96).

**The tubular source** (8.3): a tube of radius a and, under it, an involute
of the tube out to ±(π/2 + μ), its ends Q and O; seen from above the tube
and the involute are a source OQ. The right mirror starts at R0 as a
far-edge converging luminaire for OQ (eqs. 8.99-8.104) down to R1, where
the line from O along (cos(π/2 - μ), sin(π/2 - μ)), tangent to the tube,
meets it (eq. 8.105); from there it sees the tube itself and is the
tube's far-edge luminaire, α solved from eq. 8.111, the points from
eqs. 8.112-8.113, down to θ_m.

At θ = 0 the mirror's image of the source has no width, so the on-axis
intensity is the bare source's, s: these luminaires make the light even,
they do not concentrate it. The share of the source's light within ±θ_m is
2 s tan θ_m over its 2 s (2D), **tan θ_m**, whatever the design.

The mirrors are `SplineMirror` s through the design's points with the
design's normals (the bisector of the incoming and the outgoing ray).
``position`` is the source's centre (the tube's); the light goes up (+y).
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from ..mirrors.spline import SplineMirror
from .base import FlowLineMirrors, position_of, positive

XY = Tuple[float, float]

EDGES = ("far", "near")


def _root(f: Callable[[float], float], lo: float, hi: float, steps: int = 400) -> Optional[float]:
    """The first root of f between lo and hi (scanned in ``steps``, then bisected), or None."""
    xs = [lo + (hi - lo) * k / steps for k in range(steps + 1)]
    prev = f(xs[0])
    for k in range(1, len(xs)):
        cur = f(xs[k])
        if math.isfinite(prev) and math.isfinite(cur) and (prev == 0.0 or prev * cur < 0.0):
            a, b, fa = xs[k - 1], xs[k], prev
            for _ in range(100):
                m = 0.5 * (a + b)
                fm = f(m)
                if fa * fm <= 0.0:
                    b = m
                else:
                    a, fa = m, fm
            return 0.5 * (a + b)
        prev = cur
    return None


class EdgeDesign:
    """The far-edge mirror equations for a flat source of width ``s``: the edge ``O`` it reflects, the start
    ``R0`` (eqs. 8.81-8.86), in the source's frame.

    Attributes:
        r0, phi0: [R0, O] and ang(R0 - O, (0, -1)) in radians.
        C_m: The integration constant, with θ0 = 0.
    """

    def __init__(self, s: float, O: XY, R0: XY) -> None:
        self.s, self.O, self.R0 = s, O, R0
        dx, dy = R0[0] - O[0], R0[1] - O[1]
        self.r0 = math.hypot(dx, dy)
        self.phi0 = math.atan2(dy, dx) + 0.5 * math.pi
        self.C_m = self.P(0.0) - self.p(0.0) / math.tan(0.5 * self.phi0)

    def p(self, t: float) -> float:
        return -self.s / math.cos(t) ** 2 + self.r0 * math.sin(self.phi0 - t) + self.s * math.cos(t)

    def P(self, t: float) -> float:
        return -self.s * math.tan(t) + self.r0 * math.cos(t - self.phi0) + self.s * math.sin(t)

    def alpha(self, t: float) -> float:
        return math.atan2(self.p(t), self.P(t) - self.C_m)

    def point(self, t: float) -> XY:
        a = self.alpha(t)
        r = self.p(t) / math.sin(2 * a)
        e = 2 * a + t
        return self.O[0] + r * math.sin(e), self.O[1] - r * math.cos(e)

    def normal(self, t: float) -> XY:
        """The mirror's normal at R(θ): the outgoing ray's direction (-sin θ, cos θ) (the book's θ, positive to
        the left) less the incoming (sin e, -cos e), e = 2α + θ."""
        e = 2 * self.alpha(t) + t
        return -math.sin(t) - math.sin(e), math.cos(t) + math.cos(e)


def _check_angles(ts: Sequence[float], design: Any) -> None:
    for t in ts:
        p = design.p(t)
        if not (math.isfinite(p) and p > 0.0):
            raise ValueError("this start gives no mirror: the design's p(θ) is not positive along it")


class EdgeRayLuminaire(FlowLineMirrors):
    """A far-edge converging (Example 8.1) or near-edge diverging (Example 8.2) luminaire for a flat source.

    Args:
        scene: The scene its mirrors go into.
        source_width: s, the source OQ, centred on ``position``.
        start: R0, where the right mirror starts, from the source's centre (x > s / 2, y > 0).
        edge: ``"far"`` (8.1: the mirror reflects the far edge's rays, θ down to θ_m < 0, converging) or
            ``"near"`` (8.2: the near edge's, θ up to θ_m > 0, diverging).
        samples: The points each mirror's spline goes through.
        position: The source's centre.
        name: The element's name; its mirrors are ``left`` and ``right``.

    Attributes:
        theta_m_deg: θ_m, the edge of the even pattern (negative for the far edge).
        x_m: Far edge: where R_m is along Q R0 (eq. 8.87); None for the near edge.
        end: R_m, where the right mirror ends (scene coordinates); ``top`` R0's height.
        r0, phi0_deg, C_m: The design's constants (eqs. 8.81, 8.84).
        exit_width: The opening between the two mirrors' tops, 2 × R0's x.

    Raises:
        ValueError: A source that is not positive, an unknown edge, a start that is not to the right of the
            source and above it, or one from which the design does not close.
    """

    type = 'EdgeRayLuminaire'

    def __init__(self, scene: Any, source_width: float, start: Sequence[float], edge: str = "far",
                 samples: int = 41, position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        s = positive(source_width, "source_width")
        if edge not in EDGES:
            raise ValueError(f"edge is one of {EDGES}, got {edge!r}")
        R0 = position_of(start)
        if not (R0[0] > 0.5 * s and R0[1] > 0.0):
            raise ValueError(f"start must be right of the source and above it (x > {0.5 * s:g}, y > 0), got {R0}")
        n = int(samples)
        if n != samples or n < 3:
            raise ValueError(f"samples must be a whole number of at least 3, got {samples!r}")
        self.source_width, self.start, self.edge, self.samples = s, R0, edge, n
        self.position = position_of(position)
        O = (-0.5 * s, 0.0) if edge == "far" else (0.5 * s, 0.0)
        d = EdgeDesign(s, O, R0)
        self.design = d
        self.r0, self.phi0_deg, self.C_m = d.r0, math.degrees(d.phi0), d.C_m
        Q = (0.5 * s, 0.0)
        if edge == "far":
            u = (R0[0] - Q[0], R0[1] - Q[1])

            def closes(t: float) -> float:
                x, y = d.point(t)
                return (x - Q[0]) * u[1] - (y - Q[1]) * u[0]
            tm = _root(closes, -1e-6, -0.5 * math.pi + 1e-3)
        else:
            tm = _root(lambda t: 2 * d.alpha(t) + t - 0.5 * math.pi, 1e-9, 0.5 * math.pi - 1e-3)
        if tm is None:
            raise ValueError(f"from start {R0} the {edge}-edge mirror does not close (no θ_m found)")
        ts = [tm * k / (n - 1) for k in range(n)]
        _check_angles(ts, d)
        self.theta_m_deg = math.degrees(tm)
        pts = [d.point(t) for t in ts]
        if edge == "far":
            u = (R0[0] - Q[0], R0[1] - Q[1])
            self.x_m: Optional[float] = (((pts[-1][0] - Q[0]) * u[0] + (pts[-1][1] - Q[1]) * u[1])
                                         / (u[0] ** 2 + u[1] ** 2))
        else:
            self.x_m = None
        nrm = [d.normal(t) for t in ts]
        self.profile: List[XY] = pts            # the right mirror, R0 to R_m, in the source's frame
        px, py = self.position
        right = SplineMirror(scene, [(px + x, py + y) for x, y in pts], nrm, name="right")
        left = SplineMirror(scene, [(px - x, py + y) for x, y in pts], [(-a, b) for a, b in nrm], name="left")
        for m in (left, right):
            m._built_inside = self
        self.mirrors = [left, right]
        self.end: XY = (px + pts[-1][0], py + pts[-1][1])
        self.top = py + R0[1]
        self.exit_width = 2.0 * R0[0]
        self.name = name

    def places(self) -> Dict[str, Any]:
        """Its ``source`` and its ``opening`` (`optical_elements.places`)."""
        from ..places import Place  # noqa: PLC0415
        return {"source": Place(self.position, (0.0, 1.0), self.source_width),
                "opening": Place((self.position[0], self.top), (0.0, 1.0), self.exit_width)}

    @property
    def theta_m(self) -> float:
        """|θ_m| in radians."""
        return abs(math.radians(self.theta_m_deg))

    def intensity(self, theta_deg: float) -> float:
        """The designed intensity (the source's luminance 1, 2D): s / cos²θ within ±θ_m, the source's s cos θ
        beyond (the mirror does not shape it there)."""
        t = math.radians(theta_deg)
        return self.source_width / math.cos(t) ** 2 if abs(t) <= self.theta_m else self.source_width * math.cos(t)

    def designed_share(self) -> float:
        """The share of the source's light within ±θ_m (2D): 2 s tan θ_m over 2 s, tan θ_m."""
        return math.tan(self.theta_m)

    @staticmethod
    def start_for_half_angle(source_width: float, half_angle_deg: float, height: float) -> XY:
        """The far-edge start R0 = (x, ``height``) whose mirror ends the even pattern at ±``half_angle_deg``: x
        solved (one family of starts gives one θ_m; this picks the one at the given height).

        Raises:
            ValueError: No start at this height gives that angle.
        """
        from ...core.scene import Scene  # noqa: PLC0415
        s, h = positive(source_width, "source_width"), positive(height, "height")
        want = positive(half_angle_deg, "half_angle_deg")

        def miss(x: float) -> float:
            try:
                return abs(EdgeRayLuminaire(Scene(), s, (x, h), "far", samples=3).theta_m_deg) - want
            except ValueError:
                return math.nan
        x = _root(miss, 0.5 * s * (1 + 1e-6), 0.5 * s + 4 * h, steps=200)
        if x is None:
            raise ValueError(f"no far-edge start at height {h:g} ends the pattern at ±{want:g} deg")
        return x, h


class TubeDesign:
    """The tube's far-edge mirror below R1 (eqs. 8.106-8.113): radius ``a``, the apparent source's width ``s``
    ([O, Q]), the start R0, and the first part's end R1 at θ1."""

    def __init__(self, a: float, s: float, R0: XY, R1: XY, O: XY, theta1: float) -> None:
        self.a, self.s = a, s
        D, b = math.hypot(*R0), math.atan2(R0[1], R0[0])
        g = math.acos(a / D)
        self.P0 = (a * math.cos(b + g), a * math.sin(b + g))          # the tangent point seen from R0, left
        dx, dy = R0[0] - self.P0[0], R0[1] - self.P0[1]
        self.r0, self.phi0 = math.hypot(dx, dy), math.atan2(dy, dx) + 0.5 * math.pi
        self.phi1 = math.atan2(R1[1] - O[1], R1[0] - O[0]) + 0.5 * math.pi
        c = 1.0 / math.tan(0.5 * (self.phi1 - theta1))
        self.C_m = self.P(theta1) - c * (self.p(theta1) - 2 * a) - 2 * a * math.atan(c)

    def p(self, t: float) -> float:
        a, s = self.a, self.s
        return (a + a * math.cos(t - self.phi0) - self.r0 * math.sin(t - self.phi0) + s * math.cos(t)
                - s / math.cos(t) ** 2)

    def P(self, t: float) -> float:
        a, s, r0, f = self.a, self.s, self.r0, self.phi0
        return (a * t + math.cos(t) * (r0 * math.cos(f) - a * math.sin(f))
                + math.sin(t) * (s + a * math.cos(f) + r0 * math.sin(f)) - s * math.tan(t))

    def alpha(self, t: float) -> float:
        """α from eq. 8.111, C_m = P - cot α (p - 2a) - 2a atan(cot α), solved in (0, π/2)."""
        a, p, P = self.a, self.p(t), self.P(t)
        f = lambda A: P - (p - 2 * a) / math.tan(A) - 2 * a * math.atan(1.0 / math.tan(A)) - self.C_m  # noqa: E731
        A = _root(f, 1e-4, 0.5 * math.pi - 1e-4, steps=200)
        if A is None:
            raise ValueError(f"the tube's mirror equation has no solution at θ = {math.degrees(t):.3f} deg")
        return A

    def point(self, t: float) -> XY:
        A = self.alpha(t)
        r = self.p(t) / math.sin(2 * A) - self.a / math.tan(A)
        e = 2 * A + t
        return self.a * math.cos(e) + r * math.sin(e), self.a * math.sin(e) - r * math.cos(e)

    def normal(self, t: float) -> XY:
        e = 2 * self.alpha(t) + t
        return -math.sin(t) - math.sin(e), math.cos(t) + math.cos(e)


def involute(a: float, xi: float) -> XY:
    """The tube's involute (eq. 8.97): a (cos(ξ - π/2), sin(ξ - π/2)) + ξ a (cos(ξ - π), sin(ξ - π))."""
    return (a * math.cos(xi - 0.5 * math.pi) + xi * a * math.cos(xi - math.pi),
            a * math.sin(xi - 0.5 * math.pi) + xi * a * math.sin(xi - math.pi))


class TubularLuminaire(FlowLineMirrors):
    """A far-edge converging luminaire for a tubular source (Example 8.3): an involute under the tube, then a
    mirror on each side designed first for the apparent source OQ, then for the tube itself.

    Args:
        scene: The scene its mirrors go into.
        radius: a, the tube's.
        start: R0, where the right mirror starts, from the tube's centre.
        mu_deg: μ, how far round the involute goes: ξ up to ±(90 + μ) degrees.
        theta_m_deg: θ_m (negative), where the mirror ends.
        samples: The points each part's spline goes through.
        position: The tube's centre.
        name: The element's name; its mirrors are ``involute_left``, ``involute_right``, ``left`` and ``right``.

    Attributes:
        Q, O: The involute's ends (right, left), in the tube's frame; ``source_width`` [O, Q].
        R1, theta1_deg, d1: Where the first part ends (eq. 8.105).
        C_m1, C_m2: Each part's constant (eqs. 8.102, 8.110); ``P0`` the tangent point (Fig. 8.62).
        end: R_m (scene coordinates); ``gap`` its distance from Q, the opening the book leaves there.
        exit_width: 2 × R0's x; ``top`` R0's height.

    Raises:
        ValueError: A radius that is not positive, μ outside (0, 90), a θ_m that is not below θ1, a start the
            design does not reach from.
    """

    type = 'TubularLuminaire'

    def __init__(self, scene: Any, radius: float, start: Sequence[float], mu_deg: float = 75.0,
                 theta_m_deg: float = -31.0, samples: int = 41, position: Sequence[float] = (0.0, 0.0),
                 name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        a = positive(radius, "radius")
        mu = float(mu_deg)
        if not (math.isfinite(mu) and 0.0 < mu < 90.0):
            raise ValueError(f"mu_deg must be in (0, 90), got {mu_deg!r}")
        n = int(samples)
        if n != samples or n < 3:
            raise ValueError(f"samples must be a whole number of at least 3, got {samples!r}")
        R0 = position_of(start)
        self.radius, self.start, self.mu_deg, self.samples = a, R0, mu, n
        self.position = position_of(position)
        xe = 0.5 * math.pi + math.radians(mu)
        self.Q = involute(a, xe)
        self.O = (-self.Q[0], self.Q[1])
        s = math.dist(self.O, self.Q)
        self.source_width = s
        if not (R0[0] > self.Q[0] and R0[1] > self.Q[1]):
            raise ValueError(f"start must be right of the involute's end and above it, got {R0}")
        d1 = EdgeDesign(s, self.O, R0)
        v = (math.cos(0.5 * math.pi - math.radians(mu)), math.sin(0.5 * math.pi - math.radians(mu)))

        def on_tangent(t: float) -> float:
            x, y = d1.point(t)
            return (x - self.O[0]) * v[1] - (y - self.O[1]) * v[0]
        t1 = _root(on_tangent, -1e-6, -0.5 * math.pi + 1e-3)
        if t1 is None:
            raise ValueError(f"from start {R0} the mirror never meets the tube's tangent from O")
        tm = math.radians(float(theta_m_deg))
        if not tm < t1:
            raise ValueError(f"theta_m_deg must be below θ1 = {math.degrees(t1):.3f} deg, got {theta_m_deg!r}")
        self.theta_m_deg = float(theta_m_deg)
        self.R1 = d1.point(t1)
        self.theta1_deg, self.d1 = math.degrees(t1), math.dist(self.O, self.R1)
        d2 = TubeDesign(a, s, R0, self.R1, self.O, t1)
        self.design1, self.design2 = d1, d2
        self.C_m1, self.C_m2, self.P0 = d1.C_m, d2.C_m, d2.P0
        ts1 = [t1 * k / (n - 1) for k in range(n)]
        ts2 = [t1 + (tm - t1) * k / (n - 1) for k in range(1, n)]
        _check_angles(ts1, d1)
        pts = [d1.point(t) for t in ts1] + [d2.point(t) for t in ts2]
        nrm = [d1.normal(t) for t in ts1] + [d2.normal(t) for t in ts2]
        self.profile: List[XY] = pts
        xis = [xe * k / (n - 1) for k in range(n)]
        inv = [involute(a, x) for x in xis]
        inv_n = [(math.cos(x - math.pi), math.sin(x - math.pi)) for x in xis]   # along the unwound string
        self.involute_profile: List[XY] = inv
        px, py = self.position

        def at(p: XY, side: int = 1) -> XY:
            return px + side * p[0], py + p[1]
        mirrors = [
            SplineMirror(scene, [at(p, -1) for p in inv], [(-a_, b_) for a_, b_ in inv_n], name="involute_left"),
            SplineMirror(scene, [at(p) for p in inv], inv_n, name="involute_right"),
            SplineMirror(scene, [at(p, -1) for p in pts], [(-a_, b_) for a_, b_ in nrm], name="left"),
            SplineMirror(scene, [at(p) for p in pts], nrm, name="right"),
        ]
        for m in mirrors:
            m._built_inside = self
        self.mirrors = mirrors
        self.end: XY = at(pts[-1])
        self.gap = math.dist(pts[-1], self.Q)
        self.top = py + R0[1]
        self.exit_width = 2.0 * R0[0]
        self.name = name

    def places(self) -> Dict[str, Any]:
        """Its ``source`` and its ``opening`` (`optical_elements.places`)."""
        from ..places import Place  # noqa: PLC0415
        return {"source": Place(self.position, (0.0, 1.0), 2.0 * self.radius),
                "opening": Place((self.position[0], self.top), (0.0, 1.0), self.exit_width)}

    @property
    def name(self) -> Optional[str]:
        return self._name

    @name.setter
    def name(self, value: Optional[str]) -> None:
        """The element's name; its mirrors are ``<name>_involute_left``, ``<name>_involute_right``,
        ``<name>_left`` and ``<name>_right``."""
        self._name = value
        for mirror, part in zip(getattr(self, "mirrors", ()), ("involute_left", "involute_right", "left", "right")):
            mirror.name = f"{value}_{part}" if value else part

    def designed_share(self) -> float:
        """The share of the tube's light within ±θ_m (2D): 2 s tan θ_m over the tube's 2 × 2πa."""
        return self.source_width * math.tan(abs(math.radians(self.theta_m_deg))) / (2 * math.pi * self.radius)

    def symmetry(self) -> Any:
        """The mirror symmetry about the vertical through the tube's centre: the right parts are the left
        ones' images."""
        from ..symmetry import axis_line, mirrored_pair  # noqa: PLC0415
        il, ir, left, right = self.mirrors
        return mirrored_pair(self, left, right, axis_line(tuple(self.position), (0.0, 1.0)))

    def design_field(self) -> Optional[Dict[str, Any]]:
        return None


__all__ = ["EdgeRayLuminaire", "TubularLuminaire", "EdgeDesign", "TubeDesign", "involute"]
