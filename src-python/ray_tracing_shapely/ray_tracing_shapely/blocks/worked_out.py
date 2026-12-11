"""
Python-specific module: what an element works out, told by a block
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
What an element works out
===============================================================================
A designed element is given some numbers and works out the rest: a CPC its
opening, a luminaire the angle it lights evenly, a Fresnel lens the light its
steep sides waste. `worked_out` tells them, as numbers and as a table.

- **`ROWS`** is the list: for each element, the numbers worth telling, each
  with its unit and what it is. They are the element's own attributes, or
  follow from them; nothing is traced. What was given is not repeated, and
  where its places are is `places_of`'s.
- **A moved or turned element tells the same;** one scaled, its lengths so.
- **An element not listed is refused,** by name, as a primitive is.

**One number goes on by a wire:** `length_of`, `angle_of` and `number_of` give
one of them, named, to another block's input, so a change to the element is
followed. There is one block for each kind, since a wire's type is known before
anything runs: an angle cannot be wired into a length.

A satellite adds an element's rows to `ROWS`.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Tuple, Union
from xml.sax.saxutils import escape

from .registry import block
from .types import JSON, NUMBER, PICTURE, SCENE_ENTRY, TEXT, BlockTypeError, Picture, Quantity


@dataclass(frozen=True)
class Row:
    """A number an element works out: its name, its unit (``mm``, ``deg``, ``share`` of 1, ``x`` times, ``""``), what it
    is, and the element's attribute it is (``a.b``: attribute or key) or what finds it. None: it has none."""

    name: str
    unit: str
    what: str
    of: Union[str, Callable[[Any], Any]]

    def read(self, obj: Any) -> Any:
        if callable(self.of):
            return self.of(obj)
        for key in self.of.split("."):
            obj = obj[key] if isinstance(obj, dict) else getattr(obj, key)
        return obj


def _apart(ends: Any) -> float:
    return math.dist(ends[0], ends[1])


def _across(obj: Any) -> float:
    xs = [v["x"] for v in obj.path]
    return max(xs) - min(xs)


def _minimum_deviation(obj: Any) -> Any:
    s = obj.refIndex / 2.0
    return 2.0 * math.degrees(math.asin(s)) - 60.0 if s < 1.0 else None


def _even_in(obj: Any) -> Any:
    s = obj.refIndex / 2.0
    return math.degrees(math.asin(s)) if s < 1.0 else None


def _most(obj: Any) -> float:
    return obj.n_lens / math.sin(math.radians(obj.theta_deg))


_WIDER = "how many times wider the opening is than the receiver"
_FOCAL = "how far it brings parallel light to a point, from its middle"


def _opening(width: Union[str, Callable[[Any], Any]]) -> Row:
    return Row("opening_width", "mm", "how wide the opening is", width)


_TIMES = Row("concentration", "x", _WIDER, "concentration")
_TALL = [Row("height", "mm", "how tall it is, from the receiver to the opening", "height"),
         Row("full_height", "mm", "how tall it would be, not cut short", "full_height")]
_ROUND = Row("concentration", "x", "how many times wider the opening is than the way round the receiver", "concentration")
_DISH = [Row("half_angle", "deg", "how far from straight down the sky it takes reaches", "half_angle_deg"),
         Row("receiver_width", "mm", "how wide the receiver must be", "receiver_size"),
         Row("concentration", "x", "how many times wider the dish is than the receiver", "concentration"),
         Row("focal_length", "mm", "the dish's focal length", "focal_length")]
_CHANNELS = Row("channels", "", "how many channels each side of the axis", lambda o: len(o.march.channels))
#: Why a march of channels ended, in plain words.
_ENDS = {"min_share": "the next would carry too little light", "no_root": "no next one could be found",
         "max_channels": "as many as were asked for", "face": "a plate would get too thin", "rim": "they reached the rim",
         "axis": "they reached the axis", "receiver": "they reached the receiver"}
_STOPPED = Row("ended", "", "why there are no more", lambda o: _ENDS.get(o.march.stopped, str(o.march.stopped).replace("_", " ")))
_EMITTED = Row("light_taken", "share", "the part of the emitter's light that the channels take",
               lambda o: o.report()["share_of_emitter"])
_KOHLER = [_CHANNELS, _EMITTED, _STOPPED]
_MOST = Row("most_possible", "x", "the most any optic of this glass could concentrate, for this angle", _most)

