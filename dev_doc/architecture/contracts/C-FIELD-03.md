---
id: C-FIELD-03
title: Map C reads no dilution for an ideal optic and some for a spoiled one, from an extended source only, with its sampling stated
parties:
  provides: analysis_field (dilution.map_c)
  relies:   the sculpt layer's Map C badges and the sculpting tools' list_flux_tubes (analysis_flux_tubes, builder)
binds: analysis_field (dilution.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_dilution.py::test_the_ideal_cpc_dilutes_nothing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_dilution.py::test_a_truncated_cpc_dilutes_and_says_where; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_dilution.py::test_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_dilution.py::test_a_lambertian_beam_gives_the_same_window; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_dilution.py::test_liouville_the_covered_cells_are_kept; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sculpt_agentic.py::test_the_mcp_server_publishes_the_tools_and_they_run_through_it
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-FIELD-03 — Map C: the window the light needs, against the étendue it came with

**Assumptions.** A tube set cut from a scene whose receiver is a line
detector, its sources extended: rays starting on one line, across a width,
in a range of directions.

**Guarantees.**
- **The étendue the source gave**, U, is the box the seeds cover in (x, p)
  on the source's line. Each end of each range is widened by half its own
  edge gap, since a ray stands for the cell around it.
- **The window dilution** is the box the delivered light covers at the
  receiver, its width W times its range of p, over U. For an ideal 2D CPC
  (θ = 15°, a Lambertian die on its receiver, 80 × 80 rays) it reads 1 to
  within 0.01. Truncated to 0.7 and to 0.5 of its height, it reads above
  1.15 and above 1.4, and more the shorter it is.
- **The ideal window** is |p − p0| ≤ U/(2W), found from U alone. For the full
  CPC it is ±sin θ, its acceptance. Map C per tube is the share of the tube's
  delivered power outside the window:
  - 0 in every tube of the ideal CPC;
  - above 0 in every tube of a truncated one;
  - at 0.7, larger in the outer tubes than in the middle ones.
- **What is measured but not the design.** The area the light covers is the
  same at both ends of a lossless optic (Liouville); dilution is in the
  region's shape, not its area. The covered cells are reported as a check of
  the trace and the sampling. The local outline (gaps filled per column) is
  given at each cell count, with the rays per cell, since it depends on the
  cell.
- **Refused, with the reason (loud):** a point source (no area in phase
  space); a source whose rays do not start on one line; a receiver that is
  not a line detector; a source delivering nothing. The sculpting tools'
  `list_flux_tubes` says why when it cannot give Map C.

**Checked by.** `test_dilution.py`: the ideal CPC, the two truncated ones,
the refusals. Witnesses: a Lambertian `Beam` (the core's own source)
gives the same window; the covered cells are the same at both ends of the
ideal CPC and within the coarse estimate's noise (12 %, measured) for the
truncated ones; `list_flux_tubes` on a point-source lens says why there is
no Map C.
