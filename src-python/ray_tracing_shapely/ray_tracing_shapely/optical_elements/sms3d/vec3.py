"""
Python-specific module: 3D vectors, fronts and the SMS chain step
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
3D vectors, fronts and the SMS chain step (Chaves §9.9, eq. 9.43-9.49)
===============================================================================
The 2D SMS primitives (`prisms.nonimaging_geometry`: rfr, rfnrm, ccoptpt,
coptsl) are dimension-free in their formulas; here they are written for
3-vectors.

A front is what an RR lens couples: a point G or a flat wavefront through Q
with the light's unit direction d, in a medium of index n. Its optical path
to a point P is n |P - G| or n (P - Q).d: the path of the light between the
front and P, whichever way it goes. A ray leaving P toward the front runs
down that path's gradient (`Front3D.toward`); a ray arriving at P from it runs
up it (`Front3D.arriving`).

`chain_step`: from a known point q with its normal, a ray arriving with a
known direction is refracted into the glass; the new point on the other face
is where the optical path to the target front, n_glass t + target.path(q + t v),
equals what is left of S (a quadratic for a point front, linear for a flat
one: ccoptpt and coptsl), and its normal sends the ray toward the target
(rfnrm). Every step keeps its optical path exactly: the check of C-SMS3D-02.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import NamedTuple, Optional

import numpy as np


class SMSPoint3D(NamedTuple):
    """A point of a designed face and its unit normal (oriented as the step left it)."""
    p: np.ndarray
    n: np.ndarray


class ChainError(ValueError):
    """A chain step without a solution: total internal reflection, or no point at the required path."""


def nrm(v) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def refract(d: np.ndarray, normal: np.ndarray, n1: float, n2: float) -> Optional[np.ndarray]:
    """The direction of travel after refraction of a ray travelling along ``d`` (unit) from index n1 into n2
    at a surface of unit ``normal`` (either orientation); None on total internal reflection."""
    m = normal if float(np.dot(normal, d)) < 0.0 else -normal          # m opposes the travel
    c = -float(np.dot(m, d))
    r = n1 / n2
    k = 1.0 - r * r * (1.0 - c * c)
    if k < 0.0:
        return None
    return nrm(r * d + (r * c - math.sqrt(k)) * m)


def refraction_normal(d_in: np.ndarray, d_out: np.ndarray, n1: float, n2: float) -> np.ndarray:
    """The unit normal that refracts ``d_in`` (index n1) into ``d_out`` (index n2): rfnrm, eq. 21.163."""
    return nrm(n1 * d_in - n2 * d_out)


@dataclass(frozen=True)
class Front3D:
    """A point (``kind`` "point", at G) or a flat wavefront ("plane", through Q, the light's direction d),
    in a medium of index n."""
    kind: str
    at: np.ndarray
    n: float = 1.0
    d: Optional[np.ndarray] = None

    @classmethod
    def point(cls, G, n: float = 1.0) -> "Front3D":
        return cls("point", np.asarray(G, dtype=float), float(n))

    @classmethod
    def plane(cls, Q, d, n: float = 1.0) -> "Front3D":
        return cls("plane", np.asarray(Q, dtype=float), float(n), nrm(d))

    def path(self, P) -> float:
        """The optical path between the front and P."""
        P = np.asarray(P, dtype=float)
        if self.kind == "point":
            return self.n * float(np.linalg.norm(P - self.at))
        return self.n * float(np.dot(P - self.at, self.d))

    def toward(self, P) -> np.ndarray:
        """The direction of a ray leaving P that reaches the front along its optical path."""
        if self.kind == "point":
            return nrm(self.at - np.asarray(P, dtype=float))
        return -self.d

    def arriving(self, P) -> np.ndarray:
        """The direction of the front's light arriving at P."""
        return -self.toward(P)

    def mirrored(self, axis: int) -> "Front3D":
        """The front mirrored in the plane where coordinate ``axis`` is zero."""
        f = np.ones(3)
        f[axis] = -1.0
        return Front3D(self.kind, self.at * f, self.n, None if self.d is None else self.d * f)


def _reach(q: np.ndarray, v: np.ndarray, n_glass: float, target: Front3D, S: float) -> float:
    """t > 0 with n_glass t + target.path(q + t v) = S (ccoptpt for a point, coptsl for a plane)."""
    if target.kind == "plane":
        den = n_glass + target.n * float(np.dot(v, target.d))
        if abs(den) < 1e-300:
            raise ChainError("the ray runs along the target wavefront")
        t = (S - target.path(q)) / den
        if not t > 0.0:
            raise ChainError("no point ahead at the required optical path")
        return t
    w = target.at - q
    nb, nt = n_glass, target.n
    a = nt * nt - nb * nb
    b = -2.0 * nt * nt * float(np.dot(w, v)) + 2.0 * S * nb
    c = nt * nt * float(np.dot(w, w)) - S * S
    if abs(a) < 1e-14:
        roots = [-c / b] if b != 0.0 else []
    else:
        disc = b * b - 4.0 * a * c
        if disc < 0.0:
            raise ChainError("no point at the required optical path")
        sq = math.sqrt(disc)
        roots = [(-b - sq) / (2.0 * a), (-b + sq) / (2.0 * a)]
    good = [t for t in roots if t > 0.0 and S - nb * t >= -1e-12 * max(1.0, abs(S))]
    if not good:
        raise ChainError("no point ahead at the required optical path")
    return min(good)


def chain_step(q: np.ndarray, normal: np.ndarray, d_in: np.ndarray, n_in: float, n_glass: float,
               target: Front3D, S_left: float) -> SMSPoint3D:
    """One SMS step: the ray arriving at ``q`` along ``d_in`` (index n_in) is refracted by ``normal`` into the
    glass (n_glass); the new point is where n_glass t + target.path(point) = ``S_left``, its normal the one
    that sends the ray on toward ``target``.

    Raises:
        ChainError: Total internal reflection at q, or no point at the required path.
    """
    v = refract(d_in, normal, n_in, n_glass)
    if v is None:
        raise ChainError("total internal reflection at the known point")
    t = _reach(q, v, n_glass, target, S_left)
    P = q + t * v
    out = target.toward(P)
    return SMSPoint3D(P, refraction_normal(v, out, n_glass, target.n))


__all__ = ["ChainError", "Front3D", "SMSPoint3D", "chain_step", "nrm", "refract", "refraction_normal"]
