"""
Python-specific module: kohler tools -- an agent designs a Köhler integrator, reads its channels, and asks whether a pattern keeps its shape and its dies mix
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
PYTHON-SPECIFIC MODULE: kohler tools
===============================================================================
Four tools on Köhler integration (Chaves ch. 12):

    design_kohler_lens(emitter, receiver, p0, q0, n, ..., add)  a free multichannel lens: its channels' ends and
                                                                étendues, why the march stopped, its share
    kohler_report(element, measured, seed)                      a Köhler element of the attached scene: per channel
                                                                U1...U3; measured, each channel's traced share,
                                                                its crosstalk and the light kept on the receiver
    pattern_stability(receiver, moves, source, ...)             the attached scene's source moved or tilted: the
                                                                pattern's shape against the unmoved one's, with the
                                                                seeds' noise; power beside it
    die_mixing(receiver, dies, ...)             the attached scene's sources as the dies of one: each lit alone,
                                                its pattern on the receiver, and how far the shapes differ

The audit before adding them (`KD12`): ``coupling_report`` gives an optic's
U1...U4 but knows no channels; ``tolerance_sweep`` moves an element and
reports power and centroid, ``irradiance_sensitivity`` the first-order change
of a field's pattern: neither says whether the pattern keeps its *shape* when
the source moves, the property Köhler integration is for (`C-KOH-03`), and
none tells one source's pattern from another's (`die_mixing`, `C-KOH-09`). The
channels on an existing optic (an RR lens, the irradiance lens, the XX, the
aplanatic RX) are built in code, each on its own base; ``kohler_report``
reads any of them once in the scene.

The scene is the one the sculpt tools attach (`builder.agentic.attach`); a
designed lens is placed in it through the editor's ``place`` (undoable). Like
the field and SMS tools: plain dicts, ``{"status": "ok", "data"}`` or
``{"status": "error", "message"}``, never raising (`KA3`, `KA4`); a name not
found says where the names are (`KA2`); every argument checked (`KA9`); lists
capped and saying so (`KA8`). Added to the core's tool lists by `register()`,
called explicitly (`KA7`). Every result carries ``validity_3d``.
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from .agentic import _editor, _error, _number, _ok, _send
from .field_tools import _round, _segment, _xy

#: The most channels a result lists (KA8): a march stops long before, at its floor.
MAX_CHANNELS = 60
#: The most moves `pattern_stability` takes: each is a trace per seed.
MAX_MOVES = 8
#: The most dies `die_mixing` takes: each is a trace per seed.
MAX_DIES = 8
#: The Köhler elements `kohler_report` reads, and those whose channels it can also trace.
KOHLER_TYPES = ("KohlerLens", "KohlerChannelledLens", "KohlerIrradianceLens", "KohlerRX", "KohlerXX", "ShellMixer",
                "KohlerPlate", "PeriodicKohlerLens", "PeriodicKohlerPlate")
PLATES = ("KohlerPlate", "PeriodicKohlerPlate")
TRACEABLE = ("KohlerLens", "KohlerChannelledLens", "KohlerIrradianceLens", "PeriodicKohlerLens", *PLATES)
VALIDITY_3D = {"extrude": "exact: the design is the section of a trough",
               "revolve": "for the meridional rays only; the revolved Köhler RX traced in 3D keeps its "
                          "hotspot near theta / theta_s (C-KOH-05)",
               "note": "a 2D design (Chaves ch. 12); non-revolved 3D Köhler optics are not built here"}


def _owners() -> List[Any]:
    out = []
    for obj in _editor().scene.objs:
        owner = obj
        while getattr(owner, "_built_inside", None) is not None:
            owner = owner._built_inside
        if owner not in out:
            out.append(owner)
    return out


def _kohler(name: Any) -> Any:
    found = [o for o in _owners() if type(o).__name__ in KOHLER_TYPES]
    for o in found:
        if o.name == name:
            return o
    raise LookupError(f"no Köhler element named {name!r}; Köhler elements in the attached scene: "
                      f"{', '.join(f'{o.name} ({type(o).__name__})' for o in found) or 'none'}")


def _pair(plate: Any) -> tuple:
    """A plate and its partner in the attached scene, the entrance plate first."""
    def design(p: Any) -> Dict[str, Any]:
        return {k: v for k, v in p._construction_args.items() if k not in ("which", "name")}
    others = [o for o in _owners() if type(o) is type(plate) and o.which != plate.which
              and design(o) == design(plate)]
    if len(others) != 1:
        raise LookupError(f"{plate.name!r} is one plate of a pair: the attached scene holds {len(others)} "
                          f"plates that are its other half")
    return (plate, others[0]) if plate.which == "entrance" else (others[0], plate)


def _plain(value: Any) -> Any:
    """JSON-ready, floats rounded; the lenticulations' point lists dropped (their ends are kept)."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items() if not (k in ("top", "bottom") and (v is None or isinstance(v, list)))}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, float):
        return _round(value, 9)
    if hasattr(value, "item"):                        # a numpy scalar
        return _plain(value.item())
    return value


