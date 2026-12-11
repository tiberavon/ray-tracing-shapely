"""
Python-specific module: places -- where an element takes its light, and where it sends it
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
The places of an element
===============================================================================
To light a concentrator, and to read what it delivers, one must know where
its opening and its receiver are; of a lens, where its focus is. An element
that says so has a method ``places()``: its places by name, the one it is
set down by first, in the frame it was built in. `places_of` gives them where
the element is now (`placement`).

A place is a point, the direction the light goes through it, and the width
there, where it has one (a focus has none).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

XY = Tuple[float, float]


@dataclass(frozen=True)
class Place:
    """A place of an element: its middle, the unit direction the light goes through it, its width
    (None: it has none). Scene units."""
    point: XY
    direction: XY
    width: Optional[float] = None

    def as_dict(self) -> Dict[str, Any]:
        return {"point": list(self.point), "direction": list(self.direction), "width": self.width}


def places_of(obj: Any) -> Dict[str, Place]:
    """The places of `obj` by name, where it is now; empty for an element that declares none."""
    from .placement import placement_of  # noqa: PLC0415
    declared = getattr(obj, "places", None)
    if not callable(declared):
        return {}
    p = placement_of(obj)
    if p.is_identity:
        return dict(declared())
    return {name: Place(p.apply(q.point), p.apply_vector(q.direction),
                        None if q.width is None else q.width * p.scale) for name, q in declared().items()}


def opening_and_receiver(aperture: Tuple[XY, XY], receiver: XY, receiver_width: float) -> Dict[str, Place]:
    """The places of a concentrator built upright: its opening above, its receiver below, the light going down."""
    (ax, ay), (bx, by) = aperture
    return {"opening": Place(((ax + bx) / 2, (ay + by) / 2), (0.0, -1.0), math.hypot(bx - ax, by - ay)),
            "receiver": Place(receiver, (0.0, -1.0), receiver_width)}


__all__ = ["Place", "opening_and_receiver", "places_of"]
