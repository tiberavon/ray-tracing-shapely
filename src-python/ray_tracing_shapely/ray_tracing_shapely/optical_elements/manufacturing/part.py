"""
Python-specific module: part -- a designed element and the material it is to be moulded in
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
MOLDED PART -- one design, one material, one index
===============================================================================
A designed element is built from its refractive index (`KC2`). A moulded
part's index is its material's: `MoldedPart` pairs the two and checks that
they agree, so the optical model and the moulding model read one n.

**The check.** The element's index at the d line is its ``refIndex``, or,
when its scene simulates colours, the Cauchy value at 587.56 nm. It must
equal the material's n_d within half the glass code's last digit (5e-4).
A design made at another index (the books' examples are often at n = 1.5)
is refused, naming both indices. A deliberate difference is allowed when
``index_reason`` says why, and the reason is kept in ``warnings``.

**Why beside the element, not on it.** The scene file rebuilds a designed
element from its recipe and compares ``serialize()``: an attribute set after
construction would not be saved, and would be lost silently on reopening.
The part therefore holds the element and the material side by side, and the
element is unchanged.
===============================================================================
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

from .materials import D_LINE_NM, MoldingMaterial, material
from .sourced import ManufacturingError

#: Half the last digit of a glass code's n_d: the precision to which the code states the index.
INDEX_TOLERANCE = 5e-4


def index_at_d(element: Any) -> float:
    """An element's refractive index at the d line: ``refIndex``, plus Cauchy's B / λ_d² when colours are simulated.

    Raises:
        ManufacturingError: an object without a refractive index.
    """
    n = getattr(element, "refIndex", None)
    if not isinstance(n, (int, float)):
        raise ManufacturingError(f"{type(element).__name__} has no refractive index (refIndex); a molded part is "
                                 "a glass")
    scene = getattr(element, "scene", None)
    if scene is not None and getattr(scene, "simulate_colors", False):
        b = getattr(element, "cauchyB", 0.0) or 0.0
        return float(n) + float(b) / (D_LINE_NM / 1000.0) ** 2
    return float(n)


@dataclass
class MoldedPart:
    """A designed element and its material, their indices checked to agree.

    Args:
        element: The designed element (a glass: it has ``refIndex``).
        material: A `MoldingMaterial` or its key (``"PMMA"``).
        index_reason: Why the element's index differs from the material's, when it does on purpose.
        index_tolerance: The largest difference accepted without a reason.

    Raises:
        ManufacturingError: the indices differ and no reason is given.
    """

    element: Any
    material: Union[MoldingMaterial, str]
    index_reason: Optional[str] = None
    index_tolerance: float = INDEX_TOLERANCE
    warnings: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if isinstance(self.material, str):
            self.material = material(self.material)
        n = index_at_d(self.element)
        diff = n - self.material.n_d
        if abs(diff) > self.index_tolerance:
            msg = (f"{self.name}: built with n = {n:.4f} at the d line; {self.material.key} has n_d = "
                   f"{self.material.n_d:.3f} (glass code {self.material.glass_code})")
            if not (self.index_reason and self.index_reason.strip()):
                raise ManufacturingError(msg + ": build it with n = material.n_d, or give index_reason")
            self.warnings.append(f"{msg}; kept because: {self.index_reason.strip()}")

    @property
    def name(self) -> str:
        return str(getattr(self.element, "name", None) or type(self.element).__name__)

    @property
    def index(self) -> float:
        """The element's index at the d line."""
        return index_at_d(self.element)

    def as_dict(self) -> Dict[str, Any]:
        return {"element": self.name, "element_type": type(self.element).__name__, "index_at_d": self.index,
                "material": self.material.as_dict(), "warnings": list(self.warnings)}
