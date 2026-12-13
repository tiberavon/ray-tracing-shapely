---
id: C-SYM-01
title: Every symmetry constraint a designed element declares holds on it as built, and the optical paths its construction takes as equal by symmetry are equal when traced
parties:
  provides: 'nonimaging_design (the designed elements'' symmetry(): RRLens, RXConcentrator, XRConcentrator, RXIOpticDirect, DomeOverMirror, DTIRCPrism, the flow-line mirrors CPC, Trumpet and CEC; build_angle_transformer''s returned symmetry)'
  relies:   the export to a solid of revolution (C-SYM-03), sculpting a symmetric glass, and whatever takes a shortcut only where symmetry holds
binds: nonimaging_design (symmetry.py, rr_lens.py, rx_concentrator.py, xr_concentrator.py, rxi_direct.py, dome_over_mirror.py, dtirc.py, angle_transformer.py, flowline/base.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_the_rr_lens_declares_its_symmetry_and_it_holds; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_elements.py::test_each_element_declares_its_symmetry_and_it_holds; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_elements.py::test_placed_and_turned_the_axis_follows; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_elements.py::test_a_nudged_vertex_reads_its_nudge; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_elements.py::test_the_angle_transformer_returns_its_symmetry; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_a_lens_off_the_origin_and_a_polyline_lens; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_edge_bundles.py::test_rays_through_designed_points_have_the_designs_s
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_inference_finds_what_the_lens_declares_and_on_its_profile_too
tracked_by: null
conflicts_with: null
refines: C-SYM-05
rationale: KC2
since: 0.4
---

# C-SYM-01 — What a designed element declares symmetric is symmetric

**Assumptions.** A designed element with a name, whose class defines
`symmetry()`: the `RRLens`, the `RXConcentrator`, the `XRConcentrator`, the
`RXIOpticDirect`, the `DomeOverMirror`, the `DTIRCPrism`, and the flow-line mirrors
(`CPC`, `Trumpet`, `CEC`). A `FlowLinePair` declares none: its field is the
caller's. The angle transformer is a set of plain mirrors, not one element:
`build_angle_transformer` returns the symmetry it makes, for the caller to
declare.

**Guarantees.**
- **What `RRLens.symmetry()` declares.** Its mirror line is `axis`, the
  vertical through `axis_x`. On each spline edge (N and X), Hermite point i
  and point m − 1 − i are mirror images; with an odd count, the middle point
  is on the axis with its normal along it. Each edge is its own mirror image,
  the rim vertices are pairs, and the outline is symmetric as a whole. A
  polyline lens pairs its vertices.
- **What the others declare, from their own construction.**
  - **Glasses built as two mirror halves** (`symmetry.mirrored_glass`):
    - the line is the perpendicular bisector of R1R2 for the RX, the XR and
      the RXI;
    - for the DTIRC and the RXI prism, it runs through `position` along the
      y-axis turned by `rotation`;
    - on each spline edge the construction mirrors, Hermite point i pairs
      with point m − 1 − i: the RX's R and X; the XR's R; the RXI's top, its
      bottom mirrors and its cavity;
    - an odd count puts the middle point on the axis, its normal along it (the
      RX and the XR do; the RR lens never does);
    - the vertices pair by the outline's own order (`symmetry.vertex_pairs`),
      so a vertex moved off its place keeps its pair and reads its move;
    - the outline is symmetric as a whole.
  - **The flow-line mirrors** (`symmetry.mirrored_pair`): the right mirror
    is the left one's image about the vertical through `position`, and the
    element is symmetric as a whole.
  - **The angle transformer:** mirror for mirror, flat to flat and arc
    segment k to segment k, about the y-axis.
- **Every one of these holds on the lens as built, to round-off.** For
  Chaves Example 9.1: 57 constraints, distances below 1e-12, angles below
  1e-9 degrees. This holds wherever the lens is placed.
- **The optical path the construction assigns by symmetry is the traced one.**
  The construction sets S for the second edge pair equal to the first
  (S_ER2 = S_RE1), with no computation. Traced through the built lens, rays
  from E1 to R2 and from E2 to R1 through its designed points both have the
  book's S to 1e-12.
- **Inference finds the same.** `infer_symmetry` on the same lens finds the
  same constraints, and on the lens rebuilt from its profile (no recipe, so
  nothing declared) the same point pairs.

**Checked by.** `test_symmetry.py`: the declaration and its report, a lens
off the origin, a polyline lens. `test_symmetry_elements.py`: each element on
its book example, below 1e-12 (RX 140 constraints, XR 51, RXI 81, RXI prism
11, DTIRC 22, CPC, trumpet and CEC 2 each); placed and turned; a nudged
vertex read; a sculpted RX; the angle transformer, its declaration what
inference finds. `test_edge_bundles.py`: the traced optical
paths. Witness: inference on the lens and on its profile.
