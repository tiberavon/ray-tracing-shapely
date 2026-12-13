---
id: C-KOH-06
title: A periodic Köhler array for a beam at infinity has every channel the same, one pitch wide, closed and étendue-matched, its plate as thick as its pitch; with a finite emitter a flat periodic pair is refused where its image leaves its partner
parties:
  provides: nonimaging_design (kohler.periodic_channel, periodic_march, matched_separation, PeriodicKohlerLens)
  relies:   'manufacturability (analysis.thinning.pitch_sweep: the pitch traded against the wall, the cycle and the junctions'' loss)'
binds: nonimaging_design (kohler.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_periodic.py::test_every_channel_is_the_same_and_the_plate_scales_with_the_pitch; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_periodic.py::test_a_finite_emitter_is_refused_off_the_axis; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_periodic.py::test_the_lens_round_trips_through_a_scene_file
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_periodic.py::test_every_channel_is_the_same_and_the_plate_scales_with_the_pitch
tracked_by: null
conflicts_with: null
refines: C-KOH-01
rationale: KD5
since: 0.4
---

# C-KOH-06 — Periodic Köhler channels

**Assumptions.** A Köhler integrator (Chaves §12.2) whose channels all have
one pitch, the microlens array's case: every junction on two flat bases, the
top lenticulations' at the pitch, the bottom ones' where the chief rays from
the emitter's middle through the top junctions (refracted at the top base)
meet the bottom base. `PeriodicKohlerLens.for_beam`: a beam of half-angle α
into the same angles, the emitter and the receiver at `FAR` (10⁴) units.

**Guarantees.**
- **Each channel closes.** With its four ends fixed, the top lenticulation is
  the oval from E's middle through both ends onto the point of its partner
  where the two optical paths are equal (eq. 12.1), the bottom likewise onto
  R's middle (eq. 12.2), each by bisection: residual under 1e-9.
- **The separation** between the arrays is the one at which the first
  channel's U1 = U2 (`matched_separation`: a geometric scan, then
  bisection); for a beam at infinity it is p (1 − s²)/(2 s), s = sin α / n,
  within 2e-4, so the plate scales with the pitch.
- **Every channel the same** for a beam at infinity: U1 = U3 = 2 p sin α
  within 2e-4, (U1 − U2)/U1 under 1e-6 (`mismatch`).
- **The junctions** (`blend_width`, `KohlerLens`'s) take a share of the
  étendue that doubles when the pitch halves (within 2 %).
- **Refused:** with a finite emitter, a flat periodic pair's channel whose
  lenticulation images its object outside its partner (already the channel
  beside the axis, whatever the pitch), with why; a pitch that is not positive;
  no channel; a half-angle outside (0°, 90°).
- **A scene-file recipe** that round-trips.

**Not covered.** The beam at infinity is approximated by an emitter and a
receiver 10⁴ units away (to about pitch/10⁴). The axis is a junction, so an
array has an even number of channels across. A finite emitter's array is not
periodic (Chaves's march, `C-KOH-01`, narrows its channels outward).

**Checked by.** `test_kohler_periodic.py`.
