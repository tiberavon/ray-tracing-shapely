"""
Python-specific module: the review sheet, the discussion drawing sent to moulders before any CAD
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
REVIEW SHEET -- drawing.json as pages a moulder can comment on
===============================================================================
Pfeffer (Handbook of Plastic Optics, §2.5.2) advises sending early
discussion drawings to several moulders. This module draws one from a part's
drawing spec (`drawing_spec`), with no CAD:
- page 1: the title, the material callout and the scale; the section in mm
  (a revolved part drawn whole, its axis dash-dotted, each span labelled,
  the optical ones coloured by mechanism); the surface table; the element's
  tolerances and the notes;
- page 2: the tolerance grades side by side (Schaub's and Pfeffer's, and any
  set the drawing uses), the sets the drawing took values from marked; the
  verdict of each rule of `REVIEW_RULES` (pass, a finding's severity, or not
  checked with why);
- page 3: every finding, critical first, with its action and source; every
  rule not checked, with why; the review's notes;
- page 4, when given: views of the part in 3D (the Optiland bridge's
  ``show_views``, a figure or an image).

`surface_table` is the table's content, one column per optical face, shared
by the sheet and `render_table_svg` (an SVG the FreeCAD drawing places).
Lengths are in mm. matplotlib is needed for the pages only, imported when a
sheet is drawn.
===============================================================================
"""

from __future__ import annotations

import io
import json
import textwrap
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union
from xml.sax.saxutils import escape

import numpy as np

from .drawing_spec import (FILE_PRESCRIPTIONS, REVIEW_RULES, DrawingError, PartDrawingSpec, section_frame, read_drawing,
                           review_problems)
from .tolerances import tolerance_set

#: The tolerance sets compared on page 2 by default: Schaub's Table 4.2 and Pfeffer's four grades (Table 2.3).
DEFAULT_COMPARE = ("molded_standard", "plastic_low_cost", "plastic_commercial", "plastic_state_of_the_art",
                   "plastic_extremely_tight")
#: The sheet's heading: what it is for.
PURPOSE = "DISCUSSION DRAWING: for the moulder's comment, not for production"
#: Span colours by mechanism on the section.
MECHANISM_COLOURS = {"refract": "#2a6fb0", "tir": "#d9822b", "reflect": "#6b6b6b"}
#: Pages, landscape, inches.
PAGE_SIZES = {"A4": (11.69, 8.27), "A3": (16.54, 11.69)}


# --- the surface table ------------------------------------------------------------------------------

def _g(x: Any, digits: int = 4) -> str:
    return "—" if x is None else f"{float(x):.{digits}f}"


def _radius_tolerance(face: Mapping[str, Any], radius: Optional[float]) -> str:
    """`` ± x mm`` from the face's radius tolerance (in % of R, or in mm or µm), or ""."""
    for t in face.get("tolerances") or []:
        if t.get("name") == "radius" and t.get("kind") == "plus_minus" and radius is not None:
            unit, v = t.get("unit"), float(t["high"])
            mm = {"%": abs(radius) * v / 100.0, "mm": v, "µm": v / 1000.0}.get(unit)
            if mm is not None:
                return f" ± {mm:.4f} mm"
    return ""


