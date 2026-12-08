"""
Python-specific module: the part drawing's specification, drawing.json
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
DRAWING SPEC -- what the toolmaker's drawing carries, as data
===============================================================================
A designed part goes to a moulder or a diamond turner as a drawing: each
optical face's prescription with its tolerances, the material, the scale.
`PartDrawingSpec` holds that, checked, and writes it as ``drawing.json``
(schema ``SCHEMA_VERSION``) beside the files it names: the part's
``profile.json`` (C-PROFILE-01) and a data file per face whose prescription
is a net or a table. Every file is named by path and SHA-256, so a drawing
read back (`read_drawing`) refuses a file changed since it was written.
Later steps read only drawing.json: the review sheet, the solid and its STEP,
the FreeCAD document and drawing.

**Lengths are in mm.** The profile stays in design units; the spec's
``geometry.scale`` says how many mm a unit is (`PhysicalScale`, C-MFG-14),
and every prescription is in mm.

**The contracts it keeps** (dev_doc/architecture/contracts/):
- C-DRW-04: a review kept on the drawing ran the rules of `REVIEW_RULES`;
  the review sheet shows each one's verdict, every finding and every rule
  not checked, with why (review_sheet.py).
- C-DRW-02: every optical span of the profile (an entrance, wall or exit
  role, and a mechanism: refract, reflect, TIR) has a prescription a toolmaker can cut from --
  sphere, conic, plane, an even asphere within its C-MFG-05 tolerance,
  a Forbes Q or Q2D within C-MFG-19's, an exact NURBS net, or a table of
  points with sag and slope budgets. A fit outside its tolerance is refused.
- C-DRW-03: every tolerance names its source -- a tolerance set and its
  cell (`Sourced.from_set`) -- or is the designer's, with a reason
  (`Sourced.designer`). A bare number is refused.
- C-DRW-05: the material callout is complete: type, manufacturer and
  grade, and the fixed notes (no substitution without written approval,
  no regrind).
- C-DRW-06: no drawing without a physical scale.
- C-DRW-08: this module imports no CAD (FreeCAD, OCP, ezdxf) and not
  Optiland; `validate_drawing` checks a drawing.json as plain data, and
  `DRAWING_SCHEMA` is its JSON Schema for any reader.
===============================================================================
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np

from .materials import MoldingMaterial, material as material_by_key
from .scale import PhysicalScale
from .sourced import ManufacturingError
from .tolerances import tolerance_set

SCHEMA_VERSION = "1.0"

#: The prescriptions a face may carry (C-DRW-02).
PRESCRIPTIONS = ("plane", "cylinder", "cone", "sphere", "conic", "asphere", "forbes_q", "forbes_q2d", "nurbs",
                 "table")
#: Prescriptions held in a data file beside drawing.json rather than in it.
FILE_PRESCRIPTIONS = ("nurbs", "table")
#: The kinds of tolerance a drawing states (a table's span is taken at one end first: `Sourced.from_set`).
TOLERANCE_KINDS = ("plus_minus", "range", "limit", "grade")
#: The drawing practices a spec may follow (ISO by default).
STANDARDS = ("ISO", "ASME")
#: The notes every material callout carries (C-DRW-05; the proposal's R9).
FIXED_MATERIAL_NOTES = ("No substitution of material without the designer's written approval.",
                        "No regrind.")
#: The rules a review sheet must show the verdict of, run or not checked with why (C-DRW-04): the clear aperture
#: (R3) and the edge break (R4), the hard-to-mould shapes and the aspect ratio (R12), the cooling wall, demoulding.
REVIEW_RULES = ("CLEAR_APERTURE_90", "EDGE_BREAK", "HARD_TO_MOULD", "ASPECT_RATIO", "COOLING_WALL", "UNDERCUT")
#: Below this a conic constant or an asphere coefficient counts as zero (the export's round-off).
ZERO = 1e-12


class DrawingError(ManufacturingError):
    """A drawing that cannot be written or read as asked, with every reason found."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(d: Any) -> bytes:
    return (json.dumps(d, indent=1, sort_keys=True) + "\n").encode("utf-8")


def _blank(s: Optional[str]) -> bool:
    return not (isinstance(s, str) and s.strip())


# --- tolerances with their source (C-DRW-03) -----------------------------------------------------

