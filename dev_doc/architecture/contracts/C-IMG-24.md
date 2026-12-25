---
id: C-IMG-24
title: A merit function is built in stages from named defects and minimised by damped least squares that records each step; constraints are met exactly, the solves hold the first order, and a stage reaches the same minimum from nearby starts
parties:
  provides: imaging_algebra (core optical_elements/imaging/least_squares.py: weighted_merit, jacobian, damped_step, damped_least_squares, Iteration, LeastSquaresResult, DAMPINGS, thickness_range, steepest_radius); imaging_measures (bridge lens_staged.py: Variable, LensVariables, ray_error, axial_rays, MINIMUM_RAYS, ZONE_RAYS, minimum_ray_set, ray_set_errors, axial_rms_spot, rms_wavefront_errors, optimise_stage)
  relies:   numpy (core); Optiland's real trace (trace_generic), its marginal-ray-angle curvature solve and paraxial image solve, its wavefront (bridge)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/least_squares.py); imaging_measures (ray_tracing_shapely_optiland/lens_staged.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_least_squares.py::test_constraints_are_met_exactly_at_the_constrained_minimum
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_staged.py::test_the_first_stage_has_two_solutions_reached_from_two_starts
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-24 — A merit function in stages, minimised by damped least squares

**Assumptions.** The defects are smooth functions of the variables near the
answer, and they are scaled by the caller to similar sizes (their weights).
For the bridge: an Optiland lens with real surfaces, the object at infinity
for the angle solve to hold the focal length.

**Guarantees.**
- **The step** (core): `damped_step` solves (AᵀA + p²I)x = −Aᵀα. With
  constraints Bx = γ, it solves the joint system with Lagrange multipliers.
  Undamped, a linear problem is solved in one step. As the damping grows the
  step shortens and turns toward the steepest descent.
- **The iteration** (core): `damped_least_squares` takes forward-difference
  derivatives with a step per variable. It tries every damping in `DAMPINGS`,
  scaled to the derivative matrix, clips each step to the bounds, and brings
  it back onto curved constraints by chord-Newton corrections. It keeps the
  step with the lowest merit function. Every kept step lowers the merit
  function, and is recorded with its damping, its length and the constraints'
  miss. The result names why it stopped: tolerance, stalled or maxiter.
- **The lens** (bridge): `LensVariables` sets curvatures, thicknesses and the
  defocus from the paraxial image. After each change it applies a curvature
  solve that holds the marginal ray's exit slope, which holds the focal length
  exactly, and puts the image at the paraxial focus.
- **The defects** (bridge), each a vector whose root sum square is the stated
  measure:
  - real-ray transverse errors from the chief ray of the primary wavelength;
  - Shannon's three axial rays;
  - the minimum ray set at chosen fields;
  - the axial RMS spot by Gauss quadrature (equal to the spot over a dense
    uniform grid to 1 %);
  - the polychromatic RMS wavefront on a uniform grid, each wavelength's
    piston removed.
- **Refusals**:
  - a variable kind other than curvature, thickness or defocus;
  - a defocus that names a surface, or a curvature or thickness that names none;
  - a surface outside the lens;
  - a curvature that is both a variable and held by the angle solve;
  - a defocus with the image not at the paraxial focus;
  - steps, weights or bounds that do not match the variables or defects;
  - a zero finite-difference step;
  - an empty list of dampings;
  - a zone outside (0, 1).

**Not covered.**
- Global search. Several starts are the caller's, and a local minimum is
  only the one nearest the start.
- Glass as a variable, aspheric terms, orthonormalised variables and
  second derivatives.

**Why silent.** A stage that stalls looks the same as one that converged
unless the reason is read, and a merit function with the wrong weights
converges to a lens that looks plausible. The record of iterations is what
shows which happened.

**Checked by.**
- `test_imaging_least_squares.py`, on made-up problems:
  - eq. 5.1, and the derivatives against analytic ones;
  - the one-step linear solve, and the step shortening with damping;
  - linear and curved constraints met;
  - Rosenbrock's valley;
  - bounds;
  - the refusals.
- `test_lens_staged.py`, on a made-up cemented doublet and a perfect lens:
  - the angle solve and the defocus;
  - the two solutions of the first stage;
  - the three rays corrected exactly;
  - the quadrature spot against a dense grid;
  - no ray errors on a perfect lens, and its defocused wavefront.
- The notebook `47_p5_optimisation_in_stages` walks a textbook's doublet through
  its stages, and a triplet from several starts (private).
