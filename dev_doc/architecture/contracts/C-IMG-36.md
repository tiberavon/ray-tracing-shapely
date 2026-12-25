---
id: C-IMG-36
title: A lens for the thermal infrared is traced in materials whose data covers its band (a material is refused where its data stops short of the band, a black body's photons are counted at a wavelength and over a band, and the optimiser takes infrared materials)
parties:
  provides: imaging_algebra (core optical_elements/imaging/radiometry.py: photon_emittance, photon_signal, band_photons; chromatic.py: band_abbe, axial_colour_blur); optiland_scene_bridge (catalogue.py: band_material); imaging_measures (lens_design.py, lens_operations.py, starting_points.py: air told from glass without an index at 0.55 µm)
  relies:   Optiland's refractiveindex.info materials and their spectral ranges, its DataMaterial (through printed_glass, C-IMG-20); chromatic.chromatic_focal_shift (core)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/radiometry.py, chromatic.py), optiland_scene_bridge (ray_tracing_shapely_optiland/catalogue.py); imaging_measures (ray_tracing_shapely_optiland/lens_design.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_catalogue.py::test_a_band_material_is_refused_where_its_data_stops_short_of_the_band
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_radiometry.py::test_photon_emittance_peaks_by_wien_sums_to_stefan_boltzmann_and_its_signal_is_its_derivative
tracked_by: null
conflicts_with: null
refines: C-IMG-20
rationale: KD5
since: 0.6
---

# C-IMG-36 — A thermal infrared lens is traced in materials of its band

**Assumptions.**
- A lens for one band outside the visible, such as 3–5 µm or 8–12 µm, made of
  crystals (germanium, silicon, zinc selenide, zinc sulphide).
- Each material is either held at the indices a table prints over the band
  (`printed_glass`, C-IMG-20) or taken from Optiland's database with its data
  set named.
- Black-body photon quantities are in photons per second per cm², per cm of
  wavelength where spectral, as thermal-imaging texts print them.

**Guarantees.**
- **A material of the band** (`band_material`):
  - It is Optiland's material from the data set named, or from Optiland's
    default for that name when none is named.
  - It is refused, with the data file and its range, unless its data covers
    every wavelength of the band.
  - It is refused when the name or the data set is unknown, or the band is
    empty.
- **Photon radiometry** (`photon_emittance`, `photon_signal`, `band_photons`):
  - M = 2πc/[λ⁴(exp(c₂/λT) − 1)], and ∂M/∂T its derivative in T.
  - Over a band, Simpson's rule gives the total (per cm²) and the mean (per cm
    of wavelength).
  - The emittance peaks at λT = 3669.7 µm·K. Over all wavelengths it adds up
    to 1.5205 × 10¹¹ T³ photons s⁻¹ cm⁻².
- **The band's V and the axial colour** (`band_abbe`, `axial_colour_blur`):
  - V = (n_mid − 1)/(n_short − n_long) over any band.
  - The transverse axial colour of one material at the stop is h/V. This is a
    thin lens's focal shift f/V times its marginal slope h/f.
- **The optimiser takes infrared materials.** `optimise_rms` and the other
  bridge routines that tell air from glass by an index at 0.55 µm treat a
  material with no data there as glass.

**Not covered.**
- Temperature-dependent indices. The thermal focus shift is the core's
  `opto_thermal_coefficient`, with dn/dT supplied by the caller.
- Absorption, and materials whose data sets disagree with each other beyond
  their stated accuracy.
- Diffractive surfaces.

**Why silent.**
- **The default data set.** Optiland's default for germanium and silicon is a
  visible data set that stops at 0.83 µm, and for zinc selenide one that stops
  at 2.5 µm. Beyond its data, Optiland returns an index without a warning:
  germanium is 4.653 at every wavelength from 3 to 12 µm against about 4.00,
  with no dispersion at all. A lens traced in it focuses at the wrong place and
  shows no axial colour.
- **Air at 0.55 µm.** The bridge told air from glass by the index at 0.55 µm.
  An infrared material held at its band has no index there, so the optimiser
  failed on every infrared lens.

**Checked by.**
- `test_catalogue.py`:
  - Optiland's default germanium refused at 8–12 µm, with the data file and its
    range;
  - a named data set accepted, with normal dispersion near n = 4;
  - the refusals of an empty band and an unknown data set;
  - a made-up infrared singlet optimised with its focal length held.
- `test_imaging_radiometry.py`: Wien's law for photons, the Stefan–Boltzmann
  total, the signal against a numerical derivative, and the refusals.
- `test_imaging_chromatic.py`: the visible V by `band_abbe`, and h/V against a
  thin lens's focal shift.
- The notebook `48_p8_thermal_imaging` reads a textbook's thermal imaging lenses
  (private).
