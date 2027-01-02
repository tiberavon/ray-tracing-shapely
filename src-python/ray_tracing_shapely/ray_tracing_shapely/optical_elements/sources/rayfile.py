"""
Python-specific module: rayfile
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
RAYFILE -- a measured LED's rays, read from an IES TM-25 or a Zemax binary file
===============================================================================
An LED maker measures the light leaving a package and ships it as a rayfile:
one record per ray, its start point, its direction and its flux. The rays
are given in the LED's own frame, usually z along its axis, and start in air
outside the package. ``read_rayfile`` returns them as NumPy arrays, in
millimetres and with the file's flux unit; the 2D and the 3D engines both
take their rays from it.

The format is IES TM-25 (binary). The standard is sold, and this reader was
written from files, so it reads only the columns files have shown, and
refuses any other by its flag rather than guessing. The layout, all
little-endian:

    offset   type            field
    0x0000   char[4]         "TM25"
    0x0004   int32           version: 2013
    0x0008   int32           (not decoded; -1 in the files read)
    0x000C   float32         luminous flux, lm (a maker's file: its stated lm)
    0x0010   float32         radiant flux, W
    0x0014   int64           number of rays
    0x001C   char[20]        creation date, "YYYY-MM-DD hh:mm:ss"
    0x0030   (28 bytes)      (not decoded)
    0x0044   float32 x 2     the spectrum's shortest and longest wavelength, nm
    0x004C   (180 bytes)     (not decoded)
    0x0100   int32 x 8       ray-data flags: which columns each ray has
    0x0120   9 x 1000 UTF-32 text fields: product, maker, ...
    0x8DC0   int32 n, then n x (float32 nm, float32 value): the spectrum
             int32           (not decoded; 0), then zeros up to a 32-byte
                             boundary in some files
    then     n_rays records of float32, one column per set flag, in flag
             order

The flags read (``COLUMNS``): 0 the start point, x y z (mm); 1 the
direction (unit); 2 the radiant flux (W) or 4 the luminous flux (lm), one
of the two. A file with another flag set, or with both fluxes, is refused,
naming the flag. The unit is kept: a file in lumens reads as lumens, and
converting it to watts (it needs the spectrum and V(lambda)) is left to the
caller that traces it.

The ray count must fill the rest of the file, after a gap of zeros, and
every direction must be a unit vector. The rays' flux is compared with the
header's, in the file's unit: a disagreement beyond ``FLUX_TOLERANCE`` is
reported in ``Rayfile.flux_check``, not refused (some converted files are
off by orders of magnitude, and the rays are what is traced). "Not decoded"
fields are returned raw in ``Rayfile.header``; nothing uses them.

The second format is Zemax's binary source file (``"zemax_bin"``), the
one makers ship as "ZemaxBin". Its layout is published with the program; this
reader decodes what the published layout and a maker's file agree on, and
refuses the rest by its code. All little-endian, a 208-byte header:

    offset   type            field
    0x0000   int32           identifier: 8675309
    0x0004   uint32          number of rays
    0x0008   char[100]       description (the product, or empty)
    0x006C   float32         source flux
    0x0070   float32         ray-set flux: what the rays should sum to
    0x0074   float32         wavelength, um (a single value; often 0.55)
    0x0078   float32 x 4     inclination and azimuth ranges, degrees (raw)
    0x0088   int32           dimension units: 4, millimetres, read
    0x008C   float32 x 9     location x y z, rotation x y z, scale x y z
    0x00B0   float32 x 4     (unused)
    0x00C0   int32           ray format: 0, flux only, read
    0x00C4   int32           flux type: 0 watts, 1 lumens
    0x00C8   int32 x 2       (reserved)
    then     n_rays records of 7 float32: x y z, l m n, flux

Units other than millimetres, a ray format other than 0 (records with a
wavelength), or a location, rotation or scale other than the identity, are
refused with the field named: no file read here has had them. The file must
be exactly the header and the records. The flux check is against the
ray-set flux. Such a file has no spectrum; its wavelength is in
``Rayfile.header``.

``write_tm25`` writes the same layout, and the variants makers' files have
(the flux in lumens, no spectrum, the ray table aligned further on, a
column the reader has no file for), so tests and examples can make a small
synthetic file; a measured file is the supplier's, used under its
terms, and is never needed by a shipped test.
===============================================================================
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple, Union

import numpy as np

PathLike = Union[str, Path]

MAGIC = b"TM25"
#: The Zemax binary source file's identifier, its first int32.
ZEMAX_ID = 8675309
ZEMAX_MAGIC = struct.pack("<i", ZEMAX_ID)
ZEMAX_HEADER = 208
#: Zemax's dimension-units code read (millimetres), and its flux types.
ZEMAX_MM = 4
ZEMAX_FLUX = {0: "W", 1: "lm"}
#: The formats ``read_rayfile`` reads: the values its ``format`` argument, and a
#: source spec's ``rayfile.format``, take.
FORMATS = ("tm25", "zemax_bin")
VERSION = 2013
#: The ray-data flags of the layout ``write_tm25`` writes by default.
RAY_FLAGS = (1, 1, 1, 0, 0, 0, 0, 0)
#: The columns of each flag a file has shown: start point, direction, one flux.
COLUMNS = {0: 3, 1: 3, 2: 1, 4: 1}
#: The flux column of each unit, by its flag's index: radiant flux is flag 2,
#: luminous flux flag 4 (a maker's file: flags (1, 1, 0, 0, 1, 0, 0, 0), its
#: seventh column the header's lumens shared among the rays).
FLUX_FLAG = {"W": 2, "lm": 4}
#: How far the rays' flux may be from the header's, as a share, and still agree
#: (float32 per-ray values summed: about 1e-6 over a million rays).
FLUX_TOLERANCE = 1e-3
#: A gap longer than the 4 bytes after the spectrum must end on this boundary.
_ALIGN = 32
TEXT_FIELDS = 9
TEXT_CHARS = 1000
_TEXT_START = 0x120
_SPECTRUM_START = _TEXT_START + TEXT_FIELDS * TEXT_CHARS * 4      # 0x8DC0
#: How far a direction's length may be from 1 (float32 rounding is ~1e-7).
UNIT_TOLERANCE = 1e-4


@dataclass(frozen=True)
class Rayfile:
    """A rayfile's rays and what its header says about them.

    Attributes:
        positions: (n, 3) start points, mm, in the LED's frame.
        directions: (n, 3) unit directions.
        flux: (n,) flux per ray, in ``flux_unit``.
        flux_unit: "W" or "lm", as the file gives it.
        spectrum_nm: (k, 2) the file's spectrum, (wavelength nm, relative
            value), or None. One spectrum for every ray.
        name: The product, from the first text field.
        header: Every header field read, decoded or raw.
        path: The file read, if any.
    """

    positions: np.ndarray
    directions: np.ndarray
    flux: np.ndarray
    flux_unit: str = "W"
    spectrum_nm: Optional[np.ndarray] = None
    name: str = ""
    header: Dict[str, Any] = field(default_factory=dict)
    path: Optional[str] = None

    @property
    def n_rays(self) -> int:
        return int(len(self.flux))

    @property
    def total_flux(self) -> float:
        """The sum of the rays' flux, in ``flux_unit``."""
        return float(self.flux.sum())

    @property
    def flux_check(self) -> Optional[Dict[str, Any]]:
        """The rays' flux against the header's, in the file's unit, or None for rays not read from a file.

        ``{"unit", "header", "rays", "ratio", "agrees", "tolerance"}``: ``ratio`` is rays / header (None if
        the header gives none), ``agrees`` whether it is within ``FLUX_TOLERANCE`` of 1.
        """
        return self.header.get("flux_check")

    def subset(self, indices) -> "Rayfile":
        """The same rayfile with only the records ``indices`` (indices or a boolean mask)."""
        idx = np.asarray(indices)
        return Rayfile(positions=self.positions[idx], directions=self.directions[idx], flux=self.flux[idx],
                       flux_unit=self.flux_unit, spectrum_nm=self.spectrum_nm, name=self.name,
                       header=self.header, path=self.path)

    def peak_wavelength_um(self) -> Optional[float]:
        """The spectrum's peak, in micrometres, or None without a spectrum."""
        if self.spectrum_nm is None:
            return None
        return float(self.spectrum_nm[int(np.argmax(self.spectrum_nm[:, 1])), 0]) / 1000.0


