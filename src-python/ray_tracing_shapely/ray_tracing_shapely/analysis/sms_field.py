"""
Python-specific module: sms field -- the vector flux through an SMS lens from its own edge rays, and where its surfaces bend the field lines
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
PYTHON-SPECIFIC MODULE: sms field
===============================================================================
Behind a lens the field of a Lambertian source is not analytic, but at each
point it is still bounded by two edge rays: the rays from the source's two
edges that reach that point through the lens (Field Theory of Nonimaging
Optics, §4.1, §4.3-4.5: **D** after an interface follows from the cone of
edge rays refracted there). An SMS lens is designed by exactly those rays,
so its field follows from its own design, with no Monte Carlo trace:

- **J at a point** (`SMSField.vector_flux`): the light reaching it, found by
  tracing back from each point of the exit surface toward it, through both
  surfaces, to the source: the lit stretches are its windows, each bounded by
  a ray from a source edge or one through an end of a surface (a lens's rim:
  E1's light reaches R1 only through the rim). Per window, J along the
  bisector of its two edge rays, magnitude 2 n sin(alpha / 2), alpha the
  angle between them (`C-FIELD-01`), in units of the source's basic radiance
  L*; the windows summed.
- **Across a refracting surface** (`SMSField.refraction`): at a point of the
  exit surface, the edge rays inside (through the entrance only) and outside
  (refracted there). J.N is the same on both sides (the étendue crossing the
  surface is conserved, Field Theory §4.1); the angle between J inside and J
  outside is how much the surface bends the field lines there, the
  **refractive disturbance**. It is zero where the surface is quasipotential
  (Field Theory §4.1-4.2: D normal to it, the flux tubes continuous across
  it), and its size along the surface says how far from that the surface
  is: a guide for sculpting it, beside `measured_field.mirror_disturbance` for
  mirrors.

A point that one edge's rays do not reach (it lies outside the light the
lens passes) has no field here: None, or a refusal saying which edge.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

XY = Tuple[float, float]


class SMSFieldError(ValueError):
    """A point or a surface the edge rays do not reach, with which edge."""


def _nrm(v: XY) -> XY:
    m = math.hypot(*v)
    return (v[0] / m, v[1] / m)


def _dot(a: XY, b: XY) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _cross(a: XY, b: XY) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _refract(d: XY, normal: XY, n1: float, n2: float) -> Optional[XY]:
    """The refracted unit direction of travel (None: total internal reflection)."""
    nn = normal if _dot(d, normal) > 0 else (-normal[0], -normal[1])   # along the travel
    c = _dot(d, nn)
    eta = n1 / n2
    k = 1.0 - eta * eta * (1.0 - c * c)
    if k < 0:
        return None
    t = (eta * d[0] + (math.sqrt(k) - eta * c) * nn[0], eta * d[1] + (math.sqrt(k) - eta * c) * nn[1])
    return _nrm(t)


def _flux(u1: XY, u2: XY, n: float) -> XY:
    """J of the light between two edge rays (unit directions of travel), in units of L*."""
    s = (u1[0] + u2[0], u1[1] + u2[1])
    m = math.hypot(*s)
    alpha = math.atan2(abs(_cross(u1, u2)), _dot(u1, u2))
    return (2.0 * n * math.sin(alpha / 2) * s[0] / m, 2.0 * n * math.sin(alpha / 2) * s[1] / m)


def _bisect(f, a: float, b: float, fa: float) -> float:
    for _ in range(100):
        m = 0.5 * (a + b)
        fm = f(m)
        if fm is None:
            return m
        if (fm > 0) == (fa > 0):
            a, fa = m, fm
        else:
            b = m
        if b - a < 1e-15:
            break
    return 0.5 * (a + b)


@dataclass(frozen=True)
class Crossing:
    """The field on both sides of a point of a refracting surface.

    Attributes:
        point: The surface point; normal: its unit normal.
        j_in, j_out: J just inside and just outside (units of L*).
        flux_in, flux_out: J.N on each side (the étendue crossing per unit length: equal).
        bend_deg: The angle from J inside to J outside, signed counter-clockwise: the refractive
            disturbance (zero on a quasipotential surface).
    """
    point: XY
    normal: XY
    j_in: XY
    j_out: XY
    flux_in: float
    flux_out: float
    bend_deg: float

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


class SMSField:
    """The field of a Lambertian source through a two-surface lens, from its edge rays. The light is assumed
    to pass both surfaces once (refraction only, no partial reflection, no light around the lens).

    Args:
        glass: The lens (a glass whose two refracting edges are labelled, an RR lens's ``N`` and ``X``).
        source: The source's two edges, (E1, E2), in the medium before the lens.
        n_glass: The lens's index; ``n_out`` the medium's around it.
        entrance, exit: The labels of the entrance and exit edges.
        fan: How finely each edge's fan is scanned before the roots are refined.
    """

    def __init__(self, glass: Any, source: Tuple[XY, XY], n_glass: float, entrance: str = "N", exit: str = "X",
                 n_out: float = 1.0, fan: int = 400) -> None:
        from ..core.glass_spans import glass_spans  # noqa: PLC0415
        labels = {k: v[0] for k, v in (getattr(glass, "_functional_labels", None) or {}).items()}
        spans = {sp.index: sp for sp in glass_spans(glass.path)}
        try:
            self.n_curve = spans[next(k for k, v in labels.items() if v == entrance)].shape
            self.x_curve = spans[next(k for k, v in labels.items() if v == exit)].shape
        except StopIteration:
            raise SMSFieldError(f"the glass has no edges labelled {entrance!r} and {exit!r}: {sorted(set(labels.values()))}") from None
        self.source = (tuple(map(float, source[0])), tuple(map(float, source[1])))
        self.n_glass, self.n_out, self.fan = float(n_glass), float(n_out), int(fan)

    # --- the light at a point: its windows, from the rays traced back --------------------------------

    def _to_source(self, origin: XY, d: XY) -> bool:
        """Whether the ray from ``origin`` along ``d`` (traced backward, in the source's medium) meets the
        source between its edges."""
        (a, b) = self.source
        e = (b[0] - a[0], b[1] - a[1])
        den = _cross(d, e)
        if abs(den) < 1e-15:
            return False
        w = (a[0] - origin[0], a[1] - origin[1])
        t, s = _cross(w, e) / den, _cross(w, d) / den
        return t > 0 and 0.0 <= s <= 1.0

    def _lit_inside(self, Q: XY, H: XY) -> bool:
        """Whether light from the source reaches Q inside the lens through the entrance point H."""
        v = (Q[0] - H[0], Q[1] - H[1])
        if math.hypot(*v) < 1e-12:
            return False
        v = _nrm(v)
        hits = self.n_curve.line_hits(H, (-v[0], -v[1]))
        p = self.n_curve.nearest(H)[1]
        der = self.n_curve.deriv(p)
        back = _refract((-v[0], -v[1]), _nrm((-der[1], der[0])), self.n_glass, self.n_out)
        if back is None or any(t > 1e-9 for t, _ in hits):           # leaving backward, it must not re-enter
            return False
        return self._to_source(H, back)

    def _lit_outside(self, P: XY, Q: XY) -> bool:
        """Whether light from the source reaches P through the exit point Q (and the entrance)."""
        v = (P[0] - Q[0], P[1] - Q[1])
        if math.hypot(*v) < 1e-12:
            return False
        v = _nrm(v)
        p = self.x_curve.nearest(Q)[1]
        der = self.x_curve.deriv(p)
        back = _refract((-v[0], -v[1]), _nrm((-der[1], der[0])), self.n_out, self.n_glass)
        if back is None:
            return False
        h = self._hit(self.n_curve, Q, back)
        if h is None:
            return False
        return self._lit_inside(Q, h[0])

    def _hit(self, curve: Any, origin: XY, d: XY) -> Optional[Tuple[XY, XY]]:
        hits = [(t, p) for t, p in curve.line_hits(origin, d) if t > 1e-9]
        if not hits:
            return None
        t, p = hits[0]
        der = curve.deriv(p)
        return (origin[0] + t * d[0], origin[1] + t * d[1]), _nrm((-der[1], der[0]))

    def _windows(self, at: XY, curve: Any, lit) -> List[Tuple[XY, XY]]:
        """The windows of light at ``at``: per lit stretch of ``curve`` (scanned, its ends refined by
        bisection), the unit directions of travel at ``at`` from its two ends."""
        def ok(p: float) -> bool:
            try:
                return bool(lit(at, curve.point(p)))
            except (ValueError, ZeroDivisionError):
                return False

        def edge(a: float, b: float) -> float:              # ok(a) != ok(b)
            va = ok(a)
            for _ in range(60):
                m = 0.5 * (a + b)
                if ok(m) == va:
                    a = m
                else:
                    b = m
            return a if va else b
        ps = [curve.lo + (curve.hi - curve.lo) * k / self.fan for k in range(self.fan + 1)]
        flags = [ok(p) for p in ps]
        out, start = [], None
        for k, f in enumerate(flags):
            if f and start is None:
                start = ps[0] if k == 0 else edge(ps[k - 1], ps[k])
            if start is not None and (not f or k == len(flags) - 1):
                end = ps[-1] if f else edge(ps[k - 1], ps[k])
                q0, q1 = curve.point(start), curve.point(end)
                out.append((_nrm((at[0] - q0[0], at[1] - q0[1])), _nrm((at[0] - q1[0], at[1] - q1[1]))))
                start = None
        return out

    def edge_rays(self, P: XY) -> List[Tuple[XY, XY]]:
        """The windows of light at P behind the lens: per window, its two edge rays (unit directions of
        travel). Each is bounded by a ray from a source edge or by one through an end of a surface."""
        return self._windows(P, self.x_curve, self._lit_outside)

    def vector_flux(self, P: XY) -> Optional[XY]:
        """J at P behind the lens (units of L*), summed over its windows; None where no light reaches P."""
        wins = self.edge_rays(P)
        if not wins:
            return None
        J = [0.0, 0.0]
        for u1, u2 in wins:
            j = _flux(u1, u2, self.n_out)
            J[0] += j[0]
            J[1] += j[1]
        return (J[0], J[1])

    # --- across the exit surface -----------------------------------------------------------------

    def refraction(self, samples: int = 41, margin: float = 0.02) -> List[Crossing]:
        """The field just inside and just outside the exit surface, at ``samples`` points along it (its ends
        ``margin`` of its length in): J.N on both sides, and the angle the surface bends the field by. The
        light inside is found as behind the lens (its windows through the entrance); each window's edge rays,
        refracted at the point, bound the light outside. Points no light reaches are left out."""
        c = self.x_curve
        out = []
        for k in range(samples):
            p = c.lo + (c.hi - c.lo) * (margin + (1 - 2 * margin) * k / (samples - 1))
            Q = c.point(p)
            der = c.deriv(p)
            nrm = _nrm((-der[1], der[0]))
            wins = self._windows(Q, self.n_curve, self._lit_inside)
            if not wins:
                continue
            j_in, j_out, ok = [0.0, 0.0], [0.0, 0.0], True
            for u1, u2 in wins:
                o1, o2 = _refract(u1, nrm, self.n_glass, self.n_out), _refract(u2, nrm, self.n_glass, self.n_out)
                if o1 is None or o2 is None:
                    ok = False
                    break
                a, b = _flux(u1, u2, self.n_glass), _flux(o1, o2, self.n_out)
                j_in = [j_in[0] + a[0], j_in[1] + a[1]]
                j_out = [j_out[0] + b[0], j_out[1] + b[1]]
            if not ok:
                continue
            j_in, j_out = tuple(j_in), tuple(j_out)
            bend = math.degrees(math.atan2(_cross(j_in, j_out), _dot(j_in, j_out)))
            out.append(Crossing(Q, nrm, j_in, j_out, _dot(j_in, nrm), _dot(j_out, nrm), bend))
        return out


def refractive_disturbance(field: SMSField, samples: int = 41) -> Dict[str, Any]:
    """The refractive disturbance along a lens's exit surface: per point, the angle it bends the field
    lines by, and the largest; and the largest mismatch of J.N across it (a check: étendue is conserved
    across any refraction, so it is round-off)."""
    rows = field.refraction(samples)
    if not rows:
        raise SMSFieldError("no point of the exit surface is reached by both edges' rays")
    return {"points": [r.as_dict() for r in rows], "max_bend_deg": max(abs(r.bend_deg) for r in rows),
            "max_flux_mismatch": max(abs(r.flux_in - r.flux_out) for r in rows)}


__all__ = ["Crossing", "SMSField", "SMSFieldError", "refractive_disturbance"]
