"""
Python-specific module: cooling, cycle and process of a moulded optic, as bands with their sources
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
Cooling, cycle and process (`manufacturability`, `C-MFG-02`, `C-MFG-07`)
===============================================================================
- `slab_cooling`: the time for a plate's centre to reach its ejection
  temperature, Mäkinen eq. 8.2 (Handbook of Plastic Optics, Ch. 8, after
  Beiter, Cardinal and Ishii), h the full thickness. Used on an optic's
  cooling wall, which is not a plate: [assumed].
- Thermal blocks: the assumed ones (PMMA, PC) and, for the same two, blocks
  whose diffusivity is fitted to Mäkinen's two stated cooling times (4 mm of
  PMMA about 53 s, of PC about 27 s), at the assumed temperatures. The fit is
  computed here, not typed.
- `cycle_estimate`: fixed time + cooling at the wall + a precision hold. The
  fixed time is fitted to Mäkinen's PC lens (Table 8.3: 27 s); the precision
  grade's floor is Schaub's 45-90 s for a lens under 1 cm. Always a band
  (`C-MFG-02`), over the blocks, the fixed time and the grade.
- `process_band`: the process a cooling wall calls for, moved by the wall
  ratio.
- `layered_cooling`: each layer's cooling when a thick part is moulded in
  layers.
- `shape_cooling_band`: a box's or a cylinder's cooling, eq. 8.2 at its
  smallest dimension times the shape factor (`shape_factor`), the ratio of
  the shape's series time to the plate's (Carslaw and Jaeger). A compact
  thick part loses heat through its sides too: a cube cools in about 0.4 of
  the plate's time. Any other shape: `thermal_fem`.
- `CYCLE_DATA`: the published cycle times the band is checked against, each
  with its source (`C-MFG-07`).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .materials import ASSUMED_THERMAL, MoldingMaterial, ThermalBlock, material as lookup
from .sourced import ManufacturingError

EQ_8_2 = "Mäkinen, Handbook of Plastic Optics, eq. 8.2"
SCHAUB_CYCLE = "Schaub, Molded Optics, §4.4: about 45-90 s for a standard-looking lens under 1 cm"


def slab_cooling(wall_mm: float, block: ThermalBlock) -> float:
    """Seconds for the centre of a plate ``wall_mm`` thick to reach the ejection temperature
    (Mäkinen eq. 8.2): t = h² / (α π²) · ln[(4/π)(T_melt − T_mould)/(T_eject − T_mould)]."""
    h = float(wall_mm)
    if not (math.isfinite(h) and h > 0):
        raise ManufacturingError(f"slab_cooling: the wall must be positive and finite, got {wall_mm!r}")
    ratio = 4.0 / math.pi * (block.melt_C - block.mould_C) / (block.eject_C - block.mould_C)
    return h * h / (block.alpha_mm2_s * math.pi ** 2) * math.log(ratio)


def fit_diffusivity(wall_mm: float, seconds: float, block: ThermalBlock) -> float:
    """The diffusivity (mm²/s) for which `slab_cooling` gives ``seconds`` at ``wall_mm``, at
    ``block``'s temperatures."""
    ratio = 4.0 / math.pi * (block.melt_C - block.mould_C) / (block.eject_C - block.mould_C)
    return wall_mm ** 2 * math.log(ratio) / (math.pi ** 2 * seconds)


#: Mäkinen's two stated cooling times by eq. 8.2 (Fig. 8.4's text): (wall mm, seconds).
MAKINEN_FIG_8_4 = {"PMMA": (4.0, 53.0), "PC": (4.0, 27.0)}
MAKINEN_FIG_8_4_SOURCE = ("Mäkinen, Handbook of Plastic Optics, Fig. 8.4 and its text (4 mm: PMMA about 53 s, PC "
                          "about 27 s by eq. 8.2, with material and process values the chapter does not give)")


