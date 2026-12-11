"""
Python-specific module: Köhler view -- a Köhler lens's channels traced, their phase-space cells, and the superposed-patch prediction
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
PYTHON-SPECIFIC MODULE: Köhler view
===============================================================================
The construction side (`optical_elements.prisms.kohler`) solves the channels
of a Köhler lens: a free integrator (`KohlerLens`) or channels put on an
existing lens (`KohlerChannelledLens`). This is the measuring side.

**Which channel a ray used** is read from where it meets the lens, not from
an edge label: each surface is one spline edge through every lenticulation.
`channel_passages` follows each emitted ray through its first entry into the
glass (light reflected back inside a steep lenticulation enters again, and
is not counted twice) to where it leaves and where it crosses the
receiver's line, and names the channel it entered by and left by.

**The report** (`channel_report`): per channel, its three étendues by the
strings (Chaves eq. 12.3-12.5) beside the share of the light it took when
traced, its crosstalk (light entering it that leaves through another
channel) and how much of the light it kept landed on the receiver.

**The phase-space cells** (`channel_cells`, Chaves Fig. 12.17). A channel
takes the cell (integration area x entrance lenticulation) and returns one
whose position is set by the input's angle and whose angle by the input's
position: a quarter turn. On the receiver, the cell's x-extent is the image
of the entrance lenticulation, R1R2, wherever in the integration area the
source is; moving a small source changes only which angles fill it.

**The superposed patches** (`patch_prediction`). In an ideal channel each
lit point of the exit lenticulation sees the whole entrance lenticulation
lit, and so radiates with the source's radiance toward the whole receiver.
On R1R2 a channel's irradiance is then the field of a Lambertian segment,
the lit part of its exit lenticulation, and outside R1R2 it is zero
(Field Theory §3.4):

    E(x) = L* sum_k J_lit(k)(x) . N   on R1R2,   0 outside.

The lit part is the source's image through the entrance lenticulation: each
end of the source mapped by the ray through the middle of the entrance
lenticulation onto the exit one. The ovals image only the emitter's
midpoint exactly, so the prediction is the ideal channel's: it is returned
with the traced irradiance and their difference, never alone, and the
difference is what the lenticulations' aberrations add.

**Where the light appears to come from** (`apparent_origins`, the shell
mixer's check, Chaves Fig. 12.46c). Each ray that leaves the scene is
extended backward onto a line (the emitter's): a shell mixer sends the light
of one point of the emitter out as if from all of it, and a lens that
images its source sends it out as if from that point. The positions, their
powers, and their share, mean and spread over a stretch of the line.

**Two plates** (`plate_passages`, `steering_sweep`). The same passage through
a pair of plates (`kohler_plates`): in by a channel of plate 1, out by a
channel of plate 2, across the gap. `steering_sweep` shifts plate 2 of a
periodic pair under a beam of evenly spread rays (an R2 sequence, not
a random draw, so a sweep repeats exactly) and reads, per shift, the tilt of
the light that kept its channel and the share that crossed to another's,
beside the paraxial arithmetic's: arctan(d / f), and
(c/2 + d/p - 1/2) / c past the clean shift (never below 0).
`rotation_zoom_sweep` turns plate 2 of the 3D pair instead
(`freeform.SeparableKohlerPair`), and reads how wide and how bright the beam is.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

XY = Tuple[float, float]

#: Coordinates are matched between a segment's end and the next one's start to this many decimals.
_KEY_DECIMALS = 9


def _key(p: XY) -> Tuple[float, float]:
    return (round(p[0], _KEY_DECIMALS), round(p[1], _KEY_DECIMALS))


# --- the lens's channels in the scene's frame -------------------------------------------------------

@dataclass(frozen=True)
class _Channel:
    k: int                                   # 1, 2... right of the axis; -1, -2... left
    p1: XY
    p2: XY
    q1: XY
    q2: XY
    top: Tuple[Tuple[XY, XY], ...]           # (point, outward normal)
    bottom: Tuple[Tuple[XY, XY], ...]
    etendue: float
    u: Tuple[float, float, float]


def _channels(lens: Any) -> List[_Channel]:
    """Every channel of a Köhler lens, both halves, in the scene's frame."""
    from ..optical_elements.prisms.kohler import KohlerLens  # noqa: PLC0415
    x0 = float(lens.axis_x)
    shift = x0 if isinstance(lens, KohlerLens) else 0.0     # a free lens solves in its own frame

    def right(p: Sequence[float]) -> XY:
        return (float(p[0]) + shift, float(p[1]))

    def left(p: Sequence[float]) -> XY:
        q = right(p)
        return (2.0 * x0 - q[0], q[1])

    def left_n(v: Sequence[float]) -> XY:
        return (-float(v[0]), float(v[1]))
    out = []
    for i, c in enumerate(lens.march.channels, 1):
        u = (float(c.u1), float(c.u2), float(c.u3))
        out.append(_Channel(i, right(c.p1), right(c.p2), right(c.q1), right(c.q2),
                            tuple((right(q.p), (float(q.n[0]), float(q.n[1]))) for q in c.top),
                            tuple((right(q.p), (float(q.n[0]), float(q.n[1]))) for q in c.bottom),
                            float(c.etendue), u))
        out.append(_Channel(-i, left(c.p1), left(c.p2), left(c.q1), left(c.q2),
                            tuple((left(q.p), left_n(q.n)) for q in c.top),
                            tuple((left(q.p), left_n(q.n)) for q in c.bottom),
                            float(c.etendue), u))
    return sorted(out, key=lambda c: c.k)


def _receiver_of(lens: Any) -> Tuple[XY, XY]:
    return (tuple(map(float, lens.r1)), tuple(map(float, lens.r2)))   # type: ignore[return-value]


def _emitter_of(lens: Any) -> Tuple[XY, XY]:
    return (tuple(map(float, lens.e1)), tuple(map(float, lens.e2)))   # type: ignore[return-value]


# --- each ray's first passage --------------------------------------------------------------------

@dataclass(frozen=True)
class ChannelPassage:
    """One emitted ray's first passage through a Köhler lens.

    Attributes:
        origin: Where it was emitted.
        entry: Where it first entered the glass (on the top surface).
        exit: Where it left the glass going on, or None (reflected inside: TIR at a steep
            lenticulation, or out through the rim).
        power: Its power.
        channel_in: The channel it entered by (`channel_of` on the top: 1, 2..., -1, -2..., 0 beyond
            the channels of a channelled lens, None in a join).
        channel_out: The channel it left by (on the bottom), or None.
        landing: Where its line after the exit crosses the receiver's line (x), or None.
        theta_in_deg: Its direction before entering, from the direction of travel through the lens
            (straight down for a lens lit from above, straight up for one lit from below; positive
            toward +x).
        theta_out_deg: Its direction after leaving, likewise, or None.
    """
    origin: XY
    entry: XY
    exit: Optional[XY]
    power: float
    channel_in: Optional[int]
    channel_out: Optional[int]
    landing: Optional[float]
    theta_in_deg: float
    theta_out_deg: Optional[float]

    @property
    def kept(self) -> bool:
        """It left through the channel it entered by."""
        return self.channel_out is not None and self.channel_out == self.channel_in


