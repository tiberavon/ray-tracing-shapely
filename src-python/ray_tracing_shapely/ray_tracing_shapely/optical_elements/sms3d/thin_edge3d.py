"""
Python-specific module: the 3D SMS lens with a thin edge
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
The RR SMS 3D lens with a thin edge (Chaves §9.11, Fig. 9.97-9.103)
===============================================================================
The 2D thin-edge lens (`prisms.thin_edge`) in 3D. The layout: the light
travels down (-z); w1's light goes to r2 and w2's to r1; the layout is its
own mirror image in x (w1 <-> w2, r1 <-> r2) and in y.

- **The edge.** Where the lens has no thickness the rays do not enter it, so
  the straight paths w2 -> P -> r1 and w1 -> P -> r2 are equal: P lies on
  the equal-path surface (for flat inputs and point receivers an ellipsoid of
  foci r1, r2, eq. 9.50). Cut by the plane z = h it is the edge curve e_H
  (an ellipse, eq. 9.54): here found point by point, at each azimuth phi the
  root along the ray from the axis (`edge_point`), its tangent the cut's,
  ∇g x z for g the path difference.
- **The wedge.** At an edge point both normals lie in the plane normal to the
  edge's tangent; the bottom's is one angle alpha in it. r1's ray traced back
  through the bottom must leave the top toward w2, which gives the top's
  normal; w1's ray through both faces must then leave toward r2: alpha is the
  root of that miss (`edge_normals`). The miss is a 3D direction, and one
  angle zeroes it all: measured 1e-16, the top's normal normal to the edge
  likewise; the equal-path edge makes the system consistent. Where the edge
  crosses the plane x = 0 between the two inputs the condition is met by a
  whole family of wedges; the root is taken by continuation from phi = 0, and
  the edge points are kept off that plane.
- **The chains.** As in 2D: a point X1 a small step delta into the bottom,
  normal n_B; an output ray traced back through it to X2 on the top, an
  input ray at X2 to X3 on the bottom; the stretch X1 X3 taken flat seeds
  ``seeds`` chains, each run inward to the plane x = 0 (`chain_step`, every
  step at the optical path S of the edge). One such fan per edge point; the
  points of all of them, mirrored in x and in y, sample both faces.

In the plane y = 0 every ray, point and normal stays in the plane: the design
there is the 2D `design_thin_edge_lens` (C-SMS3D-01).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from .vec3 import ChainError, Front3D, SMSPoint3D, chain_step, nrm, refract, refraction_normal


class ThinEdge3DError(ValueError):
    """No edge point, no wedge, or no chain inward."""


def path_difference(P, w1: Front3D, w2: Front3D, r1: Front3D, r2: Front3D) -> float:
    """S_A - S_B through P along straight lines: w2 -> P -> r1 less w1 -> P -> r2."""
    return (w2.path(P) + r1.path(P)) - (w1.path(P) + r2.path(P))


def _bisect(f: Callable[[float], float], a: float, b: float, fa: float, halvings: int = 200) -> float:
    for _ in range(halvings):
        m = 0.5 * (a + b)
        fm = f(m)
        if fm == 0.0:
            return m
        if (fm > 0.0) == (fa > 0.0):
            a, fa = m, fm
        else:
            b = m
        if b - a <= 1e-15 * max(1.0, abs(a)):
            break
    return 0.5 * (a + b)


def edge_point(phi: float, h: float, fronts: Tuple[Front3D, Front3D, Front3D, Front3D], reach: float,
               samples: int = 400) -> np.ndarray:
    """The edge point at azimuth ``phi`` on the plane z = h: the first root of the path difference along
    (rho cos phi, rho sin phi, h), 0 < rho <= ``reach``.

    Raises:
        ThinEdge3DError: No root.
    """
    def g(rho: float) -> float:
        return path_difference((rho * math.cos(phi), rho * math.sin(phi), h), *fronts)

    rhos = np.linspace(reach, reach * 1e-6, samples)     # from outside in: the outer root
    prev = g(rhos[0])
    for a, b in zip(rhos, rhos[1:]):
        gb = g(b)
        if (prev > 0.0) != (gb > 0.0):
            rho = _bisect(g, b, a, gb)
            return np.array([rho * math.cos(phi), rho * math.sin(phi), h])
        prev = gb
    raise ThinEdge3DError(f"edge_point: no edge at phi = {phi:.4g} on z = {h:.4g} within {reach:.4g}")


def edge_tangent(P: np.ndarray, fronts, eps: float = 1e-6) -> np.ndarray:
    """The edge's unit tangent at P: normal to the path difference's gradient and to z, turned with phi."""
    grad = np.array([(path_difference(P + e, *fronts) - path_difference(P - e, *fronts)) / (2 * eps)
                     for e in np.eye(3) * eps])
    t = nrm(np.cross(np.array([0.0, 0.0, 1.0]), grad))
    phi_dir = np.array([-P[1], P[0], 0.0])
    return t if float(np.dot(t, phi_dir)) >= 0.0 else -t


def _wedge(P, t, alpha, w1, w2, r1, r2, n, basis):
    a, b = basis
    n_B = math.cos(alpha) * a + math.sin(alpha) * b
    up = refract(-r1.toward(P), n_B, r1.n, n)          # r1's ray traced back, going up through the bottom
    if up is None:
        return None
    n_T = refraction_normal(up, w2.toward(P), n, w2.n)
    v = refract(w1.arriving(P), n_T, w1.n, n)
    if v is None:
        return None
    out = refract(v, n_B, n, r2.n)
    if out is None:
        return None
    return n_T, n_B, out - r2.toward(P)


def edge_normals(P: np.ndarray, t: np.ndarray, fronts, n: float, near: Optional[float] = None,
                 samples: int = 720) -> Tuple[np.ndarray, np.ndarray, float]:
    """(n_T, n_B, alpha): the wedge at the edge point P of tangent t (module docstring). Of the roots whose
    wedge opens inward (the top above the bottom), the one nearest ``near`` (continuation), else the first.

    Raises:
        ThinEdge3DError: No such wedge.
    """
    w1, w2, r1, r2 = fronts
    up = nrm(-(w1.arriving(P) + w2.arriving(P)))
    a = nrm(-up - float(np.dot(-up, t)) * t)               # the downward direction in the plane normal to t
    b = np.cross(t, a)
    inward = nrm(np.array([-P[0], -P[1], 0.0]))
    e_ref = None
    lim = math.radians(85.0)
    grid = np.linspace(-lim, lim, samples + 1)
    roots = []
    prev = None
    for al in grid:
        got = _wedge(P, t, al, w1, w2, r1, r2, n, (a, b))
        if got is not None:
            if e_ref is None:
                e_ref = nrm(np.cross(t, r2.toward(P)))
            g = float(np.dot(got[2], e_ref))
            if prev is not None and (prev[1] > 0.0) != (g > 0.0) and abs(prev[1] - g) < 1.0:
                f = lambda x: float(np.dot(_wedge(P, t, x, w1, w2, r1, r2, n, (a, b))[2], e_ref))  # noqa: E731
                root = _bisect(f, prev[0], al, prev[1])
                n_T, n_B, miss = _wedge(P, t, root, w1, w2, r1, r2, n, (a, b))
                tT, tB = _inward(n_T, t, inward), _inward(n_B, t, inward)
                if float(np.dot(tT - tB, up)) > 0.0 and np.linalg.norm(miss) < 1e-9:
                    roots.append((root, n_T, n_B))
            prev = (al, g)
        else:
            prev = None
    if not roots:
        raise ThinEdge3DError(f"edge_normals: no thin wedge at P = {np.round(P, 6)} sends r1's ray to w2 and w1's to r2")
    root = roots[0] if near is None else min(roots, key=lambda r: abs(r[0] - near))
    return root[1], root[2], root[0]


def _inward(normal: np.ndarray, t: np.ndarray, inward: np.ndarray) -> np.ndarray:
    """The face's direction into the lens at the edge: in the face (normal to its normal and to the edge)."""
    d = nrm(np.cross(normal, t))
    return d if float(np.dot(d, inward)) > 0.0 else -d


