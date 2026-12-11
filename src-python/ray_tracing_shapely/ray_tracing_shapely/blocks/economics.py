"""
Python-specific module: block economics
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
From a design to its tolerances and its cost, as blocks
===============================================================================
    assemble -> tolerance_sensitivity            (can it be made this loosely?)
    assemble -> part_estimate --+
    a delivered power ----------+-> cost_of_light (what does a watt cost?)
    a far-field tally ----------> beam_metrics    (what beam does it make?)

Each block is a library function under the block surface's types:
`tolerance_sensitivity`, `estimate_part`, `design_economics`, `beam_metrics`.

- **Lengths are millimetres**, the block surface's scene unit, so the part is
  the size it is drawn: there is no scale to give (`C-MFG-14`'s scale is 1 mm
  per unit, from that).
- **How the section becomes a solid** is the element's own where it declares
  it, else the axis it is turned about (``axis_point`` and
  ``axis_direction``), or for an estimate the length it is drawn out to. It is
  never guessed: without one, the block refuses.
- **The delivered power is a traced one, in watts** (`Delivered`, `C-ECON-02`),
  as a 3D trace's `delivered` gives it. A 2D detector's reading is refused: its
  power is the scene's brightness, not watts (`KW-UNITS-02`).
- **The far field is read, not made**: a tally is summed from 3D rays, which a
  2D scene does not have.
===============================================================================
"""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Sequence

from ..optical_elements.manufacturing.materials import list_materials
from ..optical_elements.manufacturing.sourced import ManufacturingError
from ..optical_elements.manufacturing.tolerances import tolerance_set_names
from .registry import block
from .types import (
    BOOL, COST_OF_LIGHT, DELIVERED, DIRECTION, FAR_FIELD_TALLY, INTEGER, JSON, NUMBER, PART_ESTIMATE, POSITION,
    SCENE, TEXT, BlockTypeError, Choice, ListOf, Optional_, Quantity,
)

DEGREES = Quantity("deg")
WATTS = Quantity("W")
AT_1M = Quantity("mW/cm^2")

#: The materials a part can be estimated in: those whose cooling is known.
MATERIALS = [m["key"] for m in list_materials() if m["thermal"]]

#: At most this many traces in one `tolerance_sensitivity`: what its time is estimated from.
TRACES_PER_SENSITIVITY = 30

_AXIS = {
    "axis_point": (Optional_(POSITION), "a point of the axis the section is turned about, [x, y] in mm; only if neither "
                                        "the element nor the scene has one"),
    "axis_direction": (Optional_(DIRECTION), "that axis's direction, [dx, dy]"),
}


def _plain(value: Any) -> Any:
    """Plain JSON; a number that is not finite is null."""
    if hasattr(value, "as_dict"):
        return _plain(value.as_dict())
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if hasattr(value, "tolist"):
        return _plain(value.tolist())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _element(scene: Any, name: str, who: str) -> Any:
    found = scene.get_object_by_name(name)
    if found is None:
        named = sorted(o.name for o in scene.objs if o.name)
        raise BlockTypeError(f"{who}: no object named {name!r}; the scene has: {', '.join(named) or 'none named'}")
    return found


def _axis(point: Any, direction: Any, who: str, scene: Any, obj: Any) -> Any:
    """The axis given; else, for an element that declares none, the scene's, if it has one only."""
    from ..optical_elements.generators import generator_of  # noqa: PLC0415
    from ..optical_elements.symmetry import scene_axes  # noqa: PLC0415
    if (point is None) != (direction is None):
        raise BlockTypeError(f"{who}: an axis is axis_point and axis_direction together")
    if point is not None:
        return tuple(point), tuple(direction)
    axes = list(scene_axes(scene).values())
    if generator_of(obj) is not None or len(axes) != 1:
        return None
    return tuple(axes[0].point), tuple(axes[0].direction)


@block(inputs={"scene": (SCENE, "the scene, its light in it"),
               "element": (TEXT, "the glass's name in the scene"),
               "detector": (TEXT, "the detector's name: the light crossing its front is what the part is judged by"),
               "tolerance_set": (Choice(tolerance_set_names()), "the table of tolerances"),
               "min_power": (Optional_(NUMBER), "the least power still good, as a share of the design's (0.95)"),
               "max_shape": (Optional_(NUMBER), "the largest change still good of the pattern over its mean (0.2); "
                                                "give min_power, max_shape or both"),
               **_AXIS,
               "max_rays": (INTEGER, "the most ray segments of each trace; about 20 traces are made")},
       outputs={"passed": BOOL, "worst": NUMBER, "worst_tolerance": TEXT, "report": JSON})