def _travel_angle(a: XY, b: XY, up: int = 1) -> float:
    """The direction a -> b in degrees from straight down (``up`` +1: the emitter above the lens) or
    straight up (-1), positive toward +x."""
    return math.degrees(math.atan2(b[0] - a[0], up * (a[1] - b[1])))


def channel_passages(scene: Any, lens: Any, seed: int = 1, max_rays: int = 2_000_000) -> List[ChannelPassage]:
    """Trace ``scene`` (a copy, its random sources seeded by ``seed``) and follow each emitted ray that
    enters ``lens`` from its first entry to its exit (`ChannelPassage`).

    Only each emitted ray's first entry is counted: light reflected back up inside a steep
    lenticulation enters again, and would be counted twice. Turn the lens's partial reflection off
    (``partial_reflect=False``) to count the light the channels refract.

    Raises:
        MeasuredFieldError: The trace reached ``max_rays``.
    """
    from shapely.geometry import Point as ShapelyPoint  # noqa: PLC0415
    from .glass_geometry import glass_to_polygon  # noqa: PLC0415
    from .measured_field import _trace  # noqa: PLC0415
    segs, _ = _trace(scene, int(seed), max_rays)
    poly = glass_to_polygon(lens)
    ends = {_key(q) for _, q, _ in segs}
    starting: Dict[Tuple[float, float], List[Tuple[XY, XY, float]]] = {}
    for s in segs:
        starting.setdefault(_key(s[0]), []).append(s)

    def inside(a: XY, b: XY) -> bool:
        return poly.contains(ShapelyPoint(0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])))
    y_rec = _receiver_of(lens)[0][1]
    up = int(getattr(lens, "up", 1))                         # +1: lit from above, the light going down
    out = []
    for a, b, w in segs:
        if _key(a) in ends:                                  # not emitted: it continues another segment
            continue
        into = [s for s in starting.get(_key(b), []) if inside(s[0], s[1])]
        if not into:
            continue
        entry, at_exit, power = into[0]
        leaving = [s for s in starting.get(_key(at_exit), [])
                   if not inside(s[0], s[1]) and up * (s[1][1] - at_exit[1]) < 0.0]
        ch_in = lens.channel_of(entry, "top")
        if leaving:
            c, d, _ = leaving[0]
            ch_out = lens.channel_of(at_exit, "bottom")
            landing = c[0] + (y_rec - c[1]) / (d[1] - c[1]) * (d[0] - c[0]) if d[1] != c[1] else None
            out.append(ChannelPassage(a, entry, at_exit, power, ch_in, ch_out, landing, _travel_angle(a, b, up),
                                      _travel_angle(c, d, up)))
        else:
            out.append(ChannelPassage(a, entry, None, power, ch_in, None, None, _travel_angle(a, b, up), None))
    return out


# --- the report ----------------------------------------------------------------------------------

def channel_report(lens: Any, passages: Optional[Sequence[ChannelPassage]] = None) -> Dict[str, Any]:
    """A Köhler lens's channels in numbers (JSON-ready): per channel (both halves) its three étendues
    by the strings and its share of the étendue entering the lens; with ``passages`` (one trace,
    `channel_passages`), beside each the share of the entering light it took, its crosstalk (light
    entering it that left through another channel), and the share of the light it kept that landed
    on the receiver. The light entering outside every channel (a join, a blend, or a channelled
    lens's surface beyond its channels) is reported apart.
    """
    report = lens.report()
    beyond = float(report.get("unchannelled_etendue", 0.0))
    entering = float(lens.etendue) + beyond
    r1, r2 = _receiver_of(lens)
    rows: List[Dict[str, Any]] = []
    for c in _channels(lens):
        rows.append({"channel": c.k, "u1": c.u[0], "u2": c.u[1], "u3": c.u[2], "etendue": c.etendue,
                     "etendue_share": c.etendue / entering if entering else 0.0})
    out: Dict[str, Any] = {"channels": rows, "etendue": float(lens.etendue), "unchannelled_etendue": beyond,
                           "emitter_etendue": float(lens.emitter_etendue), "traced": passages is not None}
    if passages is None:
        return out
    total = sum(p.power for p in passages)
    if not total > 0:
        raise ValueError("no traced light entered the lens")
    for row in rows:
        k = row["channel"]
        mine = [p for p in passages if p.channel_in == k]
        power = sum(p.power for p in mine)
        kept = [p for p in mine if p.kept]
        kept_power = sum(p.power for p in kept)
        on = sum(p.power for p in kept if p.landing is not None and r1[0] <= p.landing <= r2[0])
        row.update({"traced_share": power / total,
                    "crosstalk": (power - kept_power) / power if power else 0.0,
                    "kept_on_receiver": on / kept_power if kept_power else 0.0})
    channelled = {c["channel"] for c in rows}
    out["outside_channels_traced_share"] = sum(p.power for p in passages if p.channel_in not in channelled) / total
    out["beyond_channels_traced_share"] = sum(p.power for p in passages if p.channel_in == 0) / total
    kept = [p for p in passages if p.channel_in in channelled and p.kept]
    kept_power = sum(p.power for p in kept)
    out["crosstalk"] = 1.0 - kept_power / sum(p.power for p in passages if p.channel_in in channelled)
    out["kept_on_receiver"] = (sum(p.power for p in kept if p.landing is not None and r1[0] <= p.landing <= r2[0])
                               / kept_power if kept_power else 0.0)
    return out


# --- the phase-space cells -----------------------------------------------------------------------

def _quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    order = np.argsort(values)
    v, w = values[order], weights[order]
    c = np.cumsum(w)
    return float(np.interp(q * c[-1], c, v))


@dataclass(frozen=True)
class Cell:
    """The (x, theta) region a channel's light fills where it is read, as power per cell.

    Attributes:
        x_edges, theta_edges: The cells' edges (scene units; degrees from the direction of travel).
        power: (n_theta, n_x) power per cell.
        total: The power counted.
        x_extent, theta_extent: The span holding all but ``tail`` of the power at each end
            (weighted quantiles).
        x_mean, theta_mean: The power-weighted means.
    """
    x_edges: np.ndarray
    theta_edges: np.ndarray
    power: np.ndarray
    total: float
    x_extent: Tuple[float, float]
    theta_extent: Tuple[float, float]
    x_mean: float
    theta_mean: float

    def as_dict(self) -> Dict[str, Any]:
        return {"x_edges": self.x_edges.tolist(), "theta_edges": self.theta_edges.tolist(),
                "power": self.power.tolist(), "total": self.total, "x_extent": list(self.x_extent),
                "theta_extent": list(self.theta_extent), "x_mean": self.x_mean, "theta_mean": self.theta_mean}


