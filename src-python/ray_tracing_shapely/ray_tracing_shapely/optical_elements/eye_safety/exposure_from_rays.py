"""
Python-specific module: eye exposure from rays (Eye safety framework)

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
PYTHON-SPECIFIC MODULE: exposure_from_rays
===============================================================================
What an eye at a given distance sees of a source, measured from the rays that
leave it, the way IEC 62471 Sec. 5.2 measures it (`C-EYE-08`): a pupil on a
sphere about the source, at a set of viewing angles from its axis; at each
angle, the irradiance on the pupil, the image of the source the pupil sees, the
radiance averaged over each field of view (100 mrad and 11 mrad by default,
Sec. 4.2.2 and the footnote to Table 6.1), and the apparent source's angular
subtense alpha (Sec. 4.2.2: two axes, each clamped, then averaged).

Numpy only, arrays in: the rays' starting points, directions and watts (a 3D
trace's exit rays, or any imported ray set), in any frame, in millimetres.

**Two steps, so that chunks add up.** `pupil_images` turns rays into a
`PupilImages`: per viewing angle, the pupil's image (watts per pixel of
apparent angle) and the watts on the pupil. Everything in it is a sum over
rays, so the images of several chunks merge by addition (`PupilImages.merge`),
wherever each chunk was traced. `eye_exposure` then measures a `PupilImages`:
the fields of view, alpha, the worst case over angles. A measurement that is
not a sum (the scanned maximum, alpha's threshold) is only taken on the merged
images, never per chunk.

**Enough rays into a 7 mm pupil.** Few rays of a trace hit a 7 mm disc 200 mm
away, so the rays are collected over a wider aperture and their watts scaled to
the pupil's area (D3). With ``symmetry="revolve"`` (a source and optics that are
solids of revolution about ``axis``) each ray is also turned about the axis onto
one azimuth, so the collecting aperture is a band round the sphere. Both assume
the light changes little across the collecting aperture. That is checked, not
assumed: the pupil's irradiance is measured again with a smaller aperture, and
the difference is reported with its noise (`collection_check`).

**The scanned maximum is biased upwards by noise** (a field of view aimed at the
brightest spot finds the spot where the noise is highest). Beside it, each field
gives an estimate without that bias: the rays are split in two halves, each half
picks the brightest spot, and the other half measures it (`L_unbiased`).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .angular_subtense import ALPHA_MAX_RAD, ALPHA_MIN_IEC62471_RAD, alpha_from_axes

#: IEC 62471 Sec. 5.2.2: the distance and the pupil of an exposure measurement for a lamp that is not a GLS
#: lamp (200 mm; a 7 mm pupil for the retinal hazards).
DISTANCE_MM = 200.0
PUPIL_MM = 7.0
#: The aperture rays are collected over before scaling to the pupil (D3), and the smaller one that checks it.
COLLECT_MM = 20.0
#: The fields of view the radiance is averaged over by default, in mrad: Exempt's 100 mrad and RG1's 11 mrad
#: (IEC 62471 Sec. 4.2.2, alpha_eff; the footnote to Table 6.1).
FIELDS_MRAD = (100.0, 11.0)
#: The viewing angles from the axis, in degrees, by default.
THETAS_DEG = (0.0,) + tuple(float(t) for t in range(5, 180, 5))
#: The image's pixel and half-width, in mrad.
PIXEL_MRAD = 1.0
HALF_MRAD = 80.0
#: The share of the image's (lightly smoothed) peak that bounds the apparent source, for alpha.
ALPHA_THRESHOLD = 0.5
SYMMETRIES = ("revolve", None)


def _unit(v: Sequence[float], name: str) -> np.ndarray:
    v = np.asarray(v, dtype=float).reshape(3)
    n = float(np.linalg.norm(v))
    if not n > 0.0:
        raise ValueError(f"{name} must be a non-zero 3-vector, got {v.tolist()}")
    return v / n


def _frame(axis: Sequence[float], reference: Optional[Sequence[float]]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(a, b, c): a the axis, b azimuth 0 (``reference`` made square to a), c = a x b."""
    a = _unit(axis, "axis")
    if reference is None:
        trial = np.eye(3)[int(np.argmin(np.abs(a)))]
        b = trial - (trial @ a) * a
    else:
        r = _unit(reference, "reference")
        b = r - (r @ a) * a
        if not np.linalg.norm(b) > 1e-9:
            raise ValueError("reference must not be parallel to the axis")
    b = b / np.linalg.norm(b)
    return a, b, np.cross(a, b)


