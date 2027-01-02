"""
Python-specific module: test rayfile layouts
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
The layouts of makers' rayfiles, and what read_rayfile does with each
===============================================================================
write_tm25 writes each variant a maker's file has: the flux per ray in
lumens (flag 4's column, as a maker's file shows), the header's flux
disagreeing with the rays, no spectral table, the ray table aligned further
on, a column for a flag no file read here shows. The reader reads each
layout a file has shown, keeping the unit, and refuses a flag no file has
shown by naming it; it compares the rays' flux with the header's and
reports a disagreement (these were KW-SOURCE-01, refusals and a silence).

The last test reads the makers' files in the folder named by the
environment variable RAY_TRACING_SHAPELY_RAYFILES, on the machine of a user
who has downloaded some, and is skipped elsewhere: a maker's file is never
shipped.
===============================================================================
"""

from __future__ import annotations

import os
import struct
from pathlib import Path

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.sources.rayfile import (FLUX_FLAG, FLUX_TOLERANCE, read_rayfile,
                                                                  sniff_format, write_tm25)

N = 500
SPECTRUM = [(570.0, 0.1), (620.0, 1.0), (680.0, 0.1)]
_SPECTRUM_START = 0x8DC0


def rays(n=N, seed=5, total=187.0):
    """A 1 mm square at z = 0, directions in the +z hemisphere, equal flux per ray summing to ``total``."""
    rng = np.random.default_rng(seed)
    pos = np.c_[rng.random(n) - 0.5, rng.random(n) - 0.5, np.zeros(n)]
    cos_t = np.sqrt(rng.random(n))
    phi = 2 * np.pi * rng.random(n)
    sin_t = np.sqrt(1 - cos_t ** 2)
    return pos, np.c_[sin_t * np.cos(phi), sin_t * np.sin(phi), cos_t], np.full(n, total / n)


def header(path):
    data = Path(path).read_bytes()
    _, _, lum, rad, n = struct.unpack_from("<iiffq", data, 4)
    return data, lum, rad, n, struct.unpack_from("<8i", data, 0x100)


def test_the_default_layout_is_the_one_read(tmp_path):
    pos, dirs, flux = rays(total=2.0)
    rf = read_rayfile(write_tm25(tmp_path / "w.TM25RAY", pos, dirs, flux, spectrum_nm=SPECTRUM))
    assert rf.header["ray_flags"] == (1, 1, 1, 0, 0, 0, 0, 0)
    assert rf.n_rays == N and abs(rf.total_flux - 2.0) < 1e-5 and rf.flux_unit == "W"
    assert rf.flux_check["agrees"] and rf.flux_check["unit"] == "W" and abs(rf.flux_check["ratio"] - 1) < 1e-6


def test_a_file_in_lumens_has_the_makers_layout(tmp_path):
    """Flag 4 in place of flag 2, seven float32 a ray, the lumens in the header, 4 bytes after the spectrum."""
    pos, dirs, flux = rays()
    path = write_tm25(tmp_path / "lm.TM25RAY", pos, dirs, flux, spectrum_nm=SPECTRUM, flux_unit="lm",
                      radiant_flux_w=0.9257)
    data, lum, rad, n, flags = header(path)
    assert flags == (1, 1, 0, 0, 1, 0, 0, 0) and FLUX_FLAG == {"W": 2, "lm": 4}
    assert abs(lum - 187.0) < 1e-3 and abs(rad - 0.9257) < 1e-6 and n == N
    start = _SPECTRUM_START + 4 + 8 * len(SPECTRUM) + 4
    assert len(data) - start == 7 * 4 * N
    table = np.frombuffer(data, dtype="<f4", offset=start).reshape(N, 7)
    assert np.allclose(table[:, 6], 187.0 / N)


def test_a_file_in_lumens_is_read_in_lumens(tmp_path):
    pos, dirs, flux = rays()
    path = write_tm25(tmp_path / "lm.TM25RAY", pos, dirs, flux, spectrum_nm=SPECTRUM, flux_unit="lm",
                      radiant_flux_w=0.9257)
    rf = read_rayfile(path)
    assert rf.flux_unit == "lm" and abs(rf.total_flux - 187.0) < 1e-3
    assert np.allclose(rf.positions, pos, atol=1e-6) and np.allclose(rf.directions, dirs, atol=1e-6)
    assert rf.header["luminous_flux_lm"] == pytest.approx(187.0) and rf.header["radiant_flux_W"] == pytest.approx(
        0.9257)
    assert rf.flux_check["unit"] == "lm" and rf.flux_check["agrees"]


def test_the_reader_refuses_a_column_it_has_no_file_for(tmp_path):
    pos, dirs, flux = rays(total=2.0)
    path = write_tm25(tmp_path / "x.TM25RAY", pos, dirs, flux, extra_columns={5: np.full(N, 620.0)})
    data, *_, flags = header(path)
    assert flags == (1, 1, 1, 0, 0, 1, 0, 0)
    assert len(data) - (_SPECTRUM_START + 8) == 8 * 4 * N
    with pytest.raises(ValueError, match=r"ray-data flags \(1, 1, 1, 0, 0, 1, 0, 0\): flag 5 set, a column no file"):
        read_rayfile(path)


