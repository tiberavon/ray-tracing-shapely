"""
Python-specific module: bricks -- lens fragments, each with the property it guarantees, checked when it is made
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
Bricks: the known sub-structures of a lens, each with a stated property
===============================================================================
A designer starts a lens from pieces whose behaviour is known: an achromat has
no axial colour, a surface concentric about the chief ray adds no coma,
astigmatism or distortion, a pair symmetric about the stop cancels coma at 1:1.
A **brick** is such a piece written down: a fragment of a lens (surfaces of a
`prescription.LensPrescription`), the property it guarantees in words, and
the checks of that property, made when the brick is made by a route of its
own (the paraxial trace and the per-surface Seidel sums of `seidel_tables`
and `pupils.seidel_terms`, not the formula that made the surfaces).

`brick(kind, **arguments)` makes one; `BRICKS` is the catalogue, and
`brick_catalogue()` lists each kind's arguments and property. Three kinds of
brick:

- **In a beam.** A surface rule is defined by the paraxial rays it meets
  (`Beam`: the marginal and chief rays at its first vertex, and the medium
  they are in). ``concentric_surface`` (C: its centre where the chief ray
  crosses the axis), ``aplanatic_surface`` (A: Δ(u/n) = 0),
  ``aplanatic_meniscus``, ``buried_surface`` and ``field_lens``. Its
  ``lens`` is None: it is a fragment to be joined.
- **Standing alone.** A thin lens of a named shape, a cemented achromat, a
  thick flattening meniscus: a lens of its own at infinity (``lens``), and
  the beam it is checked in.
- **A whole system.** First-order groups (``telephoto``, ``retrofocus``,
  ``petzval_group``, of paraxial surfaces), a ``symmetric_pair`` at 1:1, a
  ``cooke_triplet``, a ``schmidt_camera``, a ``paraboloid``, a
  ``two_mirror`` telescope: a record (``lens``) checked by `seidel_table_of`.

Every glass is a model glass, n_d and V_d (`prescription.Medium` with ``n``
and ``v``); its index change across F and C is (n − 1)/V. Choosing the real
glass is a later step. A check holds when the value is within 10⁻⁹ of its
scale: the largest Seidel term of any surface for a sum that must vanish, the
target for a number that must be met. The properties are exact in third
order, so a check that fails is a wrong brick, never a loose tolerance.

Signs and units are `seidel_tables`': lengths in mm, slopes paraxial
(tangents), radii positive when the centre follows the vertex, the Seidel
sums in the book's sign.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .chromatic import achromat_powers
from .mirrors import TwoMirror, aspheric_sums, schmidt_a4, two_mirror_conics, TWO_MIRROR_KINDS
from .prescription import LensPrescription, Medium, PrescriptionError, PrescriptionSurface
from .pupils import seidel_terms
from .seidel_tables import paraxial_surfaces, seidel_table_of
from .stress import ParaxialSurface
from .structural import SeidelSums, min_spherical_shape, thin_lens_curvatures, zero_coma_shape
from .thin_doublet import cemented_doublet, doublet_curvatures
from .triplet import solve_triplet, triplet_bendings
from .two_group import petzval_rule_of_thumb, reverse_telephoto, telephoto

#: The JSON form's format tag.
FORMAT = "lens_brick/1"

#: The F, d and C lines, µm: a brick's lens is checked across them, at d.
LINES_UM: Tuple[float, float, float] = (0.4861327, 0.5875618, 0.6562725)

#: A check holds within this share of its scale.
RELATIVE = 1e-9

#: The Seidel sums by name, in `SeidelSums`' order.
SUMS: Tuple[str, ...] = ("S_I", "S_II", "S_III", "S_IV", "S_V", "C_L", "C_T")


class BrickError(ValueError):
    """A brick that cannot be made from these arguments, with the reason."""


# --- the beam a surface rule is placed in ---------------------------------------------------------------------

@dataclass(frozen=True)
class Beam:
    """The paraxial rays at a brick's first vertex, before it refracts: the marginal ray's height and slope
    (``y``, ``u``), the chief ray's (``ybar``, ``ubar``), and the medium they travel in (None: air)."""

    y: float
    u: float
    ybar: float
    ubar: float
    medium: Optional[Medium] = None

    def __post_init__(self) -> None:
        if not isinstance(self.medium, (Medium, type(None))):
            object.__setattr__(self, "medium", _medium(self.medium, "the beam's medium"))

    def to_dict(self) -> Dict[str, Any]:
        return {"y": self.y, "u": self.u, "ybar": self.ybar, "ubar": self.ubar,
                "medium": None if self.medium is None else self.medium.to_dict()}

    @classmethod
    def parse(cls, value: Any) -> "Beam":
        """A beam from itself or its JSON form, ``{"y", "u", "ybar", "ubar", "medium"}``."""
        if isinstance(value, Beam):
            return value
        if isinstance(value, Mapping):
            unknown = set(value) - {"y", "u", "ybar", "ubar", "medium"}
            missing = {"y", "u", "ybar", "ubar"} - set(value)
            if unknown or missing:
                raise BrickError(f"a beam is {{y, u, ybar, ubar, medium}}: unknown {sorted(unknown)}, missing "
                                 f"{sorted(missing)}")
            return cls(float(value["y"]), float(value["u"]), float(value["ybar"]), float(value["ubar"]),
                       _medium(value.get("medium"), "the beam's medium"))
        raise BrickError(f"not a beam: {value!r}")