def _cell(x: np.ndarray, t: np.ndarray, w: np.ndarray, x_edges: np.ndarray, t_edges: np.ndarray,
          tail: float) -> Cell:
    h, _, _ = np.histogram2d(t, x, bins=(t_edges, x_edges), weights=w)
    total = float(w.sum())
    if not total > 0:
        nan = (math.nan, math.nan)
        return Cell(x_edges, t_edges, h, 0.0, nan, nan, math.nan, math.nan)
    return Cell(x_edges, t_edges, h, total, (_quantile(x, w, tail), _quantile(x, w, 1.0 - tail)),
                (_quantile(t, w, tail), _quantile(t, w, 1.0 - tail)), float(np.average(x, weights=w)),
                float(np.average(t, weights=w)))


@dataclass(frozen=True)
class ChannelCells:
    """One channel's cells: where its light enters (x along the top, theta of the incoming ray) and
    where it crosses the receiver's line (x there, theta of the outgoing ray)."""
    channel: int
    input: Cell
    output: Cell

    def as_dict(self) -> Dict[str, Any]:
        return {"channel": self.channel, "input": self.input.as_dict(), "output": self.output.as_dict()}


def channel_cells(lens: Any, passages: Sequence[ChannelPassage], *, x_bins: int = 24, theta_bins: int = 36,
                  theta_max_deg: float = 90.0, tail: float = 0.05, kept_only: bool = True) -> Dict[int, ChannelCells]:
    """Each channel's input and output cells (Chaves Fig. 12.17) from the rays it carried.

    The input is read where a ray enters (x along the lens's top, theta of the ray from the source);
    the output where its line after the exit crosses the receiver's (x there, theta of the outgoing
    ray). The output's x cells span the receiver widened by half its width each side; the input's,
    the lens's top.

    Args:
        lens: The `KohlerLens` or `KohlerChannelledLens` traced.
        passages: From `channel_passages`.
        x_bins, theta_bins: Cells along x and in angle.
        theta_max_deg: The angles counted, (-theta_max, theta_max), from the direction of travel
            (`ChannelPassage`).
        tail: The power left out at each end of an extent.
        kept_only: Only the light that left through the channel it entered by (the crosstalk is the
            report's).
    """
    if not 0.0 <= tail < 0.5:
        raise ValueError(f"tail is in [0, 0.5), got {tail}")
    r1, r2 = _receiver_of(lens)
    half = 0.5 * (r2[0] - r1[0])
    out_x = np.linspace(r1[0] - half, r2[0] + half, x_bins + 1)
    chans = _channels(lens)
    xs = [c.p1[0] for c in chans] + [c.p2[0] for c in chans]
    in_x = np.linspace(min(xs), max(xs), x_bins + 1)
    te = np.linspace(-theta_max_deg, theta_max_deg, theta_bins + 1)
    cells: Dict[int, ChannelCells] = {}
    for c in chans:
        mine = [p for p in passages if p.channel_in == c.k and (p.kept or not kept_only)]
        w_in = np.array([p.power for p in mine])
        xi = np.array([p.entry[0] for p in mine])
        ti = np.array([p.theta_in_deg for p in mine])
        landed = [p for p in mine if p.landing is not None and p.theta_out_deg is not None]
        w_out = np.array([p.power for p in landed])
        xo = np.array([p.landing for p in landed], dtype=float)
        to = np.array([p.theta_out_deg for p in landed], dtype=float)
        cells[c.k] = ChannelCells(c.k, _cell(xi, ti, w_in, in_x, te, tail), _cell(xo, to, w_out, out_x, te, tail))
    return cells


# --- the superposed patches --------------------------------------------------------------------

def _refract(d: np.ndarray, n_out: np.ndarray, n1: float, n2: float) -> Optional[np.ndarray]:
    """``d`` refracted from index n1 into n2 at a surface whose unit normal ``n_out`` faces the incoming
    side; None at total internal reflection."""
    cosi = -float(d @ n_out)
    eta = n1 / n2
    k = 1.0 - eta * eta * (1.0 - cosi * cosi)
    if k < 0.0:
        return None
    return eta * d + (eta * cosi - math.sqrt(k)) * n_out


def _hit(origin: np.ndarray, d: np.ndarray, pts: np.ndarray) -> Optional[Tuple[float, np.ndarray]]:
    """Where the ray first meets the polyline ``pts``, as (its parameter along the polyline in [0, len],
    the point); with the end segments extended, so a ray past an end reads a parameter outside."""
    best = None
    m = len(pts) - 1
    for i in range(m):
        a, b = pts[i], pts[i + 1]
        e = b - a
        den = d[0] * e[1] - d[1] * e[0]
        if den == 0.0:
            continue
        w = a - origin
        t = (w[0] * e[1] - w[1] * e[0]) / den            # along the ray
        s = (w[0] * d[1] - w[1] * d[0]) / den            # along the piece
        lo = -math.inf if i == 0 else 0.0
        hi = math.inf if i == m - 1 else 1.0
        if t > 1e-12 and lo <= s <= hi and (best is None or t < best[0]):
            best = (t, i + s, a + s * e)
    return None if best is None else (best[1], best[2])


