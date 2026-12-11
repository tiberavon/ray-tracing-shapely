"""
Python-specific module: placement -- where a designed element is, relative to where it was built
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
PYTHON-SPECIFIC MODULE: placement
===============================================================================
A designed element computes what it declares from its construction: an RR
lens its mirror line from ``axis_x``, its edge bundles from E1, E2, R1 and R2,
its overlays from its seeds. Those numbers are in the frame it was built in.
Moved, turned or scaled after that, its geometry follows and those numbers
would not. So an element keeps its **placement**: the similarity transform
from the frame it was built in to where it is now,

    x' = s R(angle) x + (dx, dy),

composed by every ``move``, ``rotate`` and ``scale`` it is given
(`PlacedMixin` for a glass; an element of parts moves its parts and records the
same). What reads a construction's numbers maps them through it (`to_scene`,
`vector_to_scene`): the symmetry an element declares (`symmetry.declared`),
its edge bundles, its overlays.

`place(obj, step)` applies a transform to an element through its own
``rotate``, ``scale`` and ``move``, so the geometry and the record agree. The
scene file writes an element's placement beside its recipe and replays it
when it opens the file.

Units: scene units; angles in degrees.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

XY = Tuple[float, float]


@dataclass(frozen=True)
class Placement:
    """A similarity transform ``x' = s R(angle_deg) x + (dx, dy)``: turned counter-clockwise by
    ``angle_deg`` about the origin, scaled by ``scale`` about it, then moved by ``(dx, dy)``."""
    angle_deg: float = 0.0
    scale: float = 1.0
    dx: float = 0.0
    dy: float = 0.0

    @property
    def is_identity(self) -> bool:
        return self.angle_deg == 0.0 and self.scale == 1.0 and self.dx == 0.0 and self.dy == 0.0

    def _rs(self) -> Tuple[float, float]:
        a = math.radians(self.angle_deg)
        return self.scale * math.cos(a), self.scale * math.sin(a)

    def apply(self, p: XY) -> XY:
        c, s = self._rs()
        return (c * p[0] - s * p[1] + self.dx, s * p[0] + c * p[1] + self.dy)

    def apply_vector(self, v: XY) -> XY:
        """A direction turned (not scaled, not moved)."""
        a = math.radians(self.angle_deg)
        c, s = math.cos(a), math.sin(a)
        return (c * v[0] - s * v[1], s * v[0] + c * v[1])

    def then(self, other: "Placement") -> "Placement":
        """This transform, then `other`."""
        c, s = other._rs()
        return Placement(_angle(self.angle_deg + other.angle_deg), self.scale * other.scale,
                         c * self.dx - s * self.dy + other.dx, s * self.dx + c * self.dy + other.dy)

    def inverse(self) -> "Placement":
        """The transform that undoes this one."""
        back = Placement(_angle(-self.angle_deg), 1.0 / self.scale)
        x, y = back.apply((self.dx, self.dy))
        return Placement(back.angle_deg, back.scale, -x, -y)

    @staticmethod
    def moved(dx: float, dy: float) -> "Placement":
        return Placement(0.0, 1.0, float(dx), float(dy))

    @staticmethod
    def turned(angle_deg: float, center: XY = (0.0, 0.0)) -> "Placement":
        """Turned counter-clockwise by ``angle_deg`` about ``center``."""
        a = math.radians(angle_deg)
        c, s = math.cos(a), math.sin(a)
        return Placement(_angle(angle_deg), 1.0, center[0] - (c * center[0] - s * center[1]),
                         center[1] - (s * center[0] + c * center[1]))

    @staticmethod
    def scaled(factor: float, center: XY = (0.0, 0.0)) -> "Placement":
        return Placement(0.0, float(factor), center[0] * (1 - factor), center[1] * (1 - factor))

    def as_dict(self) -> Dict[str, float]:
        return {"angle_deg": self.angle_deg, "scale": self.scale, "dx": self.dx, "dy": self.dy}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Placement":
        if not isinstance(d, dict) or not set(d) <= {"angle_deg", "scale", "dx", "dy"}:
            raise ValueError(f"a placement is {{'angle_deg', 'scale', 'dx', 'dy'}}, got {d!r}")
        out = cls(float(d.get("angle_deg", 0.0)), float(d.get("scale", 1.0)), float(d.get("dx", 0.0)),
                  float(d.get("dy", 0.0)))
        if not all(math.isfinite(v) for v in (out.angle_deg, out.scale, out.dx, out.dy)) or out.scale <= 0:
            raise ValueError(f"a placement's numbers must be finite and its scale positive, got {d!r}")
        return out


IDENTITY = Placement()


def _angle(deg: float) -> float:
    """An angle in (−180, 180]."""
    a = math.fmod(deg, 360.0)
    if a > 180.0:
        a -= 360.0
    elif a <= -180.0:
        a += 360.0
    return a


class _Center(dict):
    """A centre of rotation both ways the scene objects read one: ``c['x']`` (a glass) and ``c.x``
    (a line object, a curve)."""

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x=float(x), y=float(y))

    @property
    def x(self) -> float:
        return self["x"]

    @property
    def y(self) -> float:
        return self["y"]


def _xy(center: Any) -> XY:
    if isinstance(center, dict):
        return (float(center["x"]), float(center["y"]))
    if hasattr(center, "x"):
        return (float(center.x), float(center.y))
    return (float(center[0]), float(center[1]))


def placement_of(obj: Any) -> Placement:
    """Where `obj` is relative to where it was built (the identity for an element never moved)."""
    p = getattr(obj, "_placement", None)
    return p if isinstance(p, Placement) else IDENTITY


def record(obj: Any, step: Placement) -> None:
    """Compose `step` into `obj`'s placement (its geometry was just transformed by it)."""
    obj._placement = placement_of(obj).then(step)


