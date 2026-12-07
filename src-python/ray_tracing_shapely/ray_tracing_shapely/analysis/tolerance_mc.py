"""
Python-specific module: tolerances as optical errors, by sensitivity and by Monte Carlo, and the yield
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
PYTHON-SPECIFIC MODULE: tolerance Monte Carlo (`C-MFG-10`)
===============================================================================
A tolerance table (`manufacturing.tolerances`) applied to a design: each
entry becomes one or more axes (`perturb.tolerance_axes`: a mode on a face,
between -limit and +limit), each axis a perturbed glass (`perturb.perturb`),
each glass a trace of the scene with it in place of the design, measured on a
receiver segment as `misalignment.pattern_sweep` measures: the power crossing
it and the irradiance normalised to its own mean. Each crossing counts as a
Gaussian of width L/bins along the receiver (a kernel estimate), its power as
the share of that Gaussian on the receiver: a part's numbers then move
continuously with its perturbation, where a binned count jumps when one ray
changes bin (a few hundred rays, a tenth of a percent of a decenter, would
otherwise read as a change of shape).

**The specification** (`Spec`) is what a part must meet: a share of the
nominal power on the receiver, a largest shape difference
max |E/Ē - E₀/Ē₀| against the nominal pattern, or both. A part's **use** of
the specification is the larger of its power loss over the allowed loss and
its shape difference over the allowed one: 1 is the edge.

**Sensitivity first** (`tolerance_sensitivity`): each axis alone at -limit
and +limit (Optiland's sensitivity analysis does the same), and the radius
also as springing, both faces together (Schaub section 4.4.1). It ranks the
entries by their use of the specification; `rules.SPEC_TOO_TIGHT` reads it.

**Then the Monte Carlo** (`tolerance_mc`): every axis drawn at once, per part,
from a named distribution (`tolerances.draw`, Optiland's four). Replicated
parts are not uniformly distributed, and Schaub recommends trying endpoint
and parabolic among others (section 4.3.5), so a run without ``end_point``
and ``parabolic`` is refused. The **yield** of a distribution is the share of
its parts that meet the specification; `cost.yield_costs` turns yields into
moulding costs (Mäkinen section 8.9). A few draws' patterns are kept, and the
worst draw's, as Schaub's image simulation keeps a few as-built images.

All traces use one seed, so that a difference between two parts is the
perturbation's and not the sampling's.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

XY = Tuple[float, float]

#: The distributions a Monte Carlo must run (Schaub section 4.3.5).
REQUIRED_DISTRIBUTIONS: Tuple[str, ...] = ("end_point", "parabolic")


class ToleranceError(ValueError):
    """A tolerance analysis that cannot be run as asked, with the reason."""


@dataclass(frozen=True)
class Spec:
    """What a part must meet on the receiver.

    Attributes:
        min_power: The power crossing the receiver over the nominal design's, at least (0.95: at most
            5 % lost).
        max_shape: The largest shape difference max |E/Ē - E₀/Ē₀| over the bins, at most.
    """

    min_power: Optional[float] = None
    max_shape: Optional[float] = None

    def __post_init__(self) -> None:
        if self.min_power is None and self.max_shape is None:
            raise ToleranceError("a specification needs min_power, max_shape or both")
        if self.min_power is not None and not 0.0 < self.min_power < 1.0:
            raise ToleranceError(f"min_power is a share of the nominal power in (0, 1), got {self.min_power!r}")
        if self.max_shape is not None and not self.max_shape > 0.0:
            raise ToleranceError(f"max_shape must be positive, got {self.max_shape!r}")

    def used(self, power_ratio: float, shape: float) -> float:
        """How much of the specification a part uses: 1 at its edge, above 1 outside it."""
        out = 0.0
        if self.min_power is not None:
            out = max(out, (1.0 - power_ratio) / (1.0 - self.min_power))
        if self.max_shape is not None:
            out = max(out, shape / self.max_shape)
        return out

    def describe(self) -> str:
        parts = []
        if self.min_power is not None:
            parts.append(f"power ≥ {self.min_power:.3g} of nominal")
        if self.max_shape is not None:
            parts.append(f"shape difference ≤ {self.max_shape:.3g}")
        return " and ".join(parts)

    def as_dict(self) -> Dict[str, Any]:
        return {"min_power": self.min_power, "max_shape": self.max_shape, "describe": self.describe()}


@dataclass(frozen=True)
class Outcome:
    """One part traced: its power over the nominal's, its shape difference, and its use of the spec."""

    power_ratio: float
    shape: float
    used: float

    @property
    def passed(self) -> bool:
        return self.used <= 1.0

    def as_dict(self) -> Dict[str, Any]:
        return {"power_ratio": self.power_ratio, "shape": self.shape, "used": self.used, "passed": self.passed}


