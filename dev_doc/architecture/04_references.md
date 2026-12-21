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