#: Each element's numbers.
ROWS: Dict[str, List[Row]] = {
    "AplanaticOptic": [Row("focal_length", "mm", "its focal length", "f")],
    "CEC": [_opening(lambda o: _apart(o.aperture)), _TIMES, *_TALL],
    "CECSecondary": [*_DISH, Row("shaded", "share", "the part of the dish the second stage shades", "shading")],
    "CMEC": [_opening("aperture_width"), _ROUND, *_TALL],
    "CMPC": [_opening("aperture_width"), _ROUND, *_TALL],
    "CPC": [_opening("aperture_width"), _TIMES,
            Row("most_possible", "x", "the most any concentrator could, for this angle", "ideal_concentration"), *_TALL],
    "CircularArcMirror": [Row("focal_length", "mm", "how far in front parallel light near the middle meets", lambda o: abs(o.radius) / 2.0)],
    "ConicMirror": [Row("focal_length", "mm", "how far in front parallel light near the middle meets", lambda o: abs(o.radius) / 2.0)],
    "DTIRCPrism": [Row("opening_width", "mm", "how wide the opening is", lambda o: o.places()["opening"].width),
                   Row("receiver_width", "mm", "how wide the receiver is", lambda o: o.places()["receiver"].width),
                   Row("concentration", "x", _WIDER, lambda o: o.places()["opening"].width / o.places()["receiver"].width)],
    "EdgeRayLuminaire": [
        Row("half_angle", "deg", "how far to each side the wall is lit evenly", lambda o: abs(o.theta_m_deg)),
        Row("light_within", "share", "the part of the lamp's light that goes there", lambda o: o.designed_share()),
        Row("opening_width", "mm", "how wide the opening is", "exit_width")],
    "EquilateralPrism": [
        Row("least_deviation", "deg", "the least it can turn a ray", _minimum_deviation),
        Row("at_incidence", "deg", "how far from straight on the ray meets the face then", _even_in)],
    "FresnelLens": [
        Row("half_angle", "deg", "how far to each side it takes the light of its focus",
            lambda o: o.groove_light()["half_angle_deg"]),
        Row("wasted", "share", "the part of that light that meets the grooves' steep sides", lambda o: o.groove_light()["wasted"]),
        Row("groove_spread", "deg", "how far from straight a groove's light leaves, at the most", lambda o: o.groove_light()["spread_deg"]),
        Row("groove_depth", "mm", "how deep the deepest groove is", "design.depth")],
    "SMSIrradianceLens": [
        Row("light_taken", "share", "the part of the lamp's light that meets the lens", "light_taken"),
        Row("thickness", "mm", "how thick it is in the middle", "thickness"),
        Row("gap", "mm", "from the lamp to the middle of its face", lambda o: o.height_of("N"))],
    "KohlerChannelledLens": _KOHLER,
    "KohlerIrradianceLens": _KOHLER,
    "KohlerLens": _KOHLER,
    "KohlerPlate": _KOHLER,
    "KohlerRX": [_CHANNELS, Row("light_taken", "share", "the part of the sun's light on its opening that the channels take",
                                lambda o: o.report()["share_of_aperture"]), _STOPPED],
    "KohlerXX": [Row("channels", "", "how many channels each side of the axis", lambda o: len(o.channels)), _STOPPED],
    "PeriodicKohlerLens": [
        Row("separation", "mm", "how far apart the two faces are", "separation"),
        Row("missed", "share", "the part of a channel's light that misses its partner, at the most",
            lambda o: max(0.0, *o.mismatch))],
    "PeriodicKohlerPlate": [
        Row("gap", "mm", "the air between the plates", "gap"),
        Row("thickness", "mm", "how thick each plate is", "thickness"),
        Row("focal_length", "mm", "a little lens's: a shift over it is the tangent of the beam's tilt", "focal_length"),
        Row("most_shift", "mm", "how far the second plate can be shifted before light meets a wrong little lens", "clean_shift"),
        Row("most_tilt", "deg", "how far that tilts the beam", "clean_tilt_deg")],
    "RXConcentrator": [_opening(_across), Row("concentration", "x", _WIDER, lambda o: _across(o) / _apart((o.r1, o.r2))), _MOST],
    "RXIOpticDirect": [_opening(lambda o: 2.0 * o.half_aperture),
                       Row("concentration", "x", _WIDER, lambda o: 2.0 * o.half_aperture / _apart((o.r1, o.r2))), _MOST],
    "RefractometerPrism": [
        Row("face_angle", "deg", "how steep the two side faces are", "face_angle"),
        Row("limit_index", "", "the sample's index whose light turns dark in the middle of the picture",
            lambda o: o.n_prism * math.sin(math.radians(o.theta_c_mid))),
        Row("critical_angle_from", "deg", "for the least index asked for, the angle beyond which the light is all reflected",
            lambda o: o.theta_c_range[0]),
        Row("critical_angle_to", "deg", "and for the greatest", lambda o: o.theta_c_range[1])],
    "RightAnglePrism": [
        Row("hypotenuse", "mm", "how long the slanted face is", "hypotenuse_length"),
        Row("critical_angle", "deg", "light that meets a face further from straight on than this is all reflected",
            lambda o: math.degrees(math.asin(1.0 / o.refIndex)) if o.refIndex > 1.0 else None)],
    "ShellMixer": _KOHLER,
    "SingletLens": [
        Row("focal_length", "mm", _FOCAL, lambda o: o.effective_focal_length()),
        Row("behind_back", "mm", "how far behind its back face the focus is", lambda o: o.back_focal_length()),
        Row("edge_thickness", "mm", "how thick it is at the edge", "edge_thickness")],
    "SteppedFlowLine": [_opening("aperture_width"), _TIMES,
                        Row("slope", "deg", "how steep the row of cells is", "alpha_deg"),
                        Row("cell_width", "mm", "how wide one cell is", "cell_width"),
                        Row("height", "mm", "how tall it is", "height")],
    "TERC": [*_DISH, Row("shaded", "share", "the part of the dish the second stage shades", "shading"),
             Row("light_taken", "share", "the part of the dish's light that reaches the receiver", lambda o: o.captured_share())],
    "TIRCollimator": [
        Row("lens_to", "deg", "the lens in the middle takes the LED's light out to this", "design.phi_corner"),
        Row("wall_from", "deg", "the totally reflecting wall takes it from here (what is between is lost)", "design.phi_end"),
        Row("wall_to", "deg", "to here (what is beyond is lost)", "design.phi_start"),
        Row("margin", "deg", "how far the wall is from letting light through, at the least", "design.tir_margin_deg")],
    "Trumpet": [_opening(lambda o: _apart(o.entrance)), _TIMES],
    "TrumpetSecondary": [
        *_DISH, Row("not_shaded", "share", "the part of the dish the trumpet does not shade", "illuminated"),
        Row("caught", "share", "the part of that light the trumpet catches, cut short", "captured"),
        Row("real_concentration", "x", "the concentration with both counted", "system_concentration")],
    "TubularLuminaire": [
        Row("light_within", "share", "the part of the tube's light that goes where it is lit evenly", lambda o: o.designed_share()),
        Row("opening_width", "mm", "how wide the opening is", "exit_width"),
        Row("lamp_width", "mm", "how wide the lamp seems, with the mirror under it", "source_width"),
        Row("gap", "mm", "the gap between the two mirrors of a side", "gap")],
    "XRConcentrator": [_MOST],
    "XXConcentrator": [_opening("aperture_width"),
                       Row("concentration", "x", _WIDER, lambda o: o.aperture_width / _apart((o.r1, o.r2))),
                       Row("second_width", "mm", "how wide the second mirror is", "secondary_width"),
                       Row("shaded", "share", "the part of the opening it shades", lambda o: o.shadow()["shaded_share"])],
}


