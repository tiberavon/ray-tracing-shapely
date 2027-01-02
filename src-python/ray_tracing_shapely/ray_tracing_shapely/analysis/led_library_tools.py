"""
Python-specific module: led_library_tools -- the agent tools over an LED library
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
LED LIBRARY TOOLS
===============================================================================
Four tools over an LED library (`optical_elements.sources.led_library`):

    led_guide()                          how to bring a package in (the flow led_package), notes by maker
    led_find(library, ...)               the LEDs that match, each in a few fields
    led_entry(library, key)              one LED's whole entry
    led_confirm(library, key, who, note) a person compared it with the datasheet: trust confirmed

They are added to the core's tool lists by `register()`, called explicitly,
never at import (as the flow tools are). Every tool answers `{"status":
"ok", "data": ...}` or `{"status": "error", "message": ...}` and never
raises.
===============================================================================
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..optical_elements.sources.led_library import GUIDE, TRUST, LedLibrary, LedLibraryError


def _ok(data: Any) -> Dict[str, Any]:
    return {"status": "ok", "data": data}


def _error(message: str) -> Dict[str, str]:
    return {"status": "error", "message": message}


def led_guide() -> Dict[str, Any]:
    """How to bring a maker's LED package into the library, with notes by maker."""
    return _ok({"guide": GUIDE, "flow": "led_package"})


def led_find(library: str, text: Optional[str] = None, trust: Optional[str] = None, unit: Optional[str] = None,
             diameter_mm: Optional[List[Optional[float]]] = None,
             half_flux_deg: Optional[List[Optional[float]]] = None) -> Dict[str, Any]:
    """The LEDs in a library that match, each in a few fields."""
    try:
        lib = LedLibrary.open(library, create=False)
        return _ok([lib.summary(e) for e in lib.find(text=text, trust=trust, unit=unit, diameter_mm=diameter_mm,
                                                     half_flux_deg=half_flux_deg)])
    except (LedLibraryError, OSError, ValueError, TypeError) as e:
        return _error(str(e))


def led_entry(library: str, key: str) -> Dict[str, Any]:
    """One LED's whole entry: its files, the maker's stated facts, its description, checks, terms, trust."""
    try:
        return _ok(LedLibrary.open(library, create=False).entry(key))
    except (LedLibraryError, OSError, ValueError) as e:
        return _error(str(e))


def led_confirm(library: str, key: str, who: str, note: str = "") -> Dict[str, Any]:
    """Record that a person compared the LED with its datasheet: trust becomes confirmed."""
    try:
        return _ok(LedLibrary.open(library, create=False).confirm(key, who, note)["trust"])
    except (LedLibraryError, OSError, ValueError) as e:
        return _error(str(e))


_LIB = {"type": "string", "description": "the library's top folder"}
_RANGE = {"type": "array", "items": {"type": ["number", "null"]}, "minItems": 2, "maxItems": 2}
TOOLS = [
    (led_guide, "How to bring a maker's LED package into the LED library through the flow led_package: the "
                "steps, what each answer is read from, and notes on each maker's packages. Read it first.",
     {"type": "object", "properties": {}}),
    (led_find, "The LEDs in an LED library that match: text in the maker or part, the trust (read or confirmed), the "
               "flux unit (W or lm), ranges [low, high] of the apparent diameter (mm) and the half-flux angle (deg).",
     {"type": "object", "properties": {"library": _LIB, "text": {"type": "string"},
                                       "trust": {"type": "string", "enum": list(TRUST)},
                                       "unit": {"type": "string", "enum": ["W", "lm"]},
                                       "diameter_mm": _RANGE, "half_flux_deg": _RANGE}, "required": ["library"]}),
    (led_entry, "One LED of an LED library, by key: its files, the maker's stated facts with where each was read, "
                "its description, the checks to confirm, its terms and its trust.",
     {"type": "object", "properties": {"library": _LIB, "key": {"type": "string"}}, "required": ["library", "key"]}),
    (led_confirm, "Record that a person compared an LED with its datasheet (size, angle, flux): its trust becomes "
                  "confirmed, with who, the date and a note. Only when the person says they did.",
     {"type": "object", "properties": {"library": _LIB, "key": {"type": "string"}, "who": {"type": "string"},
                                       "note": {"type": "string"}}, "required": ["library", "key", "who"]}),
]


def register() -> bool:
    """Add the LED library's tools to the core's tool lists, once. Call before the MCP server starts.

    Returns:
        True if they were added now, False if they already were.
    """
    from .tool_registry import get_agentic_tools, register_tool  # noqa: PLC0415

    present = {t["name"] for t in get_agentic_tools()}
    if all(fn.__name__ in present for fn, _, _ in TOOLS):
        return False
    for fn, description, schema in TOOLS:
        if fn.__name__ not in present:
            register_tool(fn, description, schema, module="ray_tracing_shapely.analysis.led_library_tools")
    return True


__all__ = ["TOOLS", "led_confirm", "led_entry", "led_find", "led_guide", "register"]
