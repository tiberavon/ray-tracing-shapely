"""
Python-specific module: skew_trace -- a 3D ray through a revolved or extruded element, traced in its 2D section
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
PYTHON-SPECIFIC MODULE: skew_trace
===============================================================================
A solid made from a 2D section by a sweep keeps one component of every ray's optical momentum
(Chaves, Introduction to Nonimaging Optics, 2nd ed., Ch. 14 and §17.5):

- **Revolve** about an axis: the skew invariant h = ρ p_φ = ((x − P) × p) · u, at every refraction and
  reflection too (a surface of revolution's normal lies in the meridian plane, so the azimuthal momentum
  is tangent to it). The ray moves in its meridian half-plane (ρ, z) as a 2D ray in the **reduced**
  index n*² = n² − h²/ρ², and turns back where its meridian momentum vanishes, never inside ρ = |h|/n.
- **Extrude** along x₃: the momentum p₃ along the extrusion. The ray's projection on the section moves
  as a 2D ray in the reduced index n*² = n² − p₃², a constant in each uniform medium.

At a face of the section the 3D refraction keeps the momentum tangent to the face; in the section it is
Snell's law with the reduced index on both sides (the normal component from |p| = n*), and total internal
reflection where n*² of the far side is less than the tangent momentum squared. So the 2D section, traced
with the reduced indices, carries the 3D ray exactly (`C-GRIN-03`). The azimuth φ (dφ/dσ = h/ρ²) or x₃
(dx₃/dσ = p₃) is carried alongside, and the 3D ray is put back together from them.

- **`trace_skew(element, start, direction, ...)`**: the faces are the 2D glass's own spans (lines, arcs,
  conics, aspheres, splines), exactly, with their labels and mechanisms (refract, reflect, or none: the
  ray is absorbed, as the 3D bridge's absorbing face). In a uniform medium the reduced trace is followed in
  closed form (the 3D ray is straight: ρ² = (ρ₀ + p_ρ σ)² + (h σ / ρ₀)²); in a graded one
  (``medium``, a `grin.Medium` in the section's coordinates) by RK4 in σ, with steps shortened near the
  axis where the reduced index changes fast. A crossing is found where the signed distance to the outline
  changes sign over a step, refined by bisection.
- The start and direction are 3D, in the scene frame (a, b, c), c out of the 2D plane: the frame the 3D
  bridge reports rays in (`exit_rays_3d`).
===============================================================================
"""

from __future__ import annotations

import math
import weakref
from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence, Tuple, Union

import numpy as np

from .grin import GrinError, Medium

XY = Tuple[float, float]


@dataclass(frozen=True)
class SkewEvent:
    """A ray meeting a face of the section.

    Attributes:
        label: The face's short label (None when the element gives none).
        span: Its span index.
        kind: ``"refract"``, ``"tir"`` (a refracting face that reflects), ``"reflect"`` (a mirror) or
            ``"absorb"``.
        point: (3,) where, in the scene frame (a, b, c).
        direction: (3,) the unit direction after the event (before it, for ``"absorb"``).
        opl: The optical path from the start to the event.
        flux: The ray's flux after the event, the start's being 1 (Fresnel transmittance at each
            refraction, ``reflectance`` at each mirror, 0 once absorbed).
    """

    label: Optional[str]
    span: int
    kind: str
    point: np.ndarray
    direction: np.ndarray
    opl: float
    flux: float = 1.0


