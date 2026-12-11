"""
Python-specific module: where an axis crosses the surfaces of a scene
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
Where an axis crosses a surface
===============================================================================
    axis ---------+
    elements -----+--> axis_crossing --> along, point, normal (of the surface chosen)

To stand a detector on a lens's back face, or measure from a mirror, one must
know where the axis meets it. `axis_crossing` follows the axis, the whole
line, through the elements wired to it (or a scene), and finds each surface
it crosses: a glass's face by its name (``lens: front``: the element's place
on it, else its label), any other object by its own (``mirror``). It gives the one chosen: how far along the axis, from
the axis's own point (negative: before it), the point, and the way out of the
surface there.

Each object is asked where a ray meets it, as the tracer asks, so every kind
of object is found, curved or flat. The list follows the elements and the
axis: a canvas offers it as the input's choices (`Block.choices`), worked out
again at each change.
===============================================================================
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from .registry import _REGISTRY, block
from .types import AXIS, DIRECTION, JSON, POSITION, SCENE, SCENE_ENTRIES, TEXT, BlockTypeError, ListOf, Optional_, Quantity

#: How far either way along the axis surfaces are looked for, mm; and the most crossings of one object.
REACH, MOST = 1.0e5, 64


def _scene_of(scene: Any, entries: Optional[List[Any]], who: str) -> Any:
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from .chain import flat  # noqa: PLC0415
    if (scene is None) == (not entries):
        raise BlockTypeError(f"{who}: wire the elements to entries, or a scene to scene: one of the two")
    if scene is not None:
        return scene
    try:
        return sf.assemble(flat(entries))
    except sf.SceneFileError as exc:
        raise BlockTypeError(f"{who}: {exc}") from None


def _face(obj: Any, point: Any) -> Optional[Any]:
    """The glass's span a point is on, and its name: the element's own for it (a place on it: ``front``), else its label."""
    from ..analysis.first_order import _label  # noqa: PLC0415
    from ..core.glass_spans import glass_spans  # noqa: PLC0415
    from ..optical_elements.places import places_of  # noqa: PLC0415
    try:
        spans = glass_spans(obj.path)
    except (ValueError, TypeError):
        return None
    span = min(spans, key=lambda s: s.locate(point)[0], default=None)
    if span is None:
        return None
    try:
        places = places_of(obj)
    except Exception:  # noqa: BLE001 -- an element whose places cannot be had is named by its labels
        places = {}
    scale = max(span.length, 1.0)
    on = [name for name, place in places.items() if place.width is not None and span.locate(place.point)[0] < 1e-6 * scale]
    return span, on[0] if len(on) == 1 else _label(obj, span.index) or f"edge {span.index}"


def crossings(axis: Any, scene: Any) -> List[Dict[str, Any]]:
    """Every surface the axis's line crosses, in order along it: ``name``, ``along`` (mm from the axis's point), ``point``,
    ``normal`` (out of a glass; for another object, against the axis)."""
    (px, py), (ux, uy) = axis.point, axis.direction
    out: List[Dict[str, Any]] = []
    for k, obj in enumerate(scene.optical_objs):
        if not hasattr(obj, "check_ray_intersects") or getattr(obj, "_is_light_source", False) or type(obj).__name__ in (
                "PointSource", "Beam", "AngleSource", "SingleRay", "FlatLamp", "RoundLamp", "RaySetSource"):
            continue
        name = getattr(obj, "name", None) or f"{type(obj).__name__} {k + 1}"
        t = -REACH
        for _ in range(MOST):
            ray = SimpleNamespace(p1={"x": px + t * ux, "y": py + t * uy}, p2={"x": px + (t + 1) * ux, "y": py + (t + 1) * uy},
                                  brightness_s=1.0, brightness_p=1.0, wavelength=None, body_merging_obj=None, grin_state=None)
            try:
                hit = obj.check_ray_intersects(ray)
            except Exception:  # noqa: BLE001 -- an object that cannot be asked so is left out, not the block
                break
            if hit is None:
                break
            x, y = (hit.x, hit.y) if hasattr(hit, "x") else (hit["x"], hit["y"])
            along = (x - px) * ux + (y - py) * uy
            if along <= t or along > REACH:
                break
            t = along + 1e-6
            face = _face(obj, (x, y)) if getattr(obj, "path", None) else None
            if face is not None:
                span, label = face
                nx, ny = span.outward_normal_at((x, y))
                said = f"{name}: {label}"
            else:
                nx, ny, said = -ux, -uy, name
            out.append({"name": said, "along": along, "point": [x, y], "normal": [nx, ny]})
    out.sort(key=lambda c: c["along"])
    return out


def surfaces_of(live: Dict[str, Any]) -> List[str]:
    """The choices of ``surface``: the names of the surfaces the axis crosses, in order along it."""
    if live.get("axis") is None:
        raise BlockTypeError("wire an axis first")
    if live.get("scene") is None and not live.get("entries"):
        raise BlockTypeError("wire the elements, or a scene")
    scene = _scene_of(live.get("scene"), live.get("entries"), "axis_crossing")
    names: List[str] = []
    for c in crossings(live["axis"], scene):
        if c["name"] not in names:
            names.append(c["name"])
    return names


@block(inputs={"axis": (AXIS, "the axis, from axis, axis_at, fold or split"),
               "entries": (ListOf(SCENE_ENTRIES), "the elements it may cross; or wire a scene instead"),
               "scene": (Optional_(SCENE), "a whole scene, from assemble, in place of entries"),
               "surface": (Optional_(TEXT), "which surface: a glass's face as 'lens: back', another object by its name. The canvas "
                                            "lists those the axis crosses. Without it, the first after the axis's own point")},
       outputs={"along": (Quantity("mm"), "how far along the axis it is, from the axis's own point; negative: before it"),
                "point": (POSITION, "where the axis crosses it"),
                "normal": (DIRECTION, "the way out of the glass there; for another object, back along the axis"),
                "surfaces": (JSON, "every surface the axis crosses, in order: its name, along, point")},
       either=[["entries"], ["scene"]])
def axis_crossing(axis: Any, entries: Optional[List[Any]] = None, scene: Any = None,
                  surface: Optional[str] = None) -> Dict[str, Any]:
    """Where an axis crosses a surface of the elements: a lens's front or back face, a mirror, a detector.

    If the axis crosses that surface more than once, the first along it.

    Raises:
        BlockTypeError: Neither elements nor a scene, or both; a surface the axis does not cross, or none after its point.
    """
    found = crossings(axis, _scene_of(scene, entries, "axis_crossing"))
    if surface is None:
        ahead = [c for c in found if c["along"] >= 0.0]
        if not ahead:
            raise BlockTypeError("axis_crossing: the axis crosses no surface after its own point" + (
                f"; before it: {', '.join(c['name'] for c in found)}" if found else ""))
        chosen = ahead[0]
    else:
        chosen = next((c for c in found if c["name"] == surface), None)
        if chosen is None:
            raise BlockTypeError(f"axis_crossing: the axis does not cross {surface!r}; it crosses "
                                 f"{', '.join(dict.fromkeys(c['name'] for c in found)) or 'nothing'}")
    return {"along": chosen["along"], "point": tuple(chosen["point"]), "normal": tuple(chosen["normal"]),
            "surfaces": [{"name": c["name"], "along": round(c["along"], 9), "point": [round(v, 9) for v in c["point"]]}
                         for c in found]}


_REGISTRY["axis_crossing"].choices = {"surface": surfaces_of}

__all__ = ["axis_crossing", "crossings", "surfaces_of"]
