"""
Python-specific module: materials -- the plastics of moulded optics (Schaub Table 4.1) and the index shift of moulded glass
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
MATERIALS -- what a moulded optic is made of
===============================================================================
Schaub et al., Molded Optics: Design and Manufacture, Table 4.1 ("Properties
of Common Molded Plastic Optic Materials") and section 5.7.1.

**The table, cell by cell** (`TABLE_4_1`, `C-MFG-06`). Ten materials: the
common crowns (PMMA, COP, COC), the common flints (PC, PS, NAS) and four less
common ones (PMP, O-PET, PEI, PES). For each, the glass code, service
temperature, dn/dt, visible transmission, haze, water absorption, relative
birefringence (1 low to 10), specific gravity and colour. The cells are kept
as the book prints them, blanks included, and parsed into `MoldingMaterial`.
Schaub warns that the values are guidance, gathered from several sites,
that vary with manufacturer and grade: a design is finalised with the
moulder's values, given here as overrides.

**A grade of a family** (`MoldingMaterial.with_index`): a vendor's grade
(Zeon's E48R, a COP) keeps its family's constants and takes its own glass
code, with the code's source in ``index_source``.

**n_d and V_d come only from the glass code.** The code is six digits:
1000 (n_d - 1) and 10 V_d, so 491.572 is n_d = 1.491, V_d = 57.2. They are
never typed a second time. Figure 4.1 of the same chapter, a chart, does not
agree with the table and is not a source here.

**Dispersion.** `MoldingMaterial.cauchy()` gives the two-term Cauchy
coefficients (A, B in µm²) that reproduce n_d at the d line and the Abbe
number's n_F - n_C, the form the scene's glasses use when colours are
simulated (n = A + B / λ²).

**What the table does not give** stays empty: PMP's service temperature,
dn/dt, water absorption and birefringence; dn/dt of PEI and PES; and every
thermal property. Asking for an empty value raises (`C-MFG-08`, the
`sourced` module).

**Thermal properties** (thermal diffusivity, melt, mould and ejection
temperatures) are not in Schaub. `ThermalBlock` holds them, with its own
source, marked ``"assumed"``. PMMA and PC carry representative values, to be
calibrated on a moulded part; the other materials carry none.

**Moulded glass** (section 5.7.1): moulding cools glass faster than its
maker's fine anneal, which lowers n_d by 0.002 to 0.005 and V_d by 0.1 to 0.3
(`as_molded_glass`).
===============================================================================
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any, Dict, List, Optional, Tuple

from .sourced import MARKS, Constant, ManufacturingError, Override, resolve

#: The table's own citation, carried by every value read from it.
TABLE_4_1_SOURCE = "Schaub, Molded Optics, Table 4.1"

#: Fraunhofer lines (nm): d (helium), F and C (hydrogen), the lines of n_d and V_d.
D_LINE_NM = 587.56
F_LINE_NM = 486.13
C_LINE_NM = 656.27

#: The table's columns, left to right.
MATERIAL_KEYS: Tuple[str, ...] = ("PMMA", "COP", "COC", "PC", "PS", "NAS", "PMP", "O-PET", "PEI", "PES")

#: Table 4.1 as printed: one row per property, one cell per material, "" where the table is blank.
TABLE_4_1: Dict[str, Tuple[str, ...]] = {
    "Glass code": ("491.572", "530.558", "530.580", "585.340", "590.308", "564.334", "467.520", "602.270",
                   "682.189", "633.230"),
    "Service temp. (°C)": ("92", "130", "130", "124", "82", "80", "", "", "170", "160"),
    "dn/dt (e-6/C)": ("-85", "-80", "-101", "-130", "-120", "-140", "", "-130", "", ""),
    "Vis. trans. (%)": ("92", "91", "91", "88", "87", "90", "90", "86", "50", "70"),
    "Haze (%)": ("1-2", "1-2", "1-2", "2", "3", "3", "5", "", "", ""),
    "Water absorp. (%)": ("0.3", "<0.01", "<0.01", "0.15", "0.2", "0.15", "", "0.15", "0.25", "0.22"),
    "Birefringence": ("4", "1", "1", "7", "10", "5", "", "1", "", ""),
    "Spec. gravity": ("1.18", "1.01", "1.02", "1.25", "1.05", "1.09", "", "1.22", "1.27", "1.24"),
    "Color": ("Clear", "Clear", "Clear", "Clear", "Clear", "Clear", "Slight yellow", "Clear", "Yellow",
              "Yellow"),
}

#: The full names, from Schaub section 4.2.
FULL_NAMES: Dict[str, str] = {
    "PMMA": "polymethyl methacrylate (acrylic)",
    "COP": "cyclic olefin polymer",
    "COC": "cyclic olefin copolymer",
    "PC": "polycarbonate",
    "PS": "polystyrene",
    "NAS": "copolymer of acrylic and styrene",
    "PMP": "polymethylpentene",
    "O-PET": "optical polyester",
    "PEI": "polyetherimide",
    "PES": "polyethersulfone",
}

#: Each constant a material answers for: (attribute, unit, the table's row or None for the thermal block).
CONSTANTS: Dict[str, Tuple[str, str, Optional[str]]] = {
    "n_d": ("n_d", "1", "Glass code"),
    "V_d": ("V_d", "1", "Glass code"),
    "service_temp": ("service_temp_C", "°C", "Service temp. (°C)"),
    "dn_dt": ("dn_dt_ppm", "ppm/°C", "dn/dt (e-6/C)"),
    "visible_transmission": ("visible_transmission_pct", "%", "Vis. trans. (%)"),
    "haze": ("haze_pct", "%", "Haze (%)"),
    "water_absorption": ("water_absorption_pct", "%", "Water absorp. (%)"),
    "birefringence": ("birefringence", "relative, 1 to 10", "Birefringence"),
    "specific_gravity": ("specific_gravity", "1", "Spec. gravity"),
    "thermal_diffusivity": ("alpha_mm2_s", "mm²/s", None),
    "melt_temp": ("melt_C", "°C", None),
    "mould_temp": ("mould_C", "°C", None),
    "eject_temp": ("eject_C", "°C", None),
}


@dataclass(frozen=True)
class Range:
    """A table cell that is a range ("1-2") or a bound ("<0.01"), as low and high, with the cell's text."""

    low: float
    high: float
    cell: str

    def as_dict(self) -> Dict[str, Any]:
        return {"low": self.low, "high": self.high, "cell": self.cell}


