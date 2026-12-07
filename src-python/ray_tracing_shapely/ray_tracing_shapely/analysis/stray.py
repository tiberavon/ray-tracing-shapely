"""
Python-specific module: stray light, the paths that reach a target other than by design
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
PYTHON-SPECIFIC MODULE: stray light (`C-MFG-09`)
===============================================================================
Schaub (Molded Optics, chapter 3) defines a stray-light **path** as the
sequence of events a beam goes through before it reaches the detector, and
its **order** as the number of stray events in it: "transmits through lens
1" is not one, a ghost reflection is. A path of order 0 that is not the
design is direct illumination; paths above order 2 rarely matter, their power
falling as the nth power.

**The design is the element's.** A designed element names the paths light is
meant to take through it (`BasePrism.design_paths`): a singlet's S1 then S2, a
TIR collimator's 12b then 12a and 22b, TIR at 22c, then 22a. `stray_scan`
traces the scene with the hit records on, takes every segment that crosses
the target, rebuilds its events from its lineage (the object and the face it
hit, by functional label, and what happened there: ``refract``, ``reflect``,
``tir``, ``scatter``), and groups the flux by that sequence. A sequence that
is a design path is design light; otherwise its order is the number of its
events outside the closest design path (its length less their longest common
subsequence). The ghosts are traced already (a glass's Fresnel split,
``partialReflect``).

**It closes** (`C-MFG-09`). The paths partition the light: their flux adds up
to what a plain trace of the same scene, without the records, puts across
the target, to rounding. A scan that lost or double-counted a path would
not.

**Critical and illuminated** (Schaub section 3.3). A stray mechanism matters
only on a surface the detector sees (critical) that the source lights
(illuminated). `critical_illuminated` traces forward from the scene's
sources and backward from the target (a Lambertian beam on it, the sources
removed), and tallies the power incident on each face both ways.

**Mitigation** (Schaub Table 3.4, section 3.5.6). A face can be finished
(`BasePrism.set_finish`): ``"black"`` paint absorbs, a ``"ground"`` face
scatters, an ``"ar"`` coating reflects a quarter of the bare Fresnel share
(99 % against 96 % transmitted). `mitigate` scans before and after, and says
which stray paths the finish removed, how the target's power changed, and,
given the moulding cost, what an AR coating costs (Mäkinen eq. 8.9).
`add_lip` raises a lip on a face, the flange a moulded part is often given,
so that its TIR path can be found and removed.
===============================================================================
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

XY = Tuple[float, float]


class StrayError(ValueError):
    """A stray-light scan that cannot be made as asked, with the reason."""


@dataclass(frozen=True)
class Event:
    """What happened to a ray at an object: the object's name, the face's functional label ("" when the
    object has none) and the kind (``refract``, ``reflect``, ``tir``, ``scatter``)."""

    element: str
    face: str
    kind: str

    def __str__(self) -> str:
        return f"{self.element}:{self.face} {self.kind}" if self.face else f"{self.element} {self.kind}"


@dataclass(frozen=True)
class StrayPath:
    """One sequence of events, and the light that reached the target along it.

    Attributes:
        events: The events, from the source on.
        flux: The power it put across the target (signed: across the target's left normal is positive).
        share: That over the power emitted.
        rays: How many segments crossed the target along it.
        order: Its stray events: those outside the closest design path (0 for a design path).
        kind: ``"design"``, ``"direct"`` (order 0, not a design path) or ``"stray"``.
    """

    events: Tuple[Event, ...]
    flux: float
    share: float
    rays: int
    order: int
    kind: str

    def through(self, element: str, face: str, kind: Optional[str] = None) -> bool:
        """Whether an event of the path is at that face (and of that kind)."""
        return any(e.element == element and e.face == face and (kind is None or e.kind == kind) for e in self.events)

    def describe(self) -> str:
        chain = " → ".join(str(e) for e in self.events) or "(direct)"
        return f"{self.kind:6s} order {self.order}  {self.share:9.3e}  {chain}"

    def as_dict(self) -> Dict[str, Any]:
        return {"events": [[e.element, e.face, e.kind] for e in self.events], "flux": self.flux, "share": self.share,
                "rays": self.rays, "order": self.order, "kind": self.kind}


@dataclass(frozen=True)
class StrayScan:
    """The light on a target, path by path.

    Attributes:
        receiver: The target segment.
        emitted: The power the sources emitted.
        plain: What a plain trace of the scene (no hit records) put across the target.
        design: The design paths the paths were read against.
        paths: Every path, largest flux first.
        seed: The trace's seed.
    """

    receiver: Tuple[XY, XY]
    emitted: float
    plain: float
    design: Tuple[Tuple[Event, ...], ...]
    paths: Tuple[StrayPath, ...]
    seed: int

    @property
    def total(self) -> float:
        """The flux of every path together."""
        return float(sum(p.flux for p in self.paths))

    def flux_of(self, kind: str) -> float:
        """The flux of the paths of a kind (``design``, ``direct``, ``stray``)."""
        return float(sum(p.flux for p in self.paths if p.kind == kind))

    @property
    def efficiency(self) -> float:
        """The flux on the target over the power emitted."""
        return self.total / self.emitted if self.emitted else 0.0

    @property
    def stray_share(self) -> float:
        """The stray paths' flux over the flux on the target."""
        return self.flux_of("stray") / self.total if self.total else 0.0

    @property
    def closes(self) -> bool:
        """The paths add up to the plain trace's flux, to rounding (`C-MFG-09`)."""
        return abs(self.total - self.plain) <= 1e-9 * max(abs(self.plain), self.emitted, 1e-300)

    def stray(self, order: Optional[int] = None) -> List[StrayPath]:
        """The stray paths (of one order), largest first."""
        return [p for p in self.paths if p.kind == "stray" and (order is None or p.order == order)]

    def by_order(self) -> Dict[int, float]:
        """The flux of each order (0 includes the design light)."""
        out: Dict[int, float] = {}
        for p in self.paths:
            out[p.order] = out.get(p.order, 0.0) + p.flux
        return dict(sorted(out.items()))

    def flux_through(self, element: str, face: str, kind: Optional[str] = None) -> float:
        """The flux of the paths with an event at that face (and of that kind)."""
        return float(sum(p.flux for p in self.paths if p.through(element, face, kind)))

    def describe(self, top: int = 10) -> str:
        lines = [f"on the target: {self.efficiency:.4f} of the emitted power (plain trace {self.plain / self.emitted:.4f}"
                 f"{', closes' if self.closes else ', DOES NOT CLOSE'}); design {self.flux_of('design') / self.emitted:.4f}"
                 f", direct {self.flux_of('direct') / self.emitted:.2e}, stray {self.flux_of('stray') / self.emitted:.2e}",
                 f"  {len(self.paths)} paths; by order: "
                 + ", ".join(f"{k}: {v / self.emitted:.2e}" for k, v in self.by_order().items())]
        lines += ["  " + p.describe() for p in self.paths[:top]]
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"receiver": [list(p) for p in self.receiver], "emitted": self.emitted, "plain": self.plain,
                "total": self.total, "closes": self.closes, "efficiency": self.efficiency,
                "flux": {k: self.flux_of(k) for k in ("design", "direct", "stray")}, "stray_share": self.stray_share,
                "by_order": {str(k): v for k, v in self.by_order().items()},
                "design": [[[e.element, e.face, e.kind] for e in d] for d in self.design],
                "paths": [p.as_dict() for p in self.paths], "seed": self.seed}


