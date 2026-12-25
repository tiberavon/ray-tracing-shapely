"""
Python-specific module: claims -- a value checked against its reference, as a block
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
A claim as a block
===============================================================================
A notebook checks each claim where it is made: a value, the reference it is
held to, a tolerance, and whether it holds. `check_against` is that check as a
block, so a graph's claims are nodes, and the list of their outputs is the
graph's Checked table (`checked_table`). It gives the claim and never stops
the graph: a claim that fails is reported as failing. Its `test` says what
holding means: within the tolerance (the default), beyond it, below or above
the reference.

A claim's value is often one number inside another block's output. Three
small blocks bring it out:

- **`value_at`**: the number at a path in a JSON output (``rows.0.1``,
  ``numbers.residuals.coma``), or the largest magnitude or the sum of all
  the numbers there.
- **`combine_numbers`**: two numbers made one: their sum, difference, product,
  ratio, the larger or the smaller.
- **`table_difference`**: a table against a printed one, cell by cell: the
  largest difference and where it is. Cells that are not numbers must be
  equal, so the rows are the same rows.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

from .registry import block
from .types import BOOL, JSON, NUMBER, TEXT, BlockTypeError, Choice

TESTS = ("within", "beyond", "below", "above")
TAKES = ("number", "largest_magnitude", "sum")
OPERATIONS = ("sum", "difference", "product", "ratio", "larger", "smaller")


@block(inputs={"claim": (TEXT, "what is claimed, in words"),
               "value": (NUMBER, "the value found"),
               "reference": (NUMBER, "the value it is held to"),
               "tolerance": (NUMBER, "how far from the reference it may be (within) or must be (beyond), at least 0"),
               "relative": (BOOL, "the tolerance is a share of the reference's size, not an amount"),
               "source": (TEXT, "where the reference comes from: a book's table, a contract, another program"),
               "test": (Choice(TESTS), "what holding means: within the tolerance of the reference, beyond it, "
                                       "below the reference or above it (these two take no tolerance)")},
       outputs={"checked": (JSON, "the claim: its words, value, reference, tolerance, test, the difference and "
                                  "whether it holds, as a notebook's Checked table lists it")})
def check_against(claim: str, value: float, reference: float, tolerance: float, relative: bool = False,
                  source: str = "", test: str = "within") -> Dict[str, Any]:
    """A value checked against its reference: a claim, as a notebook's check makes it.

    ``within``: |value - reference| <= tolerance; ``beyond``: more than it; ``below``: value <= reference;
    ``above``: value >= reference. A relative tolerance is a share of |reference|.

    Raises:
        BlockTypeError: a negative tolerance, a value or reference that is not a finite number, an unknown test,
            or a tolerance given to below or above.
    """
    if not (math.isfinite(value) and math.isfinite(reference)):
        raise BlockTypeError(f"check_against: {claim!r}: value {value} and reference {reference} must be finite")
    if tolerance < 0.0:
        raise BlockTypeError(f"check_against: {claim!r}: a tolerance is at least 0, got {tolerance}")
    if test not in TESTS:
        raise BlockTypeError(f"check_against: {claim!r}: a test is one of {', '.join(TESTS)}, got {test!r}")
    if test in ("below", "above") and tolerance:
        raise BlockTypeError(f"check_against: {claim!r}: {test} compares with the reference itself; give "
                             "tolerance 0")
    allowed = tolerance * abs(reference) if relative else tolerance
    diff = float(value) - float(reference)
    passed = {"within": abs(diff) <= allowed, "beyond": abs(diff) > allowed,
              "below": diff <= 0.0, "above": diff >= 0.0}[test]
    return {"claim": claim, "value": float(value), "reference": float(reference), "tolerance": float(tolerance),
            "relative": bool(relative), "test": test, "difference": diff, "passed": bool(passed), "source": source}


def _step(here: Any, part: str, path: str) -> Any:
    if isinstance(here, dict):
        if part in here:
            return here[part]
        raise BlockTypeError(f"value_at: {path!r}: no {part!r} here; there are {sorted(map(str, here))[:12]}")
    if isinstance(here, (list, tuple)):
        try:
            k = int(part)
        except ValueError:
            raise BlockTypeError(f"value_at: {path!r}: {part!r} is not a position in a list of "
                                 f"{len(here)}") from None
        if not -len(here) <= k < len(here):
            raise BlockTypeError(f"value_at: {path!r}: position {k} is not in a list of {len(here)}")
        return here[k]
    raise BlockTypeError(f"value_at: {path!r}: {part!r} asked of a {type(here).__name__}, which has no parts")


def _numbers_in(here: Any) -> List[float]:
    if isinstance(here, dict):
        return [x for v in here.values() for x in _numbers_in(v)]
    if isinstance(here, (list, tuple)):
        return [x for v in here for x in _numbers_in(v)]
    return [float(here)] if _number(here) else []


@block(inputs={"data": (JSON, "a block's JSON output: a table's rows, metrics, a construction"),
               "path": (TEXT, "where the number is: keys and list positions joined by dots, from 0 (rows.0.1); "
                              "a negative position counts from the end; empty: the whole value"),
               "take": (Choice(TAKES), "number: the number there; largest_magnitude or sum: of every number "
                                       "there, a list's or an object's, however deep")},
       outputs={"value": (NUMBER, "the number found there")})
def value_at(data: Any, path: str, take: str = "number") -> float:
    """The number at ``path`` in a JSON value: keys of objects and positions in lists, joined by dots.

    Raises:
        BlockTypeError: a key or position that is not there, a value there that is not a number (``number``) or
            holds none (``largest_magnitude``, ``sum``), or an unknown take.
    """
    if take not in TAKES:
        raise BlockTypeError(f"value_at: take is one of {', '.join(TAKES)}, got {take!r}")
    parts = [p for p in str(path).split(".") if p != ""]
    if not parts and take == "number":
        raise BlockTypeError("value_at: give a path, such as rows.0.1")
    here = data
    for part in parts:
        here = _step(here, part, path)
    if take == "number":
        if not _number(here):
            raise BlockTypeError(f"value_at: {path!r} is {here!r}, not a number")
        return float(here)
    found = _numbers_in(here)
    if not found:
        raise BlockTypeError(f"value_at: {path!r} holds no number")
    return max(abs(x) for x in found) if take == "largest_magnitude" else math.fsum(found)


@block(inputs={"a": (NUMBER, "the first number"),
               "b": (NUMBER, "the second number"),
               "operation": (Choice(OPERATIONS), "a + b, a - b, a × b, a / b, the larger or the smaller")},
       outputs={"value": (NUMBER, "the result")})
def combine_numbers(a: float, b: float, operation: str) -> float:
    """Two numbers made one, for a claim on a ratio or a difference of two outputs.

    Raises:
        BlockTypeError: a ratio by zero, or an unknown operation.
    """
    if operation not in OPERATIONS:
        raise BlockTypeError(f"combine_numbers: an operation is one of {', '.join(OPERATIONS)}, got {operation!r}")
    if operation == "ratio" and b == 0.0:
        raise BlockTypeError("combine_numbers: a ratio by zero")
    out = {"sum": a + b, "difference": a - b, "product": a * b, "ratio": a / b if b else math.nan,
           "larger": max(a, b), "smaller": min(a, b)}[operation]
    return float(out)


def _rows_of(table: Any, what: str) -> Tuple[List[str], List[Sequence[Any]]]:
    if isinstance(table, dict) and "rows" in table:
        return list(table.get("columns") or []), list(table["rows"])
    if isinstance(table, (list, tuple)):
        return [], list(table)
    raise BlockTypeError(f"table_difference: {what} is a list of rows or a table's {{columns, rows}}")


def _number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _printed(text: str) -> Any:
    """A number printed as text, and half its last digit: ("-0.02067") -> (-0.02067, 5e-6); None if not one."""
    try:
        value = float(text)
    except ValueError:
        return None
    mantissa = text.strip().lower().split("e")[0]
    decimals = len(mantissa.split(".")[1]) if "." in mantissa else 0
    exponent = int(text.strip().lower().split("e")[1]) if "e" in text.lower() else 0
    return value, 0.5 * 10.0 ** (exponent - decimals)


@block(inputs={"rows": (JSON, "the table found: a list of rows, or lens_tables' {columns, rows}"),
               "reference": (JSON, "the table it is held to, row for row and cell for cell, as printed: a number "
                                   "as a number, or as its printed text (\"-0.02067\") to keep its digits"),
               "relative": (BOOL, "each difference as a share of the printed cell's size (cells of 0 count as 1)"),
               "rounding": (BOOL, "each difference less half the last digit its printed text shows: the worst is "
                                  "then how far a cell lies beyond the printed rounding (0 or less: within it); "
                                  "cells given as numbers are then the rows' keys, which must match")},
       outputs={"worst": (NUMBER, "the largest difference over the numeric cells (beyond the rounding, with "
                                  "rounding)"),
                "where": (JSON, "where it is: the row, the column (its name when the table has names), the two "
                                "values; and how many cells were compared")})
def table_difference(rows: Any, reference: Any, relative: bool = False, rounding: bool = False) -> Dict[str, Any]:
    """A table against a printed one, cell by cell: the largest difference and where.

    A printed cell given as text that reads as a number ("0.00025") is that number; with ``rounding`` its
    difference is less half its last printed digit (0.000005 here), as a printed table is read; a cell given as
    a number is then the row's key (a surface's number), which must match and is not compared.

    Raises:
        BlockTypeError: tables of different shapes, a non-numeric cell that differs (the rows are not the same
            rows), or nothing to compare.
    """
    names, found = _rows_of(rows, "rows")
    _, printed = _rows_of(reference, "reference")
    if len(found) != len(printed):
        raise BlockTypeError(f"table_difference: {len(found)} rows against {len(printed)} printed")
    worst, where, n = -1.0, {}, 0
    for i, (a, b) in enumerate(zip(found, printed)):
        a = a if isinstance(a, (list, tuple)) else [a]
        b = b if isinstance(b, (list, tuple)) else [b]
        if len(a) != len(b):
            raise BlockTypeError(f"table_difference: row {i} has {len(a)} cells against {len(b)} printed")
        for j, (x, y) in enumerate(zip(a, b)):
            half = None
            if isinstance(y, str) and _number(x) and _printed(y) is not None:
                y, half = _printed(y)
            elif rounding and _number(x) and _number(y):           # with rounding, a number is the row's key
                if x != y:
                    raise BlockTypeError(f"table_difference: row {i}, cell {j}: {x!r} against {y!r} printed: not "
                                         "the same rows")
                continue
            if _number(x) and _number(y):
                d = abs(float(x) - float(y))
                if relative:
                    d /= abs(float(y)) or 1.0
                if rounding:
                    d -= half / ((abs(float(y)) or 1.0) if relative else 1.0)
                n += 1
                if d > worst:
                    worst = d
                    where = {"row": i, "column": names[j] if j < len(names) else j, "value": x, "reference": y}
            elif x != y:
                raise BlockTypeError(f"table_difference: row {i}, cell {j}: {x!r} against {y!r} printed: not "
                                     "the same rows")
    if n == 0:
        raise BlockTypeError("table_difference: no numeric cells to compare")
    return {"worst": worst, "where": {**where, "compared": n}}


def checked_table(doc: Dict[str, Any], outputs: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """A graph's Checked table: the claims of its ``check_against`` nodes, in the document's order.

    Args:
        doc: the graph document.
        outputs: each node's outputs by its id (a runner's values), those of the claims at least.

    Raises:
        KeyError: a claim node with no output (the graph has not run to it).
    """
    return [dict(outputs[n["id"]]["checked"], node=n["id"]) for n in doc.get("nodes", [])
            if n.get("block") == "check_against"]


__all__ = ["OPERATIONS", "TAKES", "TESTS", "check_against", "checked_table", "combine_numbers", "table_difference", "value_at"]
