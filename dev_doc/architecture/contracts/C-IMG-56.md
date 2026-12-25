---
id: C-IMG-56
title: A claim is a block - a value checked against its reference by a test (within or beyond a tolerance, below or above), reported with its difference and whether it holds, a failing claim reported and not raised; its number brought out of another block's output by value_at, combine_numbers and table_difference
parties:
  provides: blocks (blocks/claims.py: check_against, value_at, combine_numbers, table_difference)
  relies:   the block registry and the editor's palette
binds: blocks (ray_tracing_shapely/blocks/claims.py)
port: null
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_check_against_reports_a_claim_and_its_failure; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_block_claims.py::test_check_against_holds_by_its_test; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_block_claims.py::test_value_at_finds_a_number_by_its_path; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_block_claims.py::test_combine_numbers_makes_two_one; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_block_claims.py::test_table_difference_reads_a_printed_entry_to_its_digits
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_check_against_reports_a_claim_and_its_failure
tracked_by: null
conflicts_with: null
refines: null
rationale: KC9
since: 0.7
---

# C-IMG-56 — A claim as a block

**Assumptions.** A claim compares one number with one reference: a notebook's check, made a node of a graph. The
number is often inside another block's output (a table's rows, metrics, a construction).

**Guarantees.**
- `check_against(claim, value, reference, tolerance, relative, source, test)` gives the claim's words, value,
  reference, tolerance, test, the difference value − reference, and `passed`: by `test`, within (|difference| ≤
  tolerance, × |reference| when relative; the default), beyond (more than it), below (value ≤ reference) or above
  (value ≥ reference). The reference may be wired.
- `value_at(data, path, take)` is the number at a dotted path of keys and list positions (negative from the end),
  or the largest magnitude or the sum of every number there.
- `combine_numbers(a, b, operation)` is a + b, a − b, a × b, a / b, the larger or the smaller.
- `table_difference(rows, reference, relative, rounding)` is the largest difference over the numeric cells of two
  tables of one shape, and where it is; a printed cell given as text is that number, and with `rounding` each
  difference is less half its last printed digit (cells given as numbers are then the rows' keys).
- A claim that fails is reported with `passed` false: the graph goes on.

**On violation.** A negative tolerance, a value or reference that is not finite, a tolerance given to below or
above, a path that is not there or that holds no number, a ratio by zero, tables of different shapes or rows whose
other cells differ raise `BlockTypeError`, naming the block.
