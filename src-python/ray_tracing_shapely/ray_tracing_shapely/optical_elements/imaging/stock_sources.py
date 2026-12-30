"""
Python-specific module: stock sources -- an open catalogue of stock lenses read into the stock-list format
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
Stock lenses from optoparts, each lens once
===============================================================================
**optoparts** (https://github.com/vineetpadia/optoparts) publishes vendors' stock lenses with their
prescriptions, each checked by its authors against the focal and back focal lengths the vendor prints. Its
part records are CC-BY-4.0 ("optoparts contributors"); the numbers are the vendors', and the vendors' names,
part numbers and trademarks are theirs. This module ships none of it: `download_optoparts` fetches the
records, at the commit this module was written against (`OPTOPARTS_COMMIT`), into the user's cache, after the
caller has shown `OPTOPARTS_TERMS`; a checkout of the repository works as well.

`build_stock` turns every lens record into a `stock.StockLens` (the stock-list format of `stock.py`, which
`nearest_parts` and the bridge's `substitute` read) and writes, into a folder:

- ``stock_list.json``: the stock list, **one part per lens**: a vendor's coating variants of the same lens
  (the same radii, thicknesses, glasses and diameter) are one part, its other part numbers in ``variants``;
- ``parts.jsonl``: per part, the variants with their coatings, links and dated prices, the design wavelength
  and the vendor's focal and back focal lengths, and optoparts' own checks;
- ``refused.jsonl``: every record not converted, with a code (`StockRefused`);
- ``manifest.json`` and the source's ``LICENSE`` and ``DATA_LICENSE``.

**Glasses.** A glass name is kept as the vendor writes it, in the catalogue its prefix names: ``H-`` CDGM,
``S-`` Ohara, ``E-`` and ``BAF11`` Hoya, else Schott. The crystals and fused silica (``FUSED_SILICA``,
``CAF2``, ``ZNSE``, ``SI``, ``MGF2``, ``SAPPHIRE``) keep their names in the catalogue ``crystal``; the bridge
resolves them to refractiveindex.info's data, the same entries optoparts used.
===============================================================================
"""

from __future__ import annotations

import datetime
import io
import json
import math
import os
import re
import shutil
import tarfile
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Tuple

from .stock import StockGlass, StockLens, StockList, StockListError, load_stock_list, stock_list_dict

SOURCE = "optoparts"
REPOSITORY = "https://github.com/vineetpadia/optoparts"
#: The commit this module was written against; another is read only when asked.
OPTOPARTS_COMMIT = "269723d64362c3ea7b785b576dee191c251927a5"
#: Shown before the download, as the source states its terms.
OPTOPARTS_TERMS = ("optoparts: part records under CC-BY-4.0, attribution \"optoparts contributors\"; each record "
                   "links to its vendor source; vendor names, part numbers and trademarks belong to their owners; "
                   "prices are dated snapshots. Code Apache-2.0; glass data CC0 (refractiveindex.info). "
                   + REPOSITORY)
STOCK_FORMAT = "stock_collection/1"
CRYSTALS = ("FUSED_SILICA", "CAF2", "ZNSE", "SI", "MGF2", "SAPPHIRE")
_SAFE = re.compile(r"^[A-Za-z0-9._+-]+$")


class StockRefused(ValueError):
    """A record not converted: ``code`` (``not_a_lens``, ``no_surfaces``, ``bad_surface``, ``unchecked``)
    and the reason."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def default_stock_dir(commit: str = OPTOPARTS_COMMIT) -> Path:
    """The folder the stock list is built into: ``~/.cache/ray_tracing_shapely/stock/optoparts-<commit>``."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "ray_tracing_shapely" / "stock" / f"{SOURCE}-{commit[:12]}"


def download_optoparts(dest: Optional[Path] = None, *, commit: str = OPTOPARTS_COMMIT,
                       progress: Optional[Callable[[str], None]] = None) -> Path:
    """Fetch optoparts at ``commit`` from GitHub and keep its lens records and licences in ``dest/raw`` (laid out
    as the repository's ``data/parts/<vendor>/<part>.json``); return that folder. Show `OPTOPARTS_TERMS` first.

    Raises:
        OSError: the download failed.
    """
    import urllib.request  # noqa: PLC0415
    dest = Path(dest) if dest is not None else default_stock_dir(commit)
    raw = dest / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    (raw / "data" / "parts").mkdir(parents=True)
    url = f"https://codeload.github.com/vineetpadia/optoparts/tar.gz/{commit}"
    request = urllib.request.Request(url, headers={"User-Agent": "ray-tracing-shapely stock import"})
    kept = 0
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 -- a fixed https URL
        with tarfile.open(fileobj=response, mode="r|gz") as tar:
            for member in tar:
                if not member.isfile():
                    continue
                parts = member.name.split("/")[1:]
                if parts in (["LICENSE"], ["DATA_LICENSE"]):
                    (raw / parts[0]).write_bytes(tar.extractfile(member).read())  # type: ignore[union-attr]
                    continue
                if len(parts) != 4 or parts[:2] != ["data", "parts"] or not parts[3].endswith(".json"):
                    continue
                if not (_SAFE.match(parts[2]) and _SAFE.match(parts[3])):
                    continue
                data = tar.extractfile(member).read()  # type: ignore[union-attr]
                try:
                    if json.loads(data).get("category") != "lens":
                        continue
                except (ValueError, AttributeError):
                    continue
                folder = raw / "data" / "parts" / parts[2]
                folder.mkdir(exist_ok=True)
                (folder / parts[3]).write_bytes(data)
                kept += 1
                if progress and kept % 2000 == 0:
                    progress(f"{kept} lens records kept")
    (raw / "commit.txt").write_text(commit + "\n", encoding="utf-8")
    return raw