def _capped(report: Dict[str, Any]) -> Dict[str, Any]:
    channels = report.get("channels")
    if isinstance(channels, list):
        report["channels_total"] = len(channels)
        report["channels_truncated"] = len(channels) > MAX_CHANNELS
        report["channels"] = channels[:MAX_CHANNELS]
    return report


# --- the tools ----------------------------------------------------------------------------


def design_kohler_lens(emitter: List[List[float]], receiver: List[List[float]], p0: List[float], q0: List[float],
                       n: float = 1.5, blend_width: float = 0.01, min_share: float = 0.01,
                       max_channels: int = 50, partial_reflect: bool = True, add: bool = False) -> Dict[str, Any]:
    """A free multichannel Köhler lens (Chaves §12.2, Fig. 12.18): channels marched outward from P0 (top) and
    Q0 (bottom) on the axis, mirrored. Per channel its ends and U1 = U2 = U3 with the residual; why the march
    stopped; its étendue against the emitter's; the blends'. With ``add``, placed in the attached scene."""
    from ..core.scene import Scene  # noqa: PLC0415
    from ..optical_elements.prisms.kohler import KohlerLens  # noqa: PLC0415
    try:
        (e1, e2), (r1, r2) = _segment(emitter, "emitter"), _segment(receiver, "receiver")
        k = int(_number(max_channels, "max_channels"))
        if not 1 <= k <= MAX_CHANNELS:
            raise ValueError(f"max_channels is 1 to {MAX_CHANNELS}, got {max_channels!r}")
        w, share = _number(blend_width, "blend_width"), _number(min_share, "min_share")
        if w < 0:
            raise ValueError(f"blend_width is 0 or more (a tool radius, scene units), got {w}")
        if not 0 < share < 1:
            raise ValueError(f"min_share is in (0, 1), a share of the first channel's étendue, got {share}")
        for flag, value in (("add", add), ("partial_reflect", partial_reflect)):
            if not isinstance(value, bool):
                raise ValueError(f"{flag} is true or false, got {value!r}")
        args = {"e1": list(e1), "e2": list(e2), "r1": list(r1), "r2": list(r2), "p0": list(_xy(p0, "p0")),
                "q0": list(_xy(q0, "q0")), "blend_width": w, "n": _number(n, "n"), "min_share": share,
                "max_channels": k, "partial_reflect": partial_reflect}
        lens = KohlerLens(Scene(), **{a: tuple(v) if isinstance(v, list) else v for a, v in args.items()},
                          name="kohler")
        out = _capped(_plain(lens.report()))
        out.update(args=args, validity_3d=VALIDITY_3D,
                   note="channels from the axis outward, one half (the other mirrors it); u1, u2, u3 are eq. "
                        "12.3-12.5's étendues, equal to the residual")
        if w == 0:
            out["warning"] = ("blend_width 0 keeps the exact corners as outline vertices: a ray meeting one is "
                              "traced with the bisector normal, or absorbed and counted at a corner sharper than "
                              "30 degrees; for comparison only")
        if add:
            state = _send({"type": "place", "name": "KohlerLens", "args": args})
            if state["error"]:
                return _error(state["error"])
            out["added_as"] = state["selected"]["name"] if state.get("selected") else None
            out["placed_note"] = ("placed by rebuilding the attached editor's scene from its file: a Scene object "
                                  "held from before is no longer the one traced; use the editor's scene")
        return _ok(out)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def kohler_report(element: str, measured: bool = False, seed: int = 1) -> Dict[str, Any]:
    """A Köhler element of the attached scene in numbers: its own report (channels with U1...U3 and their
    residuals, why its march stopped, the étendue of the channels, of the joins or blends and of the surface
    beyond them). With ``measured``, the scene traced once (a lens lit by the scene's source): each channel's
    share of the entering light against its share of the étendue, the light leaving through another channel
    (crosstalk), and the share of the light kept that lands on the receiver; for a plate of a pair, the pair's
    light kept, crossed and lost, and the kept light's angles."""
    from ..analysis import kohler_view as kv  # noqa: PLC0415
    try:
        if not isinstance(measured, bool):
            raise ValueError(f"measured is true or false, got {measured!r}")
        sd = int(_number(seed, "seed"))
        e = _kohler(element)
        kind = type(e).__name__
        out = _capped(_plain(e.report()))
        out.update(element=element, kind=kind, validity_3d=VALIDITY_3D)
        if measured:
            if kind not in TRACEABLE:
                raise ValueError(f"measured traces the channels of a {', '.join(TRACEABLE)}; {element!r} is a "
                                 f"{kind}: its pattern is measured by pattern_stability")
            if kind in PLATES:
                pair = _pair(e)
                out["traced"] = _plain(kv.plate_report(kv.plate_passages(_editor().scene, *pair, seed=sd)))
                out["note"] = ("the pair as it stands, shares of the light entering plate 1; angles of the light "
                               "that kept its channel, from straight down")
                return _ok(out)
            out["traced"] = _capped(_plain(kv.channel_report(e, kv.channel_passages(_editor().scene, e, seed=sd))))
            out["note"] = ("traced from each emitted ray's first entry; a lens with partial reflection on counts "
                           "the light reflected back as leaving no channel")
        return _ok(out)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def _sources(scene: Any) -> List[Any]:
    return [o for o in scene.objs if any(m in type(o).__module__ for m in (".light_source.", ".sources.lamps"))]


