"""
Python-specific module: thin edge -- an RR SMS lens whose two surfaces meet at its edges (Chaves section 9.3)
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
PYTHON-SPECIFIC MODULE: thin edge
===============================================================================
An RR lens grown from a seed in its middle ends in a thick rim, and is not
the same lens with the light reversed: the light from R1 that crosses the
last stretch of the bottom (P3P5 in Chaves Fig. 9.19) is not sent to E2,
nor E1's light through the last stretch of the top (Q3Q5) to R2. Continued
toward the rim, the chains' steps shrink and that stretch with them
(Fig. 9.20): the étendue from the emitter to the top's aperture approaches
the étendue from the bottom's aperture to the receiver (`aperture_etendues`).

The other way (Fig. 9.21-9.23) starts both surfaces from one point, the
thin edge X, where the glass has no thickness:

- **The edge.** The rays through X do not enter the glass, so the optical
  paths w2 -> X -> R1 and w1 -> X -> R2 are those of straight lines; for a
  lens that is its own mirror image they must be equal (eq. 9.19), which
  puts X on a curve e (`edge_point`). For flat input wavefronts and point
  receivers e is an ellipse (eq. 9.29, `edge_ellipse`).
- **The wedge at X.** Near X the lens is a thin prism of two flat faces.
  Its bottom normal n_B (angle alpha) is unknown: R1's ray at X, refracted
  by it, gives the ray in the glass; the top normal n_T is the one that
  sends that ray to w2. Then w1's ray at X through both faces must leave
  toward R2: alpha is the root of that miss (`edge_normals`).
- **Skinning.** A point X1 a small distance delta from X on the bottom
  (flat, n_B), an output ray through it (traced back) to X2 on the top, an
  input ray at X2 to X3 on the bottom, the pair that runs inward (Fig.
  9.23a has R1 and w1 at a left edge): the stretch X1X3 is taken flat and seeds one chain per
  point, which runs toward the axis. The half is mirrored.

A front is a point or a flat wavefront (`sms_adjust.Front`).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .nonimaging_geometry import rfr
from .sms_adjust import Front
from .sms_chain import SMSPoint, _orient_toward_travel, _resolve_new_normal, grow_sms_chains, sms_chain_step

Point = Tuple[float, float]


#: How far from curve e (relative S_A - S_B) a given edge may be: a sampled front's path is a spline's, good to
#: about 1e-8.
EDGE_TOL = 1e-6


class ThinEdgeError(ValueError):
    """A thin-edge design with no solution, with the reason."""


def _nrm(v: Point) -> Point:
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _bisect(f, a: float, b: float, fa: float, tol: float = 1e-15) -> float:
    for _ in range(200):
        m = 0.5 * (a + b)
        fm = f(m)
        if fm == 0.0 or b - a < tol:
            return m
        if (fm > 0) == (fa > 0):
            a, fa = m, fm
        else:
            b = m
    return 0.5 * (a + b)


def path_difference(X: Point, w1: Front, w2: Front, r1: Front, r2: Front) -> float:
    """S_A - S_B through X along straight lines: w2 -> X -> R1 less w1 -> X -> R2 (eq. 9.19 is its zero)."""
    return (w2.path_from(X) + r1.path_to(X)) - (w1.path_from(X) + r2.path_to(X))


def edge_point(x: float, w1: Front, w2: Front, r1: Front, r2: Front, y_range: Tuple[float, float],
               samples: int = 400) -> Point:
    """The point of curve e (eq. 9.19) at abscissa ``x``, between the heights ``y_range``: where the straight
    paths w2 -> X -> R1 and w1 -> X -> R2 are equal. The root nearest the top of the range is taken (the
    edge faces the input).

    Raises:
        ThinEdgeError: No root in the range.
    """
    lo, hi = y_range
    ys = [hi - (hi - lo) * k / samples for k in range(samples + 1)]
    f = lambda y: path_difference((x, y), w1, w2, r1, r2)  # noqa: E731
    prev = f(ys[0])
    for a, b in zip(ys, ys[1:]):
        fb = f(b)
        if prev == 0.0:
            return (x, a)
        if (prev > 0) != (fb > 0):
            return (x, _bisect(f, b, a, fb))
        prev = fb
    raise ThinEdgeError(f"edge_point: no point of curve e at x = {x:.6g} between y = {lo:.6g} and {hi:.6g}")


def edge_ellipse(f: float, theta_deg: float) -> Tuple[float, float]:
    """Curve e for flat inputs at +-theta and point receivers a distance f apart (eq. 9.26-9.28): the
    ellipse's semi-axes (a, b) = (f / (2 sin theta), f / (2 tan theta)), centred on the receiver's middle."""
    t = math.radians(theta_deg)
    return f / (2.0 * math.sin(t)), f / (2.0 * math.tan(t))


def _in_dir(w: Front, P: Point) -> Point:
    """The direction of the input front's light arriving at P."""
    s = w.source_in(P)
    return _nrm((P[0] - s[0], P[1] - s[1]))


