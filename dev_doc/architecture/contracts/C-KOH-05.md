---
id: C-KOH-05
title: A Köhler optic designed in 2D and revolved by the bridge lowers the sun's hotspot on its receiver from (θ/θ_s)² to about θ/θ_s times the mean; the aplanatic RX it is built on has its sagittal acceptance equal to its meridional one
parties:
  provides: optiland_scene_bridge (irradiance.disc_profile, irradiance.DiscProfile; revolve.RevolvedProfileSolid on a KohlerRX's profile)
  relies:   whoever checks a radially symmetric Köhler integrator in 3D (Chaves §12.3, Fig. 12.23–12.29), or an aplanat's skew-ray acceptance (eq. 11.14)
binds: optiland_scene_bridge (irradiance.py); nonimaging_design (kohler_rx.py, aplanatic.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_kohler_revolved.py::test_the_profiles_revolve_into_closed_solids_their_mirror_coated; src-python/ray_tracing_shapely_optiland/tests/test_kohler_revolved.py::test_the_kohler_rx_lowers_the_hotspot_from_the_square_of_theta_over_theta_s_to_about_it; src-python/ray_tracing_shapely_optiland/tests/test_kohler_revolved.py::test_the_aplanats_sagittal_acceptance_is_its_meridional_one; src-python/ray_tracing_shapely_optiland/tests/test_kohler_revolved.py::test_disc_profile_refuses
witness: src-python/ray_tracing_shapely_optiland/tests/test_kohler_revolved.py::test_the_kohler_rx_lowers_the_hotspot_from_the_square_of_theta_over_theta_s_to_about_it
tracked_by: null
conflicts_with: null
refines: C-KOH-02
rationale: KD5
since: 0.4
---

# C-KOH-05 — the revolved Köhler integrator's hotspot

**Assumptions.** Example 11.1's aplanatic RX (n = 1.5, receiver 1 wide, ±6°,
α to 80°) and the same RX with Köhler channels (`KohlerRX`, `C-KOH-02`),
each exported as a revolve profile about its axis and revolved by the
bridge (`RevolvedProfileSolid`, `C-BRIDGE-07`, `C-BRIDGE-09`), its mirror
coated (reflectance 1). The sun is an extended source of half-angle θ_s
straight down over the whole aperture; the receiver is the disc of radius
0.5 at R, counting the light that arrives travelling up (toward the top).

**Guarantees.**
- **The solids.** Both profiles' top and mirror are one spline each and
  revolve into closed solids, the mirror reflecting.
- **The receiver's light** (`disc_profile`): the flux on a disc from one
  side, in rings of equal area normalised to the disc's mean, and the mean
  within a smaller radius over it (the hotspot). It refuses a radius that is
  not positive, a hot radius outside the disc, or a disc no light reaches.
- **The aplanat's hotspot is the sun's image** (Fig. 12.23): all its light
  is within 0.5 sin θ_s / sin θ, at (sin θ / sin θ_s)² times the mean
  within 5% (35.8 against 35.9 at θ_s = 1°, 8.93 against 9.0 at 2°).
- **The Köhler RX lowers it to about θ / θ_s** (§12.3): under 1.5 θ/θ_s,
  itself under 0.6 of the aplanat's (6.3 at θ_s = 1°, θ/θ_s = 6; 2.9 at 2°,
  θ/θ_s = 3). Doubling θ_s divides
  the aplanat's hotspot by 4 (within 5%) and the Köhler RX's by 1.6 to 2.8
  (2.2 measured): linear in θ/θ_s against the aplanat's square. Its pattern
  falls from the centre outward (Fig. 12.29, curve a); it takes 0.9 to 1.0
  of the aplanat's power on the disc (0.96).
- **The aplanat's sagittal acceptance is its meridional one** (eq.
  11.13–11.14): a plane wave tilted by t (3° and 5.5°), entering in the
  sagittal plane, lands at 0.5 sin t / sin θ within 1e-3, its spread under
  1e-3; entering in the meridional plane, its mean within 1% (plus 2e-3). At
  t = θ both reach the receiver's edge.

**Not covered.** The central stretch the 2D march leaves (an aplanat; in 3D
under 4% of the aperture's area); the hotspot's constant (the book's
argument gives proportionality only); suns tilted off the axis; any optic
other than the revolved RX.

**Checked by.** `test_kohler_revolved.py`.
