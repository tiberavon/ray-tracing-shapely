---
id: C-IMG-07
title: With hard edges, the re-solve and the optimiser keep every element's and every air space's edge at its real rays' height as constraints, or name the surface whose rays a face cannot reach
parties:
  provides: imaging_measures, imaging_agentic (lens_design: seidel_resolve, optimise_rms, construct_two_doublets, design_two_doublets with edges="hard"; set_real_semi_diameters, cap_to_reach, least_edges; lens_blocks: two_doublet_lens, optimise_lens)
  relies:   Optiland's add_physical_constraints(mode="constraint") and its native damped least squares (dls), experimental in Optiland; C-IMG-05 (the 2D section that checks the result)
binds: imaging_measures (ray_tracing_shapely_optiland/lens_design.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_design.py::test_hard_edges_hold_where_soft_ones_give_way
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_blocks.py::test_the_construction_block_wires_the_groups_and_refuses
tracked_by: null
conflicts_with: null
refines: C-IMG-05
rationale: KD3
since: 0.6
---

# C-IMG-07 — Hard edges hold where the rays pass

**Assumptions.** Optiland measures a gap's edge at its surfaces'
semi-apertures, which it sets from the paraxial |y| + |ȳ| and does not
change during a solve. Real rays far from the stop stand higher. A
weighted edge term can be traded away by the solver.

**Guarantees.**
- `edges="hard"`: before each solve, every surface's semi-aperture is its
  highest real ray times 1.02 (`set_real_semi_diameters`; 21 field
  heights, the pupil's edges and centre, the lens's vignetting). Edges of
  at least `MIN_EDGE_GLASS` (1 mm) in glass and `MIN_EDGE_AIR` (0.1 mm)
  in air are hard constraints, solved by `dls`. While an edge does not
  hold at the rays' new heights, the solve runs again, at most
  `EDGE_ROUNDS` times.
- Where a gap's height is beyond a face's reach (above 0.999 |R|), the edge
  is held there and the surfaces are named (`beyond_reach`), never
  dropped.
- Each step's record carries the least edges at the end and the rounds.
  The report says which edges the lens was held to.
- `edges="soft"` (the default) keeps the weighted terms at Optiland's
  paraxial height, as before. It makes no promise that an edge holds.
- An `edges` value other than these is refused.

**Not covered.** The spot. A hard bound can cost it, and the cost is
reported in `45_p7_hard_edges`, not limited. Centre thicknesses beyond what
the layout fixes.

**Why silent.** A lens whose edge closed past its rays still traces in a
sequential trace, with a plausible spot. Only a solid trace, or the
shop, finds it.

**Checked by.** `test_lens_design.py`; the five lenses in the notebook
`45_p7_hard_edges`, each checked by the 2D section (`C-IMG-05`).
