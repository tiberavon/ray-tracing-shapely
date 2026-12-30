"""
Python-specific module: prescription -- one record of a lens, its surfaces and its system data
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
The lens prescription: one record an agent can be handed, saved, diffed, wired
===============================================================================
A lens is written down the way a lens-design book prints it: one row per
surface and a few numbers for the system. `LensPrescription` is that
record, with a JSON form (`to_dict`, `from_dict`) and a live form (this
dataclass). It is the port ``P-LENS-PRESCRIPTION``. It holds what the
books' listings hold and no more: no solves, no pickups, no optimiser state.

**The surfaces** (`PrescriptionSurface`), from the first after the object:

- ``radius`` (``math.inf`` a plane), ``conic``, ``aspheric`` (the even-asphere
  coefficients from r²: A₂, A₄, A₆, ...; a book's A₄ is the second);
- ``thickness``: to the next surface's vertex along the axis; the last
  surface's is the distance to the image;
- ``medium``: what follows the surface (`Medium`, None for air). A mirror
  (``mirror=True``) reflects, and its medium is the one before it, the light
  turning back in it;
- ``semi_diameter``: a clear semi-diameter that stops the rays beyond it,
  or None (unlimited);
- ``focal_length``: set for a paraxial surface (a thin lens of that focal
  length, in a first-order layout), else None;
- ``placement``: for a lens off its axis, the vertex ``(x, y, z)`` in mm and
  the tilts ``(rx, ry, rz)`` in degrees, in the global frame (Optiland's
  fixed axes). Either every surface has one, the image too, or none does.
  A placed surface's ``thickness`` is then the nominal layout it was moved
  from (0 for a listing written in placements alone).

**The system**: the stop (a surface, counted from 1), the aperture (an
entrance-pupil diameter, an image-side F-number, an object-side numerical
aperture, or the stop's diameter), the fields (``field_angles_deg`` for an
object at infinity, ``field_heights`` for one at a distance), the wavelengths
in µm with the primary and the weights, the object distance and the medium
before the first surface, and the positions of a zoom or a configuration.

**The media** (`Medium`), one of:

- a catalogue glass, ``{"glass": "N-BK7", "catalogue": "schott"}``;
- a named material from a data set, ``{"glass": "ZnSe", "reference":
  "Querry"}`` (infrared and plastic materials);
- indices a source prints, ``{"glass": "F2", "indices": [[0.4861, 1.6321],
  ...], "source": "..."}``;
- a model glass from n_d and V_d, ``{"n": 1.6, "v": 40.0}`` (Buchdahl's
  dispersion), or an index alone, ``{"n": 1.5}``;
- Sweatt's model of a diffractive surface, ``{"sweatt": 10000.0}``;
- a dispersion formula and its coefficients, ``{"glass": "J-F3", "formula": "power_series",
  "coefficients": [...], "terms": [...], "range_um": [0.39, 2.06], "source": "..."}``: ``sellmeier``
  (n² = 1 + Σ Bᵢλ²/(λ² − Cᵢ), ``coefficients`` the B, ``terms`` the C in µm²) or ``power_series``
  (n² = Σ aᵢλ^eᵢ, ``terms`` the integer exponents). The wavelength is in air, in µm, and the index is
  relative to air, as a glass catalogue prints them (`formula_index`).

**The format.** ``lens_prescription/1`` is written for a record that needs nothing newer.
``lens_prescription/2`` adds the formula medium and the record's ``citation`` (where the lens came from: a
patent, a collection entry), and is written only for a record that uses one of them. Both are read.

The record is made without Optiland: from a book's rows (`from_rows`), a
zoom listing (`from_listing`), a mirror system (`from_mirror_system`) or a
decentred SIGMA listing (`from_decentred`). The bridge turns it into an
Optiland ``Optic`` and reads one back.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

#: The JSON form's format tag for a record that needs nothing newer; a later format changes the number.
FORMAT = "lens_prescription/1"

#: The format with the formula medium and the citation, written only for a record that uses one of them.
FORMAT_2 = "lens_prescription/2"

#: The formats read.
FORMATS: Tuple[str, ...] = (FORMAT, FORMAT_2)

#: The dispersion formulas a medium may carry (`formula_index`).
FORMULAS: Tuple[str, ...] = ("sellmeier", "power_series")

#: The aperture's kinds: entrance-pupil diameter (mm), image-side F-number, object-side NA, stop diameter (mm).
APERTURE_KINDS: Tuple[str, ...] = ("epd", "image_f_number", "object_na", "stop_diameter")


class PrescriptionError(ValueError):
    """A record that does not describe a lens, with the reason."""


def _num(x: float) -> Any:
    # JSON has no infinity: a plane's radius and an object at infinity are written "inf".
    x = float(x)
    return "inf" if math.isinf(x) and x > 0 else ("-inf" if math.isinf(x) else x)


def _unnum(x: Any) -> float:
    return float(x)


def formula_index(formula: str, coefficients: Sequence[float], terms: Sequence[float], wavelength_um: float) -> float:
    """The index a dispersion formula gives at a wavelength in air, in µm, relative to air.

    ``sellmeier``: n² = 1 + Σ Bᵢλ²/(λ² − Cᵢ), the B in ``coefficients``, the C (µm²) in ``terms``.
    ``power_series``: n² = Σ aᵢλ^eᵢ, the a in ``coefficients``, the integer exponents e in ``terms``
    (the Schott formula is exponents 0, 2, −2, −4, −6, −8).

    Raises:
        PrescriptionError: a formula not in `FORMULAS`, coefficients and terms of different lengths, or a
            wavelength where the formula gives no real index.
    """
    if formula not in FORMULAS:
        raise PrescriptionError(f"a formula is one of {FORMULAS}, got {formula!r}")
    if len(coefficients) != len(terms) or not coefficients:
        raise PrescriptionError("a formula has one term per coefficient")
    w2 = float(wavelength_um) ** 2
    if formula == "sellmeier":
        n2 = 1.0 + sum(float(b) * w2 / (w2 - float(c)) for b, c in zip(coefficients, terms))
    else:
        n2 = sum(float(a) * float(wavelength_um) ** int(e) for a, e in zip(coefficients, terms))
    if not (n2 > 0.0 and math.isfinite(n2)):
        raise PrescriptionError(f"the {formula} formula gives no index at {wavelength_um} um")
    return math.sqrt(n2)


@dataclass(frozen=True)
class Medium:
    """What a surface is followed by, other than air (see the module docstring for the forms)."""

    glass: Optional[str] = None
    catalogue: Optional[str] = None
    reference: Optional[str] = None
    indices: Tuple[Tuple[float, float], ...] = ()
    source: Optional[str] = None
    n: Optional[float] = None
    v: Optional[float] = None
    sweatt: Optional[float] = None
    formula: Optional[str] = None
    coefficients: Tuple[float, ...] = ()
    terms: Tuple[float, ...] = ()
    range_um: Optional[Tuple[float, float]] = None

    def __post_init__(self) -> None:
        kind = self.kind  # raises if no form fits
        if kind == "formula":
            if self.formula not in FORMULAS:
                raise PrescriptionError(f"a formula is one of {FORMULAS}, got {self.formula!r}")
            if not self.coefficients or len(self.coefficients) != len(self.terms):
                raise PrescriptionError("a formula has one term per coefficient")
            if self.formula == "power_series" and any(float(e) != int(e) for e in self.terms):
                raise PrescriptionError("a power series has integer exponents")
            if self.range_um is not None and not 0.0 < self.range_um[0] < self.range_um[1]:
                raise PrescriptionError(f"a formula's range is (low, high) in um, got {self.range_um}")
        elif self.coefficients or self.terms or self.range_um is not None:
            raise PrescriptionError("coefficients, terms and a range belong to a formula")
        if kind == "printed" and (len(self.indices) < 2 or not self.source):
            raise PrescriptionError(f"{self.glass}: printed indices need two wavelengths at least and a source")
        if self.n is not None and not (self.n >= 1.0 and math.isfinite(self.n)):
            raise PrescriptionError(f"an index is finite and at least 1, got {self.n}")

    @property
    def kind(self) -> str:
        """``catalogue``, ``reference``, ``printed``, ``model`` (n and V), ``index`` (n alone), ``sweatt`` or
        ``formula``."""
        named = self.glass is not None
        if self.formula is not None:
            if self.catalogue or self.reference or self.indices or self.n is not None or self.v is not None \
                    or self.sweatt is not None:
                raise PrescriptionError(f"a formula medium is its formula alone, with a name and a source; got {self!r}")
            return "formula"
        if named and self.catalogue and not (self.reference or self.indices or self.n or self.sweatt):
            return "catalogue"
        if named and self.reference and not (self.catalogue or self.indices or self.n or self.sweatt):
            return "reference"
        if named and self.indices and not (self.catalogue or self.reference or self.n or self.sweatt):
            return "printed"
        if not named and self.n is not None and self.sweatt is None and not self.indices:
            return "model" if self.v is not None else "index"
        if not named and self.sweatt is not None and self.n is None and self.v is None:
            return "sweatt"
        raise PrescriptionError(f"a medium is one of a catalogue glass, a named material and its reference, printed "
                                f"indices, n (and V), Sweatt's k, or a formula; got {self!r}")

    def to_dict(self) -> Dict[str, Any]:
        k = self.kind
        if k == "catalogue":
            return {"glass": self.glass, "catalogue": self.catalogue}
        if k == "reference":
            return {"glass": self.glass, "reference": self.reference}
        if k == "printed":
            return {"glass": self.glass, "indices": [[w, n] for w, n in self.indices], "source": self.source}
        if k == "sweatt":
            return {"sweatt": self.sweatt}
        if k == "formula":
            out: Dict[str, Any] = {"formula": self.formula, "coefficients": [float(c) for c in self.coefficients],
                                   "terms": [float(t) for t in self.terms]}
            if self.glass is not None:
                out["glass"] = self.glass
            if self.range_um is not None:
                out["range_um"] = [float(x) for x in self.range_um]
            if self.source:
                out["source"] = self.source
            return out
        return {"n": self.n} if self.v is None else {"n": self.n, "v": self.v}

    def index_at(self, wavelength_um: float) -> float:
        """A formula medium's index at a wavelength in air, in µm (`formula_index`).

        Raises:
            PrescriptionError: a medium that is not a formula, and as `formula_index`.
        """
        if self.kind != "formula":
            raise PrescriptionError(f"index_at needs a formula medium, got {self}")
        return formula_index(str(self.formula), self.coefficients, self.terms, wavelength_um)

    @classmethod
    def parse(cls, value: Any) -> Optional["Medium"]:
        """A medium from its JSON form, a ``(glass, catalogue)`` pair, or itself; None (air) from None or ``"air"``."""
        if value is None or value == "air":
            return None
        if isinstance(value, Medium):
            return value
        if isinstance(value, (tuple, list)) and len(value) == 2 and all(isinstance(x, str) for x in value):
            return cls(glass=value[0], catalogue=value[1])
        if isinstance(value, Mapping):
            unknown = set(value) - {"glass", "catalogue", "reference", "indices", "source", "n", "v", "sweatt",
                                    "formula", "coefficients", "terms", "range_um"}
            if unknown:
                raise PrescriptionError(f"a medium has no {sorted(unknown)}")
            kw = dict(value)
            if "indices" in kw:
                kw["indices"] = tuple((float(w), float(n)) for w, n in kw["indices"])
            for key in ("coefficients", "terms"):
                if key in kw:
                    kw[key] = tuple(float(x) for x in kw[key])
            if kw.get("range_um") is not None:
                lo, hi = kw["range_um"]
                kw["range_um"] = (float(lo), float(hi))
            for key in ("n", "v", "sweatt"):
                if kw.get(key) is not None:
                    kw[key] = float(kw[key])
            return cls(**kw)
        if isinstance(value, str):
            raise PrescriptionError(f"name the glass with its catalogue, ({value!r}, 'schott'): a bare name is not "
                                    "one glass")
        raise PrescriptionError(f"not a medium: {value!r}")

    def __str__(self) -> str:
        k = self.kind
        if k in ("catalogue", "reference"):
            return f"{self.glass} ({self.catalogue or self.reference})"
        if k == "printed":
            return f"{self.glass} (printed)"
        if k == "sweatt":
            return f"Sweatt k={self.sweatt:g}"
        if k == "formula":
            return f"{self.glass or 'glass'} ({self.formula})"
        return f"n={self.n:g}" + (f" V={self.v:g}" if self.v is not None else "")


@dataclass(frozen=True)
class PrescriptionSurface:
    """One surface of a `LensPrescription` (see the module docstring)."""

    radius: float = math.inf
    thickness: float = 0.0
    medium: Optional[Medium] = None
    conic: float = 0.0
    aspheric: Tuple[float, ...] = ()
    mirror: bool = False
    semi_diameter: Optional[float] = None
    focal_length: Optional[float] = None
    placement: Optional[Tuple[float, float, float, float, float, float]] = None

    def __post_init__(self) -> None:
        if self.radius == 0.0:
            raise PrescriptionError("a radius of 0; a plane's radius is inf")
        if self.semi_diameter is not None and not self.semi_diameter > 0.0:
            raise PrescriptionError(f"a semi-diameter is positive, got {self.semi_diameter}")
        if self.focal_length is not None and (self.focal_length == 0.0 or self.mirror or self.aspheric
                                              or self.conic or not math.isinf(self.radius)):
            raise PrescriptionError("a paraxial surface has a nonzero focal length and no radius, conic, asphere "
                                    "or mirror")
        if self.placement is not None and len(self.placement) != 6:
            raise PrescriptionError("a placement is (x, y, z, rx, ry, rz)")

    @property
    def curvature(self) -> float:
        return 0.0 if math.isinf(self.radius) else 1.0 / self.radius

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"radius": _num(self.radius), "thickness": float(self.thickness),
                               "medium": None if self.medium is None else self.medium.to_dict()}
        if self.conic:
            out["conic"] = float(self.conic)
        if self.aspheric:
            out["aspheric"] = [float(a) for a in self.aspheric]
        if self.mirror:
            out["mirror"] = True
        if self.semi_diameter is not None:
            out["semi_diameter"] = float(self.semi_diameter)
        if self.focal_length is not None:
            out["focal_length"] = float(self.focal_length)
        if self.placement is not None:
            out["placement"] = [float(x) for x in self.placement]
        return out

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "PrescriptionSurface":
        unknown = set(d) - {"radius", "thickness", "medium", "conic", "aspheric", "mirror", "semi_diameter",
                            "focal_length", "placement"}
        if unknown:
            raise PrescriptionError(f"a surface has no {sorted(unknown)}")
        return cls(radius=_unnum(d.get("radius", "inf")), thickness=float(d.get("thickness", 0.0)),
                   medium=Medium.parse(d.get("medium")), conic=float(d.get("conic", 0.0)),
                   aspheric=tuple(float(a) for a in d.get("aspheric", ())), mirror=bool(d.get("mirror", False)),
                   semi_diameter=None if d.get("semi_diameter") is None else float(d["semi_diameter"]),
                   focal_length=None if d.get("focal_length") is None else float(d["focal_length"]),
                   placement=None if d.get("placement") is None else tuple(float(x) for x in d["placement"]))


@dataclass(frozen=True)
class PrescriptionPosition:
    """A zoom position or a configuration: the spaces it sets, as ``(surface, thickness)`` pairs (surface 0: the
    object distance), and a label."""

    spaces: Tuple[Tuple[int, float], ...]
    label: str = ""

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"spaces": [[int(s), _num(t)] for s, t in self.spaces]}
        if self.label:
            out["label"] = self.label
        return out

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "PrescriptionPosition":
        return cls(tuple((int(s), _unnum(t)) for s, t in d["spaces"]), str(d.get("label", "")))


@dataclass(frozen=True)
class LensPrescription:
    """A lens: its surfaces and its system data (the port ``P-LENS-PRESCRIPTION``; see the module docstring).

    Raises:
        PrescriptionError: no surfaces, a stop outside them, an aperture of an unknown kind or not positive, fields
            of the wrong kind for the object's distance, a primary wavelength not listed, weights not one per field
            or wavelength, a placement on some surfaces only, a mirror whose medium is not the one before it, or a
            position setting a space the lens does not have.
    """

    surfaces: Tuple[PrescriptionSurface, ...]
    stop: int
    aperture: Tuple[str, float]
    wavelengths_um: Tuple[float, ...]
    primary_um: float
    field_angles_deg: Tuple[float, ...] = ()
    field_heights: Tuple[float, ...] = ()
    object_distance: float = math.inf
    object_medium: Optional[Medium] = None
    image: Optional[PrescriptionSurface] = None
    field_weights: Tuple[float, ...] = ()
    vignetting: Tuple[Tuple[float, float], ...] = ()
    wavelength_weights: Tuple[float, ...] = ()
    positions: Tuple[PrescriptionPosition, ...] = ()
    name: str = ""
    citation: Optional[str] = None

    def __post_init__(self) -> None:
        n = len(self.surfaces)
        if n == 0:
            raise PrescriptionError("a prescription needs at least one surface")
        if not 1 <= self.stop <= n:
            raise PrescriptionError(f"the stop is surface {self.stop}, outside 1..{n}")
        kind, value = self.aperture
        if kind not in APERTURE_KINDS or not float(value) > 0.0:
            raise PrescriptionError(f"the aperture is one of {APERTURE_KINDS} with a positive value, got "
                                    f"{self.aperture!r}")
        if not self.wavelengths_um or not any(abs(w - self.primary_um) <= 1e-12 for w in self.wavelengths_um):
            raise PrescriptionError(f"the primary wavelength {self.primary_um} um is not one of {self.wavelengths_um}")
        finite = math.isfinite(self.object_distance)
        if finite and (self.field_angles_deg or not self.field_heights):
            raise PrescriptionError("an object at a finite distance takes field_heights, not field_angles_deg")
        if not finite and (self.field_heights or not self.field_angles_deg):
            raise PrescriptionError("an object at infinity takes field_angles_deg, not field_heights")
        count = len(self.fields)
        for what, seq in (("field_weights", self.field_weights), ("vignetting", self.vignetting)):
            if seq and len(seq) != count:
                raise PrescriptionError(f"{what}: one per field ({count}), got {len(seq)}")
        if self.wavelength_weights and len(self.wavelength_weights) != len(self.wavelengths_um):
            raise PrescriptionError("wavelength_weights: one per wavelength")
        placed = [s.placement is not None for s in self.surfaces]
        if any(placed) and not (all(placed) and self.image is not None and self.image.placement is not None):
            raise PrescriptionError("a placement on every surface and on the image, or on none")
        if not any(placed) and self.image is not None and self.image.placement is not None:
            raise PrescriptionError("an image placed on a lens whose surfaces are not")
        before = self.object_medium
        for i, s in enumerate(self.surfaces, start=1):
            if s.mirror and s.medium != before:
                raise PrescriptionError(f"surface {i} is a mirror: its medium is the one before it ({before}), "
                                        f"got {s.medium}")
            before = s.medium
        for p in self.positions:
            for s, _ in p.spaces:
                if not 0 <= s <= n:
                    raise PrescriptionError(f"a position sets space {s}, outside 0..{n}")

    # --- views ------------------------------------------------------------------------------------------------

    @property
    def fields(self) -> Tuple[float, ...]:
        """The field values, angles (degrees) or heights (mm), whichever the object's distance takes."""
        return self.field_angles_deg or self.field_heights

    @property
    def format(self) -> str:
        """The format its JSON form is written in: `FORMAT_2` when it has a citation or a formula medium, else
        `FORMAT`."""
        media = [self.object_medium] + [s.medium for s in self.surfaces] + \
            ([self.image.medium] if self.image is not None else [])
        if self.citation or any(m is not None and m.kind == "formula" for m in media):
            return FORMAT_2
        return FORMAT

    @property
    def placed(self) -> bool:
        """Whether the surfaces carry placements (a lens off its axis)."""
        return self.surfaces[0].placement is not None

    def at(self, position: int) -> "LensPrescription":
        """The lens at a position: its spaces set, and no positions left.

        A position that brings the object from infinity to a distance (or back) keeps the field values and reads
        them as heights (or angles), as a book's listing does.

        Raises:
            PrescriptionError: a position the lens does not have.
        """
        if not 0 <= position < len(self.positions):
            raise PrescriptionError(f"the lens has positions 0..{len(self.positions) - 1}, got {position}")
        surfaces = list(self.surfaces)
        s0 = self.object_distance
        for s, t in self.positions[position].spaces:
            if s == 0:
                s0 = t
            else:
                surfaces[s - 1] = replace(surfaces[s - 1], thickness=float(t))
        angles, heights = self.field_angles_deg, self.field_heights
        if math.isfinite(s0) != math.isfinite(self.object_distance):
            angles, heights = heights, angles     # the same values, read as the object's distance takes them
        return replace(self, surfaces=tuple(surfaces), object_distance=s0, field_angles_deg=angles,
                       field_heights=heights, positions=())

    def rows(self) -> List[Tuple[Any, ...]]:
        """The surfaces as a book's rows: ``(radius, thickness, medium)`` with a medium as ``(glass, catalogue)``,
        None (air) or ``"mirror"``, and the conic and aspheric terms from h⁴ appended where set
        (``imaging.prescription_optic`` and ``lens_miniature.aspheric_optic`` take these).

        Raises:
            PrescriptionError: a surface rows cannot hold (a medium other than a catalogue glass, an r² term,
                a semi-diameter, a paraxial surface or a placement).
        """
        out: List[Tuple[Any, ...]] = []
        for i, s in enumerate(self.surfaces, start=1):
            if s.placement is not None or s.focal_length is not None or s.semi_diameter is not None:
                raise PrescriptionError(f"surface {i}: rows hold no placement, paraxial surface or semi-diameter")
            if s.medium is not None and s.medium.kind != "catalogue" and not s.mirror:
                raise PrescriptionError(f"surface {i}: rows name a catalogue glass, got {s.medium}")
            if s.aspheric and s.aspheric[0]:
                raise PrescriptionError(f"surface {i}: rows hold aspheric terms from h⁴, this one has an r² term")
            medium: Any = "mirror" if s.mirror else (None if s.medium is None else (s.medium.glass,
                                                                                     s.medium.catalogue))
            row: Tuple[Any, ...] = (s.radius, s.thickness, medium)
            if s.aspheric[1:]:
                row = row + (s.conic, tuple(s.aspheric[1:]))
            elif s.conic:
                row = row + (s.conic,)
            out.append(row)
        return out

    # --- JSON ---------------------------------------------------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        """The JSON form: ``format``, ``surfaces``, ``stop``, ``aperture``, the fields and wavelengths, and the
        optional keys where they are set."""
        kind, value = self.aperture
        out: Dict[str, Any] = {"format": self.format, "surfaces": [s.to_dict() for s in self.surfaces], "stop": self.stop,
                               "aperture": {"kind": kind, "value": float(value)},
                               "wavelengths_um": [float(w) for w in self.wavelengths_um],
                               "primary_um": float(self.primary_um), "object_distance": _num(self.object_distance)}
        if self.field_angles_deg:
            out["field_angles_deg"] = [float(f) for f in self.field_angles_deg]
        if self.field_heights:
            out["field_heights"] = [float(f) for f in self.field_heights]
        if self.name:
            out["name"] = self.name
        if self.object_medium is not None:
            out["object_medium"] = self.object_medium.to_dict()
        if self.image is not None:
            out["image"] = self.image.to_dict()
        if self.field_weights:
            out["field_weights"] = [float(w) for w in self.field_weights]
        if self.vignetting:
            out["vignetting"] = [[float(a), float(b)] for a, b in self.vignetting]
        if self.wavelength_weights:
            out["wavelength_weights"] = [float(w) for w in self.wavelength_weights]
        if self.positions:
            out["positions"] = [p.to_dict() for p in self.positions]
        if self.citation:
            out["citation"] = self.citation
        return out

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "LensPrescription":
        """The record from its JSON form.

        Raises:
            PrescriptionError: another format, an unknown key, or a record that does not describe a lens.
        """
        if d.get("format") not in FORMATS:
            raise PrescriptionError(f"not a {' or '.join(FORMATS)} record (format {d.get('format')!r})")
        unknown = set(d) - {"format", "surfaces", "stop", "aperture", "wavelengths_um", "primary_um", "object_distance",
                            "field_angles_deg", "field_heights", "name", "object_medium", "image", "field_weights",
                            "vignetting", "wavelength_weights", "positions", "citation"}
        if unknown:
            raise PrescriptionError(f"a prescription has no {sorted(unknown)}")
        try:
            ap = d["aperture"]
            return cls(surfaces=tuple(PrescriptionSurface.from_dict(s) for s in d["surfaces"]), stop=int(d["stop"]),
                       aperture=(str(ap["kind"]), float(ap["value"])),
                       wavelengths_um=tuple(float(w) for w in d["wavelengths_um"]), primary_um=float(d["primary_um"]),
                       field_angles_deg=tuple(float(f) for f in d.get("field_angles_deg", ())),
                       field_heights=tuple(float(f) for f in d.get("field_heights", ())),
                       object_distance=_unnum(d.get("object_distance", "inf")),
                       object_medium=Medium.parse(d.get("object_medium")),
                       image=None if d.get("image") is None else PrescriptionSurface.from_dict(d["image"]),
                       field_weights=tuple(float(w) for w in d.get("field_weights", ())),
                       vignetting=tuple((float(a), float(b)) for a, b in d.get("vignetting", ())),
                       wavelength_weights=tuple(float(w) for w in d.get("wavelength_weights", ())),
                       positions=tuple(PrescriptionPosition.from_dict(p) for p in d.get("positions", ())),
                       name=str(d.get("name", "")),
                       citation=None if d.get("citation") is None else str(d["citation"]))
        except (KeyError, TypeError) as exc:
            raise PrescriptionError(f"a prescription is missing or misreads {exc}") from None

    # --- from what the books print ------------------------------------------------------------------------------

    @classmethod
    def from_rows(cls, rows: Sequence[Tuple[Any, ...]], *, aperture: Tuple[str, float],
                  wavelengths_um: Sequence[float], primary_um: Optional[float] = None, stop: int = 1,
                  field_angles_deg: Sequence[float] = (), field_heights: Sequence[float] = (),
                  object_distance: float = math.inf, name: str = "") -> "LensPrescription":
        """A record from a book's rows, ``(radius, thickness, medium[, conic[, a4 or (a4, a6, ...)]])``.

        A medium is None (air), ``(glass, catalogue)``, ``"mirror"`` or a `Medium` (or its JSON form). The
        aspheric terms are from h⁴, as ``lens_miniature.aspheric_optic`` takes them. The primary wavelength is the
        middle one when omitted, as ``imaging.prescription_optic`` takes it.

        Raises:
            PrescriptionError: a row of the wrong length, and as `LensPrescription`.
        """
        waves = tuple(float(w) for w in wavelengths_um)
        if not waves:
            raise PrescriptionError("give at least one wavelength")
        primary = waves[len(waves) // 2] if primary_um is None else float(primary_um)
        surfaces: List[PrescriptionSurface] = []
        before: Optional[Medium] = None
        for i, row in enumerate(rows, start=1):
            if not 3 <= len(row) <= 5:
                raise PrescriptionError(f"row {i} is (radius, thickness, medium[, conic[, aspheric terms]]), "
                                        f"got {row!r}")
            mirror = isinstance(row[2], str) and row[2] == "mirror"
            medium = before if mirror else Medium.parse(row[2])
            conic = float(row[3]) if len(row) >= 4 and row[3] is not None else 0.0
            aspheric: Tuple[float, ...] = ()
            if len(row) == 5 and row[4] is not None:
                terms = [float(row[4])] if isinstance(row[4], (int, float)) else [float(a) for a in row[4]]
                if any(terms):
                    aspheric = (0.0, *terms)
            surfaces.append(PrescriptionSurface(radius=float(row[0]), thickness=float(row[1]), medium=medium,
                                                conic=conic, aspheric=aspheric, mirror=mirror))
            before = medium
        return cls(surfaces=tuple(surfaces), stop=int(stop), aperture=(aperture[0], float(aperture[1])),
                   wavelengths_um=waves, primary_um=primary, field_angles_deg=tuple(float(f) for f in field_angles_deg),
                   field_heights=tuple(float(f) for f in field_heights), object_distance=float(object_distance),
                   name=name)

    @classmethod
    def from_listing(cls, listing: Any, *, field_angles_deg: Sequence[float] = (),
                     field_heights: Sequence[float] = (), wavelengths_um: Sequence[float] = (0.5876, 0.6563, 0.4861),
                     epd: Optional[float] = None) -> "LensPrescription":
        """A record from a `zoom.ZoomListing`, every position kept (`at` picks one); the media as the bridge's
        ``lens_zoom.listing_optic`` makes them (a model glass where V is given, an index alone where it is not).

        Args:
            field_angles_deg: for an object at infinity (default: on axis only).
            field_heights: object heights, for an object at a distance (default: on axis only).
            wavelengths_um: the first is the primary.
            epd: the entrance pupil's diameter; without it the stop's clear radius sets the aperture.

        Raises:
            PrescriptionError: neither ``epd`` nor a clear radius for the stop.
        """
        if epd is None and not listing.clear:
            raise PrescriptionError("give epd, or clear radii for the stop to set the aperture")
        surfaces = []
        for i, (r, n) in enumerate(zip(listing.radii, listing.indices), start=1):
            v = float(listing.abbe[i - 1]) if listing.abbe else 0.0
            medium = (Medium(n=float(n), v=v) if v else Medium(n=float(n))) if (float(n) != 1.0 or v) else None
            asph = listing.aspherics.get(i)
            surfaces.append(PrescriptionSurface(radius=float(r), thickness=float(listing.thicknesses[i - 1]),
                                                medium=medium, conic=float(listing.conics.get(i, 0.0)),
                                                aspheric=(0.0, *(float(a) for a in asph)) if asph else ()))
        positions = tuple(PrescriptionPosition(tuple((int(s), float(t)) for s, t in sorted(p.spaces.items())),
                                               label="" if p.efl is None else f"efl {p.efl:g}")
                          for p in listing.positions)
        finite = math.isfinite(listing.object_distance)
        fields_given = tuple(float(f) for f in (field_heights if finite else field_angles_deg)) or (0.0,)
        aperture = ("epd", float(epd)) if epd is not None else ("stop_diameter",
                                                                2.0 * float(listing.clear[listing.stop - 1]))
        waves = tuple(float(w) for w in wavelengths_um)
        obj = None if float(listing.object_index) == 1.0 else Medium(n=float(listing.object_index))
        return cls(surfaces=tuple(surfaces), stop=int(listing.stop), aperture=aperture, wavelengths_um=waves,
                   primary_um=waves[0], field_angles_deg=() if finite else fields_given,
                   field_heights=fields_given if finite else (),
                   object_distance=float(listing.object_distance), object_medium=obj, positions=positions,
                   name=str(listing.name))

    @classmethod
    def from_mirror_system(cls, system: Any, *, epd: Optional[float] = None, field_angles_deg: Sequence[float] = (0.0,),
                           field_heights: Sequence[float] = (), object_na: Optional[float] = None,
                           wavelength_um: float = 0.55) -> "LensPrescription":
        """A record from a `mirrors.MirrorSystem`: each mirror with its conic and A₄, the stop, the image at the
        system's image distance (as the bridge's ``lens_mirrors.mirror_optic`` builds it).

        Raises:
            PrescriptionError: an object at infinity without ``epd``, or one at a distance without ``object_na``
                and ``field_heights``.
        """
        finite = math.isfinite(system.object_distance)
        if finite and (object_na is None or not field_heights):
            raise PrescriptionError("an object at a finite distance takes object_na and field_heights")
        if not finite and epd is None:
            raise PrescriptionError("an object at infinity takes epd and field_angles_deg")
        k = len(system.radii)
        gaps = list(system.thicknesses) + [system.image_distance]
        a4 = list(system.a4) or [0.0] * k
        surfaces = tuple(PrescriptionSurface(radius=float(system.radii[i]), thickness=float(gaps[i]), mirror=True,
                                             conic=float(system.conics[i]),
                                             aspheric=(0.0, float(a4[i])) if a4[i] else ()) for i in range(k))
        return cls(surfaces=surfaces, stop=int(system.stop) + 1,
                   aperture=("object_na", float(object_na)) if finite else ("epd", float(epd)),
                   wavelengths_um=(float(wavelength_um),), primary_um=float(wavelength_um),
                   field_angles_deg=() if finite else tuple(float(a) for a in field_angles_deg),
                   field_heights=tuple(float(h) for h in field_heights) if finite else (),
                   object_distance=float(system.object_distance))

    @classmethod
    def from_decentred(cls, surfaces: Sequence[Any], *, epd: float, stop: int = 1,
                       wavelengths_um: Sequence[float] = (0.5876,), field_angles_deg: Sequence[float] = (0.0,),
                       keep_dummies: bool = False) -> "LensPrescription":
        """A record from a decentred SIGMA listing (`decentred.DecentredSurface`), every surface placed in the
        global frame and the last one the image, as the bridge's ``lens_decentred.decentred_optic`` builds it
        (the planes that only re-point the axis left out unless ``keep_dummies``).

        Raises:
            PrescriptionError: fewer than two surfaces, or a stop outside the listing.
        """
        from .decentred import fixed_axis_angles, surface_frames  # noqa: PLC0415
        if len(surfaces) < 2:
            raise PrescriptionError("a listing needs a surface and an image surface")
        if not 1 <= stop <= len(surfaces):
            raise PrescriptionError(f"the stop is surface {stop}, outside 1..{len(surfaces)}")
        frames = surface_frames(surfaces)
        out: List[PrescriptionSurface] = []
        new_stop = 0
        for i, (s, f) in enumerate(zip(surfaces, frames)):
            if not keep_dummies and _dummy(surfaces, i, stop):
                continue
            rx, ry, rz = (math.degrees(a) for a in fixed_axis_angles(f.rotation))
            medium: Optional[Medium] = None
            if s.mirror:
                medium = _decentred_medium(s)
            elif i < len(surfaces) - 1:
                medium = _decentred_medium(surfaces[i + 1])
            out.append(PrescriptionSurface(radius=math.inf if s.curvature == 0.0 else 1.0 / s.curvature,
                                           medium=medium, conic=float(s.conic), mirror=bool(s.mirror),
                                           placement=(float(f.vertex[0]), float(f.vertex[1]), float(f.vertex[2]),
                                                      rx, ry, rz)))
            if i + 1 == stop:
                new_stop = len(out)
        waves = tuple(float(w) for w in wavelengths_um)
        return cls(surfaces=tuple(out[:-1]), image=out[-1], stop=new_stop, aperture=("epd", float(epd)),
                   wavelengths_um=waves, primary_um=waves[0], field_angles_deg=tuple(float(a) for a in field_angles_deg))


def _dummy(surfaces: Sequence[Any], i: int, stop: int) -> bool:
    # A plane that only re-points the axis: no power, no mirror, the same index on both sides, not the stop.
    s = surfaces[i]
    last = i == len(surfaces) - 1
    after = surfaces[i + 1].index if not last else s.index
    return (s.curvature == 0.0 and not s.mirror and not last and i + 1 != stop and float(after) == float(s.index)
            and s.conic == 0.0)


def _decentred_medium(s: Any) -> Optional[Medium]:
    # The medium before a decentred surface: its index, and a model glass where its dispersion is given.
    n = float(s.index)
    if s.dispersion:
        return Medium(n=n, v=(n - 1.0) / float(s.dispersion))
    return None if n == 1.0 else Medium(n=n)


__all__ = ["APERTURE_KINDS", "FORMAT", "FORMAT_2", "FORMATS", "FORMULAS", "LensPrescription", "Medium", "PrescriptionError", "PrescriptionPosition",
           "PrescriptionSurface", "formula_index"]
