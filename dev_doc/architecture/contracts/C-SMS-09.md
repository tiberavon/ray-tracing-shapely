---
id: C-SMS-09
title: A lens cut in two across an air gap keeps every ray's optical path - the gap's two new faces, solved between the kept outer faces' eikonals, satisfy their optical paths and Snell's law to the solver's tolerance
parties:
  provides: nonimaging_design (sms_split.split_lens, SplitLens, sms_adjust.Front.eikonal)
  relies:   manufacturability (a thick part moulded as two thinner ones, costed as a module by analysis.thinning.split_assembly_cost)
binds: nonimaging_design (sms_split.py, sms_adjust.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_split.py::test_the_new_faces_keep_every_rays_optical_path; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_split.py::test_symmetric_fronts_give_a_symmetric_gap; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_split.py::test_the_new_faces_end_inside_the_lens; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_split.py::test_the_parts_are_glasses; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_split.py::test_refusals
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_split.py::test_the_new_faces_keep_every_rays_optical_path
tracked_by: null
conflicts_with: null
refines: C-SMS-06
rationale: KD5
since: 0.4
---

# C-SMS-09 — A lens split across an air gap, its new faces re-solved

**Assumptions.** A one-piece RR lens (`adjust_path_lengths`, `C-SMS-06`)
with its fronts w1, w2, R1, R2 (points or flat wavefronts outside the
glass) and its index. A seed inside the lens, a point of the upper
part's new face N1, where N1 is normal to the lens's axis (from the middle
of the bottom face's ends to the middle of the top's);
the gap's width along w2's ray there; the gap's index (air).

**Guarantees.**
- **The fronts.** The input fronts in the glass are w1 and w2 refracted at
  the kept top face, the output fronts R1 and R2 traced back through the
  kept bottom face: each the eikonal of its front after the face
  (`RefractedEikonal`, carried by `Front.eikonal` on either side).
- **The faces.** N1 and N2 are the RR chain of the gap (index 1 between two
  glass media) at the adjusted path lengths (`C-SMS-06`). They stay inside
  the lens: a gap front is not evaluated outside the one-piece lens's
  outline, so a step that would leave the glass has no solution and the
  chain ends there.
- **Every ray's path.** Each ray of the chain, from its input front through
  N1, across the gap and through N2 to its output front, has the optical
  path it was solved for (S_A or S_B), and obeys Snell's law at both new
  faces (|n_in sin θ_in − n_out sin θ_out|): within 1e-12 on a slab
  between point fronts (`SplitLens.residuals`).
- **Symmetric fronts** give a symmetric gap: S_B = S_A, N1 and N2 their own
  mirror images.
- **The parts:** the upper part is the top face and N1, the lower N2 and
  the bottom face, each built as a glass (`AdjustedChain.glass`).
- **Refused:** a gap that is not positive; a seed outside the lens; outer fronts that are not points or planes; no
  adjustment in reach (`PathAdjustError`'s reason).

**Not covered.** The faces cover what the gap's chain reaches from the
seed inside the lens, not necessarily the whole aperture: the parts' rims join the outer
faces' ends to the new faces' ends, and light outside the chain's reach is
not designed for. How the assembly traces against the one-piece lens and a
flat cut, and what it costs as a module, is shown on a real lens in the
split assembly notebook, not guaranteed here.

**Checked by.** `test_sms_split.py`.
