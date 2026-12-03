---
id: C-SYM-11
title: Where elements are bound to a scene axis, the tools that pair light about a line pair it about the scene axis, never about an element's own line
parties:
  provides: nonimaging_design (symmetry.pairing_axis, symmetry.bound_axis); analysis_flux_tubes (flux_tubes.pair_tubes)
  relies:   whoever reads a pair's difference as an asymmetry (Map B partner against partner, Map A's asymmetry in the sculpt tools)
binds: nonimaging_design (symmetry.py); analysis_flux_tubes (flux_tubes.py); builder (agentic.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_pairing.py::test_tubes_pair_about_the_scene_axis_and_read_the_decenter; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_pairing.py::test_the_pairing_axis_is_the_one_an_element_is_bound_to
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_symmetry_pairing.py::test_tubes_pair_about_the_scene_axis_and_read_the_decenter
tracked_by: null
conflicts_with: null
refines: C-SYM-09
rationale: KD5
since: 0.4
---

# C-SYM-11 — Pairs are taken about the scene axis

**Assumptions.** A scene with a symmetry axis, and elements bound to it
(attached, or measured by a `Coaxial` of the user's).

**Guarantees.**
- **Which axis.** `pairing_axis(scene, element)` is the axis that element is
  bound to. `pairing_axis(scene)` is the scene's one bound axis, or None when
  none is bound or several are; then the caller names one.
- **Tube pairs about the axis.** `pair_tubes` pairs each source's tubes about
  the scene axis when one is bound, or when it is named. It does not refuse
  an element that is off the axis, because that offset is what the pairs'
  Map B differences measure. It lists the bound elements that are off the
  axis (`misaligned`) and names the axis (`axis`). A lens decentred by δ under
  a centred LED pairs its tubes, and their differences read the decenter:
  round-off at δ = 0, odd in δ.
- **Never about the element's own line.** A decentred lens is exactly
  symmetric about its own line. Pairing its light there would show nothing:
  the light of a centred LED does not pair about it. Pairing about the scene
  axis is what shows the decenter.
- **Map A's asymmetry** in the sculpt tools is taken about the axis the glass
  is bound to. Where no bundle mirrors another about it (the lens's design
  points moved off the axis with it), the tool says so rather than returning
  an empty list.

**Not covered.** A sculpt handle's mirror partner is the element's own
structure (Hermite point i and m − 1 − i): a symmetric edit keeps the element
symmetric about its own line, wherever the element sits. It is not a pairing
of light about a line.

**Checked by.** `test_symmetry_pairing.py`: an RR lens attached at decenter
0, +0.003 and −0.003 under a centred LED, its eight tubes paired about the
axis; the same lens moved without an axis, unpaired about its own line; the
pairing axis chosen with one and with two axes bound.
