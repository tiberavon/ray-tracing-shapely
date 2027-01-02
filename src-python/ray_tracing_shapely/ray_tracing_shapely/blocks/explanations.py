"""
Python-specific module: block explanations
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
What each block is, and what each of its inputs is, in plain words
===============================================================================
A block made from a constructor (`blocks.library`) takes its texts from three
places, the first that has one:

1. the tables here: `BLOCKS` (the block) and `INPUTS` (its inputs);
2. for a designed element, the constructor's own docstring, as the scene
   builder shows it (`builder.starters.parameter_info`);
3. for a primitive, its property schema's label.

`PLACES` names each designed element's places, for its output's text.

The tables say what those do not: what a label leaves out ("1st endpoint":
which way does the line face?), what a docstring tells the reader to look up
elsewhere, and what one docstring line says of several arguments at once.
Every input of every block must end with a text (a test checks it).
===============================================================================
"""

from __future__ import annotations

import inspect
import re
from typing import Dict, Tuple

_COLOURS = "only with simulate_colors on in assemble's settings"
_BRIGHTNESS = ("how much light it gives, in the scene's own units, not watts; above assemble's ray_density it gives less "
               "than asked, so raise both")
_WAVELENGTH = f"the light's wavelength; {_COLOURS}"
_LAMP_SPREAD = "the whole angle its light spreads over, at each place of it; 180 deg: every way, as a plain lamp's"
_LAMP_BRIGHTNESS = "each millimetre of it: " + _BRIGHTNESS
_LAMP_POWER = ("the light it gives in all, in mW: detectors then read in mW too. Where several lamps have one, it sets how their "
               "light is shared, and brightness does not")
_LAMP_RANDOM = "rays leave from random places, at random angles, not evenly spaced ones"
_FILTER = {
    "filter": f"act only on some wavelengths, and let the others by; {_COLOURS}",
    "invert": "with filter on: act on every wavelength except those",
    "wavelength": "with filter on: the middle of the wavelengths it acts on",
    "bandwidth": "with filter on: how far either side of that wavelength it acts",
}
_LINE = {"p1": "one end", "p2": "the other end"}
_GLASS = {
    "refIndex": "the glass's refractive index",
    "cauchyB": f"how much the index rises towards blue: n = refIndex + cauchyB / wavelength^2; {_COLOURS}",
    "partialReflect": "also follow the few per cent of the light each surface reflects",
}
_PATH = ('the corners in order round the glass, each {"x": ..., "y": ...} in mm; a corner with "arc": true is a point '
         "the curve from the corner before to the corner after passes through")
_CURVE = ('a corner with "curve" starts an exact curve to the next corner, which both must lie on: '
          '{"type": "conic", "vertex": [x, y], "axis": [dx, dy], "radius": mm, "conic": K} (K: 0 a circle, -1 a parabola) or '
          '{"type": "spline", "points": [[x, y], ...], "tangents": [[dx, dy], ...]}, a direction at each point')
_GRIN = {
    "refIndexFn": "its index, as a formula in x and y, in mm from the origin: 1.5 - 0.001 y^2, or 1.5 sech(0.03 y), or sqrt(2 - (x^2 + "
                  "y^2)/20^2). It may use sqrt, exp, log, sin, cos, tanh and the like, and lambda, the wavelength in nm",
    "absorptionFn": "how much of the light it absorbs, as a formula: the part lost in each mm, for a little one; 0: none",
    "origin": "where the x and y of its formulas are measured from",
    "stepSize": "how far the light goes in each step along its curve; make it smaller for a small glass, or an index that changes fast",
}
_DETECTOR = {
    "p1": "one end; light counts as positive when it crosses from the left to the right of the way from p1 to p2 "
          "(p1 below p2: light going right; p1 on the left of p2: light going down)",
    "p2": "the other end; swap the two to turn the detector round",
    "twoSided": "count the light crossing either way, the one less the other; false: only the light that meets its front, "
                "the side p1's text calls positive unless absorbingSide is -1",
    "irradMap": "also keep the power in each stretch of its length (the profile)",
    "binSize": "with irradMap on: the length of each stretch",
    "absorbingSide": "which side is the front of a one-sided detector: 1, the left of the way from p1 to p2; "
                     "-1, the right. A two-sided one ignores it",
}