def read_optoparts(root: Path) -> Iterator[Dict[str, Any]]:
    """Every lens record under ``root`` (a checkout, or `download_optoparts`'s folder), in file order."""
    for path in sorted((Path(root) / "data" / "parts").glob("*/*.json")):
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
        if record.get("category") == "lens":
            yield record


def glass_of(name: str) -> StockGlass:
    """A vendor's glass name in the catalogue its prefix names (``crystal`` for the crystals and silica)."""
    n = name.strip()
    up = n.upper()
    if up in CRYSTALS:
        return StockGlass(up, "crystal")
    if up.startswith("H-"):
        return StockGlass(n, "cdgm")
    if up.startswith("S-"):
        return StockGlass(n, "ohara")
    if up.startswith("E-") or up == "BAF11":
        return StockGlass(n, "hoya")
    return StockGlass(n, "schott")


def _radius(v: Any) -> float:
    if v is None:
        return math.inf
    r = float(v)
    return math.inf if r == 0.0 else r


def stock_part(record: Mapping[str, Any]) -> StockLens:
    """One optoparts lens record as a `StockLens` (its part number, its vendor's title as the note).

    Raises:
        StockRefused: a record that is not a lens, has no surfaces, or a surface the list cannot hold.
    """
    if record.get("category") != "lens":
        raise StockRefused("not_a_lens", f"category {record.get('category')!r}")
    lens = record.get("lens") or {}
    surfaces = lens.get("surfaces") or []
    if len(surfaces) < 2:
        raise StockRefused("no_surfaces", f"{len(surfaces)} surfaces")
    if not ((record.get("checks") or {}).get("prescription") or {}).get("passed"):
        raise StockRefused("unchecked", "optoparts' own prescription check did not pass")
    radii = tuple(_radius(s.get("radius_mm")) for s in surfaces)
    layers = surfaces[:-1]
    if str(surfaces[-1].get("material", "AIR")).upper() != "AIR" or \
            any(str(s.get("material", "")).upper() == "AIR" for s in layers):
        raise StockRefused("bad_surface", "glass after the last surface, or air inside the part")
    try:
        return StockLens(str(record.get("vendor", "")), str(record["part_number"]), radii,
                         tuple(float(s["thickness_mm"]) for s in layers),
                         tuple(glass_of(str(s["material"])) for s in layers),
                         None if lens.get("diameter_mm") is None else float(lens["diameter_mm"]),
                         None if lens.get("efl_mm") is None else float(lens["efl_mm"]), str(record.get("title", "")))
    except (StockListError, KeyError, TypeError, ValueError) as exc:
        raise StockRefused("bad_surface", str(exc)) from None


def lens_key(part: StockLens) -> Tuple[Any, ...]:
    """What makes two parts the same lens: the vendor, the radii, thicknesses, glasses and diameter."""
    return (part.supplier, tuple(None if math.isinf(r) else round(r, 3) for r in part.radii),
            tuple(round(t, 3) for t in part.thicknesses), tuple((g.name, g.catalogue) for g in part.glasses),
            None if part.diameter is None else round(part.diameter, 2))


def _variant(record: Mapping[str, Any]) -> Dict[str, Any]:
    offer = record.get("offer") or {}
    coating = record.get("coating") or {}
    return {"part": record.get("part_number"), "title": record.get("title"), "coating": coating.get("kind"),
            "bands": coating.get("bands") or [], "url": offer.get("url"), "unit_price": offer.get("unit_price"),
            "currency": offer.get("currency"), "price_retrieved_at": offer.get("retrieved_at")}


def _rank(record: Mapping[str, Any]) -> Tuple[int, int, str]:
    coating = str((record.get("coating") or {}).get("kind") or "")
    part = str(record.get("part_number", ""))
    return (0 if coating == "uncoated" else 1, len(part), part)


