"""
Python-specific module: flow-line pair -- two mirrors through flow lines integrated in a Lambertian field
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
PYTHON-SPECIFIC MODULE: flow-line pair
===============================================================================
The general Winston-Welford design (Chaves, Introduction to Nonimaging
Optics, Secs. 4.10, 5.6): given a field of Lambertian pieces
(`vector_flux.LambertianSegments`, half-lines included) and two start points,
the flow line from each (`vector_flux.flow_line`, along J) made a mirror. A
mirror is a `SplineMirror` through points of the integrated line, every
``spacing`` steps, each with J's direction as its tangent: the line's own
points and its exact tangents, which the Hermite curve needs. The CPC, the
trumpet and the CEC are its closed forms (`optical_elements.flowline`), and
the pair built on their design fields lies on their conics.

A recipe (`KC2`): the file holds the field, the starts and the integration's
numbers, not the points; the mirrors are integrated again when the scene is
read. ``position`` moves the field and the starts together. With
``stop_at_zone`` each line ends where it leaves the zone it starts in: a
mirror designed on one zone's law (the CPC's arms end at the aperture).
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..optical_elements.flowline.base import FlowLineMirrors, _plain, position_of, positive
from ..optical_elements.mirrors.spline import SplineMirror
from ..optical_elements.roles import Role
from .vector_flux import FlowLine, LambertianSegments, flow_line

XY = Tuple[float, float]


def _moved(end: Any, dx: float, dy: float) -> Any:
    if isinstance(end, dict):
        return dict(end)
    return [float(end[0]) + dx, float(end[1]) + dy]


class FlowLinePair(FlowLineMirrors):
    """Two mirrors along the flow lines through two start points of a Lambertian field.

    Args:
        scene: The scene its mirrors go into.
        segments: The field's pieces, as `LambertianSegments` takes them: pairs of
            ends, an end a point or ``{"toward": [dx, dy]}`` at infinity; each
            emits to the left of first -> second end.
        starts: The two start points, [left, right].
        max_length: How far each line is followed, scene units.
        step: The integration step, scene units.
        n: The medium's index.
        stop_at_zone: End each line where it first leaves its starting zone.
        spacing: Steps between two points of a mirror's spline (at least 1).
        position: Moves the field and the starts together.
        name: The element's name; its mirrors are its parts ``left`` and ``right``.

    Raises:
        ValueError: Not two starts, a length, step or spacing that is not
            positive, or a line that leaves no more than its start (no light
            there, or on a source); the field's own refusals (`FieldError`).
    """

    type = 'FlowLinePair'

    def __init__(self, scene: Any, segments: Sequence[Any], starts: Sequence[Sequence[float]], max_length: float,
                 step: float = 0.01, n: float = 1.0, stop_at_zone: bool = False, spacing: int = 10,
                 position: Sequence[float] = (0.0, 0.0), name: Optional[str] = None) -> None:
        super().__init__(scene, None)
        px, py = position_of(position)
        length, h = positive(max_length, "max_length"), positive(step, "step")
        if int(spacing) != spacing or spacing < 1:
            raise ValueError(f"spacing must be a whole number of steps, at least 1, got {spacing!r}")
        if len(starts) != 2:
            raise ValueError(f"a pair needs two starts, [left, right], got {len(starts)}")
        self.position = (px, py)
        self.segments = [[_moved(a, px, py), _moved(b, px, py)] for a, b in segments]
        self.n = float(n)
        self.field = LambertianSegments(self.segments, n=self.n)
        self.starts: List[XY] = [(float(s[0]) + px, float(s[1]) + py) for s in starts]
        self.flow_lines: List[FlowLine] = []
        mirrors = []
        for start, label in zip(self.starts, ("left", "right")):
            line = flow_line(self.field, start, step=h, max_length=length, stop_at_zone=stop_at_zone)
            if len(line.points) < 2:
                raise ValueError(f"the flow line from {start} does not leave its start ({line.stopped}): "
                                 "no mirror can be made of it")
            keep = list(range(0, len(line.points), int(spacing)))
            if keep[-1] != len(line.points) - 1:
                if len(line.points) - 1 - keep[-1] < max(1, int(spacing) // 2) and len(keep) > 1:
                    keep[-1] = len(line.points) - 1
                else:
                    keep.append(len(line.points) - 1)
            pts = [line.points[k] for k in keep]
            normals = [(-line.tangents[k][1], line.tangents[k][0]) for k in keep]
            mirrors.append(SplineMirror(scene, pts, normals, name=label, role=Role.WALL))
            self.flow_lines.append(line)
        self.mirrors: List[SplineMirror] = mirrors
        self.name = name                     # names the mirrors after the element

    def symmetry(self) -> Any:
        """None declared: the field and the starts are the caller's, and nothing makes the pair
        symmetric (`symmetry.infer_symmetry` finds it if they are).

        Raises:
            SymmetryError: Always.
        """
        from ..optical_elements.symmetry import SymmetryError  # noqa: PLC0415
        raise SymmetryError("a flow-line pair declares no symmetry: its field and starts are the caller's "
                            "(infer_symmetry finds it where they are symmetric)")

    def design_field(self) -> Dict[str, Any]:
        return {"segments": _plain(self.segments), "n": self.n, "labels": list(self.field.labels)}

    def parameter_overlays(self) -> dict:
        """What each argument did (`optical_elements.overlays`): the field's pieces, the starts and
        how each line ended."""
        from ..optical_elements.overlays import Overlay

        out = {}
        o = Overlay("segments: the Lambertian source whose flow lines the mirrors follow; a piece with an "
                    "end at infinity is drawn toward it.")
        for a, b in self.segments:
            pa = a if not isinstance(a, dict) else None
            pb = b if not isinstance(b, dict) else None
            if pa is not None and pb is not None:
                o.line([pa, pb], "key")
            else:
                p, d = (pb, a["toward"]) if pa is None else (pa, b["toward"])
                m = math.hypot(*d) or 1.0
                o.line([p, (p[0] + 3 * d[0] / m, p[1] + 3 * d[1] / m)], "key", arrow=True)
        out["segments"] = o.as_dict()
        o = Overlay("starts: each mirror's first point; it follows the flow line from there, along J. "
                    + "; ".join(f"{lab}: {line.length:.4g} long, ended by {line.stopped}"
                                for lab, line in zip(("left", "right"), self.flow_lines)))
        for s, line in zip(self.starts, self.flow_lines):
            o.point(s, "start")
            for z in line.boundaries:
                o.point(z, "zone", style="faint")
        out["starts"] = o.as_dict()
        return out


__all__ = ["FlowLinePair"]