def _check_rays(positions: np.ndarray, directions: np.ndarray, flux: np.ndarray, where: str) -> None:
    n = len(flux)
    if positions.shape != (n, 3) or directions.shape != (n, 3):
        raise ValueError(f"{where}: positions and directions must be (n, 3) for n = {n} rays")
    if not (np.all(np.isfinite(positions)) and np.all(np.isfinite(directions)) and np.all(np.isfinite(flux))):
        raise ValueError(f"{where}: a ray has a non-finite value")
    length = np.linalg.norm(directions, axis=1)
    worst = float(np.abs(length - 1.0).max()) if n else 0.0
    if worst > UNIT_TOLERANCE:
        raise ValueError(f"{where}: a direction is {worst:.2e} away from unit length: not a direction, "
                         "or not the layout this reader reads")
    if np.any(flux < 0.0):
        raise ValueError(f"{where}: a ray has negative flux")


def sniff_format(path: PathLike) -> Optional[str]:
    """The format of ``FORMATS`` a file's first four bytes name, or None."""
    with open(path, "rb") as f:
        head = f.read(4)
    return "tm25" if head == MAGIC else "zemax_bin" if head == ZEMAX_MAGIC else None


def read_rayfile(path: PathLike, format: Optional[str] = None) -> Rayfile:
    """Read a rayfile.

    Args:
        path: The file.
        format: One of ``FORMATS``, or None to tell by its first four bytes
            (``sniff_format``).

    Returns:
        A ``Rayfile``, its arrays float64.

    Raises:
        ValueError: If the format is not one this reader reads, or the file
            does not have the layout described in this module.
    """
    if format is not None and format not in FORMATS:
        raise ValueError(f"rayfile format {format!r} is not one of {FORMATS}")
    path = Path(path)
    data = path.read_bytes()
    fmt = format or ("tm25" if data[:4] == MAGIC else "zemax_bin" if data[:4] == ZEMAX_MAGIC else None)
    if fmt not in FORMATS:
        raise ValueError(f"{path.name}: not a format this reader reads (IES TM-25 or Zemax binary); "
                         f"it starts {data[:4]!r}")
    return _read_tm25(data, str(path)) if fmt == "tm25" else _read_zemax_bin(data, str(path))


