"""
Python-specific module: test source description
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
describe and LedPackage: a source's light in optical terms, and a synthetic LED
===============================================================================
A bare square Lambertian chip reads the disc that covers 90 % of the square
(its exact radius solved here), at the chip's plane, and 45 deg for half the
flux, whatever surface its rays start on. Moved, its apparent source moves.
Under a half-ball dome, a point-like chip loses the normal-incidence
Fresnel reflection, and a chip appears magnified by the dome's index at the
same plane, its offset magnified alike.

Placed by its apparent source, a file's origin goes where its apparent
source's height (or the source itself) is to be: the spec records it, its
position is the origin that follows, and a position that is not is refused.

The last test describes the makers' files under RAY_TRACING_SHAPELY_RAYFILES,
on the machine of a user who has some, and is skipped elsewhere.
===============================================================================
"""

from __future__ import annotations

import math
import os
from pathlib import Path

import numpy as np
import pytest

from ray_tracing_shapely.optical_elements.sources.led_package import LedPackage
from ray_tracing_shapely.optical_elements.sources.rayfile import Rayfile, read_rayfile, write_tm25
from ray_tracing_shapely.optical_elements.sources.source_description import PLACEMENTS, describe, placement_shift
from ray_tracing_shapely.optical_elements.sources.source_spec import (rayfile_origin, rayfile_source_spec,
                                                                      spec_slice, validate_source_spec)

N = 200_000


def square_disc_diameter(share=0.9, side=1.0):
    """The diameter of the disc, centred on a square, that covers ``share`` of it (bisection, to 1e-12)."""
    h = side / 2.0

    def covered(r):
        if r <= h:
            return math.pi * r * r / side ** 2
        return (math.pi * r * r - 4.0 * (r * r * math.acos(h / r) - h * math.sqrt(r * r - h * h))) / side ** 2

    lo, hi = h, h * math.sqrt(2.0)
    while hi - lo > 1e-12:
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if covered(mid) < share else (lo, mid)
    return 2.0 * lo


@pytest.fixture(scope="module")
def bare():
    return LedPackage().to_rayfile(N)


def test_a_bare_chip_reads_its_90_percent_disc_at_its_plane_and_45_degrees(bare):
    d = describe(bare)
    assert square_disc_diameter() == pytest.approx(1.11501, abs=1e-5)
    assert d.apparent_diameter_mm == pytest.approx(square_disc_diameter(), abs=0.005)
    assert abs(d.apparent_height_mm) < 0.01 and d.offset_from_axis_mm < 0.005
    assert d.half_flux_deg == pytest.approx(45.0, abs=0.3)
    assert d.forward_share == 1.0 and d.n_rays == N and d.flux == pytest.approx(1.0)


def test_where_the_rays_start_does_not_change_the_apparent_source(bare):
    """Each ray moved along its own line, by up to 3 mm: the same lines, the same source."""
    t = np.random.default_rng(4).random(N) * 3.0
    moved = Rayfile(bare.positions + t[:, None] * bare.directions, bare.directions, bare.flux)
    a, b = describe(bare), describe(moved)
    assert b.apparent_height_mm == pytest.approx(a.apparent_height_mm, abs=0.005)
    assert b.apparent_diameter_mm == pytest.approx(a.apparent_diameter_mm, abs=0.002)


def test_a_moved_chip_s_apparent_source_moves_with_it(bare):
    shift = np.array([1.0, -0.5, 0.3])
    d = describe(Rayfile(bare.positions + shift, bare.directions, bare.flux))
    assert d.offset_mm == pytest.approx((1.0, -0.5), abs=0.005)
    assert d.apparent_height_mm == pytest.approx(0.3, abs=0.01)
    assert d.offset_from_axis_mm == pytest.approx(math.hypot(1.0, 0.5), abs=0.005)


def test_a_point_like_chip_under_a_dome_loses_the_normal_incidence_reflection():
    n = 1.41
    share = LedPackage(chip_side_mm=0.01, dome_radius_mm=1.53, dome_n=n).transmitted_share(N)
    assert share == pytest.approx(1.0 - ((n - 1.0) / (n + 1.0)) ** 2, abs=2e-4)


