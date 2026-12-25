"""
Python-specific module: steps -- lens parts joined into one record, and a thin lens thickened, its power held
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
Two steps of a design, on the lens record
===============================================================================
A lens is started from parts (`bricks`, or other lenses' records), joined with
the spaces between them and a stop, then given real thicknesses. Both steps
work on the record (`prescription.LensPrescription`) and need only an index
for each medium:

- `join(parts, spaces, ...)`: the parts' surfaces in order, the space after
  each part set, the stop where asked (by default the first part's own), and
  the image at the paraxial focus. Each part's surfaces are kept exactly.
- `thicken(lens, ...)`: each glass as thin as its edge allows (a centre and an
  edge thickness at its semi-diameter), each air space kept unless the faces
  would cross at their rims, then the last refracting surface's curvature
  solved so the focal length is the thin lens's, and the image refocused.
- `indexed(surfaces, n_of)`, `numbers(lens, n_of)`: the surfaces with each
  medium as its index alone, and the record's first-order numbers.

Three edits of the record, each refocused where it moves the focus:

- `remove_element(lens, element)`: a singlet taken out, its glass and the air
  around it one air space, the image refocused.
- `move_stop(lens, surface)`: the stop put at another surface; no surface moves.
- `set_conic(lens, surface, conic)`: a surface's conic set (0 makes it a
  sphere again, with its aspheric terms cleared when ``plain``).

A lens from surface rules:

- `chain(rules, ...)`: the stop first, then each surface by its rule (`RULES`:
  C concentric about the chief ray's crossing, A aplanatic, M concentric about
  the marginal ray's focus, a plane, or a radius), each curvature set by the
  paraxial rays reaching it; then scaled to the focal length asked.

``n_of(medium)`` gives a medium's index at the wavelength wanted. By default a
model glass's or an index's own n; a catalogue glass needs one given (the
bridge reads it from Optiland's catalogue).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .bricks import Brick, first_order
from .prescription import LensPrescription, Medium, PrescriptionError, PrescriptionSurface
from .seidel_tables import seidel_table_of

IndexOf = Callable[[Medium], float]


class StepError(ValueError):
    """A join or a thickening that cannot be made, with the reason."""


def own_index(m: Medium) -> float:
    """A model glass's or an index's own n; anything else has none in the record."""
    if m.n is None:
        raise StepError(f"{m} has no index of its own in the record: give n_of")
    return float(m.n)


def indexed(surfaces: Sequence[PrescriptionSurface], n_of: Optional[IndexOf] = None) -> List[PrescriptionSurface]:
    """The surfaces with each medium replaced by its index alone (``n_of``), for a paraxial trace."""
    f = own_index if n_of is None else n_of
    return [replace(s, medium=None if s.medium is None else Medium(n=float(f(s.medium)))) for s in surfaces]


def numbers(lens: LensPrescription, n_of: Optional[IndexOf] = None) -> Dict[str, float]:
    """The record's focal length, back focal distance and Petzval sum (`bricks.first_order`), at ``n_of``."""
    om = None if lens.object_medium is None else Medium(n=float((n_of or own_index)(lens.object_medium)))
    return first_order(indexed(lens.surfaces, n_of), om)


def _part(part: Any) -> Tuple[List[PrescriptionSurface], Optional[int], Optional[LensPrescription]]:
    """A part's surfaces, its stop (from 1) if it has one, and its lens if it is one."""
    if isinstance(part, dict):
        fmt = part.get("format", "")
        if fmt.startswith("lens_brick"):
            part = Brick.from_dict(part)
        elif fmt.startswith("lens_prescription"):
            part = LensPrescription.from_dict(part)
        else:
            raise StepError(f"a part is a lens brick or a lens record, got the form {fmt!r}")
    if isinstance(part, Brick):
        return list(part.surfaces), (part.lens.stop if part.lens is not None else None), part.lens
    if isinstance(part, LensPrescription):
        if part.placed:
            raise StepError("a part placed off its axis cannot be joined along one")
        return list(part.surfaces), part.stop, part
    raise StepError(f"a part is a lens brick or a lens record, got {type(part).__name__}")


