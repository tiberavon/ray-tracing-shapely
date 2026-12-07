"""
Python-specific module: process and environment errors of a moulded element, as a new glass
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
Process and environment errors (`manufacturability`, `C-MFG-04`)
===============================================================================
A tolerance is a range the moulder promises; a process or environment error
is a change the part goes through: it shrinks more or less than the mould
allowed for, it sinks where it cooled last, it takes up water, it warms up.
None of them needs a new law of optics. Each is one of three changes of the
glass, applied to its profile (`perturb.profile_of`) and rebuilt as a new
glass (`apply_process`); the design is not touched:

- ``scale``: every length times 1 + value, about a point (by default the
  outline's centroid, which lies on the axis of a revolved part). Shrink,
  swelling and thermal expansion are uniform scales. Faces keep their kind:
  a circle stays a circle of radius kR, a conic keeps K, an asphere's
  coefficient of s^2j is divided by k^(2j-1).
- ``index_shift``: the index changed by value.
- ``sink``: a face pulled inward, along its normal, by value times
  (1 - (s/a)^2)^2, where s is the distance along the face from the sink's
  centre and a the face's reach from it: deepest at the centre, zero, with
  zero slope, at the face's ends, which stay where they were. The face
  becomes a spline. The shape is an assumption (sink is deepest where the
  part cooled last and the skin at the edge held it); a measured scan
  replaces it (`insert_correction`).

The steps a designer names are built from these, each with the constants it
used, sourced (`Constant`, `KD1`):

- `shrink`: the part's shrink beyond the mould's allowance (a mould is cut
  oversize for the nominal shrink, Schaub section 4.3.2: "up to about 1 %"),
  the caller's number.
- `water_uptake`: a scale of the coefficient of moisture expansion times the
  water taken up (Table 4.1's absorption by default). Pfeffer section 2.4.3
  defines the coefficient (strain per unit mass fraction of water) and
  gives "about 0.5 %" for PMMA as an order of magnitude, without other
  values: `SWELLING_COEFFICIENT` is 0.5, assumed. If the water simply added
  its own volume the coefficient would be the specific gravity over 3 (0.40
  for PMMA, the same order). The index change water causes ("slight") is
  not modelled.
- `temperature_change`: n changed by dn/dT ΔT (Table 4.1, cited) and a
  scale of α ΔT. The expansion coefficient α is `EXPANSION_COEFFICIENT`,
  assumed (Pfeffer's Table 2.2 gives it per material, but its transcription
  is not yet checked against the printed page), or the caller's `Override`.
- `molded_glass_index`: a moulded glass's index below the maker's (Schaub
  section 5.7.1: 0.002 to 0.005).
- `sink`: a depth in mm on a named face; `sink_at_cooling_wall` centres it
  where the face is nearest the cooling wall (`geometry.cooling_wall`), the
  part's thickest wall, the last to solidify.

A step is linear in its amount (`ProcessStep.times`): that is what a
first-order prediction of its effect differentiates
(`analysis.process_effect`).

**Mould compensation** (`insert_correction`). Schaub section 4.3.2: mould,
measure, adjust the insert, mould again. A measured face (a scanned
meridian, `lenses.profile_scan`, brought into the design's frame by
`scan_to_design`) is compared with the design's spline face at its Hermite
points, along the outward normal; the correction is the opposite move of
each interior point, as sculpting edits (`analysis.sculpted_glass`) of the
insert's design.
===============================================================================
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .sourced import Constant, ManufacturingError, Override, resolve

XY = Tuple[float, float]

#: The changes a step is made of, and what ``value`` means for each.
PROCESS_MODES: Dict[str, str] = {
    "scale": "every length times 1 + value, about a point (a fraction; negative shrinks)",
    "index_shift": "the refractive index changed by value (absolute)",
    "sink": "a face pulled inward by value at the sink's centre (scene units), (1 - (s/a)^2)^2 around it",
}

#: Spline points a sunk face is given.
SINK_POINTS = 41

#: Pfeffer section 2.4.3's order of magnitude for PMMA's coefficient of moisture expansion.
SWELLING_COEFFICIENT = Constant(
    "swelling_coefficient", 0.5, "strain per unit mass fraction of water",
    "Pfeffer, Handbook of Plastic Optics, section 2.4.3: 'about 0.5 %' for PMMA, as an order of magnitude "
    "(read as 0.5 % strain per 1 % of water); other materials not given", "assumed")

#: A representative linear expansion coefficient of the amorphous optical polymers.
EXPANSION_COEFFICIENT = Constant(
    "expansion_coefficient", 70.0, "ppm/°C",
    "representative of the amorphous optical polymers (about 60 to 80 ppm/°C); Pfeffer's Table 2.2 gives it per "
    "material, its transcription not yet checked against the printed page", "assumed")

#: Schaub section 4.3.2: how much optical plastics shrink while moulded (the mould is cut oversize for it).
SHRINK_TYPICAL = Constant("shrink_typical", 0.01, "1",
                          "Schaub, Molded Optics, section 4.3.2: 'typically up to about 1%', nonuniform, varying with "
                          "the process settings", "cited")


@dataclass(frozen=True)
class ProcessError:
    """One change of the glass (`PROCESS_MODES`).

    Attributes:
        mode: ``scale``, ``index_shift`` or ``sink``.
        value: Its amount, as `PROCESS_MODES` says.
        face: For a sink, the face: a name, or an index into `perturb.faces_of`.
        at: For a sink, its centre (default: the face's vertex); for a scale, the fixed point (default:
            the outline's centroid).
        half_width: For a sink, the reach a along the face (default: to the farther end of the face).
    """

    mode: str
    value: float
    face: Any = None
    at: Optional[XY] = None
    half_width: Optional[float] = None

    def __post_init__(self) -> None:
        if self.mode not in PROCESS_MODES:
            raise ManufacturingError(f"process mode {self.mode!r} is not one of {', '.join(PROCESS_MODES)}")
        if not math.isfinite(float(self.value)):
            raise ManufacturingError(f"{self.mode}: the value must be a finite number, got {self.value!r}")
        if self.mode == "sink" and self.face is None:
            raise ManufacturingError("a sink names its face")
        if self.mode == "scale" and not 1.0 + float(self.value) > 0.0:
            raise ManufacturingError(f"scale {self.value:g}: 1 + value must be positive")
        if self.half_width is not None and not self.half_width > 0:
            raise ManufacturingError(f"a sink's half width must be positive, got {self.half_width!r}")

    def times(self, t: float) -> "ProcessError":
        return replace(self, value=float(self.value) * float(t))

    def as_dict(self) -> Dict[str, Any]:
        return {"mode": self.mode, "value": self.value, "face": self.face,
                "at": None if self.at is None else list(self.at), "half_width": self.half_width}


@dataclass(frozen=True)
class ProcessStep:
    """A named process or environment error: its changes and the constants they came from."""

    name: str
    errors: Tuple[ProcessError, ...]
    constants: Tuple[Constant, ...] = ()
    note: str = ""
    amount: float = 1.0

    def times(self, t: float) -> "ProcessStep":
        """The same step, its amount times ``t`` (every change is linear in it)."""
        return replace(self, errors=tuple(e.times(t) for e in self.errors), amount=self.amount * float(t))

    def describe(self) -> str:
        parts = []
        for e in self.errors:
            if e.mode == "scale":
                parts.append(f"lengths × {1.0 + e.value:.6g}")
            elif e.mode == "index_shift":
                parts.append(f"n {e.value:+.4g}")
            else:
                parts.append(f"sink {e.value:.4g} on {e.face}")
        return f"{self.name}: " + ", ".join(parts)

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "amount": self.amount, "errors": [e.as_dict() for e in self.errors],
                "constants": [c.as_dict() for c in self.constants], "note": self.note,
                "describe": self.describe()}


# --- the named steps ------------------------------------------------------------------------------


def shrink(fraction: float, *, source: str, at: Optional[XY] = None) -> ProcessStep:
    """The part shrinking by ``fraction`` beyond what the mould allowed for (0.002: 0.2 % smaller).

    Args:
        fraction: The shrink beyond the allowance; negative when the part comes out larger.
        source: Where the number comes from (a moulder's measurement, a mould-flow run).
        at: The fixed point (default: the outline's centroid).
    """
    c = resolve("shrink", None, "1", "", "assumed", Override(float(fraction), "1", source), owner="shrink")
    return ProcessStep("shrink", (ProcessError("scale", -float(fraction), at=at),), (c, SHRINK_TYPICAL),
                       "a uniform scale; the mould is cut oversize for the nominal shrink, so this is the "
                       "departure from it")


def water_uptake(material: Any, *, uptake_pct: Optional[Override] = None,
                 coefficient: Optional[Override] = None, at: Optional[XY] = None) -> ProcessStep:
    """The part swollen by the water it took up: a scale of coefficient × uptake.

    Args:
        material: A `MoldingMaterial` (its Table 4.1 water absorption, the range's high end, by default).
        uptake_pct: The uptake, in %, in place of the table's.
        coefficient: The coefficient of moisture expansion, in place of `SWELLING_COEFFICIENT`.
    """
    w = material.constant("water_absorption", uptake_pct)
    value = w.value.high if hasattr(w.value, "high") else float(w.value)
    w = replace(w, value=float(value))
    beta = SWELLING_COEFFICIENT if coefficient is None else resolve(
        "swelling_coefficient", None, SWELLING_COEFFICIENT.unit, "", "assumed", coefficient, owner=material.key)
    scale = float(beta.value) * w.value / 100.0
    return ProcessStep(f"water uptake ({material.key})", (ProcessError("scale", scale, at=at),), (w, beta),
                       "a uniform scale; the index change water causes is not modelled")


def temperature_change(material: Any, delta_T: float, *, expansion: Optional[Override] = None,
                       at: Optional[XY] = None) -> ProcessStep:
    """The part ``delta_T`` °C warmer: n changed by dn/dT ΔT and every length by α ΔT.

    Raises:
        ManufacturingError: a material whose dn/dT Table 4.1 leaves blank.
    """
    dn_dt = material.constant("dn_dt")
    alpha = EXPANSION_COEFFICIENT if expansion is None else resolve(
        "expansion_coefficient", None, EXPANSION_COEFFICIENT.unit, "", "assumed", expansion, owner=material.key)
    dT = float(delta_T)
    errors = (ProcessError("index_shift", float(dn_dt.value) * 1e-6 * dT),
              ProcessError("scale", float(alpha.value) * 1e-6 * dT, at=at))
    return ProcessStep(f"temperature {dT:+g} °C ({material.key})", errors, (dn_dt, alpha),
                       "uniform temperature; a gradient's stress and birefringence are not modelled")


def molded_glass_index(drop: Optional[float] = None) -> ProcessStep:
    """A moulded glass's index below the maker's: ``drop`` (default the middle of Schaub's 0.002-0.005)."""
    from .materials import MOLDED_GLASS_SHIFT  # noqa: PLC0415
    lo, hi = MOLDED_GLASS_SHIFT["n_d_drop"]
    if drop is None:
        c = Constant("n_d_drop", 0.5 * (lo + hi), "1", f"{MOLDED_GLASS_SHIFT['source']}: {lo} to {hi}", "cited")
    else:
        c = resolve("n_d_drop", None, "1", "", "assumed", Override(float(drop), "1", "the caller's"), owner="glass")
    return ProcessStep("moulded glass index", (ProcessError("index_shift", -float(c.value)),), (c,),
                       "the moulder's measured as-moulded index replaces it once known")


def _scale_mm(scale: Any) -> float:
    mm = getattr(scale, "mm_per_unit", scale)
    try:
        mm = float(mm)
    except (TypeError, ValueError):
        raise ManufacturingError(f"scale is a PhysicalScale or mm per unit, got {scale!r}") from None
    if not mm > 0:
        raise ManufacturingError(f"mm per unit must be positive, got {mm!r}")
    return mm


def sink(depth_mm: float, face: Any, scale: Any, *, source: str, mark: str = "override",
         at: Optional[XY] = None, half_width: Optional[float] = None) -> ProcessStep:
    """A sink of ``depth_mm`` on ``face``: deepest at ``at`` (default the face's vertex), zero at its ends.

    Args:
        scale: A `PhysicalScale` or mm per design unit.
        source, mark: Where the depth comes from, and its mark (`sourced.MARKS`).
    """
    mm = _scale_mm(scale)
    c = Constant("sink_depth", float(depth_mm), "mm", source, mark)
    return ProcessStep(f"sink {depth_mm:g} mm on {face}",
                       (ProcessError("sink", float(depth_mm) / mm, face=face, at=at, half_width=half_width),), (c,),
                       "the sink's shape (1 - (s/a)^2)^2 is assumed")


def sink_at_cooling_wall(element: Any, depth_mm: float, face: Any, scale: Any, *, source: str,
                         mark: str = "override", axis: Any = None) -> ProcessStep:
    """A sink on ``face`` centred where it is nearest the cooling wall's centre (`geometry.cooling_wall`).

    Args:
        scale: A `PhysicalScale` (the cooling wall needs one, `C-MFG-14`).
    """
    from .geometry import cooling_wall  # noqa: PLC0415
    from .perturb import _axis, profile_of  # noqa: PLC0415
    wall = cooling_wall(element, scale)
    prof = profile_of(element)
    f = _sink_face(element, prof, face, *_axis(element, axis))
    g, _, _ = _face_span(prof, f.span)
    q = g.point_at(float(np.clip(_nearest_fraction(g, np.asarray(wall.centre, float)), 0.0, 1.0)))
    step = sink(depth_mm, f.name, scale, source=source, mark=mark, at=(float(q[0]), float(q[1])))
    note = (f"{step.note}; centred nearest the cooling wall ({wall.wall_mm:.3g} mm, centre "
            f"({wall.centre[0]:.4g}, {wall.centre[1]:.4g}))")
    return replace(step, note=note)


# --- applying them ------------------------------------------------------------------------------


def _centroid(points: np.ndarray) -> np.ndarray:
    x, y = points[:, 0], points[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    cross = x * y1 - x1 * y
    area = cross.sum() / 2.0
    if abs(area) < 1e-300:
        return points.mean(axis=0)
    return np.array([((x + x1) * cross).sum(), ((y + y1) * cross).sum()]) / (6.0 * area)


def _scaled(prof: Dict[str, Any], k: float, about: Optional[XY]) -> Dict[str, Any]:
    """The profile times ``k`` about ``about`` (default its centroid), every curve descriptor with it."""
    out = copy.deepcopy(prof)
    pts = np.asarray(out["points"], float)
    c = _centroid(pts) if about is None else np.asarray(about, float)
    m = lambda p: [float(v) for v in c + k * (np.asarray(p, float) - c)]   # noqa: E731
    out["points"] = [m(p) for p in pts]
    for span in out["spans"]:
        curve = span.get("curve")
        if not curve:
            continue
        kind = curve.get("type")
        if kind == "circle":
            curve["center"], curve["radius"] = m(curve["center"]), float(curve["radius"]) * k
        elif kind in ("conic", "asphere"):
            curve["vertex"] = m(curve["vertex"])
            if curve.get("radius") is not None:
                curve["radius"] = float(curve["radius"]) * k
            if kind == "asphere":
                curve["coefficients"] = [float(a) * k ** (1 - 2 * (j + 1))
                                         for j, a in enumerate(curve.get("coefficients", []))]
        elif kind == "spline":
            curve["points"] = [m(p) for p in curve["points"]]
        elif kind != "line":
            raise ManufacturingError(f"span {span.get('short_label')!r}: a {kind!r} curve cannot be scaled")
    return out


def _face_span(prof: Dict[str, Any], i: int) -> Tuple[Any, List[float], List[float]]:
    """Span ``i`` of the profile as a `GlassSpan` on its own, with its end points (a circle as the conic,
    K = 0, it is)."""
    from ...core.glass_spans import glass_spans  # noqa: PLC0415
    span = prof["spans"][i]
    start = list(prof["points"][span["index_start"]])
    end = list(prof["points"][span["index_end"] - 1])
    first: Dict[str, Any] = {"x": start[0], "y": start[1], "arc": False}
    curve = span.get("curve") or {"type": "line"}
    if curve.get("type") == "circle":                  # through its middle sample
        centre = np.asarray(curve["center"], float)
        mid = np.asarray(prof["points"][(span["index_start"] + span["index_end"] - 1) // 2], float)
        r = float(curve["radius"])
        vtx = centre + r * (mid - centre) / np.linalg.norm(mid - centre)
        curve = {"type": "conic", "vertex": [float(v) for v in vtx], "axis": list((centre - vtx) / r),
                 "radius": r, "conic": 0.0}
    if curve.get("type") != "line":
        first["curve"] = curve
    return glass_spans([first, {"x": end[0], "y": end[1], "arc": False}])[0], start, end


def _sunk(prof: Dict[str, Any], face: Any, depth: float, at: Optional[XY], half_width: Optional[float]) -> None:
    """The face pulled inward by depth (1 - (s/a)^2)^2, as a spline, in place."""
    from .perturb import replace_faces  # noqa: PLC0415
    span = prof["spans"][face.span]
    g, start, end = _face_span(prof, face.span)
    normals = np.asarray(prof["normals"][span["index_start"]:span["index_end"]], float)
    samples = np.asarray(prof["points"][span["index_start"]:span["index_end"]], float)
    eps = 1e-6
    fr = np.linspace(0.0, 1.0, SINK_POINTS)

    def frame(f: float) -> Tuple[np.ndarray, np.ndarray]:
        p = np.asarray(g.point_at(f), float)
        a, b = np.asarray(g.point_at(max(f - eps, 0.0)), float), np.asarray(g.point_at(min(f + eps, 1.0)), float)
        t = (b - a) / np.linalg.norm(b - a)
        n = np.array([t[1], -t[0]])
        ref = normals[int(np.argmin(np.linalg.norm(samples - p, axis=1)))]
        return p, (n if n @ ref >= 0 else -n)

    centre = np.asarray(face.vertex if at is None else at, float)
    pc, nc = frame(float(np.clip(_nearest_fraction(g, centre), 0.0, 1.0)))
    across = np.array([-nc[1], nc[0]])
    ends = [(np.asarray(start, float) - pc) @ across, (np.asarray(end, float) - pc) @ across]
    a = float(half_width) if half_width is not None else max(abs(e) for e in ends)
    if not a > 0:
        raise ManufacturingError(f"face {face.name!r}: the sink has no reach")

    def moved(f: float) -> np.ndarray:
        p, n = frame(f)
        u = ((p - pc) @ across) / a
        w = (1.0 - u * u) ** 2 if abs(u) < 1.0 else 0.0
        return p - depth * w * n

    points, tangents = [], []
    for f in fr:
        q = moved(float(f))
        lo, hi = max(f - 1e-4, 0.0), min(f + 1e-4, 1.0)
        d = moved(hi) - moved(lo)
        points.append([float(q[0]), float(q[1])])
        tangents.append([float(v) for v in d / np.linalg.norm(d)])
    points[0], points[-1] = start, end
    replace_faces(prof, {face.span: (start, end, {"type": "spline", "points": points, "tangents": tangents})})


def _nearest_fraction(g: Any, q: np.ndarray) -> float:
    fr = np.linspace(0.0, 1.0, 801)
    pts = np.asarray([g.point_at(float(f)) for f in fr], float)
    k = int(np.argmin(np.linalg.norm(pts - q, axis=1)))
    lo, hi = fr[max(k - 1, 0)], fr[min(k + 1, len(fr) - 1)]
    for _ in range(40):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if np.linalg.norm(np.asarray(g.point_at(m1)) - q) < np.linalg.norm(np.asarray(g.point_at(m2)) - q):
            hi = m2
        else:
            lo = m1
    return 0.5 * (lo + hi)


def _sink_face(element: Any, prof: Dict[str, Any], key: Any, p0: np.ndarray, d: np.ndarray) -> Any:
    """The face a sink is on: a curved face (`perturb.faces_of`) by name or index, or any span by its
    label, a flat face included (its vertex where the axis crosses it, else its middle)."""
    from .perturb import Face, _cross_axis, _face, faces_of  # noqa: PLC0415
    faces = faces_of(element, axis=(p0, d), profile=prof)
    try:
        return _face(faces, key)
    except ManufacturingError:
        pass
    found = [i for i, sp in enumerate(prof["spans"]) if sp.get("short_label") == key]
    if len(found) != 1:
        labels = ", ".join(str(sp.get("short_label")) for sp in prof["spans"])
        raise ManufacturingError(f"no face {key!r} to sink" + (" (the label is not unique)" if found else "")
                                 + f"; the spans: {labels}")
    i = found[0]
    span = prof["spans"][i]
    pts = np.asarray(prof["points"][span["index_start"]:span["index_end"]], float)
    v = _cross_axis(pts, p0, d)
    v = pts.mean(axis=0) if v is None else v
    nrm = np.asarray(prof["normals"][span["index_start"]], float)
    return Face(i, str(key), (float(v[0]), float(v[1])), (float(nrm[0]), float(nrm[1])), None,
                float(np.abs((pts - v) @ np.array([-d[1], d[0]])).max()))


def processed_profile(element: Any, errors: Sequence[ProcessError], *, axis: Any = None,
                      profile: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], float]:
    """The element's profile with the changes applied in order, and the index change they add up to."""
    from .perturb import _axis, profile_of  # noqa: PLC0415
    p0, d = _axis(element, axis)
    prof = copy.deepcopy(profile if profile is not None else profile_of(element))
    dn = 0.0
    for e in errors:
        if e.mode == "index_shift":
            dn += float(e.value)
        elif e.mode == "scale":
            prof = _scaled(prof, 1.0 + float(e.value), e.at)
        else:
            _sunk(prof, _sink_face(element, prof, e.face, p0, d), float(e.value), e.at, e.half_width)
    return prof, dn


def apply_process(element: Any, errors: Any, scene: Any, *, axis: Any = None, n: Optional[float] = None,
                  name: Optional[str] = None, profile: Optional[Dict[str, Any]] = None) -> Any:
    """A new glass: ``element`` after the process or environment errors (the element is not changed).

    Args:
        element: A glass with a revolve axis (declared, or ``axis``).
        errors: A `ProcessStep`, or `ProcessError`s, applied in order.
        scene: The scene the new glass is built in (it is not added).
        n: The nominal index (default: the element's ``refIndex``).

    Raises:
        ManufacturingError: no axis, a face not found, a curve that cannot be scaled, or an outline the
            change makes invalid.
    """
    from ..prisms.base_prism import BasePrism  # noqa: PLC0415
    errs = list(errors.errors) if isinstance(errors, ProcessStep) else list(errors)
    new, dn = processed_profile(element, errs, axis=axis, profile=profile)
    n0 = float(n if n is not None else getattr(element, "refIndex", float("nan")))
    if not math.isfinite(n0):
        raise ManufacturingError("no index: give n=")
    try:
        glass = BasePrism.from_profile(scene, new, n=n0 + dn, normal_tol=1e-4, sag_tol=1e-6)
    except ValueError as exc:
        raise ManufacturingError(f"the changed outline is not a valid glass: {exc}") from None
    glass.name = name if name is not None else getattr(element, "name", None)
    return glass


# --- mould compensation ---------------------------------------------------------------------------


@dataclass(frozen=True)
class InsertCorrection:
    """A measured face against the design, and the insert's correction as sculpting edits.

    Attributes:
        edge: The face's label.
        indices: The interior Hermite points compared.
        deviation_mm: The measured face's distance from the design at each, along its outward normal
            (negative: the part is inside the design, as a sink leaves it).
        edits: ``{"edge", "index", "kind": "position", "delta"}``: each point moved by -gain × deviation
            (scene units), for `analysis.sculpted_glass.SculptedGlass`.
        gain: The share of the deviation corrected.
    """

    edge: str
    indices: Tuple[int, ...]
    deviation_mm: Tuple[float, ...]
    edits: Tuple[Dict[str, Any], ...]
    gain: float
    unmeasured: Tuple[int, ...] = field(default_factory=tuple)

    @property
    def rms_mm(self) -> float:
        d = np.asarray(self.deviation_mm, float)
        return float(np.sqrt(np.mean(d * d))) if d.size else 0.0

    @property
    def pv_mm(self) -> float:
        d = np.asarray(self.deviation_mm, float)
        return float(np.ptp(d)) if d.size else 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {"edge": self.edge, "indices": list(self.indices), "deviation_mm": list(self.deviation_mm),
                "edits": [dict(e) for e in self.edits], "gain": self.gain, "unmeasured": list(self.unmeasured),
                "rms_mm": self.rms_mm, "pv_mm": self.pv_mm}


def _edge(glass: Any, label: Any) -> Any:
    from ...core.glass_spans import glass_spans  # noqa: PLC0415
    spans = glass_spans(glass.path)
    names = {}
    for s in spans:
        for labels in (getattr(glass, "_functional_labels", None), getattr(glass, "edge_labels", None)):
            entry = labels.get(s.index) if isinstance(labels, dict) else None
            if isinstance(entry, (tuple, list)) and entry:
                names.setdefault(s.index, str(entry[0]))
    found = [s for s in spans if names.get(s.index) == label or s.index == label]
    if not found:
        raise ManufacturingError(f"no edge {label!r}; the labels: {', '.join(sorted(set(names.values())))}")
    s = found[0]
    if s.kind != "spline":
        raise ManufacturingError(f"edge {label!r} is a {s.kind}, not a spline: an insert correction moves a "
                                 "spline's points")
    return s, names.get(s.index, str(s.index))


def _hit(p: np.ndarray, n: np.ndarray, poly: np.ndarray) -> Optional[float]:
    """The signed distance along n from p to the polyline, the nearest crossing; None if it does not cross."""
    best: Optional[float] = None
    for a, b in zip(poly[:-1], poly[1:]):
        e = b - a
        den = n[0] * (-e[1]) - n[1] * (-e[0])
        if den == 0.0:
            continue
        r = a - p
        tau = (r[0] * (-e[1]) - r[1] * (-e[0])) / den
        u = (n[0] * r[1] - n[1] * r[0]) / den
        if -1e-12 <= u <= 1.0 + 1e-12 and (best is None or abs(tau) < abs(best)):
            best = float(tau)
    return best


def insert_correction(glass: Any, edge: Any, measured_mm: Any, scale: Any, *, gain: float = 1.0) -> InsertCorrection:
    """The insert correction of a spline face from a measured meridian of the part.

    Args:
        glass: The design (a glass with ``edge`` a spline: a recipe's, or a `SculptedGlass`).
        edge: The face's label (or edge index).
        measured_mm: (k, 2) the measured face, in mm, in the design's frame (design units × mm per unit;
            `scan_to_design` brings a scan there).
        scale: A `PhysicalScale` or mm per design unit.
        gain: The share of the deviation to correct (1: all of it).

    Raises:
        ManufacturingError: no such edge, an edge that is not a spline, or a measurement that crosses none
            of its points' normals.
    """
    mm = _scale_mm(scale)
    poly = np.asarray(measured_mm, float) / mm
    if poly.ndim != 2 or poly.shape[1] != 2 or len(poly) < 2:
        raise ManufacturingError("measured_mm is (k, 2) points along the face")
    span, label = _edge(glass, edge)
    pts = span.curve["points"]
    indices, devs, edits, missed = [], [], [], []
    for i in range(1, len(pts) - 1):
        p = np.asarray(pts[i], float)
        nrm = np.asarray(span.outward_normal_at(tuple(p)), float)
        tau = _hit(p, nrm, poly)
        if tau is None:
            missed.append(i)
            continue
        indices.append(i)
        devs.append(tau * mm)
        edits.append({"edge": label, "index": i, "kind": "position", "delta": -float(gain) * tau})
    if not indices:
        raise ManufacturingError(f"the measurement crosses none of face {label!r}'s normals: is it in the "
                                 "design's frame?")
    return InsertCorrection(label, tuple(indices), tuple(devs), tuple(edits), float(gain), tuple(missed))


def face_points(glass: Any, label: Any, count: int = 401) -> np.ndarray:
    """(count, 2) points along the glass's span labelled ``label`` (its profile's short label), evenly
    along its length, in design units: a measured face as a profilometer would give it, simulated."""
    from .perturb import profile_of  # noqa: PLC0415
    prof = profile_of(glass)
    found = [i for i, sp in enumerate(prof["spans"]) if sp.get("short_label") == label]
    if len(found) != 1:
        raise ManufacturingError(f"{'no' if not found else 'more than one'} span labelled {label!r}")
    g, _, _ = _face_span(prof, found[0])
    return np.array([g.point_at(float(f)) for f in np.linspace(0.0, 1.0, int(count))], float)


def scan_to_design(points_mm: Any, fit: Any, vertex: XY, outward: XY, scale: Any) -> np.ndarray:
    """A scanned meridian moved into the design's frame, in mm: its fitted vertex onto the design face's
    vertex, its fitted axis (into the part) onto the face's inward normal.

    Args:
        points_mm: (k, 2) the meridian, in the scan's frame, mm.
        fit: Its `lenses.profile_scan.ScanFit` (vertex and axis).
        vertex, outward: The design face's vertex and outward normal (`perturb.faces_of`), design units.
        scale: A `PhysicalScale` or mm per design unit.

    The scan's sense across the axis is kept (a mirror of an even face changes nothing).
    """
    mm = _scale_mm(scale)
    p = np.asarray(points_mm, float)
    a = np.asarray(fit.axis, float) / np.linalg.norm(fit.axis)
    left = np.array([-a[1], a[0]])
    rel = p - np.asarray(fit.vertex, float)
    z, s = rel @ a, rel @ left
    inward = -np.asarray(outward, float) / np.linalg.norm(outward)
    across = np.array([-inward[1], inward[0]])
    return np.asarray(vertex, float) * mm + z[:, None] * inward + s[:, None] * across


__all__ = ["EXPANSION_COEFFICIENT", "PROCESS_MODES", "SHRINK_TYPICAL", "SINK_POINTS", "SWELLING_COEFFICIENT",
           "InsertCorrection", "ProcessError", "ProcessStep", "apply_process", "face_points", "insert_correction",
           "molded_glass_index", "processed_profile", "scan_to_design", "shrink", "sink", "sink_at_cooling_wall",
           "temperature_change", "water_uptake"]