#: A block's own description, where its docstring's first sentence is not enough: block -> one sentence or two.
BLOCKS: Dict[str, str] = {
    "AngleSource": "A point that gives light over part of the circle, evenly.",
    "Beam": "A line that gives light on one side: straight ahead, or spread over an angle. Give it an axis "
            "to light an element's opening or to tilt it: the light then goes along the axis. A plain lamp is a FlatLamp.",
    "BeamSplitter": "A line that lets a share of the light through, straight on, and reflects the rest.",
    "Blocker": "A line that absorbs the light that meets it.",
    "CircleGrinGlass": "A round piece of glass whose index changes from place to place, by a formula: light curves in it.",
    "CurvedGlass": "A piece of glass of any outline, its edges straight, arcs or exact curves.",
    "Detector": "A line that measures the light crossing it, and lets it through: to stop the light too, take a "
                "Photodetector that absorbs. Give it an axis to face it to the light.",
    "FlatLamp": "A flat lamp, as a plain LED: a line that shines on one side, every way, dimmer aslant. Give it an axis "
                "to face it along the light's way. A lamp twice as long gives twice the light.",
    "Glass": "A piece of glass of any outline, its edges straight or arcs.",
    "GrinGlass": "A piece of glass with straight edges whose index changes from place to place, by a formula: light "
                 "curves in it.",
    "GroundGlass": "A line that scatters the light that meets it.",
    "IdealLens": "A perfect thin lens, drawn as a line.",
    "IdealMirror": "A perfect focusing mirror, drawn as a straight line.",
    "Mirror": "A straight mirror, both sides reflecting.",
    "Photodetector": "A one-sided detector: it measures the light that meets its front, and lets it "
                     "through, or with absorbs on stops it, as a solar cell does. Give it an axis to face it to the light.",
    "PointSource": "A point that gives light all round, evenly.",
    "RoundDetector": "A round detector that stops the light: a tube, as a solar collector's. It measures the light that "
                     "meets it from outside.",
    "RoundLamp": "A round lamp, as a tube seen end on: a circle that shines outward all round. A lamp twice as big gives "
                 "twice the light.",
    "SingleRay": "One ray of light.",
    "SphericalLens": "A lens with two round faces, between two points: give its ends, its thickness and its radii. Or the six points "
                     "of its outline: the two ends and the middle of each face.",
    # designed elements
    "AplanaticOptic": "A lens or mirror that focuses light coming straight down onto a small receiver without coma "
                      "(Chaves 11.2-11.3).",
    "KohlerChannelledLens": "An existing lens with its two faces cut into Köhler channels, which light the receiver evenly "
                            "(Chaves 12.2). Give it the lens as base, and put only this one in the scene.",
    "KohlerIrradianceLens": "A lens that lights the receiver with a prescribed pattern, its faces cut into Köhler channels "
                            "(Chaves 12.4).",
    "KohlerLens": "A lens of many Köhler channels: light from an emitter spread evenly over a receiver (Chaves 12.2).",
    "KohlerPlate": "One of the two plates of a Köhler integrator. KohlerPlatePair makes both.",
    "KohlerRX": "An aplanatic RX, a refracting top over a mirror, whose surfaces are Köhler channels.",
    "KohlerXX": "Two mirrors, a primary and a secondary, cut into Köhler channels, onto a receiver between them (Chaves 12.3).",
    "PeriodicKohlerLens": "A Köhler integrator of equal channels side by side, as two microlens arrays.",
    "PeriodicKohlerPlate": "One of two equal lenslet arrays that steer a beam when one is shifted. PeriodicKohlerPlatePair makes "
                           "both.",
    "SMSIrradianceLens": "A lens that lights a wide target evenly from a small flat lamp, such as an LED: its two faces are designed "
                         "together (SMS, Chaves 9.3 and 10.2).",
    "RRLens": "A lens whose two faces are designed together to send the edges of a source to the edges of a receiver "
              "(SMS, Chaves 9.2).",
    "RXConcentrator": "A glass piece with a refracting top and a mirrored bottom, onto a receiver in the glass facing down "
                      "(SMS, Chaves 9.4).",
    "ConicMirror": "A curved mirror: a piece of a circle, parabola, ellipse or hyperbola.",
    "CircularArcMirror": "A curved mirror: a piece of a circle.",
    "SplineMirror": "A curved mirror through given points, facing a given way at each.",
    "SteppedFlowLine": "A stepped concentrator: a row of small CPCs over one tilted parabola (Chaves, Example 7.1).",
    "FresnelLens": "A Fresnel lens: grooves that make the light of one point into a parallel beam.",
    "TIRCollimator": "A collimator for an LED: a lens in the middle, total internal reflection round it (US 7,762,697 B2).",
    "SculptedGlass": "A designed glass with its curves edited by hand.",
    "MilledGlass": "A designed glass with grooves milled into its flat faces: its floor and walls new faces, left ground. mill_groove cuts one.",
    "FacesGlass": "A glass joined from its faces, each a brick with its property (face_brick, tir_cup_faces); join_faces makes one.",
    "CriticalRayRefractometerPrism": "A refractometer prism built from its critical ray: the ray enters square to the entrance face, meets the measuring surface at the critical angle for the target sample, and leaves square to the exit face.",
    "SingletLens": "A lens with two round or flat faces, from their radii and its thickness.",
    "LightPipe": "A round light pipe: straight runs and bends, and a shaped tip. Every face is bare glass, its walls too, so it guides by total internal reflection in 2D and in 3D.",
    "DomeOverMirror": "A glass dome over a flat mirror, for trying meshes; no design is behind its shape."
                      " For an RXI, use RXIOpticDirect.",
    "RXIOpticDirect": "An RXI concentrator: light refracts in at the top, reflects at the mirrored bottom, then inside the "
                      "top, and reaches a receiver in a cavity (Chaves 9.7).",
    "ShellMixer": "A glass shell over an emitter that makes its light seem to come from all of it at once (Chaves 12.5).",
    "TubularLuminaire": "The mirrors of a luminaire for a tubular lamp (Chaves, Example 8.3).",
    "XRConcentrator": "A mirror, then a glass face, onto a receiver in the glass facing down (SMS, Chaves 9.4).",
    "XXConcentrator": "Two mirrors, a primary below and a secondary above, onto a receiver between them facing up (SMS, "
                      "Chaves 9.4).",
}