def join(parts: Sequence[Any], spaces: Sequence[float], *, stop: Optional[int] = None, epd: float,
         field_angles_deg: Sequence[float], wavelengths_um: Sequence[float], primary_um: Optional[float] = None,
         image_distance: Optional[float] = None, name: str = "", n_of: Optional[IndexOf] = None) -> LensPrescription:
    """Parts joined into one lens.

    Args:
        parts: lens bricks or lens records (or their JSON forms), front to back.
        spaces: the space after each part but the last, mm, from its last vertex to the next part's first.
        stop: the stop's surface in the joined lens, from 1; None: the first part's own stop (a brick standing alone
            or a record), else surface 1.
        epd, field_angles_deg, wavelengths_um, primary_um, name: the joined lens's system (object at infinity).
        image_distance: the last surface to the image; None: the paraxial focus at ``n_of``.

    Raises:
        StepError: no parts, not one space between each two, a stop outside the lens, a part that is neither, or a
            lens with no power and no image distance.
    """
    if not parts:
        raise StepError("join needs at least one part")
    if len(spaces) != len(parts) - 1:
        raise StepError(f"{len(parts)} parts need {len(parts) - 1} spaces, one between each two; got {len(spaces)}")
    surfaces: List[PrescriptionSurface] = []
    own_stop: Optional[int] = None
    for k, part in enumerate(parts):
        got, part_stop, _ = _part(part)
        if own_stop is None and part_stop is not None:
            own_stop = len(surfaces) + part_stop
        if k < len(parts) - 1:
            gap = float(spaces[k])
            if not math.isfinite(gap):
                raise StepError(f"the space after part {k + 1} is {gap}: finite, mm")
            got[-1] = replace(got[-1], thickness=gap)
        surfaces += got
    chosen = (own_stop or 1) if stop is None else int(stop)
    if not 1 <= chosen <= len(surfaces):
        raise StepError(f"the stop is surface {chosen}, outside 1..{len(surfaces)}")
    if image_distance is None:
        bfd = first_order(indexed(surfaces, n_of))["back_focal_distance"]
        if not math.isfinite(bfd):
            raise StepError("the joined lens has no power: give the image distance")
        image_distance = bfd
    surfaces[-1] = replace(surfaces[-1], thickness=float(image_distance))
    waves = tuple(float(w) for w in wavelengths_um)
    try:
        return LensPrescription(surfaces=tuple(surfaces), stop=chosen, aperture=("epd", float(epd)),
                                wavelengths_um=waves, primary_um=float(primary_um if primary_um is not None
                                                                         else waves[len(waves) // 2]),
                                field_angles_deg=tuple(float(a) for a in field_angles_deg), name=name)
    except PrescriptionError as exc:
        raise StepError(str(exc)) from None


# --- thickening -------------------------------------------------------------------------------------------------

def _sag(c: float, h: float) -> float:
    if c == 0.0:
        return 0.0
    q = 1.0 - (c * h) ** 2
    if q <= 0.0:
        raise StepError(f"a surface of radius {1.0 / c:g} mm cannot reach the semi-diameter {h:g} mm")
    return c * h * h / (1.0 + math.sqrt(q))


def semi_diameters(lens: LensPrescription, n_of: Optional[IndexOf] = None, margin: float = 1.05) -> List[float]:
    """Each surface's semi-diameter from the paraxial marginal and chief rays at the largest field,
    ``margin`` × (|y| + |ȳ|)."""
    om = None if lens.object_medium is None else Medium(n=float((n_of or own_index)(lens.object_medium)))
    table = seidel_table_of(replace(lens, surfaces=tuple(indexed(lens.surfaces, n_of)), object_medium=om))
    return [margin * (abs(s.y) + abs(s.ybar)) for s in table.surfaces]


def thicken(lens: LensPrescription, *, min_center: float = 1.5, min_edge: float = 1.0, min_air: float = 0.1,
            heights: Optional[Sequence[float]] = None, n_of: Optional[IndexOf] = None) -> LensPrescription:
    """A thin lens thickened, its focal length held.

    Each glass is at least ``min_center`` thick at its centre and ``min_edge`` at its edge; each air space is kept,
    or widened until the faces are ``min_air`` apart at the centre and at the rim. The edge is the smaller of the two
    faces' semi-diameters: ``heights`` (one per surface), else the record's own where every surface has one, else
    1.05 × (|y| + |ȳ|) of the paraxial rays. Then the last refracting surface's curvature is solved (secant) so
    the focal length is the thin lens's to 10⁻⁹, and the image is put at the paraxial focus.

    Raises:
        StepError: a mirror or a paraxial surface, a surface too steep for its semi-diameter, or a focal length
            the last surface cannot restore.
    """
    s = list(lens.surfaces)
    if any(x.mirror or x.focal_length is not None for x in s):
        raise StepError("thicken takes a lens of refracting surfaces (no mirror, no paraxial surface)")
    if heights is None:
        heights = ([x.semi_diameter for x in s] if all(x.semi_diameter for x in s)
                   else semi_diameters(lens, n_of))
    if len(heights) != len(s):
        raise StepError(f"{len(s)} surfaces need {len(s)} semi-diameters")
    f0 = numbers(lens, n_of)["focal_length"]
    for i in range(len(s) - 1):
        h = min(heights[i], heights[i + 1])
        rim = _sag(s[i].curvature, h) - _sag(s[i + 1].curvature, h)        # how much nearer the faces are at the rim
        if s[i].medium is not None:
            need = max(min_center, min_edge + rim)
        else:
            need = max(min_air, min_air + rim) if (s[i].curvature or s[i + 1].curvature) else 0.0
        if s[i].thickness < need:
            s[i] = replace(s[i], thickness=need)
    before = [lens.object_medium] + [x.medium for x in s[:-1]]
    last = max(i for i in range(len(s)) if s[i].medium != before[i])     # the last surface that refracts

    def power_gap(c: float) -> float:
        t = list(s)
        t[last] = replace(t[last], radius=math.inf if c == 0.0 else 1.0 / c)
        return 1.0 / numbers(replace(lens, surfaces=tuple(t)), n_of)["focal_length"] - 1.0 / f0

    c0 = s[last].curvature
    c1 = c0 + 1e-3 / max(abs(f0), 1.0)
    g0, g1 = power_gap(c0), power_gap(c1)
    for _ in range(12):
        if abs(g1) < 1e-12 / abs(f0):
            break
        if g1 == g0:
            raise StepError("the last surface's curvature does not change the power: the focal length is not held")
        c0, c1, g0 = c1, c1 - g1 * (c1 - c0) / (g1 - g0), g1
        g1 = power_gap(c1)
    else:
        raise StepError("the focal length was not restored in twelve steps")
    s[last] = replace(s[last], radius=math.inf if c1 == 0.0 else 1.0 / c1)
    out = replace(lens, surfaces=tuple(s))
    bfd = numbers(out, n_of)["back_focal_distance"]
    s[-1] = replace(s[-1], thickness=bfd)
    return replace(out, surfaces=tuple(s))


def refocus(lens: LensPrescription, n_of: Optional[IndexOf] = None) -> LensPrescription:
    """The record with its image at the paraxial focus: the last thickness the back focal distance at ``n_of``."""
    s = list(lens.surfaces)
    s[-1] = replace(s[-1], thickness=numbers(lens, n_of)["back_focal_distance"])
    return replace(lens, surfaces=tuple(s))


def _air(m: Optional[Medium]) -> bool:
    return m is None or (m.kind == "index" and m.n == 1.0)


def glasses(lens: LensPrescription) -> List[int]:
    """The surface (0-based) at the front of each glass, in order: glass k (from 1) is ``glasses(lens)[k - 1]``."""
    return [i for i, x in enumerate(lens.surfaces) if not _air(x.medium) and not x.mirror]


def remove_element(lens: LensPrescription, element: int, n_of: Optional[IndexOf] = None) -> LensPrescription:
    """A singlet taken out: its two surfaces gone, the air before it, its glass and the air after one air space;
    the stop kept on its surface, and the image refocused.

    Raises:
        StepError: no such glass, a glass cemented to another, the stop on the singlet, or the only element.
    """
    g = glasses(lens)
    if not 1 <= element <= len(g):
        raise StepError(f"no element {element}: the lens has {len(g)} glass(es)")
    if len(g) == 1:
        raise StepError("the only element cannot be taken out")
    s = list(lens.surfaces)
    i = g[element - 1]
    before = lens.object_medium if i == 0 else s[i - 1].medium
    if not _air(before) or i + 1 >= len(s) or not _air(s[i + 1].medium):
        raise StepError(f"element {element} is cemented to another: take out a singlet")
    if lens.stop - 1 in (i, i + 1):
        raise StepError(f"the stop is on element {element}: move it first")
    if i > 0:
        s[i - 1] = replace(s[i - 1], thickness=s[i - 1].thickness + s[i].thickness + s[i + 1].thickness)
    del s[i:i + 2]
    stop = lens.stop - 2 if lens.stop - 1 > i else lens.stop
    return refocus(replace(lens, surfaces=tuple(s), stop=stop, positions=()), n_of)


def move_stop(lens: LensPrescription, surface: int) -> LensPrescription:
    """The stop put at another surface (from 1); no surface moves, so the focus does not.

    Raises:
        StepError: no such surface.
    """
    if not 1 <= surface <= len(lens.surfaces):
        raise StepError(f"no surface {surface}: the lens has {len(lens.surfaces)}")
    return replace(lens, stop=int(surface))


def set_conic(lens: LensPrescription, surface: int, conic: float, plain: bool = False) -> LensPrescription:
    """A surface's conic set (from 1); with ``plain``, its aspheric terms cleared too. The vertex curvature, and
    so the paraxial focus, is unchanged.

    Raises:
        StepError: no such surface, or a plane surface (a conic on a plane is no curve).
    """
    if not 1 <= surface <= len(lens.surfaces):
        raise StepError(f"no surface {surface}: the lens has {len(lens.surfaces)}")
    s = list(lens.surfaces)
    x = s[surface - 1]
    if math.isinf(x.radius) and conic != 0.0:
        raise StepError(f"surface {surface} is plane: a conic needs a curvature")
    s[surface - 1] = replace(x, conic=float(conic), aspheric=() if plain else x.aspheric)
    return replace(lens, surfaces=tuple(s))


# --- a lens from surface rules ----------------------------------------------------------------------------------

#: The rules a surface of a chain follows, by name; a number is a radius.
RULES = {
    "C": "concentric: its centre where the chief ray crosses the axis (no coma, astigmatism, distortion or lateral "
         "colour from it)",
    "A": "aplanatic: the marginal ray's u/n the same on both sides (no spherical aberration, coma or astigmatism)",
    "M": "concentric about the marginal ray's focus: the marginal ray passes undeviated (no spherical aberration or "
         "coma)",
    "flat": "a plane",
}


def _rule_medium(value: Any, k: int) -> Optional[Medium]:
    try:
        return Medium.parse(value)
    except (PrescriptionError, KeyError, TypeError, ValueError) as exc:
        raise StepError(f"rule {k}: its medium {value!r}: {exc}") from None


def chain(rules: Sequence[Any], *, epd: float, field_angle_deg: float, stop_space: float, focal_length: float,
          field_angles_deg: Optional[Sequence[float]] = None, wavelengths_um: Sequence[float],
          primary_um: Optional[float] = None, name: str = "", n_of: Optional[IndexOf] = None
          ) -> Tuple[LensPrescription, float]:
    """A lens made surface by surface from rules, each surface's curvature set by the paraxial rays reaching it.

    The stop comes first (a plane in air), ``stop_space`` before the first rule; each rule is ``{"rule", "medium",
    "thickness"}``: the rule one of `RULES` or a radius, the medium after the surface (null: air), the thickness after
    it. The marginal ray enters at the pupil's edge, the chief ray at ``field_angle_deg`` through the stop's centre.
    The surfaces made, the lens is scaled to ``focal_length`` (every radius and thickness by one factor, the pupil
    kept): the rays' slopes and heights keep their ratios, so each surface keeps its rule. The image is put at the
    paraxial focus.

    Returns:
        The record (the stop surface 1) and the scale it was given.

    Raises:
        StepError: an unknown rule, a C surface where the chief ray crosses the axis (it would need no radius), an A
            or M surface where the marginal ray does (it is at an image), an A surface between two media of one
            index, a lens with no power or one that is negative when a positive focal length is asked.
    """
    if not math.isfinite(stop_space) or stop_space < 0.0:
        raise StepError(f"stop_space is a distance of zero or more, mm; got {stop_space!r}")
    index = own_index if n_of is None else n_of

    def n_in(m: Optional[Medium]) -> float:
        return 1.0 if m is None else float(index(m))

    tan = math.tan(math.radians(float(field_angle_deg)))
    surfaces = [PrescriptionSurface(radius=math.inf, thickness=float(stop_space), medium=None)]
    y, u, yb, ub, before = 0.5 * float(epd), 0.0, float(stop_space) * tan, tan, None
    for k, r in enumerate(rules, start=1):
        if not isinstance(r, dict) or "rule" not in r or set(r) - {"rule", "medium", "thickness"}:
            raise StepError(f"rule {k}: {{\"rule\", \"medium\", \"thickness\"}}, got {r!r}")
        after = _rule_medium(r.get("medium"), k)
        t = float(r.get("thickness", 0.0))
        n, n2 = n_in(before), n_in(after)
        rule = r["rule"]
        if rule == "C":
            if yb == 0.0:
                raise StepError(f"rule {k}: a C surface where the chief ray crosses the axis needs no radius")
            c = -ub / yb
        elif rule == "A":
            if y == 0.0:
                raise StepError(f"rule {k}: an A surface where the marginal ray crosses the axis is at an image")
            if n == n2:
                raise StepError(f"rule {k}: an A surface changes the index; the medium after is the one before")
            c = -u * (n + n2) / (n * y)
        elif rule == "M":
            if y == 0.0:
                raise StepError(f"rule {k}: an M surface where the marginal ray crosses the axis is at an image")
            c = -u / y
        elif rule == "flat":
            c = 0.0
        elif isinstance(rule, (int, float)) and not isinstance(rule, bool) and rule != 0:
            c = 0.0 if math.isinf(rule) else 1.0 / float(rule)
        else:
            raise StepError(f"rule {k}: one of {', '.join(RULES)} or a radius, got {rule!r}")
        u = (n * u - y * c * (n2 - n)) / n2
        ub = (n * ub - yb * c * (n2 - n)) / n2
        y, yb = y + t * u, yb + t * ub
        surfaces.append(PrescriptionSurface(radius=math.inf if c == 0.0 else 1.0 / c, thickness=t, medium=after))
        before = after
    f0 = first_order(indexed(surfaces, n_of))["focal_length"]
    if not math.isfinite(f0) or f0 == 0.0:
        raise StepError("the chain has no power: no focal length to scale it to")
    scale = float(focal_length) / f0
    if scale <= 0.0:
        raise StepError(f"the chain's focal length is {f0:.6g} mm: its sign is not the one asked ({focal_length:g})")
    surfaces = [replace(x, radius=x.radius * scale, thickness=x.thickness * scale) for x in surfaces]
    angles = tuple(field_angles_deg) if field_angles_deg is not None else (0.0, 0.7 * field_angle_deg, field_angle_deg)
    lens = join([LensPrescription(surfaces=tuple(surfaces), stop=1, aperture=("epd", float(epd)),
                                  wavelengths_um=tuple(wavelengths_um),
                                  primary_um=float(primary_um if primary_um is not None
                                                   else wavelengths_um[len(wavelengths_um) // 2]),
                                  field_angles_deg=angles, name=name)], [],
                epd=epd, field_angles_deg=angles, wavelengths_um=wavelengths_um, primary_um=primary_um, name=name,
                n_of=n_of)
    return lens, scale


__all__ = ["IndexOf", "RULES", "StepError", "chain", "glasses", "indexed", "join", "move_stop", "numbers", "own_index",
           "refocus", "remove_element", "semi_diameters", "set_conic", "thicken"]