# --- tracing ------------------------------------------------------------------------------------

def _emits(obj: Any) -> bool:
    module = type(obj).__module__
    return ".light_source." in module or ".sources." in module


#: The scans' weak-ray threshold, 10^-exp: a ghost tree is followed until its rays are this dim (orders
#: far above Schaub's 2, which "rarely" matter). Both the scan and its plain trace use it.
MIN_BRIGHTNESS_EXP = 8


def _run(scene: Any, seed: int, max_rays: int, record: bool,
         floor_exp: int = MIN_BRIGHTNESS_EXP) -> Tuple[Any, List[Any], float]:
    """Trace the scene itself (a designed glass built from a profile has no scene-file form), the global
    random seeded; the scene's settings are restored after."""
    from ..core.simulator import Simulator  # noqa: PLC0415
    had = hasattr(scene, "min_brightness_exp")
    saved = getattr(scene, "min_brightness_exp", None)
    state = random.getstate()
    try:
        scene.min_brightness_exp = int(floor_exp)
        random.seed(seed)
        sim = Simulator(scene, max_rays=max_rays, record_surface_hits=record)
        segments = sim.run()
    finally:
        random.setstate(state)
        if had:
            scene.min_brightness_exp = saved
        else:
            del scene.min_brightness_exp
    if len(segments) >= max_rays:
        raise StrayError(f"the trace reached max_rays ({max_rays}): raise it, or lower the ray density")
    emitted = float(sum(r.brightness_s + r.brightness_p for r in sim.lineage.get_roots()))
    return sim, segments, emitted


