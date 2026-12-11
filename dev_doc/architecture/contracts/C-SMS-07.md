---
id: C-SMS-07
title: A thin-edge RR lens starts both surfaces at an edge on curve e, with the wedge that sends the four edge rays there; it carries the same étendue in and out, and traced it takes each edge front to its target
parties:
  provides: nonimaging_design (thin_edge.design_thin_edge_lens, thin_edge.edge_point, thin_edge.edge_normals, thin_edge.aperture_etendues, thin_edge.design_intensity_lens, sms_adjust.Front.wavefront)
  relies:   a lens design read by its trace (KD5); the comparison of a thick-rim lens's étendue in and out
binds: nonimaging_design (thin_edge.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thin_edge.py::test_the_edge_is_on_the_ellipse_and_the_etendue_is_the_same_both_ways; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thin_edge.py::test_traced_each_beam_lands_on_a_receiver_edge; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thin_edge.py::test_a_finite_emitters_edges_are_imaged_on_the_receivers; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thin_edge.py::test_the_chain_carried_past_the_axis_is_its_own_mirror_image; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thin_edge.py::test_a_thick_rim_lens_differs_in_and_out_less_toward_the_rim; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thin_edge.py::test_an_output_wavefront_given_as_a_curve; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thin_edge.py::test_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thin_edge.py::test_a_thin_edge_lens_for_a_prescribed_intensity
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thin_edge.py::test_traced_each_beam_lands_on_a_receiver_edge
tracked_by: null
conflicts_with: null
refines: C-SMS-01
rationale: KD5
since: 0.4
---

# C-SMS-07 — SMS with a thin edge

**Assumptions.** An RR lens of index n between two input fronts w1, w2
(w1's light to R2, w2's to R1) and two output fronts R1, R2, each a point
or a flat wavefront (an output may also be any SMS target,
`Front.wavefront`). The layout is its own mirror image about a vertical
axis, and the lens is built as its own mirror image (Chaves §9.3).

**Guarantees.**
- **The edge.** X, the right edge, is on curve e: the straight paths
  w2 → X → R1 and w1 → X → R2 are equal (eq. 9.19), so the mirrored lens
  closes. For flat inputs at ±θ and point receivers f apart, e is the
  ellipse of eq. 9.29: the edge's height agrees with it to 1e-12. An edge
  given off curve e (relative S_A − S_B over 1e-6) is refused.
- **The wedge.** The normals at X are those of a thin prism that sends R1's
  ray to w2 and w1's to R2 (Fig. 9.23a): the miss of the fourth ray is
  under 1e-12. Of the roots, the wedge that opens inward is taken.
- **The étendue.** Hottel's strings across XY are the same from the inputs
  and to the outputs (eq. 9.20), to 1e-12; for flat inputs they are
  2|XY| sin θ.
- **The chains.** From X1 at delta on the bottom face, the skinning stretch
  X1X3 seeds one chain per point, each run inward to the axis on the pair
  of rays that runs inward. Carried past the axis, the chain lies on its own
  mirror image, within the straight line between neighbouring points (2e-5).
- **Traced.** The lens with flat inputs puts every ray of each edge beam on
  its receiver edge within 1e-6; a finite emitter's edge fans within 1e-3.
- **A thick-rim lens** (grown from its middle): the étendue from the inputs
  to its top aperture exceeds that from its bottom aperture to the outputs,
  by less at each step its chains take toward the rim (Fig. 9.20): from 0.92
  at one step to under 2e-3 at eight.

- **A lens for a prescribed intensity** (Chaves Fig. 10.11,
  `design_intensity_lens`): the outputs are a symmetric (x, θ) region's
  wavefronts, sampled on the aperture line (above it the region's rays
  converge, and a front sampled past their caustic folds); the inputs are a
  Lambertian emitter's edges, E1's light to w2 and E2's to w1. Curve e at
  the aperture's edge fixes the emitter's width, and the wedge there takes
  the vertical stretch's ends as its output directions. The chains reach
  the axis. Traced, for I = cos³ θ over ±25°: inside ±23° the intensity,
  averaged over ±θ and normalised over those bins, is the prescribed one
  within 6% per 3° bin, and under 1e-3 of the light leaves beyond 27°.

**Not covered.** A lens whose fronts are not mirror images (it would not
close at its other edge).

**Checked by.** `test_thin_edge.py`. The prescribed intensity's trace is
asserted in the notebook `31_sms_wavefronts_prescribed_output_example` (section 9).
