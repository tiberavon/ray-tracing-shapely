"""
Python-specific module: image quality -- the rules a lens's image is specified by: focus and shift per wave, peak to RMS, Strehl, the MTF of a pupil, bars and pixels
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
Image quality as rules (Shannon, *The Art and Science of Optical Design*, ch. 3-4)
===============================================================================
Beside `evaluation` (the Airy pattern, Shack's Strehl, the aberration-free
MTF): the rules a designer turns a specification into a wavefront budget with.

- `focus_per_wave_mm`, `lateral_shift_per_wave_mm`, `defocus_waves`: the
  focus change 8λF²/n′ and the lateral shift 2λF/n′ that one wave of defocus or
  tilt at the pupil's edge stands for.
- `PEAK_TO_RMS`, `peak_to_rms`: an aberration's coefficient over the RMS of the
  wavefront it leaves once focus and tilt are set best.
- `strehl_marechal` (1 − (2πσ)²) and `strehl_empirical` (exp(−(σ/0.148)²)),
  beside `evaluation.strehl_from_rms`; `defocus_strehl`, the exact value for
  defocus alone, and `pupil_strehl` for any pupil.
- `diffraction_transfer` (Ω, normalised to the cut-off 1/(λF)),
  `aberration_transfer` and `approximate_mtf` (an empirical product of the two,
  Shannon 1994), `rms_for_mtf` (the RMS it allows).
- `obscured_transfer`: the closed form for a circular pupil with a central
  obscuration.
- `pupil_otf`, `pupil_mtf`: the OTF of any pupil by its autocorrelation on a
  grid: a wavefront (`primary_wavefront` from wave coefficients), an obscuration
  and an amplitude (`gaussian_amplitude`). `geometric_defocus_mtf`: the large
  defocus limit, 2J₁(8πΩW020)/(8πΩW020).
- `square_wave_response` (Coltman's series from the MTF), `bar_target_spectrum`
  and `bar_target_image` (bars through an MTF).
- `pixel_mtf`: a pixel's own transfer function, |sinc|.
- `airy_radius_for_energy`, `largest_f_number_for_energy`: an energy
  specification ("70 % within 20 µm") against a perfect lens.

Spatial frequencies are in line pairs per mm unless named Ω (relative to the
cut-off); wavelengths in µm; lengths in mm unless named _um.

Only numpy.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Callable, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

from .evaluation import airy_encircled_energy, bessel_j

Pupil = Callable[[np.ndarray, np.ndarray], np.ndarray]

#: The coefficient over the RMS each aberration leaves with focus and tilt set best (piston always): Zernike's norms.
#: Defocus alone keeps its focus (it is the focus).
PEAK_TO_RMS: Dict[str, float] = {
    "defocus": math.sqrt(12.0),                 # ρ²
    "spherical3": math.sqrt(180.0),             # ρ⁴ with the best focus
    "coma3": math.sqrt(72.0),                   # ρ³cos θ with the best tilt
    "astigmatism3": math.sqrt(24.0),            # ρ²cos²θ with the best focus
    "spherical5": 20.0 * math.sqrt(7.0),        # ρ⁶ with the best third order and focus
}

#: Shannon's empirical Strehl scale, exp(−(σ/0.148)²) (eq. 4.46).
EMPIRICAL_STREHL_SCALE = 0.148
#: The RMS, in waves, at which the empirical aberration transfer factor reaches zero at mid-frequency (eq. 4.47).
ATF_SCALE = 0.18


def _positive(name: str, value: float) -> float:
    if not value > 0:
        raise ValueError(f"{name} must be positive, got {value}")
    return float(value)


# --- focus and shift per wave -------------------------------------------------------------------------------------

def focus_per_wave_mm(wavelength_um: float, f_number: float, n: float = 1.0) -> float:
    """The axial focus shift that one wave of defocus at the pupil's edge stands for, mm: 8λF²/n′ (eq. 3.21)."""
    return 8.0 * _positive("wavelength_um", wavelength_um) * 1e-3 * _positive("f_number", f_number) ** 2 / n


