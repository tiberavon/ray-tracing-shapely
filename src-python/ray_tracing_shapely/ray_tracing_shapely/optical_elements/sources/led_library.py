"""
Python-specific module: LED library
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
LED LIBRARY -- the makers' LEDs a user has brought in, kept Zotero's way
===============================================================================
A user downloads a maker's package (ray files, a spectrum, CAD, an
information sheet, the terms), unzips it where they like, and an agent
brings it in through the flow ``led_package`` (``led_package_flow``). The
library is the folder the user chose; this module keeps it:

    <library>/                  the top folder, the user's choice
      leds.sqlite               one row per LED, and one per file of its package
      <KEY>/                    one folder per LED, an 8-character key
        rays_100k.TM25RAY       each ray file processed: read (TM-25 or Zemax
        rays_1M.TM25RAY         binary), and written in the one layout
                                write_tm25 writes, its rays and unit unchanged
                                (or, asked for, a larger file's random subset)
        spectrum.csv            the package's spectrum, as two columns
        package.step            the package's CAD, the STEP as given
        source.json             the whole row: rebuilds leds.sqlite

- **Processed, not as downloaded.** The library holds what its readers
  read. A reader added for another format writes the same processed file,
  so nothing after the flow changes. The download stays where the user put
  it; its files' names, sizes and SHA-256 are in the rows, so the same
  download is known again.
- **The key** is 8 characters drawn at random from digits and capitals
  without 0, 1 and O (``KEY_ALPHABET``), as Zotero keys its items: it says
  nothing about the LED and never has to change.
- **Two levels of trust.** An LED brought in is ``read``: its files filled
  their layouts and its checks are recorded (the rays' flux against the
  header and the maker's stated flux, the apparent source against the
  stated focus). It is ``confirmed`` when a person has compared it with
  the datasheet (``confirm``): who, when, and a note.
- **Facts, not rays, in the database**; the rays are in the processed files,
  the user's. Nothing here fetches from a maker or writes outside the top
  folder. A maker's files are used under the maker's terms, whose text is
  kept in the row.

``GUIDE`` is what an agent reads before bringing a package in; the agent
tools over the library are ``analysis.led_library_tools``.

stdlib and numpy only.
===============================================================================
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import hashlib
import json
import re
import secrets
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Union

import numpy as np

from .rayfile import Rayfile, read_rayfile, write_tm25

PathLike = Union[str, Path]

DB_NAME = "leds.sqlite"
#: What a library's top folder may hold besides the library: a git clone's files.
#: A folder holding only these is empty to ``open``.
TOP_EXTRAS = ("README.md", "LICENSE")
#: The seed of the random subset a large ray file is kept as (``add_package``'s ``subset``).
SUBSET_SEED = 0
SOURCE_JSON = "source.json"
#: Digits and capitals without 0, 1 and O: a key read aloud or copied by hand is not misread.
KEY_ALPHABET = "23456789ABCDEFGHIJKLMNPQRSTUVWXYZ"
KEY_LENGTH = 8
TRUST = ("read", "confirmed")
ROLES = ("rays", "spectrum", "cad", "information", "terms", "other")
#: A stated focus further than this from the apparent source, along z or across, is reported as a disagreement.
FOCUS_TOLERANCE_MM = 0.05
#: A stated flux further than this share from the rays' is reported as a disagreement.
STATED_FLUX_TOLERANCE = 0.02

GUIDE = """\
Bringing a maker's LED package into the library (the flow led_package).

1. The user has downloaded the package and unzipped it into a folder. The library never unzips.
2. Answer `library` with the library's top folder, and `package` with the unzipped folder.
   The flow lists every file: its size, SHA-256, and what the ray-file reader makes of it.
3. `files`: say what each file is. Roles: rays, spectrum, cad, information, terms, other.
   Read the names and, for the information sheet, its text. A ray file's count is checked against
   the file. A file of a few bytes is likely a placeholder: say so in your report. One spectrum at most; of the CAD, the STEP is kept (IGES and SLDPRT are the same solid).