def prescription_text(face: Mapping[str, Any]) -> str:
    """The table's prescription line for one face of drawing.json."""
    pr = face["prescription"]
    kind = pr["kind"]
    if kind == "plane":
        if pr.get("frame") == "axial_radial":
            return f"Plane across the axis at z = {_g(pr['z_mm'])} mm, r {_g(pr['r_mm'][0])}–{_g(pr['r_mm'][1])} mm"
        if "ends_mm" in pr:
            (a, b), (c, d) = pr["ends_mm"]
            return f"Plane through ({_g(a)}, {_g(b)}) and ({_g(c)}, {_g(d)}) mm"
        return "Plane"
    if kind == "cylinder":
        return f"Cylinder Ø {_g(pr['diameter_mm'])} mm, z {_g(pr['z_mm'][0])}–{_g(pr['z_mm'][1])} mm"
    if kind == "cone":
        (z1, r1), (z2, r2) = pr["ends_mm"]
        return (f"Cone, half-angle {pr['half_angle_deg']:.3f}°, from (z {_g(z1)}, r {_g(r1)}) "
                f"to (z {_g(z2)}, r {_g(r2)}) mm")
    if kind == "sphere":
        return f"Sphere R {_g(pr['radius_mm'])}{_radius_tolerance(face, pr['radius_mm'])} mm"
    if kind == "conic":
        return f"Conic R {_g(pr['radius_mm'])}{_radius_tolerance(face, pr['radius_mm'])} mm, K {pr['conic']:.6g}"
    if kind == "asphere":
        r = pr.get("radius_mm")
        terms = [f"A{2 * i} {a:.6e}" for i, a in enumerate(pr.get("coefficients", []), start=1) if a != 0.0]
        head = "flat base" if r is None else f"R {_g(r)}{_radius_tolerance(face, r)} mm"
        return f"Even asphere, {head}, K {pr['conic']:.6g}" + ("; " + ", ".join(terms) if terms else "")
    if kind in ("forbes_q", "forbes_q2d"):
        name = "Forbes Q2D" if kind == "forbes_q2d" else "Forbes Q"
        r = pr.get("radius")
        return (f"{name}, R {'flat' if r is None else _g(r)} mm, norm radius {_g(pr.get('norm_radius'))} mm, "
                f"{len(pr.get('coefficients') or [])} terms (coefficients in drawing.json)")
    if kind in FILE_PRESCRIPTIONS:
        f = pr.get("file") or {}
        what = "NURBS net (exact)" if kind == "nurbs" else "table of points and normals"
        return f"Per data file {f.get('path', '?')} (SHA-256 {str(f.get('sha256', ''))[:12]}…): {what}"
    return kind


def _residual_text(pr: Mapping[str, Any]) -> str:
    res = pr.get("residual")
    if pr["kind"] == "table":
        return "the table is the face; budget in the data file"
    if res is None:
        return "exact (from the design)" if pr.get("source") in ("profile", "nurbs_net") else "—"
    tol = res.get("tolerance") or {}
    out = f"sag ≤ {res.get('sag_max_um', float('nan')):.3g} µm, normal ≤ {res.get('slope_max_urad', float('nan')):.3g} µrad"
    if tol:
        out += f" (limit {tol.get('sag_um', '?')} µm, {tol.get('slope_urad', '?')} µrad)"
    return out


def tolerance_text(t: Mapping[str, Any]) -> str:
    """A tolerance as the sheet prints it: its value and where it comes from."""
    kind = t.get("kind")
    if kind == "grade":
        value = str(t.get("value"))
    else:
        value = {"plus_minus": f"±{t['high']:g}", "range": f"{t['low']:g}–{t['high']:g}",
                 "limit": f"≤ {t['high']:g}"}.get(kind, "?") + f" {t.get('unit', '')}"
    if t.get("origin") == "set":
        where = f"{t.get('set')}, cell {t.get('cell')}" + (f", {t['end']} end" if t.get("end") else "")
    else:
        where = f"designer: {t.get('reason')}"
    return f"{value} ({where})"


def surface_table(d: Mapping[str, Any]) -> Tuple[List[str], List[Tuple[str, List[str]]]]:
    """The surface table of drawing.json: the column heads (one per optical face) and the rows, each a label and a
    cell per face, in the order the sheet prints them."""
    faces = list(d.get("surfaces") or [])
    heads = [f["label"] + (f" ({f['long_label']})" if f.get("long_label") else "") for f in faces]
    rows: List[Tuple[str, List[str]]] = [
        ("Function", [f"{f.get('mechanism') or '—'}, {f.get('role') or '—'}" for f in faces]),
        ("Prescription", [prescription_text(f) for f in faces]),
        ("Against the design", [_residual_text(f["prescription"]) for f in faces]),
        ("Clear aperture", [("Ø " + _g(f["clear_aperture_mm"], 2) + " mm") if f.get("clear_aperture_mm") is not None
                            else "—" for f in faces]),
    ]
    names: List[str] = []
    for f in faces:
        for t in f.get("tolerances") or []:
            if t["name"] not in names:
                names.append(t["name"])
    for name in names:
        rows.append((name.replace("_", " "),
                     ["; ".join(tolerance_text(t) for t in f.get("tolerances") or [] if t["name"] == name) or "—"
                      for f in faces]))
    rows.append(("Coating", [f.get("coating") or "none stated" for f in faces]))
    if any(f["prescription"].get("note") for f in faces):
        rows.append(("Note", [f["prescription"].get("note") or "" for f in faces]))
    return heads, rows