# --- a brick and its checks -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class BrickCheck:
    """One check of a brick's property: a quantity, its value, the target it must meet, the tolerance."""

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
class Brick:
    """A lens fragment and the property it guarantees (see the module docstring).

    Attributes:
        kind: its name in `BRICKS`.
        arguments: what it was made from, in JSON form; ``brick(kind, **arguments)`` makes it again.
        surfaces: the fragment, its last thickness to the image for a lens standing alone, else 0.
        guarantees: the property, in words.
        checks: the property checked, quantity by quantity.
        beam: the paraxial rays the fragment was made for and checked in (None for a whole system).
        lens: the brick as a lens of its own (None for a surface rule, which needs a beam).
        notes: what the brick leaves, such as the spherical aberration an achromat keeps, by name.
    """

    kind: str
    arguments: Dict[str, Any]
    surfaces: Tuple[PrescriptionSurface, ...]
    guarantees: str
    checks: Tuple[BrickCheck, ...]
    beam: Optional[Beam] = None
    lens: Optional[LensPrescription] = None
    notes: Tuple[Tuple[str, float], ...] = ()

    @property
    def holds(self) -> bool:
        """Whether every check holds."""
        return all(c.holds for c in self.checks)

    def to_dict(self) -> Dict[str, Any]:
        """The JSON form: what it was made from, the fragment, the property and its checks."""
        return {"format": FORMAT, "kind": self.kind, "arguments": dict(self.arguments), "guarantees": self.guarantees,
                "surfaces": [s.to_dict() for s in self.surfaces],
                "beam": None if self.beam is None else self.beam.to_dict(),
                "lens": None if self.lens is None else self.lens.to_dict(),
                "checks": [c.to_dict() for c in self.checks], "holds": self.holds,
                "notes": {k: v for k, v in self.notes}}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Brick":
        """The brick from its JSON form: made again from its kind and arguments, and refused if its surfaces are not
        the ones the form carries.

        Raises:
            BrickError: another format, or surfaces that do not match.
        """
        if not isinstance(d, Mapping) or d.get("format") != FORMAT:
            raise BrickError(f"not a {FORMAT} form")
        made = brick(str(d["kind"]), **dict(d.get("arguments", {})))
        if "surfaces" in d and [s.to_dict() for s in made.surfaces] != list(d["surfaces"]):
            raise BrickError(f"the {d['kind']} brick made from its arguments has other surfaces than the form's")
        return made


# --- media, numbers ---------------------------------------------------------------------------------------------

def _medium(value: Any, what: str) -> Optional[Medium]:
    try:
        m = Medium.parse(value)
    except PrescriptionError as exc:
        raise BrickError(f"{what}: {exc}") from None
    if m is not None and m.n is None:
        raise BrickError(f"{what}: a brick takes a model glass {{n, v}} or an index {{n}}, got {m}")
    return m


def _glass(value: Any, what: str) -> Medium:
    m = _medium(value, what)
    if m is None:
        raise BrickError(f"{what}: a glass, not air")
    return m


def _n(m: Optional[Medium]) -> float:
    return 1.0 if m is None else float(m.n)


def _dn(m: Optional[Medium]) -> float:
    """The index change from F to C, (n − 1)/V; 0 for air or an index alone."""
    return 0.0 if m is None or m.v is None else (float(m.n) - 1.0) / float(m.v)


def _length(value: Any, what: str) -> float:
    if isinstance(value, str) and value in ("inf", "-inf"):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        raise BrickError(f"{what}: a number, got {value!r}") from None


def _positive(value: Any, what: str) -> float:
    x = _length(value, what)
    if not (x > 0.0 and math.isfinite(x)):
        raise BrickError(f"{what}: positive and finite, got {value!r}")
    return x


def _json(value: Any) -> Any:
    if isinstance(value, (Medium, Beam)):
        return value.to_dict()
    if isinstance(value, float) and math.isinf(value):
        return "inf" if value > 0 else "-inf"
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    if isinstance(value, Mapping):
        return {k: _json(v) for k, v in value.items()}
    return value


def _radius(c: float) -> float:
    return math.inf if c == 0.0 else 1.0 / c


# --- the measures: an independent route to what each brick promises ---------------------------------------------

def fragment_rays(surfaces: Sequence[PrescriptionSurface], beam: Beam) -> List[ParaxialSurface]:
    """The paraxial marginal and chief rays at each surface of a refracting fragment, started from ``beam``."""
    if any(s.mirror or s.focal_length is not None for s in surfaces):
        raise BrickError("a fragment in a beam refracts: no mirror or paraxial surface")
    curv = [s.curvature + (2.0 * s.aspheric[0] if s.aspheric else 0.0) for s in surfaces]
    indices = [_n(beam.medium)] + [_n(s.medium) for s in surfaces]
    return paraxial_surfaces(curv, [s.thickness for s in surfaces[:-1]], indices, marginal=(beam.y, beam.u),
                             chief=(beam.ybar, beam.ubar))


def fragment_terms(surfaces: Sequence[PrescriptionSurface], beam: Beam) -> List[SeidelSums]:
    """Each surface's Seidel sums in ``beam``, its base sphere's and its conic and A₄'s added, with C_L and C_T
    from the media's (n − 1)/V."""
    rays = fragment_rays(surfaces, beam)
    dn = [_dn(beam.medium)] + [_dn(s.medium) for s in surfaces]
    base = seidel_terms(rays, dn=dn[:-1], dn_prime=dn[1:])
    out = []
    for ray, t, s in zip(rays, base, surfaces):
        a = aspheric_sums([ray], [s.conic], [s.aspheric[1] if len(s.aspheric) > 1 else 0.0]) \
            if (s.conic or len(s.aspheric) > 1) else SeidelSums(0.0, 0.0, 0.0, 0.0, 0.0)
        out.append(SeidelSums(*(x + y for x, y in zip(t.as_tuple(), a.as_tuple()))))
    return out


def lens_terms(lens: LensPrescription) -> List[SeidelSums]:
    """Each surface's Seidel sums of a lens record (`seidel_table_of`, the media's (n − 1)/V for the colours)."""
    dn = [_dn(lens.object_medium)] + [_dn(s.medium) for s in lens.surfaces]
    table = seidel_table_of(lens, dn=dn)
    return [SeidelSums(*(x + y for x, y in zip(t.as_tuple(), a.as_tuple()))) for t, a in zip(table.terms,
                                                                                              table.aspheric)]