class _Bench:
    """The scene, the element and the receiver, ready to trace a part."""

    def __init__(self, scene: Any, element: str, receiver: Sequence[Sequence[float]], *, axis: Any, bins: int,
                 seed: int, max_rays: int) -> None:
        from ..optical_elements.manufacturing.perturb import faces_of, profile_of  # noqa: PLC0415
        from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
        from . import scene_file as sf  # noqa: PLC0415
        obj = scene.get_object_by_name(element) if hasattr(scene, "get_object_by_name") else None
        if obj is None:
            raise ToleranceError(f"no element {element!r} in the scene")
        try:
            self.profile = profile_of(obj)
            self.faces = faces_of(obj, axis=axis, profile=self.profile)
        except (ManufacturingError, ValueError) as exc:
            raise ToleranceError(f"{element!r}: {exc}") from None
        if len(receiver) != 2:
            raise ToleranceError("receiver is [[x, y], [x, y]]")
        self.a = (float(receiver[0][0]), float(receiver[0][1]))
        self.b = (float(receiver[1][0]), float(receiver[1][1]))
        self.length = math.dist(self.a, self.b)
        if not self.length > 0:
            raise ToleranceError("the receiver has no length")
        if bins < 2:
            raise ToleranceError("at least two bins")
        self.obj, self.name, self.axis = obj, element, axis
        self.bins, self.seed, self.max_rays = int(bins), int(seed), int(max_rays)
        self.saved = sf.scene_to_dict(scene)
        self.centres: Tuple[float, ...] = ()
        power, profile = self.trace([])
        if not power > 0:
            raise ToleranceError(f"no light crosses the receiver with the nominal {element!r}")
        self.power, self.nominal = power, profile

    def trace(self, perturbations: Sequence[Any], *, build: Optional[Callable[[Any], Any]] = None,
              density: Optional[float] = None) -> Tuple[float, np.ndarray]:
        """The power on the receiver and the pattern normalised to its mean, by a kernel estimate.

        Args:
            perturbations: The tolerance perturbations of the element (`perturb.perturb`).
            build: In their place, ``build(scene)`` returns the glass to trace instead of the element.
            density: The ray density, in place of the scene's.
        """
        from ..optical_elements.manufacturing.perturb import perturb  # noqa: PLC0415
        from . import scene_file as sf  # noqa: PLC0415
        from .measured_field import _trace  # noqa: PLC0415
        scene = sf.scene_from_dict(self.saved)
        scene.remove_object(scene.get_object_by_name(self.name))
        if build is not None:
            glass = build(scene)
        else:
            glass = perturb(self.obj, perturbations, scene, axis=self.axis, faces=self.faces, profile=self.profile)
        scene.add_object(glass)
        if density is not None:
            scene.ray_density = float(density)
        segs, _ = _trace(scene, self.seed, self.max_rays, False)
        s, w = _crossings(segs, self.a, self.b)
        L, h = self.length, self.length / self.bins
        centres = (np.arange(self.bins) + 0.5) * h
        self.centres = tuple(float(c) for c in centres)
        if not len(s):
            return 0.0, np.zeros(self.bins)
        erf = np.vectorize(math.erf)
        inside = 0.5 * (erf((L - s) / (h * math.sqrt(2))) - erf(-s / (h * math.sqrt(2))))
        power = float(np.sum(w * inside))
        e = np.exp(-0.5 * ((centres[:, None] - s[None, :]) / h) ** 2) @ w / (h * math.sqrt(2 * math.pi))
        mean = float(np.mean(e))
        return power, (e / mean if mean > 0 else np.zeros_like(e))

    def outcome(self, perturbations: Sequence[Any], spec: Spec, *,
                build: Optional[Callable[[Any], Any]] = None) -> Tuple[Outcome, np.ndarray]:
        power, profile = self.trace(perturbations, build=build)
        ratio = power / self.power
        shape = float(np.max(np.abs(profile - self.nominal))) if power > 0 else math.inf
        return Outcome(ratio, shape, spec.used(ratio, shape)), profile