@dataclass(frozen=True)
class Sourced:
    """A tolerance on the drawing with where its value comes from (C-DRW-03).

    Made by `from_set` (a tolerance set's entry: the set, the table it reproduces and the cell) or
    `designer` (a value the designer chose, with the reason). Constructed directly, it is checked the same way.

    Attributes:
        name: What it bounds (``"radius"``, ``"thickness"``, ...).
        kind: ``"plus_minus"`` (± high), ``"range"`` (low to high), ``"limit"`` (at most high) or ``"grade"`` (a
            specification string, ``value``, such as scratch/dig).
        low, high: The values (None for a grade); unit: Their unit.
        origin: ``"set"`` or ``"designer"``.
        set_name: The tolerance set's key (`tolerance_set_names`), for ``"set"``.
        source: The table it reproduces (``"Schaub, Molded Optics, Table 4.2"``), for ``"set"``.
        cell: The cell as printed, for ``"set"``.
        reason: Why the designer chose it, for ``"designer"``.
        end: For a table cell given as a span (``±2–3``, ``1–4``), the end taken: ``"loose"`` or ``"tight"``.
        value: A grade's text.
    """

    name: str
    kind: str
    low: float
    high: float
    unit: str
    origin: str
    set_name: str = ""
    source: str = ""
    cell: str = ""
    reason: str = ""
    end: str = ""
    value: str = ""

    def __post_init__(self) -> None:
        problems = _tolerance_problems(self.as_dict(), self.name)
        if problems:
            raise DrawingError("; ".join(problems))

    @classmethod
    def from_set(cls, set_name: str, name: str, end: Optional[str] = None) -> "Sourced":
        """The entry ``name`` of the tolerance set ``set_name`` (``tolerance_set``), with its cell and source.

        A cell given as a span is not one value a drawing can carry: ``±2–3`` (Pfeffer's commercial radius) becomes
        ± its ``end`` (``"loose"``: 3, ``"tight"``: 2), and a typical range (``1–4`` fringes) becomes a limit at its
        ``end``; the end taken is recorded. A grade (scratch/dig) keeps its cell as text.

        Raises:
            ManufacturingError: no such set; DrawingError: the set has no such entry, or a span without ``end``.
        """
        ts = tolerance_set(set_name)
        hits = [t for t in ts.entries if t.name == name]
        if not hits:
            raise DrawingError(f"{ts.source} ({set_name}) has no {name!r}; its entries: "
                               f"{', '.join(t.name for t in ts.entries)}")
        t = hits[0]
        common = dict(origin="set", set_name=set_name, source=ts.source, cell=t.cell)
        if t.kind == "grade":
            return cls(name, "grade", None, None, t.unit or "", value=t.cell, **common)
        if t.kind in ("plus_minus_range", "range"):
            if end not in ("loose", "tight"):
                raise DrawingError(f"{set_name} {name}: the cell {t.cell!r} is a span; say which end goes on the "
                                   "drawing (end='loose' or 'tight')")
            kind = "plus_minus" if t.kind == "plus_minus_range" else "limit"
            return cls(name, kind, 0.0, t.limit(end), t.unit, end=end, **common)
        return cls(name, t.kind, float(t.low), float(t.high), t.unit, **common)

    @classmethod
    def designer(cls, name: str, kind: str, low: float, high: float, unit: str, reason: str) -> "Sourced":
        """A value from no table: the designer's, with ``reason`` (refused without one)."""
        return cls(name, kind, float(low), float(high), unit, "designer", reason=reason)

    def as_dict(self) -> Dict[str, Any]:
        out = {"name": self.name, "kind": self.kind, "low": self.low, "high": self.high, "unit": self.unit,
               "origin": self.origin}
        if self.kind == "grade":
            out["value"] = self.value
        if self.origin == "set":
            out.update({"set": self.set_name, "source": self.source, "cell": self.cell})
            if self.end:
                out["end"] = self.end
        else:
            out["reason"] = self.reason
        return out

    def describe(self) -> str:
        if self.kind == "grade":
            value = self.value
        else:
            value = {"plus_minus": f"±{self.high:g}", "range": f"{self.low:g}–{self.high:g}",
                     "limit": f"≤ {self.high:g}"}.get(self.kind, "?")
        where = f"{self.source}, cell {self.cell}" if self.origin == "set" else f"designer: {self.reason}"
        if self.end:
            where += f", its {self.end} end"
        return f"{self.name} {value} {self.unit} ({where})"


def _tolerance_problems(t: Any, where: str) -> List[str]:
    """Why a tolerance as plain data breaks C-DRW-03 (or is malformed); empty if it does not."""
    if not isinstance(t, Mapping):
        return [f"{where}: a tolerance must say where it comes from (C-DRW-03); got the bare value {t!r}"]
    out = []
    if t.get("kind") not in TOLERANCE_KINDS:
        out.append(f"{where}: kind {t.get('kind')!r} is not one of {', '.join(TOLERANCE_KINDS)}")
    if t.get("kind") == "grade":
        if _blank(t.get("value")):
            out.append(f"{where}: a grade needs its text (value)")
    else:
        for key in ("low", "high"):
            v = t.get(key)
            if not (isinstance(v, (int, float)) and math.isfinite(v)):
                out.append(f"{where}: {key} {v!r} is not a finite number")
        if _blank(t.get("unit")):
            out.append(f"{where}: no unit")
    origin = t.get("origin")
    if origin == "set":
        if _blank(t.get("set")) or _blank(t.get("source")) or _blank(t.get("cell")):
            out.append(f"{where}: from a tolerance set, but its set, source or cell is missing (C-DRW-03)")
    elif origin == "designer":
        if _blank(t.get("reason")):
            out.append(f"{where}: the designer's value needs a reason (C-DRW-03)")
    else:
        out.append(f"{where}: no source -- a tolerance set's cell or the designer's reason (C-DRW-03)")
    return out


# --- prescriptions (C-DRW-02) ---------------------------------------------------------------------

