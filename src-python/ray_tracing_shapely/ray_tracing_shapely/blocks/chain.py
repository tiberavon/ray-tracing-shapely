"""
Python-specific module: block chain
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
The chain's blocks: a rayfile to a risk group
===============================================================================
    slice_rayfile -> source_from_slice --+
    (a constructor block) ---------------+-> assemble -> trace -> detector_reading
                                                                     |
              classify_iec62471 <- hazard_weighted <- physical_reading

Each block is a function of this module, callable from a notebook with the
same arguments; the block surface adds the types (`blocks.types`). The
library functions underneath keep their floats; a quantity's live form here
is a float in its port's unit, the unit named in the port.

**Where the chain is physical and where it is not.**
- **`physical_reading`** makes a 2D reading an irradiance for an **extruded**
  scene: brightness times the calibration is power per metre of extrusion,
  and over the detector's length that is W/m², the height cancelling. A
  **revolved** reading (a TIR collimator spun about its axis) needs
  `RevolvedProjection`, which is a stub (`C-EYE-03`): the block refuses it.
- **`hazard_weighted`** weighs an irradiance by a hazard's function over the
  rayfile's spectrum (`weighted_fraction`).
- **`classify_iec62471`** runs the IEC 62471 classification state machine
  and gives its run: a graph never compares a hazard with a limit itself, so
  no graph can make an incomplete evaluation (every hazard is stated, the
  flow checks each value's kind and the blue-light rule). `C-EYE-09`.
===============================================================================
"""

from __future__ import annotations

import json
import math
import uuid
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional

from .registry import Port, block
from .types import (
    ACROSS_LINE, AXIS, BOOL, CLASSIFICATION, DETECTOR_READING, INTEGER, IRRADIANCE, POSITION, RADIANCE, RAYFILE,
    NUMBER, RAYFILE_SLICE, SCENE, SCENE_ENTRIES, SCENE_ENTRY, TEXT, TRACE, BlockTypeError, BlockWarning, Choice,
    JSON, NOT_APPLICABLE, Declared, ListOf, Optional_, Quantity,
    Trace,
)

LENGTH = Quantity("mm")
DEGREES = Quantity("deg")
POWER_PER_LENGTH = Quantity("W/m")

#: The IEC 62471 hazards a block classifies, as `iec62471_flow`'s keys.
HAZARDS = ("actinic_uv", "near_uv", "blue_light", "retinal_thermal", "ir")


#: A reading made of fewer rays than this is too rough to trust: it is warned about.
FEW_HITS = 100
#: What makes several weak rays of one.
_SPLITTING = ("BeamSplitter", "GroundGlass")
#: How weak a ray `assemble` follows, as 10^-this, in a scene with one of those, unless told.
SPLIT_FLOOR_EXP = 6
#: `assemble`'s ray density unless told: a source's usual brightness, below which a source loses light.
RAY_DENSITY = 0.5


#: What a detector's reading holds.
_READING = ("share: the detector's part of all the light the scene's sources made, whether or not it met the optics. power "
            "and emitted: those two lights, in the scene's own units, not watts. mW: the detector's light in milliwatts, where each lamp has a power. hits: how many rays met it. centroid: "
            "where the light's middle falls, in mm from p1. With an entrance: came_in, the part of all the light that came in "
            "there, and arrives, the part of that which this detector met")


def _warn(message: str) -> None:
    warnings.warn(message, BlockWarning, stacklevel=3)


@block("slice_rayfile",
       inputs={"rayfile": (RAYFILE, "the path of a rayfile, IES TM-25 or Zemax binary (positions in mm, the LED's axis z)"),
               "position": (POSITION, "where the LED's origin goes in the scene: [x, y] in mm"),
               "direction_deg": (DEGREES, "the LED's axis in the scene, from +x, counter-clockwise"),
               "max_offset_mm": (LENGTH, "keep the rays whose line passes within this distance of the axis; "
                                         "the summary says the share of the flux kept"),
               "roll_deg": (DEGREES, "the LED's roll about its axis")},
       outputs={"slice": RAYFILE_SLICE})