def _xy(p: Any) -> XY:
    return (float(p["x"]), float(p["y"])) if isinstance(p, dict) else (float(p.x), float(p.y))


def _receiver(receiver: Sequence[Sequence[float]]) -> Tuple[XY, XY]:
    try:
        a, b = (tuple(float(v) for v in p) for p in receiver)
    except (TypeError, ValueError):
        raise StrayError(f"the receiver is [[x, y], [x, y]], got {receiver!r}") from None
    if len(a) != 2 or len(b) != 2 or a == b:
        raise StrayError(f"the receiver is two distinct points [[x, y], [x, y]], got {receiver!r}")
    return a, b


def _crossing(segments: Sequence[Any], a: XY, b: XY) -> Tuple[np.ndarray, np.ndarray]:
    """The segments that cross the target (between its ends), and their signed power (positive across
    its left normal)."""
    if not len(segments):
        return np.zeros(0, int), np.zeros(0)
    arr = np.array([(*_xy(r.p1), *_xy(r.p2), r.brightness_s + r.brightness_p) for r in segments], float)
    px, py, dx, dy, w = arr[:, 0], arr[:, 1], arr[:, 2] - arr[:, 0], arr[:, 3] - arr[:, 1], arr[:, 4]
    ux, uy = b[0] - a[0], b[1] - a[1]
    den = dx * uy - dy * ux
    ok = den != 0.0
    den = np.where(ok, den, 1.0)
    t = ((a[0] - px) * uy - (a[1] - py) * ux) / den
    f = ((a[0] - px) * dy - (a[1] - py) * dx) / den
    keep = ok & (t >= 0.0) & (t <= 1.0) & (f >= 0.0) & (f <= 1.0)
    sign = np.where(dx * (-uy) + dy * ux > 0, 1.0, -1.0)
    idx = np.nonzero(keep)[0]
    return idx, (w * sign)[idx]


def _face(obj: Any, edge_index: Optional[int]) -> str:
    label = obj.edge_label(edge_index) if hasattr(obj, "edge_label") else None
    if label is not None:
        return label
    return "" if edge_index is None or not hasattr(obj, "spans") else f"#{edge_index}"


class _Events:
    """Each segment's events from the source on, from its lineage, memoised."""

    def __init__(self, scene: Any, lineage: Any) -> None:
        self.objs = {getattr(o, "_uuid", None): o for o in getattr(scene, "objs", [])}
        self.lineage = lineage
        self.memo: Dict[str, Tuple[Event, ...]] = {}

    def __call__(self, seg: Any) -> Tuple[Event, ...]:
        chain: List[Any] = []
        cur = seg
        while cur is not None and cur.uuid not in self.memo:
            chain.append(cur)
            cur = self.lineage.get_segment(cur.parent_uuid) if cur.parent_uuid else None
        events = self.memo[cur.uuid] if cur is not None else ()
        for s in reversed(chain):
            parent = self.lineage.get_segment(s.parent_uuid) if s.parent_uuid else None
            if parent is not None:
                obj = self.objs.get(parent.hit_surface_uuid)
                name = (getattr(obj, "name", None) or type(obj).__name__) if obj is not None else "?"
                face = _face(obj, getattr(parent, "hit_edge_index", None)) if obj is not None else ""
                events = events + (Event(str(name), face, str(s.interaction_type or "?")),)
            self.memo[s.uuid] = events
        return events


def _lcs(a: Sequence[Event], b: Sequence[Event]) -> int:
    row = [0] * (len(b) + 1)
    for x in a:
        prev = 0
        for j, y in enumerate(b, 1):
            cur = row[j]
            row[j] = prev + 1 if x == y else max(row[j], row[j - 1])
            prev = cur
    return row[-1]


