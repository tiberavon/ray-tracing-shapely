# `manufacturability`

Whether a design can be moulded, and what moulding does to it, measured on
the design.

Geometric optics has no length scale. The same drawing of a collimator is a
thin lens for a small LED and a thick puck for a large one, and only the
first is cheap to mould: cooling time, and so cost, grows with the square of
the wall. This component makes moulding a measured property of a design,
alongside efficiency and étendue. Today it holds:
- the moulded materials and tolerances from Schaub et al., *Molded Optics:
  Design and Manufacture*;
- the check that a design and its material use one refractive index;
- the physical scale of a design, from a length of its scene;
- the geometry a moulder asks about, measured on the design's outline: the
  cooling wall, the wall map, volume and mass, flat faces, demoulding, the
  gate and the flow from it;
- the cooling and cycle time as a band, the process a wall calls for, and the
  cost of moulding, coating and tooling from Mäkinen's model in the
  *Handbook of Plastic Optics*, checked against his worked examples;
- an estimate of a molded part that chains all of these;
- the design-for-moulding rules as data, each with its source, threshold and
  mark, judged on the measures and on the clear aperture a trace of the
  design's light gives, and a report that starts with the scale;
- a what-if from numbers before any optic exists, with the call of the
  moulding calculator this component replaces;
- tolerances as optical errors: each tolerance a perturbation of the
  design's faces, a sensitivity and a Monte Carlo over named distributions
  against a power and pattern specification, the yield into the moulding
  cost, and the 2D decenter beside Optiland's sequential model of the
  revolved lens;
- process and environment errors as optical errors: shrink, water uptake,
  a temperature change, a moulded glass's index and sink, each a new glass,
  their effect on the light predicted to first order and always re-traced,
  and mould compensation from a measured face as sculpting edits of the
  insert;
- stray light: every path to a target read from the trace's lineage, design
  or stray against the element's design paths, with its order; the faces
  that are both critical and illuminated; finishes on a glass's faces (AR,
  black, ground) and what each removes, an AR coating with its gain and
  cost; a lip (flange) raised on a face; the same paths read from a 3D
  trace, with each event's kind; and the scatter of a rough face, from Schaub's Harvey model, traced
  as fans of rays about each specular direction, with a glass's bulk haze as
  a volume scatter, both named in a path (`scatter`, `haze`), and a rough face in 3D as
  Optiland's Harvey-Shack scatter;
- making a part thinner: the glass the design light does not use (dead
  glass), cut away with a skin kept on every curved face and re-traced
  against the part; a family of designs constrained to a wall and then
  relaxed (Schaub's "constrain, then relax"); a part moulded in layers, with
  a seam on a reflecting face flagged; Mäkinen's Fresnel trade, a moulded
  Fresnel lens's ring count against its thickness, moulding cost, traced
  transmission and the module's cost per watt;
- the part's drawing as data: drawing.json with each optical
  face's prescription (plane, sphere, conic, even asphere, Forbes, an exact
  NURBS net, a table), every tolerance with its source, the full material
  callout and the scale, the files it names checked by digest; and the
  review sheet drawn from it for moulders, with the design-for-moulding
  review on it, nothing dropped.

## Concepts this component realises

- **`KD1`** — every number says how it is known. A material's constant comes
  back as a `Constant` with its unit, its source and its mark: `cited` from
  the book's table, `assumed` for an uncalibrated engineering default, or
  `override` for the caller's own value. A blank in the table is never filled
  from a similar material: asking for it raises.
- **`KD5`** — the data is the book's, checked cell by cell against a second
  transcription. The cost model reproduces Mäkinen's worked examples from
  their published inputs, and the cycle band holds the published times it is
  fitted to.
- **`KC2`** — a design is built from its index. A `MoldedPart` pairs a
  designed element with its material and refuses the pair when the element
  was built at another index, so the optical and moulding models read one n.
- **`KD1`**, for estimates: cooling, cycle and cost are bands, never one
  number. Each cost input is a `Constant`; a fitted value is marked
  `fitted` and names the datum it is fitted to.
- **`KC3`** — the thermal properties a cooling estimate needs are physical
  parameters with their own source, kept apart from the table's values. The
  physical scale is a physical parameter too, required and never defaulted.
