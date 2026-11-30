---
id: C-SYM-02
title: A symmetric sculpt edit keeps every constraint its base declares; a declared break is kept in the edit list and reported broken with its residual; an edit saved without the flag means what it meant
parties:
  provides: analysis_flux_tubes (sculpted_glass.SculptedGlass, first_order.partner_of, first_order.predict_pair)
  relies:   the export to a solid of revolution (C-SYM-03), the builder's sculpt mode and the sculpting tools, every scene file holding a sculpted glass
binds: analysis_flux_tubes (sculpted_glass.py, first_order.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_a_symmetric_edit_keeps_every_constraint; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_a_declared_break_is_kept_and_reported_and_refuses_the_revolve; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_an_edit_without_the_key_moves_one_point_as_it_always_did; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_a_point_on_the_line_moves_once_and_may_not_turn; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_first_order.py::test_a_symmetric_pair_moved_is_the_sum_of_its_moves_to_first_order
witness: src-python/ray_tracing_shapely_optiland/tests/test_symmetric_sculpt_revolves.py::test_a_symmetrically_sculpted_lens_is_built_as_a_solid_of_revolution
tracked_by: null
conflicts_with: null
refines: C-SCULPT-03
rationale: KD8
since: 0.4
---

# C-SYM-02 — A symmetric edit keeps the symmetry; a break is declared

**Assumptions.** A `SculptedGlass` whose base declares its symmetry
(`RRLens.symmetry`). An edit is `{edge, index, kind, delta}`, with an optional
`symmetric` key that is true or false.

**Guarantees.**
- **`"symmetric": true` moves the point and its mirror partner.**
  - The partner of point i is point m − 1 − i on an RR surface.
  - A `position` edit gives the partner the same push along its outward
    normal. A `normal` edit gives it the opposite turn: a mirror image runs
    the outline the other way.
  - Every constraint the base declares then holds to round-off: 57 on
    Example 9.1, distances below 1e-12, angles below 1e-9 degrees.
- **A point on the mirror line is its own partner.** It moves along its
  normal once. A turn of its tangent is refused, because it would break its
  normal along the line.
- **`"symmetric": false` is a declared break.** The point moves alone, and
  the edit list keeps the flag. The report shows the break as `broken` with
  its residual (the edit's delta), and a revolve export is refused naming it
  (`C-SYM-03`).
- **No key means what it always meant.** An edit without the key moves the
  point alone, as edit lists saved before symmetric edits did, and is
  written back without the key.
- **The first order of a pair.** `first_order.handles` gives each handle its
  partner's id where the glass declares its symmetry, and `partner_of`
  finds the partner. `predict_pair` predicts a symmetric move as the sum of
  the two moves. Against a re-trace its residual is second order in the
  move, for a push and for a turn.

**Checked by.** `test_symmetry.py`: symmetric edits on both surfaces, a
declared break, an edit without the key, the on-the-line rule.
`test_first_order.py`: a pair against a re-trace. Witness: the bridge builds
a symmetrically sculpted lens as a solid of revolution.
