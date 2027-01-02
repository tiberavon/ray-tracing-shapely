# `optiland_scene_bridge`

Taking a 2D outline designed here and building it as a 3D solid in
Optiland, a separate ray-tracing library, so the design can be traced in
three dimensions — and reading the solid back out as a labelled 2D outline.

## Concepts this component realises

- **`KB7`** — the bridge. `build_faces_from_profile` reads a `profile.json`
  — the outline of a designed element, span by span, with each span's role,
  mechanism and exact outward normal — and builds one Optiland surface per
  span, placed in 3D by `span_outward_ray`. `ExtrudedPolygonSolid` wraps the
  faces as one compound component. The direction is chosen from the span's
  stored normal, not recomputed from neighbouring points, because a sharp
  corner has two different normals and averaging them places the face
  wrong. `import_from_optiland` is the same mapping run backwards: it reads
  each live face's width and placement and rebuilds the outline's points
  and normals, so a face that was moved or resized in 3D — by hand, or by
  an optimiser — comes back moved. What a face cannot carry (the span's
  name, role and mechanism) it takes from the profile the solid was built
  from. `interior_index` reads the glass's refractive index off the faces,
  because `profile.json` has no field for it.

- **`KB7`, for round elements.** A profile declared as a *revolution* — a
  lens, a cone — carries half of its cross-section, from the axis back to
  it. `RevolvedProfileSolid` turns each span of that half into one of
  Optiland's exact surfaces of revolution: a lens face becomes a
  sphere-shaped surface, a flat face a disc or a ring, a straight edge a
  cylinder or a cone wall. Which side of each surface is glass is read
  from the outward normal stored in the profile, compared with how
  Optiland orients that surface, and every stored point and normal of a
  curved face is checked against the surface built from it. A designed
  face (a spline edge in 2D) becomes a `SplineRevolutionGeometry`, an
  even asphere an `AsphereRevolutionGeometry`, and a face that does not
  reach the axis a zone. The result is then checked to
  be a closed solid by the bridge's versions of `Volume()`'s two checks,
  which the extruded solid cannot pass, cast from a point the profile
  proves is inside (`Volume()`'s own guess misses a steep meniscus:
  `KW-OPTILAND-04`), sampling every rim a face has and none at a cone's tip
  (`KW-OPTILAND-06`, `KW-OPTILAND-07`). Built from the same numbers, the solid traces
  identically to Optiland's own `Lens`, ray for ray — that is the test.
  `axis_frame` gives the map between the profile's 2D coordinates and the
  solid's own frame (the axis becomes z; the outline's plane, x–z), and the
  solid's `cs` places that frame in the world, as a `Lens` is placed.
  `scene_placement` is the placement that puts the solid where its 2D scene
  had it, under the same plane mapping as the extruded prism, so two lenses
  from one 2D scene — or a lens and a prism — keep their relative places in
  3D. Checked on a two-lens system with the second lens decentred and
  tilted: in the plane, every exit ray agrees with the 2D trace of the same
  scene; out of the plane, the pair traces like two placed Optiland lenses.
  `source_cs` places sources on or at an angle to the placed axis.
  `import_from_optiland` reads a revolved solid back the same way as an
  extruded one, from each face's live radius, aperture and position relative
  to its solid. Its renderers draw the same live faces at the solid's
  placement.

