---
id: C-IMG-50
title: A lens brick is a fragment with a stated property, checked when it is made by a route the brick does not use, and carried on a wire only when every check holds
parties:
  provides: imaging_algebra (optical_elements/imaging/bricks.py: brick, BRICKS, brick_catalogue, Brick, BrickCheck, Beam, fragment_terms, lens_terms, first_order); blocks (blocks/lens_bricks.py: the brick block; blocks/types.py: the type lens_brick)
  relies:   C-IMG-46's record for the fragment and the lens; seidel_tables' paraxial_surfaces and seidel_table_of and pupils.seidel_terms for the checks; the constructions each brick is made by (structural, chromatic, thin_doublet, two_group, triplet, mirrors)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/bricks.py); blocks (ray_tracing_shapely/blocks/lens_bricks.py, ray_tracing_shapely/blocks/types.py: LENS_BRICK)
port: P-LENS-BRICK
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_every_kind_is_made_and_holds_its_checks; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_the_block_returns_the_brick_its_lens_and_its_checks
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_bricks.py::test_a_check_fails_when_the_rule_that_gives_it_is_broken
tracked_by: null
conflicts_with: null
refines: null
rationale: KC9
since: 0.7
---

# C-IMG-50 — A brick states its property and is checked when made

**Assumptions.** Model glasses (n_d and V_d): a brick does not choose a catalogue glass. Third order: the properties
are those of the Seidel sums and the paraxial rays, unless a contract below says more.

**Guarantees.**
- `brick(kind, **arguments)` makes every kind `BRICKS` lists, and `brick_catalogue()` lists each kind's
  arguments, the property it guarantees and its source.
- Each brick carries its property in words (`guarantees`) and its checks (`checks`): each a quantity, its value,
  its target and a tolerance of 10^-9 of its scale (the largest Seidel term of any surface for a sum that must
  vanish, the target for a number to meet).
- The checks are made by the paraxial trace and the per-surface Seidel sums (`fragment_terms` in the brick's beam,
  `lens_terms` by `seidel_table_of` on its lens, `first_order`), never by the formula that made the surfaces.
- A surface rule carries the beam it was made for and no lens; every other brick carries its lens.
- The JSON form is made again from its kind and arguments when read; a form whose surfaces differ is refused.
- The block passes a brick on only when every check holds.

**Invariants.** A brick is never changed after it is made: joining, choosing glass or thickening makes new ones.

**On violation.** An unknown kind or argument, a glass that is not a model glass, or numbers that make no such brick
raise `BrickError` with the reason (the block's `BlockTypeError`); a check that fails is refused by the block.
