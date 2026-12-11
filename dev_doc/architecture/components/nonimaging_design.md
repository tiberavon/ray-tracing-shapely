# `nonimaging_design`

Building the shapes of concentrators and lenses from the rules that define
them, rather than drawing them.

A nonimaging optic — a concentrator that gathers light from a range of
angles onto a small receiver — has a shape that follows from what it must
do: the acceptance angle, the receiver size, the refractive indices. Those
shapes have published construction methods. This component implements the
methods, so that a caller states the requirement and gets the geometry.

## Concepts this component realises

- **`KC2`** — every class here is constructed from its optical requirement.
  A `DTIRCPrism` takes an edge angle and a wall count. A `RefractometerPrism`
  takes two refractive indices and the internal path length, and derives
  every vertex so that a ray entering square-on strikes the measuring
  surface at exactly the critical angle. Below a certain critical angle the
  shape degenerates, and the constructor raises rather than producing a
  trapezoid with a negative base.

- **`KD5`** — the construction primitives are tested against the textbook.
  `nonimaging_geometry.py` holds the book's own building blocks — line
  intersection, vector refraction, constant-optical-path point construction
  — and the tests compare their output to the intermediate values the book
  publishes for its worked examples. The reference material is the test
  oracle, which is rare and worth having. The two LED collimators are
  checked the same way against an outside reference: the patent's drawing
  for the `TIRCollimator`'s computed dimensions, and Optiland's sequential
  engine, which receives the designed faces (`P-DESIGNED-FACES`) and must
  send every ray from the source out parallel, as the 2D trace does.

- **`KD9`** — the chapters those methods come from are transcribed in the
  private repository and never published. The code, the citations by
  chapter and section, and the tests against published values all ship. The
  text does not.

- **`KA1`** — each element's surfaces carry a role and a mechanism. A
  `RefractometerPrism` knows which edge is its entrance face and that light
  refracts there. This is what a downstream 3D bridge dispatches on, and
  what a signature is written in. The three flat prisms — refractometer,
  equilateral, right-angle — carry them on every edge; an edge nothing is
  meant to happen at, such as a dispersing prism's base, is a `blocker`
  with no mechanism. A `SingletLens` — one piece of glass with two
  spherical or flat faces — carries them too: its front face `S1` is the
  entrance and refracts, its back face `S2` is the exit and refracts, and
  its rim is a `blocker`. The two LED collimators carry them as well: a
  `TIRCollimator` names its faces as the patent it follows does (`12a`,
  `12b` refract; `22c` is `tir`; the mount `22d-back`, `22d-side` has no
  mechanism), and a `FresnelLens` names its `FLAT` face, `CAP`, facets
  `F1..` and risers `R1..` (all refract) and its `RIM` (none). The SMS
  elements carry them as well (`label_sms_edges`, in the table below), so
  their profiles export and rebuild like the lenses'.
  `BasePrism.from_profile` reads the tags back: given a `profile.json`, it
  builds an element whose edges have the profile's names, roles and
  mechanisms, where `from_vertices` would number them.

- **Mirrors** carry them too. A `ConicMirror` — a piece of a conic section
  (parabola, ellipse, hyperbola) given by vertex, axis, vertex radius and
  conic constant, intersected exactly — its circle case `CircularArcMirror`, and a
  `SplineMirror` through designed points and normals are walls that reflect; the object's `name` is the surface's label. A flat
  `Mirror` with a name exports the same way. `export_sheet_profile` writes
  a set of them, mirror-symmetric about an axis, as a revolve profile with
  `body: "sheet"`: a paraboloid, an ellipsoid, a sphere or a cone.
  `mirrors_from_sheet_profile` is its inverse: the 2D mirrors back, each
  with its label and role, the far side mirrored unless an azimuth cut
  removes it, and a curve or flat mirror the axis cut joined into one.

- An element's edges are its **physical surfaces**: a straight edge, a
  whole circular arc, or an exact conic or spline edge. In the stored
  outline an arc takes three points (its start, a point it passes through,
  its end), and a conic or spline edge two, the first carrying the curve's
  description; either way it is one edge, with one label, one length
  measured along the curve, and one entry in a profile. A spline edge is a
  curve through designed points with the exact direction given at each, so
  a face designed point by point keeps the design's own normals.

## Modules

One line a module; the longer entries continue under *Module details* below.