def _fitted(key: str) -> ThermalBlock:
    base = ASSUMED_THERMAL[key]
    wall, seconds = MAKINEN_FIG_8_4[key]
    alpha = fit_diffusivity(wall, seconds, base)
    return ThermalBlock(alpha, base.melt_C, base.mould_C, base.eject_C,
                        f"diffusivity fitted to {MAKINEN_FIG_8_4_SOURCE}, at the assumed temperatures "
                        f"({base.melt_C:g}/{base.mould_C:g}/{base.eject_C:g} °C)", mark="fitted")


FITTED_THERMAL: Dict[str, ThermalBlock] = {key: _fitted(key) for key in MAKINEN_FIG_8_4}


def thermal_blocks(mat: Any) -> Dict[str, ThermalBlock]:
    """The thermal blocks a band runs over for ``mat`` (a `MoldingMaterial` or its key): its own block
    (assumed, or the caller's), and the block fitted to Mäkinen's cooling time where there is one.

    Raises:
        ManufacturingError: A material with no block at all (no proxy, `C-MFG-08`).
    """
    m = mat if isinstance(mat, MoldingMaterial) else lookup(mat)
    out: Dict[str, ThermalBlock] = {}
    if m.thermal is not None:
        out[m.thermal.mark] = m.thermal
    if m.thermal is None or m.thermal.mark == "assumed":
        fitted = FITTED_THERMAL.get(m.key)
        if fitted is not None:
            out["fitted"] = fitted
    if not out:
        raise ManufacturingError(f"{m.key}: no ThermalBlock: neither Schaub nor Mäkinen gives its diffusivity and "
                                 "temperatures; give one with material.with_thermal(ThermalBlock(..., source=...))")
    return out


# --- the band ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class Band:
    """A range with what it spans: never one number (`C-MFG-02`).

    Attributes:
        low, high: The range.
        unit: Its unit.
        over: What it is a band over, in words.
        parts: Each case's value, by name (a block, a fixed time, a grade).
        sources: The sources of everything it was computed from, with their marks.
    """

    low: float
    high: float
    unit: str
    over: str
    parts: Dict[str, float] = field(default_factory=dict)
    sources: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.low <= self.high:
            raise ManufacturingError(f"a band needs low <= high, got {self.low} > {self.high}")

    def contains(self, value: float, slack: float = 0.0) -> bool:
        return self.low * (1 - slack) <= value <= self.high * (1 + slack)

    def describe(self) -> str:
        return f"{self.low:.3g}–{self.high:.3g} {self.unit} (over {self.over})"

    def as_dict(self) -> Dict[str, Any]:
        return {"low": self.low, "high": self.high, "unit": self.unit, "over": self.over, "parts": dict(self.parts),
                "sources": dict(self.sources), "describe": self.describe()}


def _wall(wall: Any) -> float:
    """A wall in mm: a number (mm) or a `CoolingWall`."""
    w = getattr(wall, "wall_mm", wall)
    try:
        w = float(w)
    except (TypeError, ValueError):
        raise ManufacturingError(f"a wall is mm or a CoolingWall, got {wall!r}") from None
    if not (math.isfinite(w) and w > 0):
        raise ManufacturingError(f"a wall must be positive and finite, got {wall!r}")
    return w


def cooling_band(wall: Any, blocks: Dict[str, ThermalBlock]) -> Band:
    """The cooling time of ``wall`` (mm, or a `CoolingWall`) by eq. 8.2, over the thermal ``blocks`` given
    by name: the band `cooling_estimate` gives for a material's own blocks, for any blocks.

    Raises:
        ManufacturingError: No blocks, or a wall that is not positive.
    """
    w = _wall(wall)
    if not blocks:
        raise ManufacturingError("cooling_band: no thermal blocks")
    parts = {name: slab_cooling(w, b) for name, b in blocks.items()}
    sources = {f"block {name}": f"[{b.mark}] {b.source}" for name, b in blocks.items()}
    sources["formula"] = f"[cited] {EQ_8_2}; on a cooling wall, not a plate: [assumed]"
    return Band(min(parts.values()), max(parts.values()), "s", "the thermal blocks: " + ", ".join(parts), parts,
                sources)


