# Vocabulary: one word, one meaning

An agent reads this code through its names: a parameter's name, a tool's
name, a page's words. A person resolves an ambiguous word from context. An
agent often cannot, because the context is in another file it has not read.
So this page fixes, for the words that have drifted, **one word per meaning
and one meaning per word**, and the name each takes in code.

Two kinds of drift are covered:

- **a meaning with several words**: a lens's table of surfaces was called
  "rows", "listing" and "prescription";
- **a word with several meanings**: "field" is an angle in a lens and a
  vector field of light in a luminaire.

New code uses the words below. A name already published keeps working: it
is explained here and, where it is a parameter, it is listed in the test of
`C-VOCAB-02`, which fails when a new one appears. Old names are aliased,
never silently renamed (`KD12`).

`P-ROLE-MECHANISM` and `C-VOCAB-01` did the same, earlier, for what a
surface is for and what light does there. The idea in both cases: a word
spelled the same everywhere is a word an agent can search for.

## Imaging lenses

| Meaning | The word | In code | Not |
|---|---|---|---|
| A lens's surfaces, in order, with what follows each (radius, thickness, medium, conic, aspheric terms, clear semi-diameter), and its aperture, fields and wavelengths | **prescription** | `LensPrescription`, `prescription`, `P-LENS-PRESCRIPTION` | "rows" for the record (the parameter `rows` remains for the row tuples); "listing" for anything but a book's printed table |
| What fills the space after a surface: a catalogue glass, a named material, printed indices, a model glass, an index, Sweatt's model | **medium** (air: none) | `Medium`, a surface's `medium` | "material" for the record's field (Optiland's `material` is its object); "glass" for a mirror or air |
| A book's or a program's printed table of a lens | **listing** | `ZoomListing`, "the listing" in a notebook | a lens built in code |
| One glass (two faces, one material) | **element** | `element` | "lens" for one glass, in new text |
| A whole system of elements and a stop, imaging an object | **lens** | `lens_blocks.Lens`, the `lens` value type | an element |
| The largest field angle, in degrees | **half-field** | `half_field_deg` | `half_field`, `field_deg` |
| Several field angles, in degrees | **field angles** | `field_angles_deg` | `fields`, `field_deg` |
| Object heights, for an object at a finite distance (mm) | **field heights** | `field_heights` | `fields` |
| A field as a fraction of the largest (0 on the axis, 1 at the edge) | **normalised field** | `field_hy` (Optiland's Hy) | `field` in new code (`QualityTarget.field` keeps it) |
| How far from the axis a surface's glass is used | **semi-diameter** | `semi_diameter` | "clear radius", `clear`; "clear aperture" means the full diameter and appears only where a book says it |
| A wavelength | **wavelength** with its unit | `wavelength_um` in the record and the bridge; `wavelength_nm` at a block's boundary, converted by the `Measure` type | `wavelength`, `wavelengths`, `lam` |
| The surface that limits the axial beam | **aperture stop**, short **stop** | `stop` (its surface number, from 1) | the 2D `Blocker`s that stand for it are "the stop's blockers" |
| The sums S_I to S_V and the two colours, per surface or in total | **Seidel sums** | `seidel_*` | "aberration coefficients" without saying which |
| W040, W131 and the rest, in waves | **wave coefficients** | `wave_coefficients*` | Seidel sums (they differ by a factor and Sasián's sign) |
| σ_I to σ_V of a thin element in its shape and conjugate factors | **structural coefficients** | `structural.*` | Seidel sums |
| The weighted sum an optimiser minimises, and its items | **merit function**, **merit items** | `merit_table`, `merit_value`, `MeritItem` | |
| The 2D drawing of a lens in the scene, traced by the 2D engine | **section** (a lens's section) | `LensSection` | a rayfile's **slice** (`p3_slices`, `slice_rayfile`) |
| A lens fragment with a property it guarantees, checked when it is made | **brick** | `bricks.brick`, `Brick`, the `brick` block | a "building block" or a graph's block |
| A point's image in a sequential trace, as an RMS radius | **RMS spot** | `rms_summary`, `axial_rms_spot`, the `rms` of a lens's steps | `spot_3d`, which reads light on a 3D detector |

## Words with two meanings across the project

| Word | Imaging meaning | Non-imaging meaning | How to say which |
|---|---|---|---|
| **field** | the angle or height of an object point | the light field: the vector **J** and its flow lines (`analysis_field`, `field_layer`, `measured_field`) | in imaging, always qualified: field angle, field height, normalised field. In non-imaging, "light field" or "vector field" in new text |
| **lens** | a whole imaging system | one glass with a designed shape: `SingletLens`, `SphericalLens`, `RRLens`, `KohlerLens`, `FresnelLens` | the class names stay. In text, "element" for one glass of an imaging lens |
| **tolerance** | how far a lens's built parameters may stray, and what that costs the image (`imaging.tolerancing`, `lens_tolerance`) | the same for moulded and ground parts (`manufacturability`, `analysis.tolerance_mc`, `revolved_tolerance`); and in every check, a numerical tolerance | "lens tolerancing", "part tolerancing", and a check's **tolerance** (`tol`, `rel_tol`) |
| **zoom** | a lens whose focal length changes by moving groups (`imaging.zoom`, `lens_zoom`) | a luminaire whose beam width changes (the zoom luminaire, `C-ZOOM-*`) | "zoom lens" and "zoom luminaire" |
| **stop** | the aperture stop | a flow's stop condition; a blocker in a scene | "aperture stop" where the other is near |
| **spot** | the RMS spot of a sequential trace | light on a detector in a 3D trace (`spot_3d`) | "RMS spot" against "the 3D spot" |
| **section** | a lens drawn in the 2D scene (`LensSection`) | a cut through a 3D part (CAD drawings) | "lens section" against "drawing section" |

## Names an agent sees twice

A block and an agent tool are reached by name from the same assistant. A name
used by both, with different inputs, makes the agent guess which it is
calling. One such pair exists: `lens_merit` is a block (inputs `lens,
distortion_weight, wavelength_weights, …`) and a tool (inputs `name,
distortion_weight`). It is listed in the test of `C-VOCAB-02` and is not to be
repeated: a new tool takes a name no block has.

## How this page is kept

- A word added to the code with a meaning listed here takes the word given
  here.
- A parameter whose name this page rules out fails `C-VOCAB-02`'s test,
  unless it is already listed there. That list only shrinks.
- A new meaning that collides with an existing word gets a row here before
  it gets a name in code.