def _columns(flags: Tuple[int, ...], where: str) -> Tuple[Dict[int, slice], str]:
    """Where each read flag's columns are in a record, and the flux unit; refuses a flag no file has shown."""
    unknown = [k for k, f in enumerate(flags) if f and k not in COLUMNS]
    if any(f not in (0, 1) for f in flags) or unknown or not (flags[0] and flags[1]):
        why = (f"flag {', '.join(map(str, unknown))} set, a column no file read here has shown" if unknown
               else "no start point or no direction" if not (flags[0] and flags[1]) else "a flag that is not 0 or 1")
        raise ValueError(f"{where}: ray-data flags {flags}: {why}. This reader reads flags 0 and 1 (start point, "
                         "direction) with flag 2 (radiant flux, W) or 4 (luminous flux, lm)")
    units = [u for u, k in FLUX_FLAG.items() if flags[k]]
    if len(units) != 1:
        raise ValueError(f"{where}: ray-data flags {flags}: "
                         + ("both fluxes, W and lm, which no file read here has had" if units else "no flux per ray")
                         + ". This reader reads flag 2 (radiant flux, W) or 4 (luminous flux, lm)")
    where_in, at = {}, 0
    for k, f in enumerate(flags):
        if f:
            where_in[k] = slice(at, at + COLUMNS[k])
            at += COLUMNS[k]
    return where_in, units[0]


