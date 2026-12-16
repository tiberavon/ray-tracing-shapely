"""
Python-specific module: milling -- a groove milled into a flat face of a glass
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
A groove milled into a flat face
===============================================================================
A groove is cut square into a flat face of a glass, into the glass: ``width``
along the face, ``depth`` into it, its middle ``offset`` from the face's
middle along the face (the way the outline runs). In the 2D section it is a
rectangle taken out of the outline; in 3D, extruded, a groove right through
the part.

The face's two pieces keep its label (light meets them as it met the face);
the groove's floor is labelled ``label`` (``G1`` for the first groove), its
walls ``<label>-a`` and ``<label>-b``, in the outline's order. The floor and
the walls are blockers by role, with no mechanism: no light is meant to cross
them. They come off the tool **ground**, so they are finished ``"ground"``
(they scatter) unless the groove says otherwise (``"black"`` paint absorbs;
``"polished"`` leaves them bare). The glass's design paths are its base's.

`MilledGlass` keeps the glass it was cut from (its recipe, as a scene file
writes it) and the grooves, so the file holds the steps, not the cut outline:
it is rebuilt from them, and a sweep can vary a groove's width or depth as any
other argument. With no grooves it is its base: the same outline and labels.

**Refused, with the reason, before the glass exists**: a base that is no
registered recipe or builds no glass with an outline; a face that is not
there or not flat; a width or a depth that is not a positive number; a groove
that does not leave some of the face on both sides; a groove so deep that it
reaches another face (the outline would no longer be one simple piece).
===============================================================================
"""
from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..prisms.base_prism import BasePrism

XY = Tuple[float, float]

#: What a groove's floor and walls may be left as: ``polished`` is bare glass (no finish).
GROOVE_FINISHES = ("ground", "black", "polished")

#: The instance attributes of the built glass not taken over: the object's own identity and records.
_NOT_TAKEN = {"_uuid", "uuid", "scene", "_construction_args", "_built_inside", "_curve_cache", "name"}


class GrooveError(ValueError):
    """A base or a groove a milled glass cannot be built from, with the reason."""