def to_scene(obj: Any, p: XY) -> XY:
    """A point of `obj`'s construction (in the frame it was built in), where it now is."""
    return placement_of(obj).apply((float(p[0]), float(p[1])))


def vector_to_scene(obj: Any, v: XY) -> XY:
    """A direction of `obj`'s construction, turned as `obj` was."""
    return placement_of(obj).apply_vector((float(v[0]), float(v[1])))


def parts(obj: Any) -> List[Any]:
    """The objects an element puts into a scene besides itself (`objects()`), which move with it."""
    listed = getattr(obj, "objects", None)
    return [o for o in listed() if o is not obj] if callable(listed) else []


class PlacedMixin:
    """For a designed glass: ``move``, ``rotate`` and ``scale`` move its parts with it (an XR's
    primary, an RXI's coating) and record the step in its placement."""

    def move(self, diff_x: float, diff_y: float) -> bool:
        out = super().move(diff_x, diff_y)                      # type: ignore[misc]
        for part in parts(self):
            part.move(diff_x, diff_y)
        record(self, Placement.moved(diff_x, diff_y))
        return out

    def rotate(self, angle: float, center: Any = None) -> bool:
        c = _xy(center if center is not None else self.get_default_center())   # type: ignore[attr-defined]
        out = super().rotate(angle, _Center(*c))                # type: ignore[misc]
        for part in parts(self):
            part.rotate(angle, _Center(*c))
        record(self, Placement.turned(math.degrees(angle), c))
        return out

    def scale(self, scale_factor: float, center: Any = None) -> bool:
        c = _xy(center if center is not None else self.get_default_center())   # type: ignore[attr-defined]
        out = super().scale(scale_factor, _Center(*c))          # type: ignore[misc]
        for part in parts(self):
            part.scale(scale_factor, _Center(*c))
        record(self, Placement.scaled(scale_factor, c))
        return out


def place(obj: Any, step: Placement) -> None:
    """Transform `obj` by `step` through its own ``rotate``, ``scale`` and ``move`` (each about the
    origin), so its geometry, its parts and its recorded placement agree.

    Raises:
        ValueError: `obj` cannot be turned or scaled (its ``rotate`` or ``scale`` declines).
    """
    if step.angle_deg != 0.0 and obj.rotate(math.radians(step.angle_deg), _Center(0.0, 0.0)) is False:
        raise ValueError(f"{getattr(obj, 'name', obj)!r} ({type(obj).__name__}) cannot be turned")
    if step.scale != 1.0 and obj.scale(step.scale, _Center(0.0, 0.0)) is False:
        raise ValueError(f"{getattr(obj, 'name', obj)!r} ({type(obj).__name__}) cannot be scaled")
    if step.dx != 0.0 or step.dy != 0.0:
        obj.move(step.dx, step.dy)


__all__ = ["IDENTITY", "Placement", "PlacedMixin", "parts", "place", "placement_of", "record", "to_scene",
           "vector_to_scene"]