def _crossings(segs: Sequence[Tuple[XY, XY, float]], a: XY, b: XY) -> Tuple[np.ndarray, np.ndarray]:
    """Where each ray segment crosses the receiver's line (distance from ``a``) and its signed power
    (positive across the left normal), for crossings within half a receiver of its ends."""
    if not len(segs):
        return np.zeros(0), np.zeros(0)
    arr = np.array([(p[0], p[1], q[0], q[1], w) for p, q, w in segs], float)
    px, py, dx, dy, w = arr[:, 0], arr[:, 1], arr[:, 2] - arr[:, 0], arr[:, 3] - arr[:, 1], arr[:, 4]
    ux, uy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(ux, uy)
    den = dx * uy - dy * ux
    ok = den != 0.0
    den = np.where(ok, den, 1.0)
    t = ((a[0] - px) * uy - (a[1] - py) * ux) / den
    f = ((a[0] - px) * dy - (a[1] - py) * dx) / den
    keep = ok & (t >= 0.0) & (t <= 1.0) & (f >= -0.5) & (f <= 1.5)
    sign = np.where(dx * (-uy) + dy * ux > 0, 1.0, -1.0)
    return f[keep] * length, (w * sign)[keep]


@dataclass(frozen=True)
class SensitivityRow:
    """One axis at -limit and +limit."""

    axis: Any
    minus: Outcome
    plus: Outcome

    @property
    def used(self) -> float:
        return max(self.minus.used, self.plus.used)

    def as_dict(self) -> Dict[str, Any]:
        return {"axis": self.axis.as_dict(), "minus": self.minus.as_dict(), "plus": self.plus.as_dict(),
                "used": self.used}


@dataclass(frozen=True)
class ToleranceSensitivity:
    """Each axis of a tolerance set alone at its limits, and the radius as springing.

    Attributes:
        tolerance_set: The set's name; ``source`` its table.
        spec: The specification.
        rows: One per axis, in the set's order; ``springing`` the radius with both faces together.
        skipped: (entry, why) for the entries not traced.
        nominal_power: The power crossing the receiver with the design.
    """

    tolerance_set: str
    source: str
    spec: Spec
    rows: Tuple[SensitivityRow, ...]
    springing: Tuple[SensitivityRow, ...]
    skipped: Tuple[Tuple[str, str], ...]
    nominal_power: float
    notes: Tuple[str, ...] = ()

    def ranked(self) -> List[SensitivityRow]:
        """The rows, the largest use of the specification first."""
        return sorted(self.rows, key=lambda r: -r.used)

    def by_entry(self) -> Dict[str, float]:
        """Each entry's largest use over its axes."""
        out: Dict[str, float] = {}
        for r in self.rows:
            out[r.axis.entry] = max(out.get(r.axis.entry, 0.0), r.used)
        return out

    def describe(self) -> str:
        lines = [f"sensitivity, {self.tolerance_set} ({self.source}), against {self.spec.describe()}:"]
        for r in self.ranked():
            lines.append(f"  {r.axis.label}: ±{r.axis.limit:.4g} uses {r.used:.0%} "
                         f"(power {r.minus.power_ratio:.4f} / {r.plus.power_ratio:.4f}, shape "
                         f"{r.minus.shape:.3g} / {r.plus.shape:.3g})")
        for r in self.springing:
            lines.append(f"  springing, {r.axis.label}: ±{r.axis.limit:.4g} uses {r.used:.0%}")
        lines += [f"  not traced: {e}: {why}" for e, why in self.skipped]
        return "\n".join(lines + [f"  note: {n}" for n in self.notes])

    def as_dict(self) -> Dict[str, Any]:
        return {"tolerance_set": self.tolerance_set, "source": self.source, "spec": self.spec.as_dict(),
                "rows": [r.as_dict() for r in self.rows], "springing": [r.as_dict() for r in self.springing],
                "skipped": [list(s) for s in self.skipped], "nominal_power": self.nominal_power,
                "by_entry": self.by_entry(), "notes": list(self.notes), "describe": self.describe()}


