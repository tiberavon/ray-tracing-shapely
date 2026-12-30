"""
Python-specific module: matrix_sheet -- a first-order layout drawn twice: as a scene with its rays, and as its matrices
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
Matrix sheets
===============================================================================
`draw_matrix_sheet(layout, view=...)` draws a layout (`imaging.layout.Layout`)
as a scene with two or three paraxial rays, and under each gap and each power
its 2 x 2 matrix on (y, n u) (`imaging.matrices`), then their product, what
the product says, and a table of the rays. The rays are drawn from the
matrices, not traced: the sheet explains the paraxial model.

Views:

- ``"system"``: the light to the right, from the object (or, at infinity,
  the first surface) to the image; the marginal ray through the stop's rim
  and the chief ray through its centre.
- ``"entrance_pupil"``: the stop as an object, seen through the surfaces in
  front of it (`matrices.pupil_layout`): the light drawn to the left, from
  the stop out to where the pupil is, so the picture reads in the product's
  order. One ray from the stop's centre and two from its rim; the pupil is
  where they meet, virtual (dashed) when it lies behind the last surface.
- ``"exit_pupil"``: the same through the surfaces behind the stop, to the
  right.

The layout rules of a general sheet: a gap over three times the median gap is
drawn cut, its real length printed (squeezing a gap keeps a straight ray
straight, so every height stays true); an object at infinity starts with a
short lead before the first surface; glass between surfaces is shaded; the
matrices sit under their elements, pushed apart where they would touch, on a
second row when one is full; a pupil at infinity ends the walk at the last
surface, the system telecentric on that side; a stop with no surface on the
side asked has no sheet, only the note that the pupil is the stop.

The result (`MatrixSheet`) holds the SVG and every number drawn: the steps,
the product, its reading, the pupils and the ray table, so nothing has to be
read off the picture.
===============================================================================
"""
from __future__ import annotations

import dataclasses
import math
import statistics
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.svg_renderer import SVGRenderer
from .cardinal_drawing import draw_cardinal_points
from ..optical_elements.imaging.layout import Layout, layout_chief, layout_marginal
from ..optical_elements.imaging.matrices import (MatrixError, MatrixReading, MatrixStep, Pupils, layout_pupils,
                                                 layout_steps, pupil_layout, read_matrix, system_matrix, trace_steps)

__all__ = ["MatrixSheet", "VIEWS", "draw_matrix_sheet"]

_CARDINAL_LABELS = {"F": "F", "F_prime": "F\u2032", "P": "P", "P_prime": "P\u2032", "N": "N", "N_prime": "N\u2032"}

VIEWS = ("system", "entrance_pupil", "exit_pupil")

_CUT = 3.0          # a gap over this many median gaps is drawn cut
_RAY_COLOURS = ("#d62728", "#1f77b4", "#2ca02c")


@dataclass(frozen=True)
class MatrixSheet:
    """A drawn matrix sheet and every number on it.

    Attributes:
        svg: The drawing.
        view: "system", "entrance_pupil" or "exit_pupil".
        steps: The steps drawn, in the light's order (the product's rightmost first).
        product: Their product, ((A, B), (C, D)) on (y, n u); None with no steps.
        reading: What the product says (`matrices.read_matrix`); None with no steps.
        pupils: The layout's pupils, from its chief ray (`matrices.layout_pupils`); None if it has none.
        rays: The ray table: for each plane, its name, and each ray's y, u (the slope) and n u.
        notes: What the sheet says beside the numbers (a cut gap, a telecentric side, a pupil that is the stop).
    """

    svg: str
    view: str
    steps: Tuple[MatrixStep, ...]
    product: Optional[Tuple[Tuple[float, float], Tuple[float, float]]]
    reading: Optional[MatrixReading]
    pupils: Optional[Pupils]
    rays: Tuple[Dict[str, Any], ...]
    notes: Tuple[str, ...]

    def _repr_svg_(self) -> str:
        return self.svg

    def to_dict(self) -> Dict[str, Any]:
        """Its numbers as JSON (the SVG left out)."""
        def j(v: float) -> Any:
            return ("inf" if v > 0 else "-inf") if isinstance(v, float) and math.isinf(v) else v
        pupils = None if self.pupils is None else {k: j(v) for k, v in dataclasses.asdict(self.pupils).items()}
        return {"view": self.view, "steps": [s.to_dict() for s in self.steps],
                "product": None if self.product is None else [list(r) for r in self.product],
                "reading": None if self.reading is None else self.reading.to_dict(),
                "pupils": pupils, "rays": list(self.rays), "notes": list(self.notes)}