@dataclass(frozen=True)
class SkewTrace:
    """A 3D ray traced in a section.

    Attributes:
        generator: ``"revolve"`` or ``"extrude"``.
        invariant: The kept momentum: h (revolve) or p₃ (extrude).
        section: (k, 2) the reduced trace, in the scene's 2D frame (a revolve's meridian half-plane is laid
            on the section: a point at distance ρ from the axis is drawn at ρ to its left).
        points: (k, 3) the 3D ray at the same samples, in the scene frame (a, b, c).
        events: The faces met, in order.
        end: (3,) the last point.
        end_direction: (3,) the unit direction there.
        opl: The optical path to the end.
        flux: The flux at the end, the start's being 1 (see `SkewEvent.flux`).
        ended: ``"end"`` (the end function changed sign), ``"escaped"`` (outside a ball holding the solid,
            in a uniform medium, moving away), ``"s_max"``, ``"absorbed"``, ``"events"`` (``max_events``
            reached) or ``"steps"``.
    """

    generator: str
    invariant: float
    section: np.ndarray
    points: np.ndarray
    events: Tuple[SkewEvent, ...]
    end: np.ndarray
    end_direction: np.ndarray
    opl: float
    ended: str
    flux: float = 1.0

    @property
    def labels(self) -> Tuple[Optional[str], ...]:
        return tuple(e.label for e in self.events)


# --- the section's outline ---------------------------------------------------------------------------

class _Outline:
    """The element's closed outline: signed distance (positive inside) and the face at a point."""

    def __init__(self, element: Any) -> None:
        from ..core.glass_spans import glass_spans, outline_coords  # noqa: PLC0415
        path = getattr(element, "path", None)
        if not path:
            raise GrinError(f"{type(element).__name__} has no outline (path) to trace in")
        self.spans = glass_spans(path)
        ring = outline_coords(path)
        area = 0.5 * sum(ring[i][0] * ring[(i + 1) % len(ring)][1] - ring[(i + 1) % len(ring)][0] * ring[i][1]
                         for i in range(len(ring)))
        if area == 0.0:
            raise GrinError("the outline encloses no area")
        self._flip = -1.0 if area < 0.0 else 1.0          # outward_normal_at assumes counter-clockwise
        xs, ys = [q[0] for q in ring], [q[1] for q in ring]
        self.scale = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
        self.ring = np.array(ring, dtype=float)
        self._boxes = []
        for sp in self.spans:
            c = np.array(sp.coords(1e-3 * self.scale), dtype=float)
            pad = 1e-3 * self.scale                         # the polyline is within its sag of the curve
            self._boxes.append((c[:, 0].min() - pad, c[:, 0].max() + pad, c[:, 1].min() - pad, c[:, 1].max() + pad))
        k = len(self.spans)
        self._vertex = []                                   # pseudo-normal where span i ends and i+1 starts
        for i in range(k):
            a, b = self.spans[i], self.spans[(i + 1) % k]
            na, nb = self._closest(a, a.end)[2], self._closest(b, b.start)[2]
            v = na + nb
            self._vertex.append(v / np.linalg.norm(v) if np.linalg.norm(v) > 1e-12 else na)
        labels = getattr(element, "get_functional_label", None)
        mechs = getattr(element, "_edge_mechanisms", {}) or {}
        self.labels, self.mechanisms = [], []
        for sp in self.spans:
            lab = labels(sp.index) if callable(labels) else None
            short = lab[0] if lab else None
            self.labels.append(short)
            if short is None and not mechs:
                self.mechanisms.append("refract")       # a plain glass: every face refracts
            else:
                m = mechs.get(short)
                self.mechanisms.append(None if m is None else getattr(m, "value", m))

    def _closest(self, sp: Any, q: XY) -> Tuple[float, XY, np.ndarray, int]:
        """(distance, foot, outward unit normal there, end) for one span: end is -1 at its start, +1 at
        its end, 0 between."""
        if sp.is_freeform:
            shape = sp.shape
            d, p = shape.nearest(q)
            foot = shape.point(p)
            ln = shape.left_normal(p)
            tol = 1e-12 * max(1.0, abs(shape.hi - shape.lo))
            at = -1 if abs(p - shape.p_start) <= tol else (1 if abs(p - shape.p_end) <= tol else 0)
            return d, foot, -self._flip * np.array(ln, dtype=float), at
        if not sp.is_arc:
            (sx, sy), (ex, ey) = sp.start, sp.end
            dx, dy = ex - sx, ey - sy
            L2 = dx * dx + dy * dy
            t = ((q[0] - sx) * dx + (q[1] - sy) * dy) / L2 if L2 > 0.0 else 0.0
            at = -1 if t <= 0.0 else (1 if t >= 1.0 else 0)
            t = min(max(t, 0.0), 1.0)
            foot = (sx + t * dx, sy + t * dy)
            L = math.sqrt(L2)
            return math.dist(q, foot), foot, self._flip * np.array([dy / L, -dx / L]), at
        cx, cy = sp.center
        ang = math.atan2(q[1] - cy, q[0] - cx)
        a0 = math.atan2(sp.start[1] - cy, sp.start[0] - cx)
        t = (sp.direction * (ang - a0)) % (2.0 * math.pi)
        if t <= sp.sweep:
            foot, at = (cx + sp.radius * math.cos(ang), cy + sp.radius * math.sin(ang)), 0
        else:
            to_start, to_end = math.dist(q, sp.start), math.dist(q, sp.end)
            foot, at = (sp.start, -1) if to_start <= to_end else (sp.end, 1)
        radial = np.array([(foot[0] - cx) / sp.radius, (foot[1] - cy) / sp.radius])
        return math.dist(q, foot), foot, self._flip * sp.direction * radial, at

    def nearest(self, q: XY) -> Tuple[float, int, XY, np.ndarray, int]:
        """(distance, span, foot, outward normal, end) of the outline's point nearest ``q``."""
        best = (math.inf, -1, (0.0, 0.0), np.zeros(2), 0)
        for i, sp in enumerate(self.spans):
            x0, x1, y0, y1 = self._boxes[i]
            lower = math.hypot(max(x0 - q[0], 0.0, q[0] - x1), max(y0 - q[1], 0.0, q[1] - y1))
            if lower >= best[0]:
                continue
            d, foot, nrm, at = self._closest(sp, q)
            if d < best[0]:
                best = (d, i, foot, nrm, at)
        return best

    def signed(self, q: XY) -> float:
        """The distance to the outline, positive inside."""
        d, i, foot, nrm, at = self.nearest(q)
        if at == -1:
            nrm = self._vertex[i - 1]                       # a corner: its pseudo-normal decides the side
        elif at == 1:
            nrm = self._vertex[i]
        side = (q[0] - foot[0]) * nrm[0] + (q[1] - foot[1]) * nrm[1]
        return -d if side > 0.0 else d

    def face(self, q: XY) -> Tuple[int, np.ndarray]:
        """The span at ``q`` (a point on the outline) and its outward unit normal there."""
        _, i, _, nrm, _ = self.nearest(q)
        return i, nrm


