"""
Python-specific module: operating point -- where a finished lens is used: its depth of focus at a contrast, the F-number from which it stays diffraction limited, its aperture of best contrast, and a finite-conjugate lens's track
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
A finished lens's operating point (Shannon, *The Art and Science of Optical Design*, §7.1.3)
===============================================================================
Once a lens is designed, a few readings say how it is to be used. Each is
read here from curves a ray trace has already sampled:

- `depth_at_contrast(shifts, curves, threshold)`: the working depth of focus,
  the focus range over which every curve (an MTF at each field and azimuth,
  through focus) stays at or above a contrast; and the focus where the worst
  of them is best.
- `diffraction_limited_from(f_numbers, rms_waves, limit)`: the F-number from
  which the lens is, and remains, diffraction limited: the worst field's RMS
  wavefront at or below Maréchal's 1/14 wave from there on.
- `best_aperture(f_numbers, contrasts)`: the F-number at which the contrast
  at one frequency peaks, aberrations falling and diffraction rising as the
  lens is stopped down.
- `principal_separation(efl, ffl, bfl, overall_length)`: the distance from the
  front principal point to the rear one, from the four first-order numbers a
  listing prints.
- `conjugate_track(f, m, separation)`: the object and image distances from the
  principal points and the total track of a lens of focal length f working at
  magnification m. With the track, the magnification and the focal length all
  fixed, the separation is fixed too: zero for a 10x viewer whose track is
  f(2 − m − 1/m).

The F-number at a conjugate is `layout.working_f_number`: F(1 − m/m_p) at
the image, which the rule F(1 + |m|) is with the pupils taken as equal.

Focus shifts, distances and lengths in mm; a magnification is negative for a
real, inverted image. Pure Python.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Dict, Optional, Sequence

from .evaluation import MARECHAL_RMS

__all__ = ["best_aperture", "conjugate_track", "depth_at_contrast", "diffraction_limited_from",
           "principal_separation"]


def _increasing(name: str, values: Sequence[float]) -> list:
    v = [float(x) for x in values]
    if len(v) < 2:
        raise ValueError(f"{name} needs at least two samples")
    if any(b <= a for a, b in zip(v, v[1:])):
        raise ValueError(f"{name} must increase")
    return v


def _cross(x0: float, y0: float, x1: float, y1: float, level: float) -> float:
    return x0 + (level - y0) * (x1 - x0) / (y1 - y0)


def depth_at_contrast(shifts: Sequence[float], curves: Sequence[Sequence[float]],
                      threshold: float) -> Dict[str, Optional[float]]:
    """The focus range over which every curve stays at or above ``threshold``.

    Args:
        shifts: the focus positions sampled, increasing.
        curves: one sequence per field and azimuth, a value at each shift.
        threshold: the contrast to hold (Shannon's 0.25).

    Returns:
        ``{"best", "best_value", "low", "high", "depth"}``: the sampled shift where the worst curve is highest and
        that value; the range around it where the worst curve is at or above the threshold, its ends found by
        linear interpolation between samples; and its width. ``low``, ``high`` are None and ``depth`` 0 when no
        sample reaches the threshold. An end at the first or last sample means the range runs beyond the sweep.

    Raises:
        ValueError: shifts not increasing or fewer than two, no curves, or a curve of the wrong length.
    """
    s = _increasing("shifts", shifts)
    if not curves:
        raise ValueError("no curves")
    rows = [[float(v) for v in c] for c in curves]
    if any(len(r) != len(s) for r in rows):
        raise ValueError(f"each curve needs one value per shift ({len(s)})")
    worst = [min(r[i] for r in rows) for i in range(len(s))]
    k = max(range(len(s)), key=lambda i: worst[i])
    out: Dict[str, Optional[float]] = {"best": s[k], "best_value": worst[k], "low": None, "high": None,
                                       "depth": 0.0}
    t = float(threshold)
    if worst[k] < t:
        return out
    lo = k
    while lo > 0 and worst[lo - 1] >= t:
        lo -= 1
    hi = k
    while hi < len(s) - 1 and worst[hi + 1] >= t:
        hi += 1
    low = s[lo] if lo == 0 else _cross(s[lo - 1], worst[lo - 1], s[lo], worst[lo], t)
    high = s[hi] if hi == len(s) - 1 else _cross(s[hi], worst[hi], s[hi + 1], worst[hi + 1], t)
    out.update(low=low, high=high, depth=high - low)
    return out


def diffraction_limited_from(f_numbers: Sequence[float], rms_waves: Sequence[float],
                             limit: float = MARECHAL_RMS) -> Optional[float]:
    """The F-number from which the lens is, and remains, diffraction limited.

    Args:
        f_numbers: increasing (the lens stopped down).
        rms_waves: the worst field's RMS wavefront at each, in waves, the focus set best at each.
        limit: the RMS taken as diffraction limited; Maréchal's 1/14 wave.

    Returns:
        The F-number, interpolated linearly, beyond which every sample is at or below ``limit``: the first sample
        if all are, None if the last is not.

    Raises:
        ValueError: F-numbers not increasing or fewer than two, or one RMS per F-number not given.
    """
    f = _increasing("f_numbers", f_numbers)
    w = [float(x) for x in rms_waves]
    if len(w) != len(f):
        raise ValueError(f"one RMS per F-number ({len(f)}), got {len(w)}")
    if w[-1] > limit:
        return None
    k = len(f) - 1
    while k > 0 and w[k - 1] <= limit:
        k -= 1
    if k == 0:
        return f[0]
    return _cross(f[k - 1], w[k - 1], f[k], w[k], limit)


def best_aperture(f_numbers: Sequence[float], contrasts: Sequence[float]) -> Dict[str, float]:
    """The F-number at which a contrast peaks: the sampled maximum refined by a parabola through it and its two
    neighbours (in F-number), kept within them.

    Returns:
        ``{"f_number", "contrast", "interior"}``: ``interior`` False when the maximum is at an end of the sweep
        (no peak inside it; the end is returned).

    Raises:
        ValueError: F-numbers not increasing or fewer than two, or one contrast per F-number not given.
    """
    f = _increasing("f_numbers", f_numbers)
    c = [float(x) for x in contrasts]
    if len(c) != len(f):
        raise ValueError(f"one contrast per F-number ({len(f)}), got {len(c)}")
    k = max(range(len(f)), key=lambda i: c[i])
    if k in (0, len(f) - 1):
        return {"f_number": f[k], "contrast": c[k], "interior": False}
    (x0, x1, x2), (y0, y1, y2) = f[k - 1:k + 2], c[k - 1:k + 2]
    d = (x0 - x1) * (x0 - x2) * (x1 - x2)
    a = (x2 * (y1 - y0) + x1 * (y0 - y2) + x0 * (y2 - y1)) / d
    b = (x2 * x2 * (y0 - y1) + x1 * x1 * (y2 - y0) + x0 * x0 * (y1 - y2)) / d
    if a >= 0.0:
        return {"f_number": x1, "contrast": y1, "interior": True}
    x = min(max(-b / (2.0 * a), x0), x2)
    cc = y0 * (x - x1) * (x - x2) / ((x0 - x1) * (x0 - x2)) + y1 * (x - x0) * (x - x2) / ((x1 - x0) * (x1 - x2)) \
        + y2 * (x - x0) * (x - x1) / ((x2 - x0) * (x2 - x1))
    return {"f_number": x, "contrast": cc, "interior": True}


def principal_separation(efl: float, ffl: float, bfl: float, overall_length: float) -> float:
    """The distance from the front principal point to the rear one, along the light (positive when the rear one
    lies after the front one), from a listing's first-order numbers: the front focus ``ffl`` from the first
    surface (negative before it), the back focus ``bfl`` from the last, the vertex length ``overall_length``.

    Raises:
        ValueError: a focal length that is zero or not finite.
    """
    if not math.isfinite(efl) or efl == 0.0:
        raise ValueError(f"the focal length must be finite and non-zero, got {efl}")
    front = float(ffl) + float(efl)                         # from the first surface
    rear = float(overall_length) + float(bfl) - float(efl)  # from the first surface
    return rear - front


def conjugate_track(f: float, m: float, separation: float = 0.0) -> Dict[str, float]:
    """A lens of focal length ``f`` at magnification ``m``: the object distance before the front principal point
    and the image distance after the rear one (both positive for a real object and image), and the total track
    object to image, ``separation`` (`principal_separation`) included: s = f(1 − 1/m), s′ = f(1 − m).

    Raises:
        ValueError: f not positive, or m zero or not finite.
    """
    if not f > 0.0:
        raise ValueError(f"the focal length must be positive, got {f}")
    if m == 0.0 or not math.isfinite(m):
        raise ValueError(f"the magnification must be finite and non-zero, got {m}")
    s = f * (1.0 - 1.0 / m)
    sp = f * (1.0 - m)
    return {"object_distance": s, "image_distance": sp, "track": s + sp + float(separation)}

