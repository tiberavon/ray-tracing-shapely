---
id: C-GRIN-04
title: A GRIN glass of the 2D scene steps a ray by its selected stepper - upstream's Euler as upstream does, RK4 as trace_grin to fourth order, exit and optical path included
parties:
  provides: core_scene_objects (GrinGlass, CircleGrinGlass, BaseGrinGlass and its stepper registry); core_simulator (the ray's GRIN medium and step state carried through a step, the incident segment's index set after it); nonimaging_design (optical_elements.grin_steppers.rk4_step)
  relies:   a graded-index element traced in the 2D scene with the rest of it (a GRIN lens, a slab, overlapping graded bodies), its optical path read from the lineage
binds: core_scene_objects (base_grin_glass.py, glass/grin_glass.py, glass/circle_grin_glass.py)
port: P-RAY-LINEAGE
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin_glass.py::test_c_grin_04_rk4_slab_matches_trace_grin_to_fourth_order; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin_glass.py::test_c_grin_04_rk4_exit_on_a_curved_boundary; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin_glass.py::test_steppers_follow_the_interface; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin_glass.py::test_stepper_selected_by_name; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin_glass.py::test_index_parsed_differentiated_and_moved_to_the_origin
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_grin_glass.py::test_c_grin_04_rk4_exit_on_a_curved_boundary
tracked_by: null
conflicts_with: null
refines: C-GRIN-01
rationale: KC1
since: 0.4
---

# C-GRIN-04 — A GRIN glass of the scene steps a ray by its stepper

**Assumptions.** A `GrinGlass` (a polygon) or `CircleGrinGlass` with an
index n(x, y) and an absorption α(x, y) in LaTeX, relative to its
`origin`, λ as `\lambda`; overlapping GRIN glasses multiply their indices
(body merging, numerically or, with the scene's `symbolic_body_merging`,
symbolically). `stepSize` is the step in arc length.

**Guarantees.**
- **The index.** n is parsed once, differentiated symbolically and moved to
  absolute coordinates by substitution: n, ∂n/∂x and ∂n/∂y are the
  expression's to rounding, whatever function names it holds (`\exp`,
  `\max`).
- **The stepper, by name.** `method` is `'rk4'` by default or `'euler'`;
  another name is refused, never replaced by a fallback. A stepper is
  stepper(pos, tan, h, n_fn, grad_fn) -> (pos_new, tan_new, opl); others
  are registered on `BaseGrinGlass` from outside core.
- **Euler is upstream's.** With `'euler'` the glass steps as upstream's
  (a straight step of `stepSize` from the boundary, then the Euler update
  along the chord just travelled, absorption exp(−α h)): every upstream
  GRIN scene the port can load (ten: body merging, symbolic merging,
  overlapping glasses, absorption, step size, orientation) matches
  upstream's detector to 10⁻¹⁴ (the conformance tool, checked in Guards).
- **RK4 is the integral's.** With `'rk4'` the first step starts at the
  boundary point along the refracted ray; each segment is the chord of one
  RK4 step (the ray's p2 is the step's end), with the step's optical path
  over the chord as its `medium_index`; the exit is found on the curve
  (regula falsi on the step length), and the ray refracts along the
  curve's tangent there. Against `trace_grin` from the same entry: on a
  flat exit the exit point within 10⁻⁷ (seen 5·10⁻⁹), the exit direction
  10⁻⁹ and the optical path from the lineage 10⁻⁸, at h = 1; on a circle's
  curved exit the point 10⁻⁶ (seen 4·10⁻⁸), the direction 10⁻⁸ and the
  optical path 10⁻⁷. The error falls as h⁴. Absorption acts along the whole path, the
  step cut short at the exit included.

**Not covered.** A ray born inside a GRIN glass (its first step is
upstream's straight one); a ray that leaves one of two overlapping GRIN
glasses into the other (it continues from the chord); a ray whose step
leaves and re-enters the glass (a concave corner); `CurveGrinGlass` and
`ParamGrinGlass` (not translated); drawing.

**Checked by.** `test_grin_glass.py`; the conformance tool for Euler.
