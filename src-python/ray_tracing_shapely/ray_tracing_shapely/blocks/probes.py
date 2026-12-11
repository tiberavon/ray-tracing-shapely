"""
Python-specific module: block probes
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
What happens to the light along an axis, as a block
===============================================================================
    trace --+--> probes
    axis ---+

`probes` lays lines across an axis, evenly from one place along it to another,
and tells what crosses each: how much of the light that came in at the first
goes on, how much comes back, and between which edges it goes. So it shows
**where** light is lost, where a reading at the end only shows that it was.

- **They are not detectors.** They are laid on the trace afterwards, over the
  rays' own paths, and nothing is added to the scene.
- **Which light.** What crosses the first probe, the way the axis points; and
  all it leads to after: what is reflected, refracted, split. Light that gets
  further along without crossing the first is not counted.
- **Forward and back.** Light that turns round is counted each time it crosses
  a probe, as forward or as back. ``net``, the first less the second, is what
  got past for good, so it falls only where light is absorbed, or leaves along
  no probe; where light turns round, forward and back fall together.
- **Its etendue.** A ray crossing a probe is a point: its place along the probe,
  and n sin of its angle to the axis. The area the rays cover there is the
  forward light's etendue (`analysis.phase_space`). A good optic keeps it:
  the light gets narrower and its angles wider. It falls where light is lost,
  and grows where the light is scattered.
- **On a probe.** What ends on a probe has not crossed it. A receiver that
  absorbs, standing at the last one, would read nothing: end just before it.
===============================================================================
"""

from __future__ import annotations

import warnings
from typing import Any, Dict, List, Optional

import numpy as np

from ..analysis.phase_space import covered
from .chain import FEW_HITS
from .placing import _AXIS_INPUT, _MM
from .registry import block
from .types import INTEGER, JSON, NUMBER, PICTURE, TRACE, BlockTypeError, BlockWarning, Optional_, Picture, Trace

#: The most probes: more would be a smear in the picture.
MOST_PROBES = 200
#: The part of the light between a probe's ``left`` and ``right``.
WITHIN = 0.9
#: A ray weaker than this part of the brightest at its probe is left out of the etendue.
FAINT = 0.01
#: The most probes whose phase space is drawn, and the dots in each.
_PANELS, _DOTS = 5, 350
#: A ray's end this near a probe, in mm, is on it.
_ON_IT = 1e-9


def _warn(message: str) -> None:
    warnings.warn(f"probes: {message}", BlockWarning, stacklevel=3)


def _edges(offset: np.ndarray, light: np.ndarray) -> Any:
    """The two offsets between which the middle `WITHIN` of the light goes."""
    order = np.argsort(offset)
    upto = np.cumsum(light[order])
    cut = 0.5 * (1.0 - WITHIN) * upto[-1]
    return tuple(float(offset[order][min(int(np.searchsorted(upto, c)), len(order) - 1)]) for c in (cut, upto[-1] - cut))


def _followed(segments: List[Any], entering: np.ndarray) -> np.ndarray:
    """Which segments are ``entering`` ones, or come of one."""
    index = {s.uuid: i for i, s in enumerate(segments)}
    parent = [index.get(s.parent_uuid, -1) for s in segments]
    known = np.where(entering, 1, -1).tolist()                  # 1 followed, 0 not, -1 not yet known
    for i in range(len(segments)):
        chain, k = [], i
        while k >= 0 and known[k] < 0:
            chain.append(k)
            k = parent[k]
        verdict = known[k] if k >= 0 else 0
        for j in chain:
            known[j] = verdict
    return np.array(known) == 1


def _nothing(told: str) -> Picture:
    return Picture('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 40" width="360" height="40" font-family="sans-serif" '
                   f'font-size="13"><rect width="100%" height="100%" fill="white"/><text x="12" y="25">{told}</text></svg>')


