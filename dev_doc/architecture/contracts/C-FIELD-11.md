---
id: C-FIELD-11
title: The flux from a Lambertian polygon through a polygon, by its vector potential's circulation round the edge, is the surface integral of the vector flux
parties:
  provides: analysis_field (field_3d.flux_through_polygon, vector_potential_polygon, vector_potential_disk)
  relies:   whoever wants the étendue from a source through a cell in 3D
binds: analysis_field (field_3d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_flux_3d.py::test_the_contour_is_the_surface_integral; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_flux_3d.py::test_the_curl_of_the_potential_is_the_vector_flux; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_flux_3d.py::test_two_polygons_exchange_the_same_etendue; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_flux_3d.py::test_a_long_cell_tends_to_the_strings; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_flux_3d.py::test_the_disks_potential; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_flux_3d.py::test_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_flux_3d.py::test_the_contour_is_the_surface_integral
tracked_by: null
conflicts_with: null
refines: null
rationale: null
since: 0.4
---

# C-FIELD-11 — A flux as a contour integral

**Assumptions.** A flat Lambertian polygon in one medium, nothing between
it and the cell, the whole cell in front of it.

**Guarantees.**
- **The potential**: curl **A** = **J** in front of the source (Field
  Theory eq. 3.19, 3.38), each side of the source in closed form.
- **The flux**: the circulation of **A** round the cell is the surface
  integral of `polygon_vector_flux`, to 12 digits on the checked cell; n
  squared included; its sign is the cell's order.
- **Reciprocity**: two facing polygons give each other the same étendue.
- **The limit**: between two long strips it tends to `trough_etendue` of
  Hottel's strings.
- **The disk**: `vector_potential_disk` is `disk_etendue` over the circle's
  length, and a many-sided polygon's tends to it.

**Invariants.** A cell partly behind the source: `Field3DError`.

**Not covered.** A cell whose edge touches the source's (more points a side
are needed); a cell whose plane cuts the source, where the result is the net
flux, one side less the other.

**Checked by.** `test_field_flux_3d.py`.