def first_order(surfaces: Sequence[PrescriptionSurface], object_medium: Optional[Medium] = None,
                object_distance: float = math.inf) -> Dict[str, float]:
    """A fragment's first-order numbers by a paraxial trace of its own (mirrors and paraxial surfaces included).

    Returns:
        ``focal_length`` (from a ray entering parallel), ``back_focal_distance`` (its last surface to that focus,
        along the axis), ``magnification`` (for an object at ``object_distance``, when finite), ``petzval``
        (Σ c(1/n′ − 1/n), a thin lens's −φ/n added for a paraxial surface).
    """
    def run(y: float, u: float) -> Tuple[float, float, float, float]:
        n, sign, pz = _n(object_medium), 1.0, 0.0
        for i, s in enumerate(surfaces):
            if s.mirror:
                sign, n2 = -sign, -n
            else:
                n2 = sign * _n(s.medium)
            if s.focal_length is not None:
                u2 = (n * u - y / s.focal_length) / n2
                pz -= 1.0 / (s.focal_length * n)
            else:
                c = s.curvature + (2.0 * s.aspheric[0] if s.aspheric else 0.0)
                u2 = (n * u - y * c * (n2 - n)) / n2
                pz += c * (1.0 / n2 - 1.0 / n)
            if i < len(surfaces) - 1:
                y += s.thickness * u2
            n, u = n2, u2
        return y, u, n, pz

    y, u, n, pz = run(1.0, 0.0)
    out = {"focal_length": -1.0 / (n * u) if u else math.inf, "back_focal_distance": -y / u if u else math.inf,
           "petzval": pz}
    if math.isfinite(object_distance):
        _, u2, n2, _ = run(object_distance, 1.0)
        out["magnification"] = _n(object_medium) * 1.0 / (n2 * u2) if u2 else math.inf
    return out


def _scale(terms: Sequence[SeidelSums]) -> float:
    return max([abs(v) for t in terms for v in t.as_tuple()] + [1e-300])


def _zeros(terms: Sequence[SeidelSums], names: Sequence[str]) -> List[BrickCheck]:
    tol = RELATIVE * _scale(terms)
    return [BrickCheck(n, sum(getattr(t, n) for t in terms), 0.0, tol) for n in names]


def _equal(quantity: str, value: float, target: float) -> BrickCheck:
    return BrickCheck(quantity, float(value), float(target), RELATIVE * max(abs(target), 1e-300))


def _total(terms: Sequence[SeidelSums], name: str) -> float:
    return sum(getattr(t, name) for t in terms)


def _system(surfaces: Sequence[PrescriptionSurface], *, stop: int, epd: float, field_angle_deg: float,
            name: str) -> LensPrescription:
    return LensPrescription(surfaces=tuple(surfaces), stop=stop, aperture=("epd", epd), wavelengths_um=LINES_UM,
                            primary_um=LINES_UM[1], field_angles_deg=(float(field_angle_deg),), name=name)


def _with_image(surfaces: List[PrescriptionSurface], **kw: Any) -> List[PrescriptionSurface]:
    """The surfaces with the last thickness set to the back focal distance."""
    bfd = first_order(surfaces, **kw)["back_focal_distance"]
    if not math.isfinite(bfd):
        raise BrickError("the fragment has no power: no image to put its last thickness at")
    return surfaces[:-1] + [_replace(surfaces[-1], thickness=bfd)]


def _replace(s: PrescriptionSurface, **kw: Any) -> PrescriptionSurface:
    from dataclasses import replace  # noqa: PLC0415
    return replace(s, **kw)


def _thin_surfaces(c1: float, c2: float, glass: Medium, after: Optional[Medium] = None) -> List[PrescriptionSurface]:
    return [PrescriptionSurface(radius=_radius(c1), thickness=0.0, medium=glass),
            PrescriptionSurface(radius=_radius(c2), thickness=0.0, medium=after)]


def _field(value: Any) -> float:
    a = _length(value, "field_angle_deg")
    if not 0.0 < abs(a) < 90.0:
        raise BrickError(f"field_angle_deg: between 0 and 90 degrees, got {value!r}")
    return a


# --- surface rules, in a beam -------------------------------------------------------------------------------------

def _concentric_surface(beam: Any, medium: Any) -> Dict[str, Any]:
    b, after = Beam.parse(beam), _medium(medium, "medium")
    if b.ybar == 0.0:
        raise BrickError("a C surface at the pupil (ybar = 0) would need an infinite curvature")
    c = -b.ubar / b.ybar
    surfaces = [PrescriptionSurface(radius=_radius(c), thickness=0.0, medium=after)]
    terms = fragment_terms(surfaces, b)
    return dict(surfaces=surfaces, beam=b, checks=_zeros(terms, ("S_II", "S_III", "S_V", "C_T")),
                notes=(("S_I", _total(terms, "S_I")), ("S_IV", _total(terms, "S_IV"))))


def _aplanatic_surface(beam: Any, medium: Any) -> Dict[str, Any]:
    b, after = Beam.parse(beam), _medium(medium, "medium")
    if b.y == 0.0:
        raise BrickError("an A surface needs the marginal ray off the axis (y = 0: the surface is at an image)")
    n, n2 = _n(b.medium), _n(after)
    if n == n2:
        raise BrickError("an A surface changes the index: the medium after is the beam's")
    c = -b.u * (n + n2) / (n * b.y)
    surfaces = [PrescriptionSurface(radius=_radius(c), thickness=0.0, medium=after)]
    terms = fragment_terms(surfaces, b)
    rays = fragment_rays(surfaces, b)
    checks = _zeros(terms, ("S_I", "S_II", "S_III"))
    if b.u:
        checks.append(_equal("marginal_slope_ratio", rays[0].u_prime / b.u, n2 / n))
    return dict(surfaces=surfaces, beam=b, checks=checks,
                notes=(("S_IV", _total(terms, "S_IV")), ("S_V", _total(terms, "S_V"))))


def _aplanatic_meniscus(beam: Any, medium: Any, thickness: Any) -> Dict[str, Any]:
    b, glass, d = Beam.parse(beam), _glass(medium, "medium"), _positive(thickness, "thickness")
    if b.y == 0.0 or b.u == 0.0:
        raise BrickError("an aplanatic meniscus needs a beam converging or diverging off the axis (y and u not 0)")
    n0, ng = _n(b.medium), _n(glass)
    c1 = -b.u / b.y                            # concentric about the marginal ray's focus: it passes undeviated
    y2 = b.y + d * b.u
    if y2 == 0.0:
        raise BrickError("the marginal ray crosses the axis at the meniscus's back surface: make it thinner")
    c2 = -b.u * (ng + n0) / (ng * y2)          # aplanatic, glass to the beam's medium
    surfaces = [PrescriptionSurface(radius=_radius(c1), thickness=d, medium=glass),
                PrescriptionSurface(radius=_radius(c2), thickness=0.0, medium=b.medium)]
    terms = fragment_terms(surfaces, b)
    rays = fragment_rays(surfaces, b)
    checks = _zeros(terms, ("S_I", "S_II")) + [_equal("marginal_slope_ratio", rays[-1].u_prime / b.u, n0 / ng)]
    return dict(surfaces=surfaces, beam=b, checks=checks,
                notes=(("S_III", _total(terms, "S_III")), ("S_IV", _total(terms, "S_IV"))))


