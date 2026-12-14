"""
Python-specific module: finishes -- a rough face's Harvey scatter and a glass's bulk haze, traced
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
PYTHON-SPECIFIC MODULE: finishes (`C-MFG-17`)
===============================================================================
Two kinds of scatter a moulded part adds to its stray light, given to a glass
of the 2D scene and traced with it (Schaub, Molded Optics, section 3.4.2).

**A rough face, `HarveyFinish`** (an edge's finish: `BasePrism.set_finish`,
or ``Glass.edge_finishes``, read by ``Glass.edge_finish``). The face refracts and reflects as a polished
one, less the share its roughness scatters, which leaves as a fan of rays
about each specular direction:

- **how much**: the total integrated scatter of each branch from the RMS
  roughness σ (Rayleigh-Rice, smooth surface): reflected, [4π n_i σ cos θi /
  λ]²; transmitted, [2π σ (n_i cos θi - n_t cos θt) / λ]², which at normal
  incidence is Schaub's eq. 3.28, [2π (n - 1) σ / λ]². The angular form
  is [assumed] (the standard smooth-surface result; Schaub gives the normal
  one). A total internal reflection scatters its reflected branch.
- **where**: the Harvey shape [1 + (|β - β0| / l)²]^(s/2) (eq. 3.24) in the
  direction cosine β along the face, on the plane's cut: the fan's rays
  stand for cells of β, finer near the specular β0 (edges at β0 ± l 2^k),
  each carrying its cell's integral of the shape. A 2D section cannot hold a
  3D BSDF's normalisation, so the shape gives the fan's angles and the TIS
  its power.

**Bulk haze, `BulkHaze`** (``Glass.bulk_scatter``). Haze is the TIS of a
sample at the test's thickness t0 (Table 4.1, ASTM D1003). Taken as a
uniform volume scatter, μ = -ln(1 - H) / t0, a segment of length L inside
the glass keeps exp(-μ L) of its light, and the rest leaves its midpoint as
an even fan of rays all round [assumed]: Schaub's "gross simplification"
(Lambertian haze), set in the volume. t0 is 3.2 mm [assumed]: ASTM D1003's
usual specimen; Schaub gives none. A segment is counted where it ends on the
glass's boundary from inside (a refraction out, or a TIR).

**A diffusing face, `LambertianFinish`** (a frosted end, a ground diffuser), and **a measured one,
`TabulatedFinish`** (a BSDF table): a share of each hit leaves as a fan on either side, the rest as from a
polished face. Each finish says what the 3D bridge builds for it (``profile_scatter``, a span's ``scatter``
in `C-PROFILE-01`); a Harvey finish does too.

All are deterministic (no random numbers): a trace repeats. Their rays are
events ``scatter`` and ``haze`` in a path (`analysis.stray`).
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

from ...core import geometry
from .sourced import Constant, ManufacturingError

_SCHAUB = "Schaub, Molded Optics, section 3.4.2.6"

#: The thickness Table 4.1's haze is measured at [assumed]: ASTM D1003's usual 3.2 mm (1/8 in) specimen.
HAZE_TEST_THICKNESS_MM = Constant("haze_test_thickness", 3.2, "mm",
                                  f"{_SCHAUB} gives no thickness; ASTM D1003's usual specimen", "assumed")


def _xy(p: Any) -> Tuple[float, float]:
    return (p.x, p.y) if hasattr(p, "x") else (p["x"], p["y"])


def _unit(x: float, y: float) -> Tuple[float, float]:
    r = math.hypot(x, y)
    return x / r, y / r


def _ray(point: Tuple[float, float], d: Tuple[float, float], bs: float, bp: float, source: Any,
         medium: float, kind: str) -> Any:
    out = geometry.line(geometry.point(*point), geometry.point(point[0] + d[0], point[1] + d[1]))
    out.brightness_s, out.brightness_p = bs, bp
    out.wavelength = source.wavelength
    out.medium_index = medium
    out.gap = True
    out.interaction_type = kind
    return out


@dataclass(frozen=True)
class HarveyFinish:
    """A rough face: Harvey scatter about the specular rays, its power from the roughness.

    Attributes:
        sigma_angstrom: The RMS roughness σ, Å (Schaub: 10 to 50 for a moulded face).
        l: The Harvey roll-off, in direction cosine (Schaub's typical 0.01).
        s: The Harvey slope (-2 to -3 for a polished face; Schaub's examples -1.5 and -2.5).
        octaves: The fan's cells on each side of the specular direction: edges at β0 ± l 2^k,
            k = -1 .. octaves - 2, then the grazing direction.
    """

    sigma_angstrom: float
    l: float = 0.01
    s: float = -2.0
    octaves: int = 9

    def __post_init__(self) -> None:
        if not self.sigma_angstrom >= 0:
            raise ManufacturingError(f"the roughness σ is zero or more, got {self.sigma_angstrom!r} Å")
        if not self.l > 0:
            raise ManufacturingError(f"the roll-off l is positive, got {self.l!r}")
        if self.s > 0:
            raise ManufacturingError(f"the Harvey slope s is zero or negative, got {self.s!r}")
        if self.octaves < 2:
            raise ManufacturingError(f"at least 2 octaves, got {self.octaves!r}")

    def tis(self, n_i: float, n_t: float, cos_i: float, wavelength_nm: float) -> Tuple[float, float]:
        """The reflected and transmitted branches' TIS (the transmitted one 0 past the critical angle)."""
        sigma_um, lam = self.sigma_angstrom * 1e-4, wavelength_nm * 1e-3
        tis_r = (4.0 * math.pi * n_i * sigma_um * cos_i / lam) ** 2
        sin_t2 = (n_i / n_t) ** 2 * (1.0 - cos_i * cos_i)
        if sin_t2 >= 1.0:
            return min(tis_r, 1.0), 0.0
        cos_t = math.sqrt(1.0 - sin_t2)
        tis_t = (2.0 * math.pi * sigma_um * (n_i * cos_i - n_t * cos_t) / lam) ** 2
        return min(tis_r, 1.0), min(tis_t, 1.0)

    def shape(self, delta: float) -> float:
        """The Harvey shape at |β - β0| = delta (eq. 3.24 over b0)."""
        return (1.0 + (delta / self.l) ** 2) ** (self.s / 2.0)

    def cells(self, beta0: float) -> List[Tuple[float, float]]:
        """The fan about β0: (β, weight) per cell, weights summing to 1 (the shape's integral over it)."""
        edges = {-1.0, 1.0}
        for k in range(-1, self.octaves - 1):
            for e in (beta0 - self.l * 2.0 ** k, beta0 + self.l * 2.0 ** k):
                if -1.0 < e < 1.0:
                    edges.add(e)
        edges = sorted(edges)
        out = []
        for a, b in zip(edges[:-1], edges[1:]):
            m = 32
            xs = [a + (b - a) * (j + 0.5) / m for j in range(m)]
            ws = [self.shape(abs(x - beta0)) for x in xs]
            w = sum(ws) * (b - a) / m
            centre = sum(x * v for x, v in zip(xs, ws)) / sum(ws)
            out.append((centre, w))
        total = sum(w for _, w in out)
        return [(c, w / total) for c, w in out]

    def scatter(self, glass: Any, ray: Any, ray_index: int, incident_point: Any, normal: Any, n1: float,
                surface_merging_objs: Any, verbose: int = 0) -> Optional[dict]:
        """The face's answer (the glass's on_ray_incident): refract, less the scatter, plus its fans."""
        px, py = _xy(incident_point)
        nx, ny = _unit(*_xy(normal))
        p1, p2 = _xy(ray.p1), _xy(ray.p2)
        dx, dy = _unit(p2[0] - p1[0], p2[1] - p1[1])
        cos_i = -(nx * dx + ny * dy)
        if cos_i < 0:                                     # the normal towards the incident side
            nx, ny, cos_i = -nx, -ny, -cos_i
        n_i = getattr(ray, "medium_index", 1.0)
        n_t = n_i / n1
        wavelength = getattr(ray, "wavelength", None) or 540.0
        tis_r, tis_t = self.tis(n_i, n_t, cos_i, wavelength)
        sin_t2 = n1 * n1 * (1.0 - cos_i * cos_i)
        tir = sin_t2 >= 1.0
        if tir:
            r_s = r_p = 1.0
            cos_t = 0.0
        elif getattr(glass, "partialReflect", True):
            cos_t = math.sqrt(1.0 - sin_t2)
            r_s = ((n1 * cos_i - cos_t) / (n1 * cos_i + cos_t)) ** 2
            r_p = ((n1 * cos_t - cos_i) / (n1 * cos_t + cos_i)) ** 2
        else:
            cos_t = math.sqrt(1.0 - sin_t2)
            r_s = r_p = 0.0
        bs, bp = ray.brightness_s, ray.brightness_p

        result = glass.refract(ray, ray_index, incident_point, normal, n1, surface_merging_objs,
                               getattr(ray, "body_merging_obj", None), verbose=verbose)
        if result is None:
            ray.brightness_s *= 1.0 - tis_r
            ray.brightness_p *= 1.0 - tis_r
        else:
            for r in result.get("newRays", []):
                k = {"reflect": tis_r, "refract": tis_t}.get(getattr(r, "interaction_type", None), 0.0)
                r.brightness_s *= 1.0 - k
                r.brightness_p *= 1.0 - k

        tx, ty = -ny, nx                                   # along the face
        fans = []
        threshold = glass.scene.get_min_brightness_threshold()
        branches = [((dx + 2 * cos_i * nx, dy + 2 * cos_i * ny), (nx, ny), r_s * tis_r, r_p * tis_r, n_i)]
        if not tir:
            branches.append(((n1 * dx + (n1 * cos_i - cos_t) * nx, n1 * dy + (n1 * cos_i - cos_t) * ny),
                             (-nx, -ny), (1 - r_s) * tis_t, (1 - r_p) * tis_t, n_t))
        for spec, side, share_s, share_p, medium in branches:
            if share_s + share_p <= 0.0:
                continue
            sx, sy = _unit(*spec)
            beta0 = sx * tx + sy * ty
            for beta, w in self.cells(beta0):
                c = math.sqrt(max(0.0, 1.0 - beta * beta))
                d = (beta * tx + c * side[0], beta * ty + c * side[1])
                out = _ray((px, py), d, bs * share_s * w, bp * share_p * w, ray, medium, "scatter")
                if out.brightness_s + out.brightness_p > threshold:
                    fans.append(out)
        return glass._with_extra_rays(result, ray, fans)

    def profile_scatter(self) -> dict:
        """The face's ``scatter`` entry in a profile (`C-PROFILE-01`): the bridge's Harvey-Shack lobe."""
        return {"model": "harvey", "sigma_angstrom": float(self.sigma_angstrom), "l": float(self.l),
                "s": float(self.s)}


def _fan_cells(count: int) -> List[Tuple[float, float, float]]:
    """Equal-angle cells over (-90, 90) degrees from a normal: (lower, upper, centre) in radians."""
    edges = [-0.5 * math.pi + math.pi * j / count for j in range(count + 1)]
    return [(a, b, 0.5 * (a + b)) for a, b in zip(edges[:-1], edges[1:])]


class _DiffuseFinish:
    """What a diffuser's 2D answer shares: ``fraction`` of each hit leaves as a fan, the rest as a polished face.

    The fan replaces Fresnel for the light it carries, as Optiland's ``scatter_fraction`` routes a ray through
    the BSDF instead of refracting it: ``1 - transmissive_fraction`` of it on the incident side, the rest on
    the far side, each side's share over ``cells`` equal angles by the subclass's ``weights``.
    """

    fraction: float
    transmissive_fraction: float
    cells: int

    def _check(self) -> None:
        if not 0.0 <= self.fraction <= 1.0:
            raise ManufacturingError(f"the scattered fraction is in [0, 1], got {self.fraction!r}")
        if not 0.0 <= self.transmissive_fraction <= 1.0:
            raise ManufacturingError(f"the transmissive fraction is in [0, 1], got {self.transmissive_fraction!r}")
        if self.cells < 2:
            raise ManufacturingError(f"at least 2 cells a side, got {self.cells!r}")

    def weights(self, cos_i: float) -> List[Tuple[float, float]]:  # pragma: no cover - abstract
        raise NotImplementedError

    def scatter(self, glass: Any, ray: Any, ray_index: int, incident_point: Any, normal: Any, n1: float,
                surface_merging_objs: Any, verbose: int = 0) -> Optional[dict]:
        """The face's answer (the glass's on_ray_incident): a polished face's, scaled by 1 - fraction, plus fans."""
        px, py = _xy(incident_point)
        nx, ny = _unit(*_xy(normal))
        p1, p2 = _xy(ray.p1), _xy(ray.p2)
        dx, dy = _unit(p2[0] - p1[0], p2[1] - p1[1])
        cos_i = -(nx * dx + ny * dy)
        if cos_i < 0:                                     # the normal towards the incident side
            nx, ny, cos_i = -nx, -ny, -cos_i
        n_i = getattr(ray, "medium_index", 1.0)
        n_t = n_i / n1
        bs, bp = ray.brightness_s, ray.brightness_p
        keep = 1.0 - self.fraction
        result = glass.refract(ray, ray_index, incident_point, normal, n1, surface_merging_objs,
                               getattr(ray, "body_merging_obj", None), verbose=verbose)
        if result is None:
            ray.brightness_s *= keep
            ray.brightness_p *= keep
        else:
            for r in result.get("newRays", []):
                r.brightness_s *= keep
                r.brightness_p *= keep
        if self.fraction <= 0.0:
            return result
        tx, ty = -ny, nx                                   # along the face
        threshold = glass.scene.get_min_brightness_threshold()
        fans = []
        for side, share, medium in (((nx, ny), 1.0 - self.transmissive_fraction, n_i),
                                    ((-nx, -ny), self.transmissive_fraction, n_t)):
            if share <= 0.0:
                continue
            for theta, w in self.weights(cos_i):
                d = (math.sin(theta) * tx + math.cos(theta) * side[0],
                     math.sin(theta) * ty + math.cos(theta) * side[1])
                k = self.fraction * share * w
                out = _ray((px, py), d, bs * k, bp * k, ray, medium, "scatter")
                if out.brightness_s + out.brightness_p > threshold:
                    fans.append(out)
        return glass._with_extra_rays(result, ray, fans)


@dataclass(frozen=True)
class LambertianFinish(_DiffuseFinish):
    """A frosted (diffusing) face: ``fraction`` of the light that meets it leaves in a lambertian lobe.

    In the section the lobe's intensity goes as cos θ from the normal, the 2D lambertian (a 3D lambertian
    face's radiant intensity in any plane through its normal); each cell carries its integral, (sin b - sin a) / 2.
    The bridge builds the same face as Optiland's ``LambertianBSDF`` with this ``scatter_fraction`` and
    ``transmissive_fraction`` (`C-BRIDGE-24`).

    Attributes:
        fraction: The share of each hit that scatters (Optiland's ``scatter_fraction``).
        transmissive_fraction: The share of the scattered light sent to the far side (a ground diffuser's
            forward half; 0 a diffuse reflector).
        cells: The fan's rays on each side.
    """

    fraction: float
    transmissive_fraction: float = 0.5
    cells: int = 18

    def __post_init__(self) -> None:
        self._check()

    def weights(self, cos_i: float) -> List[Tuple[float, float]]:
        """(θ from the normal, share) per cell, shares summing to 1; the same at every incidence."""
        return [(c, 0.5 * (math.sin(b) - math.sin(a))) for a, b, c in _fan_cells(self.cells)]

    def profile_scatter(self) -> dict:
        """The face's ``scatter`` entry in a profile (`C-PROFILE-01`)."""
        return {"model": "lambertian", "fraction": float(self.fraction),
                "transmissive_fraction": float(self.transmissive_fraction)}


@dataclass(frozen=True)
class TabulatedFinish(_DiffuseFinish):
    """A face with a measured BSDF, as Optiland's ``TabulatedBSDF`` reads it: a CSV of theta_i [deg],
    theta_s [deg], bsdf [1/sr], on a full grid, azimuthally symmetric, θ_s from whichever normal the
    scattered ray leaves by.

    In the section a cell's share is the integral of bsdf(θ_i, |θ|) cos θ over it, normalised over the
    side [assumed: the plane through the normal cuts an azimuthally symmetric lobe; a 2D section cannot hold
    its 3D normalisation, so the table gives the fan's shape and ``fraction`` its power, as for a
    `HarveyFinish`]. Read once, when the finish is made.

    Attributes:
        path: The table's file. A relative path is relative to the working folder here and to the profile's
            folder in the bridge.
        fraction, transmissive_fraction, cells: As for `LambertianFinish`.
    """

    path: str
    fraction: float
    transmissive_fraction: float = 0.5
    cells: int = 18

    def __post_init__(self) -> None:
        self._check()
        import numpy as np  # noqa: PLC0415

        data = np.loadtxt(str(self.path), delimiter=",", comments="#", ndmin=2)
        if data.shape[1] != 3:
            raise ManufacturingError(f"a BSDF table has three columns (theta_i, theta_s, bsdf); "
                                     f"{self.path} has {data.shape[1]}")
        ti, ts = np.unique(data[:, 0]), np.unique(data[:, 1])
        if len(ti) * len(ts) != len(data):
            raise ManufacturingError(f"{self.path}: the table is not a full theta_i x theta_s grid")
        order = np.lexsort((data[:, 1], data[:, 0]))
        object.__setattr__(self, "_grid", (ti, ts, data[order, 2].reshape(len(ti), len(ts))))

    def bsdf(self, theta_i_deg: float, theta_s_deg: float) -> float:
        """The table's value, bilinear in its grid, 0 outside it (as Optiland's interpolator)."""
        import numpy as np  # noqa: PLC0415

        ti, ts, grid = self._grid
        if not (ti[0] <= theta_i_deg <= ti[-1] and ts[0] <= theta_s_deg <= ts[-1]):
            return 0.0
        row = np.array([np.interp(theta_s_deg, ts, grid[k]) for k in range(len(ti))])
        return float(np.interp(theta_i_deg, ti, row)) if len(ti) > 1 else float(row[0])

    def weights(self, cos_i: float) -> List[Tuple[float, float]]:
        """(θ from the normal, share) per cell at this incidence, summing to 1 (all zero: an even fan)."""
        theta_i = math.degrees(math.acos(max(-1.0, min(1.0, cos_i))))
        out = []
        for a, b, c in _fan_cells(self.cells):
            m = 8
            xs = [a + (b - a) * (j + 0.5) / m for j in range(m)]
            out.append((c, sum(self.bsdf(theta_i, abs(math.degrees(x))) * math.cos(x) for x in xs) * (b - a) / m))
        total = sum(w for _, w in out)
        if total <= 0.0:
            return [(c, 1.0 / len(out)) for c, _ in out]
        return [(c, w / total) for c, w in out]

    def profile_scatter(self) -> dict:
        """The face's ``scatter`` entry in a profile (`C-PROFILE-01`)."""
        return {"model": "tabulated", "path": str(self.path), "fraction": float(self.fraction),
                "transmissive_fraction": float(self.transmissive_fraction)}


@dataclass(frozen=True)
class BulkHaze:
    """Haze in a glass's bulk: a uniform volume scatter re-emitted as an even fan [assumed].

    Attributes:
        haze: The haze H, a fraction (Table 4.1's 1-2 % for PMMA is 0.01-0.02).
        thickness: The thickness H was measured at, in scene units (3.2 mm by default [assumed]).
        rays: The fan's rays, at equal angles all round.
    """

    haze: float
    thickness: float = HAZE_TEST_THICKNESS_MM.value
    rays: int = 12

    def __post_init__(self) -> None:
        if not 0.0 <= self.haze < 1.0:
            raise ManufacturingError(f"the haze is a fraction in [0, 1), got {self.haze!r}")
        if not self.thickness > 0:
            raise ManufacturingError(f"the test thickness is positive, got {self.thickness!r}")
        if self.rays < 1:
            raise ManufacturingError(f"at least one ray, got {self.rays!r}")

    @property
    def mu(self) -> float:
        """The scatter coefficient, per scene unit: -ln(1 - H) / t0."""
        return -math.log(1.0 - self.haze) / self.thickness

    def emit(self, glass: Any, ray: Any, incident_point: Any) -> List[Any]:
        """A segment ending on the boundary from inside: the ray keeps exp(-μ L); the fan from its midpoint."""
        p1, q = _xy(ray.p1), _xy(incident_point)
        length = math.dist(p1, q)
        lost = 1.0 - math.exp(-self.mu * length)
        if lost <= 0.0:
            return []
        bs, bp = ray.brightness_s * lost / self.rays, ray.brightness_p * lost / self.rays
        ray.brightness_s *= 1.0 - lost
        ray.brightness_p *= 1.0 - lost
        mid = (0.5 * (p1[0] + q[0]), 0.5 * (p1[1] + q[1]))
        base = math.atan2(q[1] - p1[1], q[0] - p1[0])
        medium = getattr(ray, "medium_index", 1.0)
        threshold = glass.scene.get_min_brightness_threshold()
        if bs + bp <= threshold:
            return []
        return [_ray(mid, (math.cos(base + 2 * math.pi * (j + 0.5) / self.rays),
                           math.sin(base + 2 * math.pi * (j + 0.5) / self.rays)), bs, bp, ray, medium, "haze")
                for j in range(self.rays)]


__all__ = ["BulkHaze", "HAZE_TEST_THICKNESS_MM", "HarveyFinish", "LambertianFinish", "TabulatedFinish"]