def cooling_estimate(wall: Any, mat: Any) -> Band:
    """The cooling time of ``wall`` (mm, or a `CoolingWall`) in ``mat``, by eq. 8.2, over the material's
    thermal blocks."""
    return cooling_band(wall, thermal_blocks(mat))


# --- the cooling of a box and a cylinder ------------------------------------------------------

#: The shapes `shape_factor` knows, with the dimensions each takes (mm; None for a side that does not end).
SHAPES: Dict[str, Tuple[str, ...]] = {"slab": ("thickness",), "box": ("a", "b", "c"),
                                      "cylinder": ("diameter", "length")}
CARSLAW_JAEGER = ("Carslaw and Jaeger, Conduction of Heat in Solids (1959): the centre of a slab, a long cylinder "
                  "and their products (a box, a finite cylinder), surfaces held at the mould temperature")
_TERMS = 60


@lru_cache(maxsize=1)
def _bessel_terms() -> Tuple[Tuple[float, float], ...]:
    """The first zeros λ of J0, with the centre coefficient 2 / (λ J1(λ)) of a long cylinder's series."""
    import mpmath  # noqa: PLC0415 -- sympy's own dependency; only the cylinder needs it

    out = []
    for n in range(1, _TERMS + 1):
        lam = float(mpmath.besseljzero(0, n))
        out.append((lam, 2.0 / (lam * float(mpmath.besselj(1, lam)))))
    return tuple(out)


def _slab_centre(h: float, alpha: float, t: float) -> float:
    """The centre of a plate ``h`` thick: the share of its starting excess temperature left after ``t`` s."""
    fo = alpha * t / (h * h)
    return sum(4.0 / math.pi * (-1) ** k / (2 * k + 1) * math.exp(-((2 * k + 1) * math.pi) ** 2 * fo)
               for k in range(_TERMS))


def _cylinder_centre(d: float, alpha: float, t: float) -> float:
    """The axis of a long cylinder ``d`` across: the share of its starting excess temperature left."""
    fo = alpha * t / (d * d / 4.0)
    return sum(c * math.exp(-lam * lam * fo) for lam, c in _bessel_terms())


def _dims(shape: str, dims: Sequence[Optional[float]]) -> List[Optional[float]]:
    if shape not in SHAPES:
        raise ManufacturingError(f"a shape is one of {', '.join(SHAPES)}, got {shape!r}")
    names = SHAPES[shape]
    if len(dims) != len(names):
        raise ManufacturingError(f"a {shape} takes {len(names)} dimensions ({', '.join(names)}), got {len(dims)}")
    out = [None if d is None else float(d) for d in dims]
    if any(d is not None and not (math.isfinite(d) and d > 0) for d in out):
        raise ManufacturingError(f"a {shape}'s dimensions are positive mm or None, got {list(dims)!r}")
    if shape == "cylinder" and out[0] is None:
        raise ManufacturingError("a cylinder needs its diameter (only the length may be None)")
    if all(d is None for d in out):
        raise ManufacturingError(f"a {shape} needs at least one dimension that ends")
    return out


def centre_share(shape: str, dims: Sequence[Optional[float]], alpha_mm2_s: float, t_s: float) -> float:
    """The share of the starting excess temperature (melt over mould) left at the hottest point, the centre,
    after ``t_s`` s: the slab's series, the long cylinder's, and their products (`CARSLAW_JAEGER`)."""
    d = _dims(shape, dims)
    if t_s <= 0:
        return 1.0
    share = 1.0
    if shape == "cylinder":
        share = _cylinder_centre(d[0], alpha_mm2_s, t_s)
        d = d[1:]
    for h in d:
        if h is not None:
            share *= _slab_centre(h, alpha_mm2_s, t_s)
    return share


