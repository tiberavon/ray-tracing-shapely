"""
Python-specific module: polishing_time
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
POLISHING TIME -- how long a glass face takes to polish, by Preston's equation
===============================================================================
**The rate** is Preston's equation, as T. Suratwala gives it (*Materials
Science and Technology of Optical Fabrication*, Wiley, 2018, eq. 1.3):

    dh/dt = k_p σ_o V_r

the thickness removed per unit time, from the Preston coefficient k_p
(m²/N), the applied pressure σ_o and the mean relative velocity V_r.

- **Preston coefficients** (`PRESTON_COEFFICIENTS`), section 2.2, ceria
  slurry: on a pitch lap at pH 7, fused silica 3.3, BK7 10.4 and SF6 1.6
  (×10⁻¹³ m²/N), one process for the three, so they compare; on a
  polyurethane pad, fused silica 9-20. A coefficient belongs to one process
  (slurry, lap, pH, ...), so another glass or lap needs an `Override` with
  its source. A pad's range is kept as a band, and every result after it is
  a band (low, high).
- **Pressure**: 0.3 psi (2068 Pa), "a common optical-polishing pressure"
  (section 4.1). **Velocity**: 0.8 m/s, the mean relative velocity of one
  study in section 3.1.3, marked ``"assumed"``: it is one machine's.
- **A check**: fused silica on pitch at these gives 1.97 µm/h, inside the
  polishing band of the book's Fig. 1.3 (0.5-3.5 µm/h).

**The depth** to remove is set by the last grind, after R. Williamson
(*Field Guide to Optical Fabrication*, SPIE FG20, 2011, *Free-Abrasive
Grinding*): subsurface damage "can safely be assumed to be less than 1.4×
the grit size. It is good practice to remove 2× the previous grit size."
`removal_depth` gives either (``"practice"``, 2×; ``"ssd_bound"``, 1.4×).
Suratwala measures the damage-to-roughness ratio from 1.4 to 49, so the depth
is the weakest input.

**The time** per face is depth / rate. A block holds several parts, and
polishing one face of the block polishes that face on all of them: the
hours per part divide by the parts on the block (assumed, and marked). A
prism's faces at different angles each need their own block.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence, Tuple

from ..manufacturing.sourced import Constant, ManufacturingError, Override

SURATWALA = ("T. Suratwala, Materials Science and Technology of Optical Fabrication "
             "(Wiley/American Ceramic Society, 2018)")
WILLIAMSON = "Williamson, Field Guide to Optical Fabrication (SPIE FG20, 2011)"

PSI = 6894.757  # Pa

#: Preston coefficients (m²/N) as (low, high), ceria slurry, by (glass, lap); section 2.2.
PRESTON_COEFFICIENTS: Dict[Tuple[str, str], Tuple[float, float]] = {
    ("FS", "pitch"): (3.3e-13, 3.3e-13),
    ("BK7", "pitch"): (10.4e-13, 10.4e-13),
    ("SF6", "pitch"): (1.6e-13, 1.6e-13),
    ("FS", "polyurethane"): (9e-13, 20e-13),
}

#: The pressure of the examples (Pa): 0.3 psi, section 4.1.
PRESSURE = Constant("pressure", 0.3 * PSI, "Pa", f"{SURATWALA}, section 4.1: 0.3 psi, \"a common "
                    "optical-polishing pressure\"", "cited")
#: The mean relative velocity (m/s): one study's, section 3.1.3.
VELOCITY = Constant("velocity", 0.8, "m/s", f"{SURATWALA}, section 3.1.3: the mean relative velocity of one "
                    "study (80 cm/s), one machine's", "assumed")

#: Fig. 1.3's polishing band for fused silica (µm/h), for the check.
FIG_1_3_POLISHING = (0.5, 3.5)

_RULES = {"practice": (2.0, "\"It is good practice to remove 2x the previous grit size\""),
          "ssd_bound": (1.4, "subsurface damage \"can safely be assumed to be less than 1.4x the grit size\"")}


def preston_coefficient(glass: str, lap: str = "pitch", override: Optional[Override] = None) -> Constant:
    """The Preston coefficient (m²/N, a band (low, high)) of ``glass`` on ``lap``, or the caller's `Override`.

    An override's value is a number or a (low, high) pair.

    Raises:
        ManufacturingError: a glass and lap the book does not give and no override, or an override not in m²/N.
    """
    if override is not None:
        if override.unit != "m^2/N":
            raise ManufacturingError(f"a Preston coefficient is in m^2/N, not {override.unit}")
        band = _band(override.value, "the Preston coefficient")
        return Constant("preston_coefficient", band, "m^2/N", override.source, "override")
    band = PRESTON_COEFFICIENTS.get((glass, lap))
    if band is None:
        known = ", ".join(f"{g} on {lp}" for g, lp in PRESTON_COEFFICIENTS)
        raise ManufacturingError(f"{SURATWALA} gives no Preston coefficient for {glass} on {lap} (it gives {known}); "
                                 "pass an Override with its source")
    return Constant("preston_coefficient", band, "m^2/N", f"{SURATWALA}, section 2.2, ceria slurry on {lap}",
                    "cited")


def _band(value: Any, what: str) -> Tuple[float, float]:
    low, high = (value, value) if isinstance(value, (int, float)) else tuple(value)
    low, high = float(low), float(high)
    if not (0 < low <= high):
        raise ManufacturingError(f"{what} is positive, low <= high, not {value!r}")
    return low, high


def removal_rate(k_p: Constant, pressure: Constant = PRESSURE, velocity: Constant = VELOCITY) -> Constant:
    """Preston's rate, k_p σ_o V_r, as a band (low, high) in µm/h.

    Raises:
        ManufacturingError: a pressure not in Pa, a velocity not in m/s, or either not positive.
    """
    if pressure.unit != "Pa" or velocity.unit != "m/s" or not (pressure.value > 0 and velocity.value > 0):
        raise ManufacturingError(f"pressure is positive in Pa and velocity in m/s, not {pressure.value} "
                                 f"{pressure.unit} and {velocity.value} {velocity.unit}")
    low, high = _band(k_p.value, "the Preston coefficient")
    k = float(pressure.value) * float(velocity.value) * 1e6 * 3600.0          # m/s -> µm/h
    marks = {k_p.mark, pressure.mark, velocity.mark}
    mark = "override" if "override" in marks else ("assumed" if "assumed" in marks else "cited")
    return Constant("removal_rate", (low * k, high * k), "µm/h",
                    f"{SURATWALA}, eq. 1.3 (dh/dt = k_p σ_o V_r): k_p from {k_p.source}; σ_o {pressure.value:g} Pa; "
                    f"V_r {velocity.value:g} m/s", mark)


def removal_depth(previous_grit: float, rule: str = "practice") -> Constant:
    """The depth to polish off (µm) after a grind with grit ``previous_grit`` (µm), by Williamson's rule.

    Args:
        previous_grit: The last grinding stage's abrasive size (µm): 9 or 5 in the book's sequences.
        rule: ``"practice"`` (2× the grit) or ``"ssd_bound"`` (1.4×, the damage's bound).

    Raises:
        ManufacturingError: a grit not positive or an unknown rule.
    """
    if rule not in _RULES:
        raise ManufacturingError(f"rule is one of {', '.join(_RULES)}, not {rule!r}")
    if not previous_grit > 0:
        raise ManufacturingError(f"a grit size is positive, not {previous_grit!r}")
    times, words = _RULES[rule]
    return Constant("removal_depth", times * float(previous_grit), "µm",
                    f"{WILLIAMSON}, Free-Abrasive Grinding: {words}", "cited")


@dataclass(frozen=True)
class PolishingTime:
    """A part's polishing: the rate, the depth, and the hours.

    Attributes:
        rate: Preston's rate, a band in µm/h.
        depth: The depth to remove from each face (µm).
        per_face: The hours to polish one face of a block, a band.
        faces: The faces polished, each on its own block.
        parts_per_block: The parts on each block.
        per_part: The hours per part: faces × per_face / parts_per_block, a band (marked assumed).
    """

    rate: Constant
    depth: Constant
    per_face: Tuple[float, float]
    faces: Tuple[str, ...]
    parts_per_block: int
    per_part: Constant

    def as_dict(self) -> Dict[str, Any]:
        return {"rate": self.rate.as_dict(), "depth": self.depth.as_dict(), "per_face_h": list(self.per_face),
                "faces": list(self.faces), "parts_per_block": self.parts_per_block,
                "per_part": self.per_part.as_dict()}


def polishing_time(k_p: Constant, depth: Constant, faces: Sequence[str] = ("face",), parts_per_block: int = 1,
                   pressure: Constant = PRESSURE, velocity: Constant = VELOCITY) -> PolishingTime:
    """The hours to polish ``faces`` (each on its own block of ``parts_per_block`` parts), per part.

    Raises:
        ManufacturingError: no face, a block of fewer than one part, a depth not positive in µm, or what
            `removal_rate` refuses.
    """
    faces = tuple(faces)
    if not faces:
        raise ManufacturingError("polishing_time: no face to polish")
    if isinstance(parts_per_block, bool) or int(parts_per_block) != parts_per_block or parts_per_block < 1:
        raise ManufacturingError(f"parts_per_block is a whole number of at least 1, not {parts_per_block!r}")
    if depth.unit != "µm" or not depth.value > 0:
        raise ManufacturingError(f"a removal depth is positive in µm, not {depth.value} {depth.unit}")
    rate = removal_rate(k_p, pressure, velocity)
    slow, fast = rate.value
    per_face = (float(depth.value) / fast, float(depth.value) / slow)
    n = len(faces) / int(parts_per_block)
    per_part = Constant("polishing_hours_per_part", (per_face[0] * n, per_face[1] * n), "h",
                        f"{len(faces)} face(s) × depth / rate, over {int(parts_per_block)} part(s) per block (assumed: "
                        "a block polishes one face of all its parts at once)", "assumed")
    return PolishingTime(rate, depth, per_face, faces, int(parts_per_block), per_part)


__all__ = ["FIG_1_3_POLISHING", "PRESSURE", "PRESTON_COEFFICIENTS", "PSI", "PolishingTime", "VELOCITY",
           "polishing_time", "preston_coefficient", "removal_depth", "removal_rate"]