def _wedge(X: Point, alpha: float, w1: Front, w2: Front, r1: Front, r2: Front, n: float,
           out_dirs: Optional[Tuple[Point, Point]] = None):
    """For a bottom normal at angle ``alpha`` (from the downward vertical): the top normal that sends R1's ray
    through X to w2, and the signed miss (radians) of w1's ray through both faces against R2's direction."""
    n_B = (math.sin(alpha), -math.cos(alpha))
    if out_dirs is None:
        out_dirs = (r1.forward().direction(X), r2.forward().direction(X))
    v1 = (-out_dirs[0][0], -out_dirs[0][1])                                 # R1's ray, traced back, going up through the bottom
    v2 = rfr((-v1[0], -v1[1]), _orient_toward_travel(n_B, v1), r1.n, n)
    if v2 is None:
        return None
    v3 = w2.backward().direction(X)                         # toward w2
    n_T = _resolve_new_normal(v2, v3, n, w2.n, "refract")
    v4 = _in_dir(w1, X)
    v5 = rfr((-v4[0], -v4[1]), _orient_toward_travel(n_T, v4), w1.n, n)
    if v5 is None:
        return None
    v6p = rfr((-v5[0], -v5[1]), _orient_toward_travel(n_B, v5), n, r2.n)
    if v6p is None:
        return None
    v6 = out_dirs[1]
    return n_T, n_B, math.atan2(_cross(v6, v6p), _dot(v6, v6p))


def _inward(normal: Point, toward: Point) -> Point:
    """The surface's tangent at a point, turned toward ``toward`` (the axis side)."""
    t = (-normal[1], normal[0])
    return t if _dot(t, toward) > 0 else (-t[0], -t[1])


def edge_normals(X: Point, w1: Front, w2: Front, r1: Front, r2: Front, n: float, inward: Point,
                 samples: int = 720, out_dirs: Optional[Tuple[Point, Point]] = None) -> Tuple[Point, Point]:
    """The normals (n_T, n_B) of the two faces of the thin wedge at the edge X (Fig. 9.23a): R1's ray through
    X leaves the wedge toward w2 and w1's toward R2. Of the roots in the bottom normal's angle, the one whose
    wedge opens toward ``inward`` (the top above the bottom, both faces going that way) is taken.
    ``out_dirs`` gives the two output rays' directions at X (R1's, R2's) where the fronts leave them open:
    an edge that many rays of one wavefront pass through.

    Raises:
        ThinEdgeError: No wedge does both.
    """
    lim = math.radians(85.0)
    grid = [-lim + 2 * lim * k / samples for k in range(samples + 1)]
    up = _nrm((-(_in_dir(w1, X)[0] + _in_dir(w2, X)[0]), -(_in_dir(w1, X)[1] + _in_dir(w2, X)[1])))
    found = []
    prev = None
    for a in grid:
        got = _wedge(X, a, w1, w2, r1, r2, n, out_dirs)
        if got is not None and prev is not None and prev[1] is not None and (prev[1][2] > 0) != (got[2] > 0) \
                and abs(prev[1][2] - got[2]) < 1.0:
            g = lambda al: _wedge(X, al, w1, w2, r1, r2, n, out_dirs)[2]  # noqa: E731
            root = _bisect(g, prev[0], a, prev[1][2])
            n_T, n_B, _ = _wedge(X, root, w1, w2, r1, r2, n, out_dirs)
            tT, tB = _inward(n_T, inward), _inward(n_B, inward)
            if _dot((tT[0] - tB[0], tT[1] - tB[1]), up) > 0:
                found.append((n_T, n_B))
        prev = (a, got)
    if not found:
        raise ThinEdgeError(f"edge_normals: no thin wedge at X = ({X[0]:.6g}, {X[1]:.6g}) sends R1's ray to w2 "
                            f"and w1's to R2 (n = {n})")
    return found[0]


