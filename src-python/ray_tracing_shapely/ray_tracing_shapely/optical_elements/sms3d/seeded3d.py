"""
Python-specific module: the 3D SMS lens grown from a seed curve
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
The RR SMS 3D lens grown from a seed curve (Chaves §9.9, Fig. 9.75-9.87)
===============================================================================
The layout: flat input fronts w1, w2 and point receivers R1, R2 all in the
plane v (y = 0), the light going down (-z); w1's light to R2, w2's to R1;
the layout its own mirror image in x (w1 <-> w2, R1 <-> R2) and in y. Both
optical paths are one S (S_A = S_B by the mirror symmetry), set by the
lens's thickness at the centre (`symmetric_path`).

- **The seed.** A curve c0 on the top across the plane v, in the plane
  x = 0: a graph z = g(y), its normal (0, -g', 1) normal to it
  (`SeedCurve`). A straight line (``SeedCurve.line``), or the top of a 2D
  SMS lens in the plane x = 0 designed for a second pair of fronts tilted
  in y (``SeedCurve.from_2d``, Fig. 9.86): the 3D lens then couples those
  approximately as well.
- **The ribs.** From each seed point T0 the SMS chain both ways (eq.
  9.43-9.49, `chain_step`): w2's ray refracted at T0 to R1 gives T1 on the
  bottom, R2's ray traced back through T1 to w1 gives T2 on the top, ...;
  and w1's ray to R2 gives S1, R1's back to w2 gives S2, ... As T0 runs
  along c0 the points run along the ribs c1, c2, ... and e1, e2, ...
  (Fig. 9.78-9.81). A chain stops where its step on a face grows by more
  than GROWTH (past the rim, where the edge rays meet) or has no solution.
  The ribs' normals come out normal to the ribs (to the step's rounding):
  the path is the same along a rib.
- **The skin.** Between the first two bottom ribs c1 and e1 a trial
  surface s0 (Fig. 9.82): at each seed point the cubic Hermite curve from
  T1 to S1, its tangents in each end's tangent plane, its normal the cross
  of the two parameter derivatives (along the seed by recomputing T1 and S1
  a small step either way), so that at the ribs it is theirs. From each of
  its points the chain both ways: R2's ray back to w1 gives a point of the
  top between c0 and c2, w2's on to R1 a point of the bottom between c1 and
  c3, ...; R1's back to w2 a point between c0 and e2, ... (Fig. 9.83-9.84).

One quadrant is computed (the seed's y >= 0, the chains to x > 0: the S
chain is the T chain's mirror in x) and mirrored in x and in y. In the
plane v, the rib from the seed's centre is the 2D chain of
``sms_adjust`` (C-SMS3D-04).
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .vec3 import ChainError, Front3D, SMSPoint3D, chain_step, nrm, refract

#: A chain converges toward the rim, its steps shrinking; a step that grows by more than this has gone past it
#: (as ``sms_adjust.GROWTH`` in 2D).
GROWTH = 1.5


class SeededLensError(ValueError):
    """No path from the thickness, or a seed point where no chain starts."""


@dataclass(frozen=True)
class SeedCurve:
    """The seed c0: z = g(y) on the plane x = 0, a cubic Hermite through nodes (y_i, z_i) with slopes g'(y_i).

    Attributes:
        ys, zs, slopes: The nodes, y increasing.
    """
    ys: np.ndarray
    zs: np.ndarray
    slopes: np.ndarray

    @classmethod
    def line(cls, half_width: float, z: float = 0.0) -> "SeedCurve":
        """A straight seed at height z, its normals all +z."""
        return cls(np.array([-half_width, half_width], dtype=float), np.array([z, z], dtype=float), np.zeros(2))

    @classmethod
    def from_2d(cls, points: Sequence[Tuple[float, float]], normals: Sequence[Tuple[float, float]]) -> "SeedCurve":
        """From a 2D face in the plane x = 0, its (y, z) points with their normals (a 2D SMS lens's top,
        ``AdjustedChain.top``): the Hermite through them, normal to the normals there."""
        P = np.asarray(points, dtype=float)
        Nv = np.asarray(normals, dtype=float)
        if np.any(np.abs(Nv[:, 1]) < 1e-12):
            raise SeededLensError("a seed normal lies in the plane z = const: the seed is not a graph z = g(y)")
        order = np.argsort(P[:, 0], kind="stable")
        ys, zs, sl = P[order, 0], P[order, 1], -Nv[order, 0] / Nv[order, 1]
        keep = np.r_[True, np.diff(ys) > 1e-12 * max(1.0, float(np.abs(ys).max()))]
        return cls(ys[keep], zs[keep], sl[keep])

    @property
    def y_range(self) -> Tuple[float, float]:
        return float(self.ys[0]), float(self.ys[-1])

    def height(self, y: float) -> Tuple[float, float]:
        """(g(y), g'(y))."""
        k = int(np.clip(np.searchsorted(self.ys, y) - 1, 0, len(self.ys) - 2))
        h = self.ys[k + 1] - self.ys[k]
        t = (y - self.ys[k]) / h
        z = ((2 * t ** 3 - 3 * t ** 2 + 1) * self.zs[k] + (t ** 3 - 2 * t ** 2 + t) * h * self.slopes[k]
             + (-2 * t ** 3 + 3 * t ** 2) * self.zs[k + 1] + (t ** 3 - t ** 2) * h * self.slopes[k + 1])
        s = ((6 * t ** 2 - 6 * t) / h * self.zs[k] + (3 * t ** 2 - 4 * t + 1) * self.slopes[k]
             + (-6 * t ** 2 + 6 * t) / h * self.zs[k + 1] + (3 * t ** 2 - 2 * t) * self.slopes[k + 1])
        return float(z), float(s)

    def at(self, y: float) -> SMSPoint3D:
        """The seed point at y, its normal (0, -g', 1) / |.|."""
        z, s = self.height(y)
        return SMSPoint3D(np.array([0.0, float(y), z]), nrm([0.0, -s, 1.0]))


def symmetric_path(w: Front3D, r: Front3D, p0: SMSPoint3D, n: float, thickness: float) -> float:
    """The optical path from w to r of w's ray refracted at p0 into the glass, run ``thickness`` in it and then
    straight to r (as ``sms_adjust.symmetric_guess``, in 3D).

    Raises:
        SeededLensError: Total internal reflection at p0.
    """
    v = refract(w.arriving(p0.p), p0.n, w.n, n)
    if v is None:
        raise SeededLensError("symmetric_path: total internal reflection at the seed")
    return w.path(p0.p) + n * thickness + r.path(p0.p + thickness * v)


@dataclass
class SeededLens3D:
    """An RR SMS 3D lens grown from a seed curve (module docstring).

    Attributes:
        fronts: (w1, w2, r1, r2). n: The lens's index. S: The optical path w2 -> R1 (= w1 -> R2).
        seed: The seed curve. y_max: The seed's half-length used.
        top, bottom: Each face's design points (N, 3) and normals (N, 3, oriented +z), mirrored.
        ribs: Per seed point (y >= 0): the T chain's top and bottom points from it, as computed.
        chains: Every computed chain's steps (a, b, front_in, front_out), for ``chain_paths``.
        rib_normal_error: The largest |n . c1'| of the first bottom rib (n and the rib's unit tangent).
    """
    fronts: Tuple[Front3D, Front3D, Front3D, Front3D]
    n: float
    S: float
    seed: SeedCurve
    y_max: float
    top: Tuple[np.ndarray, np.ndarray]
    bottom: Tuple[np.ndarray, np.ndarray]
    ribs: List[Dict[str, object]] = field(repr=False, default_factory=list)
    chains: List[Dict[str, object]] = field(repr=False, default_factory=list)
    rib_normal_error: float = 0.0

    def path_errors(self) -> Dict[str, float]:
        """The largest |optical path - S| over every computed step (C-SMS3D-04)."""
        from .thin_edge3d import chain_paths  # noqa: PLC0415

        return chain_paths(self)


def design_seeded_lens_3d(w1: Front3D, w2: Front3D, r1: Front3D, r2: Front3D, n: float, seed: SeedCurve,
                          thickness: float, y_max: Optional[float] = None, seeds: int = 41, skin: int = 24,
                          max_steps: int = 400, eps: float = 1e-6) -> SeededLens3D:
    """The RR SMS 3D lens grown from ``seed`` (module docstring).

    Args:
        w1, w2: The input fronts, w1's light to r2, w2's to r1; mirror images of each other in x, in the plane
            y = 0.
        r1, r2: The output fronts (r1 at -x); mirror images in x.
        n: The lens's index.
        seed: The seed curve c0 (symmetric in y).
        thickness: How far w2's ray at the seed's centre runs in the glass: sets S.
        y_max: The seed's half-length used; default 0.9 of its nodes'.
        seeds: Seed points on 0 <= y <= y_max.
        skin: Points of the trial surface s0 between the ribs c1 and e1, at each seed point.
        max_steps: Most steps a chain takes.
        eps: The step along the seed for s0's derivative.

    Raises:
        SeededLensError: No path at the centre, or no chain from a seed point.
    """
    fronts = (w1, w2, r1, r2)
    centre = seed.at(0.0)
    S = symmetric_path(w2, r1, centre, n, thickness)
    y_max = 0.9 * max(abs(v) for v in seed.y_range) if y_max is None else float(y_max)
    mirror_x = np.array([-1.0, 1.0, 1.0])

    def down(q: SMSPoint3D, wi: Front3D, ri: Front3D) -> SMSPoint3D:      # a top point: wi's ray, on to ri
        return chain_step(q.p, q.n, wi.arriving(q.p), wi.n, n, ri, S - wi.path(q.p))

    def up(q: SMSPoint3D, ro: Front3D, wo: Front3D) -> SMSPoint3D:        # a bottom point: ro's ray back, to wo
        return chain_step(q.p, q.n, -ro.toward(q.p), ro.n, n, wo, S - ro.path(q.p))

    def run(q: SMSPoint3D, on_top: bool) -> Dict[str, object]:
        """The T chain from q: down by w2 to R1 from a top point, up by R2's ray to w1 from a bottom one."""
        chain: Dict[str, object] = {"top": [], "bottom": [], "steps": []}
        last: Dict[bool, Optional[float]] = {True: None, False: None}
        prev: Dict[bool, Optional[np.ndarray]] = {True: q.p if on_top else None, False: None if on_top else q.p}
        cur = q
        for _ in range(max_steps):
            try:
                new = down(cur, w2, r1) if on_top else up(cur, r2, w1)
            except ChainError:
                break
            face = not on_top                                    # the new point's face: True the top
            if prev[face] is not None:
                step = float(np.linalg.norm(new.p - prev[face]))
                if last[face] is not None and step > GROWTH * last[face]:
                    break
                last[face] = step
            f_in, f_out = (w2, r1) if on_top else (r2, w1)
            chain["steps"].append((cur.p, new.p, f_in, f_out))
            chain["top" if face else "bottom"].append(new)
            prev[face] = new.p
            cur, on_top = new, face
        return chain

    def hermite(c: SMSPoint3D, e: SMSPoint3D, v: float) -> Tuple[np.ndarray, np.ndarray]:
        chord = e.p - c.p
        length = float(np.linalg.norm(chord))
        ta = nrm(chord - float(np.dot(chord, c.n)) * c.n) * length
        tb = nrm(chord - float(np.dot(chord, e.n)) * e.n) * length
        h = (2 * v ** 3 - 3 * v ** 2 + 1, v ** 3 - 2 * v ** 2 + v, -2 * v ** 3 + 3 * v ** 2, v ** 3 - v ** 2)
        dh = (6 * v ** 2 - 6 * v, 3 * v ** 2 - 4 * v + 1, -6 * v ** 2 + 6 * v, 3 * v ** 2 - 2 * v)
        return (h[0] * c.p + h[1] * ta + h[2] * e.p + h[3] * tb,
                dh[0] * c.p + dh[1] * ta + dh[2] * e.p + dh[3] * tb)

    def first(y: float) -> Tuple[SMSPoint3D, SMSPoint3D]:                 # T1 and S1 (T1's mirror in x)
        t1 = down(seed.at(y), w2, r1)
        return t1, SMSPoint3D(t1.p * mirror_x, t1.n * mirror_x)

    top_p: List[np.ndarray] = []
    top_n: List[np.ndarray] = []
    bot_p: List[np.ndarray] = []
    bot_n: List[np.ndarray] = []
    ribs, chains = [], []
    rib_err = 0.0

    def keep(chain: Dict[str, object]) -> None:
        chains.append(chain)
        for q in chain["top"]:
            top_p.append(q.p)
            top_n.append(q.n)
        for q in chain["bottom"]:
            bot_p.append(q.p)
            bot_n.append(q.n)

    for y in np.linspace(0.0, y_max, seeds):
        T0 = seed.at(float(y))
        top_p.append(T0.p)
        top_n.append(T0.n)
        rib = run(T0, True)
        if not rib["bottom"]:
            raise SeededLensError(f"no chain from the seed point at y = {y:.4g}")
        keep(rib)
        ribs.append({"y": float(y), "top": [q.p for q in rib["top"]], "bottom": [q.p for q in rib["bottom"]]})
        c1, e1 = first(float(y))
        cp, ep = first(float(y) + eps)
        cm, em = first(float(y) - eps)
        rib_err = max(rib_err, abs(float(np.dot(nrm(c1.n), nrm(cp.p - cm.p)))))
        for v in np.linspace(0.0, 1.0, skin + 2)[1:-1]:
            X, Xv = hermite(c1, e1, float(v))
            Xu = (hermite(cp, ep, float(v))[0] - hermite(cm, em, float(v))[0]) / (2 * eps)
            s0 = SMSPoint3D(X, nrm(np.cross(Xu, Xv)))
            bot_p.append(s0.p)
            bot_n.append(s0.n)
            keep(run(s0, False))

    def mirrored(pts, nrms):
        P = np.array(pts)
        N = np.array([nrm(v) if v[2] >= 0 else -nrm(v) for v in nrms])          # normals up (+z)
        out_p, out_n = [P], [N]
        for fx, fy in ((-1, 1), (1, -1), (-1, -1)):
            f = np.array([fx, fy, 1.0])
            out_p.append(P * f)
            out_n.append(N * f)
        return np.concatenate(out_p), np.concatenate(out_n)

    return SeededLens3D(fronts, float(n), float(S), seed, y_max, mirrored(top_p, top_n), mirrored(bot_p, bot_n),
                        ribs, chains, rib_err)


__all__ = ["GROWTH", "SeedCurve", "SeededLens3D", "SeededLensError", "design_seeded_lens_3d", "symmetric_path"]
