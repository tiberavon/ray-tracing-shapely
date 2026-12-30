"""
Python-specific module: stock -- designing with off-the-shelf lenses: a stock list and the substitution steps (Sasián, chapter 15)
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
Off-the-shelf lenses (Sasián, *Introduction to Lens Design*, chapter 15)
===============================================================================
A lens built from catalogue parts can be had in days instead of months, if it
is slower than about F/6 and its field under about ±12°. The book's procedure:
split each element of a starting design into plano pieces (an element whose
radii are nearly equal and opposite becomes one equi-convex or equi-concave
lens instead), replace the strongest by its nearest catalogue part,
re-optimise what is still custom (its curvatures and the air spaces), and
repeat until every element is a catalogue part.

- **The stock list.** `StockLens`: a supplier's part as radii (from the front,
  ``math.inf`` a plano face), centre thicknesses and glasses (one per layer: a
  cemented doublet has three radii, two thicknesses and two glasses), its
  diameter and the focal length the supplier quotes. `load_stock_list` reads
  the JSON format below and checks every field; `stock_list_dict` writes it.
  No catalogue is shipped: the list is the user's.
- **The parts' optics.** `paraxial_focal_length` (a y-nu trace in air) and
  `StockLens.focal_length_at` from the glasses' indices; `StockLens.shape`
  (plano-convex, equi-concave, meniscus, doublet, ...); `StockLens.flipped`,
  the part turned round.
- **The procedure's steps.** `split_plano` (one element into two plano
  pieces, its thin power kept), `nearly_equi` and `equi_radius` (the
  equi-convex lens of the same thin power), `nearest_parts` (the parts ranked
  by their power's miss, of the same sign, optionally of one shape or at least
  one diameter), `orientation` (which way round a part best stands for an
  element: the nearer shape factor), `substitution_order` (the unfitted
  elements, strongest first).

The JSON stock list::

    {"format": "stock lens list", "version": 1, "supplier": "...", "catalogue": "schott",
     "parts": [{"part": "AB-123", "radii": [18.11, null], "thickness": [7.01],
                "glass": ["N-BK7"], "diameter": 12.5, "focal_length": 35.0}]}

A plano face is ``null``, ``"plano"`` or ``"inf"``; a glass is a name (in the
list's catalogue) or ``{"name": ..., "catalogue": ...}``; ``diameter`` and
``focal_length`` may be ``null`` (not given). A part may name its own
``supplier``, a ``note`` and its ``variants`` (the supplier's other part
numbers for the same lens, such as its coatings). Lengths in millimetres.
===============================================================================
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

SOURCE_15 = "Sasián, Introduction to Lens Design, chapter 15"
FORMAT = "stock lens list"
VERSION = 1
PLANO_WORDS = ("plano", "inf", "infinity", "flat")


class StockListError(ValueError):
    """A stock list that cannot be read as given, with the part and the field at fault."""


@dataclass(frozen=True)
class StockGlass:
    """A glass named as a catalogue names it."""

    name: str
    catalogue: str = "schott"

    def as_dict(self) -> Dict[str, str]:
        return {"name": self.name, "catalogue": self.catalogue}


@dataclass(frozen=True)
class StockLens:
    """A catalogue part, as it stands in the catalogue (its first face towards the object).

    Attributes:
        supplier: who sells it.
        part: the supplier's part number.
        radii: from the front, mm; ``math.inf`` a plano face. One more than the layers.
        thicknesses: each layer's centre thickness, mm.
        glasses: each layer's glass.
        diameter: mm, or None (not given).
        focal_length: the supplier's quoted focal length, mm, or None.
        note: free text.
        flipped: True for the part turned round (`flipped`); the part number is the same.
        variants: the supplier's other part numbers for the same lens (its coatings), so a list holds each lens
            once.
    """

    supplier: str
    part: str
    radii: Tuple[float, ...]
    thicknesses: Tuple[float, ...]
    glasses: Tuple[StockGlass, ...]
    diameter: Optional[float] = None
    focal_length: Optional[float] = None
    note: str = ""
    is_flipped: bool = field(default=False)
    variants: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if len(self.glasses) < 1 or len(self.thicknesses) != len(self.glasses):
            raise StockListError(f"{self.part}: one thickness per glass, got {len(self.thicknesses)} thicknesses "
                                 f"and {len(self.glasses)} glasses")
        if len(self.radii) != len(self.glasses) + 1:
            raise StockListError(f"{self.part}: one radius more than glasses, got {len(self.radii)} radii for "
                                 f"{len(self.glasses)} glasses")
        object.__setattr__(self, "radii", tuple(math.inf if math.isinf(r) else float(r) for r in self.radii))
        if any(r == 0 or math.isnan(r) for r in self.radii):
            raise StockListError(f"{self.part}: a radius of zero (a plano face is inf)")
        if any(not t > 0 for t in self.thicknesses):
            raise StockListError(f"{self.part}: a thickness must be positive, got {self.thicknesses}")
        if self.diameter is not None and not self.diameter > 0:
            raise StockListError(f"{self.part}: the diameter must be positive, got {self.diameter}")
        if self.focal_length is not None and (self.focal_length == 0 or math.isinf(self.focal_length)):
            raise StockListError(f"{self.part}: a quoted focal length is finite and not zero")

    @property
    def layers(self) -> int:
        """The number of glasses (1 a singlet, 2 a cemented doublet)."""
        return len(self.glasses)

    @property
    def curvatures(self) -> Tuple[float, ...]:
        return tuple(0.0 if math.isinf(r) else 1.0 / r for r in self.radii)

    @property
    def shape(self) -> str:
        """``plano-convex``, ``plano-concave``, ``equi-convex``, ``equi-concave``, ``bi-convex``,
        ``bi-concave``, ``positive meniscus``, ``negative meniscus`` (a singlet's, by its thin power), or
        ``doublet``/``triplet``/``N-layer`` for a cemented part."""
        if self.layers > 1:
            return {2: "doublet", 3: "triplet"}.get(self.layers, f"{self.layers}-layer")
        c1, c2 = self.curvatures
        positive = c1 - c2 > 0
        if c1 == 0 or c2 == 0:
            return "plano-convex" if positive else "plano-concave"
        if math.isclose(c1, -c2, rel_tol=1e-9):
            return "equi-convex" if positive else "equi-concave"
        if c1 * c2 < 0:
            return "bi-convex" if positive else "bi-concave"
        return "positive meniscus" if positive else "negative meniscus"

    def flipped(self) -> "StockLens":
        """The part turned round: radii reversed and negated, layers reversed."""
        return replace(self, radii=tuple(math.inf if math.isinf(r) else -r for r in reversed(self.radii)), thicknesses=tuple(reversed(self.thicknesses)),
                       glasses=tuple(reversed(self.glasses)), is_flipped=not self.is_flipped)

    def focal_length_at(self, indices: Sequence[float]) -> float:
        """The paraxial focal length with these indices (one per layer), in air."""
        return paraxial_focal_length(self.radii, self.thicknesses, indices)

    def as_dict(self) -> Dict[str, Any]:
        """The part as one entry of the JSON list (in its catalogue orientation)."""
        p = self.flipped() if self.is_flipped else self
        out = {"part": p.part, "supplier": p.supplier, "radii": [None if math.isinf(r) else r for r in p.radii],
               "thickness": list(p.thicknesses), "glass": [g.as_dict() for g in p.glasses],
               "diameter": p.diameter, "focal_length": p.focal_length, "note": p.note}
        if p.variants:
            out["variants"] = list(p.variants)
        return out


@dataclass(frozen=True)
class StockList:
    """The parts of one list, and where it came from."""

    parts: Tuple[StockLens, ...]
    supplier: str = ""
    source: str = ""

    def __len__(self) -> int:
        return len(self.parts)

    def __iter__(self):
        return iter(self.parts)

    def part(self, number: str) -> StockLens:
        """The part of that number."""
        for p in self.parts:
            if p.part == number:
                return p
        raise KeyError(f"no part {number!r} in the list")


# --- optics of a part -------------------------------------------------------------------------------------

def paraxial_focal_length(radii: Sequence[float], thicknesses: Sequence[float], indices: Sequence[float]) -> float:
    """The paraxial (effective) focal length of surfaces in air, by a y-nu trace of a ray parallel to the axis.

    Raises:
        ValueError: lengths that do not fit (one radius more than layers), or an afocal part.
    """
    if len(radii) != len(thicknesses) + 1 or len(indices) != len(thicknesses):
        raise ValueError("one radius more than thicknesses, one index per thickness")
    media = [1.0] + [float(n) for n in indices] + [1.0]
    y, nu = 1.0, 0.0
    for k, r in enumerate(radii):
        c = 0.0 if math.isinf(r) else 1.0 / r
        nu = nu - y * c * (media[k + 1] - media[k])
        if k < len(thicknesses):
            y = y + thicknesses[k] * nu / media[k + 1]
    if nu == 0:
        raise ValueError("an afocal part has no focal length")
    return -1.0 / nu


def thin_power(n: float, r1: float, r2: float) -> float:
    """(n − 1)(1/r₁ − 1/r₂)."""
    c1 = 0.0 if math.isinf(r1) else 1.0 / r1
    c2 = 0.0 if math.isinf(r2) else 1.0 / r2
    return (n - 1.0) * (c1 - c2)


def shape_factor(r1: float, r2: float) -> float:
    """(c₁ + c₂)/(c₁ − c₂): +1 plano-convex with its curve in front, −1 with it behind, 0 equi."""
    c1 = 0.0 if math.isinf(r1) else 1.0 / r1
    c2 = 0.0 if math.isinf(r2) else 1.0 / r2
    if c1 == c2:
        return math.inf if c1 != 0 else 0.0
    return (c1 + c2) / (c1 - c2)


# --- the procedure's steps --------------------------------------------------------------------------------

def split_plano(r1: float, r2: float, thickness: float, *, share: float = 0.5) -> Tuple[Tuple[float, float, float],
                                                                                         Tuple[float, float, float]]:
    """One element as two plano pieces (§15.1): ``(r1, inf, t1)`` and ``(inf, r2, t2)``, the thickness shared
    ``share`` : ``1 − share``. In the thin limit the two powers add to the element's.

    Raises:
        ValueError: a share outside (0, 1), a thickness not positive, or an element already plano on a side.
    """
    if not 0 < share < 1:
        raise ValueError(f"share is in (0, 1), got {share}")
    if not thickness > 0:
        raise ValueError(f"the thickness must be positive, got {thickness}")
    if math.isinf(r1) or math.isinf(r2):
        raise ValueError("an element with a plano face is already one plano piece")
    return (r1, math.inf, thickness * share), (math.inf, r2, thickness * (1 - share))


def nearly_equi(r1: float, r2: float, tolerance: float = 0.15) -> bool:
    """True if the radii are of opposite sign and within ``tolerance`` (relative) of equal: §15.1's element made
    equi-convex or equi-concave instead of split."""
    if math.isinf(r1) or math.isinf(r2) or r1 * r2 > 0:
        return False
    return abs(abs(r1) - abs(r2)) <= tolerance * max(abs(r1), abs(r2))


def equi_radius(r1: float, r2: float) -> float:
    """The front radius R of the equi lens (R, −R) of the same thin power: 2/R = 1/r₁ − 1/r₂."""
    c = (0.0 if math.isinf(r1) else 1.0 / r1) - (0.0 if math.isinf(r2) else 1.0 / r2)
    if c == 0:
        raise ValueError("an element of no power has no equi radius")
    return 2.0 / c


IndexOf = Union[Callable[[StockGlass], float], Mapping[str, float]]


def _index(n_of: IndexOf, g: StockGlass) -> float:
    if callable(n_of):
        return float(n_of(g))
    if g.name in n_of:
        return float(n_of[g.name])
    raise KeyError(f"no index given for glass {g.name!r}")


def part_focal_length(part: StockLens, n_of: Optional[IndexOf] = None) -> float:
    """The part's focal length: from the indices ``n_of`` gives (a function of the glass, or a mapping from its
    name), else the supplier's quoted value.

    Raises:
        ValueError: neither given.
    """
    if n_of is not None:
        return part.focal_length_at([_index(n_of, g) for g in part.glasses])
    if part.focal_length is None:
        raise ValueError(f"{part.part}: no quoted focal length and no indices to compute one")
    return float(part.focal_length)


@dataclass(frozen=True)
class Match:
    """A part offered for an element: its focal length and its power's miss, relative to the element's."""

    part: StockLens
    focal_length: float
    miss: float


def nearest_parts(parts: Sequence[StockLens], focal_length: float, *, n_of: Optional[IndexOf] = None,
                  shapes: Optional[Sequence[str]] = None, diameter_at_least: Optional[float] = None,
                  singlets_only: bool = True, count: int = 5) -> List[Match]:
    """The parts nearest in power to an element of ``focal_length``, of the same sign, nearest first.

    The miss is |φ_part − φ| / |φ|. ``shapes`` keeps only those shapes (`StockLens.shape`); a part whose
    diameter is not given passes ``diameter_at_least``.
    """
    if focal_length == 0 or math.isinf(focal_length):
        raise ValueError("an element of no power has no nearest part")
    phi = 1.0 / focal_length
    out = []
    for p in parts:
        if singlets_only and p.layers > 1:
            continue
        if shapes is not None and p.shape not in shapes:
            continue
        if diameter_at_least is not None and p.diameter is not None and p.diameter < diameter_at_least:
            continue
        f = part_focal_length(p, n_of)
        if f * focal_length <= 0:
            continue
        out.append(Match(p, f, abs(1.0 / f - phi) / abs(phi)))
    out.sort(key=lambda m: m.miss)
    return out[:count]


def orientation(part: StockLens, r1: float, r2: float) -> bool:
    """True if the part stands best for the element (r1, r2) turned round: the nearer shape factor (a plano
    face where the element has its plano face)."""
    if part.layers > 1:
        raise ValueError("orientation is chosen for a singlet; turn a doublet by hand")
    x = shape_factor(r1, r2)
    xp = shape_factor(*part.radii)
    return abs(-xp - x) < abs(xp - x)


def substitution_order(powers: Sequence[float], fitted: Sequence[bool]) -> List[int]:
    """The unfitted elements' indices, strongest |power| first (§15.1: the strongest is replaced first)."""
    if len(powers) != len(fitted):
        raise ValueError("one power per element")
    return sorted((i for i in range(len(powers)) if not fitted[i]), key=lambda i: -abs(powers[i]))