def lateral_shift_per_wave_mm(wavelength_um: float, f_number: float, n: float = 1.0) -> float:
    """The lateral image shift that one wave of tilt at the pupil's edge stands for, mm: 2λF/n′ (eq. 3.21)."""
    return 2.0 * _positive("wavelength_um", wavelength_um) * 1e-3 * _positive("f_number", f_number) / n


def defocus_waves(dz_mm: float, wavelength_um: float, f_number: float, n: float = 1.0) -> float:
    """The defocus coefficient W020, waves at the pupil's edge, of a focus shift dz: n′dz/(8λF²) (eq. 4.19, magnitude
    sign as dz)."""
    return dz_mm / focus_per_wave_mm(wavelength_um, f_number, n)


def peak_to_rms(term: str) -> float:
    """`PEAK_TO_RMS` by name.

    Raises:
        ValueError: A term not listed.
    """
    if term not in PEAK_TO_RMS:
        raise ValueError(f"unknown term {term!r}: one of {sorted(PEAK_TO_RMS)}")
    return PEAK_TO_RMS[term]


# --- Strehl ratio -------------------------------------------------------------------------------------------------

def strehl_marechal(sigma_waves: float) -> float:
    """Maréchal's 1 − (2πσ)² (eq. 4.44); good below about 0.1 wave, negative past 1/(2π)."""
    return 1.0 - (2.0 * math.pi * sigma_waves) ** 2


def strehl_empirical(sigma_waves: float) -> float:
    """Shannon's empirical exp(−(σ/0.148)²) ≅ exp(−46σ²) (eq. 4.46)."""
    return math.exp(-(sigma_waves / EMPIRICAL_STREHL_SCALE) ** 2)


def defocus_strehl(w020_waves: float) -> float:
    """The exact Strehl ratio of defocus alone, W020 waves at the edge of a uniform circular pupil:
    [sin(πW020)/(πW020)]²."""
    return float(np.sinc(w020_waves)) ** 2


# --- transfer functions in closed form ----------------------------------------------------------------------------

def diffraction_transfer(omega: float) -> float:
    """The MTF of an aberration-free circular pupil (the DTF), Ω = ν/ν_cut = νλF:
    (2/π)[acos Ω − Ω√(1 − Ω²)], 0 from Ω = 1."""
    w = abs(float(omega))
    if w >= 1.0:
        return 0.0
    return 2.0 / math.pi * (math.acos(w) - w * math.sqrt(1.0 - w * w))


def aberration_transfer(omega: float, rms_waves: float) -> float:
    """Shannon's empirical aberration transfer factor, 1 − (σ/0.18)²(1 − 4(Ω − 0.5)²) (eq. 4.47)."""
    return 1.0 - (rms_waves / ATF_SCALE) ** 2 * (1.0 - 4.0 * (abs(float(omega)) - 0.5) ** 2)


def approximate_mtf(omega: float, rms_waves: float) -> float:
    """The empirical MTF of a lens with σ waves RMS, DTF × ATF, a negative value taken as 0 (eq. 4.47)."""
    return max(0.0, diffraction_transfer(omega) * aberration_transfer(omega, rms_waves))


def rms_for_mtf(omega: float, mtf: float) -> float:
    """The RMS, waves, that `approximate_mtf` allows for an MTF of ``mtf`` at Ω.

    Raises:
        ValueError: An MTF the aberration-free lens does not reach at Ω, or Ω outside (0, 1).
    """
    if not 0.0 < omega < 1.0:
        raise ValueError(f"omega must be in (0, 1), got {omega}")
    d = diffraction_transfer(omega)
    if not 0.0 <= mtf <= d:
        raise ValueError(f"an MTF of {mtf} at omega {omega}: the aberration-free lens gives {d:.4f}")
    return ATF_SCALE * math.sqrt((1.0 - mtf / d) / (1.0 - 4.0 * (omega - 0.5) ** 2))


