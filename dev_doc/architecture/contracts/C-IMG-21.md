---
id: C-IMG-21
title: A lens laid out to first order is traced by the y-nu trace, its marginal and chief rays found by linearity, and the same layout as an Optiland lens of paraxial surfaces traces alike
parties:
  provides: imaging_algebra, imaging_measures (core layout.py: Layout, LayoutRay, trace_layout, layout_marginal, layout_chief, layout_invariant, clear_diameters, nodal_field_angle_deg, layout_power, magnification, working_f_number, image_distance_solve, angle_solve, solve_layout, Solved; bridge lens_layout.py: layout_optic, compare_layout)
  relies:   Optiland's paraxial surfaces (surface_type "paraxial", f) and its paraxial marginal and chief rays; the core's two_group and zoom for the closed forms it is set beside
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/layout.py; ray_tracing_shapely_optiland/lens_layout.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_layout.py::test_a_relay_at_a_finite_distance_traces_as_in_optiland
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_layout.py::test_marginal_and_chief_pass_the_stop_and_the_invariant_holds_in_every_space
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.6
---

# C-IMG-21 — A lens laid out to first order

**Assumptions.** A coaxial layout: surfaces of given power ((n′ − n)c, or a thin
lens's 1/f in air), the space after each (the last to the image plane), the index
after each, a stop on one surface, the object at a finite distance or at infinity.
Paraxial slopes are tangents in object space.

**Guarantees.**
- **The trace is the y-nu trace**: n′u′ = nu − yφ at each surface and
  y′ = y + t(n′u′)/n′ between; a thick lens by its surfaces has the lensmaker's
  power, (n − 1)(c₁ − c₂) + t(n − 1)²c₁c₂/n.
- **The two rays without iterating**: `layout_marginal` passes the stop's edge (or
  starts at a given slope or first height) and `layout_chief` its centre, each a
  combination of two traced rays (the trace is linear).
- **What a layout reads**: the invariant H = ȳ(nu) − (nū)y, the same in every space;
  the clear diameters 2(|y| + |ȳ|); the field a component must cover,
  tan θ = −H/(ny), whatever the stop's place; the power; m = nu/n′u′; the
  F-number at a conjugate, F/∞(1 − m) on the image side and F/∞(1 − 1/m) on the
  object side.
- **Solves**: the image distance that brings the marginal ray to the axis; the
  power that turns a ray to a slope; `solve_layout`, damped Gauss–Newton on any
  residuals with bounds held, reporting its residuals and whether it converged.
- **Two routes**: `layout_optic` builds the layout of thin lenses in air as an
  Optiland lens of paraxial surfaces, its entrance pupil and field from the two
  rays; Optiland's paraxial marginal and chief rays on it are the core's on every
  surface to 1e-9 mm, and its focal length the core's (`compare_layout`).
- **Refusals.** A layout without surfaces, not one space and one positive index
  per surface, a stop that is not a surface; a marginal ray set more than one way,
  or by a slope with the object at infinity; a chief ray set by the wrong one of
  height and slope; a stop no ray can be aimed at; an angle solve on the axis; a
  layout with glass in `layout_optic`.

**Not covered.**
- Aberrations: a layout is first order; the Seidel layer is `structural` and the
  bridge's sums.
- A solve that has no solution: `solve_layout` reports the residual it reached, it
  does not say why.

**Why silent.** A sign wrong in a power formula, or a diameter added as 2|y| + |ȳ|,
gives a layout that looks right and a lens that is too strong or too small.

**Checked by.**
- `test_imaging_layout.py`: a thick lens's power, the two rays at the stop and the
  invariant, a telephoto from `two_group` at its back focus, a thin lens's
  magnification and working F-numbers, the solver and its bounds, the refusals.
- `test_lens_layout.py`: a thin triplet at infinity and a relay at a finite
  distance against Optiland; glass refused.
- The notebook `47_p2_first_order_layout` does the same on a textbook's paraxial trace
  table and four worked examples (private).