_KOHLER_ENDS = {
    "e1": "the emitter's left end", "e2": "the emitter's right end, at e1's height",
    "r1": "the receiver's left end", "r2": "the receiver's right end, at r1's height",
}
_KOHLER_MARCH = {
    "min_share": "stop adding channels when one would carry less than this share of the first one's light",
    "max_channels": "the most channels made",
    "oval_points": "points computed on each little lens; more makes a smoother face",
    "blend_width": "the width over which two little lenses are joined: the radius of the tool that would cut them",
    "n": "the glass's refractive index",
    "partial_reflect": "also follow the few per cent of the light each surface reflects",
}
_KOHLER_LENS = {
    **_KOHLER_ENDS, **_KOHLER_MARCH,
    "e1": "the emitter's left end, above the lens",
    "r1": "the receiver's left end, below the lens",
    "p0": "where the top face crosses the axis",
    "q0": "where the bottom face crosses the axis",
    "blend_width": _KOHLER_MARCH["blend_width"] + "; 0 leaves sharp corners, for comparison only",
    "guess": "where to start looking for the first channel's far ends: their x and y on the top, then on the bottom",
    "rim": "stop adding channels past this distance from the axis",
}
_RECEIVER_ENDS = {"r1": "the receiver's left end", "r2": "the receiver's right end, at r1's height"}
_SMS = {
    "edges": '"spline": smooth curves through the computed points; "polyline": straight lines between them',
    "max_steps": "the most points in one chain: a safety bound",
    "n_points_on_seed_circle": "how many chains of points the surfaces are grown from; more makes more points",
    "wavefront_offset": "where the incoming wavefront is taken, as its distance from the primary's first point; it does "
                        "not change the design much",
}
_XX = {
    **_RECEIVER_ENDS, **_SMS,
    "theta_deg": "the half-angle of the light it takes, either side of straight down",
    "p0": "the secondary's middle, on the axis above the receiver",
    "p1_extension": "how far the primary's first point lies from p0, along the ray from r2 reflected there: the design's "
                    "free choice. Longer puts the primary lower; too short is refused",
    "primary_half_width": "how far from the axis the primary reaches",
}
_APLANATIC = {
    "r": "the receiver's middle, on the axis: where the light is focused",
    "first": "where the surface the light meets first crosses the axis",
    "last": "where the surface just before the receiver crosses the axis",
    "receiver_size": "the receiver's width",
    "theta_deg": "the half-angle of the light it takes, either side of straight down",
    "n": "the glass's refractive index",
    "alpha_max_deg": "how far the surfaces reach: the largest angle from the axis at which light meets the receiver",
    "step_deg": "the step the surfaces are computed in, as that angle; smaller is more exact",
    "sample_deg": "how far apart the points kept on each surface are, as that angle",
}
_LINE_PRISM = {"position": "where the middle of its corners goes", "rotation": "turned by this angle, counter-clockwise"}
_CURVED_MIRROR = {
    "vertex": "the mirror's point on its axis, its bottom",
    "axis": "the way its axis points from the vertex",
    "radius": "its radius of curvature at the vertex: positive, the centre lies along the axis; negative, the other way",
    "semi_diameter": "how far it reaches to each side of its axis",
    "extent": "in place of semi_diameter, for a piece off the axis: from how far to how far across it",
}
_AIM = "the way the light goes out, counter-clockwise from rightwards: 0 right, 90 up"

