# `imaging_measures`

Imaging lenses traced with Optiland, and measured the ways the books measure
them.

Optiland holds a lens as an `Optic` and traces it: paraxial rays, real rays,
wavefronts, the PSF and the MTF. This component builds that `Optic` from a
book's listing or a construction, and reads it as a lens designer does: wave
coefficients in the book's sign, Seidel tables with an aimed chief ray, fifth
order surface by surface, ray fans, colour foci, the MTF through focus,
relative illumination, ghosts, stress, vignetting, tolerances. It also holds
the design method that needs real rays: thickening, the Seidel re-solve, the
staged merit function and the optimisers.

It is the bridge half of imaging. `imaging_algebra` gives the algebra it is
checked against, and `imaging_agentic` gives an agent and the graph access
to it.

## Concepts this component realises

- **`KC1`.** All tracing is Optiland's, through this bridge package; the core
  never imports it.
- **`KC8`.** Per-surface tables from the traced lens: Seidel and Buchdahl
  tables, stress, the merit items, the tolerances.
- **`KC9`.** The design steps that need real rays (thicken, re-solve,
  optimise in stages) each recorded on the lens.
- **`KD5`.** Every measure is set beside a second route: Optiland's own
  measure of the same thing, or the core's algebra.
- **`KD15`.** A generated starting point (`protolens`) is set beside the
  book's construction and optimised the same way.
- **`KC10`.** A lens after a nonimaging optic is asked what share of the light there it accepts
  (`accepted_etendue`) and is shaped on that light (`light_lenses`), not on its sharpness alone.
- **`KD16`.** The collection built here is checked in Optiland, each design's
  focal length against its own; an opened design says what, if anything,
  confirms it (`C-IMG-64`, `C-IMG-67`).

## Modules

All in `ray_tracing_shapely_optiland/`.

