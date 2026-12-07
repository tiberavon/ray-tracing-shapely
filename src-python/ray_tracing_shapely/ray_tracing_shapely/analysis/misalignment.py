"""
Python-specific module: misalignment -- where the light goes when a source or an element moves, at first order and swept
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
PYTHON-SPECIFIC MODULE: misalignment
===============================================================================
A misalignment does two things a trace mixes: it changes **how much light**
is collected (`etendue.etendue_sensitivity`: second order for a design with
margin) and **where it goes** (here: first order). This module gives the
second, and a sweep that shows both side by side.

**The pattern's first-order change** (`irradiance_sensitivity`). A source
moved rigidly (`etendue.Motion`: by d and a turn w about c, per unit t) moves
its field with it, J_t(x) = R J(R^-1 (x - c - t d) + c). At t = 0

    dJ/dt = w k x J - ((d + w k x (x - c)) . grad) J,

and the irradiance on a receiver with normal N is J . N (Field Theory §1.7,
§3.6), so dE/dt = dJ/dt . N. For a translation alone it is -d . grad(J . N):
the proposal's formula. For Lambertian segments J is analytic, so the
pattern's shift per unit decenter comes with no trace; its gradient is taken
by central differences of the analytic field. The centroid of the pattern
moves by d(centroid)/dt, from the same numbers.

**Measured** (`irradiance_sensitivity_measured`). Through lenses, where the
field is not analytic: the irradiance on the receiver counted from traces of
the scene moved by -t and +t (`measured_field.crossing_profile`), differenced.

**The tolerance sweep** (`tolerance_sweep`, `draw_sweep_chart`). An element
attached to a scene axis (`symmetry.attach`) swept through offsets
(decenter, tilt, along): per value, the power crossing a receiver segment
and the centroid of where it crosses. A design with margin draws a parabola
in power and a line in centroid; one without, a V in power.

**The pattern sweep** (`pattern_sweep`). Power and centroid do not say
whether the pattern keeps its shape: a Köhler optic's purpose (Chaves §12.1).
Per scene ``make_scene(value)`` (the source moved, or one die of several), the
irradiance on the receiver normalised to its own mean, and the shape
difference max |E/Ē − E₀/Ē₀| against a reference row, with the seeds' noise.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, List, Sequence, Tuple

import numpy as np

XY = Tuple[float, float]


def _receiver(receiver: Sequence[Sequence[float]]) -> Tuple[XY, XY, XY, float]:
    a = (float(receiver[0][0]), float(receiver[0][1]))
    b = (float(receiver[1][0]), float(receiver[1][1]))
    length = math.dist(a, b)
    if not (length > 0 and math.isfinite(length)):
        raise ValueError(f"the receiver is a segment of positive length, got {receiver!r}")
    u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
    return a, b, (-u[1], u[0]), length                      # its left normal, as crossing_profile counts


@dataclass(frozen=True)
class IrradianceSensitivity:
    """The irradiance on a receiver and its first-order change with a motion of the source.

    Attributes:
        s: Positions along the receiver from its first end (scene units).
        E: J . N at each (etendue units: times L* it reads in power).
        dE: dE/dt at each.
        power, dpower: The integral of E over the receiver, and of dE.
        centroid, dcentroid: Where along the receiver the pattern's centre is, and how fast it moves.
    """
    s: Tuple[float, ...]
    E: Tuple[float, ...]
    dE: Tuple[float, ...]
    power: float
    dpower: float
    centroid: float
    dcentroid: float

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _integral(s: np.ndarray, f: np.ndarray) -> float:
    return float(np.sum((f[1:] + f[:-1]) * np.diff(s)) / 2.0)


def irradiance_sensitivity(field: Any, receiver: Sequence[Sequence[float]], motion: Any, points: int = 101,
                           h: float = 1e-5) -> IrradianceSensitivity:
    """The irradiance a Lambertian field puts on a receiver, and its first-order change when the source
    moves rigidly: dE/dt = dJ/dt . N, dJ/dt = w k x J - ((d + w k x (x - c)) . grad) J. Nothing traced.

    Args:
        field: A `vector_flux.LambertianSegments` (the source, in a homogeneous medium).
        receiver: The segment [[x, y], [x, y]]; E is counted across its left normal.
        motion: An `etendue.Motion` of ``"source"``; its centre defaults to the middle of the field's
            finite segments.
        points: How many points along the receiver (its ends included).
        h: The step of the central differences of the analytic field, scene units.

    Raises:
        ValueError: A motion of the target (move the receiver instead: the same thing, opposite sign), a
            receiver of zero length, or fewer than 3 points.
    """
    from .vector_flux import vector_flux  # noqa: PLC0415
    if getattr(motion, "of", None) != "source":
        raise ValueError("irradiance_sensitivity takes a motion of the source (Motion('source', ...))")
    if points < 3:
        raise ValueError(f"at least 3 points along the receiver, got {points}")
    a, b, N, length = _receiver(receiver)
    c = motion.center
    if c is None:
        ends = [p for seg in field.segments for p in seg if isinstance(p, (list, tuple))]
        c = (sum(p[0] for p in ends) / len(ends), sum(p[1] for p in ends) / len(ends)) if ends else (0.0, 0.0)
    w = math.radians(motion.turn_deg)
    d = motion.translate
    s = np.linspace(0.0, length, points)
    E, dE = np.zeros(points), np.zeros(points)
    for k, t in enumerate(s):
        x = (a[0] + t * (b[0] - a[0]) / length, a[1] + t * (b[1] - a[1]) / length)
        J = vector_flux(field, x)
        v = (d[0] - w * (x[1] - c[1]), d[1] + w * (x[0] - c[0]))     # d + w k x (x - c)
        vm = math.hypot(*v)
        if vm > 0:
            p = vector_flux(field, (x[0] + h * v[0] / vm, x[1] + h * v[1] / vm))
            q = vector_flux(field, (x[0] - h * v[0] / vm, x[1] - h * v[1] / vm))
            dir_deriv = ((p[0] - q[0]) / (2 * h) * vm, (p[1] - q[1]) / (2 * h) * vm)
        else:
            dir_deriv = (0.0, 0.0)
        dJ = (-w * J[1] - dir_deriv[0], w * J[0] - dir_deriv[1])
        E[k] = J[0] * N[0] + J[1] * N[1]
        dE[k] = dJ[0] * N[0] + dJ[1] * N[1]
    P, dP = _integral(s, E), _integral(s, dE)
    m1, dm1 = _integral(s, s * E), _integral(s, s * dE)
    centroid = m1 / P if P else math.nan
    dcentroid = (dm1 - centroid * dP) / P if P else math.nan
    return IrradianceSensitivity(tuple(map(float, s)), tuple(map(float, E)), tuple(map(float, dE)), P, dP,
                                 centroid, dcentroid)


def irradiance_sensitivity_measured(make_scene: Callable[[float], Any], receiver: Sequence[Sequence[float]],
                                    t: float, bins: int = 20, seeds: Sequence[int] = (1, 2, 3, 4),
                                    max_rays: int = 2_000_000) -> Dict[str, Any]:
    """dE/dt on a receiver from traces: the scene built by ``make_scene(-t)`` and ``make_scene(+t)``, its
    irradiance counted from the rays crossing the receiver (`measured_field.crossing_profile`), averaged
    over the seeds and differenced. For scenes whose field is not analytic (through lenses).

    Returns:
        ``{"s", "E", "dE", "noise"}``: bin centres, the irradiance at t = 0 (the mean of the two), its
        change per unit t, and that change's noise (the seeds' standard error).
    """
    from .measured_field import crossing_profile  # noqa: PLC0415
    a, b, _, _ = _receiver(receiver)
    if not t > 0:
        raise ValueError(f"t must be positive, got {t}")
    seeds = tuple(int(x) for x in seeds)
    if len(seeds) < 2:
        raise ValueError("at least two seeds, for the noise")
    runs = {}
    for sign in (-1.0, 1.0):
        scene = make_scene(sign * t)
        runs[sign] = [crossing_profile(scene, a, b, bins, seed=sd, max_rays=max_rays) for sd in seeds]
    centres = runs[1.0][0][0]
    diffs = np.array([(p[1] - m[1]) / (2 * t) for p, m in zip(runs[1.0], runs[-1.0])])
    E = np.mean([r[1] for r in runs[1.0] + runs[-1.0]], axis=0)
    noise = diffs.std(axis=0, ddof=1) / math.sqrt(len(seeds))
    return {"s": centres.tolist(), "E": E.tolist(), "dE": diffs.mean(axis=0).tolist(), "noise": noise.tolist()}


@dataclass(frozen=True)
class SweepRow:
    """One value of a tolerance sweep: the offset, the power crossing the receiver (mean of the seeds),
    its noise, and the centroid of where it crosses."""
    value: float
    power: float
    power_noise: float
    centroid: float


def tolerance_sweep(scene: Any, element: str, values: Sequence[float], receiver: Sequence[Sequence[float]],
                    offset: str = "decenter", bins: int = 40, seeds: Sequence[int] = (1, 2),
                    max_rays: int = 2_000_000) -> List[SweepRow]:
    """Sweep an attached element's offset (``decenter``, ``tilt_deg`` or ``along``) through ``values``: per
    value, the power crossing ``receiver`` (across its left normal) and the centroid of where it crosses,
    along the receiver from its first end. The element is put back as it was.

    Raises:
        ValueError: An offset that is not one of the three, or fewer than one value.
        SymmetryError: The element is not attached to an axis.
    """
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    from .measured_field import crossing_profile  # noqa: PLC0415
    if offset not in ("decenter", "tilt_deg", "along"):
        raise ValueError(f"offset is decenter, tilt_deg or along, got {offset!r}")
    if not values:
        raise ValueError("at least one value to sweep")
    a, b, _, length = _receiver(receiver)
    before = sym.attachment_of(sym._object(scene, element))
    if before is None:
        raise sym.SymmetryError(f"{element!r} is not attached to an axis (symmetry.attach): a sweep moves it "
                                f"by its offsets")
    rows: List[SweepRow] = []
    try:
        for v in values:
            sym.set_attachment(scene, element, **{offset: float(v)})
            powers, centroids = [], []
            for sd in seeds:
                centres, e = crossing_profile(scene, a, b, bins, seed=int(sd), max_rays=max_rays)
                p = float(np.sum(e) * length / bins)
                powers.append(p)
                centroids.append(float(np.sum(centres * e) / np.sum(e)) if np.sum(e) else math.nan)
            k = len(powers)
            mean = sum(powers) / k
            noise = math.sqrt(sum((x - mean) ** 2 for x in powers) / max(k - 1, 1) / k)
            rows.append(SweepRow(float(v), mean, noise, sum(centroids) / k))
    finally:
        sym.set_attachment(scene, element, **{offset: getattr(before, offset)})
    return rows


@dataclass(frozen=True)
class PatternRow:
    """One scene of a pattern sweep: the irradiance on the receiver normalised to its own mean, and
    how much power crossed.

    Attributes:
        value: The swept value (an offset, a die's name...).
        centres: Bin centres along the receiver from its first end.
        profile: E / mean(E) per bin, the mean over the seeds (each seed normalised on its own).
        noise: Its standard error over the seeds.
        power: The power crossing the receiver (the mean over the seeds), and ``power_noise`` its
            standard error.
    """
    value: Any
    centres: Tuple[float, ...]
    profile: Tuple[float, ...]
    noise: Tuple[float, ...]
    power: float
    power_noise: float


@dataclass(frozen=True)
class PatternSweep:
    """A pattern sweep's rows and the reference the shape is compared against.

    The **shape difference** of a row is max over the bins of |E/Ē - E₀/Ē₀|, E₀ the reference row's
    pattern: 0 when the pattern keeps its shape whatever its level. Its noise is the seeds': per bin
    the two profiles' standard errors combined, ``rms_noise`` their root mean square. With one scene
    per die of a multi-die source in place of one per offset, the same number is the colour
    non-uniformity (Chaves §12.1).
    """
    rows: Tuple[PatternRow, ...]
    reference: int

    def shape_difference(self, i: int) -> Dict[str, float]:
        """Row ``i`` against the reference: ``max`` and ``rms`` of |E/Ē - E₀/Ē₀| over the bins, and
        ``rms_noise``, what the seeds alone give."""
        a, b = self.rows[i], self.rows[self.reference]
        d = np.asarray(a.profile) - np.asarray(b.profile)
        sigma = np.hypot(np.asarray(a.noise), np.asarray(b.noise))
        return {"max": float(np.max(np.abs(d))), "rms": float(np.sqrt(np.mean(d * d))),
                "rms_noise": float(np.sqrt(np.mean(sigma * sigma)))}

    def shape_metric(self) -> Dict[str, float]:
        """The worst row's shape difference (``max``, ``rms``) over the sweep, and the largest
        ``rms_noise``."""
        rows = [self.shape_difference(i) for i in range(len(self.rows)) if i != self.reference]
        if not rows:
            return {"max": 0.0, "rms": 0.0, "rms_noise": 0.0}
        return {"max": max(r["max"] for r in rows), "rms": max(r["rms"] for r in rows),
                "rms_noise": max(r["rms_noise"] for r in rows)}

    def as_dict(self) -> Dict[str, Any]:
        return {"rows": [asdict(r) for r in self.rows], "reference": self.reference,
                "shape": [self.shape_difference(i) for i in range(len(self.rows))],
                "shape_metric": self.shape_metric()}


def pattern_sweep(make_scene: Callable[[Any], Any], values: Sequence[Any], receiver: Sequence[Sequence[float]],
                  bins: int = 20, seeds: Sequence[int] = (1, 2, 3), reference: int = 0,
                  max_rays: int = 2_000_000, *, copy_scene: bool = True) -> PatternSweep:
    """The irradiance pattern on ``receiver`` for each scene ``make_scene(value)``, each normalised to its
    own mean: whether the pattern keeps its **shape** when the source moves (or is another die), not
    only its power and centroid (`tolerance_sweep`). Counted across the receiver's left normal
    (`measured_field.crossing_profile`), one trace per seed.

    Args:
        make_scene: Builds the scene for one value: the optic and its source moved by it, say.
        values: The values; any, a die's name as well as an offset.
        receiver: The segment [[x, y], [x, y]]; light crossing its left normal counts.
        bins: Bins along the receiver.
        seeds: One trace per seed, at least two (the noise).
        reference: The index of the row the others are compared against (the centred source).
        copy_scene: Trace a copy made through the scene file (the default), or, False, each scene as built,
            built again for each seed (a random beam keeps the numbers it drew; its elements need not be ones
            a scene file holds: a glass rebuilt from a profile).

    Raises:
        ValueError: No values, fewer than two seeds, a reference outside the rows, or a scene whose
            light does not reach the receiver.
    """
    from .measured_field import crossing_profile  # noqa: PLC0415
    a, b, _, length = _receiver(receiver)
    values = list(values)
    if not values:
        raise ValueError("at least one value to sweep")
    seeds = tuple(int(x) for x in seeds)
    if len(seeds) < 2:
        raise ValueError("at least two seeds, for the noise")
    if not 0 <= reference < len(values):
        raise ValueError(f"reference {reference} is not one of the {len(values)} rows")
    rows = []
    for v in values:
        scene = make_scene(v)
        profiles, powers, centres = [], [], None
        for j, sd in enumerate(seeds):
            if not copy_scene and j > 0:
                scene = make_scene(v)                    # a traced scene's random beam would repeat its rays
            centres, e = crossing_profile(scene, a, b, bins, seed=sd, max_rays=max_rays, copy_scene=copy_scene)
            mean = float(np.mean(e))
            if not mean > 0:
                raise ValueError(f"value {v!r}, seed {sd}: no light crossed the receiver")
            profiles.append(e / mean)
            powers.append(mean * length)
        p = np.array(profiles)
        k = len(seeds)
        rows.append(PatternRow(v, tuple(map(float, centres)), tuple(map(float, p.mean(axis=0))),
                               tuple(map(float, p.std(axis=0, ddof=1) / math.sqrt(k))), float(np.mean(powers)),
                               float(np.std(powers, ddof=1) / math.sqrt(k))))
    return PatternSweep(tuple(rows), reference)


def draw_sweep_chart(rows: Sequence[SweepRow], *, offset: str = "decenter", width: int = 480,
                     height: int = 300) -> str:
    """The sweep as an SVG chart: the power (left scale) and the centroid's shift from the first row's
    (right scale) against the offset. Each point carries its numbers as ``data-*`` attributes."""
    if not rows:
        raise ValueError("no rows to draw")
    pad_l, pad_r, pad_t, pad_b = 56, 56, 18, 40
    xs = [r.value for r in rows]
    ps = [r.power for r in rows]
    cs = [r.centroid - rows[0].centroid if math.isfinite(r.centroid) else 0.0 for r in rows]

    def scale(vals: Sequence[float], lo_px: float, hi_px: float) -> Callable[[float], float]:
        lo, hi = min(vals), max(vals)
        if hi == lo:
            lo, hi = lo - 1.0, hi + 1.0
        return lambda v: lo_px + (v - lo) / (hi - lo) * (hi_px - lo_px)
    fx = scale(xs, pad_l, width - pad_r)
    fp = scale(ps, height - pad_b, pad_t)
    fc = scale(cs, height - pad_b, pad_t)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" font-family="sans-serif" font-size="11">',
           f'<rect width="{width}" height="{height}" fill="white"/>',
           f'<line x1="{pad_l}" y1="{height - pad_b}" x2="{width - pad_r}" y2="{height - pad_b}" stroke="#4a5568"/>',
           f'<text x="{width / 2}" y="{height - 8}" text-anchor="middle" fill="#2d3748">{offset}</text>',
           f'<text x="8" y="{pad_t + 4}" fill="#2b6cb0">power</text>',
           f'<text x="{width - 8}" y="{pad_t + 4}" text-anchor="end" fill="#c05621">centroid shift</text>']
    for vals, f, colour, cls in ((ps, fp, "#2b6cb0", "sweep-power"), (cs, fc, "#c05621", "sweep-centroid")):
        pts = " ".join(f"{fx(x):.2f},{f(v):.2f}" for x, v in zip(xs, vals))
        out.append(f'<polyline class="{cls}" points="{pts}" fill="none" stroke="{colour}" stroke-width="1.5"/>')
        for x, v in zip(xs, vals):
            out.append(f'<circle class="{cls}-point" cx="{fx(x):.2f}" cy="{f(v):.2f}" r="3" fill="{colour}" '
                       f'data-offset="{x:.6g}" data-value="{v:.6g}"/>')
    for x in (xs[0], xs[-1]):
        out.append(f'<text x="{fx(x):.2f}" y="{height - pad_b + 14}" text-anchor="middle" fill="#4a5568">{x:.3g}</text>')
    out.append(f'<text x="{pad_l - 4}" y="{fp(max(ps)) + 4:.2f}" text-anchor="end" fill="#2b6cb0">{max(ps):.4g}</text>')
    out.append(f'<text x="{pad_l - 4}" y="{fp(min(ps)) + 4:.2f}" text-anchor="end" fill="#2b6cb0">{min(ps):.4g}</text>')
    out.append("</svg>")
    return "\n".join(out)


__all__ = ["IrradianceSensitivity", "PatternRow", "PatternSweep", "SweepRow", "draw_sweep_chart",
           "irradiance_sensitivity", "irradiance_sensitivity_measured", "pattern_sweep", "tolerance_sweep"]