def series_cooling(shape: str, dims: Sequence[Optional[float]], block: ThermalBlock) -> float:
    """Seconds for the centre of the shape to reach the ejection temperature, by the full series (not eq.
    8.2's first term): the root of `centre_share` = (T_eject − T_mould) / (T_melt − T_mould)."""
    target = (block.eject_C - block.mould_C) / (block.melt_C - block.mould_C)
    if not 0 < target < 1:
        raise ManufacturingError(f"the ejection temperature must lie between the mould's and the melt's, got "
                                 f"{block.mould_C}/{block.eject_C}/{block.melt_C} °C")
    d = _dims(shape, dims)
    wall = min(x for x in d if x is not None)
    hi = wall * wall / block.alpha_mm2_s
    while centre_share(shape, d, block.alpha_mm2_s, hi) > target:
        hi *= 2.0
    lo = 0.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if centre_share(shape, d, block.alpha_mm2_s, mid) > target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def shape_wall(shape: str, dims: Sequence[Optional[float]]) -> float:
    """The cooling wall eq. 8.2 would take for the shape: its smallest dimension that ends (mm)."""
    return min(x for x in _dims(shape, dims) if x is not None)


def shape_factor(shape: str, dims: Sequence[Optional[float]], block: ThermalBlock) -> float:
    """How much shorter the shape cools than a plate as thick as its smallest dimension: the series time
    of the shape over the series time of that plate. 1 for a plate; about 0.4 for a cube; it depends on
    the block's temperatures only, not on its diffusivity."""
    return series_cooling(shape, dims, block) / series_cooling("slab", [shape_wall(shape, dims)], block)


def shape_cooling_band(shape: str, dims: Sequence[Optional[float]], blocks: Dict[str, ThermalBlock]) -> Band:
    """The cooling time of a box or a cylinder: eq. 8.2 at the shape's smallest dimension, times the shape
    factor, over the thermal ``blocks``. The factor keeps eq. 8.2 (to which the fitted blocks are fitted)
    and changes only what the shape changes."""
    if not blocks:
        raise ManufacturingError("shape_cooling_band: no thermal blocks")
    wall = shape_wall(shape, dims)
    factors = {name: shape_factor(shape, dims, b) for name, b in blocks.items()}
    parts = {name: slab_cooling(wall, b) * factors[name] for name, b in blocks.items()}
    sources = {f"block {name}": f"[{b.mark}] {b.source}" for name, b in blocks.items()}
    dims_text = " × ".join("∞" if x is None else f"{x:g}" for x in _dims(shape, dims))
    sources["formula"] = (f"[cited] {EQ_8_2} at the {wall:g} mm wall, times the shape factor of a {shape} "
                          f"{dims_text} mm ({', '.join(f'{k} {v:.3f}' for k, v in factors.items())}) from "
                          f"{CARSLAW_JAEGER}; the part as that {shape}: [assumed]")
    return Band(min(parts.values()), max(parts.values()), "s",
                f"the thermal blocks: {', '.join(parts)}; a {shape} {dims_text} mm", parts, sources)


# --- the cycle --------------------------------------------------------------------------------

#: Mäkinen's PC lens: Table 8.3's cycle, and its thickness range from Fig. 8.6 (which of the two
#: lenses it is, the chapter does not say).
MAKINEN_LENS_1 = {"cycle_s": 27.0, "walls_mm": (2.27, 2.88), "material": "PC",
                  "source": "Mäkinen, Handbook of Plastic Optics, Table 8.3 (lens 1, PC, 27 s) and Fig. 8.6 "
                            "(the lenses 2.27 and 2.88 mm thick)"}


def _fixed_time() -> Tuple[float, float]:
    block = FITTED_THERMAL["PC"]
    times = [MAKINEN_LENS_1["cycle_s"] - slab_cooling(w, block) for w in MAKINEN_LENS_1["walls_mm"]]
    return min(times), max(times)


#: The cycle's fixed part (closing, filling, opening, ejection), s: Mäkinen's PC lens's cycle less its
#: eq. 8.2 cooling with the fitted PC block.
FIXED_TIME_S = _fixed_time()
FIXED_TIME_SOURCE = (f"[fitted] {MAKINEN_LENS_1['source']}, less eq. 8.2 at those walls with the PC block fitted "
                     "to Fig. 8.4")