def _buried_surface(beam: Any, medium: Any, centre: Optional[str] = None, radius: Any = None) -> Dict[str, Any]:
    b, after = Beam.parse(beam), _glass(medium, "medium")
    if b.medium is None or b.medium.v is None or after.v is None:
        raise BrickError("a buried surface joins two model glasses {n, v}: the beam's medium and the one after")
    if abs(_n(b.medium) - _n(after)) > 1e-12:
        raise BrickError(f"a buried surface joins glasses of one index at d: {_n(b.medium)} and {_n(after)}")
    if after.v == b.medium.v:
        raise BrickError("the two glasses have one Abbe number: the surface would be no surface at all")
    if (centre is None) == (radius is None):
        raise BrickError("give the centre ('chief' or 'marginal') or the radius, one of the two")
    zero = ("S_I", "S_II", "S_III", "S_IV", "S_V")
    if centre == "chief":
        if b.ybar == 0.0:
            raise BrickError("concentric about the chief ray at the pupil (ybar = 0): no finite radius")
        c, zero = -b.ubar / b.ybar, zero + ("C_T",)
    elif centre == "marginal":
        if b.y == 0.0:
            raise BrickError("concentric about the marginal ray at an image (y = 0): no finite radius")
        c, zero = -b.u / b.y, zero + ("C_L",)
    elif centre is not None:
        raise BrickError(f"centre: 'chief' or 'marginal', got {centre!r}")
    else:
        c = 1.0 / _length(radius, "radius")
    surfaces = [PrescriptionSurface(radius=_radius(c), thickness=0.0, medium=after)]
    terms = fragment_terms(surfaces, b)
    rays = fragment_rays(surfaces, b)
    checks = _zeros(terms, zero)
    if b.u:
        checks.append(_equal("marginal_slope_ratio", rays[0].u_prime / b.u, 1.0))
    left = [n for n in ("C_L", "C_T") if n not in zero]
    return dict(surfaces=surfaces, beam=b, checks=checks, notes=tuple((n, _total(terms, n)) for n in left))


def _field_lens(beam: Any, medium: Any, pupil_distance: Any = "inf", shape: Any = 0.0) -> Dict[str, Any]:
    b, glass = Beam.parse(beam), _glass(medium, "medium")
    if b.medium is not None:
        raise BrickError("a field lens here stands in air: the beam's medium is air")
    if abs(b.y) > RELATIVE * max(abs(b.ybar), 1.0):
        raise BrickError(f"a field lens sits at an image: the beam's marginal height is {b.y}, not 0")
    if b.ybar == 0.0:
        raise BrickError("a field lens on the chief ray's axis crossing has nothing to bend")
    zp = _length(pupil_distance, "pupil_distance")
    ub2 = 0.0 if math.isinf(zp) else -b.ybar / zp
    phi = (b.ubar - ub2) / b.ybar
    if phi == 0.0:
        raise BrickError("the chief ray already goes where asked: the field lens would have no power")
    x = _length(shape, "shape")
    c1, c2 = thin_lens_curvatures(phi, _n(glass), x)
    surfaces = _thin_surfaces(c1, c2, glass)
    terms = fragment_terms(surfaces, b)
    rays = fragment_rays(surfaces, b)
    checks = _zeros(terms, ("S_I", "S_II", "S_III", "C_L"))
    if b.u:
        checks.append(_equal("marginal_slope_ratio", rays[-1].u_prime / b.u, 1.0))
    ub_out = rays[-1].ubar * rays[-1].n / rays[-1].n_prime - rays[-1].ybar * rays[-1].c * (
        rays[-1].n_prime - rays[-1].n) / rays[-1].n_prime
    checks.append(_equal("chief_slope_after", ub_out, ub2) if ub2 else
                  BrickCheck("chief_slope_after", ub_out, 0.0, RELATIVE * abs(b.ubar) + 1e-300))
    return dict(surfaces=surfaces, beam=b, checks=checks,
                notes=(("S_IV", _total(terms, "S_IV")), ("S_V", _total(terms, "S_V")),
                       ("focal_length", 1.0 / phi)))


# --- standing alone ---------------------------------------------------------------------------------------------

SHAPES = ("min_spherical", "zero_coma", "equiconvex", "front_plane", "back_plane")


def _thin_beam(f: float, conjugate: float, angle_deg: float = 5.0) -> Beam:
    """A beam at a thin lens, the stop at it: F/5, the conjugate factor Y from its slopes (Y = 1 at infinity)."""
    y, phi = abs(f) / 10.0, 1.0 / f
    return Beam(y, phi * y * (1.0 - conjugate) / 2.0, 0.0, math.tan(math.radians(angle_deg)))


def _thin_lens(focal_length: Any, medium: Any, shape: Any = "min_spherical", conjugate: Any = 1.0) -> Dict[str, Any]:
    f, glass = _length(focal_length, "focal_length"), _glass(medium, "medium")
    if f == 0.0 or not math.isfinite(f):
        raise BrickError("focal_length: finite and not 0")
    n, y_c = _n(glass), _length(conjugate, "conjugate")

    def shape_of(s: Any) -> float:
        if isinstance(s, str):
            table = {"min_spherical": min_spherical_shape(n, y_c), "zero_coma": zero_coma_shape(n, y_c),
                     "equiconvex": 0.0, "front_plane": -1.0, "back_plane": 1.0}
            if s not in table:
                raise BrickError(f"shape: one of {SHAPES} or a shape factor, got {s!r}")
            return table[s]
        return _length(s, "shape")

    x = shape_of(shape)
    b = _thin_beam(f, y_c)

    def made(xx: float) -> List[PrescriptionSurface]:
        return _thin_surfaces(*thin_lens_curvatures(1.0 / f, n, xx), glass)

    surfaces = made(x)
    terms = fragment_terms(surfaces, b)
    checks = [_equal("focal_length", first_order(surfaces)["focal_length"], f)]
    if shape == "zero_coma":
        checks += _zeros(terms, ("S_II",))
    if shape == "min_spherical":
        h = 1e-2
        s_plus, s_minus = (_total(fragment_terms(made(x + d), b), "S_I") for d in (h, -h))
        checks.append(BrickCheck("dS_I/dshape", (s_plus - s_minus) / (2.0 * h), 0.0, RELATIVE * _scale(terms) / h))
    lens = None
    if y_c == 1.0:
        lens = _system(_with_image(surfaces), stop=1, epd=2.0 * b.y, field_angle_deg=5.0, name=f"thin lens {shape}")
    return dict(surfaces=surfaces if lens is None else list(lens.surfaces), beam=b, checks=checks, lens=lens,
                notes=(("shape_factor", x), ("S_I", _total(terms, "S_I")), ("S_II", _total(terms, "S_II"))))


