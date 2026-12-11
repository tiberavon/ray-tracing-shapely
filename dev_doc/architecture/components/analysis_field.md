# `analysis_field`

How much light can pass between two curves, where it flows net, and the lines
it flows along: the étendue, the vector flux **J** and its flow lines of
nonimaging optics' first design method (Chaves, *Introduction to Nonimaging
Optics*, Ch. 4–5; García-Botella, Winston and Jiang, *Field Theory of
Nonimaging Optics*; full references in `04_references.md`).

The library designs optics by constant optical path length: the SMS chains,
the Cartesian ovals, the RXI. Before any of those, a designer asks whether the
beam wanted is possible with the source at hand, and where the light of the
source flows. This component answers both without tracing. The étendue is
computed from strings or from optical path lengths, and a beam's budget is
given in its 2D section and as a solid. The field of Lambertian segments is
computed in closed form, with its potential and its lines. A mirror along a
flow line leaves the field as it is (the Winston–Welford method), so the flow
lines are also where such mirrors go.

## Concepts this component realises

- **`KD5`**: every quantity is checked against the book's closed forms: the
  crossed strings (eq. 4.48), the components of **J** of a flat source
  (eq. 5.43), |**J**| = 2n sin θ along the bisector of the edge rays (eq. 5.23,
  5.39), ∇·**J** = 0 (eq. 5.34), **J** = 2(−∂G/∂x₂, ∂G/∂x₁) (eq. 5.33), and the
  flow lines of a flat source as the hyperbolas `nonimaging_geometry.hyp`
  draws.
- **`KC3`**: the integrator's step and length, the Gauss–Legendre panels, and
  the number of equal-étendue parts are numerical arguments, apart from the
  field's physical description (segments, index, radiance).

## Modules