def aperture_etendues(top: Tuple[Point, Point], bottom: Tuple[Point, Point], w1: Front, w2: Front, r1: Front,
                      r2: Front) -> Tuple[float, float]:
    """(U_in, U_out): Hottel's strings from the input fronts to the top's aperture (its left and right ends),
    and from the bottom's aperture to the output fronts. w1 is the input whose light goes to r2 (the left
    edge of a source above). A lens that is the same with the light reversed has U_in = U_out."""
    (A, B), (C, D) = sorted(top), sorted(bottom)
    U_in = (w1.path_from(B) + w2.path_from(A)) - (w1.path_from(A) + w2.path_from(B))
    U_out = (r2.path_to(C) + r1.path_to(D)) - (r1.path_to(C) + r2.path_to(D))
    return U_in, U_out


@dataclass(frozen=True)
class ThinEdgeLens:
    """An RR lens whose surfaces meet at its edges X (right) and Y (left), its own mirror image about
    ``axis_x``.

    Attributes:
        X: The right edge. S: The optical path w1 -> R2 (= w2 -> R1) through every point.
        n_T, n_B: The wedge's normals at X. delta: The skinning distance.
        top, bottom: Each surface's points with their SMS normals, left to right, edges included.
        etendue: U_in = U_out, Hottel's strings across XY.
    """
    X: Point
    Y: Point
    S: float
    n: float
    n_T: Point
    n_B: Point
    delta: float
    axis_x: float
    top: Tuple[SMSPoint, ...]
    bottom: Tuple[SMSPoint, ...]
    etendue: float

    def outline(self) -> List[dict]:
        """The lens as a glass path: the top from Y to X, the bottom back, each one spline through its points
        with its normals; the stretches X X1 and Y Y1 of the bottom flat, as designed."""
        from .sms_chain import spline_outline  # noqa: PLC0415
        top = [q.p for q in self.top]
        bottom = [q.p for q in self.bottom[1:-1]][::-1]
        return spline_outline(top + bottom, [list(self.top), list(self.bottom)], axis_x=self.axis_x)

    def glass(self, scene, name: str = "lens", partial_reflect: bool = True):
        """The lens as a ``CurvedGlass`` in ``scene`` (not added to it)."""
        from ..curved_glass import CurvedGlass  # noqa: PLC0415
        g = CurvedGlass(scene, {"path": self.outline(), "refIndex": float(self.n),
                                "partialReflect": bool(partial_reflect)})
        g.name = name
        return g


def _mirror(q: SMSPoint, x0: float) -> SMSPoint:
    return SMSPoint((2 * x0 - q.p[0], q.p[1]), (-q.n[0], q.n[1]))


