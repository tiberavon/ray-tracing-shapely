"""
Python-specific module: scene builder starters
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
What a new designed element's form starts from
===============================================================================
A designed element's constructor asks for numbers that only make sense
together: an RR lens's four edge points and two seed angles, an RX
concentrator's receiver and the depth of its mirror. A form that starts them
at zero, or empty, asks the person to know a working design before they have
seen one.

So each recipe has an example: a design known to build (from the tests, and
from the book's own examples where there is one), with which of its
arguments are points and which are lengths. A form starts from the example
scaled and moved into the part of the scene in view (`suggested_args`):
points and lengths scale, angles, refractive indices and counts do not, and
geometrical optics is unchanged by a change of scale. Each parameter also
carries its unit and a line of help (`parameter_info`), from the
constructor's own docstring where it has one.
===============================================================================
"""

from __future__ import annotations

import inspect
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..analysis import scene_file as sf

#: How much of the view's smaller side a suggested element spans.
VIEW_SHARE = 0.45

#: Recipes the palette does not offer: made by another tool, not from a form. The Köhler lenses and the
#: aplanatic optics are built in code for now (the channelled one is built on another element, which a
#: form cannot give). A light pipe's centre line is a list of segments, which a form's example does not scale yet; a faces glass
#: is its bricks joined (``join_faces``), a list of faces no form gives.
NOT_IN_PALETTE = ("SculptedGlass", "MilledGlass", "FlowLinePair", "KohlerLens", "KohlerChannelledLens", "KohlerIrradianceLens",
                  "KohlerXX", "ShellMixer", "KohlerPlate", "AplanaticOptic",
                  "KohlerRX", "PeriodicKohlerLens", "PeriodicKohlerPlate", "SMSIrradianceLens", "LightPipe", "FacesGlass")

#: Parameters whose value is dimensionless, though a float.
_DIMENSIONLESS = {"n", "n_prism", "n_target", "conic", "c_fraction", "n_sample_range"}


def _parabola(f: float, xs: Sequence[float]) -> Tuple[List[List[float]], List[List[float]]]:
    """Points on y = x^2 / (4 f), and their normals."""
    pts, nrm = [], []
    for x in xs:
        s = x / (2 * f)
        h = math.hypot(s, 1.0)
        pts.append([x, x * x / (4 * f)])
        nrm.append([-s / h, 1.0 / h])
    return pts, nrm


_SPLINE_POINTS, _SPLINE_NORMALS = _parabola(2.0, [-2.0, -1.0, 0.0, 1.0, 2.0])


@dataclass(frozen=True)
class Example:
    """A design known to build, and how to scale it.

    Args:
        summary: One line: what the element is.
        args: The example's arguments, as the scene file writes them.
        extent: ``(min_x, min_y, max_x, max_y)`` of the built example, its point arguments included
            (`example_extent`; a test checks it).
        points: The arguments that are points, or lists of points: scaled about the extent's centre
            and moved with it.
        lengths: The arguments that are lengths, or offsets (lists of lengths, e.g. a point relative to the
            element's position): scaled, not moved.
        help: A parameter's help, where its constructor's docstring has none.
    """

    summary: str
    args: Dict[str, Any]
    extent: Tuple[float, float, float, float]
    points: Tuple[str, ...] = ()
    lengths: Tuple[str, ...] = ()
    help: Dict[str, str] = field(default_factory=dict)


