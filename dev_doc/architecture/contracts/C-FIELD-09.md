---
id: C-FIELD-09
title: The field behind an SMS lens computed from its own edge rays is the measured field of its lossless trace; across a refracting surface J.N is conserved and the field's bend is the refractive disturbance
parties:
  provides: analysis_field (sms_field.SMSField, sms_field.refractive_disturbance)
  relies:   a sculpting guide for lens surfaces (how far from quasipotential), and the field of an SMS optic with no Monte Carlo trace
binds: analysis_field (sms_field.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_field.py::test_the_field_from_the_edge_rays_is_the_measured_one; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_field.py::test_on_the_axis_j_points_down_and_by_the_receiver_the_rim_bounds_the_light; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_field.py::test_across_the_exit_surface_flux_is_conserved_and_the_bend_is_odd
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_field.py::test_the_field_from_the_edge_rays_is_the_measured_one
tracked_by: null
conflicts_with: null
refines: C-FIELD-01
rationale: KD5
since: 0.4
---

# C-FIELD-09 — The field of an SMS lens, without tracing

**Assumptions.** A two-surface lens (its entrance and exit edges labelled), a
Lambertian source segment before it. The light passes each surface once: no
partial reflection, no light around the lens.

**Guarantees.**
- **The windows of light at a point** are found by tracing back from the exit
  surface through both surfaces to the source. Each window is bounded by a ray
  from a source edge or one through an end of a surface: by the receiver of
  the Example 9.1 lens, E1's light arrives only through the rim.
- **J from them.** Per window, J lies along the bisector of its edge rays,
  with magnitude 2n sin(α/2) (`C-FIELD-01`); the windows are summed.
- **Against the measured field.** Below the Example 9.1 lens, traced with
  Fresnel reflection off, the computed J times L* is within four times the
  measured noise (plus 2%) in every cell. With Fresnel reflection on, the
  measured field is 8–12% weaker: those are the reflection losses, which the
  design's field leaves out.
- **Across a refracting surface.** At each point of the exit surface, J.N is
  the same inside and outside to round-off: étendue is conserved across a
  refraction. The angle from J inside to J outside is the refractive
  disturbance: zero where the surface is quasipotential, and its size along
  the surface says how far from that it is. On the Example 9.1 lens it is
  zero on the axis, odd about it, and up to 24° at the surface's ends.

**Checked by.** `test_sms_field.py`.
