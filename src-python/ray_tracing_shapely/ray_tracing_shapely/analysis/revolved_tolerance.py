"""
Python-specific module: a revolved lens toleranced in Optiland's sequential model, beside its 2D section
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
PYTHON-SPECIFIC MODULE: revolved tolerance
===============================================================================
The 2D tolerance analysis (`tolerance_mc`) traces the section. A lens with a
revolve axis is also a sequential lens, and Optiland tolerances that
(`optiland.tolerancing`). This module puts the two side by side on a face
decenter, the quantity they share.

**The sequential twin** (`optiland_twin`). Each face crossing the axis is
fitted with an even polynomial z(s) = A1 s² + A2 s⁴ + ... (least squares on
its curve's samples, z along the light from the face's vertex), which is
Optiland's ``even_asphere`` with a flat base. The residual is reported: an
SMS face is a spline with slope breaks, and a polynomial smooths them. The
object is a point on the axis, the image a plane through a point on the axis,
the stop a flat surface at the first face (ahead of its sag), at the face's
half-width, so a decentered face does not move the stop.

**The 2D twin** (`fitted_glass`): the section rebuilt with the same fitted
faces, as ``asphere`` curves. The 2D section of a revolved lens decentered in
its own plane is that lens's meridional section, so the chief ray, which
stays in that plane, is the same ray in 2D and in 3D. The 2D twin's chief ray
matching Optiland's is the check that the twin is the same lens; the design
against its twin is what the fit changes.

**The comparison** (`compare_decenter`): per unit decenter of one face, the
image's chief-ray shift and the shift of the centroid of the light from the
object point, filling the first face; in 2D only the rays leaving the exit
face count, the rays a sequential trace follows:
- 2D, the design's faces; 2D, the fitted faces; 3D, Optiland on the fitted
  faces (its `SensitivityAnalysis` with ``surface_decenter`` and
  ``real_y_intercept`` for the chief ray; its hexapolar trace for the
  centroid).
The centroids differ in 2D and 3D, and the difference is reported, not
hidden: in 3D the light fills a disc of the pupil, and the rays off the plane
of the decenter move the image less than the meridional fan does; in 2D an
angle source fills the fan uniformly in angle, in 3D the pupil is filled
uniformly in area.
===============================================================================
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

XY = Tuple[float, float]


class RevolvedToleranceError(ValueError):
    """A revolved comparison that cannot be made as asked, with the reason."""


@dataclass(frozen=True)
class FaceFit:
    """One face as an even polynomial along the light: z(s) = sum A_i s^(2i), i from 1.

    Attributes:
        face: Its name; ``span`` its index in the outline.
        vertex: Where the axis crosses it.
        coefficients: A1, A2, ... (Optiland's ``even_asphere`` coefficients, flat base).
        half_width: Its largest distance from the axis.
        rms, max: The residual in z, scene units.
    """

    face: str
    span: int
    vertex: XY
    coefficients: Tuple[float, ...]
    half_width: float
    rms: float
    max: float

    def sag(self, s: Any) -> Any:
        s = np.asarray(s, float)
        return sum(a * s ** (2 * i) for i, a in enumerate(self.coefficients, start=1))

    def as_dict(self) -> Dict[str, Any]:
        return {"face": self.face, "span": self.span, "vertex": list(self.vertex), "coefficients": list(self.coefficients),
                "half_width": self.half_width, "rms": self.rms, "max": self.max}


def _frame(element: Any, axis: Any, object_point: Sequence[float], image_point: Sequence[float]):
    from ..optical_elements.manufacturing.perturb import _axis, faces_of, profile_of  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    try:
        p0, d = _axis(element, axis)
        prof = profile_of(element)
        faces = faces_of(element, axis=(p0, d), profile=prof)
    except (ManufacturingError, ValueError) as exc:
        raise RevolvedToleranceError(str(exc)) from None
    o, im = np.asarray(object_point, float), np.asarray(image_point, float)
    left = np.array([-d[1], d[0]])
    for name, q in (("object_point", o), ("image_point", im)):
        if abs(float((q - p0) @ left)) > 1e-9 * max(1.0, float(np.linalg.norm(q - p0))):
            raise RevolvedToleranceError(f"{name} {tuple(q)} is not on the axis")
    light = im - o
    if not np.linalg.norm(light) > 0:
        raise RevolvedToleranceError("object_point and image_point are the same point")
    light = light / np.linalg.norm(light)
    faces = sorted(faces, key=lambda f: float((np.asarray(f.vertex) - o) @ light))
    if len(faces) != 2:
        raise RevolvedToleranceError(f"a singlet has two faces on the axis, this has {len(faces)}")
    return p0, d, light, prof, faces


def fit_faces(element: Any, object_point: Sequence[float], image_point: Sequence[float], *, axis: Any = None,
              terms: int = 8) -> List[FaceFit]:
    """Each face crossing the axis as an even polynomial along the light, in the light's order.

    Raises:
        RevolvedToleranceError: no axis, points off the axis, not two faces, fewer samples than terms.
    """
    from ..optical_elements.manufacturing.perturb import _samples  # noqa: PLC0415
    p0, d, light, prof, faces = _frame(element, axis, object_point, image_point)
    left = np.array([-light[1], light[0]])
    out = []
    for f in faces:
        pts = _samples(prof, f.span)
        v = np.asarray(f.vertex, float)
        s, z = (pts - v) @ left, (pts - v) @ light
        h = float(np.abs(s).max())
        if len(s) <= terms:
            raise RevolvedToleranceError(f"face {f.name!r}: {len(s)} samples cannot fit {terms} terms")
        A = np.stack([(s / h) ** (2 * i) for i in range(1, terms + 1)], axis=1)
        c, *_ = np.linalg.lstsq(A, z, rcond=None)
        res = z - A @ c
        coeffs = tuple(float(ci) / h ** (2 * i) for i, ci in enumerate(c, start=1))
        out.append(FaceFit(f.name, f.span, f.vertex, coeffs, h, float(np.sqrt(np.mean(res ** 2))),
                           float(np.abs(res).max())))
    return out


def fitted_glass(element: Any, fits: Sequence[FaceFit], object_point: Sequence[float],
                 image_point: Sequence[float], scene: Any, *, axis: Any = None, n: Optional[float] = None) -> Any:
    """The 2D twin: the section with each fitted face in place of the design's, as an ``asphere`` curve."""
    from ..optical_elements.manufacturing.perturb import replace_faces  # noqa: PLC0415
    from ..optical_elements.manufacturing.sourced import ManufacturingError  # noqa: PLC0415
    from ..optical_elements.prisms.base_prism import BasePrism  # noqa: PLC0415
    import copy  # noqa: PLC0415
    p0, d, light, prof, faces = _frame(element, axis, object_point, image_point)
    left = np.array([-light[1], light[0]])
    new = copy.deepcopy(prof)
    changes = {}
    for f in fits:
        span = new["spans"][f.span]
        v = np.asarray(f.vertex, float)
        ends = []
        for k in (span["index_start"], span["index_end"] - 1):
            s = float((np.asarray(new["points"][k], float) - v) @ left)
            q = v + s * left + float(f.sag(s)) * light
            ends.append([float(q[0]), float(q[1])])
        desc = {"type": "asphere", "vertex": [float(v[0]), float(v[1])], "axis": [float(light[0]), float(light[1])],
                "radius": None, "conic": 0.0, "coefficients": list(f.coefficients)}
        changes[f.span] = (ends[0], ends[1], desc)
    try:
        replace_faces(new, changes)
        n0 = float(n if n is not None else element.refIndex)
        glass = BasePrism.from_profile(scene, new, n=n0, normal_tol=1e-4, sag_tol=1e-6)
    except (ManufacturingError, ValueError) as exc:
        raise RevolvedToleranceError(f"the fitted faces make no valid glass: {exc}") from None
    glass.name = getattr(element, "name", None)
    return glass


def optiland_twin(element: Any, fits: Sequence[FaceFit], object_point: Sequence[float],
                  image_point: Sequence[float], *, axis: Any = None, n: Optional[float] = None,
                  wavelength_um: float = 0.55) -> Any:
    """The sequential twin: object point, a flat stop at the first face (ahead of its sag), the two fitted
    faces, the image plane (surfaces 0 to 4).

    Raises:
        RevolvedToleranceError: Optiland not installed, and the refusals of `fit_faces`.
    """
    try:
        from optiland.materials import IdealMaterial  # noqa: PLC0415
        from optiland.optic import Optic  # noqa: PLC0415
    except ImportError:
        raise RevolvedToleranceError("the sequential twin needs Optiland (pip install optiland)") from None
    import warnings  # noqa: PLC0415
    o, im = np.asarray(object_point, float), np.asarray(image_point, float)
    light = (im - o) / np.linalg.norm(im - o)
    at = [float((np.asarray(f.vertex, float) - o) @ light) for f in fits]
    n0 = float(n if n is not None else element.refIndex)
    ahead = max(0.0, -float(np.min(fits[0].sag(np.linspace(-fits[0].half_width, fits[0].half_width, 201)))))
    optic = Optic()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        optic.add_surface(index=0, thickness=at[0] - ahead)
        optic.add_surface(index=1, thickness=ahead, is_stop=True)
        optic.add_surface(index=2, surface_type="even_asphere", radius=np.inf, conic=0.0,
                          coefficients=list(fits[0].coefficients), thickness=at[1] - at[0],
                          material=IdealMaterial(n=n0))
        optic.add_surface(index=3, surface_type="even_asphere", radius=np.inf, conic=0.0,
                          coefficients=list(fits[1].coefficients), thickness=float(np.linalg.norm(im - o)) - at[1])
        optic.add_surface(index=4)
        optic.set_aperture("float_by_stop_size", fits[0].half_width)
        optic.fields.set_type("object_height")
        optic.add_field(y=0.0)
        optic.add_wavelength(value=wavelength_um, is_primary=True)
    return optic


@dataclass(frozen=True)
class DecenterRow:
    """One model's image shift per unit decenter of the face: the chief ray's and the centroid's."""

    model: str
    chief: float
    centroid: float

    def as_dict(self) -> Dict[str, Any]:
        return {"model": self.model, "chief": self.chief, "centroid": self.centroid}


@dataclass(frozen=True)
class DecenterComparison:
    """The 2D and 3D decenter sensitivities of one face, and the fit between them."""

    face: str
    step: float
    rows: Tuple[DecenterRow, ...]
    fits: Tuple[FaceFit, ...]
    notes: Tuple[str, ...]

    def row(self, model: str) -> DecenterRow:
        for r in self.rows:
            if r.model == model:
                return r
        raise KeyError(model)

    def ratios(self) -> Dict[str, float]:
        """2D over 3D, the fitted faces on both sides: the chief ray (1 when the twins agree) and the
        centroid (the 2D/3D difference)."""
        a, b = self.row("2D, fitted faces"), self.row("3D Optiland, fitted faces")
        return {"chief": a.chief / b.chief, "centroid": a.centroid / b.centroid}

    def describe(self) -> str:
        lines = [f"image shift per unit decenter of face {self.face} (±{self.step:g}):"]
        lines += [f"  {r.model}: chief {r.chief:.4f}, centroid {r.centroid:.4f}" for r in self.rows]
        rt = self.ratios()
        lines.append(f"  2D/3D on the fitted faces: chief {rt['chief']:.4f}, centroid {rt['centroid']:.3f}")
        lines += [f"  fit {f.face}: rms {f.rms:.3g}, max {f.max:.3g} ({len(f.coefficients)} terms)" for f in self.fits]
        return "\n".join(lines + [f"  note: {x}" for x in self.notes])

    def as_dict(self) -> Dict[str, Any]:
        return {"face": self.face, "step": self.step, "rows": [r.as_dict() for r in self.rows],
                "fits": [f.as_dict() for f in self.fits], "ratios": self.ratios(), "notes": list(self.notes),
                "describe": self.describe()}


def _image_hits(glass_for: Any, perturbations: Sequence[Any], source: Any, o: np.ndarray, im: np.ndarray,
                light: np.ndarray, density: float, exit_span: int) -> Tuple[np.ndarray, np.ndarray]:
    """Where the light leaving the exit face crosses the image plane (signed, along the plane coordinate)
    and with what power: the rays a sequential trace follows, not those scattered off an edge or reflected."""
    from ..core.glass_spans import glass_spans  # noqa: PLC0415
    from ..core.scene import Scene  # noqa: PLC0415
    from ..core.simulator import Simulator  # noqa: PLC0415
    from .measured_field import MIN_BRIGHTNESS_EXP, _segments  # noqa: PLC0415
    scene = Scene()
    glass = glass_for(scene, perturbations)
    scene.add_object(glass)
    exit_face = glass_spans(glass.path)[exit_span]
    tol = 1e-7 * max(1.0, exit_face.length if hasattr(exit_face, "length") else 1.0)
    scene.add_object(source(scene))
    scene.ray_density = density
    scene.min_brightness_exp = MIN_BRIGHTNESS_EXP
    state = random.getstate()
    try:
        random.seed(1)
        segs = _segments(Simulator(scene, max_rays=2_000_000).run())
    finally:
        random.setstate(state)
    left = np.array([-light[1], light[0]])
    xs, ws = [], []
    for p, q, w in segs:
        a, b = (np.asarray(p) - im) @ light, (np.asarray(q) - im) @ light
        if a < 0.0 <= b and exit_face.locate(tuple(p))[0] <= tol:
            t = a / (a - b)
            x = (np.asarray(p) + t * (np.asarray(q) - np.asarray(p)) - im) @ left
            xs.append(float(x))
            ws.append(float(w))
    return np.asarray(xs), np.asarray(ws)


def compare_decenter(element: Any, object_point: Sequence[float], image_point: Sequence[float], *, face: Any = -1,
                     step: float = 0.01, axis: Any = None, n: Optional[float] = None, terms: int = 8,
                     density: float = 5.0, rings: int = 24) -> DecenterComparison:
    """The image's shift per unit decenter of one face, in 2D (the design, its fitted twin) and in 3D
    (Optiland on the fitted twin): the chief ray and the centroid of the light from the object point.

    Args:
        element: A glass with a revolve axis and two faces on it (a singlet).
        object_point, image_point: On the axis; the light goes from the first to the second.
        face: The face decentered: its name, or its index in the light's order (default the last).
        step: The decenter, ± (scene units); the shift is the difference over 2 step.
        terms: The fitted polynomial's terms.
        density: The 2D trace's ray density.
        rings: Optiland's hexapolar rings for the centroid.

    Raises:
        RevolvedToleranceError: as `fit_faces`; Optiland missing; a face not found.
    """
    from ..core.scene_objs.light_source.angle_source import AngleSource  # noqa: PLC0415
    from ..core.scene_objs.light_source.single_ray import SingleRay  # noqa: PLC0415
    from ..optical_elements.manufacturing.perturb import Perturbation, perturb  # noqa: PLC0415
    p0, d, light, prof, faces = _frame(element, axis, object_point, image_point)
    fits = fit_faces(element, object_point, image_point, axis=axis, terms=terms)
    names = [f.name for f in faces]
    if isinstance(face, int) and not isinstance(face, bool) and -len(names) <= face < len(names):
        target = names[face]
    elif face in names:
        target = face
    else:
        raise RevolvedToleranceError(f"no face {face!r}; the faces in the light's order: {', '.join(names)}")
    k = names.index(target)
    o, im = np.asarray(object_point, float), np.asarray(image_point, float)
    dist = float((np.asarray(faces[0].vertex) - o) @ light)
    half_angle = math.degrees(math.atan2(faces[0].half_width, dist))
    # the 2D decenter is towards the axis direction's left; the twins' plane coordinate is the light's left
    sign = float(np.array([-d[1], d[0]]) @ np.array([-light[1], light[0]]))
    chief = lambda s: SingleRay(s, {"p1": {"x": o[0], "y": o[1]}, "p2": {"x": im[0], "y": im[1]}})  # noqa: E731
    fan = lambda s: AngleSource(s, {"p1": {"x": o[0], "y": o[1]}, "p2": {"x": im[0], "y": im[1]},  # noqa: E731
                                    "emisAngle": 2 * half_angle, "symmetric": True})

    def design(scene: Any, perts: Sequence[Any]) -> Any:
        return perturb(element, perts, scene, axis=(p0, d), profile=prof, faces=faces, n=n)

    def twin(scene: Any, perts: Sequence[Any]) -> Any:
        g = fitted_glass(element, fits, object_point, image_point, scene, axis=(p0, d), n=n)
        if not perts:
            return g
        from ..optical_elements.manufacturing.perturb import faces_of, profile_of  # noqa: PLC0415
        from ..optical_elements.generators import Revolve, declare  # noqa: PLC0415
        declare(g, Revolve(tuple(p0), tuple(d)))
        return perturb(g, perts, scene, axis=(p0, d), profile=profile_of(g), faces=faces_of(g, axis=(p0, d)), n=n)

    rows = []
    for model, glass_for in (("2D, design faces", design), ("2D, fitted faces", twin)):
        out = {}
        for what, src in (("chief", chief), ("centroid", fan)):
            vals = []
            for v in (-step, step):
                xs, ws = _image_hits(glass_for, [Perturbation("face_decenter", sign * v, target)], src, o, im, light,
                                     density, faces[-1].span)
                if not len(xs):
                    raise RevolvedToleranceError(f"{model}: no light reached the image plane")
                if what == "chief":
                    vals.append(float(xs[int(np.argmax(ws))]))
                else:
                    vals.append(float(np.sum(xs * ws) / np.sum(ws)))
            out[what] = (vals[1] - vals[0]) / (2 * step)
        rows.append(DecenterRow(model, out["chief"], out["centroid"]))
    rows.append(_optiland_row(element, fits, object_point, image_point, k, step, axis, n, rings))
    notes = (f"the first face fills the light: a fan of ±{half_angle:.2f}° in 2D (uniform in angle), the stop's disc "
             "in 3D (uniform in area)",
             "the decenter is in the plane of the section; the 2D twin's chief ray is the 3D twin's meridional ray")
    return DecenterComparison(target, float(step), tuple(rows), tuple(fits), notes)


def _optiland_row(element: Any, fits: Sequence[FaceFit], object_point: Any, image_point: Any, k: int, step: float,
                  axis: Any, n: Optional[float], rings: int) -> DecenterRow:
    import warnings  # noqa: PLC0415
    from optiland.tolerancing import SensitivityAnalysis, Tolerancing  # noqa: PLC0415
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        optic = optiland_twin(element, fits, object_point, image_point, axis=axis, n=n)
        tol = Tolerancing(optic)
        tol.add_operand(operand_type="real_y_intercept",
                        input_data={"optic": optic, "surface_number": 4, "Hx": 0.0, "Hy": 0.0, "Px": 0.0, "Py": 0.0,
                                    "wavelength": 0.55})
        tolerance = tol.add_tolerance("surface_decenter", step, surface_number=k + 2, axis="y")
        sa = SensitivityAnalysis(tol)
        sa.run()
        res = sa.get_results()
        col = [c for c in res.columns if "intercept" in str(c)][0]
        lo = float(res[res["perturbation_value"] < 0][col].iloc[0])
        hi = float(res[res["perturbation_value"] > 0][col].iloc[0])
        chief = (hi - lo) / (2 * step)
        cents = []
        for v in (-step, step):
            tolerance.apply_value(v)
            try:
                rays = optic.trace(0.0, 0.0, 0.55, num_rays=rings, distribution="hexapolar")
            finally:
                tolerance.reset()
            y = np.asarray(rays.y, float).ravel()
            i = np.asarray(rays.i, float).ravel()
            ok = np.isfinite(y) & (i > 0)
            cents.append(float(np.sum(y[ok] * i[ok]) / np.sum(i[ok])))
        centroid = (cents[1] - cents[0]) / (2 * step)
    return DecenterRow("3D Optiland, fitted faces", chief, centroid)


__all__ = ["DecenterComparison", "DecenterRow", "FaceFit", "RevolvedToleranceError", "compare_decenter", "fit_faces",
           "fitted_glass", "optiland_twin"]
