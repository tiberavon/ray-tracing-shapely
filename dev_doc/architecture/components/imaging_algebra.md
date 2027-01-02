# `imaging_algebra`

The algebra and geometry of imaging lenses, with no ray tracer: what a
lens-design book computes by hand.

An imaging lens is designed from its first-order layout and its primary
aberrations long before a real ray is traced. This component holds that
arithmetic: thin-element aberration coefficients and the constructions solved
from them, paraxial ray tables surface by surface, the Seidel sums and the
higher-order bookkeeping, colour and temperature, image quality in closed
form, tolerance arithmetic, and the lens drawn in the 2D scene. It follows
four books (Sasián's *Introduction to Lens Design*, Shannon's *The Art and
Science of Optical Design*, Kidger's *Fundamental* and *Intermediate Optical
Design*, `04_references.md`), and each module says which.

Its sibling `imaging_measures` traces the same lenses with Optiland, and
`imaging_agentic` puts them on a wire and in front of an agent.

## Concepts this component realises

- **`KC1`.** Algebra and geometry over the engine: no ray tracer, no
  Optiland, no scipy. The 2D section builds `SingletLens`es and `Blocker`s and
  adds nothing to `core/`.
- **`KC2`.** A lens is built from what it must do (a focal length, an
  F-number, a field, the aberrations to cancel): the constructions give the
  radii.
- **`KC8`.** Aberrations are tables per surface, their totals the sums:
  Seidel tables, pupil sums, stress, the stop shift to any surface.
- **`KC9`.** The constructions are the reasoned steps before an optimiser:
  thin shapes, achromats, two groups, the triplet, first-order layouts.
- **`KD5`.** Each route has a second one: the thin sums against Optiland's
  paraxial trace, a Seidel table against a book's printed one.
- **`KD9`.** The books' numbers are in notebooks, never their text.
- **`KD16`.** A collection design is *checked* when its own numbers agree and
  *confirmed* only by a second source or the original, surface by surface,
  with the lineage of each source recorded (`C-IMG-67`).

## Modules

All under `optical_elements/imaging/`, but for the matrix sheet, which draws and so sits in `analysis/` with the
other drawing layers.

