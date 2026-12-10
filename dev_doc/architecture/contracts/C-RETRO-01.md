---
id: C-RETRO-01
title: A mirror of revolution cut into radial V grooves reflects by Chaves's eq. 12.11, and the share of the light that meets one wall only is traced and reported
parties:
  provides: optiland_scene_bridge (grooved.GroovedReflective, grooved.groove)
  relies:   a designer mixing colours with a grooved reflector
binds: optiland_scene_bridge (grooved.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_grooved.py::test_c_retro_01_the_law_and_the_single_wall_share_are_a_v_grooves; src-python/ray_tracing_shapely_optiland/tests/test_grooved.py::test_c_retro_01_an_off_axis_points_image_is_turned_over_across_each_meridian_into_a_ring; src-python/ray_tracing_shapely_optiland/tests/test_grooved.py::test_c_retro_01_what_meets_one_wall_is_reported_and_each_wall_takes_its_share
witness: src-python/ray_tracing_shapely_optiland/tests/test_grooved.py::test_c_retro_01_a_revolved_optics_mirror_is_grooved_in_place_and_nothing_else
tracked_by: null
conflicts_with: null
refines: null
rationale: null
since: 0.4
---

# C-RETRO-01 — Radial V grooves

**Assumptions.** A mirror of revolution about its own z axis, cut down its
meridians into 90-degree V grooves small beside everything else. n is the
smooth mirror's normal, s the direction round the axis, i the ray's.

**Guarantees.**
- **The law**: a ray that meets both walls leaves along
  i - 2 (i.n) n - 2 (i.s) s (section 12.7, eq. 12.11): the smooth mirror's
  ray, turned over across its meridian plane. So an off-axis point's image
  becomes a ring (Fig. 12.86a).
- **The light that meets one wall**: of the rays at psi across the groove,
  tan psi = |i.s| / |i.n|, a share tan psi (all, past 45 degrees) leaves
  along i + (a + b) (n - sign(i.s) s), a = |i.n|, b = |i.s|. Both are a real
  V's, ray by ray. `single="law"` leaves this out, as the book does.
- **The losses**: two walls, two reflectances, booked on the face.
- **The report**: the share that meets one wall, and the share that both
  walls would reflect totally with no metal, a + b < sqrt(2 (1 - 1/m^2)).

**Invariants.** A face that is not a smooth mirror, an unknown `single`, a
BSDF: `ValueError`. A report before any light: `ValueError`.

**Not covered.** The grooves' size (their edges' rounding, their number,
shading on a steep curve); a ray through one wall of an uncoated groove,
which here still reflects; gradients (NumPy only).

**Checked by.** The bridge's `test_grooved.py`.