def tolerance_sensitivity(scene: Any, element: str, detector: str, tolerance_set: str,
                          min_power: Optional[float] = None, max_shape: Optional[float] = None,
                          axis_point: Any = None, axis_direction: Any = None, max_rays: int = 100_000
                          ) -> Dict[str, Any]:
    """Which tolerance hurts a part most: each alone at its limits, re-traced, against a specification.

    Args:
        scene: The scene; it is not changed.
        element: The glass's name.
        detector: The detector's name. It is taken out of the traced scenes: only its place is used.
        tolerance_set: The table (`tolerances.tolerance_set_names`).
        min_power, max_shape: The specification (`Spec`).
        axis_point, axis_direction: The element's axis of revolution, if it declares none.
        max_rays: The most segments of each trace.

    Returns:
        ``passed`` (every tolerance alone stays within the specification, the radii's springing
        included), ``worst`` (the largest use of the specification: 1 at its edge),
        ``worst_tolerance``, and the whole ``report``.

    Raises:
        BlockTypeError: With `tolerance_sensitivity`'s reason.
    """
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..analysis.measured_field import MeasuredFieldError  # noqa: PLC0415
    from ..analysis.tolerance_mc import Spec, ToleranceError  # noqa: PLC0415
    from ..analysis.tolerance_mc import tolerance_sensitivity as sensitivity  # noqa: PLC0415
    who = "tolerance_sensitivity"
    obj = _element(scene, element, who)
    det = _element(scene, detector, who)
    if not hasattr(det, "get_hit_records"):
        raise BlockTypeError(f"{who}: {detector!r} is a {type(det).__name__}, not a detector")
    if hasattr(det, "radius"):
        raise BlockTypeError(f"{who}: {detector!r} is round; the light is counted on a straight one")
    ends = [[det.p1["x"], det.p1["y"]], [det.p2["x"], det.p2["y"]]]
    # the light a detector's front takes crosses p1 -> p2 from left to right; a receiver's, from right to left
    receiver = ends[::-1] if det.twoSided or det.absorbingSide == 1 else ends
    axis = _axis(axis_point, axis_direction, who, scene, obj)
    try:
        # without the detector, whose crossing cuts a ray in two on the very line the power is counted on
        bare = sf.scene_from_dict(sf.scene_to_dict(scene))
        bare.remove_object(bare.get_object_by_name(detector))
        out = sensitivity(bare, element, receiver, tolerance_set, 1.0, spec=Spec(min_power, max_shape), axis=axis,
                          max_rays=max_rays)
    except (ToleranceError, ManufacturingError, MeasuredFieldError, sf.SceneFileError) as exc:
        hint = (f"; does {detector!r} face the light? Swapping its p1 and p2 turns it round"
                if "no light crosses" in str(exc) else "")
        raise BlockTypeError(f"{who}: {exc}{hint}") from None
    rows = sorted([*out.rows, *out.springing], key=lambda r: -r.used)
    if not rows:
        raise BlockTypeError(f"{who}: {tolerance_set!r} has no tolerance that can be traced on {element!r}")
    if not math.isfinite(rows[0].used):
        raise BlockTypeError(f"{who}: {rows[0].axis.label} at its limit leaves no light on the detector")
    return {"passed": rows[0].used <= 1.0, "worst": rows[0].used, "worst_tolerance": rows[0].axis.label,
            "report": _plain(out)}


@block(inputs={"scene": (SCENE, "the scene the part is in"),
               "element": (TEXT, "the part's name in the scene: a glass"),
               "material": (Choice(MATERIALS), "what it is moulded in; the part must be designed with this "
                                                         "material's refractive index"),
               "volume": (Optional_(INTEGER), "how many are made, over which the mould is paid; null: the mould's "
                                              "whole life"),
               "grade": (Choice(["commercial", "precision"]), "how exact the moulding is, which sets its cycle"),
               **_AXIS,
               "extrude_length": (Optional_(Quantity("mm")), "the length the section is drawn out to, for a part that "
                                                             "is not turned"),
               "price": (Optional_(NUMBER), "the material's price in €/kg, in place of the library's"),
               "price_source": (Optional_(TEXT), "where that price is from; needed with it")},
       outputs={"estimate": PART_ESTIMATE})
def part_estimate(scene: Any, element: str, material: str, volume: Optional[int] = None, grade: str = "commercial",
                  axis_point: Any = None, axis_direction: Any = None, extrude_length: Optional[float] = None,
                  price: Optional[float] = None, price_source: Optional[str] = None) -> Dict[str, Any]:
    """What moulding a part takes and costs: wall, cycle, weight, and € per piece as a band.

    Returns:
        `PartEstimate.as_dict`, with the ``part``'s name and ``material``.

    Raises:
        BlockTypeError: With `MoldedPart`'s or `estimate_part`'s reason.
    """
    from ..optical_elements import generators as gn  # noqa: PLC0415
    from ..optical_elements import manufacturing as mfg  # noqa: PLC0415
    who = "part_estimate"
    obj = _element(scene, element, who)
    drawn_out = extrude_length is not None and axis_point is None and axis_direction is None
    axis = None if drawn_out else _axis(axis_point, axis_direction, who, scene, obj)
    if axis is not None and extrude_length is not None:
        raise BlockTypeError(f"{who}: a part is turned about an axis or drawn out to a length, not both")
    if price is not None and not (price_source and price_source.strip()):
        raise BlockTypeError(f"{who}: a price needs its price_source")
    try:
        generator = gn.Revolve(*axis) if axis else gn.Extrude(extrude_length) if extrude_length is not None else None
        scale = mfg.PhysicalScale.from_lengths("scene unit", "1 mm", 1.0, "the block surface's scene unit")
        estimate = mfg.estimate_part(
            mfg.MoldedPart(obj, material), scale, grade=grade, volume=volume, generator=generator,
            price=None if price is None else mfg.Override(price, "€/kg", price_source))
    except ValueError as exc:                         # ManufacturingError and GeneratorError are ValueErrors
        reason = str(exc).replace("build it with n = material.n_d, or give index_reason", "design it with that index")
        raise BlockTypeError(f"{who}: {reason}") from None
    return {"part": element, "material": material, **_plain(estimate)}