def _set(tolerance_set: Any) -> Any:
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    from ..optical_elements.manufacturing.tolerances import tolerance_set as lookup  # noqa: PLC0415
    if isinstance(tolerance_set, str):
        try:
            return lookup(tolerance_set)
        except ManufacturingError as exc:
            raise ToleranceError(str(exc)) from None
    return tolerance_set


def _axes(bench: _Bench, tset: Any, mm_per_unit: float, end: str, radius: str) -> Tuple[List[Any], List[Any]]:
    from ..optical_elements.manufacturing.perturb import tolerance_axes  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    try:
        return tolerance_axes(tset, bench.faces, mm_per_unit, end=end, radius=radius)
    except ManufacturingError as exc:
        raise ToleranceError(str(exc)) from None


def _mm_per_unit(scale: Any) -> float:
    mm = float(getattr(scale, "mm_per_unit", scale))
    if not (mm > 0 and math.isfinite(mm)):
        raise ToleranceError(f"scale is a PhysicalScale or mm per scene unit, got {scale!r}")
    return mm


def tolerance_sensitivity(scene: Any, element: str, receiver: Sequence[Sequence[float]], tolerance_set: Any,
                          scale: Any, *, spec: Spec, end: str = "loose", axis: Any = None, bins: int = 20,
                          seed: int = 1, max_rays: int = 2_000_000) -> ToleranceSensitivity:
    """Each axis of a tolerance set alone, at -limit and +limit, against a specification.

    Args:
        scene: The scene, with ``element`` and its light.
        element: The glass's name; it needs a revolve axis (declared, or ``axis``).
        receiver: The segment [[x, y], [x, y]]; light crossing its left normal counts.
        tolerance_set: A `ToleranceSet` or its name (`tolerances.tolerance_set_names`).
        scale: A `PhysicalScale` (or mm per scene unit): the lengths of the table are in mm.
        spec: The specification.
        end: For a table's span (``±3–5``), its loose or tight end.
        axis: (point, direction), when the element declares none.
        bins: Points along the receiver the pattern is compared at; the kernel's width is the receiver's
            length over ``bins``.
        seed: The trace's seed (one for every part).

    Raises:
        ToleranceError: no such element or set, no axis, no light on the receiver, a bad scale.
    """
    tset = _set(tolerance_set)
    bench = _Bench(scene, element, receiver, axis=axis, bins=bins, seed=seed, max_rays=max_rays)
    mm = _mm_per_unit(scale)
    axes, skipped = _axes(bench, tset, mm, end, "each")
    both, _ = _axes(bench, tset, mm, end, "both")

    def row(ax: Any) -> SensitivityRow:
        return SensitivityRow(ax, bench.outcome([ax.at(-ax.limit)], spec)[0], bench.outcome([ax.at(ax.limit)], spec)[0])
    rows = tuple(row(ax) for ax in axes)
    spring = tuple(row(ax) for ax in both if ax.mode == "both_faces_scale")
    notes = (f"traced at {mm:g} mm per scene unit; the thickness moves the last face",)
    return ToleranceSensitivity(tset.name, tset.source, spec, rows, spring, tuple(skipped), bench.power, notes)