def _number(k: int, key: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise GrooveError(f"groove {k}: {key} is a finite number (mm), got {value!r}")
    return float(value)


def _groove_fields(k: int, groove: Any) -> Dict[str, Any]:
    """A groove's fields, checked, with their defaults: face, width, depth, offset, label, finish."""
    if not isinstance(groove, dict):
        raise GrooveError(f"groove {k}: a groove is a dict {{'face': ..., 'width': ..., 'depth': ...}}, got {groove!r}")
    unknown = set(groove) - {"face", "width", "depth", "offset", "label", "finish"}
    if unknown:
        raise GrooveError(f"groove {k}: unknown keys {', '.join(sorted(unknown))}; a groove has face, width, depth, "
                          f"offset, label, finish")
    for key in ("face", "width", "depth"):
        if key not in groove:
            raise GrooveError(f"groove {k}: no {key}")
    width, depth = _number(k, "width", groove["width"]), _number(k, "depth", groove["depth"])
    if width <= 0.0 or depth <= 0.0:
        raise GrooveError(f"groove {k}: width and depth are positive, got width {width} and depth {depth}")
    finish = groove.get("finish", "ground")
    if finish not in GROOVE_FINISHES:
        raise GrooveError(f"groove {k}: finish is one of {', '.join(GROOVE_FINISHES)}, got {finish!r}")
    return {"face": str(groove["face"]), "width": width, "depth": depth,
            "offset": _number(k, "offset", groove.get("offset", 0.0)),
            "label": str(groove.get("label") or f"G{k + 1}"), "finish": finish}


def _line(p: XY, q: XY, like: Dict[str, Any], **change: Any) -> Tuple[List[XY], Dict[str, Any]]:
    span = {k: v for k, v in like.items() if k not in ("index_start", "index_end")}
    span.update(change)
    span["curve"] = {"type": "line"}
    return [p, q], span


def _simple_outline(points: Sequence[XY]) -> bool:
    from shapely.geometry import Polygon  # noqa: PLC0415
    ring = list(points)
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring = ring[:-1]
    poly = Polygon(ring)
    return poly.is_valid and poly.exterior.is_simple


def groove_profile(profile: Dict[str, Any], face: str, width: float, depth: float, offset: float = 0.0,
                   label: str = "G1") -> Dict[str, Any]:
    """A profile (`export_profile`'s dict) with a groove cut into its flat face ``face``.

    Args:
        profile: The glass's profile.
        face: The flat face's label.
        width: Along the face (mm).
        depth: Into the glass, square to the face (mm).
        offset: The groove's middle from the face's middle, along the face the way the outline runs (mm).
        label: The floor's label; the walls are ``<label>-a`` and ``<label>-b``.

    Returns:
        A new profile; the one given is not changed.

    Raises:
        GrooveError: No flat face of that label (or more than one), a groove that leaves none of the face on
            a side, or one so deep it reaches another face.
    """
    pts = [tuple(map(float, p)) for p in profile["points"]]
    faces = [sp for sp in profile["spans"] if sp.get("short_label") == face]
    if not faces:
        labels = sorted({sp.get("short_label") for sp in profile["spans"] if sp.get("short_label")})
        raise GrooveError(f"no face labelled {face!r}; the faces: {', '.join(labels)}")
    if len(faces) > 1:
        raise GrooveError(f"{len(faces)} faces are labelled {face!r}: a groove is cut into one; cut it before "
                          f"the face is split, or give the piece its own label")
    sp = faces[0]
    curve = sp.get("curve")
    kind = curve.get("type", "line") if isinstance(curve, dict) else "line"
    if kind != "line" or sp["index_end"] - sp["index_start"] != 2:
        raise GrooveError(f"face {face!r} is a {kind}, not flat: a groove is cut into a flat face")
    p, m = pts[sp["index_start"]], pts[sp["index_start"] + 1]
    ux, uy = m[0] - p[0], m[1] - p[1]
    length = math.hypot(ux, uy)
    ux, uy = ux / length, uy / length
    ix, iy = -uy, ux                                  # into the glass: the outward normal (uy, -ux), turned round
    lo, hi = length / 2.0 + offset - width / 2.0, length / 2.0 + offset + width / 2.0
    if lo <= 0.0 or hi >= length:
        raise GrooveError(f"a groove {width:g} mm wide, its middle {offset:g} mm from the middle of face {face!r} "
                          f"({length:g} mm long), leaves none of the face on one side: it runs from {lo:g} to "
                          f"{hi:g} mm along it")
    a = (p[0] + lo * ux, p[1] + lo * uy)
    b = (p[0] + hi * ux, p[1] + hi * uy)
    a2 = (a[0] + depth * ix, a[1] + depth * iy)
    b2 = (b[0] + depth * ix, b[1] + depth * iy)
    groove = {"role": "blocker", "mechanism": None}
    pieces = [_line(p, a, sp),
              _line(a, a2, sp, short_label=f"{label}-a", long_label=f"Groove {label} (wall a)", **groove),
              _line(a2, b2, sp, short_label=label, long_label=f"Groove {label} (floor)", **groove),
              _line(b2, b, sp, short_label=f"{label}-b", long_label=f"Groove {label} (wall b)", **groove),
              _line(b, m, sp)]
    out_pts: List[XY] = []
    out_nrm: List[List[float]] = []
    out_spans: List[Dict[str, Any]] = []
    for other in profile["spans"]:
        if other is not sp:
            i, j = other["index_start"], other["index_end"]
            here = dict(other, index_start=len(out_pts))
            out_pts += pts[i:j]
            out_nrm += [list(map(float, v)) for v in profile["normals"][i:j]]
            here["index_end"] = len(out_pts)
            out_spans.append(here)
            continue
        for seg, span in pieces:
            (x0, y0), (x1, y1) = seg
            ln = math.hypot(x1 - x0, y1 - y0)
            span["index_start"] = len(out_pts)
            out_pts += seg
            out_nrm += [[(y1 - y0) / ln, -(x1 - x0) / ln]] * 2
            span["index_end"] = len(out_pts)
            out_spans.append(span)
    corners = []
    for span in out_spans:
        seg = out_pts[span["index_start"]:span["index_end"]]
        corners += seg if not corners or corners[-1] != seg[0] else seg[1:]
    if not _simple_outline(corners):
        raise GrooveError(f"a groove {depth:g} mm deep into face {face!r} reaches another face: the glass would no "
                          f"longer be one piece with a simple outline")
    return dict(copy.deepcopy(profile), points=[list(q) for q in out_pts], normals=out_nrm, spans=out_spans)


def _base_object(scene: Any, base: Dict[str, Any]) -> Any:
    from ...analysis import scene_file as sf  # noqa: PLC0415
    if not isinstance(base, dict) or "recipe" not in base:
        raise GrooveError(f"base is {{'recipe': name, 'args': {{...}}}}, got {base!r}")
    name = base["recipe"]
    if name == MilledGlass.type:
        raise GrooveError("a milled glass's base is the glass it was cut from, not another milled glass: "
                          "its grooves go in one list")
    try:
        cls = sf.recipe_class(name)
    except sf.SceneFileError as exc:
        raise GrooveError(str(exc)) from exc
    args = sf._decode_args(cls, sf._encode(base.get("args") or {}, f"base.{name}"))
    try:
        obj = cls(scene, **args)
    except Exception as exc:                          # noqa: BLE001 -- refused by name, with the reason
        raise GrooveError(f"the base {name} could not be built from its arguments: "
                          f"{type(exc).__name__}: {exc}") from exc
    if not isinstance(obj, BasePrism) or not getattr(obj, "path", None):
        raise GrooveError(f"the base {name} builds a {type(obj).__name__}, not a glass with an outline")
    return obj


class MilledGlass(BasePrism):
    """A designed glass (its base recipe) with grooves milled into its flat faces, kept as a recipe.

    Args:
        scene: The scene it is built in (not added to it).
        base: ``{"recipe": name, "args": {...}}``, the glass it is cut from, as a scene file writes it.
        grooves: Each ``{"face": label, "width": mm, "depth": mm}``, and optionally ``"offset"`` (mm,
            default 0), ``"label"`` (default ``G1``, ``G2``... in order) and ``"finish"`` (``"ground"``,
            the default, ``"black"`` or ``"polished"``), cut in order.
        name: The glass's name; by default its base's.

    Raises:
        GrooveError: A base or a groove it cannot be built from, with the reason (see the module's
            docstring).
    """

    _supports_refinement = False
    type = 'MilledGlass'

    def __init__(self, scene: Any, base: Dict[str, Any], grooves: Sequence[Dict[str, Any]] = (),
                 name: Optional[str] = None) -> None:
        from ...core.scene_objs.glass.glass import Glass  # noqa: PLC0415
        from ..manufacturing.perturb import profile_of  # noqa: PLC0415
        original = _base_object(scene, base)
        cut = [_groove_fields(k, g) for k, g in enumerate(grooves)]
        labels = [g["label"] for g in cut]
        if len(set(labels)) != len(labels):
            raise GrooveError(f"two grooves share a label: {', '.join(labels)}")
        if cut:
            profile = profile_of(original)
            for g in cut:
                profile = groove_profile(profile, g["face"], g["width"], g["depth"], g["offset"], g["label"])
            built = BasePrism.from_profile(scene, profile, n=float(original.refIndex))
            if original.design_paths():
                built.set_design_paths(original.design_paths())
        else:
            built = original
        Glass.__init__(self, scene, json_obj=None)
        own = {k: self.__dict__[k] for k in _NOT_TAKEN if k in self.__dict__}
        for k, v in built.__dict__.items():
            if k not in _NOT_TAKEN:
                self.__dict__[k] = copy.deepcopy(v)
        self.__dict__.update(own)
        self.__dict__.pop("_curve_cache", None)
        if not cut and original.design_paths():
            self._design_paths = original.design_paths()
        self.base_recipe = base["recipe"]
        self.grooves: List[Dict[str, Any]] = cut
        for g in cut:
            if g["finish"] != "polished":
                for lab in (g["label"], f"{g['label']}-a", f"{g['label']}-b"):
                    self.set_finish(lab, g["finish"])
        self.name = name if name is not None else original.name

    def places(self) -> Dict[str, Any]:
        """Its labelled faces (`BasePrism.face_places`): its base's, the groove's floor and walls. A name two faces
        share (the two pieces of the face a groove was cut into) is left out: it would name either."""
        names = [row[1].lower() for row in self._edge_roles]
        return {k: v for k, v in self.face_places().items() if names.count(k) == 1}


__all__ = ["GROOVE_FINISHES", "GrooveError", "MilledGlass", "groove_profile"]
