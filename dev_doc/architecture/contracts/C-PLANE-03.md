---
id: C-PLANE-03
title: A flat Lambertian polygon's field is Field Theory eq. 3.32 - the disk's with many sides, a rectangle's view factor, nothing behind it
parties:
  provides: analysis_field (analysis.field_3d.polygon_vector_flux)
  relies:   a 3D design whose source or target is a polygon (a square LED die, a rectangular target), checked against its exact field
binds: analysis_field (field_3d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_targets.py::test_c_plane_03_many_sides_tend_to_the_disk; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_targets.py::test_c_plane_03_a_square_is_its_view_factor_and_lights_one_side
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_targets.py::test_c_plane_03_a_square_is_its_view_factor_and_lights_one_side
tracked_by: null
conflicts_with: null
refines: C-FIELD-05
rationale: KD5
since: 0.4
---

# C-PLANE-03 — The field of a Lambertian polygon

**Assumptions.** A flat polygon, its vertices in order, emitting as a
Lambertian source of basic radiance L* to the side its vertices turn
counter-clockwise seen from.

**Guarantees.**
- **The formula.** **J** = (n² / 2) Σᵢ αᵢ ĝᵢ in units of L* (Field Theory
  of Nonimaging Optics eq. 3.32): αᵢ the angle side i subtends, ĝᵢ the unit
  normal to the plane through the point and side i, oriented away from the
  source. Its component along the source's normal is the irradiance on a
  parallel plane over L*: π n² times the view factor.
- **The disk.** A regular polygon of the disk's area tends to
  `disk_vector_flux` (C-FIELD-05) on and off the axis, within 2 × 10⁻⁹ of
  π n² at 360 sides, the error falling about sixteen-fold per doubling of
  the sides (more slowly just above the rim).
- **A rectangle** on the normal through its centre or a corner gives the
  closed-form view factor of a differential area parallel to it, to
  10⁻¹³; just in front of it, π n² (its exitance).
- **One side.** Behind the polygon and in its plane, **J** = 0; the
  vertices in the other order light the other side.
- **Refused:** fewer than three vertices, vertices not 3D, not coplanar or
  of no area; points not 3D.

**Not covered.** Occlusion: the field is the polygon's alone, as if nothing
stood between it and the point.

**Checked by.** `test_plane_targets.py`.
