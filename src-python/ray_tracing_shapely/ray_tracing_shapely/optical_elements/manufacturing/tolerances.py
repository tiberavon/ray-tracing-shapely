"""
Python-specific module: tolerances -- the standard tolerances of moulded optics (Schaub Tables 4.2 and 5.5), each with how it perturbs a design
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
TOLERANCES -- what a moulder delivers, and what each tolerance does to an optic
===============================================================================
Schaub et al., Molded Optics: Design and Manufacture, Table 4.2 ("Standard
Tolerances for Injection Molded Plastic Optics (Tighter Tolerances
Achievable)"), Table 5.5 ("Typical Tolerances for a Precision Glass Molded
Lens") and sections 4.3.5 and 4.4.1; Pfeffer's Table 2.3 and Mäkinen's Table 8.5
(Handbook of Plastic Optics).

**The tables as printed.** `MOLDED_STANDARD` is Table 4.2 (fringes at
632.8 nm). `MOLDED_GLASS` is Table 5.5, in its three grades: commercial,
precision and manufacturing limits. Each entry keeps its cell's text. Table
4.2 has a surface radial decenter, not an element tilt: Schaub notes that
moulded surfaces are rarely tilted, because the inserts are diamond turned.

**Each entry names its perturbation modes** (`MODES`), the way a tolerance
analysis applies it to a design. Schaub's section 4.4.1 adds one that
per-surface analyses miss: both radii of an element changing together. A
part released early "springs" that way, and uniform shrinkage does the same.
The two surfaces then partly compensate, so the radius tolerance carries
both ``each_face_scale`` and ``both_faces_scale``.

**Two more tables, which disagree with Schaub's.** `PLASTIC_GRADES` is
Pfeffer's Table 2.3 in its four grades (low cost, commercial, state of the
art, extremely tight; sources of 1995-2003): a commercial radius is ±2-3 %,
where Schaub's standard is ±0.5 %. A span such as ±2-3 is kept as printed
(``plus_minus_range``), and `Tolerance.limit` gives its loose or tight end.
`MOULDED_PRISM_SETS` is Mäkinen's Table 8.5, three sets for one moulded
prism, whose radius is absolute (µm). Each is kept with its source; nothing
reconciles them. `GLASS_LENS_GRADES` is Sasián's Table 10.1 (Introduction to
Lens Design): ground and polished glass lenses in four grades, from low
precision to a special process. `FABRICATION_GRADES` is Shannon's Table 6.2
(The Art and Science of Optical Design): commercial, precision and high
precision, with the material (index, V-number, homogeneity) and the element's
decenter and tilt beside the surfaces.

**Distributions.** Replicated parts are not uniformly distributed, and
Schaub recommends trying several distributions, "including endpoint and
parabolic" (section 4.3.5). `RECOMMENDED_DISTRIBUTIONS` names them as
Optiland's tolerancing does (``end_point``, ``parabolic``); `draw` draws from
any of the four as Optiland does.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .sourced import ManufacturingError

#: How a tolerance perturbs a design, for the tolerance analysis.
MODES: Dict[str, str] = {
    "each_face_scale": "one face's radius scaled about its vertex, the other face kept",
    "both_faces_scale": "both faces' radii scaled together, as springing and uniform shrinkage do "
                        "(Schaub section 4.4.1)",
    "derived": "a consequence of the other tolerances, not drawn on its own",
    "aperture_edge": "the edge of the part moved radially, and with it the room left for edge break",
    "face_shift": "one face moved along the axis",
    "slope_field": "a low-order error field (power, astigmatism) added to a face's slopes",
    "scatter": "a rough surface's scatter (its total integrated scatter)",
    "face_decenter": "one face moved across the axis against the other",
    "face_wedge": "one face tilted against the other",
    "cosmetic": "a surface defect specification; not traced as a perturbation",
    "groove_depth": "the depth of a diffractive or microstructured groove",
    "index_shift": "the material's refractive index changed",
    "dispersion": "the material's Abbe number changed",
    "repeatability": "part-to-part variation of the moulding, as a share of the nominal",
    "element_decenter": "a whole element moved across the axis",
    "element_tilt": "a whole element tilted",
    "inhomogeneity": "the index varying through a blank (a wavefront error that grows with the glass path)",
}

#: The distributions Schaub recommends trying for replicated parts, by Optiland's names (section 4.3.5).
RECOMMENDED_DISTRIBUTIONS: Tuple[str, ...] = ("end_point", "parabolic")

#: The distributions a tolerance analysis may name (Optiland's tolerancing registers the same four).
DISTRIBUTIONS: Tuple[str, ...] = ("normal", "uniform", "parabolic", "end_point")

KINDS = ("plus_minus", "plus_minus_range", "range", "limit", "grade")


@dataclass(frozen=True)
class Tolerance:
    """One row of a tolerance table.

    Attributes:
        name: The entry's key (``radius``, ``thickness``, ...).
        label: The row as the table prints it.
        cell: The cell as printed (``"±0.5"``, ``"1–4"``, ``"40/20"``).
        kind: ``"plus_minus"`` (± high), ``"plus_minus_range"`` (± a value the table gives as a span,
            ``±3–5``: tight end low, loose end high), ``"range"`` (a typical span, low to high), ``"limit"``
            (at most high) or ``"grade"`` (a specification string, such as scratch/dig).
        low: The lower number (0 for ``plus_minus`` and ``limit``; None for a grade).
        high: The upper number (None for a grade).
        unit: The unit of ``low`` and ``high``.
        modes: How it perturbs a design (`MODES`).
    """

    name: str
    label: str
    cell: str
    kind: str
    low: Any
    high: Any
    unit: str
    modes: Tuple[str, ...]

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ManufacturingError(f"{self.name}: kind {self.kind!r} is not one of {', '.join(KINDS)}")
        unknown = [m for m in self.modes if m not in MODES]
        if unknown:
            raise ManufacturingError(f"{self.name}: unknown modes {unknown}; the modes: {', '.join(MODES)}")

    def limit(self, end: str = "loose") -> Optional[float]:
        """The ± limit a tolerance analysis applies: ``high`` for ``plus_minus`` and ``limit`` (a limit L is
        taken as ±L); for a span (``plus_minus_range``, ``range``) its loose end, or its tight end with
        ``end="tight"``; None for a grade.

        Raises:
            ManufacturingError: ``end`` not ``"loose"`` or ``"tight"``.
        """
        if end not in ("loose", "tight"):
            raise ManufacturingError(f"end is 'loose' or 'tight', got {end!r}")
        if self.kind == "grade":
            return None
        if self.kind in ("plus_minus_range", "range") and end == "tight":
            return float(self.low)
        return float(self.high)

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "label": self.label, "cell": self.cell, "kind": self.kind, "low": self.low,
                "high": self.high, "unit": self.unit, "modes": list(self.modes)}


@dataclass(frozen=True)
class ToleranceSet:
    """A tolerance table: its entries, its source and its notes."""

    name: str
    source: str
    note: str
    entries: Tuple[Tolerance, ...]

    def names(self) -> List[str]:
        return [t.name for t in self.entries]

    def get(self, name: str) -> Tolerance:
        """The entry ``name``.

        Raises:
            ManufacturingError: an entry the table does not have, with those it has.
        """
        for t in self.entries:
            if t.name == name:
                return t
        raise ManufacturingError(f"{self.source} has no {name!r}; its entries: {', '.join(self.names())}")

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "source": self.source, "note": self.note,
                "entries": [t.as_dict() for t in self.entries]}


def _pm(name: str, label: str, value: float, unit: str, modes: Tuple[str, ...]) -> Tolerance:
    return Tolerance(name, label, f"±{value:g}", "plus_minus", 0.0, value, unit, modes)


MOLDED_STANDARD = ToleranceSet(
    name="molded plastic optics, standard",
    source="Schaub, Molded Optics, Table 4.2",
    note="Tighter tolerances achievable (the table's title); fringes at 632.8 nm. Collected from several "
         "moulders; settle tighter values with the moulder early (section 4.3.5).",
    entries=(
        _pm("radius", "Radius (%)", 0.5, "%", ("each_face_scale", "both_faces_scale")),
        _pm("focal_length", "Focal length (%)", 1.0, "%", ("derived",)),
        _pm("diameter", "Diameter (microns)", 20.0, "µm", ("aperture_edge",)),
        _pm("thickness", "Thickness (microns)", 20.0, "µm", ("face_shift",)),
        Tolerance("surface_form", "Surface form (fringes per cm)", "1–4", "range", 1.0, 4.0,
                  "fringes/cm", ("slope_field",)),
        Tolerance("surface_irregularity", "Surface irregularity (fringes per cm)", "0.5–2", "range", 0.5, 2.0,
                  "fringes/cm", ("slope_field",)),
        Tolerance("surface_roughness", "Surface roughness (RMS angstroms)", "20–40", "range", 20.0, 40.0,
                  "Å RMS", ("scatter",)),
        Tolerance("surface_radial_decenter", "Surface radial decenter (microns)", "20", "limit", 0.0, 20.0,
                  "µm", ("face_decenter",)),
        Tolerance("surface_quality", "Surface quality (scratch/dig)", "40/20", "grade", None, None,
                  "scratch/dig", ("cosmetic",)),
        _pm("doe_depth", "DOE microstructure depth (microns)", 0.1, "µm", ("groove_depth",)),
    ),
)

#: Table 5.5's grades, column by column: (centre thickness mm, diameter mm, decentration mm, wedge arcmin,
#: power fringes, irregularity fringes, roughness nm, scratch/dig).
_TABLE_5_5: Dict[str, Tuple[float, float, float, float, float, float, float, str]] = {
    "commercial": (0.050, 0.025, 0.020, 10.0, 5.0, 2.0, 20.0, "60-40"),
    "precision": (0.025, 0.015, 0.010, 3.0, 3.0, 1.0, 10.0, "40-20"),
    "manufacturing_limits": (0.010, 0.005, 0.003, 1.0, 0.5, 0.25, 5.0, "10-5"),
}


def _glass_set(grade: str) -> ToleranceSet:
    ct, dia, dec, wedge, power, irr, rough, sd = _TABLE_5_5[grade]
    pi = f"{power:g}/{irr:g}"
    return ToleranceSet(
        name=f"precision glass moulded lens, {grade.replace('_', ' ')}",
        source="Schaub, Molded Optics, Table 5.5",
        note="Power and irregularity share one cell (power/irregularity, fringes).",
        entries=(
            Tolerance("thickness", "Center thickness, mm", f"±{ct:.3f}", "plus_minus", 0.0, ct, "mm",
                      ("face_shift",)),
            Tolerance("diameter", "Diameter, mm", f"±{dia:.3f}", "plus_minus", 0.0, dia, "mm", ("aperture_edge",)),
            Tolerance("decentration", "Decentration, mm", f"±{dec:.3f}", "plus_minus", 0.0, dec, "mm",
                      ("face_decenter",)),
            _pm("wedge", "Wedge, arcmin", wedge, "arcmin", ("face_wedge",)),
            Tolerance("power", "Power/irregularity, fringes", pi, "limit", 0.0, power, "fringes",
                      ("each_face_scale",)),
            Tolerance("irregularity", "Power/irregularity, fringes", pi, "limit", 0.0, irr, "fringes",
                      ("slope_field",)),
            Tolerance("surface_roughness", "Surface roughness, nm", f"{rough:g}", "limit", 0.0, rough, "nm",
                      ("scatter",)),
            Tolerance("surface_quality", "Surface quality, scratch/dig", sd, "grade", None, None, "scratch/dig",
                      ("cosmetic",)),
        ),
    )


#: Table 5.5, by grade: ``commercial``, ``precision``, ``manufacturing_limits``.
MOLDED_GLASS: Dict[str, ToleranceSet] = {grade: _glass_set(grade) for grade in _TABLE_5_5}


def _span(name: str, label: str, low: float, high: float, unit: str, modes: Tuple[str, ...],
          pm: bool = True, cell: Optional[str] = None) -> Tolerance:
    text = cell or (f"±{low:g}–{high:g}" if pm else f"{high:g}–{low:g}")
    return Tolerance(name, label, text, "plus_minus_range" if pm else "range", min(low, high), max(low, high), unit,
                     modes)


def _limit(name: str, label: str, value: float, unit: str, modes: Tuple[str, ...]) -> Tolerance:
    return Tolerance(name, label, f"{value:g}", "limit", 0.0, value, unit, modes)


def _grade(name: str, label: str, cell: str, unit: str, modes: Tuple[str, ...] = ("cosmetic",)) -> Tolerance:
    return Tolerance(name, label, cell, "grade", None, None, unit, modes)


_RADIUS = ("each_face_scale", "both_faces_scale")

#: Pfeffer's Table 2.3, by grade; an empty cell is no entry. The diameter/thickness ratio is a rule
#: (``ASPECT_RATIO``), not a tolerance. The table labels surface imperfections "ISO 10110-6", kept here as
#: printed; in the standard's current numbering surface imperfections are part 7 (drawing code 5/) and
#: part 6 is centring tolerances (code 4/).
_TABLE_2_3: Dict[str, Tuple[Tolerance, ...]] = {
    "low_cost": (
        _span("focal_length", "focal length (%)", 3, 5, "%", ("derived",)),
        _span("radius", "radius of curvature (%)", 3, 5, "%", _RADIUS),
        _span("power", "power (fringes)", 6, 10, "fringes", ("slope_field",), pm=False),
        _span("irregularity", "irregularity (fringes/10 mm)", 2.4, 4, "fringes/10 mm", ("slope_field",), pm=False,
              cell="2.4–4"),
        _grade("surface_quality", "scratch/dig", "80/50", "scratch/dig"),
        _pm("centration", "centration", 3.0, "arcmin", ("face_wedge",)),
        _pm("thickness", "center thickness (mm)", 0.1, "mm", ("face_shift",)),
        _pm("diameter", "flange diameter (mm)", 0.1, "mm", ("aperture_edge",)),
        _limit("radial_displacement", "radial displacement (mm)", 0.1, "mm", ("face_decenter",)),
        _span("repeatability", "repeatability (%)", 1, 2, "%", ("repeatability",), pm=False, cell="1–2"),
        _limit("surface_roughness", "surface roughness (nm RMS)", 10.0, "nm RMS", ("scatter",)),
    ),
    "commercial": (
        _span("focal_length", "focal length (%)", 2, 3, "%", ("derived",)),
        _span("radius", "radius of curvature (%)", 2, 3, "%", _RADIUS),
        _span("power", "power (fringes)", 2, 5, "fringes", ("slope_field",), pm=False),
        _span("irregularity", "irregularity (fringes/10 mm)", 0.8, 2.4, "fringes/10 mm", ("slope_field",), pm=False,
              cell="0.8–2.4"),
        _grade("surface_quality", "scratch/dig", "60/40", "scratch/dig"),
        _pm("centration", "centration", 2.0, "arcmin", ("face_wedge",)),
        _pm("thickness", "center thickness (mm)", 0.05, "mm", ("face_shift",)),
        _pm("diameter", "flange diameter (mm)", 0.05, "mm", ("aperture_edge",)),
        _limit("radial_displacement", "radial displacement (mm)", 0.05, "mm", ("face_decenter",)),
        _span("repeatability", "repeatability (%)", 0.5, 1, "%", ("repeatability",), pm=False, cell="0.5–1"),
        _grade("bubbles", "bubbles and inclusions (ISO 10110-3)", "1 × 0.16", "ISO 10110-3"),
        _grade("surface_imperfections", "surface imperfections (ISO 10110-6)", "2 × 0.10", "ISO 10110-6"),
        _limit("surface_roughness", "surface roughness (nm RMS)", 5.0, "nm RMS", ("scatter",)),
    ),
    "state_of_the_art": (
        _span("focal_length", "focal length (%)", 0.5, 1, "%", ("derived",)),
        _span("radius", "radius of curvature (%)", 0.8, 1.5, "%", _RADIUS),
        _span("power", "power (fringes)", 0.5, 1, "fringes", ("slope_field",), pm=False),
        _span("irregularity", "irregularity (fringes/10 mm)", 0.8, 1.2, "fringes/10 mm", ("slope_field",), pm=False,
              cell="0.8–1.2"),
        _grade("surface_quality", "scratch/dig", "40/20", "scratch/dig"),
        _pm("centration", "centration", 1.0, "arcmin", ("face_wedge",)),
        _pm("thickness", "center thickness (mm)", 0.01, "mm", ("face_shift",)),
        Tolerance("diameter", "flange diameter (mm)", "±0.005/Ø10", "plus_minus", 0.0, 0.005, "mm per 10 mm Ø",
                  ("aperture_edge",)),
        _limit("radial_displacement", "radial displacement (mm)", 0.02, "mm", ("face_decenter",)),
        _span("repeatability", "repeatability (%)", 0.3, 0.5, "%", ("repeatability",), pm=False, cell="0.3–0.5"),
        _grade("bubbles", "bubbles and inclusions (ISO 10110-3)", "1 × 0.10", "ISO 10110-3"),
        _grade("surface_imperfections", "surface imperfections (ISO 10110-6)", "2 × 0.06", "ISO 10110-6"),
        _limit("surface_roughness", "surface roughness (nm RMS)", 2.0, "nm RMS", ("scatter",)),
    ),
    "extremely_tight": (
        _pm("focal_length", "focal length (%)", 0.5, "%", ("derived",)),
        _pm("radius", "radius of curvature (%)", 0.3, "%", _RADIUS),
        _pm("thickness", "center thickness (mm)", 0.015, "mm", ("face_shift",)),
        _pm("diameter", "flange diameter (mm)", 0.015, "mm", ("aperture_edge",)),
        _grade("bubbles", "bubbles and inclusions (ISO 10110-3)", "1 × 0.06", "ISO 10110-3"),
        _grade("surface_imperfections", "surface imperfections (ISO 10110-6)", "2 × 0.04", "ISO 10110-6"),
    ),
}

#: Pfeffer's Table 2.3 ("Typical tolerances and specifications for injection molded plastic optical
#: parts"), by grade: ``low_cost``, ``commercial``, ``state_of_the_art``, ``extremely_tight``.
PLASTIC_GRADES: Dict[str, ToleranceSet] = {
    grade: ToleranceSet(
        name=f"injection moulded plastic optics, {grade.replace('_', ' ')}",
        source="Pfeffer, Handbook of Plastic Optics, Table 2.3",
        note="Sources of 1995-2003; looser than Schaub's Table 4.2 (radius ±2-3 % commercial against ±0.5 %). "
             "A span such as ±3-5 is a tolerance between its tight and loose ends. The diameter/thickness ratio "
             "of the table is the ASPECT_RATIO rule.",
        entries=entries)
    for grade, entries in _TABLE_2_3.items()
}

#: Mäkinen's Table 8.5: (radius µm, centre thickness µm, surface decenter µm, surface tilt °).
_TABLE_8_5: Dict[str, Tuple[float, float, float, float]] = {
    "set_1": (25.0, 50.0, 50.0, 0.5),
    "set_2": (10.0, 20.0, 40.0, 0.4),
    "set_3": (5.0, 10.0, 40.0, 0.2),
}


def _makinen_set(name: str) -> ToleranceSet:
    radius, ct, decenter, tilt = _TABLE_8_5[name]
    return ToleranceSet(
        name=f"moulded prism viewfinder, tolerance {name.replace('_', ' ')}",
        source="Mäkinen, Handbook of Plastic Optics, Table 8.5",
        note="Set 1 easy to reach for the mould; sets 2 and 3 tighten the most sensitive values. The radius is "
             "absolute (µm), so it acts on a face through its vertex radius. Their yields against an MTF "
             "specification: 90, 98 and 100 % (section 8.9).",
        entries=(
            _pm("radius", "radius of curvature", radius, "µm", _RADIUS),
            _pm("thickness", "center thickness", ct, "µm", ("face_shift",)),
            _pm("surface_decenter", "surface decenter", decenter, "µm", ("face_decenter",)),
            _pm("surface_tilt", "surface tilt", tilt, "deg", ("face_wedge",)),
            _pm("index", "refractive index", 0.001, "1", ("index_shift",)),
            _pm("abbe", "abbe number", 1.0, "%", ("dispersion",)),
        ),
    )


#: Mäkinen's Table 8.5, by set: ``set_1``, ``set_2``, ``set_3``.
MOULDED_PRISM_SETS: Dict[str, ToleranceSet] = {name: _makinen_set(name) for name in _TABLE_8_5}

#: Sasián's Table 10.1, glass lenses 10-100 mm in diameter, not mass produced, by grade: (diameter minus mm,
#: centre thickness ± mm, edge thickness difference mm, radius ± %, radius rings, figure wavefront λ RMS).
_TABLE_10_1: Dict[str, Tuple[float, float, float, float, float, float]] = {
    "low_precision": (0.25, 0.12, 0.12, 5.0, 10.0, 0.5),
    "precise": (0.1, 0.05, 0.012, 1.0, 4.0, 0.07),
    "high_precision": (0.025, 0.012, 0.006, 0.1, 1.0, 0.04),
    "special_process": (0.005, 0.002, 0.003, 0.01, 0.25, 0.02),
}
_RINGS_CELL = {"low_precision": "10", "precise": "3–5", "high_precision": "1", "special_process": "0.25"}


def _sasian_set(grade: str) -> ToleranceSet:
    dia, ct, etd, radius, rings, figure = _TABLE_10_1[grade]
    ring_entry = (_span("radius_rings", "Surface radius (rings)", 3.0, 5.0, "rings", _RADIUS, pm=False, cell="3–5")
                  if grade == "precise" else
                  Tolerance("radius_rings", "Surface radius (rings)", _RINGS_CELL[grade], "limit", 0.0, rings, "rings",
                            _RADIUS))
    return ToleranceSet(
        name=f"glass lens, {grade.replace('_', ' ')}",
        source="Sasián, Introduction to Lens Design, Table 10.1",
        note="Glass lenses 10-100 mm in diameter with spherical surfaces, not mass produced. The diameter is +0.0 "
             "and minus the value (a range, low to 0). One ring is half a test wavelength of sag at the edge. "
             "The radius is given both as a share and in rings, as the table prints it.",
        entries=(
            Tolerance("diameter", "Diameter (mm)", f"+0.0/−{dia:g}", "range", -dia, 0.0, "mm", ("aperture_edge",)),
            _pm("thickness", "Central thickness (mm)", ct, "mm", ("face_shift",)),
            _limit("edge_thickness_difference", "Edge thickness difference (mm)", etd, "mm", ("face_wedge",)),
            _pm("radius", "Surface radius (%)", radius, "%", _RADIUS),
            ring_entry,
            _limit("figure_wavefront", "Wavefront error from surface figure (λ RMS)", figure, "λ RMS",
                   ("slope_field",)),
        ),
    )


#: Table 10.1, by grade: ``low_precision``, ``precise``, ``high_precision``, ``special_process``.
GLASS_LENS_GRADES: Dict[str, ToleranceSet] = {grade: _sasian_set(grade) for grade in _TABLE_10_1}


#: Shannon's Table 6.2, by grade: (wavefront λ RMS, λ peak, thickness ± mm, radius ± %, index ±, V ± %,
#: homogeneity, decenter mm, tilt arcsec, sphericity fringes, irregularity fringes). Cells printed as ``< x``
#: keep their text and take x as the limit.
_TABLE_6_2: Dict[str, Tuple[float, ...]] = {
    "commercial": (0.25, 2.0, 0.1, 1.0, 0.001, 1.0, 0.0001, 0.1, 60.0, 2.0, 1.0),
    "precision": (0.1, 0.5, 0.01, 0.1, 0.0001, 0.1, 0.00001, 0.01, 10.0, 1.0, 0.25),
    "high_precision": (0.07, 0.25, 0.001, 0.01, 0.00001, 0.01, 0.000002, 0.001, 1.0, 0.25, 0.1),
}


def _shannon_set(grade: str) -> ToleranceSet:
    rms, peak, ct, radius, index, v, homog, dec, tilt, sph, irr = _TABLE_6_2[grade]
    below = "< " if grade == "high_precision" else ""

    def bound(name: str, label: str, value: float, unit: str, modes: Tuple[str, ...]) -> Tolerance:
        return Tolerance(name, label, f"{below}{value:g}", "limit", 0.0, value, unit, modes)
    return ToleranceSet(
        name=f"fabrication, {grade.replace('_', ' ')}",
        source="Shannon, The Art and Science of Optical Design, Table 6.2",
        note="Reasonable tolerances for three levels of quality, estimates from experience; Shannon warns against "
             "taking them as defaults. Fringes are at the shop's test wavelength (the book does not state it); "
             "the wavefront residual is the lens's, derived from the rest.",
        entries=(
            bound("wavefront_rms", "Wavefront residual (waves RMS)", rms, "λ RMS", ("derived",)),
            bound("wavefront_peak", "Wavefront residual (waves peak)", peak, "λ", ("derived",)),
            _pm("thickness", "Thickness (mm)", ct, "mm", ("face_shift",)),
            _pm("radius", "Radius (%)", radius, "%", ("each_face_scale",)),
            _pm("index", "Index", index, "1", ("index_shift",)),
            _pm("abbe", "V-number (%)", v, "%", ("dispersion",)),
            _limit("homogeneity", "Homogeneity", homog, "1", ("inhomogeneity",)),
            _pm("decenter", "Decenter (mm)", dec, "mm", ("element_decenter",)),
            _pm("tilt", "Tilt (arc sec)", tilt, "arcsec", ("element_tilt",)),
            _limit("sphericity", "Sphericity (fringes)", sph, "fringes", ("each_face_scale",)),
            bound("irregularity", "Irregularity (fringes)", irr, "fringes", ("slope_field",)),
        ),
    )


#: Table 6.2, by grade: ``commercial``, ``precision``, ``high_precision``.
FABRICATION_GRADES: Dict[str, ToleranceSet] = {grade: _shannon_set(grade) for grade in _TABLE_6_2}


def draw(distribution: str, rng: np.random.Generator, minus: float, plus: float) -> float:
    """One deviation in [minus, plus], drawn as Optiland's tolerancing draws it (`DISTRIBUTIONS`):
    ``normal`` truncated with the limits at ±2σ, ``uniform``, ``parabolic`` (density growing with the
    square of the distance from the middle: the limits the likeliest) and ``end_point`` (either limit).

    Raises:
        ManufacturingError: an unknown distribution, or minus above plus.
    """
    if minus > plus:
        raise ManufacturingError(f"minus ({minus:g}) above plus ({plus:g})")
    mid, half = 0.5 * (minus + plus), 0.5 * (plus - minus)
    if distribution == "normal":
        if half == 0.0:
            return mid
        while True:
            z = rng.standard_normal()
            if abs(z) <= 2.0:
                return float(mid + z * half / 2.0)
    if distribution == "uniform":
        return float(rng.uniform(minus, plus))
    if distribution == "parabolic":
        return float(mid + float(np.cbrt(rng.uniform(-1.0, 1.0))) * half)
    if distribution == "end_point":
        return float(plus if rng.random() < 0.5 else minus)
    raise ManufacturingError(f"no distribution {distribution!r}; the distributions: {', '.join(DISTRIBUTIONS)}")


def tolerance_set(name: str) -> ToleranceSet:
    """A tolerance table by name: ``"molded_standard"``, ``"molded_glass_<grade>"``, ``"plastic_<grade>"``
    (Table 2.3), ``"moulded_prism_<set>"`` (Table 8.5), ``"glass_lens_<grade>"`` (Sasián's Table 10.1) or
    ``"fabrication_<grade>"`` (Shannon's Table 6.2).

    Raises:
        ManufacturingError: a name not among `tolerance_set_names()`.
    """
    sets = {"molded_standard": MOLDED_STANDARD, **{f"molded_glass_{g}": s for g, s in MOLDED_GLASS.items()},
            **{f"plastic_{g}": s for g, s in PLASTIC_GRADES.items()},
            **{f"moulded_prism_{k}": s for k, s in MOULDED_PRISM_SETS.items()},
            **{f"glass_lens_{g}": s for g, s in GLASS_LENS_GRADES.items()},
            **{f"fabrication_{g}": s for g, s in FABRICATION_GRADES.items()}}
    if name not in sets:
        raise ManufacturingError(f"no tolerance set {name!r}; the sets: {', '.join(sets)}")
    return sets[name]


def tolerance_set_names() -> List[str]:
    return ["molded_standard", *(f"molded_glass_{g}" for g in MOLDED_GLASS), *(f"plastic_{g}" for g in PLASTIC_GRADES),
            *(f"moulded_prism_{k}" for k in MOULDED_PRISM_SETS), *(f"glass_lens_{g}" for g in GLASS_LENS_GRADES),
            *(f"fabrication_{g}" for g in FABRICATION_GRADES)]
