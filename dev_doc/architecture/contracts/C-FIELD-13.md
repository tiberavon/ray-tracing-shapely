---
id: C-FIELD-13
title: A patch's field with a brightness that depends on the direction is polygon_vector_flux when it is Lambertian, and its rays' otherwise
parties:
  provides: analysis_field (field_3d.patch_vector_flux)
  relies:   whoever wants the field of a die that is not Lambertian, or of a measured LED
binds: analysis_field (field_3d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_sources_3d.py::test_a_lambertian_patch_is_the_polygon; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_sources_3d.py::test_far_away_it_is_the_intensity_over_the_square_of_the_distance; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_sources_3d.py::test_a_cosine_power_patch_is_its_rays; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_sources_3d.py::test_patch_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_sources_3d.py::test_a_lambertian_patch_is_the_polygon
tracked_by: null
conflicts_with: null
refines: null
rationale: null
since: 0.4
---

# C-FIELD-13 — A patch that is not Lambertian

**Assumptions.** A flat parallelogram, the same all over, its brightness a
function of the angle from its normal only; one medium.

**Guarantees.**
- **The field**: J = n^2 times the integral of I(theta) r / r^3 over the
  patch (Field Theory 1.11), by Gauss-Legendre, no panel longer than the
  point's distance.
- **The laws**: cos^m brightness, or a measured (theta, I).
- **Lambertian**: m = 0 is `polygon_vector_flux`, to 1e-9; a table of cosines,
  to 1e-5.
- **Far away**: I over the distance squared.
- **Otherwise**: the irradiance of its own rays, within their noise.

**Invariants.** Corners that make no parallelogram, an exponent not above -1, a
table whose angles do not increase, a point nearer than the longer side over
32: `Field3DError`.

**Not covered.** A measured distribution is a whole source's: close by, its
dies and its dome are not in it. A distribution that changes round the axis.

**Checked by.** `test_field_sources_3d.py`.
