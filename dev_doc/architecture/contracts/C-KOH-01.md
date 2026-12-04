---
id: C-KOH-01
title: A Köhler channel satisfies its two optical paths and its three equal étendues with a positive étendue, never a spurious root, onto a receiver or (the shell mixer) onto a virtual receiver on the emitter, or split across two plates; the marched lens has no outline vertex between lenticulations
parties:
  provides: nonimaging_design (kohler.kohler_channel, kohler.march_channels, kohler.KohlerLens, kohler_shell.shell_channel, kohler_shell.march_shell, kohler_shell.ShellMixer, kohler_plates.plate_channel, kohler_plates.march_plates, kohler_plates.KohlerPlate), analysis_field (kohler_view.apparent_origins)
  relies:   a Köhler integrator designed from its integration area and receiver; the trace of its design rays; the per-channel analysis of where light goes
binds: nonimaging_design (kohler.py, kohler_shell.py, kohler_plates.py), analysis_field (kohler_view.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler.py::test_example_12_1_is_reproduced; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler.py::test_the_lenticulations_are_the_books_ovals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler.py::test_spurious_roots_are_refused_and_the_other_direction_mirrors; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler.py::test_the_march_ends_by_itself; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler.py::test_each_surface_is_one_spline_with_no_vertex_between_lenticulations; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler.py::test_exact_corners_and_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler.py::test_the_design_edge_rays_at_the_junctions_pass; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler.py::test_traced_each_channel_takes_its_etendue_and_the_blends_theirs; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_shell.py::test_each_channel_keeps_its_paths_and_three_equal_etendues; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_shell.py::test_the_march_goes_around_the_emitter_and_stops_on_its_rule; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_shell.py::test_the_shell_is_one_spline_per_surface_symmetric_and_a_recipe; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_shell.py::test_traced_a_point_of_the_emitter_appears_as_all_of_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_plates.py::test_the_path_across_the_gap_is_fermats_and_refracts_by_snell; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_plates.py::test_each_channel_keeps_its_paths_and_three_equal_etendues; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_plates.py::test_as_the_gap_closes_the_channel_is_the_books_one_piece_channel; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_plates.py::test_the_plates_are_labelled_symmetric_recipes_and_plate_two_shifts_on_the_axis; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_plates.py::test_traced_the_shift_moves_the_pattern_and_breaks_its_shape
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler.py::test_example_12_1_is_reproduced
tracked_by: null
conflicts_with: null
refines: C-ETENDUE-01
rationale: KD5
since: 0.4
---

# C-KOH-01 — the Köhler channel

**Assumptions.** A lens of index n in air between an emitter E1E2 (the
integration area) and a receiver R1R2, R1 on E1's side. A channel's
lenticulations are Cartesian ovals: the one facing the emitter images E,
the emitter's midpoint, onto Q, the middle of the other lenticulation; the
one facing the receiver images P, the middle of the first, onto R, the
receiver's midpoint (Chaves §12.2).

**Guarantees.**
- **The channel.** Given P1 and Q1, `kohler_channel` returns P2 and Q2 that
  satisfy the two optical paths (eq. 12.1, 12.2) and U1 = U2 = U3
  (eq. 12.3–12.6) to 1e-12 of the layout's size. Example 12.1 gives
  P2 = (0.365958, 0.518326) and Q2 = (0.387795, −0.509867) to the book's six
  digits, U = 0.185883, and the three étendues are `etendue_strings`'s to
  1e-12.
- **No spurious root.** The system has the trivial root (P2 = P1 or
  Q2 = Q1, U = 0) and folded ones (U < 0, or ends behind the start). None is
  returned: the next start is tried, and a refusal names what each start
  found. Grown toward E1, the channel is the mirror image of the one grown
  toward E2, with the same étendue.
- **The lenticulations.** Every oval point keeps its optical path to 1e-12,
  each oval ends at the solved end to 1e-12, and the book's printed ovals
  (eq. 12.17–12.20, which describe the mirror channel) lie on them to what
  six printed digits allow (5e-5 in an optical path of 3.16).
- **The march.** Channel after channel, each starting where the last ended,
  the étendue falls (0.186, 0.090, 0.044... in Example 12.1), and the march
  stops before a channel under a stated share of the first's étendue (1% by
  default), past a rim, or where no valid root is left, and says which. The
  channels' étendue together is the strings' from the emitter across the
  whole run of lenticulations.