def _achromat(focal_length: Any, crown: Any, flint: Any, conjugate: Any = 1.0) -> Dict[str, Any]:
    f = _length(focal_length, "focal_length")
    g1, g2 = _glass(crown, "crown"), _glass(flint, "flint")
    if g1.v is None or g2.v is None:
        raise BrickError("an achromat needs model glasses with an Abbe number each {n, v}")
    y_c = _length(conjugate, "conjugate")
    try:
        d = cemented_doublet(_n(g1), float(g1.v), _n(g2), float(g2.v), y_c)
    except ValueError as exc:
        raise BrickError(str(exc)) from None
    c1, c2, c3, c4 = doublet_curvatures(1.0 / f, d)
    surfaces = [PrescriptionSurface(radius=_radius(c1), thickness=0.0, medium=g1),
                PrescriptionSurface(radius=_radius(0.5 * (c2 + c3)), thickness=0.0, medium=g2),
                PrescriptionSurface(radius=_radius(c4), thickness=0.0)]
    b = _thin_beam(f, y_c)
    terms = fragment_terms(surfaces, b)
    checks = [_equal("focal_length", first_order(surfaces)["focal_length"], f)] + _zeros(terms, ("C_L", "S_II"))
    lens = None
    if y_c == 1.0:
        lens = _system(_with_image(surfaces), stop=1, epd=2.0 * b.y, field_angle_deg=5.0, name="cemented achromat")
    rho = achromat_powers(1.0 / f, float(g1.v), float(g2.v))
    return dict(surfaces=surfaces if lens is None else list(lens.surfaces), beam=b, checks=checks, lens=lens,
                notes=(("crown_focal_length", 1.0 / rho[0]), ("flint_focal_length", 1.0 / rho[1]),
                       ("S_I", _total(terms, "S_I"))))


def _flattening_meniscus(radius: Any, thickness: Any, medium: Any) -> Dict[str, Any]:
    r, d, glass = _length(radius, "radius"), _positive(thickness, "thickness"), _glass(medium, "medium")
    if r == 0.0 or not math.isfinite(r):
        raise BrickError("radius: finite and not 0")
    n = _n(glass)
    surfaces = [PrescriptionSurface(radius=r, thickness=d, medium=glass), PrescriptionSurface(radius=r)]
    f = n * r * r / ((n - 1.0) ** 2 * d)
    b = Beam(abs(r) / 10.0, 0.0, 0.0, math.tan(math.radians(5.0)))
    terms = fragment_terms(surfaces, b)
    checks = _zeros(terms, ("S_IV",)) + [_equal("focal_length", first_order(surfaces)["focal_length"], f)]
    lens = _system(_with_image(surfaces), stop=1, epd=2.0 * b.y, field_angle_deg=5.0, name="flattening meniscus")
    return dict(surfaces=list(lens.surfaces), beam=b, checks=checks, lens=lens,
                notes=(("S_I", _total(terms, "S_I")), ("S_III", _total(terms, "S_III"))))


# --- first-order groups -------------------------------------------------------------------------------------------

def _groups(fa: float, fb: float, d: float, *, f_number: Any, field_angle_deg: Any, name: str) -> LensPrescription:
    surfaces = [PrescriptionSurface(thickness=d, focal_length=fa), PrescriptionSurface(focal_length=fb)]
    f = first_order(surfaces)["focal_length"]
    return _system(_with_image(surfaces), stop=1, epd=abs(f) / _positive(f_number, "f_number"),
                   field_angle_deg=_field(field_angle_deg), name=name)


def _telephoto(focal_length: Any, track: Any, long_front: bool = True, f_number: Any = 4.0,
               field_angle_deg: Any = 10.0) -> Dict[str, Any]:
    f, ttl = _positive(focal_length, "focal_length"), _positive(track, "track")
    try:
        fa, fb, d = telephoto(f, ttl, long_front=bool(long_front))
    except ValueError as exc:
        raise BrickError(str(exc)) from None
    lens = _groups(fa, fb, d, f_number=f_number, field_angle_deg=field_angle_deg, name="telephoto")
    fo = first_order(list(lens.surfaces))
    checks = [_equal("focal_length", fo["focal_length"], f), _equal("track", d + fo["back_focal_distance"], ttl)]
    return dict(surfaces=list(lens.surfaces), checks=checks, lens=lens,
                notes=(("front_focal_length", fa), ("rear_focal_length", fb), ("separation", d)))


def _retrofocus(focal_length: Any, back_focal_distance: Any, f_number: Any = 4.0,
                field_angle_deg: Any = 30.0) -> Dict[str, Any]:
    f, bfl = _positive(focal_length, "focal_length"), _positive(back_focal_distance, "back_focal_distance")
    try:
        fa, fb, d = reverse_telephoto(f, bfl)
    except ValueError as exc:
        raise BrickError(str(exc)) from None
    lens = _groups(fa, fb, d, f_number=f_number, field_angle_deg=field_angle_deg, name="retrofocus")
    fo = first_order(list(lens.surfaces))
    checks = [_equal("focal_length", fo["focal_length"], f), _equal("back_focal_distance", fo["back_focal_distance"],
                                                                     bfl)]
    return dict(surfaces=list(lens.surfaces), checks=checks, lens=lens,
                notes=(("front_focal_length", fa), ("rear_focal_length", fb), ("separation", d)))


