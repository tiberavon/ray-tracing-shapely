---
id: C-SYM-03
title: An export to a solid of revolution is refused while a constraint the element declares does not hold, the refusal naming the worst constraint and how far it is off; a sculpted glass is declared revolvable exactly when its edits kept every constraint
parties:
  provides: nonimaging_design (profile_export.export_profile, profile_export.export_assembly), analysis_flux_tubes (sculpted_glass.SculptedGlass.profile_symmetry, bake)
  relies:   the 3D bridge, which revolves a profile's half-section (C-PROFILE-01)
binds: nonimaging_design (profile_export.py); analysis_flux_tubes (sculpted_glass.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_a_broken_pair_makes_the_export_refuse_naming_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_pairing.py::test_the_assembly_exports_revolved_about_the_axis_and_is_refused_off_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_a_symmetric_sculpted_glass_is_declared_revolvable_and_exports; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry.py::test_an_element_that_declares_nothing_is_left_to_the_outline_check
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_conic_mirror.py; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_singlet_lens_profile.py
tracked_by: null
conflicts_with: null
refines: C-PROFILE-01
rationale: KD5
since: 0.4
---

# C-SYM-03 — No revolve without the symmetry, and the refusal says where it broke

**Assumptions.** `export_profile(..., symmetry={"kind": "revolve", "axis": ...})`
for an element that may declare its symmetry (`symmetry()`, a name).

**Guarantees.**
- **A declared constraint that does not hold refuses the export.** The
  refusal names the worst constraint, by its id, and how far it is off.
  Example: `symmetric:lens/N/10~lens/N/41@axis`, off by 0.002 after one
  sculpt edit.
- **The outline is checked about the axis given as well,** declared or not.
  Its refusal gives the worst gap and the span it is on (`C-PROFILE-01`).
- **A sculpted glass says how it can be exported.** `profile_symmetry()` is
  `revolve` about its base's mirror line when every constraint the base
  declares holds on the edited glass. Otherwise it is `free`, with the
  worst constraint and how far it is off. `bake` keeps that declaration on
  the baked glass, and the baked outline is the sculpted one.
- **A free export claims nothing and goes through.**
- **An assembly is refused while an element is off its axis.**
  `export_assembly(scene, axis)` revolves every element bound to a scene axis
  about that axis. It is refused while any of them is off the axis beyond the
  tolerance, its decenter or tilt (`C-SYM-09`), and the refusal names the
  worst element and its offsets. A lens and a reflector revolved together are
  one revolved system only if both are coaxial.

**Checked by.** `test_symmetry.py`: a symmetric sculpted glass declared
revolvable and exported; one edit breaking a pair, refused by name; an
element that declares nothing. Witnesses: the conic mirror's and the singlet
lens's revolve refusals, whose messages are unchanged.