@dataclass
class _Drawn:
    """The layout as drawn: its steps (named by the original surfaces), the start plane's rays, which way the light
    goes, and the names of its planes."""

    layout: Layout
    steps: List[MatrixStep]
    rays: List[Tuple[str, float, float]]          # (name, y, n u) on the start plane
    leftward: bool
    plane_names: List[str]                        # the start plane and the plane after each gap
    stop_plane: Optional[int]                     # which plane is the stop
    end_label: str
    lead: float = 0.0                             # a lead before the start plane (an object at infinity)
    notes: List[str] = dataclasses.field(default_factory=list)


def _system(layout: Layout, stop_semi: float, object_height: Optional[float],
            field_angle_deg: Optional[float]) -> _Drawn:
    steps = layout_steps(layout)
    try:
        marginal = layout_marginal(layout, stop_semi=stop_semi)
        if layout.finite:
            chief = layout_chief(layout, height=-stop_semi if object_height is None else object_height)
        else:
            angle = 5.0 if field_angle_deg is None else field_angle_deg
            chief = layout_chief(layout, nu_bar=layout.object_index * math.tan(math.radians(angle)))
    except ValueError as exc:
        raise MatrixError(f"no rays to draw: {exc}") from None
    start = 0 if layout.finite else 1
    rays = [("marginal", marginal.heights[start], marginal.slopes[0]),
            ("chief", chief.heights[start], chief.slopes[0])]
    k = len(layout.powers)
    names = (["object"] if layout.finite else []) + [f"surface {j}" for j in range(1, k + 1)] + ["image"]
    stop_plane = layout.stop - (0 if layout.finite else 1)
    lead = 0.0 if layout.finite else 0.25 * max(sum(abs(t) for t in layout.spaces), 1e-9)
    return _Drawn(layout, steps, rays, False, names, stop_plane, "image", lead)


def _pupil_view(layout: Layout, side: str, stop_semi: float) -> Optional[_Drawn]:
    reached = pupil_layout(layout, side)
    if reached is None:
        return None
    notes: List[str] = []
    if math.isinf(reached.spaces[-1]):
        reached = reached.replace(spaces=(*reached.spaces[:-1], 0.0))
        notes.append(f"the {side} pupil is at infinity: the system is telecentric on that side; the walk ends at "
                     f"the last surface")
        end_label = "last surface"
    else:
        end_label = f"{side} pupil" + (" (virtual)" if reached.spaces[-1] < 0 else "")
    steps = layout_steps(reached)
    # name the surfaces as the layout does: in front of the stop walked backwards, behind it forwards
    k = layout.stop
    numbers = list(range(k - 1, 0, -1)) if side == "entrance" else list(range(k + 1, len(layout.powers) + 1))
    renamed, j = [], 0
    for s in steps:
        if s.kind == "power":
            renamed.append(dataclasses.replace(s, name=f"surface {numbers[j]}"))
            j += 1
        else:
            renamed.append(s)
    t0 = reached.object_distance
    nu_axial = 1.5 * stop_semi * reached.object_index / t0 if t0 > 0 else 0.1
    rays = [("centre", 0.0, nu_axial), ("rim", stop_semi, 0.0), ("rim, sloped", stop_semi, nu_axial)]
    names = ["stop"] + [f"surface {n}" for n in numbers] + [end_label]
    return _Drawn(reached, renamed, rays, side == "entrance", names, 0, end_label, notes=notes)


