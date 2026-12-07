---
id: C-BRIDGE-20
title: A B-spline height field traces in Optiland exactly, its hit and normal differentiable in the control heights, trimmed to an outline if given; a free-form plate closes it (and a second one below it) into a solid, and two trimmed to one outline make a lens
parties:
  provides: optiland_scene_bridge (geometry.BSplineSurfaceGeometry, freeform.FreeformPlateSolid, freeform.FreeformLensSolid)
  relies:   a free-form 3D design traced non-sequentially, and an optimiser moving its control heights through Optiland's TorchBackend
binds: optiland_scene_bridge (geometry.py, freeform.py)
port: P-NSQ-SCENE
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_freeform_surface.py::test_c_bridge_20_a_paraboloid_plate_traces_as_with_optilands_conic
witness: src-python/ray_tracing_shapely_optiland/tests/test_freeform_surface.py::test_c_bridge_20_the_3d_renderer_draws_the_top_as_a_grid_at_its_heights; src-python/ray_tracing_shapely_optiland/tests/test_freeform_surface.py::test_c_bridge_20_hits_and_normals_on_a_paraboloid_are_the_closed_forms; src-python/ray_tracing_shapely_optiland/tests/test_freeform_surface.py::test_c_bridge_20_the_bridges_evaluator_is_the_librarys; src-python/ray_tracing_shapely_optiland/tests/test_freeform_surface.py::test_c_bridge_20_the_hit_and_normal_are_differentiable_at_the_geometry; src-python/ray_tracing_shapely_optiland/tests/test_freeform_surface.py::test_c_bridge_20_a_traces_spatial_loss_is_differentiable_in_a_control_height; src-python/ray_tracing_shapely_optiland/tests/test_freeform_surface.py::test_c_bridge_20_the_plate_is_closed_and_refuses_a_bottom_above_its_top; src-python/ray_tracing_shapely_optiland/tests/test_separable_kohler_3d.py::test_c_bridge_20_a_plate_with_a_bspline_bottom_is_closed_and_a_bad_bottom_is_refused; src-python/ray_tracing_shapely_optiland/tests/test_sms3d_thin_edge_3d.py::test_c_bridge_20_a_trimmed_face_is_met_at_its_first_root_inside_the_outline; src-python/ray_tracing_shapely_optiland/tests/test_sms3d_thin_edge_3d.py::test_c_bridge_20_a_lens_whose_top_is_below_its_bottom_is_refused; src-python/ray_tracing_shapely_optiland/tests/test_sms3d_seeded_3d.py::test_c_bridge_20_a_plates_bottom_need_only_lie_below_its_top_pointwise; src-python/ray_tracing_shapely_optiland/tests/test_xr_kohler_3d.py::test_c_bridge_20_a_folded_b_spline_traces_as_the_library_surface; src-python/ray_tracing_shapely_optiland/tests/test_sms3d_kohler_3d.py::test_c_bridge_20_a_b_spline_with_a_jump_traces_as_the_library_surface
tracked_by: null
conflicts_with: null
refines: C-FREEFORM-01
rationale: KB7
since: 0.4
---

# C-BRIDGE-20 — A B-spline height field in Optiland, differentiable

**Assumptions.** A surface dict of `C-FREEFORM-01`; for gradients, its
control heights given as a torch tensor and the trace on Optiland's
TorchBackend at float64.