_OUTLINES: "weakref.WeakKeyDictionary[Any, Tuple[int, _Outline]]" = weakref.WeakKeyDictionary()


def _outline(element: Any) -> _Outline:
    """The element's outline, kept while its path is the same object."""
    path = getattr(element, "path", None)
    try:
        kept = _OUTLINES.get(element)
    except TypeError:                                   # not weakly referenceable
        return _Outline(element)
    if kept is not None and kept[0] == id(path):
        return kept[1]
    out = _Outline(element)
    _OUTLINES[element] = (id(path), out)
    return out


# --- the reduced flow ----------------------------------------------------------------------------------

class _Flow:
    """The reduced ray in one medium: state y = [q₀, q₁, p₀, p₁, opl, s, w] in the section's own
    coordinates (revolve: q = (ρ, z), w = φ; extrude: q = scene (a, b), w = c)."""

    def __init__(self, revolve: bool, invariant: float, n: Union[float, Medium]) -> None:
        self.revolve, self.k = revolve, float(invariant)
        self.uniform = not isinstance(n, Medium)
        self.medium = n
        if self.uniform:
            self.n = float(n)
            if not self.n > 0.0:
                raise GrinError(f"an index is positive, got {n!r}")

    def n2(self, q: np.ndarray) -> float:
        """The 3D medium's n² at q."""
        return self.n * self.n if self.uniform else float(self.medium.n2(q))

    def nstar2(self, q: np.ndarray) -> float:
        if self.revolve:
            rho = float(q[0])
            return self.n2(q) - (self.k * self.k / (rho * rho) if self.k != 0.0 else 0.0)
        return self.n2(q) - self.k * self.k

    def _rate(self, y: np.ndarray) -> np.ndarray:
        q, p = y[:2], y[2:4]
        n2 = float(self.medium.n2(q))
        g = np.array(self.medium.half_grad_n2(q), dtype=float)
        if self.revolve:
            rho = float(q[0])
            g[0] += self.k * self.k / rho ** 3
            w = self.k / (rho * rho)
        else:
            w = self.k
        return np.array([p[0], p[1], g[0], g[1], n2, math.sqrt(max(n2, 0.0)), w])

    def advance(self, y: np.ndarray, dsig: float) -> np.ndarray:
        if not self.uniform:
            k1 = self._rate(y)
            k2 = self._rate(y + 0.5 * dsig * k1)
            k3 = self._rate(y + 0.5 * dsig * k2)
            k4 = self._rate(y + dsig * k3)
            return y + dsig / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        out = y.copy()
        n = self.n
        out[4] += n * n * dsig
        out[5] += n * dsig
        if not self.revolve or self.k == 0.0:
            out[0:2] += y[2:4] * dsig
            if not self.revolve:
                out[6] += self.k * dsig
            return out
        rho0, prho = float(y[0]), float(y[2])               # the straight 3D ray, seen in its meridian
        a = rho0 + prho * dsig
        b = self.k * dsig / rho0
        rho = math.hypot(a, b)
        out[0] = rho
        out[1] = y[1] + y[3] * dsig
        out[2] = (a * prho + b * self.k / rho0) / rho
        out[6] = y[6] + math.atan2(b, a)
        return out


