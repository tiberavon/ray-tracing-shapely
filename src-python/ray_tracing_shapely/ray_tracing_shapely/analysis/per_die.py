"""
Python-specific module: per die -- the irradiance of each die of a source, on one grid, with its noise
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
PER DIE -- one irradiance map for each die of a source (`C-KOH-09`, `C-FIELD-14`)
===============================================================================
Whether the dies of a source mix is read from one irradiance map per die, all on one grid, each
with its noise. Three ways to them, one result (`PerDieMaps`):

    per_die_maps            a 2D scene, each die lit alone and traced: W per length along a receiver
    per_die_maps_analytic   bare rectangular Lambertian dies in 3D, nothing in the way: no noise
                            (`field_3d.polygon_vector_flux`, Field Theory of Nonimaging Optics eq. 3.32)
    PerDieMaps.from_tallies a 3D trace's pixels, in watts, chunk by chunk (the bridge's
                            `sweep_jobs` with a ``map``, or its `per_die.per_die_maps_3d`)

A die's map keeps its level: the maps add up to the whole source's. `misalignment.pattern_sweep`
divides each pattern by its own mean, so its rows do not add up; `PerDieMaps.mixing` makes the same
comparison of shapes, between every two dies. Units: W per scene length on a line, mW/cm² on a plane
whose lengths are mm. Nothing here knows of colour: what a die emits is passed through in ``emitter``.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np

#: 1 W/mm² in mW/cm².
MW_CM2_PER_W_MM2 = 1.0e5
LINE_UNIT, PLANE_UNIT = "W per length", "mW/cm^2"


class PerDieError(ValueError):
    """Dies that are not there, or that this module cannot map as asked."""


@dataclass(frozen=True)
class DieMap:
    """One die's light.

    Attributes:
        name: The die's name.
        values: The irradiance: (bins,) on a line, (v, u) pixels on a plane.
        noise: Its standard error, per bin; 0 where nothing is traced.
        power_w: The power the die launched.
        emitter: What the caller says the die is (its spectrum, say), passed through unread.
    """

    name: str
    values: np.ndarray
    noise: np.ndarray
    power_w: float
    emitter: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PerDieMaps:
    """Every die's map, on one grid.

    Attributes:
        u_edges: The bins' edges along the receiver (from its first end), or along a plane's u.
        v_edges: Along the plane's v; None on a line.
        dies: The maps.
        unit: ``LINE_UNIT`` or ``PLANE_UNIT``.
        how: ``"traced"`` or ``"analytic"``.
    """

    u_edges: np.ndarray
    v_edges: Optional[np.ndarray]
    dies: Tuple[DieMap, ...]
    unit: str
    how: str

    @property
    def names(self) -> Tuple[str, ...]:
        return tuple(d.name for d in self.dies)

    def of(self, name: str) -> DieMap:
        """The die called ``name``."""
        for d in self.dies:
            if d.name == name:
                return d
        raise PerDieError(f"no die named {name!r}; the dies: {', '.join(self.names)}")

    def total(self) -> Tuple[np.ndarray, np.ndarray]:
        """(the whole source's irradiance, its noise): the dies' sum, their noises in quadrature (each die
        is traced with rays of its own)."""
        return (np.sum([d.values for d in self.dies], axis=0),
                np.sqrt(np.sum([d.noise ** 2 for d in self.dies], axis=0)))

    def mixing(self, where: Optional[np.ndarray] = None) -> Dict[str, Any]:
        """How far the dies' patterns differ in shape: per pair, ``rms`` and ``max`` of |A/Ā - B/B̄| over the
        bins and ``rms_noise``, what the noise alone gives; and the worst pair's. 0 is perfect mixing.

        Args:
            where: A mask of the bins compared (the lit part, say); by default all of them.

        Raises:
            PerDieError: Fewer than two dies, or a die with no light in the bins compared.
        """
        if len(self.dies) < 2:
            raise PerDieError("mixing compares two dies or more")
        keep = np.ones(self.dies[0].values.shape, bool) if where is None else np.asarray(where, bool)
        shape = {}
        for d in self.dies:
            mean = float(np.mean(d.values[keep])) if keep.any() else 0.0
            if not mean > 0.0:
                raise PerDieError(f"die {d.name!r} has no light in the bins compared")
            shape[d.name] = (d.values[keep] / mean, d.noise[keep] / mean)
        pairs = []
        for p, q in combinations(self.names, 2):
            (a, sa), (b, sb) = shape[p], shape[q]
            diff = a - b
            pairs.append({"dies": [p, q], "rms": float(np.sqrt(np.mean(diff ** 2))),
                          "max": float(np.max(np.abs(diff))), "rms_noise": float(np.sqrt(np.mean(sa ** 2 + sb ** 2)))})
        worst = max(pairs, key=lambda r: r["rms"])
        return {"rms": worst["rms"], "max": worst["max"], "rms_noise": worst["rms_noise"], "worst": worst["dies"],
                "pairs": pairs}

    def to_dict(self) -> Dict[str, Any]:
        """JSON-ready (`KA3`)."""
        return {"u_edges": self.u_edges.tolist(), "v_edges": None if self.v_edges is None else self.v_edges.tolist(),
                "unit": self.unit, "how": self.how,
                "dies": [{"name": d.name, "values": d.values.tolist(), "noise": d.noise.tolist(),
                          "power_w": d.power_w, "emitter": dict(d.emitter)} for d in self.dies]}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PerDieMaps":
        v = data["v_edges"]
        return cls(np.asarray(data["u_edges"], float), None if v is None else np.asarray(v, float),
                   tuple(DieMap(d["name"], np.asarray(d["values"], float), np.asarray(d["noise"], float),
                                float(d["power_w"]), dict(d["emitter"])) for d in data["dies"]),
                   data["unit"], data["how"])

    @classmethod
    def from_tallies(cls, half_size_mm: float, tallies: Mapping[str, Mapping[str, Any]],
                     emitters: Optional[Mapping[str, Mapping[str, Any]]] = None) -> "PerDieMaps":
        """The maps of a 3D trace's chunks, on a square plane of ``half_size_mm`` each way.

        Args:
            tallies: Per die, ``{"map_chunks_w": the watts on each pixel, one (v, u) array a chunk,
                "map_chunks_rays": the rays each chunk launched, "source_w": the power launched}``, each
                chunk holding its share of the die's power: a `RevolvedSweepSpec`'s merged data.
            emitters: Per die, what to pass through.

        Raises:
            PerDieError: A die with fewer than two chunks (no noise), or maps of different sizes.
        """
        if not tallies:
            raise PerDieError("no dies")
        dies = []
        for name, t in tallies.items():
            w = np.asarray(t["map_chunks_w"], float)
            n = np.asarray(t["map_chunks_rays"], float)
            if w.ndim != 3 or len(w) < 2 or len(w) != len(n):
                raise PerDieError(f"die {name!r}: two chunks at least, for the noise, each with its rays; got "
                                  f"{len(w)} maps and {len(n)} ray counts")
            if w.shape[1] != w.shape[2] or (dies and dies[0].values.shape != w.shape[1:]):
                raise PerDieError(f"die {name!r}: its map is {w.shape[1:]}; the maps are square and alike")
            to_e = MW_CM2_PER_W_MM2 / (2.0 * half_size_mm / w.shape[1]) ** 2
            share = (n / n.sum())[:, None, None]
            total = w.sum(axis=0)
            error = np.sqrt(np.sum(share * (w / share - total) ** 2, axis=0) / (len(w) - 1))
            dies.append(DieMap(name, total * to_e, error * to_e, float(t["source_w"]),
                               dict((emitters or {}).get(name, {}))))
        edges = np.linspace(-half_size_mm, half_size_mm, dies[0].values.shape[1] + 1)
        return cls(edges, edges.copy(), tuple(dies), PLANE_UNIT, "traced")


# --- traced in 2D -------------------------------------------------------------------------------


def _is_source(obj: Any) -> bool:
    from ..optical_elements.sources.ray_set_source import RaySetSource  # noqa: PLC0415
    return ".light_source." in type(obj).__module__ or isinstance(obj, RaySetSource)


def die_names(scene: Any) -> List[str]:
    """The names of the scene's sources, in order, each once: sources sharing a name are one die."""
    names: List[str] = []
    for o in scene.objs:
        if _is_source(o):
            if not getattr(o, "name", None):
                raise PerDieError(f"a source ({type(o).__name__}) has no name: name each die")
            if o.name not in names:
                names.append(o.name)
    return names


def _lit_alone(scene: Any, die: str) -> Any:
    from . import scene_file as sf  # noqa: PLC0415
    copy = sf.scene_from_dict(sf.scene_to_dict(scene))
    for o in [o for o in copy.objs if _is_source(o) and o.name != die]:
        copy.remove_object(o)
    return copy


def per_die_maps(scene: Union[Any, Callable[[str], Any]], receiver: Sequence[Sequence[float]],
                 dies: Optional[Sequence[str]] = None, bins: int = 20, seeds: Sequence[int] = (1, 2, 3),
                 max_rays: int = 2_000_000, *, emitters: Optional[Mapping[str, Mapping[str, Any]]] = None
                 ) -> PerDieMaps:
    """Each die's irradiance on ``receiver``, the die lit alone, one trace per seed.

    Args:
        scene: A scene whose named sources are the dies: traced in copies made through its scene file, the
            scene untouched. Or a function from a die's name to a scene built with that die alone lit (for
            elements a scene file does not hold), called once per seed.
        receiver: The segment [[x, y], [x, y]]; light crossing its left normal counts.
        dies: The dies; by default every source of the scene. Required with a function.
        bins: Bins along the receiver.
        seeds: At least two (the noise). Each die draws rays of its own from them.
        emitters: Per die, what to pass through.

    Raises:
        PerDieError: No dies, a name the scene has no source of, a name twice, or fewer than two seeds.
    """
    from .measured_field import _crossings, _trace  # noqa: PLC0415
    from .misalignment import _receiver  # noqa: PLC0415
    a, b, _, length = _receiver(receiver)
    made = callable(scene)
    if made and dies is None:
        raise PerDieError("name the dies: a function that builds scenes does not list them")
    there = [] if made else die_names(scene)
    names = there if dies is None else [str(d) for d in dies]
    if not names:
        raise PerDieError("no dies: the scene has no source")
    if len(set(names)) < len(names):
        raise PerDieError(f"a die named twice: {', '.join(names)}")
    missing = [] if made else [d for d in names if d not in there]
    if missing:
        raise PerDieError(f"no source named {', '.join(missing)}; the scene's: {', '.join(there) or 'none'}")
    seeds = tuple(int(s) for s in seeds)
    if len(set(seeds)) < 2:
        raise PerDieError("at least two seeds, for the noise")
    out = []
    for k, die in enumerate(names):
        profiles, powers = [], []
        for seed in seeds:
            lit = scene(die) if made else _lit_alone(scene, die)
            segments, emitted = _trace(lit, 1009 * seed + k, max_rays, copy_scene=False)
            if set(emitted) - {die}:
                raise PerDieError(f"die {die!r}: the scene built for it lights {', '.join(sorted(emitted))}")
            profiles.append(_crossings(segments, a, b, bins)[1])
            powers.append(sum(emitted.values()))
        p = np.array(profiles)
        out.append(DieMap(die, p.mean(axis=0), p.std(axis=0, ddof=1) / math.sqrt(len(seeds)),
                          float(np.mean(powers)), dict((emitters or {}).get(die, {}))))
    return PerDieMaps(np.linspace(0.0, length, bins + 1), None, tuple(out), LINE_UNIT, "traced")


# --- bare dies in 3D, exactly -------------------------------------------------------------------


def per_die_maps_analytic(dies: Sequence[Mapping[str, Any]], plane: Any, *, half_size_mm: float, pixels: int = 101,
                          emitters: Optional[Mapping[str, Mapping[str, Any]]] = None) -> PerDieMaps:
    """Bare dies' irradiance on a plane, in air, exactly: each a Lambertian rectangle of P watts and area A,
    E = L* **J**·N with L* = P / (π A) and **J** `field_3d.polygon_vector_flux`. Read at the pixels' centres.

    Args:
        dies: Source specifications (`source_spec`), each a Lambertian patch with its flux in W.
        plane: The `irradiance.ExitPlane`; N its direction.
        half_size_mm, pixels: The map, as `irradiance.irradiance_map`'s.
        emitters: Per die, what to pass through.

    Raises:
        PerDieError: No dies, a name twice, a source that is not a Lambertian patch in W, or a die not
            wholly behind the plane (its light would cross from both sides).
    """
    from ..optical_elements.sources.source_spec import patch_centre, source_axes, validate_source_spec  # noqa: PLC0415
    from .field_3d import polygon_vector_flux  # noqa: PLC0415
    if not half_size_mm > 0.0 or pixels < 1:
        raise PerDieError(f"half_size_mm must be > 0 and pixels >= 1, got {half_size_mm}, {pixels}")
    specs = [validate_source_spec(d) for d in dies]
    if not specs or len({s["name"] for s in specs}) < len(specs):
        raise PerDieError("the dies: one at least, each with a name of its own")
    n, u, v = plane.axes
    origin = np.asarray(plane.origin, float)
    edges = np.linspace(-half_size_mm, half_size_mm, pixels + 1)
    c = 0.5 * (edges[1:] + edges[:-1])
    points = (origin + c[None, :, None] * u + c[:, None, None] * v).reshape(-1, 3)
    out = []
    for s in specs:
        if s["kind"] != "patch" or s["emission"] != "lambertian" or s["flux_unit"] != "W":
            raise PerDieError(f"die {s['name']!r}: a Lambertian patch with its flux in W, got kind {s['kind']!r}, "
                              f"emission {s.get('emission')!r}, {s['flux_unit']}")
        ax = {k: np.asarray(a, float) for k, a in source_axes(s).items()}
        centre = np.asarray(patch_centre(s), float)
        e1, e2 = 0.5 * s["size"][0] * ax["e_in"], 0.5 * s["size"][1] * ax["e_out"]
        if np.dot(np.cross(e1, e2), ax["n"]) < 0.0:            # counter-clockwise seen from the lit side
            e1, e2 = e2, e1
        corners = np.array([centre - e1 - e2, centre + e1 - e2, centre + e1 + e2, centre - e1 + e2])
        if not ((corners - origin) @ n < 0.0).all():
            raise PerDieError(f"die {s['name']!r} is not wholly behind the plane")
        per_l = polygon_vector_flux(corners, points) @ n
        e = per_l * s["flux"] / (math.pi * s["size"][0] * s["size"][1]) * MW_CM2_PER_W_MM2
        out.append(DieMap(s["name"], e.reshape(pixels, pixels), np.zeros((pixels, pixels)), float(s["flux"]),
                          dict((emitters or {}).get(s["name"], {}))))
    return PerDieMaps(edges, edges.copy(), tuple(out), PLANE_UNIT, "analytic")


__all__ = ["DieMap", "LINE_UNIT", "MW_CM2_PER_W_MM2", "PLANE_UNIT", "PerDieError", "PerDieMaps", "die_names",
           "per_die_maps", "per_die_maps_analytic"]
