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

Both are deterministic (no random numbers): a trace repeats. Their rays are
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


__all__ = ["BulkHaze", "HAZE_TEST_THICKNESS_MM", "HarveyFinish"]
