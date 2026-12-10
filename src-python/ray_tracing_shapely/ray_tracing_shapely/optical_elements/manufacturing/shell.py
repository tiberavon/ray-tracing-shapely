"""
Python-specific module: a mirror made a moulded part -- a plastic shell behind it, metallised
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
A moulded reflector (`C-MFG-20`)
===============================================================================
A designed mirror is a curve with no thickness: the measures of a moulded part
(`outline_polygon` and everything after it) refuse it. A moulded reflector is a
plastic shell whose front face is the mirror, vacuum-metallised. This module
makes that shell from the mirror's curve, so it is measured and costed as any
part:

- **The shell.** The curve, sampled, with a wall of ``wall_mm`` behind it, on the
  side away from the light (``light_point`` names a point the light is on). Its
  section is a band; revolved, the half on one side of the axis makes the solid
  (the curve must not cross the axis); extruded, the band itself. A wall that
  folds on itself (the curve bends tighter than the wall behind it) is refused:
  the shell would not be a part; with ``back="filled"`` the back is solid there,
  as the mould fills it (a trough's cusp, a revolved arm's tight bend).
- **The part.** The band is a `CurvedGlass` of the shell material's index (it is
  never traced: only its front face is optical): its face and its back are
  splines through the curve's points, its two ends straight, and its generator
  is declared, so
  `MoldedPart`, `estimate_part`, `volume_mass`, `cooling_wall` and the rules read
  it as any part.
- **The coating.** One metallisation per part (`cost_inputs(coatings=1)`,
  Mäkinen's eq. 8.9 for the run and the parts a failed run loses).
- **The reflectance.** The trace's: `REFLECTANCE` (protected vacuum aluminium,
  0.90, assumed) unless the coater's value is given, and it goes into the 3D
  component (``components_3d``'s ``reflectance``).

Not modelled: draft on the shell's back, ribs, a mounting flange or land, the
gate; a free-form reflector (its shell is a 3D offset).
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence, Tuple, Union

import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.validation import explain_validity

from .cost import CostInputs, cost_inputs
from .materials import MoldingMaterial, material as lookup
from .part import MoldedPart
from .scale import PhysicalScale, require_scale
from .sourced import Constant, ManufacturingError, Override

#: A protected vacuum-aluminium mirror's reflectance in the visible (assumed: a representative value).
REFLECTANCE = Constant("reflectance", 0.90, "1",
                       "protected vacuum-deposited aluminium, about 0.88-0.92 at normal incidence across the visible: "
                       "a representative value; the coater's datasheet replaces it", "assumed")
#: The shell's default wall, mm (the stream's decision D5).
WALL_MM = 2.0


def curve_points(mirrors: Sequence[Any], samples: int = 41) -> np.ndarray:
    """The mirrors' curves as one (k, 2) array, in the order given, each sampled ``samples`` times.

    A mirror with ``point_at`` and ``extent`` (a conic, an arc) is sampled over its extent; a `SplineMirror` over
    its curve's parameter, at least ``samples`` points and four in each span between two knots (its knots kept);
    a flat one (``p1``,
    ``p2``) by its two ends. Joined ends repeated by consecutive mirrors are dropped.
    """
    out = []
    for m in mirrors:
        curve = getattr(m, "curve", None)
        if curve is not None and hasattr(curve, "p_start") and hasattr(curve, "point"):
            spans = max(len(curve.points) - 1, 1)
            per = max(4, -(-(samples - 1) // spans))
            ps = np.linspace(curve.p_start, curve.p_end, spans * per + 1)
            pts = [curve.point(float(p)) for p in ps]
        elif hasattr(m, "point_at") and hasattr(m, "extent"):
            s0, s1 = m.extent
            pts = [m.point_at(s) for s in np.linspace(s0, s1, samples)]
        elif hasattr(m, "p1") and hasattr(m, "p2"):
            pts = [(m.p1["x"], m.p1["y"]), (m.p2["x"], m.p2["y"])]
        else:
            raise ManufacturingError(f"{type(m).__name__}: not a mirror curve (no point_at/extent, no p1/p2)")
        pts = np.asarray(pts, float)
        if out and np.linalg.norm(out[-1][-1] - pts[0]) < 1e-9:
            pts = pts[1:]
        out.append(pts)
    if not out:
        raise ManufacturingError("no mirrors given")
    return np.vstack(out)


@dataclass(frozen=True)
class ReflectorShell:
    """A mirror's moulded shell.

    Attributes:
        element: The shell's section, a `CurvedGlass` of the material's index, its generator declared.
        face: The mirror's curve (k, 2), design units.
        wall_mm: The wall behind it.
        material: The shell's material.
        reflectance: The metallised face's reflectance, for the trace.
        scale: mm per design unit.
        notes: What it leans on.
    """

    element: Any
    face: np.ndarray
    wall_mm: float
    material: MoldingMaterial
    reflectance: Constant
    scale: PhysicalScale
    notes: Tuple[str, ...]

    def part(self) -> MoldedPart:
        """The shell as a `MoldedPart` (its index is the material's)."""
        return MoldedPart(self.element, self.material)

    def inputs(self, base: Optional[CostInputs] = None, **changes: Any) -> CostInputs:
        """Cost inputs with one metallisation per part (`coatings` = 1), on ``base`` (Table 8.1 by default)."""
        coat = changes.pop("coatings", None)
        c = cost_inputs(base, **changes) if changes else (base if base is not None else cost_inputs())
        if coat is None:
            coat = Constant("coatings", 1.0, "1", "one vacuum metallisation of the reflector's face", "override")
        return cost_inputs(c, coatings=coat)

    def as_dict(self) -> Dict[str, Any]:
        return {"name": getattr(self.element, "name", ""), "wall_mm": self.wall_mm, "material": self.material.key,
                "reflectance": self.reflectance.as_dict(), "scale": self.scale.as_dict(),
                "face_points": int(len(self.face)), "notes": list(self.notes)}


def _normals(points: np.ndarray) -> np.ndarray:
    t = np.gradient(points, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    return np.c_[-t[:, 1], t[:, 0]]


def reflector_shell(curve: Union[np.ndarray, Sequence[Any]], scale: PhysicalScale, *,
                    light_point: Sequence[float], generator: Any, material: Union[str, MoldingMaterial] = "PC",
                    wall_mm: float = WALL_MM, name: str = "shell", reflectance: Optional[Override] = None,
                    samples: int = 41, back: str = "offset") -> ReflectorShell:
    """A moulded shell behind a mirror's curve.

    Args:
        curve: The mirror's curve, (k, 2) in design units, or mirrors (`curve_points`). For a revolved part, the
            curve on one side of the axis only.
        scale: mm per design unit.
        light_point: A point on the side the light is on (the focus, a point of the axis inside a CPC).
        generator: The solid: a `Revolve` (about the mirror's axis) or an `Extrude`.
        material: The shell's plastic (PC by default, decision D5).
        wall_mm: The wall behind the face.
        name: The part's name.
        reflectance: The coater's reflectance, an `Override` ("1"); `REFLECTANCE` otherwise.
        back: ``"offset"``, the face offset by the wall (a band); ``"filled"``, the back solid where the offset
            would fold, as the mould fills it. For an extruded trough whose two arms meet in a cusp (a CMPC's or
            CMEC's under its tube): the region the face and the chord between its ends enclose, grown by the wall,
            less that region, on the face's side of the chord, the ends cut along the chord. For a revolved arm
            that bends tighter than the wall (a tailored secondary at its receiver): the face's one-sided buffer
            by the wall, away from the light.

    Raises:
        ManufacturingError: A wall that folds (the curve bends tighter than the wall; ``back="filled"`` makes it
            solid), a revolved curve or filled back crossing its axis, a reflectance outside (0, 1].
    """
    from ...core.scene import Scene  # noqa: PLC0415
    from ..curved_glass import CurvedGlass  # noqa: PLC0415
    from ..generators import Revolve, declare  # noqa: PLC0415

    scale = require_scale(scale, what="reflector_shell")
    mat = material if isinstance(material, MoldingMaterial) else lookup(material)
    face = np.asarray(curve, float) if isinstance(curve, np.ndarray) else curve_points(curve, samples)
    if face.ndim != 2 or face.shape[1] != 2 or len(face) < 2:
        raise ManufacturingError(f"{name}: a mirror's curve is (k, 2) points, got shape {face.shape}")
    if not (wall_mm > 0):
        raise ManufacturingError(f"{name}: a wall must be positive, got {wall_mm!r} mm")
    if back not in ("offset", "filled"):
        raise ManufacturingError(f"{name}: a shell's back is 'offset' or 'filled', got {back!r}")
    wall = wall_mm / scale.mm_per_unit
    normals = _normals(face)
    toward = np.asarray(light_point, float) - face
    if np.sum(np.einsum("ij,ij->i", toward, normals)) < 0:
        normals = -normals
    if isinstance(generator, Revolve):
        (px, py), (dx, dy) = generator.point, generator.direction
        side = (face[:, 0] - px) * dy - (face[:, 1] - py) * dx
        on_axis = np.abs(side) < 1e-9 * max(1.0, float(np.abs(face).max()))
        if np.any(side[~on_axis] > 0) and np.any(side[~on_axis] < 0):
            raise ManufacturingError(f"{name}: a revolved shell is made from the curve on one side of its axis; "
                                     "this one crosses it (give one arm, or half of a dish)")
    if back == "filled":
        return _filled_shell(face, wall, generator, mat, wall_mm, name, reflectance, scale,
                             normals if isinstance(generator, Revolve) else None)
    back = face - wall * normals
    ring = np.vstack([face, back[::-1]])
    poly = Polygon(ring)
    if not poly.is_valid:
        raise ManufacturingError(f"{name}: a {wall_mm:g} mm wall behind this mirror folds on itself "
                                 f"({explain_validity(poly)}): the curve bends tighter than the wall; "
                                 "back='filled' makes it solid (C-MFG-20)")
    tangents = np.c_[normals[:, 1], -normals[:, 0]]
    if np.sum(np.einsum("ij,ij->i", np.gradient(face, axis=0), tangents)) < 0:
        tangents = -tangents

    def entry(q, curve=None):
        e = {"x": float(q[0]), "y": float(q[1]), "arc": False}
        if curve is not None:
            e["curve"] = curve
        return e

    face_curve = {"type": "spline", "points": face.tolist(), "tangents": tangents.tolist()}
    back_curve = {"type": "spline", "points": back[::-1].tolist(), "tangents": (-tangents[::-1]).tolist()}
    element = CurvedGlass(Scene(), {"path": [entry(face[0], face_curve), entry(face[-1]), entry(back[-1], back_curve),
                                             entry(back[0])], "refIndex": float(mat.n_d)})
    element.name = name
    element.cut_ends = (1, 3)       # the two straight ends between face and back: not walls (wall_map)
    declare(element, generator)
    notes = ("the shell's back is the face offset by its wall: no draft on the back, no ribs, flange or gate",
             f"its index is {mat.key}'s; the shell is not traced, only its metallised face")
    return ReflectorShell(element, face, float(wall_mm), mat, _reflectance(reflectance, name), scale, notes)


def _reflectance(reflectance: Optional[Override], name: str) -> Constant:
    if reflectance is None:
        return REFLECTANCE
    if reflectance.unit != "1" or not (0 < float(reflectance.value) <= 1):
        raise ManufacturingError(f"{name}: a reflectance is a share in (0, 1] ('1'), got {reflectance.value!r} "
                                 f"{reflectance.unit!r}")
    return Constant("reflectance", float(reflectance.value), "1", reflectance.source, "override")


def _filled_shell(face: np.ndarray, wall: float, generator: Any, mat: MoldingMaterial, wall_mm: float, name: str,
                  reflectance: Optional[Override], scale: PhysicalScale,
                  normals: Optional[np.ndarray] = None) -> ReflectorShell:
    """The ``back="filled"`` shell. A trough: the enclosed region grown by the wall, less the region, on the face's
    side. A revolved arm (``normals``, toward the light, given): the face's one-sided buffer by the wall, away from
    the light, so the back is solid where the face bends tighter than the wall."""

    big = 10.0 * (float(np.ptp(face, axis=0).max()) + wall)
    a, b = face[0], face[-1]
    if normals is not None:
        t = np.gradient(face, axis=0)
        light_left = np.sum(t[:, 0] * normals[:, 1] - t[:, 1] * normals[:, 0]) > 0
        solid = LineString(face).buffer(-wall if light_left else wall, single_sided=True, quad_segs=16)
        (px, py), (dx, dy) = generator.point, generator.direction
        ring_xy = np.asarray(solid.exterior.coords) if solid.geom_type == "Polygon" else face
        side = (ring_xy[:, 0] - px) * dy - (ring_xy[:, 1] - py) * dx
        if np.any(side > 1e-9 * big) and np.any(side < -1e-9 * big):
            raise ManufacturingError(f"{name}: a {wall_mm:g} mm filled back crosses the axis it is revolved about")
        return _shell_from_solid(solid, face, a, b, big, generator, mat, wall_mm, name, reflectance, scale)
    inside = Polygon(face)
    if not inside.is_valid or inside.area <= 0:
        raise ManufacturingError(f"{name}: the face and the chord between its ends do not enclose a region "
                                 f"({explain_validity(inside)}): a filled back needs a trough")
    chord = b - a
    if not np.linalg.norm(chord) > 0:
        raise ManufacturingError(f"{name}: a filled back needs a face whose ends differ")
    u = chord / np.linalg.norm(chord)
    n = np.array([-u[1], u[0]])
    side = np.einsum("ij,j->i", face - a, n)
    if np.max(side) <= 0:
        n = -n
    half = Polygon([a - big * u, b + big * u, b + big * u + big * n, a - big * u + big * n])
    solid = inside.buffer(wall, quad_segs=16).difference(inside).intersection(half)
    return _shell_from_solid(solid, face, a, b, big, generator, mat, wall_mm, name, reflectance, scale)


def _shell_from_solid(solid: Any, face: np.ndarray, a: np.ndarray, b: np.ndarray, big: float, generator: Any,
                      mat: MoldingMaterial, wall_mm: float, name: str, reflectance: Optional[Override],
                      scale: PhysicalScale) -> ReflectorShell:
    """The shell whose section is `solid`, its face `face` (from `a` to `b`) and its rear the rest of the ring."""
    from ...core.scene import Scene  # noqa: PLC0415
    from ..curved_glass import CurvedGlass  # noqa: PLC0415
    from ..generators import declare  # noqa: PLC0415

    pieces = [g for g in getattr(solid, "geoms", [solid]) if g.geom_type == "Polygon" and g.area > 1e-12 * big ** 2]
    if len(pieces) != 1 or not pieces[0].is_valid or pieces[0].interiors:
        raise ManufacturingError(f"{name}: a {wall_mm:g} mm filled back is not one solid ({len(pieces)} pieces)")
    ring = np.asarray(pieces[0].exterior.coords)[:-1]
    ia = int(np.argmin(np.linalg.norm(ring - a, axis=1)))
    ring = np.roll(ring, -ia, axis=0)                   # the ring from the face's first end
    ib = int(np.argmin(np.linalg.norm(ring - b, axis=1)))
    tol = 1e-6 * big
    if np.linalg.norm(ring[0] - a) > tol or np.linalg.norm(ring[ib] - b) > tol:
        raise ManufacturingError(f"{name}: the filled back does not keep the face's ends")
    mid = face[len(face) // 2]
    if np.min(np.linalg.norm(ring[:ib + 1] - mid, axis=1)) > tol:   # the face is the other way round
        ring = np.roll(ring[::-1], 1, axis=0)
        ib = int(np.argmin(np.linalg.norm(ring - b, axis=1)))
    rear = ring[ib + 1:]                                # from the face's last end round to its first, its ends off
    rear = rear[np.r_[True, np.linalg.norm(np.diff(rear, axis=0), axis=1) > tol]]
    if len(rear) < 2:
        raise ManufacturingError(f"{name}: the filled back has no rear curve")

    def unit_tangents(q: np.ndarray) -> np.ndarray:
        t = np.gradient(q, axis=0)
        return t / np.linalg.norm(t, axis=1)[:, None]

    def entry(q, curve=None):
        e = {"x": float(q[0]), "y": float(q[1]), "arc": False}
        if curve is not None:
            e["curve"] = curve
        return e

    face_curve = {"type": "spline", "points": face.tolist(), "tangents": unit_tangents(face).tolist()}
    back_curve = {"type": "spline", "points": rear.tolist(), "tangents": unit_tangents(rear).tolist()}
    element = CurvedGlass(Scene(), {"path": [entry(face[0], face_curve), entry(face[-1]), entry(rear[0], back_curve),
                                             entry(rear[-1])], "refIndex": float(mat.n_d)})
    element.name = name
    element.cut_ends = (1, 3)       # the two straight ends between face and back: not walls (wall_map)
    declare(element, generator)
    notes = ("the shell's back fills behind the face to its wall (a cusp's notch, or a bend tighter than the wall, "
             "solid): no draft on the back, no ribs, flange or gate",
             f"its index is {mat.key}'s; the shell is not traced, only its metallised face")
    return ReflectorShell(element, face, float(wall_mm), mat, _reflectance(reflectance, name), scale, notes)


__all__ = ["REFLECTANCE", "ReflectorShell", "WALL_MM", "curve_points", "reflector_shell"]