#: Schaub's cycle for a precision lens under 1 cm, s: the precision grade's floor.
PRECISION_FLOOR_S = (45.0, 90.0)
GRADES = ("commercial", "precision")


@dataclass(frozen=True)
class CycleEstimate:
    """A cycle-time band and its parts.

    Attributes:
        cycle: The cycle band, s.
        cooling: The cooling band, s.
        fixed: The fixed time's band, s.
        grade: ``"commercial"`` (no hold beyond cooling) or ``"precision"`` (Schaub's floor).
        wall_mm: The cooling wall it was computed at.
        material: The material's key.
    """

    cycle: Band
    cooling: Band
    fixed: Tuple[float, float]
    grade: str
    wall_mm: float
    material: str

    def describe(self) -> str:
        return (f"{self.material}, {self.wall_mm:.3g} mm wall, {self.grade}: cycle {self.cycle.describe()}; "
                f"cooling {self.cooling.low:.3g}–{self.cooling.high:.3g} s; fixed {self.fixed[0]:.3g}–"
                f"{self.fixed[1]:.3g} s")

    def as_dict(self) -> Dict[str, Any]:
        return {"cycle": self.cycle.as_dict(), "cooling": self.cooling.as_dict(), "fixed": list(self.fixed),
                "grade": self.grade, "wall_mm": self.wall_mm, "material": self.material,
                "describe": self.describe()}


def cycle_estimate(wall: Any, mat: Any, grade: str = "commercial", *,
                   fixed_s: Optional[Tuple[float, float]] = None) -> CycleEstimate:
    """The cycle time of a part whose cooling wall is ``wall``: fixed time + eq. 8.2 cooling (k = 1) +,
    for a precision part, a hold up to Schaub's floor.

    Args:
        wall: The cooling wall, mm, or a `CoolingWall`.
        mat: The material (a `MoldingMaterial` or its key).
        grade: ``"commercial"`` (Mäkinen's examples) or ``"precision"`` (Schaub: held until fully
            hardened; at least 45-90 s for a lens under 1 cm, and the commercial cycle where that is
            longer).
        fixed_s: The fixed time's range, s; by default fitted to Mäkinen's PC lens (`FIXED_TIME_S`).
    """
    w = _wall(wall)
    m = mat if isinstance(mat, MoldingMaterial) else lookup(mat)
    cooling = cooling_estimate(w, m)
    cycle, fixed = cycle_from_cooling(cooling, grade, fixed_s=fixed_s)
    return CycleEstimate(cycle, cooling, fixed, grade, w, m.key)


def cycle_from_cooling(cooling: Band, grade: str = "commercial", *,
                       fixed_s: Optional[Tuple[float, float]] = None) -> Tuple[Band, Tuple[float, float]]:
    """The cycle band from a cooling band: fixed time + cooling, and for a precision part a hold up to
    Schaub's floor (`cycle_estimate`'s rule, for a cooling band computed any way).

    Returns:
        The cycle band, and the fixed time's (low, high) it used.

    Raises:
        ManufacturingError: An unknown grade, or a fixed time that is not (low, high) with 0 <= low <= high.
    """
    if grade not in GRADES:
        raise ManufacturingError(f"grade is one of {', '.join(GRADES)}, got {grade!r}")
    fixed = tuple(fixed_s) if fixed_s is not None else FIXED_TIME_S
    if not (len(fixed) == 2 and 0 <= fixed[0] <= fixed[1]):
        raise ManufacturingError(f"fixed_s is (low, high) with 0 <= low <= high, got {fixed_s!r}")
    low, high = fixed[0] + cooling.low, fixed[1] + cooling.high
    parts = {"commercial low": low, "commercial high": high}
    sources = dict(cooling.sources)
    sources["fixed time"] = FIXED_TIME_SOURCE if fixed_s is None else "[override] the caller's"
    over = "the thermal blocks and the fixed time"
    if grade == "precision":
        low, high = max(low, PRECISION_FLOOR_S[0]), max(high, PRECISION_FLOOR_S[1])
        parts.update({"precision low": low, "precision high": high})
        sources["precision floor"] = f"[fitted] {SCHAUB_CYCLE}"
        over += ", and Schaub's precision floor"
    return Band(low, high, "s", over, parts, sources), (float(fixed[0]), float(fixed[1]))