def slice_rayfile_block(rayfile: Any, position: Any, direction_deg: float, max_offset_mm: float,
                        roll_deg: float = 0.0) -> Any:
    """The rays of a rayfile that pass near the LED's axis, turned into the scene's plane."""
    from ..optical_elements.sources import slice_rayfile  # noqa: PLC0415
    try:
        return slice_rayfile(rayfile, position, direction_deg, max_offset_mm=max_offset_mm, roll_deg=roll_deg)
    except ValueError as exc:
        raise BlockTypeError(f"slice_rayfile: {exc}") from None


@block(inputs={"slice": (RAYFILE_SLICE, "the rays kept, from slice_rayfile"), "name": (TEXT, "the source's name in the scene"),
               "wavelength_nm": (Optional_(Quantity("nm")), "the rays' wavelength; default 532 nm")},
       outputs={"entry": SCENE_ENTRY})
def source_from_slice(slice: Any, name: str = "rayfile slice", wavelength_nm: Optional[float] = None) -> Dict[str, Any]:
    """A light made of a rayfile's slice; its brightness 1 is the brightest ray's flux."""
    try:
        return slice.scene_entry(name, wavelength_nm)
    except ValueError as exc:
        raise BlockTypeError(f"source_from_slice: {exc}") from None


def flat(entries: List[Any]) -> List[Dict[str, Any]]:
    """Entries and groups of entries, in order, as one list of entries."""
    return [e for one in entries for e in (one if isinstance(one, list) else [one])]


@block(inputs={"entries": (ListOf(SCENE_ENTRIES), "the elements, and groups of them (array_of, list_of)"),
               "ray_density": (Optional_(NUMBER), "how many rays the sources send, against the usual; 0.5 if not given. "
                                                  "More is slower and smoother. A source brighter than it (0.5 unless "
                                                  "set) gives less light than asked, and a short beam may give none"),
               "rays": (Optional_(INTEGER), "about how many rays the sources launch in all, in place of ray_density, which is "
                                            "found for it: a beam that spreads launches as many more as the square of the density"),
               "settings": (Optional_(JSON), "any other settings of the scene, by name, e.g. {\"simulate_colors\": true}"),
               "axes": (ListOf(AXIS), "axes to draw in the scene; they change nothing in the trace"),
               "lines": (ListOf(ACROSS_LINE), "lines across an axis (across_axis) to draw faintly in the scene; they "
                                              "change nothing in the trace")},
       outputs={"scene": SCENE})
def assemble(entries: List[Any], settings: Optional[Dict[str, Any]] = None,
             axes: Optional[List[Any]] = None, ray_density: Optional[float] = None,
             lines: Optional[List[Any]] = None, rays: Optional[int] = None) -> Any:
    """A scene from its elements, lights and detectors, no two of the same name."""
    from ..analysis import scene_file as sf  # noqa: PLC0415
    if rays is not None:
        if ray_density is not None or "ray_mode_density" in (settings or {}):
            raise BlockTypeError("assemble: give rays or ray_density, not both")
        if rays < 1:
            raise BlockTypeError(f"assemble: rays is 1 or more, got {rays}")
    if ray_density is not None:
        if ray_density <= 0.0:
            raise BlockTypeError(f"assemble: ray_density must be positive, got {ray_density:g}")
        if "ray_mode_density" in (settings or {}):
            raise BlockTypeError("assemble: give ray_density, or ray_mode_density in settings, not both")
    entries = flat(entries)
    if any((e.get("object") or {}).get("type") in _SPLITTING for e in entries):
        # their rays are weak, and by default one under 0.01 is dropped: a dense beam would lose all its light
        settings = {"min_brightness_exp": SPLIT_FLOOR_EXP, **(settings or {})}
    settings = {"ray_mode_density": RAY_DENSITY if ray_density is None else ray_density, **(settings or {})}
    try:
        scene = sf.assemble(entries, settings, axes, lines)
    except sf.SceneFileError as exc:
        raise BlockTypeError(f"assemble: {exc}".replace(" (C-LABEL-01)", "")) from None
    if rays is not None:
        _density_for(scene, rays)
    return scene