@dataclass(frozen=True)
class Prescription:
    """What a toolmaker cuts a face from, in mm (C-DRW-02).

    Attributes:
        kind: One of `PRESCRIPTIONS`.
        data: The prescription itself (radius, conic, coefficients...), in mm; for ``nurbs`` and ``table``, what is
            written to the data file.
        residual: How far it is from the design (sag and slope, µm and µrad), when it is a fit.
        source: What made it (``"export_surface"``, ``"export_forbes_q2d"``, ``"nurbs_net"``, ``"profile"``,
            ``"designer"``).
        note: Why this kind, when another was tried first.
    """

    kind: str
    data: Dict[str, Any]
    residual: Optional[Dict[str, Any]] = None
    source: str = "designer"
    note: str = ""

    def __post_init__(self) -> None:
        if self.kind not in PRESCRIPTIONS:
            raise DrawingError(f"prescription {self.kind!r} is not one of {', '.join(PRESCRIPTIONS)}")

    @classmethod
    def plane(cls) -> "Prescription":
        return cls("plane", {})

    @classmethod
    def sphere(cls, radius_mm: float) -> "Prescription":
        return cls("sphere", {"radius_mm": float(radius_mm)})

    @classmethod
    def conic(cls, radius_mm: float, conic: float) -> "Prescription":
        return cls("conic", {"radius_mm": float(radius_mm), "conic": float(conic)})

    @classmethod
    def from_export(cls, export: Any) -> "Prescription":
        """A face exported by ``export_surface`` (C-MFG-05): the simplest kind it is -- plane, sphere, conic or
        asphere -- with its residuals. A sphere or conic is one only if the export's terms are all zero.

        Raises:
            DrawingError: the export is outside its tolerance (an ``accept``-ed fit is not a prescription).
        """
        if not export.within:
            raise DrawingError(f"face {export.face}: the asphere is outside its tolerance (sag "
                               f"{export.sag_max_um:.3g} µm, normal {export.slope_max_urad:.3g} µrad against "
                               f"{export.tolerance['sag_um']:g} µm, {export.tolerance['slope_urad']:g} µrad): "
                               "not a prescription (C-DRW-02); export it as Forbes, a NURBS net or a table")
        residual = {"sag_rms_um": export.sag_rms_um, "sag_max_um": export.sag_max_um,
                    "slope_rms_urad": export.slope_rms_urad, "slope_max_urad": export.slope_max_urad,
                    "tolerance": dict(export.tolerance)}
        terms = [float(a) for a in export.coefficients]
        if all(abs(a) <= ZERO for a in terms):
            if export.radius_mm is None:
                return cls("plane", {}, residual, "export_surface")
            if abs(export.conic) <= ZERO:
                return cls("sphere", {"radius_mm": float(export.radius_mm)}, residual, "export_surface")
            return cls("conic", {"radius_mm": float(export.radius_mm), "conic": float(export.conic)}, residual,
                       "export_surface")
        return cls("asphere", {"radius_mm": None if export.radius_mm is None else float(export.radius_mm),
                               "conic": float(export.conic), "coefficients": terms,
                               "form": "z = c s² / (1 + √(1 − (1 + K) c² s²)) + Σ a_i s^(2i), from s²"},
                   residual, "export_surface")

    @classmethod
    def from_forbes(cls, export: Any) -> "Prescription":
        """A Forbes Q or Q2D surface from the bridge's ``export_forbes_q`` / ``export_forbes_q2d`` (C-MFG-19), or its
        ``to_dict("mm")``. The core does not import the bridge: anything with ``to_dict`` will do.

        Raises:
            DrawingError: not in mm, not a Forbes surface, or outside its tolerance.
        """
        d = export.to_dict("mm") if hasattr(export, "to_dict") else dict(export)
        kind = d.get("type")
        if kind not in ("forbes_q", "forbes_q2d"):
            raise DrawingError(f"not a Forbes surface: type {kind!r}")
        if d.get("units") != "mm":
            raise DrawingError(f"face {d.get('face')}: a Forbes prescription is given in mm, not {d.get('units')!r}")
        if not d.get("within", False):
            raise DrawingError(f"face {d.get('face')}: the Forbes fit is outside its tolerance (C-MFG-19): "
                               "not a prescription (C-DRW-02)")
        data = {k: d[k] for k in ("radius", "conic", "norm_radius", "coefficients", "vertex", "axis") if k in d}
        residual = dict(d.get("residual") or {}, tolerance=dict(d.get("tolerance") or {}))
        return cls(kind, data, residual, f"export_{kind}")

    @classmethod
    def from_nurbs(cls, net: Any) -> "Prescription":
        """A free-form face's exact NURBS net (``nurbs_net(surface, scale=...)``, C-FREEFORM-02), in mm. Exact, so
        no residual; its folds and jumps travel with it.

        Raises:
            DrawingError: a net in design units (pass a scale to ``nurbs_net``).
        """
        d = net.to_dict() if hasattr(net, "to_dict") else dict(net)
        if d.get("units") != "mm":
            raise DrawingError(f"a NURBS net on a drawing is in mm, not {d.get('units')!r}: "
                               "build it with nurbs_net(surface, scale=...)")
        return cls("nurbs", d, None, "nurbs_net")

    @classmethod
    def table(cls, points_mm: Sequence[Sequence[float]], normals: Sequence[Sequence[float]], *, sag_um: float,
              slope_urad: float) -> "Prescription":
        """A face as a table of points and normals in mm, with the sag and slope it must be cut within."""
        p, n = [list(map(float, q)) for q in points_mm], [list(map(float, q)) for q in normals]
        if len(p) < 2 or len(p) != len(n):
            raise DrawingError(f"a table needs at least two points, each with its normal; got {len(p)} and {len(n)}")
        if not (sag_um > 0 and slope_urad > 0):
            raise DrawingError("a table prescription needs a sag and a slope budget (C-DRW-02)")
        return cls("table", {"points_mm": p, "normals": n,
                             "budget": {"sag_um": float(sag_um), "slope_urad": float(slope_urad)}}, None, "designer")

    @classmethod
    def from_line(cls, profile: Mapping[str, Any], label: str, scale: PhysicalScale,
                  tol: float = 1e-9) -> "Prescription":
        """A straight span of the profile, exactly, in mm. Revolved: a ``plane`` across the axis (at ``z_mm``, from
        ``r_mm[0]`` to ``r_mm[1]``), a ``cylinder`` along it, or a ``cone`` (its two ends and half-angle); extruded
        or free: a ``plane`` through its two ends in the section.

        Raises:
            DrawingError: no such span, or not a straight one.
        """
        span = _span(profile, label)
        if (span.get("curve") or {}).get("type", "line") != "line":
            raise DrawingError(f"face {label} is a {span['curve']['type']}, not a straight span")
        pts = np.asarray(profile["points"][span["index_start"]:span["index_end"]], dtype=float)
        ends = section_frame(pts[[0, -1]], profile, scale.mm_per_unit)
        if revolve_axis_of(profile) is None:
            return cls("plane", {"frame": "section_xy", "ends_mm": ends.tolist()}, None, "profile")
        (z1, r1), (z2, r2) = (float(c) for c in ends[0]), (float(c) for c in ends[1])
        eps = tol * max(1.0, float(np.abs(ends).max()))
        if abs(z1 - z2) <= eps:
            return cls("plane", {"frame": "axial_radial", "z_mm": 0.5 * (z1 + z2),
                                 "r_mm": sorted([abs(r1), abs(r2)])}, None, "profile")
        if abs(r1 - r2) <= eps:
            return cls("cylinder", {"frame": "axial_radial", "diameter_mm": abs(r1 + r2), "z_mm": sorted([z1, z2])},
                       None, "profile")
        return cls("cone", {"frame": "axial_radial", "ends_mm": ends.tolist(),
                            "half_angle_deg": math.degrees(math.atan2(abs(r2 - r1), abs(z2 - z1)))}, None, "profile")

    @classmethod
    def from_span_table(cls, profile: Mapping[str, Any], label: str, scale: PhysicalScale, *, sag_um: float,
                        slope_urad: float, count: int = 201, note: str = "") -> "Prescription":
        """A curved span of the profile as a table: ``count`` points along its exact curve (its descriptor: circle,
        conic, asphere or spline; a spline's own knots added, where its curvature may jump: a table segment across
        one misses the face's slope between its points, C-DRW-07) with the exact normals, in mm, in the axis's frame (z along it, r from it) for a
        revolved part or the section's (x, y) otherwise; with the sag and slope it must be cut within."""
        span = _span(profile, label)
        P, N = _span_samples(profile, span, count, knots=True)
        k = scale.mm_per_unit
        frame = "axial_radial" if revolve_axis_of(profile) is not None else "section_xy"
        table = cls.table(section_frame(P, profile, k), section_frame(N, profile, 1.0, vector=True), sag_um=sag_um,
                          slope_urad=slope_urad)
        data = dict(table.data, frame=frame, curve=(span.get("curve") or {}).get("type"))
        return cls("table", data, None, "profile", note)

    @classmethod
    def for_span(cls, element: Any, profile: Mapping[str, Any], label: str, scale: PhysicalScale, *,
                 sag_um: float = 1.0, slope_urad: float = 200.0, count: int = 201) -> "Prescription":
        """The simplest prescription a span has: a straight span exactly (`from_line`); a curved one as the even
        asphere ``export_surface`` fits (C-MFG-05; a sphere or conic when it is one) within ``sag_um`` and
        ``slope_urad``; else, saying why, a table of the exact curve with those budgets (`from_span_table`)."""
        span = _span(profile, label)
        if (span.get("curve") or {}).get("type", "line") == "line":
            return cls.from_line(profile, label, scale)
        from ..lenses.profile_scan import ExportError, export_surface  # noqa: PLC0415
        try:
            return cls.from_export(export_surface(element, label, scale, sag_tolerance_um=sag_um,
                                                  slope_tolerance_urad=slope_urad))
        except (ExportError, DrawingError) as exc:
            why = str(exc).splitlines()[0]
        return cls.from_span_table(profile, label, scale, sag_um=sag_um, slope_urad=slope_urad, count=count,
                                   note=f"export_surface: {why}; the face is given as the table")

    def as_dict(self) -> Dict[str, Any]:
        out = {"kind": self.kind, "source": self.source}
        if self.kind not in FILE_PRESCRIPTIONS:
            out.update(copy.deepcopy(self.data))
        if self.residual is not None:
            out["residual"] = copy.deepcopy(self.residual)
        if self.note:
            out["note"] = self.note
        return out


