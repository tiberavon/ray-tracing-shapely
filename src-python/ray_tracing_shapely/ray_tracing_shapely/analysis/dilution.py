"""
Python-specific module: etendue dilution -- Map C, how much more etendue a design's light needs at its receiver than its source gave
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
PYTHON-SPECIFIC MODULE: etendue dilution (Map C)
===============================================================================
In 2D a ray crossing a line is a point (x, p) of its phase space: x along the
line, p = n sin(angle) the optical momentum along it. The etendue of light
crossing the line is the area its points cover (Chaves, Introduction to
Nonimaging Optics, Sec. 4.7). A lossless optic keeps that area (Liouville),
so the area alone never shows a design spoiling its light: a truncated CPC's
light covers at its aperture the same area as at its source. What changes is
the area's shape. The light spreads in angle, and the receiver, or the beam,
must accept a larger window than the source's etendue would fill. That
window, against the source's etendue, is the dilution.

`map_c(scene, tube_set)` reads a tube set (`flux_tubes.partition`): each
seed's (x, p) on the source's line, each delivered ray's (x, p) on the
receiver's line (the detector's p1 -> p2), the brighter crossing where a ray
crosses twice. Per source:

- **The source's etendue** ``U``: the box its seeds cover, the width they
  start across times their range of p, each end widened by half the gap
  between its last two samples, since a ray stands for the cell around it
  (n values spread evenly stand for n / (n - 1) of their span; a source
  sampled evenly in angle crowds its p near +-n, and is widened less there).
  ``source_fill`` is how much of the box
  the seeds' cells cover: 1 for a source that fills it (a Lambertian line, a
  beam of one angular range), less for one that does not, and then U is an
  overestimate, said so.
- **The window dilution**: the box the delivered light covers at the
  receiver (its width W there times its range of p) over U. An ideal optic
  reads 1; light leaving at wider angles than it needs reads above 1.
- **The ideal window**: the band |p - p0| <= U / (2W) that holds exactly U
  over the light's width at the receiver, p0 the light's power-weighted mean
  p. For a full CPC it is +-sin(theta), its acceptance, found from U alone.
- **Per tube, Map C**: the share of the tube's delivered power outside the
  ideal window. Zero for every tube of an ideal optic; where it is not, the
  tube is where the light is spoiled.
- **The local outline** at each cell count N in ``cells``: per column of
  width W/N at the receiver, the cells (N across the ideal window's height)
  between its lowest and highest occupied one, summed, over U. It is the
  window a receiver whose acceptance varies along it would need. It depends
  on the cell (a ray between two others fills its column), so it is given at
  each N with the rays per cell.
- **Conservation**, at each N: the cells the delivered light covers over the
  cells the source's light covers, equal-area cells shaped to each end's
  box. It reads the delivered share for any lossless optic (Liouville),
  ideal or not; it checks the trace and the sampling, not the design.

**Refused, with the reason** (`C-FIELD-03`): a point source (its rays are a
curve in phase space, with no area); a source whose rays do not start on one
line; a receiver that is not a line detector of the scene; a source with no
delivered light.

Units: x in scene units, p dimensionless (times the medium's index), so an
etendue is a length, as in `etendue`.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

XY = Tuple[float, float]

#: Two start points closer than this (scene units) are one point.
_SAME_POINT = 1e-9


class DilutionError(ValueError):
    """A tube set Map C cannot be read from, with the reason."""


@dataclass(frozen=True)
class TubeDilution:
    """Map C for one tube: the share of its delivered power outside the ideal window."""
    tube_id: str
    source: str
    outside_share: Optional[float]
    delivered_fraction: float


@dataclass(frozen=True)
class SourceDilution:
    """The dilution of one source's light at the receiver (the module docstring)."""
    source: str
    source_etendue: float
    source_fill: float
    exit_width: float
    exit_p_range: Tuple[float, float]
    window_etendue: float
    window_dilution: float
    window_centre: float
    ideal_half_window: float
    outline: Dict[int, float]
    conserved: Dict[int, float]
    rays_per_cell: Dict[int, float]


