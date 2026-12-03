---
id: C-BRIDGE-17
title: An element placed on a scene axis's datum frame with every offset zero is where scene_placement puts its profile; its six offsets have the section's signs; moving the datum moves every element on it
parties:
  provides: optiland_scene_bridge (datum.datum_cs, datum.place, datum.offsets_of, datum.relink)
  relies:   an assembly exported about one scene axis (profile_export.export_assembly, C-SYM-03); a 3D tolerance sweep that moves elements by numbers
binds: optiland_scene_bridge (datum.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_datum.py::test_zero_offsets_put_each_element_where_scene_placement_does; src-python/ray_tracing_shapely_optiland/tests/test_datum.py::test_the_offsets_have_the_section_signs_and_read_back; src-python/ray_tracing_shapely_optiland/tests/test_datum.py::test_moving_the_datum_moves_every_element; src-python/ray_tracing_shapely_optiland/tests/test_datum.py::test_a_saved_scene_comes_back_with_copies_of_the_datum_and_relink_shares_it_again
witness: src-python/ray_tracing_shapely_optiland/tests/test_datum.py::test_moving_the_datum_moves_every_element
tracked_by: null
conflicts_with: null
refines: C-BRIDGE-06
rationale: KD5
since: 0.4
---

# C-BRIDGE-17 — One datum per axis, the elements placed on it

**Assumptions.** A scene axis, `{"point", "direction"}` in the section, and
profiles revolved about it (`export_assembly`).

**Guarantees.**
- **Zero offsets change nothing.** `place(datum_cs(axis))` is the frame
  `scene_placement` gives a profile revolved about that axis, to 1e-12, for
  every element of the assembly.
- **The offsets have the section's signs.**
  - An in-plane decenter is positive on the right of the axis, as in 2D.
  - An out-of-plane decenter is along world +y.
  - `along` follows the axis.
  - An in-plane tilt is counter-clockwise in the section; an out-of-plane tilt
    is about the section's left side; the roll is about the axis. All three
    turn about `pivot_along`.
  - `offsets_of` reads the decenter and `along` back to 1e-12. The tilt from
    the axis reads back as the combined angle.
- **The datum carries them.** Every element is placed with the datum as its
  `reference_cs`. Moving the datum moves every element by the same amount,
  to 1e-12, with no rebuild.
- **A save does not lose it, once relinked.** Optiland's serialization copies
  a shared datum per component (`KW-OPTILAND-10`). `relink` makes the
  components share the datum again and reports how many.

**Checked by.** `test_datum.py`.
