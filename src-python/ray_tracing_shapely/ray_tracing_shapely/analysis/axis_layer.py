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

Each element bound to an axis (`symmetry.misalignment`) gets a link: a thin
line from its centre to the foot on the axis. Its offsets are drawn
magnified: the decenter as an arrow across the axis, ``magnify`` times its
length, and the tilt as the element's own line turned ``magnify`` times its
angle. Both are coloured by status, as the symmetry residuals are. Every
element carries its numbers as ``data-*`` attributes.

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
STATUS_COLOUR = {"holds": "#2f855a", "broken": "#c53030", "unresolved": "#718096"}


def _pt(p: XY) -> XY:
    return (round(p[0], 9), round(p[1], 9))


def _layer(renderer: Any) -> Any:
    if not hasattr(renderer, "layer_axes"):
        renderer.layer_axes = renderer.dwg.add(renderer.dwg.g(
            id="layer-axes", transform="scale(1, -1)",
            **{"inkscape:groupmode": "layer", "inkscape:label": "Axes"}))
    return renderer.layer_axes


def draw_axis_layer(renderer: Any, scene: Any, *, pixel: Optional[float] = None, magnify: float = 20.0,
                    tol: Optional[float] = None, angle_tol_deg: Optional[float] = None,
                    flux: Optional[Dict[str, Dict[str, float]]] = None, flux_px: float = 40.0) -> Any:
    """Draw the scene's symmetry axes, and each bound element's link and offsets, onto ``renderer``.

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
        The layer group (``id="layer-axes"``); nothing is added if the scene has no axis.
    """
    from ..optical_elements import symmetry as sym  # noqa: PLC0415
    axes = sym.scene_axes(scene)
    if not axes:
        return None
    vb = renderer.user_viewbox
    px = pixel if pixel is not None else vb[2] / renderer.width
    centre = (vb[0] + vb[2] / 2, vb[1] + vb[3] / 2)
    reach = math.hypot(vb[2], vb[3])
    dwg = renderer.dwg
    layer = _layer(renderer)
    for axis in axes.values():
        d, p = axis.direction, axis.point
        t = (centre[0] - p[0]) * d[0] + (centre[1] - p[1]) * d[1]
        foot = (p[0] + t * d[0], p[1] + t * d[1])
        a = (foot[0] - reach * d[0], foot[1] - reach * d[1])
        b = (foot[0] + reach * d[0], foot[1] + reach * d[1])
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
        at = (foot[0] + 0.35 * vb[3] * d[0] + 6 * px * n[0], foot[1] + 0.35 * vb[3] * d[1] + 6 * px * n[1])
        label = dwg.text(f"{sym.GENERATORS[axis.generator]} {axis.name}", insert=(at[0], -at[1]),
                         fill=AXIS_COLOUR, font_size=f"{11 * px:.6g}px", font_family="sans-serif",
                         transform="scale(1, -1)")
        label["class"] = "axis-label"
        group.add(label)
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


__all__ = ["AXIS_COLOUR", "STATUS_COLOUR", "draw_axis_layer"]
