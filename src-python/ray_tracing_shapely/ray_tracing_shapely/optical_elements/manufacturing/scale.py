"""
Python-specific module: the physical scale of a design -- from a length of its scene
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
The physical scale of a design (`manufacturability`, `C-MFG-14`)
===============================================================================
Geometric optics has no length scale, and moulding has one: cooling time goes
with the square of the wall. So every measure of this package takes a
`PhysicalScale`, mm per design unit, and there is no default: a forgotten
scale fails, rather than quoting a 2 mm part as if it were 2 m.

A designer knows a length of the scene, not a ratio: the LED's emitting width,
the target's size, how far apart they are. So the scale is derived from one:
- `characteristic_lengths(element)` names a designed element's lengths, in
  design units, read from the arguments it was built from: ``"source"`` (the
  emitter's extent), ``"target"`` (the receiver's or target's extent),
  ``"distance"`` (between their middles), and the design's own names
  (``"emitter"``, ``"receiver"``, ``"aperture"``). A source or target at
  infinity has no extent, and its key is absent, not invented.
- `scale_from_source`, `scale_from_target`, `scale_from_distance` and
  `scale_from_length` turn one physical length into a scale; `scale_from`
  takes several, which must agree.
- `scale_from_scene` reads the lengths from the scene's objects instead: a
  beam's width, a detector's length, the distance between them, and a
  `PhysicalScene`'s unit.

Physical lengths are pint quantities or strings ("3 mm"), checked with pint,
which is imported only here, when a scale is made: the rest of the package
imports without the radiometry extra.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .sourced import ManufacturingError

#: How far two lengths may disagree, relative, before `scale_from` refuses them.
AGREEMENT = 0.01

XY = Tuple[float, float]


# --- the design's lengths ---------------------------------------------------------------------

@dataclass(frozen=True)
class DesignLength:
    """A length of a design, in design units.

    Attributes:
        name: Its key (``"source"``, ``"target"``, ``"distance"``, ``"emitter"``, ...).
        value: The length, design units.
        what: What it is, in words (``"E1E2, the emitter"``).
        ends: The two points it is measured between, when it is a segment or a distance.
    """

    name: str
    value: float
    what: str
    ends: Optional[Tuple[XY, XY]] = None

    def as_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"name": self.name, "value": self.value, "what": self.what}
        if self.ends is not None:
            out["ends"] = [list(self.ends[0]), list(self.ends[1])]
        return out


def _xy(p: Any) -> XY:
    if isinstance(p, Mapping):
        return (float(p["x"]), float(p["y"]))
    return (float(p[0]), float(p[1]))


def _units(value: float) -> str:
    """``value`` design units, singular for one."""
    return f"{value:.6g} design unit" + ("" if value == 1 else "s")


def _mid(a: XY, b: XY) -> XY:
    return (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))


def _segment(name: str, a: Any, b: Any, what: str) -> DesignLength:
    a, b = _xy(a), _xy(b)
    return DesignLength(name, math.dist(a, b), what, (a, b))


# Which arguments are the source and the target, per designed element. Each entry: the source
# segment's argument names (or None: at infinity), the target's, and how the θ-designs read.
_TWO_FINITE = {"KohlerLens", "KohlerPlate", "KohlerIrradianceLens", "RRLens"}
_AT_INFINITY = {"RXIOpticDirect", "RXConcentrator", "XRConcentrator", "XXConcentrator", "KohlerXX"}
_APLANATIC = {"AplanaticOptic", "KohlerRX"}
_LENSES = {"SingletLens", "FresnelLens"}


def _args(element: Any) -> Dict[str, Any]:
    args = getattr(element, "_construction_args", None)
    if not isinstance(args, dict):
        raise ManufacturingError(f"{_label(element)} records no construction arguments: only a designed element, "
                                 "built from its requirement, names its lengths")
    return args


def _label(element: Any) -> str:
    name = getattr(element, "name", None)
    return f"{type(element).__name__} {name!r}" if name else type(element).__name__


def supported_elements() -> List[str]:
    """The designed elements `characteristic_lengths` knows, sorted."""
    return sorted(_TWO_FINITE | _AT_INFINITY | _APLANATIC | _LENSES | {"ShellMixer", "SMSIrradianceLens", "CPC", "CEC", "Trumpet",
                                                                          "TIRCollimator"})


def characteristic_lengths(element: Any) -> Dict[str, DesignLength]:
    """A designed element's lengths, in design units, by name.

    Keys, where the design has them:
    - ``"source"``: the emitter's extent. For a design whose finite end is its receiver and whose
      source is at infinity (an RXI, RX, XR, XX, aplanatic optic or CPC), the receiver is also
      given as ``"source"``: it is the source when the optic is used as a collimator, which is how
      an LED optic is used.
    - ``"target"``: the receiver's or target's extent, where it is finite and not the source.
    - ``"distance"``: from the source's middle to the target's middle, where both are finite.
    - ``"emitter"``, ``"receiver"``, ``"aperture"``: the design's own names for its segments.

    A source or target at infinity has no key: nothing is invented for it.

    Raises:
        ManufacturingError: An element this function does not know (the known ones are listed),
            or one that was not built from its requirement.
    """
    kind = type(element).__name__
    a = _args(element)
    out: Dict[str, DesignLength] = {}

    def put(*lengths: DesignLength) -> None:
        for length in lengths:
            out[length.name] = length

    if kind in _TWO_FINITE:
        e = _segment("emitter", a["e1"], a["e2"], "E1E2, the emitter")
        r = _segment("receiver", a["r1"], a["r2"], "R1R2, the receiver")
        put(e, r, DesignLength("source", e.value, e.what, e.ends), DesignLength("target", r.value, r.what, r.ends))
        put(DesignLength("distance", math.dist(_mid(*e.ends), _mid(*r.ends)),
                         "from the emitter's middle to the receiver's", (_mid(*e.ends), _mid(*r.ends))))
    elif kind == "SMSIrradianceLens":
        put(DesignLength("source", float(a["source_width"]), "the source's width"),
            DesignLength("target", float(a["receiver_width"]), "the target's width"),
            DesignLength("distance", float(a["receiver_distance"]), "from the source's middle to the target's"),
            DesignLength("aperture", float(a["diameter"]), "the lens's diameter"))
    elif kind == "ShellMixer":
        e = _segment("emitter", a["e1"], a["e2"], "E1E2, the emitter (the target is at infinity)")
        put(e, DesignLength("source", e.value, e.what, e.ends))
    elif kind in _AT_INFINITY:
        r = _segment("receiver", a["r1"], a["r2"],
                     f"R1R2, the receiver; its source is at infinity (θ = {a['theta_deg']}°), and it is the "
                     "source when the optic is used as a collimator")
        put(r, DesignLength("source", r.value, r.what, r.ends))
    elif kind in _APLANATIC:
        size = float(a["receiver_size"])
        what = (f"the receiver's size at R; its source is at infinity (θ = {a['theta_deg']}°), and it is the "
                "source when the optic is used as a collimator")
        put(DesignLength("receiver", size, what), DesignLength("source", size, what))
    elif kind == "CPC":
        w = float(a["receiver_width"])
        what = (f"the receiver's width; its source is at infinity (θ = {a['half_angle_deg']}°), and it is the "
                "source when the CPC is used as a collimator")
        put(DesignLength("receiver", w, what), DesignLength("source", w, what))
    elif kind == "CEC":
        put(DesignLength("source", float(a["source_width"]), "EF, the source's width"),
            DesignLength("target", float(a["receiver_width"]), "AB, the receiver's width"),
            DesignLength("receiver", float(a["receiver_width"]), "AB, the receiver's width"),
            DesignLength("distance", float(a["source_distance"]), "how far above the receiver the source is"))
    elif kind == "Trumpet":
        put(DesignLength("source", float(a["source_width"]), "AB, the virtual source's width (the hyperbolas' "
                                                             "foci), not a physical emitter"),
            DesignLength("receiver", float(a["receiver_width"]), "Q1Q2, the receiver's width"),
            DesignLength("target", float(a["receiver_width"]), "Q1Q2, the receiver's width"))
    elif kind in _LENSES:
        put(DesignLength("aperture", 2.0 * float(a["semi_diameter"]), "the lens's diameter (2 × semi_diameter)"))
    elif kind == "TIRCollimator":
        outer = a.get("outer_radius")
        if outer is not None:
            put(DesignLength("aperture", 2.0 * float(outer), "the collimator's diameter (2 × outer_radius)"))
        put(DesignLength("lens_distance", float(a["lens_distance"]), "from the point source to the central lens"))
    else:
        raise ManufacturingError(f"{_label(element)}: no characteristic lengths are known for {kind}; known: "
                                 f"{', '.join(supported_elements())}. Use scale_from_scene with the scene's "
                                 "source or detector, or PhysicalScale.from_lengths with a length you measured")
    return out


# --- physical lengths -------------------------------------------------------------------------

def physical_mm(length: Any, *, name: str = "length") -> float:
    """A physical length in mm, from a pint quantity or a string such as ``"3 mm"``.

    A bare number is refused: a length needs its unit (`KC4`).
    """
    if isinstance(length, bool) or isinstance(length, (int, float)):
        raise ManufacturingError(f"{name}: {length!r} has no unit; give a length such as '3 mm' or a pint "
                                 "quantity")
    try:
        from ..units import LENGTH, ensure_quantity, parse_quantity  # noqa: PLC0415 -- pint only when a scale is made
    except ImportError as exc:                                        # pragma: no cover - the radiometry extra
        raise ManufacturingError("a physical scale needs pint (the radiometry extra): "
                                 "pip install 'ray-tracing-shapely[radiometry]'") from exc
    try:
        q = parse_quantity(length, LENGTH) if isinstance(length, str) else ensure_quantity(length, LENGTH, name=name)
    except ValueError as exc:
        raise ManufacturingError(f"{name}: {exc}") from None
    mm = float(q.to("mm").magnitude)
    if not (math.isfinite(mm) and mm > 0):
        raise ManufacturingError(f"{name}: a length must be positive and finite, got {length!r}")
    return mm


# --- the scale --------------------------------------------------------------------------------

@dataclass(frozen=True)
class ScaleOrigin:
    """Where a scale came from: a length of the design and its physical value.

    Attributes:
        name: The length's name (``"source"``, ``"target"``, ``"distance"``, a scene object's
            name, ``"scene_unit"``).
        what: What it is, in words.
        physical_mm: Its physical value, mm.
        design: Its value in design units.
    """

    name: str
    what: str
    physical_mm: float
    design: float

    @property
    def mm_per_unit(self) -> float:
        return self.physical_mm / self.design

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "what": self.what, "physical_mm": self.physical_mm, "design": self.design,
                "mm_per_unit": self.mm_per_unit}


@dataclass(frozen=True)
class PhysicalScale:
    """mm per design unit, with the length it came from.

    Attributes:
        mm_per_unit: The scale.
        origin: The length it was taken from.
        confirmed_by: Other lengths given, each agreeing with ``origin`` within ``tolerance``.
        tolerance: The relative agreement they were held to.
        element: The element it was made for (its class and name), or "".
    """

    mm_per_unit: float
    origin: ScaleOrigin
    confirmed_by: Tuple[ScaleOrigin, ...] = ()
    tolerance: float = AGREEMENT
    element: str = ""
    notes: Tuple[str, ...] = field(default=())

    def __post_init__(self) -> None:
        if not (math.isfinite(self.mm_per_unit) and self.mm_per_unit > 0):
            raise ManufacturingError(f"a scale must be positive and finite, got {self.mm_per_unit!r} mm per unit")

    @classmethod
    def from_lengths(cls, name: str, physical: Any, design: float, what: str = "", *, element: str = "") -> \
            "PhysicalScale":
        """A scale from one length you know both ways: ``design`` units are ``physical``."""
        design = float(design)
        if not (math.isfinite(design) and design > 0):
            raise ManufacturingError(f"{name}: its design value must be positive and finite, got {design!r}")
        origin = ScaleOrigin(name, what or name, physical_mm(physical, name=name), design)
        return cls(origin.mm_per_unit, origin, element=element)

    @property
    def confirmed(self) -> bool:
        """Whether a second length agreed."""
        return bool(self.confirmed_by)

    def mm(self, design: float) -> float:
        """A design-unit length in mm."""
        return float(design) * self.mm_per_unit

    def mm2(self, design_area: float) -> float:
        return float(design_area) * self.mm_per_unit ** 2

    def mm3(self, design_volume: float) -> float:
        return float(design_volume) * self.mm_per_unit ** 3

    def describe(self) -> str:
        """One line: the scale, its origin, and what confirmed it. The first line of every report."""
        o = self.origin
        text = (f"scale: 1 design unit = {self.mm_per_unit:.6g} mm, from the {o.name} ({o.what}: "
                f"{_units(o.design)} = {o.physical_mm:.6g} mm)")
        if self.confirmed_by:
            parts = [f"the {c.name} ({abs(c.mm_per_unit / self.mm_per_unit - 1):.2%} apart)" for c in self.confirmed_by]
            text += f"; confirmed by {', '.join(parts)}"
        else:
            text += "; not confirmed by a second length"
        return text

    def as_dict(self) -> Dict[str, Any]:
        return {"mm_per_unit": self.mm_per_unit, "origin": self.origin.as_dict(),
                "confirmed_by": [c.as_dict() for c in self.confirmed_by], "tolerance": self.tolerance,
                "element": self.element, "notes": list(self.notes), "describe": self.describe()}


def require_scale(scale: Any, *, what: str = "this measure") -> PhysicalScale:
    """``scale``, checked to be a `PhysicalScale`: there is no default (`C-MFG-14`)."""
    if not isinstance(scale, PhysicalScale):
        raise ManufacturingError(
            f"{what} needs a PhysicalScale (mm per design unit), got {scale!r}: geometric optics has no length "
            "scale and moulding has one. Make it from a length of the scene: scale_from_source(element, '3 mm'), "
            "scale_from_target, scale_from_distance, scale_from_scene")
    return scale


def _combine(origins: List[ScaleOrigin], tolerance: float, element: str, notes: Tuple[str, ...] = ()) -> \
        PhysicalScale:
    if not origins:
        raise ManufacturingError("give at least one physical length")
    first = origins[0]
    for other in origins[1:]:
        gap = abs(other.mm_per_unit / first.mm_per_unit - 1.0)
        if gap > tolerance:
            raise ManufacturingError(
                f"{element or 'the design'}: the {first.name} ({_units(first.design)} = "
                f"{first.physical_mm:.6g} mm) gives {first.mm_per_unit:.6g} mm per unit, the {other.name} "
                f"({_units(other.design)} = {other.physical_mm:.6g} mm) gives {other.mm_per_unit:.6g}: "
                f"{gap:.1%} apart, more than {tolerance:.1%}. These lengths describe a different design; "
                "give one of them, or redesign for both")
    return PhysicalScale(first.mm_per_unit, first, tuple(origins[1:]), tolerance, element, notes)


def scale_from(element: Any, *, tolerance: float = AGREEMENT, **lengths: Any) -> PhysicalScale:
    """A scale from one or more of the element's lengths, by name: ``scale_from(lens, source="3 mm",
    target="1.2 m")``. Two or more must agree within ``tolerance`` (relative), or this raises naming
    both. The first given is the origin."""
    known = characteristic_lengths(element)
    origins = []
    for name, physical in lengths.items():
        if physical is None:
            continue
        if name not in known:
            raise ManufacturingError(_missing(element, name, known))
        d = known[name]
        origins.append(ScaleOrigin(name, d.what, physical_mm(physical, name=name), d.value))
    return _combine(origins, tolerance, _label(element))


def _missing(element: Any, name: str, known: Mapping[str, DesignLength]) -> str:
    why = {"source": "its source is at infinity or a point",
           "target": "its target is at infinity, or its only finite end is given as 'source' and 'receiver'",
           "distance": "its source or its target is at infinity"}.get(name, "it has no such length")
    return f"{_label(element)} has no {name!r} length ({why}); it has: {', '.join(known) or 'none'}"


def scale_from_length(element: Any, name: str, physical: Any) -> PhysicalScale:
    """A scale from the element's length ``name`` (a key of `characteristic_lengths`)."""
    return scale_from(element, **{name: physical})


