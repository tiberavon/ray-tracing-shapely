"""
Python-specific module: collection reference -- designs of the lens collection confirmed by a second source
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
The reference set: collection designs a second source confirms
===============================================================================
A collection entry is a transcription. Its focal length recomputed from its own numbers shows that the conversion
works, not that the transcription matches the patent (`collection`'s *checked, not verified*). A second source
that prints the same lens is a check of the transcription: two transcriptions that agree surface by surface are
unlikely to share one typing error.

`read_beam42_listing` reads a prescription in Beam42's ``prescription.txt`` layout (its ``[lens data]`` table, its
``[variable distances]`` and its ``[patent info]``). Beam42 is GPL-3.0: its files are read on the user's machine to
compare, never copied, and this module holds none of their numbers. `confirm` compares each listing with the
collection's designs, scaled by a paraxial trace to a focal length of 1 (`scaled`), and keeps those that agree
within `CONFIRM` (the grouping's `SAME_LENS`): a `Confirmation` records the entry, the second source, its
reference, the largest difference in curvature, thickness and index, whether the patent numbers agree, and the
**lineage**: ``shared`` when the listing names the very file the entry was converted from, so the two are one
transcription and confirm nothing; ``not stated`` otherwise. Two transcriptions whose lineage is not stated may
still be copies; the record says so rather than calling them independent.

`REFERENCE_SET` is the set measured on os-optics-lens 0.4.0 against Beam42 at commit ``e5d6d2a796``, and against
the patent itself where a disagreement was settled by reading it (`PATENT_SOURCE`): entry ids, the listing's
folder name, the patent reference and the differences, no prescription. `reference_set` gives it as
`Confirmation`s, `confirmations_of` those of an entry and `confirmation_of` the strongest (the patent's first). The
collection's index gives it per design (``confirmed_by``).

**What it does not compare.** Aspheric coefficients and conics (a fingerprint holds the base curvatures), glasses
beyond n_d, and a zoom beyond the position each source lists first.
===============================================================================
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .collection import SAME_LENS, CollectionEntry, lens_fingerprint, normal_patent

#: Two transcriptions confirm each other when every surface, scaled to f = 1, agrees to these.
CONFIRM = dict(SAME_LENS)
BEAM42_SOURCE = "Beam42 (jfotoptix examples)"
BEAM42_COMMIT = "e5d6d2a796ee0979284b637c6de78c9aa8838eb8"

Rows = Tuple[Tuple[float, float, float], ...]


@dataclass(frozen=True)
class Listing:
    """A second source's prescription: ``rows`` per curved or glass surface (curvature, thickness after it,
    n_d after it), as `collection.lens_fingerprint` writes them but at the listing's own scale; ``patent`` and
    ``example`` as the listing states them; ``source_file`` the file it says it was made from, if any."""

    source: str
    name: str
    title: str
    rows: Rows
    patent: Optional[str] = None
    example: Optional[str] = None
    source_file: Optional[str] = None
    aspheric: bool = False


@dataclass(frozen=True)
class Confirmation:
    """An entry confirmed by a second source: the largest differences, surface by surface at f = 1, in
    curvature, thickness and n_d; ``patent`` ``same``, ``different`` or ``not stated``; ``lineage`` ``shared``
    (the listing names the entry's own source file) or ``not stated``; ``aspheric`` when the base surfaces only
    were compared."""

    entry: str
    source: str
    listing: str
    reference: str
    surfaces: int
    curvature: float
    thickness: float
    index: float
    patent: str
    lineage: str
    aspheric: bool = False

    @property
    def independent_of_entry(self) -> bool:
        """False when the two are known to be one transcription."""
        return self.lineage != "shared"

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


# --- reading a second source -----------------------------------------------------------------------------------


def _sections(text: str) -> Dict[str, List[List[str]]]:
    out: Dict[str, List[List[str]]] = {}
    current = None
    for line in text.splitlines():
        m = re.match(r"^\[(.+)\]\s*$", line)
        if m:
            current = m.group(1).strip().lower()
            out[current] = []
        elif current is not None and line.strip():
            out[current].append([c.strip() for c in line.split("\t")])
    return out


def _float(text: str) -> Optional[float]:
    try:
        return float(text)
    except ValueError:
        return None


def rows_of_surfaces(surfaces: Iterable[Tuple[float, float, float]]) -> Rows:
    """``(radius, thickness, n_d after)`` per surface, ``math.inf`` a plane and n_d 1 air, as fingerprint rows:
    a plane in air (the stop) adds its gap to the row before; the last thickness is 0."""
    rows: List[List[float]] = []
    glass_before = False
    for r, t, n in surfaces:
        plane_in_air = math.isinf(r) and n == 1.0 and not glass_before
        if plane_in_air and rows:
            rows[-1][1] += t
        elif not plane_in_air:
            rows.append([0.0 if math.isinf(r) else 1.0 / r, t, n])
        glass_before = n != 1.0
    if rows:
        rows[-1][1] = 0.0
    return tuple((c, t, n) for c, t, n in rows)


def read_beam42_listing(path: Path) -> Listing:
    """A ``prescription.txt`` in Beam42's layout, read for comparison. A radius ``AS`` (the stop), ``FS`` (a field
    or flare stop), ``CG`` (a cover glass) or 0 is a plane; a
    thickness given by name takes the first value of ``[variable distances]``.

    Raises:
        ValueError: a radius or thickness that is not a number.
    """
    path = Path(path)
    s = _sections(path.read_text(encoding="utf-8", errors="replace"))
    variable = {r[0]: r[1] for r in s.get("variable distances", []) if len(r) > 1}
    patent = {r[0]: r[1] for r in s.get("patent info", []) if len(r) > 1}
    notes = {r[0]: r[1] for r in s.get("notes", []) if len(r) > 1}
    title = next((r[1] for r in s.get("descriptive data", []) if r[0] == "title" and len(r) > 1), path.parent.name)
    surfaces = []
    for r in s.get("lens data", []):
        r = r + [""] * (4 - len(r))
        radius = math.inf if r[1] in ("AS", "FS", "CG") else _float(r[1])
        thickness = _float(r[2]) if r[2] else 0.0
        if thickness is None and r[2] in variable:
            thickness = _float(variable[r[2]].split()[0])
        if radius is None or thickness is None:
            raise ValueError(f"{path}: surface {r[0]}: radius {r[1]!r}, thickness {r[2]!r}")
        surfaces.append((math.inf if radius == 0.0 else radius, thickness, _float(r[3]) if r[3] else 1.0))
    source = notes.get("source prescription")
    return Listing(BEAM42_SOURCE, path.parent.name, title, rows_of_surfaces(surfaces),  # type: ignore[arg-type]
                   patent.get("number") or None, patent.get("example") or None, source,
                   bool(s.get("aspherical data")))


def read_beam42(folder: Path) -> Tuple[List[Listing], List[Tuple[str, str]]]:
    """Every ``*/prescription.txt`` under ``folder`` (Beam42's ``Examples/jfotoptix``): the listings read and
    ``(name, reason)`` for each that could not be."""
    listings, failed = [], []
    for p in sorted(Path(folder).glob("*/prescription.txt")):
        try:
            listings.append(read_beam42_listing(p))
        except ValueError as exc:
            failed.append((p.parent.name, str(exc)))
    return listings, failed


# --- comparing -------------------------------------------------------------------------------------------------


def paraxial_focal_length(rows: Rows) -> float:
    """The focal length of fingerprint rows by a paraxial trace at n_d from the object at infinity."""
    y, u, n = 1.0, 0.0, 1.0
    for c, t, n2 in rows:
        u = (n * u - y * c * (n2 - n)) / n2
        n = n2
        y += t * u
    return -1.0 / u if u else math.inf


def scaled(rows: Rows) -> Rows:
    """The rows scaled to a paraxial focal length of 1 (an afocal lens is left as it is)."""
    f = paraxial_focal_length(rows)
    if not math.isfinite(f) or f == 0:
        return rows
    return tuple((c * f, t / f, n) for c, t, n in rows)


def differences(a: Rows, b: Rows) -> Optional[Tuple[float, float, float]]:
    """The largest difference in curvature, thickness and index between two scaled fingerprints, or None when
    they have not the same number of surfaces."""
    if len(a) != len(b) or not a:
        return None
    return tuple(max(abs(x[k] - y[k]) for x, y in zip(a, b)) for k in range(3))  # type: ignore[return-value]


def _agrees(d: Optional[Tuple[float, float, float]], tolerance: Mapping[str, float]) -> bool:
    return d is not None and d[0] <= tolerance["curvature"] and d[1] <= tolerance["thickness"] and \
        d[2] <= tolerance["index"]


_FILE = re.compile(r"\bfile ([^\s,]+?)\.(?:zmx|txt|len|lens|json|seq|opt)\b", re.IGNORECASE)


def _stem(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    return re.sub(r"\.(zmx|txt|len|lens|json|seq|opt)$", "", Path(name).name, flags=re.IGNORECASE).lower()


def lineage(entry: CollectionEntry, listing: Listing) -> str:
    """``shared`` when the listing names the file the entry was converted from, else ``not stated``."""
    m = _FILE.search(entry.citation)
    own = _stem(m.group(1)) if m else None
    return "shared" if own is not None and own == _stem(listing.source_file) else "not stated"


def _patent(entry: CollectionEntry, listing: Listing) -> str:
    if not listing.patent or not entry.patents:
        return "not stated"
    return "same" if normal_patent(listing.patent) in {normal_patent(p) for p in entry.patents} else "different"


def reference_of(listing: Listing) -> str:
    """The listing's patent and example as one reference, or its title."""
    if listing.patent:
        ex = (listing.example or "").strip()
        ex = re.sub(r"^(ex(ample)?\.?\s*)", "", ex, flags=re.IGNORECASE)
        return f"{listing.patent.strip()} ex. {ex}" if ex else listing.patent.strip()
    return listing.title


def compare(entry: CollectionEntry, listing: Listing) -> Optional[Tuple[float, float, float]]:
    """The largest differences between an entry and a listing at f = 1, or None (other surface count, or no
    fingerprint)."""
    fp = lens_fingerprint(entry)
    return differences(scaled(fp), scaled(listing.rows)) if fp else None


def confirm(entries: Sequence[CollectionEntry], listings: Sequence[Listing], *,
            tolerance: Optional[Mapping[str, float]] = None) -> List[Confirmation]:
    """Each entry a listing agrees with (`CONFIRM` by default), the closest listing per entry, sorted by entry id.
    A listing is compared with every entry of its surface count."""
    tol = dict(tolerance or CONFIRM)
    prints: Dict[int, List[Tuple[CollectionEntry, Rows]]] = {}
    for e in entries:
        fp = lens_fingerprint(e)
        if fp:
            prints.setdefault(len(fp), []).append((e, scaled(fp)))
    best: Dict[str, Tuple[float, Confirmation]] = {}
    for li in listings:
        mine = scaled(li.rows)
        for e, theirs in prints.get(len(mine), []):
            d = differences(theirs, mine)
            if not _agrees(d, tol):
                continue
            score = d[0] / tol["curvature"] + d[1] / tol["thickness"] + d[2] / tol["index"]  # type: ignore[index]
            if e.id in best and best[e.id][0] <= score:
                continue
            best[e.id] = (score, Confirmation(e.id, li.source, li.name, reference_of(li), len(mine),
                                              round(d[0], 4), round(d[1], 4), round(d[2], 4),  # type: ignore[index]
                                              _patent(e, li), lineage(e, li), li.aspheric))
    return [c for _, c in sorted(best.values(), key=lambda x: x[1].entry)]


def disagreements(entries: Sequence[CollectionEntry], listings: Sequence[Listing], *,
                  tolerance: Optional[Mapping[str, float]] = None) -> List[Dict[str, Any]]:
    """Each listing whose patent an entry names but which no entry of that patent matches: the closest such
    entry, the differences (None for another surface count) and the surface where curvature differs most."""
    tol = dict(tolerance or CONFIRM)
    by_patent: Dict[str, List[CollectionEntry]] = {}
    for e in entries:
        for p in {normal_patent(p) for p in e.patents}:
            by_patent.setdefault(p, []).append(e)
    out = []
    for li in listings:
        if not li.patent:
            continue
        same = by_patent.get(normal_patent(li.patent), [])
        if not same:
            continue
        compared = [(e, compare(e, li)) for e in same]
        if any(_agrees(d, tol) for _, d in compared):
            continue
        ranked = sorted(compared, key=lambda x: (x[1] is None, sum(x[1]) if x[1] else 0.0))
        e, d = ranked[0]
        out.append({"listing": li.name, "reference": reference_of(li), "entry": e.id, "entries": len(same),
                    "surfaces": (len(li.rows), len(lens_fingerprint(e) or ())),
                    "differences": None if d is None else tuple(round(x, 4) for x in d),
                    "entry_within_1pct": e.checks.get("within_1pct")})
    return out


# --- the reference set -----------------------------------------------------------------------------------------

#: The second source of a design compared with the patent itself, as Google Patents prints its text.
PATENT_SOURCE = "the patent (as Google Patents prints its text)"

#: Measured on os-optics-lens 0.4.0: per entry the source (Beam42 at `BEAM42_COMMIT` by `confirm`, or the patent
#: itself), the listing (Beam42's folder, or the patent), the reference, the surfaces compared, the largest
#: differences at f = 1 (curvature, thickness, n_d), the patent's agreement and the lineage. No prescription is held.
REFERENCE_SET: Tuple[Tuple[Any, ...], ...] = (
    ('lens-00ef24b93e82', 'Beam42 (jfotoptix examples)', 'canon-fd300mm-f2.8-fluorite', 'US3868174 ex. 1', 9, 0.0029, 0.0002, 0.0001, 'same', 'not stated', False),
    ('lens-05f756a8fd1c', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8Z-1', 'US20210349293 ex. 1', 39, 0.004, 0.0009, 0.003, 'different', 'not stated', True),
    ('lens-06330ac7061e', 'Beam42 (jfotoptix examples)', 'zeiss-hasselblad-250mm-f5.6-superachromat', 'US3883229 ex. 2', 12, 0.0, 0.0, 0.0001, 'same', 'not stated', False),
    ('lens-07642d443d52', 'Beam42 (jfotoptix examples)', 'nikkor-35mm-f1.4AIS', 'US3576360 ex. 1', 16, 0.0001, 0.0, 0.0001, 'same', 'not stated', False),
    ('lens-09ad1babbc25', 'Beam42 (jfotoptix examples)', 'cosina-voigtlander-35mm-f1.2-II', 'JP2004-101880 ex. 2', 17, 0.0, 0.0, 0.0, 'same', 'not stated', True),
    ('lens-0f895ac9023b', 'Beam42 (jfotoptix examples)', 'nikkor-14-24mm-f2.8d', 'US7359125 ex. 1', 26, 0.0004, 0.0011, 0.0003, 'same', 'not stated', True),
    ('lens-1071da126b89', 'Beam42 (jfotoptix examples)', 'sigma-70-210mm-f2.8-apo', 'JP,06-051202 ex. 1', 31, 0.0005, 0.0001, 0.0001, 'different', 'not stated', False),
    ('lens-1768de63b2ec', 'Beam42 (jfotoptix examples)', 'canon-fd300mm-f2.8L', 'US4348084 ex. 4', 14, 0.0013, 0.0, 0.0001, 'different', 'not stated', False),
    ('lens-19a1be454444', 'Beam42 (jfotoptix examples)', 'canon-85mm-f1.5-serenar', 'US2645973 ex. 1', 11, 0.0003, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-1ba64970b2fd', 'Beam42 (jfotoptix examples)', 'canon-ef70-200mm-f2.8L-IS-II', 'US20090296231 ex. 2', 42, 0.0006, 0.0001, 0.0001, 'same', 'not stated', False),
    ('lens-1e65f4b688c0', 'Beam42 (jfotoptix examples)', 'angenieux-180mm-f2.3', 'US4726669 ex. 1', 14, 0.0035, 0.0001, 0.0005, 'same', 'not stated', False),
    ('lens-1e93f7d15ff4', 'Beam42 (jfotoptix examples)', 'ARRI-zeiss-master-prime', 'US20070236805 ex. 1', 23, 0.0002, 0.0, 0.0002, 'different', 'not stated', True),
    ('lens-20de42cf0792', 'Beam42 (jfotoptix examples)', 'olympus-zuiko-50mm-f1.8', 'US 4,728,179 Example ML (Olympus Zuiko Auto-S 50mm F1.8)', 10, 0.0, 0.0, 0.0, 'not stated', 'shared', False),
    ('lens-20f7d455f6cb', 'Beam42 (jfotoptix examples)', 'canon-85mm-f1.5-serenar', 'US2645973 ex. 1', 11, 0.0003, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-2148bf9b83b7', 'Beam42 (jfotoptix examples)', 'canon-ef200mm-f2L', 'JP 2008-145584 ex. 1', 29, 0.0001, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-21b6dd92b5c8', 'Beam42 (jfotoptix examples)', 'nikkor-50mm-f1.4AIS', 'US4448497 ex. 1', 13, 0.0029, 0.0003, 0.0022, 'same', 'not stated', False),
    ('lens-240b58a35283', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8-VR2', 'US8416506 ex. 6', 37, 0.0003, 0.0, 0.0006, 'same', 'not stated', False),
    ('lens-2672b7bc1244', 'Beam42 (jfotoptix examples)', 'leica-sl-summilux-50mm-f1.4', 'EP3136147 ex. 01', 22, 0.0, 0.0006, 0.0, 'not stated', 'not stated', True),
    ('lens-299615228b2a', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8E', 'US11378789 ex. 1', 40, 0.0001, 0.0, 0.0001, 'different', 'not stated', False),
    ('lens-2a5a870015db', 'Beam42 (jfotoptix examples)', 'nikkor-28mm-f3.5-ais', 'US4099850 ex. 5', 12, 0.0002, 0.0001, 0.0, 'same', 'not stated', False),
    ('lens-2db5189d65e1', 'Beam42 (jfotoptix examples)', 'nikkor-28mm-f3.5-auto-h', 'JP-S38-026133(1963) ex. 1', 12, 0.0002, 0.0001, 0.0008, 'not stated', 'not stated', False),
    ('lens-2fb3290d0487', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8-VR1', 'US6693750 ex. 1', 36, 0.0003, 0.0001, 0.0006, 'same', 'not stated', False),
    ('lens-2fd1fb7a5a13', 'Beam42 (jfotoptix examples)', 'canon-fl300mm-f5.6-fl', 'JP S47-008749 ex. 2', 11, 0.0088, 0.0003, 0.0001, 'different', 'not stated', False),
    ('lens-346426253096', 'Beam42 (jfotoptix examples)', 'sigma-200mm-f2', 'US20250321401 ex. 1', 33, 0.0, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-3472084afd74', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8Z-1', 'US20210349293 ex. 1', 39, 0.0, 0.0, 0.0, 'not stated', 'not stated', True),
    ('lens-3740b8bb188f', 'Beam42 (jfotoptix examples)', 'canon-rf50mm-f1.2L', 'US20190265441 ex. 2', 24, 0.0002, 0.0, 0.0, 'same', 'not stated', True),
    ('lens-39f5b691d95d', 'the patent (as Google Patents prints its text)', 'US3738736', 'US3738736, Example III', 13, 0.001, 0.0002, 0.0026, 'same', 'not stated', False),
    ('lens-3a1fd10d5e4d', 'Beam42 (jfotoptix examples)', 'nikkor-50mm-z-f1.2', 'WO 2021/241230 ex. 1', 34, 0.0015, 0.0008, 0.001, 'same', 'not stated', True),
    ('lens-3ac5acca08a6', 'the patent (as Google Patents prints its text)', 'US3738736', 'US3738736, Example III', 13, 0.0001, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-3b2c9e64ba46', 'Beam42 (jfotoptix examples)', 'nikkor-14-24mm-f2.8d', 'US7359125 ex. 1', 26, 0.0003, 0.0007, 0.0003, 'not stated', 'not stated', True),
    ('lens-3d177d2856aa', 'Beam42 (jfotoptix examples)', 'nikkor-85mm-f1.4-ai', 'US4396256 ex. 1', 12, 0.0099, 0.0006, 0.0011, 'same', 'not stated', False),
    ('lens-3d2a9fe28ef3', 'Beam42 (jfotoptix examples)', 'angenieux-35mm-f2.5', 'US2649022 ex. 1', 11, 0.0, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-3eb913d9c846', 'Beam42 (jfotoptix examples)', 'sigma-50mm-f1.2-ml', 'US 2025/0258361 ex. 1', 29, 0.0, 0.0, 0.0, 'same', 'not stated', True),
    ('lens-40b62a01f599', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8-VR2', 'US8416506 ex. 6', 37, 0.0, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-41b074ff76d8', 'Beam42 (jfotoptix examples)', 'canon-ef50mm-f1.4', 'JP 1994-242370 ex. 2', 13, 0.0001, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-43d555f5617d', 'Beam42 (jfotoptix examples)', 'nikkor-85mm-f1.4-ai', 'US4396256 ex. 1', 12, 0.0071, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-4597ff0d6555', 'Beam42 (jfotoptix examples)', 'leica-r-apo-280mm-f2.8', 'US5388006 ex. FR1F01', 15, 0.001, 0.0001, 0.0071, 'same', 'not stated', False),
    ('lens-48913914f7e7', 'Beam42 (jfotoptix examples)', 'angenieux-28mm-f3.5', 'US2696758 ex. 1', 12, 0.0001, 0.0001, 0.0, 'not stated', 'not stated', False),
    ('lens-4893fac38a5f', 'Beam42 (jfotoptix examples)', 'nikkor-28mm-f2.8-ais', 'US5917663 ex. 2', 16, 0.0001, 0.0, 0.0005, 'same', 'not stated', False),
    ('lens-499b4e594c1f', 'Beam42 (jfotoptix examples)', 'angenieux-35mm-f2.5', 'US2649022 ex. 1', 11, 0.0, 0.0, 0.0, 'different', 'not stated', False),
    ('lens-4cc6477e7783', 'Beam42 (jfotoptix examples)', 'canon-rf50mm-f1.4L', 'US20250251576 ex. 1', 26, 0.0003, 0.0, 0.0, 'same', 'not stated', True),
    ('lens-4e48b5202bf4', 'Beam42 (jfotoptix examples)', 'nikkor-400mm-f2.8E', 'JP2019-152887 Example 3 (Nikon AF-S Nikkor 400mm f/2.8 E FL ED VR)', 32, 0.0022, 0.0001, 0.0006, 'not stated', 'not stated', False),
    ('lens-4e9976af0386', 'Beam42 (jfotoptix examples)', 'canon-ef300mm-f2.8L', 'US6288845 ex. 1', 16, 0.0007, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-503e712f555b', 'Beam42 (jfotoptix examples)', 'canon-rf100-300mm-f2.8L', 'US 2026/0009984 ex. 4', 42, 0.0003, 0.0001, 0.0001, 'same', 'not stated', True),
    ('lens-50547d56af30', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8E', 'US11378789 ex. 1', 40, 0.0, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-50f8e24a050c', 'Beam42 (jfotoptix examples)', 'canon-rf70-200mm-f2.8LZ', 'US 2025/0155694 ex. 1', 34, 0.0, 0.0, 0.0, 'same', 'not stated', True),
    ('lens-53502c38c297', 'Beam42 (jfotoptix examples)', 'canon-50mm-f0.95', 'JP 1964-010178 ex. 1', 12, 0.0, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-55481ebfcee5', 'Beam42 (jfotoptix examples)', 'canon-28mm-f3.5-serenar', 'US2645974 ex. 1', 10, 0.0008, 0.0, 0.0001, 'same', 'not stated', False),
    ('lens-566b5a943d5d', 'Beam42 (jfotoptix examples)', 'canon-ef50mm-f1.4', 'JP 1994-242370 ex. 2', 13, 0.0, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-5d1ed2f75346', 'Beam42 (jfotoptix examples)', 'leica-m-summicron-50mm-f2', 'US4123144 ex. 9', 10, 0.003, 0.0002, 0.006, 'same', 'not stated', False),
    ('lens-5dc48ec845cb', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8Z-II', 'WO 2026/172598 ex. 1', 36, 0.0004, 0.0001, 0.0, 'same', 'not stated', True),
    ('lens-5f4afc3ade9f', 'Beam42 (jfotoptix examples)', 'canon-ef70-200mm-f2.8L-IS-II', 'US20090296231 ex. 2', 42, 0.0001, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-60c2b38ec618', 'Beam42 (jfotoptix examples)', 'nikkor-80-200mm-f2.8AFD', 'JP-S62-108218 ex. 3', 27, 0.0041, 0.0013, 0.0005, 'different', 'not stated', False),
    ('lens-62c4a225fc0d', 'Beam42 (jfotoptix examples)', 'canon-fd300mm-f2.8-fluorite', 'US3868174 ex. 1', 9, 0.0012, 0.0001, 0.0, 'same', 'not stated', False),
    ('lens-6354397eb41e', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8Z-1', 'US20210349293 ex. 1', 39, 0.0, 0.0, 0.0001, 'different', 'not stated', True),
    ('lens-63682186005d', 'Beam42 (jfotoptix examples)', 'olympus-zuiko-50mm-f1.2', 'US4099843 ex. 6', 13, 0.0, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-65111a025afe', 'Beam42 (jfotoptix examples)', 'nikkor-400mm-f2.8E', 'JP2019-152887 Example 3 (Nikon AF-S Nikkor 400mm f/2.8 E FL ED VR)', 32, 0.0001, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-671da14ec257', 'Beam42 (jfotoptix examples)', 'canon-28mm-f3.5-serenar', 'US2645974 ex. 1', 10, 0.0008, 0.0, 0.0001, 'same', 'not stated', False),
    ('lens-6748f12b47ea', 'Beam42 (jfotoptix examples)', 'nikkor-35mm-f1.4AIS', 'US3576360 ex. 1', 16, 0.0, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-69bb8f097b33', 'Beam42 (jfotoptix examples)', 'olympus-zuiko-350mm-f2.8', 'JP 1983-014810 Example 3 (Olympus Zuiko Auto-T 350mm F2.8)', 14, 0.0002, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-6abca8020ce5', 'Beam42 (jfotoptix examples)', 'nikkor-80-200mm-f2.8ED', 'US4468097 ex. 2', 26, 0.0025, 0.0005, 0.0025, 'same', 'not stated', False),
    ('lens-6cc90b1d2371', 'Beam42 (jfotoptix examples)', 'nikkor-120-300mm-f2.8E', 'JP2020-177057 ex. 1', 44, 0.0001, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-6dca4a8d78fb', 'Beam42 (jfotoptix examples)', 'cosina-voigtlander-35mm-f3.5', 'JP 2026-098935 ex. 2', 10, 0.0002, 0.0, 0.0, 'different', 'not stated', True),
    ('lens-70859d51abb3', 'Beam42 (jfotoptix examples)', 'cosina-voigtlander-50mm-f1.0', 'JP2023-063766 ex. 1', 16, 0.0, 0.0, 0.0, 'same', 'not stated', True),
    ('lens-72451247ff91', 'Beam42 (jfotoptix examples)', 'nikkor-80-200mm-f2.8ED', 'US4468097 ex. 2', 26, 0.0018, 0.0004, 0.0003, 'not stated', 'not stated', False),
    ('lens-73c978821b7c', 'Beam42 (jfotoptix examples)', 'ARRI-zeiss-master-prime', 'US20070236805 ex. 1', 23, 0.0013, 0.0003, 0.0006, 'different', 'not stated', True),
    ('lens-7c654a0cd97d', 'Beam42 (jfotoptix examples)', 'olympus-zuiko-50mm-f1.8', 'US 4,728,179 Example ML (Olympus Zuiko Auto-S 50mm F1.8)', 10, 0.0003, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-7e9c549f5f93', 'Beam42 (jfotoptix examples)', 'nikkor-80-200mm-f2.8AFS', 'JP-2000-019398 ex. 1', 32, 0.0084, 0.0014, 0.0047, 'same', 'not stated', False),
    ('lens-80a580aa0363', 'Beam42 (jfotoptix examples)', 'nikkor-28mm-f3.5-ais', 'US4099850 ex. 5', 12, 0.0006, 0.0003, 0.0003, 'same', 'not stated', False),
    ('lens-8261a8b6ee6d', 'Beam42 (jfotoptix examples)', 'nikkor-80-200mm-f2.8AFS', 'JP-2000-019398 ex. 1', 32, 0.0015, 0.0002, 0.0033, 'same', 'not stated', False),
    ('lens-86aa37e74635', 'Beam42 (jfotoptix examples)', 'nikkor-50mm-f1.4AIS', 'US4448497 ex. 1', 13, 0.0007, 0.0001, 0.0008, 'same', 'not stated', False),
    ('lens-888d43b35eca', 'Beam42 (jfotoptix examples)', 'canon-ef300mm-f2.8L', 'US6288845 ex. 1', 16, 0.0012, 0.0, 0.0001, 'same', 'not stated', False),
    ('lens-8c5811dd5b71', 'Beam42 (jfotoptix examples)', 'canon-rf45mm-f1.2', 'US20260194735 ex. 1', 18, 0.0, 0.0017, 0.0, 'same', 'not stated', True),
    ('lens-927f624182c7', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8-VR2', 'US8416506 ex. 6', 37, 0.0004, 0.0001, 0.0, 'same', 'not stated', False),
    ('lens-92fc2a1286b8', 'Beam42 (jfotoptix examples)', 'canon-ef300mm-f2.8L-is', 'US6115188 ex. 1', 28, 0.0007, 0.0, 0.0001, 'not stated', 'not stated', False),
    ('lens-93fb78891040', 'Beam42 (jfotoptix examples)', 'canon-ef300mm-f2.8L-is', 'US6115188 ex. 1', 28, 0.0007, 0.0, 0.0001, 'same', 'not stated', False),
    ('lens-9444db0898d7', 'Beam42 (jfotoptix examples)', 'nikkor-28mm-f2.8-ais', 'US5917663 ex. 2', 16, 0.0017, 0.0004, 0.0003, 'same', 'not stated', False),
    ('lens-98045eeff094', 'Beam42 (jfotoptix examples)', 'leica-r-summicron-50mm-f2', 'US4123144 ex. 8', 10, 0.005, 0.0004, 0.0072, 'same', 'not stated', False),
    ('lens-989ae04e7d13', 'Beam42 (jfotoptix examples)', 'nikkor-120-300mm-f2.8E', 'JP2020-177057 ex. 1', 44, 0.0033, 0.0005, 0.0036, 'same', 'not stated', False),
    ('lens-9ad10809ebde', 'Beam42 (jfotoptix examples)', 'nikkor-28mm-z-f2.8', 'WO2022/071249 ex. 2', 20, 0.0, 0.0018, 0.0, 'not stated', 'not stated', True),
    ('lens-9dfdaad09f1b', 'Beam42 (jfotoptix examples)', 'nikkor-85mm-f1.4-ai', 'US4396256 ex. 1', 12, 0.0099, 0.0006, 0.0011, 'not stated', 'not stated', False),
    ('lens-a1a95eb12db3', 'Beam42 (jfotoptix examples)', 'canon-ef200mm-f2L', 'JP 2008-145584 ex. 1', 29, 0.0001, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-a4881e860312', 'Beam42 (jfotoptix examples)', 'sigma-120-300mm-f2.8', 'JP2012-027217 ex. 5', 41, 0.0001, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-a491a7e09579', 'Beam42 (jfotoptix examples)', 'canon-35mm-f1.8', 'US2854890 ex. 1', 11, 0.0007, 0.0, 0.0002, 'not stated', 'not stated', False),
    ('lens-a5054b8c9b24', 'Beam42 (jfotoptix examples)', 'canon-rf50mm-f1.2L', 'US20190265441 ex. 2', 24, 0.0, 0.0, 0.0, 'not stated', 'not stated', True),
    ('lens-aaf762d0774d', 'Beam42 (jfotoptix examples)', 'canon-28mm-f3.5-serenar', 'US2645974 ex. 1', 10, 0.0008, 0.0, 0.0001, 'not stated', 'not stated', False),
    ('lens-ae741e6a3488', 'Beam42 (jfotoptix examples)', 'nikkor-70-200mm-f2.8E', 'US11378789 ex. 1', 40, 0.0071, 0.0021, 0.0006, 'different', 'not stated', False),
    ('lens-aecd5d0c44c1', 'Beam42 (jfotoptix examples)', 'canon-fd300mm-f2.8L', 'US4348084 ex. 4', 14, 0.0007, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-b4a3009b36a1', 'Beam42 (jfotoptix examples)', 'canon-ef200mm-f1.8L', 'JP-H01-102413 ex. 1', 18, 0.0, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-ba21dcf80543', 'Beam42 (jfotoptix examples)', 'canon-rf70-200mm-f2.8L', 'JP 2021-056407 ex. 3', 29, 0.0, 0.0, 0.0, 'not stated', 'not stated', True),
    ('lens-baeba378b882', 'Beam42 (jfotoptix examples)', 'nikkor-50mm-f1.1', 'US2828671 ex. 1', 15, 0.0026, 0.0002, 0.0009, 'same', 'not stated', False),
    ('lens-c15218ce60b0', 'Beam42 (jfotoptix examples)', 'canon-fd300mm-f2.8L', 'US4348084 ex. 4', 14, 0.0007, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-c22c6e87b58d', 'Beam42 (jfotoptix examples)', 'nikkor-80-200mm-f2.8AFS', 'JP-2000-019398 ex. 1', 32, 0.0015, 0.0002, 0.0033, 'not stated', 'not stated', False),
    ('lens-c9572d0abece', 'Beam42 (jfotoptix examples)', 'angenieux-28mm-f3.5', 'US2696758 ex. 1', 12, 0.0001, 0.0001, 0.0, 'different', 'not stated', False),
    ('lens-d4d873a02ac3', 'Beam42 (jfotoptix examples)', 'nikkor-58mm-z-f0.95', 'US12025779B2 ex. 1', 29, 0.0005, 0.0001, 0.0014, 'different', 'not stated', True),
    ('lens-d68723ec1c53', 'Beam42 (jfotoptix examples)', 'canon-ef300mm-f2.8L-is', 'US6115188 ex. 1', 28, 0.0008, 0.0, 0.0001, 'same', 'not stated', False),
    ('lens-d6f5e5ea0c90', 'the patent (as Google Patents prints its text)', 'US4176913', 'US4176913, Second Embodiment, focused at infinity', 18, 0.0003, 0.0, 0.0, 'same', 'not stated', False),
    ('lens-e0d875df30fe', 'Beam42 (jfotoptix examples)', 'nikkor-50mm-f1.4AIS', 'US4448497 ex. 1', 13, 0.0028, 0.0003, 0.0022, 'not stated', 'not stated', False),
    ('lens-e1100d445022', 'Beam42 (jfotoptix examples)', 'leica-r-summicron-50mm-f2', 'US4123144 ex. 8', 10, 0.0048, 0.0003, 0.0072, 'not stated', 'not stated', False),
    ('lens-e3ee4b594813', 'Beam42 (jfotoptix examples)', 'nikkor-28mm-f3.5-ais', 'US4099850 ex. 5', 12, 0.0, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-e3fb117b6964', 'Beam42 (jfotoptix examples)', 'nikkor-400mm-f2.8E', 'JP2019-152887 Example 3 (Nikon AF-S Nikkor 400mm f/2.8 E FL ED VR)', 32, 0.0029, 0.0001, 0.0, 'not stated', 'not stated', False),
    ('lens-e591f62753e6', 'Beam42 (jfotoptix examples)', 'canon-rf10-20mm-f4L', 'US20240045184 ex. 1', 28, 0.0, 0.0, 0.0, 'same', 'not stated', True),
    ('lens-e9137a59802c', 'Beam42 (jfotoptix examples)', 'canon-85mm-f1.5-serenar', 'US2645973 ex. 1', 11, 0.0003, 0.0, 0.0, 'not stated', 'shared', False),
    ('lens-f088b51c612d', 'Beam42 (jfotoptix examples)', 'nikkor-35mm-f1.4AIS', 'US3576360 ex. 1', 16, 0.0002, 0.0, 0.0001, 'not stated', 'not stated', False),
    ('lens-f72f81bb9235', 'Beam42 (jfotoptix examples)', 'sigma-120-300mm-f2.8', 'JP2012-027217 ex. 5', 41, 0.0, 0.0, 0.0, 'not stated', 'not stated', False),
    ('lens-fc0f8ff05362', 'Beam42 (jfotoptix examples)', 'nikkor-28mm-f3.5-auto-h', 'JP-S38-026133(1963) ex. 1', 12, 0.0002, 0.0001, 0.0008, 'different', 'not stated', False),
)


def reference_set() -> List[Confirmation]:
    """`REFERENCE_SET` as confirmations."""
    return [Confirmation(*row) for row in REFERENCE_SET]


def confirmations_of(entry_id: str) -> List[Confirmation]:
    """The reference set's confirmations of an entry, the patent's first."""
    return sorted((c for c in reference_set() if c.entry == entry_id), key=lambda c: c.source != PATENT_SOURCE)


def confirmation_of(entry_id: str) -> Optional[Confirmation]:
    """The strongest confirmation of an entry (the patent's, else a second source's), or None. A source that is
    the entry's own transcription (lineage ``shared``) confirms nothing."""
    return next((c for c in confirmations_of(entry_id) if c.independent_of_entry), None)


def confirmation_text(c: Confirmation) -> str:
    """One line for an index or an answer: the source, the reference, the differences and the lineage."""
    where = c.source if c.source == PATENT_SOURCE else f"{c.source}, {c.listing}"
    return (f"{where} ({c.reference}): {c.surfaces} surfaces agree at f = 1 to curvature {c.curvature:g}, "
            f"thickness {c.thickness:g}, n_d {c.index:g}" + ("; base surfaces only (aspheric)" if c.aspheric else "") +
            ("; the same transcription (lineage shared)" if c.lineage == "shared" else ""))


def reference_rows(confirmations: Iterable[Confirmation]) -> str:
    """Confirmations as the Python rows of `REFERENCE_SET`, one per line."""
    return "\n".join(f"    ({c.entry!r}, {c.source!r}, {c.listing!r}, {c.reference!r}, {c.surfaces}, {c.curvature!r}, "
                     f"{c.thickness!r}, {c.index!r}, {c.patent!r}, {c.lineage!r}, {c.aspheric!r})," for c in confirmations)


__all__ = ["BEAM42_COMMIT", "BEAM42_SOURCE", "CONFIRM", "PATENT_SOURCE", "REFERENCE_SET", "Confirmation", "Listing", "compare",
           "confirm", "confirmation_of", "confirmation_text", "confirmations_of", "differences", "disagreements", "lineage", "paraxial_focal_length",
           "read_beam42", "read_beam42_listing", "reference_of", "reference_rows", "reference_set",
           "rows_of_surfaces", "scaled"]
