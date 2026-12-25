"""
Python-specific module: test block claims -- a claim's number brought out of an output, and a graph's Checked table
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
The claim blocks, on made-up outputs
===============================================================================
check_against's four tests; value_at finds a number by its path, or the
largest magnitude or the sum of what is there; combine_numbers makes two
numbers one; table_difference sets a table against a printed one, reading a
printed entry to its own digits; a graph of them, run, gives its Checked
table in the document's order.
===============================================================================
"""
from __future__ import annotations

import pytest

from ray_tracing_shapely.blocks.claims import checked_table
from ray_tracing_shapely.blocks.registry import run_block
from ray_tracing_shapely.blocks.types import BlockTypeError


def _check(value, reference, tolerance=0.0, test="within"):
    return run_block("check_against", {"claim": "c", "value": value, "reference": reference,
                                       "tolerance": tolerance, "test": test})["checked"]


def test_check_against_holds_by_its_test():
    assert _check(100.4, 100.0, 0.5)["passed"] and not _check(100.6, 100.0, 0.5)["passed"]
    assert _check(228.6, 100.0, 50.0, "beyond")["passed"] and not _check(120.0, 100.0, 50.0, "beyond")["passed"]
    assert _check(0.12, 0.15, test="below")["passed"] and not _check(0.16, 0.15, test="below")["passed"]
    assert _check(190.0, 100.0, test="above")["passed"] and _check(-1.0, 0.0, test="above")["passed"] is False
    assert _check(1.0, 1.0)["test"] == "within"
    with pytest.raises(BlockTypeError, match="tolerance 0"):
        _check(1.0, 2.0, 0.1, "below")


def test_value_at_finds_a_number_by_its_path():
    data = {"paraxial": {"efl": 99.5}, "rows": [[1, "SA3", -0.02]], "numbers": {"residuals": {"a": 1e-14, "b": -3e-13}}}
    assert run_block("value_at", {"data": data, "path": "paraxial.efl"})["value"] == 99.5
    assert run_block("value_at", {"data": data, "path": "rows.0.2"})["value"] == -0.02
    assert run_block("value_at", {"data": data, "path": "rows.-1.0"})["value"] == 1.0
    big = run_block("value_at", {"data": data, "path": "numbers.residuals", "take": "largest_magnitude"})["value"]
    assert big == 3e-13
    assert run_block("value_at", {"data": [1.0, [2.0, {"x": 3.5}]], "path": "", "take": "sum"})["value"] == 6.5
    for path, words in (("rows.0.1", "not a number"), ("rows.3", "not in a list"), ("paraxial.bfd", "no 'bfd'"),
                        ("", "give a path")):
        with pytest.raises(BlockTypeError, match=words):
            run_block("value_at", {"data": data, "path": path})


def test_combine_numbers_makes_two_one():
    def c(op, a=80.0, b=100.0):
        return run_block("combine_numbers", {"a": a, "b": b, "operation": op})["value"]
    assert (c("sum"), c("difference"), c("product"), c("ratio"), c("larger"), c("smaller")) == (
        180.0, -20.0, 8000.0, 0.8, 100.0, 80.0)
    with pytest.raises(BlockTypeError, match="by zero"):
        c("ratio", b=0.0)


def test_table_difference_reads_a_printed_entry_to_its_digits():
    found = {"columns": ["surface", "term", "value"], "rows": [[1, "SA3", -0.0206749], [1, "COMA3", 0.0302]]}
    exact = run_block("table_difference", {"rows": found, "reference": [[1, "SA3", -0.02067], [1, "COMA3", 0.0302]]})
    assert exact["worst"] == pytest.approx(4.9e-6) and exact["where"]["column"] == "value"
    assert exact["where"]["compared"] == 4                       # the surface numbers are compared exactly too
    printed = run_block("table_difference", {"rows": found, "reference": [[1, "SA3", "-0.02067"], [1, "COMA3", "0.03"]],
                                             "rounding": True})
    assert printed["worst"] == pytest.approx(-1e-7)             # 4.9e-6 inside the half digit 5e-6 of -0.02067
    assert printed["where"]["reference"] == -0.02067 and printed["where"]["compared"] == 2    # the keys are not
    with pytest.raises(BlockTypeError, match="not the same rows"):
        run_block("table_difference", {"rows": found, "reference": [[2, "SA3", "-0.02067"], [1, "COMA3", "0.03"]],
                                       "rounding": True})
    with pytest.raises(BlockTypeError, match="not the same rows"):
        run_block("table_difference", {"rows": found, "reference": [[1, "SA5", 0.0], [1, "COMA3", 0.0302]]})
    with pytest.raises(BlockTypeError, match="2 rows against 1"):
        run_block("table_difference", {"rows": found, "reference": [[1, "SA3", 0.0]]})


def test_a_graph_of_claims_gives_its_checked_table_in_order():
    from ray_tracing_shapely.graph import GraphRunner, new_graph
    doc = new_graph()
    doc["nodes"] = [
        {"id": "pick", "block": "value_at", "inputs": {"data": {"rows": [[80.4, 100.0]]}, "path": "rows.0.0"}},
        {"id": "f", "block": "value_at", "inputs": {"data": {"rows": [[80.4, 100.0]]}, "path": "rows.0.1"}},
        {"id": "ratio", "block": "combine_numbers",
         "inputs": {"a": {"from": "pick.value"}, "b": {"from": "f.value"}, "operation": "ratio"}},
        {"id": "c1", "block": "check_against", "inputs": {"claim": "TTL/f", "value": {"from": "ratio.value"},
                                                          "reference": 0.8, "tolerance": 0.05}},
        {"id": "c2", "block": "check_against", "inputs": {"claim": "shorter than f", "value": {"from": "pick.value"},
                                                          "reference": {"from": "f.value"}, "tolerance": 0.0,
                                                          "test": "below"}}]
    runner = GraphRunner()
    runner.run(doc)
    rows = checked_table(doc, {n: runner.values(doc, n) for n in ("c1", "c2")})
    assert [r["node"] for r in rows] == ["c1", "c2"] and all(r["passed"] for r in rows)
    assert rows[0]["value"] == pytest.approx(0.804) and rows[1]["reference"] == 100.0