def _span(profile: Mapping[str, Any], label: str) -> Dict[str, Any]:
    hits = [s for s in profile.get("spans", []) if s.get("short_label") == label]
    if len(hits) != 1:
        raise DrawingError(f"{len(hits)} spans labelled {label!r} in the profile; a prescription takes one")
    return hits[0]


def revolve_axis_of(profile: Mapping[str, Any]) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    """A revolved profile's axis, (point, unit direction) in design units; None for any other generator."""
    sym = profile.get("symmetry") or {}
    if sym.get("kind") != "revolve":
        return None
    point = np.asarray(sym["axis"]["point"], dtype=float)
    d = np.asarray(sym["axis"]["direction"], dtype=float)
    return point, d / np.linalg.norm(d)


def section_frame(P: np.ndarray, profile: Mapping[str, Any], k: float, vector: bool = False) -> np.ndarray:
    """Points (or vectors) of the section in the drawing's frame, times ``k``: (z, r) about a revolve axis, r
    measured to the left of its direction (the exported half-section's side); else the section's own (x, y).
    The frame the review sheet draws in and the solid is built in."""
    P = np.asarray(P, dtype=float)
    axis = revolve_axis_of(profile)
    if axis is None:
        return P * k
    point, d = axis
    Q = P if vector else P - point
    return np.stack([Q @ d, Q @ np.array([-d[1], d[0]])], axis=1) * k