def parse_glass_code(code: str) -> Tuple[float, float]:
    """(n_d, V_d) from a six-digit glass code: "491.572" gives (1.491, 57.2).

    Raises:
        ManufacturingError: a code that is not three digits, a point and three digits.
    """
    m = re.fullmatch(r"(\d{3})\.(\d{3})", str(code).strip())
    if not m:
        raise ManufacturingError(f"glass code {code!r} is not of the form 491.572 (1000 (n_d - 1) . 10 V_d)")
    return 1.0 + int(m.group(1)) / 1000.0, int(m.group(2)) / 10.0


def _number(cell: str) -> Optional[float]:
    return float(cell) if cell else None


def _range(cell: str) -> Optional[Range]:
    if not cell:
        return None
    if cell.startswith("<"):
        return Range(0.0, float(cell[1:]), cell)
    if "-" in cell:
        low, high = cell.split("-")
        return Range(float(low), float(high), cell)
    return Range(float(cell), float(cell), cell)


@dataclass(frozen=True)
class ThermalBlock:
    """The thermal properties a cooling estimate needs, which Schaub does not give: each block carries its source.

    Attributes:
        alpha_mm2_s: Thermal diffusivity of the melt (mm²/s).
        melt_C: Melt temperature at injection (°C).
        mould_C: Mould temperature (°C).
        eject_C: Temperature at which the part may be ejected (°C).
        source: Where these values come from.
        mark: ``"assumed"`` until calibrated on a moulded or simulated part; ``"fitted"`` when the diffusivity is
            fitted to a published cooling time; ``"override"`` for the user's.
    """

    alpha_mm2_s: float
    melt_C: float
    mould_C: float
    eject_C: float
    source: str
    mark: str = "assumed"

    def __post_init__(self) -> None:
        if self.alpha_mm2_s <= 0:
            raise ManufacturingError(f"thermal diffusivity must be positive, got {self.alpha_mm2_s}")
        if not self.eject_C > self.mould_C:
            raise ManufacturingError(f"the ejection temperature ({self.eject_C} °C) must be above the mould's "
                                     f"({self.mould_C} °C)")
        if not self.melt_C > self.eject_C:
            raise ManufacturingError(f"the melt temperature ({self.melt_C} °C) must be above the ejection "
                                     f"temperature ({self.eject_C} °C)")
        if self.mark not in MARKS:
            raise ManufacturingError(f"mark {self.mark!r} is not one of {', '.join(MARKS)}")

    def as_dict(self) -> Dict[str, Any]:
        return {"alpha_mm2_s": self.alpha_mm2_s, "melt_C": self.melt_C, "mould_C": self.mould_C,
                "eject_C": self.eject_C, "source": self.source, "mark": self.mark}


