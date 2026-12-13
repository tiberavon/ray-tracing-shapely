---
id: C-SYM-06
title: Inside an optic with a declared generator, every ray traced in 3D keeps its invariant, p3 or h, to round-off
parties:
  provides: optiland_scene_bridge (the 3D build of an extruded or revolved profile; invariants.check_invariants)
  relies:   'nonimaging_design (generators: the reduction report''s claims and the p3 slices rest on the invariant)'
binds: optiland_scene_bridge (invariants.py)
port: P-PROFILE
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_invariants_3d.py::test_p3_is_kept_through_an_extruded_prism; src-python/ray_tracing_shapely_optiland/tests/test_invariants_3d.py::test_h_is_kept_through_a_revolved_lens; src-python/ray_tracing_shapely_optiland/tests/test_invariants_3d.py::test_h_is_kept_along_a_rotational_cpc
witness: src-python/ray_tracing_shapely_optiland/tests/test_invariants_3d.py::test_the_trough_is_a_step_and_the_rotational_cpc_is_rounded
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-SYM-06 — A 3D ray keeps what its optic's symmetry gives it

**Assumptions.** An optic with a declared generator (`generators.Extrude`
or `Revolve`), exported to a profile and built by the bridge: an extrusion
along world y, its section in x–z (`C-BRIDGE-10`); a revolve about its
axis. Rays are traced by Optiland, and their events are read back
(`events.split_rays`).

**Guarantees.**
- **An extrusion keeps p₃ = n d_y** along every ray, through refraction
  and total internal reflection, to round-off (Chaves eq. 17.19–17.21).
- **A revolve keeps h = n ((X − A) × d) · u**, the optical angular momentum
  about the axis, to round-off (eq. 17.28). This holds through a glass and
  along a sheet of mirrors.
- **The check does not lean on the 3D tracer's bookkeeping.**
  `invariants.check_invariants` reads each segment's medium from the 2D
  scene: the segment's midpoint is mapped back into the section and tested
  against the glass outlines.
- **A check on rays with nothing to conserve is seen for what it is.** The
  report gives the largest invariant met, and the tests require skew rays:
  |p₃| up to 0.98 through the prism, |h| above 0.03 through the lens and 0.1
  in the CPC.

**If the assumption is violated.** A built solid that is not the solid of
its generator, or a surface placed wrong, breaks the invariant, and the drift
shows where. Nothing traced in 2D would show it.

**Checked by.** `test_invariants_3d.py`: an extruded prism lit by a
Lambertian die, the Example 9.1 RR lens revolved, and a rotational CPC of
20°, each to 1e-12. Witness: the rotational CPC's transmission falls from
0.9 to 0.1 over about 2.7°, against the 2.5° of Winston, Miñano and Benítez
(*Nonimaging Optics*, §4.7.3, Fig. 4.19). The trough, exact in 2D for every ray (`C-SYM-07`), is a
step.