def _fmt(v: float, digits: int = 4, scale: float = 1.0) -> str:
    """A number to ``digits`` significant digits; round-off (below 1e-9 of ``scale``) as 0."""
    if abs(v) <= 1e-9 * max(abs(scale), 1e-300):
        return "0"
    text = f"{v:.{digits}g}"
    return "0" if float(text) == 0.0 else text


def _clean(M: Any) -> List[List[float]]:
    """A matrix with its round-off (below 1e-12 of its largest entry) set to 0."""
    rows = [[float(v) for v in row] for row in M]
    big = max(abs(v) for row in rows for v in row) or 1.0
    return [[0.0 if abs(v) <= 1e-12 * big else v for v in row] for row in rows]


def _entries(step: MatrixStep, digits: int) -> List[List[Any]]:
    (a, b), (c, d) = step.matrix
    if step.kind == "gap" and step.index != 1.0:
        b = f"{_fmt(step.value, digits)}/{_fmt(step.index, digits)}"
    return [[a, b], [c, d]]


def draw_matrix_sheet(layout: Layout, *, view: str = "system", stop_semi: float = 1.0,
                      object_height: Optional[float] = None, field_angle_deg: Optional[float] = None,
                      width: float = 1000.0, title: Optional[str] = None, digits: int = 4,
                      show_table: bool = True, show_cardinal: bool = False) -> MatrixSheet:
    """Draw ``layout`` as a scene with its rays and, under it, its matrices, their product and what it says.

    Args:
        layout: The system, to first order.
        view: "system", "entrance_pupil" or "exit_pupil" (see the module's note).
        stop_semi: The stop's semi-diameter: the marginal ray's height on it, the pupils' size.
        object_height: The chief ray's object height (a finite object; default: -stop_semi).
        field_angle_deg: The chief ray's field angle (an object at infinity; default: 5).
        width: The drawing's width in pixels; everything is sized from it.
        title: A title on top.
        digits: Significant digits of the numbers written.
        show_table: Draw the ray table under the reading.
        show_cardinal: Mark the cardinal points on the scene (`cardinal_drawing.draw_cardinal_points`), from the
            product's reading, and write them under it; the system view only, and not for an afocal system.

    Raises:
        MatrixError: An unknown view, or a layout with no rays to draw (a stop on the object or the image).
    """
    if view not in VIEWS:
        raise MatrixError(f"view is one of {VIEWS}, not {view!r}")
    try:
        pupils: Optional[Pupils] = layout_pupils(layout, stop_semi)
    except MatrixError:
        pupils = None
    if view == "system":
        drawn = _system(layout, stop_semi, object_height, field_angle_deg)
    else:
        side = view.split("_")[0]
        drawn = _pupil_view(layout, side, stop_semi)
        if drawn is None:
            note = (f"no surface {'in front of' if side == 'entrance' else 'behind'} the stop: the {side} pupil "
                    f"is the stop itself")
            return _note_only(view, note, width, title, pupils)
    W = float(width)
    fs = W / 75.0
    steps = drawn.steps
    product = system_matrix(steps)
    reading = read_matrix(product, n_in=drawn.layout.object_index, n_out=drawn.layout.indices[-1])
    traces = [trace_steps(steps, y, nu) for _, y, nu in drawn.rays]

    # the planes: the start, then one after each gap; their real positions and the index after each
    gaps = [s for s in steps if s.kind == "gap"]
    plane_rows = [0] + [i + 1 for i, s in enumerate(steps) if s.kind == "gap"]   # index into each trace
    lengths = [abs(g.value) for g in gaps if g.value != 0.0]
    cap = _CUT * statistics.median(lengths) if len(lengths) > 1 else math.inf
    notes = list(drawn.notes)
    shown = []
    for g in gaps:
        t = g.value
        if abs(t) > cap:
            shown.append(math.copysign(cap, t))
            notes.append(f"{g.name} is drawn cut: it is {_fmt(t, digits)} long")
        else:
            shown.append(t)
    X = [0.0]
    for t in shown:
        X.append(X[-1] + t)
    Xr = [0.0]                                    # the same planes at their real distances
    for g in gaps:
        Xr.append(Xr[-1] + g.value)
    lead_shown = min(drawn.lead, cap) if drawn.lead else 0.0
    # a virtual end (the last gap negative): the light really goes on past the last surface; draw a stretch of it
    onward = 0.35 * max(abs(t) for t in shown) if gaps and gaps[-1].value < 0 else 0.0
    lo, hi = min(X) - lead_shown, max(max(X), X[-2] + onward if onward else max(X))
    span = max(hi - lo, 1e-9)
    margin = 0.06 * W
    kx = (W - 2 * margin) / span

    def xd(x_real: float) -> float:
        offset = (x_real - lo) * kx
        return W - margin - offset if drawn.leftward else margin + offset

    # heights, and the rays on each plane
    def rays_on(i: int) -> List[Tuple[float, float]]:
        return [tr[plane_rows[i]] for tr in traces]

    lead_heights = []
    if drawn.lead:
        n0 = drawn.layout.object_index
        lead_heights = [y - lead_shown * nu / n0 for _, y, nu in drawn.rays]
    onward_heights = []
    if onward:
        n_end = gaps[-1].index
        last = plane_rows[-1] - 1        # the ray just before the last gap: after the last power
        onward_heights = [tr[last][0] + onward * tr[last][1] / n_end for tr in traces]
    hmax = max([abs(y) for tr in traces for y, _ in tr] + [abs(h) for h in lead_heights + onward_heights]
               + [stop_semi, 1e-9])

    # the vertical layout, top down, then flipped for the renderer (Y up)
    top = fs * (3.0 if title else 1.0)
    band = 0.32 * W
    axis_down = top + band / 2
    ky = 0.42 * band / hmax
    probe = SVGRenderer(width=W, height=W, viewbox=(0, 0, W, W))
    widths = [probe.draw_matrix({"x": 0, "y": 0}, _entries(s, digits), font_size=fs, label=s.name, digits=digits)
              for s in steps]
    # where each step's matrix would sit: under its element (a gap's middle, a power's surface)
    ideal, x_real = [], 0.0
    gi = 0
    for s in steps:
        if s.kind == "gap":
            ideal.append(xd(x_real + shown[gi] / 2))
            x_real += shown[gi]
            gi += 1
        else:
            ideal.append(xd(x_real))
    # leftward, the picture reads as the product is written (the last step first); rightward, in the light's order
    order = list(range(len(steps)))[::-1] if drawn.leftward else list(range(len(steps)))
    rows: List[List[Tuple[int, float]]] = [[]]
    right = margin * 0.5
    for i in order:
        w = widths[i]
        cx = max(ideal[i], right + 0.8 * fs + w / 2)
        if cx + w / 2 > W - margin * 0.5 and rows[-1]:
            rows.append([])
            right = margin * 0.5
            cx = max(margin * 0.5 + w / 2, right + w / 2)
        rows[-1].append((i, cx))
        right = cx + w / 2
    pitch = 6.0 * fs
    first_row = top + band + 2.5 * fs
    product_y = first_row + len(rows) * pitch + 0.5 * fs
    lines: List[str] = list(reading.statements)
    if pupils is not None and view == "system":
        lines += _pupil_lines(pupils, digits, max(abs(t) for t in drawn.layout.spaces))
    if any(n != 1.0 for n in (drawn.layout.object_index, *drawn.layout.indices)):
        lines.append("the matrices act on (y, n u); the table gives the slope u = (n u)/n as well")
    cardinal = reading.cardinal if show_cardinal and view == "system" else None
    if cardinal is not None:
        where = {k: (Xr[0] if not k.endswith("prime") else Xr[-1]) + v for k, v in cardinal.positions().items()}
        first = Xr[1] if drawn.layout.finite else Xr[0]
        lines.append("cardinal points, from the first surface: " + ";  ".join(
            f"{_CARDINAL_LABELS[k]} {_fmt(v - first, digits)}" for k, v in where.items()))
    lines += notes
    text_y = product_y + 4.5 * fs
    table = _table(drawn, traces, plane_rows, digits)
    table_y = text_y + (len(lines) + 1) * 1.5 * fs
    H = table_y + ((len(table) + 2) * 1.4 * fs if show_table else 0.0) + fs

    r = SVGRenderer(width=W, height=H, viewbox=(0, 0, W, H), metadata_level="standard")

    def P(x: float, y_down: float) -> Dict[str, float]:
        return {"x": x, "y": H - y_down}

    def Y(y: float) -> float:
        return axis_down - ky * y

    if title:
        r.draw_text(P(W / 2, 0.8 * fs), title, anchor="middle", valign="top", font_size=1.5 * fs, font_weight="bold")
    left_end = xd(lo) if not drawn.leftward else xd(hi)
    right_end = xd(hi) if not drawn.leftward else xd(lo)
    r.draw_centerline_segment(P(min(left_end, right_end) - 0.5 * margin, axis_down),
                              P(max(left_end, right_end) + 0.5 * margin, axis_down), id_str="axis",
                              stroke_width=0.08 * fs)
    # glass between surfaces
    for gi, g in enumerate(gaps):
        if g.index != 1.0 and shown[gi] != 0.0:
            xa, xb = sorted((xd(X[gi]), xd(X[gi + 1])))
            hh = 1.05 * ky * hmax
            r.draw_glass_path([{"x": xa, "y": H - axis_down + hh, "arc": False},
                               {"x": xb, "y": H - axis_down + hh, "arc": False},
                               {"x": xb, "y": H - axis_down - hh, "arc": False},
                               {"x": xa, "y": H - axis_down - hh, "arc": False}],
                              fill="#9ecae1", fill_opacity=0.25, stroke="none", stroke_width=0)
    # cut gaps: a break mark on the axis
    for gi, g in enumerate(gaps):
        if abs(g.value) > cap:
            xm = xd(X[gi] + shown[gi] / 2)
            for dx in (-0.4 * fs, 0.4 * fs):
                r.draw_line_segment(P(xm + dx - 0.4 * fs, axis_down + fs), P(xm + dx + 0.4 * fs, axis_down - fs),
                                    color="black", stroke_width=0.12 * fs)
    # the surfaces
    plane = 0
    for s in steps:
        if s.kind == "gap":
            plane += 1
            continue
        x = xd(X[plane])
        reach = max(abs(y) for y, _ in rays_on(plane)) if traces else hmax
        half = max(1.15 * ky * reach, 0.15 * band)
        if s.value != 0.0:
            r.draw_lens(P(x, axis_down + half), P(x, axis_down - half), 1.0 / s.value, color="#08519c",
                        stroke_width=0.18 * fs)
        else:
            r.draw_line_segment(P(x, axis_down + half), P(x, axis_down - half), color="gray", stroke_width=0.1 * fs)
        r.draw_text(P(x, axis_down - half - 0.5 * fs), s.name, anchor="middle", font_size=0.85 * fs,
                    color="#08519c")
    # the stop, and the end plane
    if drawn.stop_plane is not None:
        xs = xd(X[drawn.stop_plane])
        for sign in (1, -1):
            r.draw_line_segment(P(xs, Y(sign * stop_semi)), P(xs, Y(sign * (stop_semi + 0.35 * hmax))),
                                color="black", stroke_width=0.3 * fs)
        r.draw_text(P(xs, Y(-(stop_semi + 0.35 * hmax)) + 1.2 * fs), "stop", anchor="middle", font_size=0.85 * fs)
    if view == "system" and drawn.layout.finite:
        y_obj = drawn.rays[1][1]
        if y_obj != 0.0:
            r.draw_annotation_vector(P(xd(0.0), axis_down), (0.0, math.copysign(1.0, y_obj)),
                                     ky * abs(y_obj), color="black", arrowhead_size=0.8 * fs,
                                     stroke_width=0.2 * fs)
        r.draw_text(P(xd(0.0), axis_down + 0.45 * band + 1.1 * fs), "object", anchor="middle", font_size=0.85 * fs)
    xe = xd(X[-1])
    r.draw_line_segment(P(xe, axis_down - 0.45 * band), P(xe, axis_down + 0.45 * band), color="#555555",
                        stroke_width=0.06 * fs)
    r.draw_text(P(xe, axis_down + 0.45 * band + 1.1 * fs), drawn.end_label, anchor="middle", font_size=0.85 * fs)
    if cardinal is not None:
        def to_shown(v: float) -> float:
            for i, g in enumerate(gaps):
                a, b = Xr[i], Xr[i + 1]
                if min(a, b) <= v <= max(a, b) and a != b:
                    return X[i] + (v - a) / (b - a) * (X[i + 1] - X[i])
            return X[0] + (v - Xr[0]) if v < min(Xr) else X[-1] + (v - Xr[-1])
        draw_cardinal_points(r, where, x_of=lambda v: xd(to_shown(v)), axis_y=H - axis_down, height=0.4 * band,
                             font_size=0.85 * fs, digits=digits,
                             x_range=(min(left_end, right_end) - 0.5 * margin, max(left_end, right_end) + 0.5 * margin))
    # the rays
    for k, ((name, _, _), tr) in enumerate(zip(drawn.rays, traces)):
        colour = _RAY_COLOURS[k % len(_RAY_COLOURS)]
        if drawn.lead:
            _segment(r, P(xd(-lead_shown), Y(lead_heights[k])), P(xd(0.0), Y(tr[0][0])), colour, fs, False)
        if onward:
            _segment(r, P(xd(X[-2]), Y(tr[plane_rows[-2]][0])), P(xd(X[-2] + onward), Y(onward_heights[k])),
                     colour, fs, False)
        for gi in range(len(gaps)):
            a, b = tr[plane_rows[gi]], tr[plane_rows[gi + 1]]
            _segment(r, P(xd(X[gi]), Y(a[0])), P(xd(X[gi + 1]), Y(b[0])), colour, fs, gaps[gi].value < 0)
        r.draw_text(P(margin * 0.3 if not drawn.leftward else W - margin * 0.3, top + 1.2 * fs * (k + 1)), name,
                    anchor="start" if not drawn.leftward else "end", font_size=0.85 * fs, color=colour)
    # the matrices, with a leader to their element
    for ri, row in enumerate(rows):
        cy = first_row + ri * pitch + 1.6 * fs
        for i, cx in row:
            r.draw_matrix(P(cx, cy), _entries(steps[i], digits), font_size=fs, label=steps[i].name, digits=digits,
                          element_id=f"matrix-{i + 1}")
            r.draw_line_segment(P(ideal[i], axis_down + 0.47 * band), P(cx, cy - 1.7 * fs), color="#bbbbbb",
                                stroke_width=0.05 * fs)
    # the product, in the order it is written: the last step on the left
    written = " · ".join(s.name for s in reversed(steps))
    r.draw_text(P(margin * 0.5, product_y), f"M = {written} =", font_size=fs)
    est = len(f"M = {written} =") * 0.6 * fs
    shown_product = _clean(product)
    pw = SVGRenderer(width=W, height=W, viewbox=(0, 0, W, W)).draw_matrix(
        {"x": 0, "y": 0}, shown_product, font_size=fs, digits=digits)
    r.draw_matrix(P(min(margin * 0.5 + est + 0.8 * fs + pw / 2, W - pw / 2 - fs), product_y), shown_product,
                  font_size=fs, digits=digits, element_id="matrix-product")
    for k, line in enumerate(lines):
        r.draw_text(P(margin * 0.5, text_y + k * 1.5 * fs), line, font_size=0.9 * fs)
    if show_table:
        _draw_table(r, P, table, table_y, margin, fs, [n for n, _, _ in drawn.rays], hmax)
    return MatrixSheet(svg=r.to_string(), view=view, steps=tuple(steps),
                       product=tuple(tuple(float(v) for v in row) for row in product), reading=reading,
                       pupils=pupils, rays=tuple(table), notes=tuple(notes))