def scale_from_source(element: Any, physical: Any) -> PhysicalScale:
    """A scale from the source's physical extent, e.g. an LED's emitting width ``"3 mm"``."""
    return scale_from_length(element, "source", physical)


def scale_from_target(element: Any, physical: Any) -> PhysicalScale:
    """A scale from the target's physical extent."""
    return scale_from_length(element, "target", physical)


def scale_from_distance(element: Any, physical: Any) -> PhysicalScale:
    """A scale from the physical distance between the source's and the target's middles."""
    return scale_from_length(element, "distance", physical)


# --- from the scene's objects ---------------------------------------------------------------

def _ends(obj: Any) -> Optional[Tuple[XY, XY]]:
    p1, p2 = getattr(obj, "p1", None), getattr(obj, "p2", None)
    if p1 is None or p2 is None:
        return None
    try:
        return _xy(p1), _xy(p2)
    except (KeyError, TypeError, IndexError, ValueError):
        return None


def _find(scene: Any, spec: Any, kinds: Tuple[str, ...], role: str) -> Any:
    objs = list(getattr(scene, "objs", []))
    if spec is not None and not isinstance(spec, str):
        return spec
    if isinstance(spec, str):
        hits = [o for o in objs if getattr(o, "name", None) == spec]
        if len(hits) != 1:
            raise ManufacturingError(f"the scene has {len(hits)} objects named {spec!r}, not one")
        return hits[0]
    hits = [o for o in objs if getattr(o, "type", None) in kinds and _ends(o) is not None]
    if len(hits) != 1:
        raise ManufacturingError(f"the scene has {len(hits)} {role} objects with two ends ({', '.join(kinds)}), "
                                 f"not one: name the one meant")
    return hits[0]