def _flux_check(unit: str, header_flux: float, rays: float) -> Dict[str, Any]:
    ratio = rays / header_flux if header_flux > 0.0 else None
    return {"unit": unit, "header": header_flux, "rays": rays, "ratio": ratio,
            "agrees": ratio is not None and abs(ratio - 1.0) <= FLUX_TOLERANCE, "tolerance": FLUX_TOLERANCE}


def _read_tm25(data: bytes, where: str) -> Rayfile:
    if len(data) < _SPECTRUM_START + 8 or data[:4] != MAGIC:
        raise ValueError(f"{where}: too short, or not a TM-25 file")
    version, field_08, lum, rad, n_rays = struct.unpack_from("<iiffq", data, 4)
    if version != VERSION:
        raise ValueError(f"{where}: TM-25 version {version}; this reader has been checked only against {VERSION}")
    flags = struct.unpack_from("<8i", data, 0x100)
    cols, unit = _columns(flags, where)
    record = sum(COLUMNS[k] for k in cols)
    date = data[0x1C:0x30].split(b"\x00", 1)[0].decode("ascii", "replace")
    wl_min, wl_max = struct.unpack_from("<ff", data, 0x44)
    texts = [data[_TEXT_START + k * TEXT_CHARS * 4:_TEXT_START + (k + 1) * TEXT_CHARS * 4]
             .decode("utf-32-le").split("\x00", 1)[0] for k in range(TEXT_FIELDS)]
    (n_spec,) = struct.unpack_from("<i", data, _SPECTRUM_START)
    if n_spec < 0:
        raise ValueError(f"{where}: negative spectrum length {n_spec}")
    spec_end = _SPECTRUM_START + 4 + 8 * n_spec
    if spec_end + 4 > len(data):
        raise ValueError(f"{where}: a spectrum of {n_spec} points runs past the end of the file")
    spectrum = (np.frombuffer(data, dtype="<f4", count=2 * n_spec, offset=_SPECTRUM_START + 4)
                .reshape(n_spec, 2).astype(float) if n_spec else None)
    (field_after_spectrum,) = struct.unpack_from("<i", data, spec_end)
    table = record * 4 * n_rays
    start = len(data) - table
    gap = start - spec_end
    if n_rays < 0 or gap < 4 or (gap > 4 and (start % _ALIGN or gap >= 4 + _ALIGN
                                              or any(data[spec_end + 4:start]))):
        raise ValueError(f"{where}: {n_rays} rays of {record} float32 need {table} bytes after the header and "
                         f"the 4 bytes after the spectrum (or zeros up to a {_ALIGN}-byte boundary); the file has "
                         f"{len(data) - spec_end - 4}")
    rays = np.frombuffer(data, dtype="<f4", count=record * n_rays, offset=start).reshape(n_rays, record)
    rays = rays.astype(float)
    positions, directions, flux = rays[:, cols[0]], rays[:, cols[1]], rays[:, cols[FLUX_FLAG[unit]]][:, 0]
    _check_rays(positions, directions, flux, where)
    header = {
        "format": "tm25", "version": version, "radiant_flux_W": float(rad), "luminous_flux_lm": float(lum), "n_rays": int(n_rays),
        "date": date, "wavelength_range_nm": (float(wl_min), float(wl_max)), "texts": texts, "ray_flags": flags,
        "header_bytes": start, "flux_check": _flux_check(unit, float(rad if unit == "W" else lum), float(flux.sum())),
        "not_decoded": {"0x0008_int32": field_08, "0x0030": data[0x30:0x44].hex(), "0x004C": data[0x4C:0x100].hex(),
                        "after_spectrum_int32": field_after_spectrum},
    }
    return Rayfile(positions=positions, directions=directions, flux=flux, flux_unit=unit,
                   spectrum_nm=spectrum, name=texts[0], header=header, path=where)