EXAMPLES: Dict[str, Example] = {
    "CircularArcMirror": Example(
        "A mirror on a circular arc: concave towards its axis direction when the radius is positive.",
        {"vertex": [0.0, 0.0], "axis": [1.0, 0.0], "radius": 10.0, "semi_diameter": 8.0},
        (0.0, -8.0, 4.0, 8.0),
        points=("vertex",), lengths=("radius", "semi_diameter"),
        help={"vertex": "The arc's vertex, on its axis.",
              "axis": "Direction of the axis from the vertex (need not be unit).",
              "radius": "Radius of curvature, signed: positive puts the centre along +axis.",
              "semi_diameter": "The arc spans this far either side of the axis.",
              "extent": "Or the (start, end) it spans across the axis, for an off-axis piece."}),
    "AngleRotator": Example(
        "An angle rotator (Chaves Example 3.5): three flat mirrors and an elliptical arc that turn light filling "
        "±θ through one aperture by β, out of another of the same width.",
        {"aperture_width": 1.0, "half_angle_deg": 45.0, "rotation_deg": 50.0, "position": [0.0, 0.0]},
        (-2.49006, 0.0, 2.49006, 1.657552),
        points=("position",), lengths=("aperture_width",)),
    "CEC": Example(
        "A compound elliptical concentrator (Chaves 3.2): two elliptical mirrors that send a source's edge "
        "rays at a finite distance to the receiver's opposite edges.",
        {"receiver_width": 1.0, "source_width": 6.0, "source_distance": 8.0, "position": [0.0, 0.0]},
        (-1.02096, 0.0, 1.02096, 3.29129),
        points=("position",), lengths=("receiver_width", "source_width", "source_distance")),
    "CMEC": Example(
        "A compound macrofocal elliptical concentrator (Chaves Example 3.2): an involute and a macrofocal ellipse "
        "each side, onto a tube from a source at a finite distance.",
        {"receiver_diameter": 2.0, "source_width": 10.0, "source_distance": 10.0, "position": [0.0, 0.0]},
        (-4.374194, -1.570771, 4.374194, 7.768373),
        points=("position",), lengths=("receiver_diameter", "source_width", "source_distance")),
    "CMPC": Example(
        "A compound macrofocal parabolic concentrator (Chaves Example 3.4): an involute and a macrofocal parabola "
        "each side, light within ±θ onto a tube.",
        {"receiver_diameter": 2.0, "half_angle_deg": 40.0, "position": [0.0, 0.0]},
        (-4.887451, -1.570759, 4.887451, 7.380361),
        points=("position",), lengths=("receiver_diameter",)),
    "CPC": Example(
        "A compound parabolic concentrator: two parabolic mirrors that take every ray within the acceptance "
        "angle onto the receiver, and none outside it.",
        {"receiver_width": 1.0, "half_angle_deg": 15.0, "position": [0.0, 0.0]},
        (-1.93185, 0.0, 1.93185, 9.07579),
        points=("position",), lengths=("receiver_width",)),
    "ConicMirror": Example(
        "A conic mirror (a parabola here: conic -1), given by its vertex, axis and vertex radius.",
        {"vertex": [0.0, 0.0], "axis": [1.0, 0.0], "radius": 10.0, "conic": -1.0, "semi_diameter": 10.0},
        (0.0, -10.0, 5.0, 10.0),
        points=("vertex",), lengths=("radius", "semi_diameter")),
    "DTIRCPrism": Example(
        "A dielectric TIR concentrator (DTIRC) with a circular-arc entrance aperture, for a given acceptance angle.",
        {"theta_deg": 10.0, "n": 1.5, "size": 30.0, "position": [0.0, 0.0]},
        (-22.9813, -22.5015, 22.9813, 44.1542),
        points=("position",), lengths=("size",)),
    "EquilateralPrism": Example(
        "An equilateral prism.",
        {"side_length": 50.0, "position": [0.0, 0.0]},
        (-25.0, -14.4338, 25.0, 28.8675),
        points=("position",), lengths=("side_length",)),
    "FresnelLens": Example(
        "A straight-facet Fresnel collimator for a point source at its focus F (the position).",
        {"focal_distance": 20.0, "semi_diameter": 15.0, "zones": 5, "position": [0.0, 0.0]},
        (0.0, -15.0, 21.4468, 15.0),
        points=("position",), lengths=("focal_distance", "semi_diameter", "thickness"),
        help={}),
    "RRLens": Example(
        "An SMS lens with two refracting surfaces (RR, Chaves Example 9.1): the rays from the source's edge "
        "E1 meet the receiver's edge R2 with one optical path, and those from E2 meet R1.",
        {"e1": [-1.0, 2.0], "e2": [1.0, 2.0], "r1": [-0.5, -2.0], "r2": [0.5, -2.0],
         "seed_n_angle_deg": 303.3, "seed_x_angle_deg": 42.7},
        (-1.0, -2.0, 1.0, 2.0),
        points=("e1", "e2", "r1", "r2"), lengths=("etendue",),
        help={"e1": "The source's left edge point. E1 and E2 are mirror images about the lens's axis.",
              "e2": "The source's right edge point.",
              "r1": "The receiver's left edge point, mirror image of R2 about the same axis.",
              "r2": "The receiver's right edge point.",
              "seed_n_angle_deg": "The first surface's seed direction (the book's free choice; Example 9.1: 303.3).",
              "seed_x_angle_deg": "The second surface's seed direction (Example 9.1: 42.7).",
              "etendue": "The étendue U the lens transfers (a length, in 2D).",
              "n_points_per_section": "Points per section of each surface (the book's Np; more points, a "
                                      "tighter focus).",
              "edges": "\"spline\" (each surface an exact spline through its points) or \"polyline\"."}),
    "RXConcentrator": Example(
        "An SMS RX concentrator: a refracting top surface and a mirror, onto a receiver immersed in the glass.",
        {"r1": [-0.5, 0.0], "r2": [0.5, 0.0], "theta_deg": 2.0, "n": 1.5},
        (-8.21548, -10.0891, 8.21548, 2.0),
        points=("r1", "r2"), lengths=("top_height", "mirror_depth")),
    "DomeOverMirror": Example(
        "A dome of glass over a flat mirror, for trying meshes.",
        {"n": 1.5, "phi_edge_deg": 50.0, "size": 30.0, "depth": 45.0, "position": [0.0, 0.0]},
        (-22.9813, -63.4327, 22.9813, 11.5673),
        points=("position",), lengths=("size", "depth", "receiver_half_width")),
    "RXIOpticDirect": Example(
        "An SMS RXI optic by direct calculation (Chaves 9.7): its front surface refracts the light in and "
        "totally internally reflects it from the back mirror. It takes a few seconds to build.",
        {"r1": [-1.0, 0.0], "r2": [1.0, 0.0], "theta_deg": 10.0, "n": 1.5},
        (-6.11142, -0.947786, 6.11142, 1.6),
        points=("r1", "r2"), lengths=("aperture_height", "q_depth", "c_rise", "d_extension", "s_cr1")),
    "RefractometerPrism": Example(
        "A symmetric trapezoidal refractometer prism, its shape computed from the range of sample indices.",
        {"n_prism": 1.72, "n_sample_range": [1.33, 1.6], "measuring_surface_length": 20.0, "position": [0.0, 0.0]},
        (-10.0, -5.0, 10.0, 5.0),
        points=("position",), lengths=("measuring_surface_length",)),
    "CriticalRayRefractometerPrism": Example(
        "A refractometer prism built from its critical ray: square in, the critical angle at the measuring surface, square out.",
        {"n_prism": 1.72, "n_target": 1.33, "ray_path_length": 20.0, "position": [0.0, 0.0]},
        (-12.932331, -6.340942, 12.932331, 6.340942),
        points=("position",), lengths=("ray_path_length",)),
    "RightAnglePrism": Example(
        "A right-angle prism.",
        {"leg_length": 30.0, "position": [0.0, 0.0]},
        (-10.0, -10.0, 20.0, 20.0),
        points=("position",), lengths=("leg_length",)),
    "SingletLens": Example(
        "A singlet lens from its two radii (Optiland's sign convention), its thickness and its aperture.",
        {"radius_front": 60.0, "radius_back": -20.0, "thickness": 5.0, "semi_diameter": 10.0, "position": [0.0, 0.0]},
        (0.0, -10.0, 5.0, 10.0),
        points=("position",), lengths=("radius_front", "radius_back", "thickness", "semi_diameter")),
    "SplineMirror": Example(
        "A mirror through given points with given normals (a parabola here).",
        {"points": _SPLINE_POINTS, "normals": _SPLINE_NORMALS},
        (-2.0, 0.0, 2.0, 0.5),
        points=("points",)),
    "TIRCollimator": Example(
        "The LED collimator of US 7,762,697 B2 (FIG. 3), for an LED at its focus F (the position).",
        {"position": [0.0, 0.0]},
        (0.0, -33.5, 41.7, 33.5),
        points=("position",),
        lengths=("lens_distance", "cavity_radius", "cavity_depth", "center_thickness", "mount_radius",
                 "mount_length", "outer_radius")),
    "CECSecondary": Example(
        "A two-stage solar concentrator (Chaves Example 6.1): a parabolic primary and a CEC secondary at its "
        "focus, its source the primary's rims.",
        {"aperture_width": 2.0, "rim_angle_deg": 15.0, "half_angle_deg": 1.0, "position": [0.0, 0.0]},
        (-1.0, -3.797877, 1.0, 0.351197),
        points=("position",), lengths=("aperture_width",)),
    "TERC": Example(
        "A two-stage solar concentrator (Chaves Examples 6.3, 6.4): a parabolic primary and a tailored edge-ray "
        "secondary, onto a flat receiver or a tube.",
        {"aperture_width": 2.0, "rim_angle_deg": 36.6, "half_angle_deg": 0.572958, "receiver": "flat",
         "truncation_deg": 20.0, "position": [0.0, 0.0]},
        (-1.0, -1.51186, 1.0, 0.0),
        points=("position",), lengths=("aperture_width",)),
    "TrumpetSecondary": Example(
        "A two-stage solar concentrator (Chaves Example 6.2): a parabolic primary and a truncated trumpet "
        "secondary, its hyperbolas' foci where the primary's edge rays cross.",
        {"aperture_width": 2.0, "rim_angle_deg": 19.5, "half_angle_deg": 1.0, "cut_deg": 62.0,
         "position": [0.0, 0.0]},
        (-1.0, -2.909829, 1.0, 0.0),
        points=("position",), lengths=("aperture_width",)),
    "SteppedFlowLine": Example(
        "A stepped flow-line concentrator (Chaves Example 7.1): small CPCs over one tilted parabola, onto a "
        "tilted receiver; A, the left end of the line between them, at the position.",
        {"receiver_width": 0.6, "half_angle_deg": 20.0, "cells": 4, "position": [0.0, 0.0]},
        (-0.432856, -0.63236, 1.943858, 1.224646),
        points=("position",), lengths=("receiver_width",)),
    "EdgeRayLuminaire": Example(
        "An edge-ray luminaire (Chaves Examples 8.1, 8.2): a mirror each side of a flat source, lighting a "
        "distant plane evenly; the source's centre at the position.",
        {"source_width": 1.0, "start": [1.82, 1.3], "edge": "far", "samples": 41, "position": [0.0, 0.0]},
        (-1.82, 0.0, 1.82, 1.3),
        points=("position",), lengths=("source_width", "start")),
    "TubularLuminaire": Example(
        "An edge-ray luminaire for a tubular source (Chaves Example 8.3): an involute under the tube and a "
        "mirror each side; the tube's centre at the position.",
        {"radius": 1.0, "start": [10.4, 6.5], "mu_deg": 75.0, "theta_m_deg": -31.0, "samples": 41,
         "position": [0.0, 0.0]},
        (-10.4, -1.570782, 10.4, 6.5),
        points=("position",), lengths=("radius", "start")),
    "Trumpet": Example(
        "A trumpet concentrator: two hyperbolic mirrors on the flow lines of a flat Lambertian source, onto a "
        "receiver between its edges.",
        {"source_width": 2.0, "receiver_width": 0.6, "height": 3.0, "position": [0.0, 0.0]},
        (-0.990005, 0.0, 0.990005, 3.0),
        points=("position",), lengths=("source_width", "receiver_width", "height")),
    "XRConcentrator": Example(
        "An SMS XR concentrator (Chaves Example 9.2): a mirror and a refracting surface onto a receiver "
        "facing down.",
        {"r1": [-0.5, 0.0], "r2": [0.5, 0.0], "theta_deg": 2.0, "p0": [0.0, -4.0], "n0": [0.0, -1.0], "n": 1.5},
        (-21.4416, -13.8962, 21.4416, 0.165038),           # with its primary
        points=("r1", "r2", "p0"), lengths=("p1_extension", "wavefront_offset")),
    "XXConcentrator": Example(
        "An SMS XX concentrator (Chaves 9.4): a primary mirror and a secondary above it, onto a receiver "
        "facing up between them.",
        {"r1": [-0.5, 0.0], "r2": [0.5, 0.0], "theta_deg": 5.0, "p0": [0.0, 3.0]},
        (-2.98075, -0.958381, 2.98075, 3.0),               # with its two mirrors
        points=("r1", "r2", "p0"),
        lengths=("p1_extension", "primary_half_width", "wavefront_offset", "secondary_decenter")),
}