def _cap_area_mm2(radius_mm: float, half_angle: float) -> float:
    return 2.0 * math.pi * radius_mm * radius_mm * (1.0 - math.cos(half_angle))


def _band_area_mm2(radius_mm: float, theta: float, half_angle: float) -> float:
    lo, hi = max(theta - half_angle, 0.0), min(theta + half_angle, math.pi)
    return 2.0 * math.pi * radius_mm * radius_mm * (math.cos(lo) - math.cos(hi))


@dataclass
class PupilImages:
    """The pupil's view at each viewing angle, as sums over rays (so chunks merge by addition).

    Attributes:
        thetas_deg: The viewing angles from the axis, degrees, (k,).
        edges_mrad: The image's pixel edges, mrad (both axes), (m + 1,).
        image_w: Watts reaching the pupil, per pixel of apparent angle, the rays split in two halves
            (by their index): (k, 2, m, m).
        counts: The rays behind each pixel, the same shape.
        pupil_w, pupil_w2, pupil_rays: Per angle: the watts on the pupil (every direction), the sum of
            their squares (for the noise), the rays.
        check_w, check_w2, check_rays: The same with the smaller collecting aperture (`check_collect_mm`).
        outside_w: Per angle, the watts on the pupil whose apparent direction falls outside the image.
        rays: The rays given; ``behind``: those that start outside the sphere (not counted).
        distance_mm, pupil_mm, collect_mm, check_collect_mm, pixel_mrad, symmetry: How it was measured.
    """

    thetas_deg: np.ndarray
    edges_mrad: np.ndarray
    image_w: np.ndarray
    counts: np.ndarray
    pupil_w: np.ndarray
    pupil_w2: np.ndarray
    pupil_rays: np.ndarray
    check_w: np.ndarray
    check_w2: np.ndarray
    check_rays: np.ndarray
    outside_w: np.ndarray
    rays: int
    behind: int
    distance_mm: float
    pupil_mm: float
    collect_mm: float
    check_collect_mm: float
    pixel_mrad: float
    symmetry: Optional[str]

    _SUMS = ("image_w", "counts", "pupil_w", "pupil_w2", "pupil_rays", "check_w", "check_w2", "check_rays",
             "outside_w")
    _SAME = ("distance_mm", "pupil_mm", "collect_mm", "check_collect_mm", "pixel_mrad", "symmetry")

    @classmethod
    def merge(cls, parts: Sequence["PupilImages"]) -> "PupilImages":
        """The images of several chunks of rays, measured the same way, added.

        Raises:
            ValueError: No parts, or parts measured at different angles, pixels or apertures.
        """
        parts = list(parts)
        if not parts:
            raise ValueError("nothing to merge")
        first = parts[0]
        for p in parts[1:]:
            same = [k for k in cls._SAME if getattr(p, k) != getattr(first, k)]
            if same or not (np.array_equal(p.thetas_deg, first.thetas_deg)
                            and np.array_equal(p.edges_mrad, first.edges_mrad)):
                raise ValueError(f"pupil images measured differently cannot merge: {same or 'angles or pixels'}")
        sums = {k: sum(getattr(p, k) for p in parts) for k in cls._SUMS}
        return cls(thetas_deg=first.thetas_deg.copy(), edges_mrad=first.edges_mrad.copy(), **sums,
                   rays=sum(p.rays for p in parts), behind=sum(p.behind for p in parts),
                   **{k: getattr(first, k) for k in cls._SAME})

    def to_dict(self, compact: bool = False) -> Dict[str, Any]:
        """Plain data (JSON-ready): arrays as lists. ``compact``: the images (``image_w``, ``counts``) as
        their nonzero pixels only, ``{"shape", "index", "value"}`` (flat indices), which is what a chunk
        sends back: a full set is 36 angles x 2 halves x 160 x 160 pixels, and most are dark."""
        out: Dict[str, Any] = {k: getattr(self, k).tolist() for k in ("thetas_deg", "edges_mrad", *self._SUMS)}
        if compact:
            for k in ("image_w", "counts"):
                a = getattr(self, k)
                nz = np.flatnonzero(a)
                out[k] = {"shape": list(a.shape), "index": nz.tolist(), "value": a.ravel()[nz].tolist()}
        out.update({k: getattr(self, k) for k in ("rays", "behind", *self._SAME)})
        return out

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "PupilImages":
        def dense(v: Any) -> np.ndarray:
            if isinstance(v, Mapping):                          # the compact form
                a = np.zeros(int(np.prod(v["shape"])), dtype=float)
                a[np.asarray(v["index"], dtype=np.int64)] = np.asarray(v["value"], dtype=float)
                return a.reshape(v["shape"])
            return np.asarray(v, dtype=float)

        arrays = {k: dense(d[k]) for k in ("thetas_deg", "edges_mrad", *cls._SUMS)}
        for k in ("counts", "pupil_rays", "check_rays"):
            arrays[k] = arrays[k].astype(np.int64)
        return cls(**arrays, rays=int(d["rays"]), behind=int(d["behind"]),
                   **{k: d[k] for k in cls._SAME})