def _said(value: Any, unit: str) -> str:
    """A number as a person reads it."""
    if isinstance(value, str):
        return value
    if unit == "share":
        return f"{value:.1%}"
    if unit in ("x", ""):
        return f"{value:.4g}" + (" times" if unit else "")
    return f"{value:.4g} {unit}"


def _table(kind: str, rows: Dict[str, Dict[str, Any]]) -> Picture:
    """The numbers as a table: name, value, what it is."""
    lines = []                                        # (name, value, what); a text value has the rest of the line
    for name, r in rows.items():
        lines.append((name, "" if isinstance(r["value"], str) else _said(r["value"], r["unit"]),
                      f"{r['what']}: {r['value']}" if isinstance(r["value"], str) else r["what"]))
    one, two = (14 + 7.6 * max(len(x[i]) for x in lines) for i in (0, 1))
    wide, high = 16 + one + two + 6.8 * max(len(x[2]) for x in lines) + 16, 40 + 24 * len(lines)
    out = [f'<text x="16" y="24" font-size="13" font-weight="600">{escape(kind)} works out</text>']
    for k, (name, value, what) in enumerate(lines):
        y = 48 + 24 * k
        out.append(f'<line x1="16" y1="{y - 16}" x2="{wide - 16:g}" y2="{y - 16}" stroke="#ddd"/><text x="16" y="{y}" fill="#555">'
                   f'{escape(name)}</text><text x="{16 + one:g}" y="{y}" font-weight="600">{escape(value)}</text>'
                   f'<text x="{16 + one + two:g}" y="{y}">{escape(what)}</text>')
    return Picture(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {wide:g} {high}" width="{wide:g}" height="{high}" '
                   'style="max-width:100%;height:auto" font-family="sans-serif" font-size="12" fill="#222">'
                   '<rect width="100%" height="100%" fill="white"/>' + "".join(out) + "</svg>")