def design_thin_edge_lens(w1: Front, w2: Front, r1: Front, r2: Front, n: float, x_edge: float,
                          y_range: Optional[Tuple[float, float]] = None, axis_x: float = 0.0,
                          delta: Optional[float] = None, seeds: int = 6, max_steps: int = 400,
                          edge_y: Optional[float] = None, out_dirs: Optional[Tuple[Point, Point]] = None
                          ) -> ThinEdgeLens:
    """An RR SMS lens with thin edges (Chaves §9.3, Fig. 9.21-9.25), its own mirror image about x = axis_x.

    Args:
        w1, w2: The input fronts: w1's light (from the left) goes to r2, w2's to r1. Mirror images of each
            other about the axis, as r1 and r2 are.
        r1, r2: The output fronts (r1 on the left).
        n: The lens's index.
        x_edge: The right edge's abscissa (> axis_x); its height is curve e's there (``edge_point``).
        y_range: The heights curve e is looked for between.
        edge_y: The edge's height, given (on curve e: checked), in place of ``y_range``.
        out_dirs: The output rays' directions at the edge (R1's, R2's), where the fronts leave them open.
        delta: The skinning distance X X1; default 1e-4 of the half-width.
        seeds: Points of the skinning stretch X1X3, each the start of a chain.

    Raises:
        ThinEdgeError: No edge, no wedge, or no chain.
    """
    if x_edge <= axis_x:
        raise ThinEdgeError(f"design_thin_edge_lens: the edge x = {x_edge} must be right of the axis {axis_x}")
    if edge_y is not None:
        X = (float(x_edge), float(edge_y))
        miss = path_difference(X, w1, w2, r1, r2)
        if abs(miss) > EDGE_TOL * max(1.0, abs(w1.path_from(X) + r2.path_to(X))):
            raise ThinEdgeError(f"design_thin_edge_lens: the edge ({X[0]:.6g}, {X[1]:.6g}) is not on curve e "
                                f"(S_A - S_B = {miss:.3g}): the mirrored lens would not close")
    elif y_range is None:
        raise ThinEdgeError("design_thin_edge_lens: give y_range (to find the edge on curve e) or edge_y")
    else:
        X = edge_point(x_edge, w1, w2, r1, r2, y_range)
    inward = (-1.0, 0.0)
    n_T, n_B = edge_normals(X, w1, w2, r1, r2, n, inward, out_dirs=out_dirs)
    S = w2.path_from(X) + r1.path_to(X)
    half = x_edge - axis_x
    delta = 1e-4 * half if delta is None else float(delta)
    tB = _inward(n_B, inward)
    X1 = SMSPoint((X[0] + delta * tB[0], X[1] + delta * tB[1]), n_B)

    # One of the two alternations runs inward from the edge, the other back out to it: which depends on the
    # layout (for light going down to a receiver below, R2's ray and w2's; for light going up, R1's and
    # w1's). Both are tried from X1, and the one whose X3 is further in than X1 is kept.
    def stepper(ro: Front, wi: Front, ri: Front, wo: Front):
        def up(q: SMSPoint) -> Optional[SMSPoint]:       # output-side point: ro's ray traced back, to wo
            new = sms_chain_step(q.p, q.n, ro.source_out(q.p), ro.n, n, wo.backward(), None, wo.n,
                                 S - ro.path_to(q.p), "refract", "refract")
            return new if new.p[0] > axis_x else None

        def down(q: SMSPoint) -> Optional[SMSPoint]:     # input-side point: wi's ray, to ri
            new = sms_chain_step(q.p, q.n, wi.source_in(q.p), wi.n, n, ri.forward(), None, ri.n,
                                 S - wi.path_from(q.p), "refract", "refract")
            return new if new.p[0] > axis_x else None
        return up, down

    found, why = None, []
    for up, down in (stepper(r2, w2, r1, w1), stepper(r1, w1, r2, w2)):
        try:
            X2 = up(X1)
            X3 = down(X2) if X2 is not None else None
        except ValueError as e:
            why.append(str(e))
            continue
        if X3 is None:
            why.append("the skinning step crosses the axis: a smaller delta")
        elif _dot((X3.p[0] - X1.p[0], X3.p[1] - X1.p[1]), tB) > 0:
            found = (up, down, X3)
            break
        else:
            why.append("it runs back out to the edge")
    if found is None:
        raise ThinEdgeError(f"design_thin_edge_lens: no skinning step runs inward from the edge ({'; '.join(why)})")
    up, down, X3 = found
    seed = [SMSPoint((X1.p[0] + k / seeds * (X3.p[0] - X1.p[0]), X1.p[1] + k / seeds * (X3.p[1] - X1.p[1])), n_B)
            for k in range(seeds)]
    bottom_pts, top_pts = grow_sms_chains(seed, up, down, max_steps=max_steps)

    def once(points: List[SMSPoint]) -> List[SMSPoint]:
        kept: List[SMSPoint] = []
        for q in sorted(points, key=lambda q: q.p[0]):
            if not kept or math.dist(q.p, kept[-1].p) > 1e-9 * half:
                kept.append(q)
        return kept

    right_top = once(top_pts + [SMSPoint(X, n_T)])
    right_bottom = once(bottom_pts + [SMSPoint(X, n_B)])
    top = tuple([_mirror(q, axis_x) for q in right_top[::-1]] + right_top)
    bottom = tuple([_mirror(q, axis_x) for q in right_bottom[::-1]] + right_bottom)
    Y = (2 * axis_x - X[0], X[1])
    U_in, U_out = aperture_etendues((Y, X), (Y, X), w1, w2, r1, r2)
    return ThinEdgeLens(X=X, Y=Y, S=S, n=float(n), n_T=n_T, n_B=n_B, delta=delta, axis_x=float(axis_x),
                        top=top, bottom=bottom, etendue=U_in)


