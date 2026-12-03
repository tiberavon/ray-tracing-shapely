---
id: C-SMS-04
title: The XX concentrator sends every unshaded edge ray onto the receiver's edge, collects the light within its acceptance, declares its symmetry, and its decentred secondary loses light alike either way
parties:
  provides: nonimaging_design (xx_concentrator.XXConcentrator)
  relies:   the two-mirror Köhler reflector's channel; a tolerance analysis of the secondary's decenter
binds: nonimaging_design (xx_concentrator.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xx_concentrator.py::test_the_edge_rays_land_on_the_receiver_edges; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xx_concentrator.py::test_inside_the_acceptance_on_the_receiver_beyond_it_off; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xx_concentrator.py::test_its_symmetry_holds_moved_attached_and_a_decentred_secondary_reads_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xx_concentrator.py::test_the_shadow_is_the_secondarys_share_of_the_beam; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xx_concentrator.py::test_a_decentred_secondary_loses_light_in_a_v
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_xx_concentrator.py::test_the_edge_rays_land_on_the_receiver_edges
tracked_by: null
conflicts_with: null
refines: C-SMS-01
rationale: KD5
since: 0.4
---

# C-SMS-04 — The XX concentrator

**Assumptions.** An XX built by `XXConcentrator` (Chaves §9.4, eq. 9.35):
the receiver R1R2 facing up, the secondary's point P0 on its bisector above
it, the light from above within the acceptance ±θ.

**Guarantees.**
- **Edge rays to the edges.** Every edge ray at +θ (w1) that the secondary
  does not shade lands on R2 after the primary and the secondary, and every
  edge ray at −θ (w2) on R1, to 1e-5, traced.
- **The acceptance.**
  - Rays within θ land on the receiver.
  - Rays at 1.4θ mostly miss it, under 20%. It is not a perfect step: some
    light beyond θ finds the receiver by another path.
- **Its symmetry.** Each mirror is its own image about the bisector, and the
  element is too.
  - This holds as built, moved and turned.
  - Attached to a scene axis, the XX reads zero offsets.
  - A `secondary_decenter` δ reads 2δ on the secondary's own constraint, and
    saves and reopens.
- **The shadow.** `shadow()` gives the secondary's share of a ±θ beam across
  the aperture, its chord over the aperture's width. Traced, the share of
  pencils within the acceptance that do not reach the receiver is that share,
  to 0.03.
- **The decentred secondary.** For a Lambertian beam's angles across ±θ
  outside the shadow, the share delivered falls the same for +δ and −δ, to
  0.02, and more for 2δ than 1.5 times as much.

**Checked by.** `test_xx_concentrator.py`.