- **`KC4`** — the scale is made from a length with its unit, checked with
  pint, and two lengths that disagree are refused.
- **`KC10`** — a common setup's spot is read as the light delivered and as a profile on the same rays as
  the light merit (`common_setups.spot_profile`), so a design's reading and its score agree.

## Modules

| File | What it holds |
|---|---|
| `optical_elements/manufacturing/sourced.py` | `Constant`, `Override`, `ManufacturingError`; `resolve`, the rule that a missing value raises unless overridden in its own unit, with a source. |
| `optical_elements/manufacturing/materials.py` | `TABLE_4_1` (Schaub Table 4.1 as printed), `MATERIALS` and `material()`, `MoldingMaterial` (n_d and V_d from the glass code, `cauchy()`, `constant()`, `with_thermal()`, `with_index()`: a vendor's grade as its family with its own glass code and that code's source in `index_source`), `ThermalBlock` (assumed for PMMA and PC), `list_materials`, `as_molded_glass` (Schaub §5.7.1). |
| `optical_elements/manufacturing/tolerances.py` | `MOLDED_STANDARD` (Table 4.2), `MOLDED_GLASS` (Table 5.5, three grades), `PLASTIC_GRADES` (Pfeffer Table 2.3, four grades), `MOULDED_PRISM_SETS` (Mäkinen Table 8.5, three sets), `GLASS_LENS_GRADES` (Sasián Table 10.1, four grades), `FABRICATION_GRADES` (Shannon Table 6.2, three grades, with element decenter, tilt and homogeneity), `Tolerance` with its perturbation `MODES` and `limit` (a span's loose or tight end), `RECOMMENDED_DISTRIBUTIONS` (`end_point`, `parabolic`), `DISTRIBUTIONS` and `draw` (Optiland's four), `tolerance_set`. |
| `optical_elements/manufacturing/perturb.py` | `faces_of` (a glass's faces on its revolve axis: vertex, normal, vertex radius), `Perturbation` and `perturb` (a new glass with faces scaled in sag, shifted, decentered, wedged, or the index changed; the design untouched), `TRACED_MODES` and `NOT_TRACED` (with why), `tolerance_axes` (a tolerance set as the axes a Monte Carlo draws), `replace_faces`. |
| `optical_elements/manufacturing/process.py` | `ProcessError` (`scale`, `index_shift`, `sink`) and `ProcessStep` (named, with its constants, linear in its amount), `shrink`, `water_uptake` (`SWELLING_COEFFICIENT`, assumed), `temperature_change` (dn/dT cited, `EXPANSION_COEFFICIENT` assumed), `molded_glass_index`, `sink`, `sink_at_cooling_wall`; `apply_process` (a new glass, the design untouched); `insert_correction` (a measured face against a spline face, the insert's correction as sculpting edits) and `scan_to_design`. |
| `optical_elements/manufacturing/part.py` | `MoldedPart` (a designed element and its material, their indices checked), `index_at_d`. |
| `optical_elements/manufacturing/scale.py` | `PhysicalScale` (mm per design unit, its origin and what confirmed it), `characteristic_lengths` (a designed element's source, target and distance, read from its construction arguments), `scale_from_source`, `scale_from_target`, `scale_from_distance`, `scale_from`, `scale_from_scene`, `require_scale`. |
| `optical_elements/manufacturing/thermal.py` | `slab_cooling` (Mäkinen eq. 8.2), `fit_diffusivity`, `FITTED_THERMAL` and `thermal_blocks`, `cooling_estimate` and `cycle_estimate` (a `Band`: fixed time, cooling, Schaub's precision floor), `CYCLE_DATA` (the published times, each with its role), `process_band`, `layered_cooling`. `cooling_band` (eq. 8.2 over any blocks) and `cycle_from_cooling` (the cycle rule on any cooling band), for the blocks (`C-MFG-21`). `SHAPES`, `centre_share`, `series_cooling`, `shape_factor`, `shape_cooling_band`: a box's or a cylinder's cooling (Carslaw and Jaeger), eq. 8.2 times the shape factor (`C-MFG-22`). |
| `optical_elements/manufacturing/thermal_fem.py` | A part's cooling by finite elements (scikit-fem, the `thermal` extra): `revolved_cooling` (the half-section, axisymmetric), `extruded_cooling` (a profile times the slab along its length), `box_cooling` (tetrahedra, the check against the series); each gives the hottest point's and the mean's time, and the time no more than a share of the volume is above the ejection temperature (`FemCooling.time`: any share to 0.5, any ejection temperature, another diffusivity, from one run); the faces held at the mould's temperature or behind a contact length k / h_c (`contact_length_mm`) (`C-MFG-22`). |
| `optical_elements/manufacturing/cost.py` | `INPUTS` (Mäkinen Table 8.1), `MATERIAL_PRICE` (Table 8.3), `cost_inputs`, `tooling_cost`, `moulding_cost`, `coating_cost`, `capacity`, `part_cost`, `module_cost`, `cost_sensitivity`, `cost_band`, `compare`, `yield_costs` (a tolerance yield into the moulding cost, §8.9). `TABLE_8_3` and `makinen_part` (the viewfinder's six parts, cited), `TABLE_8_2`, `tooling_breakdown`, `cavity_crossovers`, `machines_for`, `yield_from_samples` (`C-MFG-21`). `MACROLENS_2010` and `HYBRID_LENSES_2010`: the two cases of Mäkinen 2010 (VTT Publications 753), as cited data. `drying` and `DRYING_TABLE`: the drying step (Shini's guideline for PC and PMMA), its hopper, air and cost per good part. |
| `optical_elements/manufacturing/estimate.py` | `estimate_part`: a molded part's cooling wall, process, cycle band, shot weight and cost band, chained. |
| `optical_elements/manufacturing/rules.py` | `RULES` (each a `Rule`: what it reads, its threshold as a `Constant`, its source, mark and action), `LENS_RULES` (Sasián §17.3's guidelines for a moulded lens element, read from `Measures.profile`, its thickness over its clear aperture; run on measures that carry one), `measure` (every measure the rules read, on a design: walls, faces, demoulding, gate and flow, the cycle and process, the features a diamond tool cuts, the mirror junctions, the diameter and thickness), `dfm_check` (findings critical first, the rules not checked with why), `features`, `mirror_junctions`, `face_name`. |
| `optical_elements/manufacturing/report.py` | `manufacturability_report`: the estimate and the rules' findings, the scale first. |
| `optical_elements/manufacturing/shell.py` | `reflector_shell` (`ReflectorShell`): a mirror made a moulded part, a shell of its wall behind the face, on the side away from the light (or, `back="filled"`, solid where the offset would fold: the trough's region grown by the wall, for an extruded trough whose arms meet in a cusp; the face's one-sided buffer, for a revolved arm that bends tighter than its wall), a `CurvedGlass` of the shell material's index with its generator declared, measured and costed as any part; `inputs` adds one metallisation; `REFLECTANCE` (protected aluminium, 0.90, assumed) for the trace; `curve_points` (mirrors sampled into one curve, a `SplineMirror` through its knots) (`C-MFG-20`). |
| `optical_elements/manufacturing/compat.py` | `assess_from_numbers` (the calculator's call, answered by these models, `source="numbers"`), `DEMO_CASES` (its three demonstrations). |
| `analysis/clear_aperture.py` | `clear_aperture`: the scene traced, the light on each surface of a glass (runs of spans without a corner), each surface's edge break, and a revolved part's clear aperture against its diameter. In `analysis` because it traces. |
| `analysis/common_setups.py` | The common setups designs are compared at (`C-ECON-01`), in mm and W: `ConcentratorSetup` (sunlight onto a 3 × 3 mm receiver, 1000 W/m² within the acceptance), `FiniteSourceSetup` (a 250 mm Lambertian source subtending ±5°, 1428.8 mm away), `IlluminatorSetup` (a 3 × 3 mm, 1 W Lambertian emitter, a 250 mm target at 1000 mm), `Envelope` (Ø 60 × 60 mm); each its étendue and ideal size, and its rays (`RaySet`, each ray with its watts; `to_rayfile` for the bridge, `to_2d` for a 2D scene); `delivered` (the power crossing a receiver or target, with its Monte Carlo noise). numpy only. `spot_profile` reads the same crossing as a profile: rings of equal area, the share inside any radius and the light merit's unevenness (`C-LIGHT-10`). |
| `analysis/design_economics.py` | `design_economics` (`CostOfLight`): a part's or a module's cost band over the traced delivered power, € per part and € per watt (`C-ECON-02`); `write_result`, `read_result` (a notebook's result record). |
| `analysis/tolerance_mc.py` | `Spec` (power and pattern shape on a receiver), `tolerance_sensitivity` (each axis alone at its limits, and springing), `tolerance_mc` (parts drawn per named distribution, at least `end_point` and `parabolic`; the yield; a few patterns kept). In `analysis` because it traces. |
| `optical_elements/manufacturing/scatter.py` | `tis` (Schaub eq. 3.28), `harvey_b0` and `harvey_tis` (eq. 3.26, 3.27), `harvey_bsdf` (eq. 3.24), `abg_bsdf` and `abg_from_harvey` (the ABg form, with the largest ratio and both TIS), the AR transmissions (§3.5.6.1), the typical roll-off and roughness. |
| `optical_elements/manufacturing/finishes.py` | `HarveyFinish` (an edge's finish: the face's TIS by branch, Rayleigh-Rice at oblique incidence [assumed], scattered as a fan whose cells are the Harvey shape's integral about each specular direction) and `BulkHaze` (Table 4.1's haze at a 3.2 mm test thickness [assumed] as μ = -ln(1 - H) / t0, a segment's loss re-emitted from its midpoint as an even fan); both deterministic; `LambertianFinish` (a frosted face: a share of each hit as a cos θ fan, part of it on the far side) and `TabulatedFinish` (a measured BSDF table's lobe), each giving its span's `scatter` in a profile (`profile_scatter`). |
| `analysis/stray.py` | `stray_scan` (each path to a target from the lineage: events by face and kind, design, direct or stray, its order; it closes on a plain trace), `design_of`, `critical_illuminated` (forward and backward traces, per face), `mitigate` (a finish on faces, the scans before and after, the paths removed, an AR coating's cost), `add_lip` (a flange raised on a flat face, revolvable). In `analysis` because it traces. |
| `analysis/thinning.py` | `dead_glass` (the design light's flux tubes, grown by a margin; each region's faces and the stray light that crosses it), `cut_profile` and `remove_dead_glass` (the cut, a bridge or a void kept with why, the thinned part traced against the element and the noise), `design_sweep` (constrain, then relax), `split_report` (layers stacked along the pull; seams on TIR or mirror faces flagged), `split_assembly_cost` (a part cut in two across a designed air gap, `C-SMS-09`, costed as a module: each part's wall, cycle band, mass and coatings, the assembly time, against the one-piece part), `pitch_sweep` (a periodic Köhler array's pitch, `C-KOH-06`: thickness, wall, cycle band, the junctions' loss and the far pattern's shape change per pitch). In `analysis` because it traces. |
| `analysis/fresnel_trade.py` | `fresnel_trade` (each zone count's thickness, cooling wall, cycle, mass, moulding cost and traced transmission onto a cell, and the module's €/W), `module_eur_per_w` (Mäkinen §8.10), `fresnel_lens_scene` (the lens and the sun's beam). |
| `ray_tracing_shapely_optiland/stray_3d.py` | `stray_paths_3d`, `design_faces`: Optiland's recorded events as face sequences to the detectors, classified the same way (in the Optiland bridge package). Given the faces (`faces_of`), each event's kind from the logged directions (`event_kinds`: refract, reflect, TIR, scatter) and the design matched by kind (`design_events`); `bare_glass` (the 2D scene's unfinished edges as glass, not absorbers); `harvey_face` (a `HarveyFinish` as Optiland's `HarveyShackBSDF`, its scatter fraction the TIS over `lobe_in_hemisphere`). |
| `analysis/process_effect.py` | `process_effect`: a process step's first-order prediction (a central difference) and the re-trace of every amount, side by side, read against the trace noise (the nominal at a second ray density). |
| `analysis/revolved_tolerance.py` | `fit_faces`, `fitted_glass` (the 2D twin), `optiland_twin` (the sequential twin), `compare_decenter`: a face decenter's image shift in 2D and in Optiland's sequential model. |
| `analysis/wall_layer.py` | `draw_wall_layer`: a wall map as coloured dots and the cooling wall as its circle, the editor's wall layer. |
| `optical_elements/manufacturing/drawing_spec.py` | `PartDrawingSpec` (part, profile, scale, material, a `SurfaceCallout` per optical span, tolerances, mechanical, datums, standard, notes, review), written as drawing.json beside profile.json and the faces' data files (`write`), each named by SHA-256; `Prescription` (`plane`, `sphere`, `conic`, `from_export`, `from_forbes`, `from_nurbs`, `table`, `from_line`: a straight span exactly as a plane, cylinder or cone; `from_span_table`: a curved span's exact curve; `for_span`: the simplest that holds), `optical_spans` (an entrance, wall or exit role with a mechanism), `review_of`, `Sourced` (`from_set`, a span's end chosen; `designer`, with a reason), `MaterialCallout`, `PartInfo`, `freeform_profile` (a free-form part: two faces given as NURBS nets or Forbes Q2D fits, trimmed by an outline), `validate_drawing` and `read_drawing` (standard library only), `DRAWING_SCHEMA`. |
| `optical_elements/manufacturing/review_sheet.py` | `review_sheet` (the discussion drawing for moulders from a drawing spec or drawing.json: the section in mm and the surface table; the tolerance grades side by side and each required rule's verdict; every finding and every rule not checked; the part in 3D when given; a PDF), `surface_table`, `prescription_text`, `tolerance_text`, `render_table_svg` (the table as SVG, no dependency), `rule_verdicts`, `sheet_text`. matplotlib imported when a sheet is drawn. |
| `optical_elements/manufacturing/read_back.py` | `read_back` (the part a toolmaker would cut from drawing.json: a sphere, conic or asphere placed at its vertex on the axis and signed by the face's sag, a table as a Hermite spline through its points and normals, straight spans exact; each face measured against the design within its prescription's budget, a table between its points too; a `BasePrism` with the design's index, ready to trace), `ReadBack`. |
| `optical_elements/glass_working/milling.py` | Glass working (stream 43): `MilledGlass` (a designed glass and the grooves milled into its flat faces, kept as a recipe: its base's recipe and the grooves, rebuilt from them; the floor `G1`, the walls `G1-a` and `G1-b`, blockers left ground unless black or polished; the base's design paths kept; refused, with the reason, before it exists: no such flat face, a size not positive, a groove wider than the face or so deep it reaches another face), `groove_profile` (the cut on a profile), `GrooveError`. |
| `optical_elements/glass_working/tolerance_cost.py` | A glass part's tolerances as cost factors (Williamson, *Field Guide to Optical Fabrication*, "Realistic Tolerances"): the table's two columns (`willey_durham`: 1 + k/tolerance; `nelson`: power laws), each cell kept as printed with its unit, a blank cell refused, not filled from the other column; `cost_factor` (cited), `tightening` (the ratio of two factors), `material_factor` (the table's materials, else an `Override` with its source), `relative_cost` and `set_cost` (a `ToleranceSet` priced entry by entry, mm converted to µm, what cannot be priced listed with the reason; the product marked assumed, its driver named); `CAPABILITIES` (a precision saw's cut, wax blocking and contacting of an angle, gauge limits); `blocking_discontinuity` (R/φ_eff against the 0.87-1.1 price step). |
| `optical_elements/glass_working/edge_chipping.py` | The load that chips a glass edge and how far a load's chip reaches (Suratwala, *Materials Science and Technology of Optical Fabrication*, 3.1.1.2): P = T_e d_e (eq. 3.7); `edge_toughness` (Table 3.1's measured values: FS, BK7, LHG8, LG770, cited; else an `Override`); `estimated_edge_toughness` (eq. 3.8 from K_Ic and E with their source, marked fitted: about twice the measured value for fused silica); `relative_edge_toughness` (Fig. 3.7b, 58°-120°, past it refused or floored at the 120° value, assumed); `chamfered_edges` (180° − θ and α + θ); `edge_chip` (load per mm and a load's reach). |
| `optical_elements/glass_working/prism_tolerances.py` | A prism's tolerance set (Williamson's *Specifications Checklist*): `PrismTolerance` (name, kind, value, faces, source), `refractometer_prism_tolerances` (the critical-ray prism's angles, pyramidal error, dimensions, each face's figure and scratch-dig, bevels, groove; defaults chosen for the example); `price_prism` (Willey and Durham's rows, each kind at its tightest; angle and pyramidal as the lens's wedge, dimension as its diameter, marked assumed; bevel and groove not priced); `process_for` (the process that holds an angle, wax blocking or contacting, and the coarsest gauge that verifies it). |
| `optical_elements/glass_working/polishing_time.py` | Polishing time by Preston's equation (Suratwala, eq. 1.3): `preston_coefficient` (section 2.2's ceria coefficients, FS/BK7/SF6 on pitch, FS on polyurethane as a band, cited; else an `Override`), `removal_rate` (µm/h; 0.3 psi cited, 0.8 m/s assumed), `removal_depth` (Williamson: 2× the last grit, or 1.4× the damage's bound), `polishing_time` (hours per face, and per part over the parts on a block, assumed). |
| `optical_elements/manufacturing/geometry.py` | `outline_polygon` (valid or refused), `cooling_wall`, `wall_map`, `volume_mass` (a free-form part's from its measured `Free` declaration), `planarity`, `demould`, `gate_edge`, `flow_path_min_wall`. |

## What it needs from elsewhere

Nothing from the analysis layer: the package needs no trace and imports no
`analysis` module. The clear aperture, which needs a trace, is in `analysis`
and imports the package, not the other way round. It reads a designed element's `refIndex`, `cauchyB`, its design paths
and functional labels, and its
scene's `simulate_colors`; its construction arguments (recorded by
`BaseSceneObj`), its outline (`core.glass_spans.outline_coords`) and its
generator (`optical_elements.generators`); and, for a scale, pint through
`optical_elements.units`, imported only then.

## Promises this component makes and relies on

| Contract | This component's part |
|---|---|
| `C-MFG-06` | **Owns** it. The materials are Table 4.1 cell by cell; n_d and V_d come from the glass code; the tolerances are Tables 4.2 and 5.5, Pfeffer's Table 2.3 and Mäkinen's Table 8.5 as printed. |
| `C-MFG-08` | **Owns** it. No silent proxy: a missing constant raises, an override needs its unit and source and is recorded; a molded part's element and material share one index. |
| `C-MFG-01` | **Owns** it. The cooling wall is the section's largest inscribed circle (a slab t → t, a disc r → 2r, the RXI's ring), and a revolved part's inscribed sphere, on or off the axis. |
| `C-MFG-12` | **Owns** it. Every geometry measure refuses a self-crossing outline by name, with where it crosses. |
| `C-MFG-02` | **Owns** it. Cooling, cycle and cost are bands, every input with its source and mark; a bare number, a wrong unit and a missing block or price are refused. |
| `C-MFG-07` | **Owns** it. The cycle band holds the published times it is fitted to (Mäkinen Fig. 8.4 and Table 8.3, Schaub's 45–90 s), and reports the ones it is compared with. |
| `C-MFG-15` | **Owns** it (and §8.10's Fresnel trade: Fig. 8.16 from its inputs, the trend traced). The cost model reproduces Mäkinen Tables 8.1, 8.4 (from 8.3) and 8.2's four-cavity row, and §8.9's yield-to-cost. |
| `C-MFG-10` | **Owns** it. A tolerance Monte Carlo names its distributions and runs at least `end_point` and `parabolic`; each tolerance is a named perturbation, or listed as not traced with why; the 2D twin's decenter is Optiland's. |
| `C-MFG-04` | **Owns** it. A first-order prediction of a process or environment error is never reported without its re-trace and the trace noise; every step carries its constants' sources; an insert correction closes in one iteration. |
| `C-MFG-09` | **Owns** it. A stray scan's paths add up to a plain trace's flux; each is design, direct or stray against the element's design paths, with its order; a flange's TIR path is found, flagged by `FLANGE_TIR` and removed by black paint; the same paths are read from a 3D trace. |
| `C-MFG-03` | **Owns** it. Dead glass cut away (a skin kept on the curved faces, a bridge kept) changes the target's power and pattern by no more than twice the trace noise; a sweep picks the best design within a wall and says what relaxing it buys; a seam on a reflecting face is flagged; a part split in two is costed as a module against the part in one; a Köhler array's pitch is swept against its cycle and its junctions' loss. |
| `C-MFG-13` | **Owns** it. `tis` and `harvey_b0` reproduce Schaub's worked example (b0 = 0.07906 and 0.79062 sr^-1, TIS = 0.0894 %); the ABg conversion states its largest ratio and both TIS. |
| `C-MFG-17` | **Owns** it. A Harvey face's fan carries its TIS and a hazy segment's fan its exp(-μ L) loss, from deterministic cells; a lambertian face (`LambertianFinish`) scatters its fraction in a cos θ fan, and a measured one (`TabulatedFinish`) by its BSDF table; the rays made at the event carry what arrived; a scan names `scatter` and `haze`. Each finish object gives its span's `scatter` in a profile (`profile_scatter`, `C-PROFILE-01` 1.6). |
| `C-MFG-18` | **Owns** it. A 3D scan names each event's kind from the logged directions and matches the design by kind; `bare_glass` traces the 2D scene's unfinished edges as glass (the flange's TIR path met in 3D); a rough face scatters its TIS into the hemisphere. |
| `C-MFG-11` | **Owns** it. A what-if from numbers keeps the calculator's call and gives its three demonstrations' findings with the corrections: no flange-TIR from the type alone, no PMMA proxy, no regional factors. |
| `C-MFG-16` | **Owns** it. Each rule names its source, threshold and mark; a threshold changes only by an `Override` in its unit; a rule not checked says why; the clear aperture is traced. |
| `C-MFG-05` | **Relies** on it (`nonimaging_design` owns it: the export sits beside the scan fit it inverts). A face handed to the toolmaker carries its sag and normal residuals and its best-fit sphere, and is refused above tolerance; the metrology plan's two traces and run-out come with it. |
| `C-MFG-19` | **Relies** on it (`optiland_scene_bridge` owns it: the fit runs on Optiland's Forbes bases). A free-form face, or a face of revolution, handed over as a Forbes surface carries its sag and normal residuals and is refused above the export's tolerance. |
| `C-DRW-02` | **Owns** it. Every optical span of the profile has a prescription a toolmaker can cut from, and only those; a fit outside its tolerance is refused; a net or table goes to a data file named by its digest. |
| `C-DRW-03` | **Owns** it. Every tolerance on the drawing names its set and cell (a span's end recorded) or is the designer's with a reason; a bare number is refused. |
| `C-DRW-04` | **Owns** it. The design-for-moulding review travels with the drawing; the review sheet shows each required rule's verdict, every finding and every rule not checked, with why. |
| `C-DRW-05` | **Owns** it. The material callout has its type, manufacturer and grade, and the fixed notes. |
| `C-DRW-06` | **Owns** it. No drawing without a `PhysicalScale`; drawing.json is in mm. |
| `C-MFG-20` | **Owns** it. A moulded reflector is a shell behind the mirror, valid or refused, costed with one metallisation; its reflectance is the trace's. |
| `C-ECON-01` | **Owns** it. The common setups are stated once, in mm and W; their sizes are the étendue's, their rays carry the setup's power, a change is recorded with the result. |
| `C-MFG-21` | **Owns** it with `blocks`: the cost model's factors as blocks, each giving its function's numbers; Table 8.4 through the presets and §8.8's one-coating variant. |
| `C-MFG-22` | **Owns** it: a thick part's cooling beyond the plate, the box and cylinder series and the finite elements on a section, checked against each other. |
| `C-ECON-02` | **Owns** it. A cost per watt divides a cost band by a traced delivered power with its noise, never by an ideal one. |
| `C-DRW-07` | **Owns** it. A part read back from the drawing's prescriptions is the design within each face's budget, and traces as it; a face the drawing does not place, or one outside its budget, is refused. |
| `C-DRW-08` | **Owns** it. The drawing spec imports no CAD and not Optiland; drawing.json is checked with the standard library. |
| `C-MFG-14` | **Owns** it. A measure in mm needs a `PhysicalScale` from a length of the scene; no default; disagreeing lengths refused. |

## How it is shipped

Core package, under `optical_elements`. It imports without the radiometry
extra; making a `PhysicalScale` needs it (pint).
