"""
Python-specific module: which way the light went, as a block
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
Which way the light went
===============================================================================
    trace ------> which_way

A detector says how much light arrives, not how it came. `which_way` sorts it
by what it met: through which glass, which mirror, where it was totally
reflected. Without a detector, all the light is sorted, to where it ends.

- **A way** is what a ray met, in order. Meetings that repeat are told once,
  with how many. A detector it crossed is not told: it changes nothing.
- **A reflection** is of three kinds: a mirror's (a glass's coated face is one
  too), a total reflection inside a glass, and the few per cent each face of a
  glass reflects.
- **The shares** are of all the light the scene's sources gave, as
  `detector_reading`'s share is; the ways to a detector add up to it.

The ways are read from the trace: each ray segment keeps the one it came from
(`P-RAY-LINEAGE`), and what it met (`Ray.met_uuid`, `Ray.hit_edge_index`).
===============================================================================
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, NamedTuple, Optional, Tuple
from xml.sax.saxutils import escape

from .chain import _check_reading, _detectors, _warn
from .registry import block
from .types import BOOL, INTEGER, JSON, NUMBER, PICTURE, TEXT, TRACE, BlockTypeError, Optional_, Picture, Trace

#: The most ways told one by one; the others are told together.
MOST_WAYS = 20

TIR, MIRROR, WEAK, THROUGH, SCATTERED = "total reflection at", "mirror", "weak reflection at", "through", "scattered by"


class Met(NamedTuple):
    """One thing a ray met: what happened (one of this module's kinds), and the name of what it met, its face with it."""

    kind: str
    name: str


Way = Tuple[Met, ...]


def _told(way: Way) -> str:
    """A way in words."""
    out: List[List[Any]] = []
    for met in way:
        if out and out[-1][0] == met:
            out[-1][1] += 1
        else:
            out.append([met, 1])
    return " → ".join(f"{m.kind} {m.name}" + (f" ×{n}" if n > 1 else "") for m, n in out) or "straight"


class _Ways:
    """Each ray segment's way, from its source to where it starts."""

    def __init__(self, scene: Any, segments: List[Any], faces: bool) -> None:
        self.objects = {o.uuid: o for o in scene.objs}
        self.segments = {s.uuid: s for s in segments}
        self.faces = faces
        self.known: Dict[str, Way] = {}

    def chain(self, segment: Any) -> List[Any]:
        """The segments from the source's to this one."""
        out = [segment]
        while out[-1].parent_uuid is not None:
            out.append(self.segments[out[-1].parent_uuid])
        return out[::-1]

    def name(self, parent: Any) -> str:
        """What a segment met, by name: its face too, where that has a name."""
        obj = self.objects.get(parent.met_uuid)
        if obj is None:
            return "something"
        name = getattr(obj, "name", None) or type(obj).__name__
        label = obj.edge_label(parent.hit_edge_index) if self.faces and hasattr(obj, "edge_label") else None
        return f"{name} {label}" if label else str(name)

    def met(self, parent: Any, child: Any) -> Optional[Met]:
        """What happened where ``parent`` ends and ``child`` starts; None: nothing to tell."""
        from ..core.scene_objs.base_glass import BaseGlass  # noqa: PLC0415
        from ..core.scene_objs.glass.ideal_lens import IdealLens  # noqa: PLC0415
        from ..optical_elements.ground_glass import GroundGlass  # noqa: PLC0415
        obj, kind = self.objects.get(parent.met_uuid), child.interaction_type
        if hasattr(obj, "get_hit_records") or kind == "grin":       # a detector it crossed; a step inside a glass
            return None
        if isinstance(obj, GroundGlass):
            told = SCATTERED
        elif kind == "tir":
            told = TIR
        elif isinstance(obj, IdealLens) or kind in ("refract", "transmit"):
            told = THROUGH
        elif isinstance(obj, BaseGlass) and kind == "reflect":
            coated = getattr(obj, "edge_reflects", None)
            told = MIRROR if coated is not None and coated(parent.hit_edge_index) else WEAK
        elif isinstance(obj, BaseGlass):
            told = SCATTERED                                        # a ground face of it, or its bulk
        else:
            told = MIRROR
        return Met(told, self.name(parent))

    def of(self, segment: Any) -> Way:
        chain = [segment]
        while chain[-1].uuid not in self.known and chain[-1].parent_uuid is not None:
            chain.append(self.segments[chain[-1].parent_uuid])
        way = self.known.setdefault(chain[-1].uuid, ())
        for parent, child in zip(chain[::-1], chain[-2::-1]):
            met = self.met(parent, child)
            way = way if met is None else way + (met,)
            self.known[child.uuid] = way
        return way


def _arrivals(trace: Trace, ways: _Ways, detector: Optional[str]) -> List[Tuple[Way, str, float, Any, Any]]:
    """Each ray's end: its way, how it ends (in words), its light, its last segment, and the point that one ends at, if known."""
    out: List[Tuple[Way, str, float, Any, Any]] = []
    if detector is not None:
        det = next(d for d in _detectors(trace.scene) if d.name == detector)
        for hit in trace.result.detector_hits.get(det.uuid, []):
            segment = ways.segments[hit["ray_uuid"]]
            out.append((ways.of(segment), "", det._counted(hit["sign"]) * hit["brightness_total"], segment, hit["incident_point"]))
        return out
    parents = {s.parent_uuid for s in trace.result.segments}
    for s in trace.result.segments:
        if s.uuid not in parents:
            end = f" → ends at {ways.name(s)}" if s.met_uuid else " → away"
            out.append((ways.of(s), end, s.total_brightness, s, s.p2 if s.met_uuid else None))
    return out


def _drawn(trace: Trace, ways: _Ways, shown: List[Tuple[str, float, List[Any]]], rays: int, width: int, height: int) -> Picture:
    """A scene for each way, under its words, with some of the rays that went so; with no rays, the words alone."""
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..builder.editor import SceneEditor  # noqa: PLC0415
    from .view import _in_sight  # noqa: PLC0415
    editor = None
    if rays:
        editor = SceneEditor(sf.scene_from_dict(sf.scene_to_dict(trace.scene)), width=width, height=height, quick_max_rays=0)
        editor.fit()
    y, out = 8, []
    for text, share, ends in shown:
        lines = [f"{share:.1%}  "]
        for word in text.split(" → "):                             # as many to a line as fit it
            more = ("" if lines[-1].endswith("  ") else " → ") + word
            if len(lines[-1]) + len(more) > width / 6.6 and not lines[-1].endswith("  "):
                lines[-1] += " →"
                lines.append("       " + word)
            else:
                lines[-1] += more
        for line in lines:
            y += 17
            out.append(f'<text x="8" y="{y}" xml:space="preserve">{escape(line)}</text>')
        y += 4
        out.append(f'<rect x="8" y="{y}" width="{max(0.0, min(1.0, abs(share))) * (width - 16):.2f}" height="6" fill="#4a7fb5"/>'
                   f'<rect x="8" y="{y}" width="{width - 16}" height="6" fill="none" stroke="#aaa" stroke-width="0.6"/>')
        y += 12
        if editor is not None and ends:
            kept: Dict[str, Any] = {}
            for k in range(min(rays, len(ends))):
                _, _, _, last, point = ends[int((k + 0.5) * len(ends) / min(rays, len(ends)))]
                for s in ways.chain(last)[:-1]:
                    kept[s.uuid] = s
                c = last.copy()
                if point is not None:
                    c.p2 = {"x": point["x"], "y": point["y"]}
                    c.gap = False
                c.parent_uuid, c.uuid = last.parent_uuid, f"{last.uuid}-end"
                kept[c.uuid] = c
            svg = editor.svg(segments=_in_sight(list(kept.values())), names=False)
            svg = re.sub(r"^.*?<svg ", f'<svg y="{y}" ', svg, count=1, flags=re.S)
            out.append(svg)
            y += height + 4
    return Picture(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {width} {y + 8}" '
                   f'width="{width}" height="{y + 8}" font-family="sans-serif" font-size="12" fill="#333">'
                   '<rect width="100%" height="100%" fill="white"/>' + "".join(out) + "</svg>")


@block(inputs={"trace": (TRACE, "the trace to look at"),
               "detector": (Optional_(TEXT), "the detector whose light is sorted; without it, all the light, to where it ends"),
               "faces": (BOOL, "tell which face of a glass it met, where the face has a name; off: the glass alone, so fewer ways"),
               "ways": (INTEGER, "how many ways are told, those with the most light; the others are told together"),
               "rays": (INTEGER, "how many rays of each way are drawn; 0: no scenes, the numbers only"),
               "width": (INTEGER, "the picture's width, in pixels"),
               "height": (INTEGER, "the height of each way's scene in it, in pixels")},
       outputs={"ways": (JSON, "each way, the one with the most light first: way (in words), share (of all the light), rays (how many "
                               "went so), and met, what it met: kind and name"),
                "picture": (PICTURE, "each way: its share, as a number and a bar, and some of its rays in the scene"),
                "arrives": (NUMBER, "the share of all the light that is sorted: what the detector reads"),
                "totally_reflected": (NUMBER, "how much of that was totally reflected inside a glass on its way, once or more: from 0 "
                                              "to 1"),
                "by_mirror": (NUMBER, "how much of it met a mirror, or a glass's coated face"),
                "by_weak": (NUMBER, "how much of it came by the few per cent a glass's face reflects: stray light, mostly")})
def which_way(trace: Trace, detector: Optional[str] = None, faces: bool = True, ways: int = 6, rays: int = 12, width: int = 640,
              height: int = 240) -> Dict[str, Any]:
    """Which way the light went: what arrives, sorted by the glasses and the mirrors it met.

    Args:
        trace: The trace, with its rays.
        detector: The detector's name; None: all the light.
        faces: Whether a glass's named faces are told apart.
        ways: How many ways are told.
        rays: How many rays of each are drawn.
        width, height: A scene's size in the picture, pixels.

    Returns:
        ``ways``, ``picture``, ``arrives``, ``totally_reflected``, ``by_mirror`` and ``by_weak``.

    Raises:
        BlockTypeError: An unknown detector, a count or a size out of range, a trace read back from its
            folder (it keeps no rays).
    """
    if detector is not None and detector not in trace.readings:
        raise BlockTypeError(f"which_way: no detector named {detector!r}; detectors: {', '.join(sorted(trace.readings)) or 'none'}")
    if not 1 <= ways <= MOST_WAYS:
        raise BlockTypeError(f"which_way: ways is from 1 to {MOST_WAYS}, got {ways}")
    if rays < 0:
        raise BlockTypeError(f"which_way: rays is 0 or more, got {rays}")
    if min(width, height) < 50:
        raise BlockTypeError(f"which_way: a picture is at least 50 pixels each way, got {width} by {height}")
    if trace.result is None:
        raise BlockTypeError("which_way: this trace was read back from its folder, which keeps no rays: trace the scene again")
    if detector is not None:
        _check_reading(trace, detector, trace.readings[detector])
    if trace.result.hit_ray_limit:
        _warn("which_way: the trace was stopped at its max_rays, so some of the light is missing here")
    walk = _Ways(trace.scene, trace.result.segments, faces)
    emitted = sum(s.total_brightness for s in trace.result.segments if s.parent_uuid is None)
    found: Dict[Tuple[Way, str], List[Any]] = {}
    for end in _arrivals(trace, walk, detector):
        found.setdefault((end[0], end[1]), []).append(end)
    total = sum(e[2] for ends in found.values() for e in ends)

    def share(ends: List[Any]) -> float:
        return sum(e[2] for e in ends) / emitted if emitted else 0.0

    def part(*kinds: str) -> float:
        by = sum(e[2] for (way, _), ends in found.items() if any(m.kind in kinds for m in way) for e in ends)
        return by / total if total else 0.0

    # two ways alike in words, such as two glasses of one name, are one
    told: Dict[str, Dict[str, Any]] = {}
    for (way, ending), ends in found.items():
        row = told.setdefault(_told(way) + ending, {"met": [{"kind": m.kind, "name": m.name} for m in way], "ends": []})
        row["ends"] += ends
    ordered = sorted(told.items(), key=lambda kv: -abs(share(kv[1]["ends"])))
    rows = [{"way": text, "share": share(r["ends"]), "rays": len(r["ends"]), "met": r["met"]} for text, r in ordered[:ways]]
    shown = [(text, share(r["ends"]), r["ends"]) for text, r in ordered[:ways]]
    rest = [e for _, r in ordered[ways:] for e in r["ends"]]
    if rest:
        n = len(ordered) - ways
        text = f"{n} other way{'s' if n > 1 else ''}"
        rows.append({"way": text, "share": share(rest), "rays": len(rest), "met": []})
        shown.append((text, share(rest), []))
    return {"ways": rows, "picture": _drawn(trace, walk, shown, rays, width, height), "arrives": total / emitted if emitted else 0.0,
            "totally_reflected": part(TIR), "by_mirror": part(MIRROR), "by_weak": part(WEAK)}


__all__ = ["MOST_WAYS", "Met", "which_way"]