def launched(scene: Any) -> int:
    """How many rays the scene's sources launch, at its density; nothing is traced."""
    from ..core.simulator import Simulator  # noqa: PLC0415
    return len(Simulator(scene).launched_rays())


#: A pilot's rays, and the most segments it traces: what a trace will take is judged from it.
PILOT_RAYS, PILOT_SEGMENTS = 64, 4000


def trace_seconds(scene: Any, max_rays: int) -> float:
    """How long a trace of ``scene`` will take, from a pilot: some of its own rays, evenly chosen, traced on a copy and timed.

    The segments each makes, times the rays launched, up to ``max_rays``, at the pilot's pace. A pilot stopped by its own limit
    tells only the pace: then it is ``max_rays`` of them, an upper bound.
    """
    import copy as _copy  # noqa: PLC0415
    import time  # noqa: PLC0415
    from ..core.simulator import Simulator  # noqa: PLC0415
    sim = Simulator(_copy.deepcopy(scene), max_rays=PILOT_SEGMENTS, record_surface_hits=True)
    every = sim.launched_rays()
    if not every:
        return 0.0
    some = every[::max(1, len(every) // PILOT_RAYS)][:PILOT_RAYS]
    sim.launched_rays = lambda: some                  # the pilot launches only these
    start = time.perf_counter()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        segments = len(sim.run())
    pace = (time.perf_counter() - start) / max(1, segments)
    stopped = sim.processed_ray_count >= PILOT_SEGMENTS
    return pace * (max_rays if stopped else min(max_rays, segments / len(some) * len(every)))


def _density_for(scene: Any, rays: int) -> None:
    """The scene's ray density set so that its sources launch about ``rays``: a few steps in log-log, as the count goes as a power
    of the density (1 for a beam, 2 for one that spreads too)."""
    d, n = RAY_DENSITY, None
    for _ in range(40):                               # find some light: a short beam launches none at a low density
        scene.ray_mode_density = d
        n = launched(scene)
        if n:
            break
        d *= 2.0
    if not n:
        raise BlockTypeError("assemble: its sources launch no rays, at any density: give it a source")
    best = (abs(math.log(n / rays)), d)
    k = 1.0
    for _ in range(8):
        if abs(math.log(n / rays)) < 0.02:
            break
        step = math.log(rays / n) / k
        d2 = d * math.exp(max(-5.0, min(5.0, step)))
        scene.ray_mode_density = d2
        n2 = launched(scene)
        if n2 and n2 != n:
            k = max(0.5, min(3.0, math.log(n2 / n) / math.log(d2 / d)))
        d, n = d2, n2 or n
        best = min(best, (abs(math.log(n / rays)), d))
    scene.ray_mode_density = best[1]


def _detectors(scene: Any) -> List[Any]:
    return [o for o in scene.objs if getattr(o, "name", None) and hasattr(o, "get_hit_records")]


@block(inputs={"scene": (SCENE, "the scene, from assemble"),
               "max_rays": (INTEGER, "the most ray segments traced (each reflection or refraction makes more)"),
               "runs_dir": (Optional_(TEXT), "a folder to save the run to: only needed for a trace's JSON form "
                                             "(and to load it with load_run_context); a handle feeds the next "
                                             "block without it"),
               "run_id": (Optional_(TEXT), "the run's folder name under runs_dir/blocks")},
       outputs={"trace": TRACE})
def trace(scene: Any, max_rays: int = 50000, runs_dir: Optional[str] = None,
          run_id: Optional[str] = None) -> Trace:
    """The scene's light followed through it, and every named detector read.

    Each reading is `read_detector`'s, with the profile where the detector
    keeps an irradiance map. Saved, the run is a run bundle
    (``<runs_dir>/blocks/<run_id>``) with ``scene.json`` and
    ``readings.json`` beside it.
    """
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..analysis.parameter_study import read_detector  # noqa: PLC0415
    from ..analysis.run_registry import persist_run_artifacts  # noqa: PLC0415
    from ..core.simulator import Simulator  # noqa: PLC0415
    from ..optical_elements.sources import FlatLamp, lamps_power  # noqa: PLC0415

    result = Simulator(scene, max_rays=max_rays, record_surface_hits=True).run_with_result()
    readings = {d.name: read_detector(scene, result, d.name, profile=bool(getattr(d, "irradMap", False)))
                for d in _detectors(scene)}
    if not any(getattr(s, "parent_uuid", None) is None for s in result.segments):
        _warn("trace: no source gave any light. Add a source, or raise assemble's ray_density (a short beam needs more)")
    elif result.hit_ray_limit:
        _warn(f"trace: stopped at max_rays ({max_rays}) with light still to follow, so what it reads is too low. "
              f"Its sources launched {sum(s.parent_uuid is None for s in result.segments)} rays or more, each of which makes a segment at every face it meets. Raise max_rays, "
              "or give assemble fewer rays")
    if any(getattr(o, "power", None) for o in scene.objs if isinstance(o, FlatLamp)) and lamps_power(scene) is None:
        _warn("trace: some of the scene's lights have a power and some have none, so nothing is told in mW. Give each one, "
              "as lamps (FlatLamp, RoundLamp)")
    folder = None
    if runs_dir is not None:
        folder = persist_run_artifacts(scene, result, out_dir=Path(runs_dir).expanduser(), design_id="blocks",
                                       run_id=run_id or uuid.uuid4().hex[:12], physical_params={},
                                       numerical_params={"max_rays": max_rays})
        sf.save_scene(scene, folder / "scene.json")
        (folder / "readings.json").write_text(json.dumps(readings, indent=2), encoding="utf-8")
    return Trace(scene, readings, result, folder)


def _check_reading(trace: Trace, name: str, reading: Dict[str, Any]) -> None:
    """Warn of a reading that is probably a mistake: the detector turned round, or too few rays."""
    det = next((d for d in _detectors(trace.scene) if d.name == name), None)
    two_sided, side = bool(getattr(det, "twoSided", True)), getattr(det, "absorbingSide", 1)
    hits, power = reading.get("hits"), reading["power"]
    lit = bool(reading.get("emitted"))
    if hits == 0:
        if lit:                                       # with no light at all the trace has said so
            _warn(f"detector_reading: no light reached {name!r}. Look at the picture: the light may go elsewhere, or be stopped on "
                  "the way" + ("" if two_sided or hasattr(det, "radius") else ". Or it comes from behind, where this detector does not count it: "
                               "then swap its p1 and p2"))
    elif power < -1e-9 * abs(reading.get("emitted") or 1.0) and (two_sided or side == 1):
        _warn(f"detector_reading: {name!r} reads negative: most of its light crosses it from the back. "
              "Swap its p1 and p2")
    if hits and hits < FEW_HITS:
        _warn(f"detector_reading: {name!r} was met by only {hits} ray{'s' if hits > 1 else ''}, so its reading is rough. "
              "Raise assemble's ray_density")


@block(inputs={"trace": (TRACE, "the trace it is in"), "detector": (TEXT, "the detector's name"),
               "profile": (BOOL, "add the power in each bin (the detector needs irradMap on)"),
               "entrance": (Optional_(TEXT), "the name of a second detector, across the opening: the reading then tells how "
                                             "much of the light that came in there arrives here. It must let the light "
                                             "through. Make it a Photodetector that does not absorb, which counts only what goes in")},
       outputs={"reading": (DETECTOR_READING, _READING)})
def detector_reading(trace: Trace, detector: str, profile: bool = False,
                     entrance: Optional[str] = None) -> Dict[str, Any]:
    """What one detector of a trace measured: the light, and its share of all the light in the scene.

    With an ``entrance``, a second detector, also how much of the light that met that one arrives.

    Warns (`BlockWarning`) of a reading that is probably a mistake: no light, light from the back,
    too few rays, or more light than came in.
    """
    for name in (detector, entrance):
        if name is not None and name not in trace.readings:
            raise BlockTypeError(f"detector_reading: no detector named {name!r}; "
                                 f"detectors: {', '.join(sorted(trace.readings)) or 'none'}")
    if entrance == detector:
        raise BlockTypeError(f"detector_reading: entrance is a second detector, not {detector!r} itself")
    reading = dict(trace.readings[detector])
    if not profile:
        reading.pop("profile", None)
    elif "profile" not in reading:
        raise BlockTypeError(f"detector_reading: {detector!r} keeps no profile; turn on its irradMap")
    _check_reading(trace, detector, reading)
    if entrance is not None:
        first = trace.readings[entrance]
        _check_reading(trace, entrance, first)
        came, emitted = abs(first["power"]), first.get("emitted")
        reading["came_in"] = came / emitted if emitted else None
        reading["arrives"] = reading["power"] / came if came else None
        if came and reading["arrives"] > 1.005:
            _warn(f"detector_reading: more light met {detector!r} than came in at {entrance!r}: some reaches it another way, "
                  "or meets it twice")
    return reading


@block(inputs={"reading": (DETECTOR_READING, "the detector's reading; its power is in the scene's own unit"),
               "calibration": (POWER_PER_LENGTH, "the power per metre of extrusion that brightness 1 carries"),
               "detector_length": (LENGTH, "the detector's length in the scene (from p1 to p2)"),
               "symmetry": (Choice(["extrude", "revolve"]),
                            "how the 2D section becomes solid: extrude (swept along z, a trough) or revolve "
                            "(spun about the axis, refused until RevolvedProjection exists)")},
       outputs={"irradiance": IRRADIANCE, "profile": Optional_(ListOf(IRRADIANCE))})
def physical_reading(reading: Dict[str, Any], calibration: float, detector_length: float,
                     symmetry: str = "extrude") -> Dict[str, Any]:
    """A 2D reading as irradiance: power x calibration / detector_length (each bin's over its width).

    Args:
        reading: A detector's reading (its ``power`` and ``profile`` are in
            brightness, the 2D unit).
        calibration: W/m: the power per metre of extrusion that brightness 1
            carries (`PhysicalScene.set_calibration`).
        detector_length: The detector's length in the scene, mm.
        symmetry: How the 2D scene becomes solid (`C-UNITS-01`); only
            ``extrude`` is made physical yet.

    Raises:
        BlockTypeError: ``revolve`` (`RevolvedProjection` is a stub,
            `C-EYE-03`), or a length that is not positive.
    """
    from ..optical_elements.physical_scene import PhysicalScene  # noqa: PLC0415
    from ..optical_elements.units import ureg  # noqa: PLC0415
    if symmetry != "extrude":
        raise BlockTypeError("physical_reading: a revolved reading needs RevolvedProjection, which is a stub "
                             "(C-EYE-03); only an extruded scene is made physical yet")
    if detector_length <= 0.0:
        raise BlockTypeError(f"physical_reading: detector_length must be positive, got {detector_length} mm")
    phys = PhysicalScene(scene_unit="mm")
    phys.set_calibration(1.0, ureg.Quantity(calibration, "W/m"))

    def over(power: float, length_mm: float) -> float:
        return (power * phys.calibration_factor / ureg.Quantity(phys.to_m(length_mm), "m")).to("W/m^2").magnitude

    out: Dict[str, Any] = {"irradiance": over(reading["power"], detector_length), "profile": None}
    prof = reading.get("profile")
    if prof and prof.get("bin_size", 0) > 0:
        out["profile"] = [over(p, prof["bin_size"]) for p in prof["power"]]
    return out


@block(inputs={"irradiance": (IRRADIANCE, "an unweighted irradiance, over the whole spectrum"),
               "rayfile": (RAYFILE, "the path of the rayfile whose spectrum weighs it (read from the file)"),
               "hazard": (Choice(list(HAZARDS)), "the IEC 62471 weighting: actinic_uv S(λ), blue_light B(λ), "
                                                 "retinal_thermal R(λ); near_uv 315-400 nm, ir 780-3000 nm")},
       outputs={"weighted": IRRADIANCE})
def hazard_weighted(irradiance: float, rayfile: Any, hazard: str) -> float:
    """A hazard-weighted irradiance (E_B for blue_light): irradiance x ∫S(λ)W(λ)dλ / ∫S(λ)dλ, S the rayfile's spectrum."""
    from ..optical_elements.eye_safety import weighted_fraction  # noqa: PLC0415
    if rayfile.spectrum_nm is None:
        raise BlockTypeError("hazard_weighted: the rayfile has no spectrum to weigh by")
    try:
        return irradiance * weighted_fraction(rayfile.spectrum_nm, hazard)
    except ValueError as exc:
        raise BlockTypeError(f"hazard_weighted: {exc}") from None


_HAZARD_DOCS = {
    "actinic_uv": "E_eff, S(λ)-weighted, W/m^2",
    "near_uv": "E_UVA, W/m^2",
    "blue_light": "B(λ)-weighted: L_B in W/(m^2*sr) for alpha >= 0.011 rad (averaged over 0.011 rad; with "
                  "blue_light_100mrad, used for RG1 and RG2 only), E_B in W/m^2 below",
    "retinal_thermal": "L_R, R(λ)-weighted, W/(m^2*sr)",
    "ir": "E_IR, 780-3000 nm, W/m^2",
}
_HAZARD_TYPES = {"actinic_uv": Declared(IRRADIANCE), "near_uv": Declared(IRRADIANCE),
                 "blue_light": Declared(RADIANCE, IRRADIANCE), "retinal_thermal": Declared(RADIANCE),
                 "ir": Declared(IRRADIANCE)}

_CLASSIFY_INPUTS = {
    "alpha": Port("alpha", Quantity("rad"), doc="the apparent source's angular subtense; it decides whether "
                                                 "blue light is given as a radiance (>= 0.011 rad) or an irradiance"),
    **{h: Port(h, _HAZARD_TYPES[h], doc=f"{_HAZARD_DOCS[h]}; or \"{NOT_APPLICABLE}\": every hazard is stated")
       for h in HAZARDS},
    "blue_light_100mrad": Port("blue_light_100mrad", Optional_(RADIANCE), required=False,
                               doc="L_B averaged over 0.1 rad, the field IEC 62471 uses for the Exempt group "
                                   "(a large source only); without it blue_light is compared for every group"),
    "blue_light_viewing": Port("blue_light_viewing", Optional_(Choice(["table_6_1", "fixed_eye"])), required=False,
                               doc="needed for blue light below 11 mrad, and refused as missing there: 'table_6_1' "
                                   "(IEC 62471 Table 6.1, Exempt 1.0 W/m^2) or 'fixed_eye' (an eye held still, "
                                   "Note 2 to 4.3.4, 0.01 W/m^2)"),
    "runs_dir": Port("runs_dir", Optional_(TEXT), required=False,
                     doc="the folder the classification run is written to; null: a new temporary folder"),
}


def flow_run_summary(base_dir: Path, run_id: str) -> List[Dict[str, Any]]:
    """Each comparison a classification run made, as its own events recorded it (not recomputed):
    ``{"hazard", "group", "value", "limit", "unit", "within"}`` (IEC 62471), or ``{"class", "value",
    "limit", "unit", "within"}`` (IEC 60825-1); ``field_of_view_rad`` where the run recorded one."""
    from ..optical_elements.eye_safety_classification_flow.persistence import read_events  # noqa: PLC0415
    out: List[Dict[str, Any]] = []
    for e in read_events(base_dir, run_id):
        res, cmp_ = e.get("result"), e.get("comparison")
        if not isinstance(res, dict) or not isinstance(cmp_, dict):
            continue
        row: Dict[str, Any] = ({"hazard": e["hazard"], "group": e["group"].lower()} if "hazard" in e
                               else {"class": e.get("ael_class")})
        row.update({"value": e.get("value", cmp_.get("measured_value")), "limit": res["value"], "unit": res["unit"],
                    "within": bool(cmp_.get("verdict"))})
        if "field_of_view_rad" in e:
            row["field_of_view_rad"] = e["field_of_view_rad"]
        out.append(row)
    return out


def _runs_dir(runs_dir: Optional[str], prefix: str) -> Path:
    import tempfile  # noqa: PLC0415
    base = Path(runs_dir).expanduser() if runs_dir is not None else Path(tempfile.mkdtemp(prefix=prefix))
    base.mkdir(parents=True, exist_ok=True)
    return base


@block(inputs=_CLASSIFY_INPUTS, outputs={"classification": CLASSIFICATION})
def classify_iec62471(alpha: float, actinic_uv: Any, near_uv: Any, blue_light: Any, retinal_thermal: Any, ir: Any,
                      blue_light_100mrad: Optional[float] = None, blue_light_viewing: Optional[str] = None,
                      runs_dir: Optional[str] = None) -> Dict[str, Any]:
    """The IEC 62471 risk group, by a run of the classification state machine, and its record.

    The block computes nothing itself: it runs `IEC62471ClassificationFlow` on a payload made of its
    inputs, and gives the run's group, where the run is (``run_id``, ``folder``: ``events.jsonl``
    holds every comparison) and the comparisons as the run recorded them. Every hazard is stated,
    a value or "not applicable"; one left unconnected is refused as missing, not read as one the
    source does not emit. The flow checks each value's kind (`checked_hazard_value`), refuses a small
    source's blue light without ``blue_light_viewing`` and records the rule (`C-EYE-07`).
    """
    from ..optical_elements.eye_safety_classification_flow.iec62471_flow import (  # noqa: PLC0415
        IEC62471ClassificationFlow,
    )
    given = {"actinic_uv": actinic_uv, "near_uv": near_uv, "blue_light": blue_light,
             "retinal_thermal": retinal_thermal, "ir": ir}
    hazards: Dict[str, Dict[str, Any]] = {}
    for h, v in given.items():
        if v is None:
            raise BlockTypeError(f"classify_iec62471: {h} is not stated: give its value, or \"{NOT_APPLICABLE}\"")
        if v == NOT_APPLICABLE:
            hazards[h] = {"applicable": False, "value": None}
        else:
            hazards[h] = {"applicable": True, "value": _HAZARD_TYPES[h].format(v)}
    if blue_light_100mrad is not None:
        if blue_light == NOT_APPLICABLE or getattr(blue_light, "unit", None) != RADIANCE.unit:
            raise BlockTypeError("classify_iec62471: blue_light_100mrad goes with blue light given as a radiance "
                                 "(a large source)")
        hazards["blue_light"]["value"] = {"100 mrad": RADIANCE.format(blue_light_100mrad),
                                          "11 mrad": hazards["blue_light"]["value"]}
    payload: Dict[str, Any] = {"alpha_rad": Quantity("rad").format(alpha), "hazards": hazards}
    if blue_light_viewing is not None:
        payload["blue_light_viewing"] = blue_light_viewing
    base = _runs_dir(runs_dir, "iec62471-")
    flow = IEC62471ClassificationFlow(base_dir=base, render_svg=False)
    try:
        flow.submit_input(payload)
    except ValueError as exc:
        raise BlockTypeError(f"classify_iec62471: the classification flow refused the inputs: {exc}") from None
    from ..optical_elements.eye_safety_classification_flow.persistence import read_events  # noqa: PLC0415
    group = flow.result
    rule = next((e.get("blue_light_rule") for e in read_events(base, flow.run_id)
                 if e.get("state") == "select_blue_light_rule"), None)          # as the run recorded it
    assessed = sorted(h for h, e in hazards.items() if e["applicable"])
    return {"group": group, "run_id": flow.run_id, "folder": str(base / flow.run_id),
            "assessed": assessed, "not_applicable": [h for h in HAZARDS if h not in assessed],
            "limits": flow_run_summary(base, flow.run_id), "blue_light_rule": rule,
            "note": "RG3: above RG2's limit" if group == "RG3" else f"{group}: the first group whose limits all hold"}


__all__ = ["FEW_HITS", "HAZARDS", "RAY_DENSITY", "SPLIT_FLOOR_EXP", "assemble", "classify_iec62471", "detector_reading", "flow_run_summary", "hazard_weighted", "physical_reading",
           "slice_rayfile_block", "source_from_slice", "trace"]
