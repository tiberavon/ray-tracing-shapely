"""
Python-specific module: a moulded element's faces perturbed as its tolerances say, as a new glass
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
Perturbations (`manufacturability`, `C-MFG-10`)
===============================================================================
A tolerance becomes an optical error when it is applied to the design. This
module applies the traced modes of `tolerances.MODES` to a glass with a
revolve axis, on its profile (`export_profile`), and rebuilds the glass
(`BasePrism.from_profile`). The original is not touched. A moved face's
curve descriptor is changed exactly, and its samples and normals are taken
again from the new curve.

The optical faces are the curved spans, in outline order; each has a
**vertex** (where the axis crosses it), the outward normal there, and its
vertex radius (a parabola fitted to the samples within a fifth of the face's
half-width of the vertex). The modes:

- ``each_face_scale``: one face's sag divided by 1 + v along its vertex
  normal, at every height. Its vertex radius becomes R(1 + v), its aperture
  is kept (a mould insert's radius changes, not the part's diameter); a
  circle becomes the conic with that radius and K = (1 + v)² - 1, a conic's
  1 + K is multiplied by (1 + v)²;
- ``both_faces_scale``: both faces' sags scaled by the same 1 + v (springing,
  uniform shrinkage; Schaub section 4.4.1);
- ``face_shift``: one face moved by v along its outward normal at the vertex
  (the centre thickness grows by v);
- ``face_decenter``: one face moved by v across the axis (towards the axis
  direction's left);
- ``face_wedge``: one face turned by v degrees about its vertex,
  counter-clockwise;
- ``index_shift``: the index changed by v.

The straight spans between faces (a lens's edge) follow their neighbours'
end points; two faces with no straight span between them are refused. The
other modes are not traced here, each for a stated reason (`NOT_TRACED`).
===============================================================================
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .sourced import ManufacturingError

XY = Tuple[float, float]

#: The modes applied to a glass here, and what ``value`` means for each.
TRACED_MODES: Dict[str, str] = {
    "each_face_scale": "one face's sag divided by 1 + value: its vertex radius times 1 + value (a fraction)",
    "both_faces_scale": "both faces' sags divided by 1 + value (a fraction)",
    "face_shift": "one face moved along its outward normal at the vertex (scene units)",
    "face_decenter": "one face moved across the axis (scene units)",
    "face_wedge": "one face turned about its vertex (degrees, counter-clockwise)",
    "index_shift": "the refractive index changed (absolute)",
}

#: Why the other modes are not traced as perturbations of the section.
NOT_TRACED: Dict[str, str] = {
    "derived": "a consequence of the other tolerances (the focal length follows the radii, thickness and index)",
    "aperture_edge": "the diameter moves the edge, not a face the light crosses inside the clear aperture",
    "slope_field": "a form or irregularity field needs a surface error model (fringes to slopes), not yet given",
    "scatter": "roughness scatters; a geometric trace has no scatter model",
    "cosmetic": "a cosmetic grade is inspected, not traced",
    "groove_depth": "a diffractive groove's depth changes its efficiency, which a geometric trace does not have",
    "dispersion": "the trace is at one wavelength",
    "repeatability": "part-to-part variation, already what the Monte Carlo draws",
    "element_decenter": "a whole element's move belongs to the lens it sits in (the Optiland bridge's lens "
                        "tolerancing), not to one glass's section",
    "element_tilt": "a whole element's tilt belongs to the lens it sits in (the Optiland bridge's lens tolerancing)",
    "inhomogeneity": "an index varying through the blank needs a gradient model, not given",
}

#: The share of a face's half-width, about its vertex, its vertex radius is fitted on.
VERTEX_FIT_SHARE = 0.2


@dataclass(frozen=True)
class Face:
    """One optical face of a glass with an axis.

    Attributes:
        span: The span's index in the profile (and the outline).
        name: Its label (``"N"``).
        vertex: Where the axis crosses it.
        outward: The outward normal there.
        radius: The vertex radius in scene units, positive when the centre of curvature is inside the
            glass (a convex face); None for a flat one.
        half_width: Its largest distance from the axis.
    """

    span: int
    name: str
    vertex: XY
    outward: XY
    radius: Optional[float]
    half_width: float

    def as_dict(self) -> Dict[str, Any]:
        return {"span": self.span, "name": self.name, "vertex": list(self.vertex), "outward": list(self.outward),
                "radius": self.radius, "half_width": self.half_width}


@dataclass(frozen=True)
class Perturbation:
    """One mode at one value: ``face`` names the face (its label or index among the faces); None for
    the element-wide modes (``both_faces_scale``, ``index_shift``)."""

    mode: str
    value: float
    face: Any = None

    def __post_init__(self) -> None:
        if self.mode not in TRACED_MODES:
            why = NOT_TRACED.get(self.mode)
            raise ManufacturingError(f"mode {self.mode!r} is not traced" + (f": {why}" if why else
                                     f"; the traced modes: {', '.join(TRACED_MODES)}"))
        if not math.isfinite(float(self.value)):
            raise ManufacturingError(f"{self.mode}: the value must be finite, got {self.value!r}")
        if self.mode in ("both_faces_scale", "index_shift") and self.face is not None:
            raise ManufacturingError(f"{self.mode} acts on the whole element: give no face")
        if self.mode not in ("both_faces_scale", "index_shift") and self.face is None:
            raise ManufacturingError(f"{self.mode} acts on one face: name it")


def _axis(element: Any, axis: Any) -> Tuple[np.ndarray, np.ndarray]:
    from ..generators import Revolve, generator_of  # noqa: PLC0415
    if axis is None:
        g = generator_of(element)
        if not isinstance(g, Revolve):
            raise ManufacturingError(f"{getattr(element, 'name', element)!r} declares no revolve axis: declare one "
                                     "(generators.declare(element, Revolve(point, direction))) or pass axis=")
        point, direction = g.point, g.direction
    else:
        point, direction = axis
    d = np.asarray(direction, float)
    return np.asarray(point, float), d / np.linalg.norm(d)


def profile_of(element: Any) -> Dict[str, Any]:
    """The element's profile (`export_profile`), symmetry ``free``: its spans as they are."""
    from ..prisms.profile_export import export_profile  # noqa: PLC0415
    return export_profile(element, symmetry={"kind": "free"}, physical_params={}, numerical_params={})