def pupil_images(points: Any, directions: Any, watts: Any, *, centre: Sequence[float], axis: Sequence[float],
                 reference: Optional[Sequence[float]] = None, distance_mm: float = DISTANCE_MM,
                 pupil_mm: float = PUPIL_MM, collect_mm: float = COLLECT_MM,
                 check_collect_mm: Optional[float] = None, thetas_deg: Optional[Sequence[float]] = None,
                 pixel_mrad: float = PIXEL_MRAD, half_mrad: float = HALF_MRAD,
                 symmetry: Optional[str] = "revolve") -> PupilImages:
    """What a pupil on a sphere about ``centre`` collects from the rays, at each viewing angle.

    Each ray is extended from its starting point to the sphere of radius ``distance_mm`` about ``centre``.
    The pupil sits at ``thetas_deg`` from ``axis``, looking at ``centre``; with ``symmetry=None`` on the
    side of ``reference`` (azimuth 0), with ``"revolve"`` at every azimuth (each ray turned about the axis
    onto azimuth 0). Its watts are those of the rays landing within ``collect_mm / 2`` of it (along the
    sphere), scaled to the pupil's area.

    Args:
        points: (n, 3) where each ray starts its last free stretch, mm.
        directions: (n, 3) its direction (normalised here).
        watts: (n,) the watts it carries.
        centre: The source's centre (the sphere's), mm.
        axis: The source's axis: viewing angle 0 looks back along it.
        reference: Azimuth 0, square to the axis (for ``symmetry=None``); default any.
        distance_mm, pupil_mm: The eye's distance and its pupil.
        collect_mm: The collecting aperture's width (D3); ``check_collect_mm`` the smaller one that checks
            it (default half of it).
        thetas_deg: Viewing angles from the axis, degrees. With ``"revolve"``, an angle other than 0 and
            180 needs ``distance_mm * sin(theta) >= collect_mm / 2`` (a band, not a cap).
        pixel_mrad, half_mrad: The image's pixel and half-width (apparent angle).
        symmetry: ``"revolve"`` or None.

    Returns:
        A `PupilImages`.

    Raises:
        ValueError: Arrays of unequal lengths, a non-positive size, an unknown symmetry, or an angle too
            close to the axis for a band.
    """
    if symmetry not in SYMMETRIES:
        raise ValueError(f"symmetry is one of {list(SYMMETRIES)}, got {symmetry!r}")
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    d = np.asarray(directions, dtype=float).reshape(-1, 3)
    w = np.asarray(watts, dtype=float).reshape(-1)
    if not len(p) == len(d) == len(w):
        raise ValueError(f"points, directions and watts must be as long, got {len(p)}, {len(d)}, {len(w)}")
    for name, v in (("distance_mm", distance_mm), ("pupil_mm", pupil_mm), ("collect_mm", collect_mm),
                    ("pixel_mrad", pixel_mrad), ("half_mrad", half_mrad)):
        if not v > 0.0:
            raise ValueError(f"{name} must be positive, got {v}")
    check = collect_mm / 2.0 if check_collect_mm is None else float(check_collect_mm)
    if not 0.0 < check <= collect_mm:
        raise ValueError(f"check_collect_mm must be in (0, collect_mm], got {check}")
    thetas = np.asarray(THETAS_DEG if thetas_deg is None else thetas_deg, dtype=float).reshape(-1)
    R = float(distance_mm)
    a, b, c = _frame(axis, reference)
    edges = np.arange(-half_mrad, half_mrad + 0.5 * pixel_mrad, pixel_mrad)
    m, k = len(edges) - 1, len(thetas)
    out = PupilImages(thetas, edges, np.zeros((k, 2, m, m)), np.zeros((k, 2, m, m), dtype=np.int64),
                      np.zeros(k), np.zeros(k), np.zeros(k, dtype=np.int64), np.zeros(k), np.zeros(k),
                      np.zeros(k, dtype=np.int64), np.zeros(k), len(p), 0, R, float(pupil_mm), float(collect_mm),
                      check, float(pixel_mrad), symmetry)
    if symmetry == "revolve":
        for t in thetas:
            tr = math.radians(t)
            if 1e-9 < tr < math.pi - 1e-9 and R * math.sin(tr) < collect_mm / 2.0:
                raise ValueError(f"viewing angle {t} deg is too close to the axis for a band {collect_mm} mm wide at "
                                 f"{R} mm: use 0, or an angle with sin(theta) >= {collect_mm / (2 * R):.3g}")
    if not len(p):
        return out
    d = d / np.linalg.norm(d, axis=1)[:, None]
    q = p - np.asarray(centre, dtype=float).reshape(3)
    inside = np.einsum("ij,ij->i", q, q) < R * R
    out.behind = int((~inside).sum())
    half = np.arange(len(p)) % 2
    q, d, w, half = q[inside], d[inside], w[inside], half[inside]
    bq = np.einsum("ij,ij->i", q, d)
    t_hit = -bq + np.sqrt(np.maximum(bq * bq - (np.einsum("ij,ij->i", q, q) - R * R), 0.0))
    X = q + t_hit[:, None] * d                                     # on the sphere, about the centre
    xa, xb, xc = X @ a, X @ b, X @ c
    if symmetry == "revolve":                                      # turn each ray onto azimuth 0
        phi = np.arctan2(xc, xb)
        cp, sp = np.cos(phi), np.sin(phi)
        db, dc = d @ b, d @ c
        rho = np.hypot(xb, xc)
        X = xa[:, None] * a + rho[:, None] * b
        d = (d @ a)[:, None] * a + (cp * db + sp * dc)[:, None] * b + (-sp * db + cp * dc)[:, None] * c
    theta_ray = np.arccos(np.clip((X @ a) / R, -1.0, 1.0))
    aim = -X / R                                                   # from where each ray lands to the centre
    e1 = np.cross(c, aim)
    e1 /= np.maximum(np.linalg.norm(e1, axis=1), 1e-300)[:, None]
    e2 = np.cross(aim, e1)
    look = -d
    ox, oy = 1e3 * np.einsum("ij,ij->i", look, e1), 1e3 * np.einsum("ij,ij->i", look, e2)
    pupil_area = math.pi * (pupil_mm / 2.0) ** 2
    for i, t in enumerate(thetas):
        tr = math.radians(t)
        for width, is_check in ((collect_mm, False), (check, True)):
            delta = width / (2.0 * R)
            if symmetry == "revolve" and 1e-9 < tr < math.pi - 1e-9:
                sel = np.abs(theta_ray - tr) <= delta
                area = _band_area_mm2(R, tr, delta)
            else:
                pole = math.cos(tr) * a + math.sin(tr) * b
                sel = np.arccos(np.clip((X @ pole) / R, -1.0, 1.0)) <= delta
                area = _cap_area_mm2(R, delta)
            ws = w[sel] * (pupil_area / area)
            if is_check:
                out.check_w[i], out.check_w2[i], out.check_rays[i] = ws.sum(), (ws * ws).sum(), int(sel.sum())
                continue
            out.pupil_w[i], out.pupil_w2[i], out.pupil_rays[i] = ws.sum(), (ws * ws).sum(), int(sel.sum())
            x, y, h = ox[sel], oy[sel], half[sel]
            seen = (np.abs(x) < half_mrad) & (np.abs(y) < half_mrad)
            out.outside_w[i] = ws[~seen].sum()
            for part in (0, 1):
                s = seen & (h == part)
                out.image_w[i, part] = np.histogram2d(x[s], y[s], bins=[edges, edges], weights=ws[s])[0]
                out.counts[i, part] = np.histogram2d(x[s], y[s], bins=[edges, edges])[0].astype(np.int64)
    return out


