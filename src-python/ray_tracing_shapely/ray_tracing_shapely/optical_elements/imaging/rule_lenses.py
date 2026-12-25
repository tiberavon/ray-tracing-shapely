"""
Python-specific module: rule_lenses -- lenses whose every curvature follows a surface rule, and a search over them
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
Lenses of surface rules, enumerated (Shafer, "Simple method for designing
lenses", 1980)
===============================================================================
Every glass surface follows one of two rules, so no curvature is ever a
variable:

- **C**, concentric about the chief ray: the surface's centre where the chief
  ray crosses the axis (its refraction invariant Ā = 0), c = -ū/ȳ. It adds no
  coma, astigmatism or distortion.
- **A**, aplanatic for the marginal ray: u/n the same on both sides,
  c = -(n + n')u/(n y). It adds no spherical aberration, coma or astigmatism.

Each element is two letters (CC, CA, AC, AA) and the stop (S) sits in any air
space, in front of the first element and behind the last included: for N
elements 3·4^(N-1)·(N+1) layouts, a first element AA left out (an A surface in
collimated light is flat, so it would be a window). `layouts(n)` lists them,
`parse_layout` reads one ("CC S AC AA").

A layout and its distances (each glass's thickness, each air space between
two of its tokens) and model indices make one lens (`rule_lens`): the
curvatures follow the paraxial rays, then the lens is scaled to the focal
length. A rule before the stop needs the chief ray, traced back from the
stop; an A rule needs the marginal ray, traced forward from the object; so
the curvatures in front of the stop are solved together (`rule_curvatures`),
and those behind it follow one by one.

`optimise_layout` varies only the distances (by their logarithms) and the
indices (bounded, 1.45 to 1.80 by default): the best of many seeded random
draws start damped least squares (Marquardt's multiplicative damping,
`least_squares.damped_step`). The merit is the real rays' RMS spot about
each field's centroid at the one best focus, over the fields 0, 0.7 and 1 of
the half field (`spot`: a numpy trace through spheres, equal-area rings of
the pupil), and the limits are penalties in mm: distortion, length, back
focus, centre and edge thickness, air on the axis and at the rims. `search`
runs it over layouts and ranks them; `rule_search` sends them as a sweep.

numpy only: one index per glass, one colour; catalogue glass comes after (the
bridge's `choose_glass`).
===============================================================================
"""

from __future__ import annotations

import itertools
import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from .least_squares import damped_step
from .prescription import LensPrescription, Medium, PrescriptionSurface
from .ray_measures import equal_area_rings

#: An element's two surfaces, front then back.
CODES = ("CC", "CA", "AC", "AA")
#: The rules, as `steps.RULES` states them.
RULE_LETTERS = ("C", "A")
#: The most elements a layout may have.
MAX_ELEMENTS = 6
#: The fraction of the half field at which the spot is measured.
FIELD_FRACTIONS = (0.0, 0.7, 1.0)
#: Where the spot is measured: one best focus for every field, or each field at its own.
FOCUS = ("common", "each")


class RuleError(ValueError):
    """A layout that cannot be read, or rules that give no lens (no curvature, no positive power, no solution)."""


# --- layouts ----------------------------------------------------------------------------------------------------

def layout_count(elements: int) -> int:
    """The number of layouts of ``elements`` elements: 3·4^(N-1)·(N+1)."""
    n = _elements(elements)
    return 3 * 4 ** (n - 1) * (n + 1)


def _elements(elements: Any) -> int:
    if isinstance(elements, bool) or not isinstance(elements, int) or not 1 <= elements <= MAX_ELEMENTS:
        raise RuleError(f"elements is a whole number from 1 to {MAX_ELEMENTS}, got {elements!r}")
    return elements


def layouts(elements: int) -> List[str]:
    """Every layout of ``elements`` elements: each element one of `CODES`, the first not AA, the stop in each space."""
    n = _elements(elements)
    out = []
    for codes in itertools.product(CODES, repeat=n):
        if codes[0] == "AA":
            continue
        for k in range(n + 1):
            out.append(" ".join(list(codes[:k]) + ["S"] + list(codes[k:])))
    return out


def parse_layout(text: str) -> Tuple[Tuple[str, ...], int]:
    """A layout's element codes and the stop's place (0: in front of the first element; N: behind the last).

    Raises:
        RuleError: not one S, a token that is not one of `CODES`, no element, or too many.
    """
    if not isinstance(text, str):
        raise RuleError(f"a layout is text such as 'CC S AC AA', got {text!r}")
    tokens = text.upper().split()
    if tokens.count("S") != 1:
        raise RuleError(f"a layout has one stop S: {text!r}")
    bad = [t for t in tokens if t != "S" and t not in CODES]
    if bad:
        raise RuleError(f"each element is one of {', '.join(CODES)}: {', '.join(bad)} in {text!r}")
    codes = tuple(t for t in tokens if t != "S")
    _elements(len(codes))
    return codes, tokens.index("S")