def _samples(profile: Dict[str, Any], i: int) -> np.ndarray:
    span = profile["spans"][i]
    curve = span.get("curve") or {}
    if curve.get("type") == "spline":
        return np.asarray(curve["points"], float)
    return np.asarray(profile["points"][span["index_start"]:span["index_end"]], float)


def _cross_axis(pts: np.ndarray, p0: np.ndarray, d: np.ndarray) -> Optional[np.ndarray]:
    """Where the polyline crosses the axis line, or None."""
    left = np.array([-d[1], d[0]])
    s = (pts - p0) @ left
    for k in range(len(pts) - 1):
        a, b = s[k], s[k + 1]
        if a == 0.0:
            return pts[k]
        if a * b < 0.0:
            t = a / (a - b)
            return pts[k] + t * (pts[k + 1] - pts[k])
    return pts[-1] if s[-1] == 0.0 else None


def faces_of(element: Any, *, axis: Any = None, profile: Optional[Dict[str, Any]] = None) -> List[Face]:
    """The element's optical faces: its curved spans that the axis crosses, in outline order.

    Raises:
        ManufacturingError: no revolve axis, or no face the axis crosses.
    """
    p0, d = _axis(element, axis)
    prof = profile if profile is not None else profile_of(element)
    left = np.array([-d[1], d[0]])
    out: List[Face] = []
    for i, span in enumerate(prof["spans"]):
        if (span.get("curve") or {"type": "line"}).get("type") == "line":
            continue
        pts = _samples(prof, i)
        v = _cross_axis(pts, p0, d)
        if v is None:
            continue
        idx = range(span["index_start"], span["index_end"])
        normals = np.asarray([prof["normals"][k] for k in idx], float)
        samples = np.asarray([prof["points"][k] for k in idx], float)
        nv = normals[int(np.argmin(np.linalg.norm(samples - v, axis=1)))]
        nv = nv / np.linalg.norm(nv)
        s = (pts - v) @ left
        z = (pts - v) @ nv                          # along the outward normal: a convex face bends inward (z < 0)
        half = float(np.abs(s).max())
        near = np.abs(s) <= max(VERTEX_FIT_SHARE * half, 1e-12)
        radius: Optional[float] = None
        if near.sum() >= 3:
            q2 = float(np.polyfit(s[near], z[near], 2)[0])
            if abs(q2) > 1e-12:
                radius = -1.0 / (2.0 * q2)          # z = -s²/(2R): positive R for a convex face
        out.append(Face(i, str(span.get("short_label") or f"span {i}"), (float(v[0]), float(v[1])),
                        (float(nv[0]), float(nv[1])), radius, half))
    if not out:
        raise ManufacturingError(f"{getattr(element, 'name', element)!r}: no curved face crosses the axis")
    return out


