---
id: C-MFG-12
title: Every geometry measure refuses an invalid (self-crossing) outline by name, with where it crosses, and never measures it
parties:
  provides: manufacturability (geometry.outline_polygon and every measure built on it)
  relies:   every caller of a geometry measure; the reports and rules that read them
binds: manufacturability (geometry.py)
port: null
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_an_invalid_outline_is_refused_by_every_measure
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_an_invalid_outline_is_refused_by_every_measure
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-MFG-12 — an invalid outline is refused, never measured

**Assumptions.** None: this is the check that comes first.

**Guarantees.**
- **Validity first.** `cooling_wall`, `wall_map`, `volume_mass`,
  `planarity`, `demould`, `gate_edge` and `flow_path_min_wall` build the
  outline through `outline_polygon`, which raises `ManufacturingError` for
  an outline shapely finds invalid, naming the element and shapely's reason
  with its place (the 5° RXI: "Self-intersection[-0.944 0.954]").
- **No repair.** The outline is not passed through `buffer(0)`, which
  would split a crossing outline into pieces that are not the design.
- **No outline, no measure.** An element without a glass outline (a mirror)
  is refused by name.

**Not covered.** Why an outline crosses itself: whether the design or its
parameters are at fault is the design's question.

**Checked by.** `test_manufacturing_geometry.py`: the 5° RXI against all
seven measures, a bow-tie, a CPC's mirrors.