def _span_samples(profile: Mapping[str, Any], span: Mapping[str, Any], count: int,
                  knots: bool = False) -> Tuple[np.ndarray, np.ndarray]:
    """``count`` points of a curved span on its exact curve and the unit normals there, on the profile's side;
    with ``knots``, a spline's own knots among them (so more than ``count``)."""
    from ...core.glass_curves import curve_from_descriptor  # noqa: PLC0415
    pts = np.asarray(profile["points"][span["index_start"]:span["index_end"]], dtype=float)
    stored = np.asarray(profile["normals"][span["index_start"]:span["index_end"]], dtype=float)
    desc = span.get("curve") or {}
    if desc.get("type") == "circle":
        c, r = np.asarray(desc["center"], dtype=float), float(desc["radius"])
        ang = np.unwrap(np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0]))
        th = np.linspace(ang[0], ang[-1], count)
        P = c + r * np.stack([np.cos(th), np.sin(th)], axis=1)
        N = (P - c) / r
    else:
        curve = curve_from_descriptor(desc, tuple(pts[0]), tuple(pts[-1]))
        q = np.linspace(curve.p_start, curve.p_end, count)
        if knots and desc.get("type") == "spline":
            lo, hi = sorted((curve.p_start, curve.p_end))
            inner = np.arange(math.floor(lo) + 1, math.ceil(hi))
            q = np.unique(np.concatenate([q, inner[(inner > lo) & (inner < hi)]]))
            q = q if curve.p_end >= curve.p_start else q[::-1]
        P = np.array([curve.point(x) for x in q])
        T = np.array([curve.deriv(x) for x in q])
        N = np.stack([-T[:, 1], T[:, 0]], axis=1) / np.linalg.norm(T, axis=1, keepdims=True)
    if float(N[0] @ stored[0]) < 0:
        N = -N
    return P, N


@dataclass(frozen=True)
class SurfaceCallout:
    """One optical face on the drawing: the profile span it is (its short label), its prescription and tolerances.

    Attributes:
        label: The span's ``short_label`` in the profile.
        prescription: What it is cut from.
        tolerances: `Sourced` tolerances that apply to this face (radius, form, irregularity, roughness...).
        clear_aperture_mm: The clear aperture, where the drawing gives one.
        coating: The coating, in words, or None.
    """

    label: str
    prescription: Prescription
    tolerances: Tuple[Sourced, ...] = ()
    clear_aperture_mm: Optional[float] = None
    coating: Optional[str] = None


@dataclass(frozen=True)
class MaterialCallout:
    """The material as the drawing calls it out (C-DRW-05): its type, the manufacturer and the grade.

    Attributes:
        material: A `MoldingMaterial` or its key (``"PMMA"``).
        manufacturer, grade: The resin's maker and grade; both required.
        notes: Notes beyond `FIXED_MATERIAL_NOTES`, which are always added.
    """

    material: Union[MoldingMaterial, str]
    manufacturer: str
    grade: str
    notes: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if isinstance(self.material, str):
            object.__setattr__(self, "material", material_by_key(self.material))
        missing = [k for k in ("manufacturer", "grade") if _blank(getattr(self, k))]
        if missing:
            raise DrawingError(f"{self.material.key}: the material callout needs its {' and '.join(missing)} "
                               "(C-DRW-05): a type alone lets the moulder substitute")

    @classmethod
    def from_part(cls, part: Any, manufacturer: str, grade: str, notes: Sequence[str] = ()) -> "MaterialCallout":
        """The callout of a `MoldedPart`'s material."""
        return cls(part.material, manufacturer, grade, tuple(notes))

    def as_dict(self) -> Dict[str, Any]:
        m = self.material
        return {"type": m.key, "name": m.name, "glass_code": m.glass_code, "manufacturer": self.manufacturer.strip(),
                "grade": self.grade.strip(), "notes": list(FIXED_MATERIAL_NOTES) + [str(n) for n in self.notes]}


@dataclass(frozen=True)
class PartInfo:
    """The title block's part: name, number and revision required; the rest as known."""

    name: str
    number: str
    revision: str
    history: Tuple[str, ...] = ()
    drawn: str = ""
    checked: str = ""
    approved: str = ""

    def __post_init__(self) -> None:
        missing = [k for k in ("name", "number", "revision") if _blank(getattr(self, k))]
        if missing:
            raise DrawingError(f"the part needs its {', '.join(missing)}")

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "number": self.number, "revision": self.revision, "history": list(self.history),
                "drawn": self.drawn, "checked": self.checked, "approved": self.approved}


#: The roles of a span the design's light passes (`optical_elements.roles.Role`); a blocker, an absorber or a span
#: with no role is mechanical, whatever the 2D engine does at it (an unfinished rim refracts there).
OPTICAL_ROLES = ("entrance", "wall", "exit")


