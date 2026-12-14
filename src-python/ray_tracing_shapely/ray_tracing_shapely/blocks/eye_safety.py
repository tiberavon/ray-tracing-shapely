"""
Python-specific module: eye-safety blocks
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
Eye safety in a block graph: measurements, and the classification flows
===============================================================================
Two kinds of block, and no third (`C-EYE-09`):

- **Measurements** give a classification's *inputs* and no limit or verdict:
  `apparent_source` (α from a size and a distance), `hazard_weighted_radiance`
  (a radiance weighted by a hazard's function, as `chain.hazard_weighted`
  weighs an irradiance), and in the Optiland bridge `eye_exposure` (what an
  eye's pupil collects from a 3D trace).
- **Classifications** run a classification state machine and give its run:
  `chain.classify_iec62471` (lamps and LEDs) and `classify_iec60825_1` here
  (lasers). The flow refuses an incomplete payload and records every
  comparison, so a graph cannot make an incomplete evaluation out of blocks.

There are no blocks over the exposure limits (`mpe_*`, the AELs) or over a
single hazard's comparison: a limit is read in a run's record.
===============================================================================
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from .chain import HAZARDS, _runs_dir, flow_run_summary
from .registry import block
from .types import LASER_CLASSIFICATION, RADIANCE, RAYFILE, TEXT, BlockTypeError, Choice, Optional_, Quantity

LENGTH = Quantity("mm")
ANGLE = Quantity("rad")
POWER = Quantity("W")
WAVELENGTH = Quantity("nm")
TIME = Quantity("s")


@block(inputs={"size": (LENGTH, "the source's size seen from the eye (its long axis, for one that is not round)"),
               "distance": (LENGTH, "from the source to the eye"),
               "short_size": (Optional_(LENGTH), "the short axis, for a source that is not round; null: round")},
       outputs={"alpha": ANGLE})
def apparent_source(size: float, distance: float, short_size: Optional[float] = None) -> float:
    """The apparent source's angular subtense α: 2·atan(size / 2·distance), averaged over two axes.

    Not clamped: each classification flow applies its own standard's bounds on α.
    """
    from ..optical_elements.eye_safety.angular_subtense import angle_from_size_distance  # noqa: PLC0415
    if distance <= 0.0 or size < 0.0 or (short_size is not None and short_size < 0.0):
        raise BlockTypeError("apparent_source: a size of zero or more, at a distance above zero")
    long_rad = angle_from_size_distance(size * 1e-3, distance * 1e-3)
    if short_size is None:
        return long_rad
    return (long_rad + angle_from_size_distance(short_size * 1e-3, distance * 1e-3)) / 2.0


@block(inputs={"radiance": (RADIANCE, "an unweighted radiance, over the whole spectrum"),
               "rayfile": (RAYFILE, "the path of the rayfile whose spectrum weighs it (read from the file)"),
               "hazard": (Choice([h for h in HAZARDS if h in ("blue_light", "retinal_thermal")]),
                          "the IEC 62471 weighting of a radiance: blue_light B(λ), retinal_thermal R(λ)")},
       outputs={"weighted": RADIANCE})
def hazard_weighted_radiance(radiance: float, rayfile: Any, hazard: str) -> float:
    """A hazard-weighted radiance (L_B for blue_light): radiance x ∫S(λ)W(λ)dλ / ∫S(λ)dλ, S the rayfile's spectrum."""
    from ..optical_elements.eye_safety import weighted_fraction  # noqa: PLC0415
    if rayfile.spectrum_nm is None:
        raise BlockTypeError("hazard_weighted_radiance: the rayfile has no spectrum to weigh by")
    try:
        return radiance * weighted_fraction(rayfile.spectrum_nm, hazard)
    except ValueError as exc:
        raise BlockTypeError(f"hazard_weighted_radiance: {exc}") from None


@block(inputs={"power": (POWER, "the accessible emission measured, in W"),
               "wavelength": (WAVELENGTH, "the laser's wavelength"),
               "alpha": (Optional_(ANGLE), "the apparent source's angular subtense; null: a point source "
                                           "(α_min, the strictest)"),
               "duration": (Optional_(TIME), "the time base for Class 1 (and 3R outside the visible); null: "
                                             "the standard's own"),
               "runs_dir": (Optional_(TEXT), "the folder the classification run is written to; null: a new "
                                             "temporary folder")},
       outputs={"classification": LASER_CLASSIFICATION})
def classify_iec60825_1(power: float, wavelength: float, alpha: Optional[float] = None,
                        duration: Optional[float] = None, runs_dir: Optional[str] = None) -> Dict[str, Any]:
    """The IEC 60825-1 laser class, by a run of the classification state machine, and its record.

    The block runs `IEC60825_1ClassificationFlow` and gives the run's class, where the run is
    (``run_id``, ``folder``) and each AEL comparison as the run recorded it.
    """
    from ..optical_elements.eye_safety_classification_flow.iec60825_1_flow import (  # noqa: PLC0415
        IEC60825_1ClassificationFlow,
    )
    payload: Dict[str, Any] = {"measured_power_W": POWER.format(power), "wavelength_nm": WAVELENGTH.format(wavelength)}
    if alpha is not None:
        payload["alpha_rad"] = ANGLE.format(alpha)
    if duration is not None:
        payload["duration_s_class1"] = TIME.format(duration)
    base = _runs_dir(runs_dir, "iec60825-1-")
    flow = IEC60825_1ClassificationFlow(base_dir=base, render_svg=False)
    try:
        flow.submit_input(payload)
    except ValueError as exc:
        raise BlockTypeError(f"classify_iec60825_1: the classification flow refused the inputs: {exc}") from None
    return {"class": flow.result, "run_id": flow.run_id, "folder": str(base / flow.run_id),
            "alpha_rad": flow.payload["alpha_rad"], "limits": flow_run_summary(base, flow.run_id)}


__all__ = ["apparent_source", "classify_iec60825_1", "hazard_weighted_radiance"]
