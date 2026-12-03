---
id: C-FIELD-06
title: The etendue's sensitivity to a rigid motion equals finite differences of the strings, its first derivative is zero for a decenter of a symmetric layout, and a design with no margin loses light linearly where one with margin does not
parties:
  provides: analysis_field (etendue.etendue_sensitivity, etendue.Motion, etendue.etendue_margin)
  relies:   a tolerance analysis that reads how the collected light moves with a misalignment, and which order it moves at
binds: analysis_field (etendue.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_sensitivity.py::test_the_closed_form_equals_finite_differences_of_the_strings; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_sensitivity.py::test_the_proposals_example_loses_at_second_order; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_sensitivity.py::test_matched_to_its_acceptance_a_cpc_loses_linearly_with_margin_it_does_not
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_sensitivity.py::test_matched_to_its_acceptance_a_cpc_loses_linearly_with_margin_it_does_not
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-FIELD-06 — How the collected light moves with a misalignment

**Assumptions.** A Lambertian source segment and a target segment that
`etendue_strings` accepts (the target in front, neither straddling the
other's line). A rigid motion of one of them: a translation and a turn per
unit of a parameter t (`Motion`).

**Guarantees.**
- **The derivatives are the strings'.** `etendue_sensitivity` gives U, dU/dt
  and d²U/dt² in closed form, from each string's L′ = û·r′ and
  L″ = (|r′|² − (û·r′)²)/L + û·r″. They equal central finite differences of
  `etendue_strings` (relative 1e-5 and 1e-4) for a decenter, a tilt about any
  centre, and a focus shift.
- **Stationary at the centre.** For a layout symmetric about a line, a
  decenter across it has dU = 0 exactly, and `order` reads 2. The proposal's
  example is a source of width 1 under an aperture of width 4 at distance 5:
  U(δ) − U(0) = −0.0326·δ², the coefficient constant to 5e-4 from δ = 0.01 to
  0.1.
- **The margin decides the order of the loss.** `etendue_margin` gives
  U_accepted / U_source − 1, in 2D and 3D. A margin of 0 is first order: a CPC
  fed 2D Lambertian light filling its acceptance ±θ exactly, tilted by φ, loses
  (sin θ − sin(θ − φ)) / (2 sin θ) of it, traced. A margin above 0 is second
  order: the same CPC fed light 3° narrower loses nothing for φ up to 2°.

**Not promised.** The sensitivity with obstacles in the way: the derivatives
are of the plain strings. With obstacles, the windows move with the motion
and are not differentiated here.

**Checked by.** `test_etendue_sensitivity.py`: five motions against finite
differences, the proposal's example, and the CPC traced at margin 0 and at 3°
of margin for three tilts.