def _read_zemax_bin(data: bytes, where: str) -> Rayfile:
    if len(data) < ZEMAX_HEADER or data[:4] != ZEMAX_MAGIC:
        raise ValueError(f"{where}: too short, or not a Zemax binary source file")
    (n_rays,) = struct.unpack_from("<I", data, 4)
    description = data[8:108].split(b"\x00", 1)[0].decode("latin-1").strip()
    source_flux, set_flux, wavelength_um, *angles = struct.unpack_from("<7f", data, 0x6C)
    (units,) = struct.unpack_from("<i", data, 0x88)
    transform = struct.unpack_from("<9f", data, 0x8C)
    unused = struct.unpack_from("<4f", data, 0xB0)
    ray_format, flux_type, *reserved = struct.unpack_from("<4i", data, 0xC0)
    refused = []
    if units != ZEMAX_MM:
        refused.append(f"dimension units {units} (millimetres, {ZEMAX_MM}, read)")
    if ray_format != 0:
        refused.append(f"ray format {ray_format} (0, flux only, read)")
    if flux_type not in ZEMAX_FLUX:
        refused.append(f"flux type {flux_type} (0 watts or 1 lumens read)")
    if transform != (0.0,) * 6 + (1.0,) * 3:
        refused.append(f"location, rotation, scale {transform} (the identity read)")
    if refused:
        raise ValueError(f"{where}: a Zemax binary file with " + "; ".join(refused)
                         + ": no file read here has had it")
    table = 7 * 4 * n_rays
    if len(data) != ZEMAX_HEADER + table:
        raise ValueError(f"{where}: {n_rays} rays of 7 float32 need {table} bytes after the {ZEMAX_HEADER}-byte "
                         f"header; the file has {len(data) - ZEMAX_HEADER}")
    rays = np.frombuffer(data, dtype="<f4", count=7 * n_rays, offset=ZEMAX_HEADER).reshape(n_rays, 7).astype(float)
    positions, directions, flux = rays[:, 0:3], rays[:, 3:6], rays[:, 6]
    _check_rays(positions, directions, flux, where)
    unit = ZEMAX_FLUX[flux_type]
    header = {
        "format": "zemax_bin", "n_rays": int(n_rays), "texts": [description], "date": "",
        "source_flux": float(source_flux), "ray_set_flux": float(set_flux), "wavelength_um": float(wavelength_um),
        "radiant_flux_W": float(set_flux) if unit == "W" else 0.0,
        "luminous_flux_lm": float(set_flux) if unit == "lm" else 0.0,
        "header_bytes": ZEMAX_HEADER, "flux_check": _flux_check(unit, float(set_flux), float(flux.sum())),
        "not_decoded": {"angles_deg": tuple(float(a) for a in angles), "unused": unused, "reserved": tuple(reserved)},
    }
    return Rayfile(positions=positions, directions=directions, flux=flux, flux_unit=unit, spectrum_nm=None,
                   name=description, header=header, path=where)


