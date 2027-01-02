"""
Python-specific module: plane light -- the light crossing a plane between two optics, described in étendue and in lens words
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
PLANE LIGHT -- what a nonimaging optic hands to a lens (`C-LIGHT-01` to `C-LIGHT-04`)
===============================================================================
A nonimaging optic (a cup, an integrator) collects a source's light; a lens
then delivers it. Where one hands over to the other is a plane, and at each
point of it the light has a cone of directions. That set of places and
directions is all the lens needs to know (Chaves, Introduction to Nonimaging
Optics, ch. 4: étendue and phase space).

`PlaneLight` holds the rays crossing a plane: their place (x, y) in it, their
direction cosines (L, M, N) about its normal (the optical axis), and their
power. It is made from 3D rays carried to the plane (`from_rays`), from a
rayfile (`from_rayfile`), or as an ideal gate (`ideal_gate`: a disc evenly
lit, every point's cone the same, tilted in proportion to height).

`describe()` reads it by **power quantile**, never by its outermost ray (a
single faint reflection would set a box):

- the radius holding a share of the power, and the offset of its centre from
  the axis;
- the **tilt** of the cones with height, and so the pupil: the least-squares
  slope of the radial direction cosine against height over the rays between
  0.2 and 1 of the radius, refitted twice on the rays nearest the fitted
  centres (the share asked for). A mean slope over every ray is carried by its
  widest stray rays and can change sign when the plane moves a few
  millimetres; this estimator is stated with the plane it was read at, since a
  beam with a spread of directions builds a correlation between height and
  slope as it travels;
- the cone: the half-angle holding that share, measured from each ray's cone
  centre (tilt × height), not from the axis;
- **the even gate**: a disc lit evenly within a cone holds a share q of its
  power within √q of its radius and of its sin θ, so the gate's edge is the
  quantile over √q (`to_gate`): an ideal gate is returned as it was made;
- the **étendue** in two ways, both stated: the formula (π n R sin θ)² from
  the even gate's radius and cone, and a measurement: the plane cut into ``rings`` of
  equal area, each ring's directions turned into its radial and tangential
  frame (the light is taken as symmetric about the axis), the area they cover
  found by `phase_space.covered`, summed as ring area × covered area. Finer
  rings read lower (a coarse ring mixes cones that tilt differently); the
  number used is part of the result;
- the mean radiance against the source's, when the source's power and
  étendue are given: losses lower radiance; dilution spreads the light over
  more étendue.

Light made from rays in one plane through the axis (a 2D section) is said so
(``from_section``): its cone is the section's, narrower than the whole
source's, whose skew rays it lacks.

`to_gate()` gives the `Gate`, the same description in the words a lens
designer uses: F-number 1 / (2 sin θ), image height R, focal length R / tan β
for a beam of half-angle β (the lens held backwards: the target at infinity
is its object, the plane its image), and the pupil distance −1 / tilt.

Units: mm, degrees, the power's own unit; étendue in mm²·sr (n = 1 unless
given).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

#: The share of the power the radius, the cone and the gate are read at.
QUANTILE = 0.9
#: Rings of equal area for the measured étendue.
RINGS = 16
#: The cones' centres: rays from this fraction of the radius outwards.
INNER = 0.2
#: Telecentric: the cones' centre moves less than this share of the cone's n sin θ across the gate's radius.
TELECENTRIC = 0.05


class PlaneLightError(ValueError):
    """Light that cannot be described: no rays forward, sizes that disagree, values not finite."""


def enclosing(values: Any, power: Any, share: float) -> float:
    """The value below which ``share`` of the power lies (power-weighted quantile)."""
    v, w = np.asarray(values, float), np.asarray(power, float)
    if not 0.0 < share <= 1.0:
        raise PlaneLightError(f"share must be in (0, 1], got {share!r}")
    if len(v) == 0 or w.sum() <= 0.0:
        raise PlaneLightError("no light to read")
    o = np.argsort(v)
    return float(np.interp(share, np.cumsum(w[o]) / w.sum(), v[o]))


def _frame(axis: Sequence[float]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    a = np.asarray(axis, float)
    if a.shape != (3,) or not np.all(np.isfinite(a)) or np.linalg.norm(a) == 0.0:
        raise PlaneLightError(f"axis must be a finite non-zero 3-vector, got {axis!r}")
    a = a / np.linalg.norm(a)
    e = np.eye(3)[int(np.argmin(np.abs(a)))]
    u = e - (e @ a) * a
    u /= np.linalg.norm(u)
    return u, np.cross(a, u), a


@dataclass(frozen=True)
class Gate:
    """The light at a plane in lens words: a disc of ``radius_mm``, a cone of ``sin_cone`` (n sin θ), its centre
    tilted by ``tilt_per_mm`` (radial direction cosine per mm of height; 0 telecentric, negative converging)."""

    radius_mm: float
    sin_cone: float
    tilt_per_mm: float = 0.0
    n: float = 1.0

    def __post_init__(self) -> None:
        if not (math.isfinite(self.radius_mm) and self.radius_mm > 0.0):
            raise PlaneLightError(f"radius_mm must be positive, got {self.radius_mm!r}")
        if not (0.0 < self.sin_cone <= self.n):
            raise PlaneLightError(f"sin_cone must be in (0, n], got {self.sin_cone!r}")
        if not math.isfinite(self.tilt_per_mm):
            raise PlaneLightError(f"tilt_per_mm must be finite, got {self.tilt_per_mm!r}")

    @property
    def cone_deg(self) -> float:
        return math.degrees(math.asin(self.sin_cone / self.n))

    @property
    def f_number(self) -> float:
        """1 / (2 n sin θ): the working F-number a lens behind the gate must have, image side."""
        return 1.0 / (2.0 * self.sin_cone)

    @property
    def telecentric(self) -> bool:
        """The cones' centre moves less than `TELECENTRIC` of the cone across the radius."""
        return abs(self.tilt_per_mm) * self.radius_mm < TELECENTRIC * self.sin_cone

    @property
    def pupil_mm(self) -> float:
        """Where the cones' centres meet, from the plane along the axis (inf when telecentric; negative before it)."""
        return math.inf if self.telecentric else -1.0 / self.tilt_per_mm

    @property
    def etendue(self) -> float:
        """(π n R sin θ)², mm²·sr: a disc lit evenly within the cone at every point."""
        return (math.pi * self.radius_mm * self.sin_cone) ** 2

    def focal_length(self, beam_half_angle_deg: float) -> float:
        """The focal length that sends the gate's edge to ``beam_half_angle_deg``: R / tan β."""
        if not 0.0 < beam_half_angle_deg < 90.0:
            raise PlaneLightError(f"beam_half_angle_deg must be in (0, 90), got {beam_half_angle_deg!r}")
        return self.radius_mm / math.tan(math.radians(beam_half_angle_deg))

    def smallest_aperture_mm(self, beam_half_angle_deg: float) -> float:
        """The least diameter of a last optic that can send all of the gate's étendue within ±β (n = 1 after)."""
        s = math.sin(math.radians(beam_half_angle_deg))
        return 2.0 * math.sqrt(self.etendue) / (math.pi * s)

    def lens_words(self, beam_half_angle_deg: float) -> Dict[str, Any]:
        return {"f_number": self.f_number, "image_height_mm": self.radius_mm,
                "focal_length_mm": self.focal_length(beam_half_angle_deg), "half_field_deg": beam_half_angle_deg,
                "pupil_mm": self.pupil_mm, "telecentric": self.telecentric,
                "smallest_aperture_mm": self.smallest_aperture_mm(beam_half_angle_deg)}


