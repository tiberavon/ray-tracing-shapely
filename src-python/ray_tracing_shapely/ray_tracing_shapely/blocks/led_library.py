"""
Python-specific module: led_library -- the LED library a user keeps, as blocks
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
The LED library as blocks
===============================================================================
The library (`optical_elements.sources.led_library`) is the folder a user
chose, where an agent has brought makers' packages in (the flow
`led_package`). Two blocks use it:

- `find_led`: the LEDs that match, each in a few fields (key, maker, part,
  trust, ray counts, flux and unit, apparent diameter, half-flux angle,
  offset, the checks that disagree).
- `open_led`: one LED's processed rays, as a rayfile for every block that
  takes one, and its description.
===============================================================================
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .registry import block
from .types import INTEGER, JSON, NUMBER, RAYFILE, TEXT, BlockTypeError, Choice, Optional_


def _library(library: str, where: str) -> Any:
    from ..optical_elements.sources.led_library import LedLibrary, LedLibraryError  # noqa: PLC0415
    try:
        return LedLibrary.open(library, create=False)
    except (LedLibraryError, OSError) as exc:
        raise BlockTypeError(f"{where}: {exc}") from None


@block(inputs={"library": (TEXT, "the LED library's top folder"),
               "text": (Optional_(TEXT), "words in the maker's name or the part"),
               "trust": (Optional_(Choice(["read", "confirmed"])), "read: brought in and checked; confirmed: a person "
                                                                  "compared it with the datasheet"),
               "unit": (Optional_(Choice(["W", "lm"])), "the unit the rays' flux is given in"),
               "max_diameter": (Optional_(NUMBER), "the largest apparent source, mm across"),
               "max_half_flux_angle": (Optional_(NUMBER), "the widest light: half the flux within this angle, degrees")},
       outputs={"leds": (JSON, "the LEDs that match, each: key, maker, part, trust, ray counts, flux and unit, apparent "
                               "diameter (mm), half-flux angle (deg), offset from the axis (mm), the checks that "
                               "disagree")})
def find_led(library: str, text: Optional[str] = None, trust: Optional[str] = None, unit: Optional[str] = None,
             max_diameter: Optional[float] = None, max_half_flux_angle: Optional[float] = None) -> List[Dict[str, Any]]:
    """The LEDs in a library that match every criterion given.

    Raises:
        BlockTypeError: A folder that holds no LED library.
    """
    lib = _library(library, "find_led")
    found = lib.find(text=text, trust=trust, unit=unit,
                     diameter_mm=None if max_diameter is None else [None, float(max_diameter)],
                     half_flux_deg=None if max_half_flux_angle is None else [None, float(max_half_flux_angle)])
    return [lib.summary(e) for e in found]


@block(inputs={"library": (TEXT, "the LED library's top folder"),
               "key": (TEXT, "the LED's key, 8 characters (find_led lists them)"),
               "rays": (Optional_(INTEGER), "which of its ray files, by its ray count; the smallest if not given")},
       outputs={"rayfile": RAYFILE,
                "description": (JSON, "what its light is: apparent source (height, diameter, offset), half-flux angle, "
                                      "flux and unit, and the maker's stated focus against it")})
def open_led(library: str, key: str, rays: Optional[int] = None) -> Dict[str, Any]:
    """One LED of the library: its processed rays, and what its light is.

    Raises:
        BlockTypeError: No such library, LED or ray count (the counts it has are named).
    """
    from ..optical_elements.sources.led_library import LedLibraryError  # noqa: PLC0415
    from ..optical_elements.sources.source_description import describe  # noqa: PLC0415
    lib = _library(library, "open_led")
    try:
        rayfile = lib.rays(key, rays)
        focus = (lib.entry(key).get("stated") or {}).get("virtual_focus_mm")
    except LedLibraryError as exc:
        raise BlockTypeError(f"open_led: {exc}") from None
    return {"rayfile": rayfile, "description": describe(rayfile, stated_focus_mm=focus).to_dict()}
