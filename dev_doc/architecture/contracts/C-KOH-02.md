---
id: C-KOH-02
title: Köhler channels added to an existing optic lie on its surfaces with three equal étendues (or their mismatch reported), U3 onto a receiver or onto a smooth optic's edge wavefronts (eq. 12.7), U1 from a finite emitter or from directions at infinity; each step between lenticulations is reported, and a lens has no outline vertex at a junction
parties:
  provides: nonimaging_design (kohler.march_on_optic, kohler.KohlerChannelledLens, kohler_irradiance.SmoothWavefronts, kohler_irradiance.KohlerIrradianceLens, kohler_mirrors.etendue_of_directions, kohler_mirrors.march_mirror_channels, kohler_mirrors.KohlerXX, kohler_rx.march_rx_channels, kohler_rx.KohlerRX)
  relies:   a Köhler integrator built on an existing lens (an RR lens, a lens for a prescribed irradiance, an XX's two mirrors, an aplanatic RX); the trace of its design rays; the per-channel and per-step analysis of where light goes
binds: nonimaging_design (kohler.py, kohler_irradiance.py, kohler_mirrors.py, kohler_rx.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_optic.py::test_channels_placed_by_etendue_keep_three_equal_etendues; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_optic.py::test_channels_placed_by_flow_lines_report_their_mismatch; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_optic.py::test_the_lens_is_one_spline_per_surface_with_filleted_risers; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_optic.py::test_the_design_edge_rays_at_the_junctions_pass; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_optic.py::test_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_optic.py::test_traced_the_channels_the_rest_and_the_steps_take_their_etendue; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_irradiance.py::test_u3_from_the_eikonals_is_the_strings_to_the_sampled_wavefronts; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_irradiance.py::test_the_channels_keep_their_etendue_and_take_most_of_the_smooth_lenss; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_irradiance.py::test_each_exit_lenticulation_sends_its_focus_out_along_its_wavefront; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_irradiance.py::test_the_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_irradiance.py::test_wavefronts_are_placed_by_etendue_and_the_patches_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_mirrors.py::test_the_etendue_of_directions_is_the_beams_and_the_projected_widths_integral; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_mirrors.py::test_an_obstacle_takes_out_its_shadow; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_mirrors.py::test_the_channels_keep_the_etendue_and_the_strings_are_the_analysis_ones; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_mirrors.py::test_the_parabola_sends_the_axis_to_q_and_the_ellipse_images_p_onto_r; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_mirrors.py::test_the_shadow_is_the_xxs; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_mirrors.py::test_traced_the_xxs_spot_moves_with_the_sun_and_the_kohler_xxs_pattern_keeps_its_shape; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_mirrors.py::test_symmetry_placement_and_the_scene_file; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_optic.py::test_channels_placed_by_sms_chains_report_their_mismatch; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_rx.py::test_the_channels_keep_the_etendue_and_take_the_aperture_with_the_central_stretch; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_rx.py::test_the_lenticulations_image_as_their_channel_says; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_rx.py::test_the_march_on_the_rxs_curves_and_its_refusal; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_rx.py::test_the_glass; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_rx.py::test_symmetry_placement_and_the_scene_file; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_rx.py::test_traced_the_rxs_spot_moves_with_the_sun_and_the_kohler_rxs_pattern_keeps_its_shape
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_optic.py::test_channels_placed_by_etendue_keep_three_equal_etendues
tracked_by: null
conflicts_with: null
refines: C-KOH-01
rationale: KD5
since: 0.4
---

# C-KOH-02 — Köhler channels on an existing optic

**Assumptions.** An existing lens of index n in air whose two surfaces are
labelled curved edges, c1 facing an emitter E1E2 and c2 facing a receiver
R1R2, the layout symmetric about the vertical line through the emitter's
middle. The channels start where the line from the emitter's midpoint E to
the receiver's R crosses c1 and c2 (Chaves §12.2, Fig. 12.19–12.20, 12.24).

**Guarantees.**
- **Placed by étendue.** Each channel's P2 lies on c1 and Q2 on c2 (1e-9),
  with U1 = U2 = U3 (eq. 12.6) to 1e-12, the three étendues
  `etendue_strings`'s to 1e-12. With two unknowns, eq. 12.1–12.2 cannot hold
  too: each channel reports where its ovals end against P2 and Q2
  (`step_top`, `step_bottom`). The march stops where the next channel would
  end past either surface's end (`"rim"`), below a share of the first
  channel's étendue, or where no valid root is left, and says which; grown
  toward E1 it is the mirror image. On Example 9.1's RR lens: two channels a
  side, U = 0.329913 and 0.132560.
- **Placed by flow lines** (Fig. 12.20a), each taken as the ray through E or
  R (Fig. 12.20b): the ends lie on the surfaces and the three étendues are
  reported as they are, the channel's `residual` their mismatch. The
  approximation holds far from the emitter; on Example 9.1, whose emitter is
  as wide as its distance from the lens, U3 differs from U1 by 7%, and the
  second channel's oval does not reach its end (the march stops,
  `"no_root"`).
- **Placed by SMS chains** (§12.6, Fig. 12.64–12.66): the top's ends are the
  points of the SMS chain through the top's axis point, the bottom's those of
  the chain through the bottom's, each chain followed by the lens's own edge
  rays (E1's ray through a top end, refracted at both surfaces, passes
  within 1e-3 of R2). The ends lie on the surfaces and within 0.03 of the
  étendue placement's; the étendues are reported as they are, U2 short of
  U1 and U3 by 3% and 9% on Example 9.1 (U = 0.32293 and 0.12666), U1 and
  U3 within 0.2% of each other.
- **The lens.** `KohlerChannelledLens`'s two surfaces are each one spline
  edge: the channels' ovals, each step a riser along the ray through its
  junction with both corners filleted (circular arcs tangent to the oval at
  a cut `blend_width`/2 from the corner and to the riser), and the base's
  surface kept beyond the channels. No outline vertex lies at a junction,
  and the design's edge rays aimed at the top junctions are all traced on
  (`KW-CORE-06`). A blend too wide for a lenticulation or a step, or one that
  would fold, is refused, naming it. Its declared mirror symmetry holds as
  built (`C-SYM-01`).
- **Traced** (Example 9.1, a Lambertian emitter, each ray's first entry):
  each channel takes the share of the entering light its étendue gives it,
  within 0.02, and the surface beyond the channels its share within 0.01;
  each top join takes its reported étendue's share within 30% (the light
  from the emitter onto the join's stretch, shaded by the rest of the
  surface); light kept in its channel lands on the receiver (over 90%).

- **Onto a smooth optic's wavefronts** (§12.4, Fig. 12.37–12.42). On the lens
  for a prescribed irradiance (`C-SMS-05`; the emitter below its flat
  bottom), U3 is the étendue from Q1Q2 onto the smooth lens's edge
  wavefronts w1 and w2, eq. 12.7, computed from their eikonals as
  S1(Q2) + S2(Q1) − S1(Q1) − S2(Q2): it equals the strings to the wavefronts
  sampled by tracing E1's and E2's rays through the smooth lens, within
  1e-7 (2e-8 measured, the samples' chords). The channels keep U1 = U2 = U3
  to 1e-10 and lie on the flat bottom and the top; each takes about half the
  étendue of the one before. On `test_irradiance_lens.py`'s layout, with the
  default share (0.05), five channels a side take 0.905 of the smooth lens's
  étendue and the surface beyond them the rest (to 1e-6). Each exit lenticulation sends the
  ray from its focus (the middle of the entrance lenticulation, onto the
  bisector wavefront w_B; or its end on E1's side, onto w1) out along its
  wavefront's ray within 1e-5 degrees, its path to the wavefront the same
  at both ends to 1e-10. Such channels are placed by étendue only; the flow
  lines are refused. Its rims have no thickness: the outline is the two
  surfaces, the bottom split at the axis (`KW-CORE-05`).

- **The source at infinity** (Figs. 12.14–12.16, 12.24).
  `etendue_of_directions` is the integral over the beam's directions of a
  stretch's projected width: across a flat aperture it is `etendue_of_beam`'s
  2 n a sin θ to 1e-14, across a tilted stretch the integral of
  |(P2 − P1) × d| to 1e-9 (edge-on directions inside the range included).
  With an obstacle each direction's shadow is taken out: a flat obstacle
  wholly in front shades 2 w sin θ to 1e-12, one behind the stretch
  nothing, one whose shadow runs off the stretch's end its integral to 1e-8.
- **On two mirrors** (the XX, §12.3, Fig. 12.27–12.28). The channels' ends
  lie on the XX's primary and secondary, marched from the rims inward, with
  U1 (the beam of ±θ across P1P2) = U2 = U3 to 1e-10; U2 and U3 are
  `etendue_strings`'s to 1e-12, U2's with the receiver as an obstacle (a
  channel whose strings the receiver would cut is not built). The march stops
  before a channel would cross the axis (`"axis"`); the centre keeps the XX's
  mirrors. On `test_xx_concentrator.py`'s XX: two channels a side. Each
  primary lenticulation is a parabola that sends light coming straight down
  to Q (to 1e-12), each secondary one an ellipse imaging P onto R (the sum of
  distances to 1e-12), each a `ConicMirror`; each channel reports its steps.
  The Köhler XX's shadow (the secondary's parts as the obstacle, over the
  primary's channels and centre) is `XXConcentrator.shadow()`'s to 1e-9.
- **Traced** (a sun of ±1° tilted to ±4°, on the same XX): the XX's spot
  crosses the receiver (shape difference over 2 rms); the Köhler XX's
  pattern keeps its shape (under 0.5 rms and under a fifth of the XX's), with
  the XX's power centred (within 5%) and over 0.7 of it tilted.

- **On an aplanatic RX** (the solar Köhler: Fig. 12.19 on Example 11.1's
  RX, f = 7.17508, ±6°). The channels' ends lie on the RX's top
  (refracting) and mirror, marched from the rims inward, with U1 (the sun
  in air, 2 (P11 − P21) sin θ) = U2 = U3 (n times the strings inside the
  glass) to 1e-11, U2 and U3 `etendue_strings`'s to 1e-10. Thirteen
  channels a side, their étendue growing inward; the march stops before a
  channel would cross the axis (`"axis"`), or where the receiver would cut
  its strings. The channels and the central stretch kept as the RX's take
  the aperture's étendue together to 1e-12 (the channels 0.805). Each top
  lenticulation refracts the light straight down onto Q (Snell's law to
  1e-12 at its points), each mirror one is the ellipse reflecting P onto R
  (to 1e-12), each through its channel's inner end and ending on the ray
  through its outer end; the steps are under 0.01 there, so a blend of
  0.01 takes each without a riser. `KohlerRX` is one glass, `KB` its
  mirror (reflecting), its outline closed and its symmetry declared.
- **Traced** (a sun of ±0.5° at 0 and ±4°): the RX's spot crosses the
  receiver (over 3 rms); the Köhler RX's pattern keeps its shape (under a
  fifth of the RX's), spread over the receiver but for the central
  stretch's own spot (under 2.3 times the mean), with 0.94–1.0 of the
  RX's power centred and over 0.88 of it tilted.

**Not covered.** The bottom joins' étendue, which is an estimate (the
strings across the join's cuts from the channel's own entrance
lenticulation); the crosstalk between channels (measured, 12% on Example
9.1, not bounded); flow lines integrated through the lens rather than
approximated by rays; a base that is not symmetric, or whose surfaces are
straight. On mirrors: the light lost at the acceptance's edge, where a
channel's light lands at the end of its secondary lenticulation and the next
one's step catches part of it (at ±4.7° with a sun of ±0.27° the Köhler XX
collects about half the XX's light: measured, not bounded); a source at infinity that is not a beam about
one axis. On the RX: the central stretch, an aplanat, which still images the
sun (its spot moves, about a fifth of the light).

**Checked by.** `test_kohler_optic.py`, `test_kohler_irradiance.py`, `test_kohler_mirrors.py`, `test_kohler_rx.py`.
