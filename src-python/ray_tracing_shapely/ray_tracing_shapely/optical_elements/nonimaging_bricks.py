"""
Python-specific module: nonimaging_bricks -- the faces a nonimaging optic is made of, each with its property checked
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
NONIMAGING BRICKS -- a face, the property it guarantees, and the join
===============================================================================
A nonimaging optic round an axis is designed face by face, each face with a
property (constant optical path from a point F, total internal reflection with
a margin). A brick is one such face, made from its arguments, its property
checked when it is made:

- ``flat_face``: a straight face from one point to another (a floor, an exit, a
  mount), with its label, its role and how light meets it.
- ``refracting_wall``: a straight face light from F enters, refracted into the
  glass; the fan it makes inside is recorded.
- ``collimating_face``: the face, a thickness in front of a flat face x = f,
  that sends F's light out parallel to the axis (constant optical path).
- ``tir_face``: the face that takes F's light after a refracting wall, reflects
  it totally (with a margin over the critical angle) and sends it out parallel
  after a flat exit face, or at its tilt.

All in a canonical frame: F at the origin, the axis along +x, the section in
the half-plane r = y >= 0.

``join_faces`` closes the faces of the upper half-section, in order from the
axis back to the axis, into the whole section: mirrored about the axis, a face
that meets the axis (a central lens, a floor) made one span across it, a step
inserted where two faces do not meet (labelled ``ST``, a blocker). ``FacesGlass``
is a glass built from its bricks' arguments, placed at F and turned like the
constructors, its faces labelled. ``tir_cup_faces`` gives the faces of
`TIRCollimator`'s section, made as its constructor makes them: joined, they
are its outline.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .lenses.collimator_design import collimating_face as _collimating_points
from .lenses.collimator_design import dot as _dot
from .lenses.collimator_design import spline_descriptor
from .lenses.collimator_design import unit as _unit
from .prisms.base_prism import BasePrism
from .prisms.nonimaging_geometry import isl, rfr, rfxnrm
from .roles import Mechanism, Role

XY = Tuple[float, float]

#: The form a face's JSON carries.
FORMAT = "nonimaging_face/1"
#: How light meets a face: refracted, totally reflected, mirrored (a coating), or not at all (a mount, a step).
MECHANISMS = ("refract", "tir", "reflect", None)
#: A designed face's checks, to this share of its size (path lengths) or in radians (directions).
EXACT = 1e-9


class BrickError(ValueError):
    """A brick that cannot be made from its arguments, or a join that cannot close, with the reason."""


@dataclass(frozen=True)
class FaceCheck:
    """One quantity of a brick's property: its value, the target, the tolerance."""

    quantity: str
    value: float
    target: float
    tolerance: float

    @property
    def holds(self) -> bool:
        return abs(self.value - self.target) <= self.tolerance

    def to_dict(self) -> Dict[str, Any]:
        return {"quantity": self.quantity, "value": self.value, "target": self.target, "tolerance": self.tolerance,
                "holds": self.holds}