def _numbers(entry: Dict[str, Any], asking: str) -> Tuple[str, Dict[str, Dict[str, Any]]]:
    """An element's kind and its numbers, for the block that asks."""
    from ..analysis import scene_file as sf  # noqa: PLC0415
    from ..core.scene import Scene  # noqa: PLC0415
    kind = entry.get("recipe") or (entry.get("object") or {}).get("type")
    if kind not in ROWS:
        raise BlockTypeError(f"{asking}: a {kind} works nothing out that it can tell; those that do: {', '.join(sorted(ROWS))}")
    try:
        obj = sf._build_entry(Scene(), {k: v for k, v in entry.items() if k not in ("placement", "attachment")})
    except sf.SceneFileError as exc:
        raise BlockTypeError(f"{asking}: {exc}") from None
    scale = float((entry.get("placement") or {}).get("scale", 1.0))
    rows: Dict[str, Dict[str, Any]] = {}
    for row in ROWS[kind]:
        value = row.read(obj)
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            continue
        if not isinstance(value, (str, int)):
            value = float(value) * (scale if row.unit == "mm" else 1.0)
        rows[row.name] = {"value": value, "unit": row.unit, "what": row.what}
    return kind, rows


@block(inputs={"entry": (SCENE_ENTRY, "the designed element")},
       outputs={"numbers": (JSON, "by name, each number's value, its unit (mm, deg; share: a part of 1; x: so many times) and what "
                                  "it is"),
                "picture": (PICTURE, "the same, as a table")})
def worked_out(entry: Dict[str, Any]) -> Dict[str, Any]:
    """What an element works out from what it is given: a concentrator's opening, a lens's focal length, a luminaire's angle.

    Args:
        entry: The designed element's scene entry.

    Returns:
        ``numbers`` and ``picture``.

    Raises:
        BlockTypeError: An element that has nothing to tell (no rows in `ROWS`).
    """
    kind, rows = _numbers(entry, "worked_out")
    return {"numbers": rows, "picture": _table(kind, rows)}


_WHICH = (TEXT, "which number: its name in worked_out's table")
_TIMES_IN = "what to multiply it by"


def _one(asking: str, kinds: str, units: Tuple[str, ...], entry: Dict[str, Any], which: str, times: float) -> float:
    """One of an element's numbers, by name, times ``times``. ``kinds``: what such numbers are called."""
    kind, rows = _numbers(entry, asking)
    fit = [name for name, r in rows.items() if r["unit"] in units and not isinstance(r["value"], str)]
    if which not in fit:
        other = rows.get(which)
        why = f"works out no {which!r}" if other is None else f"tells {which!r} in words" if isinstance(other["value"], str) else (
            f"gives {which!r} as {_said(other['value'], other['unit'])}: {_BLOCK_OF[other['unit']]} gives that")
        raise BlockTypeError(f"{asking}: a {kind} {why}; its {kinds}: {', '.join(fit) or 'none'}")
    return float(rows[which]["value"]) * times


_BLOCK_OF = {"mm": "length_of", "deg": "angle_of", "share": "number_of", "x": "number_of", "": "number_of"}


@block(inputs={"entry": (SCENE_ENTRY, "the designed element"), "which": _WHICH, "times": (NUMBER, _TIMES_IN)},
       outputs={"length": (Quantity("mm"), "that length")})
def length_of(entry: Dict[str, Any], which: str, times: float = 1.0) -> float:
    """One length an element works out, such as a concentrator's opening, to wire into another block.

    Raises:
        BlockTypeError: The element works out no length of that name.
    """
    return _one("length_of", "lengths", ("mm",), entry, which, times)


@block(inputs={"entry": (SCENE_ENTRY, "the designed element"), "which": _WHICH,
               "times": (NUMBER, _TIMES_IN + ": 2 makes a half angle a whole one")},
       outputs={"angle": (Quantity("deg"), "that angle")})
def angle_of(entry: Dict[str, Any], which: str, times: float = 1.0) -> float:
    """One angle an element works out, such as how far a luminaire lights evenly, to wire into another block.

    Raises:
        BlockTypeError: The element works out no angle of that name.
    """
    return _one("angle_of", "angles", ("deg",), entry, which, times)


@block(inputs={"entry": (SCENE_ENTRY, "the designed element"), "which": _WHICH, "times": (NUMBER, _TIMES_IN)},
       outputs={"number": (NUMBER, "that number; a share is a part of 1")})
def number_of(entry: Dict[str, Any], which: str, times: float = 1.0) -> float:
    """One plain number an element works out, such as a concentration or a share of the light, to wire into another block.

    Raises:
        BlockTypeError: The element works out no plain number of that name.
    """
    return _one("number_of", "plain numbers", ("share", "x", ""), entry, which, times)


__all__ = ["ROWS", "Row", "angle_of", "length_of", "number_of", "worked_out"]