| File | What it holds |
|---|---|
| `imaging.py` | A prescription's rows into an Optiland `Optic`; wave coefficients in the book's sign; glass by catalogue only. |
| `catalogue.py` (imaging part) | A glass held at printed indices; materials for a band beyond the visible. |
| `lens_design.py` | The method end to end: specification, two-doublet construction, thickening, Seidel re-solve, RMS optimisation, the report; `specification_from_gate`, a specification from the light at a gate, the gate kept with it (`C-LIGHT-04`). |
| `starting_points.py` | `protolens` starting points behind the `design` extra; the prescription's rows read back from an `Optic`; `DesignSweepSpec` with the light a lens accepts beside its spot (``"accepted"``, `accepted_metrics`, `gate_for`) and published lenses measured in batches (``"entries"``, `measure_entry`) (`C-LIGHT-10`). |
| `lens_layout.py` | A first-order layout as an Optiland lens of paraxial surfaces. |
| `lens_operations.py` | Scale, reverse, split, bend and re-aim on an `Optic`. |
| `lens_staged.py` | A merit function grown in stages, minimised by the core's damped least squares; test plates fitted. |
| `lens_merit.py` | A design program's merit function: items with value, target and weight. |
| `lens_configurations.py` | One lens optimised over several configurations. |
| `lens_tables.py` | A Seidel table from Optiland's own ray aiming. |
| `lens_orders.py` | Transverse aberrations by order, fitted to real rays. |
| `lens_buchdahl.py` | Buchdahl's third, fifth and seventh order per surface, mirrors included. |
| `lens_wavefront.py` | The Zernike terms each surface adds to the real wavefront; the Seidel terms in the same RMS units. |
| `lens_measures.py` | Ray fans, the fan's wavefront and the ring MTF, beside Optiland's own. |
| `lens_evaluation.py` | Strehl, RMS wavefront, MTF at named frequencies, encircled energy, the sine condition. |
| `lens_operating.py` | The polychromatic MTF through focus; best focus; depth of focus. |
| `lens_colour.py` | Each colour's paraxial, best and zonal focus from real rays. |
| `lens_afocal.py` | An image at infinity judged in angle; the vergence in diopters. |
| `lens_stress.py` | An `Optic`'s paraxial rays per surface as the core's; W, S, R. |
| `lens_system.py` | Pupil coefficients by two routes; a lens given an external stop; two lenses joined. |
| `lens_radiometry.py` | Relative illumination by four routes; `accepted_etendue`, the share of a gate's light a lens accepts (`C-LIGHT-05`): its Jacobian-weighted pupil cone overlapped with the gate's at each height, as given, telecentric and with the best field lens. |
| `light_lenses.py` | Lenses shaped on the light a nonimaging optic hands over (`C-LIGHT-07`): `ConicSinglet` (two conic faces, thickness from its sags), `lens_train`, `trace_light` (a core `PlaneLight` traced by Optiland, rims cutting), `rim_clearance` (the least air across each gap out to its faces' smaller rim), `lenses_on_light` (a thin `ZoomLayout` made real, curvatures, conics and every position's gaps shaped on the light merit, every gap keeping 0.5 mm of air at every height: a hard limit; a position's target a beam or a spot read past the lenses), `LensesAfter` (lenses kept fixed after an optic as a merit of the light on its plane, with the room they leave it). |
| `lens_vignetting.py` | Vignetting from the clear apertures, by Optiland and by the 2D section. |
| `lens_ghosts.py` | Ghosts by three routes: first order, `GhostAnalysis`, the 3D trace. |
| `lens_tolerance.py` | Tolerances as Optiland's `Tolerancing`, with the book's criterion; Monte Carlo as a sweep. |
| `lens_zoom.py` | A zoom as `MultiConfiguration`; a zoom listing's positions as lenses. |
| `lens_decentred.py` | A decentred listing in absolute coordinates; real rays from any point; two-ray focus. |
| `lens_mirrors.py` | Mirror systems as Optiland optics. |
| `lens_catadioptric.py` | A catadioptric lens's physical faces, each used once or several times. |
| `lens_miniature.py` | A phone lens: plastics, aspheres, the sensor's specification read on it. |
| `lens_stock.py` | A lens of catalogue parts, built and substituted; every air space keeps its least air out to its faces' rims, not only on the axis (`air_clearance`, `C-IMG-17`). |
| `lens_prescription.py` | The core's `LensPrescription` as an Optiland `Optic` (`optic_of`), and any `Optic` read back as one (`prescription_of`). |
| `lens_collection.py` | The lens collection built from the installed os-optics-lens and checked: each entry opened in Optiland, its paraxial focal length against the record's (`python -m ray_tracing_shapely_optiland.lens_collection build`), and its index written; an entry opened as a lens with its citation (`open_entry`, the `lens_from_collection` block); the agent's three tools on it (`describe_collection_schema`, `query_collection`, `open_collection_design`), registered with the lens tools; the stock list from optoparts built and each part checked at its design wavelength (`build_stock_list`, `check_stock`, the command `stock`). |
| `lens_db.py` | A lens as thirteen SQL tables, each filled from its record by the function above that computes it, when a query names it, its Seidel tables with the paraxial or the aimed chief ray; the stop shift, the sums' sensitivity and the limiting order. |
| `lens_section.py` | An `Optic` as a `LensSection`, the same rays compared; groups decentred and tilted; traced by the 2D simulator into a context of its own, its faces named as surfaces (`traced_section`). |

## What it produces

- **`P-LENS-SPEC`**: what a lens must do (`lens_design.Specification`).
- **`P-LENS-PRESCRIPTION`**, read from any `Optic` a builder makes
  (`lens_prescription.prescription_of`), and the rows `prescription_optic`
  reads and `starting_points.rows_of` writes back.
- **`P-LENS-DATABASE`**: a lens's tables for SQL (`lens_db.LensDatabase`).

## What it needs from elsewhere

- **`P-LENS-PRESCRIPTION`** from `imaging_algebra`: the record it builds an
  `Optic` from.
- **`P-LENS-SECTION`** from `imaging_algebra`, to compare the 2D trace with
  Optiland's.
- The algebra of `imaging_algebra`, which most measures are checked against.
- Optiland's sequential `Optic`, its glass catalogues and its analyses (not a
  port: an outside library).