#: Representative thermal values, not from Schaub: they set a cooling estimate's scale until calibrated.
ASSUMED_THERMAL_SOURCE = ("representative value for injection moulding, not from Schaub; uncalibrated: "
                          "calibrate on a moulded or simulated part")
ASSUMED_THERMAL: Dict[str, ThermalBlock] = {
    "PMMA": ThermalBlock(0.11, 250.0, 70.0, 95.0, ASSUMED_THERMAL_SOURCE),
    "PC": ThermalBlock(0.13, 290.0, 90.0, 130.0, ASSUMED_THERMAL_SOURCE),
}


@dataclass(frozen=True)
class MoldingMaterial:
    """One column of Schaub Table 4.1, parsed; blanks are None. n_d and V_d come from the glass code only.

    Use `constant` to read a value with its source; the attributes are the bare numbers.
    """

    key: str
    name: str
    glass_code: str
    service_temp_C: Optional[float]
    dn_dt_ppm: Optional[float]
    visible_transmission_pct: Optional[float]
    haze_pct: Optional[Range]
    water_absorption_pct: Optional[Range]
    birefringence: Optional[int]
    specific_gravity: Optional[float]
    colour: str
    thermal: Optional[ThermalBlock] = None
    index_source: str = TABLE_4_1_SOURCE

    @property
    def n_d(self) -> float:
        """The refractive index at the d line, from the glass code."""
        return parse_glass_code(self.glass_code)[0]

    @property
    def V_d(self) -> float:
        """The Abbe number, from the glass code."""
        return parse_glass_code(self.glass_code)[1]

    def cell(self, row: str) -> str:
        """Table 4.1's cell for this material in ``row``, as printed ("" where blank)."""
        if row not in TABLE_4_1:
            raise ManufacturingError(f"Table 4.1 has no row {row!r}; its rows: {', '.join(TABLE_4_1)}")
        return TABLE_4_1[row][MATERIAL_KEYS.index(self.key)]

    def cauchy(self) -> Tuple[float, float]:
        """Two-term Cauchy coefficients (A, B in µm²) with n(λ_d) = n_d and n_F - n_C = (n_d - 1) / V_d."""
        lam = lambda nm: nm / 1000.0          # noqa: E731 -- µm
        b = (self.n_d - 1.0) / self.V_d / (1.0 / lam(F_LINE_NM) ** 2 - 1.0 / lam(C_LINE_NM) ** 2)
        return self.n_d - b / lam(D_LINE_NM) ** 2, b

    def constant(self, name: str, override: Optional[Override] = None) -> Constant:
        """The constant ``name`` with its unit, source and mark; see `CONSTANTS` for the names.

        Raises:
            ManufacturingError: an unknown name, a value the source does not give with no override
                (`C-MFG-08`), or an override in another unit.
        """
        if name not in CONSTANTS:
            raise ManufacturingError(f"{self.key}: no constant {name!r}; the constants: {', '.join(CONSTANTS)}")
        attr, unit, row = CONSTANTS[name]
        if name in ("n_d", "V_d"):
            return resolve(name, getattr(self, attr), unit, self.index_source, "cited", override, owner=self.key)
        if row is not None:
            return resolve(name, getattr(self, attr), unit, TABLE_4_1_SOURCE, "cited", override, owner=self.key)
        block = self.thermal
        if block is None:
            return resolve(name, None, unit, "Schaub (which gives no thermal properties) and no ThermalBlock",
                           "assumed", override, owner=self.key)
        return resolve(name, getattr(block, attr), unit, block.source, block.mark, override, owner=self.key)

    def with_thermal(self, block: ThermalBlock) -> "MoldingMaterial":
        """This material with ``block`` as its thermal properties (a grade's or a calibrated set)."""
        return replace(self, thermal=block)

    def with_index(self, glass_code: str, source: str, name: Optional[str] = None) -> "MoldingMaterial":
        """This material (a family of Table 4.1) with a grade's own n_d and V_d, as a glass code, and their source;
        the family's other constants are kept, and ``key`` stays the family's.

        Raises:
            ManufacturingError: a glass code that is not six digits.
        """
        parse_glass_code(glass_code)
        return replace(self, glass_code=glass_code, index_source=source, name=name or self.name)

    def as_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"key": self.key, "name": self.name, "glass_code": self.glass_code,
                               "n_d": self.n_d, "V_d": self.V_d, "colour": self.colour, "source": TABLE_4_1_SOURCE,
                               "index_source": self.index_source}
        for name, (attr, unit, row) in CONSTANTS.items():
            if row is not None and name not in ("n_d", "V_d"):
                value = getattr(self, attr)
                out[name] = value.as_dict() if isinstance(value, Range) else value
        out["thermal"] = self.thermal.as_dict() if self.thermal else None
        return out