def build_stock(root: Path, out: Optional[Path] = None, *, commit: Optional[str] = None) -> Dict[str, Any]:
    """Convert every lens record under ``root`` into a stock list in ``out`` (each lens once, its variants
    named), with ``parts.jsonl``, ``refused.jsonl``, ``manifest.json`` and the licences; return the manifest."""
    import collections  # noqa: PLC0415
    root = Path(root)
    commit = commit or ((root / "commit.txt").read_text(encoding="utf-8").strip()
                        if (root / "commit.txt").exists() else "unknown")
    out = Path(out) if out is not None else default_stock_dir(commit if commit != "unknown" else OPTOPARTS_COMMIT)
    out.mkdir(parents=True, exist_ok=True)
    groups: Dict[Tuple[Any, ...], List[Tuple[StockLens, Dict[str, Any]]]] = {}
    codes: collections.Counter = collections.Counter()
    records = 0
    with open(out / "refused.jsonl", "w", encoding="utf-8") as bad:
        for record in read_optoparts(root):
            records += 1
            try:
                part = stock_part(record)
            except StockRefused as exc:
                codes[exc.code] += 1
                bad.write(json.dumps({"id": record.get("id"), "code": exc.code, "detail": exc.detail}) + "\n")
                continue
            groups.setdefault(lens_key(part), []).append((part, dict(record)))
    parts: List[StockLens] = []
    with open(out / "parts.jsonl", "w", encoding="utf-8") as f:
        for members in groups.values():
            members.sort(key=lambda m: _rank(m[1]))
            head, rec = members[0]
            others = tuple(m[0].part for m in members[1:])
            part = StockLens(head.supplier, head.part, head.radii, head.thicknesses, head.glasses, head.diameter,
                             head.focal_length, head.note, variants=others)
            parts.append(part)
            lens = rec.get("lens") or {}
            f.write(json.dumps({"part": part.as_dict(), "id": rec.get("id"),
                                "design_wavelength_nm": lens.get("design_wavelength_nm"),
                                "vendor_efl_mm": lens.get("efl_mm"), "vendor_bfl_mm": lens.get("bfl_mm"),
                                "lens_type": lens.get("lens_type"), "variants": [_variant(m[1]) for m in members],
                                "optoparts_checks": rec.get("checks") or {}, "checks": {}}) + "\n")
    _write_list(out, parts, commit)
    for name in ("LICENSE", "DATA_LICENSE"):
        if (root / name).exists():
            shutil.copyfile(root / name, out / name)
    manifest = {"format": STOCK_FORMAT, "source": SOURCE, "repository": REPOSITORY, "commit": commit,
                "terms": OPTOPARTS_TERMS, "built": datetime.datetime.now(datetime.timezone.utc).isoformat(
                    timespec="seconds"), "records": records, "parts": len(parts),
                "variants_folded": records - sum(codes.values()) - len(parts), "refused": sum(codes.values()),
                "refused_by_code": dict(codes.most_common()), "checked": False}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def _write_list(out: Path, parts: List[StockLens], commit: str) -> None:
    listed = stock_list_dict(parts, supplier=f"{SOURCE} {commit[:12]}")
    listed["catalogue"] = "schott"
    listed["source"] = OPTOPARTS_TERMS
    buf = io.StringIO()
    json.dump(listed, buf, indent=0)
    (out / "stock_list.json").write_text(buf.getvalue(), encoding="utf-8")


def load_stock(path: Optional[Path] = None) -> StockList:
    """The built stock list (`default_stock_dir` by default): each lens once."""
    path = Path(path) if path is not None else default_stock_dir()
    if not (path / "stock_list.json").exists():
        raise FileNotFoundError(f"no stock list at {path}: build it with "
                                "`python -m ray_tracing_shapely_optiland.lens_collection stock`")
    return load_stock_list(path / "stock_list.json")


def load_stock_parts(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """The built stock list's detail, one dictionary per part (`build_stock`'s ``parts.jsonl``)."""
    path = Path(path) if path is not None else default_stock_dir()
    with open(path / "parts.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_checked(path: Path, details: List[Dict[str, Any]], keep: Callable[[Dict[str, Any]], bool],
                  extra: Mapping[str, Any]) -> Dict[str, Any]:
    """Write the checked details back and the stock list again with only the parts ``keep`` accepts; return the
    updated manifest (``extra`` added to it)."""
    path = Path(path)
    with open(path / "parts.jsonl", "w", encoding="utf-8") as f:
        for d in details:
            f.write(json.dumps(d) + "\n")
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    kept = [d for d in details if keep(d)]
    parts = list(load_stock_list({"parts": [d["part"] for d in kept]})) if kept else []
    _write_list(path, parts, str(manifest.get("commit", "unknown")))
    manifest.update(dict(extra), listed=len(kept), checked=True)
    (path / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


__all__ = ["CRYSTALS", "OPTOPARTS_COMMIT", "OPTOPARTS_TERMS", "REPOSITORY", "SOURCE", "STOCK_FORMAT",
           "StockRefused", "build_stock", "default_stock_dir", "download_optoparts", "glass_of", "lens_key",
           "load_stock", "load_stock_parts", "read_optoparts", "stock_part", "write_checked"]