# --- the JSON list ----------------------------------------------------------------------------------------

def _radius(v: Any, where: str) -> float:
    if v is None or (isinstance(v, str) and v.strip().lower() in PLANO_WORDS):
        return math.inf
    try:
        r = float(v)
    except (TypeError, ValueError):
        raise StockListError(f"{where}: a radius is a number, null or 'plano', got {v!r}") from None
    if r == 0 or math.isnan(r):
        raise StockListError(f"{where}: a radius of {v!r} (a plano face is null)")
    return r


def _number(v: Any, where: str, *, optional: bool) -> Optional[float]:
    if v is None:
        if optional:
            return None
        raise StockListError(f"{where} is missing")
    try:
        return float(v)
    except (TypeError, ValueError):
        raise StockListError(f"{where}: a number, got {v!r}") from None


def _glass(v: Any, catalogue: str, where: str) -> StockGlass:
    if isinstance(v, str) and v.strip():
        return StockGlass(v.strip(), catalogue)
    if isinstance(v, Mapping) and isinstance(v.get("name"), str) and v["name"].strip():
        return StockGlass(v["name"].strip(), str(v.get("catalogue", catalogue)))
    raise StockListError(f"{where}: a glass is a name or {{'name', 'catalogue'}}, got {v!r}")


def _listed(v: Any, where: str) -> List[Any]:
    if isinstance(v, (list, tuple)):
        return list(v)
    if v is None:
        raise StockListError(f"{where} is missing")
    return [v]


