"""
Python-specific module: test LED library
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
The LED library and the flow that brings a package into it
===============================================================================
A synthetic package, laid out as a maker's is (two ray counts of one LED in
lumens, a spectrum, a STEP, an information sheet, a terms file), is brought
in through led_package with the answers an agent would give. The library
then holds one folder under a key: each ray file processed and read back
ray for ray, the spectrum as two columns, the STEP, source.json; its rows
find it again, rebuild from the folders, and record a confirmation. Each
wrong answer is refused, with what would be accepted; the same package
twice is refused.
===============================================================================
"""

from __future__ import annotations

import json
import sqlite3

import numpy as np
import pytest

pytest.importorskip("transitions")

from ray_tracing_shapely.analysis.led_library_tools import led_confirm, led_entry, led_find, led_guide  # noqa: E402
from ray_tracing_shapely.optical_elements.sources.led_library import (KEY_ALPHABET, LedLibrary,  # noqa: E402
                                                                      LedLibraryError, count_label)
from ray_tracing_shapely.optical_elements.sources.led_package import LedPackage  # noqa: E402
from ray_tracing_shapely.optical_elements.sources.led_package_flow import LedPackageFlow, guess_role  # noqa: E402
from ray_tracing_shapely.optical_elements.sources.rayfile import read_rayfile, write_tm25, write_zemax_bin  # noqa: E402

SPECTRUM = "wavelength\tvalue\n" + "".join(f"{nm}\t{v:.3f}\n" for nm, v in
                                           ((600, 0.1), (610, 0.5), (620, 1.0), (630, 0.5), (640, 0.1)))
TERMS = "Synthetic terms: for simulation only."


def make_package(folder, counts=(2_000, 10_000)):
    """A maker-like package of a synthetic domed LED, in lumens."""
    folder.mkdir()
    led = LedPackage(dome_radius_mm=1.53, flux=100.0, flux_unit="lm", name="SYN-1")
    for n in counts:
        rf = led.to_rayfile(n, seed=n)
        write_tm25(folder / f"rayfile_SYN_1_{count_label(n)}_IES_TM25.TM25RAY", rf.positions, rf.directions, rf.flux,
                   name="SYN-1", spectrum_nm=[(600.0, 0.1), (620.0, 1.0), (640.0, 0.1)], flux_unit="lm")
    (folder / "SYN_1_spectrum.txt").write_text(SPECTRUM, encoding="utf-8")
    (folder / "SYN_1_geometry.STEP").write_text("ISO-10303-21;\nEND-ISO-10303-21;\n", encoding="utf-8")
    (folder / "SYN_1_geometry.IGS").write_text("IGES stand-in\n", encoding="utf-8")
    (folder / "SYN_1_info.pdf").write_bytes(b"%PDF-1.4 stand-in")
    (folder / "disclaimer.txt").write_text(TERMS, encoding="utf-8")
    return folder


def stated(rays_total):
    return {"maker": "Synthetic Maker", "part": "SYN-1", "date": "revision A", "virtual_focus_mm": [0.0, 0.0, 0.0],
            "flux": {"value": rays_total, "unit": "lm"}, "spectrum": "typical, relative, nm",
            "sources": {"maker": "SYN_1_info.pdf, p. 1", "part": "SYN_1_info.pdf, p. 1", "date": "SYN_1_info.pdf, p. 1",
                        "virtual_focus_mm": "SYN_1_info.pdf, p. 3", "flux": "SYN_1_info.pdf, p. 3",
                        "spectrum": "SYN_1_info.pdf, p. 4"}}


def bring_in(tmp_path, library, package):
    flow = LedPackageFlow(tmp_path / "runs", render_svg=False)
    for value in (str(library), str(package)):
        assert flow.answer(value)["accepted"], flow.last_refusal
    assert flow.answer_default()["accepted"], flow.last_refusal
    total = max((i for i in flow.listing if i.get("reads")), key=lambda i: i["reads"]["n_rays"])["reads"]["flux"]
    for value in (stated(total), {"text": TERMS, "file": "disclaimer.txt"}):
        assert flow.answer(value)["accepted"], flow.last_refusal
    assert flow.answer_default()["accepted"], flow.last_refusal
    assert flow.state == "done", flow.problem
    return flow


