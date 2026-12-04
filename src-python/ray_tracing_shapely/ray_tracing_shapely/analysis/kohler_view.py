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
(Winston, Field Theory §3.4):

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
    beams = [o for o in getattr(scene, "objs", []) if type(o).__name__ == "Beam" and getattr(o, "lambert", False)]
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


__all__ = ["ApparentOrigins", "Cell", "ChannelCells", "ChannelPassage", "PatchPrediction", "apparent_origins",
           "channel_cells", "channel_passages", "channel_report", "draw_kohler_layer", "lit_part",
           "patch_prediction"]
