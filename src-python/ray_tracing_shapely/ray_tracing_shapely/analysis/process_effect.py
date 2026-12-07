"""
Python-specific module: a process or environment error's effect on the light, predicted and re-traced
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
PYTHON-SPECIFIC MODULE: process errors as optical errors (`C-MFG-04`)
===============================================================================
A process or environment error (`manufacturing.process`: shrink, swelling,
temperature, a moulded glass's index, sink) changes the glass; this module
says what it does to the light on a receiver, measured as the tolerance
Monte Carlo measures a part (`tolerance_mc`): the power crossing the receiver
over the nominal's, and the pattern normalised to its mean, by a kernel
estimate.

**A first-order prediction** differentiates the effect: the step at
-h and +h (h half its largest amount), traced, and their central difference. The
prediction at an amount t is the nominal plus t times it: cheap for many
amounts (a temperature range, a set of sink depths), exact while the effect
is linear.

**Never alone** (`C-MFG-04`). A prediction is a linearisation, and a sink
or a large scale need not be linear. So `process_effect` re-traces every
amount it predicts, and each row carries both, and their difference. That
difference is read against its **trace noise**. Every trace is made twice,
at the scene's ray density and at `NOISE_DENSITY_RATIO` times it; a
change from the nominal that differs between the two is noise. A row's
noise is its re-traced change's plus its predicted change's (the
difference's noise times t/2h). One other sampling gives one draw of the
noise, so a prediction agrees within `COVERAGE` (2) times it, as an
expanded uncertainty does. The noise of a whole pattern is larger (a
coarse sampling of a narrow emitter can move every bin), but an effect is a
difference of two traces sampled alike, and so is its noise. A prediction within the noise
is as good as a trace can say; beyond it, the prediction is not to be used
for that amount, and the row says so.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .tolerance_mc import Spec, ToleranceError, _Bench

#: The second ray density the trace noise is measured at, over the scene's.
NOISE_DENSITY_RATIO = 1.13

#: A row's noise is one other sampling's: a single draw of it. A prediction within this many times it
#: agrees (the coverage factor of an expanded uncertainty, GUM section 6.2).
COVERAGE = 2.0

#: The difference step, as a share of the largest amount predicted.
STEP_SHARE = 0.5


class ProcessEffectError(ToleranceError):
    """A process effect that cannot be measured as asked, with the reason."""


@dataclass(frozen=True)
class EffectRow:
    """One amount of the step: the first-order prediction and the re-trace, side by side.

    Attributes:
        amount: The step's amount (1: the step as given).
        predicted_power, retraced_power: The power on the receiver over the nominal's.
        predicted_shape, retraced_shape: The largest change of the normalised pattern from the nominal's.
        error_power, error_shape: How far the prediction is from the re-trace, in each.
        noise_power, noise_shape: The trace noise of that difference: the re-traced change's and the
            predicted change's, each from a second ray density.
        within_noise: Both differences within `COVERAGE` times their trace noise.
        used: With a specification, the re-traced part's use of it (1: its edge).
        predicted_pattern, retraced_pattern: The normalised patterns, one value per bin.
    """

    amount: float
    predicted_power: float
    retraced_power: float
    predicted_shape: float
    retraced_shape: float
    error_power: float
    error_shape: float
    noise_power: float
    noise_shape: float
    within_noise: bool
    used: Optional[float]
    predicted_pattern: Tuple[float, ...]
    retraced_pattern: Tuple[float, ...]

    def as_dict(self) -> Dict[str, Any]:
        return {"amount": self.amount,
                "predicted": {"power_ratio": self.predicted_power, "shape": self.predicted_shape,
                              "pattern": list(self.predicted_pattern)},
                "retraced": {"power_ratio": self.retraced_power, "shape": self.retraced_shape,
                             "pattern": list(self.retraced_pattern), "used": self.used},
                "error": {"power": self.error_power, "shape": self.error_shape},
                "noise": {"power": self.noise_power, "shape": self.noise_shape},
                "within_noise": self.within_noise}


@dataclass(frozen=True)
class ProcessEffect:
    """A step's effect on the receiver: its derivative, and each amount predicted and re-traced.

    Attributes:
        step: The step (`ProcessStep.as_dict`), with its constants and their sources.
        element, receiver, bins, centres: What was measured, and the bins' centres along the receiver.
        nominal: The nominal pattern, normalised to its mean.
        step_h: The difference step, as an amount.
        d_power, d_pattern: The derivative per unit amount.
        noise_power, noise_shape: The largest of the rows' trace noise.
        noise_density: That second density.
        rows: One per amount.
        spec: The specification the re-traces were judged against, if any.
    """

    step: Dict[str, Any]
    element: str
    receiver: Tuple[Tuple[float, float], Tuple[float, float]]
    bins: int
    centres: Tuple[float, ...]
    nominal: Tuple[float, ...]
    step_h: float
    d_power: float
    d_pattern: Tuple[float, ...]
    noise_power: float
    noise_shape: float
    noise_density: float
    rows: Tuple[EffectRow, ...]
    spec: Optional[Dict[str, Any]] = None

    @property
    def linear(self) -> bool:
        """Every amount's prediction within the trace noise of its re-trace."""
        return all(r.within_noise for r in self.rows)

    def describe(self) -> str:
        lines = [f"{self.step.get('describe', self.step.get('name'))} on {self.element!r}",
                 "  amount  power pred / retraced (noise)    shape pred / retraced (noise)   within noise"]
        for r in self.rows:
            lines.append(f"  {r.amount:6.3g}  {r.predicted_power:.4f} / {r.retraced_power:.4f} ({r.noise_power:.1e})"
                         f"    {r.predicted_shape:.3f} / {r.retraced_shape:.3f} ({r.noise_shape:.3f})"
                         f"     {'yes' if r.within_noise else 'no'}")
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"step": self.step, "element": self.element, "receiver": [list(p) for p in self.receiver],
                "bins": self.bins, "centres": list(self.centres), "nominal": list(self.nominal),
                "step_h": self.step_h, "derivative": {"power": self.d_power, "pattern": list(self.d_pattern)},
                "noise": {"power": self.noise_power, "shape": self.noise_shape, "density": self.noise_density},
                "rows": [r.as_dict() for r in self.rows], "linear": self.linear, "spec": self.spec}