@pytest.fixture
def brought(tmp_path):
    package = make_package(tmp_path / "package")
    return bring_in(tmp_path, tmp_path / "library", package), package


def test_a_package_is_brought_in_under_a_key(brought):
    flow, package = brought
    key, top = flow.result["key"], flow.library.top
    assert len(key) == 8 and set(key) <= set(KEY_ALPHABET)
    folder = top / key
    assert sorted(p.name for p in folder.iterdir()) == ["package.step", "rays_10k.TM25RAY", "rays_2k.TM25RAY",
                                                         "source.json", "spectrum.csv"]
    for n in (2_000, 10_000):
        src = read_rayfile(package / f"rayfile_SYN_1_{count_label(n)}_IES_TM25.TM25RAY")
        kept = read_rayfile(folder / f"rays_{count_label(n)}.TM25RAY")
        assert kept.flux_unit == "lm" and np.array_equal(kept.positions, src.positions)
        assert np.array_equal(kept.flux, src.flux) and np.array_equal(kept.spectrum_nm, src.spectrum_nm)
    assert np.loadtxt(folder / "spectrum.csv", delimiter=",", skiprows=1).shape == (5, 2)
    entry = json.loads((folder / "source.json").read_text(encoding="utf-8"))
    assert entry["maker"] == "Synthetic Maker" and entry["terms"]["text"] == TERMS
    assert entry["trust"] == {"level": "read"} and entry["described_from"] == 10_000
    assert {f["name"]: f.get("kept_as") for f in entry["files"]}["SYN_1_geometry.IGS"] is None
    checks = {c["what"]: c for c in flow.result["checks"]}
    assert all(c["agrees"] for c in checks.values()), checks
    assert "the apparent source against the maker's stated virtual focus" in checks
    assert flow.result["summary"]["ray_counts"] == [2_000, 10_000]


def test_the_database_finds_opens_confirms_and_rebuilds(brought, tmp_path):
    flow, _ = brought
    key, lib = flow.result["key"], flow.library
    con = sqlite3.connect(lib.db_path)
    assert con.execute("SELECT count(*) FROM files WHERE key = ?", (key,)).fetchone()[0] == 7
    con.close()
    assert [e["key"] for e in lib.find(text="syn", unit="lm", diameter_mm=[1.0, None])] == [key]
    assert lib.find(unit="W") == [] and lib.find(half_flux_deg=[None, 10.0]) == []
    assert lib.rays(key).n_rays == 2_000 and lib.rays(key, 10_000).n_rays == 10_000
    with pytest.raises(LedLibraryError, match=r"it has \[2000, 10000\]"):
        lib.rays(key, 5)
    lib.confirm(key, "a person", "size and angle as the datasheet")
    assert lib.entry(key)["trust"]["level"] == "confirmed"
    lib.db_path.unlink()
    again = LedLibrary.open(lib.top)
    assert again.entry(key)["trust"]["by"] == "a person" and len(again.entries()) == 1


def test_the_same_package_twice_is_refused(brought, tmp_path):
    flow, package = brought
    second = LedPackageFlow(tmp_path / "runs", render_svg=False)
    second.answer(str(flow.library.top))
    second.answer(str(package))
    assert set(second.known.values()) == {flow.result["key"]}
    second.answer_default()
    second.answer(stated(100.0))
    second.answer({"none": "not needed here"})
    out = second.answer_default()
    assert not out["accepted"] and "already in the library" in out["reason"]


