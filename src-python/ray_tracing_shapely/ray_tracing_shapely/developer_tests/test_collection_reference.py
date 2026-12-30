"""
Python-specific module: test collection reference -- a collection design confirmed by a second source: functional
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
A second source's listing compared with the collection's design
===============================================================================
No Beam42 file and no patent: the listing here is written for the test, in
Beam42's prescription layout, from the made-up singlet of the collection's
tests. They check that the listing reads (a named thickness, the stop), that
the comparison is made at f = 1 so a listing at another scale agrees, that a
bent lens does not, that a listing naming the design's own file is a copy
(lineage shared) and confirms nothing, and that the index marks a design the
reference set confirms. The reference set itself is checked for its form.
===============================================================================
"""

import dataclasses
import json
import math

from ray_tracing_shapely.optical_elements.imaging import collection_reference as R
from ray_tracing_shapely.optical_elements.imaging.collection import (build_index, convert, find, lens_fingerprint,
                                                                     open_index)

from ray_tracing_shapely.developer_tests.test_lens_collection import ATTRIBUTION, NOTICES, _record


def _listing(path, *, scale=2.0, bend=1.0, source_file=None):
    """The made-up singlet (r 50, -50, t 5, n 1.5168) at ``scale``, its stop in front, in Beam42's layout."""
    folder = path / f"made-up-{scale:g}-{bend:g}"
    folder.mkdir(parents=True)
    notes = f"source prescription\t{source_file}\n" if source_file else "Generated for a test\n"
    folder.joinpath("prescription.txt").write_text(
        "[descriptive data]\ntitle\tA made-up singlet\n[variable distances]\nFocal Length\t97.8\nBf\t"
        f"{94.0 * scale:g}\nd2\t{5.0 * scale:g}\n[lens data]\n1\tAS\t0.0\t\t10.0\t\t\n"
        f"2\t{50.0 * scale * bend:g}\td2\t1.5168\t12.0\t64.17\tN-BK7\tSchott\n3\t{-50.0 * scale:g}\t"
        f"{94.0 * scale:g}\t\t12.0\t\t\n[aspherical data]\n[notes]\n{notes}[patent info]\ncountry\tUS\nnumber\t"
        "US2683396\nexample\t1\n", encoding="utf-8")
    return folder / "prescription.txt"


def test_a_listing_at_another_scale_confirms_the_design_and_a_bent_one_does_not(tmp_path):
    a = convert(*_record("lens-a"), attribution=ATTRIBUTION, notice_texts=NOTICES)
    li = R.read_beam42_listing(_listing(tmp_path))
    assert (li.patent, li.example, li.source_file, li.aspheric) == ("US2683396", "1", None, False)
    assert len(li.rows) == 2 and li.rows[0][1] == 10.0               # the named thickness d2, at scale 2
    assert math.isclose(R.paraxial_focal_length(R.scaled(li.rows)), 1.0)
    d = R.compare(a, li)
    assert d is not None and max(d) < 1e-9                             # the same lens at f = 1
    bent = R.read_beam42_listing(_listing(tmp_path, bend=1.3))
    assert R.compare(a, bent)[0] > R.CONFIRM["curvature"]
    found = R.confirm([a], [li, bent])
    assert len(found) == 1
    c = found[0]
    assert (c.entry, c.listing, c.reference, c.surfaces, c.patent, c.lineage) == \
        ("lens-a", "made-up-2-1", "US2683396 ex. 1", 2, "same", "not stated")
    assert c.independent_of_entry and "agree at f = 1" in R.confirmation_text(c)
    assert R.disagreements([a], [bent])[0]["entry"] == "lens-a" and R.disagreements([a], [li]) == []
    # A listing that names the design's own file is the same transcription.
    own = R.read_beam42_listing(_listing(tmp_path, scale=3.0, source_file="US02683396-1.txt"))
    assert R.confirm([a], [own])[0].lineage == "shared"


def test_the_index_marks_a_design_the_reference_set_confirms(tmp_path, monkeypatch):
    a = convert(*_record("lens-a"), attribution=ATTRIBUTION, notice_texts=NOTICES)
    checks = {"opened": True, "efl_mm": 48.9, "efl_rel_diff": 1e-4, "within_1pct": True}
    other = dataclasses.replace(a, id="lens-b", lens=dataclasses.replace(a.lens, surfaces=tuple(
        dataclasses.replace(s, radius=s.radius * 1.3) if k == 1 else s for k, s in enumerate(a.lens.surfaces))))
    out = tmp_path / "out"
    out.mkdir()
    (out / "designs.jsonl").write_text("".join(json.dumps(e.with_checks(checks).to_dict()) + "\n"
                                               for e in (a, other)), encoding="utf-8")
    (out / "refused.jsonl").write_text("", encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps({"source": "test", "version": "0", "checked": True}),
                                       encoding="utf-8")
    li = R.read_beam42_listing(_listing(tmp_path))
    copy = R.read_beam42_listing(_listing(tmp_path, scale=3.0, source_file="US02683396-1.txt"))
    rows = [tuple(dataclasses.astuple(c)) for c in R.confirm([a], [li]) + R.confirm([a], [copy])]
    monkeypatch.setattr(R, "REFERENCE_SET", tuple(rows))
    assert [c.lineage for c in R.confirmations_of("lens-a")] == ["not stated", "shared"]
    build_index(out)
    assert [r["id"] for r in find(confirmed_only=True, every_variant=True, path=out)] == ["lens-a"]
    conn = open_index(out)
    try:
        assert conn.execute("SELECT confirmed_by FROM designs WHERE id = 'lens-b'").fetchone() == (None,)
    finally:
        conn.close()
    # Only a copy: nothing confirms it.
    monkeypatch.setattr(R, "REFERENCE_SET", (rows[1],))
    assert R.confirmation_of("lens-a") is None


def test_the_reference_set_holds_agreements_and_no_prescription():
    rows = R.reference_set()
    assert 30 <= len({c.entry for c in rows})
    assert all(c.curvature <= R.CONFIRM["curvature"] and c.thickness <= R.CONFIRM["thickness"] and
               c.index <= R.CONFIRM["index"] for c in rows)
    assert {c.source for c in rows} == {R.BEAM42_SOURCE, R.PATENT_SOURCE}
    assert all(len(row) == 11 and all(not isinstance(v, (list, tuple)) for v in row) for row in R.REFERENCE_SET)
    assert lens_fingerprint is not None
