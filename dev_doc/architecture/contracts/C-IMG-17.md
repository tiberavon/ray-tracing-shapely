---
id: C-IMG-17
title: A lens of catalogue parts built in Optiland carries each part's own radii, thicknesses and glasses, and an element's focal length there is the core's on the same numbers
parties:
  provides: imaging_algebra, imaging_measures (core stock.py: StockGlass, StockLens, StockList, StockListError, load_stock_list, stock_list_dict, paraxial_focal_length, part_focal_length, thin_power, shape_factor, split_plano, nearly_equi, equi_radius, nearest_parts, Match, orientation, substitution_order; bridge lens_stock.py: GLASS_ALIASES, stock_material, index_of, Placed, Custom, Stop, StockDesign, Element, stock_optic, element_focal_length, element_radii, fit_part, wavefront_rms, rms_summary, telecentricity_deg, ray_heights, aperture_excess, focal_length, optimise, substitute)
  relies:   the bridge's catalogue (catalogue_material, strict names) and imaging_measures (_medium); Optiland's sequential Optic, its updater (set_radius, set_thickness, set_material), paraxial rays, real rays and Wavefront; scipy's bounded least squares
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/stock.py; ray_tracing_shapely_optiland/lens_stock.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_stock.py::test_a_lens_built_from_parts_reads_back; src-python/ray_tracing_shapely_optiland/tests/test_lens_stock.py::test_the_air_is_kept_out_to_the_rims_not_only_on_the_axis
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_stock.py::test_focal_length_of_a_thick_lens_is_the_lensmakers
tracked_by: null
conflicts_with: null
refines: C-IMG-10
rationale: KD5
since: 0.6
---

# C-IMG-17 — Off-the-shelf lenses: the stock list, the parts in a lens, the substitution loop

**Assumptions.** A coaxial lens of spherical singlets and cemented parts in air,
the object at infinity or at a finite distance with object heights. A stock list
is the user's, in the JSON format of `imaging.stock` (no supplier's catalogue is
shipped). Glasses are Optiland's catalogue entries by exact name, or the measured
data an alias names (`GLASS_ALIASES`: Corning C79-80 and "silica" as Malitson's
fused silica, CaF₂ as Malitson's, and the crystals optoparts uses: `C-IMG-66`).

**Guarantees.**
- **A list is read whole or refused**: every part needs a number, one radius more
  than its layers, positive thicknesses and a glass per layer; a fault names the
  part and the field. `stock_list_dict` writes what `load_stock_list` reads back.
- **A part is itself, either way round**: `flipped` reverses and negates the radii
  (a plano face stays plano) and reverses the layers; its focal length is the same.
  `as_dict` writes the catalogue orientation.
- **One focal length, two places**: `element_focal_length` reads an element's radii,
  thicknesses and indices from the Optiland lens and hands them to the core's
  `paraxial_focal_length`; for a plano-convex lens it is R/(n − 1) to 1e-9.
- **A fitted part is the part**: `fit_part` sets the element's radii, thicknesses
  and glasses to the part's as it stands; the element records the part.
- **The optimisation keeps what can be bought**: its variables are the air spaces
  (bounded below) and the curvatures of custom elements' curved faces; a plano face
  stays plano and a fitted part does not change.
- **Air at every height, always**: every air space but the image distance keeps
  ``min_air`` out to the smaller rim of its two faces (a part's half diameter, a
  custom element's real rays' height), not only on the axis (`air_clearance`). The
  solve holds it as a residual; an air space it leaves short is widened by what it
  lacks and named in ``widened``; a fixed one short of it is warned of.
- **The light stays inside the parts when asked**: with ``clear_fraction`` the optimisation holds the
  real rays' height on every part's faces within that fraction of its diameter (`aperture_excess` reports it).
- **The loop ends with parts only**: `substitute` replaces the strongest custom
  element by the nearest part of its sign and, by default, its glass (plano pieces
  by plano parts), turned by
  the nearer shape factor, and re-optimises; it stops when no element is custom, or
  refuses an element no part fits.
- **The wavefront criterion is stated**: RMS per field and wavelength in waves,
  tilt and piston removed, at the image surface where it stands (focus counted);
  a field's summary is the wavelengths' RMS, equally weighted.
- **Refusals.** A list at fault; a part with the wrong layers for an element; a
  glass neither in the catalogue nor an alias; not exactly one stop; an object at a
  distance without object heights; a primary wavelength not listed; nothing to vary.

**Not covered.**
- Scaling the lens (the book's last resort); aspheric or cylindrical parts; the
  parts' diameters against the real ray heights (a paraxial clear diameter only,
  when asked); mounting and the barrel.
- A supplier's tolerances on its parts' radii and thicknesses (`lens_tolerance`
  reads them separately).

**Why silent.** A part fitted the wrong way round, a plano face turned to a steep
curve by the optimiser, or a glass alias pointing at another material all give a
lens that traces and a plausible wavefront; only the read-back and the tests show
them.

**Checked by.**
- `test_imaging_stock.py`: a made-up list read, refused field by field and written
  back; the thick-lens focal length against the lensmaker's formula; shapes and a
  turned part; the plano split keeping the thin power; the nearest part, its
  orientation and the order of substitution.
- `test_lens_stock.py`: a made-up lens built from parts and read back, a glass
  alias, a part fitted, the optimisation lowering the wavefront with f′ held and
  plano faces kept, the loop ending with parts only, the refusals, two parts whose
  hollow faces cross at their rims 0.3 mm apart on the axis left with the air kept.