#: An input's text, where the constructor's own is missing or not enough: block -> input -> text.
INPUTS: Dict[str, Dict[str, str]] = {
    # --- primitives ---
    "AngleSource": {
        "p1": "where the light comes from", "p2": "a point it is aimed at; only the direction counts",
        "brightness": _BRIGHTNESS, "wavelength": _WAVELENGTH,
        "emisAngle": "the whole angle the light spreads over",
        "symmetric": "spread half to each side of the aim; false: all to one side of it",
    },
    "Beam": {
        "p1": "one end of the line the light leaves; it goes to the right of the way from p1 to p2 (p1 below p2: "
              "to the right; p1 on the left of p2: down). With an axis, both ends are worked out",
        "p2": "the other end; swap the two to turn the beam round",
        "brightness": _BRIGHTNESS, "wavelength": _WAVELENGTH,
        "emisAngle": "the whole angle the light spreads over; 0: all of it straight ahead",
        "lambert": "dimmer away from straight ahead, by the cosine of the angle, as a plain LED",
        "random": "rays leave from random places along the line, not evenly spaced ones",
    },
    "FlatLamp": {
        "p1": "one end of the lamp; it shines to the right of the way from p1 to p2 (p1 below p2: to the right; p1 on "
              "the left of p2: down). With an axis, both ends are worked out",
        "p2": "the other end; swap the two to turn the lamp round",
        "emisAngle": _LAMP_SPREAD, "brightness": _LAMP_BRIGHTNESS, "wavelength": _WAVELENGTH, "random": _LAMP_RANDOM,
        "power": _LAMP_POWER},
    "RoundLamp": {
        "center": "its middle", "radius": "how far from its middle to its edge",
        "emisAngle": _LAMP_SPREAD, "brightness": _LAMP_BRIGHTNESS, "wavelength": _WAVELENGTH, "random": _LAMP_RANDOM,
        "power": _LAMP_POWER},
    "PointSource": {"position": "where the light comes from", "brightness": _BRIGHTNESS, "wavelength": _WAVELENGTH},
    "SingleRay": {"p1": "where the ray starts", "p2": "a point it goes through", "wavelength": _WAVELENGTH,
                  "brightness": "how much light it carries, in the scene's own units, not watts"},
    "Detector": _DETECTOR,
    "Photodetector": {**_DETECTOR,
                      "p1": "one end; its front is the left of the way from p1 to p2 (p1 below p2: it meets light "
                            "going right; p1 on the left of p2: light going down)",
                      "absorbingSide": "which side is its front: 1, the left of the way from p1 to p2; -1, the right",
                      "absorbs": "stop the light that meets it, from either side, and count what meets its front, as a solar "
                                 "cell does; false: the light goes on through it"},
    "RoundDetector": {"center": "its middle", "radius": "how far from its middle to its edge",
                      "irradMap": "also keep the power in each stretch round it (the profile)", "binSize": _DETECTOR["binSize"],
                      "absorbingSide": "which face counts the light it stops: 1, the outside; -1, the inside, as of a wall "
                                       "round a light"},
    "Blocker": {**_LINE, **_FILTER},
    "Mirror": {**_LINE, **_FILTER},
    "BeamSplitter": {**_LINE, **_FILTER, "transRatio": "the share of the light that goes through, from 0 to 1"},
    "IdealMirror": {**_LINE, **_FILTER,
                    "focalLength": "how far from it parallel light meets; negative: it spreads the light instead"},
    "IdealLens": {**_LINE, "focalLength": "how far from it parallel light meets; negative: it spreads the light instead"},
    "GroundGlass": {
        **_LINE,
        "scatter_rays": "how many rays each ray that meets it is split into",
        "scatter_angle": "how far to each side the light is spread",
        "scatter_mode": "deterministic: the rays evenly spread; pseudorandom: at random angles, the same on every run",
        "reflection_fraction": "the share of the light sent back, from 0 to 1",
        "two_sided": "scatter light from either side; false: from one side only",
    },
    "Glass": {"path": _PATH, **_GLASS},
    "CurvedGlass": {"path": _PATH + "; " + _CURVE, **_GLASS},
    "GrinGlass": {"path": 'the corners in order round the glass, each {"x": ..., "y": ...} in mm', **_GRIN,
                  "partialReflect": _GLASS["partialReflect"]},
    "CircleGrinGlass": {"p1": "the centre", "p2": "any point on the circle", **_GRIN,
                        "partialReflect": _GLASS["partialReflect"]},
    "SphericalLens": {
        "path_0": "one end of the second face", "path_1": "one end of the first face, beside path_0 on the rim",
        "path_2": "the middle of the first face", "path_3": "the first face's other end",
        "path_4": "the second face's other end, beside path_3 on the rim", "path_5": "the middle of the second face",
        **_GLASS,
    },
    # --- designed elements ---
    "SingletLens": {
        "radius_front": "the first face's radius: positive when the face's centre lies further along the light (bulging "
                        "towards it), negative when it bulges away; null: flat",
        "radius_back": "the second face's radius, the same signs: a lens bulging both ways has a positive front and a "
                       "negative back; null: flat",
        "thickness": "how thick it is in the middle",
        "semi_diameter": "half its height, from the axis to the rim",
        "position": "the middle of the first face, where the light comes in",
        "rotation": "the way the light goes through it, counter-clockwise from rightwards: 0 right, 90 up, -90 down",
    },
    "LightPipe": {
        "centre_line": 'its segments in order: ["line", length] a straight run, ["arc", radius, angle in deg] a bend of '
                       "that centre-line radius, turning left when the angle is positive",
        "diameter": "how wide it is",
        "tip": "how it ends: flat, concave (a dimple), convex (a dome), notch (a V) or cone (a point)",
        "tip_params": 'the tip\'s sizes: {"sag": ...} for concave and convex, {"w": ..., "h": ...} for notch '
                      '(half-width, depth), {"h": ...} for cone; null for flat',
        "end_diameter": "the width the last segment, a straight run, widens or narrows to; null: none",
        "position": "the middle of its input face",
        "rotation": "the way it starts, counter-clockwise from rightwards: 0 right, 90 up",
        "entry": "how its input face is shaped, towards the source: flat, concave (a dimple cut in), convex (a dome "
                 "standing out), notch or cone; a shaped entry is for a straight pipe",
        "entry_params": "the entry's sizes, as the tip's; null for flat",
    },
    "AngleRotator": {"position": "the middle of its floor"},
    "CPC": {"truncation": "how much of its full height is kept, from 0 to 1"},
    "CEC": {"position": "the receiver's middle; the source is above it"},
    "FlowLinePair": {
        "segments": "what the light comes from: pairs of points, light leaving to the left of the way from the first to "
                    'the second; {"toward": [dx, dy]} puts one at infinity',
        "n": "the refractive index of what is between the mirrors",
        "position": "how far the whole is moved, the light and the starts together",
    },
    "CircularArcMirror": _CURVED_MIRROR,
    "ConicMirror": {**_CURVED_MIRROR, "conic": "the conic's constant K: 0 a circle, -1 a parabola, between them an ellipse, below -1 a "
                             "hyperbola"},
    "SplineMirror": {"points": "points the mirror passes through, in order along it",
                     "normals": "the direction square to the mirror at each point"},
    "FresnelLens": {
        "focal_distance": "how far the point of light is from the lens's first face",
        "semi_diameter": "half the lens's height",
        "zones": "how many grooves, the middle included; at least 2",
        "thickness": "the plate's thickness where it is thinnest, at the bottom of the grooves",
        "grooves": '"entrance": the grooves face the point of light; "exit": they face away',
        "riser_draft_deg": "how far the grooves' steep sides lean, for the moulded lens to come out",
        "tip_radius": "how much the grooves' tips and bottoms are rounded; 0: sharp",
        "facets": '"flat": straight grooves; "conic": exactly curved ones, only for grooves facing the light',
        "cap": 'the middle, with grooves facing away: "exact", or "conic", the nearest conic',
        "points": "points computed on the middle's curve, with grooves facing away and an exact cap",
        "n": "the refractive index", "position": "where the point of light goes", "rotation": _AIM,
    },
    "TIRCollimator": {
        "n": "the refractive index", "position": "where the LED goes", "rotation": _AIM,
        "lens_distance": "how far the LED is from the lens in the middle",
        "cavity_radius": "half the width of the hollow the LED sits in, at its lens end",
        "cavity_draft_deg": "how much that hollow widens towards the LED",
        "cavity_depth": "how far in front of the LED the hollow's open end is",
        "center_thickness": "the thickness of the lens in the middle",
        "mount_radius": "the radius of the ring it is mounted by", "mount_length": "that ring's length",
        "exit_tilt_deg": "how much the front face round the lens leans forward at its rim; 0: flat",
        "outer_radius": "where the reflecting side ends; null: where it collects all the light that enters the hollow's side",
        "central": 'the lens in the middle: "spline", exact; "conic", the nearest conic',
        "points": "points computed on each curve",
    },
    "SculptedGlass": {"base": "the designed element to edit", "edits":
                      'the changes to its curves, in order, each {"edge": "N", "index": 26, "kind": "position", "delta": 0.001}: '
                      "the face's name, which of its points, counted from 0 along it (not its ends), and how far that point moves "
                      'outwards, in mm; kind "normal" turns the face there instead, delta in degrees'},
    "DTIRCPrism": {**_LINE_PRISM, "size": "the radius of the round face the light enters by"},
    "RefractometerPrism": {**_LINE_PRISM, "n_sample_range": "the lowest and the highest index the samples may have"},
    "CriticalRayRefractometerPrism": {"position": "where the middle of its corners goes", "rotation": "turned by this angle, counter-clockwise",
                                      "n_prism": "the prism glass's refractive index",
                                      "n_target": "the sample's index the prism is designed for: its light meets the measuring surface at the critical angle",
                                      "ray_path_length": "how long the design ray is inside the prism, entrance to exit"},
    "FacesGlass": {"faces": "the upper half's faces in order, from the axis back to it, each a brick's form (face_brick)",
                   "n": "the glass's refractive index",
                   "paths": "the light's paths through the faces, each a list of [label, mechanism]",
                   "position": "F, where the faces' point source is", "rotation": "the axis's direction, from +x"},
    "MilledGlass": {"base": "the glass the grooves are cut into",
                    "grooves": 'the grooves, in order, each {"face": "B", "width": 2, "depth": 4} in mm, and optionally "offset" '
                               '(mm, along the face from its middle), "label" (G1, G2, ...) and "finish" (ground, black or polished)'},
    "RightAnglePrism": {**_LINE_PRISM, "anchor": '"centroid": position is the middle of its corners; "apex": a corner, for '
                                                 "a prism that has one (this has none)"},
    "EquilateralPrism": {**_LINE_PRISM, "position": "where its anchor goes",
                         "anchor": 'what position says: "centroid", the middle of its corners; "apex", its top corner'},
    "DomeOverMirror": {
        **_LINE_PRISM,
        "n": "the glass's refractive index", "phi_edge_deg": "how far round the dome reaches, to each side of its top",
        "size": "the dome's radius", "depth": "how far below the dome's centre the mirror is",
        "s1_segments": "how many straight pieces the dome is drawn with",
        "mirror_band_deg": "a part of the dome to mirror, as two angles from its top; null: none",
        "receiver_half_width": "half the width of a gap left in the mirror's middle for a receiver; null: no gap",
        "refinement_spans": "parts of the dome to draw with more pieces: [from angle, to angle, pieces] for each",
    },
    "RXIOpticDirect": {
        **_RECEIVER_ENDS, "theta_deg": "the half-angle of the light it takes, either side of straight down",
        "aperture_height": "how far above the receiver its rim is",
        "q_depth": "how far below the rim the ends of its virtual aperture lie; the book's point Q",
        "c_fraction": "where the top's straight edge ends, as a fraction of the way from the axis to the virtual "
                      "aperture's end; the book's point C",
        "c_rise": "how far above the rim that point C is",
        "d_extension": "how far the mirror's first point is from the rim, along the light refracted there; the book's "
                       "point D",
        "n_points": "points computed on each portion of the surfaces",
        "s_cr1": "the optical path from C through the cavity to r1; null: set so the cavity ends at the receiver's height",
        "max_stages": "the most portions the surfaces are grown by",
        "top_mirror": "mirror the middle of the top, where the light would otherwise leak out",
        "edges": _SMS["edges"],
    },
    "RXConcentrator": {**_RECEIVER_ENDS, **_SMS,
                       "theta_deg": "the half-angle of the light it takes, either side of straight down",
                       "mirror_depth": "how far the mirror's first point lies from the top's middle, along the ray "
                                       "refracted there: the design's free choice. Deeper makes it larger",
                       "n_seed": _SMS["n_points_on_seed_circle"]},
    "XXConcentrator": {**_XX, "secondary_decenter": "the secondary moved sideways after the design, the primary left where "
                                                    "it is: a misalignment, to see its effect"},
    "XRConcentrator": {**_RECEIVER_ENDS, **_SMS,
                       "theta_deg": _XX["theta_deg"],
                       "p0": "the glass face's middle, on the axis below the receiver",
                       "n0": "the direction square to the glass face there: straight down, [0, -1]",
                       "p1_extension": "how far the primary's first point lies from p0, along the ray from r2 refracted out "
                                       "there: the design's free choice"},
    "SMSIrradianceLens": {
        "source_width": "how wide the lamp is", "receiver_width": "how wide the target is",
        "receiver_distance": "how far the target is from the lamp", "diameter": "how wide the lens is, from edge to edge",
        "rim_height": "how far from the lamp the lens's edge is. Nearer, it takes more of the light; too near, no lens can bend it enough",
        "n": "the refractive index of its glass",
        "edge_share": "the part of the target, from its middle out, over which the light comes from the whole lens in turn; the rest, "
                      "at the target's edges, is lit past the lens's edge. Nearer 1 the target's edges are brighter; too near, it cannot be built"},
    "RRLens": {"edges": _SMS["edges"],
               "seed_n_angle_deg": "which point the top face starts from, as an angle: the design's free choice. The "
                                   "book's example takes 303.3; there, more makes a thicker lens, and a few degrees less a "
                                   "far larger one",
               "seed_x_angle_deg": "the same for the bottom face. The book's example takes 42.7; there, less makes a "
                                   "thicker lens, and a few degrees more a far larger one",
               "etendue": "how much light the lens takes: the étendue, a length in 2D; below twice the width of the source, and of the "
                          "receiver",
               "n_points_per_section": "points computed on each section of each face; more, a tighter focus"},
    "AplanaticOptic": {
        **_APLANATIC,
        "kind": '"RX": refracting top, mirrored bottom; "RR": a lens; "XR": a mirror, then a lens',
        "order": "2: each step of the computation corrected; 1: the book's simpler step",
        "side": "which way the surfaces are grown from the axis: 1 or -1; the other half is the mirror image",
        "law": '"flat" or "round": the receiver\'s shape',
        "partial_reflect": _KOHLER_MARCH["partial_reflect"],
    },
    "KohlerRX": {**_KOHLER_MARCH, **_APLANATIC,
                 "r": "the receiver's middle, on the axis; it faces down, towards the mirror",
                 "first": "where the top crosses the axis", "last": "where the mirror crosses the axis",
                 "max_channels": "the most channels made on each half"},
    "KohlerXX": {**_XX, "min_share": _KOHLER_MARCH["min_share"], "max_channels": _KOHLER_MARCH["max_channels"]},
    "KohlerLens": _KOHLER_LENS,
    "KohlerChannelledLens": {
        **_KOHLER_LENS, "blend_width": _KOHLER_MARCH["blend_width"],
        "base": "the lens to cut into channels: a designed element whose top and bottom are smooth, such as an "
                "RRLens; wire it here only, not into assemble too, or two lenses stand in one place",
        "top": "the name of the base's face towards the emitter", "bottom": "the name of its face towards the receiver",
        "placement": 'how each channel\'s ends are chosen: "etendue", each passing the same light in as out; "flow_line"; or '
                     '"sms_chains"',
        "n": "the lens's refractive index; null: the base's",
    },
    "KohlerIrradianceLens": {
        **_KOHLER_LENS, "blend_width": _KOHLER_MARCH["blend_width"],
        "e1": "the emitter's left end, below the lens", "r1": "the receiver's left end, above the lens",
        "o1": "the lens's left rim; its bottom is flat from there to the mirror image",
        "irradiance": "the pattern wanted on the receiver, as [[x, light], ...]; only its shape counts; null: even",
        "steps": "how finely the emitter is divided when the lens is designed",
        "exit_oval": "how each channel's outgoing face is found: \"bisector\" or \"w1\", two constructions of the book",
        "min_share": _KOHLER_MARCH["min_share"] + "; towards the rim the little lenses narrow, and below 0.05 they fold",
    },
    "KohlerPlate": {
        **_KOHLER_LENS, "blend_width": _KOHLER_MARCH["blend_width"],
        "p0": "where plate 1's top crosses the axis", "q0": "where plate 2's bottom crosses the axis",
        "faces": "the heights of plate 1's flat bottom and of plate 2's flat top, the gap between them",
        "which": '"entrance": plate 1, which the light meets first; "exit": plate 2',
        "min_thickness": "stop adding channels where a plate would be thinner than this",
        "n": "the plates' refractive index",
    },
    "PeriodicKohlerLens": {
        **_KOHLER_LENS, "blend_width": _KOHLER_MARCH["blend_width"],
        "pitch": "each channel's width", "count": "how many channels to each side of the axis",
        "separation": "the distance between the two faces; null: the one that passes all the light",
    },
    "PeriodicKohlerPlate": {
        **_KOHLER_MARCH,
        "half_angle_deg": "the half-angle of light the little lenses can take",
        "beam_half_angle_deg": "the half-angle of the beam that lights them, smaller; the difference is how far the beam "
                               "can be steered",
        "p0": "the middle of plate 1's little lenses, on the axis",
        "pitch": "each little lens's width", "count": "how many to each side of the axis",
        "which": '"entrance": plate 1, which the light meets first; "exit": plate 2',
        "gap": "the air between the plates; give this or thickness, the other follows",
        "thickness": "how thick each plate is; give this or gap, the other follows",
        "n": "the plates' refractive index",
    },
    "ShellMixer": {
        **_KOHLER_MARCH,
        "e1": "the emitter's left end, below the shell", "e2": "the emitter's right end, at e1's height",
        "p0": "where the shell's inner face crosses the middle line", "q0": "where its outer face crosses it, above p0",
        "max_angle_deg": "stop adding channels past this angle from the middle line, seen from the emitter",
        "n": "the shell's refractive index",
    },
}


