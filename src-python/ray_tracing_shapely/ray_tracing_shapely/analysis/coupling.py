"""
Python-specific module: coupling -- does an optic couple its emitter's bundle to its receiver, or shape the light on it (the four étendues of Chaves section 10.4)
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
PYTHON-SPECIFIC MODULE: coupling
===============================================================================
Nonimaging design problems fall in two groups (Chaves, Introduction to
Nonimaging Optics, §10.4): **bundle coupling**, where the optic carries all
the light of one bundle into another of the same étendue, and **prescribed
irradiance**, where it lays a small bundle out over a large receiver in a
chosen pattern. Which one an optic is answers itself in four étendues, each
Hottel's strings between two segments (`etendue.etendue_strings`):

- U1, the bundle b1: the emitter E1E2 to the optic's entry aperture O1O2;
- U2, the bundle b2: the optic's exit aperture to the whole receiver R1R2
  (the receiver as a Lambertian source shining back at the optic);
- U3, the bundle b3: the exit aperture to the stretch of the receiver the
  optic actually lights, RA RB;
- U4, the bundle b4: what the optic actually delivers onto the receiver.

A lossless optic keeps U4 = U1. It **couples** when it fills b3: U1 = U3,
every ray from the optic toward the lit stretch is light (an SMS lens, a
CPC). It **shapes** when U1 < U2: room to spare, so the receiver can be lit
in a chosen pattern by a subset of b2 (U4 = U1 << U2, the prescribed-
irradiance lens). U1 > U2 cannot be met: the receiver cannot take all the
light, and some misses it.

The **margin** is U2 / U1 - 1. With none the optic sits on the step of its
transmission and a misalignment loses light at first order; with some, only
at second order (`etendue.tolerance_class`, the rule of `etendue_margin`).

From the layout alone, U1 and U2 are exact and U3 = U2 (the receiver taken
as lit). Given a scene to trace, U4 is measured: for a Lambertian emitter
the share of its power that crosses the receiver, times its whole étendue
2 n |E1E2|; and the lit stretch is where that power falls, which gives U3.
The ratio U4 / U3 is then how much of b3 the light fills: about 1 for a
coupling optic, U1 / U2 for a shaping one.

Lengths in scene units; a 2D étendue is a length times n.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional, Sequence, Tuple

from .etendue import EtendueError, etendue_strings, tolerance_class

XY = Tuple[float, float]
Segment = Tuple[XY, XY]


class CouplingError(ValueError):
    """A layout the strings do not cover, or a measurement with nothing to measure, with the reason."""


@dataclass(frozen=True)
class CouplingReport:
    """The four étendues of an optic between an emitter and a receiver, and what they say.

    Attributes:
        U1: Emitter to the entry aperture (b1).
        U2: Exit aperture to the whole receiver (b2).
        U3: Exit aperture to the lit stretch of the receiver (b3); U2 when nothing was traced.
        U4: What the optic delivers onto the receiver (b4), measured; None when nothing was traced.
        kind: ``"couples"`` (U1 = U2 within ``rtol``), ``"shapes"`` (U1 < U2) or ``"cannot"`` (U1 > U2:
            the receiver cannot take all the light).
        margin: U2 / U1 - 1.
        tolerance: The order in a small misalignment at which light is first lost (`tolerance_class`).
        fill: U4 / U3, the share of b3 the light fills, measured; None when nothing was traced.
        lit: The lit stretch of the receiver (RA, RB), measured; the whole receiver when nothing was traced.
        measured: Whether U3, U4 and ``lit`` come from a trace.
        note: What the numbers say, in words.
    """
    U1: float
    U2: float
    U3: float
    U4: Optional[float]
    kind: str
    margin: float
    tolerance: str
    fill: Optional[float]
    lit: Segment
    measured: bool
    note: str

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _strings(a: Segment, b: Segment, n: float, what: str) -> float:
    """The étendue between two segments, whichever way each is drawn."""
    for src in (a, (a[1], a[0])):
        try:
            return etendue_strings(src, b, n).U
        except EtendueError as exc:
            last = exc
            if "behind the source" not in str(exc) and "source's own line" not in str(exc):
                break
    raise CouplingError(f"{what}: {last}")


def _seg(s: Any, what: str) -> Segment:
    try:
        (ax, ay), (bx, by) = s
        out = ((float(ax), float(ay)), (float(bx), float(by)))
    except (TypeError, ValueError):
        raise CouplingError(f"{what} must be two points ((x, y), (x, y)), got {s!r}") from None
    if not all(math.isfinite(v) for p in out for v in p) or out[0] == out[1]:
        raise CouplingError(f"{what} must be two distinct finite points, got {s!r}")
    return out


def apertures_of(glass: Any, entrance: str = "N", exit: str = "X") -> Tuple[Segment, Segment]:
    """A lens's entry and exit apertures: the ends of its edges labelled ``entrance`` and ``exit`` (an RR
    lens's ``N`` and ``X``), the segments between its rims."""
    from ..core.glass_spans import glass_spans  # noqa: PLC0415
    labels = {k: v[0] for k, v in (getattr(glass, "_functional_labels", None) or {}).items()}
    spans = {sp.index: sp for sp in glass_spans(glass.path)}
    out = []
    for name in (entrance, exit):
        k = next((i for i, v in labels.items() if v == name), None)
        if k is None:
            raise CouplingError(f"the glass has no edge labelled {name!r}: {sorted(set(labels.values()))}")
        sp = spans[k]
        out.append((tuple(map(float, sp.start)), tuple(map(float, sp.end))))
    return out[0], out[1]