def test_a_dome_magnifies_the_chip_and_its_offset_by_its_index(bare):
    n = 1.41
    plain = describe(bare).apparent_diameter_mm
    domed = describe(LedPackage(dome_radius_mm=3.0, dome_n=n).to_rayfile(N))
    assert domed.apparent_diameter_mm == pytest.approx(n * plain, rel=0.01)
    assert abs(domed.apparent_height_mm) < 0.03
    off = describe(LedPackage(dome_radius_mm=3.0, dome_n=n, chip_offset_mm=(0.5, 0.0)).to_rayfile(N))
    assert off.offset_mm[0] == pytest.approx(n * 0.5, rel=0.01)


def test_a_file_s_unit_check_and_stated_focus_are_reported(tmp_path):
    led = LedPackage(flux=187.0, flux_unit="lm").to_rayfile(50_000)
    rf = read_rayfile(write_tm25(tmp_path / "lm.TM25RAY", led.positions, led.directions, led.flux, flux_unit="lm"))
    d = describe(rf, stated_focus_mm=(0.0, 0.02, -0.05))
    assert d.flux_unit == "lm" and d.flux == pytest.approx(187.0, rel=1e-5) and d.flux_check["agrees"]
    assert d.from_stated_mm["along_z_mm"] == pytest.approx(d.apparent_height_mm + 0.05)
    assert d.from_stated_mm["across_mm"] == pytest.approx(math.hypot(d.offset_mm[0], d.offset_mm[1] - 0.02))
    assert set(d.to_dict()) >= {"apparent_height_mm", "apparent_diameter_mm", "offset_from_axis_mm", "half_flux_deg"}


def test_what_cannot_be_described_or_built_is_refused(bare):
    back = Rayfile(bare.positions, bare.directions * np.array([1.0, 1.0, -1.0]), bare.flux)
    with pytest.raises(ValueError, match="no ray leaves forward"):
        describe(back)
    with pytest.raises(ValueError, match="quantile"):
        describe(bare, quantile=1.0)
    for kwargs, message in (({"dome_radius_mm": 0.7}, "does not cover"), ({"base_reflectance": 0.5}, "absorbing"),
                            ({"chip_side_mm": 0.0}, "above 0"), ({"flux_unit": "cd"}, "W or lm"),
                            ({"dome_radius_mm": 1.53, "chip_offset_mm": (1.0, 0.0)}, "does not cover")):
        with pytest.raises(ValueError, match=message):
            LedPackage(**kwargs)


def test_a_source_is_placed_by_its_apparent_source(bare, tmp_path):
    """A chip 0.8 mm above the file's origin and 0.3 mm off its axis, placed by its apparent height at (3, 10)
    along +b: the origin 0.8 mm below; by the source itself: also 0.3 mm across (the file's x is out of the
    plane, +c)."""
    path = tmp_path / "lifted.TM25RAY"
    write_tm25(path, bare.positions + np.array([0.3, 0.0, 0.8]), bare.directions, bare.flux,
               spectrum_nm=np.array([[450.0, 1.0], [460.0, 1.0]]))
    d = describe(read_rayfile(path))
    assert placement_shift(None, "origin") == (0.0, 0.0, 0.0) and PLACEMENTS[0] == "origin"
    assert placement_shift(d, "apparent_height") == (0.0, 0.0, pytest.approx(0.8, abs=0.01))
    assert placement_shift(d, "apparent_source") == (pytest.approx(0.3, abs=0.005), pytest.approx(0.0, abs=0.005),
                                                     pytest.approx(0.8, abs=0.01))
    assert rayfile_source_spec("s", path, (3.0, 10.0), 90.0)["position"] == [3.0, 10.0, 0.0]
    by_height = rayfile_source_spec("s", path, (3.0, 10.0), 90.0, place="apparent_height")
    assert by_height["position"] == pytest.approx([3.0, 10.0 - d.apparent_height_mm, 0.0], abs=1e-12)
    assert by_height["placed"]["by"] == "apparent_height" and by_height["placed"]["at"] == [3.0, 10.0, 0.0]
    by_source = rayfile_source_spec("s", path, (3.0, 10.0), 90.0, place="apparent_source")
    assert by_source["position"] == pytest.approx([3.0, 10.0 - d.apparent_height_mm, -d.offset_mm[0]], abs=1e-3)
    assert rayfile_origin([3.0, 10.0], 90.0, 0.0, by_source["placed"]["shift_mm"]) == pytest.approx(
        by_source["position"], abs=1e-12)
    assert validate_source_spec(by_source) == by_source
    with pytest.raises(ValueError, match="its position is the file's origin"):
        validate_source_spec({**by_height, "position": [3.0, 10.0, 0.0]})
    with pytest.raises(ValueError, match="placed by one of"):
        validate_source_spec({**by_height, "placed": {**by_height["placed"], "by": "origin"}})
    with pytest.raises(ValueError, match="place is one of"):
        rayfile_source_spec("s", path, (3.0, 10.0), 90.0, place="chip")


