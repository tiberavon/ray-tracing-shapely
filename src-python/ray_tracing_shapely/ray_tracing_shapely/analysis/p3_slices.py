"""
Python-specific module: p3 slices -- an extruded optic traced in 3D by the 2D engine, one momentum at a time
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
PYTHON-SPECIFIC MODULE: p3 slices
===============================================================================
Inside an extruded optic (`generators.Extrude`) every ray keeps p₃ = n cos γ₃,
its optical momentum along the extrusion (Chaves eq. 17.19–17.21). Its
projection on the section is then an ordinary 2D ray in media of *apparent*
index n* = √(n² − p₃²) (eq. 17.22), and it refracts by n*₁ sin β₁ = n*₂ sin β₂
(eq. 17.17), with n*_air = √(1 − p₃²). So a *slice* is the scene with each
glass's index replaced, through `get_ref_index_at` so a Cauchy glass is sliced
per wavelength, by

    n_slice = √(n² − p₃²) / √(1 − p₃²)

relative to air, which the tracer takes as 1. Total internal reflection
follows by itself. For n = 1.5 that is 1.50 at p₃ = 0, 1.63 at 0.5, 1.86 at
0.7: a skew ray sees a stronger glass than the one designed. Mirrors are not
changed: an extrusion of mirrors gives every slice the 2D scene's paths.

**A slice is part of the scene.** `slice_scene` copies the scene and marks
the copy with its p₃. The scene file keeps the mark (``p3_slice``), and
reading a file re-applies it, so a slice survives the copies the analyses
trace (flux tubes, edge bundles).

**What a slice gives exactly, and what it does not.**

- **Exact:** every projected path, which surfaces a ray meets and in what
  order, total internal reflection, and the in-section optical path
  S* = ∫ n* ds. The 2D tracer's S on a slice is S*/n*_air, so `in_section`
  multiplies by n*_air.
- **Not exact: the Fresnel power at a glass, for p₃ ≠ 0.** The tracer's
  s-polarised reflectance on a slice is the 3D one, since n cos θ = n* cos β
  at every interface. Its p-polarised reflectance is not. At normal
  incidence from air on n = 1.5 at p₃ = 0.7 the slice reflects 9.0 % and the
  solid 5.0 % (`KW-SYM-01`). A sum of powers through glass is therefore
  approximate away from p₃ = 0; one through mirrors only is exact.

**The source, per slice, derived.** Each 2D source stands for a source
extruded with the optics, and its 3D directions are split by p₃:

- **An isotropic filament** along x₃ (a 2D `PointSource`): directions uniform
  on the sphere, which is uniform in p₃ on [−1, 1] (Archimedes) and uniform
  in the azimuth about x₃. Each slice is the 2D point source as it is
  (isotropic in the section), with weight density 1/2 in p₃.
- **A Lambertian strip** (a 2D `Beam` with ``lambert``): its directions are
  uniform in (p₁, p₃) over the unit disc. At one p₃, p₁ is uniform in
  ±√(1 − p₃²), so the section sees a 2D Lambertian (uniform in sin φ), and
  the slice's weight density is (2/π)√(1 − p₃²): its 2D étendue 2a√(1 − p₃²)
  over the solid's πa.

n* depends on p₃², so ±p₃ give one slice. `slice_weights` places the slices
at the midpoints of [0, 1) and gives each the exact weight of its cell
(both signs), so the weights sum to 1. `sum_over_slices` measures each slice
and adds them by those weights: the 3D answer, as a fraction of the source's
power, for whatever the measure returns as one.

Refused: a scene whose optics are not all extruded (`generators.scene_group`),
|p₃| ≥ 1, and a gradient-index glass (its index is not read through one
call).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Sequence, Tuple

#: The source models whose slice weights are derived (the module docstring).
SOURCES = ("isotropic", "lambertian")


class SliceError(ValueError):
    """A scene or a p₃ that cannot be sliced, with the reason."""


def apparent_ratio(n: float, p3: float) -> float:
    """The index a slice gives a glass of index ``n``, relative to air: √(n² − p₃²)/√(1 − p₃²)."""
    if p3 == 0.0:
        return n
    return math.sqrt(n * n - p3 * p3) / math.sqrt(1.0 - p3 * p3)


def _glasses(scene: Any) -> List[Any]:
    return [o for o in getattr(scene, "objs", []) if callable(getattr(o, "get_ref_index_at", None))]


def apply(scene: Any, p3: float) -> Any:
    """Make ``scene`` (in place) the slice at ``p3``: each glass's index read through the apparent
    ratio, and the scene marked, so its scene file keeps it. Called by `slice_scene`, and by the
    scene file when it reads a slice."""
    p3 = float(p3)
    if not (math.isfinite(p3) and abs(p3) < 1.0):
        raise SliceError(f"p3 is a momentum along the extrusion, |p3| < 1 in air; got {p3!r}")
    for g in _glasses(scene):
        if "grin" in type(g).__name__.lower() or hasattr(g, "refIndexFn"):
            raise SliceError(f"{g.name!r} is a gradient-index glass: a slice reads one index per glass")
        if getattr(g, "_p3_base", None) is None:
            g._p3_base = type(g).get_ref_index_at.__get__(g, type(g))   # the glass's own index, per ray

        def sliced(point: Any, ray: Any, _g: Any = g) -> float:
            n = _g._p3_base(point, ray)
            if abs(p3) >= n:
                raise SliceError(f"p3 = {p3} is not below the index of {_g.name!r} ({n})")
            return apparent_ratio(n, p3)
        g.get_ref_index_at = sliced
    scene.p3_slice = p3
    return scene


def slice_of(scene: Any) -> Optional[float]:
    """The p₃ a scene is a slice at, or None for a plain scene."""
    v = getattr(scene, "p3_slice", None)
    return float(v) if v is not None else None


def _check_extruded(scene: Any) -> None:
    from ..optical_elements.generators import scene_group  # noqa: PLC0415
    g = scene_group(scene)
    if g.continuous != "translation":
        why = "; ".join(g.notes) or "they do not share one"
        raise SliceError(f"p3 slices are for an extruded optic: every optic must declare an extrusion "
                         f"(generators.declare); here {why}")


def slice_scene(scene: Any, p3: float, check: bool = True) -> Any:
    """A copy of ``scene`` (through its scene file) as the slice at ``p3``.

    Args:
        scene: The scene; not changed.
        p3: The momentum along the extrusion, |p3| < 1.
        check: Refuse a scene whose optics are not all extruded (default).
    """
    from . import scene_file as sf  # noqa: PLC0415
    if check:
        _check_extruded(scene)
    if slice_of(scene) is not None:
        raise SliceError(f"the scene is already the slice at p3 = {slice_of(scene)}; slice the plain scene")
    copy = sf.scene_from_dict(sf.scene_to_dict(scene))
    return apply(copy, p3)


def in_section(opl_slice: float, p3: float) -> float:
    """The in-section optical path ∫ n* ds from a slice's traced S (which is S*/n*_air)."""
    return opl_slice * math.sqrt(1.0 - p3 * p3)