def _disc_kernel(radius_px: float, sub: int = 5) -> np.ndarray:
    """The share of each pixel inside a disc of ``radius_px`` about the centre pixel's centre."""
    r = int(math.ceil(radius_px))
    offs = (np.arange(sub) + 0.5) / sub - 0.5
    g = np.arange(-r, r + 1)
    xs = (g[:, None] + offs[None, :]).reshape(-1)
    inside = (xs[:, None] ** 2 + xs[None, :] ** 2) <= radius_px ** 2
    return inside.reshape(len(g), sub, len(g), sub).mean(axis=(1, 3))


def _convolve(image: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    """``image`` summed under ``kernel`` centred on each pixel (zero outside), the image's shape."""
    m, n = image.shape
    km, kn = kernel.shape
    shape = (m + km - 1, n + kn - 1)
    full = np.fft.irfft2(np.fft.rfft2(image, shape) * np.fft.rfft2(kernel, shape), shape)
    return full[km // 2: km // 2 + m, kn // 2: kn // 2 + n]


@dataclass
class FieldRadiance:
    """The radiance averaged over one field of view, aimed at the brightest spot.

    Attributes:
        field_mrad: The field's full angle.
        L: The scanned maximum, W/(m^2*sr) (as a measurement aims its field).
        L_unbiased: The same, the spot chosen by one half of the rays and measured by the other.
        centre_mrad: Where the field was aimed, (x, y) in the image.
        rays: The rays inside the field there; ``rel_noise`` 1/sqrt(rays).
    """

    field_mrad: float
    L: float
    L_unbiased: float
    centre_mrad: Tuple[float, float]
    rays: int
    rel_noise: float


@dataclass
class AngleExposure:
    """What the pupil sees at one viewing angle.

    Attributes:
        theta_deg: The viewing angle from the axis.
        E: The irradiance on the pupil, W/m^2; ``E_rel_noise`` its relative noise.
        radiance: Per field of view (mrad), a `FieldRadiance`.
        alpha_rad: The apparent source's angular subtense (Sec. 4.2.2: each axis clamped to 1.7-100 mrad, then
            averaged); ``alpha_axes_mrad`` the two extents before clamping. NaN with no light.
        outside_share: The share of the pupil's watts whose apparent direction fell outside the image.
        collection_check: The smaller aperture's irradiance over the wider one's, minus 1, and its noise
            (``{"difference", "noise"}``): near 0 within its noise when the light changes little across
            the collecting aperture.
    """

    theta_deg: float
    E: float
    E_rel_noise: float
    radiance: Dict[float, FieldRadiance]
    alpha_rad: float
    alpha_axes_mrad: Tuple[float, float]
    outside_share: float
    collection_check: Dict[str, float]


@dataclass
class EyeExposure:
    """The eye's exposure at every viewing angle, and the worst case (`C-EYE-08`).

    Attributes:
        angles: One `AngleExposure` per viewing angle.
        worst: Per field of view (mrad): the angle with the highest scanned radiance, as
            ``{"L", "L_unbiased", "theta_deg", "rel_noise", "alpha_rad"}``.
        worst_E: ``{"E", "theta_deg", "rel_noise", "alpha_rad"}``, the highest irradiance on the pupil.
        geometry: How it was measured (distance, pupil, apertures, pixel, symmetry, rays).
    """

    angles: List[AngleExposure]
    worst: Dict[float, Dict[str, float]]
    worst_E: Dict[str, float]
    geometry: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Plain data (JSON-ready); fields of view keyed by their mrad as text."""
        def ang(a: AngleExposure) -> Dict[str, Any]:
            return {"theta_deg": a.theta_deg, "E": a.E, "E_rel_noise": a.E_rel_noise, "alpha_rad": a.alpha_rad,
                    "alpha_axes_mrad": list(a.alpha_axes_mrad), "outside_share": a.outside_share,
                    "collection_check": dict(a.collection_check),
                    "radiance": {f"{f:g}": {"L": r.L, "L_unbiased": r.L_unbiased, "centre_mrad": list(r.centre_mrad),
                                            "rays": r.rays, "rel_noise": r.rel_noise} for f, r in a.radiance.items()}}
        return {"angles": [ang(a) for a in self.angles], "worst": {f"{f:g}": dict(v) for f, v in self.worst.items()},
                "worst_E": dict(self.worst_E), "geometry": dict(self.geometry)}


def _alpha(image: np.ndarray, pixel_mrad: float, threshold: float) -> Tuple[float, Tuple[float, float]]:
    if not image.max() > 0.0:
        return float("nan"), (float("nan"), float("nan"))
    smooth = _convolve(image, np.full((3, 3), 1.0 / 9.0))
    lit = smooth >= threshold * smooth.max()
    xs, ys = np.where(lit.any(axis=1))[0], np.where(lit.any(axis=0))[0]
    ax = (xs.max() - xs.min() + 1) * pixel_mrad
    ay = (ys.max() - ys.min() + 1) * pixel_mrad
    return alpha_from_axes(ax * 1e-3, ay * 1e-3, ALPHA_MIN_IEC62471_RAD, ALPHA_MAX_RAD), (float(ax), float(ay))


def eye_exposure(images: PupilImages, *, fields_mrad: Sequence[float] = FIELDS_MRAD,
                 alpha_threshold: float = ALPHA_THRESHOLD) -> EyeExposure:
    """Measure merged `PupilImages`: per angle the irradiance, each field's radiance, alpha; the worst case.

    A field's radiance is the watts inside it, aimed where they are highest, over the pupil's area times the
    field's solid angle (IEC 62471 Eq. 5.3-5.4: Omega = pi * gamma^2 / 4).

    Args:
        images: From `pupil_images`, or merged chunks.
        fields_mrad: The fields of view, full angles in mrad; each at least 4 pixels across.
        alpha_threshold: The share of the image's peak that bounds the apparent source, for alpha.

    Returns:
        An `EyeExposure`.

    Raises:
        ValueError: A field narrower than 4 pixels, or a threshold outside (0, 1).
    """
    px = images.pixel_mrad
    for f in fields_mrad:
        if f < 4.0 * px:
            raise ValueError(f"a {f} mrad field needs pixels of at most {f / 4:g} mrad; these are {px} mrad")
    if not 0.0 < alpha_threshold < 1.0:
        raise ValueError(f"alpha_threshold must be in (0, 1), got {alpha_threshold}")
    pupil_m2 = math.pi * (images.pupil_mm / 2e3) ** 2
    centres = 0.5 * (images.edges_mrad[:-1] + images.edges_mrad[1:])
    kernels = {f: _disc_kernel(f / (2.0 * px)) for f in fields_mrad}
    angles: List[AngleExposure] = []
    for i, t in enumerate(images.thetas_deg):
        A, B = images.image_w[i, 0], images.image_w[i, 1]
        cnt = images.counts[i, 0] + images.counts[i, 1]
        E = images.pupil_w[i] / pupil_m2
        E_noise = (math.sqrt(images.pupil_w2[i]) / images.pupil_w[i]) if images.pupil_w[i] > 0 else float("nan")
        radiance: Dict[float, FieldRadiance] = {}
        for f, k in kernels.items():
            omega = math.pi * (f * 1e-3) ** 2 / 4.0
            cf, ca, cb = _convolve(A + B, k), _convolve(A, k), _convolve(B, k)
            j = np.unravel_index(int(np.argmax(cf)), cf.shape)
            ja = np.unravel_index(int(np.argmax(ca)), ca.shape)
            jb = np.unravel_index(int(np.argmax(cb)), cb.shape)
            n_in = int(round(float(_convolve(cnt.astype(float), k)[j])))
            radiance[float(f)] = FieldRadiance(
                float(f), float(max(cf[j], 0.0)) / (pupil_m2 * omega),
                float(max(cb[ja] + ca[jb], 0.0)) / (pupil_m2 * omega),
                (float(centres[j[0]]), float(centres[j[1]])), n_in,
                1.0 / math.sqrt(n_in) if n_in > 0 else float("nan"))
        alpha, axes = _alpha(A + B, px, alpha_threshold)
        if images.pupil_w[i] > 0 and images.check_w[i] > 0:
            diff = images.check_w[i] / images.pupil_w[i] - 1.0
            noise = math.hypot(math.sqrt(images.check_w2[i]) / images.check_w[i], E_noise)
        else:
            diff, noise = float("nan"), float("nan")
        angles.append(AngleExposure(float(t), float(E), float(E_noise), radiance, float(alpha), axes,
                                    float(images.outside_w[i] / images.pupil_w[i]) if images.pupil_w[i] > 0 else 0.0,
                                    {"difference": float(diff), "noise": float(noise)}))
    worst: Dict[float, Dict[str, float]] = {}
    for f in kernels:
        best = max(angles, key=lambda a: a.radiance[float(f)].L)
        r = best.radiance[float(f)]
        worst[float(f)] = {"L": r.L, "L_unbiased": r.L_unbiased, "theta_deg": best.theta_deg,
                           "rel_noise": r.rel_noise, "alpha_rad": best.alpha_rad}
    be = max(angles, key=lambda a: a.E)
    geometry = {"distance_mm": images.distance_mm, "pupil_mm": images.pupil_mm, "collect_mm": images.collect_mm,
                "check_collect_mm": images.check_collect_mm, "pixel_mrad": px, "symmetry": images.symmetry,
                "rays": images.rays, "behind": images.behind, "fields_mrad": [float(f) for f in fields_mrad],
                "alpha_threshold": alpha_threshold}
    return EyeExposure(angles, worst, {"E": be.E, "theta_deg": be.theta_deg, "rel_noise": be.E_rel_noise,
                                       "alpha_rad": be.alpha_rad}, geometry)


def eye_exposure_from_rays(points: Any, directions: Any, watts: Any, *, centre: Sequence[float],
                           axis: Sequence[float], fields_mrad: Sequence[float] = FIELDS_MRAD,
                           alpha_threshold: float = ALPHA_THRESHOLD, **kwargs: Any) -> EyeExposure:
    """`pupil_images` then `eye_exposure`, for one set of rays (``kwargs`` go to `pupil_images`)."""
    return eye_exposure(pupil_images(points, directions, watts, centre=centre, axis=axis, **kwargs),
                        fields_mrad=fields_mrad, alpha_threshold=alpha_threshold)


__all__ = ["COLLECT_MM", "DISTANCE_MM", "FIELDS_MRAD", "PIXEL_MRAD", "PUPIL_MM", "THETAS_DEG", "AngleExposure",
           "EyeExposure", "FieldRadiance", "PupilImages", "eye_exposure", "eye_exposure_from_rays", "pupil_images"]