@dataclass(frozen=True)
class Face:
    """One face of a section and the property it guarantees.

    Attributes:
        kind: The brick it was made by (`BRICKS`).
        arguments: What it was made from: ``make(kind, **arguments)`` makes it again.
        label, long_label: Its names on the glass.
        role: ``entrance``, ``exit``, ``wall`` or ``blocker``.
        mechanism: How light meets it (`MECHANISMS`).
        points: Its points in the canonical frame, in the brick's own order.
        normals: Each point's unit normal (a straight face: its two ends').
        guarantees: The property, in words.
        checks: The property checked.
        notes: What else the making found (angles, margins).
    """

    kind: str
    arguments: Dict[str, Any]
    label: str
    long_label: str
    role: str
    mechanism: Optional[str]
    points: Tuple[XY, ...]
    normals: Tuple[XY, ...]
    guarantees: str
    checks: Tuple[FaceCheck, ...] = ()
    notes: Dict[str, Any] = field(default_factory=dict)

    @property
    def curved(self) -> bool:
        return len(self.points) > 2

    @property
    def holds(self) -> bool:
        return all(c.holds for c in self.checks)

    def to_dict(self) -> Dict[str, Any]:
        """The JSON form: what it was made from, its points, the property and its checks."""
        return {"format": FORMAT, "kind": self.kind, "arguments": dict(self.arguments), "label": self.label,
                "long_label": self.long_label, "role": self.role, "mechanism": self.mechanism,
                "points": [list(p) for p in self.points], "normals": [list(v) for v in self.normals],
                "guarantees": self.guarantees, "checks": [c.to_dict() for c in self.checks], "holds": self.holds,
                "notes": dict(self.notes)}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Face":
        """The face made again from its kind and arguments; refused if its points are not the form's.

        Raises:
            BrickError: Another format, or points that do not match.
        """
        if not isinstance(d, Mapping) or d.get("format", FORMAT) != FORMAT or "kind" not in d:
            raise BrickError(f"a face is a {FORMAT} form with its kind and arguments, got {d!r}"[:300])
        made = make(str(d["kind"]), **dict(d.get("arguments") or {}))
        if "points" in d and [list(p) for p in made.points] != [list(p) for p in d["points"]]:
            raise BrickError(f"the {d['kind']} face {made.label!r} made from its arguments has other points than "
                             "the form's")
        return made


def _role(role: str) -> str:
    try:
        return Role(role).value
    except ValueError:
        raise BrickError(f"role is one of {', '.join(r.value for r in Role)}, got {role!r}") from None


def _point(p: Any, what: str) -> XY:
    try:
        x, y = (float(v) for v in p)
    except (TypeError, ValueError):
        raise BrickError(f"{what} is [x, r] in mm, got {p!r}") from None
    if not (math.isfinite(x) and math.isfinite(y)) or y < 0.0:
        raise BrickError(f"{what} lies in the upper half-section (r >= 0), got {p!r}")
    return (x, y)


def _line_normal(a: XY, b: XY) -> XY:
    d = _unit((b[0] - a[0], b[1] - a[1]))
    return (-d[1], d[0])


# --- the bricks ------------------------------------------------------------------------------------------------

def flat_face(start: Any, end: Any, label: str, long_label: Optional[str] = None, role: str = "blocker",
              mechanism: Optional[str] = None) -> Face:
    """A straight face from ``start`` to ``end`` ([x, r] each, mm).

    Raises:
        BrickError: The two ends one point, a point below the axis, an unknown role or mechanism.
    """
    a, b = _point(start, "start"), _point(end, "end")
    if mechanism not in MECHANISMS:
        raise BrickError(f"mechanism is one of {MECHANISMS}, got {mechanism!r}")
    length = math.dist(a, b)
    if not length > 0.0:
        raise BrickError(f"{label}: a flat face from a point to itself")
    nrm = _line_normal(a, b)
    return Face("flat_face", {"start": list(a), "end": list(b), "label": label, "long_label": long_label,
                              "role": role, "mechanism": mechanism},
                label, long_label or label, _role(role), mechanism, (a, b), (nrm, nrm),
                f"a flat face from ({a[0]:.6g}, {a[1]:.6g}) to ({b[0]:.6g}, {b[1]:.6g})",
                (FaceCheck("length over 0 (mm)", float(length > 0.0), 1.0, 0.0),), {"length": length})