def test_both_fluxes_or_none_are_refused(tmp_path):
    pos, dirs, flux = rays(total=2.0)
    path = write_tm25(tmp_path / "w.TM25RAY", pos, dirs, flux)
    data = bytearray(Path(path).read_bytes())
    for flags, message in (((1, 1, 1, 0, 1, 0, 0, 0), "both fluxes"), ((1, 1, 0, 0, 0, 0, 0, 0), "no flux per ray"),
                           ((1, 0, 1, 0, 0, 0, 0, 0), "no start point or no direction")):
        struct.pack_into("<8i", data, 0x100, *flags)
        Path(path).write_bytes(bytes(data))
        with pytest.raises(ValueError, match=message):
            read_rayfile(path)


def test_a_ray_table_aligned_further_on_is_read(tmp_path):
    pos, dirs, flux = rays(total=2.0)
    spectrum = SPECTRUM + [(700.0, 0.01)]                   # four entries: the table ends 8 bytes past a 32
    path = write_tm25(tmp_path / "a.TM25RAY", pos, dirs, flux, spectrum_nm=spectrum, ray_table_align=32)
    data = Path(path).read_bytes()
    start = len(data) - 7 * 4 * N
    assert start % 32 == 0 and start - (_SPECTRUM_START + 4 + 8 * len(spectrum) + 4) == 24
    rf = read_rayfile(path)
    assert rf.n_rays == N and rf.header["header_bytes"] == start and len(rf.spectrum_nm) == 4
    data = bytearray(data)
    data[start - 4] = 1                                      # not zeros: not a gap, refused
    Path(path).write_bytes(bytes(data))
    with pytest.raises(ValueError, match="need 14000 bytes after the header"):
        read_rayfile(path)


def test_the_reader_reads_a_file_with_no_spectrum(tmp_path):
    pos, dirs, flux = rays(total=2.0)
    rf = read_rayfile(write_tm25(tmp_path / "s.TM25RAY", pos, dirs, flux))
    assert rf.spectrum_nm is None and rf.n_rays == N


def test_a_header_that_disagrees_with_its_rays_is_reported_not_refused(tmp_path):
    pos, dirs, flux = rays(total=2.0)
    rf = read_rayfile(write_tm25(tmp_path / "d.TM25RAY", pos, dirs, flux, radiant_flux_w=2000.0))
    assert rf.header["radiant_flux_W"] == 2000.0 and abs(rf.total_flux - 2.0) < 1e-5
    check = rf.flux_check
    assert not check["agrees"] and check["ratio"] == pytest.approx(1e-3, rel=1e-5)
    assert check["tolerance"] == FLUX_TOLERANCE
    lm = read_rayfile(write_tm25(tmp_path / "z.TM25RAY", pos, dirs, flux, flux_unit="lm", luminous_flux_lm=0.0))
    assert lm.flux_check["ratio"] is None and not lm.flux_check["agrees"]


def test_the_writer_refuses_what_it_cannot_write(tmp_path):
    pos, dirs, flux = rays()
    for kwargs, message in (({"flux_unit": "cd"}, "flux_unit"), ({"ray_table_align": 30}, "multiple of 4"),
                            ({"extra_columns": {2: flux}}, "known one"), ({"extra_columns": {8: flux}}, "0..7")):
        with pytest.raises(ValueError, match=message):
            write_tm25(tmp_path / "bad.TM25RAY", pos, dirs, flux, **kwargs)


_MAKERS = os.environ.get("RAY_TRACING_SHAPELY_RAYFILES")


@pytest.mark.skipif(not _MAKERS, reason="no folder of makers' rayfiles (RAY_TRACING_SHAPELY_RAYFILES)")
def test_the_makers_files_on_this_machine():
    """Each maker's TM-25 file is read, its rays' flux agreeing with its header, or refused by a flag it names."""
    files = sorted(p for p in Path(_MAKERS).rglob("*") if p.suffix.lower() == ".tm25ray")
    if not files:
        pytest.skip(f"no .TM25RAY file under {_MAKERS}")
    for path in files:
        try:
            rf = read_rayfile(path)
        except ValueError as exc:
            assert "ray-data flags" in str(exc), f"{path.name}: {exc}"
        else:
            assert rf.n_rays > 0 and rf.flux_unit in FLUX_FLAG, path.name
            assert rf.flux_check["agrees"], f"{path.name}: {rf.flux_check}"


@pytest.mark.skipif(not _MAKERS, reason="no folder of makers' rayfiles (RAY_TRACING_SHAPELY_RAYFILES)")
def test_the_makers_zemax_files_on_this_machine():
    """Each maker's Zemax binary file is read, its flux check made, or refused by a field it names."""
    files = sorted(p for p in Path(_MAKERS).rglob("*") if p.is_file() and sniff_format(p) == "zemax_bin")
    if not files:
        pytest.skip(f"no Zemax binary file under {_MAKERS}")
    for path in files:
        try:
            rf = read_rayfile(path)
        except ValueError as exc:
            assert "a Zemax binary file with" in str(exc), f"{path.name}: {exc}"
        else:
            assert rf.n_rays > 0 and rf.flux_unit in FLUX_FLAG, path.name
            assert rf.flux_check["ratio"] is not None and rf.flux_check["ratio"] > 0, f"{path.name}: {rf.flux_check}"