def optical_spans(profile: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """The profile's optical spans, those that need a prescription: an optical role (`OPTICAL_ROLES`) and a mechanism
    (refract, reflect, TIR)."""
    return [s for s in profile.get("spans", []) if s.get("role") in OPTICAL_ROLES and s.get("mechanism")]


#: The prescriptions a free-form face can have: exact (a NURBS net) or a Forbes Q2D fit within its tolerance.
FREEFORM_PRESCRIPTIONS = ("nurbs", "forbes_q2d")


def freeform_profile(outline: Any, top: str = "TOP", bottom: str = "BOTTOM", *, top_role: str = "entrance",
                     bottom_role: str = "exit", mechanism: str = "refract") -> Dict[str, Any]:
    """The profile of a free-form part: two height-field faces, ``top`` over ``bottom``, trimmed by ``outline`` (their
    common trim, (x, y) in design units, counter-clockwise; e.g. ``edge_outline()``), the side wall between them
    ruled along z. It has no section: the faces are the drawing's prescriptions (C-DRW-02: a NURBS net or a Forbes
    Q2D fit each), the outline its generator.

    Raises:
        DrawingError: an outline of fewer than three points, not finite, or the two labels the same.
    """
    pts = [[float(x), float(y)] for x, y in outline]
    if len(pts) < 3 or not all(math.isfinite(c) for q in pts for c in q):
        raise DrawingError("a free-form part's outline is three or more finite (x, y) points")
    if top == bottom:
        raise DrawingError("a free-form part's two faces need two labels")
    return {"schema_version": "1.0", "body": "solid", "points": [], "normals": [],
            "symmetry": {"kind": "freeform", "outline": pts, "top": top, "bottom": bottom},
            "spans": [{"short_label": top, "role": top_role, "mechanism": mechanism},
                      {"short_label": bottom, "role": bottom_role, "mechanism": mechanism}]}


# --- the spec --------------------------------------------------------------------------------------

@dataclass
class PartDrawingSpec:
    """A part's drawing as data, checked (module docstring), written as drawing.json by `write`.

    Args:
        part: The title block's `PartInfo`.
        profile: The part's ``export_profile`` dict (C-PROFILE-01), in design units.
        scale: mm per design unit (`PhysicalScale`, C-MFG-14); required (C-DRW-06).
        material: The `MaterialCallout` (C-DRW-05).
        surfaces: A `SurfaceCallout` per optical span of the profile, no more, no fewer (C-DRW-02).
        tolerances: The element's `Sourced` tolerances (diameter, centre thickness, decenter...).
        mechanical: Flange, gate, chamfers, draft, general tolerances, as the drawing will state them.
        datums: ``{"letter": "A", "span": "<short label>", "what": ...}`` each; the spans must exist.
        standard: ``"ISO"`` (default) or ``"ASME"``.
        notes: The drawing's notes, in order.
        review: The DFM review (a `DfmResult` of ``dfm_check``, kept as `review_of` gives it), or None.

    Raises:
        DrawingError: with every problem found.
    """

    part: PartInfo
    profile: Dict[str, Any]
    scale: Optional[PhysicalScale]
    material: MaterialCallout
    surfaces: Sequence[SurfaceCallout]
    tolerances: Sequence[Sourced] = ()
    mechanical: Dict[str, Any] = field(default_factory=dict)
    datums: Sequence[Dict[str, Any]] = ()
    standard: str = "ISO"
    notes: Sequence[str] = ()
    review: Optional[Dict[str, Any]] = None

    def __post_init__(self) -> None:
        if self.review is not None and not isinstance(self.review, Mapping):
            self.review = review_of(self.review)
        if not isinstance(self.scale, PhysicalScale):
            raise DrawingError("a drawing needs a physical scale (C-DRW-06, C-MFG-14): pass a PhysicalScale, "
                               "e.g. PhysicalScale.from_lengths or scale_from_scene")
        problems = []
        for i, t in enumerate(list(self.tolerances)):
            if not isinstance(t, Sourced):
                problems.extend(_tolerance_problems(t, f"element tolerance {i}"))
        for s in self.surfaces:
            if not isinstance(s.prescription, Prescription):
                problems.append(f"face {s.label}: no prescription (C-DRW-02)")
            for t in s.tolerances:
                if not isinstance(t, Sourced):
                    problems.extend(_tolerance_problems(t, f"face {s.label}"))
        if problems:
            raise DrawingError("; ".join(problems))
        validate_drawing(self.to_dict(), profile=self.profile)

    def to_dict(self, files: Optional[Mapping[str, Dict[str, str]]] = None) -> Dict[str, Any]:
        """drawing.json as a dict. ``files`` gives each named file's path and digest (``write`` fills it)."""
        files = dict(files or {})
        profile_ref = files.get("profile", {"path": "profile.json", "sha256": _sha256(_json_bytes(self.profile))})
        surfaces = []
        for s in self.surfaces:
            d = {"label": s.label, "prescription": s.prescription.as_dict(),
                 "tolerances": [t.as_dict() for t in s.tolerances]}
            span = next((x for x in self.profile.get("spans", []) if x.get("short_label") == s.label), None)
            if span is not None:
                d.update({"role": span.get("role"), "mechanism": span.get("mechanism"),
                          "long_label": span.get("long_label")})
            if s.prescription.kind in FILE_PRESCRIPTIONS:
                d["prescription"]["file"] = files.get(f"face:{s.label}",
                                                      {"path": _face_file(s.label),
                                                       "sha256": _sha256(_json_bytes(s.prescription.data))})
            if s.clear_aperture_mm is not None:
                d["clear_aperture_mm"] = float(s.clear_aperture_mm)
            if s.coating is not None:
                d["coating"] = s.coating
            surfaces.append(d)
        return {
            "schema_version": SCHEMA_VERSION,
            "units": "mm",
            "standard": self.standard,
            "part": self.part.as_dict(),
            "geometry": {"profile": profile_ref, "generator": copy.deepcopy(self.profile.get("symmetry")),
                         "body": self.profile.get("body"),
                         "scale": {"mm_per_unit": self.scale.mm_per_unit, "origin": self.scale.origin.as_dict(),
                                   "confirmed_by": [o.as_dict() for o in self.scale.confirmed_by]}},
            "surfaces": surfaces,
            "tolerances": [t.as_dict() if isinstance(t, Sourced) else t for t in self.tolerances],
            "mechanical": copy.deepcopy(self.mechanical),
            "datums": [dict(d) for d in self.datums],
            "material": self.material.as_dict(),
            "notes": [str(n) for n in self.notes],
            "review": copy.deepcopy(self.review),
        }

    def write(self, folder: Union[str, Path]) -> Path:
        """Write profile.json, each face's data file and drawing.json into ``folder``; return drawing.json's path."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        files: Dict[str, Dict[str, str]] = {}
        data = _json_bytes(self.profile)
        (folder / "profile.json").write_bytes(data)
        files["profile"] = {"path": "profile.json", "sha256": _sha256(data)}
        for s in self.surfaces:
            if s.prescription.kind in FILE_PRESCRIPTIONS:
                name = _face_file(s.label)
                data = _json_bytes(s.prescription.data)
                (folder / name).write_bytes(data)
                files[f"face:{s.label}"] = {"path": name, "sha256": _sha256(data)}
        out = folder / "drawing.json"
        out.write_bytes(_json_bytes(self.to_dict(files)))
        return out


def review_of(dfm: Any) -> Dict[str, Any]:
    """A `DfmResult` (``dfm_check``) as the drawing keeps it: the rules run, every finding, the rules not checked with
    why, the notes (C-DRW-04)."""
    return {"label": dfm.label, "source": dfm.source, "rules_run": [r.id for r in dfm.rules],
            "findings": [{k: v for k, v in f.as_dict().items() if k != "describe"} for f in dfm.findings],
            "not_checked": dict(dfm.not_checked), "notes": list(dfm.notes)}


def review_problems(review: Any) -> List[str]:
    """Why a drawing's review breaks C-DRW-04: not a review, or a rule of `REVIEW_RULES` not run."""
    if not isinstance(review, Mapping):
        return [f"the review is {type(review).__name__}, not dfm_check's findings (C-DRW-04)"]
    out = [f"review: no {k!r}" for k in ("rules_run", "findings", "not_checked") if k not in review]
    run = set(review.get("rules_run") or ())
    missing = [r for r in REVIEW_RULES if r not in run]
    if missing:
        out.append(f"review: the rules {', '.join(missing)} were not run (C-DRW-04): run dfm_check with them")
    for f in review.get("findings") or []:
        if not isinstance(f, Mapping) or "rule" not in f or "severity" not in f:
            out.append(f"review: a finding without its rule and severity: {f!r}")
    return out


def _face_file(label: str) -> str:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in label)
    return f"face_{safe}.json"


