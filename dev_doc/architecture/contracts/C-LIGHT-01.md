---
id: C-LIGHT-01
title: The light at a plane is read by power quantile: an ideal gate is read back as it was made, and stray rays do not move the reading
parties:
  provides: analysis_field (analysis.plane_light.PlaneLight.describe, to_gate)
  relies:   a lens specified from the light a nonimaging optic hands over (bridge lens_design.specification_from_gate)
binds: analysis_field (plane_light.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_an_ideal_gate_is_read_back_as_it_was_made; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_stray_rays_leave_the_reading_unmoved; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_rays_carried_to_a_plane_and_a_section_said_so; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_an_ideal_gate_is_read_back_as_it_was_made
tracked_by: null
conflicts_with: null
refines: null
rationale: KC10
since: 0.7
---

# C-LIGHT-01 — The light at a plane, read by power quantile

**Assumptions.** Rays crossing a plane: their place in it, unit directions
with a positive component along its normal, and power; in one medium.

**Guarantees.**
- **By quantile.** `describe` reads the radius, the cone (about each ray's
  cone centre, tilt × height) and the tilt from the power inside a quantile
  (0.9 by default), never from the outermost ray.
- **The even gate.** `to_gate` divides the radius and n sin θ read by the
  quantile q by √q: a disc lit evenly within a cone holds q of its power
  within √q of both, so `PlaneLight.ideal_gate(R, θ)` returns R and the
  F-number 1/(2 n sin θ) within 1 % at 20,000 rays.
- **Stray rays.** One per cent of the power in wide stray rays moves the
  tilt read from the cones' centres by less than 5e-4 per mm, and the mean
  slope over all rays by more than four times that.
- **A section** (rays in one plane through the axis) is flagged and said so
  in the notes: its cone lacks the skew rays of the whole source.
- **Refused:** rays going backwards, a quantile outside (0, 1), arrays that
  do not agree, and an empty band for the tilt fit.

**Not covered.** Light that is not symmetric about the axis is read as if
it were (radial and tangential frames); its offset is reported in the notes.

**Checked by.** `test_plane_light.py`; demonstrated in stream 52's notebooks.