| File | What it holds |
|---|---|
| `analysis/etendue.py` | `etendue_strings` (Hottel's crossed strings between a Lambertian segment and a target segment, `EtendueResult`), `etendue_optical` (eq. 4.48 from four optical path lengths), `etendue_of_beam` (`EtendueBudget`: 2n a sin θ in the section and π n² A sin² θ as a solid), `etendue_ceiling` (the share of a source a beam can hold, in 2D and 3D, and a note when only the 2D figure fits); `EtendueError`. With `obstacles`, `etendue_strings` integrates the flux of **J** across the target exactly, window by window (`_windows`: the target cut where it lines up with two of the source's ends and the obstacles' corners; between cuts a sum of distances, the strings bending at the corners); a target hidden wholly is refused. `etendue_sensitivity` (`Motion`, `EtendueSensitivity`): U and its first and second derivatives with respect to a rigid motion of the source or the target, in closed form from the strings; `order` 2 where U is stationary (a decenter of a symmetric layout). `etendue_margin`: U_accepted / U_source − 1 in 2D and 3D, and the tolerance class it gives (first order at no margin, second order above; `tolerance_class`, shared with `coupling_report`) (`C-FIELD-06`). |
| `analysis/phase_space.py` | `covered`: the region of phase space (x, n sin θ) some rays cover, as a polygon whose area is their étendue, by triangles between near points, so that bays and gaps are left out. `dilution.map_c` takes the box round the points instead, the window a receiver needs. |
| `analysis/etendue_2d.py` | The étendue of a sheet of rays, a two-parameter bundle in 3D (Chaves §18.4–18.5): `etendue_2d`, ∫ (p_R − p_L) · dx along an open curve crossed by two edge families (eq. 18.49); `etendue_2d_from_points`, Hottel's strings from an emitter's two edge points in 3D, signed (eq. 18.54); `etendue_2d_from_trace`, ∮ p · dx over the rays of a sheet where they cross a closed curve (eq. 18.41); `momentum`. Trapezoid rule along the polyline: exact for momenta constant along each segment, converging as the spacing squared otherwise. Not this library's 2D étendue, except for a sheet in one plane, where it is the same number (`C-ET2D-03`). |
| `analysis/axis_flux.py` | The net light crossing a symmetry axis between two of its points, toward its right: zero for symmetric light, first order in a decenter. `axis_flux`: analytic for Lambertian sources, −2 [G(end) − G(start)] from `potential_G`. `axis_flux_measured` (`AxisFlux`): from the traced rays crossing the segment (`crossing_profile`), four seeds by default, for any scene (`C-FIELD-07`). |
| `analysis/misalignment.py` | Where the light goes when something moves. `irradiance_sensitivity` (`IrradianceSensitivity`): E = J·N on a receiver and its first-order change with a rigid motion of a Lambertian source (dJ/dt = ω k×J − ((d + ω k×(x − c))·∇)J), with the power's and the centroid's rates; nothing traced. `irradiance_sensitivity_measured`: the same from traces at ±t, differenced. `tolerance_sweep` (`SweepRow`): an element attached to a scene axis swept through an offset, the power crossing a receiver and its centroid per value, the element put back; `draw_sweep_chart`: that as an SVG chart (`C-FIELD-08`). `pattern_sweep` (`PatternSweep`, `PatternRow`): per scene `make_scene(value)` (a source moved, or one die of several), traced through a scene-file copy or, `copy_scene=False`, as built (a glass rebuilt from a profile) the irradiance on a receiver normalised to its own mean, and `shape_difference`/`shape_metric`, max and rms of \|E/Ē − E₀/Ē₀\| against a reference row with the seeds' noise: whether the pattern keeps its shape, and with dies the colour non-uniformity (`C-KOH-03`). |
| `analysis/kohler_view.py` | A Köhler lens traced (`KohlerLens`, `KohlerChannelledLens`; a `KohlerIrradianceLens`'s channels and passages too, its light going up, the angles read from the direction of travel). `channel_passages` (`ChannelPassage`): each emitted ray's first entry into the glass, where it leaves, where its line crosses the receiver's, and the channels it entered and left by, read from where it meets each surface (one spline edge per surface carries no per-channel label). `channel_report`: per channel its three étendues by the strings beside its traced share, its crosstalk and how much of what it kept lands on the receiver. `channel_cells` (`Cell`, `ChannelCells`): each channel's input and output (x, θ) cells (Chaves Fig. 12.17), with their extents. `lit_part` and `patch_prediction` (`PatchPrediction`): the superposed-patch irradiance, L* Σ J_lit(k)·N on R1R2 from the lit part of each exit lenticulation, L* from the traced power, returned only with the traced irradiance, its noise and their difference (`C-KOH-04`); refused for a prescribed-irradiance lens, whose channels send their light onto its smooth lens's wavefronts, not over R1R2 (compare it with the smooth lens by `pattern_sweep`). `draw_kohler_layer`: junctions, lit parts and their fans, and both profiles as an `SVGRenderer` layer (`layer-kohler`), each element with its values (`KB6`). `apparent_origins`: each ray leaving a scene extended backward onto a line (the emitter's), its positions and powers, and `summary` (the share within the stretch, the mean, the spread against a uniform stretch's, the profile): the shell mixer's check (Chaves Fig. 12.46c), a source seen as the whole emitter. `plate_passages`, `plate_report`: the same passages through a pair of plates, across the gap; `steering_sweep` (`SteeringSweep`): plate 2 of a periodic pair shifted, the tilt, width and crosstalk per shift beside the paraxial arithmetic's (`C-KOH-07`). `rotation_zoom_sweep` (`TurnRow`): plate 2 of the 3D pair turned, its beam's width, centre brightness and crosstalk (`C-K3D-06`). `apparent_origins_3d`: the same as `apparent_origins` for a 3D optic, per side it is seen from (`C-KOH-08`). |
| `analysis/kohler_patches_3d.py` | A separable Köhler plate's irradiance as a sum of lit patches: `cell_patches` (each cell's picture of a far source), `patch_irradiance` (the sum on a plane, always with a traced map: `PatchIrradiance`, `C-K3D-05`). |
| `analysis/per_die.py` | Whether a source's dies mix (`C-KOH-09`, `C-FIELD-14`). `per_die_maps`: each named source of a 2D scene lit alone, its irradiance along a receiver with the seeds' noise. `per_die_maps_analytic`: bare rectangular Lambertian dies on a plane, exactly (`field_3d.polygon_vector_flux`). `PerDieMaps` (`DieMap`): the maps on one grid, `total`, `mixing` (per pair of dies the difference in shape against the noise), `to_dict`, and `from_tallies`, a 3D trace's pixels chunk by chunk. |
| `analysis/xtheta_view.py` | The (x, θ) region a traced optic achieves (`achieved`, `AchievedRegion`): the power of the rays crossing the aperture upward, per cell of position and angle, from four seeds. `intensity_against` compares its intensity with a prescribed shape, `outside_share` gives the share outside the prescribed region, and `draw_regions` draws both as SVG (`C-SMS-03`). |
| `analysis/sms_field.py` | The field behind an SMS lens from its own edge rays, nothing traced (`SMSField`, `C-FIELD-09`). The windows of light at a point are found by tracing back through both surfaces to the source, each bounded by a source edge's ray or a rim ray; J is summed over the windows. `refraction` and `refractive_disturbance` give, along the exit surface, J inside and outside, J.N on both sides (equal: étendue conserved), and the angle the surface bends the field lines by, the refractive disturbance beside `mirror_disturbance` for mirrors. |
| `analysis/coupling.py` | Couples or shapes (Chaves §10.4, `C-FIELD-10`): `coupling_report` gives U1 (emitter to the entry aperture), U2 (exit aperture to the receiver), U3 (to the lit stretch) and U4 (what the optic delivers), each from `etendue_strings`; the verdict (couples when U1 = U2, shapes when U1 < U2, cannot when U1 > U2), the margin U2/U1 − 1 and its tolerance class (`etendue.tolerance_class`). Given a scene, U4 and the lit stretch are measured (`measured_field.crossing_power`). `apertures_of` reads a lens's entry and exit apertures from its labelled edges. |
| `analysis/vector_flux.py` | `LambertianSegments` (one-sided Lambertian pieces in one medium, a piece's end possibly at infinity, `toward(d)`: a half-line; `intervals` seen from a point; `from_dict`, `as_dict`); `vector_flux`, `half_angle_deg`, `zone` (the edges bounding the light at a point, a corner where two pieces meet not one of them); `potential_G` (G along a straight line, by Gauss–Legendre); `flow_line` (RK4 along **J**/\|**J**\|, going on across zone boundaries, each found by bisection and kept, a tangent jump there refused, or stopping at the first with `stop_at_zone`; stopping at its length, a box, or the source; `FlowLine`); `flow_lines_by_etendue` (k + 1 lines through a cut divided into equal étendue, `EtendueCut`); `FieldError`. `LambertianSegments(obstacles=...)`: opaque segments or polygons; a point sees a piece only where none is in the way (`_unblocked`: the interval split at the obstacles' corners, each part tested along its middle direction), each window's ends named by the piece end or the corner (`O<k>.v<i>`) and carrying its point; a point inside an obstacle is refused. `vector_flux_grid`: **J** over arrays of points at once, equal to `vector_flux` to the last bit or two (numpy's trig against the math module's; bit-identical where they agree), NaN where singular (with obstacles, point by point). |
| `analysis/measured_field.py` | **J** measured from a trace, nothing added to the scene: `Grid`, `track_length` (the track-length estimator, Σ P ℓ **t** / A, each segment cut exactly at the grid's lines, vectorised), `measure_vector_flux` (`MeasuredField`: the mean of one trace per seed on a fresh copy, every ray traced, `MIN_BRIGHTNESS_EXP`; the noise floor from the seeds), `lstar_of_beam` (L* = P / 2nW sin α), `divergence`, `analytic_on` (an analytic field averaged per cell), `crossing_profile` (the irradiance on a line from the rays crossing it), `crossing_power` (the net power crossing a segment, the power each source emitted, and where the crossings fell), `mirror_disturbance` (`Disturbance`: the measured field against an element's design field inside a region, in units of the noise, `C-FIELD-04`). |
| `analysis/field_3d.py` | What a 2D field says about the solid. `disk_vector_flux` (**J** of a Lambertian disk, Chaves eq. 5.51–5.52 times n², without cancellation; arrays accepted), `disk_etendue` (eq. 5.50), `disk_half_angle_deg`, `disk_flow_line` (RK4 in a meridian plane, `DiskFlowLine`), `polygon_vector_flux` (**J** of a flat Lambertian polygon, (n²/2) Σ αᵢ ĝᵢ, Field Theory eq. 3.32: one-sided, 0 behind it and in its plane, `C-PLANE-03`), `trough_etendue` (U₃D = (π n / 2) L U₂D, and the same summed over slices of p₃), `validity_3d` (for a generator: exact flow lines for an extrusion and for a revolved disk, an approximation for any other revolved field, nothing undeclared; with a reduction report, the rays the trace is exact for), `Field3DError`. `C-FIELD-05`. `vector_potential_polygon`, `vector_potential_disk` and `flux_through_polygon`: a flux as a contour integral (`C-FIELD-11`). `elliptic_disk_vector_flux` (`C-FIELD-12`), and `patch_vector_flux`, a parallelogram whose brightness follows cosᵐ or a measured distribution (`C-FIELD-13`). |
| `analysis/field_layer.py` | `draw_field_layer`: a field as an `SVGRenderer` layer (`layer-field`): the half-angle background (|**J**|/2n on the sequential scale), **J** arrows, zone boundaries between cells of different zones, flow lines (an `EtendueCut`'s, with their etendue), a `Disturbance` cell by cell on the fixed residual scale; each element with its id and value (`KB6`). |
| `analysis/p3_slices.py` | An extruded optic traced in 3D by the 2D engine, one momentum along the extrusion at a time: `slice_scene` (each glass's index read through `apparent_ratio`, √(n² − p₃²)/√(1 − p₃²), per wavelength; the copy marked, its scene file keeping the mark), `in_section` (a slice's S back to ∫ n* ds), `slice_weights` (an isotropic filament: uniform in p₃; a Lambertian strip: (2/π)√(1 − p₃²)), `sum_over_slices` (`SliceSum`: the solid's share, `fresnel_exact` false through glass, `KW-SYM-01`). Paths and total internal reflection exact (`C-SYM-08`). |
| `analysis/dilution.py` | `map_c`, Map C of a tube set (`MapC`): per source (`SourceDilution`) the étendue it gave (the box its seeds cover in (x, p), each end widened by half its edge gap), the window its delivered light needs at the receiver over that (the window dilution), the ideal window |p − p0| ≤ U/(2W), the local outline and the covered cells at each cell count with the rays per cell; per tube (`TubeDilution`) the share of its light outside the ideal window. A point source, a source off one line or a receiver that is not a line detector is refused (`DilutionError`). |
| `analysis/flowline_pair.py` | `FlowLinePair`, a recipe: the general Winston–Welford design, two `SplineMirror`s through the flow lines from two start points of any `LambertianSegments` field, each with **J**'s direction as its tangent; the CPC, the trumpet and the CEC of `nonimaging_design` are its closed forms. It lives here, not with them, because it integrates the field. |

## What it produces

- Étendues and budgets as plain numbers and dataclasses with `as_dict`.
- Fields and flow lines as points, unit tangents and the zone of each point,
  JSON-ready.

## What it needs from elsewhere

- `nonimaging_design`'s `optical_elements.flowline.base.FlowLineMirrors` and `SplineMirror`, which
  `FlowLinePair` is built of.
- `nonimaging_design`'s `nonimaging_geometry.hyp`, as the oracle a flow line
  of a flat source is checked against (tests only).

## Promises this component makes and relies on

| Contract | This component's part |
|---|---|
| `C-ETENDUE-01` | **Owns** it. The étendue across a segment is the same from the strings, from the optical paths and from the flux of **J**. |
| `C-FIELD-01` | **Owns** it. **J** of a Lambertian segment lies along the bisector of the edge rays, points away from the source, and has magnitude 2n sin θ. |
| `C-FIELD-03` | **Owns** it. Map C reads no dilution for an ideal optic (a full CPC: window 1, no light outside the window in any tube) and some for a spoiled one, from an extended source only. |
| `C-FIELD-02` | **Owns** it. A flow line of a flat Lambertian source stays on its hyperbola, to a bound measured for the step, fourth order in the step. |
| `C-FIELD-04` | **Owns** it. The measured field of an ideal flow-line mirror is its design field within the estimator's noise; a mirror off its flow line reads above it. |
| `C-FIELD-09` | **Owns** it. The field behind an SMS lens from its edge rays is the measured field of its lossless trace; across a refracting surface J.N is conserved, and the bend is the refractive disturbance. |
| `C-FIELD-10` | **Owns** it. An optic's four étendues are Hottel's strings between its emitter, apertures and receiver; it couples exactly when U1 = U2 (margin 0, first-order tolerance), shapes when U1 < U2; traced, U4 = U1. |
| `C-FIELD-11` | **Owns** it. The flux from a polygon through a polygon, by a contour integral, is the surface integral. |
| `C-FIELD-12` | **Owns** it. An elliptic disc's field is the many-sided polygon's. |
| `C-FIELD-13` | **Owns** it. A patch that is not Lambertian has the field of its rays. |
| `C-SMS-03` | **Shares** it with `nonimaging_design`. A prescribed-intensity optic, traced, gives its intensity with no light outside the region. |
| `C-FIELD-08` | **Owns** it. The pattern's first-order change with a rigid motion of the source equals the analytic field moved and differenced, and the traces within their noise; a sweep shows the margin's shape. |
| `C-KOH-03` | **Owns** it. A Köhler design's pattern keeps its shape over the integration area: its shape difference is below a stated fraction of its base optic's, with its seed noise (the channelled RR lens against the RR lens; the prescribed-irradiance Köhler lens against its smooth lens, whose pattern it also gives with the whole emitter); each channel's output cell keeps its x-extent while the source moves. |
| `C-KOH-04` | **Owns** it. The superposed-patch prediction is returned with the traced irradiance and their difference, never alone, in the trace's units; on Example 12.1 within its stated aberration share. |
| `C-KOH-07` | Shares it with `nonimaging_design`: the pair's shift traced, its tilt and crosstalk (`steering_sweep`). |
| `C-K3D-06` | Shares it with `nonimaging_design`: plate 2 turned, the beam's width, centre and crosstalk (`rotation_zoom_sweep`). |
| `C-K3D-05` | **Owns** it, with `optiland_scene_bridge`. The 3D patch sum is never alone. |
| `C-KOH-08` | Shares it with `nonimaging_design`: where a dome's light appears to come from, seen from each side (`apparent_origins_3d`). |
| `C-KOH-09` | **Owns** it, with `optiland_scene_bridge`. One irradiance map for each die of a source, under its name and with its noise; the maps add up to the whole source's. |
| `C-FIELD-14` | **Owns** it. Bare rectangular dies' irradiance is the polygon field's, exactly; the traced maps are it within the noise. |
| `C-ET2D-01` | **Owns** it. A sheet normal to a wavefront has no étendue around a closed curve: exactly for a plane wavefront, as the spacing squared for a curved one. |
| `C-ET2D-02` | **Owns** it. A strip at ±θ carries 2 n L sin θ; two edge points give Hottel's strings in 3D, equal in size to `etendue_strings`, and the limit of the line integral over any curve. |
| `C-ET2D-03` | **Owns** it. A sheet in one plane, placed anywhere in 3D, carries the 2D étendue of that plane's optic. |
| `C-PLANE-03` | **Owns** it. A flat Lambertian polygon's field is eq. 3.32: the disk's in the limit of many sides, a rectangle's view factor, nothing behind it. |
| `C-FIELD-07` | **Owns** it. The net light crossing a symmetry axis is zero for symmetric light and first order in a small decenter; analytic and measured agree. |
| `C-FIELD-06` | **Owns** it. The etendue's sensitivity to a rigid motion equals finite differences of the strings, is stationary for a decenter of a symmetric layout, and a design with no margin loses light linearly. |
| `C-FIELD-05` | **Owns** it. A Lambertian disk's field is the book's and its flux is eq. 5.50's étendue; its meridional flow lines are the strip's hyperbolas and its magnitude is not; a trough's étendue is the section's over p₃; every field result carries `validity_3d`. |
| `C-SYM-08` | **Owns** it. A p₃ slice at p₃ = 0 traces as the plain scene, and an extruded mirror-only optic gives the same projected paths at every p₃; powers through glass are not promised (`KW-SYM-01`). |

## Known gaps

- Obstacles: a piece that hides another is refused, not computed.
- A **J** measured from a trace and the disturbance of a mirror against its design field are not built yet;
  nor is the field of a Lambertian disk in 3D.
- Map C needs an extended source: the builder's point sources have none, and `list_flux_tubes` says so.
- The CEC's design field is not written down: Chaves Sec. 3.2 builds it by the edge-ray principle, not
  from a field, and the field its ellipses are flow lines of is still to be derived.
