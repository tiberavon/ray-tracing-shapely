---
id: C-IMG-26
title: The thin triplet's powers and spaces follow from its marginal ray heights, by the spaces, by the heights as a linear set with the lateral colour reached by iteration, and all four equations at once, alike
parties:
  provides: imaging_algebra (core optical_elements/imaging/triplet.py: triplet_from_spacings, triplet_from_heights, solve_triplet)
  relies:   imaging_algebra (core stress.thin_triplet, the four equations at once)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/triplet.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_triplet.py::test_the_solved_triplet_meets_its_four_conditions_as_the_simultaneous_solve_does
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_triplet.py::test_spacings_and_heights_describe_one_lens
tracked_by: null
conflicts_with: null
refines: C-IMG-10
rationale: KD5
since: 0.6
---

# C-IMG-26 — The thin triplet from its marginal ray heights

**Assumptions.** Three thin lenses in air, the stop at the middle one, the
object at infinity. Focal length 1 and the marginal ray entering at height 1;
the chief ray of unit slope through the stop, so ȳ_a = −t_a and ȳ_c = t_b.
Each lens has one index and one Abbe number.

**Guarantees.**
- **From the spaces** (`triplet_from_spacings`): the first space, the ratio
  of the spaces and the heights y_b, y_c give the powers by the paraxial
  trace, the marginal ray leaving at slope −1. The power, axial colour
  Σ y²φ/V, lateral colour Σ yȳφ/V and Petzval curvature −Σφ/n are what
  results.
- **From the heights** (`triplet_from_heights`): the power, axial colour and
  Petzval curvature as a linear set in the three powers; the spaces from the
  trace; the lateral colour is what results. The two ways describe the same
  lens: one's heights and sums give back the other's powers and spaces.
- **The lateral colour by iteration** (`solve_triplet`): the heights moved
  by Newton's method until the lateral colour is met with the spaces in a
  given ratio. All four sums are met to 1e-13. The core's simultaneous
  solve (`stress.thin_triplet`) and this one agree: its lens, read from its
  heights here, gives back its powers and spaces.
- **Every record** gives the powers, heights, spaces, the marginal ray's
  slope after each lens, the back focus and the four sums.
- **Refusals**: not three glasses, an index not above 1 or an Abbe number
  not positive, a space not positive, a height of zero, heights giving
  dependent equations or a ray parallel to the axis, and no convergence or
  a space not positive from the start given.

**Not covered.**
- The bendings: the shapes for spherical aberration, coma and astigmatism
  are found on a real lens by a design program, not here.
- More than one solution: for a fixed total length, the four equations can
  have two nearby roots. `stress.thin_triplet` returns the first it reaches;
  `solve_triplet` returns the one with the spaces in the ratio asked.

**Why silent.** Every route gives numbers. A sign convention taken from a
spreadsheet, a chief ray height assumed equal and opposite, or a misprinted
power gives a lens that looks plausible and does not meet its own targets.

**Checked by.**
- `test_imaging_triplet.py`, on made-up glasses: the two ways in describe
  one lens; the solved lens meets its four conditions, and the simultaneous
  solve's heights give back its powers and spaces; the refusals.
- The notebook `47_p7_doublets_and_triplets` reproduces a textbook's
  spreadsheet and solves it three ways (private).
