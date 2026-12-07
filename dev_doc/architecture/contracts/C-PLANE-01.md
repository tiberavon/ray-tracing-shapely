---
id: C-PLANE-01
title: A point source whose intensity is I0 / cos³θ lights a plane facing it uniformly, at any distance, traced in 3D
parties:
  provides: nonimaging_design (optical_elements.targets.intensity_for_uniform_plane, rays_for_intensity); optiland_scene_bridge (add_rayfile_source_3d, disc_profile)
  relies:   a design that aims at a uniform plane in 3D (a Köhler or SMS 3D illuminator), its target taken from here
binds: nonimaging_design (targets.py)
port: P-RAYFILE
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_targets.py::test_the_laws_and_their_inverses; src-python/ray_tracing_shapely_optiland/tests/test_plane_targets_3d.py::test_c_plane_01_i0_over_cos3_lights_a_plane_at_any_distance
witness: src-python/ray_tracing_shapely_optiland/tests/test_plane_targets_3d.py::test_c_plane_01_i0_over_cos3_lights_a_plane_at_any_distance
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-PLANE-01 — I₀/cos³θ lights a plane, in 3D

**Assumptions.** A source small against its distance D from a plane, facing
it; the intensity I(θ) per steradian at the angle θ from the plane's normal.

**Guarantees.**
- **The geometry.** E = I(θ) cos³θ / D² at the point D tan θ from the foot
  of the normal (Chaves eq. 20.63–20.65): `irradiance_from_intensity`,
  and `target_from_irradiance` its inverse for a round target, at any D
  to rounding. A Lambertian source gives E₀ cos⁴θ (eq. 20.62).
- **The uniform plane.** I = I₀ / cos³θ (eq. 20.66) gives E = I₀ / D²
  everywhere within the cone, independent of D.
- **Traced.** Those rays (`rays_for_intensity`: equal solid angles on a
  spiral over the cap, each carrying I(θ) dΩ), as a rayfile at a point
  traced through the bridge onto a plane at D and at 3 D, light it flat
  within 2 × 10⁻³ in rings of equal area, with E D² = I₀ within 10⁻³ (10 000
  rays). The 2D law traced in 3D falls as cos θ.

**Not covered.** A source not small against D (an extended source on a
near plane): the law holds for each of its points, not for the whole; the
sum is `polygon_vector_flux`'s business for a Lambertian one (C-PLANE-03).

**Checked by.** `test_plane_targets.py`, `test_plane_targets_3d.py` (the bridge).