def _segment(r: SVGRenderer, a: Dict[str, float], b: Dict[str, float], colour: str, fs: float, virtual: bool) -> None:
    line = r.dwg.line(start=(a["x"], a["y"]), end=(b["x"], b["y"]), stroke=colour, stroke_width=0.12 * fs)
    if virtual:
        line["stroke-dasharray"] = f"{0.6 * fs:.3g},{0.4 * fs:.3g}"
    r.layer_rays.add(line)


def _pupil_lines(p: Pupils, digits: int, scale: float) -> List[str]:
    out = []
    for side, d, rad, where in (("entrance", p.entrance_distance, p.entrance_radius, "the first surface"),
                                ("exit", p.exit_distance, p.exit_radius, "the last surface")):
        if math.isinf(d):
            out.append(f"{side} pupil: at infinity (telecentric on that side)")
        else:
            if _fmt(d, digits, scale) == "0":
                out.append(f"{side} pupil: at {where}, radius {_fmt(rad, digits)}")
            else:
                out.append(f"{side} pupil: {_fmt(abs(d), digits)} {'after' if d >= 0 else 'before'} {where}, "
                           f"radius {_fmt(rad, digits)}")
    return out


def _table(drawn: _Drawn, traces: Sequence[Sequence[Tuple[float, float]]], plane_rows: Sequence[int],
           digits: int) -> List[Dict[str, Any]]:
    media = [drawn.layout.object_index] + [s.index for s in drawn.steps if s.kind == "gap"]
    out = []
    for i, row in enumerate(plane_rows):
        n = media[i] if i < len(media) else media[-1]
        entry: Dict[str, Any] = {"plane": drawn.plane_names[i] if i < len(drawn.plane_names) else f"plane {i}",
                                 "index": n}
        for (name, _, _), tr in zip(drawn.rays, traces):
            y, nu = tr[row]
            entry[name] = {"y": y, "u": nu / n, "nu": nu}
        out.append(entry)
    return out