@dataclass(frozen=True)
class IntensityLens:
    """A thin-edge lens for a prescribed intensity (Chaves Fig. 10.11): the lens, the Lambertian emitter E1E2 it
    is designed for, and the aperture line its (x, theta) region lives on (the lens's edges are on it).

    Attributes:
        lens: The thin-edge lens.
        emitter: (E1, E2), the emitter's edges, at y = 0.
        aperture: ((x_L, y0), (x_R, y0)), the region's aperture: the lens's edges Y and X.
        design: The (x, theta) region.
    """
    lens: ThinEdgeLens
    emitter: Tuple[Point, Point]
    aperture: Tuple[Point, Point]
    design: object

    def blockers(self, scene, reach: float = 5.0) -> list:
        """Two blockers on the aperture line outside the lens, so that only light through the lens leaves: the
        rim the design's étendue assumes (``reach`` past each edge)."""
        from ...core.scene_objs.blocker.blocker import Blocker  # noqa: PLC0415
        (xl, y), (xr, _) = self.aperture
        return [Blocker(scene, {"p1": {"x": xl - reach, "y": y}, "p2": {"x": xl, "y": y}}),
                Blocker(scene, {"p1": {"x": xr, "y": y}, "p2": {"x": xr + reach, "y": y}})]


def design_intensity_lens(design, height: float, n: float = 1.5, n_points: int = 60, delta: float = 0.005,
                          seeds: int = 3) -> IntensityLens:
    """A thin-edge lens for a prescribed intensity (Chaves §10.2, Fig. 10.11): the output wavefronts w1, w2 of an
    (x, theta) region (``xtheta.wavefronts``), a Lambertian emitter E1E2 at y = 0 under the middle of the
    aperture, the aperture line at ``height``, the lens's edges on it at the aperture's ends.

    - **The emitter's width.** Curve e at the edge O2 (eq. 9.19, with w1 and w2 as the outputs: E1's light to
      w2, E2's to w1) fixes it: the strings from E1E2 to the aperture carry the region's étendue.
    - **The edge.** Every ray of the region at the aperture's end O2 passes through O2 (a vertical stretch of
      the region): the wedge's output directions there are the stretch's ends, given (``out_dirs``).
    - **The wavefronts are sampled on the aperture line**, before their caustics. A region's boundary whose
      angle falls as x grows is a converging bundle, and a wavefront sampled past where it converges folds
      on itself; the lens's points past it take the ray nearest the last one.

    Args:
        design: An ``xtheta.XThetaDesign`` that is its own mirror image (a symmetric intensity).
        height: The aperture line's height above the emitter.
        n: The lens's index.
        n_points: Points per wavefront.
        delta, seeds: The skinning (``design_thin_edge_lens``).

    Raises:
        ThinEdgeError: No emitter width puts O2 on curve e, or the lens does not design.
    """
    from .xtheta import wavefronts  # noqa: PLC0415
    xl, xr = design.aperture
    c = 0.5 * (xl + xr)
    W1, W2 = wavefronts(design, y0=height, distance=0.0, n_points=n_points)
    r1, r2 = Front.wavefront(W1), Front.wavefront(W2)
    O2 = (xr, float(height))

    def miss(e: float) -> float:
        return path_difference(O2, Front.point((c - e, 0.0)), Front.point((c + e, 0.0)), r1, r2)
    lo, hi = 1e-9, 0.5 * (xr - xl) + 10.0 * abs(height) + 10.0
    if (miss(lo) > 0) == (miss(hi) > 0):
        raise ThinEdgeError("design_intensity_lens: no emitter width puts the aperture's edge on curve e")
    e = _bisect(miss, lo, hi, miss(lo), tol=1e-14)
    E1, E2 = Front.point((c - e, 0.0)), Front.point((c + e, 0.0))
    at_edge = [t for t, r in zip(design.theta_deg, design.right) if abs(r - xr) < 1e-12]
    dirs = tuple((math.sin(math.radians(t)), math.cos(math.radians(t))) for t in (min(at_edge), max(at_edge)))
    lens = design_thin_edge_lens(E1, E2, r1, r2, n, xr, axis_x=c, edge_y=float(height), out_dirs=dirs,
                                 delta=delta, seeds=seeds)
    return IntensityLens(lens=lens, emitter=(E1.at, E2.at), aperture=((xl, float(height)), O2), design=design)


__all__ = ["IntensityLens", "ThinEdgeError", "ThinEdgeLens", "design_intensity_lens", "aperture_etendues", "design_thin_edge_lens", "edge_ellipse",
           "edge_normals", "edge_point", "path_difference"]
