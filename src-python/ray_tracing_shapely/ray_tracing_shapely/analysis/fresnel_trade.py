"""
Python-specific module: a moulded Fresnel lens's ring count traded against its module's cost per watt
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
PYTHON-SPECIFIC MODULE: the Fresnel trade (Mäkinen §8.10)
===============================================================================
A Fresnel lens with more rings is thinner, so it cools faster and costs less
to mould; but a mould rounds every tip and trough, and the risers are
drafted, and the light that meets them is lost to the cell. Mäkinen's case
study (Handbook of Plastic Optics, §8.10) designs a 50 × 50 mm CPV lens with
1 to 26 rings, tip and trough radius 50 µm, draft 2°, base 2 mm, and finds the
module's cost per watt lowest at an interior ring count.

Here each design is a `FresnelLens` with exact (conic) facets, grooves facing
the cell, rounded tips and drafted risers; its thickness is the base plus
the deepest groove, its cooling wall the inscribed sphere of the revolved
part (`cooling_wall`); its cycle band, mass and moulding cost are Mäkinen's
model (`cycle_estimate`, `volume_mass`, `part_cost`); its transmission is a
trace: the sun's light (a beam spanning the aperture, ±0.267°, its rays drawn
at random: a regular grid of rays aliases against the rings) onto a cell at
the focus, its Fresnel ghosts not followed (none reaches the cell). The module's €/W is the chapter's: (module €/m² + the lens's
moulding cost / its area) / (irradiance × conversion × transmission).

A square lens's mass is the round one's × 4/π, and the module's area the
square's [assumed]. The trend is the check, not the chapter's numbers: its
focal length is not given, and its transmissions are Zemax's.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

#: Mäkinen §8.10's module: 1000 W/m², 25 % conversion without the lens, 600 €/m².
MAKINEN_MODULE = {"irradiance_w_m2": 1000.0, "conversion": 0.25, "module_eur_m2": 600.0,
                  "source": "Mäkinen, Handbook of Plastic Optics, §8.10 (Fig. 8.16's assumptions)"}

#: Mäkinen §8.10's lens: 50 × 50 mm, tip and trough radius 50 µm, draft 2°, base 2 mm (Fig. 8.14).
MAKINEN_LENS = {"semi_diameter_mm": 25.0, "tip_radius_mm": 0.05, "draft_deg": 2.0, "base_mm": 2.0,
                "source": "Mäkinen, Handbook of Plastic Optics, Fig. 8.14"}

#: The transmission's trace leaves out rays dimmer than this share of a sun ray's brightness: a refracted
#: ray keeps more than 0.85 of it, a Fresnel ghost about 0.04, and no ghost reaches the cell.
GHOST_FLOOR = 0.25

#: The sun's half angle, degrees.
SUN_HALF_ANGLE_DEG = 0.267


class FresnelTradeError(ValueError):
    """A trade that cannot be computed as asked, with the reason."""


@dataclass(frozen=True)
class FresnelDesign:
    """One ring count.

    Attributes:
        zones: The zones (the cap and the rings around it).
        thickness_mm: The base plus the deepest groove.
        wall_mm: The cooling wall.
        cycle_s: The cycle band (low, high).
        mass_g: The shot mass (a square lens's, with ``square``).
        moulding_eur: The moulding cost per piece over the cycle band (low, high).
        transmission: The share of the sun's light on the lens that reaches the cell.
        eur_per_w: The module's €/W over the cycle band (low, high).
        reduced: The arcs whose radius shrank to fit a short edge.
    """

    zones: int
    thickness_mm: float
    wall_mm: float
    cycle_s: Tuple[float, float]
    mass_g: float
    moulding_eur: Tuple[float, float]
    transmission: float
    eur_per_w: Tuple[float, float]
    reduced: Tuple[str, ...] = ()

    @property
    def eur_per_w_mid(self) -> float:
        return 0.5 * (self.eur_per_w[0] + self.eur_per_w[1])

    def as_dict(self) -> Dict[str, Any]:
        return {"zones": self.zones, "thickness_mm": self.thickness_mm, "wall_mm": self.wall_mm,
                "cycle_s": list(self.cycle_s), "mass_g": self.mass_g, "moulding_eur": list(self.moulding_eur),
                "transmission": self.transmission, "eur_per_w": list(self.eur_per_w), "reduced": list(self.reduced)}


@dataclass(frozen=True)
class FresnelTrade:
    """The ring counts, each design's thickness, cost and transmission, and the module's €/W."""

    rows: Tuple[FresnelDesign, ...]
    focal_distance: float
    cell_mm: float
    module: Dict[str, Any]

    @property
    def best(self) -> int:
        """The index of the lowest €/W (the middle of each band)."""
        return min(range(len(self.rows)), key=lambda i: self.rows[i].eur_per_w_mid)

    @property
    def interior(self) -> bool:
        """The lowest €/W is neither the fewest rings nor the most."""
        return 0 < self.best < len(self.rows) - 1

    def falls(self, attr: str) -> bool:
        """Whether a row attribute (or a band's middle) falls with every added ring count."""
        vals = [_mid(getattr(r, attr)) for r in self.rows]
        return all(b < a for a, b in zip(vals, vals[1:]))

    def describe(self) -> str:
        lines = [f"Fresnel lens, f = {self.focal_distance:g} mm, cell {self.cell_mm:g} mm; module "
                 f"{self.module['module_eur_m2']:g} €/m², {self.module['irradiance_w_m2']:g} W/m², "
                 f"{self.module['conversion']:.0%} conversion",
                 "  zones  thickness  wall   cycle s     mass g  moulding €    transmission  €/W"]
        for i, r in enumerate(self.rows):
            lines.append(f"  {r.zones:5d}  {r.thickness_mm:6.2f} mm  {r.wall_mm:5.2f}  {r.cycle_s[0]:4.0f}–"
                         f"{r.cycle_s[1]:<4.0f}  {r.mass_g:6.2f}  {r.moulding_eur[0]:.3f}–{r.moulding_eur[1]:.3f}  "
                         f"{r.transmission:12.4f}  {r.eur_per_w[0]:.3f}–{r.eur_per_w[1]:.3f}"
                         + ("  ← lowest €/W" if i == self.best else ""))
        b = self.rows[self.best]
        top = max(self.rows, key=lambda r: r.transmission)
        cheap = min(self.rows, key=lambda r: _mid(r.moulding_eur))
        lines.append(f"  the lowest €/W is at {b.zones} zones: the best-transmitting design ({top.zones}) costs "
                     f"{top.eur_per_w_mid / b.eur_per_w_mid - 1:+.1%} more per watt, the cheapest to mould "
                     f"({cheap.zones}) {cheap.eur_per_w_mid / b.eur_per_w_mid - 1:+.1%}")
        return "\n".join(lines)

    def as_dict(self) -> Dict[str, Any]:
        return {"rows": [r.as_dict() for r in self.rows], "focal_distance": self.focal_distance,
                "cell_mm": self.cell_mm, "module": dict(self.module), "best": self.best, "interior": self.interior}


def _mid(v: Any) -> float:
    return 0.5 * (v[0] + v[1]) if isinstance(v, tuple) else float(v)


def module_eur_per_w(moulding_eur: float, transmission: float, area_m2: float,
                     module: Optional[Dict[str, Any]] = None) -> float:
    """Mäkinen §8.10's module cost per watt: (module €/m² + the lens's moulding cost / its area) over
    (irradiance × conversion × the lens's transmission)."""
    mod = MAKINEN_MODULE if module is None else module
    if not (transmission > 0 and area_m2 > 0):
        raise FresnelTradeError(f"a transmission and an area are positive, got {transmission!r}, {area_m2!r}")
    return (mod["module_eur_m2"] + moulding_eur / area_m2) / (mod["irradiance_w_m2"] * mod["conversion"]
                                                                 * transmission)


#: Mäkinen's Figs. 8.13(b), 8.15(a) and 8.16: rings, moulding cost €, transmission, module €/W.
MAKINEN_FIG_8_16 = ((1, 0.62, 0.902, 3.78), (3, 0.36, 0.894, 3.32), (5, 0.26, 0.887, 3.17), (7, 0.21, 0.879, 3.12),
                    (11, 0.18, 0.865, 3.10), (15, 0.16, 0.850, 3.15), (19, 0.15, 0.836, 3.16),
                    (25, 0.14, 0.809, 3.25))


def fresnel_lens_scene(zones: int, *, focal_distance: float, semi_diameter: float = 25.0, base: float = 2.0,
                       tip_radius: float = 0.05, draft_deg: float = 2.0, n: float = 1.49,
                       sun_half_angle_deg: float = SUN_HALF_ANGLE_DEG, density: float = 20.0) -> Tuple[Any, Any]:
    """A Fresnel lens (exact facets towards the cell at the origin, the sun beyond its flat face) and the
    sun's beam across its aperture: (scene, lens). Design units are mm."""
    from ..core.scene import Scene  # noqa: PLC0415
    from ..core.scene_objs.light_source.beam import Beam  # noqa: PLC0415
    from ..optical_elements.lenses.fresnel import FresnelLens  # noqa: PLC0415
    s = Scene()
    lens = FresnelLens(s, focal_distance=focal_distance, semi_diameter=semi_diameter, zones=zones,
                       thickness=base, riser_draft_deg=draft_deg, tip_radius=tip_radius, facets="conic", n=n)
    lens.name = "fresnel"
    s.add_object(lens)
    x = focal_distance + 2.0 * base + lens.design["depth"] + 10.0
    beam = Beam(s, {"p1": {"x": x, "y": semi_diameter}, "p2": {"x": x, "y": -semi_diameter},
                    "emisAngle": 2.0 * sun_half_angle_deg, "random": True})
    beam.name = "sun"
    s.add_object(beam)
    s.ray_density = float(density)
    return s, lens


def _trace_sun(scene: Any, seed: int, max_rays: int) -> Tuple[List[Any], float]:
    """The scene traced, its random seeded, rays dimmer than `GHOST_FLOOR` of a sun ray left out."""
    import random  # noqa: PLC0415
    from ..core.simulator import Simulator  # noqa: PLC0415
    sun = scene.get_object_by_name("sun")
    state = random.getstate()
    try:
        random.seed(seed)
        rays = sun.on_simulation_start()["newRays"]
        sun.clear_random()
        b = max(float(r.brightness_s + r.brightness_p) for r in rays)
        scene.min_brightness_exp = -math.log10(GHOST_FLOOR * b)
        random.seed(seed)
        sim = Simulator(scene, max_rays=max_rays)
        segs = sim.run()
    finally:
        random.setstate(state)
    if len(segs) >= max_rays:
        raise FresnelTradeError(f"the trace reached max_rays ({max_rays}): lower the ray density")
    return segs, float(sum(r.brightness_s + r.brightness_p for r in sim.lineage.get_roots()))


def fresnel_trade(zones: Sequence[int], *, focal_distance: float, cell_mm: float, semi_diameter: float = 25.0,
                  base: float = 2.0, tip_radius: float = 0.05, draft_deg: float = 2.0, material: Any = "PMMA",
                  grade: str = "commercial", inputs: Any = None, square: bool = True,
                  module: Optional[Dict[str, Any]] = None, density: float = 20.0, seed: int = 0,
                  max_rays: int = 5_000_000) -> FresnelTrade:
    """Mäkinen's Fresnel trade: each zone count's thickness, cooling wall, cycle, moulding cost and traced
    transmission, and the module's €/W (see the module). Design units are mm.

    Args:
        zones: The zone counts (each at least 2).
        focal_distance: The cell to the lens's first face, mm.
        cell_mm: The cell's width at the focus, mm.
        semi_diameter, base, tip_radius, draft_deg: The lens (Mäkinen's by default).
        material: The polymer (its index, density, price and thermal blocks).
        inputs: `CostInputs` (Mäkinen's Table 8.1 by default).
        square: The lens is square (its mass the round one's × 4/π, the module's area its square).
        module: Irradiance, conversion and €/m² (`MAKINEN_MODULE` by default).

    Raises:
        FresnelTradeError: No zone counts, a count below 2, a cell not positive, or no light on the cell.
    """
    from ..optical_elements import manufacturing as mfg  # noqa: PLC0415
    from ..optical_elements.generators import Revolve  # noqa: PLC0415
    from .stray import _crossing  # noqa: PLC0415
    counts = [int(z) for z in zones]
    if not counts or min(counts) < 2:
        raise FresnelTradeError(f"zone counts are at least 2, got {list(zones)!r}")
    if not cell_mm > 0:
        raise FresnelTradeError(f"the cell's width is positive, got {cell_mm!r}")
    mod = dict(MAKINEN_MODULE if module is None else module)
    mat = mfg.material(material) if isinstance(material, str) else material
    price = mfg.material_price(mat)
    scale = mfg.PhysicalScale.from_lengths("semi-diameter", f"{semi_diameter} mm", semi_diameter)
    area_m2 = ((2.0 * semi_diameter) ** 2 if square else math.pi * semi_diameter ** 2) * 1e-6
    rows: List[FresnelDesign] = []
    for z in sorted(set(counts)):
        scene, lens = fresnel_lens_scene(z, focal_distance=focal_distance, semi_diameter=semi_diameter, base=base,
                                         tip_radius=tip_radius, draft_deg=draft_deg, n=float(mat.n_d),
                                         density=density)
        axis = lens.revolve_axis()
        gen = Revolve(tuple(axis["point"]), tuple(axis["direction"]))
        wall = float(mfg.cooling_wall(lens, scale, generator=gen).wall_mm)
        cyc = mfg.cycle_estimate(wall, mat, grade).cycle
        mass = float(mfg.volume_mass(lens, scale, material=mat, generator=gen).mass_g)
        if square:
            mass *= 4.0 / math.pi
        cost = tuple(float(mfg.part_cost(t, mass, price, inputs).moulding.total) for t in (cyc.low, cyc.high))
        segs, emitted = _trace_sun(scene, seed, max_rays)
        _, flux = _crossing(segs, (0.0, -0.5 * cell_mm), (0.0, 0.5 * cell_mm))
        t = float(flux[flux > 0].sum()) / emitted if emitted else 0.0
        if not t > 0:
            raise FresnelTradeError(f"no light reaches the cell with {z} zones (focal distance {focal_distance})")
        eur_w = tuple(module_eur_per_w(c, t, area_m2, mod) for c in cost)
        rows.append(FresnelDesign(z, float(base + lens.design["depth"]), wall, (float(cyc.low), float(cyc.high)),
                                  mass, cost, t, eur_w, tuple(lens.design.get("tip_radius_reduced", ()))))
    return FresnelTrade(tuple(rows), float(focal_distance), float(cell_mm), mod)


__all__ = ["GHOST_FLOOR", "MAKINEN_FIG_8_16", "MAKINEN_LENS", "MAKINEN_MODULE", "SUN_HALF_ANGLE_DEG", "FresnelDesign", "FresnelTrade",
           "FresnelTradeError", "fresnel_lens_scene", "fresnel_trade", "module_eur_per_w"]