- **`KB7`, for round mirrors.** A revolve profile with `body: "sheet"` —
  a paraboloid, ellipsoid, hyperboloid, sphere or cone exported from 2D
  mirrors — becomes a `RevolvedProfileSheet`: one Optiland mirror
  (`ReflectiveComponent`) per span, on the same exact surfaces of
  revolution, placed and named as a solid's faces are, with no volume
  (`C-BRIDGE-12`). Each span needs a reflectance. Every meridional ray
  ends where the 2D trace of the same mirrors says it does. A span that
  does not reach the axis becomes a zone, and `symmetry.azimuth_deg` cuts
  the sheet to a range about its axis (the upper half of a projector
  headlamp's reflector), both on `CutConicGeometry`.

- **`KB7`, for plates.** A flat mirror or absorber in a plane containing the
  2D section's axis, perpendicular to the 2D plane (a headlamp's shade, an
  LED's board), is a `PlanarPlate`: one face on `PolygonPlaneGeometry`,
  standing on its 2D segment, with an outline the caller gives
  (`C-BRIDGE-13`).

- **`KD5`, a third tracer.** A collimator designed here is traced three
  ways: in 2D, revolved in Optiland's non-sequential engine, and in
  Optiland's *sequential* engine — the one used for imaging lenses, which
  follows a fixed order of surfaces and computes focal lengths. The last is
  built not from a profile but from the element's designed faces
  (`P-DESIGNED-FACES`), so it shares no geometry code with the other two.
  `fit_even_asphere` fits a face that reaches the axis as a conic plus
  polynomial terms, on its points and its slopes together;
  `fit_meridional_polynomial` fits a curved ring face as a polynomial in a
  frame tilted to its chord. Each fit reports its worst sag and slope error.
  The sequential engine cannot describe a cone wall, so the ring channel is
  built for meridional rays only — rays in a plane through the axis — with
  each cone a plane tilted to its line. A ray from the source leaves
  parallel in all three tracers, and the sequential engine's focal length
  agrees with the size of the source's image in 2D.

- **`KA1`** — each span's role and mechanism decide what kind of Optiland
  surface it becomes. An *entrance* that *refracts* is a refracting face; an
  *absorber* is an absorbing one. A combination with no mapping is an error,
  not a guess. A *reflecting* span also needs a reflectance — the fraction
  of light the mirror returns — which `profile.json` does not record; it is
  passed as `reflectances={"H": 0.95}`, and a reflecting span without one
  raises rather than becoming a perfect mirror nobody asked for. On the way
  back the same vocabulary is kept: the import produces a `profile.json`,
  not a bare list of corners, and `BasePrism.from_profile` (in
  `nonimaging_design`) turns it into a 2D element whose edges keep their
  names. Rebuilt from corners alone, every edge would come back called `0`,
  `1`, `2`, and *"the measuring surface"* would no longer resolve to
  anything; rebuilt from the profile, `find_edge_by_functional_label("M")`
  still finds it, with its role and mechanism attached.

- **`KD3`** — where the solid is incomplete, that is stated rather than
  smoothed over, and checked rather than trusted. By default the extrusion
  has no end caps: it is a set of walls with no floor or ceiling in the
  extrusion direction. Every source built by the helpers here aims across
  the walls and never toward the missing ends, so the gap is never reached
  — but a source tilted even slightly toward them loses light through the
  opening, and the tracer reports clean energy conservation because the
  escaped rays are simply gone. This was reproduced deliberately, with a
  tilted source, rather than reasoned about. Two things now answer it.
  `end_caps="refract"` or `"absorb"` closes both ends with a flat face cut
  to the exact outline (a polished glass end, or a blackened one), built
  from the same points as the walls so the edges meet exactly. And
  `check_containment(result)` reads the finished trace's event log — the
  record of where each ray went — and reports every ray whose path passed
  through where a cap would be. On the tilted-source reproduction the rays
  the check flags on the open solid are exactly the rays an absorbing cap
  stops on the closed one, so each confirms the other.

- **`KD13`** — where Optiland itself is wrong, the bridge says so by id.
  Its closed-solid check is not Optiland's `Volume()` but the bridge's own
  version of its two checks, because `Volume()` rejects three kinds of
  closed solid the bridge builds: a steep meniscus (`KW-OPTILAND-04`), a
  cone tip on the axis (`KW-OPTILAND-06`), and a conic zone
  (`KW-OPTILAND-07`). Each entry carries the Optiland change that would
  make the bridge's version unnecessary. Where a workaround would hide a
  defect instead, there is none: on Optiland 0.7.0 a ray could re-hit a
  mirror it just left near the world origin (`KW-OPTILAND-05`, solved
  upstream in 0.7.1, the bridge's least version), and the tests and
  `C-BRIDGE-12` kept mirrors away from it rather than nudging rays.

- **`KC7`** — the bridge never imports the viewer. Scene assembly runs
  headless, in batch, on machines with no display; a dependency on the
  interactive 3D view would break that at import time, before any work
  started. The renderers for the solid live in a separate file and are
  registered against it from outside.
- **`KC10`** — a nonimaging design is traced in 3D with its LED's chip and dome, lenses after it as solids,
  and shaped on the light that reaches the target (`nonimaging_on_light`); the spot and the field are read
  from the same rays (`setup_trace`).

## Modules

| File | What it holds |
|---|---|
| `ray_tracing_shapely_optiland/scene_bridge.py` | Out to 3D: `build_faces_from_profile`, `face_from_span`, `span_outward_ray`, `build_end_caps`, `ExtrudedPolygonSolid`. Checking a trace: `check_end_cap_crossings`, and `ExtrudedPolygonSolid.check_containment`. Back to 2D: `import_from_optiland`, `interior_index`. Extrusion is built along one fixed axis from straight two-point spans and spline spans (an exact `ExtrudedSplineGeometry`, its samples and normals checked against it); `span_names` gives a repeated label a distinct name (`RIM`, `RIM-2`); `ExtrudedPolygonSolid(cs=, name_prefix=)` places the solid, every face relative to `cs`, and prefixes its component names (`C-BRIDGE-19`). A revolve profile is passed on to `revolve.py`. Anything else raises `NotImplementedError` rather than approximating. `ExtrudedProfileSheet`: an extruded mirror sheet (`export_sheet_profile` with an `Extrude`): one `ReflectiveComponent` per span, a line or an exact spline face, optionally closed at its ends by flat mirrors cut to the section (its spans joined end to end, the aperture closing it), so that a trough keeps each ray's projection on the section as in 2D (`C-BRIDGE-22`). |
| `ray_tracing_shapely_optiland/sweep.py` | The swept half (`C-BRIDGE-25`): `SweptProfileSolid`, a round pipe from a sweep profile, its runs cylinders, its bends `TorusSectionGeometry`, its input a disc, its tip's spans revolved about the last run's axis by `surface_from_span`; every face from its label's span (mechanism, finish, scatter), the solid's rims checked to meet (a torus section's two end circles included) and its parity checked from the centre line. `sweep_frames`, the centre line walked. |
| `ray_tracing_shapely_optiland/revolve.py` | The revolved half: `axis_frame`, `scene_placement`, `cs_from_axes` (a frame as Optiland's Euler angles, checked), `surface_from_span` (one span to one exact surface, placed and oriented), `build_revolved_faces`, `interior_point` (where the closed-solid check starts), `RevolvedProfileSolid`, `RevolvedProfileSheet` (revolved mirrors, no volume), and `import_revolved_from_optiland`, which `import_from_optiland` calls for a revolved solid. |
| `ray_tracing_shapely_optiland/sources.py` | A source specification (`P-SOURCE-SPEC`) as an Optiland source: `build_source_3d` (its coordinate system and config, the one Optiland source with the spec's emission law), `add_source_3d` (which also takes a `rayfile` spec: the file it names, checked, every record traced), and `scene_to_world`, the scene frame (a, b, c) to the world (a, c, b). The frame goes through `revolve.cs_from_axes`, which `scene_placement` uses too. A measured LED: `RayfileSource` (an `ExtendedSource` emitting a rayfile's records in order, with their flux; `KW-OPTILAND-08`), placed by `rayfile_frame`, added by `add_rayfile_source_3d`. |
| `ray_tracing_shapely_optiland/events.py` | `split_rays`: an Optiland event log cut into one `RayRecord` per ray (its source, the faces it hit, how it ended, its points, directions and flux). A record's direction at an event is the one it arrives with, so a ray's last free segment starts at its second-to-last point. numpy only: the snapshot, the agent tools and the comparison read the log through it. |
| `ray_tracing_shapely_optiland/invariants.py` | What a 3D ray keeps inside an optic with a declared generator: `Frame` (an extrusion along world y, or a revolve's axis; a world point back to the section), `media` (the index at a point, from the 2D glass outlines), `ray_invariants` (p₃ = n d_y, or h = n ((X − A) × d) · u, segment by segment, an event's direction being the arriving one), `check_invariants` (`InvariantReport`: the worst drift along a ray, and the largest invariant met), `C-SYM-06`. `run_frames` and `sweep_invariants` (a swept pipe: h about each straight run's axis, passage by passage; `Frame.of` refuses a bent pipe, `C-BRIDGE-25`). `guide_end` (a light guide's ray: `never` entered, `back` out through the input face, `out`, `lost`) and `skew_table` (`SkewTable`: rays in bands of their launch invariant, each band's launched flux by how it ended; why a cone tip fails in 3D). |
| `ray_tracing_shapely_optiland/rayfile_led.py` | A maker's rayfile as the LED a design on the light is traced with (`C-SOURCE-08`): `RayfileLed`, the file's rays placed by its apparent source (its height, or the source itself, or the origin) about the origin along +b, the records where a spec placed alike puts them; no part added, the set carrying 1 W; its étendue a Lambertian disc's of the apparent diameter. The block `rayfile_led` (in `light_blocks`) makes it. |
| `ray_tracing_shapely_optiland/compare.py` | `compare_2d_3d`: the same meridional rays traced in 2D (each alone, its brightest branch) and as 3D pencils (the source spec's `pencil`), faces named `<component>.<label>` on both sides (`span_at`: the profile span nearest a 2D hit), compared ray by ray; `Comparison.summary()` keeps the worst differences and the rays that differ. The same in three steps, each with plain-data results: `trace_2d_main_path` per ray, `trace_pencils_3d` (all the pencils in one trace, kept as `PencilRay3D`), and `compare_paths`, the table. `compare_slice_3d`: each kept ray of a rayfile slice in 2D against its own record traced unturned in 3D, by exit angle from the axis (`C-SOURCE-03`). Headless. |
| `ray_tracing_shapely_optiland/datum.py` | A scene's symmetry axis as a 3D datum frame (`datum_cs`, the frame `scene_placement` gives a profile revolved about it). `place` puts an element on it with the six rigid offsets, in-plane ones with the section's signs, the datum its `reference_cs`, so moving the datum moves every element. `offsets_of` reads them back, and `relink` re-shares a datum that a save copied per component (`KW-OPTILAND-10`). `assembly_invariants`: the skew invariant h along each ray about the axis, its changes charged to the component met, the per-element spread (`C-BRIDGE-17`, `C-BRIDGE-18`). |
| `ray_tracing_shapely_optiland/compare_jobs.py` | The comparisons from profile files alone, as jobs an executor runs anywhere (`C-BRIDGE-15`; for a slice, `slice_2d_job`, `slice_3d_job` and `slice_of`, `C-BRIDGE-16`): `trace_2d_job` (the 2D main paths through the sections `BasePrism.from_profile` rebuilds, and the mirrors `mirrors_from_sheet_profile` rebuilds from a sheet; no Optiland) and `trace_3d_job` (the pencils through `RevolvedProfileSolid`, `ExtrudedPolygonSolid` or `RevolvedProfileSheet`). `check_profile`, `optics_2d`, `components_3d`: a solid profile (given its index) or a sheet (given its reflectance) built in each engine. |
| `ray_tracing_shapely_optiland/comparison_flow.py` | `Compare2D3DFlow`, the comparison as a flow an agent drives (`compare_2d_3d` kind, registered by `agentic.register()`): profiles with their indices, rays or fans, options, executor; an estimate over a minute asked first; the two traces as jobs followed by their handles; the summary as its result, the per-ray table as `rays.json` (`P-COMPARISON-RUN`). Runs on the core's flow machine, so this distribution depends on the core's `flows` extra. |
| `ray_tracing_shapely_optiland/slice_comparison_flow.py` | `SliceCompareFlow`, a rayfile's 2D slice against its own records in 3D as a flow (`compare_slice_3d` kind, registered by `agentic.register()`, `C-BRIDGE-16`): the comparison flow's boxes, with the rays replaced by a sliced rayfile source a profile carries; its jobs `compare_jobs.slice_2d_job` and `slice_3d_job` on any executor, the rayfile sent with them; the table as `slice.json`, the summary banding the exit-angle difference by h. |
| `ray_tracing_shapely_optiland/per_die.py` | `per_die_maps_3d` (`C-KOH-09`): each die of a source traced alone, in chunks of `sweep_jobs.revolved_chunk_job` with its `map` (the watts on each pixel of a plane, tallied as the rays cross it) and any free-form `plates`, to one irradiance map a die with its noise. |
| `ray_tracing_shapely_optiland/kohler_pair.py` | `pair_components`: a `SeparableKohlerPair`'s two plates as `FreeformPlateSolid`s, plate 2 lenslets down and shifted or turned by `datum.place` (`C-K3D-06`). |
| `ray_tracing_shapely_optiland/shell.py` | `ShellDomeSolid`: a `ShellDome` as a glass solid of three faces, whatever its cells' number: `DomeFaceGeometry` (an inner or outer face, met by marching its level function) and `DomeFootGeometry` (the cone between them) (`C-KOH-08`). |
| `ray_tracing_shapely_optiland/grooved.py` | Mirrors of revolution with radial V grooves (Chaves §12.7): `GroovedReflective`, a `ReflectiveComponent` whose reflected ray is turned over across its meridian plane, with the light that meets one wall sent its own way; `groove`, which grooves a revolved optic's mirror face in place (`C-RETRO-01`). |
| `ray_tracing_shapely_optiland/kohler_patches.py` | A separable Köhler plate traced under a far rectangular source (`trace_plate`, `PlateTrace`: its irradiance on a plane, its lost light by where it entered), and beside its patch sum (`patch_prediction_3d`, `C-K3D-05`). |
| `ray_tracing_shapely_optiland/eye_jobs.py` | An eye's exposure as a sweep (`C-EYE-08`): `eye_chunk_job` traces a chunk of a revolved part lit by a lambertian disc or square (`lambertian_square_rays`), every path recorded, and reduces it to its `PupilImages` (compact: nonzero pixels) with the light's bookkeeping (launched, missed the part, reflected at the entrance, back, out and out by face, lost); the input face is the span labelled `IN` (a light pipe's, whatever its shape and place), else the one on a = 0; light that misses the part is kept or, with `missed: "absorbed"`, stopped by an ideal housing before the pupil; `merge_chunks` adds chunks; `EyeSweepSpec` makes a configuration its chunks (at most 100 000 rays, 1.4 GB, `MEASURED_MEMORY_MB["eye_chunk_job"]`) and its merge (the worst E and L per field, per watt launched and entered; curves against the angle). `diffuse_faces` frosts the faces beyond a point along the axis, standing in for a diffuser in the profile. |
| `ray_tracing_shapely_optiland/span_scatter.py` | A span's scatter carried to its face, and a solid that would absorb every ray refused (`C-BRIDGE-24`): `apply_span_scatter` (a span's `scatter` as Optiland's `LambertianBSDF`, the Harvey-Shack lobe of `stray_3d.harvey_face`, or `TabulatedBSDF` on a measured table found from the profile's folder, each with its scatter fraction), `check_transmitting` (no solid whose every span has no mechanism), `build_report` (a solid's absorbing and scattering faces). `RevolvedProfileSolid` and `ExtrudedPolygonSolid` call them: their `scatter`, `build_report` and `base_dir`. |
| `ray_tracing_shapely_optiland/sweep_jobs.py` | A revolved scene's chunk traced to a far-field tally (`C-BRIDGE-23`): `revolved_chunk_job` (profile files, absorbers and a source in, a seeded chunk through `components_3d`'s optics in Optiland's non-sequential engine, a `FarFieldTally` out), `lambertian_source` (a disc, or claim 8's emitting hemisphere, on Optiland's keyed generator, on the axis or moved off it by `x_mm`), a base absorber; `RevolvedSweepSpec`, a `flows.sweep.SweepSpec` whose subclass gives only the scene; `trace_here`, a configuration traced in this process, the reference a remote run is checked against bin for bin; `record_paths`, a sample of the sweep's own rays recorded as they are traced, and `render_paths_3d`, which draws them over the parts. |
| `ray_tracing_shapely_optiland/plate.py` | `PlanarPlate` and `segment_placement`: a flat polygonal mirror or absorber standing on a 2D segment. |
| `ray_tracing_shapely_optiland/geometry.py` | `PolygonPlaneGeometry`, a flat surface bounded by any polygon — the end cap's shape, which Optiland's own flat surfaces (a rectangle or a disc) cannot take. `CutConicGeometry`, Optiland's conic with a central hole and an azimuth cut. `SplineRevolutionGeometry`, a surface of revolution whose meridian is a 2D spline edge, exact, NumPy only. `AsphereRevolutionGeometry`, the even asphere of revolution (the 2D asphere edge revolved): a ray's meeting points found in its own parameter, where the sag is a smooth function of the squared radius, bracketed within the surface's radius and sag bounds and split where the ray turns, so two close crossings are found; exact normals; NumPy only. `TorusSectionGeometry`, a section of a torus (a pipe's bend): its quartic solved for every ray at once as a companion matrix's eigenvalues, polished by Newton's method, in units of the torus's size about the ray's point nearest its centre; the roots within the section's angle kept; exact normals; its rims its two end circles (`rim_points`) for the closed-solid check (`C-BRIDGE-25`). `ExtrudedSplineGeometry`, a 2D spline edge swept along a straight line over a length: a ray's hit the root of one cubic per segment, the normal the curve's, n_geom turned into the solid by `flip`; NumPy only (`C-BRIDGE-19`). These three find a hit by bracketing and bisection, and none counts a hit nearer than `SPLINE_SELF_HIT` (1e-11 of the ray origin's largest coordinate, at least 1 mm) along the ray: at grazing incidence a root's rounding, divided by the incidence's cosine, put the surface a ray had just left a few ulps ahead of it, past Optiland's own self-hit threshold, and a ray totally reflected there bounced on the spot until it was given up (a third of a PMMA DTIRC's outer rays; `test_spline_revolution.py::test_a_ray_reflected_at_grazing_incidence_does_not_meet_the_surface_it_left`). A ray through a knot is found: each segment's knots are the knots themselves, not its cubic's rounding of them (the two segments at a knot had disagreed on its side by an ulp, and neither bracketed the ray), and a bracket starting exactly on its root returns it (halving had walked away from a zero); `test_extruded_sheet.py::test_a_ray_through_a_knot_meets_the_spline`. `BSplineSurfaceGeometry`, a B-spline height field read from the library's dict: the nearest hit by bracketing and bisection, then one Newton step in Optiland's backend, so that under TorchBackend the hit and the normal are differentiable in the control heights; only the control heights acting at a point are evaluated, and a ray is sampled by the knot spans it crosses, so a grid of a few hundred a side traces as fast as a small one; with a `trim` polygon, only the surface over it (roots outside passed over); folded (a knot of multiplicity p) or stepped (p + 1: the SMS 3D Köhler's lenticulations, `C-K3D-04`) as readily, and reflective in Optiland's `ReflectiveComponent` (the XR Köhler's mirror, `C-K3D-02`) (`C-BRIDGE-20`). |
| `ray_tracing_shapely_optiland/freeform.py` | `FreeformPlateSolid`: a glass plate whose top is a B-spline height field over its rectangle, with a flat or B-spline bottom (below the top point by point) and four flat sides cut to the faces' edge curves; placed by `cs`, its heights optionally a tensor to optimise, a `coating` in place of the Fresnel split (`C-BRIDGE-20`); with `SeparableKohlerArray`'s faces, the separable Köhler plate (`C-K3D-01`). `FreeformLensSolid`: two B-spline height fields trimmed to one outline, meeting there on a thin edge, no sides: the SMS 3D thin-edge lens fitted (`C-SMS3D-03`). |
| `ray_tracing_shapely_optiland/freeform_export.py` | A designed face as a Forbes surface for Optiland's sequential engine and the toolmaker, beside `export_surface`'s even asphere: `export_forbes_q2d` (a free-form face, optionally cut to a region) and `export_forbes_q` (a 2D face of revolution, its vertex and axis the scan fit's), each a least squares on sag and slope over Optiland's own basis (one coefficient at a time), the orders the fewest of a ladder within tolerance, read back through Optiland's geometry on more points than the fit and refused above 1 µm / 200 µrad unless `accept`, a fold or a jump named (`ForbesExport`: `geometry`, `surface_kwargs`, `to_dict`, `describe`; `C-MFG-19`). |
| `ray_tracing_shapely_optiland/sequential_freeform.py` | Exported free-form faces in Optiland's *sequential* engine: `SequentialFace` (`nurbs`, `forbes`, `plane`; its rectangle and region), `sequential_system`, `trace_sequential` (rays in the design's own frame, any direction; each hit checked against its face, since Optiland's NURBS clamps a ray off its patch to the patch's edge without a word: `valid`, `left`; `C-BRIDGE-21`); `face_grid` (a face as a grid of design-frame points read from the system's own geometry, NaN off its region: for a picture). A check of exports, not a scene. |
| `ray_tracing_shapely_optiland/sequential_collimator.py` | A point-source collimator in Optiland's *sequential* engine, a third reference beside the 2D and non-sequential traces: `fit_even_asphere` (a designed face reaching the axis as a conic plus asphere terms, fitted on sag and slope), `central_channel_optic`, `fit_meridional_polynomial` (a designed curve as a polynomial in a tilted frame), `ring_channel_optic` (cavity wall and exit face as tilted planes, the TIR face a polynomial mirror: meridional rays only), `trace_from_focus`. Not part of the profile path: it is built from the element's designed faces, not from a profile (`P-DESIGNED-FACES`). |
| `ray_tracing_shapely_optiland/visualization/renderers.py` | `ExtrudedPolygonRenderer2D` and `3D`, drawing the extruded solid in Optiland's viewers, caps included, a spline face as a strip of quads; `FreeformPlateRenderer3D`, a free-form plate with its B-spline top as a grid of quads at the live heights; `RevolvedProfileRenderer2D` and `3D`, drawing a revolved solid from its live faces at its placement; `RevolvedProfileSheetRenderer2D` and `3D`, the same for a revolved sheet; `SweptProfileRenderer3D`, a swept pipe: its tube carried along the centre line, its input disc and its revolved tip; `PlanarPlateRenderer2D` and `3D`, a plate's outline. |
| `ray_tracing_shapely_optiland/irradiance.py` | A 3D trace's light on a plane: `exit_rays_3d` (the last free segment of every ray that escaped or reached a detector, back in the scene frame) and `irradiance_map_3d` (those binned by the core's `irradiance_map`). `disc_profile` (`DiscProfile`): the light a detector took on a disc from one side, in rings of equal area normalised to the disc's mean, and the mean within a smaller radius over it (a revolved optic's hotspot, `C-KOH-05`). numpy only. |
| `ray_tracing_shapely_optiland/setup_trace.py` | A common setup in 3D (`C-ECON-01`): `trace_setup_3d` (a `RaySet`'s rays as a rayfile through a design's components, each ray once, every record kept), `delivered_3d` (the power that left the parts and crosses the receiver or the target, with its noise), `arrivals_3d` (an immersed receiver, a face of the parts: each ray's first arrival there), `crossings_3d` (a receiver inside a part, no face there: each ray's first crossing, along its axis an arrival, the other way its back), `arriving` (which records did: `receiver="air"`, `"face"` or `"inside"`, as the three counts), `exit_rays_3d` (the last free segment of each ray that left, to map a pattern on a target), `tube_crossings_3d` and `tube_arriving` (a tubular receiver along the scene's c, no part there: each ray's first arrival on its wall), `render_setup_3d` (the parts, translucent, an extruded sheet's faces, discs and `tubes`, and some of the rays, arriving ones in orange, from four sides through `show_views`; vtk imported only when drawing). `spot_profile_3d` (the same crossing as a profile, `C-LIGHT-10`). `segments_3d` (every piece of every ray, inside the parts too, the light that left carried to a plane: the input of the core's measured field in 3D, `C-FIELD-15`). |
| `ray_tracing_shapely_optiland/nonimaging_on_light.py` | A nonimaging design shaped on the light it delivers, traced in 3D (`C-LIGHT-09`): `DomedChip` (a Lambertian chip under a solid dome, moved together), `revolved` (an element as `components_3d`'s entry), `trace_design`, `light_of` and `revolved_light` (the light leaving upwards as a `PlaneLight` on the chip's plane), `package_light`, `NonimagingOnLight` (any factory's numbers, scaled to a diameter, the same rays for every trial, scored by `LightMerit` with a standard error; refused trials below every valid one; `solve` never worse); `search_job` and `NonimagingSweepSpec` (searches from plain JSON, as a sweep on any executor); a `LensesAfter` merit and a height limit (the design shaped on the light through lenses fixed after it), `lens_parts` (those lenses as revolved solids for the chain's 3D trace); `chain_parts`, `field_job` and `FieldSweepSpec` (a chain's field measured in 3D, one seed's group of rays a job, `C-FIELD-15`). |
| `ray_tracing_shapely_optiland/blocks.py` | The bridge as graph blocks, found by the core through an entry point: `to_3d` (a 2D scene made solid: each element revolved about the scene's axis it is symmetric about, or extruded; its lights and detectors with it, a revolved flat lamp or beam a disc of its width or, with `flat_lights: square`, a square of that side, as an LED chip (with a `depth_3d`, its width out of the plane, an ellipse or a rectangle: a lens's oblique or vignetted pupil); a plain `Glass` of straight edges as bare glass, every face refracting (`stray_3d.bare_glass`), and, extruded, a `Blocker` as a black plate; what has no solid refused by name), `trace_3d` (`trace_setup_3d`; by the scene's lights, or by an LED in their place, which is `trace_on_light` ray for ray; its block registered in `light_blocks`), `reading_3d` (a scene's detector read from the rays' paths, in watts, signed as in 2D), `view_3d` (a picture: the parts, the detectors in blue, the flat lights in amber, some rays), `far_field` (the light that leaves, by its angle, for `beam_metrics`). `eye_exposure` (what an eye collects from the trace at every viewing angle, `C-EYE-08`: the worst irradiance and its angle, the radiance over 11 and 100 mrad, and α, for `classify_iec62471`, `C-EYE-09`; the light that met no part kept or, as by a housing, absorbed). `light_by_face_3d` (where the light went, face by face: missed, reflected by the input face, back, out by each face, detected, lost; the end, the faces named as the end). `irradiance_per_watt` (an irradiance per watt out of an end, in mW/cm² per W, beside a lambertian end and one even over the hemisphere). The value types `scene_3d` and `trace_3d`; the graph template `trace_3d` and its layout. Optiland is imported only when a block runs. |
| `ray_tracing_shapely_optiland/light_blocks.py` | Designing on the light as graph blocks (`C-LIGHT-11`): `led_package` (a square Lambertian chip under a solid dome, or bare: `DomedChip`), `rayfile_led` (a maker's rayfile placed by its apparent source: `RayfileLed`, `C-SOURCE-08`), `light_task` (a spot read at its distances, or a beam: `LightMerit`), `trace_on_light` (a 2D scene's optics made solid as `to_3d` makes them, revolved about an axis, the LED's dome and rays moved onto it, `trace_setup_3d`; the scene's lights and detectors left out), `light_reading` (`delivered_3d` with its standard error at each distance, or in a beam, and `spot_profile_3d`), `view_on_light` (`render_setup_3d`, the spots drawn); `light_reading`'s receivers (`air`, `net`: every crossing signed, as a transparent detector, `crossing`, `face`) and `against`; `setup_source` (a common setup's rays: concentrator, finite source, illuminator), `light_by_face` (`light_by_face_3d`), `plane_light` (`PlaneLight.from_rays` on the rays that left), `accepted_light` (`accepted_etendue` on a plane's gate or a gate by numbers), `route` (`suggest_route` on the LED's étendue π n² A, a plane's light or a number), `tir_cup_free` (`TIRCollimator.free_proportions` as an entry, scaled to a width, its proportions kept on the entry); `design_on_light` (a design's numbers searched on the light by a worker, each trial the blocks themselves, `optimise_on_light`), `lenses_on_light` (lenses shaped on a plane's light by a worker, `light_zoom_layout` then the bridge's `lenses_on_light`, placed on the axis as `SingletLens` entries); `field_on_light` (the field measured round the axis until resolved, its groups by workers as a stored sweep, `light_jobs`) and `field_view`. The light readings read a `trace_3d` too (`light_of`): one 3D path. The value types `led_source`, `light_task`, `setup_trace`, `plane_light` and `field_3d`. Optiland is imported only when a block runs. |
| `ray_tracing_shapely_optiland/light_jobs.py` | The light blocks' long steps as stored sweeps (`C-LIGHT-11`): `light_field_job` (one group of rays, rebuilt from JSON: the parts made solid, the source by its fields, the axis; traced, its pieces summed on grids in the chip's frame, its spots read), `LightFieldSweepSpec`, `stored_sweep` (the configurations not stored in a run folder sent to local workers, every one read back), `field_groups` (groups added until the first grid is resolved, `C-FIELD-15`); `design_job`, `design_entry`, `design_light`, `DesignSweepOnLight` (a design searched on the light, each trial the blocks run); `lenses_job`, `LensesSweepOnLight` (lenses shaped on a plane's light). |
| `ray_tracing_shapely_optiland/light_recipe.py` | The light recipe as a flow (`C-LIGHT-12`): `LightRecipeFlow` (the source, the task and its étendue limit, the route, the design, read in 3D, shaped on the light, lenses in turn with the design, the field, the LED's place, the claims; each box made by the light blocks and on record with the design it made), `run_light_recipe`; the flow kind `light_recipe`. |
| `ray_tracing_shapely_optiland/catalogue.py` | A named catalogue glass for the 2D scene, from Optiland's catalogue (`optiland.materials.Material`; stream 43, D2): `catalogue_glass` (n_d at 587.56 nm, ν_d, the data's range, the thermal expansion where given, the data file), `index_at` (the index at a wavelength), the block `catalogue_index` (registered with the bridge's blocks; its `n` wired into a prism's `n_prism` or a glass's `n`). A name is matched exactly (Optiland's near match refused, with its suggestion); a wavelength outside the data is refused (Optiland would clamp it). `printed_glass` holds a glass at a source's printed indices (`C-IMG-20`); `band_material` gives a material of Optiland's database for a band beyond the visible, with its data set named, refused unless its data covers the band (`C-IMG-36`). |
| `ray_tracing_shapely_optiland/visualization/snapshot.py` | Static 3D pictures that survive a saved notebook: `snapshot_png` renders a populated `vtkRenderer` off-screen to PNG bytes at a camera given in world terms; `ray_polylines` makes one polyline per ray with the faces it met (from `events.split_rays`), `group_polylines` sorts them by path, and `polyline_actor` draws a group in one colour (Optiland's own ray overlay colours only by source, bounce or segment). Several views of one scene: `show_views` renders a renderer from named `VIEWS` (oblique in perspective; above, side, end in parallel projection) into one matplotlib figure with colour bars; `colour_by_height` colours every face by its world z (or, `relative`, its own relief) on one single-hue ramp (`height_cmap`); `height_field_actor` draws a face given as a grid of world points (a sequential face, a mirror no renderer draws); `polyline_actor_by_value` colours each ray by a value, a signed angle from `segment_angles` on a diverging map with a grey midpoint (`angle_cmap`). vtk only, no trame; the bridge never imports it (`KC7`). |
| `ray_tracing_shapely_optiland/visualization/irradiance_plot.py` | `plot_irradiance_map`: the map, its two sections through the axis, and, given a 2D `LineProfile`, the 3D flux per mm of radius against the 2D profile folded about the axis (each over its own peak: what a 2D section carries). `save_irradiance_plot` writes SVG and PNG and returns `render_result`'s descriptor with the map's summary. matplotlib, imported only when drawing. |

## What it produces

- **`P-NSQ-SCENE`** — the built Optiland components and their placements.
- **`P-COMPARISON-RUN`** — a comparison flow's folder: its questions and
  answers, its two jobs, the summary as its result and the per-ray table.
  Not a whole assembled scene: the caller adds sources and detectors and
  runs the trace.
- **`P-PROFILE`**, on the way back — `import_from_optiland`'s result is a
  `profile.json` like the one that went out, with the live geometry's
  numbers in it.

## What it needs from elsewhere

- **`P-PROFILE`** from `nonimaging_design` — the `profile.json`.
- **`P-ROLE-MECHANISM`** from `core_labelling` — the vocabulary the mapping
  is keyed on.
- **`P-DESIGNED-FACES`** from `nonimaging_design` — a collimator's designed
  faces, for the sequential reference.

## Promises this component makes and relies on

| Contract | This component's part |
|---|---|
| `C-BRIDGE-01` | **Owns** it. Every (role, mechanism) pair maps to a component type, and an unmapped pair raises. A reflecting span without a reflectance raises too. |
| `C-BRIDGE-02` | **Owns** it. Extrusion along the fixed axis from straight and spline spans, and revolution from exact surfaces of revolution; the rest raises. |
| `C-BRIDGE-03` | **Owns** it. The 2D renderer requires the `XZ` projection; the default `YZ` draws nothing useful. |
| `C-BRIDGE-04` | **Owns** it. An uncapped solid leaks silently under off-plane light; caps close it, and the containment check detects it. |
| `C-BRIDGE-05` | **Owns** it. This module must never import the viewer. |
| `C-BRIDGE-06` | **Owns** it, with `nonimaging_design`. A solid read back keeps every span's name, role and mechanism. |
| `C-BRIDGE-07` | **Owns** it, with `nonimaging_design`. A revolve profile is a half-section; each face's glass side comes from the stored normal. |
| `C-BRIDGE-08` | **Relies** on it. Every point and normal of a curved span is checked against the surface built from it. |
| `C-BRIDGE-09` | **Owns** it. A revolved solid passes the bridge's versions of `Volume()`'s two checks when it is built, from a point proved inside; zones and cone tips are allowed. |
| `C-BRIDGE-10` | **Owns** it. A revolved solid is placed by its `cs`; `scene_placement` puts it where its 2D scene had it. |
| `C-BRIDGE-11` | **Owns** it. The revolved solid's and sheet's renderers draw the live, placed geometry. |
| `C-BRIDGE-12` | **Owns** it. A revolved sheet becomes reflecting surfaces of revolution with no volume, and traces as its 2D mirrors do. |
| `C-BRIDGE-13` | **Owns** it. A plate standing on a 2D segment shows that segment as its section, and traces as the 2D segment does. |
| `C-SYM-06` | **Owns** it. Inside an optic with a declared generator, every ray traced in 3D keeps its invariant, p₃ or h, to round-off. |
| `C-BRIDGE-14` | **Owns** it. The same meridional rays traced in 2D and as 3D pencils, faces named alike; every ray whose 3D rays never follow its 2D main path is reported with both paths. |
| `C-BRIDGE-15` | **Owns** it. From profile files alone, the comparison is a flow whose two traces are jobs; the rebuilt 2D sections trace as the designs, and the table equals `compare_2d_3d`'s. |
| `C-BRIDGE-17` | **Owns** it. An element placed on a scene axis's datum with zero offsets is where `scene_placement` puts it; the offsets have the section's signs; moving the datum moves every element. |
| `C-BRIDGE-18` | **Owns** it. Along rays through a coaxial assembly h changes nowhere; with one element off the axis it changes at that element only. |
| `C-BRIDGE-22` | **Owns** it. An extruded sheet traces in-plane rays as its 2D mirrors do; with mirrored ends a trough keeps each ray's projection on its section, and takes all of a cone its section accepts. |
| `C-BRIDGE-23` | **Owns** it. A revolved scene's chunk is a pure function of its files, source and seed, traced to a far-field tally in watts; the lambertian sources emit their closed-form laws and flux is conserved. |
| `C-BRIDGE-24` | **Owns** it. A span's declared scatter reaches its face as declared; a solid none of whose spans transmits or reflects is refused, the fix named; its absorbing faces are in its build report. |
| `C-BRIDGE-25` | **Owns** it. A swept pipe is built closed from exact surfaces, its bends torus sections solved to round-off; a straight sweep is the revolve; h is kept along each straight run. |
| `C-K3D-06` | Shares it with `nonimaging_design`: the turned pair's plates as solids, traced as the pair's own trace. |
| `C-K3D-05` | Shares it with `analysis_field`: the trace the patch sum is returned with. |
| `C-KOH-08` | Shares it with `nonimaging_design`: the dome as a closed solid, traced as its own NumPy trace. |
| `C-RETRO-01` | **Owns** it. A grooved mirror follows eq. 12.11; the light that meets one wall is traced and reported. |
| `C-BRIDGE-19` | **Owns** it. An extruded spline span becomes an exact extruded spline face, traced as in 2D within 1e-9; repeated labels each get a face; a solid placed with `cs` moves as one; two crossed plates spread a beam over a square. |
| `C-BRIDGE-20` | **Owns** it. A B-spline height field traces exactly, its hit and normal differentiable in the control heights; trimmed to an outline if given; a free-form plate closes it (and a second one below it) into a solid, and two trimmed to one outline make a lens. |
| `C-BRIDGE-21` | **Owns** it. Exported faces traced sequentially in the design's frame: a NURBS as its B-spline, a Forbes to its residual; every hit checked against its face, a ray off one counted and not valid. |
| `C-MFG-19` | **Owns** it (`manufacturability` relies). A face exported as a Forbes Q2D or Q is fitted on Optiland's basis, read back through Optiland's geometry, its residuals reported between its fitted points and refused above tolerance, a fold or a jump named. |
| `C-BRIDGE-16` | **Owns** it. From profile files alone, a rayfile's slice against its records in 3D is a flow whose two traces are jobs; its table equals `compare_slice_3d`'s. |
| `C-PROFILE-01` | **Relies** on it. The profile carries exact normals, so this side never derives them. |
| `C-SOURCE-01` | **Owns** it, with `nonimaging_design`. A source specification becomes the Optiland source with its law, placed under the same mapping as the optics. |
| `C-SOURCE-02` | **Owns** it, with `nonimaging_design`. A rayfile is traced as its own records, in order, placed by the scene's axes, each with its flux. |
| `C-SOURCE-05` | **Owns** it, with `nonimaging_design`. A rayfile in lumens is traced in watts, converted by Optiland's `lumens_to_watts` with the spectrum it is traced with. |
| `C-SOURCE-08` | **Owns** it, with `nonimaging_design`. `RayfileLed` and the block `rayfile_led`: a rayfile placed by its apparent source on the light, as the spec places it in 3D. |
| `C-SOURCE-03` | **Owns** it, with `nonimaging_design`. A slice's rays are checked against their own records in 3D, by exit angle. |
| `C-PLANE-01` | **Owns** it, with `nonimaging_design`. A point source's rays for I₀/cos³θ, as a rayfile, light a plane uniformly when traced (`disc_profile`). |
| `C-GRIN-03` | **Owns** it, with `nonimaging_design`. A skew ray as a one-record rayfile through the revolved solid meets the faces its section trace meets, at the same points (10⁻⁹). |
| `C-KOH-09` | Shares it with `analysis_field`: the dies' maps traced in 3D, a tally that changes no ray. |
| `C-KOH-05` | **Owns** it, with `nonimaging_design`. A 2D Köhler RX revolved lowers the sun's hotspot from (θ/θ_s)² to about θ/θ_s times the mean; the aplanat it is built on has equal sagittal and meridional acceptance. |
| `C-LIGHT-09` | **Owns** it. A nonimaging design is shaped on the light it delivers, traced in 3D with its package; a trial that cannot be built or holds no package is refused below every valid one; never worse than the start. |

## How it is shipped

A separate package, `ray_tracing_shapely_optiland`, installed alongside the
core. Requires Optiland.