def refracting_wall(n: float, start: Any, end: Any, label: str = "22b", long_label: str = "Cavity Wall") -> Face:
    """A straight face that light from F at the origin enters, refracted into glass of index ``n``.

    Raises:
        BrickError: An index not over 1; a face F lies behind (light from F would meet it from inside).
    """
    if not float(n) > 1.0:
        raise BrickError(f"{label}: the glass's index must be over 1, got {n!r}")
    a, b = _point(start, "start"), _point(end, "end")
    ell = _unit((b[0] - a[0], b[1] - a[1]))
    into = (-ell[1], ell[0])                                       # into the glass, away from F
    facing = -_dot(into, (-a[0], -a[1]))                           # F on the air side: over 0
    fan = []
    for p in (a, b):
        i = _unit(p)
        r = rfr((-i[0], -i[1]), into, 1.0, float(n))
        fan.append(math.degrees(math.atan2(r[1], r[0])))
    return Face("refracting_wall", {"n": float(n), "start": list(a), "end": list(b), "label": label,
                                    "long_label": long_label},
                label, long_label, "entrance", "refract", (a, b), (into, into),
                f"light from F enters it from the air, refracted into the glass between {fan[0]:.3f} and "
                f"{fan[1]:.3f} deg from the axis",
                (FaceCheck("F on the air side (1: yes)", float(facing > 0.0), 1.0, 0.0),),
                {"fan_deg": fan, "draft_deg": math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))})


def collimating_face(n: float, lens_distance: float, center_thickness: float, rim_radius: float,
                     points: int = 33, label: str = "12a", long_label: str = "Central Front Face") -> Face:
    """The face ``center_thickness`` in front of a flat face at x = ``lens_distance`` that sends the light of F,
    through the flat face out to ``rim_radius`` on it, out parallel to the axis: points from the vertex out.

    Raises:
        BrickError: An index not over 1, a length not over 0, fewer than 3 points.
    """
    n, f, t, rb = float(n), float(lens_distance), float(center_thickness), float(rim_radius)
    if not n > 1.0 or not min(f, t, rb) > 0.0 or int(points) < 3:
        raise BrickError(f"{label}: n over 1, lens_distance, center_thickness and rim_radius over 0, 3 points or "
                         "more")
    phi_max = math.atan2(rb, f)
    pts, nrms = _collimating_points(n, f, t, phi_max, int(points))
    worst_snell, worst_path = 0.0, 0.0
    c = (n - 1.0) * t                                              # F to the plane x = 0 after it, on the axis
    for k, (p, nrm) in enumerate(zip(pts, nrms)):
        phi = phi_max * k / (int(points) - 1)
        q = (f, f * math.tan(phi))
        r = _unit((p[0] - q[0], p[1] - q[1]))                      # inside, from the flat face to this one
        worst_snell = max(worst_snell, abs(n * (r[0] * nrm[1] - r[1] * nrm[0]) - nrm[1]))   # leaving along +x
        worst_path = max(worst_path, abs(math.hypot(q[0], q[1]) + n * math.dist(q, p) - p[0] - c))
    return Face("collimating_face", {"n": n, "lens_distance": f, "center_thickness": t, "rim_radius": rb,
                                     "points": int(points), "label": label, "long_label": long_label},
                label, long_label, "exit", "refract", tuple(pts), tuple(nrms),
                f"light from F, through the flat face at {f:.6g} mm, leaves it parallel to the axis",
                (FaceCheck("Snell's law for light leaving along the axis, the worst residual", worst_snell, 0.0,
                           EXACT),
                 FaceCheck("optical path from F off the axis's (mm), the worst", worst_path, 0.0, EXACT * f)),
                {"vertex": list(pts[0]), "rim": list(pts[-1])})