def _face(faces: Sequence[Face], key: Any) -> Face:
    for k, f in enumerate(faces):
        if key == f.name or (isinstance(key, int) and not isinstance(key, bool) and key in (k, k - len(faces))):
            return f
    raise ManufacturingError(f"no face {key!r}; the faces: {', '.join(f.name for f in faces)} (or 0..{len(faces) - 1})")


class _Map:
    """A face's change: p -> v + R(scale) applied to p - v, plus a shift; or, for a sag scale, the
    component along the vertex normal divided by ``sag``."""

    def __init__(self, about: np.ndarray, *, angle_deg: float = 0.0, shift: Any = (0.0, 0.0),
                 sag: float = 1.0, normal: Any = (0.0, 1.0)) -> None:
        c, s = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
        n = np.asarray(normal, float) / np.linalg.norm(normal)
        P = np.outer(n, n)
        self.linear = (np.eye(2) - P + P / sag) @ np.array([[c, -s], [s, c]])
        self.about, self.shift, self.sag, self.angle, self.normal = about, np.asarray(shift, float), sag, angle_deg, n

    def point(self, p: Sequence[float]) -> List[float]:
        q = self.about + self.linear @ (np.asarray(p, float) - self.about) + self.shift
        return [float(q[0]), float(q[1])]

    def direction(self, t: Sequence[float]) -> List[float]:
        q = self.linear @ np.asarray(t, float)
        q = q / np.linalg.norm(q)
        return [float(q[0]), float(q[1])]


def _axial(desc: Dict[str, Any], m: _Map, what: str) -> None:
    axis = np.asarray(desc["axis"], float)
    if abs(axis[0] * m.normal[1] - axis[1] * m.normal[0]) > 1e-6 * np.linalg.norm(axis):
        raise ManufacturingError(f"{what}: its axis is not the face's normal at the vertex, so its sag cannot be "
                                 "scaled along it")


def _descriptor(curve: Dict[str, Any], vertex: np.ndarray, m: _Map, what: str) -> Dict[str, Any]:
    """The face's curve descriptor after the change (a circle as the conic it is: no outline
    edge is built from a circle's descriptor)."""
    kind = curve.get("type")
    d = copy.deepcopy(curve)
    if kind == "circle":
        to_c = np.asarray(curve["center"], float) - vertex
        r = float(np.linalg.norm(to_c))
        d = {"type": "conic", "vertex": [float(vertex[0]), float(vertex[1])], "axis": list(to_c / r), "radius": r,
             "conic": 0.0}
        kind = "conic"
    if kind == "spline":
        d["points"] = [m.point(p) for p in curve["points"]]
        d["tangents"] = [m.direction(t) for t in curve["tangents"]]
        return d
    if kind in ("conic", "asphere"):
        if m.sag != 1.0:
            _axial(d, m, what)
            k1 = (1.0 + float(d.get("conic", 0.0))) * m.sag * m.sag
            if d.get("radius") is not None:
                d["radius"] = float(d["radius"]) * m.sag
            d["conic"] = k1 - 1.0
            if kind == "asphere":
                d["coefficients"] = [float(a) / m.sag for a in d.get("coefficients", [])]
        d["vertex"] = m.point(d["vertex"])
        d["axis"] = m.direction(d["axis"])
        return d
    raise ManufacturingError(f"{what}: a {kind!r} face cannot be perturbed (spline, circle, conic and asphere "
                             "faces can)")