def design_of(scene: Any) -> Tuple[Tuple[Event, ...], ...]:
    """The scene's design paths: the one element that declares them (`BasePrism.design_paths`), as events.

    Raises:
        StrayError: No element declares them, or more than one does (their order along the light is the
            designer's: pass ``design`` to `stray_scan`).
    """
    owners = [o for o in getattr(scene, "objs", []) if hasattr(o, "design_paths") and o.design_paths()]
    if not owners:
        raise StrayError("no element in the scene declares its design paths: pass design=[[(element, face, kind), "
                         "...], ...], or set_design_paths on the element")
    if len(owners) > 1:
        raise StrayError(f"{len(owners)} elements declare design paths ({', '.join(str(o.name) for o in owners)}); "
                         "their order along the light is the designer's: pass design=")
    o = owners[0]
    return tuple(tuple(Event(str(o.name), label, kind) for label, kind in path) for path in o.design_paths())


def _design(scene: Any, design: Optional[Iterable[Iterable[Any]]]) -> Tuple[Tuple[Event, ...], ...]:
    if design is None:
        return design_of(scene)
    out = []
    for path in design:
        out.append(tuple(e if isinstance(e, Event) else Event(*(str(v) for v in e)) for e in path))
    if not out:
        raise StrayError("design names no path")
    return tuple(out)


def stray_scan(scene: Any, receiver: Sequence[Sequence[float]], *, design: Optional[Iterable[Iterable[Any]]] = None,
               seed: int = 0, max_rays: int = 2_000_000, min_brightness_exp: int = MIN_BRIGHTNESS_EXP) -> StrayScan:
    """The light on a target, path by path, each classified against the design (`C-MFG-09`).

    Args:
        scene: The scene, traced as it is (with its finishes); it is not changed.
        receiver: The target, [[x, y], [x, y]]; light is counted across its left normal, between its ends.
        design: The design paths, each a sequence of `Event` or (element, face, kind); by default the one
            element's that declares them (`design_of`).
        seed: The trace's seed.
        max_rays: The trace's limit.
        min_brightness_exp: Rays dimmer than 10^-exp are not traced (both traces).

    Raises:
        StrayError: A malformed receiver, no design, or a trace that reached ``max_rays``.
    """
    a, b = _receiver(receiver)
    paths_design = _design(scene, design)
    sim, segments, emitted = _run(scene, seed, max_rays, record=True, floor_exp=min_brightness_exp)
    idx, flux = _crossing(segments, a, b)
    events = _Events(scene, sim.lineage)
    groups: Dict[Tuple[Event, ...], List[float]] = {}
    for i, w in zip(idx, flux):
        g = groups.setdefault(events(segments[int(i)]), [0.0, 0])
        g[0] += float(w)
        g[1] += 1
    _, plain_segments, _ = _run(scene, seed, max_rays, record=False, floor_exp=min_brightness_exp)
    plain = float(_crossing(plain_segments, a, b)[1].sum())
    known = set(paths_design)
    out = []
    for ev, (w, n) in groups.items():
        order = min(len(ev) - _lcs(ev, d) for d in paths_design)
        kind = "design" if ev in known else ("direct" if order == 0 else "stray")
        out.append(StrayPath(ev, w, w / emitted if emitted else 0.0, int(n), order, kind))
    out.sort(key=lambda p: -abs(p.flux))
    return StrayScan((a, b), emitted, plain, paths_design, tuple(out), seed)


# --- critical and illuminated faces ----------------------------------------------------------------

@dataclass(frozen=True)
class FaceLight:
    """One face: the power incident on it from the sources (illuminated) and from the target looking
    back (critical), each over its trace's emitted power."""

    element: str
    face: str
    illuminated: float
    critical: float
    both: bool

    def as_dict(self) -> Dict[str, Any]:
        return {"element": self.element, "face": self.face, "illuminated": self.illuminated,
                "critical": self.critical, "both": self.both}


@dataclass(frozen=True)
class CriticalIlluminated:
    """Every face hit either way, and the ones that are both critical and illuminated."""

    faces: Tuple[FaceLight, ...]
    threshold: float
    receiver: Tuple[XY, XY]

    @property
    def critical_and_illuminated(self) -> List[FaceLight]:
        return [f for f in self.faces if f.both]

    def describe(self) -> str:
        lines = [f"faces lit both ways above {self.threshold:g} of each trace's power:",
                 "  element:face          illuminated   critical"]
        for f in self.faces:
            lines.append(f"  {f.element + ':' + f.face:20s}  {f.illuminated:10.3e}  {f.critical:10.3e}"
                         f"{'   both' if f.both else ''}")
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"threshold": self.threshold, "receiver": [list(p) for p in self.receiver],
                "faces": [f.as_dict() for f in self.faces],
                "critical_and_illuminated": [[f.element, f.face] for f in self.critical_and_illuminated]}


