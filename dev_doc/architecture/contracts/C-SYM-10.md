---
id: C-SYM-10
title: An element attached to a scene axis follows it rigidly; its offsets and residuals do not change when the axis moves or turns
parties:
  provides: nonimaging_design (symmetry.attach, symmetry.set_axis, symmetry.set_attachment; placement.Placement)
  relies:   a tolerance sweep that changes offsets and not geometry; the builder's axis drag; the assembly's revolve export
binds: nonimaging_design (symmetry.py, placement.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_attach.py::test_moving_or_turning_the_axis_moves_every_attached_element_rigidly; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_attach.py::test_attached_offsets_read_back_as_the_decenter_and_tilt; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_attach.py::test_every_declaring_element_moved_and_turned_still_holds_its_symmetry
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_attach.py::test_the_builder_attaches_drags_the_offsets_carries_and_undoes
tracked_by: null
conflicts_with: null
refines: C-SYM-09
rationale: KD5
since: 0.4
---

# C-SYM-10 — Attached to an axis, an element is placed by it

**Assumptions.** A scene axis, and a designed element that declares its own
mirror line and can be moved and turned (every element that declares its
symmetry can).

**Guarantees.**
- **Attached, it reads its offsets.** `attach(scene, element, axis, along,
  decenter, tilt_deg)` moves and turns the element rigidly. Its own line then
  lies on the axis, turned by the tilt, with its centre `along` the axis from
  the axis's point and off it by `decenter`. Its `Coaxial` decenter and tilt
  (`C-SYM-09`) then equal the offsets given: zero for zero. `set_attachment`
  changes them, and they read back the same.
- **The axis carries it.** Moving or turning the axis (`set_axis`, the
  builder's drag) moves every element attached to it. Their offsets, their
  residuals (the element's own symmetry, still holding) and the distances
  between them are unchanged, to round-off.
- **A move keeps the element's own symmetry.** A designed element moved, turned
  or scaled, attached or not, records the step in its placement. The lines it
  declares are placed with it, so its own constraints hold as they did when it
  was built (`KW-SYM-02`, closed).
- **Detached, it stays.** Detaching, or removing the axis, leaves the element
  where it is.

**Checked by.** `test_symmetry_attach.py`: every element that declares its
symmetry, moved and turned; an RR lens attached with offsets read back; an RR
lens and a CPC on one axis, moved by (1.5, −0.5) and turned by 25° about the
origin, their offsets equal to 1e-9. Witness: the builder attaches, a drag
changes the offsets, the axis moved carries the element, and undo restores it.