- **The lens.** `KohlerLens`'s two surfaces are each one spline edge through
  every lenticulation's oval points. At each junction the ovals are joined
  over the blend width by the spline's Hermite stretch, so no outline vertex
  lies at a junction and the design's edge rays aimed at the junctions are
  all traced on (with exact corners the tracer absorbs them,
  `KW-CORE-06`). A blend too wide for a lenticulation, or one that would
  fold, is refused. Its declared mirror symmetry holds as built
  (`C-SYM-01`).
- **Traced** (Example 12.1, four channels, a Lambertian emitter): each
  channel takes the share of the light its étendue gives it, within 0.02;
  the light entering the top between a blend's cuts is its reported étendue
  within 20%; light kept in its channel lands on the receiver (over 90%).

- **The shell mixer** (§12.5, eq. 12.8–12.9, Fig. 12.46–12.48). The
  receiver is virtual and on the emitter (R1 = E1, R2 = E2). Each channel,
  marched clockwise about the emitter's middle from the axis, keeps eq. 12.1,
  eq. 12.8 (n [P, Q] − [Q, E] the same at Q1 and Q2) and U1 = U2 = U3 to
  1e-10, U3 the strings from Q1Q2 onto E1E2 (eq. 12.9), each étendue
  `etendue_strings`'s to 1e-12. The inner lenticulation refracts E's rays
  toward Q, the outer one sends P's rays out along the line from E, both
  to 1e-12. The march stops below a share of the first channel's étendue
  or past an angle from the axis, and says which. `ShellMixer` is one
  spline per surface, its junctions (the axis among them) blended; its
  declared symmetry holds. On an emitter 1 wide under a shell 2 to 2.6
  above it (n = 1.5), 25 channels a side take 0.95 of the emitter's
  étendue; the rest leaves through the rims.
- **Traced, the shell mixer** (that layout, a point source inside the
  emitter, its leaving rays extended backward onto the emitter's line,
  `kohler_view.apparent_origins`): at the centre and at 0.3 of the 0.5
  half-width, over 0.9 of the light appears to come from within E1E2, its
  mean within 0.06 of the middle and its spread within 15% of a uniform
  emitter's; the two patterns within 0.2 rms. Without the shell the source
  appears at its own point (spread under 0.05).
- **Two plates** (no book check). The channel split across an air gap:
  plate 1 the entrance lenticulations and a flat bottom, plate 2 a flat top
  and the exit lenticulations. The path between the lenticulations is the
  least optical path through both flat faces (`LayeredPath`, Fermat's to
  1e-6 against a search over the crossing points, Snell's at both faces to
  1e-12). Each channel keeps eq. 12.1–12.6 with that path and its
  lenticulations refract E's ray onto the path to Q, P's toward R, to
  1e-10. As the gap closes the channel is the one-piece channel of
  Example 12.1 (within 1e-6 at a gap of 2e-7). The march stops also where
  a lenticulation would come within a stated thickness of its flat face
  (``"face"``). Each plate is a recipe, labelled (``KT`` or ``KB``,
  ``FLAT``, ``RIM``) and symmetric, so both can be attached to the scene
  axis and plate 2 shifted by one number.
- **Traced, two plates** (Example 12.1's layout, faces at ±0.1): centred,
  the pattern is R1R2's top hat; plate 2 shifted 0.2 either way, it moves
  the shift's way and its shape changes beyond the noise, the power within
  10%.

**Not covered.** For two plates, a shift that keeps the pattern's shape:
these channels are not periodic, so a shifted exit lenticulation takes
light from its neighbour's entrance and the pattern splits (measured, not
bounded: 0.37 rms at a shift of 0.02, 0.72 at 0.05). For the shell mixer, a source near the emitter's edge: the
inner lenticulation images it at the end of Q1Q2, partly past it, into the
blend or the neighbouring lenticulation (at 0.45 of 0.5, 0.68 of its light
appears within E1E2: measured, not bounded). The crosstalk between channels: each oval images only the
emitter's midpoint exactly, so some light entering one channel leaves
through its neighbour (about 12% for Example 12.1's six channels at any
blend width, counting every pass down through the glass; 7–9% counting each
emitted ray's first entry only, as `kohler_view.channel_report` does: light
reflected back inside is not counted again). It is measured, not bounded. A layout that is not symmetric
about one vertical line, or with the emitter below the lens (turn the lens
instead).

**Checked by.** `test_kohler.py`, `test_kohler_shell.py`, `test_kohler_plates.py`.
