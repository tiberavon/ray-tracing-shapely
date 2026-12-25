---
id: C-IMG-54
title: A lens's design steps on its record - parts joined with their surfaces kept and the image at the paraxial focus, a thin lens thickened with its focal length held and each edge met, three edits (remove a singlet, move the stop, set a conic) that change only what they name, and a lens made surface by surface from rules (C, A, M), each surface keeping its rule's zero sums when scaled
parties:
  provides: imaging_algebra (optical_elements/imaging/steps.py: join, thicken, refocus, remove_element, move_stop, set_conic, chain, RULES, glasses, numbers, indexed, semi_diameters); blocks (blocks/types.py: the type lens_part)
  relies:   C-IMG-46's record; C-IMG-50's bricks as parts; bricks.first_order for the focal length, back focal distance and Petzval sum; seidel_table_of for the paraxial heights; an index for each medium (own_index for a model glass, else one given)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/steps.py); blocks (ray_tracing_shapely/blocks/types.py: LENS_PART)
port: P-LENS-PRESCRIPTION
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_join_keeps_each_part_and_focuses_the_image; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_thicken_holds_the_focal_length_and_meets_each_edge; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_the_record_edits_change_only_what_they_name; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_a_part_may_be_a_brick_or_a_record_and_the_wire_type_takes_both; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_a_chain_gives_each_surface_its_rule_and_the_focal_length_asked
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_join_refuses_spaces_that_do_not_match_and_a_stop_off_the_lens; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_thicken_refuses_a_mirror; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_a_cemented_element_is_not_removed; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_a_model_glass_needs_no_index_and_a_catalogue_glass_does; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_steps.py::test_a_chain_refuses_a_rule_it_cannot_make
tracked_by: null
conflicts_with: null
refines: C-IMG-46
rationale: KC9
since: 0.7
---

# C-IMG-54 — The design steps on the record

**Assumptions.** Paraxial optics at one wavelength: each medium is given an index by `n_of` (a model glass's or an
index's own n by default; a catalogue glass's from the bridge's catalogue). Refracting surfaces for `thicken`.

**Guarantees.**
- `join(parts, spaces, ...)`: the parts' surfaces in order, each exactly as given (a brick's or a record's), one
  space after each part but the last; the stop where asked, else the first part's own, else surface 1; the last
  thickness is the paraxial back focal distance.
- `thicken(lens, min_center, min_edge, min_air)`: each glass at least `min_center` at its centre and
  `min_edge` at the smaller face's semi-diameter; each air space kept, or widened to `min_air` at the centre and
  the rim; the focal length the thin lens's to 10^-9 (the last refracting surface's curvature solved); the image
  refocused.
- `remove_element`: a singlet out, the air before, its glass and the air after one space, the stop kept on its
  surface, the image refocused. `move_stop` moves no surface. `set_conic` keeps the vertex curvature, so the
  paraxial focus does not move.
- `chain(rules, ...)`: the stop first (a plane), then each surface by its rule from the paraxial rays reaching it:
  C (centre where the chief ray crosses the axis: S_II = S_III = S_V = 0), A (aplanatic: S_I = S_II = S_III = 0),
  M (concentric about the marginal ray's focus: S_I = S_II = 0), a plane or a radius; then every radius and
  thickness scaled by one factor to the focal length asked, the pupil kept, each surface keeping its rule; the image
  at the paraxial focus.
- The wire type `lens_part` takes a lens brick or a lens record, and a wire of either.

**On violation.** A chain's C surface where the chief ray crosses the axis, an A or M surface where the marginal
ray does, an A surface between media of one index, an unknown rule, or a chain whose focal length has the other
sign raise `StepError`. Not one space per gap, a stop outside the lens, a mirror or paraxial surface to thicken, a
surface too steep for its semi-diameter, a focal length the last surface cannot restore, a cemented element or one
carrying the stop to remove, a conic on a plane, or a catalogue glass with no index given raise `StepError`.
