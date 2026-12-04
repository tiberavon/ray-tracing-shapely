"""
Python-specific module: aplanatic (infinitesimal-étendue) optics, two surfaces grown together in small steps (Chaves chapter 11)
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
APLANATIC OPTICS -- rho = f sin(alpha), surface by surface
===============================================================================
Chaves, Introduction to Nonimaging Optics, 2nd ed., chapter 11, sections
11.2-11.3, eq. 11.1-11.17, Figs. 11.6, 11.10-11.13, 11.28-11.29,
Example 11.1.

**The law** (section 11.2). For a receiver R of vanishing size, étendue is
conserved strip by strip: the light that enters at a distance rho from the
axis, within +-theta, reaches the receiver at an angle alpha to the axis with

    2 d(rho) sin(theta) = n R b(alpha) d(alpha),   rho = f B(alpha)    (eq. 11.10-11.11)

f = n R / (2 sin theta) (eq. 11.16), n the index the receiver is immersed
in, b(alpha) the receiver's projected size over R and B its integral. A flat
receiver gives rho = f sin(alpha) (eq. 11.15), a round one rho = f alpha
(eq. 11.12) (``receiver`` = ``"flat"`` or ``"round"``). An optic that keeps
eq. 11.15 has the same meridional and sagittal acceptance (eq. 11.13-11.14):
an aplanat. It is the SMS optic's limit as the receiver shrinks with f held
(Fig. 11.6): between two symmetric flow lines the beam's étendue 2 (2 rho)
sin(theta) is the receiver's 2 n R sin(alpha), which is eq. 11.15 again.

**The construction** (section 11.3, Fig. 11.11, Example 11.1,
`march_aplanatic`). Light comes straight down; the first surface it meets
starts at a point A on the axis, the last before the receiver at B, both
with their normals along the axis. Step by step in alpha:

- the ray from the receiver R at alpha meets the tangent of the last
  surface at its previous point: the next point of that surface;
- the vertical ray at rho = f B(alpha) meets the tangent of the first
  surface at its previous point: the next point of that one;
- the normals follow from the path (eq. 11.17, ``rfnrm``), each computed, as
  the book does, along the ray reversed (from the receiver outward): at the
  last surface from n3 into n2, at the first from n2 into n1.

The indices n1, n2, n3 (before the first surface, between, after the last)
say what each surface does: n1 = n2 makes the first a mirror, n2 = n3 the
last (section 11.3). So one marcher grows the four optics of the chapter:
RX (1, n, n), RR (1, n, 1), XR (1, 1, n) and XX (1, 1, 1).

That step (``order`` 1) is the book's: Example 11.1's points and normals,
at its step of 12 degrees, are reproduced to every printed digit. It is
first order: the surfaces' error halves with the step, which is why the
book takes steps of 0.01 degrees and keeps one point in ten. ``order`` 2
(the default) corrects each step: the new point is found again on the line
through the previous one perpendicular to the mean of the two normals (the
chord of a smooth curve is perpendicular to its mid-normal to second order),
three times. The error then falls four times per halving: at 0.1 degrees a
surface is within about 1e-7 of its limit, with 900 steps.

**Where the surfaces end** (`AplanaticProfile.stopped`):

- ``"alpha_max"``: the march reached the angle asked for (the RX's mirror
  runs on past its top, out to x of about 1.3 f near 90 degrees: the book's
  RX of Fig. 11.29 is cut where the designer chooses);
- ``"meet"``: the last surface would cross the first at the next step (a
  lens: the surfaces end at the step before, closed by a short rim; with an
  RR in air this comes, where it comes at all, at the critical angle's
  limit, so a practical RR is cut earlier by ``alpha_max``);
- ``"receiver_level"``: the last surface reached the receiver's level (the
  XR's lens below its receiver ends there, as `XRConcentrator`'s does);
- ``"deflection"``: no refraction makes the turn the path needs (the
  incoming and outgoing directions on opposite sides of the normal's line:
  past the critical angle);
- ``"fold"``: a normal turns by more than 20 degrees in one step, the
  surface folding over where the incoming ray grazes it.

**The elements** (`AplanaticOptic`): the RX, RR and XR as one glass each,
closed at the rim by the last ray's own path (the RX, the RR), or by a
straight top at the receiver's level (the XR's lens, its primary a
`SplineMirror`, ``objects()``); `aplanatic_mirrors` makes the XX's two
mirrors. `trace_law` follows the vertical ray at each rho through two
surfaces' exact curves and returns where it reaches the receiver and at what
angle: the law measured on the built optic, or on an SMS optic (`C-APL-01`,
`C-APL-02`).

Not here: section 11.4's Fresnel optics and section 11.5's point emitter
(the intensity map alpha(beta) of eq. 11.40, the lens that bends equally at
both surfaces).
===============================================================================
"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, Dict, List, Optional, Sequence, Tuple

from .base_prism import BasePrism
from .nonimaging_geometry import isl, rfnrm, rfr
from .sms_chain import SMSPoint

if TYPE_CHECKING:
    from ...core.scene import Scene
    from ..symmetry import SymmetrySet

Point = Tuple[float, float]

#: The indices (n1, n2, n3) of each kind, n the glass's: before the first surface, between, after the last.
_KINDS = {"RX": lambda n: (1.0, n, n), "RR": lambda n: (1.0, n, 1.0), "XR": lambda n: (1.0, 1.0, n),
          "XX": lambda n: (1.0, 1.0, 1.0)}


#: A normal turning more than this in one step ends the march: the surface folds over.
_MAX_TURN_DEG = 20.0


class AplanaticError(ValueError):
    """An aplanatic optic that cannot be built: the message says which input and why."""


def _nrm(v: Point) -> Point:
    m = math.hypot(v[0], v[1])
    return (v[0] / m, v[1] / m)


def _sub(a: Point, b: Point) -> Point:
    return (a[0] - b[0], a[1] - b[1])


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _tangent(n: Point) -> Point:
    return (-n[1], n[0])


def magnification(n: float, receiver_size: float, theta_deg: float) -> float:
    """f = n R / (2 sin theta) (eq. 11.16): the aplanat's magnification for a receiver of size R in an
    index n and an acceptance of +-theta. Example 11.1: 1.5 x 1 / (2 sin 6 degrees) = 7.17508.

    Raises:
        AplanaticError: A size or an index that is not positive, or theta outside (0, 90).
    """
    if not (n > 0.0 and receiver_size > 0.0):
        raise AplanaticError(f"n and the receiver's size are positive, got {n} and {receiver_size}")
    if not 0.0 < theta_deg < 90.0:
        raise AplanaticError(f"theta_deg is in (0, 90), got {theta_deg}")
    return n * receiver_size / (2.0 * math.sin(math.radians(theta_deg)))


def rho_of_alpha(alpha_deg: float, f: float, receiver: str = "flat") -> float:
    """The distance from the axis of the ray that reaches the receiver at ``alpha_deg``: f sin(alpha)
    for a flat receiver (eq. 11.15), f alpha for a round one (eq. 11.12)."""
    a = math.radians(alpha_deg)
    if receiver == "flat":
        return f * math.sin(a)
    if receiver == "round":
        return f * a
    raise AplanaticError(f"receiver is 'flat' or 'round', got {receiver!r}")


@dataclass(frozen=True)
class AplanaticStep:
    """One ray of the construction: its angle at the receiver (degrees), its distance from the axis, and
    the points it fixed on the first surface and the last, each with its normal (the book's sense: along
    the ray reversed, out of the surface toward where that ray goes next)."""
    alpha_deg: float
    rho: float
    first: SMSPoint
    last: SMSPoint


@dataclass(frozen=True)
class AplanaticProfile:
    """The two surfaces of an aplanat, its right half from the axis outward (module notes).

    Attributes:
        indices: (n1, n2, n3).
        f: The magnification.
        receiver: R, the design point.
        steps: The rays kept: the axis's, one every ``keep`` steps, and the last. With ``stopped``
            ``"receiver_level"`` the last is the end point itself, on the receiver's level, its normals
            the last step's.
        stopped, detail: Why the march ended, and the numbers.
        step_deg, order: The step and the scheme (1 the book's, 2 corrected).
        computed: The steps taken.
    """
    indices: Tuple[float, float, float]
    f: float
    receiver: Point
    steps: Tuple[AplanaticStep, ...]
    stopped: str
    detail: str
    step_deg: float
    order: int
    computed: int

    @property
    def first(self) -> List[SMSPoint]:
        """The first surface's points, from the axis outward."""
        return [s.first for s in self.steps]

    @property
    def last(self) -> List[SMSPoint]:
        """The last surface's points, from the axis outward."""
        return [s.last for s in self.steps]

    def as_dict(self) -> Dict[str, Any]:
        """The profile in numbers (JSON-ready)."""
        return {"indices": list(self.indices), "f": self.f, "receiver": list(self.receiver),
                "stopped": self.stopped, "detail": self.detail, "step_deg": self.step_deg, "order": self.order,
                "computed": self.computed,
                "steps": [{"alpha_deg": s.alpha_deg, "rho": s.rho, "first": list(s.first.p),
                           "first_normal": list(s.first.n), "last": list(s.last.p), "last_normal": list(s.last.n)}
                          for s in self.steps]}


def _deflects(i: Point, r: Point, normal: Point, reflect: bool) -> bool:
    """Whether a surface with ``normal`` turns i into r: across it for a refraction (both on one side of
    the tangent's line), back off it for a reflection."""
    a, b = _dot(i, normal), _dot(r, normal)
    return a * b < 0.0 if reflect else a * b > 0.0


def march_aplanatic(first: Point, last: Point, receiver: Point, f: float, indices: Sequence[float], *,
                    step_deg: float = 0.1, order: int = 2, alpha_max_deg: float = 89.0, side: int = 1,
                    keep: int = 10, law: str = "flat", max_steps: int = 2_000_000) -> AplanaticProfile:
    """The two surfaces of an aplanat grown together in steps of ``step_deg`` (Chaves section 11.3,
    Fig. 11.11, Example 11.1; module notes). Light comes straight down; the axis is the vertical
    through ``receiver``.

    Args:
        first: Where the first surface the light meets crosses the axis (its normal along the axis).
        last: Where the last surface before the receiver crosses it.
        receiver: R, the design point, on the axis.
        f: The magnification (`magnification`).
        indices: (n1, n2, n3): before the first surface, between, after the last (the receiver's).
        step_deg: The step in alpha.
        order: 1, the book's step (each point on the previous point's tangent); 2, each step
            corrected three times on the line perpendicular to the two normals' mean.
        alpha_max_deg: Where the march stops if nothing ends it before.
        side: The side the ray from R at alpha leans to: +1 toward +x (the vertical ray at +rho
            reaches the last surface on its own side, as in Example 11.1), -1 toward -x (the path
            crosses the axis).
        keep: One step in ``keep`` is kept (the book keeps one in ten), and the last.
        law: ``"flat"`` (rho = f sin alpha) or ``"round"`` (rho = f alpha) receiver.
        max_steps: A safety bound.

    Raises:
        AplanaticError: A layout that is not on one vertical axis, the two surfaces at one point, or a
            first step that cannot be taken.
    """
    A0, B0, R = (float(first[0]), float(first[1])), (float(last[0]), float(last[1])), (float(receiver[0]),
                                                                                        float(receiver[1]))
    n1, n2, n3 = (float(v) for v in indices)
    size = max(math.dist(A0, B0), math.dist(B0, R), math.dist(A0, R))
    if abs(A0[0] - R[0]) > 1e-12 * size or abs(B0[0] - R[0]) > 1e-12 * size:
        raise AplanaticError("first, last and receiver are on one vertical line, the axis")
    if min(math.dist(A0, B0), math.dist(B0, R), math.dist(A0, R)) <= 1e-12 * size:
        raise AplanaticError("the two surfaces and the receiver are at different points of the axis")
    if order not in (1, 2) or side not in (1, -1) or not step_deg > 0.0 or not 0.0 < alpha_max_deg < 90.0:
        raise AplanaticError(f"order is 1 or 2, side +1 or -1, step_deg > 0 and alpha_max_deg in (0, 90); got "
                             f"{order}, {side}, {step_deg}, {alpha_max_deg}")
    rho_of_alpha(0.0, f, law)                              # the law's name, checked
    up = (0.0, 1.0)                                        # the incoming light's direction, reversed
    d0y = 1.0 if B0[1] > R[1] else -1.0                    # the receiver's ray toward the last surface's start
    reflect_first, reflect_last = n1 == n2, n2 == n3

    def normals(A: Point, B: Point) -> Tuple[Point, Point, bool]:
        to_b = _nrm(_sub(B, R))
        b_to_a = _nrm(_sub(A, B))
        nb = rfnrm(to_b, b_to_a, n3, n2)
        na = rfnrm(b_to_a, up, n2, n1)
        ok = _deflects(to_b, b_to_a, nb, reflect_last) and _deflects(b_to_a, up, na, reflect_first)
        return na, nb, ok

    nA, nB, _ = normals(A0, B0)
    A, B = A0, B0
    kept = [AplanaticStep(0.0, 0.0, SMSPoint(A0, nA), SMSPoint(B0, nB))]
    first_x, first_pts = [A0[0]], [A0]                     # the first surface so far: its x grows with rho
    s0 = 1.0 if B0[1] > A0[1] else -1.0                    # which side of the first surface the last is on
    level0 = 1.0 if B0[1] > R[1] else -1.0
    stopped, detail = "alpha_max", f"alpha reached {alpha_max_deg:g} degrees"
    end: Optional[AplanaticStep] = None
    k = 0
    while True:
        k += 1
        alpha = k * step_deg
        if alpha > alpha_max_deg + 1e-9 * step_deg:
            break
        if k > max_steps:
            stopped, detail = "max_steps", f"{max_steps} steps"
            break
        a = math.radians(alpha)
        rho = rho_of_alpha(alpha, f, law)
        dR = (side * math.sin(a), d0y * math.cos(a))
        launch = (R[0] + rho, R[1])
        try:
            Bk = isl(R, dR, B, _tangent(nB))
            Ak = isl(launch, (0.0, -1.0), A, _tangent(nA))
            na, nb, ok = normals(Ak, Bk)
            for _ in range(3 if order == 2 else 0):
                ma, mb = _nrm((nA[0] + na[0], nA[1] + na[1])), _nrm((nB[0] + nb[0], nB[1] + nb[1]))
                Bk = isl(R, dR, B, _tangent(mb))
                Ak = isl(launch, (0.0, -1.0), A, _tangent(ma))
                na, nb, ok = normals(Ak, Bk)
        except ValueError as exc:                      # a ray along a tangent, or no deflection's normal
            if k == 1:
                raise AplanaticError(f"the first step cannot be taken ({exc})") from exc
            stopped, detail = "deflection", f"at alpha = {alpha:.6g} degrees: {exc}"
            break
        if not ok:
            if k == 1:
                raise AplanaticError("the first step needs a deflection no surface makes: the layout's points "
                                     "or indices do not make this optic")
            stopped, detail = "deflection", (f"at alpha = {alpha:.6g} degrees no surface turns the path as it "
                                             f"needs (an incoming and an outgoing direction across the normal)")
            break
        turn = max(math.degrees(math.acos(max(-1.0, min(1.0, _dot(nA, na))))),
                   math.degrees(math.acos(max(-1.0, min(1.0, _dot(nB, nb))))))
        if turn > _MAX_TURN_DEG:
            stopped, detail = "fold", (f"at alpha = {alpha:.6g} degrees a normal turns by {turn:.3g} degrees in one "
                                       f"step: the surface folds (the incoming ray grazes it)")
            break
        # the last surface reaching the receiver's level (the XR's lens below its receiver)
        if (Bk[1] - R[1]) * level0 <= 0.0:
            t = (B[1] - R[1]) / (B[1] - Bk[1])
            X = (B[0] + t * (Bk[0] - B[0]), R[1])
            end = AplanaticStep(alpha, rho, SMSPoint(Ak, na), SMSPoint(X, nb))
            stopped, detail = "receiver_level", f"the last surface reached the receiver's level at x = {X[0]:.6g}"
            break
        # the last surface reaching the first (a lens's rim): its new point past the first surface's
        # polyline at that x (the first surface's x grows with rho; its new chord included)
        X = _crossing(first_pts, first_x, A, Ak, B, Bk, s0)
        if X is not None:
            stopped, detail = "meet", (f"the surfaces would cross at about ({X[0]:.6g}, {X[1]:.6g}), at alpha = "
                                       f"{alpha:.6g} degrees: they end at the step before")
            break
        A, B, nA, nB = Ak, Bk, na, nb
        first_x.append(A[0])
        first_pts.append(A)
        if k % keep == 0:
            kept.append(AplanaticStep(alpha, rho, SMSPoint(A, nA), SMSPoint(B, nB)))
    computed = k - 1
    if computed % keep != 0:                               # the last step taken, kept
        kept.append(AplanaticStep(computed * step_deg, rho_of_alpha(computed * step_deg, f, law),
                                  SMSPoint(A, nA), SMSPoint(B, nB)))
    if end is not None:
        # the end point replaces kept points too close to it to make a span of their own
        while len(kept) > 1 and (math.dist(kept[-1].first.p, end.first.p) < 0.25 * _spacing(kept)
                                 or math.dist(kept[-1].last.p, end.last.p) < 0.25 * _spacing(kept)):
            kept.pop()
        kept.append(end)
    if len(kept) < 2:
        raise AplanaticError(f"the march ended after {computed} steps ({detail}): no surface to build")
    return AplanaticProfile((n1, n2, n3), float(f), R, tuple(kept), stopped, detail, float(step_deg), order,
                            computed)


def _segment_hit(p: Point, q: Point, a: Point, b: Point) -> Optional[Point]:
    """Where the segments pq and ab cross (ends included), or None."""
    r, d = _sub(q, p), _sub(b, a)
    den = _cross(r, d)
    if den == 0.0:
        return None
    w = _sub(a, p)
    t, u = _cross(w, d) / den, _cross(w, r) / den
    if -1e-12 <= t <= 1.0 + 1e-12 and -1e-12 <= u <= 1.0 + 1e-12:
        return (p[0] + t * r[0], p[1] + t * r[1])
    return None


def _crossing(first_pts: Sequence[Point], first_x: Sequence[float], A: Point, Ak: Point, B: Point, Bk: Point,
              s0: float) -> Optional[Point]:
    """Where the last surface's new chord B -> Bk crosses the first surface (its points so far, x growing,
    and its new chord A -> Ak), when Bk has gone to the other side of it than the last surface started on
    (``s0``, the sign of the last's height above the first); None otherwise."""
    if Bk[0] <= first_x[-1]:
        i = min(max(1, bisect.bisect_left(first_x, Bk[0])), len(first_pts) - 1)
        a1, a2 = first_pts[i - 1], first_pts[i]
    elif Bk[0] <= Ak[0]:
        a1, a2 = A, Ak
    else:
        return None
    if a2[0] == a1[0]:
        return None
    y = a1[1] + (Bk[0] - a1[0]) * (a2[1] - a1[1]) / (a2[0] - a1[0])
    if (Bk[1] - y) * s0 > 0.0:
        return None
    lo, hi = min(B[0], Bk[0]), max(B[0], Bk[0])
    j = max(1, bisect.bisect_left(first_x, lo))
    chords = [(first_pts[i - 1], first_pts[i]) for i in range(j, len(first_pts)) if first_x[i - 1] <= hi]
    for a, b in chords + [(A, Ak)]:
        X = _segment_hit(B, Bk, a, b)
        if X is not None:
            return X
    return Bk


def _spacing(kept: Sequence[AplanaticStep]) -> float:
    """The last kept span's length on the first surface (the scale to tell an end point too close)."""
    if len(kept) < 2:
        return 0.0
    return max(math.dist(kept[-1].first.p, kept[-2].first.p), math.dist(kept[-1].last.p, kept[-2].last.p))


# --- the law measured on curves --------------------------------------------------------------------

@dataclass(frozen=True)
class LawRay:
    """The vertical ray at ``rho`` followed through the two surfaces: the angle it reaches the
    receiver's neighbourhood at (degrees, as the construction's alpha), how far its line passes from R
    (``miss``), and f sin(alpha) - rho when f is given (``law_error``); None where it misses a surface."""
    rho: float
    alpha_deg: Optional[float]
    miss: Optional[float]
    law_error: Optional[float]


def _hits(curves: Sequence[Any], origin: Point, direction: Point) -> Optional[Tuple[Point, Point]]:
    """The first point ahead of ``origin`` on any of ``curves`` along ``direction``, with the unit normal
    there."""
    best: Optional[Tuple[float, Any, float]] = None
    for c in curves:
        eps = 1e-9 * c.size
        for t, p in c.line_hits(origin, direction):
            if t > eps and (best is None or t < best[0]):
                best = (t, c, p)
    if best is None:
        return None
    t, c, p = best
    return (origin[0] + t * direction[0], origin[1] + t * direction[1]), tuple(c.left_normal(p))


def _deflect(d: Point, normal: Point, n_from: float, n_to: float) -> Optional[Point]:
    """d deflected at a surface with ``normal`` (either sign): reflected when the indices are equal."""
    if n_from == n_to:
        k = 2.0 * _dot(d, normal)
        return (d[0] - k * normal[0], d[1] - k * normal[1])
    into = normal if _dot(normal, d) > 0.0 else (-normal[0], -normal[1])
    return rfr((-d[0], -d[1]), into, n_from, n_to)


def trace_law(first: Sequence[Any], last: Sequence[Any], receiver: Point, indices: Sequence[float],
              rhos: Sequence[float], *, f: Optional[float] = None, side: int = 1,
              law: str = "flat") -> List[LawRay]:
    """The law measured on two surfaces' curves (`C-APL-01`, `C-APL-02`): for each rho, the vertical ray
    coming down at x = R + rho, deflected where it meets ``first`` (n1 into n2) and then ``last`` (n2
    into n3), exactly on the curves (`glass_curves`: a spline edge, a mirror's curve). Its line after
    the last surface passes R at a distance ``miss`` and makes the angle alpha with the axis, read as the
    construction's (the ray from R at alpha, reversed). An aplanat has miss 0 and rho = f B(alpha).

    Args:
        first, last: The surfaces' curves (each surface may be several, e.g. its two halves).
        receiver: R.
        indices: (n1, n2, n3).
        rhos: The rays' distances from the axis.
        f: The magnification, for ``law_error``.
        side: As `march_aplanatic`'s.
        law: ``"flat"`` or ``"round"``.
    """
    n1, n2, n3 = (float(v) for v in indices)
    R = (float(receiver[0]), float(receiver[1]))
    tops = [c.point(c.lo)[1] for c in first] + [c.point(c.hi)[1] for c in first] + \
           [c.point(c.lo)[1] for c in last] + [c.point(c.hi)[1] for c in last]
    height = max(tops) + 1.0 + max(abs(v) for v in tops)
    out: List[LawRay] = []
    for rho in rhos:
        start = (R[0] + float(rho), height)
        hit = _hits(first, start, (0.0, -1.0))
        d = None if hit is None else _deflect((0.0, -1.0), hit[1], n1, n2)
        hit2 = None if d is None else _hits(last, hit[0], d)
        d2 = None if hit2 is None else _deflect(d, hit2[1], n2, n3)
        if d2 is None:
            out.append(LawRay(float(rho), None, None, None))
            continue
        Q = hit2[0]
        miss = abs(_cross(d2, _sub(R, Q)))
        d0y = 1.0 if Q[1] > R[1] else -1.0                     # the receiver's ray toward the last surface
        alpha = math.degrees(math.atan2(side * -d2[0], d0y * -d2[1]))
        err = None if f is None else rho_of_alpha(alpha, f, law) - float(rho)
        out.append(LawRay(float(rho), alpha, miss, err))
    return out


def surface_curves(element: Any, label: str) -> List[Any]:
    """The curves of every edge of ``element`` labelled ``label`` (or ``label`` and a number: a surface in
    several edges), as `glass_curves` curves; a `SplineMirror`'s own curve when ``element`` is one.

    Raises:
        AplanaticError: No curved edge has the label.
    """
    if hasattr(element, "curve") and not hasattr(element, "path"):
        return [element.curve]
    from ...core.glass_curves import curve_from_descriptor  # noqa: PLC0415
    out = []
    for i, (short, _) in sorted(element._functional_labels.items()):
        if short == label or (short.startswith(label) and short[len(label):].isdigit()):
            desc = element.get_span_curve(i)
            if desc is not None and desc.get("type") != "line":
                a, b = element.get_edge_endpoints(i)
                out.append(curve_from_descriptor(desc, a, b))
    if not out:
        raise AplanaticError(f"no curved edge labelled {label!r}")
    return out


# --- the elements ---------------------------------------------------------------------------------

def _mirrored(q: SMSPoint, axis_x: float) -> SMSPoint:
    return SMSPoint((2.0 * axis_x - q.p[0], q.p[1]), (-q.n[0], q.n[1]))


def _full(points: Sequence[SMSPoint], axis_x: float, facing: float) -> List[SMSPoint]:
    """A surface's right half (from the axis outward) made whole, left to right, its normals turned to
    have a y component of the sign ``facing`` (out of the glass)."""
    right = [SMSPoint(q.p, q.n if q.n[1] * facing >= 0.0 else (-q.n[0], -q.n[1])) for q in points]
    return [_mirrored(q, axis_x) for q in reversed(right[1:])] + right


def aplanatic_mirrors(scene: 'Scene', profile: AplanaticProfile, names: Sequence[str] = ("primary", "secondary"),
                      ) -> List[Any]:
    """The reflecting surfaces of ``profile`` (the XX's two, the XR's first) as `SplineMirror`s through
    its points and normals, whole (the left half the right half's mirror image): the first surface's
    mirror named ``names[0]``, the last's ``names[1]``. Not added to the scene.

    Raises:
        AplanaticError: The profile has no reflecting surface.
    """
    from ..mirrors.spline import SplineMirror  # noqa: PLC0415
    from ..roles import Role  # noqa: PLC0415
    n1, n2, n3 = profile.indices
    axis_x = profile.receiver[0]
    out = []
    for reflects, pts, name in ((n1 == n2, profile.first, names[0]), (n2 == n3, profile.last, names[1])):
        if reflects:
            whole = _full(pts, axis_x, 1.0)
            out.append(SplineMirror(scene, [q.p for q in whole], [q.n for q in whole], name=name, role=Role.WALL))
    if not out:
        raise AplanaticError("the profile has no reflecting surface (n1 != n2 and n2 != n3)")
    return out


class AplanaticOptic(BasePrism):
    """
    An aplanatic optic (Chaves chapter 11, sections 11.2-11.3, Example 11.1; module notes): its two
    surfaces grown by `march_aplanatic` from points on the axis, light coming straight down, focused on
    the design point R so that the ray at rho from the axis reaches R at alpha with rho = f sin(alpha)
    (eq. 11.15).

    ``kind`` says what the surfaces do and makes the glass:

    - ``"RX"`` (Fig. 11.13b, Example 11.1): one dielectric, the top refracting (labelled ``R``), the
      bottom a mirror (``X``, the glass's own reflecting edge), R immersed in it. Its rim is the last
      ray's path inside the glass, from the top's end to the mirror's.
    - ``"RR"`` (Fig. 11.13a): a lens, its top ``N`` and its bottom ``X`` refracting (the labels
      `RRLens`'s, so `kohler.KohlerChannelledLens` takes it as a base), R in air below it. Its rim is
      the last ray's path.
    - ``"XR"``: a primary mirror in air (``self.primary``, a `SplineMirror`; ``objects()``) and below
      the receiver a dielectric whose lower face (``R``) refracts the light up onto it, closed by a
      straight top at the receiver's level (``TOP``, with the short sides up to it from the lens's
      ends), as `XRConcentrator`'s.

    The XX's two mirrors are `aplanatic_mirrors`.

    Args:
        scene: The scene.
        kind: ``"RX"``, ``"RR"`` or ``"XR"``.
        r: R, the design point (the receiver's middle), on the axis.
        first: Where the surface the light meets first crosses the axis (the RX's and RR's top, the
            XR's mirror).
        last: Where the surface before the receiver crosses it (the RX's mirror, the RR's bottom, the
            XR's lens).
        receiver_size, theta_deg: R's size and the acceptance half-angle: f = n3 R / (2 sin theta)
            (eq. 11.16), n3 the receiver's index (n for the RX and the XR, 1 for the RR).
        n: The dielectric's index.
        step_deg, order, alpha_max_deg, side, law: The march's (`march_aplanatic`).
        sample_deg: About how far apart in alpha the kept points are (each surface is a spline through
            them with their normals).
        name: The element's name (the XR's mirror is ``<name>_primary``).
        partial_reflect: Fresnel reflection at the refracting surfaces; False for a pattern compared
            with a prediction.

    Attributes:
        profile: The `AplanaticProfile`.
        f: The magnification.

    Raises:
        AplanaticError: An unknown kind, a layout that is not on one vertical axis, a march that ends
            before it builds a surface, or an outline that crosses itself near the rim.

    Reference:
        Chaves, J., Introduction to Nonimaging Optics, 2nd ed., CRC Press, Ch. 11 "Infinitesimal Étendue
        Optics", sections 11.2-11.3, eq. 11.15-11.17, Figs. 11.10-11.13, Example 11.1, Fig. 11.28-11.29.
    """

    _edge_roles: ClassVar[List[Tuple[str, str]]] = []
    _vertex_roles: ClassVar[List[Tuple[str, str]]] = []
    _apex_vertex_index: ClassVar[Optional[int]] = None
    _supports_refinement: ClassVar[bool] = False
    type = 'AplanaticOptic'
    #: The constructor's arguments that are positions: what moving the whole element shifts.
    placement_points = ('r', 'first', 'last')

    def __init__(self, scene: 'Scene', kind: str, r: Point, first: Point, last: Point, receiver_size: float,
                 theta_deg: float, n: float = 1.5, *, step_deg: float = 0.05, order: int = 2,
                 alpha_max_deg: float = 89.0, side: int = 1, law: str = "flat", sample_deg: float = 0.25,
                 name: Optional[str] = None, partial_reflect: bool = True) -> None:
        if kind not in ("RX", "RR", "XR"):
            raise AplanaticError(f"kind is 'RX', 'RR' or 'XR' (the XX's mirrors: aplanatic_mirrors), got {kind!r}")
        self.kind = kind
        self.r, self.first, self.last = (tuple(map(float, p)) for p in (r, first, last))
        self.n_lens = float(n)
        indices = _KINDS[kind](self.n_lens)
        self.receiver_size, self.theta_deg = float(receiver_size), float(theta_deg)
        self.f = magnification(indices[2], self.receiver_size, self.theta_deg)
        keep = max(1, round(sample_deg / step_deg))
        self.profile = march_aplanatic(self.first, self.last, self.r, self.f, indices, step_deg=step_deg,
                                       order=order, alpha_max_deg=alpha_max_deg, side=side, keep=keep, law=law)
        self.axis_x = self.r[0]
        self.primary: List[Any] = []
        if kind == "XR":
            path, vertices, surfaces, rim = self._xr_outline()
        else:
            path, vertices, surfaces, rim = self._lens_outline()
        self._become_glass(scene, path, vertices, surfaces, rim, name, partial_reflect)
        if kind == "XR":
            self.primary = aplanatic_mirrors(scene, self.profile, (f"{name}_primary" if name else "primary", ""))

    # --- the outline ------------------------------------------------------------------------------

    def _lens_outline(self) -> Tuple[List[Dict[str, Any]], List[Point], list, Any]:
        """The RX's and the RR's glass: the first surface on top, the last below it (or the RX's
        mirror), closed at the rim."""
        from ..lenses.collimator_design import spline_descriptor  # noqa: PLC0415
        from ..roles import Mechanism, Role  # noqa: PLC0415
        from .sms_chain import SurfaceLabel  # noqa: PLC0415
        top = _full(self.profile.first, self.axis_x, 1.0)
        bottom = _full(self.profile.last, self.axis_x, -1.0)

        def edge(points: List[SMSPoint]) -> Dict[str, Any]:
            return {"x": points[0].p[0], "y": points[0].p[1], "arc": False,
                    "curve": spline_descriptor([q.p for q in points], [q.n for q in points])}

        # counter-clockwise: the top from its right end to its left, the left rim, the bottom from left to
        # right, the right rim
        path = [edge(list(reversed(top))), {"x": top[0].p[0], "y": top[0].p[1], "arc": False},
                edge(bottom), {"x": bottom[-1].p[0], "y": bottom[-1].p[1], "arc": False}]
        vertices = [(v["x"], v["y"]) for v in path]
        top_pts = [q.p for q in top]
        bottom_pts = [q.p for q in bottom]
        from shapely.geometry import Polygon  # noqa: PLC0415
        if not Polygon(list(reversed(top_pts)) + bottom_pts).is_valid:
            raise AplanaticError(f"the {self.kind}'s outline crosses itself near its rim (the march: {self.profile.detail}); "
                                 f"a smaller alpha_max_deg")
        if self.kind == "RX":
            surfaces = [SurfaceLabel("R", "R surface (refracting)", Role.ENTRANCE, Mechanism.REFRACT, top_pts),
                        SurfaceLabel("X", "X surface (mirror-coated)", Role.WALL, Mechanism.REFLECT, bottom_pts)]
        else:
            surfaces = [SurfaceLabel("N", "N surface (top, refracting)", Role.ENTRANCE, Mechanism.REFRACT, top_pts),
                        SurfaceLabel("X", "X surface (bottom, refracting)", Role.EXIT, Mechanism.REFRACT,
                                     bottom_pts)]
        return path, vertices, surfaces, SurfaceLabel("RIM", "Rim", None, Mechanism.REFRACT, [])

    def _xr_outline(self) -> Tuple[List[Dict[str, Any]], List[Point], list, Any]:
        """The XR's dielectric: its lens (the last surface) below the receiver, closed by a straight top
        at the receiver's level, with a short straight side up to it from each of the lens's ends when
        the march stopped below that level (the aplanat's lens reaches it only as alpha nears 90
        degrees)."""
        from ..lenses.collimator_design import spline_descriptor  # noqa: PLC0415
        from ..roles import Mechanism, Role  # noqa: PLC0415
        from .sms_chain import SurfaceLabel  # noqa: PLC0415
        lens = _full(self.profile.last, self.axis_x, -1.0)           # left to right, along the bottom
        if lens[0].p[1] > self.r[1] + 1e-12:
            raise AplanaticError("the XR's lens rises above the receiver's level: its dielectric cannot be closed "
                                 "there")
        path = [{"x": lens[0].p[0], "y": lens[0].p[1], "arc": False,
                 "curve": spline_descriptor([q.p for q in lens], [q.n for q in lens])},
                {"x": lens[-1].p[0], "y": lens[-1].p[1], "arc": False}]
        if self.profile.stopped != "receiver_level":
            path += [{"x": lens[-1].p[0], "y": self.r[1], "arc": False},
                     {"x": lens[0].p[0], "y": self.r[1], "arc": False}]
        vertices = [(v["x"], v["y"]) for v in path]
        surfaces = [SurfaceLabel("R", "R surface (refracting)", Role.ENTRANCE, Mechanism.REFRACT,
                                 [q.p for q in lens])]
        return path, vertices, surfaces, SurfaceLabel("TOP", "Top, at the receiver's level, and its sides", None,
                                                      Mechanism.REFRACT, [])

    def _become_glass(self, scene: 'Scene', path: List[Dict[str, Any]], vertices: List[Point], surfaces: list,
                      rim: Any, name: Optional[str], partial_reflect: bool) -> None:
        from ...core.scene_objs.glass.glass import Glass  # noqa: PLC0415
        from .sms_chain import label_sms_edges  # noqa: PLC0415
        Glass.__init__(self, scene, json_obj=None)
        self.size = 0.0
        self._position = (0.0, 0.0)
        self._rotation = 0.0
        self._anchor = 'centroid'
        self.refIndex = self.n_lens
        self.partialReflect = bool(partial_reflect)
        self.path = path
        (self._functional_labels, self._edge_role_tags,
         self._edge_mechanisms) = label_sms_edges(vertices, surfaces, rim=rim, axis_x=self.axis_x)
        self._vertex_labels = {i: (str(i), f"Vertex {i}") for i in range(len(vertices))}
        self.auto_label_cardinal()
        if name is not None:
            self.name = name
        self._mirrors: List[object] = []   # the RX's coating is the glass's own: X reflects

    # --- queries ----------------------------------------------------------------------------------

    def objects(self) -> List[Any]:
        """What to add to the scene: the glass, and the XR's primary mirror."""
        return [self] + list(self.primary)

    def surfaces(self) -> Tuple[List[Any], List[Any]]:
        """The first surface's curves and the last's (`surface_curves`), for `trace_law`."""
        if self.kind == "XR":
            return [m.curve for m in self.primary], surface_curves(self, "R")
        return surface_curves(self, "R" if self.kind == "RX" else "N"), surface_curves(self, "X")

    def trace_law(self, rhos: Sequence[float], *, side: int = 1, law: str = "flat") -> List[LawRay]:
        """The law measured on the element's own surfaces (`trace_law`)."""
        first, last = self.surfaces()
        return trace_law(first, last, self.r, self.profile.indices, rhos, f=self.f, side=side, law=law)

    def report(self) -> Dict[str, Any]:
        """The optic in numbers (JSON-ready): its kind, f, the march's end and its points."""
        return {"kind": self.kind, "f": self.f, "receiver_size": self.receiver_size, "theta_deg": self.theta_deg,
                "n": self.n_lens, "profile": self.profile.as_dict()}

    def symmetry(self) -> "SymmetrySet":
        """The mirror symmetry the construction makes (`C-SYM-01`): the halves are mirror images about the
        vertical through R. Each spline surface pairs its own Hermite points i and m - 1 - i; the straight
        edges (the rims, the XR's top) pair as the outline's vertices do.

        Raises:
            SymmetryError: The element has no name.
        """
        from ..symmetry import bisector, mirrored_glass  # noqa: PLC0415
        line = bisector((self.axis_x - 1.0, self.r[1]), (self.axis_x + 1.0, self.r[1]))
        splines = sorted({short for i, (short, _) in self._functional_labels.items()
                          if (self.get_span_curve(i) or {}).get("type") == "spline"})
        pairs = tuple((short, short) for short in splines)
        return mirrored_glass(self, line, point_pairs=pairs, edge_pairs=pairs)


__all__ = ["AplanaticError", "AplanaticOptic", "AplanaticProfile", "AplanaticStep", "LawRay", "aplanatic_mirrors",
           "magnification", "march_aplanatic", "rho_of_alpha", "surface_curves", "trace_law"]
