"""
Python-specific module: sourced -- a manufacturing number with its unit, its source and its mark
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
SOURCED -- every manufacturing number says where it came from
===============================================================================
A moulding estimate mixes three kinds of number: values read from a cited
table (Schaub's materials and tolerances), engineering defaults nobody has
calibrated yet, and values the user supplies for a particular grade or
moulder. Printed side by side they look equally trustworthy. So every
number this component hands on is a `Constant`: its value, its unit, its
source and its mark (`KD1`):

- ``"cited"``: read from the table named in ``source``;
- ``"assumed"``: a representative default, to be calibrated before it is
  trusted;
- ``"override"``: supplied by the caller, with the caller's source.

A value the table leaves blank is not filled in from a similar material
(`C-MFG-08`): asking for it raises `ManufacturingError`, unless the caller
passes an `Override`, which the result records.

**Units.** An override names its unit, and the unit must be the one the
constant is kept in ("ppm/°C", "mm²/s", "°C", ...). The check is on the
unit's spelling, not through pint: temperatures and per-degree rates are
offset units that pint converts awkwardly, and the data must import without
the radiometry extra.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

#: The marks a `Constant` can carry.
#: How a number is known: read from a source, assumed (to calibrate), fitted to a source's datum, or the caller's.
MARKS = ("cited", "assumed", "fitted", "override")


class ManufacturingError(ValueError):
    """A manufacturing quantity that cannot be given as asked, with the reason."""


@dataclass(frozen=True)
class Constant:
    """A number with its unit, its source and its mark (``"cited"``, ``"assumed"``, ``"fitted"`` or ``"override"``)."""

    name: str
    value: Any
    unit: str
    source: str
    mark: str

    def __post_init__(self) -> None:
        if self.mark not in MARKS:
            raise ManufacturingError(f"{self.name}: mark {self.mark!r} is not one of {', '.join(MARKS)}")

    def as_dict(self) -> Dict[str, Any]:
        value = self.value.as_dict() if hasattr(self.value, "as_dict") else self.value
        return {"name": self.name, "value": value, "unit": self.unit, "source": self.source,
                "mark": self.mark}


@dataclass(frozen=True)
class Override:
    """A value the caller supplies in place of a missing or default one: its unit and its source are required."""

    value: Any
    unit: str
    source: str

    def __post_init__(self) -> None:
        if not str(self.source).strip():
            raise ManufacturingError("an override needs a source (a datasheet, a measured part, a moulder's value)")


def resolve(name: str, value: Any, unit: str, source: str, mark: str,
            override: Optional[Override] = None, *, owner: str = "") -> Constant:
    """The constant ``name``: the override if one is given, else the value, else `ManufacturingError`.

    Args:
        name: The constant's name, as the caller asked for it.
        value: The stored value, or None where the source gives none.
        unit: The unit the value is kept in.
        source: Where the stored value comes from.
        mark: The stored value's mark.
        override: The caller's value; its unit must be ``unit``.
        owner: Who holds the constant (a material's key), for the messages.

    Raises:
        ManufacturingError: no value and no override, or an override in another unit.
    """
    who = f"{owner}: " if owner else ""
    if override is not None:
        if override.unit != unit:
            raise ManufacturingError(f"{who}{name} is kept in {unit!r}; the override is in {override.unit!r}")
        return Constant(name, override.value, unit, override.source, "override")
    if value is None:
        raise ManufacturingError(f"{who}{source} gives no {name}; pass an Override with its unit "
                                 f"({unit!r}) and its source, rather than a similar material's value")
    return Constant(name, value, unit, source, mark)