def _tally(scene: Any, segments: Sequence[Any]) -> Dict[Tuple[str, str], float]:
    objs = {getattr(o, "_uuid", None): o for o in getattr(scene, "objs", [])}
    out: Dict[Tuple[str, str], float] = {}
    for s in segments:
        obj = objs.get(s.hit_surface_uuid) if s.hit_surface_uuid else None
        if obj is None or _emits(obj):
            continue
        key = (str(getattr(obj, "name", None) or type(obj).__name__), _face(obj, getattr(s, "hit_edge_index", None)))
        out[key] = out.get(key, 0.0) + float(s.brightness_s + s.brightness_p)
    return out


def critical_illuminated(scene: Any, receiver: Sequence[Sequence[float]], *, threshold: float = 0.01,
                         field_deg: float = 180.0, seed: int = 0, max_rays: int = 2_000_000,
                         min_brightness_exp: int = MIN_BRIGHTNESS_EXP,
                         backward_density: Optional[float] = None) -> CriticalIlluminated:
    """The faces the sources light and the target sees (Schaub section 3.3).

    Forward, from the scene's sources; backward, from a Lambertian beam on the target (its full angle
    ``field_deg``) aimed back across it, the sources removed for that trace. A face is both when its share
    of each trace's power is at least ``threshold``. The backward beam is traced at ``backward_density``
    (by default the scene's ray density: a long target emits many rays). The scene is restored after.
    """
    from ..core.scene_objs.light_source.beam import Beam  # noqa: PLC0415
    a, b = _receiver(receiver)
    if not 0.0 < field_deg <= 180.0:
        raise StrayError(f"field_deg is in (0, 180], got {field_deg!r}")
    _, fwd, e_fwd = _run(scene, seed, max_rays, record=True, floor_exp=min_brightness_exp)
    lit = _tally(scene, fwd)
    sources = [o for o in scene.objs if _emits(o)]
    back = Beam(scene, {"p1": {"x": a[0], "y": a[1]}, "p2": {"x": b[0], "y": b[1]}, "emisAngle": float(field_deg),
                        "lambert": True})
    back.name = "target (backward)"
    density = scene.ray_density
    for o in sources:
        scene.remove_object(o)
    scene.add_object(back)
    try:
        if backward_density is not None:
            scene.ray_density = float(backward_density)
        _, bwd, e_bwd = _run(scene, seed, max_rays, record=True, floor_exp=min_brightness_exp)
    finally:
        scene.ray_density = density
        scene.remove_object(back)
        for o in sources:
            scene.add_object(o)
    seen = _tally(scene, bwd)
    faces = []
    for key in sorted(set(lit) | set(seen)):
        il = lit.get(key, 0.0) / e_fwd if e_fwd else 0.0
        cr = seen.get(key, 0.0) / e_bwd if e_bwd else 0.0
        faces.append(FaceLight(key[0], key[1], il, cr, il >= threshold and cr >= threshold))
    faces.sort(key=lambda f: -min(f.illuminated, f.critical))
    return CriticalIlluminated(tuple(faces), float(threshold), (a, b))


# --- mitigation ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Mitigation:
    """A finish on faces of an element, and the stray light before and after it.

    Attributes:
        element, faces, finish: What was finished, and how.
        before, after: The scans.
        removed: The stray paths through those faces that carried light before and carry none after.
        power_gain: The target's flux after over before, less 1.
        coating: For an AR coating with a moulding cost given, its cost (Mäkinen eq. 8.9), else None.
    """

    element: str
    faces: Tuple[str, ...]
    finish: str
    before: StrayScan
    after: StrayScan
    removed: Tuple[StrayPath, ...]
    power_gain: float
    coating: Optional[Dict[str, Any]] = None

    def describe(self, top: int = 5) -> str:
        lines = [f"{self.finish} on {self.element}:{', '.join(self.faces)}: target power {self.power_gain:+.2%}, "
                 f"stray {self.before.flux_of('stray') / self.before.emitted:.2e} → "
                 f"{self.after.flux_of('stray') / self.after.emitted:.2e} of the emitted"]
        lines += [f"  removed: {p.describe()}" for p in self.removed[:top]]
        if len(self.removed) > top:
            more = f"and {len(self.removed) - top} more" if top else f"{len(self.removed)} stray paths"
            lines.append(f"  {more} removed, each below {self.removed[max(top - 1, 0)].share:.1e}")
        if self.coating:
            lines.append(f"  coating: {self.coating['eur_per_piece']:.4f} €/piece ({self.coating['source']})")
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"element": self.element, "faces": list(self.faces), "finish": self.finish,
                "before": self.before.as_dict(), "after": self.after.as_dict(),
                "removed": [p.as_dict() for p in self.removed], "power_gain": self.power_gain,
                "coating": self.coating}