**Guarantees.**
- **The same surface.** The bridge's own evaluator equals the library's to
  1e-12, values and derivatives up to the second, on repeated knots too,
  and across a fold (a knot of multiplicity p: the XR Köhler's faces,
  `C-K3D-02`) or a jump (multiplicity p + 1: the SMS 3D Köhler's
  lenticulations, `C-K3D-03`). A jump's wall is not a face: what a ray
  meeting it does is not guaranteed.
  Both evaluate only the (p + 1)(q + 1) control heights that act at a point
  (The NURBS Book's A2.2, derivatives by the degree recurrence), so a grid
  of a few hundred heights a side costs a ray what a small one does.
- **The nearest hit, exactly.** The ray's stretch through the box of the
  domain and the heights' range (the surface lies in it) is sampled at 16
  points plus 4 per knot span its trace on (x, y) crosses there, in x and in
  y (rays grouped by that count, rounded up to a power of two); the first
  sign change of
  f(t) = o_z + t d_z − S(o_x + t d_x, o_y + t d_y) is bisected 64 times. On a
  paraboloid (exact at degree 2) the hit is the closed form's and the normal
  (−S_x, −S_y, 1)/|·| the paraboloid's, to 1e-12. A ray meeting the surface
  outside the domain does not hit it.
- **Trimmed.** With `trim` (a simple polygon inside the rectangle) the face
  is the surface over the polygon only: the hit is the first root whose
  (x, y) is inside it or on its outline, roots outside passed over and the
  search carried on beyond them (up to 8), as a brute-force search over
  40 000 samples a ray finds; the box sampled is the polygon's bounds.
- **Gradients.** One Newton step in Optiland's backend follows the bisected
  root, f(t0) carrying the graph through the heights and, to first order,
  through the ray's origin and direction; the normal likewise through the
  second derivatives. The hit's and normal's gradients in the control heights
  and in the origins equal central differences to 1e-6. Through a
  TorchBackend trace, a spatial loss's gradient in a control height equals
  central differences with common random numbers within 5 % (Optiland's
  criterion for its own lens radius).
- **The plate.** `FreeformPlateSolid`: the surface as `TOP` over its
  rectangle, a `BOTTOM` flat below every control height or a second surface
  dict over the same rectangle, below the top at every point of a 65 × 65
  grid over it (a lenslet array on both faces; a lens whose rim is higher
  than its centre's bottom), four flat sides (`SIDE_X-` ... ) whose
  top and bottom edges follow the surfaces' edge curves at `edge_samples`
  points per knot span; every face refracting, n_geom into the glass;
  placed by `cs`, names prefixed by `name_prefix`; ``coating`` on every face
  in place of the Fresnel split (`SimpleCoating(1.0, 0.0)`: no reflection
  but total internal, the 2D `partial_reflect=False`). A paraboloid
  plate traces as the same plate with Optiland's own k = −1 conic as its top,
  event for event (positions and directions within 1e-12), at the origin and
  placed.
- **A mirror.** The geometry in Optiland's own `ReflectiveComponent` is a
  free-form mirror (the XR Köhler's primary, `C-K3D-02`); placed upside
  down (`cs` turned by π about x), a plate's top faces down (its
  secondary).
- **The lens.** `FreeformLensSolid`: two surface dicts as `TOP` and
  `BOTTOM`, both trimmed to one outline (a thin edge, where they meet), the
  top above the bottom inside it; no sides. Refracting, n_geom into the
  glass, placed and prefixed as the plate. A ray inside meets a face in any
  direction (`C-SMS3D-03`).

- **Drawn.** `FreeformPlateRenderer3D` draws the top as a 32 × 32 grid of quads
  on the surface at its live heights, placed, and the flat faces as built.

**Invariants.** A ray inside the plate meets a face in any direction, with
a flat bottom or a B-spline one. A flat bottom not below every control
height of the top, a B-spline bottom above it anywhere on the grid, a bottom surface over another rectangle, or a dict of another type,
raises `ValueError`; so does a trim off the rectangle or not a simple
polygon, and a lens whose top is not above its bottom inside its outline.

**Units and frames.** The surface's frame is the plate's: (x, y) the domain,
z the height, placed by `cs`.

**If the assumption is violated.** Silent at the margins, stated here: a ray
grazing the surface (two roots between neighbouring samples) passes it; the
sides follow the chord between their edge samples, and keep the dict's
heights while an optimiser moves the top's.

**Checked by.** `test_freeform_surface.py`, `test_separable_kohler_3d.py`,
`test_sms3d_thin_edge_3d.py`, `test_sms3d_seeded_3d.py`, `test_xr_kohler_3d.py`,
`test_sms3d_kohler_3d.py`.