- `flows` executors for the long runs (a tolerance Monte Carlo, a design
  sweep).

## What it does not do

- Put a lens on a wire or in front of an agent: `imaging_agentic` does.
- Trace a lens in 3D as a solid: `optiland_scene_bridge` does, once the
  section is revolved (`C-IMG-08`).
- Freeform or plane-symmetric systems; a group moved out of its meridional
  plane.

## Promises this component makes and relies on

| Contract | This component's part |
|---|---|
| `C-IMG-01` | **Shares** it with `imaging_algebra`. A wave coefficient is in waves at a stated wavelength and in the book's sign; Optiland's Seidel sums reach it by one stated rule. |
| `C-IMG-03` | **Shares** it with `imaging_agentic`. A design report is never a prescription alone: it carries the specification, the construction, its steps, the lens and its glasses with their catalogues. |
| `C-IMG-04` | **Shares** it with `optiland_scene_bridge`. A glass is named with its catalogue and resolved strictly: a bare name, or one its catalogue does not hold, is refused. |
| `C-IMG-05` | **Shares** it with `imaging_algebra`. A lens drawn in the 2D scene traces its meridional rays as Optiland does, to 10 nm, and names every face it lays flat and every glass it cuts. |
| `C-IMG-07` | **Shares** it with `imaging_agentic`. With hard edges, the re-solve and the optimiser keep every element's and every air space's edge at its real rays' height as constraints, or name the surface whose rays a face cannot reach. |
| `C-IMG-08` | **Shares** it with `imaging_agentic`, `imaging_algebra`. A lens on its axis, or with a group moved off it, is one lens in the sequential trace, the 2D section and the 3D trace. |
| `C-IMG-09` | **Shares** it with `imaging_algebra`. A lens's image quality read from its wave coefficients agrees with Optiland's diffraction, and a specification's quality targets reach its report. |
| `C-IMG-10` | **Shares** it with `imaging_algebra`. A lens's stress and symmetry (W, S, R) and its thick Petzval radius read from its rays are the book's algebra on that lens. |
| `C-IMG-11` | **Shares** it with `imaging_algebra`. A lens toleranced as the book reads it: each tolerance on the surfaces it names, the back focus at the criterion's best in every trial, a Monte Carlo seeded and stored chunk by chunk. |
| `C-IMG-12` | **Shares** it with `imaging_algebra`. A lens's pupil coefficients agree by the exchanged rays and by Table A2.1, and two lenses join into one system only when their images and pupils meet, its primary aberrations the sum of theirs. |
| `C-IMG-13` | **Shares** it with `imaging_algebra`. A ghost is reported with the route that found it, and the first-order, sequential and 3D routes agree on the close ghosts and on the light each carries. |
| `C-IMG-14` | **Shares** it with `imaging_algebra`. A zoom is one lens in N configurations, its image held at each and its positions those of the cam curves; one lens is optimised over its configurations together. |
| `C-IMG-15` | **Shares** it with `imaging_algebra`. A mirror system's primary aberrations by the structural coefficients, by the sums surface by surface and by Optiland agree; distortion is read where it is right. |
| `C-IMG-16` | **Shares** it with `imaging_algebra`. A miniature lens's specification, moulding and thermal checks read on an Optiland lens are the core's arithmetic on that lens's numbers. |
| `C-IMG-17` | **Shares** it with `imaging_algebra`. A lens of catalogue parts built in Optiland carries each part's own radii, thicknesses and glasses, and an element's focal length there is the core's on the same numbers. |
| `C-IMG-18` | **Shares** it with `imaging_agentic`, `imaging_algebra`. A lens operation keeps what it should (scaled, the aberrations in proportion and the distortion in per cent; turned round, the even terms; split or bent, the element's focal length), and the merit function by categories is the merit function. |
| `C-IMG-19` | **Shares** it with `imaging_algebra`. A lens with conic and aspheric faces and mirrors is one lens in the sequential trace, the 2D section and the 3D trace, its obscured light and its sky light counted apart. |
| `C-IMG-20` | **Shares** it with `imaging_algebra`. A glass held at printed indices is exact at them and refused outside them, and a lens's vignetting is measured from its clear apertures by two routes that agree. |
| `C-IMG-21` | **Shares** it with `imaging_algebra`. A lens laid out to first order is traced by the y-nu trace, its marginal and chief rays found by linearity, and the same layout as an Optiland lens of paraxial surfaces traces alike. |
| `C-IMG-22` | **Makes** it. A lens's aberrations by order are fitted to real rays, the third order being the Seidel sums, each higher coefficient reported with its residual and spread; the stop-shift equations move the sums; the astigmatic foci are found by real rays. |
| `C-IMG-24` | **Shares** it with `imaging_algebra`. A merit function is built in stages from named defects and minimised by damped least squares that records each step; constraints are met exactly, the solves hold the first order, and a stage reaches the same minimum from nearby starts. |
| `C-IMG-25` | **Shares** it with `imaging_algebra`, `manufacturability`. A lens is toleranced from a per-surface table with a distribution per kind of error and judged by any measure of the as-built lens, the assembler's compensations made inside the measure; the shop grades and the budget arithmetic are exact. |
| `C-IMG-27` | **Shares** it with `imaging_algebra`. A finished lens's operating point is read from curves a trace samples, the image put back after every sweep; the working F-number at a conjugate counts the pupil magnification; a finite-conjugate lens's principal-point separation follows from its listing's first order. |
| `C-IMG-28` | **Shares** it with `imaging_algebra`. A lens's image irradiance follows the closed forms on the axis, and its relative illumination is the power the 3D trace delivers over the image area per solid angle, read beside the pupil's area, Optiland's direction-cosine area and cos^4 with the measured vignetting. |
| `C-IMG-29` | **Shares** it with `imaging_algebra`. A per-surface Seidel table names its chief ray, either the paraxial ray through the stop's centre or the chief ray aimed at the real one, and reports the stop shift between the two. |
| `C-IMG-31` | **Shares** it with `imaging_algebra`. Aberrations measured from traced rays (the wavefront integrated from a fan, the geometric MTF summed over equal-area rings, Conrady's D − D chromatic wavefront) each agree with Optiland's own measure of the same lens. |
| `C-IMG-35` | **Shares** it with `imaging_algebra`. An image at infinity is judged in angle (the direction cosines and a perfect lens behind give the same angular aberrations, their vergence is in diopters, and the Seidel sums' angular forms are their third order). |
| `C-IMG-36` | **Shares** it with `imaging_algebra`, `optiland_scene_bridge`. A lens for the thermal infrared is traced in materials whose data covers its band (a material is refused where its data stops short of the band, a black body's photons are counted at a wavelength and over a band, and the optimiser takes infrared materials). |
| `C-IMG-37` | **Makes** it. A face used twice is one record (the sequential model lists it at each pass, the drawing shows it once with the holes and silvered zones real rays need, and the obscuration is counted by real rays). |
| `C-IMG-38` | **Makes** it. Fifth order per surface is the change in the real rays' expansion across the surface (fitted in successive spaces with the rays aimed at the paraxial pupil, scaled by −2n′u′ of each space, differenced; the totals are the image-space fit). |
| `C-IMG-39` | **Shares** it with `imaging_algebra`. A printed merit function is recomputed item by item from real rays at the rays' fixed pupil points (the rays found from their image-space cosines; Conrady colour from the listed dispersions; focal lines from close rays; limits counted only when broken), and damped least squares takes either damping form with the halving search. |
| `C-IMG-40` | **Shares** it with `imaging_algebra`. A lens's secondary spectrum is judged at each colour's real best focus, with its paraxial and zonal foci beside it; a glass no catalogue holds is rebuilt from its printed index, Abbe number and a stated partial dispersion, and the thin-lens apochromat conditions are the core's. |
| `C-IMG-41` | **Shares** it with `imaging_algebra`. A Gaussian beam is carried through a lens's paraxial matrix by its q parameter and judged against the 1/e² clear apertures; an afocal lens's wavefront is measured from a plane at right angles to the chief ray, and its coma by the sine condition's output height. |
| `C-IMG-42` | **Shares** it with `imaging_algebra`. A zoom listing is one prescription and a table of positions; each position's first-order quantities come from the record, and each position is built as its own lens for real rays. |
| `C-IMG-43` | **Shares** it with `imaging_algebra`. A decentred listing states SIGMA's convention; each surface is placed from one axis or a new axis, built in Optiland in absolute coordinates, and focused by two close real rays. |
| `C-IMG-44` | **Shares** it with `imaging_algebra`. Manufacture's arithmetic is stated and test plates are fitted one surface at a time; the nearest plate, the edging axis through two centres, and the wavefront a figure error makes. |
| `C-IMG-45` | **Makes** it. Fifth order per surface with mirrors uses the Seidel sums' sign convention (the index changes sign at each reflection, slopes and heights stay in the fixed axis), so the third-order rows are the signed Seidel rows. |
| `C-IMG-46` | **Relies** on it. A lens prescription is one record, which round-trips through its JSON form, and a malformed one is refused by name. |
| `C-IMG-47` | **Shares** it with `imaging_agentic`. Every builder's lens is its record's lens - an Optiland Optic read back as a LensPrescription and built again is the same lens, surface by surface, Seidel sums and real rays exactly. |
| `C-IMG-48` | **Shares** it with `imaging_agentic`, `imaging_algebra`. A lens is asked by SQL - thirteen tables filled from its record by the functions that already compute each number, only when a query names them, read-only and capped, and five tools that read them. |
| `C-IMG-49` | **Shares** it with `imaging_agentic`, `imaging_algebra`. A lens's section is traced on request into a context of its own - each object and face mapped to the lens's surface, in a barrel with a mount ring at each rim, its rims the record's clear semi-diameters, for the questions a sequential trace cannot answer. |
| `C-IMG-63` | **Shares** it with `imaging_agentic`. Each surface's share of the real wavefront is the change of the Zernike fit across it, each space measured against its own reference; the surfaces and the image shift add up to Optiland's ZernikeOPD, and the agent tool's answer carries its unit, sign and the Seidel terms in the same units. |
| `C-IMG-65` | **Shares** it with `imaging_algebra`. The lens collection is searched through one read-only index, its flagged designs left out unless asked, and a design found opens as a lens that keeps its citation. |
| `C-IMG-67` | **Shares** it with `imaging_algebra`. An opened collection design says what confirms it (`confirmed_by`): the patent, a second source, or nothing. |
| `C-IMG-66` | **Shares** it with `imaging_algebra`. Stock lenses fetched from optoparts at a pinned commit are listed once per lens and each checked at its own design wavelength (`check_stock`, the command `stock`; the crystals' names in `GLASS_ALIASES`), and a design published twice is found once. |
| `C-IMG-64` | **Shares** it with `imaging_algebra`. A published lens record becomes a lens record with its citation, or is refused by code; nothing is corrected silently, the source's own approximations travel with it, and its focal length is checked in Optiland. |
| `C-VOCAB-02` | **Shares** it with `imaging_agentic`, `imaging_algebra`. The imaging modules' parameters use the vocabulary's words, and no name is both a block and an agent tool. |
| `C-LIGHT-04` | Shares it with `analysis_field`: `specification_from_gate`, and the gate kept through the specification's JSON. |
| `C-LIGHT-05` | **Owns** it. The light a lens accepts from a gate: the Jacobian-weighted overlap of the cones, as given, telecentric and with the best field lens. |
| `C-LIGHT-07` | Shares it with `analysis_field`: real conic lenses traced by Optiland and shaped on the light. |

## How it is shipped

In the Optiland bridge distribution, `ray_tracing_shapely_optiland`, beside
the 3D bridge. `starting_points` needs the `design` extra.
