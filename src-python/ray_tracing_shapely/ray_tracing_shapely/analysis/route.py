"""
Python-specific module: route -- which way to deliver the light a nonimaging optic collects, and why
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
PYTHON-SPECIFIC MODULE: choosing a route (`C-LIGHT-08`)
===============================================================================
A nonimaging optic has collected the light; something must deliver it to a
target. `suggest_route(light, target)` says which way, and why:

**The étendue limit first.** The light's étendue U (mm²·sr, measured from a
`PlaneLight`, or given) and the narrowest beam the target allows (half-angle
β; for a spot of radius ρ seen from distances L, β = atan(ρ / L_max), the
farthest) fix the smallest last optic: diameter 2 √U / (π sin β). A last
optic of a given size holds at most min(1, U_optic / U) of the light, with
U_optic = (π a sin β)², a its radius. If no image is wanted and the
nonimaging optic is itself as large as that, try it **without a lens**
first: each uncoated lens costs some 8 % of the light.

**Zoom.** Several beams ask for a zoom. A spot over several distances does
not: light sent into the spot at the farthest distance, from an optic smaller
than the spot, is already inside it at every nearer one (each ray is between
its two ends). Only filling the spot nearer by (``fill=True``) would need one.

**The tree** (approaches by letter):

- the target must show the opening (``shows_opening``): image it (D = 0).
  If the opening is not evenly lit, a Köhler integrator goes first. Fixed:
  A book construction with the pupil matched to the light, then B the
  collection, then C generated starts (a field lens allowed). Zoom: D a
  first-order zoom, then E optimised over the positions, with the accepted
  light checked at each.
- otherwise only where the light goes matters. A prescribed pattern: F a
  nonimaging lens built for it. A simple fixed beam: F, or G a lens designed
  on the light at one position. A zoom: G, designed on the light.

Letters: A book construction, B published lenses, C generated starts, D
first-order zoom, E optimisation over configurations, F nonimaging last
optic, G design on the light. With a `PlaneLight`, the route also carries
the gate in lens words at the narrowest beam (`plane_light.Gate.lens_words`).

Units: mm, degrees, mm²·sr.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

__all__ = ["APPROACHES", "LOSS_PER_LENS", "Route", "RouteError", "RouteTarget", "smallest_last_optic_mm",
           "suggest_route"]

#: The approaches a route is made of.
APPROACHES: Dict[str, str] = {
    "A": "book construction, pupil matched to the light",
    "B": "published lenses (the collection), filtered on the light",
    "C": "generated starting points (a field lens allowed)",
    "D": "first-order zoom",
    "E": "optimisation over the zoom positions, accepted light checked at each",
    "F": "nonimaging last optic built for the light",
    "G": "lenses designed on the light",
}
#: About what one uncoated lens loses (four-percent faces, two of them).
LOSS_PER_LENS = 0.08


class RouteError(ValueError):
    """A target or a light that cannot be routed."""


@dataclass(frozen=True)
class RouteTarget:
    """What the delivered light must do.

    Either ``beams_deg`` (one or more beam half-angles; several is a zoom) or a spot of ``spot_radius_mm``
    seen from ``distances_mm``. ``shows_opening``: the target shows the handover plane's opening (a shape, a
    sharp edge). ``prescribed_pattern``: a given intensity pattern, not a plain beam. ``fill``: a spot must be
    filled at every distance, not only hold the light."""

    beams_deg: Tuple[float, ...] = ()
    spot_radius_mm: Optional[float] = None
    distances_mm: Tuple[float, ...] = ()
    shows_opening: bool = False
    prescribed_pattern: bool = False
    fill: bool = False

    def __post_init__(self) -> None:
        beams = tuple(float(b) for b in self.beams_deg)
        object.__setattr__(self, "beams_deg", beams)
        object.__setattr__(self, "distances_mm", tuple(float(d) for d in self.distances_mm))
        if bool(beams) == (self.spot_radius_mm is not None):
            raise RouteError("a target is beams_deg or a spot (spot_radius_mm and distances_mm), one of the two")
        if any(not 0.0 < b < 90.0 for b in beams):
            raise RouteError(f"beam half-angles must be in (0, 90) degrees, got {beams}")
        if self.spot_radius_mm is not None:
            if not (self.spot_radius_mm > 0 and self.distances_mm and all(d > 0 for d in self.distances_mm)):
                raise RouteError("a spot needs a positive radius and at least one positive distance")

    @property
    def narrowest_deg(self) -> float:
        """The narrowest beam: the smallest half-angle, or the spot seen from its farthest distance."""
        if self.beams_deg:
            return min(self.beams_deg)
        return math.degrees(math.atan(self.spot_radius_mm / max(self.distances_mm)))

    @property
    def zoom(self) -> bool:
        if self.beams_deg:
            return len(set(self.beams_deg)) > 1
        return self.fill and len(set(self.distances_mm)) > 1


@dataclass(frozen=True)
class Route:
    """What `suggest_route` decides (the module docstring)."""

    approaches: Tuple[str, ...]
    steps: Tuple[str, ...]
    reason: str
    etendue: float
    narrowest_deg: float
    smallest_last_optic_mm: float
    ceiling: Optional[float]
    try_without_lens: bool
    zoom: bool
    integrator_first: bool
    lens_words: Optional[Dict[str, Any]] = field(default=None)

    @property
    def names(self) -> Tuple[str, ...]:
        return tuple(APPROACHES[a] for a in self.approaches)


def smallest_last_optic_mm(etendue: float, beam_half_angle_deg: float, n: float = 1.0) -> float:
    """The diameter that holds ``etendue`` (mm²·sr) in a beam of the given half-angle: 2 √U / (π n sin β)."""
    s = n * math.sin(math.radians(beam_half_angle_deg))
    return 2.0 * math.sqrt(etendue) / (math.pi * s)


def suggest_route(light: Any, target: RouteTarget, *, last_optic_mm: Optional[float] = None,
                  nonimaging_mm: Optional[float] = None, opening_even: Optional[bool] = None) -> Route:
    """The route for ``light`` to ``target``.

    Args:
        light: A `plane_light.PlaneLight` (its étendue measured, its gate read) or an étendue in mm²·sr.
        target: The `RouteTarget`.
        last_optic_mm: The last optic's diameter, if fixed: the route then reports the share it can hold.
        nonimaging_mm: How large the nonimaging optic itself may be: if no image is wanted and this is at least
            the smallest last optic, the route tries it without a lens first.
        opening_even: Whether the opening is evenly lit (only matters when it is imaged); unknown is taken as
            even, and said so.

    Raises:
        RouteError: A light that is neither, or an étendue that is not positive.
    """
    words = None
    if isinstance(light, (int, float)):
        U = float(light)
    elif hasattr(light, "etendue") and hasattr(light, "to_gate"):
        U = float(light.etendue())
        if target.shows_opening or not target.prescribed_pattern:
            words = light.to_gate().lens_words(target.narrowest_deg)
    else:
        raise RouteError(f"light is a PlaneLight or an étendue in mm²·sr, got {type(light).__name__}")
    if not (math.isfinite(U) and U > 0):
        raise RouteError(f"the étendue must be positive, got {U!r}")
    beta = target.narrowest_deg
    dmin = smallest_last_optic_mm(U, beta)
    ceiling = None
    if last_optic_mm is not None:
        a = 0.5 * float(last_optic_mm)
        ceiling = min(1.0, (math.pi * a * math.sin(math.radians(beta))) ** 2 / U)
    zoom = target.zoom
    limit = (f"the light's étendue {U:.3g} mm²·sr needs a last optic of at least {dmin:.1f} mm for ±{beta:.2f}°"
             + (f"; {last_optic_mm:g} mm holds at most {ceiling:.0%}" if ceiling is not None else ""))
    no_zoom = ""
    if target.spot_radius_mm is not None and len(set(target.distances_mm)) > 1 and not zoom:
        no_zoom = (" Nothing needs to zoom: light sent into the spot at the farthest distance is inside it at "
                   "every nearer one; a zoom would only fill it nearer by.")
    integrator = False
    without = False
    steps = []
    if target.shows_opening:
        integrator = opening_even is False
        if integrator:
            steps.append("add a Köhler integrator first: the opening is not evenly lit, and an image shows that")
        approaches = ("D", "E") if zoom else ("A", "B", "C")
        reason = ("The target shows the opening, so it is imaged (D = 0); the lens's pupil must match the light's "
                  "cones (accepted étendue), not only be sharp.")
        if opening_even is None:
            reason += " The opening's evenness was not given and is taken as even."
    elif target.prescribed_pattern:
        approaches = ("F",)
        reason = "Only where the light goes matters, and the pattern is prescribed: a nonimaging lens built for it."
    elif zoom:
        approaches = ("G",)
        reason = ("Only where the light goes matters, and the beam changes: lenses designed on the light, C and D "
                  "both free (an image would spend a degree of freedom the beam does not need).")
    else:
        approaches = ("F", "G")
        without = nonimaging_mm is not None and nonimaging_mm >= dmin
        reason = "Only where the light goes matters, and one beam: a nonimaging last optic, or a lens designed on " \
                 "the light at one position."
        if without:
            steps.append(f"try the nonimaging optic alone, at least {dmin:.1f} mm across: it may need no lens, and "
                         f"each uncoated lens costs about {LOSS_PER_LENS:.0%}")
    steps += [f"{a}: {APPROACHES[a]}" for a in approaches]
    return Route(approaches, tuple(steps), reason + no_zoom + " " + limit[0].upper() + limit[1:] + ".", U, beta,
                 dmin, ceiling, without, zoom, integrator, words)