def tir_face(n: float, wall_start: Any, wall_end: Any, start: Any, exit_tilt_deg: float = 0.0,
             outer_radius: Optional[float] = None, points: int = 33, label: str = "22c",
             long_label: str = "TIR Face") -> Face:
    """The face that takes F's light after the refracting wall from ``wall_start`` to ``wall_end`` (a cavity's
    wall, its rear end first), from ``start`` (its rear end) onward, reflects it totally and sends it out along
    the axis after a flat exit face tilted ``exit_tilt_deg``; to ``outer_radius`` if given, else to the ray
    through the wall's front end. Points from its rear end.

    Raises:
        BrickError: No ray through the wall reaches ``start``; an outer radius the face cannot reach; a face
            short of total internal reflection.
    """
    n = float(n)
    top, corner = _point(wall_start, "wall_start"), _point(wall_end, "wall_end")
    p0 = _point(start, "start")
    count = int(points)
    if not n > 1.0 or count < 3:
        raise BrickError(f"{label}: n over 1 and 3 points or more")
    ell = _unit((corner[0] - top[0], corner[1] - top[1]))
    n_b = (-ell[1], ell[0])
    tau = math.radians(float(exit_tilt_deg))
    back = rfr((1.0, 0.0), (-math.cos(tau), math.sin(tau)), 1.0, n)
    d_in = (-back[0], -back[1])

    def through(phi: float) -> Tuple[XY, XY]:
        i = (math.cos(phi), math.sin(phi))
        q = isl((0.0, 0.0), i, top, ell)
        return q, rfr((-i[0], -i[1]), n_b, 1.0, n)

    phi_c, phi_top = math.atan2(corner[1], corner[0]), math.atan2(top[1], top[0])

    def miss(phi: float) -> float:
        q, r = through(phi)
        return r[0] * (p0[1] - q[1]) - r[1] * (p0[0] - q[0])

    lo, hi = phi_c, phi_top
    if (miss(lo) > 0.0) == (miss(hi) > 0.0):
        raise BrickError(f"{label}: no ray from F through the wall reaches its rear end {p0}; move it or the wall")
    for _ in range(64):
        mid = 0.5 * (lo + hi)
        if (miss(mid) > 0.0) == (miss(lo) > 0.0):
            lo = mid
        else:
            hi = mid
    phi_start = 0.5 * (lo + hi)
    q0, _ = through(phi_start)
    c = math.hypot(q0[0], q0[1]) + n * math.dist(q0, p0) - n * _dot(d_in, p0)

    def on(phi: float) -> Tuple[XY, XY]:
        q, r = through(phi)
        s = (c - math.hypot(q[0], q[1]) + n * _dot(d_in, q)) / (n * (1.0 - _dot(d_in, r)))
        return (q[0] + s * r[0], q[1] + s * r[1]), r

    phi_end = phi_c
    if outer_radius is not None:
        full = on(phi_c)[0][1]
        if not p0[1] < float(outer_radius) <= full:
            raise BrickError(f"{label}: outer_radius must lie in ({p0[1]:.4g}, {full:.4g}], the radii it can reach; "
                             f"got {outer_radius}")
        lo, hi = phi_c, phi_start
        for _ in range(64):
            mid = 0.5 * (lo + hi)
            if on(mid)[0][1] > float(outer_radius):
                lo = mid
            else:
                hi = mid
        phi_end = 0.5 * (lo + hi)
    crit = math.asin(1.0 / n)
    margin, worst_dir = math.inf, 0.0
    pts, nrms = [], []
    for k in range(count):
        phi = phi_start + (phi_end - phi_start) * k / (count - 1)
        p, r = on(phi)
        nrm = rfxnrm(r, d_in)
        margin = min(margin, math.acos(min(1.0, abs(_dot(r, nrm)))) - crit)
        refl = (r[0] - 2.0 * _dot(r, nrm) * nrm[0], r[1] - 2.0 * _dot(r, nrm) * nrm[1])
        worst_dir = max(worst_dir, math.dist(refl, d_in))
        pts.append(p)
        nrms.append(nrm)
    if margin <= 0.0:
        raise BrickError(f"{label}: the face falls {math.degrees(-margin):.2f} deg short of total internal "
                         "reflection; reduce the exit tilt or change the wall")
    return Face("tir_face", {"n": n, "wall_start": list(top), "wall_end": list(corner), "start": list(p0),
                             "exit_tilt_deg": float(exit_tilt_deg), "outer_radius": outer_radius,
                             "points": count, "label": label, "long_label": long_label},
                label, long_label, "wall", "tir", tuple(pts), tuple(nrms),
                f"light from F, after the wall, reflects totally (at least {math.degrees(margin):.3f} deg over the "
                f"critical angle) and leaves along the axis after an exit tilted {float(exit_tilt_deg):g} deg",
                (FaceCheck("reflected direction off the one asked, the worst", worst_dir, 0.0, EXACT),
                 FaceCheck("over the critical angle (1: yes)", float(margin > 0.0), 1.0, 0.0)),
                {"tir_margin_deg": math.degrees(margin), "d_in": list(d_in), "phi_corner": math.degrees(phi_c),
                 "phi_start": math.degrees(phi_start), "phi_top": math.degrees(phi_top),
                 "phi_end": math.degrees(phi_end), "outer_radius": pts[-1][1]})


