"""
Python-specific module: generators -- how a 2D section becomes a 3D solid, and what that makes exact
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
PYTHON-SPECIFIC MODULE: generators
===============================================================================
A mirror-symmetric 2D section can become a solid in two ways, and the two are
not alike in 3D. What decides is the continuous symmetry of the feature that
made the solid, as in a CAD program: a pad or a revolution (Chaves §17.1–17.3).

| Generator | Continuous symmetry | What each ray conserves | Mirror planes |
|---|---|---|---|
| `Extrude(length, ...)` | translation along x₃ | p₃ = n cos γ₃ (eq. 17.19–17.21) | one per 2D mirror line (the line and x₃), and the mid-plane between the end faces |
| `Revolve(point, direction)` | rotation about the axis | the skew invariant h (eq. 17.28) | every plane through the axis |
| `Free()` | none (its volume and wall, measured in 3D, may be given) | nothing | none |

**Declared, not guessed.** The section does not decide the solid: an RR lens,
a singlet or a CPC can each be revolved or extruded. So an element *offers*
the generators its design allows (`offers`: a revolve about its optical axis
or its declared mirror line, an extrusion of a length to be given, free), and
the user declares one (`declare`). It is kept on the element and saved with
the scene (the scene file's ``generator``); the profile export reads it
(`C-PROFILE-01`'s ``symmetry`` fields, `Generator.to_profile`) when it is not
given one.

**The groups.** `symmetry_group` is what one optic's solid is invariant
under; `scene_group` what the optics share (their intersection) and, with
the light, whether the sources and receivers share it too.

**What the 2D trace is exact for** (`reduction_report`, `C-SYM-07`), claimed
only for the rays the generator makes it exact for:

- an extrusion of mirrors only: every ray (each medium is air, so the
  apparent index √(n² − p₃²) scales away and a projected path is the 2D one);
- an extrusion with a glass: rays in the section plane, p₃ = 0. A skew ray
  refracts by √(n² − p₃²)/√(1 − p₃²), not n (eq. 17.17, 17.22): 1.50, 1.63 and
  1.86 for n = 1.5 at p₃ = 0, 0.5 and 0.7;
- a revolve: meridional rays, h = 0. A skew ray sees n*(ρ) = √(n² − h²/ρ²) in
  the section (eq. 17.37, 17.53); with the light only on the axis (a point
  source on it) every ray is meridional;
- free, or no generator declared: nothing.

Units: lengths in scene units, angles in degrees.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

XY = Tuple[float, float]

#: What an extrusion's end faces do: let a ray out, mirror it (p₃ → −p₃), or absorb it.
ENDS = ("open", "mirror", "absorb")
_AXES = ("x", "y", "z")


class GeneratorError(ValueError):
    """A generator that cannot be made from its arguments, or declared on an element, with why."""


@dataclass(frozen=True)
class Extrude:
    """The section swept along the third axis by ``length``.

    Attributes:
        length: How far, scene units.
        plane_axes: The two world axes the 2D (x, y) plane is: x and z by default, the 3D
            bridge's mapping ((a, b) -> (a, 0, b), `C-BRIDGE-10`).
        extrude_axis: The third world axis, y by default.
        ends: What the end faces do (`ENDS`). The profile export writes the first three fields
            only, as `C-PROFILE-01` has them.
    """

    length: float
    plane_axes: Tuple[str, str] = ("x", "z")
    extrude_axis: str = "y"
    ends: str = "open"
    kind = "extrude"

    def __post_init__(self) -> None:
        try:
            length = float(self.length)
        except (TypeError, ValueError):
            raise GeneratorError(f"extrude: length must be a number, got {self.length!r}") from None
        if not (math.isfinite(length) and length > 0):
            raise GeneratorError(f"extrude: length must be positive and finite, got {self.length!r}")
        object.__setattr__(self, "length", length)
        axes = tuple(self.plane_axes)
        if len(axes) != 2 or len(set(axes)) != 2 or not set(axes) <= set(_AXES):
            raise GeneratorError(f"extrude: plane_axes are two different of x, y, z, got {self.plane_axes!r}")
        object.__setattr__(self, "plane_axes", axes)
        if self.extrude_axis not in _AXES or self.extrude_axis in axes:
            raise GeneratorError(f"extrude: extrude_axis is the axis plane_axes leave out, got {self.extrude_axis!r}")
        if self.ends not in ENDS:
            raise GeneratorError(f"extrude: ends is one of {', '.join(ENDS)}, got {self.ends!r}")

    def to_profile(self) -> Dict[str, Any]:
        return {"kind": "extrude", "plane_axes": list(self.plane_axes), "extrude_axis": self.extrude_axis,
                "length": self.length}

    def as_dict(self) -> Dict[str, Any]:
        return {**self.to_profile(), "ends": self.ends}


@dataclass(frozen=True)
class Revolve:
    """The section revolved about a line of its plane.

    Attributes:
        point: A point of the axis.
        direction: Its direction (normalised).
        azimuth_deg: The range revolved, ``(start, end)`` with 0 (the section itself) inside it;
            None for a full turn. Only a sheet of mirrors may be partial (`C-PROFILE-01`).
    """

    point: XY
    direction: XY
    azimuth_deg: Optional[Tuple[float, float]] = None
    kind = "revolve"

    def __post_init__(self) -> None:
        try:
            p = (float(self.point[0]), float(self.point[1]))
            d = (float(self.direction[0]), float(self.direction[1]))
        except (TypeError, ValueError, IndexError):
            raise GeneratorError("revolve: point and direction are [x, y]") from None
        m = math.hypot(*d)
        if not (m > 0 and math.isfinite(m) and all(math.isfinite(v) for v in p)):
            raise GeneratorError("revolve: the axis needs a finite point and a non-zero direction")
        object.__setattr__(self, "point", p)
        object.__setattr__(self, "direction", (d[0] / m, d[1] / m))
        if self.azimuth_deg is not None:
            try:
                a, b = (float(v) for v in self.azimuth_deg)
            except (TypeError, ValueError):
                raise GeneratorError(f"revolve: azimuth_deg is [start, end], got {self.azimuth_deg!r}") from None
            if not (0 < b - a <= 360 and a <= 0 <= b):
                raise GeneratorError(f"revolve: azimuth_deg needs 0 < end - start <= 360 with 0 inside, "
                                     f"got {self.azimuth_deg!r}")
            object.__setattr__(self, "azimuth_deg", (a, b))

    @property
    def partial(self) -> bool:
        return self.azimuth_deg is not None and self.azimuth_deg[1] - self.azimuth_deg[0] < 360

    def to_profile(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"kind": "revolve", "axis": {"point": list(self.point),
                                                           "direction": list(self.direction)}}
        if self.partial:
            out["azimuth_deg"] = list(self.azimuth_deg)
        return out

    def as_dict(self) -> Dict[str, Any]:
        return self.to_profile()


@dataclass(frozen=True)
class Free:
    """No continuous symmetry: the solid is not made from the section by a sweep.

    A free-form solid's volume and cooling wall cannot come from its section; measured in 3D, they can be given
    here (`C-MFG-02`), and the estimate then uses them.

    Attributes:
        volume_mm3: The solid's volume, measured in 3D, mm³; None if not measured.
        wall_mm: Its cooling wall (the largest sphere inside it), measured in 3D, mm; None if not measured.
        measured: How they were measured.
    """

    volume_mm3: Optional[float] = None
    wall_mm: Optional[float] = None
    measured: str = ""
    kind = "free"

    def __post_init__(self) -> None:
        for name in ("volume_mm3", "wall_mm"):
            v = getattr(self, name)
            if v is not None and not (math.isfinite(float(v)) and float(v) > 0.0):
                raise GeneratorError(f"a measured {name} must be a positive number, got {v!r}")

    def to_profile(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"kind": "free"}
        if self.volume_mm3 is not None or self.wall_mm is not None:
            out.update({"volume_mm3": self.volume_mm3, "wall_mm": self.wall_mm, "measured": self.measured})
        return out

    def as_dict(self) -> Dict[str, Any]:
        return self.to_profile()


Generator = Union[Extrude, Revolve, Free]


def generator_from_dict(d: Any) -> Generator:
    """A generator from its dict (`Generator.as_dict`, or a profile's ``symmetry``)."""
    if not isinstance(d, dict):
        raise GeneratorError(f"a generator is a dict with 'kind', got {d!r}")
    kind = d.get("kind")
    if kind == "free":
        return Free(d.get("volume_mm3"), d.get("wall_mm"), d.get("measured", ""))
    if kind == "extrude":
        if "length" not in d:
            raise GeneratorError("extrude needs a length")
        return Extrude(d["length"], tuple(d.get("plane_axes", ("x", "z"))), d.get("extrude_axis", "y"),
                       d.get("ends", "open"))
    if kind == "revolve":
        axis = d.get("axis")
        if not isinstance(axis, dict) or "point" not in axis or "direction" not in axis:
            raise GeneratorError("revolve needs axis = {'point': [x, y], 'direction': [dx, dy]}")
        return Revolve(tuple(axis["point"]), tuple(axis["direction"]), d.get("azimuth_deg"))
    raise GeneratorError(f"no generator kind {kind!r}; kinds: extrude, revolve, free")


# --- an element's generator -------------------------------------------------------------------

def _owner(obj: Any) -> Any:
    while getattr(obj, "_built_inside", None) is not None:
        obj = obj._built_inside
    return obj


def generator_of(obj: Any) -> Optional[Generator]:
    """The generator declared on an element (a part answers for its element), or None."""
    g = getattr(_owner(obj), "generator", None)
    return g if isinstance(g, (Extrude, Revolve, Free)) else None


def offers(obj: Any) -> List[Dict[str, Any]]:
    """The generators an element's design allows, each with why: a revolve about its optical axis
    (``revolve_axis()``) or about its one declared mirror line, an extrusion (its length to be
    given), and free. A class may give its own (``generator_offers()``)."""
    obj = _owner(obj)
    own = getattr(obj, "generator_offers", None)
    if callable(own):
        return list(own())
    out: List[Dict[str, Any]] = []
    axis = getattr(obj, "revolve_axis", None)
    if callable(axis):
        try:
            a = axis()
            from .placement import to_scene, vector_to_scene  # noqa: PLC0415 -- built there, placed here
            out.append({"kind": "revolve", "axis": {"point": list(to_scene(obj, a["point"])),
                                                    "direction": list(vector_to_scene(obj, a["direction"]))},
                        "why": "about its optical axis"})
        except (TypeError, ValueError, KeyError):
            pass
    if not out:
        from .symmetry import declared  # noqa: PLC0415
        own_sym = declared(obj)
        if own_sym is not None and len(own_sym.lines) == 1:
            line = next(iter(own_sym.lines.values()))
            out.append({"kind": "revolve", "axis": {"point": list(line.point), "direction": list(line.direction)},
                        "why": f"about its declared mirror line {line.name!r}"})
    out.append({"kind": "extrude", "needs": ["length"], "plane_axes": ["x", "z"], "extrude_axis": "y",
                "why": "any section can be extruded; give its length"})
    out.append({"kind": "free", "why": "the solid is not a sweep of the section"})
    return out


def declare(obj: Any, generator: Optional[Union[Generator, Dict[str, Any]]]) -> Optional[Generator]:
    """Declare (or, with None, clear) an element's generator; it is saved with the scene."""
    target = _owner(obj)
    if generator is not None and not isinstance(generator, (Extrude, Revolve, Free)):
        generator = generator_from_dict(generator)
    if isinstance(generator, Revolve) and generator.partial and getattr(target, "path", None):
        raise GeneratorError(f"{target.name!r} is a glass: a solid is revolved by a full turn (only a sheet of "
                             f"mirrors may be partial, C-PROFILE-01)")
    target.generator = generator
    return generator


# --- the groups -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Group:
    """What a solid (or a scene's optics, or its light) is invariant under.

    Attributes:
        continuous: ``"translation"`` (along x₃), ``"rotation"`` (about ``axis``), or None.
        invariant: What each ray conserves inside: ``"p3"``, ``"h"``, or None.
        axis: The rotation axis, ``(point, direction)``, for a rotation.
        mirrors: The mirror planes, described.
        rotations: The discrete order about the axis: 0 for every angle (a full revolve), 1 for
            none.
        notes: What limits it (a partial revolve, an extrusion's ends, why a group is empty).
    """

    continuous: Optional[str]
    invariant: Optional[str]
    axis: Optional[Tuple[XY, XY]] = None
    mirrors: Tuple[str, ...] = ()
    rotations: int = 1
    notes: Tuple[str, ...] = ()

    def as_dict(self) -> Dict[str, Any]:
        return {"continuous": self.continuous, "invariant": self.invariant,
                "axis": None if self.axis is None else {"point": list(self.axis[0]), "direction": list(self.axis[1])},
                "mirrors": list(self.mirrors), "rotations": self.rotations, "notes": list(self.notes)}


NONE = Group(None, None)


def symmetry_group(obj: Any) -> Optional[Group]:
    """One optic's group, from its generator and its 2D mirror lines; None if it declares no generator."""
    from .symmetry import declared  # noqa: PLC0415
    g = generator_of(obj)
    if g is None:
        return None
    if isinstance(g, Free):
        return Group(None, None, notes=("free: no sweep, no continuous symmetry",))
    if isinstance(g, Revolve):
        notes = ("every plane through the axis is a mirror plane",)
        if g.partial:
            notes += (f"a partial revolve, {g.azimuth_deg[0]:g}° to {g.azimuth_deg[1]:g}°: h is conserved only "
                      f"while the ray stays inside the sector",)
        return Group("rotation", "h", axis=(g.point, g.direction), mirrors=("every meridian plane",),
                     rotations=0 if not g.partial else 1, notes=notes)
    own = declared(_owner(obj))
    lines = list(own.lines.values()) if own is not None else []
    mirrors = tuple(f"the plane through mirror line {ln.name!r} and {g.extrude_axis}" for ln in lines)
    mirrors += (f"the mid-plane between the end faces, normal to {g.extrude_axis}",)
    notes = {"open": "p₃ is conserved between the end faces; a ray reaching an open end leaves",
             "mirror": "a mirrored end turns p₃ into −p₃: |p₃| is conserved",
             "absorb": "p₃ is conserved between the end faces; a ray reaching an end is absorbed"}[g.ends]
    return Group("translation", "p3", mirrors=mirrors, notes=(notes,))


def _optics(scene: Any) -> List[Any]:
    """The scene's optics, one per element (its parts answer for it): glasses and mirrors."""
    out, seen = [], set()
    for obj in getattr(scene, "objs", []):
        if _is_light(obj):
            continue
        owner = _owner(obj)
        if id(owner) in seen or not (getattr(obj, "is_optical", True) or owner is not obj):
            continue                                   # an element's own entry, not optical: its parts answer
        seen.add(id(owner))
        out.append(owner)
    return out


def _is_light(obj: Any) -> bool:
    module, name = type(obj).__module__, type(obj).__name__
    return ".light_source." in module or ".optical_elements.sources." in module or "Detector" in name


def _same_axis(a: Tuple[XY, XY], b: Tuple[XY, XY], tol: float = 1e-9) -> bool:
    (pa, da), (pb, db) = a, b
    cross = abs(da[0] * db[1] - da[1] * db[0])
    off = abs(da[0] * (pb[1] - pa[1]) - da[1] * (pb[0] - pa[0]))
    return cross <= tol and off <= tol


def scene_group(scene: Any, include_light: bool = False, tol: float = 1e-9) -> Group:
    """The group the scene's optics share (their intersection); with ``include_light``, the sources
    and receivers too.

    - Every optic must declare a generator; one that does not leaves the group empty, named.
    - Extrusions share the translation along x₃, revolves sharing one axis the rotation; a mix,
      or two axes, share nothing.
    - The light, for a rotation: each source and receiver must be mirror-symmetric about the axis
      in the section (a point on the axis; a segment or a beam centred on it), the necessary
      condition for it to be invariant under the rotation. For a translation: a 2D source is taken
      as extruded with the optics, the stated assumption.
    """
    groups = []
    for obj in _optics(scene):
        g = symmetry_group(obj)
        if g is None:
            return Group(None, None, notes=(f"{obj.name!r} declares no generator",))
        groups.append((obj, g))
    if not groups:
        return Group(None, None, notes=("the scene has no optics",))
    kinds = {g.continuous for _, g in groups}
    if kinds != {"translation"} and kinds != {"rotation"}:
        return Group(None, None, notes=("the optics do not share a continuous symmetry: "
                                        + ", ".join(f"{o.name} {g.continuous or 'none'}" for o, g in groups),))
    first = groups[0][1]
    if first.continuous == "rotation":
        for o, g in groups[1:]:
            if not _same_axis(first.axis, g.axis, tol):
                return Group(None, None, notes=(f"{groups[0][0].name!r} and {o.name!r} revolve about different axes",))
        partial = [n for _, g in groups for n in g.notes if n.startswith("a partial")]
        out = Group("rotation", "h", axis=first.axis, mirrors=("every meridian plane",),
                    rotations=1 if partial else 0, notes=tuple(partial))
    else:
        out = Group("translation", "p3", mirrors=(), notes=tuple(sorted({n for _, g in groups for n in g.notes})))
    if not include_light:
        return out
    light = [o for o in getattr(scene, "objs", []) if _is_light(o)]
    if out.continuous == "translation":
        return Group(out.continuous, out.invariant, notes=out.notes + (
            "the light: each 2D source is taken as extruded with the optics (a line source along x₃)",))
    asym = _off_axis(scene, light, out.axis, tol)
    if asym:
        return Group(None, None, axis=out.axis, notes=("the light is not symmetric about the axis: "
                                                       + "; ".join(asym),))
    return Group("rotation", "h", axis=out.axis, mirrors=out.mirrors, rotations=out.rotations,
                 notes=out.notes + ("the light: every source and receiver is symmetric about the axis "
                                    "in the section",))


def _off_axis(scene: Any, light: Sequence[Any], axis: Tuple[XY, XY], tol: float) -> List[str]:
    from .symmetry import MirrorLine, ObjectRef, Symmetric, SymmetrySet, residual  # noqa: PLC0415
    line = MirrorLine("axis", axis[0], axis[1])
    sset = SymmetrySet().add_line(line)
    out = []
    for o in light:
        if not o.name:
            out.append(f"an unnamed {type(o).__name__} cannot be measured")
            continue
        r = residual(scene, sset, Symmetric(ObjectRef(o.name), ObjectRef(o.name), "axis"), tol)
        if r.status != "holds":
            out.append(f"{o.name} is {r.distance:.3g} from its mirror image" if math.isfinite(r.distance)
                       else f"{o.name}: {r.detail}")
    return out


# --- the light of a revolve, from its source specifications --------------------------------------

def _spec_on_axis(spec: Dict[str, Any], axis: Tuple[XY, XY], tol: float) -> Tuple[bool, str]:
    """Whether a validated spec's emitter is centred on the axis and emits along it, and why not."""
    from .sources.source_spec import patch_centre  # noqa: PLC0415
    (p, d) = axis
    c = patch_centre(spec) if spec["kind"] == "patch" else tuple(spec["position"])
    off_line = abs(d[0] * (c[1] - p[1]) - d[1] * (c[0] - p[0]))
    if off_line > tol or abs(c[2]) > tol:
        return False, f"{spec['name']} is {math.hypot(off_line, c[2]):.3g} off the axis"
    t = math.radians(spec["direction_deg"])
    if abs(math.cos(t) * d[1] - math.sin(t) * d[0]) > 1e-9:
        return False, f"{spec['name']} does not emit along the axis"
    return True, ""


def light_group(specs: Sequence[Dict[str, Any]], axis: Tuple[XY, XY], tol: float = 1e-9) -> Group:
    """What a revolve's light is invariant under about ``axis``, from its 3D source specifications
    (``profile.json``'s ``sources``): a point or a pencil on the axis, emitting along it, keeps the
    whole rotation; a patch centred on it, a square one the four-fold C₄, a rectangle C₂; anything
    else, or a rayfile (whose own symmetry is not measured here), none."""
    from .sources.source_spec import validate_source_spec  # noqa: PLC0415
    if not specs:
        return Group(None, None, axis=axis, notes=("no source specifications: the light is not known in 3D",))
    orders, notes = [], []
    for raw in specs:
        spec = validate_source_spec(raw)
        if spec["kind"] == "rayfile":
            return Group(None, None, axis=axis, notes=(f"{spec['name']} is a rayfile: its symmetry is not measured",))
        ok, why = _spec_on_axis(spec, axis, tol)
        if not ok:
            return Group(None, None, axis=axis, notes=(why,))
        if spec["kind"] == "patch":
            w_in, w_out = spec["size"]
            square = abs(w_in - w_out) <= tol * max(w_in, w_out)
            orders.append(4 if square else 2)
            notes.append(f"{spec['name']}: a {'square' if square else 'rectangular'} patch, C{4 if square else 2}")
        else:
            orders.append(0)
    finite = [o for o in orders if o]
    if not finite:
        return Group("rotation", "h", axis=axis, mirrors=("every meridian plane",), rotations=0,
                     notes=("every source is a point on the axis, emitting along it",))
    order = finite[0]
    for o in finite[1:]:
        order = math.gcd(order, o)
    return Group(None, "h", axis=axis, mirrors=(f"{order} meridian mirror planes",), rotations=order,
                 notes=tuple(notes) + (f"the light is C{order}: the 2D section is one of its meridians, "
                                       f"a sample of it",))


def skew_share(spec: Dict[str, Any], axis: Tuple[XY, XY], max_offset: float, samples: int = 24) -> Dict[str, float]:
    """The share of a source's flux whose rays pass the axis farther than ``max_offset`` (|h|, the
    distance from the axis to the ray's line, as `rayfile_slice` measures it): the light a
    meridional section cannot represent. A Lambertian patch is integrated on a grid of its area and
    of its projected directions (uniform in the unit disc); a point source on the axis has none.

    Returns:
        ``{"skew_share", "median_offset", "max_offset"}``.
    """
    from .sources.source_spec import patch_corner_range, source_axes, validate_source_spec  # noqa: PLC0415
    spec = validate_source_spec(spec)
    if spec["kind"] != "patch":
        ok, _ = _spec_on_axis(spec, axis, 1e-9)
        return {"skew_share": 0.0 if ok else math.nan, "median_offset": 0.0, "max_offset": float(max_offset)}
    if spec.get("emission") != "lambertian":
        raise GeneratorError(f"{spec['name']}: the skew share is integrated for a lambertian patch")
    import numpy as np  # noqa: PLC0415
    (p, d) = axis
    u = np.array([d[0], d[1], 0.0])
    ax = {key: np.asarray(v, dtype=float) for key, v in source_axes(spec).items()}
    (s0, s1), (t0, t1) = patch_corner_range(spec)
    k = int(samples)
    f = (np.arange(k) + 0.5) / k                                   # cell midpoints, as fractions
    si, tj = np.meshgrid(s0 + (s1 - s0) * f, t0 + (t1 - t0) * f, indexing="ij")
    x = (np.asarray(spec["position"], dtype=float)[None, None, :]
         + si[..., None] * ax["e_in"] + tj[..., None] * ax["e_out"]).reshape(-1, 3)
    r = x - np.array([p[0], p[1], 0.0])                             # (P, 3) from the axis point
    v1, v2 = np.meshgrid(-1 + 2 * f, -1 + 2 * f, indexing="ij")
    keep = (v1 * v1 + v2 * v2) < 1.0                                # projected directions in the unit disc
    v1, v2 = v1[keep], v2[keep]
    w = np.sqrt(1 - v1 * v1 - v2 * v2)
    dv = w[:, None] * ax["n"] + v1[:, None] * ax["e_in"] + v2[:, None] * ax["e_out"]   # (D, 3)
    along = dv @ u
    perp = np.sqrt(np.maximum(0.0, 1.0 - along * along))
    hh = np.abs(np.cross(r[:, None, :], dv[None, :, :]) @ u)       # (P, D)
    offsets = np.where(perp[None, :] > 1e-12, hh / np.where(perp > 1e-12, perp, 1.0)[None, :], 0.0).ravel()
    offsets.sort()
    share = float(np.count_nonzero(offsets > max_offset)) / offsets.size
    return {"skew_share": share, "median_offset": float(offsets[offsets.size // 2]), "max_offset": float(max_offset)}


# --- what the 2D trace is exact for --------------------------------------------------------------

@dataclass(frozen=True)
class Reduction:
    """One optic's claim: which rays its 2D trace is exact for, and why (`C-SYM-07`).

    Attributes:
        name: The optic.
        generator: Its generator's kind, or None.
        refractive: Whether it holds a glass (a medium other than air).
        exact_for: ``"all rays"``, ``"p3 = 0"`` (rays in the section plane), ``"meridional rays"``
            (h = 0), or ``"none"``.
        note: Why, and what the other rays need.
    """

    name: str
    generator: Optional[str]
    refractive: bool
    exact_for: str
    note: str

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "generator": self.generator, "refractive": self.refractive,
                "exact_for": self.exact_for, "note": self.note}


#: The order of the claims, from the widest to none: a scene is exact for the narrowest of its optics'.
_WIDTH = {"all rays": 3, "p3 = 0": 2, "meridional rays": 2, "none": 0}


def _refractive(obj: Any) -> bool:
    parts = [p for p in (obj.objects() if callable(getattr(obj, "objects", None)) else [obj])]
    return any(getattr(p, "path", None) and hasattr(p, "get_ref_index_at") for p in parts) or (
        bool(getattr(obj, "path", None)) and hasattr(obj, "get_ref_index_at"))


def _ratio(n: float, p3: float) -> float:
    return math.sqrt(n * n - p3 * p3) / math.sqrt(1 - p3 * p3)


def reduce_one(obj: Any) -> Reduction:
    """The claim for one optic, from its generator and whether it refracts."""
    g, refr = generator_of(obj), _refractive(obj)
    name = obj.name or type(obj).__name__
    if g is None:
        kinds = ", ".join(o["kind"] for o in offers(obj))
        return Reduction(name, None, refr, "none", f"no generator declared, so nothing is claimed; it offers {kinds}")
    if isinstance(g, Free):
        return Reduction(name, "free", refr, "none", "free: the 2D trace is a section of the solid, exact for no "
                                                     "3D ray in general")
    if isinstance(g, Extrude):
        if not refr:
            return Reduction(name, "extrude", False, "all rays",
                             "an extrusion of mirrors only: every medium is air, so the apparent index scales away "
                             "and each ray's projection is the 2D path (between the end faces)")
        return Reduction(name, "extrude", True, "p3 = 0",
                         f"an extrusion with a glass: exact for rays in the section plane (p3 = 0); a skew ray refracts "
                         f"by sqrt(n² − p3²)/sqrt(1 − p3²), not n ({_ratio(1.5, 0.0):.2f}, {_ratio(1.5, 0.5):.2f}, "
                         f"{_ratio(1.5, 0.7):.2f} for n = 1.5 at p3 = 0, 0.5, 0.7): it needs p3 slices")
    return Reduction(name, "revolve", refr, "meridional rays",
                     "a revolve: exact for meridional rays (h = 0); a skew ray turns about the axis and sees "
                     "n*(ρ) = sqrt(n² − h²/ρ²) in the section" + ("" if not g.partial else
                                                                    "; partial: only inside the sector"))


@dataclass(frozen=True)
class ReductionReport:
    """Per optic, its claim; and the scene's: the narrowest of them, within the group they share."""

    optics: Tuple[Reduction, ...]
    group: Group
    light_group: Group
    exact_for: str
    note: str
    notes: Tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> Dict[str, Any]:
        return {"optics": [r.as_dict() for r in self.optics], "group": self.group.as_dict(),
                "light_group": self.light_group.as_dict(), "exact_for": self.exact_for, "note": self.note}


def reduction_report(scene: Any, sources: Optional[Sequence[Dict[str, Any]]] = None,
                     max_offset: Optional[float] = None) -> ReductionReport:
    """Which 2D results are exact for which rays, for the declared generators (`C-SYM-07`).

    Each optic claims only what its generator gives it (`reduce_one`). The scene claims the
    narrowest claim among its optics, and only when they share one group: two optics revolved about
    different axes, or one revolved and one extruded, give a scene exact for no 3D ray. For a
    revolve whose light is only on the axis (each source a point on it, each receiver centred on
    it), every ray is meridional, and the claim becomes all of the source's rays.

    With ``sources`` (3D source specifications, as a profile's ``sources``) a revolve's light is
    read from them instead (`light_group`): points on the axis widen the claim as above; a patch
    leaves it at meridional rays, and the note gives the light's group (C₄ for a square die) and,
    with ``max_offset``, each patch's `skew_share`, the flux the section cannot represent.
    """
    rows = tuple(reduce_one(o) for o in _optics(scene))
    group, light = scene_group(scene), scene_group(scene, include_light=True)
    if not rows:
        return ReductionReport(rows, group, light, "none", "the scene has no optics")
    if group.continuous is None:
        why = "; ".join(group.notes) or "no shared continuous symmetry"
        return ReductionReport(rows, group, light, "none", f"nothing is claimed for the scene: {why}")
    narrow = min(rows, key=lambda r: _WIDTH[r.exact_for])
    claim, note = narrow.exact_for, f"the narrowest claim, {narrow.name}'s: {narrow.note}"
    if group.continuous == "rotation" and sources is not None:
        lg = light_group(sources, group.axis)
        if lg.continuous == "rotation":
            return ReductionReport(rows, group, lg, "all rays",
                                   "a revolve lit only from its axis (its source specifications): every ray is "
                                   "meridional (h = 0), and the 2D trace is exact for all of them")
        extra = "; ".join(lg.notes)
        if max_offset is not None:
            for spec in sources:
                if spec.get("kind") == "patch" and spec.get("emission") != "lambertian":
                    extra += f"; {spec['name']}: its skew share is integrated for a lambertian patch only"
                elif spec.get("kind") == "patch":
                    sk = skew_share(spec, group.axis, max_offset)
                    extra += (f"; {spec['name']}: {100 * sk['skew_share']:.1f} % of its flux passes the axis "
                              f"farther than {max_offset:g} (median {sk['median_offset']:.3g})")
        return ReductionReport(rows, group, lg, claim, f"{note}; the light: {extra}")
    if group.continuous == "rotation" and light.continuous == "rotation" and _sources_on_axis(scene, group.axis):
        claim, note = "all rays", ("a revolve lit only from its axis: each source is a point on the axis, so every "
                                   "ray it emits lies in a meridian plane (h = 0), and the 2D trace is exact for all of them")
    return ReductionReport(rows, group, light, claim, note)


def _sources_on_axis(scene: Any, axis: Tuple[XY, XY], tol: float = 1e-9) -> bool:
    (p, d) = axis
    sources = [o for o in getattr(scene, "objs", []) if ".light_source." in type(o).__module__]
    if not sources:
        return False
    for s in sources:
        x, y = getattr(s, "x", None), getattr(s, "y", None)
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)) or hasattr(s, "p1"):
            return False                               # not a point source
        if abs(d[0] * (y - p[1]) - d[1] * (x - p[0])) > tol:
            return False
    return True


__all__ = ["ENDS", "Extrude", "Free", "Generator", "GeneratorError", "Group", "NONE", "Reduction",
           "ReductionReport", "Revolve", "declare", "generator_from_dict", "generator_of", "light_group", "offers",
           "reduce_one", "reduction_report", "scene_group", "skew_share", "symmetry_group"]
