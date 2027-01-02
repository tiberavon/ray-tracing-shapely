"""
Python-specific module: LED package flow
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
LED PACKAGE FLOW -- an agent brings a maker's package into the LED library
===============================================================================
A maker's package says what it holds in the maker's own words: file names,
an information sheet, a terms file. Reading those needs an agent; checking
the answers, hashing, reading the rays, writing the library is code. This
flow splits the work that way: it asks, the agent answers from what it has
read, and each answer is checked before it is taken.

    start -> awaiting_library -> awaiting_package -> awaiting_files
          -> awaiting_stated -> awaiting_terms -> awaiting_process
          -> processing -> done

- **library**: the top folder (``LedLibrary.open``: made if empty or absent;
  a folder holding other things refused).
- **package**: the unzipped folder, or one ray file. A zip is refused: the
  user unzips. The context then lists every file: size, SHA-256, and what
  ``read_rayfile`` makes of each ray file, IES TM-25 or Zemax binary, told
  by its first bytes (rays, unit, flux check, or why refused); files already in the library, with their key.
- **files**: what each file is (``ROLES``), and each ray file's count. The
  default is the flow's guess from names and extensions, for the agent to
  check. Refused: a file left out or unknown, a ray file the reader cannot
  read or whose count is not the file's, no ray file, two spectra, a
  spectrum that is not two columns of numbers.
- **stated**: the maker's facts, each with where it was read (``sources``):
  maker and part (required), date, origin, virtual focus (x, y, z mm),
  flux (value and unit, W or lm), spectrum. Refused: a fact with no source,
  a focus that is not three numbers, a unit other than W or lm.
- **terms**: the terms' text and the file it came from, or ``{"none": why}``.
- **process**: the ray counts to process (default: every one up to
  ``MAX_PROCESS_RAYS``), and ``subset``, if given: a file of more rays is
  kept as a random subset of that many (a library kept in git keeps its
  files small). Refused: a count the package does not have, only files
  already in the library, a subset that is not a positive whole number.
- **processing** writes the entry (``LedLibrary.add_package``): the
  processed files, ``source.json``, the rows; each processed file read back
  ray for ray and described. A failure sends the flow back to ``process``
  with the reason. The result is the key, the entry's summary and its checks.

The guide (``led_library.GUIDE``) is in the context of the first two
questions. Processing runs in the flow's step: seconds for a file of a
million rays; a file over ``MAX_PROCESS_RAYS`` is left out by default (the
largest makers' files, 20 M rays, are 560 MB).

The machine is ``flows.ObservableFlow``; it needs the ``flows`` extra.
===============================================================================
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from ...flows.fields import FlowField, explain_field
from ...flows.flow_base import ObservableFlow
from .led_library import GUIDE, ROLES, LedLibrary, LedLibraryError, file_sha256, read_spectrum_text
from .rayfile import read_rayfile, sniff_format

#: Ray files above this many rays are not processed unless asked for.
MAX_PROCESS_RAYS = 5_000_000
#: The facts ``stated`` takes, besides ``sources``.
STATED_KEYS = ("maker", "part", "date", "origin", "virtual_focus_mm", "flux", "spectrum", "other")

LED_PACKAGE_FIELDS: Dict[str, FlowField] = {
    "awaiting_library": FlowField(
        "library", "path",
        "Which folder is the LED library? Its top folder: an empty one makes a new library.",
        "the library keeps each LED in a folder of its own under it, and leds.sqlite",
        'e.g. "~/led_library"'),
    "awaiting_package": FlowField(
        "package", "path",
        "Which package? The folder the user unzipped it into, or a single ray file.",
        "every file is listed with what the reader makes of it; a zip is refused: the user unzips it",
        'e.g. "~/Downloads/rayfile_PART_IES_TM25"'),
    "awaiting_files": FlowField(
        "files", "json",
        "What is each file? {name: {\"role\": one of " + ", ".join(ROLES) + ", \"ray_count\": for rays}} for "
        "every file listed. The default is the flow's guess from the names: check it against the names and the "
        "information sheet.",
        "rays are processed, the spectrum and the STEP kept, the rest recorded; a ray count must be the file's",
        'e.g. {"rayfile_PART_100k.TM25RAY": {"role": "rays", "ray_count": 100000}, "info.pdf": '
        '{"role": "information"}}'),
    "awaiting_stated": FlowField(
        "stated", "json",
        "What does the maker state? {\"maker\", \"part\", \"date\", \"origin\", \"virtual_focus_mm\": [x, y, z], "
        "\"flux\": {\"value\", \"unit\": W or lm}, \"spectrum\", \"other\": {further facts, e.g. a second flux or "
        "the peak wavelength}, \"sources\": {fact: where it was read}}. Only what "
        "the maker states; null for the rest. Maker and part are required.",
        "kept as stated by the maker and checked against the rays (the focus against the apparent source, the "
        "flux against the rays'), never used in place of them",
        'e.g. {"maker": "Maker", "part": "X1", "virtual_focus_mm": [0, 0, -0.02], "flux": {"value": 187, '
        '"unit": "lm"}, "sources": {"maker": "info.pdf, p. 1", "part": "info.pdf, p. 1", "virtual_focus_mm": '
        '"info.pdf, p. 3", "flux": "info.pdf, p. 3"}}'),
    "awaiting_terms": FlowField(
        "terms", "json",
        "What are the maker's terms? {\"text\": word for word, \"file\": the file they came from}, or {\"none\": "
        "why there are none in the package}.",
        "the library keeps them in the entry: the files are used under them",
        'e.g. {"text": "The information is provided as is ...", "file": "disclaimer.txt"}'),
    "awaiting_process": FlowField(
        "process", "json",
        "Which ray files to process? {\"ray_counts\": [counts]}, and optionally \"subset\": n to keep a "
        f"larger file as a random subset of n rays. The default is every one up to {MAX_PROCESS_RAYS:,} rays, "
        "every ray kept.",
        "each is read, written in the library's layout, read back ray for ray and described",
        'e.g. {"ray_counts": [100000, 1000000]}, or {"ray_counts": [5000000], "subset": 1000000}'),
}

LED_PACKAGE_STATES = ["start", "awaiting_library", "awaiting_package", "awaiting_files", "awaiting_stated",
                      "awaiting_terms", "awaiting_process", "processing", "done"]

LED_PACKAGE_TRANSITIONS = [
    {"trigger": "begin", "source": "start", "dest": "awaiting_library"},
    {"trigger": "provide_library", "source": "awaiting_library", "dest": "awaiting_package",
     "before": "_provide_library"},
    {"trigger": "provide_package", "source": "awaiting_package", "dest": "awaiting_files",
     "before": "_provide_package"},
    {"trigger": "provide_files", "source": "awaiting_files", "dest": "awaiting_stated", "before": "_provide_files"},
    {"trigger": "provide_stated", "source": "awaiting_stated", "dest": "awaiting_terms", "before": "_provide_stated"},
    {"trigger": "provide_terms", "source": "awaiting_terms", "dest": "awaiting_process", "before": "_provide_terms"},
    {"trigger": "provide_process", "source": "awaiting_process", "dest": "processing", "before": "_provide_process"},
    {"trigger": "_advance", "source": "processing", "dest": "done", "conditions": "_processed"},
    {"trigger": "_advance", "source": "processing", "dest": "awaiting_process"},
    {"trigger": "reset", "source": "*", "dest": "start", "before": "_on_reset"},
]


#: Name words that make a table a spectrum, and a text an information sheet (the guess only).
SPECTRUM_WORDS = frozenset({"spd", "sed", "spectral", "wavelength"})
INFORMATION_WORDS = ("datasheet", "data_sheet", "readme", "info", "application")


def guess_role(name: str, reads: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """A file's role guessed from its name and extension, and from the reader (the flow's default)."""
    low, suffix = name.lower(), Path(name).suffix.lower()
    if reads is not None and reads.get("read"):
        return {"role": "rays", "ray_count": reads["n_rays"]}
    if suffix in (".step", ".stp", ".igs", ".iges", ".sldprt"):
        return {"role": "cad"}
    if suffix == ".pdf":
        return {"role": "information"}
    stem_words = set(Path(low).stem.replace("-", "_").replace(" ", "_").split("_"))
    if suffix in (".txt", ".csv", ".spectrum", ".sre") and ("spectr" in low or stem_words & SPECTRUM_WORDS):
        return {"role": "spectrum"}
    if any(w in low for w in ("disclaimer", "terms", "licen", "agreement")):
        return {"role": "terms"}
    if suffix in (".txt", ".md", ".html", ".htm") and any(w in low for w in INFORMATION_WORDS):
        return {"role": "information"}
    return {"role": "other"}


class LedPackageFlow(ObservableFlow):
    """Brings a maker's unzipped package into an LED library, asking an agent what it has read.

    Construct it (``begin()`` is called), then ``answer(value)`` each question in turn
    (``LED_PACKAGE_FIELDS``), or ``answer_default()`` where there is one. ``self.result`` at ``done``:
    the key, the entry's summary and its checks; ``self.library`` the library.

    Args:
        base_dir: Where the run's directory (events, state diagram, result) is written.
        run_id: An explicit run id, or None for a generated one.
        render_svg: Re-render ``state.svg`` on every move (needs Graphviz's ``dot``).
    """

    FIELDS = LED_PACKAGE_FIELDS
    PURPOSE = ("Bring a maker's LED package (unzipped by the user) into an LED library: the flow lists its "
               "files, the agent says what each is and what the maker states, the flow processes the ray files "
               "and records the checks. Read the guide (led_guide, or this flow's first question's context).")

    def __init__(self, base_dir: Path, run_id: Optional[str] = None, render_svg: bool = True) -> None:
        self._clear()
        super().__init__(name="led_package", states=LED_PACKAGE_STATES, transitions_list=LED_PACKAGE_TRANSITIONS,
                         initial="start", base_dir=base_dir, run_id=run_id, render_svg=render_svg)
        self.begin()

    def _clear(self) -> None:
        self.library: Optional[LedLibrary] = None
        self.package: Optional[Path] = None
        self.listing: List[Dict[str, Any]] = []
        self.known: Dict[str, str] = {}
        self.roles: Dict[str, Dict[str, Any]] = {}
        self.stated: Dict[str, Any] = {}
        self.terms: Dict[str, Any] = {}
        self.ray_counts: List[int] = []
        self.subset: Optional[int] = None
        self.problem: Optional[str] = None
        self.entry: Optional[Dict[str, Any]] = None
        self.result: Optional[Dict[str, Any]] = None

    def _on_reset(self, *args: Any, **kwargs: Any) -> None:
        super()._on_reset(*args, **kwargs)
        self._clear()

    def send_back_reason(self) -> Optional[str]:
        return self.problem

    # -- what each question shows ------------------------------------------------------------------------

    def _rays(self) -> Dict[str, Dict[str, Any]]:
        return {i["name"]: i["reads"] for i in self.listing if i.get("reads", {}).get("read")}

    def flow_field(self, state: str) -> Optional[FlowField]:
        """The files, stated and process questions default to what the package shows."""
        field = self.FIELDS.get(state)
        if field is None:
            return None
        default: Any = None
        if state == "awaiting_files" and self.listing:
            default = {i["name"]: guess_role(i["name"], i.get("reads")) for i in self.listing}
        elif state == "awaiting_process" and self.roles:
            counts = sorted(r["ray_count"] for r in self.roles.values() if r["role"] == "rays")
            default = {"ray_counts": [c for c in counts if c <= MAX_PROCESS_RAYS] or counts[:1]}
        else:
            return field
        return FlowField(field.name, field.kind, field.question, field.why, field.example, default=default)

    def question_context(self) -> Optional[Dict[str, Any]]:
        if self.state in ("awaiting_library", "awaiting_package"):
            return {"guide": GUIDE}
        if self.state in ("awaiting_files", "awaiting_stated", "awaiting_terms", "awaiting_process"):
            out: Dict[str, Any] = {"package": str(self.package), "files": self.listing,
                                   "already_in_library": self.known}
            if self.state == "awaiting_stated":
                texts = next((r["texts"] for r in self._rays().values() if r.get("texts")), None)
                out["ray_file_header_texts"] = texts
            return out
        return None

    def _ask(self) -> None:
        field = self.flow_field(self.state)
        explanation = field.explanation()
        if self.problem:
            explanation.message = f"{self.problem} -- {explanation.message}"
        self.set_explanation(explanation)
        self.emit_event(field=field.name, message=explanation.message)
        self.update_detail(waiting_on=field.name)

    def on_enter_awaiting_library(self, *_a, **_k) -> None:
        self._ask()

    def on_enter_awaiting_package(self, *_a, **_k) -> None:
        self._ask()

    def on_enter_awaiting_files(self, *_a, **_k) -> None:
        self._ask()

    def on_enter_awaiting_stated(self, *_a, **_k) -> None:
        self._ask()

    def on_enter_awaiting_terms(self, *_a, **_k) -> None:
        self._ask()

    def on_enter_awaiting_process(self, *_a, **_k) -> None:
        self._ask()

    # -- the answers -------------------------------------------------------------------------------------

    def _provide_library(self, path: str) -> None:
        try:
            self.library = LedLibrary.open(path)
        except (LedLibraryError, OSError) as e:
            raise ValueError(str(e)) from None
        self.emit_event(message=f"library {self.library.top}: {len(self.library.entries())} LEDs")

    def _provide_package(self, path: str) -> None:
        p = Path(path).expanduser()
        if p.suffix.lower() in (".zip", ".7z", ".rar", ".gz", ".tar"):
            raise ValueError(f"{p.name} is an archive: the user unzips it into a folder, and the answer is that "
                             "folder (the library never unzips)")
        if not p.exists():
            raise ValueError(f"{p} does not exist")
        base = p if p.is_dir() else p.parent
        paths = sorted(f for f in (p.rglob("*") if p.is_dir() else [p]) if f.is_file())
        if not paths:
            raise ValueError(f"{p}: no files")
        listing = []
        for f in paths:
            item: Dict[str, Any] = {"name": f.relative_to(base).as_posix(), "size": f.stat().st_size,
                                    "sha256": file_sha256(f)}
            fmt = sniff_format(f)
            if fmt is not None:
                try:
                    rf = read_rayfile(f, fmt)
                    item["reads"] = {"read": True, "format": fmt, "n_rays": rf.n_rays, "flux": rf.total_flux, "unit": rf.flux_unit,
                                     "flux_check": rf.flux_check, "texts": [t for t in rf.header.get("texts", [])]}
                except (OSError, ValueError) as e:
                    item["reads"] = {"read": False, "why": str(e)}
            listing.append(item)
        self.package, self.listing = p, listing
        known = self.library.known_files(i["sha256"] for i in listing)
        self.known = {i["name"]: known[i["sha256"]] for i in listing if i["sha256"] in known}
        self.emit_event(message=f"package {p.name}: {len(listing)} files, {len(self._rays())} ray files read",
                        files=len(listing))

    def _provide_files(self, answer: Any) -> None:
        if not isinstance(answer, dict):
            raise ValueError("files takes {name: {\"role\": ..., \"ray_count\": ...}} for every file listed")
        names = {i["name"] for i in self.listing}
        missing, unknown = sorted(names - set(answer)), sorted(set(answer) - names)
        if missing or unknown:
            raise ValueError("every file listed, and no other: " + "; ".join(
                part for part in (f"missing {missing}" if missing else "", f"not in the package {unknown}"
                                  if unknown else "") if part))
        reads = {i["name"]: i.get("reads") for i in self.listing}
        roles: Dict[str, Dict[str, Any]] = {}
        for name, r in answer.items():
            role = r.get("role") if isinstance(r, dict) else None
            if role not in ROLES:
                raise ValueError(f"{name}: role must be one of {list(ROLES)}, got {role!r}")
            entry = {"role": role}
            if role == "rays":
                got = reads.get(name)
                if not (got and got.get("read")):
                    why = got["why"] if got else "not a ray file in a format read (IES TM-25 or Zemax binary)"
                    raise ValueError(f"{name}: called rays, but the reader cannot read it: {why}")
                count = r.get("ray_count")
                if count != got["n_rays"]:
                    raise ValueError(f"{name}: ray_count {count!r}, but the file holds {got['n_rays']} rays")
                entry["ray_count"] = int(count)
            roles[name] = entry
        rays = [n for n, r in roles.items() if r["role"] == "rays"]
        spectra = [n for n, r in roles.items() if r["role"] == "spectrum"]
        if not rays:
            raise ValueError("no ray file: the library keeps LEDs by their rays")
        counts = [roles[n]["ray_count"] for n in rays]
        if len(set(counts)) != len(counts):
            raise ValueError(f"two ray files with one count {counts}: the library keeps one file per count")
        if len(spectra) > 1:
            raise ValueError(f"two spectra {spectra}: one at most; call the other 'other'")
        base = self.package if self.package.is_dir() else self.package.parent
        for name in spectra:
            try:
                read_spectrum_text(base / name)
            except (LedLibraryError, OSError) as e:
                raise ValueError(str(e)) from None
        self.roles = roles

    def _provide_stated(self, answer: Any) -> None:
        if not isinstance(answer, dict):
            raise ValueError("stated takes an object of the maker's facts, with their sources")
        unknown = sorted(set(answer) - set(STATED_KEYS) - {"sources"})
        if unknown:
            raise ValueError(f"unknown facts {unknown}: stated takes {list(STATED_KEYS)} and sources")
        for key in ("maker", "part"):
            if not (isinstance(answer.get(key), str) and answer[key].strip()):
                raise ValueError(f"{key} is required, as text")
        sources = answer.get("sources") or {}
        given = [k for k in STATED_KEYS if answer.get(k) is not None]
        unsourced = [k for k in given if not (isinstance(sources.get(k), str) and sources[k].strip())]
        if unsourced:
            raise ValueError(f"say where each fact was read (sources): none for {unsourced}")
        focus = answer.get("virtual_focus_mm")
        if focus is not None and not (isinstance(focus, list) and len(focus) == 3
                                      and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in focus)):
            raise ValueError(f"virtual_focus_mm is [x, y, z] in mm, in the rays' frame, got {focus!r}")
        flux = answer.get("flux")
        if flux is not None and not (isinstance(flux, dict) and flux.get("unit") in ("W", "lm")
                                     and isinstance(flux.get("value"), (int, float)) and flux["value"] > 0):
            raise ValueError(f"flux is {{\"value\": a number above 0, \"unit\": \"W\" or \"lm\"}}, got {flux!r}")
        other = answer.get("other")
        if other is not None and not (isinstance(other, dict) and other):
            raise ValueError(f"other is an object of further facts as the maker states them, got {other!r}")
        self.stated = {k: answer.get(k) for k in STATED_KEYS} | {"sources": {k: sources[k] for k in given}}

    def _provide_terms(self, answer: Any) -> None:
        names = {i["name"] for i in self.listing}
        if isinstance(answer, dict) and set(answer) == {"none"} and isinstance(answer["none"], str) \
                and answer["none"].strip():
            self.terms = {"none": answer["none"].strip()}
            return
        if not (isinstance(answer, dict) and isinstance(answer.get("text"), str) and answer["text"].strip()):
            raise ValueError("terms takes {\"text\": the terms, \"file\": where}, or {\"none\": why}")
        if answer.get("file") not in names:
            raise ValueError(f"file {answer.get('file')!r} is not in the package: the terms' file, as listed")
        self.terms = {"text": answer["text"].strip(), "file": answer["file"]}

    def _provide_process(self, answer: Any) -> None:
        counts = answer.get("ray_counts") if isinstance(answer, dict) else None
        have = {r["ray_count"]: n for n, r in self.roles.items() if r["role"] == "rays"}
        if not (isinstance(counts, list) and counts and all(isinstance(c, int) for c in counts)):
            raise ValueError(f"process takes {{\"ray_counts\": [counts]}}, from {sorted(have)}")
        absent = sorted(set(counts) - set(have))
        if absent:
            raise ValueError(f"no ray file of {absent} rays; the package has {sorted(have)}")
        new = [c for c in counts if have[c] not in self.known]
        if not new:
            keys = sorted({self.known[have[c]] for c in counts})
            raise ValueError(f"every ray file asked for is already in the library, as {keys}")
        subset = answer.get("subset")
        if subset is not None and not (isinstance(subset, int) and not isinstance(subset, bool) and subset > 0):
            raise ValueError(f"subset is a number of rays above 0, got {subset!r}")
        self.ray_counts, self.subset = sorted(counts), subset

    # -- processing ----------------------------------------------------------------------------------------

    def on_enter_processing(self, *_a, **_k) -> None:
        try:
            self.entry = self.library.add_package(self.package, self.listing, self.roles, self.stated, self.terms,
                                                  self.ray_counts, subset=self.subset)
            self.problem = None
        except (LedLibraryError, OSError, ValueError) as e:
            self.entry, self.problem = None, f"processing failed: {e}"
            self.emit_event(message=self.problem)
        self._advance()

    def _processed(self, *_a, **_k) -> bool:
        return self.entry is not None

    def on_enter_done(self, *_a, **_k) -> None:
        e = self.entry
        self.result = {"library": str(self.library.top), "key": e["key"], "summary": self.library.summary(e),
                       "checks": e["checks"], "trust": e["trust"]["level"]}
        self.finish(self.result)
        self.set_explanation(explain_field("done", f"The LED is in the library as {e['key']}.",
                                           "result: the key, the summary, the checks to confirm", ""))
        self.emit_event(message=f"done: {e['key']}", key=e["key"])


__all__ = ["LED_PACKAGE_FIELDS", "LedPackageFlow", "MAX_PROCESS_RAYS", "guess_role"]