#: The bricks by name.
BRICKS: Dict[str, Callable[..., Face]] = {"flat_face": flat_face, "refracting_wall": refracting_wall,
                                          "collimating_face": collimating_face, "tir_face": tir_face}


def make(kind: str, **arguments: Any) -> Face:
    """A brick by its name.

    Raises:
        BrickError: An unknown kind, arguments it does not take, or what the brick refuses.
    """
    if kind not in BRICKS:
        raise BrickError(f"no brick {kind!r}; the bricks: {', '.join(BRICKS)}")
    try:
        return BRICKS[kind](**arguments)
    except TypeError as exc:
        raise BrickError(f"{kind}: {exc}") from None


# --- the join --------------------------------------------------------------------------------------------------

def _oriented(faces: Sequence[Face], tol: float) -> List[Tuple[Face, List[XY], List[XY]]]:
    """The upper half's faces in order, each turned to run on from the one before; a step where two do not meet."""
    out: List[Tuple[Face, List[XY], List[XY]]] = []
    for k, face in enumerate(faces):
        pts, nrms = list(face.points), list(face.normals)
        if k == 0:
            if abs(pts[-1][1]) <= tol:                            # the first runs from the axis out
                pts, nrms = pts[::-1], nrms[::-1]
            if abs(pts[0][1]) > tol:
                raise BrickError(f"the first face, {face.label}, must start on the axis (r = 0)")
        else:
            end = out[-1][1][-1]
            if math.dist(pts[-1], end) < math.dist(pts[0], end):
                pts, nrms = pts[::-1], nrms[::-1]
            if math.dist(pts[0], end) > tol:
                step = flat_face(end, pts[0], "ST", "Step", "blocker")
                out.append((step, [end, pts[0]], list(step.normals)))
        out.append((face, pts, nrms))
    if abs(out[-1][1][-1][1]) > tol:
        raise BrickError(f"the last face, {faces[-1].label}, must end on the axis (r = 0)")
    return out