def _petzval_group(focal_length: Any, f_number: Any = 3.0, field_angle_deg: Any = 8.0) -> Dict[str, Any]:
    f = _positive(focal_length, "focal_length")
    fa, fb, d = petzval_rule_of_thumb(f)
    lens = _groups(fa, fb, d, f_number=f_number, field_angle_deg=field_angle_deg, name="Petzval")
    fo = first_order(list(lens.surfaces))
    return dict(surfaces=list(lens.surfaces), checks=[_equal("focal_length", fo["focal_length"], f)], lens=lens,
                notes=(("front_focal_length", fa), ("rear_focal_length", fb), ("separation", d),
                       ("back_focal_distance", fo["back_focal_distance"])))


# --- whole systems ------------------------------------------------------------------------------------------------

def _rows(half: Any) -> List[PrescriptionSurface]:
    if not isinstance(half, (list, tuple)) or not half:
        raise BrickError("half: rows [radius, thickness, medium], the medium null (air) or {n, v}")
    out = []
    for i, row in enumerate(half, start=1):
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            raise BrickError(f"half row {i}: [radius, thickness, medium], got {row!r}")
        out.append(PrescriptionSurface(radius=_length(row[0], f"half row {i} radius"),
                                       thickness=_length(row[1], f"half row {i} thickness"),
                                       medium=_medium(row[2], f"half row {i} medium")))
    return out


def _symmetric_pair(half: Any, stop_space: Any, object_na: Any = 0.05, field_height: Any = None) -> Dict[str, Any]:
    front = _rows(half)
    if front[-1].medium is not None:
        raise BrickError("the half ends in air: the stop stands in air between the two halves")
    space = _positive(stop_space, "stop_space")
    k = len(front)
    front[-1] = _replace(front[-1], thickness=space)
    stop = PrescriptionSurface(thickness=space)
    before = [None] + [s.medium for s in front[:-1]]       # the medium before each front surface
    rear = []
    for j in range(k - 1, -1, -1):
        rear.append(PrescriptionSurface(radius=-front[j].radius, medium=before[j],
                                        thickness=front[j - 1].thickness if j > 0 else 0.0))
    s0 = first_order(rear)["back_focal_distance"]          # where the rear half focuses parallel light from the stop
    if not (math.isfinite(s0) and s0 > 0.0):
        raise BrickError(f"the half focuses the stop's parallel light at {s0:g} mm: no real object at 1:1")
    rear[-1] = _replace(rear[-1], thickness=s0)
    na = _positive(object_na, "object_na")
    h = s0 * math.tan(math.radians(10.0)) if field_height is None else _positive(field_height, "field_height")
    lens = LensPrescription(surfaces=tuple(front + [stop] + rear), stop=k + 1, aperture=("object_na", na),
                            wavelengths_um=LINES_UM, primary_um=LINES_UM[1], field_heights=(h,), object_distance=s0,
                            name="symmetric pair")
    terms = lens_terms(lens)
    m = first_order(list(lens.surfaces), object_distance=s0)["magnification"]
    checks = _zeros(terms, ("S_II", "S_V", "C_T")) + [_equal("magnification", m, -1.0)]
    return dict(surfaces=list(lens.surfaces), checks=checks, lens=lens,
                notes=tuple((n, _total(terms, n)) for n in ("S_I", "S_III", "S_IV", "C_L")))


def _cooke_triplet(focal_length: Any, glasses: Any, petzval: Any, ratio: Any = 1.0, f_number: Any = 5.0,
                   field_angle_deg: Any = 20.0) -> Dict[str, Any]:
    f = _positive(focal_length, "focal_length")
    if not isinstance(glasses, (list, tuple)) or len(glasses) != 3:
        raise BrickError("glasses: three model glasses {n, v}, front to back")
    media = [_glass(g, f"glass {i + 1}") for i, g in enumerate(glasses)]
    if any(m.v is None for m in media):
        raise BrickError("a triplet's colour needs each glass's Abbe number {n, v}")
    n, nu = [_n(m) for m in media], [float(m.v) for m in media]
    p = _length(petzval, "petzval")
    try:
        record = solve_triplet(n=n, nu=nu, petzval=p, ratio=_positive(ratio, "ratio"))
        bent = triplet_bendings(record, n, nu)
    except ValueError as exc:
        raise BrickError(str(exc)) from None
    surfaces: List[PrescriptionSurface] = []
    spaces = (record["t_a"] * f, record["t_b"] * f, 0.0)
    for k in range(3):
        surfaces += [PrescriptionSurface(radius=_radius(bent["front"][k] / f), thickness=0.0, medium=media[k]),
                     PrescriptionSurface(radius=_radius(bent["back"][k] / f), thickness=spaces[k])]
    lens = _system(_with_image(surfaces), stop=3, epd=f / _positive(f_number, "f_number"),
                   field_angle_deg=_field(field_angle_deg), name="Cooke triplet")
    terms = lens_terms(lens)
    fo = first_order(list(lens.surfaces))
    checks = [_equal("focal_length", fo["focal_length"], f), _equal("petzval", fo["petzval"], p / f)]
    checks += _zeros(terms, ("C_L", "C_T", "S_II", "S_III", "S_V"))
    return dict(surfaces=list(lens.surfaces), checks=checks, lens=lens,
                notes=tuple((n_, _total(terms, n_)) for n_ in ("S_I", "S_IV")) + tuple(
                    (f"focal_length_{'abc'[k]}", f / record[f"phi_{'abc'[k]}"]) for k in range(3)))


def _schmidt_camera(focal_length: Any, medium: Any, plate_thickness: Any, f_number: Any = 2.0,
                    field_angle_deg: Any = 5.0) -> Dict[str, Any]:
    f, glass = _positive(focal_length, "focal_length"), _glass(medium, "medium")
    t = _positive(plate_thickness, "plate_thickness")
    r = -2.0 * f
    a4 = schmidt_a4(_n(glass), r)
    surfaces = [PrescriptionSurface(thickness=t, medium=glass),
                PrescriptionSurface(thickness=-r, aspheric=(0.0, a4)),            # the stop, at the centre of curvature
                PrescriptionSurface(radius=r, thickness=-f, mirror=True)]
    lens = _system(surfaces, stop=2, epd=f / _positive(f_number, "f_number"), field_angle_deg=_field(field_angle_deg),
                   name="Schmidt camera")
    terms = lens_terms(lens)
    return dict(surfaces=surfaces, checks=_zeros(terms, ("S_I", "S_II", "S_III")), lens=lens,
                notes=(("a4", a4), ("S_IV", _total(terms, "S_IV"))))