# --- reading and checking drawing.json as plain data ------------------------------------------------

def validate_drawing(d: Mapping[str, Any], *, folder: Optional[Union[str, Path]] = None,
                     profile: Optional[Mapping[str, Any]] = None) -> None:
    """Check a drawing.json dict: its structure and C-DRW-02, -03, -05, -06. With ``folder``, also that each file it
    names is there with its digest, and the faces against the profile read from it; with ``profile``, against that.
    Needs nothing but the standard library (C-DRW-08).

    Raises:
        DrawingError: with every problem found.
    """
    p: List[str] = []
    if d.get("schema_version") != SCHEMA_VERSION:
        p.append(f"schema_version {d.get('schema_version')!r}; this reader takes {SCHEMA_VERSION}")
    for key in ("part", "geometry", "surfaces", "tolerances", "material"):
        if key not in d:
            p.append(f"no {key!r} block")
    if d.get("units") != "mm":
        p.append(f"units {d.get('units')!r}: a drawing is in mm (C-DRW-06)")
    if d.get("standard") not in STANDARDS:
        p.append(f"standard {d.get('standard')!r} is not one of {', '.join(STANDARDS)}")
    geo = d.get("geometry") or {}
    scale = (geo.get("scale") or {}).get("mm_per_unit")
    if not (isinstance(scale, (int, float)) and math.isfinite(scale) and scale > 0):
        p.append("no physical scale (C-DRW-06): geometry.scale.mm_per_unit must be a positive number")
    if not isinstance((geo.get("profile") or {}).get("sha256"), str):
        p.append("geometry.profile names no file and digest")
    mat = d.get("material") or {}
    for key in ("type", "manufacturer", "grade"):
        if _blank(mat.get(key)):
            p.append(f"material: no {key} (C-DRW-05)")
    notes = mat.get("notes") or []
    for note in FIXED_MATERIAL_NOTES:
        if note not in notes:
            p.append(f"material: the note {note!r} is missing (C-DRW-05)")
    for i, t in enumerate(d.get("tolerances") or []):
        p.extend(_tolerance_problems(t, f"element tolerance {i}"))
    labels = []
    for s in d.get("surfaces") or []:
        label = s.get("label")
        labels.append(label)
        pr = s.get("prescription") or {}
        if pr.get("kind") not in PRESCRIPTIONS:
            p.append(f"face {label}: prescription {pr.get('kind')!r} is not one of {', '.join(PRESCRIPTIONS)} "
                     "(C-DRW-02)")
        if pr.get("kind") in FILE_PRESCRIPTIONS and not isinstance((pr.get("file") or {}).get("sha256"), str):
            p.append(f"face {label}: a {pr.get('kind')} prescription names no data file and digest (C-DRW-02)")
        for t in s.get("tolerances") or []:
            p.extend(_tolerance_problems(t, f"face {label}"))
    gen = geo.get("generator") or {}
    if gen.get("kind") == "freeform":
        by_label = {s.get("label"): (s.get("prescription") or {}).get("kind") for s in d.get("surfaces") or []}
        for face in (gen.get("top"), gen.get("bottom")):
            if by_label.get(face) not in FREEFORM_PRESCRIPTIONS:
                p.append(f"free-form face {face}: prescription {by_label.get(face)!r}; a free-form face is given as "
                         f"one of {', '.join(FREEFORM_PRESCRIPTIONS)} (C-DRW-02)")
        if len(gen.get("outline") or []) < 3:
            p.append("a free-form part needs its outline (three or more points)")
    if d.get("review") is not None:
        p.extend(review_problems(d["review"]))
    dupes = sorted({x for x in labels if labels.count(x) > 1})
    if dupes:
        p.append(f"faces called out twice: {', '.join(map(str, dupes))}")
    if folder is not None:
        folder = Path(folder)
        read = _read_checked(folder, geo.get("profile") or {}, "the profile", p)
        profile = read if read is not None else profile
        for s in d.get("surfaces") or []:
            f = (s.get("prescription") or {}).get("file")
            if f is not None:
                _read_checked(folder, f, f"face {s.get('label')}'s data file", p)
    if profile is not None:
        spans = {s.get("short_label") for s in optical_spans(profile)}
        all_spans = {s.get("short_label") for s in profile.get("spans", [])}
        missing = sorted(map(str, spans - set(labels)))
        if missing:
            p.append(f"optical faces with no prescription: {', '.join(missing)} (C-DRW-02)")
        unknown = sorted(map(str, set(labels) - spans))
        if unknown:
            p.append(f"called out but not an optical span of the profile: {', '.join(unknown)}")
        for dt in d.get("datums") or []:
            if dt.get("span") not in all_spans:
                p.append(f"datum {dt.get('letter')}: no span {dt.get('span')!r} in the profile")
    if p:
        raise DrawingError("drawing.json: " + "; ".join(p))


