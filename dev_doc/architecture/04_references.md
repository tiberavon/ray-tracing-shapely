# References

The books whose methods this library implements, the standards its eye-safety
layer implements, and the patents some of its elements are drawn from. The
tests check the library against the books' and the guides' worked examples. The code, its
docstrings and these pages cite them in a short form. This page gives each
short form's full reference.

## Books

### Chaves

Julio Chaves, *Introduction to Nonimaging Optics*, 2nd ed. CRC Press, Boca
Raton, 2015. ISBN 978-1-4822-0673-9.
[doi:10.1201/b18785](https://doi.org/10.1201/b18785)

Cited as **Chaves** with a chapter, section, equation, figure or example:
"Chaves §9.4, eq. 9.35, Fig. 9.40", "Chaves Example 12.1". This is the book
behind most of `nonimaging_design` and `analysis_field`:

| Chapters | What the library takes from them |
|---|---|
| 3–5 | Two-dimensional concentrators, the étendue, the Winston–Welford design method, the vector flux and flow lines (`analysis_field`; the CPC, CEC and trumpet) |
| 9 | The Miñano–Benítez SMS method: the RR, RX, XR, XX and RXI, thin-edge lenses, the optical path length adjustment |
| 10 | Wavefronts for a prescribed intensity or irradiance |
| 11 | Aplanatic (infinitesimal-étendue) optics |
| 12 | Köhler optics: channels, integrator lenses, the shell mixer |
| 17 | Symmetry |
| 21 | Plane curves: the construction primitives |

### Winston, Miñano and Benítez

Roland Winston, Juan C. Miñano and Pablo Benítez, with contributions by Narkis
Shatz and John C. Bortz, *Nonimaging Optics*. Elsevier Academic Press,
Amsterdam, 2005. ISBN 978-0-12-759751-5.
[doi:10.1016/B978-0-12-759751-5.X5000-3](https://doi.org/10.1016/B978-0-12-759751-5.X5000-3)

Cited as **Winston, Miñano and Benítez** with a chapter or section: the
transmission-angle curves of a 3D CPC (§4.7.3), which the bridge's 3D tests
compare with, and chapter 8, the SMS method described through phase space,
beside Chaves's chapter 9.

### Field Theory

Ángel García-Botella, Roland Winston and Lun Jiang, *Field Theory of
Nonimaging Optics*. CRC Press, Boca Raton, 2024. ISBN 978-0-367-54344-0.
[doi:10.1201/9780367551605](https://doi.org/10.1201/9780367551605)

Cited as **Field Theory** with a section or figure: "Field Theory §3.4". The
vector flux, the flux tubes across a surface, and the irradiance of a
Lambertian strip (`analysis_field`, `kohler_view`).

### Henderson and Schulmeister

Roy Henderson and Karl Schulmeister, *Laser Safety*. Institute of Physics
Publishing, Bristol, 2004. ISBN 0-7503-0859-X.

Cited as **Henderson & Schulmeister** with an equation or section: "Henderson &
Schulmeister eq. (3.10)". The worked laser-safety examples that the eye-safety
layer's IEC 60825-1 routines are checked against.

### Schaub

Michael Schaub, Jim Schwiegerling, Eric Fest, Alan Symmons and R. Hamilton
Shepard, *Molded Optics: Design and Manufacture*. CRC Press (Series in Optics
and Optoelectronics), Boca Raton, 2011. ISBN 978-1-4398-3256-1.

Cited as **Schaub** with a chapter, section, table, equation or figure:
"Schaub Table 4.1", "Schaub §4.4", "Schaub eq. 3.26". The book behind
`optical_elements.manufacturing`: the materials and tolerances of moulded
optics today, and the rest of the table below as that component grows.

| Chapters | What the library is to take from them |
|---|---|
| 1 | The even-asphere form a face is exported in (eq. 1.6); tolerancing as sensitivity, then Monte Carlo, then simulated output; the minimum zone width and the dead zones of diamond-turned microstructure |
| 3 | Stray light: path order, critical and illuminated surfaces, ghosts and flange TIR, the Harvey model and the total integrated scatter of a rough surface (eq. 3.24–3.28) |
| 4 | The materials (Table 4.1) and the standard tolerances (Table 4.2) of moulded plastic optics; cycle time as the cost driver; the design rules on thickness, edge thickness, edge break, flow and planar faces |
| 5 | The index drop of moulded glass and its tolerances (Table 5.5), as data |
| 7 | Metrology: two profiler traces, along and across the gate; run-out |

The chapters are transcribed in the private repository only (`KD9`).

### Handbook of Plastic Optics

Stefan Bäumer (ed.), *Handbook of Plastic Optics*, 2nd edition. Wiley-VCH,
Weinheim, 2010. ISBN 978-3-527-40940-2; online edition
doi:10.1002/9783527635443.

A book of chapters by different authors. Cited by the chapter's author with
its equation, table or section: "Mäkinen eq. 8.5", "Mäkinen Table 8.1"
(Ch. 8), "Pfeffer Table 2.3" (Ch. 2), "Bauer §3.2.2" (Ch. 3), "Minami
Table 5.15" (Ch. 5). Where Schaub gives moulding as rules and a cycle datum,
Mäkinen's chapter gives it as a cost model whose worked examples come with all
their inputs, so the library's cost estimate can be checked against them.

| Chapter | Author | What the library is to take from it |
|---|---|---|
| 2 Optomechanics of plastic optical components | Michael Pfeffer | Thermal properties of the optical plastics (Table 2.2: conductivity, specific heat, expansion, dn/dT); typical tolerances in four grades, from low cost to extremely tight, with the diameter-to-thickness ratio each grade allows (Table 2.3); the clear aperture at most 90 % of the diameter; the shapes that are hard to mould |
| 3 Tooling for injection moulded optics | Thomas Bauer | The gate at least three-quarters of the edge thickness (§3.2.2); the number of cavities against volume (§3.2.7); shrinkage of 0.2–1 % (§3.2.8) |
| 5 Optical plastics | Koji Minami | Commercial grades' properties (Tables 5.5–5.15), a cross-check of Schaub Table 4.1 |
| 8 Cost modelling of injection-moulded plastic optics | Jukka-Tapani Mäkinen | The cost model: tooling (eq. 8.1), the slab cooling time (eq. 8.2, which Mäkinen takes from Beiter, Cardinal and Ishii, 1995), tool repair, machine, labour, indirect, material and coating costs (eq. 8.4–8.9); the worked examples with their inputs (Tables 8.1–8.4), yield against cost (§8.9), and a Fresnel lens's ring count against cost and transmission (§8.10) |

The chapters are transcribed in the private repository only (`KD9`).

### Mäkinen 2010

Jukka-Tapani Mäkinen, *Concurrent engineering approach to plastic optics
design*. Doctoral thesis, University of Oulu; VTT Publications 753, VTT
Technical Research Centre of Finland, Espoo, 2010. ISBN 978-951-38-7424-7 (online).

Cited as **Mäkinen 2010** with its section, table or figure: "Mäkinen 2010
§5.3", "Mäkinen 2010 Fig. 19". The same author and cost tool as the handbook's
Ch. 8 (its Table 2 is Mäkinen Table 8.1), with two cases the chapter does not
have: an add-on macrolens's four moulds over the volume (§5.3, Figs. 18-19),
kept as `MACROLENS_2010`, and five hybrid glass-plastic lenses costed per lens
(§5.5, Table 4, Fig. 24), kept as `HYBRID_LENSES_2010`. Transcribed in the
private repository only (`KD9`).

### Carslaw and Jaeger

H. S. Carslaw and J. C. Jaeger, *Conduction of Heat in Solids*, 2nd edition.
Oxford University Press, Oxford, 1959.

Cited as **Carslaw and Jaeger** in `thermal.CARSLAW_JAEGER`: the temperature at
the centre of a plate and on the axis of a long cylinder whose surfaces are
held at a fixed temperature, as series, and the products of those series for a
box and a finite cylinder. Used by `thermal.series_cooling` and
`thermal.shape_factor`; Mäkinen's eq. 8.2 is the plate's first term.

### Williamson

Ray Williamson, *Field Guide to Optical Fabrication*. SPIE Field Guides
FG20, SPIE Press, Bellingham, 2011. ISBN 978-0-8194-8676-9.

Cited as **Williamson** with the guide's section title, since it numbers no
figures: "Williamson, *Realistic Tolerances*". The book behind
`optical_elements.glass_working`:

| Section | What the library takes from it |
|---|---|
| Realistic Tolerances | The relative cost factor of each tolerance of a ground and polished part, in two columns (`tolerance_cost`): one after Willey and Durham (below), one after Nelson, Youngworth and Aikens (below); the factor by material; the blocking discontinuity |
| Specifications Checklist | What a part's drawing must specify, the list a prism's tolerance set is built from (`prism_tolerances`) |
| Sawing; Wedge Tools; Blocking Methods | What a precision saw, wax blocking and optical contacting hold, as process capabilities (`tolerance_cost.CAPABILITIES`) |
| Dimensional and Geometric Measurement; Angle Testing with an Autocollimator | What each gauge can verify, the gauge a tolerance needs |
| Free-Abrasive Grinding | The depth of subsurface damage a grit leaves, and the depth polishing must remove (`polishing_time.removal_depth`) |

Two papers reach the library only through Williamson's table, each column
cited as "after" them:

- R. Willey and M. Durham, "Maximizing production yield and performance in
  optical instruments through effective design and tolerancing", in
  *Optomechanical Design*, SPIE Critical Reviews CR43, 1992.
- E. Nelson, R. Youngworth and D. Aikens, "The cost of tolerancing", Proc.
  SPIE 7433, 2009.

Transcribed in the private repository only (`KD9`).

### Suratwala

Tayyab I. Suratwala, *Materials Science and Technology of Optical
Fabrication*. John Wiley & Sons and The American Ceramic Society, Hoboken,
2018. ISBN 978-1-119-42368-3.

Cited as **Suratwala** with an equation, table, figure or section:
"Suratwala eq. 3.7", "Suratwala Table 3.1".

| Chapters | What the library takes from them |
|---|---|
| 1–2 | Preston's equation (eq. 1.3) and the Preston coefficients of ceria slurries on pitch and on polyurethane (§2.2); the removal rates of grinding and polishing (Fig. 1.3); a common polishing pressure (§4.1); the mean relative velocity of one study (§3.1.3), as an assumption (`polishing_time`) |
| 3 | Edge chipping (§3.1.1.2): the chip load P = T_e d (eq. 3.7), the edge toughness of four glasses (Table 3.1), its estimate from K_Ic and E (eq. 3.8, after Morrell and Gant, marked fitted), and its rise with the edge's angle (Fig. 3.7b, after Hangl 1996 and Almond 1990) (`edge_chipping`) |

Transcribed in the private repository only (`KD9`).

### Sasián

José Sasián, *Introduction to Lens Design*. Cambridge University Press,
Cambridge, 2019.

Cited as **Sasián** with an equation, table or section: "Sasián Table 4.2",
"Sasián eq. 4.3", "Sasián §4.7".

| Chapters | What the library takes from them |
|---|---|
| 2 | The wave coefficients from the Seidel sums, and the worked cemented doublet (Tables 2.8–2.11), reproduced in Optiland as a test (the bridge's `imaging`) |
| 4, App. 1, App. 3 | The structural aberration coefficients: the Seidel sums from them (Table A3.1), the thin lens in its shape and conjugate factors (Tables 4.2, 4.3, A3.6), stop shifting (Tables 4.4, A1.4, A3.2), a reflecting surface (Table A3.4), a system of thin components (Table A3.7), the field curves (Table 4.5) and the criterion for flattening the field (eqs. 4.21, 4.23) (`optical_elements.imaging`) |
| 7, 8 | Colour and temperature as thin-lens constructions: the achromat (eqs. 7.8–7.10), the secondary spectrum (7.12), the apochromatic triplet from two doublets (§7.4), the opto-thermal coefficient and the athermal achromat (7.16–7.22, §7.6), a doublet's Petzval radius (8.3), the thin doublet and its aplanatic shapes (Table 8.1) (`optical_elements.imaging`); the apochromatic objective, the achromat with a diffractive surface (Sweatt's model) and the telephoto (Tables 7.1, 7.3, 8.2), reproduced in Optiland as tests |

| 9, A5 | Image evaluation: the Airy pattern and its encircled energy, Strehl by Maréchal and by diffraction, the MTF and defocus, the specification arithmetic (`imaging.evaluation`, the bridge's `lens_evaluation`) |
| 10 | Tolerancing: the grades (Table 10.1), the RSS budget, sensitivity and inverse sensitivity, desensitising (`imaging.tolerancing`, the bridge's `lens_tolerance`) |
| 11 | Using the software: field and pupil sampling, the eye's spectral weights (Table 11.1), the merit function by categories, scale, reverse, split and bend (`imaging.sampling`, `imaging.operations`) |
| 12 | The classical lenses and lens stress: the Petzval sum, W, S and R per surface, the Cooke triplet's thin-lens equations (`imaging.stress`, the bridge's `lens_stress`) |
| 13, A2 | Pupils and lenses in a system: the pupil coefficients and pupil colour, the relative illumination (eq. 13.6), external-stop lenses joined (`imaging.pupils`, the bridge's `lens_system`) |
| 14 | Ghosts: their first-order heights and the thin lens's ghost (Table 14.1) (`imaging.ghosts`, the bridge's `lens_ghosts`) |
| 15 | Stock lenses: the substitution loop and a stock list (`imaging.stock`, the bridge's `lens_stock`) |
| 16 | Mirror systems: stop shift, the two-mirror structural coefficients and their conic solutions (Tables 16.1–16.4) (`imaging.mirrors`, the bridge's `lens_mirrors`) |
| 17 | Miniature lenses: the sensor arithmetic, the plastics (Table 17.4), the moulding guidelines (§17.3) as the manufacturing component's lens rules (`imaging.miniature`, the bridge's `lens_miniature`) |
| 18 | Zoom lenses: two-group motions holding the image, the Donders afocal, cam curves (`imaging.zoom`, the bridge's `lens_zoom`) |

Two readings of the tables are stated in `optical_elements.imaging.structural`:
the thin-lens curvatures of Table A3.5 use 2(n − 1), and the n of Table A3.2's
pupil formula is the object space's index. In `thin_doublet`, the second
element's conjugate factor is (Y + ρ₁)/ρ₂, where eq. 8.2 prints (Y − ρ₁)/ρ₂.

Transcribed in the private repository only (`KD9`).

### Shannon

Robert R. Shannon, *The Art and Science of Optical Design*. Cambridge
University Press, Cambridge, 1997.

Cited as **Shannon** with an equation, table, figure or section: "Shannon
Table 3.1", "Shannon eq. 73", "Shannon Fig. 7.46", "Shannon §7.1.3".

| Chapters | What the library takes from them |
|---|---|
| 1 | A lens's listing as a record, its glasses at the printed indices (the bridge's `catalogue.printed_glass`) |
| 2 | First-order layout: the y-nu trace with its solves, the invariant, clear apertures, the effective F-number at a conjugate (`imaging.layout`); image irradiance, the T-number and cos⁴ (`imaging.radiometry`, the bridge's `lens_radiometry`) |
| 3, 4 | Aberrations by order and image quality as rules: focus and lateral shift per wave (Table 3.1), coefficient-to-RMS ratios (Table 4.2), Maréchal in three forms, the empirical MTF, the obscured DTF, square-wave and three-bar targets (`imaging.image_quality`) |
| 5 | Optimisation: the weighted merit function and the damped least-squares step with constraints (eqs. 5.1–5.8), the practical limits on thicknesses and radii (`imaging.least_squares`), the merit function grown in stages and the minimum ray set (the bridge's `lens_staged`) |
| 6 | Tolerancing: the sag error of a fringe (eq. 6.1), the root-N rule, the error budget, a tolerance rescaled, the neutral point, the three fabrication grades (Table 6.2) (`imaging.tolerancing`, the bridge's `lens_tolerance`) |
| 7 | Doublets and triplets: the thin triplet from its marginal ray heights (eq. 73) (`imaging.triplet`); the double Gauss's operating point, depth at a contrast, the diffraction-limited and best apertures, the finite-conjugate lens's track and working F-number (`imaging.operating_point`, the bridge's `lens_operating`) |

Three of the book's tables do not follow its own rules, as found: Table 4.1's
peak rows are one F short, its RMS rows use 3.6 where √12 is meant, and
Table 4.2's 57.1 is no balancing of the terms it lists; a sign misprint in
Fig. 7.31's listing (−2.87056, printed −2.67056).

Transcribed in the private repository only (`KD9`).

### Kidger

Michael J. Kidger, *Fundamental Optical Design*. SPIE Press, Bellingham,
2002, edited by D. M. Williamson.

Cited as **Kidger** with an equation, table, figure or section: "Kidger
Table 12.1", "Kidger eq. 13.3", "Kidger Fig. 13.23", "Kidger §10.2".

| Chapters | What the library takes from them |
|---|---|
| 1-6 | The paraxial and Seidel theory in the Welford convention: the per-surface Seidel table with the chief ray through the paraxial stop or aimed at the real one, and the stop shift between them (`imaging.seidel_tables`, the bridge's `lens_tables`); the eccentricity E and the stop and conjugate shifts in its form (`imaging.eccentricity`); transverse aberrations from the sums (`imaging.lens_forms`); aberrations measured from ray fans, the ring MTF and Conrady's D − D (`imaging.ray_measures`, the bridge's `lens_measures`) |
| 7, 8 | Achromatic doublets: the cemented doublet's one coma-free shape, and the crown indices that also free it of spherical aberration (`imaging.thin_doublet`) |
| 9 | Petzval lenses and the telephoto: the rule of thumb (2f, f, f) and the second group's coma that cancels the astigmatism (`imaging.two_group`) |
| 10 | Triplets: each thin lens's sums, the three bendings that zero coma, astigmatism and distortion, the ratio of the spaces walked for a wanted spherical aberration (`imaging.triplet`) |
| 11 | Eyepieces and afocal systems: the Seidel sums as angles and the vergence in diopters (`imaging.lens_forms`), an afocal image judged by its direction cosines and through a perfect lens (the bridge's `lens_afocal`) |
| 12 | Thermal imaging: a black body's photons and their signal per kelvin, over a band (`imaging.radiometry`), the band's V and the axial colour h/V (`imaging.chromatic`), a material of the band refused where its data stops (the bridge's `catalogue.band_material`) |
| 13 | Catadioptric systems: a face used twice kept as one record, its holes and silvered zones from real rays, the obscuration by real rays, each face drawn once (the bridge's `lens_catadioptric`) |

Found in its listings and tables: the Wiedemann Mangin's listing and its own
paraxial table describe different front lenses, and its component table's
total S4 is −.0031, printed −.0003; the text's infrared band ratios are means
per micrometre; Fig. 13.32's through-focus MTF is read from a zero about
0.16 mm beyond the back focus its page prints.

Transcribed in the private repository only (`KD9`).

### Kidger, Intermediate

Michael J. Kidger, *Intermediate Optical Design*. SPIE Press, Bellingham,
2004, compiled and edited by D. M. Williamson.

Cited as **Kidger, Intermediate** with an equation, figure or section:
"Kidger, Intermediate eq. 2.3", "Kidger, Intermediate Fig. 2.6".

| Chapters | What the library takes from them |
|---|---|
| 1 | A design program's merit function, item by item (sagittal, tangential, distortion, then DX, DY and Conrady's colour per ray), with the colour weight from the 40× rule; the multiplicative damping, the halving search for the damping and the glass boundary; the angle solve (the core's `least_squares`, the bridge's `lens_merit`) |
| 2 | Buchdahl's third- and fifth-order coefficients and the seventh-order spherical aberration surface by surface, in Rimmer's arrangement: each surface's row is the change in the real rays' expansion across it, fitted in each intermediate space (the bridge's `lens_buchdahl`) |
| 3 | Synthesis: the telecentric pair's per-surface Seidel tables with an object at a finite distance and its fifth order (TOBSA); a zoom's paraxial conditions met by exact constraints; catalogue doublets, a meniscus, a field flattener and a symmetric triplet (the core's `seidel_tables` and `least_squares`, the bridge's `lens_buchdahl` and `lens_merit`) |
| 4 | Lenses for 35-mm cameras: eleven listings read back with their Seidel tables (aimed chief ray), their image planes, and their polychromatic MTF, focal lines and distortion across the field; the planar's symmetry, oblique spherical aberration within a vignetted pupil, a stop shift for zero coma, a cylindrical film (the core's `seidel_tables` and `structural`, the bridge's `lens_operating`, `lens_merit`, `lens_measures` and `lens_vignetting`) |
| 5 | Secondary spectrum at each colour's real best focus, with the paraxial and zonal foci beside it (spherochromatism); eq. 5.1 from partial dispersions; glasses no catalogue holds rebuilt from n, V and a stated P, read back as offsets from Abbe's normal line; the thin apochromatic triplet; McCarthy's and Wynne's separated groups (d·a·b, d·K₁²) and the Schupmann telescope (the core's `chromatic`, the bridge's `lens_colour`) |
| 6 | Lenses for laser applications: Gaussian beams through a lens's paraxial matrix against the 1/e² apertures; an afocal expander's coma by the sine condition and its wavefront from a plane, the alignment angle at λ/4; the two-lens expander's missing coma-free solution as an experiment; an f-θ lens, optical disk lenses and a diode collimator (the core's `gaussian_beam`, the bridge's `lens_afocal`) |
| 7 | Microscope objectives traced from the long conjugate: their Seidel tables from each listing's printed chief ray, the numerical aperture by real rays (the sine condition), Rayleigh's resolution, the wavefront, the Petzval sum and the air lens's and the negative group's part in it, distortion and lateral colour (the core's `seidel_tables`, the bridge's `lens_measures`) |
| 8 | Microlithographic projection optics: monocentric 1× relays (Dyson, Offner) and Wynne's variants, reduction lenses at 5× and 4× (refracting, catadioptric with a beamsplitter fold, six aspheric mirrors over a ring field); each Seidel table from the printed chief ray with mirrors by signed index; the relays' fifth-order tangential astigmatism surface by surface with mirrors; the chief ray's spherical aberration and the telecentricity it spoils; distortion and wavefront against the figures (the core's `seidel_tables`, the bridge's `lens_buchdahl` and `lens_measures`) |
| 9 | Zoom lenses: a listing as one prescription and a table of positions, each position's first order from the record (focal length, back focus, principal planes, a group's conjugates and magnification) and each built as its own lens; eq. 9.1's Petzval sum, the same at every position; eq. 9.2 and the symmetric variator; a copier's constant conjugate; a symmetric afocal section's odd aberrations at 1:1 (the core's `zoom` and `seidel_tables`, the bridge's `lens_zoom` and `lens_colour`) |
| 10 | Decentred systems in SIGMA's convention: decentres, then α about x, β about the new y′ and γ about the new z″, from one axis or from new-axis surfaces, each surface placed in absolute coordinates; the focus and focal length from two close real rays; a tilted parabola's tangential and sagittal foci, a telescope set up both ways, a scanner, grazing-incidence telescopes and a folded refractor (the core's `decentred`, the bridge's `lens_decentred`) |
| 11 | Design for manufacture run as experiments: a cemented and a split doublet compared by surface contributions and tolerances; a glass's edging axis through its centres of curvature and a thick meniscus's; the wavefront a figure error makes at a lens, a mirror and behind glass; test-plate fitting one surface at a time; the double Gauss's central space as an astigmatism trim (the core's `tolerancing`, the bridge's `lens_staged` and `lens_tolerance`) |

Found in its tables: the summary of the double Gauss before optimisation
converts with μ = 8.000, the target of an angle solve, not the traced 7.904;
the text's "AST5 and PETZ5 more than halved" holds for PETZ5, while AST5 falls
to 0.63 of its value and changes sign; eq. 1.15's 2.2:1 is the index range
1.5-1.9, not 1.5-1.8.
The Kingslake double Gauss's merit function (79.29206) comes back from its
printed ray cosines to 79.2959, once the colour items use the listing's own
(n − 1)/V; the meridional colour weight is 4/NA; twelve iterations of our
damped least squares from the book's start reach 8.76 against the book's 12.71.
ZOOM1's focal length is 253 mm, not 225; the aspheric pair's conic −41.88 is a
real-ray optimum (a third-order solve gives −32.3); the field flattener
reverses the Petzval sum rather than zeroing it.
In ch. 4 the image plane is the printed back focus, not the last separation;
the chapter's table of examples gives f/2.8 for lenses listed at f/3.5, f/4.5
and f/16; and the tessar is better than the triplet on axis, not across the field.
In ch. 5 the apochromats are corrected at their real foci, not paraxially
(FK51/ZKN7's paraxial C and F foci are 0.70 mm apart, its best foci 0.04 mm);
the missing LGSK2 must have KZFSN4's partial dispersion within 0.0001; and
McCarthy's design corrects the focus position while its focal length changes
by 4 % from F to C.
In ch. 6, LASER3's marginal ray leaves at 10.08 mm, not 10.15 (its clear radius
agrees); LASER1's 0.04° alignment is its whole wavefront at 0.1° scaled, its coma
alone allowing 0.05°; FTHETA3 exceeds λ/4 at 20° and 30° (sagittal astigmatism).
In ch. 7 the printed chief rays miss the marked stops (the double Gauss's crosses
the axis near surface 13), and the printed EFL is the object-side 1/K.
In ch. 8 the printed chief ray is the real chief ray aimed at the stop, except
in the Offner, where it is neither that nor the paraxial one; the Dyson's
residual is the fifth-order tangential astigmatism with higher orders a third
of it at 15 mm, and the four relays rank alike by how far their chief ray
misses telecentricity and by their residual; Williamson's λ/4 holds at the
figures' back focus, 1.3 µm beyond the listing's image; the catadioptric's
figures print a back focus that is not its listing's.
In ch. 9 Mihara's longer positions miss their printed focal lengths (0.1 %),
and they, Nanjo's and Betensky's short end are out of focus at the printed image
plane; Hopkins's "afocal" section has a focal length of 4-5 m, so its image moves
17-22 mm; the copier's −1 position images 3.7 mm beyond its printed image
distance; and Hopkins's odd aberrations vanish at 1:1 only with the stop moved
to the section's centre.
In ch. 10 a field angle is the ray's own direction and the printed cosines are
reversed after a mirror; the printed image position is the crossing of a pair
1 % of the clear radius apart, the focal length a close pair's; the parabola
tilted by α and β gives −100.000 only as the y cosine in the reflected frame,
and its −99.996 and −99.793 at 10° and 20° are not reproduced; the folded
Schupmann's last separation is 0.17 mm beyond its focus and its printed Back
Focus 0.17 mm short of it.
In ch. 11, worked on lenses made here: the cemented f/2.5 doublet's surface
contributions are a tenth of the split one's and its tolerance RSS a tenth, but
it is nine times more sensitive to index and four times to a ring; the double Gauss's thick menisci, each
as one glass, have their centres 1.4-2.1 mm apart; moving its rear half trims
astigmatism with coma still, moving its front half does not.

Transcribed in the private repository only (`KD9`).

### Shafer

David R. Shafer, "Simple method for designing lenses". Proc. SPIE 237,
1980 International Lens Design Conference, 1980.

Cited as **Shafer 1980**. The library takes its method: every glass surface
follows one of two rules, concentric about the chief ray (C: no coma,
astigmatism or distortion) or aplanatic for the marginal ray (A: no
spherical aberration, coma or astigmatism), so no curvature is a variable;
the lens is then chosen among the layouts of such surfaces (the core's
`rule_lenses` and `rule_search`, `C-IMG-59`; the bricks' surface rules,
`C-IMG-51`).

### Shini drying guide

Shini Plastics Technologies, *Dehumidifying & Drying* selection guide, with
its Material Properties Guideline (a table of 28 resins). A manufacturer's
guide for choosing equipment; it states its values are references only, and
that the resin supplier's datasheet takes precedence.

Cited as **Shini** in `cost.DRYING_TABLE`: the rows for PC and PMMA (drying
temperature, bulk density, drying time, moisture before and after, dry air
per kg·h) and the hopper rule (kg/h × drying time × 1.2 / bulk density),
used by `cost.drying`.

## Standards and regulation

### IEC 60825-1

IEC 60825-1:2001, *Safety of laser products – Part 1: Equipment
classification, requirements and user's guide*, edition 1.2. International
Electrotechnical Commission, Geneva, 2001.

Cited as **IEC 60825-1** (`iec60825_1`). The laser routines take their limits
as Henderson & Schulmeister present them, which is this edition. Later
editions (2007, 2014) supersede it, and the routines do not follow them.

### IEC 62471

IEC 62471:2006, *Photobiological safety of lamps and lamp systems*, first
edition. International Electrotechnical Commission, Geneva, 2006. Prepared as
CIE S 009:2002 by the International Commission on Illumination.

Cited as **IEC 62471** (`iec62471`): the exposure limits, hazard weightings and
risk groups of lamps and LEDs.

### Directive 2006/25/EC and its guide

Directive 2006/25/EC of the European Parliament and of the Council of 5 April
2006 on the minimum health and safety requirements regarding the exposure of
workers to risks arising from physical agents (artificial optical radiation).
*Official Journal of the European Union* L 114, 27.4.2006, p. 38.

European Commission, *Non-binding guide to good practice for implementing
Directive 2006/25/EC (Artificial optical radiation)*. Publications Office of
the European Union, Luxembourg, 2011. ISBN 978-92-79-16046-2.
[doi:10.2767/74218](https://doi.org/10.2767/74218)

Cited as **Directive 2006/25/EC** (its Annex I limits) and **the 2006/25/EC
guide**: the guide's worked examples (Appendix D) are what the eye-safety
layer's lamp assessments are checked against.

### IES TM-25

ANSI/IES TM-25-13, *Ray File Format for the Description of the Emission
Property of Light Sources*. Illuminating Engineering Society, New York, 2013.

Cited as **IES TM-25** (`sources/rayfile.py`). The reader was written from a
rayfile, not from the standard's text, so it reads only the binary layout
(version 2013) it has been checked against and refuses any other.

### ISO 10110, ISO 5457 and ISO 5455

ISO 10110, *Optics and photonics -- Preparation of drawings for optical
elements and systems*, in parts. ISO 5457, *Technical product documentation
-- Sizes and layout of drawing sheets*. ISO 5455, *Technical drawings --
Scales*. International Organization for Standardization, Geneva.

None of the three has been read here; each is cited as the source it reaches
the library through names it. **ISO 10110** is the notation of a part's
drawing: the CAD satellite's drawing notes its optical surfaces by it
(`drawing.py`), and draws a singlet by Optiland's `iso10110` module
(`iso10110.py`). Its parts 3 (bubbles and inclusions) and 6 are cited as
Pfeffer's Table 2.3 prints them (`manufacturing.tolerances`). That table
labels its surface-imperfection row "ISO 10110-6"; in the standard's current
numbering, part 6 is centring tolerances and part 7 surface imperfections.
The row is kept as printed. **ISO 5457** gives the drawing sheets (A3 and A4
landscape, the templates FreeCAD ships) and **ISO 5455** the scales a view
is drawn at (`drawing.py`).

## Patents

### US 7,762,697 B2

Takayuki Yagi (Koito Manufacturing Co., Ltd.), *Vehicle lamp*. US Patent
7,762,697 B2, granted 27 July 2010.

`TIRCollimator` is its FIG. 3: a convex lens surrounded by a lens that takes
the rest of the LED's light in through one face, reflects it by total internal
reflection at a second and sends it out through a third.

### US 7,255,467 B2

Hiroyuki Ishida and Masashi Tatsukawa (Koito Manufacturing Co., Ltd.),
*Vehicular headlamp and light emission module*. US Patent 7,255,467 B2,
granted 14 August 2007.

The projector unit of its FIG. 2 (an LED under a dome, an ellipsoidal
reflector and a lens) is a test case of the 3D bridge: its parts are
exported, rebuilt and revolved, the reflector as a cut conic sheet
(`C-BRIDGE-12`, `C-BRIDGE-15`).

### US 8,075,162 B2

Waqidi Falicoff and Julio C. Chaves (Light Prescriptions Innovators, LLC),
*Zoom luminaire with compact non-imaging lens-mirror optics*. US Patent
8,075,162 B2, granted 13 December 2011.

`NestedReflector` is its mechanism: a reflector in sections that slide inside
one another, so that one travel takes the beam from narrow to wide
(`C-ZOOM-01`, from its description and claims 4, 6 and 10). `cpc_wall` and
`angle_transformer_wall` calculate walls such as its first embodiment's
(FIG. 1-4, `C-ZOOM-02`). The patent's own dimensions and lenses are not in
the library: its sections are given by whoever uses it.

## Data sets

The lens collection (`optical_elements.imaging.collection`, and the Optiland bridge's `lens_collection`) reads
published lens designs. None of the data below ships with the library: the user installs or downloads it, and the
collection is built on the user's machine (`C-IMG-64`). Each converted lens carries its own citation, so the
patents are cited lens by lens there, not listed here.

### os-optics-lens

[os-optics-lens](https://github.com/JunLin615/os-optics-lens), release 0.4.0 (PyPI, 24 December 2026), the
bridge's `collection` extra. MIT, with notices for some records. 2,803 records: camera lenses mostly, and
eyepieces, endoscope, microscope, machine-vision and projection lenses; each a native project and a record of what
its source states. Most are transcriptions of a patent's numerical example. Others come from lens-designs.com
(Dan Reiley's collection, MIT by the site's default unless a file's notes say otherwise), Nathan Hagen's
LensLibrary (MIT), Optiland's samples (MIT), a flare-simulation corpus (MIT) and the source's own design studies.

What the library reads: each record's surfaces, stop, image plane, glasses, wavelengths and field, its attribution
and its notices (`licenses/attributions.json`, `licenses/notice-*.txt`, copied into the built collection). What it
writes: a lens record with a citation, the source's approximations by code, and its own notes (a glass's n_d and
V_d read from the source's model-glass name, a formula's index reference not stated, a placeholder glass, a field
derived from a printed image height). Nothing is corrected.

Two groups are marked in the entries rather than left out. **561 records credit Bill Claff** ("prepared and
converted by", notice-08): they reach the source through lens-designs.com under its MIT default, and Claff's own
terms for his files are not stated; the entry carries the credit. **296 converted records hold a placeholder
glass** (the source file's blank model glass, n_d 1.5 and V_d 40, under a real glass's name): the entry says so.

Its focal lengths are checked against the source's own (`C-IMG-64`): that shows the conversion is faithful to the
transcription, not that the transcription is faithful to the patent.

### optoparts

[optoparts](https://github.com/vineetpadia/optoparts), commit `269723d6` (14 December 2026): vendors' stock optics
with their prescriptions, each checked by its authors against the vendor's focal and back focal lengths. Part
records CC-BY-4.0, attribution "optoparts contributors"; code Apache-2.0; its glass data CC0 (refractiveindex.info).
The numbers are the vendors' catalogue values, and the vendors' names, part numbers and trademarks are theirs.

What the library reads (`optical_elements.imaging.stock_sources`, the bridge's `lens_collection stock`, which
downloads it after printing these terms): the 12,382 lens records (OptoSigma, Thorlabs, Edmund, EKSMA, Lambda, Newport
and Knight), each lens's radii, thicknesses, glasses, diameter, design wavelength, the vendor's focal lengths and
optoparts' own trace. What it writes: a stock list with each lens once (3,664 lenses, the coating variants under
them), each part's focal length computed in Optiland at its design wavelength (`C-IMG-66`). Prices are dated
snapshots and say nothing about stock.

### Beam42 (compared, not copied)

[Beam42](https://github.com/BeamFour/Beam42) holds prescriptions of well-known photographic lenses under the
GPL-3.0, which this Apache-2.0 project does not take in. Its `Examples/jfotoptix` listings (commit `e5d6d2a7`, 141
prescriptions) are downloaded on the user's machine and compared with the collection's designs
(`collection_reference`); none of its files or numbers are copied into the library, which keeps only which design
agrees with which listing and by how much (`C-IMG-67`).

### Patents read for the reference set

Where a second source and the collection disagree, the patent decides. Read in Google Patents' text:
US 3,738,736 (Shimizu, Nippon Kogaku, 1973; four examples of a 50 mm f/1.2) and US 4,176,913 (Nakamura and Hayashi,
Nippon Kogaku, 1979; a 200 mm f/2 with internal focusing). US patents are not under copyright; their tables are
typed in the lens collection's reference-set notebook.

## Software

The ray-tracing engine began as a translation of Ray Optics Simulation. How to
cite it, and which files are translated, is in `CITATION.cff` and
`NOTICE.txt`, which are generated from the code.

### Optiland and its glass catalogue

The Optiland bridge, the Optiland SMS plugin and the CAD satellite depend on
[Optiland](https://github.com/HarrisonKramer/optiland) (MIT licence), which
traces the 3D scenes and draws the ISO 10110 singlet. A catalogue glass
(`ray_tracing_shapely_optiland.catalogue`) is read from Optiland's materials
database, its copy of the [refractiveindex.info](https://refractiveindex.info)
database (CC0): a glass's dispersion formula and coefficients, its spectral
range and, where the file has it, its thermal expansion. The Schott glasses
there come from Schott's catalogue in Zemax AGF form. Each record names the
data file it was read from.