#: Published cycle and cooling times the band is checked against (`C-MFG-07`): what, wall (mm),
#: material, seconds (low, high), whether it is a cycle or a cooling time, the grade, the source.
CYCLE_DATA: List[Dict[str, Any]] = [
    {"what": "a standard-looking lens under 1 cm", "wall_mm": (2.0, 4.0), "material": None, "seconds": (45.0, 90.0),
     "kind": "cycle", "grade": "precision", "source": "[cited] " + SCHAUB_CYCLE, "role": "fit"},
    {"what": "lens 1 of the viewfinder", "wall_mm": (2.27, 2.88), "material": "PC", "seconds": (27.0, 27.0),
     "kind": "cycle", "grade": "commercial", "source": "[cited] Mäkinen Table 8.3", "role": "fit"},
    {"what": "lens 2 of the viewfinder (Zeonex)", "wall_mm": (2.27, 2.88), "material": "COP",
     "seconds": (35.0, 35.0), "kind": "cycle", "grade": "commercial", "source": "[cited] Mäkinen Table 8.3",
     "role": "check: between PC and PMMA"},
    {"what": "the viewfinder's imaging prism (Zeonex)", "wall_mm": (10.0, 10.0), "material": "COP",
     "seconds": (240.0, 240.0), "kind": "cycle", "grade": "commercial",
     "source": "[cited] Mäkinen Table 8.3 and Fig. 8.7", "role": "check: between PC and PMMA"},
    {"what": "4 mm of PMMA", "wall_mm": (4.0, 4.0), "material": "PMMA", "seconds": (53.0, 53.0), "kind": "cooling",
     "grade": "commercial", "source": "[cited] " + MAKINEN_FIG_8_4_SOURCE, "role": "fit"},
    {"what": "4 mm of PC", "wall_mm": (4.0, 4.0), "material": "PC", "seconds": (27.0, 27.0), "kind": "cooling",
     "grade": "commercial", "source": "[cited] " + MAKINEN_FIG_8_4_SOURCE, "role": "fit"},
    {"what": "the centre of a 16.5 mm PC plano-convex lens (simulated)", "wall_mm": (16.5, 16.5), "material": "PC",
     "seconds": (218.0, 218.0), "kind": "cooling", "grade": "commercial",
     "source": "[web] the 3D proposal's PC study (2024)", "role": "comparison: a lens cools from more faces"},
    {"what": "an RXI of 10 mm OD (guide's table)", "wall_mm": (3.0, 3.0), "material": "PMMA", "seconds": (15.0, 30.0),
     "kind": "cycle", "grade": "commercial", "source": "[web] the guide's RXI table", "role": "comparison"},
    {"what": "an RXI of 25 mm OD (guide's table)", "wall_mm": (7.0, 7.0), "material": "PMMA", "seconds": (40.0, 90.0),
     "kind": "cycle", "grade": "commercial", "source": "[web] the guide's RXI table", "role": "comparison"},
]


# --- the process ------------------------------------------------------------------------------

#: The process a cooling wall calls for: (upper wall, mm; process; what it means).
PROCESS_BANDS: Tuple[Tuple[float, str, str], ...] = (
    (4.0, "conventional", "conventional precision injection moulding"),
    (8.0, "careful", "conventional, with care for sink and stress"),
    (15.0, "icm_variotherm", "injection-compression and/or variotherm moulding"),
    (math.inf, "multilayer_or_casting", "multi-layer moulding, or casting or compression"),
)
PROCESS_SOURCE = ("[assumed] the 3D proposal's §5.3 table (another agent's survey); injection-compression for "
                  "large thickness variation: [cited] Schaub §4.3.6; for large flow-path-to-wall ratios: [cited] "
                  "Walther, Handbook of Plastic Optics §7.5")