@dataclass(frozen=True)
class MapC:
    """Map C for a tube set: per source and per tube."""
    receiver: str
    sources: Tuple[SourceDilution, ...]
    tubes: Tuple[TubeDilution, ...]

    def tube(self, tube_id: str) -> TubeDilution:
        for t in self.tubes:
            if t.tube_id == tube_id:
                return t
        raise KeyError(f"no tube {tube_id!r}; tubes: {', '.join(t.tube_id for t in self.tubes)}")

    def source(self, label: str) -> SourceDilution:
        for s in self.sources:
            if s.source == label:
                return s
        raise KeyError(f"no source {label!r}; sources: {', '.join(s.source for s in self.sources)}")

    def as_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        for s in out["sources"]:                         # JSON keys are strings
            for key in ("outline", "conserved", "rays_per_cell"):
                s[key] = {str(k): v for k, v in s[key].items()}
        return out


def _receiver_line(scene: Any, name: str) -> Tuple[XY, XY]:
    for obj in getattr(scene, "objs", []):
        if getattr(obj, "name", None) == name:
            p1, p2 = getattr(obj, "p1", None), getattr(obj, "p2", None)
            if not (isinstance(p1, dict) and isinstance(p2, dict)):
                break
            a, b = (float(p1["x"]), float(p1["y"])), (float(p2["x"]), float(p2["y"]))
            length = math.dist(a, b)
            if length == 0.0:
                raise DilutionError(f"receiver {name!r} has zero length")
            return a, ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
    raise DilutionError(f"no line detector named {name!r} in the scene: Map C reads the light on the receiver's line")


def _source_line(label: str, starts: Sequence[XY]) -> Tuple[XY, XY]:
    first = starts[0]
    far = max(starts, key=lambda p: math.dist(p, first))
    length = math.dist(first, far)
    if length <= _SAME_POINT:
        raise DilutionError(f"source {label!r} is a point: its rays are a curve in phase space, with no area, "
                            "so no etendue to dilute; Map C needs an extended source (a Lambertian beam, a rayfile "
                            "slice across a die)")
    u = ((far[0] - first[0]) / length, (far[1] - first[1]) / length)
    off = max(abs((p[0] - first[0]) * u[1] - (p[1] - first[1]) * u[0]) for p in starts)
    if off > 1e-9 * max(1.0, length):
        raise DilutionError(f"source {label!r}'s rays do not start on one line (one is {off:.3g} off it): Map C "
                            "reads a source's phase space on its line")
    return first, u


def _box(points: Sequence[XY]) -> Tuple[float, float, float, float]:
    xs, ps = [x for x, _ in points], [p for _, p in points]
    return min(xs), min(ps), max(xs) - min(xs), max(ps) - min(ps)


def _range(values: Sequence[float]) -> Tuple[float, float]:
    """(start, width) of what samples stand for: each end widened by half its own edge gap."""
    v = sorted({round(x, 12) for x in values})
    if len(v) < 2:
        return v[0], 0.0
    lo, hi = v[0] - 0.5 * (v[1] - v[0]), v[-1] + 0.5 * (v[-1] - v[-2])
    return lo, hi - lo


def _cells(points: Sequence[XY], x0: float, p0: float, dx: float, dp: float) -> int:
    return len({(math.floor((x - x0) / dx), math.floor((p - p0) / dp)) for x, p in points})