def _move(value: Any, i: int) -> Dict[str, float]:
    if not isinstance(value, dict) or not set(value) <= {"dx", "dy", "tilt_deg"}:
        raise ValueError(f"move {i} is {{'dx', 'dy', 'tilt_deg'}} (any of them, 0 if left out), got {value!r}"[:300])
    return {k: _number(value.get(k, 0.0), f"move {i}'s {k}") for k in ("dx", "dy", "tilt_deg")}


def pattern_stability(receiver: List[List[float]], moves: List[Dict[str, float]], source: Optional[str] = None,
                      bins: int = 20, seeds: Optional[List[int]] = None) -> Dict[str, Any]:
    """Whether the attached scene's pattern on ``receiver`` keeps its shape when its source moves (Chaves §12.1):
    the source shifted by (dx, dy) and turned by tilt_deg about its centre, one copy of the scene per move, the
    scene itself untouched. Per move, the pattern normalised to its own mean against the unmoved one's: max and
    rms of the difference, the seeds' noise, and the power against the unmoved power."""
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..analysis.misalignment import pattern_sweep  # noqa: PLC0415
    try:
        rec = _segment(receiver, "receiver")
        if not isinstance(moves, list) or not 1 <= len(moves) <= MAX_MOVES:
            raise ValueError(f"moves is 1 to {MAX_MOVES} moves, each {{'dx', 'dy', 'tilt_deg'}}")
        mv = [_move(m, i) for i, m in enumerate(moves)]
        b = int(_number(bins, "bins"))
        if not 4 <= b <= 200:
            raise ValueError(f"bins is 4 to 200, got {bins!r}")
        sd = [1, 2, 3] if seeds is None else [int(_number(s, "seed")) for s in seeds]
        if not 2 <= len(sd) <= 8:
            raise ValueError("seeds: 2 to 8 of them (two at least, for the noise)")
        scene = _editor().scene
        found = _sources(scene)
        if source is None:
            if len(found) != 1:
                raise ValueError(f"the scene has {len(found)} sources; name one with source: "
                                 f"{', '.join(str(getattr(o, 'name', None)) for o in found) or 'none'}")
            index = scene.objs.index(found[0])
        else:
            named = [o for o in found if getattr(o, "name", None) == source]
            if not named:
                raise LookupError(f"no source named {source!r}; sources in the attached scene: "
                                  f"{', '.join(str(getattr(o, 'name', None)) for o in found) or 'none'}")
            index = scene.objs.index(named[0])
        data = sf.scene_to_dict(scene)

        def make(m: Dict[str, float]) -> Any:
            copy = sf.scene_from_dict(data)
            src = copy.objs[index]
            if m["tilt_deg"] and not src.rotate(math.radians(m["tilt_deg"])):
                raise ValueError(f"a {type(src).__name__} cannot be turned: give dx and dy only")
            if (m["dx"] or m["dy"]) and src.move(m["dx"], m["dy"]) is False:
                raise ValueError(f"a {type(src).__name__} cannot be moved")
            return copy
        sweep = pattern_sweep(make, [{"dx": 0.0, "dy": 0.0, "tilt_deg": 0.0}] + mv, rec, bins=b, seeds=sd)
        ref = sweep.rows[0]
        rows = [{"move": r.value, **_plain(sweep.shape_difference(i)),
                 "power_ratio": _round(r.power / ref.power, 6) if ref.power else None}
                for i, r in enumerate(sweep.rows) if i]
        return _ok({"moves": rows, "shape_metric": _plain(sweep.shape_metric()),
                    "reference_power": _round(ref.power, 9), "bins": b, "seeds": sd,
                    "keeps_shape": all(r["rms"] < 2.0 * r["rms_noise"] for r in rows),
                    "validity_3d": VALIDITY_3D,
                    "note": "rms and max of |E/mean(E) - E0/mean(E0)| over the bins; keeps_shape: every move's rms "
                            "within twice the seeds' noise. Counted across the receiver's left normal: give it "
                            "[[x1, y1], [x2, y2]] so the light crosses it from its left"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def die_mixing(receiver: List[List[float]], dies: Optional[List[str]] = None, bins: int = 20,
               seeds: Optional[List[int]] = None) -> Dict[str, Any]:
    """Whether the attached scene's sources, taken as the dies of one, mix on ``receiver`` (Chaves §12.5): each
    lit alone in copies of the scene, its power, its share on the receiver and its pattern there (W per
    length); and per pair the patterns' difference in shape against the seeds' noise. The scene is untouched."""
    from ..analysis.per_die import die_names, per_die_maps  # noqa: PLC0415
    try:
        rec = _segment(receiver, "receiver")
        b = int(_number(bins, "bins"))
        if not 4 <= b <= 200:
            raise ValueError(f"bins is 4 to 200, got {bins!r}")
        sd = [1, 2, 3] if seeds is None else [int(_number(s, "seed")) for s in seeds]
        if not 2 <= len(sd) <= 8:
            raise ValueError("seeds: 2 to 8 of them (two at least, for the noise)")
        if dies is not None and not (isinstance(dies, list) and all(isinstance(d, str) for d in dies)):
            raise ValueError(f"dies is a list of source names, got {dies!r}"[:300])
        scene = _editor().scene
        names = die_names(scene) if dies is None else dies
        if not 2 <= len(names) <= MAX_DIES:
            raise ValueError(f"2 to {MAX_DIES} dies, got {len(names)}; sources in the attached scene: "
                             f"{', '.join(die_names(scene)) or 'none'}")
        maps = per_die_maps(scene, rec, names, bins=b, seeds=sd)
        width = float(maps.u_edges[1] - maps.u_edges[0])
        rows = [{"die": d.name, "power_w": _round(d.power_w, 9),
                 "share_on_receiver": _round(float(d.values.sum()) * width / d.power_w, 6) if d.power_w else None,
                 "pattern_w_per_length": [_round(float(v), 9) for v in d.values]} for d in maps.dies]
        return _ok({"dies": rows, "mixing": _plain(maps.mixing()), "bins": b, "seeds": sd,
                    "validity_3d": VALIDITY_3D,
                    "note": "mixing: rms and max of |A/mean(A) - B/mean(B)| over the bins for the worst pair of dies, "
                            "0 perfect; rms_noise what the seeds alone give. Counted across the receiver's left "
                            "normal: give it [[x1, y1], [x2, y2]] so the light crosses it from its left"})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


# --- the registration ----------------------------------------------------------------------

_POINT = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
_SEGMENT = {"type": "array", "items": _POINT, "minItems": 2, "maxItems": 2}

TOOLS = [
    (design_kohler_lens, "Design a free multichannel Köhler integrator lens (Chaves 12.2, Fig. 12.18): Köhler "
                         "channels marched outward from P0 (top) and Q0 (bottom) on the axis and mirrored, each "
                         "imaging the emitter onto the opposite lenticulation and that onto the receiver. Returns "
                         "per channel its ends and etendues U1 = U2 = U3, why the march stopped, the lens's etendue "
                         "against the emitter's and the blends'; with add, places it in the attached scene.",
     {"type": "object", "properties": {
         "emitter": {**_SEGMENT, "description": "E1E2 above the lens, [[x1, y], [x2, y]], E1 left."},
         "receiver": {**_SEGMENT, "description": "R1R2 below it, [[x1, y], [x2, y]], R1 left."},
         "p0": {**_POINT, "description": "The first channel's top end, on the axis."},
         "q0": {**_POINT, "description": "Its bottom end, on the axis."},
         "n": {"type": "number", "default": 1.5},
         "blend_width": {"type": "number", "default": 0.01, "description": "The width over which two "
                                                                         "lenticulations are joined (a tool radius)."},
         "min_share": {"type": "number", "default": 0.01, "description": "The march stops below this share of the "
                                                                      "first channel's etendue."},
         "max_channels": {"type": "integer", "default": 50},
         "partial_reflect": {"type": "boolean", "default": True, "description": "Fresnel reflection at the "
                                                                              "surfaces; off to count channels."},
         "add": {"type": "boolean", "default": False}},
      "required": ["emitter", "receiver", "p0", "q0"]}),
    (kohler_report, "A Köhler element of the attached scene (a Köhler lens, channels on an RR lens, an irradiance "
                    "lens or an aplanatic RX, the Köhler XX, a shell mixer, a plate): per channel U1...U3 and the "
                    "residual, why its march stopped, the etendue of the channels, joins and the rest. With "
                    "measured (the lenses), traced once: each channel's share of the light against its share of "
                    "the etendue, its crosstalk, the light kept on the receiver.",
     {"type": "object", "properties": {
         "element": {"type": "string", "description": "The element's name; an unknown one lists them."},
         "measured": {"type": "boolean", "default": False},
         "seed": {"type": "integer", "default": 1}},
      "required": ["element"]}),
    (pattern_stability, "Whether the attached scene's irradiance pattern on a receiver keeps its shape when the "
                        "source moves, which is what Köhler integration is for: the source shifted and tilted in "
                        "copies of the scene, per move the normalised pattern's difference from the unmoved one "
                        "(rms, max) against the seeds' noise, and the power ratio. Several traces: seconds to "
                        "minutes.",
     {"type": "object", "properties": {
         "receiver": {**_SEGMENT, "description": "The receiver [[x1, y1], [x2, y2]]; light crossing it from its "
                                                 "left counts."},
         "moves": {"type": "array", "items": {"type": "object", "properties": {
             "dx": {"type": "number"}, "dy": {"type": "number"},
             "tilt_deg": {"type": "number", "description": "Counter-clockwise, about the source's centre."}}},
             "description": f"1 to {MAX_MOVES} moves of the source."},
         "source": {"type": "string", "description": "The source's name; needed when the scene has several."},
         "bins": {"type": "integer", "default": 20},
         "seeds": {"type": "array", "items": {"type": "integer"}, "description": "Default [1, 2, 3]."}},
      "required": ["receiver", "moves"]}),
    (die_mixing, "Whether the attached scene's sources, taken as the dies of one multi-die source, mix on a receiver: "
                 "each lit alone in copies of the scene, its power, its share on the receiver and its pattern there, "
                 "and per pair of dies the patterns' difference in shape (rms, max) against the seeds' noise. "
                 "Several traces: seconds to minutes.",
     {"type": "object", "properties": {
         "receiver": {**_SEGMENT, "description": "The receiver [[x1, y1], [x2, y2]]; light crossing it from its "
                                                 "left counts."},
         "dies": {"type": "array", "items": {"type": "string"},
                  "description": f"2 to {MAX_DIES} sources' names; by default every source."},
         "bins": {"type": "integer", "default": 20},
         "seeds": {"type": "array", "items": {"type": "integer"}, "description": "Default [1, 2, 3]."}},
      "required": ["receiver"]}),
]


def register() -> bool:
    """Add the four Köhler tools to the core's tool lists, once. Call before the MCP server starts.

    Returns:
        True if they were added now, False if they already were.
    """
    from ..analysis.tool_registry import get_agentic_tools, register_tool  # noqa: PLC0415
    present = {t["name"] for t in get_agentic_tools()}
    if all(fn.__name__ in present for fn, _, _ in TOOLS):
        return False
    for fn, description, schema in TOOLS:
        if fn.__name__ not in present:
            register_tool(fn, description, schema, module="ray_tracing_shapely.builder.kohler_tools")
    return True


__all__ = ["KOHLER_TYPES", "MAX_CHANNELS", "MAX_DIES", "MAX_MOVES", "TOOLS", "TRACEABLE", "design_kohler_lens", "die_mixing",
           "kohler_report", "pattern_stability", "register"]