def distance_names(text: str) -> List[str]:
    """What each distance of a layout is, in order: each glass's thickness, then each air space between tokens."""
    codes, stop = parse_layout(text)
    tokens = [f"E{i + 1}" for i in range(len(codes))]
    tokens.insert(stop, "S")
    return [f"glass E{i + 1}" for i in range(len(codes))] + [f"air {a}-{b}" for a, b in zip(tokens, tokens[1:])]


# --- the surfaces of a layout -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Layout:
    rules: Tuple[str, ...]          # per surface: "S", "C" or "A"
    n_after: Tuple[float, ...]      # index after each surface
    thickness: Tuple[float, ...]    # after each surface (the last: 0, the image distance comes later)
    stop: int                       # the stop's surface, from 0


def _surfaces(text: str, distances: Sequence[float], indices: Sequence[float]) -> _Layout:
    codes, stop = parse_layout(text)
    n = len(codes)
    d = [float(x) for x in distances]
    ix = [float(x) for x in indices]
    if len(d) != 2 * n:
        raise RuleError(f"{text!r}: {2 * n} distances ({', '.join(distance_names(text))}), got {len(d)}")
    if len(ix) != n:
        raise RuleError(f"{text!r}: one index per element ({n}), got {len(ix)}")
    if any(not math.isfinite(x) or x <= 0.0 for x in d):
        raise RuleError(f"every distance is positive, mm: {d}")
    if any(not math.isfinite(x) or x <= 1.0 for x in ix):
        raise RuleError(f"every index is above 1: {ix}")
    glass, air = d[:n], d[n:]
    rules: List[str] = []
    n_after: List[float] = []
    thickness: List[float] = []
    tokens: List[Any] = list(range(n))
    tokens.insert(stop, "S")
    for k, tok in enumerate(tokens):
        gap = air[k] if k < len(tokens) - 1 else 0.0
        if tok == "S":
            rules.append("S")
            n_after.append(1.0)
            thickness.append(gap)
        else:
            rules += [codes[tok][0], codes[tok][1]]
            n_after += [ix[tok], 1.0]
            thickness += [glass[tok], gap]
    return _Layout(tuple(rules), tuple(n_after), tuple(thickness), rules.index("S"))


def _n_before(lay: _Layout) -> List[float]:
    return [1.0] + list(lay.n_after[:-1])


def _sweep(lay: _Layout, c: np.ndarray, front: int) -> Tuple[np.ndarray, Tuple[float, float, float, float]]:
    """The rule curvatures of the surfaces in front of the stop from ``c``, and both rays at the stop."""
    nb, na, t = _n_before(lay), lay.n_after, lay.thickness
    new = c.copy()
    y, u = 1.0, 0.0                                   # the marginal ray, forward from the object
    for j in range(front):
        if lay.rules[j] == "A":
            if y == 0.0 or nb[j] == na[j]:
                raise RuleError(f"surface {j + 1}: an A surface where the marginal ray meets the axis")
            new[j] = -u * (nb[j] + na[j]) / (nb[j] * y)
        u = (nb[j] * u - y * c[j] * (na[j] - nb[j])) / na[j]
        y = y + t[j] * u
    yb, ub = 0.0, 1.0                                 # the chief ray, back from the stop's centre
    for j in range(front - 1, -1, -1):
        yb = yb - t[j] * ub                            # at surface j, slope ub after it
        if lay.rules[j] == "C":
            if yb == 0.0:
                raise RuleError(f"surface {j + 1}: a C surface where the chief ray meets the axis")
            new[j] = -ub / yb
        ub = (na[j] * ub + yb * c[j] * (na[j] - nb[j])) / nb[j]
    return new, (y, u, 0.0, 1.0)


