---
id: C-BRIDGE-18
title: Along rays through a coaxial assembly the skew invariant changes nowhere; with one element off the axis it changes at that element only
parties:
  provides: optiland_scene_bridge (datum.assembly_invariants)
  relies:   a 3D misalignment check that names the element that broke the symmetry (C-SYM-06 turned into a number per element)
binds: optiland_scene_bridge (datum.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_datum.py::test_h_is_kept_by_a_coaxial_assembly_and_spread_at_a_decentred_lens
witness: src-python/ray_tracing_shapely_optiland/tests/test_datum.py::test_h_is_kept_by_a_coaxial_assembly_and_spread_at_a_decentred_lens
tracked_by: null
conflicts_with: null
refines: C-SYM-06
rationale: KD5
since: 0.4
---

# C-BRIDGE-18 — The skew invariant, element by element

**Assumptions.** Rays traced through an assembly placed on one datum
(`C-BRIDGE-17`), their events read by `events.split_rays`, and the 2D
outlines of its glasses for the medium of each segment.

**Guarantees.**
- **h per segment, its changes per component.** `assembly_invariants` reads
  h = n ((X − A) × d) · u about the axis on each segment. Each change of h
  between two segments is charged to the component met at the event between
  them; `owner` maps a face to its element.
- **Coaxial: round-off everywhere.** An RR lens and a CPC on one datum, 60
  skew pencils with h up to 0.2: every component's spread is below 1e-9.
- **One element off: a spread there only.** The lens decentred by 0.05 out of
  the section reads a spread above 1e-3 at the lens, and the CPC still reads
  below 1e-9.

**Checked by.** `test_datum.py`.