def join_faces(faces: Sequence[Face], world: Callable[[XY], XY] = lambda p: p,
               world_vec: Callable[[XY], XY] = lambda v: v) -> Tuple[List[Dict[str, Any]], List[Tuple[str, str, Role]]]:
    """The whole section from the upper half's faces, in order from the axis back to the axis: its outline (a
    glass's path, each entry the start of an edge, a curved edge with its curve) and each edge's (label, long
    label, role). The first and last faces meet the axis and are made one edge across it; the others are
    mirrored; a step joins two faces that do not meet.

    Raises:
        BrickError: Fewer than two faces, a first or last face off the axis.
    """
    if len(faces) < 2:
        raise BrickError("a section needs two faces or more, the first and the last on the axis")
    scale = max(abs(c) for f in faces for p in f.points for c in p)
    run = _oriented(faces, EXACT * scale)

    def low(p: XY) -> XY:
        return (p[0], -p[1])

    def tag(face: Face) -> Tuple[str, str, Role]:
        return (face.label, face.long_label, Role(face.role))

    def across(out_p: List[XY], out_n: List[XY], down: bool) -> Tuple[XY, Optional[Dict[str, Any]]]:
        """A face that meets the axis (its points from the axis out) as one edge across it: down, from its upper
        end to its lower end; else up."""
        if len(out_p) == 2:
            return (out_p[-1], None) if down else (low(out_p[-1]), None)
        up_p = [low(p) for p in reversed(out_p[1:])] + out_p
        up_n = [(v[0], -v[1]) for v in reversed(out_n[1:])] + out_n
        if down:
            return out_p[-1], spline_descriptor([world(p) for p in reversed(up_p)],
                                                [world_vec(v) for v in reversed(up_n)])
        return low(out_p[-1]), spline_descriptor([world(p) for p in up_p], [world_vec(v) for v in up_n])

    entries: List[Tuple[XY, Optional[Dict[str, Any]], Tuple[str, str, Role]]] = []
    first, f_pts, f_nrms = run[0]
    start, desc = across(f_pts, f_nrms, True)
    entries.append((start, desc, tag(first)))
    for face, pts, nrms in run[1:-1]:                              # the lower half, in order
        desc = None
        if len(pts) > 2:
            desc = spline_descriptor([world(low(p)) for p in pts], [world_vec((v[0], -v[1])) for v in nrms])
        entries.append((low(pts[0]), desc, tag(face)))
    last, l_pts, l_nrms = run[-1]
    start, desc = across(l_pts[::-1], l_nrms[::-1], False)
    entries.append((start, desc, tag(last)))
    for face, pts, nrms in reversed(run[1:-1]):                    # the upper half, back
        desc = None
        if len(pts) > 2:
            desc = spline_descriptor([world(p) for p in reversed(pts)], [world_vec(v) for v in reversed(nrms)])
        entries.append((pts[-1], desc, tag(face)))
    path, ring = [], []
    for p, d, _ in entries:
        x, y = world(p)
        e: Dict[str, Any] = {"x": x, "y": y, "arc": False}
        ring.append((x, y))
        if d is not None:
            e["curve"] = d
            ring += [tuple(q) for q in d["points"][1:-1]]
        path.append(e)
    from shapely.geometry import Polygon  # noqa: PLC0415
    from shapely.validation import explain_validity  # noqa: PLC0415
    outline = Polygon(ring)
    if not outline.is_valid:
        raise BrickError(f"the faces joined do not make one closed outline: {explain_validity(outline)}; "
                         f"faces in order: {', '.join(f.label for f in faces)}")
    return path, [t for _, _, t in entries]


# --- the TIR cup from its bricks -------------------------------------------------------------------------------

#: The TIR cup's light paths: through the central lens, and through the ring.
TIR_CUP_PATHS = ((("12b", "refract"), ("12a", "refract")),
                 (("22b", "refract"), ("22c", "tir"), ("22a", "refract")))


def tir_cup_faces(*, n: float = 1.49, lens_distance: float = 25.9, cavity_radius: float = 18.2,
                  cavity_draft_deg: float = 4.2, cavity_depth: float = 5.35, center_thickness: float = 15.8,
                  mount_radius: float = 21.8, mount_length: float = 2.95, exit_tilt_deg: float = 14.0,
                  outer_radius: Optional[float] = 33.5, points: int = 33) -> List[Face]:
    """The faces of `TIRCollimator`'s upper half-section, made by the bricks as its constructor makes them, in
    order from the axis: the rear face 12b, the cavity wall 22b, the mount 22d, the TIR face 22c, the exit 22a,
    the central lens 12a (a step between 22a and 12a where they do not meet is the join's). As the constructor,
    it refuses a cup whose ring sends light into the central lens.

    Raises:
        BrickError: What a brick refuses; the ring's light reaching 12a.
    """
    f, rb, at = float(lens_distance), float(cavity_radius), float(cavity_depth)
    rt = rb + (f - at) * math.tan(math.radians(cavity_draft_deg))
    lens = collimating_face(n, f, center_thickness, rb, points)
    wall = refracting_wall(n, (at, rt), (f, rb))
    ring = tir_face(n, (at, rt), (f, rb), (at + mount_length, mount_radius), exit_tilt_deg, outer_radius, points)
    edge, front = lens.points[-1], ring.points[-1]
    tau = math.radians(exit_tilt_deg)
    exit_inner = (front[0] - (front[1] - edge[1]) * math.tan(tau), edge[1])
    along, d_in = _unit((front[0] - exit_inner[0], front[1] - exit_inner[1])), tuple(ring.notes["d_in"])
    for p in ring.points[:-1]:                                     # the ring's light must reach 22a, not 12a
        hit = isl(p, d_in, exit_inner, along)
        if hit[1] < exit_inner[1] - EXACT * mount_radius:
            raise BrickError(f"light reflected at 22c (r = {p[1]:.4g}) meets 22a's line at r = {hit[1]:.4g}, inside "
                             f"12a's rim (r = {edge[1]:.4g}); it would reach 12a")
    return [flat_face((f, 0.0), (f, rb), "12b", "Central Rear Face", "entrance", "refract"),
            wall,
            flat_face((at, rt), (at, mount_radius), "22d-back", "Mount Rear Face", "blocker"),
            flat_face((at, mount_radius), ring.points[0], "22d-side", "Mount Side", "blocker"),
            ring,
            flat_face(front, exit_inner, "22a", "Exit Face", "exit", "refract"),
            lens]