@dataclass(frozen=True)
class Draw:
    """One part of a Monte Carlo: the value drawn on each axis (in the run's axis order) and its outcome."""

    index: int
    values: Tuple[float, ...]
    outcome: Outcome

    def as_dict(self) -> Dict[str, Any]:
        return {"index": self.index, "values": list(self.values), **self.outcome.as_dict()}


@dataclass(frozen=True)
class DistributionRun:
    """A Monte Carlo's parts drawn from one distribution, its yield, and the patterns kept."""

    distribution: str
    draws: Tuple[Draw, ...]
    kept: Tuple[Tuple[int, Tuple[float, ...]], ...]

    @property
    def yield_(self) -> float:
        return sum(d.outcome.passed for d in self.draws) / len(self.draws)

    @property
    def worst(self) -> Draw:
        return max(self.draws, key=lambda d: d.outcome.used)

    def power_ratios(self) -> List[float]:
        return [d.outcome.power_ratio for d in self.draws]

    def as_dict(self) -> Dict[str, Any]:
        return {"distribution": self.distribution, "yield": self.yield_, "draws": [d.as_dict() for d in self.draws],
                "kept": [{"index": i, "profile": list(p)} for i, p in self.kept], "worst": self.worst.index}


@dataclass(frozen=True)
class ToleranceMC:
    """A tolerance Monte Carlo: the axes, one run per distribution, the yields, the nominal pattern."""

    tolerance_set: str
    source: str
    spec: Spec
    axes: Tuple[Any, ...]
    skipped: Tuple[Tuple[str, str], ...]
    runs: Tuple[DistributionRun, ...]
    centres: Tuple[float, ...]
    nominal: Tuple[float, ...]
    nominal_power: float
    seed: int
    notes: Tuple[str, ...] = field(default=())

    @property
    def distributions(self) -> List[str]:
        return [r.distribution for r in self.runs]

    def yields(self) -> Dict[str, float]:
        return {r.distribution: r.yield_ for r in self.runs}

    def run(self, distribution: str) -> DistributionRun:
        for r in self.runs:
            if r.distribution == distribution:
                return r
        raise ToleranceError(f"no run of {distribution!r}; the runs: {', '.join(self.distributions)}")

    def describe(self) -> str:
        n = len(self.runs[0].draws)
        lines = [f"Monte Carlo, {self.tolerance_set} ({self.source}): {n} parts per distribution, "
                 f"{len(self.axes)} axes, against {self.spec.describe()}"]
        for r in self.runs:
            p = r.power_ratios()
            lines.append(f"  {r.distribution}: yield {r.yield_:.0%}; power {min(p):.4f}–{max(p):.4f} of nominal; "
                         f"worst part #{r.worst.index} uses {r.worst.outcome.used:.0%}")
        lines += [f"  not traced: {e}: {why}" for e, why in self.skipped]
        return "\n".join(lines + [f"  note: {x}" for x in self.notes])

    def as_dict(self) -> Dict[str, Any]:
        return {"tolerance_set": self.tolerance_set, "source": self.source, "spec": self.spec.as_dict(),
                "axes": [a.as_dict() for a in self.axes], "skipped": [list(s) for s in self.skipped],
                "distributions": self.distributions, "yields": self.yields(), "runs": [r.as_dict() for r in self.runs],
                "centres": list(self.centres), "nominal": list(self.nominal), "nominal_power": self.nominal_power,
                "seed": self.seed, "notes": list(self.notes), "describe": self.describe()}