def rule_curvatures(text: str, distances: Sequence[float], indices: Sequence[float]) -> List[float]:
    """The curvature of each surface of a layout (the stop's 0), each by its rule; the marginal ray enters at height 1.

    The rules in front of the stop are solved together (a sweep, then Newton's method); behind it each follows from
    the rays reaching it. The curvatures scale as 1/distance, so the scale of the distances is free.

    Raises:
        RuleError: a C surface where the chief ray meets the axis, an A surface where the marginal ray does, or rules
            in front of the stop with no solution.
    """
    lay = _surfaces(text, distances, indices)
    m = len(lay.rules)
    c = np.zeros(m)
    front = lay.stop
    if front:
        for _ in range(3):
            c, _ = _sweep(lay, c, front)
        for _ in range(60):
            g0 = _sweep(lay, c, front)[0][:front] - c[:front]
            scale = max(1e-300, float(np.max(np.abs(c[:front]))))
            if float(np.max(np.abs(g0))) <= 1e-14 * scale:
                break
            J = np.empty((front, front))
            for k in range(front):
                h = 1e-7 * max(abs(c[k]), scale)
                cp = c.copy()
                cp[k] += h
                J[:, k] = (_sweep(lay, cp, front)[0][:front] - cp[:front] - g0) / h
            try:
                dx = np.linalg.solve(J, -g0)
            except np.linalg.LinAlgError:
                raise RuleError(f"{text!r}: the rules in front of the stop have no solution") from None
            c[:front] = c[:front] + dx
            if not np.all(np.isfinite(c)):
                raise RuleError(f"{text!r}: the rules in front of the stop have no solution")
        else:
            raise RuleError(f"{text!r}: the rules in front of the stop did not settle")
        c, (y, u, yb, ub) = _sweep(lay, c, front)
        g = c[:front] - _sweep(lay, c, front)[0][:front]
        if float(np.max(np.abs(g))) > 1e-9 * max(1e-300, float(np.max(np.abs(c[:front])))):
            raise RuleError(f"{text!r}: the rules in front of the stop did not settle")
    else:
        y, u, yb, ub = 1.0, 0.0, 0.0, 1.0
    nb, na, t = _n_before(lay), lay.n_after, lay.thickness
    for j in range(front, m):                        # the stop, then every surface behind it in turn
        rule = lay.rules[j]
        if rule == "C":
            if yb == 0.0:
                raise RuleError(f"surface {j + 1}: a C surface where the chief ray meets the axis")
            c[j] = -ub / yb
        elif rule == "A":
            if y == 0.0 or nb[j] == na[j]:
                raise RuleError(f"surface {j + 1}: an A surface where the marginal ray meets the axis")
            c[j] = -u * (nb[j] + na[j]) / (nb[j] * y)
        u = (nb[j] * u - y * c[j] * (na[j] - nb[j])) / na[j]
        ub = (nb[j] * ub - yb * c[j] * (na[j] - nb[j])) / na[j]
        y, yb = y + t[j] * u, yb + t[j] * ub
    return [float(x) for x in c]


# --- one lens ---------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class RuleTarget:
    """What a rule lens is made for, and its limits (lengths in mm; None: the default in focal lengths).

    ``focus``: the spot measured at one best focus for every field ("common", an image plane) or each field at its
    own ("each").

    Defaults: length (first surface to image) at most 2 f, back focus at least 0.1 f, centre thickness at least
    0.01 f, edge thickness 0.005 f, air on the axis and at the rims 0.005 f, distortion at most 1 %, model indices
    1.45 to 1.80.
    """

    focal_length: float
    f_number: float
    field_angle_deg: float
    primary_um: float = 0.5876
    max_distortion_percent: float = 1.0
    max_length: Optional[float] = None
    min_back_focus: Optional[float] = None
    min_center: Optional[float] = None
    min_edge: Optional[float] = None
    min_air: Optional[float] = None
    index_range: Tuple[float, float] = (1.45, 1.80)
    focus: str = "common"

    def __post_init__(self) -> None:
        for name in ("focal_length", "f_number", "primary_um"):
            v = getattr(self, name)
            if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0.0):
                raise RuleError(f"{name} is positive, got {v!r}")
        if not 0.0 <= float(self.field_angle_deg) < 60.0:
            raise RuleError(f"field_angle_deg is from 0 to 60, got {self.field_angle_deg!r}")
        lo, hi = self.index_range
        if not 1.0 < lo < hi:
            raise RuleError(f"index_range is (low, high) above 1, got {self.index_range!r}")
        if self.focus not in FOCUS:
            raise RuleError(f"focus is one of {', '.join(FOCUS)}, got {self.focus!r}")

    def limit(self, name: str) -> float:
        """A limit in mm, its default scaled to the focal length."""
        default = {"max_length": 2.0, "min_back_focus": 0.1, "min_center": 0.01, "min_edge": 0.005, "min_air": 0.005}
        v = getattr(self, name)
        return float(v) if v is not None else default[name] * float(self.focal_length)

    @property
    def epd(self) -> float:
        return float(self.focal_length) / float(self.f_number)

    def to_dict(self) -> Dict[str, Any]:
        return {"focal_length": self.focal_length, "f_number": self.f_number, "field_angle_deg": self.field_angle_deg,
                "primary_um": self.primary_um, "max_distortion_percent": self.max_distortion_percent,
                **{k: self.limit(k) for k in ("max_length", "min_back_focus", "min_center", "min_edge", "min_air")},
                "index_range": list(self.index_range), "focus": self.focus}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RuleTarget":
        kw = dict(d)
        if "index_range" in kw:
            kw["index_range"] = tuple(kw["index_range"])
        return cls(**kw)