@dataclass
class ThinEdgeLens3D:
    """An RR SMS 3D lens with a thin edge on the plane z = h (module docstring).

    Attributes:
        S: The optical path w1 -> r2 (= w2 -> r1) through every point.
        n: The lens's index. h: The edge's height.
        edge: (M, 3) the edge points, all around. edge_normals: their (n_T, n_B), (M, 2, 3).
        top, bottom: Each face's design points (N, 3) and normals (N, 3), both halves and mirrors.
        chains: The x > 0, y >= 0 chains as computed: per edge point, per seed, the points (top, bottom).
        delta: The skinning step.
        reach: How far from the axis the edge was looked for.
    """
    fronts: Tuple[Front3D, Front3D, Front3D, Front3D]
    n: float
    h: float
    S: float
    delta: float
    reach: float
    edge: np.ndarray
    edge_normals: np.ndarray
    top: Tuple[np.ndarray, np.ndarray]
    bottom: Tuple[np.ndarray, np.ndarray]
    chains: List[Dict[str, object]] = field(repr=False, default_factory=list)

    def edge_outline(self, count: int = 720) -> np.ndarray:
        """(count, 2): the edge's (x, y) all around, counter-clockwise -- the faces' common trim. The azimuths
        are offset half a step from phi = 0 so that none is on the plane x = 0: by the mirror symmetry in x the
        path difference vanishes on that whole plane, and the edge is its other zero set (near the plane the
        root is still clean)."""
        phis = (np.arange(int(count)) + 0.5) * (2.0 * math.pi / int(count))
        reach = min(self.reach, 1.5 * float(np.linalg.norm(self.edge[:, :2], axis=1).max()))   # past the edge
        return np.array([edge_point(float(phi), self.h, self.fronts, reach, samples=48)[:2] for phi in phis])

    def path_errors(self) -> Dict[str, float]:
        """The largest |optical path - S| over every chain step (C-SMS3D-02, `chain_paths`)."""
        return chain_paths(self)