#: The places each designed element declares (`optical_elements.places`), in its order.
PLACES: Dict[str, Tuple[str, ...]] = {
    "AngleRotator": ("opening", "exit"),
    "CEC": ("opening", "receiver", "source"),
    "CECSecondary": ("opening", "receiver"),
    "CMEC": ("opening", "receiver"),
    "CMPC": ("opening", "receiver"),
    "CPC": ("opening", "receiver"),
    "DTIRCPrism": ("opening", "receiver"),
    "EdgeRayLuminaire": ("source", "opening"),
    "EquilateralPrism": ("entrance face", "base", "exit face"),
    "FresnelLens": ("focus",),
    "KohlerPlate": ("entrance", "exit", "emitter", "receiver"),
    "LightPipe": ("input", "tip"),
    "PeriodicKohlerPlate": ("entrance", "exit"),
    "DomeOverMirror": ("front", "mirror"),
    "RefractometerPrism": ("entrance face", "base", "exit face", "measuring surface"),
    "CriticalRayRefractometerPrism": ("entrance face", "base", "exit face", "measuring surface"),
    "MilledGlass": ("its base's faces, less the face a groove was cut into", "each groove's floor and walls"),
    "FacesGlass": ("focus",),
    "RightAnglePrism": ("entrance face", "hypotenuse", "exit face"),
    "SMSIrradianceLens": ("source", "front", "back", "receiver"),
    "SingletLens": ("front", "back", "focus", "front_focus"),
    "SteppedFlowLine": ("opening", "receiver"),
    "TERC": ("opening", "receiver"),
    "TIRCollimator": ("focus",),
    "Trumpet": ("opening", "receiver", "target"),
    "TrumpetSecondary": ("opening", "receiver"),
    "TubularLuminaire": ("source", "opening"),
}


