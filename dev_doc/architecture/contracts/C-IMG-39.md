---
id: C-IMG-39
title: A printed merit function is recomputed item by item from real rays at the rays' fixed pupil points (the rays found from their image-space cosines; Conrady colour from the listed dispersions; focal lines from close rays; limits counted only when broken), and damped least squares takes either damping form with the halving search
parties:
  provides: imaging_measures (lens_merit.py: MeritItem, merit_table, merit_value, FieldRays, pupil_for_cosines, focal_lines, ray_heights, edge_thicknesses, limit_items, kidger_items); imaging_algebra (least_squares.py: damped_step and damped_least_squares with form, halving_search, Trial, glass_boundary, FORMS)
  relies:   Optiland's sequential trace with its recorded ray points and directions per surface, its surface sags and positions, its paraxial focal length; the bridge's conrady_fan (C-IMG-31); the core's conrady_delta_w
binds: imaging_measures (ray_tracing_shapely_optiland/lens_merit.py); imaging_algebra (optical_elements/imaging/least_squares.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_merit.py::test_the_items_their_order_and_their_sum
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_least_squares.py::test_multiplicative_damping_is_additive_damping_on_scaled_variables
tracked_by: null
conflicts_with: null
refines: C-IMG-24
rationale: KD5
since: 0.6
---

# C-IMG-39 — A printed merit function, item by item, and its damping

**Assumptions.**
- A centred lens as an Optiland ``Optic``, its fields angles (for the
  distortion) or object heights.
- A merit function is a list of aberrations, each with a target and a weight.
  Its value is the sum of (weight × (aberration − target))², not its root.
- A printed ray table gives each ray by its direction cosines after the last
  surface, not by its pupil point.

**Guarantees.**
- **Rays from cosines** (`pupil_for_cosines`): the relative pupil point whose
  ray leaves with the given (L, M), by Newton's method. With L = 0 only py is
  solved. A point within ``rim`` beyond the pupil's edge, as a rounded
  marginal cosine gives, is put on the edge.
- **The items in a program's order** (`kidger_items`). For each field:
  - off axis: the sagittal and tangential foci of the chief ray, then the
    distortion (Y_chief/(f tan θ)) − 1;
  - for each ray: DX (skew rays only) and DY from the chief ray, then COLOR.
    COLOR is Conrady's Σ δn (D_chief − D) over the spaces, from the listed
    dispersions when given (a listing's DISPN column), otherwise from the
    materials' indices (C-IMG-31's `conrady_fan`).
  - the rays are numbered with each field's chief ray, on axis too, as the
    program numbers them.
- **Focal lines** (`focal_lines`): S where a ray displaced across the pupil
  crosses the meridional plane, T where two rays displaced along it cross,
  each measured along the axis from the image plane. They agree with
  Optiland's field curvature at the same field.
- **Limits** (`limit_items`): an edge thinner than its limit or a clear radius
  above its limit is an item equal to the amount broken, 0 when kept. Edges are
  each space's thickness at the larger of its surfaces' ray heights
  (`edge_thicknesses`, `ray_heights`); the space to the image uses the last
  surface's height.
- **`merit_table`** gives each item's contribution and the running sum. Its
  last entry is `merit_value`.
- **Damping forms** (core): ``form="additive"`` solves (AᵀA + p²I)x = −Aᵀg;
  ``form="multiplicative"`` multiplies AᵀA's diagonal by 1 + p². The
  multiplicative step is the additive step on variables scaled by their
  sensitivities, so it does not depend on the variables' units. Exact
  constraints (eq. 5.8) work with either.
- **The halving search** (`halving_search`): it starts from the last p. While
  the trials improve it halves p; if the first trial is worse than the lens it
  doubles p until one is better. It returns the best trial and every trial.
- **`glass_boundary`**: the distances by which a glass lies outside each edge
  of a convex polygon on the (dispersion, index) map, in either winding.

**Not covered.**
- **The program's paraxial items** (focal length, back focus, lengths) beyond
  the defocus. A solve holds the focal length instead.
- **When the program adds a limit to the list.** Here every limit is watched
  from the start and counts only when broken. The book's program adds each as
  it is first broken and keeps it, with weights it does not print.
- **The program's own damping scale.** The core scales an additive p by the
  root-mean-square diagonal of AᵀA, so a run's p values are not the book's.

**Why silent.**
- **A merit function is a single number.** A ray traced from the wrong pupil
  point, a colour from a model glass whose dispersion is 0.15 % off, or a
  focal line measured along the ray rather than the axis each moves it a little.
  The optimisation still runs and converges, to a different lens.

**Checked by.**
- `test_lens_merit.py`, on a made-up triplet:
  - a traced ray is found again from its cosines;
  - the focal lines are Optiland's field curvature at the largest field;
  - a plano-convex element's edge is its thickness less the sag;
  - the items' order and numbering;
  - the running sum is the merit function;
  - Conrady's sum from given dispersions equals the one from the materials;
  - a limit counts only when broken.
- `test_imaging_least_squares.py`:
  - multiplicative damping is additive damping on scaled variables, and does
    not depend on units;
  - the halving search halves and doubles as stated;
  - a glass outside one or two edges of a polygon.
- The notebook `49_p2_optimisation` recomputes a textbook's 64-item merit
  function to 0.007 % and optimises from its start (private).