def coupling_report(optic: Any, emitter: Segment, receiver: Segment, n: float = 1.0, *,
                    scene: Any = None, seeds: Sequence[int] = (1, 2),
                    rtol: float = 1e-6, lit_quantile: float = 0.002) -> CouplingReport:
    """Whether an optic couples its emitter's bundle to its receiver or shapes the light on it (Chaves §10.4).

    Args:
        optic: Its aperture O1O2 (one segment: the optic's edges, the same on both sides), or its entry and
            exit apertures as a pair of segments (a lens with a thick rim: `apertures_of`).
        emitter: E1E2, a Lambertian segment.
        receiver: R1R2.
        n: The index of the medium outside the optic (the same on both sides).
        scene: A scene holding the optic and the emitter as its only source, Lambertian and random, to measure
            U4, the lit stretch and U3. Without it, the layout alone: U3 = U2, U4 and ``fill`` None.
        seeds: The traces averaged for the measurement.
        rtol: How close U1 and U2 must be, relatively, for the optic to couple.
        lit_quantile: The share of the crossings left out at each end of the lit stretch (a stray ray does not
            widen it).

    Raises:
        CouplingError: A segment that is not two points, a layout the strings do not cover (a target behind a
            source, segments straddling each other), or a scene whose trace puts no light on the receiver.
    """
    if isinstance(optic, (list, tuple)) and len(optic) == 2 and all(
            isinstance(s, (list, tuple)) and len(s) == 2 and all(isinstance(p, (list, tuple)) for p in s) for s in optic):
        entry, exit_ = _seg(optic[0], "the entry aperture"), _seg(optic[1], "the exit aperture")
    else:
        entry = exit_ = _seg(optic, "the optic's aperture")
    E, R = _seg(emitter, "emitter"), _seg(receiver, "receiver")
    n = float(n)
    if not (math.isfinite(n) and n > 0):
        raise CouplingError(f"n must be positive, got {n!r}")

    U1 = _strings(E, entry, n, "the emitter to the entry aperture (U1)")
    U2 = _strings(exit_, R, n, "the exit aperture to the receiver (U2)")
    margin = U2 / U1 - 1.0
    if abs(margin) <= rtol:
        kind, margin = "couples", 0.0
    elif margin > 0:
        kind = "shapes"
    else:
        kind = "cannot"

    U3, U4, fill, lit, measured = U2, None, None, R, False
    if scene is not None:
        U4, lit = _measure(scene, E, R, n, seeds, lit_quantile)
        U3 = _strings(exit_, lit, n, "the exit aperture to the lit stretch (U3)")
        fill, measured = U4 / U3, True

    words = {"couples": f"couples: U1 = U2 = {U1:.6g}, every ray from the optic toward the receiver is light",
             "shapes": f"shapes: U1 = {U1:.6g} < U2 = {U2:.6g}, room to lay the light out in a chosen pattern",
             "cannot": f"U1 = {U1:.6g} > U2 = {U2:.6g}: the receiver cannot take all the light the optic collects, "
                       "some of it misses"}[kind]
    note = f"{words}; margin {margin:.4g}, light lost at {tolerance_class(margin)} in a misalignment"
    if measured:
        note += f"; traced, the light fills {fill:.1%} of the bundle toward the lit stretch"
    return CouplingReport(U1=U1, U2=U2, U3=U3, U4=U4, kind=kind, margin=margin, tolerance=tolerance_class(margin),
                          fill=fill, lit=lit, measured=measured, note=note)


def _measure(scene: Any, E: Segment, R: Segment, n: float, seeds: Sequence[int], q: float) -> Tuple[float, Segment]:
    """U4 and the lit stretch from traces: the emitter's power crossing the receiver away from it, as a share
    of all it emitted, times its whole étendue 2 n |E1E2|."""
    import numpy as np  # noqa: PLC0415

    from .measured_field import crossing_power  # noqa: PLC0415
    # crossing_power counts what crosses toward the segment's left normal: draw R with the emitter on its right.
    (ax, ay), (bx, by) = R
    c = ((E[0][0] + E[1][0]) / 2, (E[0][1] + E[1][1]) / 2)
    flip = (c[0] - ax) * -(by - ay) + (c[1] - ay) * (bx - ax) > 0
    a, b = (R[1], R[0]) if flip else R
    shares, where = [], []
    for seed in seeds:
        p, emitted, s = crossing_power(scene, a, b, seed=seed)
        if len(emitted) != 1:
            raise CouplingError(f"the scene traces {len(emitted)} sources {sorted(emitted)}: measure with the "
                                "emitter alone")
        shares.append(p / next(iter(emitted.values())))
        where.append(1.0 - s if flip else s)
    s = np.concatenate(where)
    if s.size == 0 or max(shares) <= 0:
        raise CouplingError("the trace puts no light on the receiver")
    U4 = float(np.mean(shares)) * 2.0 * n * math.dist(*E)
    lo, hi = float(np.quantile(s, q)), float(np.quantile(s, 1.0 - q))

    def at(t: float) -> XY:
        return (R[0][0] + t * (R[1][0] - R[0][0]), R[0][1] + t * (R[1][1] - R[0][1]))

    return U4, (at(lo), at(hi))


__all__ = ["CouplingError", "CouplingReport", "apertures_of", "coupling_report"]
