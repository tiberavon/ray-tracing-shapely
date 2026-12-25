"""
Python-specific module: miniature -- miniature lenses: the sensor's specification, plastics, moulding rules (Sasián, chapter 17)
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
Miniature lenses (Sasián, *Introduction to Lens Design*, chapter 17)
===============================================================================
A lens a few millimetres across, for a phone camera: the sensor sets its
specification, plastics its glasses, injection moulding its shapes.

- **The sensor.** `SensorFormat`: width, height, the diagonal (the least image
  circle) and the pixel (µm), its Nyquist frequency by
  `evaluation.nyquist_frequency`; `half_field_deg` (no distortion: tan θ =
  D/2f), `image_circle`, `pixel_for_nyquist`, `telephoto_ratio` (total track
  over focal length). The cut-off 1/(λN) is `evaluation.cutoff_frequency`.
- **What phone lenses are asked.** `TABLE_17_1`: the typical specification of
  2006, 2012 and 2018 (`TypicalSpecification`), and `typical_rows` to set a
  lens beside one of them. `TABLE_17_2`: MTF targets as fractions of the
  Nyquist frequency at three fields (`mtf_targets` gives them in lp/mm).
- **Plastics.** `TABLE_17_4`: n_d, ν, the opto-thermal coefficient γ and the
  specific gravity (`Plastic`); `thermal_w020`, eq. 7.17's defocus per
  degree, ½ Σ y²φγ ΔT, and `focus_shift_from_w020`.
- **Moulding** (§17.3). `thickness_profile`: an element's thickness over its
  clear aperture, its faces conics with a fourth-order term; `moulding_findings`
  the book's guidelines on it, as the manufacturing component's `LENS_RULES`: a
  positive lens's centre-to-edge ratio at most 3.2 and its edge at least
  0.32 mm, a negative lens's thickest-to-centre ratio at most 2.7 and its
  centre at least 0.27 mm. `moulding_material` gives a plastic as its Table 4.1
  family with its own glass code; `implied_expansion` sets its γ beside the
  family's dn/dT. `tolerance_grade`: the book's
  grades of a miniature tolerance in micrometres.

Lengths in millimetres unless named otherwise.
===============================================================================
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .evaluation import nyquist_frequency

SOURCE_17 = "Sasián, Introduction to Lens Design, chapter 17"


# --- the sensor -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class SensorFormat:
    """An image sensor's active area, mm, and its pixel pitch (µm) where given."""

    name: str
    width: float
    height: float
    pixel_um: Optional[float] = None

    def __post_init__(self) -> None:
        if not (self.width > 0.0 and self.height > 0.0):
            raise ValueError(f"a sensor's width and height are positive, got {self.width}, {self.height}")
        if self.pixel_um is not None and not self.pixel_um > 0.0:
            raise ValueError(f"a pixel pitch is positive, got {self.pixel_um}")

    @property
    def diagonal(self) -> float:
        """The diagonal: the least image circle's diameter."""
        return math.hypot(self.width, self.height)

    @property
    def nyquist(self) -> float:
        """The sensor's Nyquist frequency, lp/mm.

        Raises:
            ValueError: no pixel pitch given.
        """
        if self.pixel_um is None:
            raise ValueError(f"{self.name}: no pixel pitch, so no Nyquist frequency")
        return nyquist_frequency(self.pixel_um)

    def with_pixel(self, pixel_um: float) -> "SensorFormat":
        return SensorFormat(self.name, self.width, self.height, pixel_um)


#: The 1/3-inch format of §17.1: a 6 mm diagonal, 4.8 by 3.6 mm.
ONE_THIRD_INCH = SensorFormat("1/3 inch", 4.8, 3.6)


def half_field_deg(focal_length: float, image_circle: float) -> float:
    """The half field that fills an image circle of diameter ``image_circle``, no distortion: atan(D/2f).

    Raises:
        ValueError: a focal length or circle not positive.
    """
    if not (focal_length > 0.0 and image_circle > 0.0):
        raise ValueError("the focal length and the image circle are positive")
    return math.degrees(math.atan(image_circle / (2.0 * focal_length)))


