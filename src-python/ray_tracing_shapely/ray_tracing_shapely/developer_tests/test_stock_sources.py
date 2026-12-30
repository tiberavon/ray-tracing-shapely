"""
Python-specific module: test stock sources -- an open stock catalogue read into the stock list, each lens once: functional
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
Stock lenses read from optoparts' record schema
===============================================================================
No vendor data: the records here are made up, in optoparts' schema (a
plano-convex singlet sold in two coatings, a cemented doublet, a crystal
lens, a record whose own check failed). They check that a record becomes a
stock part with its glasses in the catalogue their names point to, that the
coatings of one lens are one part with the others as its variants, that a
record not converted is listed with a code, and that the list reads back.
===============================================================================
"""

import json
import math

import pytest

from ray_tracing_shapely.optical_elements.imaging.stock import StockListError, load_stock_list, stock_list_dict
from ray_tracing_shapely.optical_elements.imaging.stock_sources import (StockRefused, build_stock, glass_of,
                                                                        lens_key, load_stock, load_stock_parts,
                                                                        stock_part, write_checked)


def _record(part, surfaces, *, vendor="acme", coating="uncoated", efl=100.0, passed=True, category="lens"):
    return {"schema_version": 1, "id": f"{vendor}:{part}", "vendor": vendor, "part_number": part,
            "title": f"made-up {part}", "category": category, "family": "made up",
            "offer": {"url": f"https://example.invalid/{part}", "currency": "USD", "unit_price": 10.0,
                      "retrieved_at": "2000-01-01T00:00:00Z"},
            "coating": {"kind": coating, "bands": []},
            "lens": {"lens_type": "plano-convex", "diameter_mm": 25.4, "efl_mm": efl, "bfl_mm": efl - 2.0,
                     "design_wavelength_nm": 587.6, "materials": [s[2] for s in surfaces[:-1]],
                     "surfaces": [{"radius_mm": r, "thickness_mm": t, "material": m} for r, t, m in surfaces]},
            "sources": [], "checks": {"prescription": {"passed": passed, "efl_traced_mm": efl}}}


SINGLET = [(51.5, 3.6, "N-BK7"), (None, 0.0, "AIR")]
DOUBLET = [(61.5, 6.0, "N-BAF10"), (-44.2, 2.5, "N-SF6HT"), (-129.0, 0.0, "AIR")]


def test_a_record_becomes_a_stock_part_with_its_glasses_catalogues():
    p = stock_part(_record("LA1", SINGLET))
    assert (p.supplier, p.part, p.radii, p.thicknesses, p.diameter, p.focal_length) == \
        ("acme", "LA1", (51.5, math.inf), (3.6,), 25.4, 100.0)
    assert p.shape == "plano-convex" and p.glasses[0].as_dict() == {"name": "N-BK7", "catalogue": "schott"}
    d = stock_part(_record("AC1", DOUBLET))
    assert d.shape == "doublet" and [g.name for g in d.glasses] == ["N-BAF10", "N-SF6HT"]
    assert [glass_of(n).catalogue for n in ("H-K9L", "S-TIH6", "E-FD10", "BAF11", "ZNSE", "Fused_Silica", "SF2")] == \
        ["cdgm", "ohara", "hoya", "hoya", "crystal", "crystal", "schott"]
    for rec, code in ((_record("X", SINGLET, passed=False), "unchecked"),
                      (_record("X", SINGLET, category="mirror"), "not_a_lens"),
                      (_record("X", SINGLET[:1]), "no_surfaces"),
                      (_record("X", [(50.0, 3.0, "N-BK7"), (None, 1.0, "AIR"), (-50.0, 0.0, "AIR")]), "bad_surface")):
        with pytest.raises(StockRefused) as exc:
            stock_part(rec)
        assert exc.value.code == code


def test_each_lens_is_listed_once_with_its_coatings_as_variants(tmp_path):
    root = tmp_path / "optoparts"
    folder = root / "data" / "parts" / "acme"
    folder.mkdir(parents=True)
    records = [_record("LA1-A", SINGLET, coating="broadband-AR"), _record("LA1", SINGLET),
               _record("LA1-B", SINGLET, coating="broadband-AR"), _record("AC1", DOUBLET),
               _record("ZN1", [(80.0, 4.0, "ZNSE"), (None, 0.0, "AIR")]), _record("BAD", SINGLET, passed=False)]
    for r in records:
        (folder / f"{r['part_number']}.json").write_text(json.dumps(r), encoding="utf-8")
    (root / "DATA_LICENSE").write_text("CC-BY-4.0", encoding="utf-8")
    m = build_stock(root, tmp_path / "out", commit="0123456789abcdef")
    assert (m["records"], m["parts"], m["variants_folded"], m["refused_by_code"]) == (6, 3, 2, {"unchecked": 1})
    stock = load_stock(tmp_path / "out")
    la1 = stock.part("LA1")                                 # the uncoated one stands for the lens
    assert la1.variants == ("LA1-A", "LA1-B") and len({lens_key(p) for p in stock}) == len(stock) == 3
    assert stock.part("ZN1").glasses[0].as_dict() == {"name": "ZNSE", "catalogue": "crystal"}
    detail = {d["part"]["part"]: d for d in load_stock_parts(tmp_path / "out")}
    assert [v["coating"] for v in detail["LA1"]["variants"]] == ["uncoated", "broadband-AR", "broadband-AR"]
    assert (tmp_path / "out" / "DATA_LICENSE").exists()
    # A list written and read again keeps the variants; a check that keeps one part lists one, and can list all again.
    again = load_stock_list(stock_list_dict(list(stock)))
    assert again.part("LA1").variants == ("LA1-A", "LA1-B")
    details = load_stock_parts(tmp_path / "out")
    write_checked(tmp_path / "out", details, lambda d: d["part"]["part"] == "AC1", {})
    assert [p.part for p in load_stock(tmp_path / "out")] == ["AC1"]
    m = write_checked(tmp_path / "out", details, lambda d: True, {"trace_agrees": 3})
    assert len(load_stock(tmp_path / "out")) == 3 and m["listed"] == 3 and m["checked"]
    # A part number listed as a variant of another part, or as a variant twice, is refused: one lens, one part.
    two = stock_list_dict(list(stock))
    other = next(p for p in two["parts"] if p["part"] == "AC1")
    other["variants"] = ["LA1-A"]
    with pytest.raises(StockListError, match="already a variant"):
        load_stock_list(two)
    other["variants"] = ["LA1"]
    with pytest.raises(StockListError, match="listed as a part too"):
        load_stock_list(two)
