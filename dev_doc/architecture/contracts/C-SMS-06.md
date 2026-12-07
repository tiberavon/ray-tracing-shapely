---
id: C-SMS-06
title: The SMS optical path length adjustment finds the S_B at which the curve through an RR chain's top points has the SMS normal at the seed; adjusted, the chain is smooth and the lens it makes takes its fronts to their targets
parties:
  provides: nonimaging_design (sms_adjust.adjust_path_lengths, sms_adjust.Front, AdjustedChain)
  relies:   an asymmetric SMS design (a tilted beam, a source or receiver off the optic's axis) read by its trace (KD5)
binds: nonimaging_design (sms_adjust.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_adjust.py::test_symmetric_fronts_need_no_adjustment; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_adjust.py::test_a_tilted_beam_undulates_until_adjusted; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_adjust.py::test_traced_the_adjusted_lens_takes_the_tilted_edge_beams_to_the_receivers_edges; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_adjust.py::test_a_finite_source_off_the_axis_is_adjusted_alike_and_no_root_in_reach_is_refused
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_adjust.py::test_traced_the_adjusted_lens_takes_the_tilted_edge_beams_to_the_receivers_edges
tracked_by: null
conflicts_with: null
refines: C-SMS-01
rationale: KD5
since: 0.4
---

# C-SMS-06 — The optical path length adjustment

**Assumptions.** An RR lens of index n2 between two input fronts w1, w2 and
two output fronts R1, R2 (each a point or a flat wavefront), w2's light to
R1 with the optical path S_A and w1's to R2 with S_B (Chaves §9.8). A seed
P0 on the top surface with its normal, and the glass thickness along w2's
ray there, which sets S_A.

**Guarantees.**
- **The chain.** From P0, the SMS step (`C-SMS-01`) gives the P chain (w2's
  ray to R1, then R2's ray back to w1, …) and the Q chain (w1's ray to R2,
  then R1's back to w2, …). Each ends at the first step that grows (past
  the rim, where its steps shrink), or that has no solution.
- **The adjustment.** S_B is the root of beta, the angle at P0 between the
  SMS normal and the normal of the curve through the top points alone
  (each point's curve: the exact quartic through it and its four nearest
  neighbours). It is bracketed around the guess (w1's ray run the same
  thickness) and bisected to 1e-12. A beta under 1e-12 rad at the guess
  (`BETA_ZERO`) is zero: the guess is kept.
- **Symmetric fronts:** S_B = S_A exactly, beta zero, and the chain its own
  mirror image.
- **A tilted beam** (±5° about a tilt of 1°, 3° or 6°): at S_B = S_A the SMS
  normals stray from the curve through the points by more than 10° (Fig.
  9.72b–9.73). Adjusted, beta is under 1e-8°, every normal is within 1° of
  the curve (Fig. 9.74), and S_B − S_A is −|R1R2| sin(tilt) within 2e-4.
- **Traced.** The adjusted lens (`AdjustedChain.glass`: splines through
  the chain's points and normals) puts both tilted edge beams on the
  receiver's edges within 0.01, as the symmetric design does its own. The
  symmetric lens under the tilted beam misses them by more than 0.3.
- **Refused:** no change of sign of beta within the search, with the
  guess's beta and the range searched.

**Checked by.** `test_sms_adjust.py`.