def _phase_space(panels: List[Dict[str, Any]]) -> Picture:
    """The rays at some of the probes, each a dot at its place and n sin of its angle, and the region they cover."""
    if not panels:
        return _nothing("no light crosses the first probe")
    left, top, side, step = 58, 30, 150, 164
    reach, most = (max(float(np.abs(p["points"][:, i]).max()) for p in panels) or 1.0 for i in (0, 1))

    def at(point: Any, x0: float) -> str:
        return f"{x0 + side / 2 * (1.0 + 0.95 * point[0] / reach):.1f},{top + side / 2 * (1.0 - 0.95 * point[1] / most):.1f}"

    def told(area: float) -> str:
        return f"{area:.3g}" if area > 1e-3 * 4.0 * reach * most else "0"

    out = [f'<text x="{left - 6}" y="{top + side / 2 * (1.0 - 0.95 * v / most) + 4:.1f}" text-anchor="end">{v:.2g}</text>'
           for v in (-most, 0.0, most)]
    for k, panel in enumerate(panels):
        x0 = left + k * step
        out.append(f'<rect x="{x0}" y="{top}" width="{side}" height="{side}" fill="none" stroke="#999"/>')
        for part in getattr(panel["region"], "geoms", [panel["region"]]):
            if not part.is_empty:
                rings = "".join("M" + " L".join(at(c, x0) for c in ring.coords) + " Z" for ring in (part.exterior, *part.interiors))
                out.append(f'<path d="{rings}" fill="#8a6bb5" fill-opacity="0.35" fill-rule="evenodd" stroke="#6a4a9a"/>')
        points = panel["points"]
        some = points[np.linspace(0, len(points) - 1, min(len(points), _DOTS)).astype(int)]
        out += [f'<circle cx="{xy[0]}" cy="{xy[1]}" r="0.9" fill="#222"/>' for xy in (at(c, x0).split(",") for c in some)]
        out += [f'<text x="{x0 + side / 2}" y="{top - 8}" text-anchor="middle">{panel["along"]:.4g} mm along</text>',
                f'<text x="{x0 + side / 2}" y="{top + side + 32}" text-anchor="middle">étendue {told(panel["region"].area)} mm</text>',
                f'<text x="{x0 + side / 2}" y="{top + side + 15}" text-anchor="middle">0</text>']
        out += [f'<text x="{x0 + 2}" y="{top + side + 15}">{-reach / 0.95:.3g}</text>',
                f'<text x="{x0 + side - 2}" y="{top + side + 15}" text-anchor="end">{reach / 0.95:.3g}</text>']
    wide, tall = left + len(panels) * step + 6, top + side + 64
    return Picture(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide} {tall}" width="{wide}" height="{tall}" '
                   'font-family="sans-serif" font-size="12" fill="#333"><rect width="100%" height="100%" fill="white"/>' + "".join(out)
                   + f'<text x="{left}" y="{tall - 10}">each dot a ray: across, its place in mm; up, n sin of its angle to the axis</text></svg>')


