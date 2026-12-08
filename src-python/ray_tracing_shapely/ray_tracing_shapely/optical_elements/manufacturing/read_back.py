"""
Python-specific module: a part read back from its drawing (C-DRW-07)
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
READ_BACK -- the glass a toolmaker would cut from drawing.json, against the design
===============================================================================
A drawing is right when a part cut to it works as the design. `read_back`
rebuilds the part from what the drawing says, face by face, and measures it
against the design the drawing was made from (its own profile.json):

- **a sphere, conic or even asphere** crossing the axis of a revolved part:
  its prescription in mm (unsigned, as a drawing gives it) placed at the
  vertex on the axis and signed by the face's own sag;
- **a table**: a Hermite spline through its points with their normals, in
  the drawing's frame, on both sides of the axis;
- **a straight span** (plane, cylinder, cone) is the profile's line, exactly.

Each face read back is measured at ``check_points`` points of the design's
face (a table's at its points and three between each): the distance to the read-back curve and the angle between the
normals, within the prescription's own budget (an export's sag and slope
tolerance, a table's budget; 1 µm and 200 µrad otherwise, C-MFG-05). A face
outside its budget, or one the drawing does not place (an asphere off the
axis, an extruded part's asphere: the drawing gives no vertex or axis), is
refused. The glass read back is a `BasePrism` with the design's index, ready
to be traced beside the design.

The design element gives the read-back its full section (the drawing's
profile is the half-section) and its straight spans; every optical face is
taken from the drawing. Free-form parts (NURBS, Forbes) are read back in
3D, not here.
===============================================================================
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np

from .drawing_spec import DrawingError, _span_samples, read_drawing, revolve_axis_of

SAG_UM = 1.0             # C-MFG-05's defaults, where a prescription names no budget
SLOPE_URAD = 200.0
AXIAL_KINDS = ("sphere", "conic", "asphere")
LINE_KINDS = ("plane", "cylinder", "cone")


@dataclass
class ReadBack:
    """The part read back from its drawing.

    Attributes:
        glass: The glass a toolmaker would cut (a `BasePrism`, the design's index), ready to trace.
        faces: Per optical face: its kind, how it was read back, the budget and what it misses the design by.
        ok: Every face read back within its budget.
    """

    glass: Any
    faces: List[Dict[str, Any]] = field(default_factory=list)
    ok: bool = True

    def as_dict(self) -> Dict[str, Any]:
        return {"contract": "C-DRW-07", "ok": self.ok, "faces": self.faces}


def _budget(pr: Dict[str, Any], data: Optional[Dict[str, Any]]) -> Tuple[float, float]:
    b = (data or {}).get("budget") or ((pr.get("residual") or {}).get("tolerance")) or {}
    return float(b.get("sag_um", SAG_UM)), float(b.get("slope_urad", SLOPE_URAD))


def _from_frame(Z: np.ndarray, profile: Dict[str, Any], k: float, vector: bool = False) -> np.ndarray:
    """The inverse of `section_frame`: (z, r) in mm about the axis, or the section's (x, y), to design units."""
    axis = revolve_axis_of(profile)
    Z = np.asarray(Z, dtype=float) / (1.0 if vector else k)
    if axis is None:
        return Z
    point, d = axis
    left = np.array([-d[1], d[0]])
    out = Z[:, :1] * d + Z[:, 1:2] * left
    return out if vector else out + point


def _axial(pr: Dict[str, Any], design: np.ndarray, profile: Dict[str, Any], k: float, label: str
           ) -> Dict[str, Any]:
    """A sphere, conic or asphere of the drawing as an asphere descriptor in design units, at the face's vertex
    on the axis and signed by the face's own sag (the drawing's radius is unsigned)."""
    axis = revolve_axis_of(profile)
    if axis is None:
        raise DrawingError(f"face {label}: a {pr['kind']} on an extruded part has no vertex or axis on the drawing; "
                           "it cannot be read back (give it as a table)")
    point, d = axis
    left = np.array([-d[1], d[0]])
    r = (design - point) @ left
    if np.abs(r).min() > 1e-9 * max(1.0, np.abs(r).max()):
        raise DrawingError(f"face {label}: a {pr['kind']} that does not cross the axis; the drawing gives no vertex "
                           "or axis for it, so it cannot be read back (give it as a table)")
    i0, i1 = int(np.argmin(np.abs(r))), int(np.argmax(np.abs(r)))
    vertex = design[i0]
    t_rim = float((design[i1] - vertex) @ d)
    R = pr.get("radius_mm")
    K = float(pr.get("conic", 0.0))
    coeffs = [float(a) for a in pr.get("coefficients") or []]
    s = abs(float(r[i1])) * k
    c = 0.0 if R is None else 1.0 / float(R)
    z_mm = c * s * s / (1.0 + math.sqrt(max(0.0, 1.0 - (1.0 + K) * c * c * s * s)))
    z_mm += sum(a * s ** (2 * i) for i, a in enumerate(coeffs, start=1))
    sign = -1.0 if (t_rim * z_mm < 0.0) else 1.0
    return {"type": "asphere", "vertex": [float(vertex[0]), float(vertex[1])], "axis": [float(d[0]), float(d[1])],
            "radius": None if R is None else sign * float(R) / k, "conic": K,
            "coefficients": [sign * a * k ** (2 * i - 1) for i, a in enumerate(coeffs, start=1)]}


def _spline(points: np.ndarray, normals: np.ndarray) -> Dict[str, Any]:
    """A Hermite spline through ``points`` (design units) with tangents square to ``normals``, along the points."""
    T = np.stack([normals[:, 1], -normals[:, 0]], axis=1)
    chord = np.gradient(points, axis=0)
    T = T * np.sign(np.sum(T * chord, axis=1))[:, None]
    seg = np.linalg.norm(np.diff(points, axis=0), axis=1)
    h = np.concatenate([[seg[0]], 0.5 * (seg[:-1] + seg[1:]), [seg[-1]]])   # tangent length: the local spacing
    return {"type": "spline", "points": points.tolist(), "tangents": (T * h[:, None]).tolist()}


def _measure(desc: Dict[str, Any], start, end, P: np.ndarray, N: np.ndarray) -> Tuple[float, float]:
    """The design's points and normals against the read-back curve: the largest distance (design units) and
    normal angle (rad)."""
    from ...core.glass_curves import curve_from_descriptor  # noqa: PLC0415
    curve = curve_from_descriptor(desc, tuple(start), tuple(end))
    dist = ang = 0.0
    for p, n in zip(P, N):
        dd, u = curve.nearest((float(p[0]), float(p[1])))
        m = curve.left_normal(u)
        dist = max(dist, dd)
        ang = max(ang, math.atan2(abs(m[0] * n[1] - m[1] * n[0]), abs(m[0] * n[0] + m[1] * n[1])))
    return dist, ang


def read_back(drawing_path: Union[str, Path], element: Any, scene: Any = None, *, check_points: int = 201,
              n: Optional[float] = None) -> ReadBack:
    """The part a toolmaker would cut from ``drawing.json``, measured against the design (C-DRW-07).

    Args:
        drawing_path: The drawing.
        element: The design the drawing was made from: it gives the full section and the straight spans.
        scene: The scene the glass read back is made in (a new one by default).
        check_points: Points of each design face measured against its read-back.
        n: The read-back glass's index (the design's by default).

    Raises:
        DrawingError: The drawing does not place a face, a face is not found in the element, or a face read back
            misses the design by more than its budget (the faces' measures are in the message).
    """
    from ...core.scene import Scene  # noqa: PLC0415
    from ..prisms.base_prism import BasePrism  # noqa: PLC0415
    from .perturb import profile_of, replace_faces  # noqa: PLC0415

    drawing_path = Path(drawing_path)
    d = read_drawing(drawing_path)
    if (d["geometry"].get("generator") or {}).get("kind") == "freeform":
        raise DrawingError("a free-form part is read back in 3D (its nets through the bridge), not by read_back")
    profile = json.loads((drawing_path.parent / d["geometry"]["profile"]["path"]).read_text(encoding="utf-8"))
    k = float(d["geometry"]["scale"]["mm_per_unit"])
    full = profile_of(element)
    spans = {sp["short_label"]: sp for sp in profile["spans"] if sp.get("short_label")}
    changes: Dict[int, Tuple[Any, Any, Dict[str, Any]]] = {}
    faces: List[Dict[str, Any]] = []
    checks = []
    for s in d["surfaces"]:
        label, pr = s["label"], s["prescription"]
        kind = pr["kind"]
        data = None
        if "file" in pr:
            data = json.loads((drawing_path.parent / pr["file"]["path"]).read_text(encoding="utf-8"))
        sag_um, slope_urad = _budget(pr, data)
        row: Dict[str, Any] = {"label": label, "kind": kind, "sag_budget_um": sag_um, "slope_budget_urad": slope_urad}
        hits = [j for j, sp in enumerate(full["spans"]) if sp.get("short_label") == label]
        if not hits:
            raise DrawingError(f"face {label} of the drawing is not in the element: is it the drawing's design?")
        if kind in LINE_KINDS:
            row.update(read_back="the profile's straight span, exactly", max_distance_um=0.0, max_angle_urad=0.0,
                       ok=True)
            faces.append(row)
            continue
        count = check_points
        if data is not None and "points_mm" in data:  # a table is checked between its points too: 3 between each
            count = max(count, 4 * (len(data["points_mm"]) - 1) + 1)
        P, N = _span_samples(profile, spans[label], count)
        if kind in AXIAL_KINDS:
            desc = _axial(pr, P, profile, k, label)
            from ...core.glass_curves import AsphereCurve  # noqa: PLC0415
            for j in hits:
                sp = full["spans"][j]
                a = np.asarray(desc["axis"])
                left, v = np.array([-a[1], a[0]]), np.asarray(desc["vertex"])
                ends = [float((np.asarray(full["points"][i]) - v) @ left) for i in (sp["index_start"],
                                                                                      sp["index_end"] - 1)]
                c = AsphereCurve(tuple(desc["vertex"]), tuple(desc["axis"]), desc["radius"], desc["conic"],
                                 desc["coefficients"], min(ends), max(ends))
                changes[j] = (c.point(ends[0]), c.point(ends[1]), dict(desc))
            how = "placed at its vertex on the axis, signed by the face's sag"
        elif kind == "table":
            Q = _from_frame(np.asarray(data["points_mm"]), profile, k)
            M = _from_frame(np.asarray(data["normals"]), profile, k, vector=True)
            M = M / np.linalg.norm(M, axis=1)[:, None]
            copies = [(Q, M)]
            axis = revolve_axis_of(profile)
            side = None
            if axis is not None:                      # the other side of the axis: r -> -r
                point, dd = axis
                left = np.array([-dd[1], dd[0]])
                side = lambda X: (X - point) @ left  # noqa: E731
                flip = lambda X, vec: X - 2.0 * (((X - (0 if vec else point)) @ left)[:, None]) * left  # noqa: E731
                Qf, Mf = flip(Q, False), flip(M, True)
                copies.append((Qf, Mf))
                if abs(side(Q[-1:])[0]) < abs(side(Q[:1])[0]):       # the half from the axis outwards
                    Q, M, Qf, Mf = Q[::-1], M[::-1], Qf[::-1], Mf[::-1]
                whole = (np.concatenate([Qf[::-1], Q[1:]]), np.concatenate([Mf[::-1], M[1:]]))
            for j in hits:
                sp = full["spans"][j]
                a_, b_ = (np.asarray(full["points"][i]) for i in (sp["index_start"], sp["index_end"] - 1))
                if side is not None and side(a_[None])[0] * side(b_[None])[0] < 0.0:
                    Qc, Mc = whole                    # one span across the axis: both halves, joined on it
                else:
                    Qc, Mc = min(copies, key=lambda c: min(
                        np.linalg.norm(c[0][0] - a_) + np.linalg.norm(c[0][-1] - b_),
                        np.linalg.norm(c[0][-1] - a_) + np.linalg.norm(c[0][0] - b_)))
                if np.linalg.norm(Qc[-1] - a_) < np.linalg.norm(Qc[0] - a_):
                    Qc, Mc = Qc[::-1], Mc[::-1]
                changes[j] = (Qc[0], Qc[-1], _spline(Qc, Mc))
            desc = _spline(Q, M)
            how = f"a Hermite spline through its {len(Q)} points and normals"
        else:
            raise DrawingError(f"face {label}: a {kind} prescription is not read back in 2D (free-form, through "
                               "the bridge)")
        if kind == "table":
            dist, ang = _measure(desc, desc["points"][0], desc["points"][-1], P, N)
        else:
            from ...core.glass_curves import AsphereCurve  # noqa: PLC0415
            a = np.asarray(desc["axis"])
            left, v = np.array([-a[1], a[0]]), np.asarray(desc["vertex"])
            sr = (P - v) @ left
            c = AsphereCurve(tuple(desc["vertex"]), tuple(desc["axis"]), desc["radius"], desc["conic"],
                             desc["coefficients"], float(sr[0]), float(sr[-1]))
            dist, ang = _measure(desc, c.start, c.end, P, N)
        row.update(read_back=how, max_distance_um=1e3 * k * dist, max_angle_urad=1e6 * ang)
        row["ok"] = bool(row["max_distance_um"] <= sag_um and row["max_angle_urad"] <= slope_urad)
        faces.append(row)
        checks.append(row)
    try:
        replace_faces(full, changes)
        glass = BasePrism.from_profile(scene if scene is not None else Scene(), full,
                                       n=float(n if n is not None else getattr(element, "refIndex", 1.5)),
                                       normal_tol=1e-4, sag_tol=1e-6)
    except Exception as exc:                       # a ManufacturingError or a curve that does not close
        raise DrawingError(f"the faces read back do not make a glass: {exc}") from None
    glass.name = f"{d['part']['name']} (read back)"
    out = ReadBack(glass, faces, all(f["ok"] for f in faces))
    if not out.ok:
        raise DrawingError("the part read back from the drawing is not the design (C-DRW-07): " + "; ".join(
            f"{f['label']} misses by {f['max_distance_um']:.3g} µm, {f['max_angle_urad']:.3g} µrad (budget "
            f"{f['sag_budget_um']:g} µm, {f['slope_budget_urad']:g} µrad)" for f in faces if not f["ok"]))
    return out


__all__ = ["AXIAL_KINDS", "LINE_KINDS", "ReadBack", "read_back"]