def image_circle(focal_length: float, half_field: float) -> float:
    """The image circle's diameter of a half field (degrees), no distortion: 2f tan θ."""
    return 2.0 * focal_length * math.tan(math.radians(half_field))


def pixel_for_nyquist(frequency: float) -> float:
    """The pixel pitch, µm, whose Nyquist frequency is ``frequency`` lp/mm (the inverse of
    `evaluation.nyquist_frequency`)."""
    if not frequency > 0.0:
        raise ValueError(f"a frequency is positive, got {frequency}")
    return 1.0e3 / (2.0 * frequency)


def telephoto_ratio(total_track: float, focal_length: float) -> float:
    """Total track (first vertex to image) over focal length."""
    if not focal_length > 0.0:
        raise ValueError(f"a focal length is positive, got {focal_length}")
    return total_track / focal_length


# --- what phone lenses are asked (Tables 17.1, 17.2) ------------------------------------------------------

@dataclass(frozen=True)
class TypicalSpecification:
    """One column of Table 17.1. Ranges are (low, high); a bound is a limit the lens stays within."""

    year: int
    focal_length: Tuple[float, float]
    full_field_deg: float
    f_number: Tuple[float, float]
    total_track_max: float
    distortion_max_pct: Tuple[float, float]
    cra_max_deg: float
    ri_min: float
    elements: Tuple[int, int]


TABLE_17_1: Dict[int, TypicalSpecification] = {
    2006: TypicalSpecification(2006, (3.0, 6.0), 66.0, (2.8, 2.8), 5.0, (1.0, 2.0), 24.0, 0.50, (3, 5)),
    2012: TypicalSpecification(2012, (3.0, 5.0), 72.0, (2.2, 2.4), 5.0, (1.0, 2.0), 30.0, 0.50, (4, 6)),
    2018: TypicalSpecification(2018, (3.0, 5.0), 78.0, (1.4, 2.0), 6.0, (1.0, 2.0), 33.0, 0.32, (5, 8)),
}


def typical_rows(year: int, *, focal_length: float, full_field_deg: float, f_number: float, total_track: float,
                 distortion_pct: float, cra_deg: float, ri: float, elements: int) -> List[Dict[str, object]]:
    """A lens beside one column of Table 17.1: one row per item, ``{"item", "value", "asked", "ok"}``.

    The field is reported, not judged (the table gives one typical value, not a bound); distortion is judged
    against the looser end of "1–2 %".

    Raises:
        ValueError: a year the table does not have.
    """
    if year not in TABLE_17_1:
        raise ValueError(f"Table 17.1 has {sorted(TABLE_17_1)}, not {year}")
    t = TABLE_17_1[year]
    eps = 1e-9

    def within(v: float, lo: float, hi: float) -> bool:
        return lo - eps <= v <= hi + eps

    return [
        {"item": "focal length (mm)", "value": focal_length, "asked": f"{t.focal_length[0]:g}–{t.focal_length[1]:g}",
         "ok": within(focal_length, *t.focal_length)},
        {"item": "field (full, °)", "value": full_field_deg, "asked": f"{t.full_field_deg:g} (typical)", "ok": None},
        {"item": "F-number", "value": f_number, "asked": "–".join(f"{x:g}" for x in sorted(set(t.f_number))),
         "ok": within(f_number, min(t.f_number), max(t.f_number))},
        {"item": "total track (mm)", "value": total_track, "asked": f"< {t.total_track_max:g}",
         "ok": total_track < t.total_track_max},
        {"item": "distortion (%)", "value": distortion_pct, "asked": f"< {t.distortion_max_pct[0]:g}–"
         f"{t.distortion_max_pct[1]:g}", "ok": abs(distortion_pct) < t.distortion_max_pct[1]},
        {"item": "CRA (°)", "value": cra_deg, "asked": f"< {t.cra_max_deg:g}", "ok": abs(cra_deg) < t.cra_max_deg},
        {"item": "relative illumination", "value": ri, "asked": f"> {t.ri_min:g}", "ok": ri > t.ri_min},
        {"item": "elements", "value": elements, "asked": f"{t.elements[0]}–{t.elements[1]}",
         "ok": t.elements[0] <= elements <= t.elements[1]},
    ]