| File | What it holds |
|---|---|
| `base_prism.py`, `equilateral.py`, `right_angle.py`, `refractometer.py` | The prism family: `BasePrism`, its labelled surfaces and edge methods, and its constructors from vertices or from a `profile.json`. |
| `lenses/singlet.py` | `SingletLens`: a labelled lens from its radii, thickness, semi-diameter and index, in Optiland's sign convention. |
| `lenses/tir_collimator.py` | `TIRCollimator`: the LED collimator of US 7,762,697 B2, a central lens inside a TIR ring, both faces designed exactly. |
| `lenses/fresnel.py` | `FresnelLens`: a straight-facet Fresnel collimator for a point F, its grooves towards F or away. The central cap is exact (a conic, or a spline for grooves facing away, or that spline's best-fit conic); each facet is tilted so that the ray of F through its middle leaves parallel, or (grooves towards F, `facets="conic"`) is exact, a hyperbola of focus F like the cap; risers lean by a draft angle; tips and troughs are rounded to a tool radius (`tip_radius`, arcs labelled T and V). |
| `lenses/collimator_design.py` | The constructions both collimators share: a ray through a flat face, the face behind it that collimates a point (a Cartesian oval), the inverse (the ray that reaches a given point), points and normals as a spline edge, and a least-squares conic fit. |
| `lenses/profile_scan.py` | A measured lens face: a profilometer's DXF read, fitted with an even asphere and its vertex and tilt, and modelled as fitted and as measured; and the inverse, a designed face exported as an even asphere, checked between its fitted points, read back, and its metrology plan. |
| `mirrors/conic.py` | `ConicMirror` and `CircularArcMirror`: exact curved mirrors, met by a quadratic and reflected about the exact normal. |
| `mirrors/spline.py` | `SplineMirror`: an exact freeform mirror on a cubic Hermite curve through designed points and normals. |
| `mirrors/sheet_profile.py` | `mirrors_from_sheet_profile`: a `body: "sheet"` profile's mirrors rebuilt in 2D — a line span as a `Mirror`, a conic as a `ConicMirror`, a circle as an `CircularArcMirror`, a spline as a `SplineMirror` through its points and their mirror images (a zone off the axis as two) — each sample checked against its curve. The sheet counterpart of `BasePrism.from_profile`. |
| `mirrors/nested_reflector.py` | `NestedReflector`: a revolved reflector in sections that slide inside one another, placed by one travel by the mirror-splitting rule of US 8,075,162 B2 (inner sections a chain from the source, the outer one on the exit plane, the rest parked); nesting refused where a wall would cut through another; the outer section's lit test and the lost travel from the chain's steepest ray; the walls as 2D mirrors for a scene and, through `export_sheet_profile`, for 3D (`C-ZOOM-01`). A section may carry its wall's exact slopes, which its 2D mirror then uses for its normals. |
| `mirrors/edge_ray_walls.py` | The edge-ray walls of Chaves's ch. 3 from the small aperture up, exact points and slopes: `angle_transformer_wall` (a wide half-angle at the small aperture to a narrow one at the big: the flat mirror, then the parabola of eqs. 3.22-3.23), `cpc_wall` (the wide angle 90°: a Lambertian source to ±θ); `EdgeRayWall.section` makes one a `NestedReflector` section, so the patent's first embodiment (a CPC and two transformers) is three walls; `EdgeRayWall.truncated` cuts one at a length, on the wall (a truncated CPC or transformer: the patent's last mirror in its lens embodiments) (`C-ZOOM-02`). |
| `flowline/cpc.py`, `flowline/trumpet.py`, `flowline/cec.py`, `flowline/base.py` | The Winston–Welford designs in closed form (`CPC`, `Trumpet`, `CEC`): two exact mirrors on two flow lines of a Lambertian source. |
| `flowline/macrofocal.py`, `flowline/angle_rotator.py` | Chaves's designs onto a tube and the angle rotator (`CMEC`, `CMPC`, `AngleRotator`; Examples 3.2, 3.4, 3.5): an involute and a macrofocal conic each side; three flat mirrors and an elliptical arc. |
| `flowline/two_stage.py` | Two-stage solar concentrators (`CECSecondary`, `TrumpetSecondary`, `TERC`; Examples 6.1–6.4): a parabolic primary and a secondary at its focus, its source the primary's rims. |
| `flowline/stepped.py` | The stepped flow-line concentrator (`SteppedFlowLine`; Example 7.1): small CPCs over one tilted parabola, onto a tilted receiver, ideal at a fraction of a CPC's height. |
| `flowline/luminaire.py` | The edge-ray luminaires of ch. 8 (`EdgeRayLuminaire`, far-edge converging or near-edge diverging, Examples 8.1, 8.2; `TubularLuminaire`, Example 8.3): a mirror each side of a flat or tubular source, lighting a distant plane evenly within ±θ_m. |
| `dtirc.py`, `angle_transformer.py` | A dielectric total-internal-reflection concentrator, and a four-mirror angle transformer — the book's worked examples. |
| `rxi_direct.py`, `dome_over_mirror.py` | The complete RXI built by the direct method (Chaves §9.7). `top_mirror=False` leaves the top's centre uncoated (§12.7, Fig. 12.88). And a glass dome over a flat mirror, for trying meshes (`DomeOverMirror`, once called `RXIOptic`; it is not an RXI). |
| `rxi_iterative.py` | The RXI's iterative calculation (Chaves §9.6), a cross-check of the direct method. |
| `sms_chain.py`, `rr_lens.py`, `rx_concentrator.py`, `xr_concentrator.py` | The SMS chain, and the RR lens, RX and XR concentrators built with it (Chaves ch. 9, Examples 9.1 and 9.2). |
| `xx_concentrator.py` | `XXConcentrator`: the two-mirror SMS optic (Chaves §9.4). |
| `irradiance_lens.py` | A lens for a prescribed irradiance (Chaves §10.3). |
| `kohler.py` | Köhler channels and the multichannel Köhler integrator lens; channels on an existing lens (Chaves §12.2, Example 12.1). |
| `kohler_irradiance.py` | Köhler channels on the lens for a prescribed irradiance (Chaves §12.4). |
| `kohler_mirrors.py` | Köhler channels on two mirrors with the sun at infinity (Chaves §12.3), and the étendue of a set of directions. |
| `kohler_shell.py` | The shell mixer: Köhler channels around the emitter, which make it look uniform (Chaves §12.5). |
| `kohler_plates.py` | A Köhler channel split across two plates separated by an air gap; the periodic pair that steers a beam. |
| `kohler_rx.py` | Köhler channels on the aplanatic RX: the solar Köhler concentrator. |
| `aplanatic.py` | Aplanatic optics (Chaves ch. 11): one marcher for the RX, RR, XR and XX (Example 11.1). |
| `sms_adjust.py` | The SMS optical path length adjustment, for an RR lens whose fronts are not symmetric (Chaves §9.8). |
| `sms_irradiance.py` | `SMSIrradianceLens`: a thin-edge SMS lens, wider than an edge-to-edge one can be, that lights a wide target evenly from a small source (Chaves §9.3, §10.2). |
| `thin_edge.py` | An RR SMS lens whose surfaces meet at its edges (Chaves §9.3). |
| `xtheta.py` | The (x, θ) diagram of a prescribed intensity, its output wavefronts, and a reflector for it (Chaves §10.2). |
| `grin.py` | Rays in a medium of varying index, integrated in (x, p) (Chaves Ch. 14): media (uniform, from an index, Maxwell's fish-eye, parabolic, a skew ray's reduced medium) and `trace_grin`. numpy only. |
| `freeform/bspline.py` | A free-form face as a height field z = S(x, y), a tensor-product B-spline on clamped knots (`BSplineSurface`): the sag and its derivatives, the normal, interpolation on a grid (exact to the degree), the plain dict the Optiland bridge reads (`C-FREEFORM-01`). `basis`: Cox–de Boor values and derivatives; `local_basis`: only the p + 1 nonzero at a point, which the surface is evaluated with. NumPy only. |
| `freeform/fit.py` | `fit_height_field`: the B-spline height field nearest a design's points and their normals at once (least squares, slope rows weighted, a small second-difference penalty), its sag and normal residuals at the data reported (`HeightFieldFit`, `C-SMS3D-03`); on uniform knots or given ones (a fold: `bspline.creased_knots`, `C-K3D-02`). `fit_cut_height_field`: a face with a step at each cut, each strip fitted to its own points and the strips joined by knots of multiplicity p + 1 (`C-K3D-03`). |
| `freeform/export.py` | `nurbs_net`: a height-field face as a NURBS, exactly: control points at the Greville abscissae, the knots on [0, 1], unit weights, relative to a vertex, in design units or mm (`NurbsNet`: `evaluate`, `optiland_kwargs`, `to_dict`); `creases`: its folds and jumps (`C-FREEFORM-02`). No Optiland: the Forbes fits and the sequential checks are the bridge's. |
| `freeform/separable.py` | Separable surfaces z = f_x(x) + f_y(y): `fit_section` holds a 2D design's face (a Hermite spline edge) as a cubic B-spline graph, its sag and slope residual reported; `separable_surface` adds two sections exactly (heights a_i + b_j); `SeparableKohlerArray`, a Köhler plate with both faces separable from a periodic 2D lens, its cells the 2D channels, and the per-cell report of where the light that entered a cell left, against the separable prediction (`C-K3D-01`). |
| `freeform/kohler_pair.py` | `SeparableKohlerPair`: `periodic_plates`' pair in 3D, each plate a separable lenslet face and a flat, plate 2 shifted or turned; traced ray by ray in NumPy (`PairTrace`: the cell each ray enters and leaves by, so the crosstalk is counted), an even beam, and the clean turn (`C-K3D-06`). |
| `freeform/shell3d.py` | `ShellDome`: the shell mixer (Chaves §12.5) in 3D, a dome of Köhler cells over a round emitter. `march_shell`'s channels each make a ring of cells; each face is the envelope of its cells' ovals of revolution, so it has creases and no steps. `trace` (`DomeTrace`) in NumPy, with each ray's cells; `radius` and `level` for drawing and for the bridge (`C-KOH-08`). |
| `freeform/solid.py` | `measure_plate`: a free-form plate between two height fields over a rectangle, its volume (a midpoint integral) and its wall (the largest normal thickness on the grid, no more than the rectangle's sides), with where and how (`PlateMeasure`); what a `generators.Free(volume_mm3=, wall_mm=, measured=)` carries to the manufacturing estimate (`C-MFG-01`). |
| `freeform/xr_kohler.py` | The XR Köhler concentrator (Chaves §12.3, Figs. 12.30–12.32): `design_xr_kohler` places four paraboloid quadrants on the mirror, axes through (±d, ±d), and four Cartesian-oval quadrants on a glass secondary, s_k focusing the mirror's outer corner P_k onto the receiver's opposite corner R_k; each focus on its oval's axis P_k R_k, the thickness solved so the centre's ray through F_k lands on the receiver's near corner. `XRKohler.trace`, a reference trace through the closed forms (the sun a disc, tilted); `spot_report`, the spot against the receiver; `primary_surface` and `secondary_surface`, each face one B-spline folded on x = 0 and y = 0 (`bspline.creased_knots`; the fit takes explicit knots) (`C-K3D-02`). |
| `grin_steppers.py` | The steppers a GRIN glass of the 2D scene selects by name, other than upstream's Euler (in core): `rk4_step` (the ray equation in arc length), and the generic `rk4` `trace_grin` also takes its step from. Operators only: floats, arrays or tensors. |
| `skew_trace.py` | A 3D ray through a revolved or extruded element, traced in its 2D section with the reduced index (√(n² − h²/ρ²), √(n² − p₃²)): `trace_skew`, `SkewTrace`, `SkewEvent`. numpy only. |
| `targets.py` | The intensity a small source needs to light a plane (Chaves §20.6), in 2D and in 3D, the rays of an intensity, and a check that flags the other dimension's law. numpy only. |
| `overlays.py` | What an element's arguments did, drawn on it as overlays. |
| `symmetry.py` | Mirror symmetry as declared constraints with measured residuals, and the scene's symmetry axis with elements attached to it. |
| `placement.py` | `Placement`: where a designed element is relative to where it was built, applied to everything its construction computed. |
| `places.py` | An element's named places (`Place`: a point, the direction the light goes through it, a width), declared by its `places()`; `places_of` gives them where the element now is. |
| `generators.py` | How a section becomes a solid (extrude, revolve, free), declared by the element, and which rays a 2D trace is exact for. |
| `nonimaging_geometry.py` | The book's construction primitives. |
| `prism_utils.py`, `tir_utils.py` | Dispersion formulas, critical-angle helpers, and the derivation behind the refractometer's constructor. |
| `profile_export.py` | Writing a `profile.json` for the 3D bridge, a revolve checked against the element's declared symmetry, and an assembly on an axis. |
| `sources/source_spec.py`, `sources/ray_set_source.py` | The source half of the 2D–3D handoff: source specifications, a patch's section, a measured LED's spec, and `RaySetSource`. |
| `sources/rayfile.py` | A measured LED's rays (`P-RAYFILE`): `read_rayfile` (IES TM-25, only the layout checked against a file), `write_tm25` (the same layout, for synthetic files), `intensity_vs_angle` (the far field, flux per steradian against the angle from the axis). numpy only. |
| `sources/rayfile_slice.py` | A rayfile in a 2D section of a symmetric optic (`C-SOURCE-03`): `slice_rayfile` turns each ray about the axis into the plane with its direction kept, keeps those passing within a stated distance of the axis, and reports `skew_share`, the flux it could not keep; `RayfileSlice.source_2d` emits them. |
| `sources/radiation_plot.py` | A rayfile's radiation pattern and its slice's (`C-SOURCE-03`): `radiation_pattern` (intensity against the signed angle from the axis: the 3D half averages, the 3D cross sections in the plane and across it, the slice scaled to the whole flux; the share within stated angles), `radiation_plot_svg` (drawn as a datasheet draws it, cartesian or polar, with svgwrite). |
| `sources/rayfile_slicing_flow.py` | `RayfileSlicingFlow`: choosing a slice's limit on h from a table of the flux each limit keeps. |

## Module details

### `base_prism.py`, `equilateral.py`, `right_angle.py`, `refractometer.py`

The prism family. `BasePrism` owns the two-label scheme, the per-surface edge methods (`spans`, `get_span_curve`, endpoints and arc length), and the two escape-hatch constructors: `from_vertices` (corners only, numbered edges) and `from_profile` (a `profile.json`, labelled edges, arcs and revolve half-sections included). An edge whose mechanism is `reflect` is mirror-coated by the glass itself (`edge_reflects`).

### `lenses/singlet.py`

`SingletLens`: a labelled lens built from its two radii, centre thickness, semi-diameter and refractive index. Radii follow Optiland's sign convention — positive when the face's centre of curvature lies downstream, in the direction the light travels — so the same numbers describe the lens in both programs. It gives its paraxial focal lengths, and converts a `SphericalLens` (the drawing-tool lens, whose radii are named by side rather than by which face the light meets first).

### `lenses/tir_collimator.py`

`TIRCollimator`: the LED collimator of US 7,762,697 B2, FIG. 3, as a section to revolve: a central lens (flat rear face, front face designed to collimate a point F) inside a ring (cavity wall, a face designed to send the light of F out parallel by total internal reflection, a flat exit face, a mounting protrusion). Both designed faces are exact points with exact normals, built by constant optical path length, stored as spline edges; the central face can instead be its best-fit conic. Defaults are the patent's figure read in units of its 1 mm chip. `design` reports where each channel begins and ends, in angles from F, and the margin over the critical angle.

### `lenses/profile_scan.py`

A measured lens face. `read_profile_scan`: a profilometer's ASCII DXF (`POINT`, `LINE`, `LWPOLYLINE`, `POLYLINE`; anything else refused by name), in one plane, the unit stated by the caller; each meridian a chain of short segments, long segments and stray points returned as references. `fit_scan_asphere`: an even asphere with its vertex and tilt, by Levenberg–Marquardt on the sag (numpy only); the residual's RMS, PV and slope with the slope's noise floor; the parameters' correlation, with a warning for each pair not separately determined; the number of terms by the RMS gain of one more; K fixed or free; with a design, the form error. The two models of a scanned face (`scanned_face`): `fitted`, the asphere, and `as_measured`, the asphere plus the residual's even part smoothed by local quadratics, as a spline with tangents from the smooth fit; the odd part, the asymmetry one meridian shows, reported (`residual_parts`). `fit_record`, a span's record for `profile.json`'s `fit`; `symmetry_record`, assumed for one meridian, the spread between several, refused past a tolerance unless accepted. `export_profile` takes the records (`fit=`). **Export**, the inverse (`C-MFG-05`): `export_surface` fits a designed face, in mm at a `PhysicalScale`, with an even asphere on `fit_points` points of its own curve (`face_samples`), and checks it between them, on `check_points`: the sag and the normal residual, RMS and maximum, refused above tolerance (1 µm, 200 µrad by default, [assumed]) unless accepted; `best_fit_sphere_departure`, and a face within the sag tolerance of its sphere reported as one that should be a sphere. `ExportedSurface.descriptor()` is the asphere in design units; `reimported_glass` puts each exported face back through `scanned_face` (fitted, or as measured), to trace it against the design. **Metrology**: `runout_to_decenter` (δ = TIR R / (2 h)) and `metrology_plan` (per face, two traces along and across the gate, the budgets the export leaves, a run-out's decenter).

### `mirrors/conic.py`

`ConicMirror` and `CircularArcMirror` (formerly `ArcMirror`, a name left to the JavaScript simulator's three-point mirror): exact curved mirrors in 2D. A ray meets the curve where a quadratic says it does, and reflects about the exact normal: no sampled facets. Only the branch through the vertex, and only where it is single-valued along the axis, is the mirror — exactly what Optiland's `ConicGeometry` describes, so a revolve of it is exact. The profile export of a set of mirrors (`export_sheet_profile`) lives in `profile_export.py`.

### `mirrors/spline.py`

`SplineMirror`: an exact freeform mirror in 2D, on the cubic Hermite curve a glass's spline edge is, through designed points with designed normals (an SMS primary). A ray meets it where the curve's cubic segments cross the ray, found exactly, and reflects about the curve's normal there: exact at its points, and between them to the interpolation, which falls as the cube of the spacing. It exports as a sheet whose span is a spline starting on the axis, on one of its points; a spline mirror crossing the axis between its points is refused. `SplineMirror.from_conic`: a conic arm as a spline through its exact points and normals, for a surface the 3D bridge revolves as a spline (a CPC's tilted parabola; fourth order between points).

### `flowline/cpc.py`, `flowline/trumpet.py`, `flowline/cec.py`, `flowline/base.py`

The Winston–Welford designs in closed form, each two exact mirrors on two flow lines of a Lambertian source (`FlowLineMirrors`: the element is not a surface itself; its mirrors are its parts, named after it; `design_field()` describes, as data, the source whose flow lines they are). `CPC`: two parabolas over a receiver for an acceptance half-angle, the full one of aperture 2a/sin θ and height (a + a′) cot θ, or truncated to a share of that height; its design field is the receiver and two half-lines leaving its edges at θ (Chaves Figs. 5.20–5.21). `Trumpet`: two hyperbolas with foci at a flat source's edges, from a narrower receiver up to an entrance (Figs. 4.39–4.40). `CEC`: two ellipses that send the edge rays of a source at a finite distance to the receiver's opposite edges (Sec. 3.2), an exact spline where an arm crosses its ellipse's equator (its points by the ellipse's eccentric anomaly, from the receiver's edge to the aperture), full or truncated to a share of its height (every ray from the source through the smaller aperture still reaches the receiver; the étendue it takes is less).

### `flowline/macrofocal.py`, `flowline/angle_rotator.py`

Chaves's concentrators onto a tubular receiver (Sec. 3.4–3.5), each arm the receiver's involute from its foot V up to P, then a winding macrofocal conic up to the aperture that reflects the edge rays into lines tangent to the tube. `CMEC` (Example 3.2): the edge rays from a source's edges at a finite distance, a macrofocal ellipse (eqs. 3.7–3.17); its Hottel strings from the source through the aperture are 4πr, the tube's étendue. `CMPC` (Example 3.4): parallel edge rays at ±θ, a macrofocal parabola (eqs. 3.25–3.31), aperture 2πr / sin θ; traced, its transmission onto the tube is a step at θ. At P the involute's normal is the conic's (the edge ray through P is the tangent from the source to the tube), so each arm is one `SplineMirror` through exact points of both curves with their exact normals; both truncate by depth from V, as the CPC does. `AngleRotator` (Sec. 3.3, Example 3.5): light filling ±θ through GQ leaves through Q'F within ±θ of a direction turned by β, an aperture of the same width (C = 1); the floor FG and the flats QP and RQ' are `Mirror`s, the arc PR an exact `ConicMirror` (the ellipse with foci F and G, its vertex at the minor axis); a narrower beam comes out spread, since only the edge rays of ±θ are designed.

### `flowline/two_stage.py`

Chaves's two-stage concentrators (chapter 6): a parabolic primary (a `ConicMirror`, focal length f = [P1P2] / (4 tan(φ/2)) from the aperture and the rim angle φ) and a secondary near its focus whose source is the primary's rims, so the system accepts ±θ on the primary. Points are computed in the book's frame (f = 1, the axis x1) and mapped to the scene (`at()`); the element's mirrors are the primary and the secondary's two arms (`<name>_primary`, `_left`, `_right`), parts of it, so the scene file rebuilds them from its recipe. `CECSecondary` (Example 6.1): a CEC from the library, turned to face the primary, its edge rays crossing at X (eq. 6.78), its receiver the étendue U / 2. `TrumpetSecondary` (Example 6.2): a truncated trumpet whose hyperbolas' foci are where the primary's edge rays cross; it reports the étendue lost at the cut (U_L), the share of the receiver's étendue captured (c_U), the primary's unshaded share (I_L) and the system's concentration C = [P1P2] / receiver · I_L c_U (eq. 6.92). `TERC` (Examples 6.3, 6.4): a tailored edge-ray secondary, its arms `SplineMirror`s through exact points at the path length S, onto a flat receiver or a tube (an involute below, a tailored curve above); `captured_share()` integrates L_R (eqs. 6.109–6.112), truncated at α_T. The book's printed numbers for 6.1 belong to a rim of 14.8596°, not 15°; 6.3's maximum L_R is about 0.875 near α_T = 28.5° (the text's 0.75 is a misprint). Traced in 2D, each delivers its formula's share once the secondary's back is opaque: a 2D mirror reflects on both sides, and light on the secondary's outside would otherwise reach the receiver.

### `flowline/stepped.py`

Chaves's stepped flow-line concentrator (Sec. 7.2, Example 7.1). Inside a CPC for a tilted receiver the flow lines are parabolas with one focus; a stepped line along them divides the receiver's light into small sources emitting within ±α, α = arcsin √sin θ (eq. 7.5). `SteppedFlowLine(receiver_width, half_angle_deg, cells)`: the lower optic, one parabola AC (focus B, axis at π − 2α, eq. 7.6) onto the tilted receiver BC; over AB, ``cells`` upper optics, each a parabola AE (horizontal axis, focus F, eq. 7.8), a flat FB and a CPC of acceptance θ on EF (eqs. 7.7–7.10). The parabolas are exact `ConicMirror`s (the book's par(β, F, P)), the flats `Mirror`s, the CPCs the library's; all are parts of the element. Traced in 2D it is ideal, a step at ±θ either side, with one cell or many; the concentration is 1 / sin θ, a CPC's, and the height falls with the cells (one cell is taller than the CPC, two already shorter). `teeth()` gives the solid between neighbouring cells: closed islands in the section, held only by a moulding's end walls.

### `flowline/luminaire.py`

Chaves's edge-ray luminaires (Secs. 8.3–8.5, Examples 8.1–8.3). Each mirror is designed so that the source and the source's image in the mirror together give the intensity s / cos²θ, which lights a distant plane evenly, for |θ| up to θ_m. θ is measured from the vertical, positive to the left (a ray at θ goes along (−sin θ, cos θ)). The mirror is p(θ), P = ∫p, C_m, α = atan(p / (P − C_m)), R(θ) = O + p / sin 2α · (sin(2α+θ), −cos(2α+θ)), with the ray from the edge O leaving R0 vertically (`EdgeDesign`). `EdgeRayLuminaire(source_width, start, edge)`: `"far"` (8.1), ending on the line Q R0 (eq. 8.87); `"near"` (8.2), ending on the source's line where 2α + θ = π/2 (eq. 8.96). `start_for_half_angle` solves the far-edge start for a given θ_m at a given height. `TubularLuminaire(radius, start, mu_deg, theta_m_deg)`: an involute under the tube (eq. 8.97), then each mirror designed first for the apparent source OQ down to R1 (eq. 8.105), then for the tube itself (`TubeDesign`, α from eq. 8.111). The mirrors are `SplineMirror`s through the design's points, with its normals. Example 8.2's printed R0 does not give its printed φ0 and r0; those do, and its θ_m to the printed digits. Example 8.3's R0 is (10.4, 6.5), and its printed list of mirror points is not the design's. On the axis the image has no width, so the on-axis intensity is the bare source's. The share within ±θ_m is tan θ_m in 2D, whatever the design: these luminaires make the light even, they do not concentrate it. A 2D trace gives s / cos²θ within ±θ_m and that share. `IlluminatorSetup.tube_rays` is the tube emitter.

### `rxi_direct.py`

The complete RXI of Chaves section 9.7 (Figure 9.70), built by the direct method: the start AC and DE, the receiver cavity MN and its mirror image joined by a cubic, then top and bottom portions alternating inward, each at the optical path of an edge ray through the cavity (`RefractedEikonal`, `eikonal_reflect_step`). The top's centre is mirrored out to M, where the ray from R2 meets it at the critical angle. Its edge rays land on the receiver's edges to 2e-3 over most of the aperture outside the central shadow; the start's portion and the chain's inner end are not edge-ray designed.

### `rxi_iterative.py`

The RXI's iterative calculation (Chaves §9.6, `C-SMS-08`), run on an `RXIOpticDirect`'s boundary (its rim seed, cavity, bundles and optical paths) as a cross-check of the direct method. `bottom_from_top` is the book's construction (eq. 9.41–9.42): from a top point, w1's ray refracted there, the bottom point is a root in the top's parameter of `coptsl`'s point. The direct method never uses it. `top_from_bottom` gives the new top from w2's rays reflected at the bottom points; `iterate_rxi` alternates the two until the top stops moving. `distance_to` measures a surface against another.

### `sms_chain.py`, `rr_lens.py`, `rx_concentrator.py`, `xr_concentrator.py`

The simultaneous-multiple-surface chain and the elements built with it. `grow_sms_chains` grows the chains as the book does, one from every seed point, each ending where its surface does (the RX's top ends where it no longer faces both bundles). With it, `RRLens` reproduces Example 9.1's complete point lists (26 on each surface; built in its own frame about the vertical line E1/E2 and R1/R2 are mirror images about, which it checks, so a lens placed anywhere is the same lens) and `XRConcentrator` Example 9.2's (42 on the primary, 45 on the lens). `RXConcentrator` is the RX of Chaves eq. 9.34: one dielectric, light refracted at the top, reflected off the coated bottom, onto a receiver inside facing down. `XRConcentrator` is the XR: a dielectric under the receiver, closed by a straight top, and its primary apart from it in air, a `SplineMirror`. Its lens curls back toward the axis past its widest point, so it is cut there into pieces of the one spline over narrower domains (`R1` through the axis, `R2` beyond): each revolves single-valued in r. With spline surfaces, the RX's and the XR's edge rays land on the receiver's edges to 1e-4. Each SMS element labels its surfaces with role and mechanism (`label_sms_edges`: RR `N`, `X`; RX `R`, mirror `X`; the RXI `TOP`, mirrors `MT` and `MB`, cavity `CAV`; a surface drawn as several edges numbered from the axis), and its mirror is its own glass's coating, a `reflect` edge, not mirror objects laid on it. Each designed surface is one exact spline through the chain's points with the chain's normals (`spline_outline`; split at a corner; it and `label_sms_edges` read the far half as the near half's mirror about the element's axis, `axis_x`, so an element placed anywhere is the same element), or, with `edges="polyline"`, the chain's polyline. **Any wavefront as a target** (Chaves section 9.5, `C-SMS-01`): `Target`, with `PointTarget` (`ccoptpt`), `PlaneTarget` (`coptsl`), `EikonalTarget` (a `RefractedEikonal` as a target), and `SampledWavefront`. The last is a wavefront given as a curve: points, normals along its propagation (their sign kept along it, or chosen by `toward`), and an optical path at each point. `sms_chain_step` takes any of them; the old point and plane arguments still give the same step to the last bit. `cartesian_oval` is the generalised Cartesian oval between two wavefronts (Fig. 9.2). `_solve_along` is the generic scan-and-bisect along a ray, shared with `eikonal_reflect_step`. `RefractedEikonal` solves a point source through a straight curve (a two-point spline along its chord, a flat bottom) directly, by Newton's method kept inside the bracket the feet of the perpendiculars give, instead of scanning it: the same rays to 1e-11, 8 times faster.

### `xx_concentrator.py`

`XXConcentrator`, the two-mirror SMS optic (Chaves §9.4, eq. 9.35, Fig. 9.40–9.44, `C-SMS-04`). A primary below and a secondary above, the receiver between them facing up, built by the XR's chain with both laws reflecting. The primary's half-width is a parameter. `secondary_decenter` moves the secondary alone, a deliberate misalignment as a number. It declares its symmetry (each mirror its own image, and the element). `shadow()` is the secondary's share of a ±θ beam. It moves and turns as a whole (its placement). Registered as a recipe; in the builder's palette.

### `irradiance_lens.py`

A lens for a prescribed irradiance (Chaves §10.3, Fig. 10.26–10.30, `C-SMS-05`). `design_irradiance_lens` takes a flat bottom and builds the top point by point. Eq. 10.12 as sin a_max − sin a_min = u gives each cone's second edge ray from its first. The first portion is the Cartesian oval O1X1 (E2's rays through the flat bottom to R1, a `RefractedEikonal` target), then the march of rays through the edge O1 and through the points built. Refused, with the numbers, when the irradiance asked for at R1 exceeds what the whole lens gives it. `IrradianceLens` holds the outline, the top's points and the uncontrolled central stretch; `glass()` gives a `CurvedGlass`.

### `kohler.py`

Köhler channels and the multichannel Köhler integrator lens (Chaves §12.2, Fig. 12.18, Example 12.1, `C-KOH-01`). `kohler_channel` solves a channel's other ends P2 and Q2 from P1 and Q1: the two optical paths (eq. 12.1, 12.2) and U1 = U2 = U3 (eq. 12.3–12.6), by Newton's method from several starts, refusing the trivial and folded roots by name; grown either way along E1E2. Its lenticulations are the Cartesian ovals E → Q and P → R (`ccoptpt`). `march_channels` grows channel after channel and stops on a stated rule (a share of the first channel's étendue, a rim, no valid root), saying which. `KohlerLens` is the marched channels mirrored about the axis: each surface one spline edge (`KT`, `KB`) through every lenticulation's oval points, the junctions joined over `blend_width` (a tool radius) by the spline's own Hermite stretch, so no outline vertex lies where the design's edge rays meet the surface (`KW-CORE-06`); 0 keeps exact corners, for comparison. `report` gives each channel's étendues, the lens's against the emitter's, and each blend's; `channel_of` names the channel a point lies in; it declares its symmetry. `strings` is Hottel's formula, kept here so the construction does not import `analysis`. Channels on an existing optic (Fig. 12.19–12.20, 12.24, `C-KOH-02`): `march_on_optic` places them on a lens's own two surfaces by eq. 12.6 alone (`"etendue"`) or by flow lines taken as the rays through the emitter's and the receiver's midpoints (`"flow_line"`, its mismatch reported), or by the SMS chains through the surfaces' axis points, followed by the lens's own edge rays (`"sms_chains"`, §12.6, Fig. 12.64–12.66, its mismatch reported), and reports where each oval misses the next junction (the step). `KohlerChannelledLens` builds them on an existing element (an `RRLens`'s `N` and `X`): ovals for the channels, the base's surface kept beyond them, each step a riser along the ray through its junction with filleted corners, one spline edge per surface; `channel_of` and `join_of` read a point's channel or join from the nearest stretch of the surface (the lenticulations overhang their steps); each top join's étendue is the emitter's light onto its stretch, shaded by the rest. `march_on_optic` takes an `output`: by default the receiver (U3 the strings to R1R2, the exit lenticulation imaging P onto R), or a smooth optic's edge wavefronts (`kohler_irradiance`). `KohlerChannelledLens` builds on the base's two curves whichever side the emitter is on (`up`), and integrates its top joins' étendues when `transitions` is first read, not when built (a lens rebuilt for a trace does not pay for them). An outline whose surfaces meet at both rims (no rim thickness) is the two surfaces, the lower one split at the axis (`KW-CORE-05`). Both lenses take `partial_reflect` (off to compare a pattern with a prediction) and are scene-file recipes, the channelled lens writing the element it is built on as that element's own recipe; neither is in the builder's palette yet. What they do traced (the channels' cells, the superposed patches, the pattern's shape) is `analysis_field`'s `kohler_view`. Periodic channels (`C-KOH-06`): `periodic_channel` fixes a channel's four ends on two flat bases, the top at one pitch, the bottom on the chief rays from the emitter's middle, and closes each lenticulation onto the point of its partner where its two optical paths are equal (eq. 12.1, 12.2), its étendues what the pitch gives; `periodic_march` repeats it, `matched_separation` sets the distance between the arrays by U1 = U2 on the first channel. With a finite emitter and receiver the image falls outside its partner already beside the axis, whatever the pitch, refused; `PeriodicKohlerLens.for_beam` is the microlens case, a beam of half-angle α at infinity (`FAR`), every channel the same and the plate as thick as the pitch. `KohlerLens._march` is the hook it overrides; a channel's `image_q`, `image_p` are its lenticulations' image points when not the partner's middle. A scene-file recipe. The pitch traded against the cycle is `manufacturability`'s `pitch_sweep`.

### `kohler_irradiance.py`

Köhler channels on the lens for a prescribed irradiance (Chaves §12.4, eq. 12.7, Fig. 12.37–12.44, `C-KOH-02`, `C-KOH-03`). `SmoothWavefronts`: the smooth optic's edge wavefronts w1 and w2 past its second surface, from the eikonals of E1 and E2 through its first (`RefractedEikonal`); `u3` is eq. 12.7 as the crossed optical paths S1(Q2) + S2(Q1) − S1(Q1) − S2(Q2), Hottel's strings through the lens; `exit_oval` is the exit lenticulation, the oval from the middle of the entrance lenticulation onto the bisector wavefront w_B (Fig. 12.42), or from its end on E1's side onto w1 (Fig. 12.40). A family of straight rays leaving c2 (w1's, w2's, their bisectors') has orthogonal curves; its eikonal at a point is found by bracketing the ray through it, w_B's path along c2 integrated (Gauss–Legendre per knot span) from the axis. `KohlerIrradianceLens`: `design_irradiance_lens`'s smooth lens (its prescribed irradiance as samples [[x, u], ...], so the scene file can hold it), channels marched on its flat bottom and top by U1 = U2 = U3 onto the wavefronts, built by `KohlerChannelledLens`'s construction with the emitter below; `smooth_glass` gives the smooth lens to compare with; `report` adds its étendue against the smooth lens's. A scene-file recipe, not in the palette.

### `kohler_mirrors.py`

Köhler channels on two mirrors with the sun at infinity (Chaves §12.3, Fig. 12.14–12.16, 12.24, 12.27–12.29, `C-KOH-02`). `etendue_of_directions`: the étendue of the directions θ1…θ2 about an axis across a stretch, the integral of its projected width (2 (P21 − P11) sin θ for a beam of ±θ), closed-form, or with obstacles each direction's shadow taken out, integrated piecewise (Gauss–Legendre) between the directions where a shadow's edge passes an end of the stretch. `march_mirror_channels`: channels on a primary and a secondary (`SplineMirror` curves) by U1 = U2 = U3, marched from the rims inward (the centre is in the secondary's shadow), stopping before the axis; a channel whose strings the receiver would cut is not built. `parabola_part` (the primary's lenticulation: light straight down onto Q) and `ellipse_part` (the secondary's: P imaged onto R, in the frame of whichever of the ellipse's four vertices holds the arc) give `ConicMirror` arguments. `KohlerXX`: an `XXConcentrator` from the same arguments with its mirrors replaced by the channels' conics, the centre the march leaves kept as the XX's (`SplineMirror` parts); `shadow` is the XX's, integrated over the parts; `report`; declares its symmetry. A scene-file recipe, not in the palette.

### `kohler_shell.py`

The shell mixer (Chaves §12.5, eq. 12.8–12.9, Fig. 12.46–12.50, `C-KOH-01`): Köhler channels around the emitter, the receiver virtual and on it (R1 = E1, R2 = E2). `shell_channel` solves P2 and Q2 from eq. 12.1, eq. 12.8 (the outer lenticulation sends P's rays out as if from E) and U1 = U2 = U3 (U3 eq. 12.9), grown clockwise about the emitter's middle; `march_shell` marches them from the axis around the emitter (the direction an angle), stopping below a share of the first's étendue or past an angle. The outer lenticulation is `_VirtualOval`, n [P, X] − [X, E] = const by a quadratic along each ray from P. `ShellMixer`: the channels mirrored, one spline per surface with blended junctions (`kohler`'s outline and labels: `KT` the inner surface, `KB` the outer), straight rims; `report` (the channels' étendue against the emitter's), `symmetry`. A scene-file recipe, not in the palette. What it does traced is `kohler_view.apparent_origins`.

### `kohler_plates.py`

The Köhler channel split across an air gap (`C-KOH-01`; no example of the book checks it): plate 1 the entrance lenticulations and a flat bottom, plate 2 a flat top and the exit lenticulations, four refractions a channel. `LayeredPath` is the optical path between a point in each plate through both flat faces (one angle, by Newton's method; Hottel's strings through glass). `plate_channel` solves eq. 12.1–12.6 with that path; as the gap closes it is `kohler.kohler_channel`'s. The lenticulations are `_PathOval`s, met along the rays from E or from R. `march_plates` is `march_channels`'s, stopping also where a lenticulation would reach its flat face (`"face"`). `KohlerPlate` is one plate (`which` = `"entrance"` or `"exit"`), a recipe of its own, labelled `KT`/`KB`, `FLAT`, `RIM`, symmetric, so each can be attached to the scene axis and plate 2 shifted by one number (`symmetry.set_attachment`); `kohler_plates` makes both. `PeriodicKohlerPlate` and `periodic_plates` (`C-KOH-07`): the microlens arrays' pair, its source and receiver exactly at infinity (`_FlatFrontOval`), every cell the same, designed for a half-angle above the lighting beam's so that a shift of plate 2 steers without crosstalk; it reports `fill`, `clean_shift`, `clean_tilt_deg` and `clean_turn_deg`.

### `kohler_rx.py`

Köhler channels on the aplanatic RX with the sun at infinity (Chaves Fig. 12.19 on §11.3's RX, `C-KOH-02`): the solar Köhler. `march_rx_channels`: channels on the RX's top (refracting) and mirror by U1 = U2 = U3, U1 the sun's étendue in air (`etendue_of_directions`), U2 and U3 n times the strings inside the glass, marched from the rims inward, stopping before the axis or where the receiver would cut a channel's strings. The top's lenticulation refracts the light coming straight down onto Q (the oval n [X, Q] − y = const, along rays from Q), the mirror's is the ellipse imaging P onto R; each passes through its channel's inner end and ends on the ray through its outer end (the vertical at the top, the ray from P on the mirror), a step. `KohlerRX`: an `AplanaticOptic` RX from the same arguments with its surfaces replaced by the channels, the central stretch the march leaves kept as the RX's, built by `KohlerChannelledLens`'s construction (one spline per surface, risers and fillets, blends of a tool's width; its hooks `_piece_name`, `_piece_channel`, `_join_etendue`), `KB` the glass's own mirror (`_become_glass(mirror_bottom=True)`); `report`; declares its symmetry. A scene-file recipe, not in the palette.

### `aplanatic.py`

Aplanatic (infinitesimal-étendue) optics (Chaves §11.2–11.3, eq. 11.15–11.17, Example 11.1, `C-APL-01`, `C-APL-02`). `magnification`: f = n R / (2 sin θ); `rho_of_alpha`: ρ = f sin α (a flat receiver) or f α (a round one). `march_aplanatic` grows two surfaces together, light straight down: at each step in α the ray from R at α meets the last surface's previous tangent, the vertical ray at ρ the first surface's, and the normals follow from the path (eq. 11.17) along the ray reversed, as the book computes them; the indices (n1, n2, n3) say which surface reflects, so one marcher grows the RX, RR, XR and XX. `order` 1 is the book's step (Example 11.1's listing, first order); 2 corrects each step on the line perpendicular to the two normals' mean (second order). It says why it stopped (the angle asked for, the surfaces about to cross, the last surface at the receiver's level, a deflection past the critical angle, a fold). `AplanaticOptic`: the RX (`R` refracting, `X` the glass's own mirror), the RR (`N`, `X`, as `RRLens`'s) and the XR's lens (`R`, closed at the receiver's level; its primary a `SplineMirror`, `objects()`) as glasses, each surface one spline through the kept points, the rim the last ray's path; a self-crossing outline is refused. `aplanatic_mirrors` makes the XX's. `trace_law` follows the vertical ray at each ρ through two surfaces' exact curves (`surface_curves`) and gives α, the miss at R and the law's error: on the built optics, and on an SMS optic, which tends to the aplanat as its receiver shrinks with f held. A scene-file recipe, not in the palette. Not here: §11.4's Fresnel optics, §11.5's point emitter.

### `sms_adjust.py`

The SMS optical path length adjustment (Chaves §9.8, Fig. 9.72–9.74, `C-SMS-06`), for an RR lens whose fronts are not symmetric about it (a tilted beam, an off-axis source). `Front.point` or `Front.plane` for each of w1, w2, R1, R2; `adjust_path_lengths` builds the P and Q chains from a seed P0 with `sms_chain_step` and finds the S_B at which the curve through the top points has the SMS normal at P0 (beta = 0), by bracketing and bisection. Each chain ends where its steps stop shrinking (past the rim). `AdjustedChain` carries both surfaces, beta before and after, and the largest mismatch between the SMS normals and the curve through the points; `glass` builds the lens. `chain_at` gives the unadjusted chain for comparison. `Front.eikonal` takes a `RefractedEikonal` as a front on either side: the wavefront inside a glass whose outer face is already designed.

### `sms_split.py`

A lens cut in two across an air gap, the gap's two faces re-solved (`C-SMS-09`). A thick part cools slowly; cut in two, each part is thinner, but a flat cut adds its faces' aberration. `split_lens` keeps the lens's top and bottom faces and solves the gap's faces N1 and N2 as an RR lens of air between two glass media (`adjust_path_lengths`), its fronts the outer faces' eikonals: w1 and w2 refracted at the top, R1 and R2 traced back through the bottom. `SplitLens` carries the two parts (`AdjustedChain`s, `glasses` builds them), the gap's chain, and every chain ray (`Link`) with its optical path against S_A or S_B and Snell's law at both new faces (`residuals`). The faces cover what the gap's chain reaches from the seed. The module's cost is `analysis.thinning.split_assembly_cost` (`manufacturability`).

### `sms3d/` — SMS 3D

The SMS chains in space (Chaves ch. 9). `vec3`: points with normals, Snell's law in vector form, the input and output fronts as a point or a plane (`Front3D`: its optical path, the direction of its light), and the chain step at a fixed optical path (a quadratic for a point front, linear for a plane). `thin_edge3d`: the RR lens with a thin edge (§9.11, Fig. 9.97–9.103). The edge is where the straight paths w2 → P → R1 and w1 → P → R2 are equal, cut by the plane z = h (the ellipse of eq. 9.54, `edge_point`, `edge_outline`); at each edge point the wedge is one angle in the plane normal to the edge (`edge_normals`); from each, `seeds` chains run inward to the plane x = 0, the quadrant mirrored in x and y. In its plane of symmetry it is the 2D `thin_edge.py` lens (`C-SMS3D-01`); every step is at the edge's path (`C-SMS3D-02`). Its faces are point clouds with normals, fitted by `freeform.fit_height_field` and traced as the bridge's `FreeformLensSolid` (`C-SMS3D-03`). `seeded3d`: the RR lens grown from a seed curve (§9.9, Fig. 9.75–9.87). The seed c0 is a curve on the top across the plane of symmetry (`SeedCurve`: a line, or a 2D SMS lens's top in the perpendicular plane, Fig. 9.86); from each of its points the chain both ways at one optical path (`symmetric_path`, from the centre thickness) gives the ribs; a trial surface s0 between the first two bottom ribs (a Hermite per seed point, its normals the ribs' at its ends) seeds the chains that fill the skin. In its plane of symmetry it is `sms_adjust`'s centre-seeded chain (`C-SMS3D-04`); fitted over a rectangle and traced as a `FreeformPlateSolid` it images the design fronts, and with a 2D SMS seed also the seed's own pair (`C-SMS3D-05`). `kohler3d`: Köhler channels cut into such a lens (§12.6, Figs. 12.59–12.79). In its plane of symmetry the channels' edges P_k, Q_k conserve the étendue, U1 = U2 = U3 (`march_channel_edges`); the curves across the faces are their iso-curves x = const (`IsoCurve`); each lenticulation is a Cartesian oval surface that contains one curve and sends a front's rays through another (`oval_patch`: the cone of refracted rays about the contained curve's tangent, eq. 12.11, meets the target, eq. 12.13; g curves at one optical path from there), built from the channel's edges (`"edge"`, Figs. 12.72–12.75) or its middle curves (`"mid"`, Figs. 12.77–12.78); each face is fitted strip by strip with a step at every edge (`freeform.fit_cut_height_field`) (`C-K3D-03`). Traced it integrates in x and not in y (`C-K3D-04`).

### `sms_irradiance.py`

An edge-to-edge SMS lens (`RRLens`) needs as much étendue towards the target as the source gives, which bounds its width. A
wider lens lights each point of the target from a stretch [L(t), R(t)] of its aperture. For an even irradiance
sin(L→t) − sin(R→t) = U / W at every t; with the stretch's choice of place this prescribes the two output wavefronts, and
`thin_edge` makes the lens between the source's edges and them. `edge_share` says where R(t) reaches the lens's edge.
The faces start together at that edge, so the width is an input. A worked case, with its numbers, is notebook `24_p8g_38`.

### `thin_edge.py`

An RR SMS lens whose surfaces meet at its edges (Chaves §9.3, Fig. 9.21–9.25, `C-SMS-07`). `edge_point` puts the edge on curve e (equal straight paths w2 → X → R1 and w1 → X → R2, eq. 9.19; `edge_ellipse` gives eq. 9.29's ellipse for flat inputs), `edge_normals` the thin wedge there that sends the four edge rays (a root in the bottom normal's angle), and `design_thin_edge_lens` skins the stretch X1X3 and runs a chain from each of its points inward to the axis, then mirrors the half. `ThinEdgeLens.glass` builds the lens. `aperture_etendues` gives Hottel's strings into the top's aperture and out of the bottom's: equal for a thin-edge lens, closer and closer for a thick-rim lens as its chains run toward the rim (Fig. 9.20). Fronts are `sms_adjust.Front`; an output may be any SMS target (`Front.wavefront`). `design_intensity_lens` builds the lens for a prescribed intensity (Fig. 10.11): an (x, θ) region's wavefronts sampled on the aperture line as outputs, a Lambertian emitter whose width curve e at the aperture's edge fixes; `IntensityLens.blockers` are its rim.

### `xtheta.py`

The (x, θ) diagram of a prescribed intensity (Chaves §10.2, `C-SMS-02`). `XThetaDesign.from_intensity` takes an intensity shape, scaled to the emitter's étendue (eq. 10.6–10.9). It gives the lit area a(θ) and the region's ends at each angle, placed by a mid-curve: `centre_min_aperture` (the smallest aperture, Fig. 10.13) or `centre_from_edge` (Fig. 10.10). `boundaries` gives c₁ and c₂ and `region_etendue` the étendue. `wavefront_of` and `wavefronts` give the two output wavefronts, exact from the eikonal across the aperture (dS = n sin θ dx), as `SampledWavefront` targets. A constant lit area is the CPC. Geometry only: scoring and drawing are in `analysis`. `design_reflector` (`ReflectorDesign`) is the CPC-type mirror optic of a region (Fig. 10.14a), `C-SMS-03`. A Lambertian emitter of width U/2 sits below the aperture. Each arm reflects one emitter edge's rays into its curve's edge rays at a constant optical path, a closed form per ray. The emitter's depth ends the left arm on the near emitter edge; the depth whose tail best matches that edge's direct rays is kept, and the gap is reported (`tail_error_deg`). A folding boundary is refused. `mirrors()` gives the arms as `SplineMirror`s.

### `overlays.py`

What an element's arguments did, drawn on it (`Overlay`): per argument, a caption and shapes in scene coordinates (points, lines, rays, normals, loci), taken from the construction the element kept. An element that can show them has `parameter_overlays()`: `RRLens` (its edge points, the etendue's seed hyperbolas, each seed on its hyperbola, the design rays the index bends, the first section's points among those grown from them), `RXConcentrator` and `XRConcentrator` (the receiver, the edge bundles of the acceptance angle, the points their lengths place, the design ray, the seed circle's points). The scene builder draws one on request.