def obscured_transfer(omega: float, obscuration: float) -> float:
    """The MTF of an aberration-free annular pupil, its central obscuration ε the ratio of diameters (O'Neill, 1956).

    Raises:
        ValueError: ε outside [0, 1).
    """
    e = float(obscuration)
    if not 0.0 <= e < 1.0:
        raise ValueError(f"the obscuration is a ratio of diameters in [0, 1), got {e}")
    v = abs(float(omega))
    if v >= 1.0:
        return 0.0
    if e == 0.0:
        return diffraction_transfer(v)
    a = 2.0 / math.pi * (math.acos(v) - v * math.sqrt(1.0 - v * v))
    b = 0.0
    if v < e:
        x = v / e
        b = 2.0 * e * e / math.pi * (math.acos(x) - x * math.sqrt(1.0 - x * x))
    if v <= (1.0 - e) / 2.0:
        c = -2.0 * e * e
    elif v < (1.0 + e) / 2.0:
        phi = math.acos(max(-1.0, min(1.0, (1.0 + e * e - 4.0 * v * v) / (2.0 * e))))
        c = (-2.0 * e * e + 2.0 * e / math.pi * math.sin(phi) + (1.0 + e * e) / math.pi * phi
             - 2.0 * (1.0 - e * e) / math.pi * math.atan((1.0 + e) / (1.0 - e) * math.tan(phi / 2.0)))
    else:
        c = 0.0
    return (a + b + c) / (1.0 - e * e)


# --- the OTF of any pupil, by its autocorrelation -----------------------------------------------------------------