#: Wall ratios (largest to smallest wall) that move the process one band up: [assumed], the merge's.
WALL_RATIO_STEPS = (4.0, 6.0)


@dataclass(frozen=True)
class ProcessBand:
    """The process a part calls for, and why."""

    process: str
    meaning: str
    by_wall: str
    wall_mm: float
    wall_ratio: Optional[float]
    moved_by_ratio: int
    source: str = PROCESS_SOURCE

    def as_dict(self) -> Dict[str, Any]:
        return {"process": self.process, "meaning": self.meaning, "by_wall": self.by_wall, "wall_mm": self.wall_mm,
                "wall_ratio": self.wall_ratio, "moved_by_ratio": self.moved_by_ratio, "source": self.source}


def process_band(wall: Any, wall_ratio: Optional[float] = None) -> ProcessBand:
    """The process by cooling wall (`PROCESS_BANDS`), moved up one band for each of `WALL_RATIO_STEPS`
    the wall ratio (a `WallMap`'s ``ratio``, or a number) reaches. The ratio modifies; it never sets the
    process alone."""
    w = _wall(wall)
    ratio = getattr(wall_ratio, "ratio", wall_ratio)
    i = next(k for k, (top, _, _) in enumerate(PROCESS_BANDS) if w <= top)
    by_wall = PROCESS_BANDS[i][1]
    steps = 0 if ratio is None else sum(1 for t in WALL_RATIO_STEPS if float(ratio) >= t)
    j = min(i + steps, len(PROCESS_BANDS) - 1)
    return ProcessBand(PROCESS_BANDS[j][1], PROCESS_BANDS[j][2], by_wall, w,
                       None if ratio is None else float(ratio), j - i)


# --- layers -----------------------------------------------------------------------------------

#: A three-layer split of a thick part: outer, inner preform, outer ([web] a multi-layer moulding patent).
LAYERS = (1 / 8, 3 / 4, 1 / 8)


def layered_cooling(wall: Any, mat: Any, fractions: Sequence[float] = LAYERS) -> Dict[str, Any]:
    """Each layer's eq. 8.2 cooling band when the wall is moulded in layers of these fractions.

    Each layer is treated as a plate of its own thickness (cooling as f² of the whole): [assumed]. A
    layer moulded onto a hot preform cools from one face, which this does not model, and the patent's
    claim that the cycle falls to one eighth is not what f² gives for its ¾ preform (9/16): the layers
    are reported, and their arrangement in stations is the moulder's.
    """
    w = _wall(wall)
    f = [float(x) for x in fractions]
    if any(x <= 0 for x in f) or abs(sum(f) - 1.0) > 1e-9:
        raise ManufacturingError(f"layer fractions are positive and sum to 1, got {fractions!r}")
    single = cooling_estimate(w, mat)
    layers = [{"fraction": x, "wall_mm": x * w, "cooling": cooling_estimate(x * w, mat).as_dict()} for x in f]
    longest = max(layers, key=lambda d: d["wall_mm"])
    return {"single_layer": single.as_dict(), "layers": layers, "longest_layer_mm": longest["wall_mm"],
            "source": "[assumed] each layer a plate (f² of the single-layer time); fractions [web] a patent"}


__all__ = ["CYCLE_DATA", "EQ_8_2", "FITTED_THERMAL", "FIXED_TIME_S", "GRADES", "LAYERS", "MAKINEN_FIG_8_4",
           "MAKINEN_LENS_1", "PRECISION_FLOOR_S", "PROCESS_BANDS", "WALL_RATIO_STEPS", "Band", "CycleEstimate",
           "ProcessBand", "cooling_band", "cooling_estimate", "cycle_estimate", "cycle_from_cooling",
           "fit_diffusivity", "layered_cooling", "process_band", "slab_cooling", "thermal_blocks"]