### `symmetry.py`

Mirror symmetry as declared constraints with measured residuals: `MirrorLine`; references by name (`PointRef`, a Hermite point as a sculpting handle names it; `VertexRef`; `ObjectRef`); `Symmetric`, `OnLine`, `NormalAlong`, `SymmetricEdges`, `Coaxial`; `SymmetrySet` (JSON-ready); `residual` and `symmetry_report` (worst first, holds/broken/unresolved, optics apart from light; never raises, `C-SYM-05`). `declared` and `report_of` read an element's own declaration (`symmetry()`; `RRLens.symmetry`: its axis, Hermite pairs, edges, rim vertices, outline, `C-SYM-01`); `infer_symmetry` proposes constraints for a scene that declares none; `pair_by_position`. A scene's symmetry (`scene_symmetry`, `scene_report`): each element's own set and the user's (`user_symmetry`, `set_user_symmetry`), saved with the scene file; `ref_point` places a reference for drawing. A glass is measured through its spans (`profile_export.mirror_gap`, the export's own check), other objects through their points or samples. A construction's own declaration: `mirrored_glass` (a glass of two mirror halves: Hermite point i with m − 1 − i on the edges its class pairs, the vertices by the outline's order, `vertex_pairs`, so a moved vertex keeps its pair; the whole outline), `mirrored_pair` (an element of two mirror-image parts), `axis_line`, `bisector`. **Scene axes** (FreeCAD's datum line): `SymmetryAxis` (a point, a direction and a generator, revolve, extrude or mirror; not traced), kept on the scene (`scene_axes`, `add_axis`, `set_axis`, `remove_axis`) and saved with the scene file. A constraint's line is looked up in its own set, then among the scene's axes. `Coaxial` binds an element's own line (`own_line`) to a scene axis in measure mode (`bind`); `offsets` and `coaxial_offsets` give its signed decenter, read at the element's centre, and its signed tilt (`C-SYM-09`); `misalignment` is the table of every bound element, worst first; `scene_report(about=)` reads one axis. **Attach mode**: `attach` moves and turns an element rigidly onto an axis with its offsets (`Attachment`: `along`, `decenter`, `tilt_deg`), `set_attachment` changes them, `detach` leaves it where it is, and `set_axis` carries every attached element with the axis (`C-SYM-10`). `bound_axis` and `pairing_axis` name the scene axis a pairing tool takes pairs about (`C-SYM-11`). A line an element declares is placed with it (`placed_line`), and `mirrored_glass` pairs vertices about the placed line. The RX, the XR, the RXI, the RXI prism, the DTIRC and the flow-line mirrors declare their symmetry through them; a `FlowLinePair` declares none; `build_angle_transformer` returns the symmetry it makes (`C-SYM-01`). While one report runs each glass's spans are built once (a long spline's point-by-point constraints would rebuild them per point: performance ledger P13).