def test_the_2d_section_of_a_placed_source_is_folded_about_the_optic_s_axis(bare, tmp_path):
    """A chip 0.4 mm off its file's axis in the plane, 0.3 mm out of it and 0.8 mm up, placed by its apparent
    source at (3, 10) along +b: its meridional rays cross b = 10 about a = 3, 1 mm wide; placed by its origin,
    well off it."""
    path = tmp_path / "off.TM25RAY"
    write_tm25(path, bare.positions + np.array([0.3, 0.4, 0.8]), bare.directions, bare.flux,
               spectrum_nm=np.array([[450.0, 1.0], [460.0, 1.0]]))
    spec = rayfile_source_spec("s", path, (3.0, 10.0), 90.0, place="apparent_source", max_offset_mm=0.02)
    assert spec["position"][2] == pytest.approx(-0.3, abs=0.01)                  # the file moved across the plane
    slc = spec_slice(spec, read_rayfile(path), 0.02)
    up = slc.directions[:, 1] > 0.0
    a = slc.points[up, 0] + (10.0 - slc.points[up, 1]) / slc.directions[up, 1] * slc.directions[up, 0]
    lo, mid, hi = np.quantile(a, (0.05, 0.5, 0.95))
    assert mid == pytest.approx(3.0, abs=0.02) and hi - lo == pytest.approx(1.0, abs=0.05)
    unplaced = rayfile_source_spec("s", path, (3.0, 10.0 - 0.8), 90.0, max_offset_mm=0.02)
    slc0 = spec_slice(unplaced, read_rayfile(path), 0.02)
    up0 = slc0.directions[:, 1] > 0.0
    a0 = slc0.points[up0, 0] + (10.0 - slc0.points[up0, 1]) / slc0.directions[up0, 1] * slc0.directions[up0, 0]
    assert 3.0 - np.median(a0) > 0.15                                           # off the axis, towards -a (the file's y)


_MAKERS = os.environ.get("RAY_TRACING_SHAPELY_RAYFILES")


@pytest.mark.skipif(not _MAKERS, reason="no folder of makers' rayfiles (RAY_TRACING_SHAPELY_RAYFILES)")
def test_the_makers_files_on_this_machine_are_described():
    """Each maker's file that reads is described: most of its light leaves forward, from a source of finite size."""
    described = 0
    for path in sorted(p for p in Path(_MAKERS).rglob("*") if p.suffix.lower() == ".tm25ray"):
        try:
            rf = read_rayfile(path)
        except ValueError:
            continue
        d = describe(rf)
        assert d.forward_share > 0.9 and 0.0 < d.apparent_diameter_mm < 100.0, path.name
        assert 0.0 < d.half_flux_deg < 90.0, path.name
        described += 1
    if not described:
        pytest.skip(f"no readable .TM25RAY file under {_MAKERS}")