@dataclass(frozen=True)
class _Built:
    curvatures: Tuple[float, ...]   # per surface, mm^-1, at the focal length asked
    thickness: Tuple[float, ...]    # per surface, the last one the image distance
    n_after: Tuple[float, ...]
    stop: int                       # from 0
    entrance_pupil: float           # the entrance pupil's place from the first surface, mm
    paraxial_height: float          # the chief ray's paraxial image height at the full field, mm
    scale: float


def _build(text: str, distances: Sequence[float], indices: Sequence[float], target: RuleTarget) -> _Built:
    lay = _surfaces(text, distances, indices)
    c = np.array(rule_curvatures(text, distances, indices))
    nb, na, t = _n_before(lay), lay.n_after, list(lay.thickness)
    y, u = 1.0, 0.0
    for j in range(len(c)):
        u = (nb[j] * u - y * c[j] * (na[j] - nb[j])) / na[j]
        y = y + t[j] * u if j < len(c) - 1 else y
    if not u < 0.0:
        raise RuleError(f"{text!r}: the rules give no positive power")
    f0, bfd = -1.0 / u, -y / u
    s = float(target.focal_length) / f0
    t[-1] = bfd
    # the chief ray at the stop (height 0, slope 1), traced back to object space for the entrance pupil
    yb, ub = 0.0, 1.0
    for j in range(lay.stop - 1, -1, -1):
        yb = yb - t[j] * ub
        ub = (na[j] * ub + yb * c[j] * (na[j] - nb[j])) / nb[j]
    z_first = yb                                     # the chief ray at surface 1 has height yb, slope ub
    ep = -z_first / ub                               # where it meets the axis, from surface 1
    return _Built(tuple(float(x) / s for x in c), tuple(float(x) * s for x in t), tuple(na), lay.stop, ep * s,
                  float(target.focal_length) * math.tan(math.radians(float(target.field_angle_deg))), s)


def rule_lens(text: str, distances: Sequence[float], indices: Sequence[float], target: RuleTarget, *,
              field_angles_deg: Optional[Sequence[float]] = None, name: str = "") -> LensPrescription:
    """The lens of a layout as a record: each curvature by its rule, scaled to the focal length, the image at focus.

    Each glass is a model index alone (one colour); the stop is a plane surface of its own.
    """
    b = _build(text, distances, indices, target)
    surfaces = []
    for c, t, n in zip(b.curvatures, b.thickness, b.n_after):
        surfaces.append(PrescriptionSurface(radius=math.inf if c == 0.0 else 1.0 / c, thickness=t,
                                            medium=None if n == 1.0 else Medium(n=n)))
    w = float(target.field_angle_deg)
    angles = tuple(field_angles_deg) if field_angles_deg is not None else tuple(f * w for f in FIELD_FRACTIONS)
    return LensPrescription(surfaces=tuple(surfaces), stop=b.stop + 1, aperture=("epd", target.epd),
                            wavelengths_um=(float(target.primary_um),), primary_um=float(target.primary_um),
                            field_angles_deg=angles, name=name or f"rule lens {text}")


# --- real rays through spheres ----------------------------------------------------------------------------------

def pupil_grid(rings: int = 4) -> np.ndarray:
    """Points in the unit pupil, each standing for the same area (`ray_measures.equal_area_rings`), as (x, y) rows."""
    x, y = equal_area_rings(rings)
    return np.column_stack([x, y])