def test_wrong_answers_are_refused_with_what_would_do(tmp_path):
    package = make_package(tmp_path / "package")
    (tmp_path / "busy").mkdir()
    (tmp_path / "busy" / "notes.txt").write_text("x", encoding="utf-8")
    flow = LedPackageFlow(tmp_path / "runs", render_svg=False)
    assert "holds other things" in flow.answer(str(tmp_path / "busy"))["reason"]
    assert flow.answer(str(tmp_path / "library"))["accepted"]
    assert "archive" in flow.answer(str(tmp_path / "package.zip"))["reason"]
    assert flow.answer(str(package))["accepted"]
    guess = flow.pending_field().default
    rays = next(n for n, r in guess.items() if r["role"] == "rays")
    for change, message in (({rays: None}, "role must be one of"),
                            ({rays: {"role": "rays", "ray_count": 7}}, "the file holds"),
                            ({"SYN_1_info.pdf": {"role": "rays", "ray_count": 1}}, "the reader cannot read it"),
                            ({"disclaimer.txt": {"role": "spectrum"}}, "two spectra")):
        out = flow.answer({**guess, **change})
        assert not out["accepted"] and message in out["reason"], out["reason"]
    assert "missing" in flow.answer({k: v for k, v in guess.items() if k != rays})["reason"]
    assert flow.answer(guess)["accepted"]
    bad = stated(100.0)
    assert "none for ['flux']" in flow.answer({**bad, "sources": {**bad["sources"], "flux": ""}})["reason"]
    assert "[x, y, z]" in flow.answer({**bad, "virtual_focus_mm": [0, 0]})["reason"]
    assert "maker is required" in flow.answer({**bad, "maker": ""})["reason"]
    assert "none for ['other']" in flow.answer({**bad, "other": {"flux_w": 0.3}})["reason"]
    assert "further facts" in flow.answer({**bad, "other": 0.3, "sources": {**bad["sources"], "other": "p. 2"}})["reason"]
    assert flow.answer(bad)["accepted"]
    assert "not in the package" in flow.answer({"text": TERMS, "file": "nowhere.txt"})["reason"]
    assert flow.answer({"text": TERMS, "file": "disclaimer.txt"})["accepted"]
    assert "the package has [2000, 10000]" in flow.answer({"ray_counts": [5]})["reason"]
    assert flow.answer({"ray_counts": [10_000]})["accepted"] and flow.state == "done"
    assert flow.result["summary"]["ray_counts"] == [10_000]


def test_the_roles_are_guessed_from_the_names():
    """The flow's default: a spectrum and a data sheet by their names' words, terms by theirs."""
    assert guess_role("X_spd.csv", None)["role"] == "spectrum"
    assert guess_role("X_20240101_spectrum.txt", None)["role"] == "spectrum"
    assert guess_role("X_datasheet_excerpt.txt", None)["role"] == "information"
    assert guess_role("README_license.txt", None)["role"] == "terms"
    assert guess_role("X_geometry.STEP", None)["role"] == "cad"
    assert guess_role("notes.csv", None)["role"] == "other"


def test_the_tools_read_the_library_and_the_guide(brought):
    flow, _ = brought
    top, key = str(flow.library.top), flow.result["key"]
    assert "led_package" in led_guide()["data"]["guide"] and "ams OSRAM" in led_guide()["data"]["guide"]
    found = led_find(top, text="SYN")
    assert found["status"] == "ok" and found["data"][0]["key"] == key
    assert led_entry(top, key)["data"]["part"] == "SYN-1"
    assert led_confirm(top, key, "")["status"] == "error"
    assert led_confirm(top, key, "a person")["data"]["level"] == "confirmed"
    assert led_find(str(flow.library.top / "nowhere"))["status"] == "error"


def test_the_flow_kind_is_registered_and_the_tools_can_be_added():
    from ray_tracing_shapely.analysis.tool_registry import check_tool_lists, get_agentic_tools
    from ray_tracing_shapely.flows.kinds import get_flow_kind
    from ray_tracing_shapely.analysis import led_library_tools

    assert get_flow_kind("led_package").describe()["questions"][0]["name"] == "library"
    led_library_tools.register()
    names = {t["name"] for t in get_agentic_tools()}
    assert {"led_guide", "led_find", "led_entry", "led_confirm"} <= names
    assert not check_tool_lists()


def test_the_blocks_find_an_led_and_open_its_rays(brought):
    from ray_tracing_shapely.blocks import BlockTypeError, call_block, run_block

    flow, _ = brought
    top, key = str(flow.library.top), flow.result["key"]
    leds = run_block("find_led", {"library": top, "text": "syn", "unit": "lm"})["leds"]
    assert [e["key"] for e in leds] == [key]
    assert run_block("find_led", {"library": top, "max_half_flux_angle": 10.0})["leds"] == []
    opened = call_block("open_led", {"library": top, "key": key, "rays": 10_000})
    assert opened["rayfile"].n_rays == 10_000 and opened["rayfile"].flux_unit == "lm"
    assert opened["description"]["from_stated_mm"]["across_mm"] < 0.05
    assert run_block("open_led", {"library": top, "key": key})["rayfile"].endswith("rays_2k.TM25RAY")
    with pytest.raises(BlockTypeError, match="it has"):
        call_block("open_led", {"library": top, "key": key, "rays": 3})
    with pytest.raises(BlockTypeError, match="no LED library"):
        call_block("find_led", {"library": str(flow.library.top.parent)})