def chain_paths(lens: ThinEdgeLens3D) -> Dict[str, float]:
    """The largest |optical path - S| over every step of every computed chain (C-SMS3D-02): a pair of
    consecutive points (a, b) on the two faces was made by one front's ray at a and the other's toward b,
    and front_in.path(a) + n |a b| + front_out.path(b) is S."""
    worst = 0.0
    for c in lens.chains:
        for a, b, f_in, f_out in c["steps"]:
            worst = max(worst, abs(f_in.path(a) + lens.n * float(np.linalg.norm(b - a)) + f_out.path(b) - lens.S))
    return {"steps": worst}


def design_thin_edge_lens_3d(w1: Front3D, w2: Front3D, r1: Front3D, r2: Front3D, n: float, h: float,
                             reach: float, edge_points: int = 24, seeds: int = 6, delta: Optional[float] = None,
                             phi_max_deg: float = 88.0, max_steps: int = 2000) -> ThinEdgeLens3D:
    """The RR SMS 3D lens with a thin edge on z = ``h`` (module docstring).

    Args:
        w1, w2: The input fronts, w1's light to r2, w2's to r1; mirror images of each other in x.
        r1, r2: The output fronts (r1 at -x); mirror images in x. The layout is symmetric in y.
        n: The lens's index.
        h: The edge plane's height.
        reach: How far from the axis the edge is looked for.
        edge_points: Edge points from phi = 0 to ``phi_max_deg`` (one quadrant; mirrored to the others).
        seeds: Chains per edge point, on the skinning stretch X1 X3.
        delta: The skinning step X X1; default 1e-3 of the edge's half-width along x (smaller: more
            points crowd the edge; larger: the seeds, on the flat stretch X1 X3, take the wrong normal).
        phi_max_deg: The last azimuth (off the degenerate plane x = 0).

    Raises:
        ThinEdge3DError: No edge, no wedge, or no chain running inward.
    """
    fronts = (w1, w2, r1, r2)
    X0 = edge_point(0.0, h, fronts, reach)
    S = w2.path(X0) + r1.path(X0)
    delta = 1e-3 * float(X0[0]) if delta is None else float(delta)
    phis = np.radians(np.linspace(0.0, phi_max_deg, edge_points))
    top_p: List[np.ndarray] = []
    top_n: List[np.ndarray] = []
    bot_p: List[np.ndarray] = []
    bot_n: List[np.ndarray] = []
    edges, wedges, chains = [], [], []
    alpha = None

    def stepper(ro: Front3D, wi: Front3D, ri: Front3D, wo: Front3D):
        def up(q: SMSPoint3D) -> Optional[SMSPoint3D]:     # a bottom point: ro's ray traced back, on to wo
            new = chain_step(q.p, q.n, -ro.toward(q.p), ro.n, n, wo, S - ro.path(q.p))
            return (new, ro, wo) if new.p[0] > 0.0 else None

        def down(q: SMSPoint3D) -> Optional[SMSPoint3D]:   # a top point: wi's ray, on to ri
            new = chain_step(q.p, q.n, wi.arriving(q.p), wi.n, n, ri, S - wi.path(q.p))
            return (new, wi, ri) if new.p[0] > 0.0 else None
        return up, down

    for phi in phis:
        P = edge_point(float(phi), h, fronts, reach)
        if abs(path_difference(P, *fronts)) > 1e-9 * max(1.0, abs(S)):
            raise ThinEdge3DError(f"the edge point at phi = {phi:.4g} is off the equal-path surface")
        t = edge_tangent(P, fronts)
        n_T, n_B, alpha = edge_normals(P, t, fronts, n, near=alpha)
        edges.append(P)
        wedges.append((n_T, n_B))
        tB = _inward(n_B, t, nrm(np.array([-P[0], -P[1], 0.0])))
        X1 = SMSPoint3D(P + delta * tB, n_B)
        found, why = None, []
        for up, down in (stepper(r2, w2, r1, w1), stepper(r1, w1, r2, w2)):
            try:
                s2 = up(X1)
                s3 = down(s2[0]) if s2 is not None else None
            except ChainError as e:
                why.append(str(e))
                continue
            if s3 is not None and float(np.dot(s3[0].p - X1.p, tB)) > 0.0:
                found = (up, down, s3[0])
                break
            why.append("it runs back out to the edge" if s3 is not None else "it crosses the plane x = 0")
        if found is None:
            raise ThinEdge3DError(f"no skinning step runs inward from the edge at phi = {phi:.4g} ({'; '.join(why)})")
        up, down, X3 = found
        top_p.append(P)
        top_n.append(n_T)
        bot_p.append(P)
        bot_n.append(n_B)
        for k in range(seeds):
            seed = SMSPoint3D(X1.p + k / seeds * (X3.p - X1.p), n_B)
            chain = {"phi": float(phi), "seed": k, "top": [], "bottom": [seed.p], "steps": []}
            bot_p.append(seed.p)
            bot_n.append(seed.n)
            cur = seed
            for _ in range(max_steps):
                try:
                    got = up(cur)
                    if got is None:
                        break
                    tq, f_in, f_out = got
                    chain["steps"].append((cur.p, tq.p, f_in, f_out))
                    top_p.append(tq.p)
                    top_n.append(tq.n)
                    chain["top"].append(tq.p)
                    got = down(tq)
                    if got is None:
                        break
                    bq, f_in, f_out = got
                    chain["steps"].append((tq.p, bq.p, f_in, f_out))
                    bot_p.append(bq.p)
                    bot_n.append(bq.n)
                    chain["bottom"].append(bq.p)
                    cur = bq
                except ChainError:
                    break
            else:
                raise ThinEdge3DError(f"a chain from phi = {phi:.4g} did not end within {max_steps} steps")
            chains.append(chain)

    def mirrored(pts, nrms):
        P, N = np.array(pts), np.array([nrm(v) if v[2] >= 0 else -nrm(v) for v in nrms])   # normals up (+z)
        out_p, out_n = [P], [N]
        for fx, fy in ((-1, 1), (1, -1), (-1, -1)):
            f = np.array([fx, fy, 1.0])
            out_p.append(P * f)
            out_n.append(N * f)
        return np.concatenate(out_p), np.concatenate(out_n)

    edge_all, _ = mirrored(edges, [np.array([0, 0, 1.0])] * len(edges))
    W = np.array([[nT, nB] for nT, nB in wedges])
    return ThinEdgeLens3D(fronts, float(n), float(h), float(S), delta, float(reach), edge_all, W, mirrored(top_p, top_n),
                          mirrored(bot_p, bot_n), chains)


__all__ = ["ThinEdge3DError", "ThinEdgeLens3D", "chain_paths", "design_thin_edge_lens_3d", "edge_normals",
           "edge_point", "edge_tangent", "path_difference"]
