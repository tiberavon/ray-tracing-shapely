"""
Python-specific module: axis layer -- the scene's symmetry axes drawn, and how far each bound element is off its axis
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
PYTHON-SPECIFIC MODULE: axis layer
===============================================================================
Each `symmetry.SymmetryAxis` of the scene is drawn as a dash-dot line across
the view, with its generator's glyph (⟳ revolve, ⇥ extrude, ⇋ mirror only)
and its name. The line carries ``data-axis`` (its name), so a view can pick it
and drag it.

An axis a fold turned from another (its ``after``) is drawn from its point
on, and the other as far as there, with a dot where they meet.

Each element bound to an axis (`symmetry.misalignment`) gets a link: a thin
line from its centre to the foot on the axis. Its offsets are drawn
magnified: the decenter as an arrow across the axis, ``magnify`` times its
length, and the tilt as the element's own line turned ``magnify`` times its
angle. Both are coloured by status, as the symmetry residuals are. Every
element carries its numbers as ``data-*`` attributes.

Each construction line across an axis (`symmetry.AcrossLine`, as the block
`across_axis` gives) is a faint grey line, a little longer than what stands
on it, with a dot where it crosses the axis: the point distances along the
axis are measured to.

The net light crossing an axis (`axis_flux`), where the caller gives it
(``flux``: it is measured or computed, not here), is a short bar across the
axis at the middle of its segment, on the side that gains light, its length
proportional to the value, with the value written by it.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

XY = Tuple[float, float]

#: The colours of an axis and of a bound element's status.
AXIS_COLOUR = "#2b6cb0"
#: The colour and opacity of a construction line across an axis.
ACROSS_COLOUR, ACROSS_OPACITY = "#718096", 0.5
STATUS_COLOUR = {"holds": "#2f855a", "broken": "#c53030", "unresolved": "#718096"}


def _pt(p: XY) -> XY:
    return (round(p[0], 9), round(p[1], 9))


def _layer(renderer: Any) -> Any:
    if not hasattr(renderer, "layer_axes"):
        renderer.layer_axes = renderer.dwg.add(renderer.dwg.g(
            id="layer-axes", transform="scale(1, -1)",
            **{"inkscape:groupmode": "layer", "inkscape:label": "Axes"}))
    return renderer.layer_axes


def _draw_across(dwg: Any, layer: Any, line: Any, px: float) -> None:
    """One line across an axis: from end to end and to the axis, and on past both by a quarter (20 pixels at least)."""
    (x1, y1), (x2, y2) = line.p1, line.p2
    length = math.dist(line.p1, line.p2)
    u = ((x2 - x1) / length, (y2 - y1) / length)
    foot = (line.point[0] - x1) * u[0] + (line.point[1] - y1) * u[1]
    past = max(0.25 * length, 20 * px)
    lo, hi = min(0.0, foot) - past, max(length, foot) + past
    group = layer.add(dwg.g())
    group["class"] = "across-axis"
    group["data-point"] = f"{line.point[0]:.9g},{line.point[1]:.9g}"
    group.set_desc(title=f"across the axis at ({line.point[0]:.6g}, {line.point[1]:.6g}), {length:.6g} wide")
    drawn = dwg.line(start=_pt((x1 + lo * u[0], y1 + lo * u[1])), end=_pt((x1 + hi * u[0], y1 + hi * u[1])),
                     stroke=ACROSS_COLOUR, stroke_opacity=ACROSS_OPACITY, stroke_width=px)
    drawn["class"] = "across-line"
    group.add(drawn)
    dot = dwg.circle(center=_pt(line.point), r=3 * px, fill=AXIS_COLOUR)
    dot["class"] = "across-point"
    group.add(dot)


def draw_axis_layer(renderer: Any, scene: Any, *, pixel: Optional[float] = None, magnify: float = 20.0,
                    tol: Optional[float] = None, angle_tol_deg: Optional[float] = None,
                    flux: Optional[Dict[str, Dict[str, float]]] = None, flux_px: float = 40.0) -> Any:
    """Draw the scene's symmetry axes, the construction lines across them, and each bound element's link and offsets, onto ``renderer``.

    Args:
        renderer: An `SVGRenderer`; its view sets the lines' extent and, unless ``pixel`` does, one pixel.
        scene: The scene whose axes (`symmetry.scene_axes`) and bindings are drawn.
        pixel: One screen pixel in scene units.
        magnify: How many times the decenter arrow and the tilt are drawn larger than they are.
        tol, angle_tol_deg: The tolerances the status is read against (default: `symmetry`'s).
        flux: Per axis name, ``{"value", "start", "end"}``: the net light crossing it toward its right
            (`axis_flux`) over that segment, drawn as a bar.
        flux_px: The bar's length, in pixels, for the largest value given.

    Returns:
        The layer group (``id="layer-axes"``); nothing is added if the scene has no axis and no line
        across one.
    """
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    axes = sym.scene_axes(scene)
    lines = sym.across_lines(scene)
    if not axes and not lines:
        return None
    vb = renderer.user_viewbox
    px = pixel if pixel is not None else vb[2] / renderer.width
    centre = (vb[0] + vb[2] / 2, vb[1] + vb[3] / 2)
    reach = math.hypot(vb[2], vb[3])
    dwg = renderer.dwg
    layer = _layer(renderer)
    for across in lines:
        _draw_across(dwg, layer, across, px)
    for axis in axes.values():
        d, p = axis.direction, axis.point
        # along the axis, from its point: where it is drawn from and to
        first = 0.0 if axis.after is not None else -math.inf
        last = max(((o.point[0] - p[0]) * d[0] + (o.point[1] - p[1]) * d[1]
                    for o in axes.values() if o.after == axis.name), default=math.inf)
        t = (centre[0] - p[0]) * d[0] + (centre[1] - p[1]) * d[1]
        lo, hi = max(t - reach, first), min(t + reach, last)
        if hi <= lo:
            continue                                            # none of it is in the view
        a = (p[0] + lo * d[0], p[1] + lo * d[1])
        b = (p[0] + hi * d[0], p[1] + hi * d[1])
        group = layer.add(dwg.g(id=f"axis-{axis.name}"))
        group["data-axis"] = axis.name
        group["data-generator"] = axis.generator
        group["data-point"] = f"{p[0]:.9g},{p[1]:.9g}"
        group["data-direction"] = f"{d[0]:.9g},{d[1]:.9g}"
        line = dwg.line(start=_pt(a), end=_pt(b), stroke=AXIS_COLOUR, stroke_width=1.2 * px,
                        stroke_dasharray=f"{12 * px:.6g} {3 * px:.6g} {2 * px:.6g} {3 * px:.6g}")
        line["class"] = "axis-line"
        line.set_desc(title=f"axis {axis.name} ({axis.generator})")
        group.add(line)
        # a wide transparent copy, so the line is easy to pick
        grab = dwg.line(start=_pt(a), end=_pt(b), stroke="black", stroke_opacity=0, stroke_width=8 * px)
        grab["class"] = "axis-grab"
        group.add(grab)
        n = (d[1], -d[0])                                       # the axis's right
        here = min(max(t + 0.35 * vb[3], lo), hi - min(0.1 * vb[3], 0.5 * (hi - lo)))
        at = (p[0] + here * d[0] + 6 * px * n[0], p[1] + here * d[1] + 6 * px * n[1])
        label = dwg.text(f"{sym.GENERATORS[axis.generator]} {axis.name}", insert=(at[0], -at[1]),
                         fill=AXIS_COLOUR, font_size=f"{11 * px:.6g}px", font_family="sans-serif",
                         transform="scale(1, -1)")
        label["class"] = "axis-label"
        group.add(label)
        if axis.after is not None:
            dot = dwg.circle(center=_pt(p), r=3 * px, fill=AXIS_COLOUR)
            dot["class"] = "axis-fold"
            group.add(dot)
    kw = {} if tol is None else {"tol": tol}
    if angle_tol_deg is not None:
        kw["angle_tol_deg"] = angle_tol_deg
    for m in sym.misalignment(scene, **kw):
        _draw_binding(dwg, layer, scene, sym, axes.get(m.axis), m, px, magnify)
    biggest = max((abs(f["value"]) for f in (flux or {}).values()), default=0.0)
    for name, f in (flux or {}).items():
        axis = axes.get(name)
        if axis is None:
            continue
        u, p = axis.direction, axis.point
        mid = 0.5 * (f["start"] + f["end"])
        at = (p[0] + mid * u[0], p[1] + mid * u[1])
        n = (u[1], -u[0])
        length = (flux_px * px * f["value"] / biggest) if biggest > 0 else 0.0
        tip = (at[0] + length * n[0], at[1] + length * n[1])
        bar = dwg.line(start=_pt(at), end=_pt(tip), stroke="#c05621", stroke_width=5 * px, stroke_linecap="butt")
        bar["class"] = "axis-flux"
        bar["data-axis"] = name
        bar["data-flux"] = f"{f['value']:.6g}"
        bar.set_desc(title=f"net light across {name}: {f['value']:+.4g} toward its "
                           f"{'right' if f['value'] >= 0 else 'left'}")
        group = layer.add(dwg.g(id=f"flux-{name}"))
        group.add(bar)
        label = dwg.text(f"{f['value']:+.3g}", insert=(tip[0] + 4 * px * (1 if length >= 0 else -1) * n[0],
                                                     -(tip[1] + 4 * px * n[1])),
                         fill="#c05621", font_size=f"{10 * px:.6g}px", font_family="sans-serif",
                         transform="scale(1, -1)", text_anchor="start" if length >= 0 else "end")
        label["class"] = "axis-flux-label"
        group.add(label)
    return layer


def _draw_binding(dwg: Any, layer: Any, scene: Any, sym: Any, axis: Any, m: Any, px: float,
                  magnify: float) -> None:
    colour = STATUS_COLOUR.get(m.status, STATUS_COLOUR["unresolved"])
    group = layer.add(dwg.g(id=f"bound-{m.element}-{m.axis}"))
    group["class"] = "axis-binding"
    group["data-element"] = m.element
    group["data-bound-axis"] = m.axis
    group["data-status"] = m.status
    group["data-decenter"] = f"{m.decenter:.6g}" if math.isfinite(m.decenter) else "inf"
    group["data-tilt-deg"] = f"{m.tilt_deg:.6g}" if math.isfinite(m.tilt_deg) else "inf"
    group.set_desc(title=f"{m.element} on {m.axis}: {m.status}, decenter {m.decenter:+.3g}, "
                         f"tilt {m.tilt_deg:+.3g}°" + (f" ({m.detail})" if m.detail else ""))
    if axis is None or m.status == "unresolved":
        return
    try:
        centre = sym._centre(scene, m.element)
        own = sym.own_line(sym._object(scene, m.element))
    except Exception:                                          # noqa: BLE001 -- the numbers are kept
        return
    d = own.direction
    t = (centre[0] - own.point[0]) * d[0] + (centre[1] - own.point[1]) * d[1]
    on_own = (own.point[0] + t * d[0], own.point[1] + t * d[1])
    a, p = axis.direction, axis.point
    s = (on_own[0] - p[0]) * a[0] + (on_own[1] - p[1]) * a[1]
    foot = (p[0] + s * a[0], p[1] + s * a[1])
    n = (a[1], -a[0])
    link = dwg.line(start=_pt(on_own), end=_pt(foot), stroke=colour, stroke_width=0.8 * px,
                    stroke_dasharray=f"{2 * px:.6g} {2 * px:.6g}")
    link["class"] = "axis-link"
    group.add(link)
    tip = (foot[0] + magnify * m.decenter * n[0], foot[1] + magnify * m.decenter * n[1])
    if abs(m.decenter) * magnify > 0.5 * px:
        arrow = dwg.line(start=_pt(foot), end=_pt(tip), stroke=colour, stroke_width=1.6 * px)
        arrow["class"] = "axis-decenter"
        group.add(arrow)
    if abs(m.tilt_deg) > 0:
        ang = math.radians(magnify * m.tilt_deg)
        ca, sa = math.cos(ang), math.sin(ang)
        r = (ca * a[0] - sa * a[1], sa * a[0] + ca * a[1])
        half = 30 * px
        tilt = dwg.line(start=_pt((tip[0] - half * r[0], tip[1] - half * r[1])),
                        end=_pt((tip[0] + half * r[0], tip[1] + half * r[1])), stroke=colour, stroke_width=1.2 * px)
        tilt["class"] = "axis-tilt"
        group.add(tilt)
    glyph = dwg.circle(center=_pt(on_own), r=3 * px, fill="white", stroke=colour, stroke_width=1.2 * px)
    glyph["class"] = "axis-link-glyph"
    group.add(glyph)


__all__ = ["ACROSS_COLOUR", "ACROSS_OPACITY", "AXIS_COLOUR", "STATUS_COLOUR", "draw_axis_layer"]