def map_c(scene: Any, tube_set: Any, n_source: float = 1.0, cells: Sequence[int] = (16, 32, 64)) -> MapC:
    """Map C, the etendue dilution of a tube set's light at its receiver (the module docstring).

    Args:
        scene: The scene the tubes were cut from: its receiver detector gives the receiver's line.
        tube_set: A `flux_tubes.TubeSet`.
        n_source: The index of the medium the source's rays start in.
        cells: The cell counts N the local outline and the conservation check are given at.

    Returns:
        Per source its dilution, per tube its share outside the ideal window.

    Raises:
        DilutionError: A point source, a source not on one line, a receiver
            that is not a line detector, a source with no delivered light, or
            a cell count below 1.
    """
    if not cells or any(int(N) != N or N < 1 for N in cells):
        raise DilutionError(f"cells must be whole numbers of at least 1, got {cells!r}")
    origin, u = _receiver_line(scene, tube_set.receiver)
    by_source: Dict[str, List[Any]] = {}
    for t in tube_set.tubes:
        by_source.setdefault(t.source_label, []).append(t)
    sources: List[SourceDilution] = []
    tubes: List[TubeDilution] = []
    for label, group in by_source.items():
        seeds = [s for t in group for s in t.seeds]
        s0, v = _source_line(label, [s.p for s in seeds])
        src = [((s.p[0] - s0[0]) * v[0] + (s.p[1] - s0[1]) * v[1], n_source * (s.d[0] * v[0] + s.d[1] * v[1]))
               for s in seeds]
        arrivals_of: Dict[str, List[Tuple[float, float, float]]] = {}
        for t in group:
            best: Dict[int, Any] = {}
            for a in t.arrivals:
                if a.seed not in best or a.power > best[a.seed].power:
                    best[a.seed] = a
            arrivals_of[t.tube_id] = [((a.point[0] - origin[0]) * u[0] + (a.point[1] - origin[1]) * u[1],
                                       a.momentum[0] * u[0] + a.momentum[1] * u[1], a.power) for a in best.values()]
        light = [a for t in group for a in arrivals_of[t.tube_id]]
        if not light:
            raise DilutionError(f"source {label!r} delivers no light to {tube_set.receiver!r}: nothing to read")
        # Each ray stands for the cell around it: each end of a range is widened by half the gap
        # between its last two samples (an even grid: n / (n - 1) of the span).
        (sx0, sw), (sp0, sh) = _range([x for x, _ in src]), _range([p for _, p in src])
        U = sw * sh
        if U <= 0.0:
            raise DilutionError(f"source {label!r}'s rays have one direction or one start: no area in phase space")
        exit_xp = [(x, p) for x, p, _ in light]
        ex0, ep0, W, eh = _box(exit_xp)
        power = sum(w for _, _, w in light)
        centre = sum(p * w for _, p, w in light) / power if power > 0 else ep0 + 0.5 * eh
        half = U / (2.0 * W) if W > 0 else math.inf
        fill_n = 16
        fill = _cells(src, sx0, sp0, sw / fill_n, sh / fill_n) / fill_n ** 2
        outline, conserved, per_cell = {}, {}, {}
        for N in cells:
            N = int(N)
            per_cell[N] = len(src) / N ** 2
            a = U / N ** 2
            sdx, sdp = math.sqrt(a * sw / sh), math.sqrt(a * sh / sw)
            if W > 0 and eh > 0:
                edx, edp = math.sqrt(a * W / eh), math.sqrt(a * eh / W)
                conserved[N] = (_cells(exit_xp, ex0, ep0, edx, edp) * edx * edp) / (_cells(src, sx0, sp0, sdx, sdp) * sdx * sdp)
            else:
                conserved[N] = 0.0
            if W > 0:
                dx, dp = W / N, 2.0 * half / N
                cols: Dict[int, List[int]] = {}
                for x, p in exit_xp:
                    cols.setdefault(min(N - 1, math.floor((x - ex0) / dx)), []).append(math.floor((p - centre) / dp))
                outline[N] = sum(max(js) - min(js) + 1 for js in cols.values()) * dx * dp / U
            else:
                outline[N] = 0.0
        sources.append(SourceDilution(source=label, source_etendue=U, source_fill=fill, exit_width=W,
                                      exit_p_range=(ep0, ep0 + eh), window_etendue=W * eh,
                                      window_dilution=W * eh / U, window_centre=centre, ideal_half_window=half,
                                      outline=outline, conserved=conserved, rays_per_cell=per_cell))
        for t in group:
            got = arrivals_of[t.tube_id]
            total = sum(w for _, _, w in got)
            outside = sum(w for _, p, w in got if abs(p - centre) > half * (1.0 + 1e-12))
            tubes.append(TubeDilution(tube_id=t.tube_id, source=label,
                                      outside_share=(outside / total) if total > 0 else None,
                                      delivered_fraction=t.delivered_fraction))
    return MapC(receiver=tube_set.receiver, sources=tuple(sources), tubes=tuple(tubes))


__all__ = ["DilutionError", "MapC", "SourceDilution", "TubeDilution", "map_c"]