def write_zemax_bin(
    path: PathLike,
    positions: np.ndarray,
    directions: np.ndarray,
    flux: np.ndarray,
    *,
    description: str = "synthetic",
    flux_unit: str = "W",
    ray_set_flux: Optional[float] = None,
    wavelength_um: float = 0.55,
    units: int = ZEMAX_MM,
    ray_format: int = 0,
    transform: Sequence[float] = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0),
) -> Path:
    """Write rays as a Zemax binary source file: the layout ``read_rayfile`` reads, or a variant of it.

    For synthetic test files. By default the ray-set and the source flux are
    the rays' sum. ``ray_set_flux`` gives another (a header that disagrees);
    ``units``, ``ray_format`` and ``transform`` write the fields the reader
    refuses, so a test can show the refusal (the records stay 7 float32).

    Returns:
        The path written.

    Raises:
        ValueError: If a direction is not a unit vector, a flux is negative,
            or the unit is not one of ``ZEMAX_FLUX``'s.
    """
    positions = np.asarray(positions, dtype=float)
    directions = np.asarray(directions, dtype=float)
    flux = np.asarray(flux, dtype=float)
    _check_rays(positions, directions, flux, "write_zemax_bin")
    codes = {u: k for k, u in ZEMAX_FLUX.items()}
    if flux_unit not in codes:
        raise ValueError(f"write_zemax_bin: flux_unit {flux_unit!r} is not one of {tuple(codes)}")
    total = float(flux.sum()) if ray_set_flux is None else float(ray_set_flux)
    head = bytearray(ZEMAX_HEADER)
    struct.pack_into("<iI", head, 0, ZEMAX_ID, len(flux))
    text = description.encode("latin-1")[:99]
    head[8:8 + len(text)] = text
    struct.pack_into("<7f", head, 0x6C, total, total, wavelength_um, 0.0, 90.0, 0.0, 360.0)
    struct.pack_into("<i", head, 0x88, units)
    struct.pack_into("<9f", head, 0x8C, *transform)
    struct.pack_into("<2i", head, 0xC0, ray_format, codes[flux_unit])
    rays = np.column_stack([positions, directions, flux]).astype("<f4").tobytes()
    path = Path(path)
    path.write_bytes(bytes(head) + rays)
    return path


