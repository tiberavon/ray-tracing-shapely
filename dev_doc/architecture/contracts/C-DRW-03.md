---
id: C-DRW-03
title: 'Every tolerance on the drawing names its source: a tolerance set''s entry with the table and the cell (a span''s end taken recorded), or the designer''s value with a reason; a bare number is refused'
parties:
  provides: manufacturability (drawing_spec.Sourced, drawing_spec.validate_drawing)
  relies:   the drawing's tolerance callouts (the review sheet, the drawing); C-MFG-06's tables
binds: manufacturability (drawing_spec.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_03_every_tolerance_names_its_source; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_the_json_schema_accepts_what_is_written
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_drawing_spec.py::test_c_drw_03_every_tolerance_names_its_source
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-DRW-03 — Every tolerance on the drawing names its source

**Assumptions.** The tolerance sets of `tolerances.py` (`C-MFG-06`: Schaub
Tables 4.2 and 5.5, Pfeffer Table 2.3, Mäkinen Table 8.5), which disagree
with one another and are kept side by side.

**Guarantees.**
- `Sourced.from_set(set, name)` carries the set's key, the table it
  reproduces and the cell as printed. A cell given as a span (`±2–3`,
  `1–4`) is not one value: it needs `end="loose"` or `"tight"`, and the end
  taken is recorded. A grade (scratch/dig) keeps its cell as text.
- `Sourced.designer(...)` needs a reason that is not blank.
- A bare number, or a tolerance without its set, source and cell or its
  reason, is refused by `PartDrawingSpec` and by `validate_drawing` (as
  data), each problem named; `DRAWING_SCHEMA` says the same for readers
  outside Python.

**Not covered.** Which set is right for a part: the designer's choice, made
visible, not made for them.

**Checked by.** `test_manufacturing_drawing_spec.py`.
