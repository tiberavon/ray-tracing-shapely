---
id: C-FIELD-05
title: A Lambertian disk's 3D field is the book's, its meridional flow lines are the strip's hyperbolas, a trough's étendue is the section's over p3, and every field result says what holds for the solid
parties:
  provides: analysis_field (field_3d.disk_vector_flux, field_3d.disk_etendue, field_3d.disk_flow_line, field_3d.trough_etendue, field_3d.validity_3d)
  relies:   whoever reads a 2D field, flow line or étendue as a solid's (the field tools of the builder, the 3D bridge's designs)
binds: analysis_field (field_3d.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_3d.py::test_the_disk_field_is_the_book_formula_and_its_flux_is_the_etendue; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_3d.py::test_check_10_the_disk_lines_are_the_strips_hyperbolas_and_its_magnitude_is_not; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_3d.py::test_check_11_a_troughs_etendue_is_the_sections_over_p3; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_3d.py::test_check_11_a_cpc_trough_traced_in_slices_keeps_its_paths; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_3d.py::test_validity_3d_says_what_holds_for_each_solid; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_3d.py::test_the_field_tools_return_it; src-python/ray_tracing_shapely_optiland/tests/test_disk_trumpet_3d.py::test_the_revolved_trumpet_passes_every_ray_aimed_at_its_disk
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_field_3d.py::test_the_disk_etendue_is_the_view_factor_counted_from_rays
tracked_by: null
conflicts_with: null
refines: C-FIELD-02
rationale: KD5
since: 0.4
---

# C-FIELD-05 — What a 2D field says about the solid

**Assumptions.**
- **The disk:** a Lambertian disk of radius d in the plane h = 0, centred on
  the axis, emitting toward h > 0, in one medium of index n; points given in
  a meridian plane as (ρ, h).
- **The trough:** a section extruded with its source, in one medium.
- **The solid:** named by a declared generator (`generators.declare`), or
  none.

**Guarantees.**
- **The disk's field is the book's.** `disk_vector_flux` is Chaves eq.
  5.51–5.52 times n², rewritten without cancellation: π n² sin² θ on the
  axis, π n² on the disk, 0 behind it, NaN on the rim. The flux of J₃
  through a coaxial disk of radius ρ at height h is `disk_etendue`, eq.
  5.50, to the quadrature's accuracy; that étendue over π² d² n² is the share
  of the disk's rays that cross the coaxial disk.
- **Check 10.** At every meridional point **J** of the disk points along
  **J** of the strip of the same width (its meridional section), to
  round-off, so its flow lines are the strip's hyperbolas, with foci at the
  rim. Its magnitude is not the strip's: their ratio ranges over 0.4–1.4 on
  the points checked. The revolved trumpet, whose arms are two of the
  hyperbolas, passes in 3D every ray aimed at the disk, skew rays included,
  and none aimed past it.
- **Check 11.** A trough's étendue is the section's integrated over p₃:
  U₃D = (π n / 2) L U₂D, π a L for a Lambertian strip of width a in air.
  Each slice's étendue is the section's at in-section index √(n² − p₃²),
  the index `p3_slices` gives a slice. A CPC trough traced slice by slice
  transmits the same, along the same paths, in every slice.
- **Every field result says what holds for the solid.** `validity_3d`
  returns, for the generator: exact flow lines for an extrusion, and for a
  revolve whose field is one source segment centred on the axis and across
  it (a disk); a design approximation for any other revolved field (a CPC:
  its edges at infinity); nothing claimed when no generator is declared; and,
  with a reduction report, the rays the section's trace is exact for. The
  six field tools return it with every result.

**If the assumption is violated.** A radius or index not positive, a
negative ρ, a flow line started at or behind the disk, a negative étendue:
each is refused with `Field3DError`, naming the value.

**Checked by.** `test_field_3d.py` and the bridge's `test_disk_trumpet_3d.py`:
- the book's forms at seven points, the flux of J₃ against eq. 5.50 to 1e-7;
- the direction against the strip's to 1e-10 (1e-16 away from the rim),
  three flow lines on their hyperbolas to 1e-9;
- 400 slices of p₃ summing to π a L within 1e-4;
- 160 pencils aimed at the disk, 1.0, and 80 past it, 0.0.

Witness: the view factor of eq. 5.50 counted from 400 000 rays drawn from the
disk, within four standard errors.