4. `stated`: the facts the maker states, each with where you read it ("info.pdf, p. 3"): maker, part,
   date, where the origin is, the virtual focus (x, y, z in mm, in the rays' frame), the flux and its
   unit, what the spectrum is, and under `other` any further fact (a second flux in the other unit, the
   peak wavelength, the beam angle). Give only what the maker states; leave the rest null. These are kept as
   stated by the maker and checked against the rays, not used in place of them.
5. `terms`: the terms' text, word for word, and the file it came from. The library keeps it in the row.
6. `process`: which ray files to process (by ray count). Very large ones can be left out, or kept as a
   random subset ({"ray_counts": [...], "subset": 1000000}); the entry records the file's count and the seed.
The result is the LED's key, its row, and the checks a person confirms against the datasheet
(led_confirm). Find LEDs with led_find; a block (open_led) opens one's rays.

Notes by maker (what their packages have looked like; check each package, they change):
- ams OSRAM: a zip that is one folder per format (the folder name ends with the format, e.g. _IES_TM25).
  Ray files are named rayfile_<part>_<rays>_<date>_<format>.<ext>, several ray counts of one source
  (100k up to 20M). <part>_<date>_spectrum.txt is the typical radiometric spectrum, relative, two
  columns (nm, value). The CAD is <part>_<date>_geometry.STEP, .IGS and .SLDPRT, in the rays' frame,
  "not valid for optical raytracing". <part>_<date>_info.pdf states the origin (the centre of the
  package at the top of the emission window), the unit (mm), the virtual focus ("the starting points of
  the rays are not the position of the virtual focus"), the luminous flux, and the file names.
  disclaimer_<date>.txt holds the terms. In the TM-25 files the flux per ray is in lumens.
- Wurth Elektronik: one zip per format, each one ray file (<part>_5M_Rev<r>_<format>); no TM-25 is offered,
  the ZemaxBin .dat is the one read. Its header's flux is relative (1.0, in W) and its wavelength 0.55 um
  stands for none: take the flux and the spectrum from the datasheet, as `stated`.
"""


class LedLibraryError(ValueError):
    """A library that cannot be opened, an entry that does not exist, an answer it cannot take."""


def file_sha256(path: PathLike) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_label(n: int) -> str:
    """``100000`` -> ``"100k"``, ``1000000`` -> ``"1M"``; other counts as they are."""
    for div, unit in ((1_000_000, "M"), (1_000, "k")):
        if n >= div and n % div == 0:
            return f"{n // div}{unit}"
    return str(n)


def read_spectrum_text(path: PathLike) -> np.ndarray:
    """A spectrum file as (k, 2): the lines of two numbers (nm, value), split by tabs, commas, semicolons or
    spaces; other lines (a heading) skipped.

    Raises:
        LedLibraryError: Fewer than 3 such lines, wavelengths not increasing, or a negative value.
    """
    rows = []
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        parts = [p for p in re.split(r"[\t,; ]+", line.strip()) if p]
        if len(parts) != 2:
            continue
        try:
            rows.append((float(parts[0]), float(parts[1])))
        except ValueError:
            continue
    spec = np.array(rows, dtype=float).reshape(-1, 2)
    if len(spec) < 3:
        raise LedLibraryError(f"{Path(path).name}: fewer than 3 lines of two numbers: not a spectrum read here")
    if np.any(np.diff(spec[:, 0]) <= 0.0) or np.any(spec[:, 1] < 0.0):
        raise LedLibraryError(f"{Path(path).name}: the wavelengths must increase and the values be at least 0")
    return spec


_SCHEMA = """
CREATE TABLE IF NOT EXISTS leds (
    key TEXT PRIMARY KEY, maker TEXT, part TEXT, date TEXT, added_on TEXT, package TEXT,
    trust TEXT, confirmed_by TEXT, confirmed_on TEXT, confirm_note TEXT, entry TEXT);
CREATE TABLE IF NOT EXISTS files (
    key TEXT, name TEXT, role TEXT, size INTEGER, sha256 TEXT, kept_as TEXT, ray_count INTEGER);
CREATE INDEX IF NOT EXISTS files_sha ON files (sha256);
"""


class LedLibrary:
    """The library in a top folder (the module docstring). Open it with ``LedLibrary.open(top)``."""

    def __init__(self, top: Path) -> None:
        self.top = Path(top)
        self.db_path = self.top / DB_NAME

    # -- opening -------------------------------------------------------------------------------------------

    @classmethod
    def open(cls, top: PathLike, *, create: bool = True) -> "LedLibrary":
        """The library in ``top``: made there if the folder is empty or absent (its parent existing), rebuilt
        from its subfolders if ``leds.sqlite`` is missing.

        Raises:
            LedLibraryError: A folder holding other things and no library, a missing parent, or ``create``
                False with no library.
        """
        top = Path(top).expanduser()
        lib = cls(top)
        if lib.db_path.is_file():
            lib._connect().close()
            return lib
        keyed = [p for p in top.iterdir() if (p / SOURCE_JSON).is_file()] if top.is_dir() else []
        if keyed:
            lib.rebuild()
            return lib
        if not create:
            raise LedLibraryError(f"{top}: no LED library here ({DB_NAME})")
        if top.is_dir() and any(not (p.name.startswith(".") or p.name in TOP_EXTRAS) for p in top.iterdir()):
            raise LedLibraryError(f"{top} holds other things and no LED library: choose an empty folder, or the "
                                  f"top folder of a library (it has {DB_NAME})")
        if not top.parent.is_dir():
            raise LedLibraryError(f"{top}: its parent folder {top.parent} does not exist")
        top.mkdir(exist_ok=True)
        lib._connect().close()
        return lib

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path)
        con.executescript(_SCHEMA)
        return con

    def rebuild(self) -> int:
        """``leds.sqlite`` made again from every ``<KEY>/source.json``; returns how many entries."""
        if self.db_path.exists():
            self.db_path.unlink()
        n = 0
        for folder in sorted(self.top.iterdir()):
            src = folder / SOURCE_JSON
            if src.is_file():
                self._write_row(json.loads(src.read_text(encoding="utf-8")), write_json=False)
                n += 1
        if not n:
            self._connect().close()
        return n

    # -- keys and files ------------------------------------------------------------------------------------

    def new_key(self) -> str:
        """A key no entry has, and no folder under the top folder."""
        while True:
            key = "".join(secrets.choice(KEY_ALPHABET) for _ in range(KEY_LENGTH))
            if not (self.top / key).exists() and self.entry(key, missing_ok=True) is None:
                return key

    def known_files(self, digests: Iterable[str]) -> Dict[str, str]:
        """``{sha256: key}`` for the files already in the library among ``digests``."""
        digests = list(digests)
        if not digests:
            return {}
        con = self._connect()
        try:
            marks = ",".join("?" * len(digests))
            return dict(con.execute(f"SELECT sha256, key FROM files WHERE sha256 IN ({marks})", digests).fetchall())
        finally:
            con.close()

    # -- entries -------------------------------------------------------------------------------------------

    def _write_row(self, entry: Dict[str, Any], write_json: bool = True) -> None:
        key = entry["key"]
        con = self._connect()
        try:
            with con:
                con.execute("DELETE FROM leds WHERE key = ?", (key,))
                con.execute("DELETE FROM files WHERE key = ?", (key,))
                trust = entry.get("trust", {})
                con.execute("INSERT INTO leds VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (key, entry.get("maker"), entry.get("part"), entry.get("date"), entry.get("added_on"),
                             entry.get("package"), trust.get("level", "read"), trust.get("by"), trust.get("on"),
                             trust.get("note"), json.dumps(entry)))
                for f in entry.get("files", []):
                    con.execute("INSERT INTO files VALUES (?,?,?,?,?,?,?)",
                                (key, f["name"], f["role"], f["size"], f["sha256"], f.get("kept_as"),
                                 f.get("ray_count")))
        finally:
            con.close()
        if write_json:
            folder = self.top / key
            folder.mkdir(exist_ok=True)
            (folder / SOURCE_JSON).write_text(json.dumps(entry, indent=1, ensure_ascii=False) + "\n",
                                              encoding="utf-8")

    def entries(self) -> List[Dict[str, Any]]:
        con = self._connect()
        try:
            return [json.loads(e) for (e,) in con.execute("SELECT entry FROM leds ORDER BY added_on, key")]
        finally:
            con.close()

    def entry(self, key: str, *, missing_ok: bool = False) -> Optional[Dict[str, Any]]:
        con = self._connect()
        try:
            row = con.execute("SELECT entry FROM leds WHERE key = ?", (key,)).fetchone()
        finally:
            con.close()
        if row is None:
            if missing_ok:
                return None
            raise LedLibraryError(f"no LED {key!r} in {self.top}")
        return json.loads(row[0])

    def find(self, *, text: Optional[str] = None, maker: Optional[str] = None, part: Optional[str] = None,
             trust: Optional[str] = None, unit: Optional[str] = None,
             diameter_mm: Optional[Sequence[float]] = None, half_flux_deg: Optional[Sequence[float]] = None,
             flux: Optional[Sequence[float]] = None) -> List[Dict[str, Any]]:
        """The entries that match every criterion given: ``text`` anywhere in maker or part, ``maker`` and
        ``part`` as substrings (case ignored), ``trust`` and ``unit`` exactly, and ``[low, high]`` ranges (either
        end None) of the apparent diameter, the half-flux angle and the flux, read from the entry's
        description."""
        def within(value: Optional[float], span: Optional[Sequence[float]]) -> bool:
            if span is None:
                return True
            lo, hi = span
            return value is not None and (lo is None or value >= lo) and (hi is None or value <= hi)

        out = []
        for e in self.entries():
            d = e.get("description") or {}
            words = f"{e.get('maker') or ''} {e.get('part') or ''}".lower()
            if text is not None and text.lower() not in words:
                continue
            if maker is not None and maker.lower() not in (e.get("maker") or "").lower():
                continue
            if part is not None and part.lower() not in (e.get("part") or "").lower():
                continue
            if trust is not None and e.get("trust", {}).get("level") != trust:
                continue
            if unit is not None and d.get("flux_unit") != unit:
                continue
            if not (within(d.get("apparent_diameter_mm"), diameter_mm) and within(d.get("half_flux_deg"), half_flux_deg)
                    and within(d.get("flux"), flux)):
                continue
            out.append(e)
        return out

    def summary(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        """An entry in a few fields: what a list of them shows."""
        d = entry.get("description") or {}
        return {"key": entry["key"], "maker": entry.get("maker"), "part": entry.get("part"),
                "date": entry.get("date"), "trust": entry.get("trust", {}).get("level"),
                "ray_counts": sorted(f.get("kept_rays", f["ray_count"]) for f in entry.get("files", [])
                                     if f.get("kept_as") and f["role"] == "rays"),
                "flux": d.get("flux"), "flux_unit": d.get("flux_unit"),
                "apparent_diameter_mm": d.get("apparent_diameter_mm"), "half_flux_deg": d.get("half_flux_deg"),
                "offset_from_axis_mm": d.get("offset_from_axis_mm"),
                "disagreements": [c["what"] for c in entry.get("checks", []) if not c.get("agrees", True)]}

    def rays(self, key: str, count: Optional[int] = None) -> Rayfile:
        """An LED's processed rays: the file of ``count`` rays, or the smallest.

        Raises:
            LedLibraryError: No such LED, or no processed file of that count (the counts it has are named).
        """
        entry = self.entry(key)
        kept = {f.get("kept_rays", f["ray_count"]): f["kept_as"] for f in entry.get("files", [])
                if f["role"] == "rays" and f.get("kept_as")}
        if not kept:
            raise LedLibraryError(f"LED {key}: no processed ray file")
        count = min(kept) if count is None else int(count)
        if count not in kept:
            raise LedLibraryError(f"LED {key}: no processed file of {count} rays; it has {sorted(kept)}")
        return read_rayfile(self.top / key / kept[count])

    def confirm(self, key: str, who: str, note: str = "") -> Dict[str, Any]:
        """Record that ``who`` compared the LED with its datasheet (size, angle, flux): trust ``confirmed``."""
        if not (isinstance(who, str) and who.strip()):
            raise LedLibraryError("confirm: say who compared it with the datasheet")
        entry = self.entry(key)
        entry["trust"] = {"level": "confirmed", "by": who.strip(), "on": _dt.date.today().isoformat(),
                          "note": note}
        self._write_row(entry)
        return entry

    # -- bringing a package in (the flow's last step) ------------------------------------------------------

    def add_package(self, package: PathLike, listing: Sequence[Dict[str, Any]], roles: Dict[str, Dict[str, Any]],
                    stated: Dict[str, Any], terms: Dict[str, Any], ray_counts: Sequence[int],
                    subset: Optional[int] = None) -> Dict[str, Any]:
        """Process a package and write its entry: the flow ``led_package`` calls this once its answers are in.

        Args:
            package: The unzipped folder (or a single ray file).
            listing: The flow's listing: ``{"name", "size", "sha256", ...}`` per file, names relative to it.
            roles: ``{name: {"role", "ray_count"?}}``.
            stated: The maker's stated facts, each with where it was read.
            terms: ``{"text", "file"}``, or ``{"none": why}``.
            ray_counts: The ray files to process, by count.
            subset: A file of more rays than this is kept as a random subset of this many (seed
                ``SUBSET_SEED``), its flux scaled so the subset carries the file's; the record keeps the
                file's count (``ray_count``), the subset's (``kept_rays``) and the seed. None keeps every ray.

        Returns:
            The entry written.
        """
        from .source_description import describe  # noqa: PLC0415

        package = Path(package)
        base = package if package.is_dir() else package.parent
        key = self.new_key()
        folder = self.top / key
        folder.mkdir()
        try:
            files, descriptions, checks = [], {}, []
            for item in listing:
                name = item["name"]
                role = roles[name]["role"]
                record = {"name": name, "role": role, "size": item["size"], "sha256": item["sha256"]}
                src = base / name
                if role == "rays":
                    count = int(roles[name]["ray_count"])
                    record["ray_count"] = count
                    if count in ray_counts:
                        rf = read_rayfile(src)
                        keep = count
                        if subset is not None and count > subset:
                            keep = int(subset)
                            pick = np.sort(np.random.default_rng(SUBSET_SEED).choice(count, size=keep, replace=False))
                            scale = rf.total_flux / float(rf.flux[pick].sum())
                            rf = dataclasses.replace(rf, positions=rf.positions[pick], directions=rf.directions[pick],
                                                     flux=(rf.flux[pick] * scale).astype(np.float32).astype(float))
                            record.update(kept_rays=keep, subset_seed=SUBSET_SEED)
                        kept = f"rays_{count_label(keep)}.TM25RAY"
                        write_tm25(folder / kept, rf.positions, rf.directions, rf.flux, name=rf.name,
                                   spectrum_nm=rf.spectrum_nm, date=rf.header.get("date", ""),
                                   flux_unit=rf.flux_unit, radiant_flux_w=rf.header.get("radiant_flux_W"),
                                   luminous_flux_lm=rf.header.get("luminous_flux_lm"))
                        again = read_rayfile(folder / kept)
                        if not (np.array_equal(again.positions, rf.positions) and np.array_equal(again.flux, rf.flux)):
                            raise LedLibraryError(f"{name}: the processed file does not read back ray for ray")
                        record.update(kept_as=kept, read_as=rf.header.get("format"), header_texts=rf.header.get("texts"),
                                      flux_check=rf.flux_check)
                        focus = stated.get("virtual_focus_mm")
                        if keep in descriptions:
                            raise LedLibraryError(f"{name}: two ray files kept with {keep} rays; process one")
                        descriptions[keep] = describe(again, stated_focus_mm=focus).to_dict()
                        record["description"] = descriptions[keep]
                elif role == "spectrum":
                    spec = read_spectrum_text(src)
                    np.savetxt(folder / "spectrum.csv", spec, delimiter=",", header="wavelength_nm,relative",
                               comments="", fmt="%.6g")
                    record["kept_as"] = "spectrum.csv"
                elif role == "cad" and src.suffix.lower() in (".step", ".stp"):
                    shutil.copyfile(src, folder / "package.step")
                    record["kept_as"] = "package.step"
                files.append(record)
            if not descriptions:
                raise LedLibraryError("no ray file was processed")
            largest = max(descriptions)
            checks = _checks(descriptions, files, stated)
            entry = {"key": key, "maker": stated.get("maker"), "part": stated.get("part"), "date": stated.get("date"),
                     "added_on": _dt.datetime.now().isoformat(timespec="seconds"), "package": package.name,
                     "stated": stated, "terms": terms, "files": files, "description": descriptions[largest],
                     "described_from": largest, "checks": checks, "trust": {"level": "read"}}
            self._write_row(entry)
            return entry
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise


def _checks(descriptions: Dict[int, Dict[str, Any]], files: List[Dict[str, Any]],
            stated: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The checks a person confirms: each ``{"what", "agrees", ...}``."""
    out: List[Dict[str, Any]] = []
    for f in files:
        if f.get("flux_check"):
            c = f["flux_check"]
            out.append({"what": f"{f['name']}: the rays' flux against its header", "agrees": bool(c["agrees"]),
                        "rays": c["rays"], "header": c["header"], "unit": c["unit"]})
    d = descriptions[max(descriptions)]
    flux = stated.get("flux")
    if flux:
        if flux.get("unit") == d["flux_unit"]:
            ratio = d["flux"] / float(flux["value"]) if float(flux["value"]) > 0 else None
            out.append({"what": "the rays' flux against the maker's stated flux",
                        "agrees": ratio is not None and abs(ratio - 1.0) <= STATED_FLUX_TOLERANCE,
                        "rays": d["flux"], "stated": flux["value"], "unit": flux["unit"]})
        else:
            out.append({"what": "the maker's stated flux", "agrees": True,
                        "note": f"stated in {flux.get('unit')}, the rays in {d['flux_unit']}: not compared"})
    if d.get("from_stated_mm"):
        s = d["from_stated_mm"]
        out.append({"what": "the apparent source against the maker's stated virtual focus",
                    "agrees": abs(s["along_z_mm"]) <= FOCUS_TOLERANCE_MM and s["across_mm"] <= FOCUS_TOLERANCE_MM,
                    "along_z_mm": s["along_z_mm"], "across_mm": s["across_mm"], "tolerance_mm": FOCUS_TOLERANCE_MM})
    if len(descriptions) > 1:
        ds = [descriptions[k]["apparent_diameter_mm"] for k in sorted(descriptions)]
        spread = (max(ds) - min(ds)) / max(ds)
        out.append({"what": "the apparent diameter, one ray count against another", "agrees": spread <= 0.02,
                    "diameters_mm": dict(zip(map(str, sorted(descriptions)), ds))})
    return out


__all__ = ["DB_NAME", "FOCUS_TOLERANCE_MM", "GUIDE", "KEY_ALPHABET", "LedLibrary", "LedLibraryError", "ROLES",
           "TRUST", "count_label", "file_sha256", "read_spectrum_text"]
