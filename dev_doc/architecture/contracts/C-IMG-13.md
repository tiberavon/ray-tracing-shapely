---
id: C-IMG-13
title: A ghost is reported with the route that found it, and the first-order, sequential and 3D routes agree on the close ghosts and on the light each carries
parties:
  provides: imaging_algebra, imaging_measures (core ghosts.py: GhostLens, ghost_ray, first_order_ghosts, ghost_count, fresnel_reflectance, two_bounce_share, ghost_share, thin_lens_ghost_slope, narcissus_products; bridge lens_ghosts.py: ghost_lens, first_order_table, fresnel_reflectances, coated_reflectances, with_rims, real_ghosts, ghosts_3d, ghost_rows)
  relies:   Optiland's GhostAnalysis and thin-film stack; the lens section (C-IMG-05) and its 3D trace (C-IMG-08); catalogue glasses that compare (the match policy as Optiland's enum)
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/ghosts.py; ray_tracing_shapely_optiland/lens_ghosts.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_ghosts.py::test_the_3d_trace_finds_the_pairs_with_their_power_and_spot
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_ghosts.py::test_a_flat_plate_ghost_focuses_2t_over_n_before_the_image
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-13 — Ghosts by three routes

**Assumptions.** A rotationally symmetric lens on its axis, its object at
infinity. Two-bounce ghosts only. Pairs carry the book's numbers: the lens's
surfaces 1..K (Optiland's indices), the image plane K + 1; ``(first,
second)`` with ``first`` met first. Distances are from the image plane,
negative in front of it.

**Guarantees.**
- **Every result names its route**: ``"first order"``, ``"sequential"``
  (Optiland's `GhostAnalysis`) or ``"3D"`` (the revolved section traced
  non-sequentially). `ghost_rows` sets them side by side and leaves a route
  empty where it did not look (the image plane does not reflect in 3D).
- **First order** (Table 14.1): the marginal ray traced forward to the first
  reflector, back to the second, forward to the image plane gives the ghost;
  the chief ray through the stop's centre gives the ghost pupil; the slope the
  F-number. A surface with the same index on both sides reflects nothing and
  is left out.
- **The light a ghost carries** is against the direct light on the image
  plane through the same faces: R_first·R_second, the faces between the two
  crossed twice more, the rays that get through.
- **The rims.** The sequential route clips each surface at its glass's rim
  (`with_rims`, the section's semi-diameters), as the 3D lens does.
- **The routes agree**: the 3D trace's power in each pair within 3 σ of its
  counting noise of the sequential route's, and its spot on the image plane
  within 10 %; first order focuses the ghosts near the image (within 40 mm)
  within 2 mm of real rays' least-RMS focus.
- **Refusals.** An object at a finite distance; a cemented face in the 3D
  route; a pair not 1 ≤ second < first ≤ K + 1; lens arrays of the wrong
  lengths.

**Not covered.**
- Ghosts of more than two bounces, odd ghosts back to the object, ghosts by
  total internal reflection (Fig. 14.5): the 3D trace has them, unsorted, in
  ``other_share``.
- Coatings in the 3D route: its Fresnel split is the bare glass's.
- A nearly collimated ghost's first-order distance: it follows the index's
  fourth decimal (6-1 on the book's Cooke); its blur ranks it, not its
  distance.

**Why silent.** A ghost table is a list of plausible numbers whatever went
wrong: a reflection with the index's sign kept, a path through a stop's
plane, apertures left off. Optiland's `GhostAnalysis` without rims counts up
to several times the light of a ghost whose beam spreads past the glass, and
reads as reasonably as with them. Only routes that must agree show it.

**Checked by.**
- `test_lens_ghosts.py`: catalogue glasses compare and `GhostAnalysis` runs;
  the pairs; first order against real rays near the image; the 3D trace's
  pairs, power and spot against the sequential route's; a coating's closed
  form; the refusals.
- `test_imaging_ghosts.py`: eq. 14.2 at every shape, a plate's ghost 2t/n
  before the image, narcissus at a concentric face, the counts and shares,
  the refusals.

The notebook `46_p5_ghosts` adds Table 14.1 row by row on the book's Cooke
triplet, the three routes on all its pairs, coatings, narcissus and a window.
