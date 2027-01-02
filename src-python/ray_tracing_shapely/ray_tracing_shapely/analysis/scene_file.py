"""
Python-specific module: scene file -- a whole 2D scene as a file, designed elements as recipes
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
SCENE FILE -- save a scene, open it again, change one of its parameters
===============================================================================
A scene built in a notebook lives only as long as the notebook's kernel. This
module writes the whole scene to a file and reads it back: its settings and
every object, sources and detectors included, in the scene's order.

An object is written in one of three ways:

- **A primitive** (a mirror, a glass polygon, a beam, a detector: the objects
  the 2D engine reads from its JSON) as its own ``serialize()`` dict, under the
  type name the JavaScript simulator uses (``"Mirror"``, ``"Glass"``, ...).
- **A designed element** (a prism, a lens, a collimator, an SMS element, an
  exact curved mirror) as a **recipe**: the constructor's name and the
  arguments it was called with. Opening the file calls the constructor again,
  so the geometry is computed from the requirement every time
  ([KC2: elements are built from optical requirements, not vertices]). That is
  what lets a parameter study change ``cavity_depth`` and get the collimator
  that depth gives, rather than the old outline.
- **A part** of a designed element (an XR concentrator's primary mirrors,
  an RXI's mirror coating, which their constructors build as objects of their
  own) as a reference to the element and the attribute holding it. Opening the
  file rebuilds the element, then takes the part from it, so the two cannot
  disagree. A designed element is its whole optic (`objects()`): an entry
  that lists none of its parts (a builder's placement, a constructor block)
  is opened with them all, named after it; a part the scene did not hold is
  written as not in it, so it stays out.

Every object carries its name, and names are unique where given: a study
compares runs object by object ([C-LABEL-01]).

**Each object is checked where it is written** ([KD3: assertions go where a
failure would be silent]). It is rebuilt from what the file will hold, and
the rebuilt object's ``serialize()`` is compared with the original's. An
object that does not come back the same is refused, by name: a designed
element moved or edited after it was built (``move``, ``rotate``, a changed
``refIndex``) would otherwise be saved as the element it was before the edit.
So is an argument that is not plain data, and a class neither registry knows.

The arguments a designed element was built with are recorded by the object
itself, when it is constructed (`BaseSceneObj`'s construction record), so a
scene built in any notebook can be saved without having been built through
this module.

A package outside the core adds its own designed elements with
`register_recipe`. The file has a schema version; a file of a later major
version is refused rather than misread.
===============================================================================
"""

from __future__ import annotations

import enum
import importlib
import inspect
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

#: What a scene file says it is, and the version it is written in. A reader
#: refuses another schema, and a version whose major number is not its own.
SCHEMA = "ray_tracing_shapely.scene"
VERSION = "1.3"
# 1.1: a Glass has straight and arc edges only, as upstream's (one with curved
# edges is a CurvedGlass); ground_glass is GroundGlass. Objects keep the
# JavaScript simulator's key names (emisAngle, irradMap,
# binSize, twoSided, cauchyB, defBy, notDone), and Detector's twoSided defaults
# to true, as upstream's; `max_ray_depth` is a setting. A 1.0 file still reads:
# its old key names load, with a DeprecationWarning. A 1.0 Detector that left
# two_sided out was one-sided and now reads two-sided.
# 1.2: an optional top-level ``symmetry``: the mirror lines and constraints the
# user declared (`symmetry.user_symmetry`), as `SymmetrySet.as_dict` writes
# them. A designed element's own symmetry is not saved: it comes back with its
# recipe. A 1.0 or 1.1 file has none, and reads as having none. An element's
# entry may hold ``generator``: how its section becomes a solid, as the user
# declared it (`generators.Extrude`, `Revolve`, `Free`, their ``as_dict``). A
# ``p3_slice`` marks the scene as the slice of an extruded optic at that p3
# (`p3_slices`): each glass's index read through the apparent ratio.
# 1.3: an optional top-level ``symmetry_axes``: the scene's symmetry axes
# (`symmetry.SymmetryAxis`, its ``as_dict``), which are not traced. The user's
# ``symmetry`` may hold ``coaxial`` constraints binding elements to them. A 1.2
# or earlier file has none, and reads as having none. A designed element's
# entry may hold ``placement`` (`placement.Placement`: where it was moved,
# turned or scaled to since it was built, replayed when the file opens) and
# ``attachment`` (`symmetry.Attachment`: the axis it is attached to and its
# offsets). Within 1.3, a recipe's argument may be a designed element (the
# optic a `KohlerChannelledLens` is built on), written as its own recipe
# (``$recipe``); only recipes registered since take one. Within 1.3 too, an
# optional top-level ``across_lines``: construction lines across the axes
# (`symmetry.AcrossLine`, its ``as_dict``), drawn and not traced; and an axis's
# optional ``after``, the axis a fold turned it from. Within 1.3 too, a flat
# light's entry (a beam, a flat lamp) may hold ``depth_3d``: its width out of the
# scene's plane, in mm, which the 2D trace does not read and a 3D one does
# (revolved, an ellipse of its width by its depth); not a field of the
# translated object.

#: The lights that may carry a ``depth_3d``: their width out of the scene's plane, for a 3D trace.
FLAT_LIGHTS: Tuple[str, ...] = ("Beam", "FlatLamp")

#: The scene settings the file keeps: `Scene` attribute names.
SETTINGS: Tuple[str, ...] = (
    "name", "mode", "color_mode", "simulate_colors", "show_ray_arrows", "length_scale",
    "ray_mode_density", "image_mode_density", "min_brightness_exp", "max_ray_depth",
    "grid_size", "snap_to_grid",
    "grazing_angle_threshold", "grazing_polarization_ratio_threshold",
    "grazing_transmission_threshold",
)