@dataclass(frozen=True)
class Description:
    """What `PlaneLight.describe` reads (the module docstring)."""

    power: float
    rays: int
    quantile: float
    radius_mm: float
    offset_mm: Tuple[float, float]
    cone_deg: float
    tilt_per_mm: float
    pupil_mm: float
    pupil_estimator: str
    etendue_formula: float
    etendue_measured: float
    rings: int
    n: float
    from_section: bool
    radiance_ratio: Optional[float] = None
    notes: Tuple[str, ...] = field(default_factory=tuple)
    unit: Optional[str] = None

    @property
    def f_number(self) -> float:
        return 1.0 / (2.0 * self.n * math.sin(math.radians(self.cone_deg)))


@dataclass(frozen=True)
class PlaneLight:
    """Rays crossing a plane (the module docstring).

    Attributes:
        points: (k, 2) where each ray crosses the plane, mm, in the plane's own frame.
        directions: (k, 3) unit directions (L, M, N), N along the plane's normal (> 0).
        power: (k,) each ray's power.
        n: The index of the medium at the plane.
        from_section: The rays lie in one plane through the axis (a 2D section).
        frame: (u, v, axis, origin) of the plane in the frame the rays came from.
        unit: The power's unit ("W", "lm"), when the rays came with one (a rayfile's), else None.
    """

    points: np.ndarray
    directions: np.ndarray
    power: np.ndarray
    n: float = 1.0
    from_section: bool = False
    frame: Optional[Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = None
    unit: Optional[str] = None

    def __post_init__(self) -> None:
        p, d, w = (np.asarray(a, float) for a in (self.points, self.directions, self.power))
        if p.ndim != 2 or p.shape[1] != 2 or d.shape != (len(p), 3) or w.shape != (len(p),):
            raise PlaneLightError("points (k, 2), directions (k, 3) and power (k,) must agree")
        if len(p) == 0:
            raise PlaneLightError("no rays cross the plane forward")
        if not (np.all(np.isfinite(p)) and np.all(np.isfinite(d)) and np.all(np.isfinite(w))):
            raise PlaneLightError("points, directions and power must be finite")
        if np.any(d[:, 2] <= 0.0):
            raise PlaneLightError("every ray must cross the plane forward (N > 0)")
        object.__setattr__(self, "points", p)
        object.__setattr__(self, "directions", d / np.linalg.norm(d, axis=1)[:, None])
        object.__setattr__(self, "power", w)

    # --- making it -------------------------------------------------------------------------------------------

    @classmethod
    def from_rays(cls, positions: Any, directions: Any, power: Any, *, axis: Sequence[float] = (0.0, 0.0, 1.0),
                  origin: Sequence[float] = (0.0, 0.0, 0.0), at: float = 0.0, radius: Optional[float] = None,
                  n: float = 1.0, unit: Optional[str] = None) -> "PlaneLight":
        """3D rays (any frame) carried in a straight line to the plane normal to ``axis`` at ``at`` along it from
        ``origin``. Rays going backwards, or (with ``radius``) crossing outside it, are left out. A ray is carried
        forwards or backwards to the plane: a plane inside an optic is then a virtual plane, which keeps the
        directions and not the places the rays really had there."""
        pos, d, w = np.asarray(positions, float), np.asarray(directions, float), np.asarray(power, float)
        if pos.ndim != 2 or pos.shape[1] != 3 or d.shape != pos.shape or w.shape != (len(pos),):
            raise PlaneLightError("positions and directions (k, 3) and power (k,) must agree")
        u, v, a = _frame(axis)
        o = np.asarray(origin, float) + at * a
        along = d @ a
        fwd = along > 1e-9
        t = ((o - pos[fwd]) @ a) / along[fwd]
        hit = pos[fwd] + t[:, None] * d[fwd]
        rel = hit - o
        pts = np.c_[rel @ u, rel @ v]
        dl = np.c_[d[fwd] @ u, d[fwd] @ v, along[fwd]]
        keep = np.ones(len(pts), bool) if radius is None else np.hypot(*pts.T) <= radius
        section = bool(np.all(np.abs(pts[keep, 1]) < 1e-9) and np.all(np.abs(dl[keep, 1]) < 1e-9)) or bool(
            np.all(np.abs(pts[keep, 0]) < 1e-9) and np.all(np.abs(dl[keep, 0]) < 1e-9))
        return cls(pts[keep], dl[keep], w[fwd][keep], n=n, from_section=section, frame=(u, v, a, o), unit=unit)

    @classmethod
    def from_rayfile(cls, rayfile: Any, *, axis: Sequence[float] = (0.0, 0.0, 1.0), at: float = 0.0,
                     radius: Optional[float] = None) -> "PlaneLight":
        """A rayfile's rays (its own frame, z usually along the LED's axis) at the plane ``at`` along ``axis``, in
        the file's unit."""
        return cls.from_rays(rayfile.positions, rayfile.directions, rayfile.flux, axis=axis, at=at, radius=radius,
                             unit=getattr(rayfile, "flux_unit", None))

    @classmethod
    def ideal_gate(cls, radius_mm: float, half_angle_deg: float, *, tilt_per_mm: float = 0.0, rays: int = 40_000,
                   seed: int = 1, n: float = 1.0) -> "PlaneLight":
        """A disc evenly lit, every point's cone of ``half_angle_deg`` filled evenly in projected solid angle
        (Lambertian within it), centred on a radial direction cosine of ``tilt_per_mm`` × height."""
        Gate(radius_mm, n * math.sin(math.radians(half_angle_deg)), tilt_per_mm, n)   # checks the values
        g = np.random.default_rng(seed)
        r, phi = radius_mm * np.sqrt(g.random(rays)), 2 * np.pi * g.random(rays)
        pts = np.c_[r * np.cos(phi), r * np.sin(phi)]
        s, psi = math.sin(math.radians(half_angle_deg)) * np.sqrt(g.random(rays)), 2 * np.pi * g.random(rays)
        lm = np.c_[s * np.cos(psi), s * np.sin(psi)] + tilt_per_mm / n * pts
        if np.any((lm ** 2).sum(1) >= 1.0):
            raise PlaneLightError("the tilted cone leaves the hemisphere at the gate's edge")
        d = np.c_[lm, np.sqrt(1.0 - (lm ** 2).sum(1))]
        return cls(pts, d, np.full(rays, 1.0 / rays), n=n)

    # --- using it --------------------------------------------------------------------------------------------

    @property
    def total_power(self) -> float:
        return float(self.power.sum())

    @property
    def slopes(self) -> np.ndarray:
        """(k, 2) tan of the angle to the axis in x and y: L / N, M / N."""
        return self.directions[:, :2] / self.directions[:, 2:]

    @property
    def angles_deg(self) -> np.ndarray:
        return np.degrees(np.arccos(np.clip(self.directions[:, 2], -1.0, 1.0)))

    def carried(self, distance_mm: float) -> "PlaneLight":
        """The same rays at a plane ``distance_mm`` further along the axis (free space)."""
        return PlaneLight(self.points + distance_mm * self.slopes, self.directions, self.power, n=self.n,
                          from_section=self.from_section, unit=self.unit)

    def within(self, radius_mm: float) -> "PlaneLight":
        """The rays crossing within ``radius_mm`` of the axis."""
        keep = np.hypot(*self.points.T) <= radius_mm
        return PlaneLight(self.points[keep], self.directions[keep], self.power[keep], n=self.n,
                          from_section=self.from_section, unit=self.unit)

    def tilt(self, quantile: float = QUANTILE, *, centres: bool = True) -> float:
        """Radial direction cosine per mm of height (the module docstring): from the cones' centres, or with
        ``centres=False`` from every ray (the mean slope, carried by the widest rays)."""
        r = np.hypot(*self.points.T)
        radial = (self.points * self.directions[:, :2]).sum(1) / np.maximum(r, 1e-12) * self.n
        w = self.power

        def fit(keep: np.ndarray) -> float:
            if keep.sum() < 3 or (w[keep] * r[keep] ** 2).sum() == 0.0:
                return 0.0
            return float((w[keep] * r[keep] * radial[keep]).sum() / (w[keep] * r[keep] ** 2).sum())

        if not centres:
            return fit(np.ones(len(r), bool))
        rq = enclosing(r, w, quantile)
        band = (r >= INNER * rq) & (r <= rq)
        if band.sum() < 3:
            return fit(np.ones(len(r), bool))
        t = fit(band)
        for _ in range(2):
            off = self._off_centre(t)
            t = fit(band & (off <= enclosing(off[band], w[band], quantile)))
        return t

    def _off_centre(self, tilt: float) -> np.ndarray:
        """Each ray's n sin of its angle from its cone's centre (tilt × height, radial)."""
        return np.hypot(*(self.n * self.directions[:, :2] - tilt * self.points).T)

    def cone_deg(self, quantile: float = QUANTILE, tilt: Optional[float] = None) -> float:
        """The half-angle about each ray's cone centre holding ``quantile`` of the power."""
        t = self.tilt(quantile) if tilt is None else tilt
        s = enclosing(self._off_centre(t), self.power, quantile) / self.n
        return math.degrees(math.asin(min(1.0, s)))

    def etendue(self, rings: int = RINGS, radius: Optional[float] = None) -> float:
        """The étendue the rays cover, mm²·sr: ring area × the area their (radial, tangential) directions cover,
        summed over ``rings`` rings of equal area out to ``radius`` (default: the outermost ray)."""
        from .phase_space import covered  # noqa: PLC0415

        if not (isinstance(rings, int) and rings >= 1):
            raise PlaneLightError(f"rings must be a whole number of at least 1, got {rings!r}")
        r = np.hypot(*self.points.T)
        R = float(r.max()) if radius is None else float(radius)
        c, s = self.points[:, 0] / np.maximum(r, 1e-12), self.points[:, 1] / np.maximum(r, 1e-12)
        L, M = self.n * self.directions[:, 0], self.n * self.directions[:, 1]
        radial, tangential = L * c + M * s, -L * s + M * c
        edges = R * np.sqrt(np.linspace(0.0, 1.0, rings + 1))
        total = 0.0
        for a, b in zip(edges[:-1], edges[1:]):
            m = (r >= a) & (r < b) if b < R else (r >= a) & (r <= b)
            if m.sum() >= 3:
                total += math.pi * (b * b - a * a) * covered(np.c_[radial[m], tangential[m]]).area
        return total

    def describe(self, quantile: float = QUANTILE, *, rings: int = RINGS, source_power: Optional[float] = None,
                 source_etendue: Optional[float] = None, source_unit: Optional[str] = None) -> Description:
        """The light read by power quantile (the module docstring). ``source_unit``, the source's power's unit,
        must be the light's when both are known."""
        w = self.power
        centre = (float((w * self.points[:, 0]).sum() / w.sum()), float((w * self.points[:, 1]).sum() / w.sum()))
        R = enclosing(np.hypot(*self.points.T), w, quantile)
        t = self.tilt(quantile)
        cone = self.cone_deg(quantile, t)
        pupil = self.to_gate(quantile).pupil_mm
        u_formula = self.to_gate(quantile).etendue
        u_measured = self.etendue(rings)
        notes = []
        if self.from_section:
            notes.append("rays of one section through the axis: the cone is the section's, without the skew rays "
                         "of the whole source, so narrower than a solid's")
        if math.hypot(*centre) > 0.1 * R:
            notes.append(f"the light's centre is {math.hypot(*centre):.3g} mm off the axis")
        ratio = None
        if source_unit is not None and self.unit is not None and source_unit != self.unit:
            raise PlaneLightError(f"the source's power is in {source_unit} and the light's in {self.unit}: "
                                  "convert one first")
        if source_power is not None and source_etendue is not None:
            ratio = (self.total_power / source_power) / (u_measured / source_etendue)
        return Description(power=self.total_power, rays=len(w), quantile=quantile, radius_mm=R, offset_mm=centre,
                           cone_deg=cone, tilt_per_mm=t, pupil_mm=pupil,
                           pupil_estimator=f"cones' centres: least squares over {INNER:g}-1 of the {quantile:.0%} "
                                           f"radius, refitted on the {quantile:.0%} nearest their centres, at this "
                                           "plane",
                           etendue_formula=u_formula, etendue_measured=u_measured, rings=rings, n=self.n,
                           from_section=self.from_section, radiance_ratio=ratio, notes=tuple(notes), unit=self.unit)

    def to_gate(self, quantile: float = QUANTILE) -> Gate:
        """The light as the even `Gate` holding it: the radius and the cone's n sin θ holding ``quantile`` of the
        power, each over √quantile (the module docstring), and the cones' tilt."""
        R = enclosing(np.hypot(*self.points.T), self.power, quantile)
        t = self.tilt(quantile)
        s = self.n * math.sin(math.radians(self.cone_deg(quantile, t)))
        q = math.sqrt(quantile)
        return Gate(R / q, min(self.n, s / q), t, self.n)

    def to_rays(self) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(positions (k, 3) on the plane z = 0, directions (k, 3), power): the light as a source for the next
        optic, in the plane's own frame (axis +z)."""
        return np.c_[self.points, np.zeros(len(self.points))], self.directions.copy(), self.power.copy()


__all__ = ["Description", "Gate", "INNER", "PlaneLight", "PlaneLightError", "QUANTILE", "RINGS", "TELECENTRIC",
           "enclosing"]
