---
id: C-FIELD-12
title: An elliptic Lambertian disc's field, by the 3 x 3 eigenvalue problem of its cone, equals the many-sided polygon's
parties:
  provides: analysis_field (field_3d.elliptic_disk_vector_flux)
  relies:   whoever wants the field of a round or long emitter
binds: analysis_field (field_3d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_sources_3d.py::test_an_elliptic_disk_is_the_many_sided_polygon; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_sources_3d.py::test_a_circle_is_the_disk; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_sources_3d.py::test_no_light_behind_an_elliptic_disk_and_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_sources_3d.py::test_an_elliptic_disk_is_the_many_sided_polygon
tracked_by: null
conflicts_with: null
refines: null
rationale: null
since: 0.4
---

# C-FIELD-12 — The elliptic disc's field

**Assumptions.** A flat Lambertian elliptic disc, its axes along x and y, in
one medium, nothing in front of it.

**Guarantees.**
- **The field**: **J** lies along the axis of the cone from the point to the
  rim, the eigenvector of its one negative eigenvalue, with |**J**| = pi n^2
  times the sines of the cone's two half-angles (Field Theory eq. 3.102).
- **It is the polygon's**: `polygon_vector_flux` of 20,000 sides, to 1e-6.
- **A circle** is `disk_vector_flux`, to 1e-12.
- **Behind the disc**, and in its plane, 0.

**Invariants.** A semi-axis or index not positive: `Field3DError`.

**Not covered.** The field through an optic (Field Theory 4.6 to 4.8).

**Checked by.** `test_field_sources_3d.py`.