#: The primitives: the JavaScript simulator's type names, each with the class
#: that reads its ``serialize()`` dict (``Class(scene, json_obj)``).
_PRIMITIVES: Dict[str, str] = {
    "AngleSource": "ray_tracing_shapely.core.scene_objs.light_source.angle_source:AngleSource",
    "Beam": "ray_tracing_shapely.core.scene_objs.light_source.beam:Beam",
    "BeamSplitter": "ray_tracing_shapely.core.scene_objs.mirror.beam_splitter:BeamSplitter",
    "Blocker": "ray_tracing_shapely.core.scene_objs.blocker.blocker:Blocker",
    "Detector": "ray_tracing_shapely.core.scene_objs.other.detector:Detector",
    "Glass": "ray_tracing_shapely.core.scene_objs.glass.glass:Glass",
    "GrinGlass": "ray_tracing_shapely.core.scene_objs.glass.grin_glass:GrinGlass",
    "CircleGrinGlass": "ray_tracing_shapely.core.scene_objs.glass.circle_grin_glass:CircleGrinGlass",
    "CurvedGlass": "ray_tracing_shapely.optical_elements.curved_glass:CurvedGlass",
    "IdealLens": "ray_tracing_shapely.core.scene_objs.glass.ideal_lens:IdealLens",
    "IdealMirror": "ray_tracing_shapely.core.scene_objs.mirror.ideal_mirror:IdealMirror",
    "Mirror": "ray_tracing_shapely.core.scene_objs.mirror.mirror:Mirror",
    "FlatLamp": "ray_tracing_shapely.optical_elements.sources.lamps:FlatLamp",
    "RoundLamp": "ray_tracing_shapely.optical_elements.sources.lamps:RoundLamp",
    "Photodetector": "ray_tracing_shapely.optical_elements.sensors.photodetector:Photodetector",
    "RoundDetector": "ray_tracing_shapely.optical_elements.sensors.round_detector:RoundDetector",
    "PointSource": "ray_tracing_shapely.core.scene_objs.light_source.point_source:PointSource",
    "RaySetSource": "ray_tracing_shapely.optical_elements.sources.ray_set_source:RaySetSource",
    "SingleRay": "ray_tracing_shapely.core.scene_objs.light_source.single_ray:SingleRay",
    "SphericalLens": "ray_tracing_shapely.core.scene_objs.glass.spherical_lens:SphericalLens",
    "GroundGlass": "ray_tracing_shapely.optical_elements.ground_glass:GroundGlass",
}

#: The designed elements: a recipe name (the class's ``type``) and its
#: constructor, ``Class(scene, **args)``.
_RECIPES: Dict[str, str] = {
    "AngleRotator": "ray_tracing_shapely.optical_elements.flowline.angle_rotator:AngleRotator",
    "AplanaticOptic": "ray_tracing_shapely.optical_elements.prisms.aplanatic:AplanaticOptic",
    "CircularArcMirror": "ray_tracing_shapely.optical_elements.mirrors.conic:CircularArcMirror",
    "CEC": "ray_tracing_shapely.optical_elements.flowline.cec:CEC",
    "CECSecondary": "ray_tracing_shapely.optical_elements.flowline.two_stage:CECSecondary",
    "CMEC": "ray_tracing_shapely.optical_elements.flowline.macrofocal:CMEC",
    "CMPC": "ray_tracing_shapely.optical_elements.flowline.macrofocal:CMPC",
    "CPC": "ray_tracing_shapely.optical_elements.flowline.cpc:CPC",
    "TERC": "ray_tracing_shapely.optical_elements.flowline.two_stage:TERC",
    "TrumpetSecondary": "ray_tracing_shapely.optical_elements.flowline.two_stage:TrumpetSecondary",
    "SteppedFlowLine": "ray_tracing_shapely.optical_elements.flowline.stepped:SteppedFlowLine",
    "EdgeRayLuminaire": "ray_tracing_shapely.optical_elements.flowline.luminaire:EdgeRayLuminaire",
    "TubularLuminaire": "ray_tracing_shapely.optical_elements.flowline.luminaire:TubularLuminaire",
    "ConicMirror": "ray_tracing_shapely.optical_elements.mirrors.conic:ConicMirror",
    "DTIRCPrism": "ray_tracing_shapely.optical_elements.prisms.dtirc:DTIRCPrism",
    "DomeOverMirror": "ray_tracing_shapely.optical_elements.prisms.dome_over_mirror:DomeOverMirror",
    "EquilateralPrism": "ray_tracing_shapely.optical_elements.prisms.equilateral:EquilateralPrism",
    "FlowLinePair": "ray_tracing_shapely.analysis.flowline_pair:FlowLinePair",
    "FresnelLens": "ray_tracing_shapely.optical_elements.lenses.fresnel:FresnelLens",
    "KohlerChannelledLens": "ray_tracing_shapely.optical_elements.prisms.kohler:KohlerChannelledLens",
    "KohlerIrradianceLens": "ray_tracing_shapely.optical_elements.prisms.kohler_irradiance:KohlerIrradianceLens",
    "KohlerLens": "ray_tracing_shapely.optical_elements.prisms.kohler:KohlerLens",
    "PeriodicKohlerLens": "ray_tracing_shapely.optical_elements.prisms.kohler:PeriodicKohlerLens",
    "KohlerXX": "ray_tracing_shapely.optical_elements.prisms.kohler_mirrors:KohlerXX",
    "LightPipe": "ray_tracing_shapely.optical_elements.light_pipe:LightPipe",
    "KohlerPlate": "ray_tracing_shapely.optical_elements.prisms.kohler_plates:KohlerPlate",
    "PeriodicKohlerPlate": "ray_tracing_shapely.optical_elements.prisms.kohler_plates:PeriodicKohlerPlate",
    "KohlerRX": "ray_tracing_shapely.optical_elements.prisms.kohler_rx:KohlerRX",
    "ShellMixer": "ray_tracing_shapely.optical_elements.prisms.kohler_shell:ShellMixer",
    "SMSIrradianceLens": "ray_tracing_shapely.optical_elements.prisms.sms_irradiance:SMSIrradianceLens",
    "RRLens": "ray_tracing_shapely.optical_elements.prisms.rr_lens:RRLens",
    "RXConcentrator": "ray_tracing_shapely.optical_elements.prisms.rx_concentrator:RXConcentrator",
    "RXIOpticDirect": "ray_tracing_shapely.optical_elements.prisms.rxi_direct:RXIOpticDirect",
    "SculptedGlass": "ray_tracing_shapely.analysis.sculpted_glass:SculptedGlass",
    "RefractometerPrism": "ray_tracing_shapely.optical_elements.prisms.refractometer:RefractometerPrism",
    "CriticalRayRefractometerPrism": "ray_tracing_shapely.optical_elements.prisms.refractometer:CriticalRayRefractometerPrism",
    "MilledGlass": "ray_tracing_shapely.optical_elements.glass_working.milling:MilledGlass",
    "FacesGlass": "ray_tracing_shapely.optical_elements.nonimaging_bricks:FacesGlass",
    "RightAnglePrism": "ray_tracing_shapely.optical_elements.prisms.right_angle:RightAnglePrism",
    "SingletLens": "ray_tracing_shapely.optical_elements.lenses.singlet:SingletLens",
    "SplineMirror": "ray_tracing_shapely.optical_elements.mirrors.spline:SplineMirror",
    "TIRCollimator": "ray_tracing_shapely.optical_elements.lenses.tir_collimator:TIRCollimator",
    "Trumpet": "ray_tracing_shapely.optical_elements.flowline.trumpet:Trumpet",
    "XRConcentrator": "ray_tracing_shapely.optical_elements.prisms.xr_concentrator:XRConcentrator",
    "XXConcentrator": "ray_tracing_shapely.optical_elements.prisms.xx_concentrator:XXConcentrator",
}