@dataclass(frozen=True)
class MtfTarget:
    """One cell of Table 17.2: at ``field`` (normalised), ``fraction`` of the Nyquist frequency, the MTF in
    ``direction`` (``"both"`` on axis, ``"S"`` or ``"T"`` off it) at least ``limit``."""

    field: float
    fraction: float
    direction: str
    limit: float


TABLE_17_2: Tuple[MtfTarget, ...] = (
    MtfTarget(0.0, 1.0, "both", 0.40), MtfTarget(0.0, 0.5, "both", 0.60), MtfTarget(0.0, 0.25, "both", 0.80),
    MtfTarget(0.7, 1.0, "S", 0.30), MtfTarget(0.7, 0.5, "S", 0.50), MtfTarget(0.7, 0.25, "S", 0.70),
    MtfTarget(0.7, 1.0, "T", 0.20), MtfTarget(0.7, 0.5, "T", 0.40), MtfTarget(0.7, 0.25, "T", 0.60),
    MtfTarget(1.0, 1.0, "S", 0.20), MtfTarget(1.0, 0.5, "S", 0.30), MtfTarget(1.0, 0.25, "S", 0.40),
    MtfTarget(1.0, 1.0, "T", 0.10), MtfTarget(1.0, 0.5, "T", 0.20), MtfTarget(1.0, 0.25, "T", 0.30),
)


def mtf_targets(nyquist: float, table: Sequence[MtfTarget] = TABLE_17_2) -> List[Tuple[float, float, str, float]]:
    """Table 17.2 at a sensor's Nyquist frequency: ``(field, frequency lp/mm, direction, limit)`` per cell."""
    if not nyquist > 0.0:
        raise ValueError(f"a Nyquist frequency is positive, got {nyquist}")
    return [(t.field, t.fraction * nyquist, t.direction, t.limit) for t in table]


# --- plastics (Table 17.4) and their thermal defocus (eq. 7.17) -----------------------------------------

@dataclass(frozen=True)
class Plastic:
    """A moulding plastic of Table 17.4: n_d, ν, γ (the opto-thermal coefficient, 1/K, eq. 7.16) and the
    specific gravity."""

    code: str
    n_d: float
    v: float
    gamma: float
    specific_gravity: float
    family: str
    source: str = SOURCE_17 + ", Table 17.4"

    @property
    def glass_code(self) -> str:
        """n_d and ν as a six-digit glass code (1000(n_d − 1), 10ν), as Table 4.1 writes them."""
        return f"{round((self.n_d - 1.0) * 1000):03d}.{round(self.v * 10):03d}"


TABLE_17_4: Dict[str, Plastic] = {p.code: p for p in (
    Plastic("480R", 1.525, 55.95, +1.44e-4, 1.01, "COP"),
    Plastic("E48R", 1.531, 56.04, -2.62e-4, 1.02, "COP"),
    Plastic("F52R", 1.534, 57.09, -2.21e-4, 1.01, "COP"),
    Plastic("OKP4", 1.607, 26.90, -3.44e-4, 1.20, "O-PET"),
    Plastic("OKP4HT", 1.632, 23.33, -2.72e-4, 1.24, "O-PET"),
)}


def plastic(code: str) -> Plastic:
    """The plastic of that code in Table 17.4.

    Raises:
        ValueError: a code the table does not have; the codes are listed.
    """
    try:
        return TABLE_17_4[code]
    except KeyError:
        raise ValueError(f"Table 17.4 has no plastic {code!r}; it has {', '.join(TABLE_17_4)}") from None


#: The Table 4.1 family of each plastic's maker: Zeon's Zeonex grades are cyclic olefin polymers, Osaka Gas
#: Chemicals' OKP grades fluorene-based optical polyesters.
FAMILY_SOURCE = ("[assumed] Zeonex grades as COP and OKP grades as O-PET (the makers' own descriptions of the "
                 "materials), Schaub's Table 4.1 families")


