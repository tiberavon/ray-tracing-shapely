---
id: C-SMS-08
title: The RXI's iterative calculation and its direct one find one optic - the direct RXI is a fixed point of the book's bottom-from-top step, and a perturbed top iterates back to it within 1e-3
parties:
  provides: nonimaging_design (rxi_iterative.bottom_from_top, rxi_iterative.top_from_bottom, rxi_iterative.iterate_rxi)
  relies:   nonimaging_design (rxi_direct.RXIOpticDirect), whose design it cross-checks
binds: nonimaging_design (rxi_iterative.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rxi_iterative.py::test_the_direct_rxi_is_a_fixed_point_of_the_books_bottom_step; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rxi_iterative.py::test_a_perturbed_top_iterates_back_to_the_direct_rxi
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rxi_iterative.py::test_a_perturbed_top_iterates_back_to_the_direct_rxi
tracked_by: null
conflicts_with: null
refines: C-SMS-01
rationale: KD5
since: 0.4
---

# C-SMS-08 — The iterative RXI against the direct one

**Assumptions.** An `RXIOpticDirect` (Chaves §9.7): its rim seed (A, C and
the straight top AC; the oval DE of the bottom), its cavity's wavefronts w3
and w4, its bundles (w1 along v1 to R2 with S14, w2 along v2 to R1 with
S23). The iteration (Chaves §9.6) runs on that boundary.

**Guarantees.**
- **The bottom from the top** (eq. 9.41–9.42). For a top point, w1's ray
  refracted there, its bottom point is the root in sigma of the foot of
  `coptsl`'s point on the line through the top point. The direct method
  never computes this. Applied to the direct RXI's top, it lands on the
  direct bottom within 1e-4 (3.1e-5 measured) at every top point from C to
  where w1's rays stop meeting the bottom.
- **The iteration.** Bottom from top, top from bottom (w2's ray refracted by
  the current top, reflected at the bottom point, to R1 at S23), repeated.
  From the direct top perturbed by 0.01 along its normals, it converges
  (the change falls under 1e-9) to a top and a bottom within 1e-3 of the
  direct ones over the direct design's extent (3.6e-4 and 5.4e-4 measured).

**Not covered.** The book's §9.6 example (its own starting top over a
receiver immersed in the glass) is another optic and is not built. The
iteration does not move the rim seed or the cavity.

**Checked by.** `test_rxi_iterative.py`.