#: The enums a recipe argument may hold, by the name the file writes.
_ENUMS: Dict[str, str] = {
    "Role": "ray_tracing_shapely.optical_elements.roles:Role",
    "Mechanism": "ray_tracing_shapely.optical_elements.roles:Mechanism",
}


class SceneFileError(ValueError):
    """A scene cannot be written or read as a scene file: the message names the object and why."""


# ---------------------------------------------------------------------------
# The registries
# ---------------------------------------------------------------------------

def _resolve(path: str) -> Any:
    module, _, name = path.partition(":")
    target: Any = importlib.import_module(module)
    for part in name.split("."):
        target = getattr(target, part)
    return target


def register_recipe(name: str, path: str) -> None:
    """Add a designed element a scene file can hold, by its constructor's import path.

    The class is imported when a file names it, not here, so registering one
    costs nothing.

    Args:
        name: The recipe's name in the file: the class's ``type``.
        path: ``"package.module:Class"``; ``Class(scene, **args)`` builds it.

    Raises:
        ValueError: The name is a primitive's, or already a different recipe's.
    """
    if name in _PRIMITIVES:
        raise ValueError(f"{name!r} is a primitive's type name, not a recipe's")
    if _RECIPES.get(name, path) != path:
        raise ValueError(f"recipe {name!r} is already registered as {_RECIPES[name]!r}")
    _RECIPES[name] = path


#: Recipe names a file may still hold, each the current name it reads as; not
#: listed by `list_recipes`. ``ArcMirror`` is the JavaScript simulator's
#: three-point mirror's type name, so this package's circle mirror left it. ``RXIOptic`` was not
#: an RXI.
_RECIPE_ALIASES: Dict[str, str] = {"ArcMirror": "CircularArcMirror", "RXIOptic": "DomeOverMirror"}


def list_recipes() -> List[str]:
    """The names of the designed elements a scene file can hold, sorted."""
    return sorted(_RECIPES)


def list_primitives() -> List[str]:
    """The type names of the primitives a scene file can hold, sorted."""
    return sorted(_PRIMITIVES)


def recipe_class(name: str) -> type:
    """The constructor a recipe names.

    Raises:
        SceneFileError: No such recipe; the message lists those that exist.
    """
    name = _RECIPE_ALIASES.get(name, name)
    if name not in _RECIPES:
        raise SceneFileError(f"no recipe {name!r}; recipes: {', '.join(list_recipes())}")
    return _resolve(_RECIPES[name])


def recipe_parameters(name: str) -> List[Dict[str, Any]]:
    """A recipe's parameters, in the constructor's order, as a form would ask them.

    Args:
        name: A recipe's name (`list_recipes`).

    Returns:
        One dict per parameter: ``name``; ``annotation`` (the constructor's,
        as text, or None); ``required`` (no default); ``default`` (as the file
        writes it, or None). Lengths are in the scene's length unit, angles in
        degrees where the name ends ``_deg``.
    """
    cls = recipe_class(name)
    out: List[Dict[str, Any]] = []
    for pname, p in list(inspect.signature(cls.__init__).parameters.items())[2:]:
        if p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        required = p.default is inspect.Parameter.empty
        annotation = None if p.annotation is inspect.Parameter.empty else str(p.annotation)
        out.append({
            "name": pname,
            "annotation": annotation,
            "required": required,
            "default": None if required else _encode(p.default, f"{name}.{pname}"),
        })
    return out


# ---------------------------------------------------------------------------
# Values: a recipe's arguments as JSON, and back
# ---------------------------------------------------------------------------

def _encode(value: Any, where: str) -> Any:
    """A constructor argument as JSON: numbers, strings, lists, dicts; a point as
    ``{"$point": [x, y]}``; a role or mechanism as ``{"$enum": "Role", "value": ...}``; a designed
    element (the optic another is built on) as its own recipe, ``{"$recipe": name, "args": {...}}``,
    rebuilt in a scene of its own when the file opens."""
    from ..core.geometry import Point  # noqa: PLC0415

    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, enum.Enum):
        kind = type(value).__name__
        if kind not in _ENUMS:
            raise SceneFileError(f"{where}: the enum {kind} cannot be written; known: {', '.join(_ENUMS)}")
        return {"$enum": kind, "value": value.value}
    if isinstance(value, Point):
        return {"$point": [float(value.x), float(value.y)]}
    if isinstance(value, (int, float)):
        return value
    if hasattr(value, "tolist") and callable(value.tolist):   # a numpy array or scalar
        return _encode(value.tolist(), where)
    if isinstance(value, (list, tuple)):
        return [_encode(v, f"{where}[{i}]") for i, v in enumerate(value)]
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        return {k: _encode(v, f"{where}.{k}") for k, v in value.items()}
    recipe = _recipe_name(value)
    if recipe is not None and getattr(value, "_construction_args", None) is not None:
        # a designed element given to another's constructor (a lens to put channels on): its own recipe,
        # checked as a top-level element is (`_check_same`): its recipe must build it as it is
        from ..optical_elements.placement import placement_of  # noqa: PLC0415
        encoded = {"$recipe": recipe, "args": _encode(value._construction_args, f"{where}.{recipe}")}
        if not placement_of(value).is_identity or \
                _canonical(_decode(encoded).serialize()) != _canonical(value.serialize()):
            raise SceneFileError(f"{where}: the {recipe} given as an argument was moved or edited after it was "
                                 f"built; its recipe builds it as it was")
        return encoded
    raise SceneFileError(f"{where}: a {type(value).__name__} is not plain data, and cannot be written")