@block(inputs={"name": (TEXT, "the design's name"),
               "parts": (ListOf(PART_ESTIMATE), "its parts' estimates"),
               "delivered": (DELIVERED, "the power delivered, W, with its noise, from a 3D trace"),
               "counts": (Optional_(ListOf(INTEGER)), "how many of each part, in order; one of each if left out"),
               "assembly_eur": (NUMBER, "the assembly, € per design"),
               "bought_eur": (NUMBER, "what is bought in, € per design")},
       outputs={"cost": COST_OF_LIGHT})
def cost_of_light(name: str, parts: Sequence[Dict[str, Any]], delivered: Dict[str, Any],
                  counts: Optional[Sequence[int]] = None, assembly_eur: float = 0.0, bought_eur: float = 0.0
                  ) -> Dict[str, Any]:
    """A design's cost per piece (€) and per watt delivered (€/W), as bands.

    Returns:
        `CostOfLight.as_dict`.

    Raises:
        BlockTypeError: No parts, counts that do not match them, or nothing delivered.
    """
    from ..analysis.common_setups import Delivered  # noqa: PLC0415
    from ..analysis.design_economics import EconomicsError, design_economics  # noqa: PLC0415
    who = "cost_of_light"
    numbers = [1] * len(parts) if counts is None else list(counts)
    if not parts:
        raise BlockTypeError(f"{who}: no parts")
    if len(numbers) != len(parts) or any(k < 1 for k in numbers):
        raise BlockTypeError(f"{who}: counts is one whole number, at least 1, for each of the {len(parts)} parts, "
                             f"got {numbers}")
    if delivered["power_w"] <= 0:
        raise BlockTypeError(f"{who}: nothing was delivered, so a watt has no cost")
    keys = ("power_w", "sigma_w", "of_w", "rays_in", "rays", "where")
    rows: List[Any] = [(str(p.get("part", "part")), SimpleNamespace(band=SimpleNamespace(**p["band"])), k)
                       for p, k in zip(parts, numbers)]
    try:
        out = design_economics(name, rows, Delivered(**{k: delivered[k] for k in keys}), assembly_eur=assembly_eur,
                               bought_eur=bought_eur)
    except EconomicsError as exc:
        raise BlockTypeError(f"{who}: {exc}") from None
    return _plain(out)


@block(inputs={"tally": (FAR_FIELD_TALLY, "a far-field tally's file, saved from a 3D trace"),
               "within": (DEGREES, "the angle from the axis within which the light is useful")},
       outputs={"forward": WATTS, "within_power": WATTS, "efficiency": NUMBER, "peak": AT_1M,
                "fwhm": Optional_(DEGREES), "fw10": Optional_(DEGREES), "metrics": JSON})
def beam_metrics(tally: Any, within: float = 40.0) -> Dict[str, Any]:
    """A beam's power, its peak irradiance on a sphere of 1 m, and its full widths at 50 % and 10 %.

    Returns:
        ``forward`` and ``within_power`` (W), ``efficiency`` (forward over launched), ``peak``
        (mW/cm² at 1 m), ``fwhm`` and ``fw10`` (deg, null where the beam does not fall that far
        inside the tally), and all of `far_field.beam_metrics` as ``metrics``.

    Raises:
        BlockTypeError: A tally with no light, or an angle outside (0, 90].
    """
    from ..analysis import far_field as ff  # noqa: PLC0415
    if not 0.0 < within <= 90.0:
        raise BlockTypeError(f"beam_metrics: within is in (0, 90] degrees, got {within}")
    if not (tally.source_w > 0 and tally.forward_w > 0):
        raise BlockTypeError("beam_metrics: the tally has no light in it")
    m = _plain(ff.beam_metrics(tally, within))
    return {"forward": m["forward_w"], "within_power": m["within_w"], "efficiency": m["efficiency"],
            "peak": m["peak_mw_cm2_1m"], "fwhm": m["fwhm_deg"], "fw10": m["fw10_deg"], "metrics": m}


__all__ = ["MATERIALS", "TRACES_PER_SENSITIVITY", "beam_metrics", "cost_of_light", "part_estimate", "tolerance_sensitivity"]