class FacesGlass(BasePrism):
    """A glass whose section is its bricks joined (`join_faces`), F at ``position``, its axis turned
    ``rotation`` degrees from +x, its faces labelled.

    Args:
        scene: The scene it is built in.
        faces: The upper half's faces in order from the axis, each as a brick's form (`Face.to_dict`, or
            ``{"kind", "arguments"}``): made again from its arguments.
        n: The glass's index.
        paths: The light's paths through it, as (label, mechanism) in order (a constructor's design paths).
        position: F.
        rotation: The axis's direction, degrees from +x.
        name: Its name.

    Raises:
        BrickError: A face that cannot be made, or a join that cannot close.
    """

    _supports_refinement = False
    type = "FacesGlass"

    def __init__(self, scene: Any, faces: Sequence[Mapping[str, Any]], n: float = 1.49,
                 paths: Optional[Sequence[Sequence[Sequence[str]]]] = None, position: Tuple[float, float] = (0.0, 0.0),
                 rotation: float = 0.0, name: Optional[str] = None) -> None:
        self.faces = [Face.from_dict(f) for f in faces]
        if not self.faces:
            raise BrickError("a glass needs its faces")
        self.paths = [[list(step) for step in p] for p in (paths or [])]
        size = 2.0 * max(p[1] for f in self.faces for p in f.points)
        super().__init__(scene, size=size, position=tuple(position), rotation=float(rotation), n=float(n))
        if self.paths:
            self.set_design_paths([[tuple(step) for step in p] for p in self.paths])
        if name is not None:
            self.name = name

    @property
    def axis_direction(self) -> XY:
        theta = math.radians(self._rotation)
        return (math.cos(theta), math.sin(theta))

    @property
    def focal_point(self) -> XY:
        return (float(self._position[0]), float(self._position[1]))

    def places(self) -> Dict[str, Any]:
        """Its ``focus``, F, where its source goes."""
        from .places import Place  # noqa: PLC0415
        return {"focus": Place(self.focal_point, self.axis_direction)}

    def revolve_axis(self) -> Dict[str, List[float]]:
        return {"point": list(self.focal_point), "direction": list(self.axis_direction)}

    def _world(self, p: XY) -> XY:
        ux, uy = self.axis_direction
        fx, fy = self.focal_point
        return (fx + p[0] * ux - p[1] * uy, fy + p[0] * uy + p[1] * ux)

    def _world_vec(self, v: XY) -> XY:
        ux, uy = self.axis_direction
        return (v[0] * ux - v[1] * uy, v[0] * uy + v[1] * ux)

    def _compute_path(self) -> List[Dict[str, Any]]:
        path, roles = join_faces(self.faces, self._world, self._world_vec)
        self._edge_roles = roles
        self._edge_mechanisms = {"ST": None, **{f.label: None if f.mechanism is None else Mechanism(f.mechanism)
                                                for f in self.faces}}
        return path


__all__ = ["BRICKS", "BrickError", "EXACT", "FORMAT", "Face", "FaceCheck", "FacesGlass", "MECHANISMS",
           "TIR_CUP_PATHS", "collimating_face", "flat_face", "join_faces", "make", "refracting_wall", "tir_cup_faces",
           "tir_face"]