def write_tm25(
    path: PathLike,
    positions: np.ndarray,
    directions: np.ndarray,
    flux: np.ndarray,
    *,
    name: str = "synthetic",
    spectrum_nm: Optional[Sequence[Tuple[float, float]]] = None,
    date: str = "",
    flux_unit: str = "W",
    radiant_flux_w: Optional[float] = None,
    luminous_flux_lm: Optional[float] = None,
    ray_table_align: int = 0,
    extra_columns: Optional[Dict[int, np.ndarray]] = None,
) -> Path:
    """Write rays as a TM-25 file: the layout ``read_rayfile`` reads, or a variant of it.

    For synthetic test files. By default the file is the layout this module
    reads: flags (1, 1, 1, 0, 0, 0, 0, 0), the header's radiant flux the rays'
    sum, the creation date ``date`` (empty by default), the fields this
    module does not decode written as zeros.

    The variants are the layouts makers' files have, so a test can show what
    the reader does with each:

    - ``flux_unit="lm"``: the flux per ray in lumens, in flag 4's column
      (flags (1, 1, 0, 0, 1, 0, 0, 0)), the header's luminous flux the rays'
      sum and its radiant flux ``radiant_flux_w`` (0 if not given).
    - ``radiant_flux_w``, ``luminous_flux_lm``: the header's two fluxes, in
      place of the rays' sum: a file whose header disagrees with its rays.
    - ``spectrum_nm=None``: no spectral table (a length of zero).
    - ``ray_table_align``: the ray table starts at the next multiple of this
      many bytes, at least 4 after the spectrum (0: exactly 4 after it).
    - ``extra_columns``: ``{flag index: values}``, a column (or ``(n, k)``
      columns) for a flag no file read here shows. The columns are written in
      the order of their flags' indices, each known flag's where the layout
      read puts it. That order is this writer's assumption, not a reading of
      a maker's file: such a file tests a refusal, not a reader.

    Returns:
        The path written.

    Raises:
        ValueError: If a direction is not a unit vector, a flux is negative,
            the unit is not one of ``FLUX_FLAG``, an extra column's flag is a
            known one or out of range, or the alignment is not a multiple of 4.
    """
    positions = np.asarray(positions, dtype=float)
    directions = np.asarray(directions, dtype=float)
    flux = np.asarray(flux, dtype=float)
    _check_rays(positions, directions, flux, "write_tm25")
    if flux_unit not in FLUX_FLAG:
        raise ValueError(f"write_tm25: flux_unit {flux_unit!r} is not one of {tuple(FLUX_FLAG)}")
    if ray_table_align < 0 or ray_table_align % 4:
        raise ValueError(f"write_tm25: ray_table_align {ray_table_align} is not a multiple of 4")
    n = len(flux)
    columns: Dict[int, np.ndarray] = {0: positions, 1: directions, FLUX_FLAG[flux_unit]: flux[:, None]}
    for index, values in (extra_columns or {}).items():
        if not 0 <= index < 8 or index in COLUMNS:
            raise ValueError(f"write_tm25: an extra column needs a flag index in 0..7 that is not a known one "
                             f"{tuple(sorted(COLUMNS))}; got {index}")
        values = np.asarray(values, dtype=float).reshape(n, -1)
        columns[index] = values
    flags = tuple(int(k in columns) for k in range(8))
    if flux_unit == "W":
        rad = float(flux.sum()) if radiant_flux_w is None else float(radiant_flux_w)
        lum = 0.0 if luminous_flux_lm is None else float(luminous_flux_lm)
    else:
        lum = float(flux.sum()) if luminous_flux_lm is None else float(luminous_flux_lm)
        rad = 0.0 if radiant_flux_w is None else float(radiant_flux_w)
    spec = np.asarray(spectrum_nm if spectrum_nm is not None else [], dtype=float).reshape(-1, 2)
    head = bytearray(_SPECTRUM_START)
    head[0:4] = MAGIC
    struct.pack_into("<iiffq", head, 4, VERSION, -1, lum, rad, n)
    head[0x1C:0x1C + len(date)] = date.encode("ascii")[:19]
    if len(spec):
        struct.pack_into("<ff", head, 0x44, float(spec[:, 0].min()), float(spec[:, 0].max()))
    struct.pack_into("<8i", head, 0x100, *flags)
    head[_TEXT_START:_TEXT_START + 4 * min(len(name), TEXT_CHARS - 1)] = \
        name[:TEXT_CHARS - 1].encode("utf-32-le")
    tail = struct.pack("<i", len(spec)) + spec.astype("<f4").tobytes() + struct.pack("<i", 0)
    if ray_table_align:
        tail += bytes(-(len(head) + len(tail)) % ray_table_align)
    rays = np.column_stack([columns[k] for k in sorted(columns)]).astype("<f4").tobytes()
    path = Path(path)
    path.write_bytes(bytes(head) + tail + rays)
    return path


def intensity_vs_angle(rayfile: Rayfile, n_bins: int = 90) -> Tuple[np.ndarray, np.ndarray]:
    """The far-field intensity against the angle from the LED's axis (+z).

    Flux per solid angle in equal polar-angle bins over the whole sphere,
    averaged over azimuth: what a goniometer far away reads.

    Returns:
        (theta_deg, intensity): bin centres in degrees, and flux_unit / sr.
    """
    cos_t = np.clip(rayfile.directions[:, 2], -1.0, 1.0)
    theta = np.degrees(np.arccos(cos_t))
    edges = np.linspace(0.0, 180.0, n_bins + 1)
    flux, _ = np.histogram(theta, bins=edges, weights=rayfile.flux)
    omega = 2.0 * np.pi * (np.cos(np.radians(edges[:-1])) - np.cos(np.radians(edges[1:])))
    return 0.5 * (edges[:-1] + edges[1:]), flux / omega


__all__ = ["COLUMNS", "FLUX_FLAG", "FLUX_TOLERANCE", "FORMATS", "Rayfile", "ZEMAX_ID", "intensity_vs_angle", "read_rayfile",
           "sniff_format", "write_tm25", "write_zemax_bin"]
