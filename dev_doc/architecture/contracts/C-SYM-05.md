---
id: C-SYM-05
title: A symmetry constraint's residual is always a number; measuring symmetry never raises
parties:
  provides: nonimaging_design (symmetry.residual, symmetry.symmetry_report)
  relies:   whatever reads symmetry to decide (an export to a solid of revolution, the sculpting of a symmetric glass, the tools that take a shortcut only where symmetry holds)
binds: nonimaging_design (symmetry.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_a_residual_is_always_a_number; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_a_moved_point_reads_its_move_and_a_turned_tangent_its_turn; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_objects_on_and_about_the_line
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_the_rr_lens_is_symmetric_to_round_off
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-SYM-05 — Symmetry is measured, never assumed, and never an exception

**Assumptions.** A `SymmetrySet`: mirror lines, and constraints between named
pieces of a scene (Hermite points, outline vertices, whole objects, whole
edges).

**Guarantees.**
- **Every constraint gives a residual.** The residual is a distance in scene
  units, an angle in degrees, or both, and the report says which constraint
  it measures. A tolerance labels it `holds` or `broken` and hides nothing.
- **The residual reads what was done.**
  - A Hermite point moved by δ along its normal reads δ against its partner.
  - A tangent turned by α reads α, because a mirror image's tangent is
    compared reversed: a mirror runs an outline the other way.
  - A point object off the line by δ reads δ.
  - A line object moved along itself by δ reads 2δ against its own mirror
    image.
- **A reference that does not resolve is a value, not an exception.** A
  missing object, edge, point or line reads infinity, `unresolved`, with the
  reason. `symmetry_report` never raises for anything in the scene; only
  making a constraint from malformed data does. The export, which the caller
  asks to refuse, is where raising belongs (`C-PROFILE-01`).
- **The report sorts and splits.** It lists the constraints worst first, by
  residual over tolerance with the unresolved ones first. It keeps the
  optics (glasses, mirrors) apart from the light (sources, detectors).

**Checked by.** `test_symmetry.py`: the hand cases, the unresolved references
and the light/optics split. Witness: the Example 9.1 RR lens, its 52 Hermite
pairs, its edges and its outline symmetric to round-off.
