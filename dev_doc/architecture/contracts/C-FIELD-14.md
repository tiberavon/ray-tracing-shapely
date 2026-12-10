---
id: C-FIELD-14
title: The irradiance of bare rectangular Lambertian dies on a plane is the polygon field's (Field Theory of Nonimaging Optics eq. 3.32) scaled by each die's power, exact, and the traced maps are it within their noise
parties:
  provides: analysis_field (analysis.per_die.per_die_maps_analytic)
  relies:   a traced per-die map checked against a reference with no noise (C-KOH-09)
binds: analysis_field (per_die.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_per_die.py::test_c_field_14_a_bare_die_is_the_rectangles_closed_form_and_holds_its_power; src-python/ray_tracing_shapely_optiland/tests/test_per_die_3d.py::test_c_field_14_bare_dies_traced_are_their_closed_forms_within_the_noise
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_per_die.py::test_c_field_14_a_moved_die_moves_its_map_and_a_turned_one_turns_it
tracked_by: null
conflicts_with: null
refines: C-PLANE-03
rationale: KD5
since: 0.4
---

# C-FIELD-14 — Bare dies' irradiance, exactly

**Assumptions.** Flat rectangular dies, Lambertian, P watts each, in air with
nothing in the way, every one wholly behind the plane.

**Guarantees.**
- E = L* **J**·N at each pixel's centre, L* = P / (π A), **J** the polygon's
  field (`C-PLANE-03`): the rectangle's view factor to 1e-12 on its axis, and
  over a plane wide enough the die's whole power.
- A die moved across its plane moves its map; one turned about its axis
  turns it.
- Bare dies traced (`C-KOH-09`) give these maps within the noise they state.

**Invariants.** A source that is not a Lambertian patch with its flux in W,
or one not wholly behind the plane, raises `PerDieError`.

**Not covered.** A pixel is read at its centre, not averaged. Anything
between the dies and the plane.

**Checked by.** `test_per_die.py`, `test_per_die_3d.py`.
