---
id: C-FIELD-02
title: A flow line of a flat Lambertian source stays on its hyperbola, to a bound measured for the step and falling as its fourth power
parties:
  provides: analysis_field (vector_flux.flow_line, vector_flux.flow_lines_by_etendue)
  relies:   a mirror designed along a flow line (the Winston-Welford method), and nonimaging_design's hyp, the oracle
binds: analysis_field (vector_flux.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vector_flux.py::test_a_flow_line_stays_on_its_hyperbola
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vector_flux.py::test_flow_lines_at_equal_etendue
tracked_by: null
conflicts_with: null
refines: C-FIELD-01
rationale: KD5
since: 0.4
---

# C-FIELD-02 — A flow line of a flat source is its hyperbola

**Assumptions.** One Lambertian segment F1F2 in one medium; the line is
integrated by `flow_line` (RK4 along **J**/|**J**|, fixed step).

**Guarantees.**
- Every point of the line lies on `nonimaging_geometry.hyp(F1, F2, U, n)`, U
  taken at the start, the hyperbola the RR lens is seeded on (Chaves eq.
  5.45; Figs. 4.36, 5.17). Measured: within 2e-7 for a step of 1/100 of the
  source's width, the largest error in the last steps before the source,
  where the hyperbola turns fastest; elsewhere below 2e-9. The error falls by
  more than 12 when the step is halved (fourth order).
- Followed backward, the line ends on the source between its edges and stops
  with `"source"`; forward, it goes away from the source, along **J**.
- A line stops, saying why, where the set of edges its point sees changes
  (`"zone"`): it is not continued by another zone's law.

**Checked by.** `test_vector_flux.py::test_a_flow_line_stays_on_its_hyperbola`:
three starts, both directions, the bound and the order. Witness: the equal-
etendue lines across a cut, the middle one the axis.
