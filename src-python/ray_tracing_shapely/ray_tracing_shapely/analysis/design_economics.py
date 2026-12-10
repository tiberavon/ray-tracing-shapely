"""
Python-specific module: design_economics -- what a design's part costs per watt it delivers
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
A design's economics (`C-ECON-02`)
===============================================================================
`design_economics(name, parts, delivered)` puts a part's estimate (`estimate_part`: its cost band, Mäkinen's
model) beside what the design delivers, traced (`common_setups.delivered`): € per part and € per watt.

The watts are always a trace's (`Delivered`, with its Monte Carlo noise), never an ideal design's étendue
limit: an ideal number is refused. A module of several parts (a primary and a secondary) adds their costs, its
assembly and what is bought in (`module_cost`); its band is the sum of the parts' 5 % and 95 % points, which is
wider than the module's own band (the parts' draws are not independent of each other), and is said so.

`write_result` writes the record a closing review reads: the setups (`C-ECON-01`), the size, the performance and
the cost, as JSON.
===============================================================================
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple, Union

from .common_setups import Delivered


class EconomicsError(ValueError):
    """A cost of light asked from something that is not a part's estimate and a traced power."""


@dataclass(frozen=True)
class CostOfLight:
    """€ per part and € per watt delivered, as bands.

    Attributes:
        name: The design.
        cost: € per piece: ``low``, ``median``, ``high`` (the 5 %, 50 % and 95 % points of the cost band, summed
            over the parts, plus assembly and bought items).
        delivered: The traced power and its noise.
        per_w: € per watt: the cost band over the delivered power, widened by twice the power's noise.
        parts: Each part's name, count and band.
        notes: What the numbers lean on.
    """

    name: str
    cost: Dict[str, float]
    delivered: Delivered
    per_w: Dict[str, float]
    parts: List[Dict[str, Any]]
    notes: Tuple[str, ...]

    def describe(self) -> str:
        c, w = self.cost, self.per_w
        lines = [f"{self.name}: {c['median']:.3g} €/part ({c['low']:.3g}–{c['high']:.3g}); "
                 f"{self.delivered.describe()}",
                 f"  {w['median']:.3g} €/W ({w['low']:.3g}–{w['high']:.3g})"]
        return "\n".join(lines + [f"  note: {n}" for n in self.notes])

    def as_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "cost": dict(self.cost), "delivered": self.delivered.as_dict(),
                "per_w": dict(self.per_w), "parts": list(self.parts), "notes": list(self.notes),
                "describe": self.describe()}


def _band(estimate: Any) -> Dict[str, float]:
    band = getattr(estimate, "band", None)
    if band is None or not all(hasattr(band, k) for k in ("p05", "median", "p95")):
        raise EconomicsError(f"a part's cost is an estimate_part result (its cost band), got {type(estimate).__name__}")
    return {"low": float(band.p05), "median": float(band.median), "high": float(band.p95)}


def design_economics(name: str, parts: Union[Any, Sequence[Tuple[str, Any, int]]], delivered: Delivered, *,
                     assembly_eur: float = 0.0, bought_eur: float = 0.0,
                     notes: Sequence[str] = ()) -> CostOfLight:
    """A design's cost per part and per watt delivered.

    Args:
        name: The design.
        parts: One `PartEstimate`, or ``[(name, PartEstimate, count), ...]`` for a module.
        delivered: The traced power (`common_setups.delivered`); an ideal power is refused (`C-ECON-02`).
        assembly_eur: The module's assembly, € per module (``module_cost``'s ``assembly``).
        bought_eur: What is bought in, € per module.
        notes: The caller's notes, kept.
    """
    if not isinstance(delivered, Delivered):
        raise EconomicsError("the watts must be a trace's (a Delivered, with its noise), not "
                             f"{type(delivered).__name__}: an ideal power is not a design's (C-ECON-02)")
    if delivered.rays <= 0:
        raise EconomicsError("the delivered power was traced with no rays")
    rows = [("part", parts, 1)] if not isinstance(parts, (list, tuple)) else list(parts)
    out_parts, cost = [], {"low": 0.0, "median": 0.0, "high": 0.0}
    for part_name, est, count in rows:
        b = _band(est)
        out_parts.append({"name": part_name, "count": int(count), **b})
        for k in cost:
            cost[k] += b[k] * int(count)
    extra = float(assembly_eur) + float(bought_eur)
    for k in cost:
        cost[k] += extra
    kept = list(notes)
    if len(rows) > 1:
        kept.append("the module's band is the sum of its parts' 5 % and 95 % points: wider than its own")
    if extra:
        kept.append(f"assembly {assembly_eur:.3g} € and bought items {bought_eur:.3g} € per module included")
    p, s = delivered.power_w, delivered.sigma_w
    if p <= 0:
        per_w = {"low": math.inf, "median": math.inf, "high": math.inf}
        kept.append("nothing delivered: the cost per watt is infinite")
    else:
        lo_p, hi_p = p + 2 * s, max(p - 2 * s, p * 1e-6)
        per_w = {"low": cost["low"] / lo_p, "median": cost["median"] / p, "high": cost["high"] / hi_p}
    return CostOfLight(name, cost, delivered, per_w, out_parts, tuple(kept))


def _plain(value: Any) -> Any:
    if hasattr(value, "as_dict"):
        return _plain(value.as_dict())
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if hasattr(value, "tolist"):
        return value.tolist()
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def write_result(path: Any, record: Dict[str, Any]) -> Path:
    """Write a notebook's result record as JSON (objects with ``as_dict`` written through it)."""
    for key in ("example", "setups", "economics"):
        if key not in record:
            raise EconomicsError(f"a result record needs {key!r} (the example, its setups and its economics)")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(_plain(record), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def read_result(path: Any) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


__all__ = ["CostOfLight", "EconomicsError", "design_economics", "read_result", "write_result"]