def _decode(value: Any, *, as_tuple: bool = False) -> Any:
    """`_encode`'s inverse. A list becomes a tuple, at the top and inside, when the
    parameter takes tuples (its default is one, or its annotation names one)."""
    from ..core.geometry import Point  # noqa: PLC0415

    if isinstance(value, dict):
        if set(value) == {"$recipe", "args"}:
            from ..core.scene import Scene  # noqa: PLC0415
            cls = recipe_class(value["$recipe"])
            return cls(Scene(), **_decode_args(cls, value["args"]))
        if set(value) == {"$point"}:
            x, y = value["$point"]
            return Point(x, y)
        if set(value) == {"$enum", "value"}:
            if value["$enum"] not in _ENUMS:
                raise SceneFileError(f"unknown enum {value['$enum']!r}; known: {', '.join(_ENUMS)}")
            return _resolve(_ENUMS[value["$enum"]])(value["value"])
        return {k: _decode(v, as_tuple=as_tuple) for k, v in value.items()}
    if isinstance(value, list):
        items = [_decode(v, as_tuple=as_tuple) for v in value]
        return tuple(items) if as_tuple else items
    return value


def _takes_tuples(parameter: Optional[inspect.Parameter]) -> bool:
    if parameter is None:
        return False
    if isinstance(parameter.default, tuple):
        return True
    annotation = str(parameter.annotation)
    return "Tuple" in annotation or "tuple" in annotation or "Point" in annotation


def _decode_args(cls: type, args: Dict[str, Any]) -> Dict[str, Any]:
    params = inspect.signature(cls.__init__).parameters
    return {k: _decode(v, as_tuple=_takes_tuples(params.get(k))) for k, v in args.items()}


# ---------------------------------------------------------------------------
# One object: written, rebuilt, compared
# ---------------------------------------------------------------------------

def _canonical(data: Any) -> str:
    return json.dumps(data, sort_keys=True, default=str)


def _primitive_type(obj: Any) -> Optional[str]:
    t = getattr(type(obj), "type", "")
    if t in _PRIMITIVES and _resolve(_PRIMITIVES[t]) is type(obj):
        return t
    return None


def _recipe_name(obj: Any) -> Optional[str]:
    t = getattr(type(obj), "type", "")
    if t in _RECIPES and _resolve(_RECIPES[t]) is type(obj):
        return t
    return None


def _edge_labels(obj: Any) -> Optional[Dict[str, List[str]]]:
    """An object's edge labels as JSON, or None when it has none set."""
    labels = obj.__dict__.get("_edge_labels")
    if not labels:
        return None
    return {str(k): [str(v[0]), str(v[1])] for k, v in sorted(labels.items())}


def _role(obj: Any) -> Optional[str]:
    role = getattr(obj, "_role", None)
    return None if role is None else str(role.value)


def _apply_meta(obj: Any, entry: Dict[str, Any]) -> None:
    if "name" in entry:
        obj.name = entry["name"]
    if entry.get("role") is not None:
        obj.role = _resolve(_ENUMS["Role"])(entry["role"])
    if entry.get("edge_labels") is not None:
        obj.edge_labels = {int(k): (v[0], v[1]) for k, v in entry["edge_labels"].items()}
    if entry.get("depth_3d") is not None:
        if type(obj).__name__ not in FLAT_LIGHTS:
            raise SceneFileError(f"{_named(entry)}a depth_3d is a flat light's ({', '.join(FLAT_LIGHTS)}), not a "
                                 f"{type(obj).__name__}'s")
        try:
            depth = float(entry["depth_3d"])
        except (TypeError, ValueError):
            depth = math.nan
        if not (math.isfinite(depth) and depth > 0.0):
            raise SceneFileError(f"{_named(entry)}a depth_3d is a positive number of mm, got {entry['depth_3d']!r}")
        obj.depth_3d = depth
    if entry.get("generator") is not None:
        from ..optical_elements.generators import GeneratorError, declare  # noqa: PLC0415
        try:
            declare(obj, entry["generator"])
        except GeneratorError as exc:
            raise SceneFileError(f"{entry.get('name')!r}: its generator cannot be read: {exc}") from None


def _named(entry: Dict[str, Any]) -> str:
    """An entry's name to open a message with, or nothing: an unnamed one is told by its type or recipe."""
    return f"{entry['name']!r}: " if entry.get("name") else ""


def _build_entry(scene: Any, entry: Dict[str, Any]) -> Any:
    """One top-level entry built in `scene` (not added to it)."""
    if "object" in entry:
        data = entry["object"]
        t = data.get("type")
        if t not in _PRIMITIVES:
            raise SceneFileError(f"{_named(entry)}no primitive type {t!r}; "
                                 f"primitives: {', '.join(list_primitives())}")
        scene.error = None
        obj = _resolve(_PRIMITIVES[t])(scene, data)
        if scene.error:
            raise SceneFileError(f"{_named(entry)}{scene.error}")
    elif "recipe" in entry:
        cls = recipe_class(entry["recipe"])
        try:
            obj = cls(scene, **_decode_args(cls, entry.get("args", {})))
        except Exception as exc:                          # noqa: BLE001 -- refused by name, with the reason
            raise SceneFileError(f"{_named(entry)}{entry['recipe']} could not be built from its "
                                 f"arguments: {type(exc).__name__}: {exc}") from exc
        if entry.get("placement") is not None or entry.get("attachment") is not None:
            from ..optical_elements.placement import Placement, place  # noqa: PLC0415
            from ..optical_elements.symmetry import Attachment, SymmetryError  # noqa: PLC0415
            try:
                if entry.get("placement") is not None:
                    place(obj, Placement.from_dict(entry["placement"]))
                if entry.get("attachment") is not None:
                    obj._attachment = Attachment.from_dict(entry["attachment"])
            except (SymmetryError, ValueError, TypeError) as exc:
                raise SceneFileError(f"{_named(entry)}its placement cannot be applied: {exc}") from None
    else:
        raise SceneFileError(f"{_named(entry)}an entry needs 'object', 'recipe' or 'part_of'")
    _apply_meta(obj, entry)
    return obj