def _read_checked(folder: Path, ref: Mapping[str, Any], what: str, problems: List[str]) -> Optional[Dict[str, Any]]:
    path = folder / str(ref.get("path", ""))
    if not path.is_file():
        problems.append(f"{what}: {path.name} is not in {folder}")
        return None
    data = path.read_bytes()
    if _sha256(data) != ref.get("sha256"):
        problems.append(f"{what}: {path.name} has changed since the drawing was written (its SHA-256 differs)")
        return None
    return json.loads(data)


def read_drawing(path: Union[str, Path]) -> Dict[str, Any]:
    """Read drawing.json, check it and the files it names (`validate_drawing`), and return it as a dict.

    Raises:
        DrawingError: a problem in the drawing or a named file missing or changed.
    """
    path = Path(path)
    d = json.loads(path.read_text(encoding="utf-8"))
    validate_drawing(d, folder=path.parent)
    return d


# --- the JSON Schema, for readers outside Python --------------------------------------------------

_TOLERANCE = {
    "type": "object",
    "required": ["name", "kind", "origin"],
    "properties": {"kind": {"enum": list(TOLERANCE_KINDS)}, "origin": {"enum": ["set", "designer"]},
                   "end": {"enum": ["loose", "tight"]}},
    "if": {"properties": {"kind": {"const": "grade"}}},
    "then": {"required": ["value"], "properties": {"value": {"type": "string", "pattern": "\\S"}}},
    "else": {"required": ["low", "high", "unit"],
             "properties": {"low": {"type": "number"}, "high": {"type": "number"},
                            "unit": {"type": "string", "minLength": 1}}},
    "oneOf": [
        {"properties": {"origin": {"const": "set"}, "set": {"type": "string", "minLength": 1},
                        "source": {"type": "string", "minLength": 1}, "cell": {"type": "string", "minLength": 1}},
         "required": ["set", "source", "cell"]},
        {"properties": {"origin": {"const": "designer"}, "reason": {"type": "string", "pattern": "\\S"}},
         "required": ["reason"]},
    ],
}
_FILE = {"type": "object", "required": ["path", "sha256"],
         "properties": {"path": {"type": "string"}, "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}}}

#: drawing.json's JSON Schema (draft 2020-12). `validate_drawing` checks the same and more, with no dependency.
DRAWING_SCHEMA: Dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "ray-tracing-shapely part drawing",
    "type": "object",
    "required": ["schema_version", "units", "standard", "part", "geometry", "surfaces", "tolerances", "material"],
    "properties": {
        "schema_version": {"const": SCHEMA_VERSION},
        "units": {"const": "mm"},
        "standard": {"enum": list(STANDARDS)},
        "part": {"type": "object", "required": ["name", "number", "revision"]},
        "geometry": {"type": "object", "required": ["profile", "generator", "scale"],
                     "properties": {"profile": _FILE,
                                    "scale": {"type": "object", "required": ["mm_per_unit", "origin"],
                                              "properties": {"mm_per_unit": {"type": "number",
                                                                             "exclusiveMinimum": 0}}}}},
        "surfaces": {"type": "array", "items": {
            "type": "object", "required": ["label", "prescription", "tolerances"],
            "properties": {
                "prescription": {"type": "object", "required": ["kind"],
                                 "properties": {"kind": {"enum": list(PRESCRIPTIONS)}, "file": _FILE},
                                 "if": {"properties": {"kind": {"enum": list(FILE_PRESCRIPTIONS)}}},
                                 "then": {"required": ["file"]}},
                "tolerances": {"type": "array", "items": _TOLERANCE}}}},
        "tolerances": {"type": "array", "items": _TOLERANCE},
        "material": {"type": "object", "required": ["type", "manufacturer", "grade", "notes"],
                     "properties": {"manufacturer": {"type": "string", "pattern": "\\S"},
                                    "grade": {"type": "string", "pattern": "\\S"},
                                    "notes": {"type": "array",
                                              "allOf": [{"contains": {"const": n}} for n in FIXED_MATERIAL_NOTES]}}},
        "datums": {"type": "array", "items": {"type": "object", "required": ["letter", "span"]}},
        "notes": {"type": "array", "items": {"type": "string"}},
    },
}


__all__ = ["DRAWING_SCHEMA", "FILE_PRESCRIPTIONS", "FIXED_MATERIAL_NOTES", "PRESCRIPTIONS", "SCHEMA_VERSION",
           "OPTICAL_ROLES", "STANDARDS", "revolve_axis_of", "section_frame", "TOLERANCE_KINDS", "REVIEW_RULES", "review_of", "review_problems", "DrawingError", "MaterialCallout", "PartDrawingSpec", "PartInfo", "Prescription",
           "Sourced", "SurfaceCallout", "optical_spans", "read_drawing", "validate_drawing", "FREEFORM_PRESCRIPTIONS",
           "freeform_profile"]