| File | What it holds |
|---|---|
| `structural.py` | Structural coefficients σ of thin elements; Seidel sums and wave coefficients from them (in waves of a wavelength in µm, checked as light, or as lengths: `wave_coefficients_mm`); stop shift; a mirror; `combine`. |
| `field_curves.py` | Petzval, sagittal, medial and tangential field curves; artificial flattening. |
| `chromatic.py` | Achromat, apochromat, secondary spectrum, athermal pair; V over any band; a glass from n, V and a partial dispersion. |
| `thin_doublet.py` | The thin achromatic doublet's coefficients, its aplanatic and coma-free cemented shapes. |
| `two_group.py` | Two thin groups (telephoto, reverse telephoto, two positive); the Petzval rule of thumb. |
| `triplet.py` | The thin triplet from its marginal ray heights; its three bendings. |
| `layout.py` | A first-order layout by the y-nu trace, with solves, invariant and clear diameters. |
| `seidel_tables.py` | A per-surface Seidel table naming its chief ray (paraxial or aimed at the real one); a lens record's table, its signs set at each mirror (`seidel_table_of`). |
| `eccentricity.py` | The chief ray from the marginal by the eccentricity; stop shift; Wynne's pupil relations. |
| `pupils.py` | Pupil aberrations from the paraxial rays (`pupil_coefficients` in waves of a wavelength in µm, `pupil_coefficients_mm` as lengths). |
| `lens_forms.py` | Classical closed forms: transverse aberrations from the sums; angular forms for afocals. |
| `stress.py` | Power spread (W), symmetry about the stop (S), n sin I; the thick Petzval radius. |
| `mirrors.py` | Mirror systems to fourth order: signed indices, conics and A₄, two-mirror solutions. |
| `decentred.py` | Decentred listings in SIGMA's convention: surface frames, rotations, closest approach. |
| `zoom.py` | Zooms to first order: two-group motions, cams, the Donders afocal; a zoom listing and its positions. |
| `gaussian_beam.py` | Gaussian beams: q through a (y, nu) matrix, waist, divergence, aperture transmission. |
| `matrices.py` | A layout as a chain of unimodular 2 × 2 matrices on (y, n u), one per gap and power (`layout_steps`, `system_matrix`, `trace_steps`); a product read (`read_matrix`: object and image, afocal, the focal planes); the pupils from the chief ray (`layout_pupils`); the stop imaged through one side as a layout of its own (`pupil_layout`). |
| `analysis/matrix_sheet.py` | `draw_matrix_sheet`: a layout drawn as a scene with its rays and, under it, a matrix per step, their product, its reading and the ray table; views of the system and of either pupil; every number drawn returned. |
| `cardinal.py` | A centred lens's six cardinal points (F F′, P P′, N N′), each from its first surface, with any medium on each side: from a matrix (`cardinal_points_of_matrix`, the formulas once), from surfaces (`cardinal_points`), a `Layout` (`layout_cardinal_points`) or a `LensPrescription` (`prescription_cardinal_points`); `ZoomListing.cardinal_points` and `read_matrix`'s `cardinal` use it. |
| `analysis/cardinal_drawing.py` | `draw_cardinal_points` (the marks and labels on any picture, one label where points coincide, an arrow for a point off the picture) and `draw_cardinal_diagram` (the lens to scale with its points and the media shaded). |
| `evaluation.py` | Image evaluation in closed form: Airy pattern, Strehl, wavefront variance from the coefficients. |
| `image_quality.py` | Image quality as rules, each with its source and range. |
| `ray_measures.py` | Aberrations from traced rays: a fan's wavefront, equal-area rings, the geometric MTF. |
| `operating_point.py` | A finished lens's working depth, diffraction-limited F-number, best aperture. |
| `radiometry.py` | Image irradiance, T-number, cos⁴, Fresnel transmission; photons over a band. |
| `ghosts.py` | Two-bounce ghosts to first order. |
| `least_squares.py` | Damped least squares as a lens program takes its step, with exact constraints. |
| `sampling.py` | Field and pupil sampling, equal-area points, the eye's spectral weights. |
| `operations.py` | Scale, reverse, split and bend on prescription rows. |
| `tolerancing.py` | Tolerance arithmetic: RSS, budgets, rings, Monte Carlo yield, test plates, centring. |
| `miniature.py` | A sensor's specification for a phone lens; plastics. |
| `stock.py` | Stock-lens lists in JSON, read and checked; a part's paraxial numbers; a part's other part numbers (`variants`). |
| `stock_sources.py` | Stock lenses from optoparts, fetched at a pinned commit into the user's cache after its terms are shown, and written as a stock list with each lens once, its coating variants under it. |
| `section.py` | `LensSection`: a prescription in the 2D scene, on any axis, with conics, aspheres, mirrors and moved groups; each object and face as a surface (`face_map`), a barrel with a mount ring at each rim (`add_barrel`). |
| `bricks.py` | Bricks: a lens fragment with the property it guarantees, checked when it is made by the paraxial trace and the Seidel sums - the C and A surface rules, an aplanatic meniscus, a buried surface, a field lens, thin shapes, an achromat, a flattening meniscus, two-group layouts, a symmetric pair, a Cooke triplet, a Schmidt camera, mirrors (`brick`, `BRICKS`). |
| `rule_lenses.py` | Lenses whose every curvature follows a surface rule, C concentric about the chief ray or A aplanatic, the stop in any air space: the layouts counted and listed (`layouts`, `layout_count`), the curvatures solved (`rule_curvatures`), the lens as a record scaled to its focal length (`rule_lens`), its real-ray spot through spheres at the best focus (`spot`, `trace_spheres`), one layout optimised by its distances and indices only (`optimise_layout`), many ranked (`search`). |
| `rule_search.py` | The rule-lens search as a sweep: layouts in chunks, one job each, every chunk stored (`RuleSearchSweepSpec`, `chunk_configs`, `rule_search_job`, `designs_of`). |
| `steps.py` | A design's steps on the record: parts joined with their spaces and stop, a thin lens thickened with its focal length held, a singlet removed, the stop moved, a conic set, the image refocused (`join`, `thicken`, `remove_element`, `move_stop`, `set_conic`, `refocus`); a lens made surface by surface from rules, C, A, M, a plane or a radius, scaled to its focal length (`chain`, `RULES`). |
| `collection.py` | Published designs from os-optics-lens converted into lens records with their citation, licence and notes, or refused by code; a collection folder built on the user's machine and read back; its SQLite index, searched by parameters (`find`) or opened read-only for SQL; the same lens published twice grouped, and found once. |
| `collection_reference.py` | The collection's designs compared with a second source (Beam42's listings, read on the user's machine) or the patent at f = 1; the reference set of designs so confirmed, with each source's lineage. |
| `prescription.py` | `LensPrescription`, the lens record: surfaces and system data, its JSON form, positions; made from rows, a zoom listing, a mirror system or a decentred listing. |