def _find_part(owner: Any, part: Any) -> Optional[Dict[str, Any]]:
    """Where `owner` keeps `part`: ``{"attribute": a}`` or ``{"attribute": a, "index": i}``."""
    for attr, value in vars(owner).items():
        if attr == "scene":
            continue
        if value is part:
            return {"attribute": attr}
        if isinstance(value, (list, tuple)):
            for i, v in enumerate(value):
                if v is part:
                    return {"attribute": attr, "index": i}
    return None


def _take_part(owner: Any, entry: Dict[str, Any]) -> Any:
    value = getattr(owner, entry["attribute"], None)
    if "index" in entry:
        try:
            value = value[entry["index"]]
        except (TypeError, IndexError):
            value = None
    if value is None:
        raise SceneFileError(f"{entry.get('name')!r}: its owner has no {entry['attribute']}"
                             f"{'[%d]' % entry['index'] if 'index' in entry else ''}")
    return value


def _describe(obj: Any, label: str) -> Dict[str, Any]:
    """A top-level entry for `obj` (a primitive or a recipe), without the check."""
    entry: Dict[str, Any] = {}
    if obj.name is not None:
        entry["name"] = obj.name
    recipe = _recipe_name(obj)
    if recipe is not None:
        if obj._construction_args is None:
            raise SceneFileError(f"{label} ({recipe}): its constructor's arguments were not recorded")
        entry["recipe"] = recipe
        entry["args"] = _encode(obj._construction_args, f"{label}.{recipe}")
    elif _primitive_type(obj) is not None:
        entry["object"] = json.loads(_canonical(obj.serialize()))
    else:
        raise SceneFileError(
            f"{label}: {type(obj).__name__} is neither a primitive nor a registered recipe; "
            f"a designed element from another package is added with register_recipe")
    if _role(obj) is not None:
        entry["role"] = _role(obj)
    if _edge_labels(obj) is not None:
        entry["edge_labels"] = _edge_labels(obj)
    gen = getattr(obj, "generator", None)
    if gen is not None and callable(getattr(gen, "as_dict", None)):
        entry["generator"] = gen.as_dict()
    if type(obj).__name__ in FLAT_LIGHTS and getattr(obj, "depth_3d", None) is not None:
        entry["depth_3d"] = float(obj.depth_3d)
    if recipe is not None:
        from ..optical_elements.placement import placement_of  # noqa: PLC0415
        from ..optical_elements.symmetry import attachment_of  # noqa: PLC0415
        if not placement_of(obj).is_identity:
            entry["placement"] = placement_of(obj).as_dict()
        if attachment_of(obj) is not None:
            entry["attachment"] = attachment_of(obj).as_dict()
    return entry


#: How close a placed element (or a part of one) must come back: its placement is replayed in one
#: step, where it was reached by several, so the two agree to round-off, not bit for bit.
PLACED_TOL = 1e-9


def _placed(obj: Any) -> bool:
    """Whether `obj` or its element was ever moved, turned or scaled: then it is compared to round-off,
    even where its moves came back to where it was built (a sweep through zero), its numbers not bit
    for bit the built ones."""
    while obj is not None:
        if getattr(obj, "_placement", None) is not None:
            return True
        obj = getattr(obj, "_built_inside", None)
    return False


