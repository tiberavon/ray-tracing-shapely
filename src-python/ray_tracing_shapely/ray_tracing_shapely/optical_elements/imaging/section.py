"""
Python-specific module: a lens's meridional section in the 2D scene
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
A sequential prescription, laid out and traced in the 2D scene
===============================================================================
A lens as a lens-design book prints it: one row per surface, its radius, the
thickness after it and the index after it (1 for air). `LensSection` lays it
along +x from the first surface's vertex, and:

- **each glass** between two surfaces is a `SingletLens` (radii in
  Optiland's sign, as the rows give them);
- **a cemented face** (two glasses in a row) is the face two singlets share.
  The simulator merges coincident surfaces, as Ray Optics Simulation does, and
  refracts there by the ratio of the two indices: no element of two glasses is
  needed. The singlets of one cemented group share one semi-diameter, so their
  rims meet;
- **the stop** is two blockers, above and below its opening, standing in front
  of the whole stop surface (`stop_plane`);
- **the image** is the plane at the last row's thickness;
- **the axis** is a scene axis (`symmetry.SymmetryAxis`): the lens's own, named ``"axis"``, through
  `position` along +x, or one given, along which the whole section is laid (`frame`). Each glass declares
  its optical axis as its own line, and is bound to the scene axis: `coaxial_offsets` reads its decenter and
  tilt, and the 3D bridge revolves the scene about the axis;
- **a group moved** (`offsets`, `moved`): a group of glasses, cemented or a singlet, turned about its pivot and
  moved across the axis as one rigid piece, as a sequential lens's surfaces are decentred and tilted together.
  Its glasses' own lines then stand off the axis by the offsets given (read at their centroids);
- **a glass's rim** is where it is given; `fitted` lowers it where the element's faces, or the faces of the air
  space between two glasses, would cross below it (a sequential trace has no solids, and may send rays there);
- **a conic or aspheric face** (`conics`, `aspherics`: Optiland's conic constant and even-asphere coefficients,
  from r²) is the glass's exact curve (`glass_curves`), not an arc;
- **a mirror** (`mirrors`) is a `ConicMirror` named ``M1``, ``M2``, ... in order: its conic exact, its axis the
  lens's. The light turns back there, and the thicknesses after it are negative, as Optiland's are, until the
  next mirror turns it again. A mirror with a hole (`holes`: its radius) is two halves, ``M<i>_upper`` and
  ``M<i>_lower``, which revolve into one ring. Glass is laid out only where the light runs along +x: a
  catadioptric's lenses stand before its first mirror, or after an even number of them;
- **a face all but flat** (its sag at the rim under `FLAT_SAG_MM`) is laid flat. The 2D scene draws an arc
  through three points, and finds a ray's crossing with it from their circle (Ray Optics Simulation's
  geometry, translated as it is); three points that far from bending give an ill-conditioned circle, and rays
  are missed. Such a face's power is under 10⁻⁸ /mm: flat, it moves an image height by about 10⁻⁵ mm at most
  (`flattened` lists them).

The indices are numbers: the core holds no glass catalogue. The Optiland
bridge reads them off a lens at the scene's wavelength (``lens_section``).

`trace` sends one meridional ray, alone in a scene of its own, and follows its
brightest child at each split (a Fresnel reflection beside the refraction): the
ray a sequential tracer follows. It must meet the faces in their order (a ray a
secondary mirror catches on its way in is obscured); its height where it then
crosses the image plane is what is compared with the sequential trace of the
same lens.
===============================================================================
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, replace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from ..lenses.singlet import SingletLens, face_sag, reaches

XY = Tuple[float, float]
#: An axis to lay a section along: None (its own), a scene axis's name, or a `symmetry.SymmetryAxis`.
AxisArg = Union[None, str, Any]
#: The name of a section's own axis.
AXIS = "axis"

#: How much higher than the stop's opening its blockers reach, as a share of the largest semi-diameter.
STOP_REACH = 0.4
#: A barrel's radius over the largest rim (`LensSection.add_barrel`).
BARREL_MARGIN = 1.001
#: The barrel's blockers, as `LensSection.add_barrel` names them.
BARREL_NAMES = ("barrel_upper", "barrel_lower")
#: A face whose sag at its rim is under this, in mm, is laid flat.
FLAT_SAG_MM = 1e-6
#: The thinnest edge `fitted` leaves a glass, in mm.
MIN_EDGE_MM = 0.01


@dataclass(frozen=True)
class SectionRay:
    """One meridional ray's end: its height on the image plane (NaN if it did not reach it), the surfaces it
    met (a blocker counts), and whether a blocker stopped it."""

    height: float
    surfaces_met: int
    blocked: bool


@dataclass(frozen=True)
class LensSection:
    """A sequential prescription as a meridional section.

    Attributes:
        radii: One per surface, Optiland's sign; ``math.inf`` for a plane.
        thicknesses: The distance to the next surface; the last is the distance to the image.
        indices: The index after each surface, 1 for air; the last must be air.
        semi_diameters: One per surface: how far from the axis the glass reaches there.
        stop: The stop's surface, counted from 1, or None for no stop.
        position: The first surface's vertex.
        offsets: Empty, or one ``(decenter, tilt_deg)`` per group of glasses (`groups`): the group moved off the
            axis as one, its glasses cemented. It is turned by ``tilt_deg`` counter-clockwise about its pivot
            (`pivot`), then moved ``decenter`` mm across the axis, positive on the right of the light (as
            `symmetry.offsets` reads it). The stop moves with the group whose surface it is.
        conics: Empty (all spheres), or one conic constant per surface (Optiland's ``k``).
        aspherics: Empty, or one tuple of even-asphere coefficients per surface (from r², as Optiland's
            ``even_asphere``; empty for none).
        mirrors: The surfaces (from 1) that are mirrors. A mirror is curved, conic and not aspheric; the index
            after it is the air it turns back into.
        holes: Empty, or one hole radius per mirror, in the order of `mirrors` (0: none).
        per_face: False (the default): each group of glasses is as wide as its widest face, so a cemented
            group has one rim. True: each face reaches its own semi-diameter, as a lens listing's clear
            apertures give them, and each glass's rim runs straight from its front face's edge to its back
            face's; a ray outside a face's clear aperture meets the rim and is stopped.
    """

    radii: Tuple[float, ...]
    thicknesses: Tuple[float, ...]
    indices: Tuple[float, ...]
    semi_diameters: Tuple[float, ...]
    stop: Optional[int] = None
    position: Tuple[float, float] = (0.0, 0.0)
    offsets: Tuple[Tuple[float, float], ...] = ()
    conics: Tuple[float, ...] = ()
    aspherics: Tuple[Tuple[float, ...], ...] = ()
    mirrors: Tuple[int, ...] = ()
    holes: Tuple[float, ...] = ()
    per_face: bool = False

    def __post_init__(self) -> None:
        n = len(self.radii)
        if n == 0:
            raise ValueError("a section needs at least one surface")
        if not len(self.thicknesses) == len(self.indices) == len(self.semi_diameters) == n:
            raise ValueError(f"one radius, thickness, index and semi-diameter per surface: got {n}, "
                             f"{len(self.thicknesses)}, {len(self.indices)}, {len(self.semi_diameters)}")
        if self.indices[-1] != 1.0:
            raise ValueError("the medium after the last surface is the image space: air, index 1")
        if self.stop is not None and not 1 <= self.stop <= n:
            raise ValueError(f"the stop is surface {self.stop}, outside 1..{n}")
        if self.conics and len(self.conics) != n:
            raise ValueError(f"one conic constant per surface, or none: {n} surfaces, {len(self.conics)} conics")
        if self.aspherics and len(self.aspherics) != n:
            raise ValueError(f"one coefficient tuple per surface, or none: {n} surfaces, "
                             f"{len(self.aspherics)} tuples")
        if not all(math.isfinite(v) for v in self.conics) or not all(
                math.isfinite(a) for c in self.aspherics for a in c):
            raise ValueError("conic constants and aspheric coefficients are finite numbers")
        if len(set(self.mirrors)) != len(self.mirrors) or not all(1 <= m <= n for m in self.mirrors):
            raise ValueError(f"mirrors are distinct surfaces in 1..{n}, got {list(self.mirrors)}")
        if self.holes and len(self.holes) != len(self.mirrors):
            raise ValueError(f"one hole radius per mirror, or none: {len(self.mirrors)} mirrors, "
                             f"{len(self.holes)} holes")
        for m, hole in zip(self.mirrors, self.holes or [0.0] * len(self.mirrors)):
            k = m - 1
            if math.isinf(self.radii[k]):
                raise ValueError(f"surface {m}: a plane mirror; a mirror here is a curved ConicMirror")
            if any(self.aspheric(k)):
                raise ValueError(f"surface {m}: an aspheric mirror; a mirror here is a conic (ConicMirror)")
            if self.indices[k] != 1.0 or (k > 0 and self.indices[k - 1] != 1.0):
                raise ValueError(f"surface {m}: a mirror in glass; a mirror here stands in air")
            if not 0.0 <= hole < self.semi_diameters[k]:
                raise ValueError(f"surface {m}: a hole of {hole:g} mm in a mirror {self.semi_diameters[k]:g} mm "
                                 "high")
            if not reaches(self.semi_diameters[k], self.radii[k], self.conic(k)):
                raise ValueError(f"surface {m}: the conic does not reach {self.semi_diameters[k]:g} mm")
        for k, (t, nk) in enumerate(zip(self.thicknesses, self.indices), start=1):
            d = self.direction(k - 1)
            if nk != 1.0 and d < 0:
                raise ValueError(f"surface {k}: glass where the light runs back (after a mirror); glass is laid "
                                 "out only where it runs along +x")
            if nk != 1.0 and not t > 0.0:
                raise ValueError(f"surface {k}: a glass {t:g} mm thick")
            if t * d < 0.0:
                raise ValueError(f"surface {k}: a thickness of {t:g} mm where the light runs "
                                 f"{'forward' if d > 0 else 'back'}: thicknesses take the sign of the light's "
                                 "direction (negative after a mirror)")
        if self.offsets:
            if len(self.offsets) != len(self.groups()):
                raise ValueError(f"one (decenter, tilt) per group of glasses: {len(self.groups())} groups, "
                                 f"{len(self.offsets)} offsets")
            for g, (d, t) in enumerate(self.offsets, start=1):
                if not (math.isfinite(d) and math.isfinite(t) and abs(t) < 90.0):
                    raise ValueError(f"group {g}: offsets are finite and the tilt within ±90°, got ({d}, {t})")

    @classmethod
    def from_rows(cls, rows: Sequence[Tuple[float, float, float]], semi_diameters: Sequence[float], *,
                  stop: Optional[int] = None, position: Tuple[float, float] = (0.0, 0.0),
                  offsets: Sequence[Tuple[float, float]] = (), conics: Sequence[float] = (),
                  aspherics: Sequence[Sequence[float]] = (), mirrors: Sequence[int] = (),
                  holes: Sequence[float] = ()) -> "LensSection":
        """From ``(radius, thickness after, index after)`` rows."""
        return cls(tuple(float(r[0]) for r in rows), tuple(float(r[1]) for r in rows),
                   tuple(float(r[2]) for r in rows), tuple(float(h) for h in semi_diameters), stop, position,
                   tuple((float(d), float(t)) for d, t in offsets), tuple(float(v) for v in conics),
                   tuple(tuple(float(a) for a in c) for c in aspherics), tuple(int(m) for m in mirrors),
                   tuple(float(h) for h in holes))

    def moved(self, offsets: Sequence[Tuple[float, float]]) -> "LensSection":
        """The same section with its groups moved by ``offsets`` (one per group; all zero: on the axis)."""
        return replace(self, offsets=tuple((float(d), float(t)) for d, t in offsets))

    # --- the faces -----------------------------------------------------------------------------------------

    def conic(self, k: int) -> float:
        """Surface ``k``'s (from 0) conic constant."""
        return self.conics[k] if self.conics else 0.0

    def aspheric(self, k: int) -> Tuple[float, ...]:
        """Surface ``k``'s (from 0) even-asphere coefficients, from r² (empty: none)."""
        return tuple(self.aspherics[k]) if self.aspherics else ()

    def is_mirror(self, k: int) -> bool:
        return k + 1 in self.mirrors

    def hole(self, k: int) -> float:
        """The radius of the hole in mirror surface ``k`` (from 0); 0 for none."""
        return self.holes[self.mirrors.index(k + 1)] if self.holes and self.is_mirror(k) else 0.0

    def direction(self, k: int) -> int:
        """+1 where the light leaves surface ``k`` (from 0) along +x, -1 where it runs back."""
        return -1 if sum(1 for m in self.mirrors if m <= k + 1) % 2 else 1

    def _sag(self, k: int, h: float) -> float:
        return face_sag(h, self._radius(k), self.conic(k), self.aspheric(k))

    def faces(self) -> List[int]:
        """The surfaces (from 0) a ray meets in turn: every mirror, and every face where the index changes (a
        surface in air between air is no face)."""
        out = []
        for k, nk in enumerate(self.indices):
            before = self.indices[k - 1] if k > 0 else 1.0
            if self.is_mirror(k) or nk != before:
                out.append(k)
        return out

    def surface_names(self) -> List[List[str]]:
        """For each surface (from 0), the names `build` gives the objects a ray meets there: a glass face its
        element (a cemented face both), a mirror its one or two halves, any other surface none."""
        names: List[List[str]] = [[] for _ in self.radii]
        e = 0
        for group in self.groups():
            for k in group[:-1]:
                e += 1
                names[k].append(f"E{e}")
                names[k + 1].append(f"E{e}")
        for i, m in enumerate(self.mirrors, start=1):
            k = m - 1
            names[k] = [f"M{i}_upper", f"M{i}_lower"] if self.hole(k) > 0.0 else [f"M{i}"]
        return names

    def face_map(self) -> List[Dict[str, Any]]:
        """Each object `build` and `lit_scene` make, and each of its faces, as the lens's surface it stands for:
        one row per (``object``, ``label``), with ``surface`` (from 1; the image surface is one after the last),
        ``element`` and ``kind``.

        - a glass ``E<e>``: its ``S1`` the front surface, its ``S2`` the back (a cemented surface is two faces,
          ``S2`` of one glass and ``S1`` of the next, both its number), its ``RIM`` the glass's edge (no surface,
          kind ``rim``);
        - a mirror ``M<i>`` (or its two halves): its surface, kind ``mirror``, label none;
        - the stop's blockers ``stop_upper`` and ``stop_lower``: the stop surface, kind ``stop``;
        - the detector ``image``: the image surface, kind ``image``;
        - `add_barrel`'s barrel (no surface, kind ``barrel``) and its mount rings ``mount_<k>_upper`` and
          ``_lower`` (surface k, kind ``mount``).
        """
        out: List[Dict[str, Any]] = []
        e = 0
        for group in self.groups():
            for k in group[:-1]:
                e += 1
                name = f"E{e}"
                out += [{"object": name, "label": "S1", "surface": k + 1, "element": name, "kind": "face"},
                        {"object": name, "label": "S2", "surface": k + 2, "element": name, "kind": "face"},
                        {"object": name, "label": "RIM", "surface": None, "element": name, "kind": "rim"}]
        names = self.surface_names()
        for m in self.mirrors:
            for name in names[m - 1]:
                out.append({"object": name, "label": None, "surface": m, "element": None, "kind": "mirror"})
        if self.stop is not None and not self.is_mirror(self.stop - 1):
            for name in ("stop_upper", "stop_lower"):
                out.append({"object": name, "label": None, "surface": self.stop, "element": None, "kind": "stop"})
        out.append({"object": "image", "label": None, "surface": len(self.radii) + 1, "element": None,
                    "kind": "image"})
        for name in BARREL_NAMES:
            out.append({"object": name, "label": None, "surface": None, "element": None, "kind": "barrel"})
        for name, k, *_ in self._mounts():
            for half in ("_upper", "_lower"):
                out.append({"object": name + half, "label": None, "surface": k, "element": None, "kind": "mount"})
        return out

    def _mounts(self) -> List[Tuple[str, int, float, float, float]]:
        """The barrel's mount rings: (name, surface, x, inner, outer), one per surface but the stop and the
        mirrors, where its face reaches its rim, from the rim out to the barrel (the first out further, as far
        as the stop's blockers reach)."""
        top = max(self.semi_diameters)
        r = BARREL_MARGIN * top
        out = []
        for k in range(len(self.radii)):
            if self.is_mirror(k) or (self.stop is not None and k == self.stop - 1):
                continue
            h = self._rim(k)
            x = self.vertices[k] + self.direction(k) * self._sag(k, h)
            outer = r + STOP_REACH * top if not out else r
            if outer - h > MIN_EDGE_MM:
                out.append((f"mount_{k + 1}", k + 1, x, h, outer))
        return out

    def add_barrel(self, scene: Any, *, axis: AxisArg = None) -> Dict[str, Any]:
        """Add a barrel to ``scene``: two blockers along the lens just outside its largest rim
        (`BARREL_MARGIN`), ``barrel_upper`` and ``barrel_lower``, from where the first face reaches its rim to
        the last surface (the image, which may stand higher than any rim, is outside it); and a mount ring at
        each surface's rim, from the rim out to the barrel, ``mount_<k>_upper`` and ``mount_<k>_lower`` (none at
        the stop, whose blockers are its ring, nor at a mirror), the first reaching as far out as the stop's
        blockers (`STOP_REACH`). A ray outside a surface's clear semi-diameter stops on that surface's ring, and
        light the sequential trace never sees (that passes beside the glasses, or leaves them steeply after a
        reflection) on the barrel, as a lens's mount stops it. For a coaxial lens: a decentred or tilted group
        is not followed. Returns them by name."""
        from ...core.scene_objs.blocker.blocker import Blocker  # noqa: PLC0415
        _, to_scene, _ = self.frame(scene, axis)
        y0 = float(self.position[1])
        xs = self.vertices
        rims = [x + (0.0 if self.is_mirror(k) else self.direction(k) * self._sag(k, self._rim(k)))
                for k, x in enumerate(xs[:len(self.radii)])]
        x_lo, x_hi = rims[0], max(xs[:len(self.radii)] + rims)
        r = BARREL_MARGIN * max(self.semi_diameters)
        parts = [("barrel_upper", (x_lo, r), (x_hi, r)), ("barrel_lower", (x_lo, -r), (x_hi, -r))]
        for name, _k, x, inner, outer in self._mounts():
            parts += [(f"{name}_upper", (x, inner), (x, outer)), (f"{name}_lower", (x, -inner), (x, -outer))]
        out = {}
        for name, (xa, ya), (xb, yb) in parts:
            (x1, y1), (x2, y2) = to_scene(xa, y0 + ya), to_scene(xb, y0 + yb)
            blocker = Blocker(scene, {"p1": {"x": x1, "y": y1}, "p2": {"x": x2, "y": y2}})
            blocker.name = name
            scene.add_object(blocker)
            out[name] = blocker
        return out

    # --- where things are ----------------------------------------------------------------------------------

    @property
    def vertices(self) -> List[float]:
        """Each surface's vertex, along x."""
        out, x = [], float(self.position[0])
        for t in self.thicknesses:
            out.append(x)
            x += t
        return out

    @property
    def image_x(self) -> float:
        return float(self.position[0]) + sum(self.thicknesses)

    def groups(self) -> List[List[int]]:
        """The glasses' surfaces (from 0), one list per group of glasses in a row: a singlet's two surfaces, a
        cemented doublet's three."""
        out: List[List[int]] = []
        for k, nk in enumerate(self.indices):
            if nk == 1.0:
                continue
            if out and out[-1][-1] == k:
                out[-1].append(k + 1)
            else:
                out.append([k, k + 1])
        return out

    def group_of(self, element: int) -> int:
        """The group (from 0) of element ``E<element>`` (numbered from 1, as `build` names them)."""
        e = 0
        for g, group in enumerate(self.groups()):
            e += len(group) - 1
            if element <= e:
                return g
        raise ValueError(f"no element E{element}: the section has {e}")

    def pivot(self, g: int) -> float:
        """Where group ``g`` turns, along x: halfway between its first and last vertices."""
        group, xs = self.groups()[g], self.vertices
        return 0.5 * (xs[group[0]] + xs[group[-1]])

    def _mover(self, k: int) -> Tuple[Callable[[float, float], XY], float]:
        """For surface ``k``'s group: the map moving a point of the section as the group's offsets move it, and the
        turn in degrees (the identity, 0, for a surface in no group or a section without offsets)."""
        group = next((g for g, grp in enumerate(self.groups()) if k in grp), None)
        if not self.offsets or group is None or self.offsets[group] == (0.0, 0.0):
            return (lambda x, y: (x, y)), 0.0
        d, tilt = self.offsets[group]
        xp, y0 = self.pivot(group), float(self.position[1])
        c, s = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))

        def move(x: float, y: float) -> XY:
            return (xp + (x - xp) * c - (y - y0) * s, y0 + (x - xp) * s + (y - y0) * c - d)
        return move, tilt

    def _rim(self, k: int) -> float:
        if self.per_face:
            return self.semi_diameters[k]
        group = next((g for g in self.groups() if k in g), [k])
        return max(self.semi_diameters[j] for j in group)

    def _radius(self, k: int) -> float:
        r = self.radii[k]
        if self.is_mirror(k) or self.conic(k) != 0.0 or self.aspheric(k):
            return r                                       # an exact curve, no arc: nothing to flatten
        return math.inf if abs(face_sag(self._rim(k), r)) < FLAT_SAG_MM else r

    @property
    def flattened(self) -> List[int]:
        """The spheres (surfaces from 1) laid flat, their sag at the rim under `FLAT_SAG_MM`."""
        return [k + 1 for k, r in enumerate(self.radii) if math.isfinite(r) and math.isinf(self._radius(k))]

    def stop_plane(self) -> float:
        """Where the stop's blockers stand, along x: in front of the whole stop surface (its vertex, or its rim
        if the rim is in front of it). On a glass surface, a plane through the rim would stand inside the glass,
        and stop rays that the surface lets in."""
        k = self.stop - 1
        return self.vertices[k] + min(0.0, self._sag(k, self.semi_diameters[k]))

    def _edge(self, k: int, h: float) -> float:
        """The space between surfaces k and k + 1 (an element's glass, or an air space) along the axis direction
        at height h; -inf where a face cannot reach h."""
        if not (reaches(h, self.radii[k], self.conic(k)) and reaches(h, self.radii[k + 1], self.conic(k + 1))):
            return -math.inf
        edge = self.thicknesses[k] + self._sag(k + 1, h) - self._sag(k, h)
        return edge if math.isfinite(edge) else -math.inf

    def fitted(self) -> Tuple["LensSection", List[int]]:
        """The section with glasses' rims lowered, where they must be, to the height their faces allow.

        A sequential trace has no solids: a lens may be traced at heights where an element's two faces have
        already crossed, or where two neighbouring glasses' faces have crossed their air space and the glasses
        overlap. A glass in the 2D scene is a solid with a rim. Each group whose rim is too high gets the highest
        rim at which each of its elements keeps an edge of `MIN_EDGE_MM`, and two groups whose faces cross their
        air space both get the highest rim at which it keeps that much.

        Returns:
            The fitted section, and the elements (numbered from 1, as ``E1``, ``E2``, ... in `build`) whose rim
            was lowered.
        """
        semi, groups = list(self.semi_diameters), self.groups()
        first, e = [], 0                                   # each group's first element number
        for g in groups:
            first.append(e + 1)
            e += len(g) - 1

        def highest(ok: Any, h: float) -> float:
            lo, hi = 0.0, h
            for _ in range(60):
                mid = 0.5 * (lo + hi)
                lo, hi = (mid, hi) if ok(mid) else (lo, mid)
            return lo

        def lower(i: int, h: float) -> None:
            for k in groups[i]:
                semi[k] = min(semi[k], h)

        clipped = set()
        for i, g in enumerate(groups):
            def edges_ok(h: float, g: List[int] = g) -> bool:
                return all(self._edge(k, h) >= MIN_EDGE_MM for k in g[:-1])
            h = max(semi[k] for k in g)
            if not edges_ok(h):
                lower(i, highest(edges_ok, h))
                clipped.update(range(first[i], first[i] + len(g) - 1))
        for i in range(len(groups) - 1):
            k = groups[i][-1]                              # the air space after group i, if group i + 1 follows it
            if groups[i + 1][0] != k + 1:
                continue

            def gap_ok(h: float, k: int = k) -> bool:
                return self._edge(k, h) >= MIN_EDGE_MM
            h = min(max(semi[j] for j in groups[i]), max(semi[j] for j in groups[i + 1]))
            if not gap_ok(h):
                h = highest(gap_ok, h)
                lower(i, h)
                lower(i + 1, h)
                clipped.update(range(first[i], first[i] + len(groups[i]) - 1))
                clipped.update(range(first[i + 1], first[i + 1] + len(groups[i + 1]) - 1))
        return replace(self, semi_diameters=tuple(semi)), sorted(clipped)

    # --- the scene -----------------------------------------------------------------------------------------

    def frame(self, scene: Any, axis: AxisArg = None) -> Tuple[Any, Callable[[float, float], XY], float]:
        """The scene axis the lens is laid along, declared in ``scene`` if it is not there, and the map from the
        section's own coordinates (x along the light, y up) into the scene's, with the axis's angle in degrees.

        ``axis``: None, the lens's own: ``"axis"``, through `position` along +x, the section's coordinates the
        scene's. A name, a scene axis already there; a `SymmetryAxis`, set in the scene (replacing one of its
        name). Along one of these, `position` is read in the axis's frame: the first vertex ``position[0]``
        along it from its point, the whole lens ``position[1]`` off it, to the left of its direction.

        Raises:
            ValueError: No scene axis of that name; or, with ``axis=None``, the scene has an ``"axis"`` the lens
                is not on (name it to build on it).
        """
        from ..symmetry import SymmetryAxis, scene_axes, set_axis  # noqa: PLC0415
        axes = scene_axes(scene)
        if axis is None:
            own = SymmetryAxis(AXIS, (float(self.position[0]), float(self.position[1])), (1.0, 0.0))
            have = axes.get(AXIS)
            if have is None:
                set_axis(scene, own)
            elif not (abs(have.direction[1]) <= 1e-12 and abs(have.point[1] - own.point[1]) <= 1e-9):
                raise ValueError(f"the scene has an axis {AXIS!r} the lens is not on: pass axis={AXIS!r} to "
                                 "lay the lens along it")
            return axes.get(AXIS, own), (lambda x, y: (x, y)), 0.0
        if isinstance(axis, str):
            if axis not in axes:
                raise ValueError(f"no scene axis {axis!r}; axes: {', '.join(axes) or 'none'}")
            ax = axes[axis]
        else:
            ax = set_axis(scene, axis)
        (px, py), (ux, uy) = ax.point, ax.direction

        def to_scene(x: float, y: float) -> XY:
            return (px + x * ux - y * uy, py + x * uy + y * ux)
        return ax, to_scene, math.degrees(math.atan2(uy, ux))

    def build(self, scene: Any, *, stop: bool = True, axis: AxisArg = None) -> Dict[str, Any]:
        """Add the lens to ``scene`` along a scene axis (`frame`): its glasses named ``E1``, ``E2``, ... in
        order, each bound to the axis (`symmetry.bind`: ``coaxial_offsets`` and ``misalignment`` read it), its
        mirrors ``M1``, ``M2``, ... (a holed one as ``M<i>_upper`` and ``M<i>_lower``), and the stop's two
        blockers ``stop_upper`` and ``stop_lower`` (none where the stop is a mirror's rim). Returns them by name.

        Raises:
            ValueError: An element the rows cannot make (`SingletLens`'s reasons, with the surfaces named), or
                an axis `frame` refuses.
        """
        from ...core.scene_objs.blocker.blocker import Blocker  # noqa: PLC0415
        from ..mirrors.conic import ConicMirror  # noqa: PLC0415
        from ..symmetry import bind  # noqa: PLC0415
        ax, to_scene, turn = self.frame(scene, axis)
        y0 = float(self.position[1])
        xs, out, e = self.vertices, {}, 0
        for group in self.groups():
            h = max(self.semi_diameters[k] for k in group)
            move, tilt = self._mover(group[0])
            for k in group[:-1]:
                e += 1
                front, back = ((self.semi_diameters[k], self.semi_diameters[k + 1]) if self.per_face
                               else (h, None))
                try:
                    lens = SingletLens(scene, radius_front=self._radius(k), radius_back=self._radius(k + 1),
                                       thickness=self.thicknesses[k], semi_diameter=front,
                                       semi_diameter_back=back, n=self.indices[k],
                                       position=to_scene(*move(xs[k], y0)), rotation=turn + tilt,
                                       conic_front=self.conic(k), conic_back=self.conic(k + 1),
                                       aspheric_front=self.aspheric(k), aspheric_back=self.aspheric(k + 1))
                except ValueError as exc:
                    raise ValueError(f"element E{e} (surfaces {k + 1} and {k + 2}): {exc}") from None
                lens.name = f"E{e}"
                scene.add_object(lens)
                bind(scene, lens.name, ax.name)
                out[lens.name] = lens
        (ox, oy), (ex, ey) = to_scene(0.0, 0.0), to_scene(1.0, 0.0)
        for i, m in enumerate(self.mirrors, start=1):
            k = m - 1
            h, hole = self.semi_diameters[k], self.hole(k)
            spans = ((f"M{i}_upper", (hole, h)), (f"M{i}_lower", (-h, -hole))) if hole > 0.0 else (
                (f"M{i}", (-h, h)),)
            for name, extent in spans:
                mirror = ConicMirror(scene, to_scene(xs[k], y0), (ex - ox, ey - oy), self.radii[k], self.conic(k),
                                     extent=extent, name=name)
                scene.add_object(mirror)
                out[name] = mirror
        if stop and self.stop is not None and not self.is_mirror(self.stop - 1):
            k = self.stop - 1
            h = self.semi_diameters[k]
            x = self.stop_plane()
            move, _ = self._mover(k)
            top = h + STOP_REACH * max(self.semi_diameters)
            for name, a, b in (("stop_upper", h, top), ("stop_lower", -h, -top)):
                (x1, y1), (x2, y2) = to_scene(*move(x, y0 + a)), to_scene(*move(x, y0 + b))
                blocker = Blocker(scene, {"p1": {"x": x1, "y": y1}, "p2": {"x": x2, "y": y2}})
                blocker.name = name
                scene.add_object(blocker)
                out[name] = blocker
        return out

    def trace(self, point: Tuple[float, float], direction: Tuple[float, float], *, stop: bool = True,
              max_rays: int = 1000) -> SectionRay:
        """One ray from ``point`` along ``direction``, alone in a scene of its own: where it meets the image plane.

        At each split the refracted child is followed, as a sequential trace does (near grazing a reflection can
        be the brighter); with none, the brightest. The ray must meet the faces (`faces`) in their order: one that
        meets something else first (a blocker, a mirror's back on its way in, a rim) is stopped, with a NaN
        height and ``blocked``; so is one stopped between its last face and the image plane. One that misses a
        face, or turns away from the image plane, has a NaN height and is not ``blocked``.
        """
        from ...core.scene import Scene  # noqa: PLC0415
        from ...core.scene_objs.light_source.single_ray import SingleRay  # noqa: PLC0415
        from ...core.simulator import Simulator  # noqa: PLC0415
        scene = Scene()
        objs = self.build(scene, stop=stop)
        uuid_of = {name: o.uuid for name, o in objs.items()}
        by_uuid = {o.uuid: o for o in objs.values()}
        names = self.surface_names()
        expected = [{uuid_of[nm] for nm in names[k]} for k in self.faces()]
        px, py = float(point[0]), float(point[1])
        dx, dy = float(direction[0]), float(direction[1])
        scene.add_object(SingleRay(scene, {"p1": {"x": px, "y": py}, "p2": {"x": px + dx, "y": py + dy}}))
        segments = Simulator(scene, max_rays=max_rays, record_surface_hits=True).run_with_result(name="section").segments
        children: Dict[Any, List[Any]] = defaultdict(list)
        for sg in segments:
            children[sg.parent_uuid].append(sg)

        def follow(sg: Any) -> Optional[Any]:
            kids = children.get(sg.uuid)
            if not kids:
                return None
            refracted = [c for c in kids if getattr(c, "interaction_type", None) == "refract"]
            return max(refracted or kids, key=lambda c: c.total_brightness)

        sg = children[None][0]
        for met, want in enumerate(expected):
            hit = getattr(sg, "met_uuid", None)
            if hit is None:                                # it left the lens before this face
                return SectionRay(math.nan, met, False)
            if hit not in want:                            # something else stopped or turned it first
                return SectionRay(math.nan, met + 1, True)
            glass = by_uuid.get(hit)
            if hasattr(glass, "edge_label") and glass.edge_label(getattr(sg, "hit_edge_index", None)) == "RIM":
                return SectionRay(math.nan, met + 1, True)  # the glass's rim, outside the face's clear aperture
            nxt = follow(sg)
            if nxt is None:                                # absorbed at the face
                return SectionRay(math.nan, met + 1, True)
            sg = nxt
        met = len(expected)
        x1, y1, x2, y2 = sg.p1["x"], sg.p1["y"], sg.p2["x"], sg.p2["y"]
        if x2 == x1:
            return SectionRay(math.nan, met, False)
        s_image = (self.image_x - x1) / (x2 - x1)
        if s_image < 0.0:                                  # running away from the image plane
            return SectionRay(math.nan, met, False)
        if getattr(sg, "met_uuid", None) is not None:      # it ended on something: before the image plane?
            kids = children.get(sg.uuid)
            end = (kids[0].p1 if kids else getattr(sg, "hit_point", None))
            if end is not None:
                s_end = ((end["x"] - x1) * (x2 - x1) + (end["y"] - y1) * (y2 - y1)) / ((x2 - x1) ** 2 + (y2 - y1) ** 2)
                if s_end < s_image:
                    return SectionRay(math.nan, met + 1, True)
        return SectionRay(y1 + s_image * (y2 - y1), met, False)

    def lit_scene(self, field_angles_deg: Sequence[float], pupil_diameter: float, *, ahead: Optional[float] = None,
                  ray_density: float = 0.5, axis: AxisArg = None,
                  pupils: Optional[Sequence[Tuple[float, float]]] = None,
                  depths: Optional[Sequence[float]] = None) -> Any:
        """A new scene: the lens, a parallel beam for each field angle, and a detector ``image`` on the image
        plane, reaching twice the largest semi-diameter beyond the largest field's straight-line height; all along
        the lens's axis (`frame`: its own, or a `SymmetryAxis` given). The detector faces the light that reaches
        the image (back along the axis after an odd number of mirrors). An image plane inside the lens's length,
        which the incoming light crosses (a Schmidt camera's), gets a detector only as wide as the image: the
        light that crosses its back on the way in is its obscuration (a 3D spot counts it apart).

        Each beam is ``pupil_diameter`` wide, centred on the line through the stop's centre at its angle; or, with
        ``pupils``, one ``(low, high)`` per field, the beam between the two lines at its angle that cross the first
        vertex's plane at those heights from the lens's axis (the lens's own pupil, as a sequential trace finds it from its real rays:
        where the stop is behind glass, the line through its centre is not the chief ray).

        ``depths``: one per field, the beam's width out of the scene's plane (its ``depth_3d``, which a 3D trace
        reads: revolved, the beam is an ellipse of its width by its depth); by default none, a round beam in 3D.

        ``ahead``: how far in front of the lens the beams start (its first surface, or its leftmost, for a
        mirror system); by default a fifth of its length.
        A positive field angle is a beam rising as it travels (+y). ``ray_density``: the scene's, as
        ``assemble`` takes it (rays per mm of a beam, about).

        Raises:
            ValueError: ``pupils`` or ``depths`` not one per field, a pupil with no width, or a depth not positive.
        """
        from ...core.scene import Scene  # noqa: PLC0415
        from ...core.scene_objs.light_source.beam import Beam  # noqa: PLC0415
        from ...core.scene_objs.other.detector import Detector  # noqa: PLC0415
        scene = Scene()
        scene.ray_mode_density = float(ray_density)
        self.build(scene, axis=axis)
        _, to_scene, _ = self.frame(scene, axis)
        y0 = float(self.position[1])
        xs = self.vertices
        x0 = min(xs + [self.image_x])                      # the beams start ahead of everything
        lead = 0.2 * (max(xs + [self.image_x]) - x0) if ahead is None else float(ahead)
        k = 0 if self.stop is None else self.stop - 1
        if pupils is not None and len(pupils) != len(field_angles_deg):
            raise ValueError(f"one pupil (low, high) per field: {len(field_angles_deg)} fields, {len(pupils)} pupils")
        if depths is not None and len(depths) != len(field_angles_deg):
            raise ValueError(f"one depth per field: {len(field_angles_deg)} fields, {len(depths)} depths")
        if depths is not None and not all(math.isfinite(float(d)) and float(d) > 0.0 for d in depths):
            raise ValueError(f"a beam's depth is a positive number of mm, got {list(depths)}")
        for i, a in enumerate(field_angles_deg):
            t = math.radians(float(a))
            ux, uy = math.cos(t), math.sin(t)
            if pupils is None:
                # the chief ray crosses the stop's centre: back from there to the start line
                r, x_at, y_at = 0.5 * float(pupil_diameter), xs[k], y0
            else:
                low, high = (float(v) for v in pupils[i])
                if not high > low:
                    raise ValueError(f"field {i + 1}: a pupil from {low:g} to {high:g} has no width")
                # the beam's centre line crosses the first vertex's plane halfway; its width across the direction
                r, x_at, y_at = 0.5 * (high - low) * ux, xs[0], y0 + 0.5 * (low + high)
            s = (x_at - (x0 - lead)) / ux
            cx, cy = x_at - s * ux, y_at - s * uy
            # the beam's line is across the direction; its light goes to the left of p1 -> p2
            (x1, y1), (x2, y2) = to_scene(cx + r * uy, cy - r * ux), to_scene(cx - r * uy, cy + r * ux)
            beam = Beam(scene, {"p1": {"x": x1, "y": y1}, "p2": {"x": x2, "y": y2}})
            beam.name = f"field_{i + 1}"
            if depths is not None:
                beam.depth_3d = float(depths[i])
            scene.add_object(beam)
        tan_max = max((abs(math.tan(math.radians(float(a)))) for a in field_angles_deg), default=0.0)
        if min(xs) < self.image_x < max(xs):
            # inside the lens's length (a Schmidt camera's focus): the light passes it on its way in, so it is as
            # small as the image, from the last surface, and what crosses its back is its obscuration
            w = 1.2 * abs(self.image_x - xs[-1]) * tan_max + 0.05 * max(self.semi_diameters)
        else:
            # wide enough for the largest field's image, and twice the largest rim
            w = 2.0 * max(self.semi_diameters) + abs(self.image_x - float(self.position[0])) * tan_max
        # the light reaching the image (along +x, or -x after an odd number of mirrors) crosses it from its front,
        # and it reads positive
        sign = self.direction(len(self.radii) - 1)
        (x1, y1), (x2, y2) = to_scene(self.image_x, y0 - sign * w), to_scene(self.image_x, y0 + sign * w)
        det = Detector(scene, {"p1": {"x": x1, "y": y1}, "p2": {"x": x2, "y": y2}})
        det.name = "image"
        scene.add_object(det)
        return scene


__all__ = ["AXIS", "BARREL_MARGIN", "BARREL_NAMES", "FLAT_SAG_MM", "LensSection", "MIN_EDGE_MM", "STOP_REACH", "SectionRay"]