## What it produces

A **port** is something this component makes available for other parts of
the program to use.

- **`P-LENS-PRESCRIPTION`**: the lens record, `LensPrescription`, and the
  block type `lens_prescription` that carries it on a wire.
- **`P-LENS-COLLECTION`**: a published lens design with its origin, `CollectionEntry`, one line of a collection
  folder built on the user's machine, and the folder's index.
- **`P-LENS-BRICK`**: a lens fragment with its property and the checks of it, `Brick`, and the block type
  `lens_brick`.
- **`P-LENS-SECTION`**: a lens drawn in the 2D scene, which the 3D bridge
  revolves and the measures compare with Optiland.

## What it needs from elsewhere

- **`P-SCENE-PROTOCOL`** from `core_simulator`, through the `SingletLens`,
  `ConicMirror` and `Blocker` objects the section builds.
- The rows of `P-LENS-PRESCRIPTION`, which `operations.py` reads and writes.
- `optical_elements.symmetry` for a section laid along a scene axis.

## What it does not do

- Trace real rays in 3D, or call Optiland: `imaging_measures` does. The
  exceptions are the y-nu trace and the meridional real ray a Seidel table
  aims its chief ray with (`C-IMG-29`).
- Freeform or plane-symmetric surfaces.

## Promises this component makes and relies on

A **contract** is a written promise about what must be true at a boundary,
with a test that checks it.