def _close(a: Any, b: Any, tol: float) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol * (1.0 + abs(a))
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(_close(a[k], b[k], tol) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    return _canonical(a) == _canonical(b)


def _check_same(original: Any, rebuilt: Any, label: str) -> None:
    """Refuse an object that its entry does not rebuild the same (a placed element: to round-off)."""
    a, b = original.serialize(), rebuilt.serialize()
    if _placed(original):
        a, b = json.loads(_canonical(a)), json.loads(_canonical(b))
        same = _close(a, b, PLACED_TOL)
    else:
        same = _canonical(a) == _canonical(b)
    if not same:
        keys = sorted(k for k in set(a) | set(b) if _canonical(a.get(k)) != _canonical(b.get(k)))
        how = ("it was changed after it was built (moved, rotated or edited), and its recipe "
               "builds it as it was; rebuild it with the new arguments instead"
               if _recipe_name(original) else "its serialize() does not rebuild it")
        raise SceneFileError(f"{label} ({type(original).__name__}) would not come back the same: "
                             f"{how}; differs in {', '.join(keys)}")
    if _edge_labels(original) != _edge_labels(rebuilt) and _edge_labels(original) is not None:
        raise SceneFileError(f"{label}: its edge labels would not come back the same")


# ---------------------------------------------------------------------------
# The scene
# ---------------------------------------------------------------------------

def _label(obj: Any, index: int) -> str:
    return repr(obj.name) if obj.name else f"object {index} ({type(obj).__name__}, unnamed)"


def scene_to_dict(scene: Any) -> Dict[str, Any]:
    """Describe a scene as a scene file's content, every object checked.

    Args:
        scene: The live `Scene`.

    Returns:
        ``{"schema", "version", "settings", "objects"}``. ``objects`` lists the
        scene's objects in order; each is ``{"name"?, "object": {...}}`` for a
        primitive, ``{"name"?, "recipe": ..., "args": {...}}`` for a designed
        element, or ``{"name"?, "part_of": i, "attribute": ..., "index"?}``
        for a part of the element at entry ``i``. An element that is in the
        scene only through its parts is an entry too, with ``"in_scene": false``.
        ``role`` and ``edge_labels`` are written where they were set.
        ``symmetry`` holds the user's declared constraints, where there are any;
        an element's ``generator``, where one was declared.

    Raises:
        SceneFileError: Two objects share a name, or an object cannot be
            written or would not come back the same; the message names it.
    """
    from ..core.scene import Scene  # noqa: PLC0415

    names = [o.name for o in scene.objs if o.name]
    shared = sorted({n for n in names if names.count(n) > 1})
    if shared:
        raise SceneFileError(f"names must be unique (C-LABEL-01); shared: {', '.join(shared)}")

    order: List[Any] = list(scene.objs)
    in_scene = {id(o) for o in order}
    # An element the scene holds only through its parts is written too, after the scene's objects.
    i = 0
    while i < len(order):
        owner = order[i]._built_inside
        if owner is not None and not any(owner is o for o in order):
            order.append(owner)
        i += 1
    # A part an element has and the scene does not hold is written as not in the scene: an entry
    # with none of its parts is opened with them all.
    for obj in list(order):
        for part in _extra_objects(obj):
            if not any(part is o for o in order):
                order.append(part)
    index_of = {id(o): k for k, o in enumerate(order)}

    entries: List[Dict[str, Any]] = []
    for k, obj in enumerate(order):
        label = _label(obj, k)
        owner = obj._built_inside
        if owner is not None:
            where = _find_part(owner, obj)
            if where is None:
                raise SceneFileError(f"{label} was built inside {type(owner).__name__}, which does not "
                                     f"keep it in an attribute; it cannot be rebuilt from its owner")
            entry: Dict[str, Any] = {"part_of": index_of[id(owner)], **where}
            if obj.name is not None:
                entry = {"name": obj.name, **entry}
            if _role(obj) is not None:
                entry["role"] = _role(obj)
            if _edge_labels(obj) is not None:
                entry["edge_labels"] = _edge_labels(obj)
        else:
            entry = _describe(obj, label)
        if id(obj) not in in_scene:
            entry["in_scene"] = False
        entries.append(entry)

    data = {
        "schema": SCHEMA,
        "version": VERSION,
        "settings": {k: _scene_setting(scene, k) for k in SETTINGS},
        "objects": entries,
    }
    from ..optical_elements.symmetry import across_lines, scene_axes, user_symmetry  # noqa: PLC0415
    user = user_symmetry(scene)
    if user is not None:
        data["symmetry"] = user.as_dict()
    if scene_axes(scene):
        data["symmetry_axes"] = [a.as_dict() for a in scene_axes(scene).values()]
    if across_lines(scene):
        data["across_lines"] = [line.as_dict() for line in across_lines(scene)]
    if getattr(scene, "p3_slice", None) is not None:
        data["p3_slice"] = float(scene.p3_slice)

    # The check: every object rebuilt from what the file holds, and compared.
    rebuilt = _build_objects(Scene(), json.loads(_canonical(entries)))
    for k, (obj, again) in enumerate(zip(order, rebuilt)):
        _check_same(obj, again, _label(obj, k))
    return data


def _scene_setting(scene: Any, key: str) -> Any:
    if key == "min_brightness_exp":
        return scene._min_brightness_exp
    if key == "max_ray_depth":       # JSON has no infinity: no limit is null
        depth = scene.max_ray_depth
        return None if depth == float("inf") else depth
    return getattr(scene, key)


def _build_objects(scene: Any, entries: List[Dict[str, Any]]) -> List[Any]:
    """Every entry built in `scene`, in order: top-level entries first, then parts."""
    built: List[Any] = [None] * len(entries)
    for k, entry in enumerate(entries):
        if "part_of" not in entry:
            built[k] = _build_entry(scene, entry)
    for k, entry in enumerate(entries):
        if "part_of" in entry:
            owner_index = entry["part_of"]
            if not (isinstance(owner_index, int) and 0 <= owner_index < len(entries)) \
                    or "part_of" in entries[owner_index]:
                raise SceneFileError(f"{entry.get('name')!r}: part_of {owner_index!r} is not an element's entry")
            built[k] = _take_part(built[owner_index], entry)
            _apply_meta(built[k], entry)
    return built


def _from_1_0(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """A 1.0 file's entries, read as they meant. Since 1.1: a Detector is
    two-sided by default (one left its side out was one-sided in 1.0); a Glass
    with a curved edge is a CurvedGlass; a ground glass is a GroundGlass."""
    out = []
    for entry in entries:
        data = entry.get("object")
        if data and data.get("type") == "Detector" and not ({"two_sided", "twoSided"} & set(data)):
            entry = {**entry, "object": {**data, "twoSided": False}}
        elif data and data.get("type") == "Glass" and any(
                isinstance(p, dict) and p.get("curve") for p in data.get("path") or []):
            entry = {**entry, "object": {**data, "type": "CurvedGlass"}}
        elif data and data.get("type") == "ground_glass":
            entry = {**entry, "object": {**data, "type": "GroundGlass"}}
        out.append(entry)
    return out


def scene_from_dict(data: Dict[str, Any]) -> Any:
    """Build a scene from a scene file's content.

    Args:
        data: What `scene_to_dict` returned, or a file's JSON.

    Returns:
        A new `Scene` with the settings and the objects, in the file's order;
        an element written only for its parts is built and not added.

    Raises:
        SceneFileError: Another schema, a later major version, an unknown type
            or recipe, or an object that cannot be built; the message names it.
    """
    from ..core.scene import Scene  # noqa: PLC0415

    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise SceneFileError(f"not a scene file: its schema is {data.get('schema') if isinstance(data, dict) else None!r}, "
                             f"not {SCHEMA!r}")
    version = str(data.get("version", ""))
    if version.split(".")[0] != VERSION.split(".")[0]:
        raise SceneFileError(f"scene file version {version!r}; this package reads version "
                             f"{VERSION.split('.')[0]}.x")
    scene = Scene()
    for key, value in data.get("settings", {}).items():
        if key not in SETTINGS:
            raise SceneFileError(f"unknown scene setting {key!r}; settings: {', '.join(SETTINGS)}")
        setattr(scene, key, value)
    entries = data.get("objects", [])
    if version.split(".")[:2] == ["1", "0"]:
        entries = _from_1_0(entries)
    names = [e["name"] for e in entries if e.get("name")]
    shared = sorted({n for n in names if names.count(n) > 1})
    if shared:
        raise SceneFileError(f"names must be unique (C-LABEL-01); shared: {', '.join(shared)}")
    built = _build_objects(scene, entries)
    # A constructor may add objects of its own to the scene (an RXI adds its
    # mirror); the file's order and membership decide instead.
    scene.objs.clear()
    scene.optical_objs.clear()
    # An element whose entry lists none of its parts is its whole optic: its parts follow it.
    with_parts = {e["part_of"] for e in entries if "part_of" in e}
    taken = {e["name"] for e in entries if e.get("name")}
    for k, (entry, obj) in enumerate(zip(entries, built)):
        if not entry.get("in_scene", True):
            continue
        scene.add_object(obj)
        if "recipe" in entry and k not in with_parts:
            for part in _extra_objects(obj):
                part.name = _part_name(obj, part, taken)
                scene.add_object(part)
    if data.get("symmetry_axes"):
        from ..optical_elements.symmetry import SymmetryAxis, SymmetryError, set_axis  # noqa: PLC0415
        try:
            for d in data["symmetry_axes"]:
                set_axis(scene, SymmetryAxis.from_dict(d))
        except (SymmetryError, KeyError, TypeError, ValueError) as exc:
            raise SceneFileError(f"the file's symmetry axes cannot be read: {type(exc).__name__}: {exc}") from None
    if data.get("across_lines"):
        from ..optical_elements.symmetry import AcrossLine, SymmetryError  # noqa: PLC0415
        try:
            scene.across_lines = [AcrossLine.from_dict(d) for d in data["across_lines"]]
        except (SymmetryError, TypeError, ValueError) as exc:
            raise SceneFileError(f"the file's across_lines cannot be read: {type(exc).__name__}: {exc}") from None
    if data.get("symmetry") is not None:
        from ..optical_elements.symmetry import SymmetryError, SymmetrySet, set_user_symmetry  # noqa: PLC0415
        try:
            set_user_symmetry(scene, SymmetrySet.from_dict(data["symmetry"]))
        except (SymmetryError, KeyError, TypeError, ValueError, AttributeError) as exc:
            raise SceneFileError(f"the file's symmetry cannot be read: {type(exc).__name__}: {exc}") from None
    if data.get("p3_slice") is not None:
        from .p3_slices import SliceError, apply  # noqa: PLC0415
        try:
            apply(scene, data["p3_slice"])
        except (SliceError, TypeError, ValueError) as exc:
            raise SceneFileError(f"the file's p3_slice cannot be applied: {exc}") from None
    return scene


def _extra_objects(obj: Any) -> List[Any]:
    """The objects a designed element puts into a scene besides itself (an XR's primary, an
    RXI's mirror coating): what its ``objects()`` lists, or none."""
    listed = getattr(obj, "objects", None)
    return [o for o in listed() if o is not obj] if callable(listed) else []


def _part_name(owner: Any, part: Any, taken: set) -> str:
    """A part opened with its element, named after it (``XR1_X``), unique among `taken`."""
    base = part.name or "part"
    if owner.name and not base.startswith(owner.name):
        base = f"{owner.name}_{base}"
    name, k = base, 2
    while name in taken:
        name, k = f"{base}{k}", k + 1
    taken.add(name)
    return name


def assemble(entries: List[Dict[str, Any]], settings: Optional[Dict[str, Any]] = None,
             axes: Optional[List[Any]] = None, lines: Optional[List[Any]] = None) -> Any:
    """A scene from its entries, in order: what a scene file of them would give.

    Args:
        entries: Scene-file entries (``{"name"?, "object": ...}``,
            ``{"name"?, "recipe": ..., "args": ...}``), as a constructor block
            or `RayfileSlice.scene_entry` gives them.
        settings: Scene settings (`SETTINGS`), or None for the defaults.
        axes: The scene's symmetry axes (`symmetry.SymmetryAxis`), names unique.
        lines: Construction lines across them (`symmetry.AcrossLine`), drawn and not traced.

    Raises:
        SceneFileError: As `scene_from_dict`: a name shared (C-LABEL-01), an
            unknown setting, or an entry that cannot be built.
    """
    names = [a.name for a in axes or []]
    if len(set(names)) < len(names):
        raise SceneFileError(f"two axes share a name: {', '.join(names)}")
    return scene_from_dict({"schema": SCHEMA, "version": VERSION, "settings": dict(settings or {}),
                            "objects": list(entries), "symmetry_axes": [a.as_dict() for a in axes or []],
                            "across_lines": [line.as_dict() for line in lines or []]})


def save_scene(scene: Any, path: Union[str, Path]) -> Path:
    """Write a scene to a file, whole or not at all.

    Args:
        scene: The live `Scene`.
        path: Where to write it; ``.scene.json`` is the convention.

    Returns:
        The path written.

    Raises:
        SceneFileError: As `scene_to_dict`; nothing is written.
    """
    path = Path(path)
    text = json.dumps(scene_to_dict(scene), indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return path


def load_scene(path: Union[str, Path]) -> Any:
    """Read a scene file.

    Args:
        path: A file `save_scene` wrote.

    Returns:
        The `Scene`.

    Raises:
        SceneFileError: As `scene_from_dict`, or the file is not JSON.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SceneFileError(f"{path}: not JSON: {exc}") from exc
    return scene_from_dict(data)


# =============================================================================
# The JavaScript simulator's own scene files (phydemo.app/ray-optics)
# =============================================================================

#: The web simulator's scene format version this reads and writes.
WEB_VERSION = 5

#: The web simulator's types this package has, each read by the class that
#: reads its `serialize()` dict: the same names and, since the realignment,
#: the same keys.
WEB_TYPES: Tuple[str, ...] = (
    "AngleSource", "Beam", "BeamSplitter", "Blocker", "CircleGrinGlass", "Detector", "Glass", "GrinGlass", "IdealLens",
    "IdealMirror", "Mirror", "PointSource", "SingleRay", "SphericalLens",
)

#: The web scene's settings this package keeps, and the `Scene` attribute each is.
WEB_SETTINGS: Dict[str, str] = {
    "name": "name", "mode": "mode", "rayModeDensity": "ray_mode_density",
    "imageModeDensity": "image_mode_density", "colorMode": "color_mode",
    "simulateColors": "simulate_colors", "showRayArrows": "show_ray_arrows",
    "lengthScale": "length_scale", "maxRayDepth": "max_ray_depth",
    "gridSize": "grid_size", "snapToGrid": "snap_to_grid",
    "symbolicBodyMerging": "symbolic_body_merging",
}

#: Keys of a web scene that describe its view or its editor, not its optics:
#: read by nothing here, and not reported.
WEB_VIEW_KEYS = {"version", "objs", "width", "height", "origin", "scale", "showGrid", "lockObjs",
                 "theme", "observer", "importedFromBeta"}


def scene_from_web_dict(data: Dict[str, Any]) -> Tuple[Any, Dict[str, Any]]:
    """A scene from the web simulator's scene file content.

    Every object of a type this package has (`WEB_TYPES`) is built from its
    entry as it stands, and named by its type and a number (the web format has
    no names; `C-LABEL-01` wants them). Anything else is left out and listed.

    Args:
        data: The parsed JSON of a scene the web simulator saved (version 5).

    Returns:
        ``(scene, report)``: ``report["skipped"]`` lists ``{"index", "type",
        "reason"}`` for each object left out, ``report["ignored_settings"]``
        the settings with no counterpart here.

    Raises:
        SceneFileError: Not a web scene, or another version (open and save it
            in the web simulator, which updates old files, then read it again).
    """
    from ..core.scene import Scene  # noqa: PLC0415

    if not isinstance(data, dict) or "objs" not in data:
        raise SceneFileError("not a web simulator scene: it has no 'objs'")
    version = data.get("version")
    if version != WEB_VERSION:
        raise SceneFileError(f"web scene version {version!r}; this reads version {WEB_VERSION}. Open and save "
                             "it in the web simulator, which updates older files, then read it again")
    scene = Scene()
    report: Dict[str, Any] = {"skipped": [], "ignored_settings": []}
    for key, value in data.items():
        if key in WEB_SETTINGS:
            setattr(scene, WEB_SETTINGS[key], value)
        elif key not in WEB_VIEW_KEYS and value not in ({}, [], None):
            report["ignored_settings"].append(key)
    counts: Dict[str, int] = {}
    for index, entry in enumerate(data["objs"]):
        kind = entry.get("type") if isinstance(entry, dict) else None
        if kind not in WEB_TYPES:
            report["skipped"].append({"index": index, "type": kind, "reason": "not a type this package has"})
            continue
        scene.error = None
        obj = _resolve(_PRIMITIVES[kind])(scene, {k: v for k, v in entry.items()})
        if scene.error:
            report["skipped"].append({"index": index, "type": kind, "reason": scene.error})
            scene.error = None
            continue
        counts[kind] = counts.get(kind, 0) + 1
        obj.name = f"{kind}{counts[kind]}"
        scene.add_object(obj)
    return scene, report


def load_web_scene(path: Union[str, Path]) -> Tuple[Any, Dict[str, Any]]:
    """Read a scene file the web simulator saved: ``(scene, report)`` (`scene_from_web_dict`)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SceneFileError(f"{path}: not JSON: {exc}") from exc
    return scene_from_web_dict(data)


def is_web_scene(data: Any) -> bool:
    """Whether parsed JSON is the web simulator's format rather than this package's."""
    return isinstance(data, dict) and "objs" in data and data.get("schema") != SCHEMA


def web_scene_dict(scene: Any) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """The scene in the web simulator's format, to open at phydemo.app/ray-optics.

    A primitive of a web type is written as its `serialize()` dict; a designed
    element whose outline is straight edges and arcs, as the `Glass` it traces
    as (what it was built from is not kept: the web format has no recipes).
    Anything else (a curved edge, a type the web simulator lacks) is left out
    and listed.

    Returns:
        ``(data, report)``: ``report["skipped"]`` lists ``{"name", "type", "reason"}``.
    """
    from ..core.scene_objs.glass.glass import Glass  # noqa: PLC0415

    data: Dict[str, Any] = {"version": WEB_VERSION}
    for key, attr in WEB_SETTINGS.items():
        value = getattr(scene, attr, None)
        if key == "maxRayDepth" and value == float("inf"):
            continue
        if key == "symbolicBodyMerging" and not value:
            continue
        if value is not None and key != "name":
            data[key] = value
    if getattr(scene, "name", None):
        data["name"] = scene.name
    objs: List[Dict[str, Any]] = []
    report: Dict[str, Any] = {"skipped": []}
    glass_defaults = Glass.serializable_defaults
    for obj in scene.objs:
        kind = getattr(type(obj), "type", "")
        if kind in WEB_TYPES and _primitive_type(obj) == kind:
            objs.append(json.loads(json.dumps(obj.serialize())))
        elif isinstance(obj, Glass) and obj.path and not any(p.get("curve") for p in obj.path):
            entry: Dict[str, Any] = {"type": "Glass",
                                     "path": [{"x": p["x"], "y": p["y"], "arc": bool(p.get("arc"))} for p in obj.path]}
            for key in ("refIndex", "cauchyB", "partialReflect"):
                value = getattr(obj, key, glass_defaults[key])
                if value != glass_defaults[key]:
                    entry[key] = value
            objs.append(entry)
        else:
            reason = ("it has curved edges, which the web simulator's Glass does not"
                      if isinstance(obj, Glass) else "the web simulator has no such type")
            report["skipped"].append({"name": obj.name, "type": kind, "reason": reason})
    data["objs"] = objs
    return data, report


def save_web_scene(scene: Any, path: Union[str, Path]) -> Dict[str, Any]:
    """Write the scene in the web simulator's format (`web_scene_dict`); the report."""
    data, report = web_scene_dict(scene)
    Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return report


__all__ = [
    "FLAT_LIGHTS", "SCHEMA", "SETTINGS", "VERSION", "SceneFileError",
    "WEB_SETTINGS", "WEB_TYPES", "WEB_VERSION",
    "assemble", "is_web_scene", "list_primitives", "list_recipes", "load_scene", "load_web_scene",
    "recipe_class", "recipe_parameters", "register_recipe", "save_scene", "save_web_scene",
    "scene_from_dict", "scene_from_web_dict", "scene_to_dict", "web_scene_dict",
]