def _paraboloid(focal_length: Any, f_number: Any = 8.0, field_angle_deg: Any = 0.5) -> Dict[str, Any]:
    f = _positive(focal_length, "focal_length")
    surfaces = [PrescriptionSurface(radius=-2.0 * f, thickness=-f, conic=-1.0, mirror=True)]
    lens = _system(surfaces, stop=1, epd=f / _positive(f_number, "f_number"), field_angle_deg=_field(field_angle_deg),
                   name="paraboloid")
    terms = lens_terms(lens)
    checks = _zeros(terms, ("S_I",)) + [_equal("focal_length", first_order(surfaces)["focal_length"], f)]
    return dict(surfaces=surfaces, checks=checks, lens=lens,
                notes=tuple((n, _total(terms, n)) for n in ("S_II", "S_III", "S_IV")))


def _two_mirror(form: str, focal_length: Any, magnification: Any, back_focal_distance: Any, f_number: Any = 10.0,
                field_angle_deg: Any = 0.25) -> Dict[str, Any]:
    f = _positive(focal_length, "focal_length")
    m, b = _length(magnification, "magnification"), _positive(back_focal_distance, "back_focal_distance")
    if m in (0.0, 1.0):
        raise BrickError("magnification: the secondary's, not 0 or 1 (above 1 a Cassegrain, below 0 a Gregorian)")
    big_l = (f / b - 1.0) / m
    try:
        tm = TwoMirror(f / m, m, big_l)
        k1, k2 = two_mirror_conics(str(form), m, big_l)
    except ValueError as exc:
        raise BrickError(str(exc)) from None
    if not tm.separation > 0.0:
        raise BrickError(f"these numbers put the secondary {tm.separation:g} mm from the primary: not between it and "
                         "the image")
    r1, r2 = tm.radii
    surfaces = [PrescriptionSurface(radius=r1, thickness=-tm.separation, conic=k1, mirror=True),
                PrescriptionSurface(radius=r2, thickness=tm.back, conic=k2, mirror=True)]
    lens = _system(surfaces, stop=1, epd=f / _positive(f_number, "f_number"), field_angle_deg=_field(field_angle_deg),
                   name=str(form).replace("_", "-"))
    terms = lens_terms(lens)
    zero = ("S_I", "S_II") if form == "ritchey_chretien" else ("S_I",)
    fo = first_order(surfaces)
    checks = _zeros(terms, zero) + [_equal("focal_length", fo["focal_length"], f),
                                    _equal("back_focal_distance", fo["back_focal_distance"], b)]
    left = tuple((n, _total(terms, n)) for n in ("S_I", "S_II", "S_III", "S_IV") if n not in zero)
    return dict(surfaces=surfaces, checks=checks, lens=lens,
                notes=(("conic_primary", k1), ("conic_secondary", k2), ("separation", tm.separation)) + left)


# --- the catalogue ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class BrickKind:
    """One entry of the catalogue: how a brick is made, what it guarantees, its arguments, its source."""

    name: str
    make: Callable[..., Dict[str, Any]]
    guarantees: str
    arguments: Tuple[Tuple[str, str], ...]
    source: str


_BEAM = ("beam", "the paraxial rays at the brick's first vertex: {y, u, ybar, ubar, medium}")

