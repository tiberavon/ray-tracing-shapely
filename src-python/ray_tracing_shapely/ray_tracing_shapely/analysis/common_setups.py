"""
Python-specific module: common_setups -- one receiver, one source, one illumination task, one envelope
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
The common setups (`C-ECON-01`)
===============================================================================
Chaves's worked examples are each stated in their own units. To compare them, and to cost them, each is
re-sized to the same task. Three setups and one envelope, stated here once, in millimetres:

- **Concentrator** (`ConcentratorSetup`): light from infinity within an acceptance angle, onto a 3 × 3 mm
  receiver; 1000 W/m² arriving within the acceptance; the sun's disc 0.265° in radius.
- **Concentrator with a finite source** (`FiniteSourceSetup`): a Lambertian source 250 mm across that
  subtends ±5° at the receiver, so 125 / tan 5° = 1428.8 mm away; its radiance set so that it gives the
  receiver's place the same 1000 W/m².
- **Illuminator** (`IlluminatorSetup`): a 3 × 3 mm Lambertian emitter of 1 W, a 250 mm target 1000 mm
  away.
- **Envelope** (`Envelope`): the optic within Ø 60 mm and 60 mm long, where needed and possible.

Each setup gives the étendue of its task, the ideal size of an optic for it, and the rays that light a
design in 2D and in 3D (`RaySet`, in the scene frame (a, b, c): (a, b) the 2D plane, c out of it). Every ray
carries its share of the setup's power in watts, so the power a traced design delivers
(`delivered`, with its Monte Carlo noise) is in watts too, and divides a part's cost (`design_economics`).
`spot_profile` reads the same crossing as a profile: the power in rings of equal area out to a spot's radius,
the share inside any radius, and the unevenness `LightMerit` scores, by the merit's own functions.

A notebook that changes a common number does it through the setup's own fields (``dataclasses.replace``),
and the setup's ``as_dict`` goes into its result, so the change is recorded (`C-ECON-01`).

Shapes. In 3D the receiver and the emitter are squares, as given; an optic revolved about its axis meets
them as discs: ``"disc"`` is the disc inscribed in the square (Ø 3 mm), ``"circumscribed"`` the disc around
it (Ø 4.24 mm), ``"square"`` the square itself. In 2D every shape is a segment 3 mm long. An extruded optic
(a trough) has a rectangular aperture: its rays take ``length_mm``, the aperture's length along c.

A tubular receiver (Chaves's CMEC and CMPC: a Ø 3 mm tube) takes light on all its surface: its étendue is
`tube_etendue`, and a 2D trace is measured on it by `tube_arrivals_2d` (the 3D bridge's `tube_crossings_3d`).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

#: The sun's angular radius, degrees (the value the solar notebooks use).
SUN_HALF_ANGLE_DEG = 0.265
#: The receiver's and the emitter's side, mm.
RECEIVER_MM = 3.0
SHAPES = ("disc", "circumscribed", "square")


class SetupError(ValueError):
    """A setup or a measure asked for something it cannot give."""


def _dim(dim: int) -> int:
    if dim not in (2, 3):
        raise SetupError(f"dim is 2 or 3, got {dim!r}")
    return dim


def _shape(shape: str) -> str:
    if shape not in SHAPES:
        raise SetupError(f"shape is one of {SHAPES}, got {shape!r}")
    return shape


def shape_area_mm2(side_mm: float, shape: str) -> float:
    """The area of a ``shape`` made from a square of side ``side_mm`` (see the module's Shapes)."""
    _shape(shape)
    if shape == "square":
        return side_mm ** 2
    d = side_mm if shape == "disc" else side_mm * math.sqrt(2.0)
    return math.pi * d * d / 4.0


def shape_width_mm(side_mm: float, shape: str) -> float:
    """A ``shape``'s width across: the side, or the disc's diameter."""
    _shape(shape)
    return side_mm * math.sqrt(2.0) if shape == "circumscribed" else side_mm


def _disc_diameter(area_mm2: float) -> float:
    return math.sqrt(4.0 * area_mm2 / math.pi)


# --- the envelope ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class EnvelopeCheck:
    """Whether a size fits the envelope, and by how much."""

    fits: bool
    width_mm: float
    length_mm: Optional[float]
    notes: Tuple[str, ...]

    def as_dict(self) -> Dict[str, Any]:
        return {"fits": self.fits, "width_mm": self.width_mm, "length_mm": self.length_mm, "notes": list(self.notes)}


@dataclass(frozen=True)
class Envelope:
    """The space an optic must fit in: a diameter (or width) and a length, mm."""

    diameter_mm: float = 60.0
    length_mm: float = 60.0

    def check(self, width_mm: float, length_mm: Optional[float] = None) -> EnvelopeCheck:
        notes = []
        if width_mm > self.diameter_mm * (1 + 1e-9):
            notes.append(f"{width_mm:.4g} mm wide: over the {self.diameter_mm:g} mm by {width_mm - self.diameter_mm:.3g} mm")
        if length_mm is not None and length_mm > self.length_mm * (1 + 1e-9):
            notes.append(f"{length_mm:.4g} mm long: over the {self.length_mm:g} mm by "
                         f"{length_mm - self.length_mm:.3g} mm")
        return EnvelopeCheck(not notes, float(width_mm), None if length_mm is None else float(length_mm),
                             tuple(notes))

    def min_acceptance_deg(self, receiver_mm: float = RECEIVER_MM, *, n: float = 1.0) -> float:
        """The narrowest acceptance an ideal concentrator onto ``receiver_mm`` can have within the diameter:
        asin(n · receiver / diameter), in 2D and for a disc in 3D alike."""
        s = n * receiver_mm / self.diameter_mm
        if s >= 1.0:
            raise SetupError(f"a {receiver_mm:g} mm receiver at n = {n:g} fills Ø {self.diameter_mm:g} mm at any angle")
        return math.degrees(math.asin(s))

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


# --- the rays ---------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class RaySet:
    """Rays in the scene frame (a, b, c), each with its power in watts.

    Attributes:
        positions: (k, 3) start points, mm.
        directions: (k, 3) unit directions.
        flux: (k,) watts per ray; their sum is the power the set stands for.
        dim: 2 if every ray lies in the plane c = 0 (its flux then per mm out of the plane), else 3.
        what: What the rays are.
        power_w: The power they stand for (W, or W/mm in 2D).
    """

    positions: np.ndarray
    directions: np.ndarray
    flux: np.ndarray
    dim: int
    what: str
    power_w: float

    @property
    def n_rays(self) -> int:
        return int(len(self.flux))

    def to_rayfile(self, wavelength_nm: float = 550.0):
        """The rays as a `Rayfile` placed at (0, 0) along +b (``add_rayfile_source_3d(scene, name, rf, (0, 0),
        90.0)``), so they land in the 3D scene where they are in the 2D one."""
        from ..optical_elements.sources.rayfile import Rayfile  # noqa: PLC0415
        from ..optical_elements.sources.source_spec import source_axes  # noqa: PLC0415

        ax = source_axes({"direction_deg": 90.0, "roll_deg": 0.0})
        rot = np.array([ax["e_out"], ax["e_in"], ax["n"]])
        return Rayfile(positions=self.positions @ rot.T, directions=self.directions @ rot.T, flux=self.flux.copy(),
                       flux_unit="W", spectrum_nm=np.array([[wavelength_nm, 1.0]]), name=self.what)

    def to_2d(self, scene: Any, *, max_brightness: float = 1.0):
        """The rays as a 2D `RaySetSource` (a 2D set only); brightness proportional to flux."""
        from ..optical_elements.sources.ray_set_source import RaySetSource  # noqa: PLC0415

        if self.dim != 2:
            raise SetupError("to_2d needs a 2D ray set (dim=2): a 3D set's rays leave the plane")
        top = float(self.flux.max())
        return RaySetSource.from_rays(scene, self.positions[:, :2], self.directions[:, :2],
                                      self.flux / top * max_brightness, flux_per_brightness=top / max_brightness)


def _frame(axis_deg: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(t, u, c): the axis in the plane, the in-plane normal to it, and the out-of-plane axis."""
    a = math.radians(axis_deg)
    return np.array([math.cos(a), math.sin(a), 0.0]), np.array([-math.sin(a), math.cos(a), 0.0]), \
        np.array([0.0, 0.0, 1.0])


def _points_on(rng: np.random.Generator, n: int, width_mm: float, shape: str, dim: int,
               length_mm: Optional[float] = None) -> np.ndarray:
    """(n, 2) offsets (u, c) uniform over a shape of width ``width_mm`` (a segment in 2D); with ``length_mm``
    (3D), over the rectangle ``width_mm`` across by ``length_mm`` along c."""
    if dim == 2:
        return np.c_[(rng.random(n) - 0.5) * width_mm, np.zeros(n)]
    if length_mm is not None:
        return np.c_[(rng.random(n) - 0.5) * width_mm, (rng.random(n) - 0.5) * float(length_mm)]
    if shape == "square":
        return (rng.random((n, 2)) - 0.5) * width_mm
    r = 0.5 * width_mm * np.sqrt(rng.random(n))
    phi = 2 * math.pi * rng.random(n)
    return np.c_[r * np.cos(phi), r * np.sin(phi)]


def _cone(rng: np.random.Generator, n: int, half_angle_deg: float, dim: int, law: str) -> np.ndarray:
    """(n, 3) directions (t, u, c components) about +t: ``"uniform"`` in solid angle (in angle in 2D) within
    the cone, or ``"lambertian"`` over the hemisphere."""
    if law == "lambertian":
        if dim == 2:
            s = 2 * rng.random(n) - 1                   # sin θ uniform: the 2D Lambertian
            return np.c_[np.sqrt(1 - s * s), s, np.zeros(n)]
        s = np.sqrt(rng.random(n))                      # sin θ = √u: cosine-weighted
        phi = 2 * math.pi * rng.random(n)
        return np.c_[np.sqrt(1 - s * s), s * np.cos(phi), s * np.sin(phi)]
    h = math.radians(half_angle_deg)
    if dim == 2:
        th = (2 * rng.random(n) - 1) * h
        return np.c_[np.cos(th), np.sin(th), np.zeros(n)]
    cos_t = 1 - rng.random(n) * (1 - math.cos(h))
    sin_t = np.sqrt(1 - cos_t * cos_t)
    phi = 2 * math.pi * rng.random(n)
    return np.c_[cos_t, sin_t * np.cos(phi), sin_t * np.sin(phi)]


def _length(length_mm: Optional[float], dim: int) -> Optional[float]:
    """A rectangular aperture's length, checked: positive, and in 3D only."""
    if length_mm is None:
        return None
    v = float(length_mm)
    if not (math.isfinite(v) and v > 0.0):
        raise SetupError(f"length_mm must be a positive number, got {length_mm!r}")
    if dim != 3:
        raise SetupError("length_mm is a 3D aperture's length; a 2D set has none")
    return v


def _area(width_mm: float, shape: str, length_mm: Optional[float]) -> float:
    return width_mm * length_mm if length_mm is not None else shape_area_mm2(width_mm, shape)


def tube_etendue(diameter_mm: float, *, n: float = 1.0, dim: int = 3, length_mm: Optional[float] = None) -> float:
    """A tubular receiver's étendue, lit from all round: 2 n × its perimeter in 2D (mm), π n² × its surface
    (mm² sr) in 3D for a length ``length_mm`` (its ends left out)."""
    if _dim(dim) == 2:
        return 2.0 * n * math.pi * diameter_mm
    if length_mm is None:
        raise SetupError("a 3D tube's étendue needs its length_mm")
    return math.pi * n * n * math.pi * diameter_mm * float(length_mm)


def _to_scene(local: np.ndarray, axes: Tuple[np.ndarray, np.ndarray, np.ndarray]) -> np.ndarray:
    t, u, c = axes
    return local[:, :1] * t + local[:, 1:2] * u + local[:, 2:3] * c


# --- the setups -------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class ConcentratorSetup:
    """Light from infinity within an acceptance angle, onto the receiver."""

    receiver_mm: float = RECEIVER_MM
    irradiance_w_m2: float = 1000.0
    sun_half_angle_deg: float = SUN_HALF_ANGLE_DEG
    role: str = field(default="concentrator", init=False)

    def etendue(self, *, n: float = 1.0, dim: int = 3, shape: str = "disc") -> float:
        """The receiver's étendue, fully lit: 2 n a in 2D (mm), π n² A in 3D (mm² sr)."""
        if _dim(dim) == 2:
            return 2.0 * n * self.receiver_mm
        return math.pi * n * n * shape_area_mm2(self.receiver_mm, shape)

    def ideal_aperture_mm(self, theta_deg: float, *, n: float = 1.0, shape: str = "disc") -> float:
        """The aperture (width, or diameter) that fills the receiver at ±``theta_deg``: n · width / sin θ, the
        same in 2D and for a revolved optic onto a disc (shape ``"square"``: a square aperture's side)."""
        return n * shape_width_mm(self.receiver_mm, shape) / math.sin(math.radians(theta_deg))

    def ideal_acceptance_deg(self, aperture_mm: float, *, n: float = 1.0, shape: str = "disc") -> float:
        s = n * shape_width_mm(self.receiver_mm, shape) / aperture_mm
        if s > 1:
            raise SetupError(f"an aperture of {aperture_mm:g} mm is smaller than the receiver's étendue at n = {n:g}")
        return math.degrees(math.asin(s))

    def power_w(self, aperture_mm: float, *, dim: int = 3, shape: str = "disc", tilt_deg: float = 0.0,
                length_mm: Optional[float] = None) -> float:
        """The power through the aperture at ``tilt_deg`` off the axis: E · area · cos(tilt) (W; W/mm in 2D);
        with ``length_mm``, a rectangle that long."""
        area = aperture_mm if _dim(dim) == 2 else _area(aperture_mm, shape, _length(length_mm, dim))
        return self.irradiance_w_m2 * 1e-6 * area * math.cos(math.radians(tilt_deg))

    def rays(self, aperture_mm: float, centre: Sequence[float], axis_deg: float, *, tilt_deg: float = 0.0,
             n_rays: int = 20000, dim: int = 3, shape: str = "disc", lead_mm: float = 1.0, sun: bool = True,
             tilt_out_of_plane: bool = False, length_mm: Optional[float] = None, seed: int = 0) -> RaySet:
        """Sunlight over the aperture.

        Args:
            aperture_mm: The aperture's width (diameter for a disc).
            centre: The aperture's centre, (a, b).
            axis_deg: The direction the light travels along the axis, from +a (e.g. -90: downwards).
            tilt_deg: The light's angle off that axis (in the plane, or out of it with
                ``tilt_out_of_plane``).
            sun: Spread each direction over the sun's disc; False for a collimated beam.
            lead_mm: The rays start this far before the aperture's plane, along their own direction.
            length_mm: A rectangular aperture (a trough's), this long along c (3D).
        """
        dim = _dim(dim)
        length = _length(length_mm, dim)
        rng = np.random.default_rng(seed)
        axes = _frame(axis_deg)
        off = _points_on(rng, n_rays, aperture_mm, _shape(shape), dim, length)
        at = np.asarray([*centre[:2], 0.0], float) + off[:, :1] * axes[1] + off[:, 1:2] * axes[2]
        cone = _cone(rng, n_rays, self.sun_half_angle_deg if sun else 0.0, dim, "uniform")
        tl = math.radians(tilt_deg)
        if tilt_out_of_plane:
            if dim == 2:
                raise SetupError("a 2D set has no out-of-plane tilt")
            rot = np.array([[math.cos(tl), 0, -math.sin(tl)], [0, 1, 0], [math.sin(tl), 0, math.cos(tl)]])
        else:
            rot = np.array([[math.cos(tl), -math.sin(tl), 0], [math.sin(tl), math.cos(tl), 0], [0, 0, 1]])
        d = _to_scene(cone @ rot.T, axes)
        power = self.power_w(aperture_mm, dim=dim, shape=shape, tilt_deg=tilt_deg, length_mm=length)
        return RaySet(at - lead_mm * d, d, np.full(n_rays, power / n_rays), dim,
                      f"sunlight at {tilt_deg:g}° over a {aperture_mm:.4g} mm aperture", power)

    def diffuse_rays(self, aperture_mm: float, centre: Sequence[float], axis_deg: float, *, half_angle_deg: float,
                     n_rays: int = 20000, dim: int = 3, shape: str = "disc", lead_mm: float = 1.0,
                     length_mm: Optional[float] = None, seed: int = 0) -> RaySet:
        """Light that fills the acceptance: uniform radiance within ±``half_angle_deg`` of the axis, giving the
        aperture ``irradiance_w_m2`` in all (the étendue-limited case, against which an ideal concentrator
        delivers everything). Directions cosine-weighted within the cone: sin² θ uniform in 3D, sin θ uniform
        in 2D; each ray carries E · area / n. ``length_mm``: a rectangular aperture, as for `rays`.

        Raises:
            SetupError: ``half_angle_deg`` outside (0, 90].
        """
        if not (0.0 < float(half_angle_deg) <= 90.0):
            raise SetupError(f"half_angle_deg must be in (0, 90], got {half_angle_deg!r}")
        dim = _dim(dim)
        length = _length(length_mm, dim)
        rng = np.random.default_rng(seed)
        axes = _frame(axis_deg)
        off = _points_on(rng, n_rays, aperture_mm, _shape(shape), dim, length)
        at = np.asarray([*centre[:2], 0.0], float) + off[:, :1] * axes[1] + off[:, 1:2] * axes[2]
        sh = math.sin(math.radians(float(half_angle_deg)))
        if dim == 2:
            s = (2 * rng.random(n_rays) - 1) * sh
            local = np.c_[np.sqrt(1 - s * s), s, np.zeros(n_rays)]
        else:
            s = sh * np.sqrt(rng.random(n_rays))
            phi = 2 * math.pi * rng.random(n_rays)
            local = np.c_[np.sqrt(1 - s * s), s * np.cos(phi), s * np.sin(phi)]
        d = _to_scene(local, axes)
        power = self.power_w(aperture_mm, dim=dim, shape=shape, length_mm=length)
        return RaySet(at - lead_mm * d, d, np.full(n_rays, power / n_rays), dim,
                      f"light filling ±{half_angle_deg:g}° over a {aperture_mm:.4g} mm aperture", power)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FiniteSourceSetup:
    """A Lambertian source of finite size that subtends ±``half_angle_deg`` at the receiver."""

    source_mm: float = 250.0
    half_angle_deg: float = 5.0
    receiver_mm: float = RECEIVER_MM
    irradiance_w_m2: float = 1000.0
    role: str = field(default="finite-source concentrator", init=False)

    @property
    def distance_mm(self) -> float:
        """From the receiver to the source: (source / 2) / tan(half angle)."""
        return 0.5 * self.source_mm / math.tan(math.radians(self.half_angle_deg))

    def ideal_entrance_mm(self, *, n: float = 1.0, dim: int = 3, shape: str = "disc") -> float:
        """The entrance that fills the receiver with the source's light: n · width / sin θ (2D, or a revolved
        optic onto a disc), or the diameter of a disc of n² · area / sin² θ (a 3D optic onto ``"square"``)."""
        s = math.sin(math.radians(self.half_angle_deg))
        if _dim(dim) == 2 or shape != "square":
            return n * shape_width_mm(self.receiver_mm, shape) / s
        return _disc_diameter(n * n * shape_area_mm2(self.receiver_mm, shape) / (s * s))

    def radiance(self, dim: int = 3) -> float:
        """The source's radiance, W/(mm² sr) (W/(mm rad) in 2D), set so that the receiver's place gets
        ``irradiance_w_m2``: E = π L sin² θ (3D, a disc source), E = 2 L sin θ (2D)."""
        e = self.irradiance_w_m2 * 1e-6
        s = math.sin(math.radians(self.half_angle_deg))
        return e / (math.pi * s * s) if _dim(dim) == 3 else e / (2 * s)

    def rays(self, entrance_mm: float, receiver_centre: Sequence[float], axis_deg: float, *,
             entrance_offset_mm: float, n_rays: int = 20000, dim: int = 3, shape: str = "disc",
             source_shift_mm: float = 0.0, lead_mm: float = 1.0, length_mm: Optional[float] = None,
             seed: int = 0) -> RaySet:
        """The source's rays through the entrance, each from a point of the source to a point of the entrance.

        The source is a disc of ``source_mm`` (a segment in 2D) square to the axis, ``distance_mm`` from the
        receiver's centre; the entrance a disc (or ``shape``) of ``entrance_mm`` square to the axis,
        ``entrance_offset_mm`` from the receiver towards the source. Each ray's flux is its share of
        L ∫∫ cos θ₁ cos θ₂ / r² dA₁ dA₂ (in 2D, / r), drawn uniformly over both, so the set's power is the
        source's light through the entrance, whatever part of it the optic then takes.

        Args:
            axis_deg: The direction the light travels along the axis, from +a.
            source_shift_mm: The source moved across the axis (a source off-centre).
            lead_mm: The rays start this far before the entrance, along their own direction.
            length_mm: A rectangular entrance (a trough's), this long along c (3D).
        """
        dim = _dim(dim)
        length = _length(length_mm, dim)
        rng = np.random.default_rng(seed)
        axes = _frame(axis_deg)
        rc = np.asarray([*receiver_centre[:2], 0.0], float)
        src_c = rc - self.distance_mm * axes[0] + source_shift_mm * axes[1]
        ent_c = rc - entrance_offset_mm * axes[0]
        ps = _points_on(rng, n_rays, self.source_mm, "disc" if dim == 3 else "square", dim)
        pe = _points_on(rng, n_rays, entrance_mm, _shape(shape), dim, length)
        s = src_c + ps[:, :1] * axes[1] + ps[:, 1:2] * axes[2]
        e = ent_c + pe[:, :1] * axes[1] + pe[:, 1:2] * axes[2]
        v = e - s
        r = np.linalg.norm(v, axis=1)
        d = v / r[:, None]
        cos2 = (d @ axes[0]) ** 2
        if dim == 3:
            w = cos2 / r ** 2
            a_s, a_e = shape_area_mm2(self.source_mm, "disc"), _area(entrance_mm, shape, length)
        else:
            w = cos2 / r
            a_s, a_e = self.source_mm, entrance_mm
        flux = self.radiance(dim) * a_s * a_e * w / n_rays
        return RaySet(e - lead_mm * d, d, flux, dim, f"the {self.source_mm:g} mm source through a {entrance_mm:.4g} mm "
                      f"entrance", float(flux.sum()))

    def as_dict(self) -> Dict[str, Any]:
        return {**asdict(self), "distance_mm": self.distance_mm}


@dataclass(frozen=True)
class IlluminatorSetup:
    """A Lambertian emitter, a target at a distance."""

    emitter_mm: float = RECEIVER_MM
    emitter_w: float = 1.0
    distance_mm: float = 1000.0
    target_mm: float = 250.0
    role: str = field(default="illuminator", init=False)

    @property
    def target_half_angle_deg(self) -> float:
        """The target's half-angle seen from the emitter: atan(target / 2 / distance)."""
        return math.degrees(math.atan(0.5 * self.target_mm / self.distance_mm))

    def etendue(self, *, dim: int = 3, shape: str = "square") -> float:
        """The emitter's étendue, Lambertian into air: 2 a (2D, mm), π A (3D, mm² sr)."""
        return 2.0 * self.emitter_mm if _dim(dim) == 2 else math.pi * shape_area_mm2(self.emitter_mm, shape)

    def ideal_exit_mm(self, *, dim: int = 3, shape: str = "square") -> float:
        """The exit that sends all the emitter's light within the target's half-angle: width / sin α (2D), or
        the disc whose étendue at ±α is the emitter's (3D)."""
        s = math.sin(math.radians(self.target_half_angle_deg))
        if _dim(dim) == 2:
            return shape_width_mm(self.emitter_mm, shape) / s
        return _disc_diameter(shape_area_mm2(self.emitter_mm, shape) / (s * s))

    def rays(self, centre: Sequence[float], axis_deg: float, *, n_rays: int = 20000, dim: int = 3,
             shape: str = "square", seed: int = 0) -> RaySet:
        """The emitter's light: points uniform over it, Lambertian about the axis; ``emitter_w`` in all (in 2D,
        W per mm of the strip's length)."""
        dim = _dim(dim)
        rng = np.random.default_rng(seed)
        axes = _frame(axis_deg)
        off = _points_on(rng, n_rays, shape_width_mm(self.emitter_mm, _shape(shape)), shape, dim)
        p = np.asarray([*centre[:2], 0.0], float) + off[:, :1] * axes[1] + off[:, 1:2] * axes[2]
        d = _to_scene(_cone(rng, n_rays, 90.0, dim, "lambertian"), axes)
        return RaySet(p + 1e-6 * d, d, np.full(n_rays, self.emitter_w / n_rays), dim,
                      f"the {self.emitter_mm:g} mm Lambertian emitter", self.emitter_w)

    def tube_rays(self, centre: Sequence[float], diameter_mm: float, *, length_mm: Optional[float] = None,
                  n_rays: int = 20000, dim: int = 3, seed: int = 0) -> RaySet:
        """A tubular emitter's light (a Ø ``diameter_mm`` tube along z, e.g. a fluorescent tube): points uniform
        round its circle (and along ``length_mm`` in 3D, centred on z = 0), each Lambertian about the outward
        normal; ``emitter_w`` in all (in 2D, W per mm of the tube's length).

        Raises:
            SetupError: A diameter that is not positive; a 3D tube without its length, or a 2D one with it.
        """
        dim = _dim(dim)
        r = 0.5 * _positive_mm(diameter_mm, "diameter_mm")
        length = _length(length_mm, dim)
        if dim == 3 and length is None:
            raise SetupError("a 3D tube emitter needs its length_mm")
        rng = np.random.default_rng(seed)
        phi = 2 * math.pi * rng.random(n_rays)
        nrm = np.c_[np.cos(phi), np.sin(phi), np.zeros(n_rays)]
        tng = np.c_[-np.sin(phi), np.cos(phi), np.zeros(n_rays)]
        local = _cone(rng, n_rays, 90.0, dim, "lambertian")          # (along the normal, round, along z)
        d = local[:, :1] * nrm + local[:, 1:2] * tng + local[:, 2:3] * np.array([0.0, 0.0, 1.0])
        z = np.zeros(n_rays) if dim == 2 else (rng.random(n_rays) - 0.5) * length
        p = np.c_[centre[0] + r * nrm[:, 0], centre[1] + r * nrm[:, 1], z]
        return RaySet(p + 1e-6 * d, d, np.full(n_rays, self.emitter_w / n_rays), dim,
                      f"the Ø {2 * r:g} mm Lambertian tube", self.emitter_w)

    def dome_rays(self, centre: Sequence[float], axis_deg: float, *, diameter_mm: Optional[float] = None,
                  n_rays: int = 20000, dim: int = 3, seed: int = 0) -> RaySet:
        """An emitting hemisphere's light (a domed LED, the emitter its dome's surface): its flat side on the
        plane through ``centre`` normal to the axis, its pole along the axis; points uniform over the dome's
        surface (over its semicircle in 2D), each Lambertian about the outward normal; ``emitter_w`` in all (in
        2D, W per mm out of the plane). The diameter is the emitter's (``emitter_mm``) unless given.

        A share of the light leaves towards the dome's own base plane: at a point whose normal is tilted α from
        the axis, (1 − cos α) / 2 of its Lambertian lobe is below the plane; over the dome, a quarter in 3D
        (cos α uniform over a hemisphere's area) and 1/2 − 1/π in 2D (α uniform round the semicircle). The rays
        are kept; what they meet (the package's face) is the scene's.

        Raises:
            SetupError: A diameter that is not positive.
        """
        dim = _dim(dim)
        r = 0.5 * _positive_mm(self.emitter_mm if diameter_mm is None else diameter_mm, "diameter_mm")
        rng = np.random.default_rng(seed)
        t, u, c = _frame(axis_deg)
        if dim == 2:
            alpha = (rng.random(n_rays) - 0.5) * math.pi            # from the pole, uniform round the semicircle
            nrm = np.cos(alpha)[:, None] * t + np.sin(alpha)[:, None] * u
            tng = -np.sin(alpha)[:, None] * t + np.cos(alpha)[:, None] * u
            side = np.zeros((n_rays, 3))
        else:
            cos_a = rng.random(n_rays)                               # uniform area on a hemisphere: cos α uniform
            sin_a = np.sqrt(1 - cos_a * cos_a)
            phi = 2 * math.pi * rng.random(n_rays)
            radial = np.cos(phi)[:, None] * u + np.sin(phi)[:, None] * c
            nrm = cos_a[:, None] * t + sin_a[:, None] * radial
            tng = -sin_a[:, None] * t + cos_a[:, None] * radial
            side = -np.sin(phi)[:, None] * u + np.cos(phi)[:, None] * c
        local = _cone(rng, n_rays, 90.0, dim, "lambertian")            # (along the normal, in the plane, out)
        d = local[:, :1] * nrm + local[:, 1:2] * tng + local[:, 2:3] * side
        p = np.asarray([*centre[:2], 0.0], float) + r * nrm
        return RaySet(p + 1e-6 * d, d, np.full(n_rays, self.emitter_w / n_rays), dim,
                      f"the Ø {2 * r:g} mm Lambertian dome", self.emitter_w)

    def target_centre(self, emitter_centre: Sequence[float], axis_deg: float) -> Tuple[float, float]:
        t = _frame(axis_deg)[0]
        c = np.asarray(emitter_centre[:2], float) + self.distance_mm * t[:2]
        return float(c[0]), float(c[1])

    def as_dict(self) -> Dict[str, Any]:
        return {**asdict(self), "target_half_angle_deg": self.target_half_angle_deg}


# --- what a design delivers -------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Delivered:
    """The power that crossed a receiver or a target, with its Monte Carlo noise (one standard deviation)."""

    power_w: float
    sigma_w: float
    of_w: float
    rays_in: int
    rays: int
    where: str

    @property
    def fraction(self) -> float:
        return self.power_w / self.of_w if self.of_w else math.nan

    def as_dict(self) -> Dict[str, Any]:
        return {"power_w": self.power_w, "sigma_w": self.sigma_w, "of_w": self.of_w, "fraction": self.fraction,
                "rays_in": self.rays_in, "rays": self.rays, "where": self.where}

    def describe(self) -> str:
        return (f"{self.power_w:.4g} ± {self.sigma_w:.2g} W on {self.where} ({self.fraction:.1%} of "
                f"{self.of_w:.4g} W; {self.rays_in} of {self.rays} rays)")


def delivered(points: np.ndarray, directions: np.ndarray, flux: np.ndarray, centre: Sequence[float], axis_deg: float,
              width_mm: float, *, shape: str = "disc", dim: int = 3, of_w: Optional[float] = None,
              rays: Optional[int] = None, where: str = "the receiver",
              within_deg: Optional[float] = None) -> Delivered:
    """The power of the rays that cross a ``shape`` of ``width_mm`` centred at ``centre`` square to the axis,
    travelling along it.

    Args:
        points, directions, flux: Each ray's last free segment (``exit_rays_3d``, or a 2D trace's), scene frame.
        axis_deg: The direction the light must travel to count, from +a.
        of_w: The power the rays came from (the `RaySet`'s ``power_w``); the sum of ``flux`` by default.
        rays: How many rays were traced (for the noise); ``len(flux)`` by default.
        within_deg: A receiver that takes light only within this angle of the axis (an angle transformer's
            exit, a cell behind a limited acceptance): rays arriving further off the axis do not count.

    Raises:
        SetupError: ``within_deg`` outside (0, 90].
    """
    dim = _dim(dim)
    _shape(shape)
    if within_deg is not None and not (0.0 < float(within_deg) <= 90.0):
        raise SetupError(f"within_deg must be in (0, 90], got {within_deg!r}")
    p = np.atleast_2d(np.asarray(points, float))
    if p.shape[1] == 2:
        p = np.c_[p, np.zeros(len(p))]
    d = np.atleast_2d(np.asarray(directions, float))
    if d.shape[1] == 2:
        d = np.c_[d, np.zeros(len(d))]
    f = np.asarray(flux, float)
    t, u, c = _frame(axis_deg)
    rel = p - np.asarray([*centre[:2], 0.0], float)
    along, speed = rel @ t, d @ t
    reach = (speed > 1e-12) & (along <= 1e-9)
    s = np.where(reach, -along / np.where(reach, speed, 1.0), 0.0)
    hit = rel + s[:, None] * d
    hu, hc = hit @ u, hit @ c
    half = 0.5 * width_mm
    if dim == 2:
        inside = np.abs(hu) <= half
    elif shape == "square":
        inside = (np.abs(hu) <= half) & (np.abs(hc) <= half)
    else:
        inside = hu * hu + hc * hc <= half * half
    got = reach & inside
    if within_deg is not None:
        norm = np.linalg.norm(d, axis=1)
        got &= speed >= math.cos(math.radians(float(within_deg))) * norm - 1e-12
    total = float(f[got].sum())
    n = int(rays if rays is not None else len(f))
    of = float(f.sum() if of_w is None else of_w)
    var = float((f[got] ** 2).sum()) - total * total / max(n, 1)
    return Delivered(total, math.sqrt(max(var, 0.0)), of, int(got.sum()), n, where)


@dataclass(frozen=True)
class SpotProfile:
    """The light across a spot (`spot_profile`).

    Attributes:
        radius_mm: The spot's radius.
        share: The power inside it, of ``of_w``: `delivered`'s fraction on the same disc.
        sigma: Its Monte Carlo standard deviation, as `delivered`'s.
        ring_edges_mm: The edges of ``rings`` rings of equal area out to the radius (``rings`` + 1).
        ring_shares: The power in each ring, of ``of_w``.
        relative: Each ring's irradiance over the spot's mean (1 everywhere is even).
        unevenness: `light_merit.unevenness` of the same rays (the merit's: rings within 0.95 of the radius).
        encircled: (radius, share of ``of_w`` inside it) at each radius asked.
        of_w, rays: The power the rays came from, and how many were traced.
    """

    radius_mm: float
    share: float
    sigma: float
    ring_edges_mm: Tuple[float, ...]
    ring_shares: Tuple[float, ...]
    relative: Tuple[float, ...]
    unevenness: float
    encircled: Tuple[Tuple[float, float], ...]
    of_w: float
    rays: int

    def as_dict(self) -> Dict[str, Any]:
        return {k: (list(map(list, v)) if k == "encircled" else list(v) if isinstance(v, tuple) else v)
                for k, v in self.__dict__.items()}


def spot_profile(points: np.ndarray, directions: np.ndarray, flux: np.ndarray, centre: Sequence[float],
                 axis_deg: float, radius_mm: float, *, rings: Optional[int] = None,
                 radii: Sequence[float] = (), of_w: Optional[float] = None,
                 rays: Optional[int] = None) -> SpotProfile:
    """The light crossing a disc of ``radius_mm`` at ``centre`` square to ``axis_deg``, travelling along it, as a
    profile: the rays and the crossing are `delivered`'s, the rings and the unevenness `light_merit`'s
    (`ring_powers`, `unevenness`, ``rings`` its default), so a profile and a spot merit on the same rays agree.

    Args:
        points, directions, flux: Each ray's last free segment, scene frame (3D).
        radii: Radii at which to give the encircled share (the spot's own radius is always ``share``).
        of_w, rays: As `delivered`'s.

    Raises:
        SetupError: a radius that is not positive, or fewer than one ring.
    """
    from .light_merit import EVEN_RINGS, ring_powers, unevenness  # noqa: PLC0415

    rings = EVEN_RINGS if rings is None else int(rings)
    if not (radius_mm > 0.0) or rings < 1:
        raise SetupError(f"a spot needs a positive radius and one ring or more, got {radius_mm!r}, {rings!r}")
    p = np.atleast_2d(np.asarray(points, float))
    d = np.atleast_2d(np.asarray(directions, float))
    f = np.asarray(flux, float)
    t, u, c = _frame(axis_deg)
    rel = p - np.asarray([*centre[:2], 0.0], float)
    along, speed = rel @ t, d @ t
    reach = (speed > 1e-12) & (along <= 1e-9)
    s = np.where(reach, -along / np.where(reach, speed, 1.0), 0.0)
    hit = rel + s[:, None] * d
    r = np.hypot(hit @ u, hit @ c)[reach]
    w = f[reach]
    of = float(f.sum() if of_w is None else of_w)
    n = int(rays if rays is not None else len(f))
    inside = r <= radius_mm
    total = float(w[inside].sum())
    var = float((w[inside] ** 2).sum()) - total * total / max(n, 1)
    edges = radius_mm * np.sqrt(np.linspace(0.0, 1.0, rings + 1))
    ring = ring_powers(r, w, radius_mm, rings)
    mean = ring.mean()
    return SpotProfile(float(radius_mm), total / of, math.sqrt(max(var, 0.0)) / of, tuple(float(e) for e in edges),
                       tuple(float(v) / of for v in ring), tuple(float(v / mean) if mean > 0 else math.nan
                                                                 for v in ring),
                       unevenness(r, w, radius_mm, rings),
                       tuple((float(a), float(w[r <= a].sum()) / of) for a in radii), of, n)


def trace_setup_2d(scene: Any, rays: RaySet, *, max_rays: Optional[int] = None
                   ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A 2D ray set traced through a 2D scene: the last segment of every ray that left, in watts (per mm).

    The rays are added as a `RaySetSource`, the scene run with its surface hits recorded (``exit_rays_2d``), and
    the source taken out again. Measure the result with `delivered` (``dim=2``).
    """
    from ..core.simulator import Simulator  # noqa: PLC0415
    from .irradiance import exit_rays_2d  # noqa: PLC0415

    source = rays.to_2d(scene)
    scene.add_object(source)
    try:
        segments = Simulator(scene, max_rays=max_rays or 40 * rays.n_rays + 10_000,
                             record_surface_hits=True).run()
    finally:
        scene.remove_object(source)
    return exit_rays_2d(segments, source.flux_per_brightness)


def _inside(u: float, c: float, half: float, shape: str, dim: int) -> bool:
    if dim == 2:
        return abs(u) <= half
    if shape == "square":
        return abs(u) <= half and abs(c) <= half
    return u * u + c * c <= half * half


def arrivals_2d(scene: Any, rays: RaySet, centre: Sequence[float], axis_deg: float, width_mm: float, *,
                max_rays: Optional[int] = None, tol: float = 1e-6, where: str = "the receiver") -> Delivered:
    """The power that reaches a face of the optic itself (an immersed receiver: a cell glued to the glass), each
    ray counted at its first arrival.

    Where `delivered` counts the light that left the optic, this counts the segments that end on the receiver's
    plane (a face of the scene: a segment ends only on a surface) within ``width_mm`` of ``centre``, travelling
    along ``axis_deg``; a ray reflected there and arriving again is not counted twice. Measure a receiver in air
    with `delivered`.
    """
    from ..core.simulator import Simulator  # noqa: PLC0415

    source = rays.to_2d(scene)
    scene.add_object(source)
    try:
        segments = Simulator(scene, max_rays=max_rays or 40 * rays.n_rays + 10_000,
                             record_surface_hits=True).run()
    finally:
        scene.remove_object(source)
    t, u, _ = _frame(axis_deg)
    c0 = np.asarray([*centre[:2], 0.0], float)
    by_id = {s.uuid: s for s in segments}
    hits = {}
    for s in segments:
        p1 = np.array([s.p1["x"], s.p1["y"], 0.0])
        p2 = np.array([s.p2["x"], s.p2["y"], 0.0])
        d = p2 - p1
        if abs((p2 - c0) @ t) > tol or d @ t <= 0 or not _inside(float((p2 - c0) @ u), 0.0, 0.5 * width_mm, "disc", 2):
            continue
        hits[s.uuid] = float(s.total_brightness) * float(source.flux_per_brightness)
    total, n_in, squares = 0.0, 0, 0.0
    for uid, flux in hits.items():
        parent, first = by_id[uid].parent_uuid, True
        while parent is not None and parent in by_id:
            if parent in hits:
                first = False
                break
            parent = by_id[parent].parent_uuid
        if first:
            total += flux
            n_in += 1
            squares += flux * flux
    n = rays.n_rays
    var = squares - total * total / max(n, 1)
    return Delivered(total, math.sqrt(max(var, 0.0)), rays.power_w, n_in, n, where)


def _enters_circle(p1: np.ndarray, p2: np.ndarray, c: np.ndarray, r: float) -> bool:
    """Whether the segment p1 -> p2 meets the circle (centre c, radius r) from outside."""
    d, f = p2 - p1, p1 - c
    a, b, q = d @ d, 2.0 * (f @ d), f @ f - r * r
    disc = b * b - 4.0 * a * q
    if a == 0.0 or disc < 0.0 or q < 0.0:
        return False
    t = (-b - math.sqrt(disc)) / (2.0 * a)
    return 0.0 <= t <= 1.0


def tube_arrivals_2d(scene: Any, rays: RaySet, centre: Sequence[float], diameter_mm: float, *,
                     max_rays: Optional[int] = None, where: str = "the tube") -> Delivered:
    """The power that reaches a tubular receiver (a circle in the section, lit from all round), each ray at its
    first arrival.

    The scene holds no object there: each ray's segments are followed from the source, and the first that
    meets the circle (centre ``centre``, Ø ``diameter_mm``) from outside counts, with the power it carries; the
    ray's later segments (it passes through the circle in the trace) do not count again. Measure a flat
    receiver with `delivered` or `arrivals_2d`.
    """
    from ..core.simulator import Simulator  # noqa: PLC0415

    r = 0.5 * _positive_mm(diameter_mm, "diameter_mm")
    source = rays.to_2d(scene)
    scene.add_object(source)
    try:
        segments = Simulator(scene, max_rays=max_rays or 40 * rays.n_rays + 10_000,
                             record_surface_hits=True).run()
    finally:
        scene.remove_object(source)
    c = np.asarray(centre[:2], float)
    by_id = {s.uuid: s for s in segments}
    hits = {}
    for s in segments:
        p1, p2 = np.array([s.p1["x"], s.p1["y"]]), np.array([s.p2["x"], s.p2["y"]])
        if _enters_circle(p1, p2, c, r):
            hits[s.uuid] = float(s.total_brightness) * float(source.flux_per_brightness)
    total, n_in, squares = 0.0, 0, 0.0
    for uid, flux in hits.items():
        parent, first = by_id[uid].parent_uuid, True
        while parent is not None and parent in by_id:
            if parent in hits:
                first = False
                break
            parent = by_id[parent].parent_uuid
        if first:
            total += flux
            n_in += 1
            squares += flux * flux
    n = rays.n_rays
    var = squares - total * total / max(n, 1)
    return Delivered(total, math.sqrt(max(var, 0.0)), rays.power_w, n_in, n, where)


def _positive_mm(value: Any, what: str) -> float:
    """A finite positive length, or SetupError naming it."""
    v = float(value)
    if not (math.isfinite(v) and v > 0.0):
        raise SetupError(f"{what} must be a positive number, got {value!r}")
    return v


def setups_dict(*setups: Any) -> Dict[str, Any]:
    """The setups' fields, for a result record (`C-ECON-01`)."""
    return {s.role if hasattr(s, "role") else type(s).__name__: s.as_dict() for s in setups}


COMMON = {"concentrator": ConcentratorSetup(), "finite source": FiniteSourceSetup(),
          "illuminator": IlluminatorSetup(), "envelope": Envelope()}

__all__ = ["COMMON", "ConcentratorSetup", "Delivered", "Envelope", "EnvelopeCheck", "FiniteSourceSetup",
           "IlluminatorSetup", "RECEIVER_MM", "RaySet", "SHAPES", "SUN_HALF_ANGLE_DEG", "SetupError", "SpotProfile",
           "delivered", "spot_profile",
           "arrivals_2d", "setups_dict", "shape_area_mm2", "shape_width_mm", "trace_setup_2d", "tube_arrivals_2d",
           "tube_etendue"]
