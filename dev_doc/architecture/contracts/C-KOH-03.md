---
id: C-KOH-03
title: Over the integration area, a Köhler design's pattern keeps its shape, its shape difference below a stated fraction of its base optic's and reported with its seed noise; each channel's output cell keeps its position while the source moves
parties:
  provides: analysis_field (misalignment.pattern_sweep, kohler_view.channel_cells)
  relies:   whoever chooses between an optic and its Köhler version (the pattern against the source's position or die); the phase-space view of a channel; a prescribed-irradiance lens's Köhler version against the smooth lens
binds: analysis_field (misalignment.py, kohler_view.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_view.py::test_the_pattern_keeps_its_shape_through_the_channels_not_the_bare_lens; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_view.py::test_a_point_source_moved_moves_the_angles_not_the_landing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_view.py::test_each_channel_takes_its_etendue_and_keeps_most_of_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_irradiance.py::test_traced_the_koehler_lens_keeps_the_smooth_lenss_pattern_and_its_shape; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_tools.py::test_the_pattern_keeps_its_shape_through_the_channels_not_the_bare_lens
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_view.py::test_the_pattern_keeps_its_shape_through_the_channels_not_the_bare_lens
tracked_by: null
conflicts_with: null
refines: C-KOH-02
rationale: KD5
since: 0.4
---

# C-KOH-03 — a Köhler pattern keeps its shape

A Köhler optic exists so that the pattern on the receiver does not depend on
where in the integration area the source sits, or which of several dies
lights it (Chaves §12.1). Power and centroid do not show that; the shape
does.

**Assumptions.** A scene per value, built by the caller: the optic with its
source moved by the value, or one die of several. A receiver segment the
light crosses along its left normal. At least two seeds of a random source.

**Guarantees.**
- **The shape difference.** `pattern_sweep` normalises each scene's
  irradiance to its own mean and gives, per row, max and rms over the bins
  of |E/Ē − E₀/Ē₀| against the reference row, with `rms_noise`, what the
  seeds alone give; `shape_metric` the worst row. With one scene per die the
  same number is the colour non-uniformity.
- **Köhler against its base.** Example 9.1's RR lens with Köhler channels
  (blend 0.004), a source an eighth of the integration area wide moved by
  ±0.6 from the centre: the shape difference (rms) is under 0.4 of the bare
  RR lens's, which images the source and moves its spot across the receiver
  (2.2–2.3, 3–8 times its noise), and the same for the two moved sources
  taken as two dies. Measured: 0.52–0.68 at density 2 and two seeds, as large
  as its noise; 0.37 against noise 0.20 at density 4 and three seeds.
- **A prescribed irradiance** (§12.4, Fig. 12.44). The lens of `C-SMS-05`
  (an emitter 0.5 wide, a uniform irradiance on a receiver 6 wide) and its
  Köhler version (`KohlerIrradianceLens`, five channels a side), Fresnel
  reflection off, density 2, two seeds, 10 bins:
  - a source a fifth of the emitter wide, moved from −0.15 to +0.15: the
    smooth lens's shape difference (rms) is over 0.8 and twice its noise
    (1.37 against 0.40 measured; it images the source), the Köhler lens's
    under 0.4 of it (0.25, below its noise of 0.36);
  - the whole emitter: the two lenses' patterns are closer (0.28 rms) than
    0.6 of the smooth lens's own pattern is to its small source's (0.68),
    and the Köhler lens delivers 0.85–1.02 of the smooth lens's power (0.95
    measured; its channels take 0.905 of the étendue).
- **The cells.** `channel_cells` reads each channel's input cell (where it
  enters, the incoming angle) and output cell (where it crosses the
  receiver's line, the outgoing angle) from the rays it kept. On Example
  12.1's lens, with a point source at x = −0.2, 0, 0.2 (the middle half of
  the integration area), each inner channel's output x-extent (5–95 %) moves
  by under a fifth of the receiver's width and spans R1R2 within 15 % for
  the centred source, while the innermost channels' mean outgoing angle moves
  by more than 3° (5.4° measured) with the source: the quarter turn of
  Fig. 12.17.

**Not covered.** Sources near the edge of the integration area: there the
outer channels lose up to half their output cell to crosstalk (the ovals
image only the emitter's midpoint), and the cell of the rays they keep
shrinks. An absolute bound on a Köhler pattern's shape difference: it is
stated against the base optic's, at the seed noise the test can afford.

**Checked by.** `test_kohler_view.py`, `test_kohler_irradiance.py`.
