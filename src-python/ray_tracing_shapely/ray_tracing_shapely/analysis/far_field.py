"""
Python-specific module: a far-field tally that merges by addition, and its beam metrics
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
PYTHON-SPECIFIC MODULE: far field (C-FAR-01)
===============================================================================
Where a luminaire's light goes, as watts in (theta, phi) bins of the forward
hemisphere about an axis, and what a lighting designer reads from it.

`FarFieldTally` holds the sums of one trace or of many: the flux in each bin
(W), the flux launched, the flux lost by cause, the rays. Its bins are fixed
(theta by ``bin_deg`` from the axis, 0-90 deg, or 0-180 deg with
``max_deg=180``; phi in ``phi_bins`` equal sectors from -180 deg), so two
tallies of the same bins merge by addition: a configuration traced in chunks,
anywhere, is the sum of its chunks. Over 0-90 deg, light leaving at 90 deg or
more from the axis is not binned: it is booked as lost
(``losses["backward"]``), never folded onto the edge of the histogram. Over
0-180 deg (a light pipe's tip, a lamp that lights behind itself) it is binned
like the rest; ``forward_w`` and ``backward_w`` read either kind the same way,
and ``forward_half()`` gives the 0-90 deg tally the same rays would have made,
so the beam's figures are read from the forward hemisphere in both. A stored
tally without ``max_deg`` is a 0-90 deg one.

Reading it:
- ``intensity_w_sr()``: each bin's flux over its exact solid angle,
  (cos a - cos b) dphi, so the bin on the axis is not divided by a vanishing
  sin(theta);
- ``cut_w_sr()``: the same, averaged round the axis (each ring's flux over the
  ring's solid angle);
- ``power_within_w(deg)``: the flux within an angle of the axis, in W.

Intensity is reported as irradiance on a sphere of 1 m (``mw_cm2_at_1m``):
1 W/sr is 1 W/m² at 1 m, that is 0.1 mW/cm². A source of 1 W makes every
number "per watt of source".

`beam_metrics` gives the figures a beam is judged by, from the phi-averaged
cut:
- the forward flux and the flux within ``within_deg``, in W and as shares of
  the flux launched (the efficiency);
- the peak and on-axis irradiance at 1 m, in mW/cm²;
- FWHM and FW10%: the full angles at which the cut falls to 50 % and 10 % of
  its peak, from the outermost crossing, interpolated. These are the IES beam
  and field angles (50 % and 10 % of maximum intensity);
- the uniformity: the rms of I over its mean, weighted by solid angle, within
  ``UNIFORM_SHARE`` of the half-width at half maximum;
- ``dark_centre`` when the on-axis intensity is under half the peak, ``ring``
  when the peak lies off the axis (past half the HWHM) and the axis is under
  ``RING_AXIS_SHARE`` of it.

`chunk_noise` reads the noise from the spread of a configuration's chunks,
and `rms_against` compares a cut with a digitised curve, both normalised to
their peaks.
===============================================================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

#: The default bins: theta by 0.5 deg, phi in 24 sectors of 15 deg.
THETA_BIN_DEG = 0.5
PHI_BINS = 24
#: 1 W/sr is 1 W/m² on a sphere of 1 m, which is 0.1 mW/cm².
MW_CM2_AT_1M_PER_W_SR = 0.1
#: The on-axis intensity is the mean within this angle of the axis (a few bins: one is noisy).
ON_AXIS_DEG = 1.0
#: The uniformity is read within this share of the HWHM.
UNIFORM_SHARE = 0.8
#: A peak off the axis past this share of the HWHM, with the axis under RING_AXIS_SHARE of it, is a ring.
RING_PEAK_SHARE, RING_AXIS_SHARE = 0.5, 0.8
#: The curve's noise is read where it is above this share of its peak.
NOISE_MIN_SHARE = 0.05


@dataclass
class FarFieldTally:
    """Flux in (theta, phi) bins of the forward hemisphere, and where the rest went.

    Attributes:
        flux: The flux in each bin, W, shape (90 / bin_deg, phi_bins).
        bin_deg: The theta bins' width, deg.
        source_w: The flux launched, W.
        losses: The flux not in the far field, by cause, W (``"backward"``: left at
            90 deg or more from the axis; the tracer's own causes as it names them).
        rays: The rays launched.
        sim_s: The seconds spent tracing.
        max_deg: The bins' reach from the axis: 90 (the forward hemisphere) or 180 (the whole sphere).
    """

    flux: np.ndarray
    bin_deg: float = THETA_BIN_DEG
    source_w: float = 0.0
    losses: Dict[str, float] = field(default_factory=dict)
    rays: int = 0
    sim_s: float = 0.0
    max_deg: float = 90.0

    def __post_init__(self) -> None:
        self.flux = np.asarray(self.flux, dtype=float)
        self.max_deg = float(self.max_deg)
        if self.max_deg not in (90.0, 180.0):
            raise ValueError(f"max_deg is 90 or 180, got {self.max_deg}")
        n = 90.0 / self.bin_deg if self.bin_deg > 0 else 0.5
        if self.bin_deg <= 0 or abs(n - round(n)) > 1e-9:
            raise ValueError(f"bin_deg must divide 90, got {self.bin_deg}")
        rings = round(self.max_deg / self.bin_deg)
        if self.flux.ndim != 2 or self.flux.shape[0] != rings or self.flux.shape[1] < 1:
            raise ValueError(f"flux must be ({rings}, phi_bins), got {self.flux.shape}")

    @classmethod
    def empty(cls, bin_deg: float = THETA_BIN_DEG, phi_bins: int = PHI_BINS,
              max_deg: float = 90.0) -> "FarFieldTally":
        return cls(np.zeros((round(max_deg / bin_deg), int(phi_bins))), bin_deg, max_deg=max_deg)

    # --- bins -------------------------------------------------------------------------------

    @property
    def phi_bins(self) -> int:
        return int(self.flux.shape[1])

    @property
    def theta_edges_deg(self) -> np.ndarray:
        return np.arange(self.flux.shape[0] + 1) * self.bin_deg

    @property
    def theta_deg(self) -> np.ndarray:
        """The theta bins' centres, deg."""
        e = self.theta_edges_deg
        return (e[:-1] + e[1:]) / 2.0

    @property
    def phi_deg(self) -> np.ndarray:
        """The phi bins' centres, deg, from -180."""
        w = 360.0 / self.phi_bins
        return -180.0 + (np.arange(self.phi_bins) + 0.5) * w

    def ring_solid_angles(self) -> np.ndarray:
        """Each theta ring's exact solid angle, sr."""
        e = np.radians(self.theta_edges_deg)
        return 2.0 * math.pi * (np.cos(e[:-1]) - np.cos(e[1:]))

    def solid_angles(self) -> np.ndarray:
        """Each bin's exact solid angle, sr, shape of ``flux``."""
        return np.repeat(self.ring_solid_angles()[:, None] / self.phi_bins, self.phi_bins, axis=1)

    # --- filling and merging ----------------------------------------------------------------

    def add_rays(self, directions: Any, flux: Any, axis: Sequence[float] = (0.0, 0.0, 1.0)) -> None:
        """Bin rays leaving the scene by their direction: over 0-90 deg the forward ones in the histogram
        and the rest as ``losses["backward"]``; over 0-180 deg all of them. phi is measured about ``axis``
        from the world's x (or y, if the axis is along x), as Optiland's far-field detector measures it
        for +z."""
        d = np.asarray(directions, dtype=float).reshape(-1, 3)
        f = np.asarray(flux, dtype=float).reshape(-1)
        a = np.asarray(axis, dtype=float)
        a = a / np.linalg.norm(a)
        ref = np.array([1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        ex = ref - (ref @ a) * a
        ex /= np.linalg.norm(ex)
        ey = np.cross(a, ex)
        cz = d @ a
        fwd = cz > 0.0 if self.max_deg == 90.0 else np.ones(len(cz), dtype=bool)
        if self.max_deg == 90.0:
            self.losses["backward"] = self.losses.get("backward", 0.0) + float(f[~fwd].sum())
        theta = np.degrees(np.arccos(np.clip(cz[fwd], -1.0, 1.0)))
        phi = np.degrees(np.arctan2(d[fwd] @ ey, d[fwd] @ ex))
        i = np.clip((theta / self.bin_deg).astype(int), 0, self.flux.shape[0] - 1)
        j = np.clip(((phi + 180.0) / (360.0 / self.phi_bins)).astype(int), 0, self.phi_bins - 1)
        np.add.at(self.flux, (i, j), f[fwd])

    def _check_same_bins(self, other: "FarFieldTally") -> None:
        if other.bin_deg != self.bin_deg or other.flux.shape != self.flux.shape or other.max_deg != self.max_deg:
            raise ValueError(f"the tallies' bins differ: {self.bin_deg} deg x {self.flux.shape} to {self.max_deg} "
                             f"against {other.bin_deg} deg x {other.flux.shape} to {other.max_deg}")

    def __add__(self, other: "FarFieldTally") -> "FarFieldTally":
        self._check_same_bins(other)
        losses = dict(self.losses)
        for k, v in other.losses.items():
            losses[k] = losses.get(k, 0.0) + v
        return FarFieldTally(self.flux + other.flux, self.bin_deg, self.source_w + other.source_w, losses,
                             self.rays + other.rays, self.sim_s + other.sim_s, self.max_deg)

    @classmethod
    def merge(cls, tallies: Sequence["FarFieldTally"]) -> "FarFieldTally":
        """The sum of tallies of the same bins (a configuration's chunks)."""
        if not tallies:
            raise ValueError("no tallies to merge")
        out = tallies[0]
        for t in tallies[1:]:
            out = out + t
        return out

    def to_dict(self) -> Dict[str, Any]:
        """Plain JSON: what a job returns."""
        return {"flux": self.flux.tolist(), "bin_deg": self.bin_deg, "source_w": self.source_w,
                "losses": dict(self.losses), "rays": self.rays, "sim_s": self.sim_s, "max_deg": self.max_deg}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "FarFieldTally":
        """A tally from ``to_dict``'s JSON; one stored without ``max_deg`` is a 0-90 deg tally."""
        return cls(np.asarray(d["flux"], dtype=float), float(d["bin_deg"]), float(d.get("source_w", 0.0)),
                   {k: float(v) for k, v in (d.get("losses") or {}).items()}, int(d.get("rays", 0)),
                   float(d.get("sim_s", 0.0)), float(d.get("max_deg", 90.0)))

    def forward_half(self) -> "FarFieldTally":
        """The 0-90 deg tally the same rays make: a 0-180 deg tally's back half booked as
        ``losses["backward"]``. A 0-90 deg tally is returned as it is."""
        if self.max_deg == 90.0:
            return self
        k = round(90.0 / self.bin_deg)
        losses = dict(self.losses)
        losses["backward"] = losses.get("backward", 0.0) + float(self.flux[k:].sum())
        return FarFieldTally(self.flux[:k].copy(), self.bin_deg, self.source_w, losses, self.rays, self.sim_s)

    # --- reading ----------------------------------------------------------------------------

    @property
    def forward_w(self) -> float:
        """The flux leaving within 90 deg of the axis, W."""
        return float(self.flux[:round(90.0 / self.bin_deg)].sum())

    @property
    def backward_w(self) -> float:
        """The flux leaving at 90 deg or more from the axis, W: binned (0-180) or booked (0-90)."""
        return float(self.flux[round(90.0 / self.bin_deg):].sum()) + float(self.losses.get("backward", 0.0))

    @property
    def binned_w(self) -> float:
        """The flux in the histogram, W."""
        return float(self.flux.sum())

    def intensity_w_sr(self) -> np.ndarray:
        """I(theta, phi), W/sr, shape of ``flux``."""
        return self.flux / self.solid_angles()

    def cut_w_sr(self) -> Tuple[np.ndarray, np.ndarray]:
        """I(theta) averaged round the axis: (theta centres in deg, W/sr)."""
        return self.theta_deg, self.flux.sum(axis=1) / self.ring_solid_angles()

    def power_within_w(self, deg: float) -> float:
        """The flux within ``deg`` of the axis, W (whole bins: ``deg`` is rounded to a bin edge)."""
        k = int(round(deg / self.bin_deg))
        return float(self.flux[:k].sum())


def mw_cm2_at_1m(intensity_w_sr: Any) -> Any:
    """Intensity (W/sr) as irradiance on a sphere of 1 m, mW/cm²."""
    return np.asarray(intensity_w_sr, dtype=float) * MW_CM2_AT_1M_PER_W_SR


def _outer_crossing(theta: np.ndarray, cut: np.ndarray, level: float) -> float:
    """The largest angle at which ``cut`` comes down through ``level``, interpolated; NaN if it never
    falls below it inside the histogram."""
    above = np.flatnonzero(cut >= level)
    if above.size == 0:
        return float("nan")
    k = int(above[-1])
    if k + 1 >= cut.size:
        return float("nan")
    a, b = cut[k], cut[k + 1]
    return float(theta[k] + (theta[k + 1] - theta[k]) * (a - level) / (a - b))


def on_axis_w_sr(tally: FarFieldTally, deg: float = ON_AXIS_DEG) -> float:
    """The mean intensity within ``deg`` of the axis, W/sr (at least the first ring)."""
    k = max(1, int(round(deg / tally.bin_deg)))
    return float(tally.flux[:k].sum() / tally.ring_solid_angles()[:k].sum())


def beam_metrics(tally: FarFieldTally, within_deg: float = 40.0) -> Dict[str, Any]:
    """The beam's figures from its phi-averaged cut (see the module's docstring), over the forward
    hemisphere whatever the tally's reach (a 0-180 deg tally's back half is ``lost_backward_w``).

    Returns:
        ``source_w``, ``forward_w``, ``within_w``, ``efficiency`` (forward over launched),
        ``efficiency_within``, ``within_deg``, ``peak_mw_cm2_1m``, ``peak_deg``,
        ``on_axis_mw_cm2_1m``, ``fwhm_deg``, ``fw10_deg``, ``uniformity_rms``, ``dark_centre``,
        ``ring``, and the losses as ``lost_<cause>_w``.
    """
    tally = tally.forward_half()          # the beam is read from the forward hemisphere
    theta, cut = tally.cut_w_sr()
    src = tally.source_w
    k = int(np.argmax(cut))
    peak = float(cut[k])
    axis = on_axis_w_sr(tally)
    out: Dict[str, Any] = {"source_w": src, "forward_w": tally.forward_w, "within_deg": float(within_deg),
                           "within_w": tally.power_within_w(within_deg),
                           "efficiency": tally.forward_w / src if src > 0 else float("nan"),
                           "efficiency_within": tally.power_within_w(within_deg) / src if src > 0 else float("nan"),
                           "peak_mw_cm2_1m": float(mw_cm2_at_1m(peak)), "peak_deg": float(theta[k]),
                           "on_axis_mw_cm2_1m": float(mw_cm2_at_1m(axis))}
    half = _outer_crossing(theta, cut, 0.5 * peak)
    tenth = _outer_crossing(theta, cut, 0.1 * peak)
    out["fwhm_deg"], out["fw10_deg"] = 2.0 * half, 2.0 * tenth
    if peak > 0 and math.isfinite(half):
        sel = theta <= UNIFORM_SHARE * half
        if not sel.any():
            sel = np.zeros_like(theta, dtype=bool)
            sel[0] = True
        w = tally.ring_solid_angles()[sel]
        mean = float(np.average(cut[sel], weights=w))
        out["uniformity_rms"] = float(math.sqrt(np.average((cut[sel] - mean) ** 2, weights=w)) / mean)
    else:
        out["uniformity_rms"] = float("nan")
    out["dark_centre"] = bool(peak > 0 and axis < 0.5 * peak)
    out["ring"] = bool(peak > 0 and math.isfinite(half) and theta[k] > RING_PEAK_SHARE * half
                       and axis < RING_AXIS_SHARE * peak)
    for cause, w in sorted(tally.losses.items()):
        out[f"lost_{cause}_w"] = float(w)
    return out


def chunk_noise(tallies: Sequence[FarFieldTally]) -> Dict[str, float]:
    """The merged cut's noise from its chunks' spread, in % (the standard error of the chunks' mean,
    each chunk per watt launched): at the peak, relative to it; and the rms over the bins above
    `NOISE_MIN_SHARE` of the peak, as a share of the peak. NaN for fewer than two chunks."""
    if len(tallies) < 2:
        return {"peak_rel_noise_pct": float("nan"), "curve_noise_pct_of_peak": float("nan")}
    curves = np.array([t.forward_half().cut_w_sr()[1] / t.source_w for t in tallies])
    mean = curves.mean(axis=0)
    k = int(np.argmax(mean))
    se = curves.std(axis=0, ddof=1) / math.sqrt(len(tallies))
    sel = mean > NOISE_MIN_SHARE * mean[k]
    return {"peak_rel_noise_pct": float(100.0 * se[k] / mean[k]),
            "curve_noise_pct_of_peak": float(100.0 * math.sqrt(float(np.mean(se[sel] ** 2))) / mean[k])}


def rms_against(theta_deg: Any, intensity: Any, ref_theta_deg: Any, ref_intensity: Any,
                to_deg: Optional[float] = None) -> float:
    """The rms difference of two curves, each over its own peak, at the reference's angles
    (up to ``to_deg``, and within the first curve's range)."""
    th, i = np.asarray(theta_deg, float), np.asarray(intensity, float)
    rt, ri = np.asarray(ref_theta_deg, float), np.asarray(ref_intensity, float)
    keep = (rt >= th[0]) & (rt <= th[-1]) & np.isfinite(ri)
    if to_deg is not None:
        keep &= rt <= to_deg
    if not keep.any() or i.max() <= 0 or np.nanmax(ri) <= 0:
        return float("nan")
    ours = np.interp(rt[keep], th, i) / i.max()
    return float(np.sqrt(np.mean((ours - ri[keep] / np.nanmax(ri)) ** 2)))


__all__ = ["FarFieldTally", "MW_CM2_AT_1M_PER_W_SR", "PHI_BINS", "THETA_BIN_DEG", "beam_metrics", "chunk_noise",
           "mw_cm2_at_1m", "on_axis_w_sr", "rms_against"]