def mitigate(scene: Any, receiver: Sequence[Sequence[float]], element: str, faces: Any, finish: str, *,
             design: Optional[Iterable[Iterable[Any]]] = None, seed: int = 0, max_rays: int = 2_000_000,
             min_brightness_exp: int = MIN_BRIGHTNESS_EXP, before: Optional[StrayScan] = None,
             moulding: Any = None, cost_inputs: Any = None) -> Mitigation:
    """Finish faces of an element (``"black"``, ``"ground"``, ``"ar"``) and scan before and after.

    Args:
        faces: A functional label, or several.
        before: The scan without the finish, if made already (with the same seed and settings).
        moulding, cost_inputs: For ``"ar"``: the moulding cost (a `Moulding` or € per piece) and the
            `cost.CostInputs` (its ``coatings``), to cost the coating (eq. 8.9).

    The element's finishes are restored after.

    Raises:
        StrayError: No such element, or one that takes no finish.
    """
    obj = scene.get_object_by_name(element) if hasattr(scene, "get_object_by_name") else None
    if obj is None or not hasattr(obj, "set_finish"):
        raise StrayError(f"no element {element!r} that takes a finish in the scene")
    labels = (faces,) if isinstance(faces, str) else tuple(faces)
    kw = dict(design=design, seed=seed, max_rays=max_rays, min_brightness_exp=min_brightness_exp)
    if before is None:
        before = stray_scan(scene, receiver, **kw)
    saved = dict(getattr(obj, "edge_finishes", None) or {})
    try:
        for label in labels:
            obj.set_finish(label, finish)
        after = stray_scan(scene, receiver, **kw)
    finally:
        obj.edge_finishes = saved
    still = {p.events for p in after.paths if p.flux != 0.0}
    removed = tuple(p for p in before.stray()
                    if any(p.through(element, f) for f in labels) and p.events not in still)
    gain = after.total / before.total - 1.0 if before.total else math.inf
    coating = None
    if finish == "ar" and moulding is not None:
        from ..optical_elements.manufacturing.cost import coating_cost, cost_inputs as _inputs  # noqa: PLC0415
        c = cost_inputs if cost_inputs is not None else _inputs()
        coating = {"eur_per_piece": float(coating_cost(moulding, c)), "coatings": float(c["coatings"]),
                   "source": "Mäkinen, Handbook of Plastic Optics, eq. 8.9 (the coating runs, and the moulded parts a "
                             "failed coating loses)"}
    return Mitigation(element, labels, finish, before, after, removed, float(gain), coating)


# --- a lip on a face (a flange) -------------------------------------------------------------------