def lit_part(lens: Any, source: Tuple[XY, XY]) -> Dict[int, Optional[Tuple[XY, XY]]]:
    """Per channel, the part of its exit lenticulation a source segment lights: each end of the source
    mapped onto the exit lenticulation by the ray through the middle of the entrance lenticulation
    (refracted there by the oval's normal), the two clipped to the lenticulation's ends. None where
    the image misses the lenticulation altogether (the channel's light goes to its neighbour)."""
    n = float(lens.n_lens)
    out: Dict[int, Optional[Tuple[XY, XY]]] = {}
    for c in _channels(lens):
        top = c.top[len(c.top) // 2]
        P, N = np.array(top[0]), np.array(top[1])
        bottom = np.array([q[0] for q in c.bottom])
        params = []
        for S in source:
            d = P - np.array(S, dtype=float)
            d /= np.linalg.norm(d)
            t = _refract(d, N, 1.0, n)
            h = None if t is None else _hit(P, t, bottom)
            params.append(None if h is None else h[0])
        if any(p is None for p in params):
            out[c.k] = None
            continue
        lo, hi = sorted(params)
        m = len(bottom) - 1
        lo, hi = max(lo, 0.0), min(hi, float(m))
        if hi <= lo:
            out[c.k] = None
            continue

        def at(s: float) -> XY:
            i = min(int(s), m - 1)
            p = bottom[i] + (s - i) * (bottom[i + 1] - bottom[i])
            return (float(p[0]), float(p[1]))
        out[c.k] = (at(lo), at(hi))
    return out


def _predicted(lens: Any, source: Tuple[XY, XY], lstar: float, x: np.ndarray) -> Tuple[np.ndarray, Dict[int, Any]]:
    """The superposed-patch irradiance at the points ``x`` of the receiver's line (power per length,
    positive going down), and per channel its lit chord."""
    from .vector_flux import LambertianSegments, vector_flux  # noqa: PLC0415
    r1, r2 = _receiver_of(lens)
    y = r1[1]
    R = (0.5 * (r1[0] + r2[0]), y)
    lit = lit_part(lens, source)
    E = np.zeros_like(x, dtype=float)
    on = (x >= r1[0]) & (x <= r2[0])
    for k, seg in lit.items():
        if seg is None:
            continue
        a, b = seg
        # emit toward the receiver: the receiver's middle on the segment's left
        if (b[0] - a[0]) * (R[1] - a[1]) - (b[1] - a[1]) * (R[0] - a[0]) < 0.0:
            a, b = b, a
        f = LambertianSegments([(a, b)], n=1.0, radiance=lstar)
        for i in np.nonzero(on)[0]:
            E[i] += -vector_flux(f, (float(x[i]), y))[1]
    return E, lit


@dataclass(frozen=True)
class PatchPrediction:
    """The superposed-patch prediction on the receiver's line, with the traced irradiance it is
    compared to (`C-KOH-04`: never one without the other).

    Attributes:
        x: Bin centres along the receiver's line (scene x).
        predicted: Per bin, the prediction (power per length), the bin's mean.
        traced: Per bin, the traced irradiance (the mean over the seeds).
        noise: Per bin, the traced irradiance's standard error over the seeds.
        lstar: The source's basic radiance, from its traced power and width.
        lit: Per channel, the lit part of its exit lenticulation (its two ends), or None.
        source: The emitting segment the prediction is for.

    Raises:
        ValueError: The traced irradiance is missing, or its length is not the prediction's, or either
            holds a number that is not finite.
    """
    x: np.ndarray
    predicted: np.ndarray
    traced: np.ndarray
    noise: np.ndarray
    lstar: float
    lit: Dict[int, Optional[Tuple[XY, XY]]] = field(default_factory=dict)
    source: Tuple[XY, XY] = ((0.0, 0.0), (0.0, 0.0))

    def __post_init__(self) -> None:
        if self.traced is None or self.predicted is None:
            raise ValueError("a patch prediction is returned with its traced irradiance, never alone (C-KOH-04)")
        n = len(self.x)
        if not (len(self.predicted) == len(self.traced) == len(self.noise) == n):
            raise ValueError(f"the prediction ({len(self.predicted)} bins), the trace ({len(self.traced)}) and its "
                             f"noise ({len(self.noise)}) must cover the same {n} bins")
        for name in ("predicted", "traced", "noise"):
            if not np.all(np.isfinite(getattr(self, name))):
                raise ValueError(f"the {name} irradiance holds a number that is not finite")

    @property
    def difference(self) -> np.ndarray:
        """traced - predicted, per bin."""
        return self.traced - self.predicted

    @property
    def dx(self) -> float:
        return float(self.x[1] - self.x[0]) if len(self.x) > 1 else 0.0

    @property
    def predicted_power(self) -> float:
        return float(self.predicted.sum() * self.dx)

    @property
    def traced_power(self) -> float:
        return float(self.traced.sum() * self.dx)

    @property
    def aberration_share(self) -> float:
        """sum |traced - predicted| over sum predicted: how far the traced pattern is from the ideal
        channels', in the prediction's power."""
        p = self.predicted.sum()
        return float(np.abs(self.difference).sum() / p) if p > 0 else math.inf

    @property
    def noise_share(self) -> float:
        """sum of the traced irradiance's noise over sum predicted: the part of ``aberration_share``
        the seeds alone account for, roughly."""
        p = self.predicted.sum()
        return float(self.noise.sum() / p) if p > 0 else math.inf

    def as_dict(self) -> Dict[str, Any]:
        return {"x": self.x.tolist(), "predicted": self.predicted.tolist(), "traced": self.traced.tolist(),
                "noise": self.noise.tolist(), "difference": self.difference.tolist(), "lstar": self.lstar,
                "predicted_power": self.predicted_power, "traced_power": self.traced_power,
                "aberration_share": self.aberration_share, "noise_share": self.noise_share,
                "lit": {str(k): None if v is None else [list(v[0]), list(v[1])] for k, v in self.lit.items()},
                "source": [list(self.source[0]), list(self.source[1])]}


def _source_segment(scene: Any) -> Tuple[Tuple[XY, XY], float, str]:
    beams = [o for o in getattr(scene, "objs", []) if type(o).__name__ in ("Beam", "FlatLamp") and getattr(o, "lambert", False)]
    if len(beams) != 1:
        raise ValueError(f"the scene needs exactly one Lambertian beam as its source, found {len(beams)}")
    b = beams[0]
    a, c = (float(b.p1["x"]), float(b.p1["y"])), (float(b.p2["x"]), float(b.p2["y"]))
    return (a, c), min(90.0, 0.5 * float(getattr(b, "emisAngle", 180.0))), str(getattr(b, "name", None) or "?")


def patch_prediction(lens: Any, scene: Any, *, span: Optional[Tuple[float, float]] = None, bins: int = 20,
                     seeds: Sequence[int] = (1, 2), sub: int = 4, max_rays: int = 2_000_000) -> PatchPrediction:
    """The superposed-patch prediction of the irradiance on the receiver's line, with the traced one.

    The scene holds ``lens`` and one Lambertian ``Beam``, the source: any segment inside the
    integration area. Its basic radiance is read from the power the trace emitted, L* = P / (2 W
    sin a) (a its half-angle), so the prediction is in the trace's units, not scaled to fit.

    Args:
        lens: A `KohlerLens` or `KohlerChannelledLens` in ``scene``.
        scene: The lens and its source.
        span: The x range compared along the receiver's line; the receiver widened by a quarter of its
            width each side if not given (the prediction is 0 outside the receiver).
        bins: Bins across the span.
        seeds: One trace per seed (a random source gives the noise).
        sub: Points per bin the prediction is averaged over.

    Raises:
        ValueError: No single Lambertian beam, fewer than one seed, or a lens whose channels do not
            spread over the receiver (a `KohlerIrradianceLens`).
    """
    from .measured_field import _trace, lstar_of_beam  # noqa: PLC0415
    if not seeds:
        raise ValueError("at least one seed")
    if int(getattr(lens, "up", 1)) != 1 or hasattr(lens, "wavefronts"):
        raise ValueError(f"the superposed patches are a receiver's, each channel spreading its light over R1R2 "
                         f"from above; a {type(lens).__name__}'s channels send theirs onto its smooth lens's "
                         f"wavefronts: compare its pattern with the smooth lens's (misalignment.pattern_sweep)")
    source, half_angle, _ = _source_segment(scene)
    r1, r2 = _receiver_of(lens)
    if span is None:
        q = 0.25 * (r2[0] - r1[0])
        span = (r1[0] - q, r2[0] + q)
    x0, x1 = float(span[0]), float(span[1])
    edges = np.linspace(x0, x1, bins + 1)
    centres = 0.5 * (edges[1:] + edges[:-1])
    width = (x1 - x0) / bins
    y = r1[1]
    profiles, powers = [], []
    for sd in seeds:
        segs, emitted = _trace(scene, int(sd), max_rays)
        powers.append(sum(emitted.values()))
        h = np.zeros(bins)
        for (px, py), (qx, qy), w in segs:
            if not (qy < y <= py):                      # crossing the receiver's line going down
                continue
            xx = px + (y - py) / (qy - py) * (qx - px)
            j = int((xx - x0) / width)
            if 0 <= j < bins:
                h[j] += w
        profiles.append(h / width)
    traced = np.mean(profiles, axis=0)
    noise = (np.std(profiles, axis=0, ddof=1) / math.sqrt(len(profiles)) if len(profiles) > 1
             else np.zeros(bins))
    lstar = lstar_of_beam(float(np.mean(powers)), math.dist(*source), half_angle)
    pts = (edges[:-1, None] + (np.arange(sub) + 0.5)[None, :] * width / sub).ravel()
    E, lit = _predicted(lens, source, lstar, pts)
    return PatchPrediction(centres, E.reshape(bins, sub).mean(axis=1), traced, noise, lstar, lit, source)


# --- the drawing ---------------------------------------------------------------------------------

def draw_kohler_layer(renderer: Any, lens: Any, prediction: Optional[PatchPrediction] = None, *,
                      profile_height: Optional[float] = None, pixel: Optional[float] = None) -> Dict[str, int]:
    """Draw a Köhler lens's channels onto ``renderer`` (an `SVGRenderer`), as one more layer
    (``layer-kohler``):

    - each junction, a dot on its surface (``data-surface``, ``data-junction``);
    - with a prediction, each channel's lit part of its exit lenticulation and the fan from it to the
      receiver (``data-channel``, ``data-etendue``), and the predicted and traced irradiance along the
      receiver as two profiles below it (``data-x``, ``data-predicted``, ``data-traced``).

    Returns:
        How many of each were drawn: ``{"junctions", "patches", "profile_points"}``.
    """
    dwg = renderer.dwg
    if not hasattr(renderer, "layer_kohler"):
        renderer.layer_kohler = dwg.add(dwg.g(id="layer-kohler", transform="scale(1, -1)",
                                              **{"inkscape:groupmode": "layer", "inkscape:label": "Köhler"}))
    layer = renderer.layer_kohler
    px = pixel if pixel is not None else renderer.user_viewbox[2] / renderer.width
    counts = {"junctions": 0, "patches": 0, "profile_points": 0}
    group = layer.add(dwg.g(id="kohler-junctions"))
    for surface, points in lens.junctions.items():
        for i, J in enumerate(points):
            c = dwg.circle(center=(round(J[0], 9), round(J[1], 9)), r=3 * px, fill="#c05621")
            c["class"] = "kohler-junction"
            c["data-surface"] = surface
            c["data-junction"] = str(i)
            group.add(c)
            counts["junctions"] += 1
    if prediction is None:
        return counts
    r1, r2 = _receiver_of(lens)
    etendue = {c.k: c.etendue for c in _channels(lens)}
    group = layer.add(dwg.g(id="kohler-patches"))
    for k, seg in sorted(prediction.lit.items()):
        if seg is None:
            continue
        a, b = seg
        poly = dwg.polygon(points=[(round(p[0], 9), round(p[1], 9)) for p in (a, b, r2, r1)],
                           fill="#2b6cb0", fill_opacity=0.08, stroke="#2b6cb0", stroke_width=px)
        poly["class"] = "kohler-patch"
        poly["data-channel"] = str(k)
        poly["data-etendue"] = f"{etendue.get(k, math.nan):.6g}"
        group.add(poly)
        lit = dwg.line(start=(round(a[0], 9), round(a[1], 9)), end=(round(b[0], 9), round(b[1], 9)),
                       stroke="#2b6cb0", stroke_width=4 * px)
        lit["class"] = "kohler-lit"
        lit["data-channel"] = str(k)
        group.add(lit)
        counts["patches"] += 1
    peak = max(float(prediction.predicted.max()), float(prediction.traced.max()), 1e-300)
    height = profile_height if profile_height is not None else 0.5 * (r2[0] - r1[0])
    y = r1[1]
    group = layer.add(dwg.g(id="kohler-profiles"))
    for name, values, colour in (("predicted", prediction.predicted, "#2b6cb0"),
                                 ("traced", prediction.traced, "#c05621")):
        pts = [(round(float(x), 9), round(y - height * float(v) / peak, 9)) for x, v in zip(prediction.x, values)]
        line = dwg.polyline(points=pts, fill="none", stroke=colour, stroke_width=1.5 * px)
        line["class"] = f"kohler-{name}"
        group.add(line)
    for x, p, t in zip(prediction.x, prediction.predicted, prediction.traced):
        dot = dwg.circle(center=(round(float(x), 9), round(y - height * float(t) / peak, 9)), r=1.5 * px,
                         fill="#c05621")
        dot["class"] = "kohler-profile-point"
        dot["data-x"] = f"{x:.6g}"
        dot["data-predicted"] = f"{p:.6g}"
        dot["data-traced"] = f"{t:.6g}"
        group.add(dot)
        counts["profile_points"] += 1
    return counts


# --- where the light appears to come from ---------------------------------------------------------

#: A traced segment at least this long leaves the scene (the tracer extends an escaping ray 10 000 units).
_LEAVING = 1000.0


@dataclass(frozen=True)
class ApparentOrigins:
    """Where the rays leaving a scene appear to come from on a line: each leaving segment extended
    backward until it meets the line.

    Attributes:
        positions: Along the line, from ``a`` toward ``b`` (0 at a, |ab| at b), one per ray.
        powers: Each ray's power.
        length: |ab|, the stretch the summary reads.
    """
    positions: np.ndarray
    powers: np.ndarray
    length: float

    def summary(self, bins: int = 10) -> Dict[str, Any]:
        """The share of the power that appears to come from within the stretch ab, its mean
        position and spread (a uniform stretch: length / sqrt(12)), from the stretch's middle, and
        the histogram over the stretch, normalised to its mean."""
        w, x = self.powers, self.positions - 0.5 * self.length
        total = float(w.sum())
        if not total > 0.0:
            raise ValueError("no ray leaves the scene through the region read")
        mean = float(np.average(x, weights=w))
        hist, _ = np.histogram(x, bins=bins, range=(-0.5 * self.length, 0.5 * self.length), weights=w)
        return {"inside": float(w[np.abs(x) <= 0.5 * self.length].sum() / total), "mean": mean,
                "spread": float(math.sqrt(np.average((x - mean) ** 2, weights=w))),
                "uniform_spread": self.length / math.sqrt(12.0),
                "profile": (hist / hist.mean()).tolist() if hist.sum() > 0 else [0.0] * bins}


def apparent_origins(scene: Any, a: Sequence[float], b: Sequence[float], *, seed: int = 1,
                     exclude_within: float = 0.0, max_rays: int = 2_000_000) -> ApparentOrigins:
    """Each ray leaving ``scene`` (one trace of a copy, `measured_field`'s), extended backward onto the
    line through a and b (Chaves Fig. 12.46c: a shell mixer's light appears to come from its whole
    emitter). Rays travelling along the line are left out.

    Args:
        scene: The scene: an optic and a source.
        a, b: The line, and the stretch `ApparentOrigins.summary` reads (the emitter).
        seed: The trace's seed.
        exclude_within: Rays that leave from within this distance of the stretch's middle are left
            out: light that left without crossing the optic (through a shell's rims, say).
        max_rays: The trace's bound.
    """
    from .measured_field import _trace  # noqa: PLC0415
    ax, ay, bx, by = float(a[0]), float(a[1]), float(b[0]), float(b[1])
    length = math.hypot(bx - ax, by - ay)
    u = ((bx - ax) / length, (by - ay) / length)
    mid = (0.5 * (ax + bx), 0.5 * (ay + by))
    segs, _ = _trace(scene, seed, max_rays)
    pos, pw = [], []
    for p, q, w in segs:
        d = (q[0] - p[0], q[1] - p[1])
        L = math.hypot(*d)
        if L < _LEAVING or math.dist(p, mid) < exclude_within:
            continue
        den = u[0] * d[1] - u[1] * d[0]
        if abs(den) < 1e-12 * L:
            continue
        # p + s d = a + t u, crossed with d: t (u x d) = (p - a) x d
        t = ((p[0] - ax) * d[1] - (p[1] - ay) * d[0]) / den
        pos.append(t)
        pw.append(w)
    return ApparentOrigins(np.array(pos), np.array(pw), length)


def apparent_origins_3d(points: Any, directions: Any, width: float, *, polar_deg: Tuple[float, float] = (15.0, 60.0),
                        sector_deg: float = 20.0, weight: Any = None) -> Dict[str, Dict[str, float]]:
    """Where light leaving a 3D optic appears to come from, seen from each side (`apparent_origins` in 3D).

    Each ray is carried back to the emitter's plane, z = 0, by its own line. The rays are then sorted by the
    direction they left in: ``"top"`` (within ``polar_deg[0]`` of +z), and, between the two polar angles, within
    ``sector_deg`` of each of ``"+x"``, ``"-x"``, ``"+y"``, ``"-y"``: what an eye on that side sees.

    Args:
        points, directions: (N, 3), where each ray left the optic and how; NaN for one that did not.
        width: The emitter's, about the origin.
        weight: The rays' powers; equal by default.

    Returns:
        Per view: ``inside`` (the share that appears within the emitter's square), ``mean_x``, ``mean_y``,
        ``spread_x``, ``spread_y`` (rms about the mean; a uniform emitter's is width / sqrt(12)), and ``rays``.

    Raises:
        ValueError: A view no ray left in.
    """
    p, d = np.asarray(points, dtype=float), np.asarray(directions, dtype=float)
    w = np.ones(len(p)) if weight is None else np.asarray(weight, dtype=float)
    up = np.isfinite(d[:, 0]) & (np.nan_to_num(d[:, 2]) > 1e-9)
    p, d, w = p[up], d[up], w[up]
    at = p[:, :2] - d[:, :2] * (p[:, 2] / d[:, 2])[:, None]
    polar = np.degrees(np.arctan2(np.hypot(d[:, 0], d[:, 1]), d[:, 2]))
    azimuth = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    side = (polar >= polar_deg[0]) & (polar <= polar_deg[1])
    views = {"top": polar < polar_deg[0]}
    for name, a in (("+x", 0.0), ("-x", 180.0), ("+y", 90.0), ("-y", -90.0)):
        views[name] = side & (np.abs((azimuth - a + 180.0) % 360.0 - 180.0) <= sector_deg)
    out = {}
    for name, k in views.items():
        if not w[k].sum() > 0.0:
            raise ValueError(f"no ray leaves towards {name}")
        mean = np.average(at[k], axis=0, weights=w[k])
        spread = np.sqrt(np.average((at[k] - mean) ** 2, axis=0, weights=w[k]))
        inside = float(w[k][(np.abs(at[k]) <= 0.5 * width).all(axis=1)].sum() / w[k].sum())
        out[name] = {"inside": inside, "mean_x": float(mean[0]), "mean_y": float(mean[1]),
                     "spread_x": float(spread[0]), "spread_y": float(spread[1]), "rays": int(k.sum())}
    return out


# --- two plates ----------------------------------------------------------------------------------


def plate_passages(scene: Any, plate1: Any, plate2: Any, seed: int = 1,
                   max_rays: int = 2_000_000) -> List[ChannelPassage]:
    """Trace ``scene`` (a copy) and follow each emitted ray that enters ``plate1`` across the gap to where it
    leaves ``plate2`` (`kohler_plates`' pair, each where it now is). The light goes down, the plates about level.

    Returns:
        A `ChannelPassage` per ray: ``entry`` on plate 1's lenticulations, ``exit`` on plate 2's,
        ``landing`` None. ``exit`` is None for light that does not go through both (reflected inside, or out by
        a rim).

    Raises:
        MeasuredFieldError: The trace reached ``max_rays``.
    """
    from shapely.geometry import Point as ShapelyPoint  # noqa: PLC0415
    from shapely.prepared import prep  # noqa: PLC0415
    from .glass_geometry import glass_to_polygon  # noqa: PLC0415
    from .measured_field import _trace  # noqa: PLC0415
    segs, _ = _trace(scene, int(seed), max_rays)
    polys = [prep(glass_to_polygon(p)) for p in (plate1, plate2)]
    ends = {_key(q) for _, q, _ in segs}
    starting: Dict[Tuple[float, float], List[Tuple[XY, XY, float]]] = {}
    for s in segs:
        starting.setdefault(_key(s[0]), []).append(s)

    def where(a: XY, b: XY) -> Optional[int]:
        """The plate a segment runs in, or None for air."""
        m = ShapelyPoint(0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))
        return next((k for k, poly in enumerate(polys) if poly.contains(m)), None)

    def on(at: XY, medium: Optional[int]) -> Optional[Tuple[XY, XY, float]]:
        return next((s for s in starting.get(_key(at), []) if s[1][1] < s[0][1] and where(s[0], s[1]) == medium),
                    None)
    out = []
    for a, b, _ in segs:
        if _key(a) in ends:                                  # not emitted: it continues another segment
            continue
        first = on(b, 0)
        if first is None:
            continue
        chain: List[Tuple[XY, XY, float]] = [first]
        for medium in (None, 1, None):                       # the gap, plate 2, the air below
            nxt = on(chain[-1][1], medium)
            if nxt is None:
                break
            chain.append(nxt)
        entry, theta, k_in = first[0], _travel_angle(a, b), plate1.channel_of(first[0])
        if len(chain) < 4:
            out.append(ChannelPassage(a, entry, None, first[2], k_in, None, None, theta, None))
        else:
            c, d, _ = chain[-1]
            out.append(ChannelPassage(a, entry, c, first[2], k_in, plate2.channel_of(c), None, theta,
                                      _travel_angle(c, d)))
    return out


