"""
Python-specific module: a reflector in nested sections, for a zoom by mirror-splitting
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
PYTHON-SPECIFIC MODULE: a reflector in nested sections (C-ZOOM-01)
===============================================================================
A revolved reflector cut into sections that slide inside one another, as in
the variable-geometry non-imaging devices of Chaves and Collares-Pereira and
the zoom luminaire of US 8,075,162 B2. Fully extended, the sections meet end
to end and act as one tall reflector: the narrowest beam. Retracted, they
nest round the innermost one, which alone is lit: the widest beam. In between,
the outermost section the light reaches is lit over only its upper part.

Each `Section` is a wall's half-profile r(s), s from its entry (0, nearest the
source) to its exit (its length), as points: two make a cone, more a smooth
wall (a cubic spline through them). Sections are given innermost first; the
source sits at z = 0 on the axis, under the first section's entry.

**The placement rule** (the patent's description and claims 4, 6, 10). The
exit plane (a lens, when there is one, and the outermost section, fixed to it)
moves with the zoom's single coordinate, the travel t: 0 fully extended,
growing as the luminaire retracts.

- The inner sections form a chain from the source, each section's entry on
  the last one's exit.
- One section, the *outer* one, has its exit on the exit plane; the chain's
  top is inside it, ``inserted`` deep from its entry. It is the one section
  that can be partly lit.
- The sections beyond it are *parked*, their exits on the exit plane too,
  nested round it; no light reaches them.
- Retracting first slides the chain into the outermost section, until the
  chain's top reaches the exit plane; then the next section is the outer one,
  and so on. The travel's range is the sections' lengths but the first.

**Lit or not.** The outer section is lit when the steepest ray leaving the
chain's top meets its wall before the exit plane. That ray leaves the chain's
rim at the chain's exit half-angle: by default the steepest direct ray from the
source to that rim (the source a disc of ``source_radius`` at z = 0; for an
ideal chain, a CPC's, this is its design angle), or the angle given. Near each
retraction's end the chain's top is so close to the exit plane that this ray
reaches the plane first: the outer section is in place but unlit. That is the
patent's "lost travel" (`lost_travel`), which no change of the beam marks
except the exit plane's distance.

**What it is not.** It traces nothing: the mirrors come out as 2D mirrors (a
`Mirror` per cone, a `SplineMirror` per smooth wall, each side), for the 2D
tracer and, through `export_sheet_profile`, for the 3D bridge. The walls have
no thickness: nesting is checked on the reflecting faces only.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

XY = Tuple[float, float]

#: How far two walls that share a height may come together before they are said to overlap (mm).
NEST_TOL = 1e-6


class NestingError(ValueError):
    """A placement where a section would cut through another, or a travel outside the range."""


@dataclass(frozen=True)
class Section:
    """One section's wall: its half-profile (s, r), s from 0 at its entry to its length at its exit.

    Args:
        name: The section's label (its mirrors' names).
        profile: (s, r) points, s strictly increasing from 0, r positive.
        exit_half_angle_deg: The half-angle of the light leaving this section's exit when it tops the chain,
            if known (an ideal design's angle, or a trace's); None for the steepest direct ray from the source.
        slopes: The wall's exact dr/ds at each profile point, if known (a designed wall): its 2D mirror then
            takes its normals from them instead of from the chords.
    """

    name: str
    profile: Tuple[Tuple[float, float], ...]
    exit_half_angle_deg: Optional[float] = None
    slopes: Optional[Tuple[float, ...]] = None

    def __post_init__(self) -> None:
        pts = tuple((float(s), float(r)) for s, r in self.profile)
        if len(pts) < 2:
            raise ValueError(f"section {self.name!r}: a profile needs at least two points")
        if abs(pts[0][0]) > 1e-12:
            raise ValueError(f"section {self.name!r}: the profile starts at s = 0, got {pts[0][0]}")
        if any(b[0] <= a[0] for a, b in zip(pts, pts[1:])):
            raise ValueError(f"section {self.name!r}: s must increase along the profile")
        if any(r <= 0 for _, r in pts):
            raise ValueError(f"section {self.name!r}: the wall must stay off the axis (r > 0)")
        object.__setattr__(self, "profile", pts)
        if self.slopes is not None:
            if len(self.slopes) != len(pts):
                raise ValueError(f"section {self.name!r}: one slope a profile point, got {len(self.slopes)} "
                                 f"for {len(pts)}")
            object.__setattr__(self, "slopes", tuple(float(v) for v in self.slopes))

    @classmethod
    def cone(cls, name: str, length: float, r_entry: float, r_exit: float, **kw: Any) -> "Section":
        return cls(name, ((0.0, r_entry), (float(length), r_exit)), **kw)

    @property
    def length(self) -> float:
        return self.profile[-1][0]

    @property
    def r_entry(self) -> float:
        return self.profile[0][1]

    @property
    def r_exit(self) -> float:
        return self.profile[-1][1]

    @property
    def is_cone(self) -> bool:
        return len(self.profile) == 2

    def radius(self, s: float) -> float:
        """The wall's radius at s (linear between the profile's points); outside [0, length] an error."""
        if s < -1e-9 or s > self.length + 1e-9:
            raise ValueError(f"section {self.name!r}: s = {s} is outside [0, {self.length}]")
        pts = self.profile
        for (s0, r0), (s1, r1) in zip(pts, pts[1:]):
            if s <= s1 + 1e-12:
                return r0 + (r1 - r0) * (min(max(s, s0), s1) - s0) / (s1 - s0)
        return pts[-1][1]


@dataclass(frozen=True)
class SectionPlace:
    name: str
    index: int
    state: str              # "chain", "outer" or "parked"
    z_entry: float
    z_exit: float


@dataclass(frozen=True)
class Placement:
    """Where every section is at one travel (`NestedReflector.placement`)."""

    travel: float
    exit_z: float
    outer: int              # the outer section's index
    inserted: float         # how deep the chain's top is inside the outer section, from its entry
    chain_top_z: float
    sections: Tuple[SectionPlace, ...]
    chain_half_angle_deg: float
    lit: bool               # whether the chain's steepest ray meets the outer section's wall
    lit_from_z: Optional[float]   # the lowest height where it does

    def as_dict(self) -> Dict[str, Any]:
        return {"travel": self.travel, "exit_z": self.exit_z, "outer": self.outer, "inserted": self.inserted,
                "chain_top_z": self.chain_top_z, "chain_half_angle_deg": self.chain_half_angle_deg,
                "lit": self.lit, "lit_from_z": self.lit_from_z,
                "sections": [s.__dict__.copy() for s in self.sections]}


@dataclass(frozen=True)
class NestedReflector:
    """Sections, innermost first, and the source's radius (its disc at z = 0, on the axis).

    Raises:
        ValueError: No section, or a source radius that is not positive.
    """

    sections: Tuple[Section, ...]
    source_radius: float
    names: Tuple[str, ...] = field(init=False)

    def __post_init__(self) -> None:
        secs = tuple(self.sections)
        if not secs:
            raise ValueError("a nested reflector needs at least one section")
        if self.source_radius <= 0:
            raise ValueError(f"the source radius must be positive, got {self.source_radius}")
        names = tuple(s.name for s in secs)
        if len(set(names)) != len(names):
            raise ValueError(f"the sections need distinct names, got {names}")
        object.__setattr__(self, "sections", secs)
        object.__setattr__(self, "names", names)

    # -- the travel -----------------------------------------------------------------------------------------

    @property
    def extended_height(self) -> float:
        return sum(s.length for s in self.sections)

    @property
    def travel_max(self) -> float:
        """Fully retracted: every section but the innermost slid down round it."""
        return sum(s.length for s in self.sections[1:])

    def stage_travels(self) -> List[Tuple[int, float, float]]:
        """(outer index, travel at its start, at its end), from fully extended: the outermost section first."""
        out, t = [], 0.0
        for k in range(len(self.sections) - 1, 0, -1):
            out.append((k, t, t + self.sections[k].length))
            t += self.sections[k].length
        return out

    def chain_half_angle_deg(self, top: int, top_z: float) -> float:
        """The half-angle of the light leaving the chain whose top section is ``top``, its exit at ``top_z``: the
        section's given angle, or the larger of the steepest direct ray from the source's disc to the exit's rim,
        atan((r_exit + r_source) / z), and the angle the étendue makes the light fill, asin(r_source / r_exit)
        (in a section, 2D: an ideal chain's design angle, reached by its reflected light)."""
        given = self.sections[top].exit_half_angle_deg
        if given is not None:
            return float(given)
        r = self.sections[top].r_exit
        direct = math.degrees(math.atan2(r + self.source_radius, top_z))
        etendue = math.degrees(math.asin(min(1.0, self.source_radius / r)))
        return max(direct, etendue)

    def placement(self, travel: float) -> Placement:
        """Every section's place at this travel, by the rule; the outer section's lit test.

        Raises:
            NestingError: A travel outside [0, travel_max], or a placement where a section's wall would cut
                through another's (an inner wall outside an outer one where both are).
        """
        t = float(travel)
        if t < -1e-9 or t > self.travel_max + 1e-9:
            raise NestingError(f"travel {t} is outside [0, {self.travel_max}]")
        t = min(max(t, 0.0), self.travel_max)
        secs = self.sections
        if len(secs) == 1:
            return Placement(0.0, secs[0].length, 0, 0.0, secs[0].length,
                             (SectionPlace(secs[0].name, 0, "chain", 0.0, secs[0].length),),
                             self.chain_half_angle_deg(0, secs[0].length), False, None)
        outer, inserted = 1, secs[1].length
        for k, t0, t1 in self.stage_travels():
            if t <= t1 + 1e-12:
                outer, inserted = k, t - t0
                break
        chain_top = sum(s.length for s in secs[:outer])
        exit_z = chain_top + secs[outer].length - inserted
        places = []
        z = 0.0
        for i, s in enumerate(secs):
            if i < outer:
                places.append(SectionPlace(s.name, i, "chain", z, z + s.length))
                z += s.length
            else:
                places.append(SectionPlace(s.name, i, "outer" if i == outer else "parked",
                                           exit_z - s.length, exit_z))
        places = tuple(places)
        self._check_nesting(places)
        theta = self.chain_half_angle_deg(outer - 1, chain_top)
        lit_from = self._lit_from(outer, places[outer], chain_top, exit_z, secs[outer - 1].r_exit, theta)
        return Placement(t, exit_z, outer, inserted, chain_top, places, theta, lit_from is not None, lit_from)

    def _lit_from(self, k: int, place: SectionPlace, z_c: float, z_exit: float, r_c: float,
                  theta_deg: float, steps: int = 400) -> Optional[float]:
        """The lowest height in (z_c, z_exit] where the ray from the chain's rim at theta meets section k."""
        if z_exit - z_c <= 1e-12:
            return None
        tan_t = math.tan(math.radians(theta_deg))
        sec = self.sections[k]
        for j in range(1, steps + 1):
            z = z_c + (z_exit - z_c) * j / steps
            if r_c + (z - z_c) * tan_t >= sec.radius(z - place.z_entry) - 1e-12:
                return z
        return None

    def _check_nesting(self, places: Sequence[SectionPlace]) -> None:
        """Where two walls share a height, the one that is inside must stay inside: the chain's inside the outer
        and parked ones', and each parked one inside the next."""
        def r_at(p: SectionPlace, z: float) -> float:
            return self.sections[p.index].radius(z - p.z_entry)

        def overlap(a: SectionPlace, b: SectionPlace) -> Optional[Tuple[float, float]]:
            lo, hi = max(a.z_entry, b.z_entry), min(a.z_exit, b.z_exit)
            return (lo, hi) if hi - lo > 1e-9 else None

        order = list(places)            # inner to outer at any height: chain, then outer, then parked outward
        for i, a in enumerate(order):
            for b in order[i + 1:]:
                if a.state == "chain" and b.state == "chain":
                    continue            # end to end, they share at most a rim
                span = overlap(a, b)
                if span is None:
                    continue
                for j in range(21):
                    z = span[0] + (span[1] - span[0]) * j / 20
                    if r_at(a, z) > r_at(b, z) + NEST_TOL:
                        raise NestingError(
                            f"at travel's placement, {a.name!r} ({a.state}) cuts through {b.name!r} ({b.state}) "
                            f"at z = {z:.4g}: r {r_at(a, z):.4g} against {r_at(b, z):.4g}")

    # -- the zoom's landmarks -------------------------------------------------------------------------------

    def lost_travel(self, *, step: Optional[float] = None) -> List[Tuple[float, float, int]]:
        """The travels where the outer section is in place but unlit, as (start, end, outer index): each run of
        unlit placements in a scan at ``step`` (default the travel's range / 2000). The end of each stage (the
        section slid all the way down, the chain's top on the exit plane) is unlit by construction; a run that
        reaches it ends there."""
        if len(self.sections) == 1:
            return []
        step = step or self.travel_max / 2000
        out: List[Tuple[float, float, int]] = []
        for k, t0, t1 in self.stage_travels():
            ts = [t0 + j * step for j in range(1, int((t1 - t0) / step) + 1)] + [t1]   # t0 is the last stage's end
            run: Optional[float] = None
            for t in ts:
                unlit = t >= t1 - 1e-9 or not self.placement(t).lit
                if unlit and run is None:
                    run = t
                elif not unlit and run is not None:
                    out.append((run, t, k))
                    run = None
            if run is not None and t1 - run > 1e-9:
                out.append((run, t1, k))
        return out

    # -- mirrors for a scene --------------------------------------------------------------------------------

    def wall_points(self, travel: float, *, include_parked: bool = True, samples: int = 0
                    ) -> Dict[str, List[XY]]:
        """Each section's wall at this travel as (r, z) points from entry to exit; ``samples`` > 0 resamples
        a smooth wall (not a cone) at that many points."""
        pl = self.placement(travel)
        out: Dict[str, List[XY]] = {}
        for p in pl.sections:
            if p.state == "parked" and not include_parked:
                continue
            sec = self.sections[p.index]
            if samples and not sec.is_cone:
                ss = [sec.length * j / (samples - 1) for j in range(samples)]
                pts = [(sec.radius(s), p.z_entry + s) for s in ss]
            else:
                pts = [(r, p.z_entry + s) for s, r in sec.profile]
            out[p.name] = pts
        return out

    def mirrors_2d(self, scene: Any, travel: float, *, origin: XY = (0.0, 0.0), include_parked: bool = True,
                   role: Any = None) -> List[Any]:
        """The sections' walls at this travel as 2D mirrors in ``scene``, both sides of the axis: the axis
        through ``origin`` (the source's centre) along +y. A cone is a `Mirror`; a smooth wall a `SplineMirror`
        through its profile's points, its normals from the profile's chords. The left-side mirror (x < 0)
        carries the section's name, its image the name with " (image)": `export_sheet_profile` keeps the left
        ones as the revolve's half-section."""
        from ...core.scene_objs.mirror.mirror import Mirror  # noqa: PLC0415
        from .spline import SplineMirror  # noqa: PLC0415

        ox, oy = origin
        out = []
        by_name = {sec.name: sec for sec in self.sections}
        for name, pts in self.wall_points(travel, include_parked=include_parked).items():
            slopes = by_name[name].slopes
            for side, label in ((-1.0, name), (1.0, f"{name} (image)")):
                xy = [(ox + side * r, oy + z) for r, z in pts]
                if len(xy) == 2:
                    m = Mirror(scene, {"p1": {"x": xy[0][0], "y": xy[0][1]}, "p2": {"x": xy[1][0], "y": xy[1][1]}})
                else:
                    normals = _chord_normals(xy) if slopes is None else [(-1.0, side * k) for k in slopes]
                    m = SplineMirror(scene, xy, normals, name=label)
                m.name = label
                if role is not None:
                    m.role = role
                out.append(m)
        return out


def _chord_normals(pts: Sequence[XY]) -> List[XY]:
    """A normal at each point: normal to the chord through its neighbours (to the end chord at an end)."""
    out = []
    for i in range(len(pts)):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
        tx, ty = b[0] - a[0], b[1] - a[1]
        out.append((-ty, tx))
    return out


def sections_from_profile(name: str, z: Sequence[float], r: Sequence[float], *, every: int = 1,
                          exit_half_angle_deg: Optional[float] = None) -> Section:
    """A section from a measured or designed wall: its heights and radii (any origin), every ``every``-th
    point kept (and the last)."""
    if len(z) != len(r) or len(z) < 2:
        raise ValueError("a wall needs as many radii as heights, at least two")
    idx = list(range(0, len(z), max(int(every), 1)))
    if idx[-1] != len(z) - 1:
        idx.append(len(z) - 1)
    z0 = float(z[0])
    return Section(name, tuple((float(z[i]) - z0, float(r[i])) for i in idx),
                   exit_half_angle_deg=exit_half_angle_deg)
