---
id: C-LIGHT-03
title: The pupil of the light at a plane is minus one over the tilt of its cones' centres, read by a stated, iterated fit at a stated plane
parties:
  provides: analysis_field (analysis.plane_light.PlaneLight.tilt, Gate.pupil_mm)
  relies:   a lens specified from a gate (C-LIGHT-04) and the accepted étendue with a field lens (C-LIGHT-05)
binds: analysis_field (plane_light.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_a_tilted_gates_pupil
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_a_tilted_gates_pupil
tracked_by: null
conflicts_with: null
refines: null
rationale: KC10
since: 0.7
---

# C-LIGHT-03 — The pupil from the cones' centres

**Assumptions.** A `PlaneLight` whose cones tilt in proportion to height
(a field lens, an integrator made for a finite receiver), or not at all.

**Guarantees.**
- **The fit.** The radial direction cosine (× n) against height, by least
  squares over the rays between 0.2 and 1 of the quantile's radius, refitted
  twice on the share nearest the fitted centres; `centres=False` gives the
  mean slope over every ray instead, for comparison.
- **A tilted ideal gate** of tilts −0.01 and +0.02 per mm is read within
  3 % and its pupil −1/tilt with it.
- **Telecentric** when |tilt| R is under 5 % of n sin θ; the pupil is then
  infinite.
- The estimator and the plane are stated in `describe`'s result: the
  correlation between height and slope grows as light with a spread of
  directions travels, so the reading belongs to its plane.

**Not covered.** Cones that do not tilt linearly with height (a pupil with
spherical aberration) are read by their best line.

**Checked by.** `test_plane_light.py`; demonstrated in stream 52's notebooks.