def render_table_svg(d: Mapping[str, Any], *, label_width: float = 150.0, column_width: float = 240.0,
                     font_size: float = 10.0, wrap: int = 38) -> str:
    """The surface table as an SVG document (text, no dependency), for the FreeCAD drawing to place."""
    heads, rows = surface_table(d)
    line = font_size * 1.35
    grid = [("Face", heads)] + rows
    wrapped = [([textwrap.fill(label, 22)], [textwrap.wrap(c, wrap) or [""] for c in cells]) for label, cells in grid]
    heights = [max(len(lab[0].splitlines()), *(len(c) for c in cells)) * line + line * 0.6 for lab, cells in wrapped]
    width = label_width + column_width * len(heads)
    height = sum(heights)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.1f}" height="{height:.1f}" '
           f'viewBox="0 0 {width:.1f} {height:.1f}" font-family="DejaVu Sans, Arial, sans-serif" '
           f'font-size="{font_size:g}">',
           f'<rect x="0" y="0" width="{width:.1f}" height="{height:.1f}" fill="white" stroke="black"/>']
    y = 0.0
    for i, ((lab, cells), h) in enumerate(zip(wrapped, heights)):
        if i:
            out.append(f'<line x1="0" y1="{y:.1f}" x2="{width:.1f}" y2="{y:.1f}" stroke="black" stroke-width="0.5"/>')
        weight = ' font-weight="bold"' if i == 0 else ""
        for k, text in enumerate(lab[0].splitlines()):
            out.append(f'<text x="4" y="{y + line * (k + 1):.1f}" font-weight="bold">{escape(text)}</text>')
        for j, cell in enumerate(cells):
            x = label_width + column_width * j + 4
            for k, text in enumerate(cell):
                out.append(f'<text x="{x:.1f}" y="{y + line * (k + 1):.1f}"{weight}>{escape(text)}</text>')
        y += h
    for j in range(len(heads)):
        x = label_width + column_width * j
        out.append(f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{height:.1f}" stroke="black" stroke-width="0.5"/>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


# --- the review: each required rule's verdict (C-DRW-04) --------------------------------------------

def rule_verdicts(review: Mapping[str, Any]) -> List[Tuple[str, str]]:
    """(rule, verdict) for each rule of `REVIEW_RULES`: ``pass``, the worst finding's severity and message, or
    ``NOT CHECKED: why``.

    Raises:
        DrawingError: the review breaks C-DRW-04 (`review_problems`).
    """
    problems = review_problems(review)
    if problems:
        raise DrawingError("; ".join(problems))
    out = []
    for rule in REVIEW_RULES:
        found = [f for f in review["findings"] if f["rule"] == rule]
        if rule in review["not_checked"]:
            out.append((rule, f"NOT CHECKED: {review['not_checked'][rule]}"))
        elif found:
            out.append((rule, "; ".join(f"{f['severity'].upper()}: {f['message']}" for f in found)))
        else:
            out.append((rule, "pass"))
    return out


# --- the pages --------------------------------------------------------------------------------------

def _source(source: Union[PartDrawingSpec, str, Path]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    if isinstance(source, PartDrawingSpec):
        return source.to_dict(), source.profile
    path = Path(source)
    d = read_drawing(path)
    profile = json.loads((path.parent / d["geometry"]["profile"]["path"]).read_text(encoding="utf-8"))
    return d, profile


def _grid(ax: Any, heads: Sequence[str], rows: Sequence[Tuple[str, Sequence[str]]], *, label_frac: float = 0.16,
          font: float = 7.0, wraps: Optional[Sequence[int]] = None, head_label: str = "",
          colours: Optional[Sequence[Optional[str]]] = None, widths: Optional[Sequence[float]] = None) -> None:
    """A table drawn as text in ``ax`` (axes coordinates), each cell wrapped, rows as tall as their longest cell;
    the font shrinks until it fits."""
    ax.set_axis_off()
    n = len(heads)
    if widths is None:
        widths = [label_frac] + [(1.0 - label_frac) / max(n, 1)] * n
    else:
        widths = [float(w) / sum(widths) for w in widths]
    for _ in range(12):
        bbox = ax.get_window_extent()
        chars_per_in = 72.0 / (font * 0.55)
        wr = wraps or [max(8, int(w * bbox.width / ax.figure.dpi * chars_per_in)) for w in widths]
        grid = [(head_label, list(heads))] + [(lab, list(cells)) for lab, cells in rows]
        cells = [[textwrap.wrap(lab, wr[0]) or [""]] + [textwrap.wrap(str(c), wr[j + 1]) or [""]
                                                        for j, c in enumerate(cs)] for lab, cs in grid]
        lines = [max(len(c) for c in row) for row in cells]
        line_h = font * 1.3 / 72.0 / (bbox.height / ax.figure.dpi)
        total = sum(lines) * line_h + len(lines) * line_h * 0.4
        if total <= 1.0 or font <= 4.0:
            break
        font *= 0.9
    y = 1.0
    xs = np.concatenate([[0.0], np.cumsum(widths)])
    for i, (row, k) in enumerate(zip(cells, lines)):
        h = k * line_h + line_h * 0.4
        for j, cell in enumerate(row):
            colour = None if colours is None or i == 0 or j == 0 else colours[i - 1]
            ax.text(xs[j] + 0.004, y - line_h * 0.2, "\n".join(cell), va="top", ha="left", fontsize=font,
                    fontweight="bold" if (i == 0 or j == 0) else "normal", color=colour or "black",
                    transform=ax.transAxes, linespacing=1.15)
        y -= h
        ax.plot([0, 1], [y, y], color="0.6", lw=0.4, transform=ax.transAxes, clip_on=False)
    for x in xs[1:-1]:
        ax.plot([x, x], [y, 1.0], color="0.6", lw=0.4, transform=ax.transAxes, clip_on=False)
    ax.plot([0, 1, 1, 0, 0], [1, 1, y, y, 1], color="black", lw=0.6, transform=ax.transAxes, clip_on=False)


def _draw_section(ax: Any, d: Mapping[str, Any], profile: Mapping[str, Any]) -> None:
    """The section in mm: a revolved part whole (the half-section and its mirror, z along the axis, r across it),
    hatched, its axis dash-dotted; spans labelled, the optical ones coloured by mechanism."""
    k = d["geometry"]["scale"]["mm_per_unit"]
    pts = section_frame(np.asarray(profile["points"], dtype=float), profile, k)
    revolve = (profile.get("symmetry") or {}).get("kind") == "revolve"
    halves = [pts, pts * np.array([1.0, -1.0])] if revolve else [pts]
    for h in halves:
        ax.fill(h[:, 0], h[:, 1], facecolor="none", edgecolor="0.55", hatch="////", lw=0.0)
    for span in profile.get("spans", []):
        seg = pts[span["index_start"]:span["index_end"]]
        colour = MECHANISM_COLOURS.get(span.get("mechanism") or "", "black")
        lw = 1.8 if span.get("mechanism") else 1.0
        for sign in ((1.0, -1.0) if revolve else (1.0,)):
            ax.plot(seg[:, 0], sign * seg[:, 1], color=colour, lw=lw, solid_capstyle="round")
        mid = seg[len(seg) // 2]
        ax.annotate(span.get("short_label", ""), mid, xytext=(4, 4), textcoords="offset points", fontsize=7,
                    color=colour)
    if revolve:
        lo, hi = pts[:, 0].min(), pts[:, 0].max()
        pad = 0.08 * (hi - lo)
        ax.plot([lo - pad, hi + pad], [0, 0], color="black", lw=0.6, ls=(0, (8, 2, 1, 2)))
        ax.set_xlabel("z along the axis (mm)")
        ax.set_ylabel("r (mm)")
    else:
        ax.set_xlabel("x (mm)")
        ax.set_ylabel("y (mm)")
    ax.set_aspect("equal")
    ax.grid(True, lw=0.3, color="0.85")
    ax.tick_params(labelsize=7)
    gen = d["geometry"].get("generator") or {}
    ax.set_title(f"Section ({gen.get('kind', '?')}" + (f", length {gen['length']:g} units" if gen.get("length")
                                                          else "") + ")", fontsize=9)


def _title_block(fig: Any, d: Mapping[str, Any], page: int, pages: int) -> None:
    part, mat, scale = d["part"], d["material"], d["geometry"]["scale"]
    fig.text(0.015, 0.985, PURPOSE, fontsize=10, fontweight="bold", va="top", color="#b03a2e")
    fig.text(0.015, 0.955, f"{part['name']}   ·   part {part['number']}   ·   rev. {part['revision']}   ·   "
             f"{d['standard']} practice   ·   dimensions in mm", fontsize=9, va="top")
    origin = scale.get("origin") or {}
    fig.text(0.015, 0.932, f"Material: {mat['type']} ({mat.get('name', '')}), {mat['manufacturer']} "
             f"{mat['grade']}.   Scale: {scale['mm_per_unit']:.6g} mm per design unit, from "
             f"{origin.get('what', origin.get('name', '?'))} = {origin.get('physical_mm', float('nan')):g} mm.",
             fontsize=8, va="top")
    fig.text(0.985, 0.985, f"page {page} of {pages}", fontsize=8, ha="right", va="top")


def _page_one(plt: Any, d: Mapping[str, Any], profile: Mapping[str, Any], size: Tuple[float, float],
              pages: int) -> Any:
    fig = plt.figure(figsize=size)
    _title_block(fig, d, 1, pages)
    _draw_section(fig.add_axes((0.05, 0.36, 0.36, 0.53)), d, profile)
    heads, rows = surface_table(d)
    _grid(fig.add_axes((0.45, 0.30, 0.54, 0.60)), heads, rows, label_frac=0.13, head_label="Face")
    lines = [f"{t['name'].replace('_', ' ')}: {tolerance_text(t)}" for t in d.get("tolerances") or []]
    notes = list(d["material"].get("notes") or []) + list(d.get("notes") or [])
    _grid(fig.add_axes((0.02, 0.03, 0.47, 0.26)), ["Element tolerances"], [(str(i + 1), [x]) for i, x in
                                                                           enumerate(lines)] or [("—", ["none"])],
          label_frac=0.06, head_label="#")
    _grid(fig.add_axes((0.51, 0.03, 0.47, 0.24)), ["Notes"], [(str(i + 1), [x]) for i, x in enumerate(notes)],
          label_frac=0.06, head_label="#")
    return fig


def _grades(d: Mapping[str, Any], compare: Sequence[str]) -> Tuple[List[str], List[Tuple[str, List[str]]]]:
    used = []
    for t in list(d.get("tolerances") or []) + [t for f in d.get("surfaces") or [] for t in f.get("tolerances") or []]:
        if t.get("origin") == "set" and t.get("set") not in used:
            used.append(t["set"])
    sets = list(compare) + [s for s in used if s not in compare]
    tables = [tolerance_set(s) for s in sets]
    names: List[str] = []
    for ts in tables:
        for t in ts.entries:
            if t.name not in names:
                names.append(t.name)
    heads = [("★ " if s in used else "") + f"{s} ({ts.source.split(',')[-1].strip()})" for s, ts in zip(sets, tables)]
    rows = []
    for name in names:
        cells = []
        for ts in tables:
            hit = next((t for t in ts.entries if t.name == name), None)
            cells.append("—" if hit is None else f"{hit.cell} {hit.unit}")
        rows.append((name.replace("_", " "), cells))
    return heads, rows


def _page_two(plt: Any, d: Mapping[str, Any], size: Tuple[float, float], pages: int,
              compare: Sequence[str]) -> Any:
    fig = plt.figure(figsize=size)
    _title_block(fig, d, 2, pages)
    heads, rows = _grades(d, compare)
    fig.text(0.015, 0.905, "Tolerance grades side by side (★ the sets this drawing takes values from)", fontsize=9,
             fontweight="bold", va="top")
    _grid(fig.add_axes((0.015, 0.42, 0.97, 0.47)), heads, rows, label_frac=0.14, head_label="Tolerance")
    review = d["review"]
    verdicts = rule_verdicts(review)
    fig.text(0.015, 0.39, f"Design-for-moulding review ({review.get('label', '')}): the required rules "
             f"(every finding and every rule not checked: page 3)", fontsize=9, fontweight="bold", va="top")
    colours = ["#1e7d32" if v == "pass" else "#b03a2e" if v.startswith(("CRIT", "NOT CHECKED")) else "#d9822b"
               for _, v in verdicts]
    _grid(fig.add_axes((0.015, 0.03, 0.97, 0.34)), ["Verdict"], [(r, [v]) for r, v in verdicts], label_frac=0.18,
          head_label="Rule", colours=colours, font=8.0)
    return fig


def _page_three(plt: Any, d: Mapping[str, Any], size: Tuple[float, float], pages: int) -> Any:
    fig = plt.figure(figsize=size)
    _title_block(fig, d, 3, pages)
    review = d["review"]
    fig.text(0.015, 0.905, "Every finding, critical first; every rule not checked, with why; the review's notes",
             fontsize=9, fontweight="bold", va="top")
    rows = [(f["rule"], [f["severity"].upper(), f"{f['message']} → {f['action']}", f["source"]])
            for f in review["findings"]]
    rows += [(rule, ["NOT CHECKED", why, ""]) for rule, why in review["not_checked"].items()]
    rows += [("note", ["", n, ""]) for n in review.get("notes") or []]
    colours = ["#b03a2e" if c[0] in ("CRIT", "NOT CHECKED") else "#d9822b" if c[0] == "WARN" else None
               for _, c in rows]
    _grid(fig.add_axes((0.015, 0.03, 0.97, 0.86)), ["Severity", "Finding and action", "Source"],
          rows or [("—", ["", "no findings", ""])], head_label="Rule", widths=(0.14, 0.08, 0.50, 0.28),
          colours=colours if rows else None, font=7.5)
    return fig


def _views_page(plt: Any, d: Mapping[str, Any], views: Any, size: Tuple[float, float], pages: int) -> Any:
    if hasattr(views, "savefig"):
        buffer = io.BytesIO()                    # through PNG: a figure already shown inline has no raster canvas
        views.savefig(buffer, format="png", dpi=150)
        buffer.seek(0)
        image = plt.imread(buffer)
    else:
        image = np.asarray(views)
    fig = plt.figure(figsize=size)
    _title_block(fig, d, pages, pages)
    ax = fig.add_axes((0.02, 0.03, 0.96, 0.87))
    ax.imshow(image)
    ax.set_axis_off()
    ax.set_title("The part in 3D", fontsize=9)
    return fig


def review_sheet(source: Union[PartDrawingSpec, str, Path], path: Optional[Union[str, Path]] = None, *,
                 views: Any = None, compare: Sequence[str] = DEFAULT_COMPARE, page: str = "A3") -> List[Any]:
    """The review sheet's pages (module docstring) as matplotlib figures, written as one PDF to ``path`` if given.

    Args:
        source: A `PartDrawingSpec`, or the path of a drawing.json (read and checked with `read_drawing`).
        path: Where to write the PDF.
        views: The part in 3D: a matplotlib figure (the bridge's ``show_views``) or an image array.
        compare: The tolerance sets shown side by side; any set the drawing uses is added.
        page: ``"A3"`` or ``"A4"``, landscape.

    Raises:
        DrawingError: no review on the drawing, or one that breaks C-DRW-04.
        ImportError: matplotlib is not installed.
    """
    d, profile = _source(source)
    if d.get("review") is None:
        raise DrawingError("a review sheet carries the design-for-moulding review (C-DRW-04): run dfm_check on "
                           "the part's measures and pass it to PartDrawingSpec(review=...)")
    rule_verdicts(d["review"])
    try:
        import matplotlib  # noqa: PLC0415
        from matplotlib.backends.backend_pdf import PdfPages  # noqa: PLC0415
        import matplotlib.pyplot as plt  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ImportError("the review sheet draws with matplotlib: pip install matplotlib") from exc
    del matplotlib
    size = PAGE_SIZES[page]
    pages = 4 if views is not None else 3
    figs = [_page_one(plt, d, profile, size, pages), _page_two(plt, d, size, pages, compare),
            _page_three(plt, d, size, pages)]
    if views is not None:
        figs.append(_views_page(plt, d, views, size, pages))
    if path is not None:
        with PdfPages(str(path), metadata={"Title": f"{d['part']['name']}: review sheet",
                                            "Subject": PURPOSE}) as pdf:
            for f in figs:
                pdf.savefig(f)
    return figs


def sheet_text(figs: Sequence[Any]) -> str:
    """Every text drawn on the pages, joined: what a reader of the sheet can see, for checks."""
    out = []
    for fig in figs:
        out.extend(t.get_text() for t in fig.findobj(lambda a: hasattr(a, "get_text") and a.get_text()))
    return "\n".join(out)


__all__ = ["DEFAULT_COMPARE", "MECHANISM_COLOURS", "PAGE_SIZES", "PURPOSE", "prescription_text", "render_table_svg",
           "review_sheet", "rule_verdicts", "sheet_text", "surface_table", "tolerance_text"]
