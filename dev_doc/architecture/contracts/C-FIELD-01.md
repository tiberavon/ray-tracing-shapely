---
id: C-FIELD-01
title: The vector flux of a Lambertian segment lies along the bisector of the edge rays, points away from the source, and has magnitude 2 n sin(theta)
parties:
  provides: analysis_field (vector_flux.LambertianSegments, vector_flux.vector_flux)
  relies:   the flow lines (vector_flux.flow_line), the potential (vector_flux.potential_G), and any mirror placed along them
binds: analysis_field (vector_flux.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vector_flux.py::test_on_the_axis_and_the_bisector; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vector_flux.py::test_components_equal_chaves_5_43; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vector_flux.py::test_divergence_is_zero; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vector_flux.py::test_potential_and_its_gradient
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vector_flux.py::test_a_flow_line_stays_on_its_hyperbola
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-FIELD-01 — J bisects the edge rays, away from the source, with |J| = 2 n sin θ

**Assumptions.** Straight Lambertian segments in one medium of index n, each
emitting to the left of its first end → second end, with a basic radiance L*
(default 1); no segment hides another as seen from the point (refused
otherwise).

**Guarantees.**
- **J** at a point is n Σ L*ₖ (sin b − sin a, cos a − cos b) over the intervals
  [a, b] of directions in which the segments' light reaches it (Chaves eq.
  5.20, 5.22). For a source F1F2 = (−d, 0)(d, 0) its components are those of
  eq. 5.43.
- The sign is the book's: below a segment on the x₁ axis that emits upward,
  **J** = (0, +2n sin θ) (eq. 5.23), pointing away from the source.
- For one segment of unit radiance, **J** lies along the bisector of the edge
  rays and |**J**| = 2n sin θ, 2θ their mutual angle (eq. 5.39); `half_angle_deg`
  returns θ.
- ∇·**J** = 0 away from the source (eq. 5.34), and **J** = 2(−∂G/∂x₂, ∂G/∂x₁)
  with G = (n/2)([P,F1] − [P,F2]) (eq. 5.33).

**Checked by.** `test_vector_flux.py`: the components against eq. 5.43 at
five points, for n = 1 and 1.5; the axis value and the bisector; the
divergence by central differences; the gradient of the closed-form G.
