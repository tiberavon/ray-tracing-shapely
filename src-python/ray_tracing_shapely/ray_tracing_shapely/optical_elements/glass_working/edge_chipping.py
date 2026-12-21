"""
Python-specific module: edge_chipping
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
EDGE CHIPPING -- the load that chips a glass edge, and how far a chip reaches
===============================================================================
T. Suratwala, Materials Science and Technology of Optical Fabrication
(Wiley/American Ceramic Society, 2018), section 3.1.1.2 "Edge Chipping and
Bevels". A load pressed near an edge of a brittle part does not crack the
face: the crack runs out to the edge and a chip (a conchoidal flake) comes
away. The load that does it grows in proportion to the load's distance from
the edge:

    P_ce = T_e d_e                                         (eq. 3.7)

T_e is the material's edge toughness (N/mm). Read the other way, a load P
pressed on an edge chips off up to d_e = P / T_e of the face: the chip's reach.

- **Measured edge toughness** (`EDGE_TOUGHNESS`, the book's Table 3.1):
  fused silica 109, BK7 110, the phosphate laser glasses LHG8 58 and LG770
  133 N/mm. Each is a cited `Constant`; any other glass needs an `Override`
  with its source.
- **Estimated from the glass's properties** (`estimated_edge_toughness`):
  T_e ≈ 120 (√(K_Ic²/E) − 1), with K_Ic²/E in J/m² (eq. 3.8), a fit across
  glasses, ceramics, carbides and steels (Fig. 3.6, after Morrell and Gant).
  It is marked ``"fitted"``. Neither book gives a glass's K_Ic: the caller
  passes it with its source. For fused silica (K_Ic 0.75 MPa·m^½, E 73 GPa)
  it gives about 213 N/mm, twice Table 3.1's 109: use a measured value where
  there is one.
- **The edge's angle** (`relative_edge_toughness`): the load to chip an edge
  grows steeply with the edge's included angle α_e (Fig. 3.7b, after Hangl
  1996 and Almond 1990): about 0.7 at 58°, 1 at 90°, 2.1 at 108°, 3.8 at
  120°. Read off the figure, which stops at 120°; past it the book says only
  that ">120° can result in relative edge toughness 5× that of the 90° edge",
  so a wider angle is refused unless the caller asks for the 120° value as a
  floor.
- **A bevel** (`chamfered_edges`): a chamfer cut at θ to one face of an edge
  of included angle α leaves two edges, of 180° − θ and α + θ. A 45° chamfer
  on a square edge leaves two edges of 135°, past the figure: tougher than
  3.8 times the square edge, by how much the book does not say. The book's
  Fig. 3.8 also moves where d_e is measured from on a chamfered edge; this
  module measures it from the edge being loaded.

A groove cut square into a face (`milling.groove_profile`) leaves two square
edges at its mouth: each is a 90° edge, relative toughness 1.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from ..manufacturing.sourced import Constant, ManufacturingError, Override, resolve

BOOK = ("T. Suratwala, Materials Science and Technology of Optical Fabrication "
        "(Wiley/American Ceramic Society, 2018)")

#: Edge toughness T_e (N/mm), the book's Table 3.1 (``nm``, not measured, left out).
EDGE_TOUGHNESS: Dict[str, float] = {"FS": 109.0, "BK7": 110.0, "LHG8": 58.0, "LG770": 133.0}

#: Relative edge toughness against the edge's included angle (deg), read off Fig. 3.7b; 90° is 1 by definition.
EDGE_ANGLE_CURVE: Tuple[Tuple[float, float], ...] = (
    (58.0, 0.7), (62.0, 0.75), (72.0, 0.85), (82.0, 0.95), (90.0, 1.0), (92.0, 1.0),
    (102.0, 1.4), (108.0, 2.1), (112.0, 2.15), (120.0, 3.8))

_FIG_37 = f"{BOOK}, Fig. 3.7b (after Hangl 1996 and Almond 1990), read off the figure"


def edge_toughness(material: str, override: Optional[Override] = None) -> Constant:
    """The measured edge toughness of ``material`` (N/mm, Table 3.1), or the caller's `Override`.

    Raises:
        ManufacturingError: a material the table does not list and no override.
    """
    value = EDGE_TOUGHNESS.get(material)
    if value is None and override is None:
        raise ManufacturingError(f"{BOOK} measures the edge toughness of {', '.join(EDGE_TOUGHNESS)} only, not "
                                 f"{material!r}. Pass an Override with its source, or estimate it from the "
                                 "glass's K_Ic and E (estimated_edge_toughness)")
    return resolve("edge_toughness", value, "N/mm", f"{BOOK}, Table 3.1", "cited", override, owner=material)


def estimated_edge_toughness(k_ic: float, youngs_modulus: float, source: str) -> Constant:
    """The edge toughness (N/mm) estimated from fracture toughness and modulus, by the book's eq. 3.8.

    Args:
        k_ic: The glass's fracture toughness K_Ic (MPa·m^½).
        youngs_modulus: Its Young's modulus E (GPa).
        source: Where ``k_ic`` and ``youngs_modulus`` come from (neither book gives a glass's K_Ic).

    Raises:
        ManufacturingError: a value not positive, no source, or a glass so brittle that the fit gives no
            toughness (K_Ic²/E at or below 1 J/m²).
    """
    if not str(source).strip():
        raise ManufacturingError("estimated_edge_toughness needs the source of K_Ic and E")
    if not (k_ic > 0 and youngs_modulus > 0):
        raise ManufacturingError(f"K_Ic and E must be positive, not {k_ic} and {youngs_modulus}")
    g_ic = (k_ic * 1e6) ** 2 / (youngs_modulus * 1e9)          # J/m²
    if g_ic <= 1.0:
        raise ManufacturingError(f"K_Ic²/E = {g_ic:.3g} J/m²: eq. 3.8 gives no edge toughness at or below 1 J/m²")
    return Constant("edge_toughness", 120.0 * (math.sqrt(g_ic) - 1.0), "N/mm",
                    f"{BOOK}, eq. 3.8 (a fit across materials, Fig. 3.6), from K_Ic and E per {source}", "fitted")


def relative_edge_toughness(included_angle: float, beyond: str = "refuse") -> Constant:
    """How much tougher an edge of ``included_angle`` (deg) is than a square one, from the book's Fig. 3.7b.

    Args:
        included_angle: The angle between the edge's two faces, inside the glass (deg).
        beyond: Past the figure's 120°: ``"refuse"``, or ``"floor"`` for the 120° value as a lower bound
            (marked ``"assumed"``).

    Raises:
        ManufacturingError: an angle outside the figure (58°-120°) and not floored, or an unknown ``beyond``.
    """
    if beyond not in ("refuse", "floor"):
        raise ManufacturingError(f"beyond must be 'refuse' or 'floor', not {beyond!r}")
    lo, hi = EDGE_ANGLE_CURVE[0][0], EDGE_ANGLE_CURVE[-1][0]
    if included_angle > hi and beyond == "floor" and included_angle < 180.0:
        return Constant("relative_edge_toughness", EDGE_ANGLE_CURVE[-1][1], "×",
                        f"{_FIG_37}: at least its 120° value for {included_angle:g}° (the figure stops at 120°; "
                        "the text gives about 5× past it)", "assumed")
    if not lo <= included_angle <= hi:
        raise ManufacturingError(f"an edge of {included_angle:g}° is outside Fig. 3.7b ({lo:g}°-{hi:g}°); past "
                                 f"{hi:g}° pass beyond='floor' for the {hi:g}° value as a lower bound")
    for (a0, r0), (a1, r1) in zip(EDGE_ANGLE_CURVE, EDGE_ANGLE_CURVE[1:]):
        if a0 <= included_angle <= a1:
            value = r0 + (r1 - r0) * (included_angle - a0) / (a1 - a0)
            break
    return Constant("relative_edge_toughness", value, "×", f"{_FIG_37}, interpolated linearly", "cited")


def chamfered_edges(included_angle: float, chamfer_angle: float) -> Tuple[float, float]:
    """The two edges a chamfer leaves: at ``chamfer_angle`` (deg) to one face of an edge of ``included_angle``.

    Returns:
        The included angles (deg) of the edge on the chamfered face's side, 180 − θ, and of the other, α + θ.

    Raises:
        ManufacturingError: a chamfer that does not cut the edge (θ not in (0, 180° − α)).
    """
    if not 0.0 < included_angle < 180.0:
        raise ManufacturingError(f"an edge's included angle is between 0° and 180°, not {included_angle:g}°")
    if not 0.0 < chamfer_angle < 180.0 - included_angle:
        raise ManufacturingError(f"a chamfer on a {included_angle:g}° edge is at between 0° and "
                                 f"{180.0 - included_angle:g}° to the face, not {chamfer_angle:g}°")
    return 180.0 - chamfer_angle, included_angle + chamfer_angle


@dataclass(frozen=True)
class EdgeChip:
    """An edge against a load: the toughness used, the angle's factor, and what it gives.

    Attributes:
        toughness: The edge toughness T_e (N/mm), with its source.
        angle_factor: The relative toughness of the edge's angle (1 at 90°).
        load_per_mm: The load that chips the edge per mm of distance from it, T_e × the angle factor (N/mm).
        reach: For a load given, how far into the face the chip it makes can reach (mm); else None.
    """

    toughness: Constant
    angle_factor: Constant
    load_per_mm: float
    reach: Optional[float]

    def as_dict(self) -> Dict[str, Any]:
        return {"toughness": self.toughness.as_dict(), "angle_factor": self.angle_factor.as_dict(),
                "load_per_mm": self.load_per_mm, "reach": self.reach}


def edge_chip(toughness: Constant, included_angle: float = 90.0, load: Optional[float] = None,
              beyond: str = "refuse") -> EdgeChip:
    """An edge of ``included_angle`` (deg) and its toughness: the load per mm that chips it, and a load's reach.

    Args:
        toughness: The edge toughness (`edge_toughness`, `estimated_edge_toughness`, or a `Constant` in N/mm).
        included_angle: The edge's included angle (deg); a square edge, as a groove's mouth, is 90.
        load: A load pressed on the edge (N), for the chip's reach, P / (T_e × factor) (eq. 3.7).
        beyond: As `relative_edge_toughness`.

    Raises:
        ManufacturingError: a toughness not in N/mm or not positive, a load not positive, or an angle off the
            figure.
    """
    if toughness.unit != "N/mm" or not toughness.value > 0:
        raise ManufacturingError(f"an edge toughness is a positive value in N/mm, not {toughness.value} "
                                 f"{toughness.unit}")
    factor = relative_edge_toughness(included_angle, beyond)
    per_mm = float(toughness.value) * float(factor.value)
    reach = None
    if load is not None:
        if not load > 0:
            raise ManufacturingError(f"a load is positive, not {load}")
        reach = float(load) / per_mm
    return EdgeChip(toughness, factor, per_mm, reach)


__all__ = ["BOOK", "EDGE_ANGLE_CURVE", "EDGE_TOUGHNESS", "EdgeChip", "chamfered_edges", "edge_chip",
           "edge_toughness", "estimated_edge_toughness", "relative_edge_toughness"]