def _is_line(span: Dict[str, Any]) -> bool:
    return (span.get("curve") or {"type": "line"}).get("type") == "line"


def _resample(prof: Dict[str, Any], i: int, start: List[float], end: List[float], desc: Dict[str, Any]) -> None:
    from ...core.glass_spans import glass_spans  # noqa: PLC0415
    span = prof["spans"][i]
    count = span["index_end"] - span["index_start"]
    try:
        g = glass_spans([{"x": start[0], "y": start[1], "arc": False, "curve": desc},
                         {"x": end[0], "y": end[1], "arc": False}])[0]
        pts = g.samples(count)
        normals = [g.outward_normal_at(p) for p in pts]
    except (ValueError, NotImplementedError) as exc:
        raise ManufacturingError(f"face {span.get('short_label')!r}: the changed curve is not valid: {exc}") from None
    for j, (p, n) in enumerate(zip(pts, normals)):
        prof["points"][span["index_start"] + j] = [float(p[0]), float(p[1])]
        prof["normals"][span["index_start"] + j] = [float(n[0]), float(n[1])]
    span["curve"] = g.curve


def replace_faces(prof: Dict[str, Any], changes: Dict[int, Tuple[Sequence[float], Sequence[float], Dict[str, Any]]]) -> None:
    """Give spans new curves, in place: {span index: (start, end, curve descriptor)}. Each span's samples and
    normals are taken from its new curve; the straight spans next to it take its end points.

    Raises:
        ManufacturingError: a changed span with no straight span next to it, a curve that is not valid, or a
            straight span closed up to a point.
    """
    spans = prof["spans"]
    n = len(spans)
    for i in sorted(changes):
        start, end, desc = changes[i]
        for j in ((i - 1) % n, (i + 1) % n):
            if not _is_line(spans[j]):
                raise ManufacturingError(f"faces {spans[i].get('short_label')!r} and {spans[j].get('short_label')!r} "
                                         "meet with no straight span between them: a moved face would open the "
                                         "outline")
        _resample(prof, i, list(start), list(end), desc)
        prof["points"][spans[(i - 1) % n]["index_end"] - 1] = [float(start[0]), float(start[1])]
        prof["points"][spans[(i + 1) % n]["index_start"]] = [float(end[0]), float(end[1])]
    for span in spans:
        if _is_line(span):
            a = prof["points"][span["index_start"]]
            b = prof["points"][span["index_end"] - 1]
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            if length == 0.0:
                raise ManufacturingError(f"span {span.get('short_label')!r} closed up to a point")
            for k in range(span["index_start"], span["index_end"]):
                prof["normals"][k] = [dy / length, -dx / length]


def perturbed_profile(profile: Dict[str, Any], faces: Sequence[Face], perturbations: Sequence[Perturbation],
                      axis_direction: Sequence[float]) -> Tuple[Dict[str, Any], float]:
    """The profile with the perturbations applied, in order, and the index change they add up to."""
    prof = copy.deepcopy(profile)
    spans = prof["spans"]
    d = np.asarray(axis_direction, float)
    d = d / np.linalg.norm(d)
    left = np.array([-d[1], d[0]])
    dn = 0.0
    state = {f.span: {"vertex": np.asarray(f.vertex, float), "outward": np.asarray(f.outward, float),
                      "curve": copy.deepcopy(spans[f.span]["curve"]),
                      "start": list(prof["points"][spans[f.span]["index_start"]]),
                      "end": list(prof["points"][spans[f.span]["index_end"] - 1])} for f in faces}
    moved: List[int] = []
    for p in perturbations:
        v = float(p.value)
        if p.mode == "index_shift":
            dn += v
            continue
        targets = list(faces) if p.mode == "both_faces_scale" else [_face(faces, p.face)]
        for f in targets:
            st = state[f.span]
            vertex, outward = st["vertex"], st["outward"]
            if p.mode in ("each_face_scale", "both_faces_scale"):
                if not 1.0 + v > 0:
                    raise ManufacturingError(f"{p.mode} {v:g}: the scale 1 + value must be positive")
                m = _Map(vertex, sag=1.0 + v, normal=outward)
            elif p.mode == "face_shift":
                m = _Map(vertex, shift=v * outward)
            elif p.mode == "face_decenter":
                m = _Map(vertex, shift=v * left)
            else:
                m = _Map(vertex, angle_deg=v)
            st["curve"] = _descriptor(st["curve"], vertex, m, f"face {f.name!r}")
            st["start"], st["end"] = m.point(st["start"]), m.point(st["end"])
            st["vertex"] = np.asarray(m.point(vertex), float)
            st["outward"] = np.asarray(m.direction(outward), float) if m.sag == 1.0 else outward
            moved.append(f.span)
    replace_faces(prof, {i: (state[i]["start"], state[i]["end"], state[i]["curve"]) for i in set(moved)})
    return prof, dn