def _distributions(distributions: Sequence[str]) -> List[str]:
    from ..optical_elements.manufacturing.tolerances import DISTRIBUTIONS  # noqa: PLC0415
    names = list(dict.fromkeys(distributions))
    unknown = [d for d in names if d not in DISTRIBUTIONS]
    if unknown:
        raise ToleranceError(f"unknown distributions {unknown}; the distributions: {', '.join(DISTRIBUTIONS)}")
    missing = [d for d in REQUIRED_DISTRIBUTIONS if d not in names]
    if missing:
        raise ToleranceError(f"a tolerance Monte Carlo runs {' and '.join(REQUIRED_DISTRIBUTIONS)} at least "
                             f"(replicated parts are not uniformly distributed; Schaub section 4.3.5): "
                             f"{', '.join(missing)} missing")
    return names


def tolerance_mc(scene: Any, element: str, receiver: Sequence[Sequence[float]], tolerance_set: Any, scale: Any, *,
                 spec: Spec, distributions: Sequence[str] = REQUIRED_DISTRIBUTIONS, n: int = 50, seed: int = 0,
                 keep: int = 3, end: str = "loose", radius: str = "each", axis: Any = None, bins: int = 20,
                 trace_seed: int = 1, max_rays: int = 2_000_000) -> ToleranceMC:
    """A Monte Carlo of a tolerance set: ``n`` parts per distribution, every axis drawn at once.

    Args:
        scene, element, receiver, tolerance_set, scale, spec, end, axis, bins: As `tolerance_sensitivity`.
        distributions: Named as Optiland names them; ``end_point`` and ``parabolic`` must be among them.
        n: Parts per distribution.
        seed: The draws' seed: each distribution draws from its own generator seeded with it.
        keep: The first ``keep`` parts' patterns are kept, and the worst part's.
        radius: ``"each"`` (each face's radius drawn on its own) or ``"both"`` (springing).
        trace_seed: The traces' seed (one for every part).

    Raises:
        ToleranceError: ``end_point`` or ``parabolic`` missing, an unknown distribution, ``n`` below 1, and
            the refusals of `tolerance_sensitivity`.
    """
    from ..optical_elements.manufacturing.tolerances import draw  # noqa: PLC0415
    names = _distributions(distributions)
    if int(n) < 1:
        raise ToleranceError(f"n is at least 1, got {n!r}")
    tset = _set(tolerance_set)
    bench = _Bench(scene, element, receiver, axis=axis, bins=bins, seed=trace_seed, max_rays=max_rays)
    axes, skipped = _axes(bench, tset, _mm_per_unit(scale), end, radius)
    if not axes:
        raise ToleranceError(f"{tset.name}: no entry is traced ({', '.join(e for e, _ in skipped)})")
    runs = []
    for dist in names:
        rng = np.random.default_rng(seed)
        draws: List[Draw] = []
        profiles: Dict[int, np.ndarray] = {}
        for i in range(int(n)):
            values = tuple(draw(dist, rng, -a.limit, a.limit) for a in axes)
            out, prof = bench.outcome([a.at(v) for a, v in zip(axes, values)], spec)
            draws.append(Draw(i, values, out))
            if i < keep:
                profiles[i] = prof
            elif out.used > max(d.outcome.used for d in draws[:-1]):
                profiles = {k: v for k, v in profiles.items() if k < keep}
                profiles[i] = prof
        worst = max(draws, key=lambda d: d.outcome.used).index
        kept = tuple((i, tuple(float(x) for x in p)) for i, p in sorted(profiles.items()) if i < keep or i == worst)
        runs.append(DistributionRun(dist, tuple(draws), kept))
    notes = (f"draws seeded {seed}; one trace seed ({trace_seed}) for every part",
             "radius drawn " + ("per face" if radius == "each" else "on both faces together (springing)"))
    return ToleranceMC(tset.name, tset.source, spec, tuple(axes), tuple(skipped), tuple(runs), bench.centres,
                       tuple(float(x) for x in bench.nominal), bench.power, int(seed), notes)


__all__ = ["REQUIRED_DISTRIBUTIONS", "Draw", "DistributionRun", "Outcome", "SensitivityRow", "Spec", "ToleranceError",
           "ToleranceMC", "ToleranceSensitivity", "tolerance_mc", "tolerance_sensitivity"]
