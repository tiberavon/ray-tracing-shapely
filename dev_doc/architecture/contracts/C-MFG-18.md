---
id: C-MFG-18
title: A 3D stray scan given the solids' faces names what happened at each face (refract, reflect, TIR, scatter) from the logged directions and matches the design by kind; a bare-glass profile traces the 2D scene's unfinished edges as glass; a rough face takes the 2D finish's TIS into the hemisphere
parties:
  provides: manufacturability (ray_tracing_shapely_optiland.stray_3d - event_kinds, design_events, faces_of, bare_glass, harvey_face, lobe_in_hemisphere)
  relies:   optiland_scene_bridge (the solids and their faces, C-BRIDGE-01's mapping, unchanged); Optiland's event log (the direction a ray arrives with at each event) and HarveyShackBSDF
binds: ray_tracing_shapely_optiland (stray_3d.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_stray_3d.py::test_the_events_have_kinds_and_the_design_matches_by_kind; src-python/ray_tracing_shapely_optiland/tests/test_stray_3d.py::test_the_flange_tir_path_is_met_once_its_sides_are_glass; src-python/ray_tracing_shapely_optiland/tests/test_stray_3d.py::test_c_mfg_18_a_rough_face_scatters_its_tis
witness: src-python/ray_tracing_shapely_optiland/tests/test_stray_3d.py::test_the_flange_tir_path_is_met_once_its_sides_are_glass
tracked_by: null
conflicts_with: null
refines: C-MFG-09
rationale: KD1
since: 0.4
---

# C-MFG-18 — The kinds of event in 3D, bare glass, and a rough face

**Assumptions.** A non-sequential trace run with `record_paths=True` and
every ray recorded; the solids are the bridge's (each face a component with
`intersect` and its two materials).

**Guarantees.**
- **Kinds from the log.** Each hit's direction is the one the ray arrived
  with, and the next event's the one it left with. With the face intersected
  again at the hit, its normal and which material is on each side, the kind is
  `refract` (Snell's direction), `reflect` (the mirror direction, below
  the critical angle), `tir` (past it) or `scatter` (neither), each to
  10^-6 in direction. On the revolved TIR collimator the two design paths
  come out as (refract, TIR, refract) and (refract, refract).
- **Matched by kind.** A design path given as (face, kind) steps
  (`design_events`) matches by both; the same faces with another kind are
  stray. Faces-only design paths match as before (`C-MFG-09`).
- **Bare glass.** `bare_glass(profile)` gives each span with no mechanism
  `refract`, as the 2D engine traces an unfinished glass edge; the bridge's
  mapping is unchanged (`C-BRIDGE-01`). With it the lipped collimator's
  flange TIR path (22b refract, 22c TIR, FL-out TIR, 22a-lip refract) is met
  in 3D, at 0.4 to 1.5 % of the emitted flux (2D: 0.82 %).
- **A rough face.** `harvey_face` gives a face the 2D `HarveyFinish` as
  Optiland's `HarveyShackBSDF` (ABg by `abg_from_harvey`), centred on the
  branch Fresnel chose. Its `scatter_fraction` is the transmitted TIS at
  normal incidence (eq. 3.28) over the lobe's share within the hemisphere
  (Optiland tabulates the lobe to β = 2 and gives no weight past β = 1:
  13 % at l = 0.01, g = 2). So a plano face lit at normal incidence scatters
  its TIS into the hemisphere, to the Monte Carlo's noise.
- **Closes.** The paths still add up to the detected flux.

**Not covered.** One scatter probability per face: the 2D finish's
angle-dependent and reflected-branch TIS are not held [assumed]; the ABg
lobe is Harvey's only at s = -2 (`C-MFG-13`); Optiland gives a reflected
ray that scatters the far medium's index (its D-4 note); bulk haze in 3D;
a face that is not refractive (`unknown` where the re-intersection misses).

**Checked by.** `test_stray_3d.py`.