def scale_from_scene(scene: Any, element: Any = None, *, source: Any = None, target: Any = None,
                     distance: Any = None, source_obj: Any = None, target_obj: Any = None,
                     tolerance: float = AGREEMENT) -> PhysicalScale:
    """A scale from the scene's objects: the light source's extent (a beam's width), the target's (a
    detector's length) and the distance between their middles, each given its physical value.

    A `PhysicalScene` adds its own unit as one more length, so a design placed in a scene in mm is
    checked against the lengths given, or scaled by its unit when none is.

    Args:
        scene: The scene.
        element: The designed element measured, if any: its own source and target lengths are
            compared with the scene's, and a difference is noted (the scene may light it with a
            source other than its design's).
        source, target, distance: The physical lengths of the source object, the target object, and
            the distance between them.
        source_obj, target_obj: The objects, or their names; by default the scene's one beam and its
            one detector.
        tolerance: How far the lengths may disagree, relative.
    """
    origins: List[ScaleOrigin] = []
    notes: List[str] = []
    src = _find(scene, source_obj, ("Beam", "FlatLamp"), "light source") if (source is not None or distance is not None) \
        else None
    tgt = _find(scene, target_obj, ("Detector",), "target") if (target is not None or distance is not None) \
        else None
    for obj, physical, role in ((src, source, "source"), (tgt, target, "target")):
        if physical is None:
            continue
        ends = _ends(obj)
        if ends is None:
            raise ManufacturingError(f"{role} object {getattr(obj, 'name', obj)!r} has no extent (no p1 and p2)")
        label = getattr(obj, "name", None) or getattr(obj, "type", role)
        origins.append(ScaleOrigin(role, f"the scene's {role}, {label}", physical_mm(physical, name=role),
                                   math.dist(*ends)))
    if distance is not None:
        d = math.dist(_mid(*_ends(src)), _mid(*_ends(tgt)))
        origins.append(ScaleOrigin("distance", "between the scene's source and target", physical_mm(distance,
                                                                                                   name="distance"), d))
    unit_m = getattr(scene, "scene_unit_in_m", None)
    if unit_m is not None:
        origins.append(ScaleOrigin("scene_unit", f"the PhysicalScene's unit, {scene.scene_unit}", unit_m * 1000.0,
                                   1.0))
    if element is not None:
        known = characteristic_lengths(element)
        for o in origins:
            if o.name in known and abs(known[o.name].value - o.design) > 1e-9 * max(1.0, o.design):
                notes.append(f"the scene's {o.name} is {o.design:.6g} design units, the design's "
                             f"{known[o.name].value:.6g}: the scene lights the element with another {o.name}")
    if not origins:
        raise ManufacturingError("scale_from_scene needs a physical length (source, target or distance), or a "
                                 "PhysicalScene, whose unit is one")
    return _combine(origins, tolerance, _label(element) if element is not None else "the scene", tuple(notes))


__all__ = ["AGREEMENT", "DesignLength", "PhysicalScale", "ScaleOrigin", "characteristic_lengths", "physical_mm",
           "require_scale", "scale_from", "scale_from_distance", "scale_from_length", "scale_from_scene",
           "scale_from_source", "scale_from_target", "supported_elements"]