def _drawn(rows: List[Dict[str, Any]]) -> Picture:
    """Above, the light at each probe; below, the edges it goes between."""
    left, wide, top, high, below, tall = 58, 420, 34, 130, 206, 110
    first, last = rows[0]["along"], rows[-1]["along"]
    whole = rows[0]["etendue"]
    rows = [{**r, "kept": r["etendue"] / whole if whole else 0.0} for r in rows]
    most = max(1.0, *(r["forward"] for r in rows), *(min(r["kept"], 2.0) for r in rows)) * 1.05
    reach = max(max(abs(r["left"]), abs(r["right"])) for r in rows if r["left"] is not None) or 1.0

    def x(along: float) -> float:
        return left + (along - first) / (last - first) * wide

    def line(key: str, colour: str, dashed: bool = False) -> str:
        points = " ".join(f"{x(r['along']):.2f},{top + (most - r[key]) / most * high:.2f}" for r in rows)
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        return f'<polyline points="{points}" fill="none" stroke="{colour}" stroke-width="2"{dash}/>'

    def across(offset: float) -> float:
        return below + tall / 2 * (1.0 + 0.95 * offset / reach)

    turns = max(r["back"] for r in rows) > 0.005
    lit = [r for r in rows if r["left"] is not None]
    band = " ".join(f"{x(r['along']):.2f},{across(r[k]):.2f}" for k, some in (("left", lit), ("right", lit[::-1])) for r in some)
    keys = [("goes on", "#1f5f99", False)] + ([("its étendue", "#7a4fa8", True)] if whole else []) + ([("goes forward", "#4a9a5b", True), ("comes back", "#c8642f", True)] if turns else [])
    out, at = [], float(left + 40)
    for text, colour, dashed in keys:
        out.append(f'<line x1="{at}" y1="20" x2="{at + 22}" y2="20" stroke="{colour}" stroke-width="2"'
                   + (' stroke-dasharray="6 4"' if dashed else "") + f'/><text x="{at + 27}" y="24">{text}</text>')
        at += {"goes on": 82, "its étendue": 106}.get(text, 112)
    base, right, bottom = top + high, left + wide, below + tall
    ones = top + (most - 1.0) / most * high
    out += [f'<line x1="{left}" y1="{ones:.2f}" x2="{right}" y2="{ones:.2f}" stroke="#bbb"/>',
            f'<text x="{left - 6}" y="{ones + 4:.2f}" text-anchor="end">100%</text>',
            f'<line x1="{left}" y1="{base}" x2="{right}" y2="{base}" stroke="#666"/>',
            f'<text x="{left - 6}" y="{base + 4}" text-anchor="end">0</text>',
            line("forward", "#4a9a5b", True) + line("back", "#c8642f", True) if turns else "", line("net", "#1f5f99"),
            line("kept", "#7a4fa8", True) if whole else "",
            *(f'<circle cx="{x(r["along"]):.2f}" cy="{top + (most - r["net"]) / most * high:.2f}" r="2.5" fill="#1f5f99"/>' for r in rows),
            f'<text x="{left}" y="{below - 8}">where {WITHIN:.0%} of it goes</text>',
            f'<polygon points="{band}" fill="#4a7fb5" fill-opacity="0.45"/>',
            f'<line x1="{left}" y1="{across(0.0)}" x2="{right}" y2="{across(0.0)}" stroke="#222" stroke-dasharray="8 3 2 3"/>',
            *(f'<text x="{left - 6}" y="{across(v) + 4:.2f}" text-anchor="end">{v:.3g}</text>' for v in (-reach, 0.0, reach)),
            f'<text x="{left}" y="{bottom + 18}">{first:.4g}</text>',
            f'<text x="{right}" y="{bottom + 18}" text-anchor="end">{last:.4g}</text>',
            f'<text x="{left + wide / 2}" y="{bottom + 18}" text-anchor="middle">along the axis, mm</text>']
    return Picture(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {right + 24} {bottom + 28}" width="{right + 24}" '
                   f'height="{bottom + 28}" font-family="sans-serif" font-size="12" fill="#333">'
                   f'<rect width="100%" height="100%" fill="white"/><text x="{left}" y="24">light</text>'
                   + "".join(out) + "</svg>")


@block(inputs={"trace": (TRACE, "the trace to look at"), "axis": _AXIS_INPUT,
               "end": (_MM, "how far along the axis the last probe is. A receiver that absorbs its light stops it there: end "
                            "just before one"),
               "start": (_MM, "how far along the axis the first probe is: the light that crosses it is the light followed"),
               "count": (INTEGER, "how many probes, evenly spaced, the first and the last included"),
               "width": (Optional_(_MM), "how wide the first probe is, centred on the axis, e.g. an opening's width; without "
                                         "it, it has no ends. The others never have")},
       outputs={"arrives": (NUMBER, "the part of the light that came in at the first probe that gets past the last, for good"),
                "came_in": (Optional_(NUMBER), "the part of all the light in the scene that came in at the first probe"),
                "probes": (JSON, "each probe: along (mm on the axis); forward and back (the light that crosses it each way) and net "
                                 "(forward less back), as parts of what came in; left and right (mm from the axis, plus is to the "
                                 "right of the light: the middle nine tenths of the forward light goes between them); etendue (mm: the area its "
                                 "rays cover, as places across the axis by n sin of their angles to it); rays"),
                "picture": (PICTURE, "above, how much of the light goes on at each probe, and how much of its étendue is left; below, where "
                                     "it goes, the axis dashed"),
                "phase_space": (PICTURE, "some of the probes, each ray a dot: its place, and its angle. The area they cover is the étendue: "
                                         "a good optic changes its shape, and keeps its area")})