def slice_weights(source: str = "isotropic", slices: int = 16) -> List[Tuple[float, float]]:
    """``(p3, weight)`` per slice: midpoints of [0, 1), each weighted by its cell's exact share of
    the source's power over both signs of p₃ (the module docstring); the weights sum to 1."""
    if source not in SOURCES:
        raise SliceError(f"source is one of {', '.join(SOURCES)}, got {source!r}")
    slices = int(slices)
    if slices < 1:
        raise SliceError(f"slices is at least 1, got {slices}")

    def cdf(p: float) -> float:                         # the share of the source with |p3| below p
        if source == "isotropic":
            return p
        return (2.0 / math.pi) * (p * math.sqrt(1.0 - p * p) + math.asin(p))

    edges = [k / slices for k in range(slices + 1)]
    return [((a + b) / 2, cdf(b) - cdf(a)) for a, b in zip(edges, edges[1:])]


@dataclass(frozen=True)
class SliceSum:
    """A measure summed over slices: the 3D answer, and each slice's part of it.

    Attributes:
        source: The source model the weights are for.
        p3: The slices' momenta.
        weights: Their weights (summing to 1).
        values: The measure on each slice.
        total: Σ weight × value.
        fresnel_exact: Whether the slices' Fresnel powers are the solid's: True for a scene of
            mirrors only, False where light crosses a glass at p₃ ≠ 0 (`KW-SYM-01`).
        note: What the total is, and how far it can be trusted.
    """

    source: str
    p3: Tuple[float, ...]
    weights: Tuple[float, ...]
    values: Tuple[float, ...]
    total: float
    fresnel_exact: bool
    note: str

    def as_dict(self) -> dict:
        return {"source": self.source, "slices": [{"p3": p, "weight": w, "value": v}
                                                  for p, w, v in zip(self.p3, self.weights, self.values)],
                "total": self.total, "fresnel_exact": self.fresnel_exact, "note": self.note}


def sum_over_slices(scene: Any, measure: Callable[[Any], float], source: str = "isotropic",
                    slices: int = 16, p3_values: Optional[Sequence[Tuple[float, float]]] = None) -> SliceSum:
    """``measure`` on each slice of an extruded scene, added by the source's slice weights.

    Args:
        scene: The plain scene; its optics must all be extruded.
        measure: A function of a slice scene returning a number, as a fraction of its source's power
            (a detector's share, say), so that the weighted sum is the solid's.
        source: ``"isotropic"`` (a 2D point source as an isotropic filament) or ``"lambertian"`` (a
            Lambertian strip): which weights.
        slices: How many slices (midpoints of [0, 1)).
        p3_values: ``(p3, weight)`` pairs instead of `slice_weights`'.
    """
    _check_extruded(scene)
    pairs = list(p3_values) if p3_values is not None else slice_weights(source, slices)
    values = tuple(float(measure(slice_scene(scene, p, check=False))) for p, _ in pairs)
    weights = tuple(w for _, w in pairs)
    total = sum(w * v for w, v in zip(weights, values))
    glass = bool(_glasses(scene))
    note = (f"the solid's {'power share' if not glass else 'share'} summed over {len(pairs)} slices of p3 "
            f"({source} source)")
    if glass:
        note += ("; the paths and total internal reflection are exact, the Fresnel powers through glass at "
                 "p3 != 0 are the slices', not the solid's (KW-SYM-01)")
    return SliceSum(source, tuple(p for p, _ in pairs), weights, values, total, not glass, note)


__all__ = ["SOURCES", "SliceError", "SliceSum", "apparent_ratio", "apply", "in_section", "slice_of",
           "slice_scene", "slice_weights", "sum_over_slices"]
