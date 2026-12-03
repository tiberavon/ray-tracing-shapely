---
id: C-SYM-09
title: An element's decenter and tilt against a scene axis are signed numbers, zero on the axis and its offsets otherwise
parties:
  provides: nonimaging_design (symmetry.Coaxial, symmetry.coaxial_offsets, symmetry.misalignment)
  relies:   whatever reads how far an assembly is off its axis (the misalignment table, the tolerance tools, the assembly's revolve export)
binds: nonimaging_design (symmetry.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_axis.py::test_coaxial_reads_the_decenter_of_a_lens_built_off_the_axis; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_axis.py::test_coaxial_reads_the_tilt_against_an_axis_turned_through_the_centre; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_axis.py::test_offsets_are_signed_on_the_right_of_the_axis_and_fold_the_lines_sense
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_axis.py::test_the_misalignment_table_is_worst_first_and_the_report_reads_one_axis
tracked_by: null
conflicts_with: null
refines: C-SYM-05
rationale: KD5
since: 0.4
---

# C-SYM-09 — A scene axis measures how far each bound element is off it

**Assumptions.** A scene axis (`SymmetryAxis`), and an element that declares its
own mirror line (`symmetry()`: its only line, or the one named `axis`).

**Guarantees.**
- **Two signed numbers.** The decenter is the distance from the axis to the
  element's own line, read at the element's centre (the middle of its extent,
  carried onto its line). It is positive on the right of the axis's
  direction. The tilt is the angle from the axis to the line, counter-clockwise,
  in (−90°, 90°]: a line has no sense, so turning either one by 180° changes
  nothing.
- **Zero on the axis.** An element built about the axis reads zero, to
  round-off, whichever way either line points.
- **The offsets otherwise.** An element built about x = x₀, against an axis at
  x = 0 pointing up, reads decenter x₀ and tilt 0. Against an axis turned by φ
  through the element's centre, it reads decenter 0 and tilt −φ.
- **Never an exception** (`C-SYM-05`). No such axis, or an element that declares
  no line, reads infinity and `unresolved`, with the reason.

**A moved element reads its move.** A designed element moved or turned after
it was built declares its line where it now is (`placement`; `KW-SYM-02`,
closed), so its decenter and tilt are those of where it is. Attached to the
axis, they are the offsets it was given (`C-SYM-10`).

**Checked by.** `test_symmetry_axis.py`: RR lenses built at three offsets,
axes turned by three angles, the signs and the folding by hand. Witness: the
table of three lenses on two axes, worst first.