def trace_spheres(curvatures: Sequence[float], thicknesses: Sequence[float], indices_after: Sequence[float],
                  start: np.ndarray, direction: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Real rays through spherical surfaces, the first vertex at z = 0, each later one its thickness on.

    Args:
        start: (k, 3) points on the rays in object space (index 1); direction: (k, 3) unit directions.

    Returns:
        The points at the image plane (after the last thickness), the directions there, the largest height on each
        surface (over rays that pass) and which rays pass (a ray that misses a sphere or is reflected totally fails).
    """
    with np.errstate(all="ignore"):
        return _trace(curvatures, thicknesses, indices_after, start, direction)


def _trace(curvatures: Sequence[float], thicknesses: Sequence[float], indices_after: Sequence[float],
           start: np.ndarray, direction: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    p = np.array(start, dtype=float)
    d = np.array(direction, dtype=float)
    ok = np.ones(len(p), dtype=bool)
    n = 1.0
    z0 = 0.0
    heights = []
    for c, t, n2 in zip(curvatures, thicknesses, indices_after):
        s = (z0 - p[:, 2]) / d[:, 2]                  # to the vertex plane
        q = p + s[:, None] * d
        x, y = q[:, 0], q[:, 1]
        H = c * (x * x + y * y)
        B = d[:, 2] - c * (x * d[:, 0] + y * d[:, 1])
        disc = B * B - c * H
        ok &= disc >= 0.0
        root = np.sqrt(np.where(disc > 0.0, disc, 0.0))
        delta = H / np.where(B + root != 0.0, B + root, 1e-300)
        q = q + delta[:, None] * d
        heights.append(float(np.max(np.hypot(q[ok, 0], q[ok, 1]))) if ok.any() else 0.0)
        normal = np.stack([-c * q[:, 0], -c * q[:, 1], 1.0 - c * (q[:, 2] - z0)], axis=1)
        cos_i = np.sum(d * normal, axis=1)
        mu = n / n2
        k = 1.0 - mu * mu * (1.0 - cos_i * cos_i)
        ok &= k >= 0.0
        cos_t = np.sqrt(np.where(k > 0.0, k, 0.0))
        d = mu * d + (cos_t - mu * cos_i)[:, None] * normal
        p, n = q, n2
        z0 += t
    s = (z0 - p[:, 2]) / d[:, 2]
    out = p + s[:, None] * d
    ok &= np.all(np.isfinite(out), axis=1) & (d[:, 2] > 0.0)
    return out, d, np.array(heights), ok


@dataclass
class Spot:
    """A rule lens's real-ray spot at its best focus: per field, and what its limits need."""

    rms_mm: Tuple[float, ...]                # per field, about the centroid
    focus_shift: Tuple[float, ...]           # mm from the paraxial focus, along the axis, per field
    residuals: np.ndarray                    # each ray's offset over √(rays), so their squares sum to Σ rms²
    heights: np.ndarray                      # largest ray height per surface
    distortion_percent: float
    passed: bool


def _spot_of(b: _Built, target: RuleTarget, rings: int) -> Spot:
    grid = pupil_grid(rings) * (0.5 * target.epd)
    w = math.radians(float(target.field_angle_deg))
    starts, dirs, owner = [], [], []
    for i, f in enumerate(FIELD_FRACTIONS):
        a = f * w
        k = np.array([0.0, math.sin(a), math.cos(a)])
        p = np.column_stack([grid[:, 0], grid[:, 1], np.full(len(grid), b.entrance_pupil)])
        starts.append(p)
        dirs.append(np.tile(k, (len(grid), 1)))
        owner += [i] * len(grid)
    rim = 0.5 * target.epd * np.array([(math.sin(a), math.cos(a)) for a in np.linspace(0.0, 2.0 * math.pi, 12,
                                                                                         endpoint=False)])
    for f in FIELD_FRACTIONS:                         # the pupil's rim: traced for the edges, not in the spot
        a = f * w
        starts.append(np.column_stack([rim[:, 0], rim[:, 1], np.full(len(rim), b.entrance_pupil)]))
        dirs.append(np.tile([0.0, math.sin(a), math.cos(a)], (len(rim), 1)))
        owner += [-2] * len(rim)
    starts.append(np.array([[0.0, 0.0, b.entrance_pupil]]))          # the chief ray at the full field
    dirs.append(np.array([[0.0, math.sin(w), math.cos(w)]]))
    owner.append(-1)
    pts, d, heights, ok = trace_spheres(b.curvatures, b.thickness, b.n_after, np.vstack(starts), np.vstack(dirs))
    owner_a = np.array(owner)
    if not ok.all():
        return Spot(tuple([math.inf] * len(FIELD_FRACTIONS)), (0.0,) * len(FIELD_FRACTIONS), np.zeros(0), heights,
                    math.inf, False)
    a_parts, b_parts = [], []
    for i in range(len(FIELD_FRACTIONS)):
        sel = owner_a == i
        xy = pts[sel, :2]
        slope = d[sel, :2] / d[sel, 2:3]
        sq = math.sqrt(sel.sum())
        a_parts.append((xy - xy.mean(axis=0)) / sq)
        b_parts.append((slope - slope.mean(axis=0)) / sq)

    def best(A: np.ndarray, Bm: np.ndarray) -> float:
        bb = float(np.sum(Bm * Bm))
        return -float(np.sum(A * Bm)) / bb if bb > 0.0 else 0.0

    if target.focus == "common":
        dz = best(np.vstack(a_parts), np.vstack(b_parts))
        shifts = [dz] * len(a_parts)
    else:
        shifts = [best(a, bm) for a, bm in zip(a_parts, b_parts)]
    parts = [a + z * bm for a, bm, z in zip(a_parts, b_parts, shifts)]
    res = np.vstack(parts)
    rms = [float(math.sqrt(np.sum(p ** 2))) for p in parts]
    y_real = float(pts[-1, 1])
    dist = 100.0 * (y_real - b.paraxial_height) / b.paraxial_height if b.paraxial_height else 0.0
    return Spot(tuple(rms), tuple(shifts), res.ravel(), heights, dist, True)


def spot(text: str, distances: Sequence[float], indices: Sequence[float], target: RuleTarget, *,
         rings: int = 6) -> Spot:
    """The rule lens's real-ray RMS spot per field (0, 0.7, 1 of the half field) at its best focus.

    ``rings``: the pupil's equal-area rings (2·rings² rays a field); the rim is traced besides, for the edges, and a
    ray that fails there fails the lens. The focus is `RuleTarget.focus`.
    """
    return _spot_of(_build(text, distances, indices, target), target, rings)


# --- the limits -------------------------------------------------------------------------------------------------

def _sag(c: float, h: float) -> float:
    x = c * h
    return c * h * h / (1.0 + math.sqrt(max(0.0, 1.0 - x * x)))


def limit_misses(b: _Built, s: Spot, target: RuleTarget) -> Dict[str, float]:
    """By how much (mm) each limit is missed; 0 when it holds.

    The length is from the first surface (the stop, when it leads) to the image; an edge is a glass's thickness at the
    larger of its faces' ray heights, an air space's at the smaller; distortion's miss is the image height's beyond
    the limit.
    """
    f = float(target.focal_length)
    miss: Dict[str, float] = {}
    length = float(sum(b.thickness))
    miss["length"] = max(0.0, length - target.limit("max_length"))
    miss["back_focus"] = max(0.0, target.limit("min_back_focus") - b.thickness[-1])
    ytan = b.paraxial_height
    miss["distortion"] = (max(0.0, (abs(s.distortion_percent) - target.max_distortion_percent) / 100.0 * ytan)
                          if math.isfinite(s.distortion_percent) else f)
    c, t, na, h = b.curvatures, b.thickness, b.n_after, s.heights
    centre = edge = air = 0.0
    for j in range(len(c) - 1):
        n_after = na[j]
        rim = max(h[j], h[j + 1]) if n_after != 1.0 else min(h[j], h[j + 1])
        gap = t[j] + _sag(c[j + 1], rim) - _sag(c[j], rim)
        if n_after != 1.0:
            centre += max(0.0, target.limit("min_center") - t[j])
            edge += max(0.0, target.limit("min_edge") - gap)
        else:
            air += max(0.0, target.limit("min_air") - t[j]) + max(0.0, target.limit("min_air") - gap)
    miss["centre"], miss["edge"], miss["air"] = centre, edge, air
    return {k: float(v) for k, v in miss.items()}


# --- optimising one layout --------------------------------------------------------------------------------------

@dataclass
class RuleDesign:
    """The best lens found for one layout, its spot, its limits and how it was found."""

    layout: str
    target: RuleTarget
    distances: Tuple[float, ...]             # mm, at the focal length asked
    indices: Tuple[float, ...]
    rms_um: Tuple[float, ...]                # per field (0, 0.7, 1)
    misses: Dict[str, float]
    distortion_percent: float
    evaluations: int
    starts: int
    seconds: float
    failed_starts: int = 0
    notes: List[str] = field(default_factory=list)
    rms_optimised_um: Tuple[float, ...] = ()     # per field, on the pupil sampling the optimisation used

    @property
    def mean_rms_um(self) -> float:
        return float(np.mean(self.rms_um))

    @property
    def merit_um(self) -> float:
        """√Σ rms²: what the optimisation lowered."""
        return float(math.sqrt(sum(r * r for r in self.rms_um)))

    @property
    def feasible(self) -> bool:
        """Every limit held to 1 µm."""
        return all(v <= 1e-3 for v in self.misses.values()) and all(math.isfinite(r) for r in self.rms_um)

    def lens(self, name: str = "") -> LensPrescription:
        return rule_lens(self.layout, self.distances, self.indices, self.target, name=name)

    def to_dict(self) -> Dict[str, Any]:
        return {"layout": self.layout, "target": self.target.to_dict(), "distances": list(self.distances),
                "distance_names": distance_names(self.layout), "indices": list(self.indices),
                "rms_um": list(self.rms_um), "mean_rms_um": self.mean_rms_um, "merit_um": self.merit_um,
                "misses": dict(self.misses), "feasible": self.feasible,
                "distortion_percent": self.distortion_percent, "evaluations": self.evaluations,
                "starts": self.starts, "failed_starts": self.failed_starts, "seconds": self.seconds,
                "notes": list(self.notes), "rms_optimised_um": list(self.rms_optimised_um)}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RuleDesign":
        return cls(d["layout"], RuleTarget.from_dict(d["target"]), tuple(d["distances"]), tuple(d["indices"]),
                   tuple(d["rms_um"]), dict(d["misses"]), d["distortion_percent"], d["evaluations"], d["starts"],
                   d["seconds"], d.get("failed_starts", 0), list(d.get("notes", [])),
                   tuple(d.get("rms_optimised_um", ())))


#: The trial dampings of each step: the diagonal of AᵀA times 1 + p² (Marquardt's, Kidger's multiplicative form).
DAMPINGS = (0.0, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0)


def _descend(residuals: Any, x0: np.ndarray, lo: np.ndarray, hi: np.ndarray, *, maxiter: int, step: float,
             rescale: Any) -> Tuple[np.ndarray, Optional[np.ndarray], int]:
    """Damped least squares on residuals that may be undefined (None: a lens the rules or the rays cannot make).

    As `least_squares.damped_least_squares`, but a derivative whose forward step is undefined takes the backward
    one (and is zero when both are), a trial step that is undefined is passed over, and after each step
    ``rescale(x)`` takes out what the merit does not see (the lens's free scale).
    """
    x = x0.copy()
    r = residuals(x)
    evaluations = 1
    if r is None:
        return x, r, evaluations
    for _ in range(maxiter):
        psi = float(r @ r)
        A = np.zeros((r.size, x.size))
        for j in range(x.size):
            h = step * max(1.0, abs(x[j]))
            for sign in (1.0, -1.0):
                xp = x.copy()
                xp[j] += sign * h
                if not lo[j] <= xp[j] <= hi[j]:
                    continue
                rp = residuals(xp)
                evaluations += 1
                if rp is not None:
                    A[:, j] = sign * (rp - r) / h
                    break
        best = None
        for p in DAMPINGS:
            dx = damped_step(A, r, p, form="multiplicative")
            xn = np.minimum(np.maximum(x + dx, lo), hi)
            rn = residuals(xn)
            evaluations += 1
            if rn is not None and (best is None or float(rn @ rn) < best[0]):
                best = (float(rn @ rn), xn, rn)
        if best is None or best[0] >= psi * (1.0 - 1e-8):
            break
        x, r = best[1], best[2]
        xs = rescale(x)
        if xs is not None:
            rs = residuals(xs)
            evaluations += 1
            if rs is not None:
                x, r = xs, rs
    return x, r, evaluations


def optimise_layout(text: str, target: RuleTarget, *, starts: int = 4, draws: int = 300, seed: int = 0,
                    maxiter: int = 60, rings: int = 6, weight: float = 10.0, rounds: int = 4,
                    fine_rings: int = 40) -> RuleDesign:
    """The best lens of one layout: its distances and indices varied, every curvature by its rule.

    ``draws`` random points (seeded): glass thicknesses 0.005 to 0.15 f and air spaces 0.005 to 0.5 f, each evenly
    in its logarithm, indices evenly within `RuleTarget.index_range`. The ``starts`` with the lowest merit become
    starts of damped least squares (`_descend`), which lowers √Σ rms² (``rings`` of the pupil) plus ``weight``
    times each limit's miss; while a limit is missed the weight grows tenfold, up to ``rounds`` times. The lens
    holding the limits with the lowest merit is kept (or the lowest of all, when none does), and its spot measured
    again on ``fine_rings``.
    """
    codes, _ = parse_layout(text)
    n = len(codes)
    f = float(target.focal_length)
    lo_n, hi_n = target.index_range
    rng = np.random.default_rng(seed)
    t0 = time.perf_counter()
    count = [0]
    w = [weight]
    errors = (RuleError, FloatingPointError, ZeroDivisionError, ValueError)
    # the variables: each distance's logarithm (in focal lengths), then each index
    lo = np.array([math.log(1e-5)] * (2 * n) + [lo_n] * n)
    hi = np.array([math.log(10.0)] * (2 * n) + [hi_n] * n)

    def made(x: np.ndarray) -> Optional[Tuple[_Built, Spot, Dict[str, float]]]:
        try:
            with np.errstate(all="ignore"):
                bl = _build(text, np.exp(x[:2 * n]) * f, x[2 * n:], target)
                sp = _spot_of(bl, target, rings)
        except errors:
            return None
        if not sp.passed:
            return None
        return bl, sp, limit_misses(bl, sp, target)

    def residuals(x: np.ndarray) -> Optional[np.ndarray]:
        count[0] += 1
        got = made(x)
        if got is None:
            return None
        _, sp, m = got
        r = np.concatenate([sp.residuals, w[0] * np.array([m[k] for k in sorted(m)])])
        return r if np.all(np.isfinite(r)) else None

    def rescale(x: np.ndarray) -> Optional[np.ndarray]:
        got = made(x)
        if got is None:
            return None
        xs = x.copy()
        xs[:2 * n] = x[:2 * n] + math.log(got[0].scale)
        return xs if np.all(xs >= lo) and np.all(xs <= hi) else None

    pool = np.column_stack([rng.uniform(math.log(0.005), math.log(0.15), (draws, n)),
                            rng.uniform(math.log(0.005), math.log(0.5), (draws, n)),
                            rng.uniform(lo_n, hi_n, (draws, n))])
    merits = []
    for x in pool:
        r = residuals(x)
        merits.append(float(np.sqrt(r @ r)) if r is not None else math.inf)
    order = sorted(range(draws), key=lambda k: merits[k])
    chosen = [pool[k] for k in order[:max(1, starts)] if math.isfinite(merits[k])]
    failed = max(1, starts) - len(chosen)
    best: Optional[Tuple[Tuple[int, float], np.ndarray]] = None
    for x0 in chosen:
        w[0] = weight
        x = rescale(x0)
        x = x0.copy() if x is None or residuals(x) is None else x
        for _r in range(max(1, rounds)):
            x, _, _ = _descend(residuals, x, lo, hi, maxiter=maxiter, step=1e-6, rescale=rescale)
            got = made(x)
            if got is None or all(v <= 1e-3 for v in got[2].values()):
                break
            w[0] *= 10.0
        got = made(x)
        if got is None:
            failed += 1
            continue
        held = all(v <= 1e-3 for v in got[2].values())
        key = (0 if held else 1, math.sqrt(sum(r * r for r in got[1].rms_mm)))
        if best is None or key < best[0]:
            best = (key, x.copy())
    seconds = time.perf_counter() - t0
    if best is None:
        none = (math.inf,) * len(FIELD_FRACTIONS)
        return RuleDesign(text, target, (), (), none, {"rules": f}, math.inf, count[0], starts, seconds, failed,
                          notes=["no start gave a lens the rules and the rays allow"])
    x = best[1]
    bl = _build(text, np.exp(x[:2 * n]) * f, x[2 * n:], target)
    sp = _spot_of(bl, target, fine_rings)
    m = limit_misses(bl, sp, target)
    return RuleDesign(text, target, _distances_of(bl, n), tuple(float(v) for v in x[2 * n:]),
                      tuple(1000.0 * r for r in sp.rms_mm), m, float(sp.distortion_percent), count[0], starts, seconds,
                      failed, rms_optimised_um=tuple(1000.0 * r for r in _spot_of(bl, target, rings).rms_mm))


def _distances_of(b: _Built, n: int) -> Tuple[float, ...]:
    """A built lens's distances back in the layout's order: each glass's thickness, then each air space."""
    glass, air = [], []
    j = 0
    m = len(b.thickness)
    while j < m:
        if j == b.stop:
            if j < m - 1:
                air.append(b.thickness[j])
            j += 1
        else:
            glass.append(b.thickness[j])
            if j + 1 < m - 1:
                air.append(b.thickness[j + 1])
            j += 2
    return tuple(float(v) for v in glass + air)


def search(target: RuleTarget, elements: Iterable[int] = (1, 2, 3), *, layouts_to_try: Optional[Sequence[str]] = None,
           starts: int = 4, draws: int = 300, seed: int = 0, maxiter: int = 60) -> List[RuleDesign]:
    """Every layout of the given numbers of elements (or ``layouts_to_try``) optimised, best first.

    The lenses that hold every limit come first, each group by its merit (√Σ rms²).
    """
    texts = list(layouts_to_try) if layouts_to_try is not None else [t for n in elements for t in layouts(n)]
    out = [optimise_layout(t, target, starts=starts, draws=draws, seed=seed + k, maxiter=maxiter)
           for k, t in enumerate(texts)]
    return rank(out)


def rank(designs: Sequence[RuleDesign]) -> List[RuleDesign]:
    """Designs best first: those holding every limit, then the rest, each by its merit."""
    return sorted(designs, key=lambda r: (0 if r.feasible else 1, r.merit_um))


__all__ = ["CODES", "FIELD_FRACTIONS", "FOCUS", "MAX_ELEMENTS", "RULE_LETTERS", "RuleDesign", "RuleError", "RuleTarget",
           "Spot", "distance_names", "layout_count", "layouts", "limit_misses", "optimise_layout", "parse_layout",
           "pupil_grid", "rank", "rule_curvatures", "rule_lens", "search", "spot", "trace_spheres"]
