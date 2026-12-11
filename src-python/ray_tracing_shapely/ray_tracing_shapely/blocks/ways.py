"""
Python-specific module: another way to give an element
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
Another way to give an element: what a person would say, in place of its points
===============================================================================
Some constructors take what nobody thinks of. Their blocks take it still,
or what one would say instead:

- **`SphericalLens`**, six points of its outline: or its two ends, two radii
  and a thickness.
- **`CECSecondary`, `TERC`, `TrumpetSecondary`**, the half-angle of the sky:
  or ``receiver_width``, the cell one has, which sets it.
- **`PeriodicKohlerLens`**, the ends of a source and of a receiver: or
  ``half_angle_deg``, for both at infinity.

One way is given, whole; `points_of` works the points out from the other.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from .types import POSITION, BlockTypeError, Optional_, Quantity, ValueType

_MM, _DEG = Optional_(Quantity("mm")), Optional_(Quantity("deg"))

#: Block -> (the constructor's own inputs, the ones in their place that must be given, and all of those as (name, type, text)).
WAYS: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[Tuple[str, ValueType, str], ...]]] = {
    "SphericalLens": (tuple(f"path_{i}" for i in range(6)), ("p1", "p2", "thickness"), (
        ("p1", Optional_(POSITION), "one end of the lens, at its rim; [x, y] in mm. With p2 and thickness, in place of the six points"),
        ("p2", Optional_(POSITION), "the other end; [x, y] in mm. The lens's front is on the left, looking from p1 to p2"),
        ("thickness", _MM, "how thick it is in the middle"),
        ("radius_front", _MM, "the front's radius: positive when it bulges towards the light, which comes from the front, negative when "
                              "it is hollow; null: flat"),
        ("radius_back", _MM, "the back's radius, the same signs as SingletLens: negative when it bulges, positive when it is hollow; "
                             "null: flat"))),
    "PeriodicKohlerLens": (("e1", "e2", "r1", "r2"), ("half_angle_deg",), (
        ("half_angle_deg", _DEG, "for light from far away, in place of e1, e2, r1 and r2: it comes within this angle of straight down, "
                                 "and leaves within it"),)),
    **{dish: (("half_angle_deg",), ("receiver_width",), (
        ("receiver_width", _MM, "how wide the receiver is (a tube: the way round it), in place of half_angle_deg: the wider, the wider the "
                                "angle"),)) for dish in ("CECSecondary", "TERC", "TrumpetSecondary")},
}

#: How many pitches away the source and the receiver of a half-angle are put: at infinity, to about 1 part in this.
_FAR = 2e4


def _lens(live: Dict[str, Any]) -> Dict[str, Any]:
    (x1, y1), (x2, y2) = live["p1"], live["p2"]
    thick, front, back = live["thickness"], live["radius_front"], live["radius_back"]
    height = math.hypot(x2 - x1, y2 - y1)
    if height == 0.0:
        raise BlockTypeError("SphericalLens: its two ends are one point")
    if not thick > 0.0:
        raise BlockTypeError(f"SphericalLens: thickness must be above 0, got {thick:g} mm")

    def sag(name: str, r: Any) -> float:
        if r is None:
            return 0.0
        if abs(r) < height / 2:
            raise BlockTypeError(f"SphericalLens: {name} {r:g} mm is less than half the lens's height, {height / 2:g} mm: no such face "
                                 "reaches its ends")
        return math.copysign(abs(r) - math.sqrt(r * r - height * height / 4), r)

    a, b = -thick / 2 + sag("radius_front", front), thick / 2 + sag("radius_back", back)   # the rim's, from the middle, along the light
    if b <= a:
        raise BlockTypeError(f"SphericalLens: its faces cross before its ends: it must be thicker than {thick + a - b:.4g} mm")
    ux, uy = (y2 - y1) / height, -(x2 - x1) / height                                  # the way the light goes
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    spots = ((x1, y1, a), (x1, y1, b), (cx, cy, thick / 2), (x2, y2, b), (x2, y2, a), (cx, cy, -thick / 2))
    return {f"path_{i}": (x + s * ux, y + s * uy) for i, (x, y, s) in enumerate(spots)}


def _far(live: Dict[str, Any]) -> Dict[str, Any]:
    angle = live["half_angle_deg"]
    if not 0.0 < angle < 90.0:
        raise BlockTypeError(f"PeriodicKohlerLens: half_angle_deg is between 0 and 90 degrees, got {angle:g}")
    far = _FAR * abs(live["pitch"])
    wide = far * math.tan(math.radians(angle))
    x, y = live["p0"]
    return {"e1": (x - wide, y + far), "e2": (x + wide, y + far), "r1": (x - wide, y - far), "r2": (x + wide, y - far)}


def _dish(kind: str, live: Dict[str, Any]) -> Dict[str, Any]:
    """The half-angle whose étendue the receiver takes (eqs. 6.79-6.80, 6.95): the dish's width seen flat, or slanted at its rim."""
    wide, rim, receiver = live["aperture_width"], live["rim_angle_deg"], live["receiver_width"]
    if wide > 0.0 and 0.0 < rim < 90.0:               # else the constructor refuses them
        s = receiver / wide * (1.0 if kind == "TERC" else math.cos(math.radians(rim)))
        if not 0.0 < s < math.sqrt(0.5):
            raise BlockTypeError(f"{kind}: a receiver {receiver:g} mm wide cannot be made for a dish of {wide:g} mm")
        return {"half_angle_deg": math.degrees(math.asin(s))}
    return {"half_angle_deg": 1.0}


def points_of(kind: str, live: Dict[str, Any]) -> Dict[str, Any]:
    """A block's live inputs with its constructor's own all given.

    Raises:
        BlockTypeError: Neither way given whole, or both begun, or values that make no such element.
    """
    own, must, ports = WAYS[kind]
    live = dict(live)
    other = {name: live.pop(name, None) for name, _, _ in ports}
    has_own = [k for k in own if live.get(k) is not None]
    has_other = [k for k, v in other.items() if v is not None]
    if has_own and has_other:
        raise BlockTypeError(f"{kind}: give it {', '.join(has_other)} or {', '.join(has_own)}, not both")
    if len(has_own) == len(own):
        return live
    if has_own:
        raise BlockTypeError(f"{kind}: {', '.join(k for k in own if k not in has_own)} must be given too")
    missing = [k for k in must if other[k] is None]
    if missing:
        raise BlockTypeError(f"{kind}: {' and '.join(missing)} must be given, or {', '.join(own)} instead")
    both = {**live, **other}
    made = _lens(other) if kind == "SphericalLens" else _far(both) if kind == "PeriodicKohlerLens" else _dish(kind, both)
    return {**live, **made}


def either_of(kind: str) -> List[List[str]]:
    """The two ways, for the block's ``either``: what a person would say first."""
    own, must, _ = WAYS[kind]
    return [list(own), list(must)] if own == ("half_angle_deg",) else [list(must), list(own)]


__all__ = ["WAYS", "either_of", "points_of"]