def plate_report(passages: Sequence[ChannelPassage]) -> Dict[str, float]:
    """A pair's passages in numbers, as shares of the light entering plate 1: ``kept`` (out by its own
    channel), ``crosstalk`` (out by another's), ``lost`` (not through both plates); and of the kept light its mean
    angle (``tilt_deg``, the mean of the tangents) and the angles that hold all but 1 % of it at each end.

    Raises:
        ValueError: No light entered plate 1.
    """
    total = sum(p.power for p in passages)
    if not total > 0:
        raise ValueError("no traced light entered plate 1")
    kept = [p for p in passages if p.kept]
    crossed = sum(p.power for p in passages if p.exit is not None and not p.kept)
    t = np.array([p.theta_out_deg for p in kept], dtype=float)
    w = np.array([p.power for p in kept])
    share = float(w.sum()) / total
    out = {"kept": share, "crosstalk": crossed / total, "lost": max(0.0, 1.0 - share - crossed / total)}
    if not kept:
        return out | {"tilt_deg": math.nan, "low_deg": math.nan, "high_deg": math.nan}
    return out | {"tilt_deg": math.degrees(math.atan(np.average(np.tan(np.radians(t)), weights=w))),
                  "low_deg": _quantile(t, w, 0.01), "high_deg": _quantile(t, w, 0.99)}


