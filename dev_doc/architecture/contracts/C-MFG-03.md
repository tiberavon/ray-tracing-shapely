---
id: C-MFG-03
title: Removing a part's dead glass leaves its efficiency and pattern on the target unchanged within the trace noise, re-traced
parties:
  provides: manufacturability (analysis.thinning.dead_glass, remove_dead_glass, cut_profile, design_sweep, split_report, split_assembly_cost, pitch_sweep)
  relies:   the designer and the moulder deciding whether a thinner part is worth a new mould, and how a part is moulded in layers
binds: manufacturability (analysis/thinning.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_thinning.py::test_the_dead_glass_is_outside_the_beam; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_thinning.py::test_dead_glass_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_thinning.py::test_the_cut_leaves_the_strip_and_the_light; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_thinning.py::test_a_cut_that_splits_the_part_is_kept; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_thinning.py::test_a_region_inside_the_glass_is_not_cut; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_thinning.py::test_a_curved_face_keeps_its_skin; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_thinning.py::test_constrain_then_relax; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_thinning.py::test_layers_and_their_seams; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_split.py::test_the_module_cost_against_one_part; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_periodic.py::test_the_pitch_sweep
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_thinning.py::test_the_cut_leaves_the_strip_and_the_light
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-MFG-03 — dead glass cut away changes no light the trace can resolve

**Assumptions.** A scene with one designed glass and its source, a target
segment its light crosses. The design light is each ray's brightest path to
the target, when it carries at least half the ray's power (`DESIGN_SHARE`):
a Fresnel ghost, or light that came back, is not design light. A scale is
given for the cooling walls.

**Guarantees.**
- **Dead glass** (`dead_glass`) is the glass outside the design light's flux
  tubes (the bands between neighbouring rays from one point that took the
  same route, and each ray's own path) grown by a margin. Each region has its
  share of the section and of a revolved part's volume (Pappus), the faces it
  touches, and the share of the target's light that crossed it on another
  path (`stray`). A 10 × 10 slab crossed by a 2-wide collimated beam has
  exactly the two strips outside |y| ≤ 1.45 dead, untouched by stray light.
- **Removed** (`remove_dead_glass`), a skin is kept along every curved face,
  so every curved face stays exact (a singlet's S1 and S2, point for point);
  a region whose cut splits the part, or that touches no face, is kept with
  the reason. The thinned part's share of the emitted power on the target,
  and its pattern normalised to its mean, change by no more than twice what a
  trace of the element at 1.13 times the ray density changes (`invisible`),
  or the removal says so. The slab cut to its strip (labelled IN, OUT, CUT)
  sends the target exactly the same light, and its cooling wall falls from
  10 to 2.9 mm.
- **Constrain, then relax** (`design_sweep`): the most efficient design within
  the wall, the most efficient of all, and the efficiency and cycle between
  them; a design whose outline crosses itself is skipped, with why.
- **In layers** (`split_report`): a seam where a layer interface meets a TIR
  or mirror face is flagged; each layer's wall is the inscribed circle of its
  strip.
- **In parts, as a module** (`split_assembly_cost`): each part's wall,
  cycle band (`cycle_estimate`), mass and cost per piece (`part_cost`, with
  one more coating per part for its face on the gap), and the module's cost
  (`module_cost`: the parts and the assembly time at the operator's rate),
  set against the one-piece part's. The gap's faces are re-solved by
  `C-SMS-09`.
- **The pitch of a Köhler array** (`pitch_sweep`, on `C-KOH-06`'s arrays):
  per pitch the channels across, the plate's thickness (halving with the
  pitch), its wall and cycle band, the junctions' share of the étendue (the
  gap loss, growing as the pitch falls), and, traced, the far pattern's
  shape difference from the first pitch's with its noise (`pattern_sweep`);
  a pitch that does not divide half the aperture is refused.

**Not covered.** The dead glass is dead to the design light, not to its
ghosts: every part of a moulded optic carries some ghost light, so a cut
changes the stray light on the target by about `stray`, which a fine enough
trace resolves. The noise is the change of a deterministic trace with the
ray density, not a statistical error. A collimated beam's rays start at different points, so
they bound no band: the margin must cover their spacing. A thinned part's
new faces are left as moulded; a hole the skin leaves inside the glass is not cut. Layers are
stacked along one direction, as horizontal strips; the moulder's own layer
shapes and the bond between layers are not modelled.

**Checked by.** `test_manufacturing_thinning.py` and, for the module's cost,
`test_sms_split.py`, for the pitch sweep `test_kohler_periodic.py`, on cases whose answer is known. A real design (a TIR collimator's dead glass, cut and re-traced; an
RXI's) is notebook B's; a lens split in two, traced and costed, the split
assembly notebook's; a COB integrator's pitch swept, the Köhler pitch notebook's.