# --- the tracer -----------------------------------------------------------------------------------------

def _generator(element: Any, generator: Any) -> Any:
    from .generators import Extrude, Revolve, generator_from_dict, generator_of  # noqa: PLC0415
    g = generator if generator is not None else generator_of(element)
    if isinstance(g, dict):
        g = generator_from_dict(g)
    if not isinstance(g, (Revolve, Extrude)):
        raise GrinError(f"{type(element).__name__}: a skew ray is traced in the section of a revolve or an "
                        f"extrude; got {g!r} (pass generator=, or declare one on the element)")
    return g


def trace_skew(element: Any, start: Sequence[float], direction: Sequence[float], *, generator: Any = None,
               n: Optional[float] = None, medium: Optional[Medium] = None, n_outside: float = 1.0,
               ds: Optional[float] = None, s_max: Optional[float] = None,
               end: Optional[Callable[[XY], float]] = None, max_events: int = 50, near_axis: float = 0.05,
               fresnel: bool = True, reflectance: float = 1.0, max_steps: int = 1_000_000) -> SkewTrace:
    """Trace a 3D ray through a revolved or extruded element in its 2D section, with the reduced index.

    Args:
        element: A 2D glass with an outline (``path``): a prism, a lens, an SMS element. Its spans are the
            faces; their labels and mechanisms (``_edge_mechanisms``: refract, reflect, none for an absorber)
            are the element's. A glass with no labels refracts at every face.
        start: (3,) the ray's start, scene frame (a, b, c).
        direction: (3,) its direction (normalised here).
        generator: A ``generators.Revolve`` or ``Extrude`` (or its dict); default the one declared on the
            element. An extrusion is taken as infinite (its end caps are not traced).
        n: The glass's index (default the element's ``refIndex``); ignored when ``medium`` is given.
        medium: A graded index inside the glass, a 2D `grin.Medium` in the section's coordinates: (ρ, z)
            for a revolve (ρ from the axis, to the left of its direction; z along it from its point), the
            scene's (a, b) for an extrude.
        n_outside: The index around the element.
        ds: The step, in 3D arc length, at which crossings are looked for (and the RK4 step in a graded
            medium); default 1/400 of the outline's size. A ray that enters and leaves within one step (a
            graze across a corner) is not seen.
        s_max: Stop after this 3D arc length (default 100 times the outline's size).
        end: An end function of the section point (scene a, b): the trace stops where it changes sign. Once
            the ray has escaped (below) it is looked for in one closed-form step to ``s_max``, so beyond the
            element it should change sign once at most (a plane does).
        max_events: Stop after this many faces.
        near_axis: In a graded medium, a revolve's step is at most this fraction of ρ (the reduced index
            changes on the scale of ρ near the axis).
        fresnel: Weigh the flux by the unpolarised Fresnel transmittance at each refraction, ½(t_s + t_p)
            from the 3D angles (the 3D bridge's rule; its reflected branch is not followed here).
        reflectance: A mirror face's reflectance.
        max_steps: A bound on the steps.

    Raises:
        GrinError: No outline, no sweep, a zero direction, a start where the ray cannot be (n*² ≤ 0).
    """
    from .generators import Revolve  # noqa: PLC0415
    gen = _generator(element, generator)
    revolve = isinstance(gen, Revolve)
    outline = _outline(element)
    x0 = np.asarray(start, dtype=float)
    d0 = np.asarray(direction, dtype=float)
    if x0.shape != (3,) or d0.shape != (3,):
        raise GrinError("start and direction are 3-vectors in the scene frame (a, b, c)")
    if not np.linalg.norm(d0) > 0.0:
        raise GrinError("the direction is not zero")
    d0 = d0 / np.linalg.norm(d0)
    n_glass = medium if medium is not None else float(n if n is not None else getattr(element, "refIndex", math.nan))
    if not isinstance(n_glass, Medium) and not n_glass > 0.0:
        raise GrinError(f"{type(element).__name__}: give n, the glass's index")
    ds = float(ds) if ds is not None else outline.scale / 400.0
    s_max = float(s_max) if s_max is not None else 100.0 * outline.scale
    if not (ds > 0.0 and s_max > 0.0):
        raise GrinError("ds and s_max are positive")

    if revolve:
        P = np.array([gen.point[0], gen.point[1], 0.0])
        U = np.array([gen.direction[0], gen.direction[1], 0.0])
        U = U / np.linalg.norm(U)
        E1 = np.array([-U[1], U[0], 0.0])                  # left of the axis, in the plane
        E2 = np.cross(U, E1)                               # = +c

        def to_scene2(q: np.ndarray) -> XY:
            return (P[0] + q[0] * E1[0] + q[1] * U[0], P[1] + q[0] * E1[1] + q[1] * U[1])

        def from_scene2(v: np.ndarray) -> np.ndarray:      # a 2D scene vector in (ρ, z)
            return np.array([v[0] * E1[0] + v[1] * E1[1], v[0] * U[0] + v[1] * U[1]])

        def to_3d(y: np.ndarray, invariant: float) -> Tuple[np.ndarray, np.ndarray]:
            rho, z, prho, pz, phi = y[0], y[1], y[2], y[3], y[6]
            er = math.cos(phi) * E1 + math.sin(phi) * E2
            ephi = -math.sin(phi) * E1 + math.cos(phi) * E2
            pphi = invariant / rho if invariant != 0.0 else 0.0
            p = prho * er + pz * U + pphi * ephi
            return P + z * U + rho * er, p / np.linalg.norm(p)
    else:
        def to_scene2(q: np.ndarray) -> XY:
            return (float(q[0]), float(q[1]))

        def from_scene2(v: np.ndarray) -> np.ndarray:
            return np.asarray(v, dtype=float)

        def to_3d(y: np.ndarray, invariant: float) -> Tuple[np.ndarray, np.ndarray]:
            p = np.array([y[2], y[3], invariant])
            return np.array([y[0], y[1], y[6]]), p / np.linalg.norm(p)

    # the start, in the section
    inside = outline.signed(to_scene2(_section_point(x0, revolve, P if revolve else None,
                                                      U if revolve else None))) > 0.0
    n3_start = n_glass if inside else n_outside
    if isinstance(n3_start, Medium):
        q_try = _section_point(x0, revolve, P if revolve else None, U if revolve else None)
        n_start = math.sqrt(max(float(n3_start.n2(q_try)), 0.0))
    else:
        n_start = float(n3_start)
    p3d = n_start * d0
    if revolve:
        r = x0 - P
        z0 = float(r @ U)
        rp = r - z0 * U
        rho0 = float(np.linalg.norm(rp))
        if rho0 > 1e-12 * outline.scale:
            er = rp / rho0
        else:
            rho0 = 0.0
            pp = p3d - float(p3d @ U) * U
            er = pp / np.linalg.norm(pp) if np.linalg.norm(pp) > 1e-15 else E1
        phi0 = math.atan2(float(er @ E2), float(er @ E1))
        ephi = np.cross(U, er)
        invariant = rho0 * float(p3d @ ephi)
        y = np.array([rho0, z0, float(p3d @ er), float(p3d @ U), 0.0, 0.0, phi0])
    else:
        invariant = float(p3d[2])
        y = np.array([x0[0], x0[1], p3d[0], p3d[1], 0.0, 0.0, x0[2]])

    def flow_for(inside_now: bool) -> _Flow:
        return _Flow(revolve, invariant, n_glass if inside_now else n_outside)

    flow = flow_for(inside)
    if not flow.nstar2(y[:2]) > 0.0 and not (revolve and invariant == 0.0):
        raise GrinError("the ray cannot start there: n*² ≤ 0")

    def region_g(yy: np.ndarray, inside_now: bool) -> float:
        s = outline.signed(to_scene2(yy[:2]))
        return s if inside_now else -s

    end_sign = 0.0
    if end is not None:
        e0 = float(end(to_scene2(y[:2])))
        end_sign = 1.0 if e0 >= 0.0 else -1.0

    # a ball holding the solid, in the section's own coordinates (a revolve's: centred on the axis, so the
    # 3D distance to its centre is |q - c| too): a ray outside it, in a uniform medium and moving away, has
    # left for good
    if revolve:
        own = np.array([from_scene2(np.array([a - P[0], b - P[1]])) for a, b in outline.ring])
        centre = np.array([0.0, 0.5 * (own[:, 1].min() + own[:, 1].max())])
    else:
        own = outline.ring
        centre = 0.5 * (own.min(axis=0) + own.max(axis=0))
    ball = float(np.linalg.norm(own - centre, axis=1).max()) * (1.0 + 1e-9) + 1e-9 * outline.scale

    rows, events = [y], []
    flux = 1.0
    free = False
    ended = "steps"
    g_prev = region_g(y, inside)
    for _ in range(max_steps):
        speed = math.sqrt(max(flow.n2(y[:2]), 1e-300))
        step = ds
        if flow.uniform:
            if not inside:
                r = y[:2] - centre
                if float(r @ r) > ball * ball and float(r @ y[2:4]) >= 0.0:
                    if end is None or free:
                        ended = "escaped"
                        break
                    free = True                            # one step to s_max, looking for the end
            # the section point moves at most the 3D arc length (|dq/ds| = |p*| / n ≤ 1): a step no longer
            # than the distance to the outline cannot cross it
            step = s_max - y[5] if free else max(ds, 0.9 * abs(g_prev))
        elif revolve and invariant != 0.0:
            step = min(step, max(near_axis * abs(float(y[0])), 1e-9 * outline.scale))
        last = s_max - y[5] <= step * (1.0 + 1e-12)
        if last:
            step = max(s_max - y[5], 0.0)
        dsig = step / speed
        y_new = flow.advance(y, dsig)

        crossings = []
        if g_prev > 0.0:
            g_new = region_g(y_new, inside)
            if g_new <= 0.0:
                crossings.append(("face", lambda yy: region_g(yy, inside), g_prev, g_new))
        if end is not None:
            e_new = end_sign * float(end(to_scene2(y_new[:2])))
            if e_new <= 0.0:
                e_old = end_sign * float(end(to_scene2(y[:2])))
                crossings.append(("end", lambda yy: end_sign * float(end(to_scene2(yy[:2]))), e_old, e_new))
        if crossings:
            first = min(((_root(lambda f, fn=fn: fn(flow.advance(y, f * dsig)), f0, f1, outline.scale), what)
                         for what, fn, f0, f1 in crossings), key=lambda r: r[0])
            y = flow.advance(y, first[0] * dsig)
            rows.append(y)
            if first[1] == "end":
                ended = "end"
                break
            # a face: refract, reflect, or absorb
            i, nu2 = outline.face(to_scene2(y[:2]))
            nu = from_scene2(nu2)
            nu = nu / np.linalg.norm(nu)
            t = np.array([-nu[1], nu[0]])
            p = y[2:4]
            mech = outline.mechanisms[i]
            pt, pn = float(p @ t), float(p @ nu)
            if mech is None:
                kind = "absorb"
                flux = 0.0
            elif mech == "reflect":
                kind = "reflect"
                flux *= float(reflectance)
                y = y.copy()
                y[2:4] = p - 2.0 * pn * nu
            else:
                other = flow_for(not inside)
                far = other.nstar2(y[:2]) - pt * pt
                y = y.copy()
                if far > 0.0:
                    kind = "refract"
                    if fresnel:
                        n1, n2 = math.sqrt(flow.n2(y[:2])), math.sqrt(other.n2(y[:2]))
                        ci, ct = abs(pn) / n1, math.sqrt(far) / n2
                        rs = (n1 * ci - n2 * ct) / (n1 * ci + n2 * ct)
                        rp = (n2 * ci - n1 * ct) / (n2 * ci + n1 * ct)
                        flux *= 1.0 - 0.5 * (rs * rs + rp * rp)
                    y[2:4] = pt * t + math.copysign(math.sqrt(far), pn) * nu
                    inside = not inside
                    flow = other
                else:
                    kind = "tir"
                    y[2:4] = p - 2.0 * pn * nu
            point, dirn = to_3d(y, invariant)
            events.append(SkewEvent(outline.labels[i], outline.spans[i].index, kind, point, dirn, float(y[4]), flux))
            rows[-1] = y
            if kind == "absorb":
                ended = "absorbed"
                break
            if len(events) >= max_events:
                ended = "events"
                break
            g_prev = region_g(y, inside)
            continue
        rows.append(y_new)
        y = y_new
        g_prev = region_g(y, inside)
        if last:
            ended = "escaped" if free else "s_max"
            break
    Y = np.array(rows)
    pts3, dirs3 = zip(*(to_3d(row, invariant) for row in Y))
    section = np.array([to_scene2(row[:2]) for row in Y])
    return SkewTrace("revolve" if revolve else "extrude", float(invariant), section, np.array(pts3),
                     tuple(events), np.array(pts3[-1]), np.array(dirs3[-1]), float(Y[-1, 4]), ended, flux)


