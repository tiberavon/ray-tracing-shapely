---
id: C-ECON-01
title: The common setups are stated once, in millimetres and watts; their sizes are the étendue's, their rays carry the setup's power, and a change to a common number is recorded with the result
parties:
  provides: manufacturability (common_setups.ConcentratorSetup, FiniteSourceSetup, IlluminatorSetup, Envelope, RaySet, delivered)
  relies:   a notebook comparing designs at one task (the 36_ notebooks); the bridge's setup trace (setup_trace.trace_setup_3d)
binds: manufacturability (analysis/common_setups.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_common_numbers_and_ideal_sizes; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_sunlight_power_through_the_aperture; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_finite_source_gives_its_irradiance_at_the_receiver; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_lambertian_emitter_share_on_the_target; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_rays_as_a_rayfile_land_where_they_are; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_delivered_counts_only_rays_travelling_along_the_axis; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_a_receiver_that_takes_light_within_an_angle; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_a_2d_trace_of_the_setup_through_a_cpc; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_light_filling_the_acceptance; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_an_ideal_concentrator_takes_the_etendue_s_share_of_light_filling_an_angle; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_an_immersed_receiver_counts_each_ray_once; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_a_trough_s_rectangular_aperture; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_a_tubular_receiver; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_a_domed_emitter
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_common_setups.py::test_c_econ_01_finite_source_gives_its_irradiance_at_the_receiver
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-ECON-01 — The common setups are stated once

**Assumptions.** Designs compared at one task: a concentrator onto a 3 × 3 mm
receiver, a finite Lambertian source 250 mm across subtending ±5° at the
receiver, a 3 × 3 mm Lambertian emitter of 1 W lighting a 250 mm target at
1000 mm, an envelope of Ø 60 × 60 mm. Scene units are millimetres.

**Guarantees.**
- **Stated once.** The numbers are the setups' defaults (`COMMON`); a
  change is made through the setup's own fields and its `as_dict` (or
  `setups_dict`) goes into the result, so no number is changed silently.
- **Sizes from étendue.** The source's distance (125 / tan 5°), the ideal
  aperture, entrance and exit (n · width / sin θ, or the disc of the
  receiver's étendue in 3D), the envelope's narrowest acceptance
  asin(n · 3 / 60), in closed form.
- **Rays carry the setup's power.** Sunlight: E · A · cos(tilt) through the
  aperture, within the sun's disc; or light filling the acceptance
  (`diffuse_rays`: uniform radiance within ±θ, E · A in all), against which
  an ideal concentrator delivers everything and takes the étendue's share of
  a wider cone. The finite source: each ray from a point
  of the source to a point of the entrance, weighted by
  L cos θ₁ cos θ₂ / r² (/ r in 2D), L set so the receiver's place gets
  1000 W/m². The emitter: Lambertian, 1 W; or an emitting hemisphere
  (`dome_rays`, a domed LED: points uniform over the dome, Lambertian about
  each normal), a quarter of whose light (1/2 − 1/π in 2D) leaves towards its
  own base plane. Checked against the closed forms (the irradiance at the
  receiver, sin² α on the target, the dome's share below its base) within the
  Monte Carlo noise.
- **Measured the same way.** `delivered` counts the rays that cross a disc,
  a square or (2D) a segment square to the axis, travelling along it, with
  the noise of the estimate; a ray set placed as a rayfile lands in 3D where
  it is in 2D. A receiver that takes light only within an angle of its
  axis (`within_deg`: an angle transformer's exit) counts only the rays
  arriving within it.
- **An immersed receiver** (a face of the optic: a cell glued to the glass)
  is measured by the rays' first arrival on that face from inside
  (`arrivals_2d`, the bridge's `arrivals_3d`): a ray reflected there and
  arriving again is not counted twice. A receiver embedded inside the optic
  (no face there: an aplanatic RX's) is measured in 3D by each ray's first
  crossing of it (the bridge's `crossings_3d`): crossing along its axis it
  arrives, the other way it meets the receiver's back and is lost; in 2D the
  receiver is a blocker in the scene and `arrivals_2d` counts the rays that
  end on its face. A receiver in air is measured by `delivered` on the light
  that left.
- **A tubular receiver** (Chaves's CMEC and CMPC: a Ø 3 mm tube) takes light
  on all its surface: its étendue is `tube_etendue` (2 n × its perimeter in
  2D; π n² × its surface in 3D), and each ray counts at its first arrival on
  its wall from outside, with no object there (`tube_arrivals_2d`, the
  bridge's `tube_crossings_3d`): an ideal CMPC delivers to it all of the
  light within ±θ, each ray once. An extruded optic (a trough) has a
  rectangular aperture: its rays take `length_mm` along the extrusion and
  carry E × width × length.

**Not covered.** Real LEDs and cells (spectra, angular data); the receiver is
ideal (no reflection off it).

**Checked by.** `test_common_setups.py`.