| Contract | This component's part |
|---|---|
| `C-IMG-01` | **Shares** it with `imaging_measures`. A wave coefficient is in waves at a stated wavelength and in the book's sign; Optiland's Seidel sums reach it by one stated rule. |
| `C-IMG-02` | **Makes** it. A thin system's structural coefficients give the Seidel sums Optiland traces from it at vanishing thickness. |
| `C-IMG-05` | **Shares** it with `imaging_measures`. A lens drawn in the 2D scene traces its meridional rays as Optiland does, to 10 nm, and names every face it lays flat and every glass it cuts. |
| `C-IMG-08` | **Shares** it with `imaging_agentic`, `imaging_measures`. A lens on its axis, or with a group moved off it, is one lens in the sequential trace, the 2D section and the 3D trace. |
| `C-IMG-09` | **Shares** it with `imaging_measures`. A lens's image quality read from its wave coefficients agrees with Optiland's diffraction, and a specification's quality targets reach its report. |
| `C-IMG-10` | **Shares** it with `imaging_measures`. A lens's stress and symmetry (W, S, R) and its thick Petzval radius read from its rays are the book's algebra on that lens. |
| `C-IMG-11` | **Shares** it with `imaging_measures`. A lens toleranced as the book reads it: each tolerance on the surfaces it names, the back focus at the criterion's best in every trial, a Monte Carlo seeded and stored chunk by chunk. |
| `C-IMG-12` | **Shares** it with `imaging_measures`. A lens's pupil coefficients agree by the exchanged rays and by Table A2.1, and two lenses join into one system only when their images and pupils meet, its primary aberrations the sum of theirs. |
| `C-IMG-13` | **Shares** it with `imaging_measures`. A ghost is reported with the route that found it, and the first-order, sequential and 3D routes agree on the close ghosts and on the light each carries. |
| `C-IMG-14` | **Shares** it with `imaging_measures`. A zoom is one lens in N configurations, its image held at each and its positions those of the cam curves; one lens is optimised over its configurations together. |
| `C-IMG-15` | **Shares** it with `imaging_measures`. A mirror system's primary aberrations by the structural coefficients, by the sums surface by surface and by Optiland agree; distortion is read where it is right. |
| `C-IMG-16` | **Shares** it with `imaging_measures`. A miniature lens's specification, moulding and thermal checks read on an Optiland lens are the core's arithmetic on that lens's numbers. |
| `C-IMG-17` | **Shares** it with `imaging_measures`. A lens of catalogue parts built in Optiland carries each part's own radii, thicknesses and glasses, and an element's focal length there is the core's on the same numbers. |
| `C-IMG-18` | **Shares** it with `imaging_agentic`, `imaging_measures`. A lens operation keeps what it should (scaled, the aberrations in proportion and the distortion in per cent; turned round, the even terms; split or bent, the element's focal length), and the merit function by categories is the merit function. |
| `C-IMG-19` | **Shares** it with `imaging_measures`. A lens with conic and aspheric faces and mirrors is one lens in the sequential trace, the 2D section and the 3D trace, its obscured light and its sky light counted apart. |
| `C-IMG-20` | **Shares** it with `imaging_measures`. A glass held at printed indices is exact at them and refused outside them, and a lens's vignetting is measured from its clear apertures by two routes that agree. |
| `C-IMG-21` | **Shares** it with `imaging_measures`. A lens laid out to first order is traced by the y-nu trace, its marginal and chief rays found by linearity, and the same layout as an Optiland lens of paraxial surfaces traces alike. |
| `C-IMG-23` | **Makes** it. A rule of thumb for image quality is a function with its source and its range, each checked against the diffraction it approximates. |
| `C-IMG-24` | **Shares** it with `imaging_measures`. A merit function is built in stages from named defects and minimised by damped least squares that records each step; constraints are met exactly, the solves hold the first order, and a stage reaches the same minimum from nearby starts. |
| `C-IMG-25` | **Shares** it with `imaging_measures`, `manufacturability`. A lens is toleranced from a per-surface table with a distribution per kind of error and judged by any measure of the as-built lens, the assembler's compensations made inside the measure; the shop grades and the budget arithmetic are exact. |
| `C-IMG-26` | **Makes** it. The thin triplet's powers and spaces follow from its marginal ray heights, by the spaces, by the heights as a linear set with the lateral colour reached by iteration, and all four equations at once, alike. |
| `C-IMG-27` | **Shares** it with `imaging_measures`. A finished lens's operating point is read from curves a trace samples, the image put back after every sweep; the working F-number at a conjugate counts the pupil magnification; a finite-conjugate lens's principal-point separation follows from its listing's first order. |
| `C-IMG-28` | **Shares** it with `imaging_measures`. A lens's image irradiance follows the closed forms on the axis, and its relative illumination is the power the 3D trace delivers over the image area per solid angle, read beside the pupil's area, Optiland's direction-cosine area and cos^4 with the measured vignetting. |
| `C-IMG-29` | **Shares** it with `imaging_measures`. A per-surface Seidel table names its chief ray, either the paraxial ray through the stop's centre or the chief ray aimed at the real one, and reports the stop shift between the two. |
| `C-IMG-30` | **Makes** it. The classical paraxial and third-order forms (the eccentricity, the stop shift in its form, Wynne's pupil relations and conjugate shift, transverse aberrations from the sums) are the core's own sums and rays, each with a second route. |
| `C-IMG-31` | **Shares** it with `imaging_measures`. Aberrations measured from traced rays (the wavefront integrated from a fan, the geometric MTF summed over equal-area rings, Conrady's D − D chromatic wavefront) each agree with Optiland's own measure of the same lens. |
| `C-IMG-32` | **Makes** it. A thin cemented achromat has one coma-free shape, and the crown indices that also free it of spherical aberration are found, not guessed. |
| `C-IMG-33` | **Makes** it. Two separated thin groups (the Petzval rule of thumb shares the marginal ray's deviation equally, and the second group's coma from the stop-shift condition cancels the astigmatism) agree with the structural combination of thin components. |
| `C-IMG-34` | **Makes** it. The thin triplet's shapes (the three bendings zero coma, astigmatism and distortion, and the ratio of the spaces is walked for a wanted spherical aberration) agree with the per-lens Seidel sums of the thin lenses they describe. |
| `C-IMG-35` | **Shares** it with `imaging_measures`. An image at infinity is judged in angle (the direction cosines and a perfect lens behind give the same angular aberrations, their vergence is in diopters, and the Seidel sums' angular forms are their third order). |
| `C-IMG-36` | **Shares** it with `imaging_measures`, `optiland_scene_bridge`. A lens for the thermal infrared is traced in materials whose data covers its band (a material is refused where its data stops short of the band, a black body's photons are counted at a wavelength and over a band, and the optimiser takes infrared materials). |
| `C-IMG-39` | **Shares** it with `imaging_measures`. A printed merit function is recomputed item by item from real rays at the rays' fixed pupil points (the rays found from their image-space cosines; Conrady colour from the listed dispersions; focal lines from close rays; limits counted only when broken), and damped least squares takes either damping form with the halving search. |
| `C-IMG-40` | **Shares** it with `imaging_measures`. A lens's secondary spectrum is judged at each colour's real best focus, with its paraxial and zonal foci beside it; a glass no catalogue holds is rebuilt from its printed index, Abbe number and a stated partial dispersion, and the thin-lens apochromat conditions are the core's. |
| `C-IMG-41` | **Shares** it with `imaging_measures`. A Gaussian beam is carried through a lens's paraxial matrix by its q parameter and judged against the 1/e² clear apertures; an afocal lens's wavefront is measured from a plane at right angles to the chief ray, and its coma by the sine condition's output height. |
| `C-IMG-42` | **Shares** it with `imaging_measures`. A zoom listing is one prescription and a table of positions; each position's first-order quantities come from the record, and each position is built as its own lens for real rays. |
| `C-IMG-43` | **Shares** it with `imaging_measures`. A decentred listing states SIGMA's convention; each surface is placed from one axis or a new axis, built in Optiland in absolute coordinates, and focused by two close real rays. |
| `C-IMG-44` | **Shares** it with `imaging_measures`. Manufacture's arithmetic is stated and test plates are fitted one surface at a time; the nearest plate, the edging axis through two centres, and the wavefront a figure error makes. |
| `C-IMG-46` | **Makes** it. A lens prescription is one record, which round-trips through its JSON form, and a malformed one is refused by name. |
| `C-IMG-47` | **Relies** on it. Every builder's lens is its record's lens - an Optiland Optic read back as a LensPrescription and built again is the same lens, surface by surface, Seidel sums and real rays exactly. |
| `C-IMG-48` | **Shares** it with `imaging_agentic`, `imaging_measures`. A lens is asked by SQL - thirteen tables filled from its record by the functions that already compute each number, only when a query names them, read-only and capped, and five tools that read them. |
| `C-IMG-49` | **Shares** it with `imaging_agentic`, `imaging_measures`. A lens's section is traced on request into a context of its own - each object and face mapped to the lens's surface, in a barrel with a mount ring at each rim, its rims the record's clear semi-diameters, for the questions a sequential trace cannot answer. |
| `C-IMG-50` | **Shares** it with `blocks`. A lens brick is a fragment with a stated property, checked when it is made by a route the brick does not use, and carried on a wire only when every check holds. |
| `C-IMG-51` | **Makes** it. The surface rules - a C surface adds no coma, astigmatism, distortion or lateral colour; an A surface no spherical aberration, coma or astigmatism, to all orders on the axis; an aplanatic meniscus divides the slope by n; a buried surface is invisible at d; a field lens at an image moves the pupil alone. |
| `C-IMG-52` | **Makes** it. The elements and groups - a thin lens of a named shape (no coma, or least spherical aberration), a cemented achromat with no axial colour or coma, a thick meniscus with no Petzval sum, and two-group layouts that meet their focal length, track or back focal distance. |
| `C-IMG-53` | **Makes** it. The whole systems - a pair symmetric about the stop cancels coma, distortion and lateral colour at 1:1; a Cooke triplet meets its Petzval sum with no colour, coma, astigmatism or distortion; a Schmidt camera has no spherical aberration, coma or astigmatism; a paraboloid and a two-mirror telescope no spherical aberration, a Ritchey-Chretien no coma. |
| `C-IMG-54` | **Shares** it with `blocks`. A lens's design steps on its record - parts joined with their surfaces kept and the image at the paraxial focus, a thin lens thickened with its focal length held and each edge met, three edits (remove a singlet, move the stop, set a conic) that change only what they name, and a lens made surface by surface from rules (C, A, M), each surface keeping its rule's zero sums when scaled. |
| `C-IMG-59` | **Shares** it with `blocks`. Lenses of surface rules - every curvature follows its rule (C concentric about the chief ray, A aplanatic) with the stop in any air space, the layouts are counted as the rule says, and the search varies only distances and indices. |
| `C-IMG-60` | **Shares** it with `blocks`. A layout's matrices - one unimodular 2 x 2 matrix on (y, n u) per gap and power, the layout's own trace; the pupils from the chief ray, the same as the stop imaged through each side; the sheet draws every step and says what it cannot draw. |
| `C-IMG-61` | **Shares** it with `blocks`. A lens's cardinal points - the six from one matrix, each from the first surface, with any medium on each side; the same from surfaces, a layout, a prescription and a zoom listing; an afocal system refused; drawn with one label where points coincide. |
| `C-IMG-62` | **Shares** it with `imaging_agentic`. Wave coefficients in waves take the wavelength in µm and refuse a value that is not light in µm; lengths have their own name; the agent tool's answer carries its unit, wavelength, sign and terms. |
| `C-IMG-65` | **Shares** it with `imaging_measures`. The lens collection is searched through one read-only index (`build_index`, `find`, `entry`), its flagged designs left out unless asked, and a design found opens as a lens that keeps its citation. |
| `C-IMG-67` | **Shares** it with `imaging_measures`. A collection design is confirmed only by a source other than its own transcription (a second listing or the patent) agreeing surface by surface at f = 1 (`collection_reference`); the index's `confirmed_by` says by which and how closely. |
| `C-IMG-66` | **Shares** it with `imaging_measures`. Stock lenses fetched from optoparts at a pinned commit are listed once per lens, coatings as variants (`stock_sources`, `StockLens.variants`), and a design published twice is one group that `find` returns once (`lens_fingerprint`, `same_lens`). |
| `C-IMG-64` | **Shares** it with `imaging_measures`. A published lens record becomes a lens record with its citation, or is refused by code; nothing is corrected silently, the source's own approximations travel with it, and its focal length is checked in Optiland. |
| `C-VOCAB-02` | **Shares** it with `imaging_agentic`, `imaging_measures`. The imaging modules' parameters use the vocabulary's words, and no name is both a block and an agent tool. |

## How it is shipped

In the core distribution, `ray_tracing_shapely.optical_elements.imaging`. No
optional dependency.