def test_a_zemax_binary_package_is_kept_as_tm25(tmp_path):
    folder = tmp_path / "zemax_package"
    folder.mkdir()
    rf = LedPackage(dome_radius_mm=1.53, flux=1.0, name="SYN-2").to_rayfile(3_000, seed=7)
    write_zemax_bin(folder / "SYN_2_3k_zemaxBin.dat", rf.positions, rf.directions, rf.flux)
    (folder / "disclaimer.txt").write_text(TERMS, encoding="utf-8")
    flow = LedPackageFlow(tmp_path / "runs", render_svg=False)
    for value in (str(tmp_path / "library"), str(folder)):
        assert flow.answer(value)["accepted"], flow.last_refusal
    reads = next(i["reads"] for i in flow.listing if i["name"].endswith(".dat"))
    assert reads["read"] and reads["format"] == "zemax_bin" and reads["n_rays"] == 3_000
    assert flow.answer_default()["accepted"], flow.last_refusal
    facts = {"maker": "Synthetic Maker", "part": "SYN-2", "date": "revision A",
             "sources": {k: "datasheet, p. 1" for k in ("maker", "part", "date")}}
    for value in (facts, {"text": TERMS, "file": "disclaimer.txt"}):
        assert flow.answer(value)["accepted"], flow.last_refusal
    assert flow.answer_default()["accepted"], flow.last_refusal
    assert flow.state == "done", flow.problem
    entry = flow.library.entry(flow.result["key"])
    record = next(f for f in entry["files"] if f["role"] == "rays")
    assert record["read_as"] == "zemax_bin" and record["kept_as"].endswith(".TM25RAY")
    kept = flow.library.rays(flow.result["key"], 3_000)
    assert np.array_equal(kept.positions, rf.positions.astype(np.float32).astype(float))


def test_a_large_file_is_kept_as_a_subset_and_a_git_folder_is_a_library(tmp_path):
    top = tmp_path / "library"
    top.mkdir()
    (top / ".git").mkdir()
    (top / ".gitignore").write_text("leds.sqlite\n", encoding="utf-8")
    (top / "README.md").write_text("my LEDs\n", encoding="utf-8")
    package = make_package(tmp_path / "package", counts=(10_000,))
    flow = LedPackageFlow(tmp_path / "runs", render_svg=False)
    for value in (str(top), str(package)):
        assert flow.answer(value)["accepted"], flow.last_refusal
    assert flow.answer_default()["accepted"], flow.last_refusal
    for value in (stated(187.0), {"text": TERMS, "file": "disclaimer.txt"}):
        assert flow.answer(value)["accepted"], flow.last_refusal
    assert not flow.answer({"ray_counts": [10_000], "subset": 0})["accepted"]
    assert "subset" in flow.last_refusal["reason"]
    assert flow.answer({"ray_counts": [10_000], "subset": 2_000})["accepted"], flow.last_refusal
    assert flow.state == "done", flow.problem
    key = flow.result["key"]
    record = next(f for f in flow.library.entry(key)["files"] if f["role"] == "rays")
    assert record["ray_count"] == 10_000 and record["kept_rays"] == 2_000 and record["kept_as"] == "rays_2k.TM25RAY"
    full = read_rayfile(package / next(p.name for p in package.iterdir() if p.suffix == ".TM25RAY"))
    kept = flow.library.rays(key, 2_000)
    assert kept.n_rays == 2_000 and kept.total_flux == pytest.approx(full.total_flux, rel=1e-5)
    assert flow.library.summary(flow.library.entry(key))["ray_counts"] == [2_000]
    (top / "leds.sqlite").unlink()                       # a fresh clone: the database is rebuilt from the folders
    assert LedLibrary.open(top).entry(key)["key"] == key