@dataclass(frozen=True)
class ToleranceAxis:
    """One tolerance applied in one mode to one face (or the element): drawn between -limit and +limit.

    Attributes:
        entry: The tolerance's name in its set (``radius``).
        mode: The traced mode.
        face: The face's name, or None for the element.
        limit: The ± limit in the mode's units (`TRACED_MODES`).
        cell: The table's cell (``"±0.5"``) and its unit, as printed.
        how: How the cell became the limit.
    """

    entry: str
    mode: str
    face: Optional[str]
    limit: float
    cell: str
    how: str

    @property
    def label(self) -> str:
        return f"{self.entry} ({self.mode}" + (f", {self.face})" if self.face else ")")

    def at(self, value: float) -> Perturbation:
        return Perturbation(self.mode, value, self.face)

    def as_dict(self) -> Dict[str, Any]:
        return {"entry": self.entry, "mode": self.mode, "face": self.face, "limit": self.limit, "cell": self.cell,
                "how": self.how, "label": self.label}


_LENGTH_MM = {"mm": 1.0, "µm": 1e-3, "um": 1e-3, "nm": 1e-6}
_ANGLE_DEG = {"deg": 1.0, "°": 1.0, "arcmin": 1.0 / 60.0, "arcsec": 1.0 / 3600.0}


def tolerance_axes(tset: Any, faces: Sequence[Face], mm_per_unit: float, *, end: str = "loose",
                   radius: str = "each", shift_face: Any = -1) -> Tuple[List[ToleranceAxis], List[Tuple[str, str]]]:
    """A tolerance set's entries as the axes a Monte Carlo draws, and those not traced with the reason.

    Args:
        tset: A `tolerances.ToleranceSet`.
        faces: The element's faces (`faces_of`).
        mm_per_unit: The design's scale (`PhysicalScale.mm_per_unit`): a length tolerance in mm becomes
            scene units.
        end: For a span (``±3–5``), its ``"loose"`` or ``"tight"`` end.
        radius: ``"each"`` (each face's radius drawn on its own) or ``"both"`` (both faces scaled together,
            as springing does): a radius tolerance is one or the other in a draw, not both.
        shift_face: The face a thickness tolerance moves (default the last).

    Raises:
        ManufacturingError: a bad ``radius`` or ``end``, a scale that is not positive, a face without a
            vertex radius for an absolute radius tolerance, or a unit the mode cannot take.
    """
    if radius not in ("each", "both"):
        raise ManufacturingError(f"radius is 'each' or 'both', got {radius!r}")
    if not (mm_per_unit > 0 and math.isfinite(mm_per_unit)):
        raise ManufacturingError(f"mm_per_unit must be positive, got {mm_per_unit!r}")
    axes: List[ToleranceAxis] = []
    skipped: List[Tuple[str, str]] = []
    for t in tset.entries:
        lim = t.limit(end)
        cell = f"{t.cell} {t.unit}"
        traced = [m for m in t.modes if m in TRACED_MODES]
        if lim is None or not traced:
            mode = t.modes[0] if t.modes else ""
            skipped.append((t.name, NOT_TRACED.get(mode, "a grade, not a number")))
            continue
        span = "" if t.kind not in ("plus_minus_range", "range") else f" ({end} end)"
        if "each_face_scale" in traced:
            mode = "each_face_scale" if radius == "each" else "both_faces_scale"
            targets = list(faces) if mode == "each_face_scale" else [None]
            for f in targets:
                if t.unit == "%":
                    axes.append(ToleranceAxis(t.name, mode, None if f is None else f.name, lim / 100.0, cell,
                                              f"±{lim:g} % of the radius{span}"))
                    continue
                if t.unit not in _LENGTH_MM:
                    raise ManufacturingError(f"{t.name}: a radius in {t.unit!r}; % or a length")
                r_faces = [f] if f is not None else list(faces)
                if any(g.radius is None for g in r_faces):
                    raise ManufacturingError(f"{t.name}: an absolute radius tolerance needs each face's vertex radius; "
                                             f"{', '.join(g.name for g in r_faces if g.radius is None)} is flat")
                r_mm = sum(abs(g.radius) for g in r_faces) / len(r_faces) * mm_per_unit
                frac = lim * _LENGTH_MM[t.unit] / r_mm
                axes.append(ToleranceAxis(t.name, mode, None if f is None else f.name, frac, cell,
                                          f"±{lim:g} {t.unit} on a vertex radius of {r_mm:.4g} mm"
                                          + (" (the faces' mean)" if f is None else "")))
            continue
        mode = traced[0]
        if mode in ("face_shift", "face_decenter"):
            if t.unit not in _LENGTH_MM:
                raise ManufacturingError(f"{t.name}: {mode} in {t.unit!r}; a length")
            units = lim * _LENGTH_MM[t.unit] / mm_per_unit
            targets = [_face(faces, shift_face)] if mode == "face_shift" else list(faces)
            for f in targets:
                axes.append(ToleranceAxis(t.name, mode, f.name, units, cell,
                                          f"±{lim:g} {t.unit} = ±{units:.4g} scene units{span}"
                                          + (" (the thickness moves this face)" if mode == "face_shift" else "")))
        elif mode == "face_wedge":
            if t.unit not in _ANGLE_DEG:
                raise ManufacturingError(f"{t.name}: a wedge in {t.unit!r}; deg or arcmin")
            deg = lim * _ANGLE_DEG[t.unit]
            for f in faces:
                axes.append(ToleranceAxis(t.name, mode, f.name, deg, cell, f"±{deg:.4g}°{span}"))
        elif mode == "index_shift":
            axes.append(ToleranceAxis(t.name, mode, None, lim, cell, f"±{lim:g} in n"))
    return axes, skipped


