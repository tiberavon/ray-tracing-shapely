"""
Python-specific module: shell3d -- the shell mixer in 3D: a dome of Köhler cells over a round emitter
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
THE SHELL MIXER IN 3D -- a dome of cells (Chaves 12.5, Fig. 12.49-12.51; C-KOH-08)
===============================================================================
`prisms.kohler_shell.march_shell` gives the 2D section: channels, each an
inner lenticulation P1P2 that images the emitter's middle E onto the middle Q
of an outer one Q1Q2, which shows P1P2 where the emitter is. In 3D (p. 492)
a cell's inner face is the Cartesian oval turned about the line EQ, its outer
face the one turned about EP:

    inner:  [E, X] + n [X, Q] = [E, P1] + n [P1, Q]
    outer:  n [P, X] - [X, E] = n [P, Q1] - [Q1, E]

**The tiling** (ours; the book gives none). Each 2D channel makes a ring of
cells, its meridian section the channel. A ring has as many cells as make
each about as wide as the first channel: seen sideways, round the axis, the
emitter is not foreshortened, so a cell's width does not fall with the angle
as its height does.

**The faces are envelopes.** Neighbouring ovals turn about different axes, so
cut off at chosen borders they would not meet. Here no border is chosen: the
hollow under the dome is what lies within every inner oval, the dome what
lies within any outer one. Each inner oval is nearest E at its own middle and
each outer one farthest, so the nearest (farthest) oval along a direction is
the cell's own, and both faces are closed, with creases where cells meet.

**The foot.** The dome ends at the cone, from E, of the last channel's end.
Light below it passes under the dome, unmixed, and is counted (`missed`). The
book's bottom row of cylindrical lenticulations is not built.

The frame: E the origin, the axis +z, the emitter in z = 0.

`trace` is exact geometry in NumPy, with no reflections: a ray that would
reflect totally, or that meets the foot, is counted as `lost`.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Tuple

import numpy as np

from ..prisms.kohler_shell import march_shell
from .kohler_pair import _refract

#: Newton's steps to a cell's oval, at most.
_STEPS = 30


@dataclass(frozen=True)
class DomeTrace:
    """Rays traced through a dome.

    Attributes:
        points: (N, 3, 3): each ray's birth, where it met the inner face, and where it left the outer one (NaN
            from where it was missed or lost).
        direction: (N, 3) unit, as it left; NaN for one that did not.
        cell_in, cell_out: (N,), the cells (an index into `ShellDome.cells`' rows); -1 for none.
        missed: (N,) bool: passed under the dome.
    """
    points: np.ndarray
    direction: np.ndarray
    cell_in: np.ndarray
    cell_out: np.ndarray
    missed: np.ndarray

    @property
    def through(self) -> np.ndarray:
        return np.isfinite(self.direction[:, 0])

    @property
    def kept(self) -> np.ndarray:
        """Left by the cell it came in by."""
        return self.through & (self.cell_in == self.cell_out)

    def report(self) -> Dict[str, float]:
        """As shares of all the rays: ``kept``, ``crosstalk`` (out by another cell), ``missed`` (under the
        dome), ``lost`` (in the glass and not out of its outer face)."""
        n = len(self.missed)
        kept, through, missed = (int(v.sum()) for v in (self.kept, self.through, self.missed))
        return {"kept": kept / n, "crosstalk": (through - kept) / n, "missed": missed / n,
                "lost": (n - through - missed) / n}


class ShellDome:
    """The shell mixer in 3D (module docstring).

    Args:
        width: The emitter's, E1E2: a disc's diameter. (Give a square's diagonal: its corners are seen too.)
        inner, outer: The heights of the dome's inner and outer faces above the emitter's middle, on the axis.
        n: The dome's index.
        min_share, max_angle_deg, max_channels: `march_shell`'s.

    Attributes:
        march: The 2D channels.
        rings: (first cell, cells, polar angle of P in radians) per ring.
        cells: The cells' P and Q, (C, 3) each, and each oval's constant, in a dict.
        foot_deg: The foot's angle from the axis.

    Raises:
        KohlerError: No such channels (`march_shell`).
        ValueError: A width or a height out of order.
    """

    def __init__(self, width: float, inner: float, outer: float, n: float = 1.5, *, min_share: float = 0.1,
                 max_angle_deg: float = 80.0, max_channels: int = 60) -> None:
        if not (0.0 < width and 0.0 < inner < outer):
            raise ValueError(f"a dome over an emitter: 0 < width and 0 < inner < outer, got {width}, {inner}, {outer}")
        self.width, self.inner, self.outer, self.n = float(width), float(inner), float(outer), float(n)
        half = 0.5 * self.width
        self.march = march_shell(((-half, 0.0), (half, 0.0)), (0.0, inner), (0.0, outer), n, min_share=min_share,
                                 max_angle_deg=max_angle_deg, max_channels=max_channels)
        ch = self.march.channels
        wide = math.dist(ch[0].p1, ch[0].p2)
        P, Q, A, B, rings = [], [], [], [], []
        start = 0
        for k, c in enumerate(ch):
            p, q = (np.mean([a, b], axis=0) for a, b in ((c.p1, c.p2), (c.q1, c.q2)))
            count = max(3, round(2.0 * math.pi * p[0] / wide))
            phi = 2.0 * math.pi * (np.arange(count) + 0.5 * (k % 2)) / count
            for out, v in ((P, p), (Q, q)):
                out.append(np.stack([v[0] * np.cos(phi), v[0] * np.sin(phi), np.full(count, v[1])], axis=1))
            A.append(np.full(count, math.hypot(*c.p1) + n * math.dist(c.p1, q)))
            B.append(np.full(count, n * math.dist(p, c.q1) - math.hypot(*c.q1)))
            rings.append((start, count, math.atan2(p[0], p[1])))
            start += count
        self.rings = tuple(rings)
        self.cells = {"P": np.vstack(P), "Q": np.vstack(Q), "inner": np.concatenate(A), "outer": np.concatenate(B),
                      "ring": np.repeat(np.arange(len(ch)), [r[1] for r in rings])}
        self.foot = min(math.atan2(*ch[-1].p2), math.atan2(*ch[-1].q2))
        self.foot_deg = math.degrees(self.foot)

    @property
    def count(self) -> int:
        """The cells."""
        return len(self.cells["ring"])

    # --- the faces ----------------------------------------------------------------------------------

    def _near(self, p: np.ndarray) -> np.ndarray:
        """(N, 9): the cells whose ovals may be the face along each p: the three nearest of each of the three
        rings about it."""
        first, count, polar = (np.array(v) for v in zip(*self.rings))
        theta = np.arctan2(np.hypot(p[:, 0], p[:, 1]), p[:, 2])
        ring = np.abs(theta[:, None] - polar[None, :]).argmin(axis=1)
        ring = np.clip(ring[:, None] + np.array([-1, 0, 1]), 0, len(polar) - 1)
        turn = (np.arctan2(p[:, 1], p[:, 0]) / (2.0 * math.pi))[:, None] * count[ring] - 0.5 * (ring % 2)
        j = np.rint(turn).astype(int)[:, :, None] + np.array([-1, 0, 1])
        return (first[ring][:, :, None] + j % count[ring][:, :, None]).reshape(len(p), 9)

    def _level(self, face: str, x: np.ndarray, cell: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """The face's oval's function and gradient at ``x``: positive in the hollow (inner), or outside
        (outer)."""
        r = np.linalg.norm(x, axis=-1)
        f = self.cells["Q" if face == "inner" else "P"][cell]
        to = x - f
        s = np.linalg.norm(to, axis=-1)
        sign = 1.0 if face == "inner" else -1.0
        return (sign * r + self.n * s - self.cells[face][cell],
                sign * x / r[..., None] + self.n * to / s[..., None])

    def level(self, face: str, x: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Where points are by a face, whole (no foot): a value that is 0 on it, positive towards E for the inner
        face and away from E for the outer (outside the glass, for both), its gradient, and the cell."""
        near = self._near(x)
        f, g = self._level(face, x[:, None, :], near)
        k, row = f.argmin(axis=1), np.arange(len(x))
        return f[row, k], g[row, k], near[row, k]

    def radius(self, face: str, u: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """The face along unit directions ``u`` from E, and the cell whose oval it is. ``face``: ``"inner"`` or
        ``"outer"``."""
        t, cell, _ = self.meet(face, np.zeros_like(u), u)
        return t, cell

    def meet(self, face: str, o: np.ndarray, d: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Where rays from inside a face cross it going out: the distance, the cell, and the unit normal there,
        outward. A ray from outside the sphere that holds the face, or that leaves every oval behind, is NaN."""
        o, d = np.asarray(o, dtype=float), np.asarray(d, dtype=float)
        reach = self.inner if face == "inner" else self.outer
        b, c = np.sum(o * d, axis=1), np.sum(o * o, axis=1)
        disc = b * b - c + reach * reach
        t0 = np.where(disc > 0.0, -b + np.sqrt(np.maximum(disc, 0.0)), np.nan)
        row, o9, d9 = np.arange(len(o)), o[:, None, :], d[:, None, :]
        start = t0
        for _ in range(2):                              # again from the face: its cells, not the sphere's
            near = self._near(np.nan_to_num(o + start[:, None] * d, nan=1.0))
            t = np.repeat(start[:, None], near.shape[1], axis=1)
            for _ in range(_STEPS):
                f, g = self._level(face, o9 + t[..., None] * d9, near)
                step = np.clip(np.nan_to_num(f / np.sum(g * d9, axis=-1)), -0.3 * reach, 0.3 * reach)
                t = t - step
                if not np.abs(step).max(initial=0.0) > 1e-13 * reach:
                    break
            good = np.abs(self._level(face, o9 + t[..., None] * d9, near)[0]) < 1e-10 * reach
            # the inner face is the first oval left, the outer one the last
            t = np.where(good & (t > 0.0), t, np.inf if face == "inner" else -np.inf)
            k = t.argmin(axis=1) if face == "inner" else t.argmax(axis=1)
            t, cell = t[row, k], near[row, k]
            start = t = np.where(np.isfinite(t), t, np.nan)
        g = self._level(face, o + t[:, None] * d, cell)[1]
        m = g / np.linalg.norm(g, axis=1, keepdims=True)
        return t, cell, m * (-1.0 if face == "inner" else 1.0)

    def over(self, p: np.ndarray) -> np.ndarray:
        """Points above the foot's cone."""
        return p[:, 2] > np.hypot(p[:, 0], p[:, 1]) / math.tan(self.foot)

    # --- rays ---------------------------------------------------------------------------------------

    def trace(self, points: Any, directions: Any) -> DomeTrace:
        """Rays from under the dome, traced out of it.

        Raises:
            ValueError: A ray that starts at or beyond the dome's inner height from E.
        """
        o, d = np.asarray(points, dtype=float), np.asarray(directions, dtype=float)
        d = d / np.linalg.norm(d, axis=1, keepdims=True)
        n = len(o)
        if not (np.linalg.norm(o, axis=1) < self.inner).all():
            raise ValueError("a ray starts outside the dome's hollow")
        pts = np.full((n, 3, 3), np.nan)
        pts[:, 0] = o
        out, cells = np.full((n, 3), np.nan), np.full((2, n), -1)
        t, cell, m = self.meet("inner", o, d)
        p = o + t[:, None] * d
        enters = np.isfinite(t) & self.over(p)
        r = np.flatnonzero(enters)
        pts[r, 1], cells[0, r] = p[r], cell[r]
        inside, _ = _refract(d[r], m[r], 1.0 / self.n)
        t, cell, m = self.meet("outer", p[r], inside)
        q = p[r] + t[:, None] * inside
        away, ok = _refract(inside, np.nan_to_num(m), self.n)
        ok &= np.isfinite(t) & self.over(q)
        pts[r[ok], 2], out[r[ok]], cells[1, r[ok]] = q[ok], away[ok], cell[ok]
        return DomeTrace(pts, out, cells[0], cells[1], ~enters)

    def report(self) -> Dict[str, Any]:
        """The dome in numbers (JSON-ready)."""
        return {"width": self.width, "inner": self.inner, "outer": self.outer, "n": self.n, "cells": self.count,
                "rings": len(self.rings), "foot_deg": self.foot_deg, "stopped": self.march.stopped,
                "under_the_foot": math.cos(self.foot) ** 2}


__all__ = ["DomeTrace", "ShellDome"]
