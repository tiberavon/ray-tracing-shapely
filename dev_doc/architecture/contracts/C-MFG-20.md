---
id: C-MFG-20
title: A moulded reflector is measured and costed as a part -- a shell of its wall behind the mirror's face, valid or refused, one metallisation costed -- and its reflectance is the trace's
parties:
  provides: manufacturability (shell.reflector_shell, shell.ReflectorShell, shell.REFLECTANCE)
  relies:   C-MFG-02 (the estimate); geometry's measures (C-MFG-12, an invalid outline refused); the bridge's sheet components (components_3d, a reflectance)
binds: manufacturability (optical_elements/manufacturing/shell.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_shell.py::test_c_mfg_20_a_conical_shell_is_pappus_closed_form; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_shell.py::test_c_mfg_20_a_shell_is_costed_with_its_metallisation; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_shell.py::test_c_mfg_20_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_shell.py::test_c_mfg_20_a_filled_back_is_the_trough_grown_by_its_wall; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_shell.py::test_c_mfg_20_a_revolved_filled_back_is_the_face_buffered_away_from_the_light; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_shell.py::test_c_mfg_20_a_spline_mirror_is_sampled_through_its_knots; src-python/ray_tracing_shapely_optiland/tests/test_setup_trace.py::test_a_moulded_reflectors_reflectance_is_the_traces; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_shell.py::test_c_mfg_20_the_wall_map_leaves_the_shells_ends_out
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_shell.py::test_c_mfg_20_a_conical_shell_is_pappus_closed_form
tracked_by: null
conflicts_with: null
refines: C-MFG-02
rationale: KD1
since: 0.4
---

# C-MFG-20 — A moulded reflector is a part

**Assumptions.** A designed mirror (its curve, in design units), a point on
the side the light is on, the solid's generator (a revolve about the mirror's
axis, with the curve on one side of it; or an extrusion), a scale.

**Guarantees.**
- **A shell, behind the face.** The curve with a wall of `wall_mm` (2 mm by
  default) offset on the side away from the light, closed by two straight
  ends; its face and back are splines through the curve's points, so the
  rules see two curved faces and two ends. Its volume is Pappus's (revolved)
  or the band's area times the length (extruded), as any part's.
- **Its wall is the wall, not its ends.** The shell names its two ends
  (`cut_ends`), and `wall_map` leaves them out: there the inward normal runs
  along the wall, and the chord measured the wall's length (about 8 mm for a
  CPC's 2 mm shell, a false WALL_RATIO warning). The CPC's shell has a wall
  ratio of 1.
- **A filled back, for a cusp or a tight bend.** With `back="filled"`, on an
  extrusion, the region the face and the chord between its ends
  enclose, grown by the wall, less that region, on the face's side of the
  chord: where two arms meet in a cusp (a CMPC's or a CMEC's under its tube)
  the offset band would fold, and the notch behind the cusp is filled solid,
  as the mould fills it; the ends are cut along the chord. A half-circle
  trough's shell is the half annulus. On a revolve, the face's one-sided
  buffer by the wall, away from the light: where a single arm bends tighter
  than the wall (a tailored secondary at its receiver's edge) the back is
  solid; a cone's filled shell is Pappus's band, as its offset one.
- **A spline mirror's curve.** `curve_points` samples a `SplineMirror` over
  its curve's parameter, at least four points in each span, through its knots.
- **Costed as a part.** A `CurvedGlass` of the shell material's index (PC by
  default), its generator declared: `MoldedPart`, `estimate_part`,
  `manufacturability_report` read it unchanged; `ReflectorShell.inputs` adds
  one metallisation per part (Mäkinen eq. 8.9).
- **The trace's reflectance.** `REFLECTANCE`, protected vacuum aluminium,
  0.90 (assumed), or the coater's value as an `Override`; it goes into the
  3D sheet component, and each reflection keeps that share of the watts.
- **Refused loudly.** A wall that folds (the mirror bends tighter than its
  wall, on the side the wall is on), a revolved curve crossing its axis, a
  reflectance outside (0, 1], something that is not a mirror's curve; a
  filled back that crosses the revolve's axis, or one that is not a single
  solid.

**Not covered.** Draft on the shell's back, ribs, a flange or land, the gate;
a free-form reflector (its shell is a 3D offset); the coating run's size for a
large part (Table 8.1's 1600 pieces per run is kept).

**Checked by.** `test_manufacturing_shell.py`; the bridge's
`test_setup_trace.py` for the reflectance in the trace.