def entry_doc(name: str) -> str:
    """What a constructor's one output is for, and its element's places."""
    doc = "wire it into assemble's entries"
    if name in PLACES:
        doc += (f". Its places: {', '.join(PLACES[name])}. places_of tells where each is and how wide; its axis sets it "
                "down by one; a light or a detector on an axis, with from_element and from_place, stands at one")
    from .worked_out import ROWS  # noqa: PLC0415 -- it imports the registry
    if name in ROWS:
        doc += f". worked_out tells what it works out: {', '.join(row.name for row in ROWS[name])}"
    return doc


def _tidy(text: str) -> str:
    """One line, lengths in mm as a block takes them, no full stop."""
    text = " ".join(text.split()).replace("scene units", "mm").replace("``", "")
    return re.sub(r"(?<!\.)\.$", "", text)


def recipe_docs(recipe: str) -> Dict[str, str]:
    """Each argument's explanation, from the constructor's docstring, then this module's table."""
    from ..builder.starters import parameter_info  # noqa: PLC0415
    docs = {name: _tidy(info["help"]) for name, info in parameter_info(recipe).items()}
    docs.update(INPUTS.get(recipe, {}))
    return docs


def block_doc(name: str, cls: type) -> str:
    """What a constructor's block is: this module's text, or the first sentence of the class's docstring."""
    if name in BLOCKS:
        return BLOCKS[name]
    first = " ".join((inspect.getdoc(cls) or "").split("\n\n")[0].replace("``", "").split())
    found = re.match(r".+?\.(?=\s+[A-Z]|$)", first)
    return found.group(0) if found else first


__all__ = ["BLOCKS", "INPUTS", "PLACES", "block_doc", "entry_doc", "recipe_docs"]