def probes(trace: Trace, axis: Any, end: float, start: float = 0.0, count: int = 20,
           width: Optional[float] = None) -> Dict[str, Any]:
    """What happens to the light along an axis: how much is left at each step, how much turns back, where it goes, and its étendue.

    It follows the light that crosses the first probe, and all it leads to. Nothing is added to the scene: the probes
    are laid on the trace's rays. For a path with a corner, one for each of its axes.

    Args:
        trace: The trace, with its rays.
        axis: The axis the probes stand square across, pointing the way the light goes.
        end: Where the last probe is, mm along the axis.
        start: Where the first is.
        count: How many.
        width: The first one's width, mm, about the axis; None for one with no ends.

    Returns:
        ``arrives``, ``came_in``, ``probes``, ``picture`` and ``phase_space``.

    Raises:
        BlockTypeError: An end not beyond the start, a count out of range, a width that is not positive, a trace read
            back from its folder (it keeps no rays).
    """
    if end <= start:
        raise BlockTypeError(f"probes: end is further along the axis than start, got {end} mm and {start} mm")
    if not 2 <= count <= MOST_PROBES:
        raise BlockTypeError(f"probes: count is from 2 to {MOST_PROBES}, got {count}")
    if width is not None and width <= 0.0:
        raise BlockTypeError(f"probes: width is positive, got {width} mm")
    if trace.result is None:
        raise BlockTypeError("probes: this trace was read back from its folder, which keeps no rays: trace the scene again")
    places = np.linspace(start, end, count)
    rows: List[Dict[str, Any]] = [dict(along=float(c), forward=0.0, back=0.0, net=0.0, left=None, right=None, etendue=0.0, rays=0) for c in places]
    segments = trace.result.segments
    ends = np.array([[s.p1["x"], s.p1["y"], s.p2["x"], s.p2["y"]] for s in segments], dtype=float).reshape(-1, 4)
    light = np.array([s.brightness_s + s.brightness_p for s in segments], dtype=float)
    (px, py), (ux, uy) = axis.point, axis.direction
    s1, s2 = ((ends[:, i] - px) * ux + (ends[:, i + 1] - py) * uy for i in (0, 2))       # along the axis
    t1, t2 = ((ends[:, i] - px) * uy - (ends[:, i + 1] - py) * ux for i in (0, 2))       # to the right of it

    def crossings(c: float) -> Any:
        past1, past2 = s1 > c + _ON_IT, s2 > c + _ON_IT
        run = np.where(past1 != past2, s2 - s1, 1.0)
        return past2 & ~past1, past1 & ~past2, t1 + (c - s1) / run * (t2 - t1)

    forward, _, offset = crossings(places[0])
    inside = forward if width is None else forward & (np.abs(offset) <= 0.5 * width)
    followed = _followed(segments, inside)
    parents = {s.uuid for s, yes in zip(segments, followed) if yes}
    entering = inside & np.array([s.parent_uuid not in parents for s in segments], dtype=bool)      # not a second time
    entered = float(light[entering].sum())
    emitted = float(sum(v for v, s in zip(light, segments) if s.parent_uuid is None))
    came_in = entered / emitted if emitted else None
    if entered == 0.0:
        _warn("no light crosses the first probe. Its axis points the way the light goes, and start is before the optics and "
              "after the light")
        return {"arrives": 0.0, "came_in": came_in, "probes": rows,
                "picture": _nothing("no light crosses the first probe"), "phase_space": _phase_space([])}
    if int(entering.sum()) < FEW_HITS:
        _warn(f"only {int(entering.sum())} rays cross the first probe, so this is rough. Raise assemble's ray_density")
    if trace.result.hit_ray_limit:
        _warn("the trace was stopped at its max_rays, and the light it did not follow to its end looks here as if it were lost. "
              "Raise max_rays, or lower assemble's ray_density")
    run = np.hypot(s2 - s1, t2 - t1)
    sine = np.array([getattr(s, "medium_index", 1.0) for s in segments]) * (t2 - t1) / np.where(run > 0.0, run, 1.0)
    shown, panels = set(np.linspace(0, count - 1, min(count, _PANELS)).round().astype(int)), []
    for i, (row, c) in enumerate(zip(rows, places)):
        go, come, offset = crossings(c)
        go, come = go & followed, come & followed
        row["forward"], row["back"] = float(light[go].sum()) / entered, float(light[come].sum()) / entered
        row["net"], row["rays"] = row["forward"] - row["back"], int(go.sum())
        if row["forward"] > 0.0:
            row["left"], row["right"] = _edges(offset[go], light[go])
            bright = go & (light >= FAINT * light[go].max())
            points = np.column_stack([offset[bright], sine[bright]])
            region = covered(points)
            row["etendue"] = float(region.area)
            if i in shown:
                panels.append({"along": float(c), "points": points, "region": region})
    return {"arrives": rows[-1]["net"], "came_in": came_in, "probes": rows, "picture": _drawn(rows),
            "phase_space": _phase_space(panels)}


__all__ = ["FAINT", "MOST_PROBES", "WITHIN", "probes"]