def moulding_material(code: str) -> Any:
    """A plastic of Table 17.4 as a moulding material: its Table 4.1 family's constants (dn/dT, water absorption,
    birefringence, ...) with the plastic's own n_d and ν as its glass code (``index_source``: Table 17.4).

    Raises:
        ValueError: a code the table does not have.
    """
    from ray_tracing_shapely.optical_elements.manufacturing.materials import material  # noqa: PLC0415
    p = plastic(code)
    fam = material(p.family)
    return fam.with_index(p.glass_code, p.source, name=f"{p.code} ({fam.name}; family {FAMILY_SOURCE})")


def implied_expansion(code: str) -> float:
    """The thermal expansion (1/K) that Table 17.4's γ and the family's dn/dT (Table 4.1) imply together, by eq.
    7.16: α = (dn/dT)/(n − 1) − γ. A negative value means the two do not hold for the same grade.

    Raises:
        ValueError: a code the table does not have, or a family without dn/dT.
    """
    from ray_tracing_shapely.optical_elements.manufacturing.materials import material  # noqa: PLC0415
    p = plastic(code)
    dn_dt = material(p.family).dn_dt_ppm
    if dn_dt is None:
        raise ValueError(f"{p.family} has no dn/dT in Table 4.1")
    return dn_dt * 1e-6 / (p.n_d - 1.0) - p.gamma


def thermal_w020(heights: Sequence[float], powers: Sequence[float], gammas: Sequence[float],
                 delta_t: float = 1.0) -> float:
    """Eq. 7.17: the defocus a temperature change ``delta_t`` gives, ½ Σ y²φγ ΔT (thin elements, the marginal
    ray's height ``y`` at each), in the unit of ``y``.

    Raises:
        ValueError: lists of different lengths.
    """
    if not len(heights) == len(powers) == len(gammas):
        raise ValueError("one height, one power and one opto-thermal coefficient per element")
    return 0.5 * delta_t * sum(y * y * p * g for y, p, g in zip(heights, powers, gammas))


def focus_shift_from_w020(w020: float, image_slope: float, n: float = 1.0) -> float:
    """The image-plane shift that cancels a defocus ``w020``: Δz = −2W020/(n u′²), positive away from the lens,
    ``image_slope`` the marginal ray's slope in image space. A positive W020 (eq. 7.17: more power) brings the
    focus nearer the lens.

    Raises:
        ValueError: a zero image slope (an afocal output has no focus).
    """
    if image_slope == 0.0:
        raise ValueError("an afocal output has no focus to shift")
    return -2.0 * w020 / (n * image_slope * image_slope)


# --- moulding (§17.3) ---------------------------------------------------------------------------------

#: The rules of §17.3's guidelines, as `manufacturing.rules` holds them, by the lens's shape.
LENS_RULES_BY_SHAPE: Dict[str, Tuple[str, str]] = {
    "positive": ("LENS_POSITIVE_RATIO", "LENS_POSITIVE_EDGE"),
    "negative": ("LENS_NEGATIVE_RATIO", "LENS_NEGATIVE_CENTRE"),
}

#: A face: (curvature 1/mm, conic, A₄ 1/mm³).
Face = Tuple[float, float, float]


def conic_sag(curvature: float, conic: float, h: float, a4: float = 0.0) -> float:
    """The sag of a conic with a fourth-order term at height ``h``: ch²/(1 + √(1 − (1+K)c²h²)) + A₄h⁴.

    Raises:
        ValueError: ``h`` beyond the conic's reach (the root negative).
    """
    root = 1.0 - (1.0 + conic) * curvature * curvature * h * h
    if root < 0.0:
        raise ValueError(f"height {h:g} lies beyond the conic's reach (c {curvature:g}, K {conic:g})")
    return curvature * h * h / (1.0 + math.sqrt(root)) + a4 * h ** 4


@dataclass(frozen=True)
class ThicknessProfile:
    """An element's thickness over its clear aperture: at the centre, at the edge (``height``), the thickest
    and thinnest, and its shape: ``"positive"`` when the centre is at least as thick as the edge."""

    centre: float
    edge: float
    thickest: float
    thinnest: float
    height: float

    @property
    def shape(self) -> str:
        return "positive" if self.centre >= self.edge else "negative"