@dataclass(frozen=True)
class SteeringRow:
    """One shift of a `SteeringSweep`.

    Attributes:
        shift: Plate 2's, along its flat face (scene units).
        tilt_deg: The mean angle of the light that kept its channel.
        low_deg, high_deg: The angles that hold all but 1 % of that light at each end.
        kept, crosstalk, lost: Shares of the light entering plate 1 (`plate_report`).
        tilt_predicted_deg, crosstalk_predicted: arctan(d / f), and the paraxial line past the clean shift.
        profile: The share of the entering light in each bin of the sweep's ``edges_deg``.
    """
    shift: float
    tilt_deg: float
    low_deg: float
    high_deg: float
    kept: float
    crosstalk: float
    lost: float
    tilt_predicted_deg: float
    crosstalk_predicted: float
    profile: Tuple[float, ...]

    @property
    def width_deg(self) -> float:
        """The kept beam's full width."""
        return self.high_deg - self.low_deg


@dataclass(frozen=True)
class SteeringSweep:
    """`steering_sweep`'s rows, the bins of their profiles, and the beam's half-angle and fill."""
    rows: Tuple[SteeringRow, ...]
    edges_deg: Tuple[float, ...]
    beam_half_angle_deg: float
    fill: float

    def as_dict(self) -> Dict[str, Any]:
        from dataclasses import asdict  # noqa: PLC0415
        return {"rows": [asdict(r) | {"width_deg": r.width_deg} for r in self.rows],
                "edges_deg": list(self.edges_deg), "beam_half_angle_deg": self.beam_half_angle_deg,
                "fill": self.fill}