BRICKS: Dict[str, BrickKind] = {k.name: k for k in (
    BrickKind("concentric_surface", _concentric_surface,
              "C: its centre of curvature where the chief ray crosses the axis, so it adds no coma, astigmatism, "
              "distortion or lateral colour (S_II = S_III = S_V = C_T = 0); its spherical aberration and Petzval "
              "term remain",
              (_BEAM, ("medium", "what follows it: null (air) or {n, v}")), "Shafer's C surface"),
    BrickKind("aplanatic_surface", _aplanatic_surface,
              "A: the marginal ray's u/n the same on both sides, so it adds no spherical aberration, coma or "
              "astigmatism (S_I = S_II = S_III = 0) and multiplies the marginal slope by n'/n",
              (_BEAM, ("medium", "what follows it: null (air) or {n, v}")), "Shafer's A surface; Welford"),
    BrickKind("aplanatic_meniscus", _aplanatic_meniscus,
              "a meniscus concentric about the marginal ray's focus, then aplanatic: no spherical aberration or "
              "coma (S_I = S_II = 0), the marginal slope divided by the glass's index",
              (_BEAM, ("medium", "the meniscus's glass {n, v}"), ("thickness", "its centre thickness, mm")),
              "Kingslake; Kidger, Intermediate Optical Design"),
    BrickKind("buried_surface", _buried_surface,
              "a cemented surface between glasses of one index at d and two Abbe numbers: invisible at d (no power, "
              "S_I to S_V = 0); concentric about the chief ray it adds axial colour alone (C_T = 0), about the "
              "marginal ray lateral colour alone (C_L = 0)",
              (_BEAM, ("medium", "the glass after it {n, v}, of the beam's index"),
               ("centre", "'chief' or 'marginal': where its centre of curvature lies; or give radius"),
               ("radius", "its radius, mm, instead of centre")), "Shafer's buried surface"),
    BrickKind("field_lens", _field_lens,
              "a thin lens at an image: no spherical aberration, coma, astigmatism or axial colour (S_I = S_II = "
              "S_III = C_L = 0), the marginal ray unchanged; it sends the chief ray to the pupil asked",
              (_BEAM, ("medium", "its glass {n, v}"),
               ("pupil_distance", "where the chief ray is to cross the axis after it, mm; 'inf' telecentric"),
               ("shape", "its shape factor (c1 + c2)/(c1 - c2); 0 equiconvex")), "Sasian ch. 4; Shafer"),
    BrickKind("thin_lens", _thin_lens,
              "a thin lens of the focal length asked; 'zero_coma' adds no coma with the stop at it (S_II = 0), "
              "'min_spherical' has the least spherical aberration of any shape (dS_I/dshape = 0)",
              (("focal_length", "mm"), ("medium", "its glass {n, v}"),
               ("shape", f"one of {', '.join(SHAPES)}, or a shape factor"),
               ("conjugate", "the conjugate factor Y = (1 + m)/(1 - m); 1 for an object at infinity")),
              "Sasian Table 4.3"),
    BrickKind("achromat", _achromat,
              "a thin cemented doublet of the focal length asked with no axial colour and no coma, the stop in "
              "contact (C_L = S_II = 0); its spherical aberration is what the glasses leave",
              (("focal_length", "mm"), ("crown", "the first glass {n, v}"), ("flint", "the second glass {n, v}"),
               ("conjugate", "the conjugate factor Y; 1 for an object at infinity")), "Sasian ch. 7; Kidger ch. 8"),
    BrickKind("flattening_meniscus", _flattening_meniscus,
              "a thick meniscus of two equal radii: no Petzval sum (S_IV = 0) and a positive power "
              "n r^2 / ((n - 1)^2 d)",
              (("radius", "both radii, mm"), ("thickness", "its centre thickness, mm"), ("medium", "its glass {n, v}")),
              "Kidger ch. 9-10; Shafer"),
    BrickKind("telephoto", _telephoto,
              "two thin groups of opposite power giving the focal length asked in the total track asked",
              (("focal_length", "mm"), ("track", "first group to image, mm, below the focal length"),
               ("long_front", "the weaker groups, farther apart"), ("f_number", "for its lens"),
               ("field_angle_deg", "for its lens")), "Sasian ch. 8"),
    BrickKind("retrofocus", _retrofocus,
              "two thin groups, the negative first, giving the focal length asked with the back focal distance asked",
              (("focal_length", "mm"), ("back_focal_distance", "last group to image, mm, above the focal length"),
               ("f_number", "for its lens"), ("field_angle_deg", "for its lens")), "Sasian ch. 8"),
    BrickKind("petzval_group", _petzval_group,
              "Kidger's rule of thumb, groups of power K/2 and K a distance 1/K apart: the focal length asked",
              (("focal_length", "mm"), ("f_number", "for its lens"), ("field_angle_deg", "for its lens")),
              "Kidger section 9.1"),
    BrickKind("symmetric_pair", _symmetric_pair,
              "a half and its mirror image about the stop, at unit magnification: no coma, distortion or lateral "
              "colour (S_II = S_V = C_T = 0), the magnification -1",
              (("half", "the front half's rows [radius, thickness, medium] towards the stop"),
               ("stop_space", "from the half's last surface to the stop, mm"), ("object_na", "the object-side NA"),
               ("field_height", "the object height, mm; null: 10 degrees seen from the lens")),
              "Sasian ch. 11; Kingslake"),
    BrickKind("cooke_triplet", _cooke_triplet,
              "three thin lenses, the stop at the middle one: the focal length and Petzval sum asked, no axial or "
              "lateral colour (C_L = C_T = 0) and, by their shapes, no coma, astigmatism or distortion (S_II = "
              "S_III = S_V = 0); its spherical aberration is what the glasses leave",
              (("focal_length", "mm"), ("glasses", "three glasses {n, v}, front to back"),
               ("petzval", "the Petzval sum -sum(phi/n) at a focal length of 1"),
               ("ratio", "the second space over the first"), ("f_number", "for its lens"),
               ("field_angle_deg", "for its lens")), "Shannon section 7.1.2; Kidger section 10.1"),
    BrickKind("schmidt_camera", _schmidt_camera,
              "a spherical mirror with the stop and a fourth-order plate at its centre of curvature: no spherical "
              "aberration, coma or astigmatism (S_I = S_II = S_III = 0); the field is curved (S_IV), and the "
              "plate's colour is spherochromatism, beyond the third order",
              (("focal_length", "mm"), ("medium", "the plate's glass {n, v}"),
               ("plate_thickness", "mm"), ("f_number", "for its lens"), ("field_angle_deg", "for its lens")),
              "Sasian ch. 16"),
    BrickKind("paraboloid", _paraboloid,
              "a paraboloidal mirror, the stop at it, an object at infinity: no spherical aberration (S_I = 0)",
              (("focal_length", "mm"), ("f_number", "for its lens"), ("field_angle_deg", "for its lens")),
              "Sasian ch. 16"),
    BrickKind("two_mirror", _two_mirror,
              "a two-mirror telescope, the stop at the primary, of the focal length and back focal distance asked: "
              "no spherical aberration (S_I = 0); a Ritchey-Chretien no coma either (S_II = 0)",
              (("form", f"one of {', '.join(TWO_MIRROR_KINDS)}"), ("focal_length", "the system's, mm"),
               ("magnification", "the secondary's: above 1 a Cassegrain"),
               ("back_focal_distance", "secondary to image, mm"), ("f_number", "for its lens"),
               ("field_angle_deg", "for its lens")), "Sasian Tables 16.2, 16.3"),
)}


def brick(kind: str, **arguments: Any) -> Brick:
    """A brick of the catalogue, made and checked.

    Raises:
        BrickError: an unknown kind, an argument the kind does not take or lacks, or arguments that make no such
            brick (the reason given).
    """
    entry = BRICKS.get(kind)
    if entry is None:
        raise BrickError(f"no brick {kind!r}; the catalogue: {', '.join(BRICKS)}")
    names = [a for a, _ in entry.arguments]
    unknown = sorted(set(arguments) - set(names))
    if unknown:
        raise BrickError(f"{kind} takes {', '.join(names)}; not {', '.join(unknown)}")
    try:
        made = entry.make(**arguments)
    except TypeError as exc:
        raise BrickError(f"{kind}: {exc}") from None
    except PrescriptionError as exc:
        raise BrickError(f"{kind}: {exc}") from None
    return Brick(kind=kind, arguments={k: _json(v) for k, v in arguments.items()}, surfaces=tuple(made["surfaces"]),
                 guarantees=entry.guarantees, checks=tuple(made["checks"]), beam=made.get("beam"),
                 lens=made.get("lens"), notes=tuple((k, float(v)) for k, v in made.get("notes", ())))


def brick_catalogue() -> List[Dict[str, Any]]:
    """Each kind: its name, what it guarantees, its arguments with their meaning, its source."""
    return [{"kind": k.name, "guarantees": k.guarantees, "arguments": dict(k.arguments), "source": k.source}
            for k in BRICKS.values()]


__all__ = ["BRICKS", "Beam", "Brick", "BrickCheck", "BrickError", "BrickKind", "FORMAT", "LINES_UM", "SHAPES", "SUMS",
           "brick", "brick_catalogue", "first_order", "fragment_rays", "fragment_terms", "lens_terms"]