### `placement.py`

Where a designed element is, relative to where it was built: `Placement`, a similarity transform (turn, scale, move) composed by every `move`, `rotate` and `scale` (`PlacedMixin` on `BasePrism`, which also moves the element's parts; the flow-line pairs' own `move` and `rotate`). `place` applies one through the element's own methods; `to_scene` and `vector_to_scene` map what its construction computed (its declared lines, its edge bundles' points, its overlays, a flow-line design field, a lens's revolve axis) to where it is. The scene file writes it beside the recipe and replays it (`KW-SYM-02`, closed).

### `generators.py`

How a section becomes a solid: `Extrude` (a length, its plane and extrusion axes, its `ends`), `Revolve` (an axis; a partial azimuth for sheets only), `Free`; `to_profile` gives `C-PROFILE-01`'s `symmetry` fields. Declared, not guessed: `offers` (what an element's design allows, with why: a revolve about its optical axis or its declared mirror line, an extrusion, free), `declare`, `generator_of` (a part answers for its element); saved with the scene file. `symmetry_group` (translation and p₃, rotation and h, the mirror planes), `scene_group` (the optics' shared group; with the light, whether the sources and receivers share it), and `reduction_report`: which rays the 2D trace is exact for (`C-SYM-07`). An extrusion is along world y by default, the section in x–z, as the bridge builds it. `light_group` reads a revolve's light from its 3D source specifications (a point on the axis: the rotation; a square die: C₄; a rectangle: C₂), and `skew_share` gives a Lambertian die's flux passing the axis farther than an offset; `reduction_report(sources=...)` uses both.

### `profile_export.py`

Writing a `profile.json` for the 3D bridge, with the `sources` the element is designed for; `mirror_gap`, how far a set of spans' mirror image lies from another's (the revolve check, and symmetry's residual for whole edges). A revolve export also reads the element's declared symmetry and is refused naming its worst constraint (`C-SYM-03`). Given no `symmetry`, the export reads the element's declared generator (`generators`), and is refused, naming what it offers, when none is declared; a `symmetry` given overrides it. `BasePrism.from_profile` is its inverse. `export_assembly` revolves every element bound to a scene axis about that axis (a glass by `export_profile`, mirrors by `export_sheet_profile`, a conic arm whose axis is not the revolve axis sampled as a spline), refused while any is off the axis, naming the worst (`C-SYM-03`).

### `sources/source_spec.py`, `sources/ray_set_source.py`

The source half of the handoff (`P-SOURCE-SPEC`): `validate_source_spec`, a patch's frame and its exact section by the scene plane (`source_axes`, `patch_centre`, `patch_section`), `build_source_2d`, and a profile's sources (`profile_sources`, `merged_sources`). A measured LED (schema 1.4): `rayfile_source_spec` writes one (path, parser format, the file's count, flux and digest, the slice), `spec_rayfile` reads its file back and refuses another; in 2D it is its recorded slice, checked. `RaySetSource` emits a given list of rays, independent of the scene's ray density. The 3D builder is the bridge's (`optiland_scene_bridge`).

### `grin.py`

A ray in a medium of index n(x) in Hamilton's form with the parameter σ: dx/dσ = p, dp/dσ = n ∇n = ½ ∇(n²), |p| = n a constant of motion. A `Medium` is n² and n ∇n, functions of a point: `uniform_medium`, `medium_from_index` (an index and its gradient, or the gradient by central differences), `maxwell_fish_eye`, `parabolic_medium`, and `reduced_medium` (a skew ray of invariant h = ρ p_φ in a medium of revolution moves in its meridian half-plane (ρ, z) as a 2D ray in n*² = n² − h²/ρ²: finite where n* vanishes, since only n*² and its gradient enter). `trace_grin` is classical RK4 in σ, steps of about `ds` in arc length, with the optical path, the arc length and σ along the path (`GrinPath`), stopping at `s_max` or where an event function g(x, p) changes sign (bisection): a boundary, where refraction is the caller's. Exact in a uniform medium (`C-GRIN-01`); elsewhere the error falls as ds⁴, and the drift of |p| from n is reported (`C-GRIN-02`). The 2D scene's GRIN glasses (`GrinGlass`, `CircleGrinGlass`, in core) take their default step from `grin_steppers.py` and are checked against `trace_grin` (`C-GRIN-04`).

### `grin_steppers.py`

The steppers of the 2D scene's GRIN glasses other than upstream's Euler step, which stays in core with the interface they share: stepper(pos, tan, h, n_fn, grad_fn) -> (pos_new, tan_new, opl), h a step in arc length, n_fn and grad_fn the index and its gradient at a point, the tangent unit, opl the step's ∫ n ds. `rk4_step` integrates dx/ds = p/|p|, dp/ds = ∇n, d(opl)/ds = n with p = n t by one classical RK4 step: the step's arc length is exactly h, the error per unit length O(h⁴). `rk4` is the generic step of y' = f(y), `trace_grin`'s too. `register()` puts this module's steppers on `BaseGrinGlass`; the package registers `'rk4'` lazily, so a scene with no GRIN glass never imports this module. The arithmetic is operators and powers with no branch on a ray's values, so the same code steps floats, NumPy arrays or torch tensors: RK4 is the stepper to differentiate in a later torch port (`C-GRIN-04`).

### `skew_trace.py`

A solid swept from a 2D section keeps one momentum of every ray: h = ρ p_φ about a revolve's axis, p₃ along an extrusion, through every refraction and reflection. The ray then moves in the section (a revolve's meridian half-plane) as a 2D ray in the reduced index n*² = n² − h²/ρ² or n² − p₃², refracting with n* on both sides (Chaves Ch. 14, §17.5). `trace_skew(element, start, direction, generator=, n=, medium=, n_outside=, ds=, s_max=, end=, fresnel=, reflectance=)` traces a 3D ray (scene frame (a, b, c), the bridge's) that way through the element's own spans (lines, arcs, conics, aspheres, splines, by `core.glass_spans` and `core.glass_curves`), with their labels and mechanisms: refract (with TIR), reflect, or none (absorbed, as the bridge's absorbing face). In a uniform medium the reduced trace is followed in closed form (the 3D ray is straight), with steps no longer than the distance to the outline; in a graded one (`medium`, a `grin.Medium` in the section's coordinates) by RK4 in σ, shortened near the axis. A crossing is where the signed distance to the outline changes sign over a step, refined by regula falsi (Illinois). The azimuth or x₃ rides along and the 3D ray is put back together (`SkewTrace.points`, `events`, `end`, `end_direction`, `opl`); the flux carries the unpolarised Fresnel transmittance, the bridge's rule. A ray outside a ball holding the solid, moving away, has escaped; an `end` function (a receiver's plane) is then looked for in one closed-form step. Checked against closed-form 3D traces and the bridge's revolved solid (`C-GRIN-03`).

### `targets.py`

A small source at distance D from a plane, facing it (Chaves §20.6): E = I(θ) cos³θ / D² in 3D, I(θ) cos²θ / D in 2D, at x = D tan θ. `irradiance_from_lambertian` (cos⁴θ in 3D, cos³θ in 2D), `intensity_for_uniform_plane` (1/cos³θ in 3D, 1/cos²θ in 2D), `irradiance_from_intensity` and `target_from_irradiance` (each the other's inverse, a round target in 3D), `rays_for_intensity` (a point source's rays: equal solid angles on a spiral over the cap in 3D, a fan in 2D, or at random with a seed; each ray's flux is I(θ) times its share), `check_uniform_plane` (fits k in I ∝ 1/cosᵏθ, says uniform within 0.1 of the dimension's k, sets `wrong_dimension` and warns, `PlaneLawWarning`, within 0.1 of the other's), `TargetError`. The 3D law is checked traced through the bridge (`C-PLANE-01`), the 2D law traced in the 2D engine and the flag (`C-PLANE-02`).

### `sources/rayfile_slicing_flow.py`

Choosing a slice's limit on h (`C-SOURCE-03`): `RayfileSlicingFlow` asks for a rayfile and its package's footprint, checks the rays start inside it, slices at the footprint's half diagonal in equal steps (10 by default), and tabulates the flux each limit keeps, with the exact limits at the ends of a kept range (50% to 75% by default). It does not choose: it asks for the choice (a kept share or a limit), with the table as the question's context, and optionally writes the source, with its slice, into a `profile.json`. A machine of `eye_safety_classification_flow`'s `ObservableFlow`; needs the `eye-safety` extra, so `sources` does not import it.

## What it produces

- **`P-PROFILE`** — a `profile.json`: for each span of the outline (one
  physical surface), its exact shape (a line, a circle with its centre and
  radius, a conic, or a spline through designed points), points along it
  with the exact outward normal at each — the two ends of a straight span,
  33 evenly spaced points on any curved one by default — its role and
  mechanism, a symmetry declaration saying how the 2D outline becomes a 3D
  solid, and the physical/numerical parameter
  split. For a solid of revolution only the half of the outline on one side
  of the axis is written, after checking that the outline is a mirror image
  of itself across that axis. Built for straight-edged prisms,
  `SingletLens`, `TIRCollimator` and `FresnelLens`, and for sets of mirrors
  (`export_sheet_profile`), and for the SMS elements: `RRLens`,
  `RXConcentrator`, `RXIOpticDirect` and the `XRConcentrator`'s dielectric
  as solids, its `SplineMirror` primary as a sheet.
- **`P-SLICING-RUN`** — a rayfile slicing session's folder: its questions
  and answers as events, the table of limits on h and the choice as its
  result.
- **`P-DESIGNED-FACES`** — `TIRCollimator.section_faces`: the collimator's
  optical faces as exact points and normals in its own frame, for a tracer
  that is not given a profile.

## What it needs from elsewhere

- **`P-ROLE-MECHANISM`** from `core_labelling` — the words each surface is
  tagged with.
- `core_scene_objects`'s glass classes — every element here *is* a glass,
  with a computed outline.
- `ObservableFlow` and `explain_field` from `flows`, and `checked_scalar`
  from `optical_elements_units`: the machine, its questions and its quantity
  check, for the rayfile slicing flow only (`P-SLICING-RUN`).

## Promises this component makes and relies on

| Contract | This component's part |
|---|---|
| `C-APL-01` | **Owns** it. The aplanatic marcher keeps ρ = f sin α at every step, gives Example 11.1's f and listing to the book's digits, converges at its stated order (the book's step first, the corrected one second); the built RX, RR, XR and XX keep the law on their own surfaces, and traced the RX focuses on R and its acceptance near the receiver's edges. |
| `C-APL-02` | **Owns** it. An SMS RX with f held tends to the aplanatic RX as its receiver shrinks: its law and its surfaces, at second order in the receiver's size. |
| `C-KOH-01` | **Owns** it. A Köhler channel satisfies its optical paths and equal étendues with a positive étendue, never a spurious root; the march stops on a stated rule; the lens has no outline vertex between lenticulations, and traced each channel takes its étendue's share. |
| `C-KOH-02` | **Owns** it. Channels added to an existing optic (a lens, an XX's mirrors, an aplanatic RX) lie on its surfaces with U1 = U2 = U3 (placed by étendue; U3 onto the receiver, or onto a smooth optic's edge wavefronts by eq. 12.7, which equals the strings to them sampled) or their mismatch reported (by flow lines); each step's size and étendue are reported; the lens has no outline vertex at a junction, and traced each channel, the surface beyond them and each step take their étendue's share. |
| `C-KOH-06` | **Owns** it. A periodic Köhler array for a beam at infinity has every channel the same, closed and étendue-matched, its plate as thick as its pitch; a finite emitter's flat periodic pair is refused where its image leaves its partner. |
| `C-KOH-07` | **Owns** it, with `analysis_field`. A periodic pair of lenslet plates steers a beam by arctan(d / f), clean up to a tilt of tan α − tan β. |
| `C-K3D-06` | **Owns** it, with `analysis_field` and `optiland_scene_bridge`. A 3D pair of lenslet plates, one turned, widens its beam cleanly up to a stated turn. |
| `C-KOH-08` | **Owns** it, with `analysis_field` and `optiland_scene_bridge`. Through a 3D shell mixer's dome an off-axis die appears as the whole emitter from every side. |
| `C-KOH-05` | Shares it with `optiland_scene_bridge`: the `KohlerRX` and the aplanatic RX, exported as revolve profiles, are the revolved optics whose hotspot and sagittal acceptance it checks. |
| `C-SMS-05` | **Owns** it. The lens for a prescribed irradiance gives it, traced, across the controlled part to the march's first order; out of reach is refused; the uncontrolled centre is reported. |
| `C-SMS-06` | **Owns** it. The path length adjustment finds the S_B that gives the curve through the top points the SMS normal at the seed; adjusted, the chain is smooth and the traced lens takes tilted edge beams to the receiver's edges. |
| `C-SMS-07` | **Owns** it. A thin-edge lens starts at an edge on curve e with the wedge that sends the four edge rays; its étendue is the same in and out, and traced it takes each edge front to its target; the lens for a prescribed intensity, traced, gives that intensity. |
| `C-SMS-09` | **Owns** it. A lens cut in two across an air gap keeps every ray's optical path: the gap's two new faces, solved between the kept outer faces' eikonals, satisfy their optical paths and Snell's law to the solver's tolerance. |
| `C-SMS-08` | **Owns** it. The direct RXI is a fixed point of the book's bottom-from-top step, and a perturbed top iterates back to it within 1e-3. |
| `C-SMS-04` | **Owns** it. The XX sends every unshaded edge ray onto the receiver's edge, collects its acceptance, declares its symmetry, and its decentred secondary loses light alike either way. |
| `C-SMS-03` | **Shares** it with `analysis_field`. The mirror optic for a prescribed intensity gives it, traced, with no light outside the region; a constant lit area designs the CPC; folding is refused. |
| `C-SMS-02` | **Owns** it. The (x, θ) region of a prescribed intensity carries the étendue it was given and gives that intensity; a constant lit area gives the CPC's region; its wavefronts are normal to their rays. |
| `C-SMS-01` | **Owns** it. An SMS step aims at any wavefront through one target protocol; a point or a flat wavefront gives exactly the old step, and a sampled curve gives the point's or the plane's where it samples one. |
| `C-SYM-01` | **Owns** it. Every symmetry constraint a designed element declares holds on it as built; the optical paths taken equal by symmetry are equal when traced. |
| `C-SYM-03` | **Shares** it with `analysis_flux_tubes`. A revolve export is refused while a declared constraint does not hold, naming the worst. |
| `C-SYM-05` | **Owns** it. A symmetry constraint's residual is always a number; measuring symmetry never raises. |
| `C-SYM-11` | **Shares** it with `analysis_flux_tubes`. Where elements are bound to a scene axis, light is paired about the scene axis, never about an element's own line. |
| `C-SYM-10` | **Owns** it. An element attached to a scene axis follows it rigidly; its offsets and residuals do not change when the axis moves or turns. |
| `C-SYM-09` | **Owns** it. `Coaxial`'s decenter and tilt are signed numbers: zero for an element on its axis, and the element's offsets from it otherwise. |
| `C-SYM-07` | **Owns** it. The reduction report claims a 2D result exact only for the rays the declared generator makes it exact for, and says which. |
| `C-MFG-05` | **Owns** it. An exported face reports its sag and normal residuals between its fitted points and is refused above tolerance; a sphere and a parabola export to rounding; a face read back through `scanned_face` traces as the design. |
| `C-GRIN-01` | **Owns** it. In a uniform medium the GRIN integrator gives straight lines, |p| = n and the optical path n s, to rounding. |
| `C-GRIN-02` | **Owns** it. The fish-eye images a point on its inverse with one optical path, a parabolic medium gives exact sines, and a skew ray's reduced medium reproduces the 3D ray, as ds⁴. |
| `C-GRIN-03` | **Owns** it, with `optiland_scene_bridge`. A skew ray through a revolved or extruded element, traced in its 2D section with the reduced index, is the 3D ray: the same faces, points, directions and optical path, to rounding against closed form and 10⁻⁹ against the bridge's solid. |
| `C-GRIN-04` | **Provides** its RK4 stepper (`grin_steppers.rk4_step`) and the reference it is checked against (`trace_grin`). |
| `C-FREEFORM-01` | **Owns** it. A free-form face is a B-spline height field, exact to its degree, handed on as a dict. |
| `C-FREEFORM-02` | **Owns** it. A height-field face is a NURBS exactly (Greville net, knots on [0, 1]), folds and jumps carried and named. |
| `C-SMS3D-01` | **Owns** it. The 3D thin-edge lens is, in its plane of symmetry, the 2D one: edge, wedge and chain points. |
| `C-SMS3D-02` | **Owns** it. Every chain step of the 3D thin-edge lens is at the edge's optical path, and its edge is the ellipse of eq. 9.54. |
| `C-SMS3D-03` | **Owns** it. Fitted to its points and normals and trimmed to its edge, the 3D thin-edge lens traced images w1 onto R2 and w2 onto R1. |
| `C-SMS3D-04` | **Owns** it. The 3D lens grown from a seed curve is, in its plane of symmetry, the 2D centre-seeded chain; every step at one path, the ribs' normals normal to them. |
| `C-SMS3D-05` | **Owns** it. Fitted and traced as a plate, the seeded 3D lens images its design fronts from any seed, and with a 2D SMS seed also the seed's own. |
| `C-K3D-01` | **Owns** it. A separable Köhler plate is its 2D lens on every cell row's centre plane, where each cell keeps its light as the 2D channel does; off those planes each cell's loss is reported against the separable prediction. |
| `C-K3D-02` | **Owns** it. The XR Köhler concentrator's spot is its receiver's square, and under a 0.7° tilt each edge moves by less than 5 % of the receiver's width, in the reference trace and traced in Optiland. |
| `C-K3D-03` | **Owns** it. Köhler channels in an SMS 3D lens: edges by étendue in its plane of symmetry, each lenticulation a Cartesian oval surface containing its curve and sending its front through its target curve; the faces stepped at the edges. |
| `C-K3D-04` | **Owns** it. Traced, the SMS 3D Köhler lens spreads every beam within its angles in x evenly over the receivers' segment, whatever the angle, by either construction; in y it is not integrated. |
| `C-PLANE-01` | **Owns** it, with `optiland_scene_bridge`. A point source with I₀/cos³θ lights a plane facing it uniformly at any distance, traced in 3D; E D² = I₀. |
| `C-PLANE-02` | **Owns** it. In 2D, I₀/cos²θ lights a line uniformly, traced; an intensity that follows the other dimension's law is flagged. |
| `C-PROFILE-01` | **Owns** it. A profile handoff carries position and exact normal per span, plus the construction parameters, so the receiving side never has to re-derive a normal from neighbouring points. |
| `C-BRIDGE-06` | **Owns** it, with `optiland_scene_bridge`. `from_profile` keeps every edge's name, role and mechanism, and refuses an outline that does not close, winds clockwise, carries a wrong normal, or has a point on a curved span that is off the curve (circle, conic or spline) the span declares. |
| `C-SOURCE-01` | **Owns** it, with `optiland_scene_bridge`. A source specification is validated here, and its 2D source is its exact section by the scene plane, with the same emission law. |
| `C-SOURCE-02` | **Owns** it, with `optiland_scene_bridge`. A rayfile is read only in the layout checked against a file; every other is refused by the field that differs. |
| `C-SOURCE-03` | **Owns** it, with `optiland_scene_bridge`. A rayfile slice keeps each ray's direction, keeps only the near-meridional rays, and reports the share it could not keep, and its radiation pattern against the LED's. |
| `C-LABEL-02` | **Implements** it. The class owns each surface's role; the template that assembles a compound device owns how they compose. |
| `C-ZOOM-01` | **Owns** it. A reflector in nested sections is placed by one travel by the mirror-splitting rule; a placement that cuts one wall through another is refused; the outer section's lit test; the walls go to a scene as 2D mirrors and through a sheet profile to 3D. |
| `C-ZOOM-02` | **Owns** it. The edge-ray walls of a CPC and an angle transformer, exact from the small aperture, the big one fixed by étendue; stacked as sections, a Lambertian strip's light leaves within the last angle. |

## How it is shipped

Core package, under `optical_elements/prisms/`.