def primary_wavefront(W: Mapping[str, float], H: float = 1.0) -> Pupil:
    """The primary wavefront at field H as a function of the pupil's (x, y), y meridional, in waves:
    W020ρ² + W040ρ⁴ + W131Hρ³cos θ + W222H²ρ²cos²θ + W220H²ρ² + W311H³ρcos θ (keys as `evaluation.PRIMARY_TERMS`;
    a missing key is 0).

    Raises:
        ValueError: A key that is not a primary term.
    """
    known = ("W020", "W040", "W131", "W222", "W220", "W311")
    for k in W:
        if k not in known:
            raise ValueError(f"unknown wave coefficient {k!r}: one of {known}")
    w = {k: float(W.get(k, 0.0)) for k in known}

    def wavefront(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        r2 = x * x + y * y
        return (w["W020"] * r2 + w["W040"] * r2 * r2 + w["W131"] * H * r2 * y + w["W222"] * H * H * y * y
                + w["W220"] * H * H * r2 + w["W311"] * H ** 3 * y)
    return wavefront


def gaussian_amplitude(edge_intensity: float) -> Pupil:
    """A Gaussian amplitude across the pupil whose intensity at the edge is ``edge_intensity`` of the centre's.

    Raises:
        ValueError: An edge intensity outside (0, 1].
    """
    if not 0.0 < edge_intensity <= 1.0:
        raise ValueError(f"the edge intensity is a fraction in (0, 1], got {edge_intensity}")
    a = -math.log(edge_intensity) / 2.0
    return lambda x, y: np.exp(-a * (x * x + y * y))


def pupil_otf(omegas: Sequence[float], *, wavefront: Optional[Pupil] = None, obscuration: float = 0.0,
              amplitude: Optional[Pupil] = None, azimuth_deg: float = 0.0, samples: int = 256) -> np.ndarray:
    """The OTF of a circular pupil at relative frequencies Ω (1 at the cut-off), by its autocorrelation on a grid.

    The pupil is sampled at ``samples`` points across its diameter, zero-padded and autocorrelated by FFT; a lag of
    k samples is Ω = k/``samples``, read between lags linearly. The OTF is normalised to 1 at Ω = 0.

    Args:
        wavefront: W(x, y), waves, over the unit pupil (y meridional).
        obscuration: a central obscuration, the ratio of diameters.
        amplitude: the amplitude across the pupil (its square is the intensity).
        azimuth_deg: the frequency's direction from the pupil's x axis (90: along y, the meridional section).
        samples: points across the diameter; the error is of order 1/samples.

    Raises:
        ValueError: Fewer than 32 samples, an obscuration outside [0, 1), or Ω below 0.
    """
    if samples < 32:
        raise ValueError(f"at least 32 samples across the pupil, got {samples}")
    if not 0.0 <= obscuration < 1.0:
        raise ValueError(f"the obscuration is a ratio of diameters in [0, 1), got {obscuration}")
    om = np.asarray(omegas, dtype=float)
    if np.any(om < 0):
        raise ValueError("relative frequencies are at least 0")
    n = int(samples)
    c = (np.arange(n) + 0.5) / n * 2.0 - 1.0
    u, v = np.meshgrid(c, c, indexing="xy")              # u along the frequency's direction
    t = math.radians(azimuth_deg)
    x, y = u * math.cos(t) - v * math.sin(t), u * math.sin(t) + v * math.cos(t)
    r2 = x * x + y * y
    inside = (r2 <= 1.0) & (r2 >= obscuration ** 2)
    p = inside.astype(complex)
    if amplitude is not None:
        p = p * amplitude(x, y)
    if wavefront is not None:
        p = p * np.exp(2j * math.pi * wavefront(x, y))
    m = 2 * n
    f = np.fft.fft2(p, s=(m, m))
    ac = np.fft.ifft2(f * np.conj(f))
    row = ac[0, :n + 1] / ac[0, 0]                       # lags 0 … n along u
    k = om * n
    k0 = np.clip(np.floor(k).astype(int), 0, n)
    k1 = np.clip(k0 + 1, 0, n)
    frac = k - k0
    out = (1 - frac) * row[k0] + frac * row[k1]
    out[om >= 1.0] = 0.0
    return out


def pupil_mtf(omegas: Sequence[float], **kw) -> np.ndarray:
    """|`pupil_otf`|: the MTF."""
    return np.abs(pupil_otf(omegas, **kw))


def pupil_strehl(*, wavefront: Optional[Pupil] = None, obscuration: float = 0.0,
                 amplitude: Optional[Pupil] = None, samples: int = 256) -> float:
    """The Strehl ratio of a pupil: the peak of its point image over that of the same pupil without the wavefront,
    |Σ A e^{2πiW}|² / (Σ A)² over the pupil's samples."""
    if samples < 32:
        raise ValueError(f"at least 32 samples across the pupil, got {samples}")
    c = (np.arange(samples) + 0.5) / samples * 2.0 - 1.0
    x, y = np.meshgrid(c, c, indexing="xy")
    r2 = x * x + y * y
    a = ((r2 <= 1.0) & (r2 >= obscuration ** 2)).astype(float)
    if amplitude is not None:
        a = a * amplitude(x, y)
    phase = np.exp(2j * math.pi * wavefront(x, y)) if wavefront is not None else 1.0
    return float(abs(np.sum(a * phase)) ** 2 / np.sum(a) ** 2)


def geometric_defocus_mtf(omega: float, w020_waves: float) -> float:
    """The geometrical MTF of a defocused lens, the transform of its uniform blur circle:
    2J₁(8πΩW020)/(8πΩW020) (eq. 4.21); close to the true MTF at low Ω once the defocus is a wave or more."""
    x = 8.0 * math.pi * abs(float(omega)) * w020_waves
    if abs(x) < 1e-12:
        return 1.0
    return 2.0 * bessel_j(1, x) / x


# --- bars and pixels ----------------------------------------------------------------------------------------------

def square_wave_response(mtf: Callable[[float], float], frequency: float, terms: int = 200) -> float:
    """The contrast of an infinite square-wave (bar) target of ``frequency`` from the sine-wave MTF, Coltman's
    series (4/π)[M(ν) − M(3ν)/3 + M(5ν)/5 − …]."""
    total = 0.0
    for j in range(terms):
        k = 2 * j + 1
        total += (-1) ** j * mtf(k * frequency) / k
    return 4.0 / math.pi * total


def bar_target_spectrum(frequency: float, period: float, bars: int = 3) -> float:
    """The spectrum of ``bars`` equal bars, each half a ``period`` wide, a period apart, normalised to 1 at zero
    frequency: sinc(νw)·Σ cos terms / bars, w = period/2 (real: the target is centred)."""
    if bars < 1:
        raise ValueError(f"at least one bar, got {bars}")
    w = _positive("period", period) / 2.0
    s = float(np.sinc(frequency * w))
    centres = (np.arange(bars) - (bars - 1) / 2.0) * period
    return s * float(np.sum(np.cos(2.0 * math.pi * frequency * centres))) / bars


def bar_target_image(mtf: Callable[[np.ndarray], np.ndarray], period: float, *, bars: int = 3,
                     samples: int = 4096, extent: float = 4.0) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The image of ``bars`` bright bars on a dark ground through a lens of the given MTF (no phase), along x.

    Args:
        mtf: the MTF as a function of frequency (array in, array out; same unit as 1/period).
        period: the bars' period (bar plus space).
        extent: the window, in units of the target's length.

    Returns:
        (x, object, image), the object 0 or 1.
    """
    _positive("period", period)
    length = (bars - 0.5) * period
    span = extent * length
    x = (np.arange(samples) - samples / 2) * span / samples
    centres = (np.arange(bars) - (bars - 1) / 2.0) * period
    obj = np.zeros(samples)
    for c in centres:
        obj[np.abs(x - c) <= period / 4.0] = 1.0
    nu = np.fft.fftfreq(samples, d=span / samples)
    img = np.real(np.fft.ifft(np.fft.fft(obj) * np.asarray(mtf(np.abs(nu)), dtype=float)))
    return x, obj, img


def pixel_mtf(frequency: float, pixel_um: float) -> float:
    """The MTF of a square pixel ``pixel_um`` wide (its sensitive width), |sin(πνa)/(πνa)|; 2/π at the Nyquist
    frequency of a pixel as wide as its pitch."""
    a = _positive("pixel_um", pixel_um) * 1e-3
    return abs(float(np.sinc(frequency * a)))


# --- energy within a circle ---------------------------------------------------------------------------------------

def airy_radius_for_energy(fraction: float) -> float:
    """The radius, in units of λ·F/#, within which a perfect lens puts ``fraction`` of the energy.

    Raises:
        ValueError: A fraction outside (0, 0.95]: past it the radius lies in the far rings and is poorly defined.
    """
    if not 0.0 < fraction <= 0.95:
        raise ValueError(f"the fraction is in (0, 0.95], got {fraction}")
    lo, hi = 0.0, 20.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if airy_encircled_energy(mid) < fraction:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def largest_f_number_for_energy(fraction: float, diameter_um: float, wavelength_um: float) -> float:
    """The largest F-number at which a perfect lens puts ``fraction`` of a point's energy within a circle of
    ``diameter_um`` (a specification such as "70 % within 20 µm")."""
    return (_positive("diameter_um", diameter_um) / 2.0
            / (airy_radius_for_energy(fraction) * _positive("wavelength_um", wavelength_um)))


__all__ = ["ATF_SCALE", "EMPIRICAL_STREHL_SCALE", "PEAK_TO_RMS", "aberration_transfer", "airy_radius_for_energy",
           "approximate_mtf", "bar_target_image", "bar_target_spectrum", "defocus_strehl", "defocus_waves",
           "diffraction_transfer", "geometric_defocus_mtf",
           "focus_per_wave_mm", "gaussian_amplitude", "largest_f_number_for_energy", "lateral_shift_per_wave_mm",
           "obscured_transfer", "peak_to_rms", "pixel_mtf", "primary_wavefront", "pupil_mtf", "pupil_otf", "pupil_strehl",
           "rms_for_mtf", "square_wave_response", "strehl_empirical", "strehl_marechal"]