def add_lip(element: Any, face: str, *, fraction: float, depth: float, label: str = "FL",
            scene: Any = None) -> Any:
    """A copy of a designed glass with a lip raised on a flat face: the outer ``fraction`` of the face
    (the end farther from the revolve axis, or from the outline's centre) stands ``depth`` proud of it,
    along its outward normal, the flange a moulded part is often given. The lip's front is
    ``<face>-lip``, with the face's role and mechanism; its sides are ``<label>-in`` (toward the axis)
    and ``<label>-out`` (role blocker, no mechanism). Every label stays distinct in a half-section, so
    the copy revolves into 3D. Its design paths are the element's, and each one through the face again
    through the lip's front. The finishes are not copied. Not added to the scene.

    Raises:
        StrayError: No flat face of that label, a fraction outside (0, 1), or a depth not positive.
    """
    from ..optical_elements.manufacturing.perturb import profile_of  # noqa: PLC0415
    from ..optical_elements.prisms.base_prism import BasePrism  # noqa: PLC0415
    if not 0.0 < fraction < 1.0:
        raise StrayError(f"fraction is in (0, 1), got {fraction!r}")
    if not depth > 0.0:
        raise StrayError(f"depth is positive, got {depth!r}")
    prof = profile_of(element)
    pts = [tuple(map(float, p)) for p in prof["points"]]
    axis = getattr(element, "revolve_axis", None)
    if isinstance(axis, dict):
        o, d = axis["point"], axis["direction"]
        dn = math.hypot(*d)

        def reach(p: XY) -> float:
            return abs((p[0] - o[0]) * d[1] - (p[1] - o[1]) * d[0]) / dn
    else:
        cx, cy = float(np.mean([p[0] for p in pts])), float(np.mean([p[1] for p in pts]))

        def reach(p: XY) -> float:
            return math.hypot(p[0] - cx, p[1] - cy)

    def line(p: XY, q: XY, like: Dict[str, Any], **change: Any) -> Tuple[List[XY], Dict[str, Any]]:
        span = {k: v for k, v in like.items() if k not in ("index_start", "index_end")}
        span.update(change)
        span["curve"] = {"type": "line"}
        return [p, q], span

    out_pts: List[XY] = []
    out_nrm: List[XY] = []
    out_spans: List[Dict[str, Any]] = []
    raised = 0
    for sp in prof["spans"]:
        i, j = sp["index_start"], sp["index_end"]
        curve = (sp.get("curve") or {}).get("type", "line") if isinstance(sp.get("curve"), dict) else "line"
        if sp.get("short_label") == face and curve == "line" and j - i == 2:
            p, m = pts[i], pts[i + 1]
            ux, uy = m[0] - p[0], m[1] - p[1]
            length = math.hypot(ux, uy)
            nx, ny = uy / length, -ux / length              # the outward normal of a span of the outline
            def side(where: str) -> Dict[str, Any]:
                return {"short_label": f"{label}-{where}", "long_label": f"Flange ({where}er side)",
                        "role": "blocker", "mechanism": None}
            front = {"short_label": f"{face}-lip", "long_label": f"{sp.get('long_label') or face} (lip)"}
            if reach(p) >= reach(m):
                c = (p[0] + fraction * ux, p[1] + fraction * uy)
                lp, lc = (p[0] + depth * nx, p[1] + depth * ny), (c[0] + depth * nx, c[1] + depth * ny)
                pieces = [line(p, lp, sp, **side("out")), line(lp, lc, sp, **front), line(lc, c, sp, **side("in")),
                          line(c, m, sp)]
            else:
                c = (m[0] - fraction * ux, m[1] - fraction * uy)
                lc, lm = (c[0] + depth * nx, c[1] + depth * ny), (m[0] + depth * nx, m[1] + depth * ny)
                pieces = [line(p, c, sp), line(c, lc, sp, **side("in")), line(lc, lm, sp, **front),
                          line(lm, m, sp, **side("out"))]
            raised += 1
        else:
            pieces = [([pts[k] for k in range(i, j)], dict(sp))]
            pieces[0][1]["_normals"] = [tuple(map(float, prof["normals"][k])) for k in range(i, j)]
        for seg_pts, span in pieces:
            normals = span.pop("_normals", None)
            if normals is None:
                (ax, ay), (bx, by) = seg_pts
                ln = math.hypot(bx - ax, by - ay)
                normals = [((by - ay) / ln, -(bx - ax) / ln)] * 2
            span["index_start"] = len(out_pts)
            out_pts += seg_pts
            out_nrm += normals
            span["index_end"] = len(out_pts)
            out_spans.append(span)
    if not raised:
        raise StrayError(f"{getattr(element, 'name', element)!r} has no flat face labelled {face!r}")
    new = dict(prof, points=[list(p) for p in out_pts], normals=[list(v) for v in out_nrm], spans=out_spans)
    glass = BasePrism.from_profile(scene if scene is not None else element.scene, new, n=float(element.refIndex))
    glass.name = getattr(element, "name", None)
    if hasattr(element, "design_paths") and element.design_paths():
        paths = list(element.design_paths())
        paths += [tuple((f"{face}-lip" if lab == face else lab, kind) for lab, kind in path)
                  for path in paths if any(lab == face for lab, _ in path)]
        glass.set_design_paths(paths)
    return glass


__all__ = ["MIN_BRIGHTNESS_EXP", "CriticalIlluminated", "Event", "FaceLight", "Mitigation", "StrayError", "StrayPath", "StrayScan",
           "add_lip", "critical_illuminated", "design_of", "mitigate", "stray_scan"]