def _root(fn: Callable[[float], float], f0: float, f1: float, scale: float) -> float:
    """The fraction of a step where ``fn`` (positive at 0, ``f0``; not positive at 1, ``f1``) first reaches
    zero: the Illinois form of regula falsi on the bracket, falling back to halving, returning the bracket's
    far end (where fn ≤ 0, so the point is on or just past the crossing)."""
    lo, hi, flo, fhi = 0.0, 1.0, float(f0), float(f1)
    side = 0
    for _ in range(200):
        if hi - lo < 1e-14 or -fhi <= 1e-15 * scale:
            break
        x = (lo * fhi - hi * flo) / (fhi - flo) if flo != fhi else 0.5 * (lo + hi)
        if not (lo < x < hi) or side > 4:
            x, side = 0.5 * (lo + hi), 0
        fx = fn(x)
        if fx <= 0.0:
            hi, fhi = x, fx
            if side == -1:
                flo *= 0.5
            side = -1 if side >= 0 else side - 1
        else:
            lo, flo = x, fx
            if side == 1:
                fhi *= 0.5
            side = 1 if side <= 0 else side + 1
    return hi


def _section_point(x: np.ndarray, revolve: bool, P: Optional[np.ndarray], U: Optional[np.ndarray]) -> np.ndarray:
    """A 3D point's place in the section's own coordinates: (ρ ≥ 0, z) for a revolve, (a, b) for an extrude."""
    if not revolve:
        return np.array([x[0], x[1]])
    r = x - P
    z = float(r @ U)
    return np.array([float(np.linalg.norm(r - z * U)), z])


__all__ = ["SkewEvent", "SkewTrace", "trace_skew"]