# --- help and units ------------------------------------------------------------------------------

def _docstring_args(cls: type) -> Dict[str, str]:
    """The ``Args:`` entries of a class's and its constructor's docstrings, one line each."""
    out: Dict[str, str] = {}
    for doc in (inspect.getdoc(cls) or "", inspect.getdoc(cls.__init__) or ""):
        found = re.search(r"^Args:\s*\n((?:[ \t]+.*\n?|[ \t]*\n)+)", doc, re.M)
        if not found:
            continue
        names: List[str] = []
        for line in found.group(1).split("\n"):
            entry = re.match(r"^    ([A-Za-z_][\w, ]*?):\s*(.*)$", line)
            if entry:
                names = [n.strip() for n in entry.group(1).split(",")]
                for n in names:
                    out.setdefault(n, entry.group(2).strip())
            elif names and line.startswith("        ") and line.strip():
                for n in names:
                    out[n] += " " + line.strip()
            elif not line.strip():
                names = []
    return {k: re.sub(r"``([^`]*)``", r"\1", v) for k, v in out.items()}


def unit_of(recipe: str, name: str, annotation: Optional[str]) -> str:
    """A parameter's unit as a form shows it: ``"°"``, ``"scene units"``, or ``""`` (none)."""
    example = EXAMPLES.get(recipe)
    if name.endswith("_deg") or name == "rotation":
        return "°"
    if example is not None and (name in example.points or name in example.lengths):
        return "scene units"
    if name in _DIMENSIONLESS or annotation is None:
        return ""
    if re.search(r"\b(XY|Point)\b|Tuple\[float, float\]", annotation) and name not in ("axis", "n0", "normals"):
        return "scene units"
    return ""