def _from_table(key: str) -> MoldingMaterial:
    col = MATERIAL_KEYS.index(key)
    cell = {row: cells[col] for row, cells in TABLE_4_1.items()}
    parse_glass_code(cell["Glass code"])
    bire = cell["Birefringence"]
    return MoldingMaterial(
        key=key, name=FULL_NAMES[key], glass_code=cell["Glass code"],
        service_temp_C=_number(cell["Service temp. (°C)"]),
        dn_dt_ppm=_number(cell["dn/dt (e-6/C)"]),
        visible_transmission_pct=_number(cell["Vis. trans. (%)"]),
        haze_pct=_range(cell["Haze (%)"]),
        water_absorption_pct=_range(cell["Water absorp. (%)"]),
        birefringence=int(bire) if bire else None,
        specific_gravity=_number(cell["Spec. gravity"]),
        colour=cell["Color"],
        thermal=ASSUMED_THERMAL.get(key),
    )


#: The ten materials of Table 4.1, by their key (PMMA, COP, ...).
MATERIALS: Dict[str, MoldingMaterial] = {key: _from_table(key) for key in MATERIAL_KEYS}


def material(key: str) -> MoldingMaterial:
    """The material ``key`` (case and a missing hyphen ignored: "pmma", "OPET").

    Raises:
        ManufacturingError: a key Table 4.1 does not have, with the keys it has.
    """
    want = str(key).upper().replace("-", "").replace(" ", "")
    for k, m in MATERIALS.items():
        if k.replace("-", "") == want:
            return m
    raise ManufacturingError(f"no material {key!r} in Schaub Table 4.1; its materials: {', '.join(MATERIAL_KEYS)}")


def list_materials() -> List[Dict[str, Any]]:
    """Every material's key, name, n_d, V_d and which constants the table leaves empty."""
    out = []
    for m in MATERIALS.values():
        empty = [n for n, (attr, _, row) in CONSTANTS.items() if row is not None and getattr(m, attr) is None]
        out.append({"key": m.key, "name": m.name, "n_d": m.n_d, "V_d": m.V_d, "not_given": empty,
                    "thermal": m.thermal is not None})
    return out


#: Schaub section 5.7.1: what moulding does to a glass's published n_d and V_d.
MOLDED_GLASS_SHIFT: Dict[str, Any] = {
    "n_d_drop": (0.002, 0.005),
    "V_d_drop": (0.1, 0.3),
    "source": "Schaub, Molded Optics, section 5.7.1",
}


def as_molded_glass(n_d: float, V_d: float) -> Dict[str, Any]:
    """The range a moulded glass's n_d and V_d fall in, from the maker's (pre-moulding) values.

    The moulder's measured as-moulded values replace this range once known.
    """
    lo_n, hi_n = MOLDED_GLASS_SHIFT["n_d_drop"]
    lo_v, hi_v = MOLDED_GLASS_SHIFT["V_d_drop"]
    return {"n_d": (n_d - hi_n, n_d - lo_n), "V_d": (V_d - hi_v, V_d - lo_v),
            "source": MOLDED_GLASS_SHIFT["source"], "mark": "cited"}