def process_effect(scene: Any, element: str, receiver: Sequence[Sequence[float]], step: Any, *,
                   amounts: Sequence[float] = (1.0,), axis: Any = None, bins: int = 40, seed: int = 0,
                   max_rays: int = 2_000_000, spec: Optional[Spec] = None,
                   step_share: float = STEP_SHARE) -> ProcessEffect:
    """A process or environment step's effect on the receiver: predicted to first order, and re-traced.

    Args:
        scene: The scene, with the design in it as ``element`` (not changed).
        element: The glass's name.
        receiver: [[x, y], [x, y]]; the light is counted across its left normal.
        step: A `manufacturing.process.ProcessStep`.
        amounts: The amounts to predict and re-trace (the step times each).
        axis: (point, direction) when the element declares no revolve axis.
        spec: A `Spec` to judge each re-trace against.
        step_share: The difference step as a share of the largest amount.

    Raises:
        ProcessEffectError: no amount, a zero amount only, a step share outside (0, 1], or a step the
            glass cannot take (the reason from `manufacturing.process`).
    """
    from ..optical_elements.manufacturing.process import ProcessStep, apply_process  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    if not isinstance(step, ProcessStep):
        raise ProcessEffectError(f"step is a manufacturing.process.ProcessStep, got {type(step).__name__}")
    ts = [float(t) for t in amounts]
    if not ts or not any(t != 0.0 for t in ts):
        raise ProcessEffectError("at least one non-zero amount")
    if not 0.0 < step_share <= 1.0:
        raise ProcessEffectError(f"step_share is in (0, 1], got {step_share!r}")
    bench = _Bench(scene, element, receiver, axis=axis, bins=bins, seed=seed, max_rays=max_rays)
    big = max(abs(t) for t in ts)
    h = step_share * big

    density = float(getattr(scene, "ray_density", 1.0)) * NOISE_DENSITY_RATIO
    p0_2, e0_2 = bench.trace([], density=density)

    def at(t: float) -> Tuple[float, np.ndarray, float, np.ndarray]:
        """The change at amount t from the nominal, power ratio and pattern, at the scene's density, and
        how much that change differs at the second density (its noise)."""
        s = step.times(t)
        build = lambda sc: apply_process(bench.obj, s, sc, axis=axis, profile=bench.profile)   # noqa: E731
        try:
            p1, e1 = bench.trace([], build=build)
            p2, e2 = bench.trace([], build=build, density=density)
        except ManufacturingError as exc:
            raise ProcessEffectError(f"{step.name} × {t:g}: {exc}") from None
        dp, de = p1 / bench.power - 1.0, e1 - bench.nominal
        return dp, de, (p2 / p0_2 - 1.0) - dp, (e2 - e0_2) - de

    dp_plus, de_plus, np_plus, ne_plus = at(h)
    dp_minus, de_minus, np_minus, ne_minus = at(-h)
    d_power = (dp_plus - dp_minus) / (2.0 * h)
    d_pattern = (de_plus - de_minus) / (2.0 * h)
    rows: List[EffectRow] = []
    noise_p, noise_s = 0.0, 0.0
    for t in ts:
        dp, de, n_p, n_e = at(t)
        k = t / (2.0 * h)
        row_np = abs(n_p) + abs(k * (np_plus - np_minus))
        row_ns = float(np.max(np.abs(n_e)) + np.max(np.abs(k * (ne_plus - ne_minus))))
        noise_p, noise_s = max(noise_p, row_np), max(noise_s, row_ns)
        ratio, pred_ratio = 1.0 + dp, 1.0 + t * d_power
        e_t, pred = bench.nominal + de, bench.nominal + t * d_pattern
        err_p, err_s = abs(pred_ratio - ratio), float(np.max(np.abs(pred - e_t)))
        shape = float(np.max(np.abs(de))) if ratio > 0 else math.inf
        rows.append(EffectRow(t, pred_ratio, ratio, float(np.max(np.abs(t * d_pattern))), shape, err_p, err_s,
                              row_np, row_ns, err_p <= COVERAGE * row_np and err_s <= COVERAGE * row_ns,
                              None if spec is None else spec.used(ratio, shape),
                              tuple(float(v) for v in pred), tuple(float(v) for v in e_t)))
    noise_power, noise_shape = noise_p, noise_s
    return ProcessEffect(step.as_dict(), element, (bench.a, bench.b), bench.bins, bench.centres,
                         tuple(float(v) for v in bench.nominal), h, float(d_power),
                         tuple(float(v) for v in d_pattern), float(noise_power), noise_shape, density, tuple(rows),
                         None if spec is None else spec.as_dict())


__all__ = ["COVERAGE", "NOISE_DENSITY_RATIO", "STEP_SHARE", "EffectRow", "ProcessEffect", "ProcessEffectError",
           "process_effect"]