def load_stock_list(source: Union[str, Path, Mapping[str, Any]]) -> StockList:
    """A stock list from a JSON file, a JSON string or its parsed dictionary, every field checked.

    Raises:
        StockListError: the format or version not this one, a part without a number, radii, thicknesses or
            glasses that do not fit, a number that is not one, a part number listed twice (as a part or as a
            variant, so one lens is never offered twice); each naming the part and the field.
    """
    where_from = ""
    if isinstance(source, Mapping):
        data: Any = source
    else:
        text = str(source)
        if isinstance(source, Path) or not text.lstrip().startswith("{"):
            where_from = str(source)
            text = Path(source).read_text(encoding="utf-8")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise StockListError(f"not JSON: {exc}") from None
    if not isinstance(data, Mapping):
        raise StockListError("a stock list is a JSON object")
    if data.get("format", FORMAT) != FORMAT:
        raise StockListError(f"format {data.get('format')!r}, not {FORMAT!r}")
    if int(data.get("version", VERSION)) != VERSION:
        raise StockListError(f"version {data.get('version')!r}; this reader reads version {VERSION}")
    supplier = str(data.get("supplier", ""))
    catalogue = str(data.get("catalogue", "schott"))
    raw = data.get("parts")
    if not isinstance(raw, list) or not raw:
        raise StockListError("'parts' is a non-empty list")
    parts = []
    seen = set()
    for i, e in enumerate(raw):
        if not isinstance(e, Mapping):
            raise StockListError(f"part {i}: an object")
        number = e.get("part")
        if not isinstance(number, (str, int)) or str(number).strip() == "":
            raise StockListError(f"part {i}: 'part' (the part number) is missing")
        number = str(number).strip()
        where = f"part {number}"
        if number in seen:
            raise StockListError(f"{where}: listed twice")
        seen.add(number)
        radii = tuple(_radius(r, f"{where}, radii") for r in _listed(e.get("radii"), f"{where}, radii"))
        thick = tuple(_number(t, f"{where}, thickness", optional=False) for t in _listed(e.get("thickness"),
                                                                                           f"{where}, thickness"))
        glasses = tuple(_glass(g, catalogue, f"{where}, glass") for g in _listed(e.get("glass"), f"{where}, glass"))
        parts.append(StockLens(str(e.get("supplier", supplier)), number, radii, thick, glasses,  # type: ignore[arg-type]
                               _number(e.get("diameter"), f"{where}, diameter", optional=True),
                               _number(e.get("focal_length"), f"{where}, focal_length", optional=True),
                               str(e.get("note", "")),
                               variants=tuple(str(v) for v in _listed(e.get("variants") or [number],
                                                                      f"{where}, variants") if str(v) != number)))
    numbers = {(p.supplier, p.part) for p in parts}
    variants: Dict[Tuple[str, str], str] = {}
    for p in parts:
        for v in p.variants:
            if (p.supplier, v) in numbers:
                raise StockListError(f"part {p.part}: variant {v} is listed as a part too")
            if (p.supplier, v) in variants:
                raise StockListError(f"part {p.part}: variant {v} is already a variant of part {variants[(p.supplier, v)]}")
            variants[(p.supplier, v)] = p.part
    return StockList(tuple(parts), supplier, where_from)


def stock_list_dict(parts: Sequence[StockLens], *, supplier: str = "", catalogue: str = "schott") -> Dict[str, Any]:
    """The parts as the JSON list's dictionary (`load_stock_list` reads it back)."""
    return {"format": FORMAT, "version": VERSION, "supplier": supplier, "catalogue": catalogue,
            "parts": [p.as_dict() for p in parts]}


__all__: List[str] = ["FORMAT", "Match", "SOURCE_15", "StockGlass", "StockLens", "StockList", "StockListError",
                      "VERSION", "equi_radius", "load_stock_list", "nearest_parts", "nearly_equi", "orientation",
                      "paraxial_focal_length", "part_focal_length", "shape_factor", "split_plano",
                      "stock_list_dict", "substitution_order", "thin_power"]
