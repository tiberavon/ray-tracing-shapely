"""
Python-specific module: sms tools -- an agent designs by wavefronts for a prescribed output and asks whether an optic couples or shapes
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
PYTHON-SPECIFIC MODULE: sms tools
===============================================================================
Five tools on the SMS method and wavefronts for a prescribed output (Chaves
ch. 9 and 10):

    design_intensity_reflector(intensity, theta_max_deg, etendue)  a CPC-type mirror optic for an intensity: its x-theta
                                                                   region, emitter, arms, and how exactly it is met
    design_xx_concentrator(r1, r2, theta_deg, p0, ..., add)        an SMS XX: its mirrors, aperture, the secondary's shadow
    refractive_disturbance(element, samples)                       an SMS lens's field from its edge rays: how far its
                                                                   exit surface bends the field lines
    design_irradiance_lens(irradiance, emitter, receiver, o1, n)   a lens for a prescribed irradiance: its outline and
                                                                   the receiver's uncontrolled centre
    coupling_report(emitter, receiver, optic | element, measured)  U1...U4: couples or shapes, the margin, the tolerance

An intensity or an irradiance is given as samples ``[[angle or x, value],
...]``, interpolated linearly and held at its ends (an intensity as its lit
area I / cos(theta): a constant one is the CPC's I = cos(theta)); samples at
one sign only are taken as symmetric (the value at -t is the value at t).
None is the constant one (for an intensity, the CPC's).

The elements read from the attached scene (`builder.agentic.attach`) are an
RR lens (`refractive_disturbance`, `coupling_report`'s ``element``) and the
scene's only source (``measured``). Every result carries ``validity_3d``:
these designs are sections, exact as an extrusion's; as a solid of
revolution only for the meridional rays.

Like the field tools: plain dicts, ``{"status": "ok", "data"}`` or
``{"status": "error", "message"}``, never raising (`KA3`, `KA4`); a name not
found says where the names are (`KA2`); every argument checked (`KA9`); lists
capped and saying so (`KA8`). Added to the core's tool lists by `register()`,
called explicitly (`KA7`).
===============================================================================
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional

from .agentic import _editor, _error, _number, _ok, _send
from .field_tools import _round, _segment, _xy

#: The most points a returned curve is sampled at (KA8).
MAX_POINTS = 60
#: The most samples an intensity or irradiance takes.
MAX_SAMPLES = 400
VALIDITY_3D = {"extrude": "exact: the design is the section of a trough",
               "revolve": "for the meridional rays only: a design in the section is not one for the solid's skew rays",
               "note": "a 2D design (Chaves ch. 9-10); the 3D methods are not built here"}


def _shape(samples: Any, what: str, per: Optional[Callable[[float], float]] = None) -> Callable[[float], float]:
    """A positive function from samples [[t, v], ...]: linear between them, held at the ends; one sign of t only
    is mirrored. With ``per``, v / per(t) is the one interpolated (and multiplied back)."""
    if samples is None:
        return per or (lambda t: 1.0)
    if not isinstance(samples, (list, tuple)) or not 2 <= len(samples) <= MAX_SAMPLES:
        raise ValueError(f"{what} is 2 to {MAX_SAMPLES} samples [[t, value], ...], or null for a constant; "
                         f"got {samples!r}"[:300])
    pts = sorted(_xy(s, f"{what}'s sample") for s in samples)
    if any(b[0] <= a[0] for a, b in zip(pts, pts[1:])):
        raise ValueError(f"{what}'s samples must be at distinct points")
    if any(v <= 0 for _, v in pts):
        raise ValueError(f"{what}'s values must be positive")
    mirrored = pts[0][0] >= 0 or pts[-1][0] <= 0
    unit = per or (lambda t: 1.0)
    ts, vs = [p[0] for p in pts], [p[1] / unit(p[0]) for p in pts]

    def f(t: float) -> float:
        if mirrored:
            t = abs(t) if ts[0] >= 0 else -abs(t)
        if t <= ts[0]:
            return vs[0] * unit(t)
        if t >= ts[-1]:
            return vs[-1] * unit(t)
        k = next(i for i in range(1, len(ts)) if ts[i] >= t)
        w = (t - ts[k - 1]) / (ts[k] - ts[k - 1])
        return (vs[k - 1] + w * (vs[k] - vs[k - 1])) * unit(t)
    return f


def _thin(points: List[Any], k: int = MAX_POINTS) -> List[List[Optional[float]]]:
    """At most k of the points, the ends kept, rounded."""
    if len(points) > k:
        step = (len(points) - 1) / (k - 1)
        points = [points[round(i * step)] for i in range(k)]
    return [[_round(float(p[0]), 9), _round(float(p[1]), 9)] for p in points]


def _owners() -> List[Any]:
    out = []
    for obj in _editor().scene.objs:
        owner = obj
        while getattr(owner, "_built_inside", None) is not None:
            owner = owner._built_inside
        if owner not in out:
            out.append(owner)
    return out


def _lens(name: Any) -> Any:
    lenses = [o for o in _owners() if type(o).__name__ == "RRLens"]
    for o in lenses:
        if o.name == name:
            return o
    raise LookupError(f"no RR lens named {name!r}; RR lenses in the attached scene: "
                      f"{', '.join(str(o.name) for o in lenses) or 'none'}")


def _lens_source(lens: Any) -> tuple:
    from ..optical_elements.placement import to_scene  # noqa: PLC0415
    return (to_scene(lens, lens.e1), to_scene(lens, lens.e2))


# --- the tools ----------------------------------------------------------------------------


def design_intensity_reflector(intensity: Optional[List[List[float]]], theta_max_deg: float, etendue: float,
                               n: float = 1.0) -> Dict[str, Any]:
    """A CPC-type mirror optic for a prescribed intensity (Chaves §10.2): the x-theta region, the emitter
    the étendue sets, the two arms, and how exactly the region is met (``tail_error_deg``: 0 for the CPC)."""
    from ..optical_elements.prisms.xtheta import XThetaDesign, design_reflector  # noqa: PLC0415
    try:
        th = _number(theta_max_deg, "theta_max_deg")
        if not 0 < th < 90:
            raise ValueError(f"theta_max_deg is in (0, 90), got {th}")
        u = _number(etendue, "etendue")
        if u <= 0:
            raise ValueError(f"etendue must be positive, got {u}")
        # Interpolated as the lit area I / cos(theta) (Chaves eq. 10.7): samples of a monotone lit area stay
        # monotone between them, where a chord of I would make it saw-tooth and fold.
        cos = lambda t: math.cos(math.radians(t))  # noqa: E731
        design = XThetaDesign.from_intensity(_shape(intensity, "intensity", per=cos), th, u, n=_number(n, "n"))
        r = design_reflector(design)
        lower, upper = design.boundaries()
        return _ok({"emitter": [list(p) for p in r.emitter], "aperture": [list(p) for p in r.aperture],
                    "height": _round(r.height), "tail_error_deg": _round(r.tail_error_deg),
                    "end_offset": _round(r.end_offset),
                    "left_arm": _thin(list(r.left[0])), "right_arm": _thin(list(r.right[0])),
                    "region": {"c1": _thin(lower), "c2": _thin(upper), "note": "(x, theta degrees) along the aperture"},
                    "exact": r.tail_error_deg < 1e-6, "validity_3d": VALIDITY_3D})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def design_xx_concentrator(r1: List[float], r2: List[float], theta_deg: float, p0: List[float],
                           p1_extension: float = 4.0, primary_half_width: float = 3.0,
                           secondary_decenter: float = 0.0, add: bool = False) -> Dict[str, Any]:
    """An SMS XX concentrator (Chaves §9.4): a primary mirror and a secondary above it onto a receiver R1R2
    facing up; its aperture, its two mirrors and the étendue the secondary shades. With ``add``, placed in the
    attached scene (undoable)."""
    from ..core.scene import Scene  # noqa: PLC0415
    from ..optical_elements.prisms.xx_concentrator import XXConcentrator  # noqa: PLC0415
    try:
        args = {"r1": list(_xy(r1, "r1")), "r2": list(_xy(r2, "r2")), "theta_deg": _number(theta_deg, "theta_deg"),
                "p0": list(_xy(p0, "p0")), "p1_extension": _number(p1_extension, "p1_extension"),
                "primary_half_width": _number(primary_half_width, "primary_half_width"),
                "secondary_decenter": _number(secondary_decenter, "secondary_decenter")}
        if not isinstance(add, bool):
            raise ValueError(f"add is true or false, got {add!r}")
        xx = XXConcentrator(Scene(), name="xx", **args)
        out: Dict[str, Any] = {"args": args, "aperture_width": _round(xx.aperture_width),
                               "secondary_width": _round(xx.secondary_width), "shadow": xx.shadow(),
                               "primary": _thin(xx.primary.sample_points(MAX_POINTS)),
                               "secondary": _thin(xx.secondary.sample_points(MAX_POINTS)),
                               "validity_3d": VALIDITY_3D}
        if add:
            state = _send({"type": "place", "name": "XXConcentrator", "args": args})
            if state["error"]:
                return _error(state["error"])
            out["added_as"] = state["selected"]["name"] if state.get("selected") else None
        return _ok(out)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def refractive_disturbance(element: str, samples: int = 41) -> Dict[str, Any]:
    """An RR lens's field from its own edge rays, nothing traced (Field Theory §4.1): across its exit surface
    J.N on both sides (equal: étendue is conserved) and the angle the surface bends the field lines, 0 where it
    is quasipotential."""
    from ..analysis.sms_field import SMSField, refractive_disturbance as disturbance  # noqa: PLC0415
    try:
        k = int(_number(samples, "samples"))
        if not 3 <= k <= 201:
            raise ValueError(f"samples is 3 to 201, got {samples!r}")
        lens = _lens(element)
        d = disturbance(SMSField(lens, _lens_source(lens), lens.n_lens), samples=k)
        rows = d["points"]
        return _ok({"element": element, "max_bend_deg": _round(d["max_bend_deg"]),
                    "max_flux_mismatch": d["max_flux_mismatch"],
                    "points": [{"point": [_round(r["point"][0]), _round(r["point"][1])],
                                "bend_deg": _round(r["bend_deg"])} for r in rows[:MAX_POINTS]],
                    "capped": len(rows) > MAX_POINTS, "validity_3d": VALIDITY_3D})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def design_irradiance_lens(irradiance: Optional[List[List[float]]], emitter: List[List[float]],
                           receiver: List[List[float]], o1: List[float], n: float = 1.5,
                           steps: int = 200) -> Dict[str, Any]:
    """A lens for a prescribed irradiance on a flat receiver (Chaves §10.3): flat bottom, the top designed from
    its edge O1 to the axis. Returns its outline (a CurvedGlass path), the étendue it takes and the receiver's
    central stretch it does not control."""
    from ..optical_elements.prisms.irradiance_lens import design_irradiance_lens as design  # noqa: PLC0415
    try:
        k = int(_number(steps, "steps"))
        if not 20 <= k <= 2000:
            raise ValueError(f"steps is 20 to 2000, got {steps!r}")
        lens = design(_shape(irradiance, "irradiance"), _segment(emitter, "emitter"), _segment(receiver, "receiver"),
                      _xy(o1, "o1"), n=_number(n, "n"), steps=k)
        return _ok({"etendue": _round(lens.etendue), "uncontrolled": [_round(v) for v in lens.uncontrolled],
                    "top": _thin([q.p for q in lens.top]), "path": [dict(p) for p in lens.path][:4 * MAX_POINTS],
                    "n": lens.n, "validity_3d": VALIDITY_3D})
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


def coupling_report(emitter: List[List[float]], receiver: List[List[float]], optic: Optional[List[Any]] = None,
                    element: Optional[str] = None, n: float = 1.0, measured: bool = False,
                    seeds: Optional[List[int]] = None) -> Dict[str, Any]:
    """Whether an optic couples its emitter's bundle to its receiver or shapes the light on it (Chaves §10.4):
    U1 (emitter to the optic), U2 (optic to the receiver), U3 (optic to the lit stretch), U4 (delivered), the
    margin U2/U1 - 1 and the tolerance class it gives. With ``measured``, U4 and the lit stretch traced from the
    attached scene."""
    from ..analysis.coupling import apertures_of, coupling_report as report  # noqa: PLC0415
    try:
        if (optic is None) == (element is None):
            raise ValueError("give either optic (its aperture [[x1, y1], [x2, y2]], or [entry, exit]) or element "
                             "(an RR lens of the attached scene), not both and not neither")
        if element is not None:
            ap = apertures_of(_lens(element))
        elif isinstance(optic, (list, tuple)) and len(optic) == 2 and all(
                isinstance(s, (list, tuple)) and len(s) == 2 and isinstance(s[0], (list, tuple)) for s in optic):
            ap = (_segment(optic[0], "the entry aperture"), _segment(optic[1], "the exit aperture"))
        else:
            ap = _segment(optic, "optic")
        if not isinstance(measured, bool):
            raise ValueError(f"measured is true or false, got {measured!r}")
        sd = [1, 2] if seeds is None else [int(_number(s, "seed")) for s in seeds]
        if not 1 <= len(sd) <= 8:
            raise ValueError("seeds: 1 to 8 of them")
        r = report(ap, _segment(emitter, "emitter"), _segment(receiver, "receiver"), _number(n, "n"),
                   scene=_editor().scene if measured else None, seeds=sd)
        out = r.as_dict()
        out["validity_3d"] = VALIDITY_3D
        return _ok(out)
    except Exception as exc:  # noqa: BLE001
        return _error(f"{type(exc).__name__}: {exc}")


# --- the registration ----------------------------------------------------------------------

_POINT = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
_SEGMENT = {"type": "array", "items": _POINT, "minItems": 2, "maxItems": 2}
_SAMPLES = {"type": ["array", "null"], "items": _POINT,
            "description": "Samples [[t, value], ...], linear between them; at one sign of t only, mirrored; null for "
                           "a constant."}

TOOLS = [
    (design_intensity_reflector, "Design a CPC-type mirror optic for a prescribed intensity (Chaves 10.2, the x-theta "
                                 "diagram): the region, the Lambertian emitter the etendue sets, the two arms, and how "
                                 "exactly the region is met (tail_error_deg, 0 for the CPC). A lit area growing away "
                                 "from theta = 0 (a batwing) is refused.",
     {"type": "object", "properties": {
         "intensity": {**_SAMPLES, "description": "I(theta), theta in degrees: " + _SAMPLES["description"]},
         "theta_max_deg": {"type": "number", "description": "The largest emission angle, (0, 90)."},
         "etendue": {"type": "number", "description": "The emitter's 2D etendue the optic carries."},
         "n": {"type": "number", "default": 1.0}},
      "required": ["intensity", "theta_max_deg", "etendue"]}),
    (design_xx_concentrator, "Design an SMS XX concentrator (Chaves 9.4): a primary mirror and a secondary above it "
                             "onto a receiver R1R2 facing up. Returns the aperture, the mirrors and the etendue the "
                             "secondary shades; with add, places it in the attached scene.",
     {"type": "object", "properties": {
         "r1": {**_POINT, "description": "The receiver's left end."}, "r2": {**_POINT, "description": "Its right end."},
         "theta_deg": {"type": "number", "description": "The acceptance half-angle, (0, 90)."},
         "p0": {**_POINT, "description": "The secondary's vertex, on the receiver's bisector, above it."},
         "p1_extension": {"type": "number", "default": 4.0},
         "primary_half_width": {"type": "number", "default": 3.0},
         "secondary_decenter": {"type": "number", "default": 0.0, "description": "A deliberate misalignment."},
         "add": {"type": "boolean", "default": False}},
      "required": ["r1", "r2", "theta_deg", "p0"]}),
    (refractive_disturbance, "An RR lens's field from its own edge rays, nothing traced: across its exit surface, J.N "
                             "on both sides (equal: etendue is conserved) and the angle the surface bends the field "
                             "lines there, 0 where it is quasipotential. A guide for sculpting it.",
     {"type": "object", "properties": {
         "element": {"type": "string", "description": "An RR lens of the attached scene."},
         "samples": {"type": "integer", "default": 41, "description": "Points along the exit surface, 3 to 201."}},
      "required": ["element"]}),
    (design_irradiance_lens, "Design a lens for a prescribed irradiance on a flat receiver (Chaves 10.3): a flat "
                             "bottom through its edge O1, the top designed from O1 to the axis. Returns its outline "
                             "(a CurvedGlass path), the etendue it takes and the receiver's uncontrolled centre. An "
                             "irradiance the whole lens cannot give at the receiver's edge is refused, with the numbers.",
     {"type": "object", "properties": {
         "irradiance": {**_SAMPLES, "description": "E(x) along the receiver: " + _SAMPLES["description"]},
         "emitter": {**_SEGMENT, "description": "A Lambertian emitter below the lens, [[x1, y], [x2, y]]."},
         "receiver": {**_SEGMENT, "description": "The receiver above it, [[x1, y], [x2, y]], symmetric about x = 0."},
         "o1": {**_POINT, "description": "The lens's left edge, on its flat bottom."},
         "n": {"type": "number", "default": 1.5}, "steps": {"type": "integer", "default": 200}},
      "required": ["irradiance", "emitter", "receiver", "o1"]}),
    (coupling_report, "Whether an optic couples its emitter's bundle to its receiver or shapes the light on it "
                      "(Chaves 10.4): U1 (emitter to the optic), U2 (optic to the receiver), U3 (optic to the lit "
                      "stretch), U4 (what it delivers), the margin U2/U1 - 1 and the tolerance it buys (none: light "
                      "lost at first order in a misalignment). With measured, U4 and the lit stretch are traced from "
                      "the attached scene (its only source the emitter, Lambertian, random).",
     {"type": "object", "properties": {
         "emitter": {**_SEGMENT, "description": "E1E2."}, "receiver": {**_SEGMENT, "description": "R1R2."},
         "optic": {"type": "array", "description": "The optic's aperture [[x1, y1], [x2, y2]], or [entry, exit] for "
                                                   "a lens with a thick rim."},
         "element": {"type": "string", "description": "Instead of optic: an RR lens of the attached scene."},
         "n": {"type": "number", "default": 1.0, "description": "The medium outside the optic."},
         "measured": {"type": "boolean", "default": False},
         "seeds": {"type": "array", "items": {"type": "integer"}, "description": "For measured; default [1, 2]."}},
      "required": ["emitter", "receiver"]}),
]


def register() -> bool:
    """Add the five SMS tools to the core's tool lists, once. Call before the MCP server starts.

    Returns:
        True if they were added now, False if they already were.
    """
    from ..analysis.tool_registry import get_agentic_tools, register_tool  # noqa: PLC0415
    present = {t["name"] for t in get_agentic_tools()}
    if all(fn.__name__ in present for fn, _, _ in TOOLS):
        return False
    for fn, description, schema in TOOLS:
        if fn.__name__ not in present:
            register_tool(fn, description, schema, module="ray_tracing_shapely.builder.sms_tools")
    return True


__all__ = ["MAX_POINTS", "MAX_SAMPLES", "TOOLS", "coupling_report", "design_intensity_reflector",
           "design_irradiance_lens", "design_xx_concentrator", "refractive_disturbance", "register"]