def parameter_info(recipe: str) -> Dict[str, Dict[str, str]]:
    """Each parameter's ``help`` and ``unit``."""
    example = EXAMPLES.get(recipe)
    docs = _docstring_args(sf.recipe_class(recipe))
    if example is not None:
        docs.update(example.help)
    return {p["name"]: {"help": docs.get(p["name"], ""), "unit": unit_of(recipe, p["name"], p["annotation"])}
            for p in sf.recipe_parameters(recipe)}


# --- the example, in view ----------------------------------------------------------------------

def _step(size: float) -> float:
    """The rounding of suggested numbers: three significant digits of the element's size."""
    return 10.0 ** (math.floor(math.log10(size)) - 2)


def _round(v: float, step: float) -> float:
    return float(f"{round(v / step) * step:.12g}")


def suggested_args(recipe: str, viewbox: Sequence[float]) -> Optional[Dict[str, Any]]:
    """The recipe's example scaled to `VIEW_SHARE` of the view and centred in it; None if it has none.

    Args:
        recipe: A recipe's name.
        viewbox: The view, ``[min_x, min_y, width, height]`` in scene units (`SceneEditor.viewbox`).
    """
    example = EXAMPLES.get(recipe)
    if example is None:
        return None
    x0, y0, x1, y1 = example.extent
    size = VIEW_SHARE * min(viewbox[2], viewbox[3])
    k = size / max(x1 - x0, y1 - y0)
    step = _step(size)
    cx, cy = _round(viewbox[0] + viewbox[2] / 2, step), _round(viewbox[1] + viewbox[3] / 2, step)
    ex, ey = (x0 + x1) / 2, (y0 + y1) / 2

    def point(p):                                    # about the extent's centre, so mirror images stay so
        return [float(f"{cx + _round((p[0] - ex) * k, step):.12g}"),
                float(f"{cy + _round((p[1] - ey) * k, step):.12g}")]

    args = dict(example.args)
    for name in example.points:
        value = args.get(name)
        if value is None:
            continue
        args[name] = [point(p) for p in value] if value and isinstance(value[0], (list, tuple)) else point(value)
    defaults = {p["name"]: p["default"] for p in sf.recipe_parameters(recipe)}
    for name in example.lengths:
        value = args.get(name, defaults.get(name))
        if isinstance(value, (int, float)) and math.isfinite(value):
            args[name] = _round(value * k, step)
        elif (isinstance(value, (list, tuple)) and value
              and all(isinstance(v, (int, float)) and math.isfinite(v) for v in value)):
            args[name] = [_round(v * k, step) for v in value]
    return args


def example_extent(scene: Any, args: Dict[str, Any], example: Example) -> Tuple[float, float, float, float]:
    """The extent of the objects in `scene` and of the example's point arguments (what `Example.extent`
    records)."""
    from .editor import extent_points  # noqa: PLC0415
    pts = [p for o in scene.objs for p in extent_points(o)]
    for name in example.points:
        value = args.get(name)
        if value is None:
            continue
        for p in ([value] if not (value and isinstance(value[0], (list, tuple))) else value):
            pts.append(tuple(p))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


__all__ = ["EXAMPLES", "Example", "NOT_IN_PALETTE", "VIEW_SHARE", "example_extent", "parameter_info",
           "suggested_args", "unit_of"]
