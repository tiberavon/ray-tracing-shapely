---
id: C-APL-01
title: The aplanatic marcher keeps rho = f sin(alpha) at every step, reproduces Example 11.1's f and listing, converges at its stated order, and the optics built from it keep the law on their own surfaces
parties:
  provides: nonimaging_design (aplanatic.magnification, aplanatic.march_aplanatic, aplanatic.AplanaticOptic, aplanatic.aplanatic_mirrors, aplanatic.trace_law)
  relies:   an aplanatic RX, RR, XR or XX built for a receiver of vanishing size; the base optic of a solar Köhler concentrator; the SMS optic's small-receiver limit
binds: nonimaging_design (aplanatic.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_aplanatic.py::test_example_11_1_f_and_the_books_listing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_aplanatic.py::test_the_books_step_is_first_order_and_the_corrected_one_second; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_aplanatic.py::test_each_kind_keeps_the_law_on_its_built_surfaces; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_aplanatic.py::test_traced_the_rx_focuses_on_r_and_its_acceptance_near_the_receivers_edges; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_aplanatic.py::test_where_the_march_ends_and_the_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_aplanatic.py::test_symmetry_placement_and_the_scene_file
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_aplanatic.py::test_example_11_1_f_and_the_books_listing
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-APL-01 — the aplanatic marcher and the optics it builds

**Assumptions.** Light comes straight down; the axis is the vertical through
the design point R; the first surface the light meets and the last before R
cross the axis at two other points, with their normals along it. The indices
(n1, n2, n3) before, between and after the surfaces say what each does
(n1 = n2: the first reflects; n2 = n3: the last). f = n3 R / (2 sin θ)
(Chaves eq. 11.16), for a receiver of size R in the index n3 and an
acceptance of ±θ.

**Guarantees.**
- **The law, by construction.** Every ray of the march enters at
  ρ = f sin α (eq. 11.15; f α for a round receiver, eq. 11.12) and is aimed
  at R at α: the first surface's point lies on the vertical at ρ to 1e-12.
- **Example 11.1** (an RX, n = 1.5, R = (0, 0), the top from (0, 2.5), the
  mirror from (0, −5), R = 1, θ = 6°): f = 7.17508; at the book's step of
  12° and its scheme (each point on the previous point's tangent), the
  points P1–P3, Q1–Q3 and the normals n1–n3, m1–m3 are the book's to every
  printed digit.
- **Its order.** The book's step is first order (the error at α = 30°
  halves with the step); the corrected step (each new point found again on
  the line through the previous one perpendicular to the two normals' mean,
  three times) is second order (it falls four times), within 3e-7 of its
  limit at 0.05°.
- **The built optics keep the law.** On the element's own surfaces (each a
  spline through the kept points with their normals), the vertical ray at ρ,
  deflected exactly at both curves (`trace_law`), passes R within 2e-6 and
  keeps ρ = f sin α to 2e-6 for the RR and the XR, 1e-8 for the RX (march
  at 0.05°, a point kept every 0.25°); the XX's two mirrors likewise.
  Traced in a scene (Fig. 11.29), the RX's light straight down crosses the
  receiver's level at R within 1e-6, and tilted by the acceptance's 6°
  within 0.035 of the receiver's edge, ±0.5.
- **Where it ends.** The march says why it stopped: the angle asked for, the
  surfaces about to cross, the last surface reaching the receiver's level,
  a deflection no surface makes (past the critical angle), or a normal
  turning over 20° in one step (a fold). An outline that would cross itself
  near the rim is refused, naming a smaller `alpha_max_deg`.
- **The elements.** The RX, the RR and the XR's lens are glasses whose
  surfaces are one spline edge each (labelled `R`/`X`, `N`/`X`, `R`; the
  RX's `X` reflecting), closed at the rim by the last ray's path or, for
  the XR, by a straight top at the receiver's level; the XR's primary and
  the XX's mirrors are `SplineMirror`s. Each declared mirror symmetry holds
  as built (`C-SYM-01`); each is a scene-file recipe and attaches to a scene
  axis.

**Not covered.** The Fresnel optics of §11.4 and the point emitter of
§11.5; an incoming direction other than straight down.