def steering_sweep(plate1: Any, plate2: Any, shifts: Sequence[float], *, beam_half_angle_deg: Optional[float] = None,
                   rays: int = 1000, bins: int = 40, span_deg: Optional[float] = None) -> SteeringSweep:
    """Plate 2 of a periodic pair shifted, and the beam that comes out (module notes). The pair is traced alone,
    as built: a scene it is in is neither read nor changed. Fresnel reflection is as the plates have it.

    Args:
        plate1, plate2: `kohler_plates.periodic_plates`' pair, at least two cells each side.
        shifts: Plate 2's, positive toward +x.
        beam_half_angle_deg: The beam's half-angle; by default the one the pair was made for.
        rays: Rays per shift, evenly spread over the beam's étendue, on all cells but each side's last.
        bins, span_deg: The profiles': bins from -span to +span (default 2.5 times the cells' half-angle).

    Raises:
        ValueError: Not such a pair, no shifts, one cell each side, or numbers out of range.
    """
    from ..core.scene import Scene  # noqa: PLC0415
    from ..optical_elements.placement import Placement, place  # noqa: PLC0415
    from ..optical_elements.prisms.kohler_plates import PeriodicKohlerPlate  # noqa: PLC0415
    from ..optical_elements.sources.ray_set_source import RaySetSource  # noqa: PLC0415
    from .scene_file import scene_from_dict, scene_to_dict  # noqa: PLC0415
    if not (isinstance(plate1, PeriodicKohlerPlate) and isinstance(plate2, PeriodicKohlerPlate)
            and plate1.which == "entrance" and plate2.which == "exit"):
        raise ValueError("steering_sweep takes a periodic pair: its entrance plate, then its exit plate")
    if (plate1.pitch, plate1.count, plate1.faces, plate1.half_angle_deg) != (plate2.pitch, plate2.count, plate2.faces,
                                                                             plate2.half_angle_deg):
        raise ValueError("the two plates are not of one design")
    shifts = [float(d) for d in shifts]
    if not shifts or plate1.count < 2 or rays < 1 or bins < 1:
        raise ValueError("at least one shift, two cells each side, one ray and one bin")
    beta = plate1.beam_half_angle_deg if beam_half_angle_deg is None else float(beam_half_angle_deg)
    if not 0.0 < beta < 90.0:
        raise ValueError(f"the beam's half-angle is between 0 and 90 degrees, got {beta}")
    p, f, alpha = plate1.pitch, plate1.focal_length, math.radians(plate1.half_angle_deg)
    span = 2.5 * plate1.half_angle_deg if span_deg is None else float(span_deg)
    c = math.tan(math.radians(beta)) / math.tan(alpha)
    half = (plate1.count - 1) * p
    (x0, y0), start = plate1.p0, plate1.p0[1] + p           # aimed at the junctions' level, from a pitch above it
    k = np.arange(1, rays + 1)
    u, v = (0.5 + 0.7548776662466927 * k) % 1.0, (0.5 + 0.5698402909980532 * k) % 1.0     # the R2 sequence
    cell = k % (2 * (plate1.count - 1))                     # each cell in turn: the sequence is one cell's
    x = x0 - half + p * (cell + u)
    sine = math.sin(math.radians(beta)) * (2.0 * v - 1.0)
    cosine = np.sqrt(1.0 - sine * sine)
    points = np.column_stack([x - (start - y0) * sine / cosine, np.full(rays, start)])
    edges = np.linspace(-span, span, bins + 1)
    clean = Scene()
    for name, plate in (("plate1", plate1), ("plate2", plate2)):
        clean.add_object(plate.as_built(clean, name))
    made = scene_to_dict(clean)
    rows = []
    for d in shifts:
        scene = scene_from_dict(made)
        a, b = scene.objs
        if d:
            place(b, Placement.moved(d, 0.0))
        scene.add_object(RaySetSource.from_rays(scene, points, np.column_stack([sine, -cosine]), np.ones(rays)))
        passages = plate_passages(scene, a, b)
        r = plate_report(passages)
        through = [q for q in passages if q.theta_out_deg is not None]
        h, _ = np.histogram([q.theta_out_deg for q in through], bins=edges, weights=[q.power for q in through])
        # at most all of it: past a whole pitch the line no longer describes the light
        crossing = min(1.0, max(0.0, (0.5 * c + abs(d) / p - 0.5) / c))
        rows.append(SteeringRow(d, r["tilt_deg"], r["low_deg"], r["high_deg"], r["kept"], r["crosstalk"], r["lost"],
                                math.degrees(math.atan2(d, f)), crossing,
                                tuple(float(q) for q in h / sum(q.power for q in passages))))
    return SteeringSweep(tuple(rows), tuple(float(e) for e in edges), beta, c)


