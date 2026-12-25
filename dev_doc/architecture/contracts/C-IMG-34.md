---
id: C-IMG-34
title: The thin triplet's shapes (the three bendings zero coma, astigmatism and distortion, and the ratio of the spaces is walked for a wanted spherical aberration) agree with the per-lens Seidel sums of the thin lenses they describe
parties:
  provides: imaging_algebra (core optical_elements/imaging/triplet.py: triplet_lens_sums, triplet_bendings, triplet_spherical_scan, triplet_for_spherical)
  relies:   triplet.solve_triplet (powers and spaces), seidel_tables.paraxial_surfaces, pupils.seidel_terms (core)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/triplet.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_triplet.py::test_bendings_zero_coma_astigmatism_and_distortion
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_triplet.py::test_the_spare_variable_meets_a_wanted_spherical_or_finds_none
tracked_by: null
conflicts_with: null
refines: C-IMG-26
rationale: KD5
since: 0.6
---

# C-IMG-34 — The thin triplet's shapes

**Assumptions.**
- Three thin lenses in air, the object at infinity, the stop at the middle
  lens. The powers and spaces meet the four shape-free conditions of
  `C-IMG-26` (power, axial colour, lateral colour, Petzval sum).
- Units: the marginal ray enters at height 1, the focal length is 1, and the
  chief ray enters at slope 1 (𝒦 = 1), aimed through the stop's centre.
  S_I scales by y⁴/f³, S_II by 𝒦y²/f², S_III and S_IV by 𝒦²/f, S_V by
  𝒦³/y². The zeros are the same at any scale.

**Guarantees.**
- **The lens sums** (`triplet_lens_sums`): each lens's Seidel sums are its
  two surfaces' terms (`seidel_terms` on a trace with zero thicknesses).
  - Each lens's S_IV is φ/n.
  - The axial and lateral colours add to the record's.
  - Bending the middle lens changes only its own S_I and S_II.
- **The bendings** (`triplet_bendings`): the three front curvatures that make
  S_II, S_III and S_V zero, found by Newton's method. Each back curvature is
  c − φ/(n − 1). S_I, S_IV and the colours are what results.
- **The spare variable** (`triplet_spherical_scan`,
  `triplet_for_spherical`):
  - The ratio of the spaces is walked outward from 1. Each solution starts
    from its neighbour's, so the walk follows one branch of the bendings.
  - Every crossing of a wanted S_I along the walk is refined by bisection.
    Each one meets it with S_II = S_III = S_V = 0.
  - The answer is an empty list when S_I never reaches the wanted value
    along the walk.
- **Refusals**:
  - Not three glasses or not three curvatures.
  - Ratios that are not positive.
  - No triplet with positive spaces at the first ratio.
  - No shapes at all.

**Not covered.**
- Thick lenses and real rays. A thin solution is a starting point, and
  real-ray optimisation finishes it.
- Other branches. The bendings are quadratic in the shapes, so there can be
  two or more shape solutions for the same powers. The walk follows the one
  it starts on.
- A stop away from the middle lens.

**Why silent.** If the chief ray is started with unit slope at the first
lens instead of being aimed through the stop, every sum still comes out
finite. But the middle lens is then off the stop, and its bending moves
S_III and S_V. The shapes found are then for a different stop, and nothing
fails.

**Checked by.**
- `test_imaging_triplet.py`:
  - the lens sums against φ/n and the colours, and the middle bending
    moving only S_I and S_II;
  - the bendings' zeros;
  - a wanted S_I met along the walk, and none found when it is out of reach;
  - the refusals.
- The notebook `48_p6_triplets` reads a textbook's procedure, table and
  listing (private).