def thickness_profile(centre_thickness: float, front: Face, back: Face, height: float,
                      samples: int = 400) -> ThicknessProfile:
    """The thickness t(h) = t₀ + sag_back(h) − sag_front(h) from the axis to ``height``.

    Raises:
        ValueError: a centre or height not positive, a height beyond either face's reach, or the faces crossing
            (a thickness of zero or less inside the aperture).
    """
    if not (centre_thickness > 0.0 and height > 0.0):
        raise ValueError("the centre thickness and the height are positive")
    ts = []
    for i in range(samples + 1):
        h = height * i / samples
        ts.append(centre_thickness + conic_sag(back[0], back[1], h, back[2]) - conic_sag(front[0], front[1], h,
                                                                                         front[2]))
    if min(ts) <= 0.0:
        raise ValueError(f"the faces cross inside the aperture (thickness {min(ts):.4g} mm)")
    return ThicknessProfile(ts[0], ts[-1], max(ts), min(ts), height)


def moulding_findings(profile: ThicknessProfile, name: str = "the element",
                      thresholds: Optional[Mapping[str, Any]] = None) -> List[Dict[str, object]]:
    """§17.3's guidelines on one element, by the manufacturing component's rules (`LENS_RULES`):
    ``{"rule", "value", "limit", "ok", "words"}`` for the two rules of the element's shape.

    A positive lens: centre/edge at most 3.2, the edge at least 0.32 mm; a negative lens: thickest/centre at
    most 2.7, the centre at least 0.27 mm. ``thresholds``: {rule id: `manufacturing.sourced.Override`}, a
    moulder's own numbers.

    Raises:
        ManufacturingError: an unknown rule id, or a threshold given as a bare number or in another unit.
    """
    from ray_tracing_shapely.optical_elements.manufacturing.rules import Measures, dfm_check, rule  # noqa: PLC0415
    ids = LENS_RULES_BY_SHAPE[profile.shape]
    res = dfm_check(Measures("numbers", name, profile=profile), thresholds=thresholds, rules=list(ids))
    flagged = {f.rule for f in res.findings}
    p = profile
    values = {"LENS_POSITIVE_RATIO": (p.centre / p.edge, f"{name}: centre/edge {p.centre / p.edge:.2f}"),
              "LENS_POSITIVE_EDGE": (p.edge, f"{name}: edge {p.edge:.3f} mm"),
              "LENS_NEGATIVE_RATIO": (p.thickest / p.centre, f"{name}: thickest/centre {p.thickest / p.centre:.2f}"),
              "LENS_NEGATIVE_CENTRE": (p.centre, f"{name}: centre {p.centre:.3f} mm")}
    out = []
    for rid in ids:
        limit = next(r.threshold.value for r in res.rules if r.id == rid)
        ok = rid not in flagged
        value, words = values[rid]
        unit = rule(rid).threshold.unit
        out.append({"rule": rid, "value": value, "limit": limit, "ok": ok,
                    "words": words + ("" if ok else f" (limit {limit:g}{'' if unit == '1' else ' ' + unit})")})
    return out


def tolerance_grade(micrometres: float) -> str:
    """The book's grade of a miniature lens's tolerance (thickness, decenter, runout, tilt), µm: 10 low, 2–5
    medium, 0.5–2 challenging; between 5 and 10 it says "between low and medium", below 0.5 "beyond".

    Raises:
        ValueError: a tolerance not positive.
    """
    t = float(micrometres)
    if not t > 0.0:
        raise ValueError(f"a tolerance is positive, got {micrometres}")
    if t >= 10.0:
        return "low"
    if t > 5.0:
        return "between low and medium"
    if t >= 2.0:
        return "medium"
    if t >= 0.5:
        return "challenging"
    return "beyond"


__all__ = ["FAMILY_SOURCE", "LENS_RULES_BY_SHAPE", "ONE_THIRD_INCH", "TABLE_17_1", "TABLE_17_2", "TABLE_17_4",
           "MtfTarget", "Plastic", "SensorFormat", "ThicknessProfile", "TypicalSpecification", "conic_sag",
           "focus_shift_from_w020", "half_field_deg", "image_circle", "implied_expansion", "moulding_findings",
           "moulding_material", "mtf_targets", "pixel_for_nyquist", "plastic", "telephoto_ratio", "thermal_w020",
           "thickness_profile", "tolerance_grade", "typical_rows"]