# --- plate 2 turned, in 3D ------------------------------------------------------------------------


@dataclass(frozen=True)
class TurnRow:
    """One turn of a `rotation_zoom_sweep`.

    Attributes:
        turn_deg: Plate 2's, about the axis.
        kept, crosstalk, lost: Shares of the light (`freeform.PairTrace.report`).
        rms_deg: The beam's rms half-width along x and y.
        rms_predicted_deg: The unturned beam's, with the spread the turn gives the cells' tilts added.
        edge_deg: The half-width along x and y that holds all but 1 % of the light at each end.
        half_width_deg: The half-width, averaged round the axis, at which the intensity is half the centre's
            (the mean within 4 degrees: a narrower peak is mostly noise).
        centre_mw_cm2_1m: The irradiance at the beam's centre, 1 m away, for a source of 1 W.
        tally: The far field, its axis straight down, 1 W in all.
    """
    turn_deg: float
    kept: float
    crosstalk: float
    lost: float
    rms_deg: float
    rms_predicted_deg: float
    edge_deg: float
    half_width_deg: float
    centre_mw_cm2_1m: float
    tally: Any


def rotation_zoom_sweep(pair: Any, turns_deg: Sequence[float], *, beam_half_angle_deg: Optional[float] = None,
                        rays: int = 20_000, lit: Optional[int] = None, bin_deg: float = 1.0) -> List[TurnRow]:
    """Plate 2 of a 3D pair turned about the axis, and the beam that comes out.

    Args:
        pair: The `freeform.SeparableKohlerPair`.
        turns_deg: Plate 2's turns.
        beam_half_angle_deg, rays, lit: The beam (`SeparableKohlerPair.beam`).
        bin_deg: The far field's bins.

    Raises:
        ValueError: No turns, or a beam out of range.
    """
    from .far_field import FarFieldTally, _outer_crossing, mw_cm2_at_1m, on_axis_w_sr  # noqa: PLC0415
    turns = [float(t) for t in turns_deg]
    if not turns:
        raise ValueError("at least one turn")
    o, d = pair.beam(rays, beam_half_angle_deg, lit)
    still = pair.trace(o, d).report()
    cells = max(1, pair.count - 1) if lit is None else int(lit)
    # the cells' middles, 2 x cells of them a pitch apart: their rms distance from the axis along x
    across = pair.pitch * math.sqrt((4.0 * cells * cells - 1.0) / 12.0)
    rms0 = [math.tan(math.radians(still[k])) for k in ("rms_x_deg", "rms_y_deg")]
    rows = []
    for turn in turns:
        t = pair.trace(o, d, turn_deg=turn, weight=np.full(rays, 1.0 / rays))
        r = t.report()
        out = t.direction[t.through]
        tally = FarFieldTally.empty(bin_deg)
        tally.add_rays(out, t.weight[t.through], axis=(0.0, 0.0, -1.0))
        tally.source_w, tally.rays = 1.0, rays
        tally.losses["not through the pair"] = r["lost"]
        tan = np.abs(out[:, :2] / out[:, 2:])
        centre = on_axis_w_sr(tally, 4.0)
        theta, cut = tally.cut_w_sr()
        more = math.radians(turn) * across / pair.focal_length
        rows.append(TurnRow(
            turn, r["kept"], r["crosstalk"], r["lost"], 0.5 * (r["rms_x_deg"] + r["rms_y_deg"]),
            math.degrees(math.atan(math.sqrt(sum(v * v for v in rms0) / 2.0 + more * more))),
            float(np.degrees(np.arctan(np.quantile(tan, 0.98)))), float(_outer_crossing(theta, cut, 0.5 * centre)),
            float(mw_cm2_at_1m(centre)), tally))
    return rows


__all__ = ["ApparentOrigins", "Cell", "ChannelCells", "ChannelPassage", "PatchPrediction", "SteeringRow",
           "SteeringSweep", "TurnRow", "apparent_origins", "apparent_origins_3d", "channel_cells", "channel_passages", "channel_report",
           "draw_kohler_layer", "lit_part", "patch_prediction", "plate_passages", "plate_report",
           "rotation_zoom_sweep", "steering_sweep"]