def perturb(element: Any, perturbations: Sequence[Perturbation], scene: Any, *, axis: Any = None,
            n: Optional[float] = None, name: Optional[str] = None,
            faces: Optional[Sequence[Face]] = None, profile: Optional[Dict[str, Any]] = None) -> Any:
    """A new glass: ``element`` with the perturbations applied (the element is not changed).

    Args:
        element: A glass with a revolve axis (declared, or ``axis``).
        perturbations: The modes and values, applied in order.
        scene: The scene the new glass is built in (it is not added).
        axis: (point, direction), when the element declares none.
        n: The nominal index (default: the element's ``refIndex``).
        name: The new glass's name (default: the element's).
        faces, profile: As `faces_of` and `profile_of` give them, to save recomputing them per draw.

    Raises:
        ManufacturingError: a mode not traced, a face not found, a face kind that cannot be moved, two
            faces with no straight span between them, or an outline the change makes invalid.
    """
    from ..prisms.base_prism import BasePrism  # noqa: PLC0415
    p0, d = _axis(element, axis)
    prof = profile if profile is not None else profile_of(element)
    fs = list(faces) if faces is not None else faces_of(element, axis=(p0, d), profile=prof)
    new, dn = perturbed_profile(prof, fs, perturbations, d)
    n0 = float(n if n is not None else getattr(element, "refIndex", float("nan")))
    if not math.isfinite(n0):
        raise ManufacturingError("no index: give n=")
    try:
        glass = BasePrism.from_profile(scene, new, n=n0 + dn, normal_tol=1e-4, sag_tol=1e-6)
    except ValueError as exc:
        raise ManufacturingError(f"the perturbed outline is not a valid glass: {exc}") from None
    glass.name = name if name is not None else getattr(element, "name", None)
    return glass


__all__ = ["NOT_TRACED", "TRACED_MODES", "VERTEX_FIT_SHARE", "Face", "Perturbation", "ToleranceAxis", "faces_of",
           "perturb", "perturbed_profile", "profile_of", "replace_faces", "tolerance_axes"]
