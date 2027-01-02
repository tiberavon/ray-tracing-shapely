---
id: C-LIGHT-02
title: The étendue measured from rays at a plane is ring area times the covered area of the directions, and the number of rings is part of the result
parties:
  provides: analysis_field (analysis.plane_light.PlaneLight.etendue, describe)
  relies:   the radiance against a source's, and the route's étendue limit (analysis.route)
binds: analysis_field (plane_light.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_the_measured_etendue_reads_the_formula_within_a_few_per_cent
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_the_measured_etendue_reads_the_formula_within_a_few_per_cent
tracked_by: null
conflicts_with: null
refines: null
rationale: KC10
since: 0.7
---

# C-LIGHT-02 — A measured étendue states its estimator

**Assumptions.** A `PlaneLight` symmetric about its axis.

**Guarantees.**
- **The estimator.** The plane is cut into rings of equal area; each ring's
  directions are turned to its radial and tangential frame; the area they
  cover is `phase_space.covered`'s; the étendue is the sum of ring area ×
  covered area, in mm²·sr. The rings used are returned with it.
- **An ideal gate** reads within 3 % of (π n R sin θ)² at 16 rings.
- **Fewer rings read more** for light whose cones tilt with height (a coarse
  ring counts the union of different cones): the dependence is stated, not
  hidden.
- `describe` gives both the formula of the even gate and the measurement,
  and the mean radiance against a source's when its power and étendue are
  given.

**Not covered.** Which number of rings is right: none is; the light a lens
needs is what it accepts (`C-LIGHT-05`).

**Checked by.** `test_plane_light.py`; demonstrated in stream 52's notebooks.