def _draw_table(r: SVGRenderer, P, table: Sequence[Dict[str, Any]], y0: float, margin: float, fs: float,
                names: Sequence[str], hmax: float) -> None:
    size = 0.85 * fs
    char = 0.62 * size
    head = [f"{n}: {q}" for n in names for q in ("y", "u")]
    first = (max(len("plane"), *(len(str(e["plane"])) for e in table)) + 2) * char
    cols = [(max(len(h), 9) + 2) * char for h in head]
    x = margin * 0.5
    r.draw_text(P(x, y0), "plane", font_size=size, font_weight="bold")
    rights, edge = [], x + first
    for w in cols:
        edge += w
        rights.append(edge)
    for h, right in zip(head, rights):
        r.draw_text(P(right, y0), h, anchor="end", font_size=size, font_weight="bold")
    for i, entry in enumerate(table, 1):
        y = y0 + i * 1.4 * fs
        r.draw_text(P(x, y), str(entry["plane"]), font_size=size)
        j = 0
        for n in names:
            for q in ("y", "u"):
                scale = hmax if q == "y" else 1.0
                r.draw_text(P(rights[j], y), _fmt(entry[n][q], scale=scale), anchor="end", font_size=size)
                j += 1


def _note_only(view: str, note: str, width: float, title: Optional[str], pupils: Optional[Pupils]) -> MatrixSheet:
    W = float(width)
    fs = W / 75.0
    H = fs * (6.0 if title else 4.0)
    r = SVGRenderer(width=W, height=H, viewbox=(0, 0, W, H), metadata_level="standard")
    y = 1.5 * fs
    if title:
        r.draw_text({"x": W / 2, "y": H - 0.8 * fs}, title, anchor="middle", valign="top", font_size=1.5 * fs,
                    font_weight="bold")
        y += 2.0 * fs
    r.draw_text({"x": W / 2, "y": H - y}, note, anchor="middle", valign="top", font_size=fs)
    return MatrixSheet(svg=r.to_string(), view=view, steps=(), product=None, reading=None, pupils=pupils,
                       rays=(), notes=(note,))
