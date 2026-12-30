---
id: C-IMG-47
title: Every builder's lens is its record's lens - an Optiland Optic read back as a LensPrescription and built again is the same lens, surface by surface, Seidel sums and real rays exactly
parties:
  provides: imaging_measures (lens_prescription.py: optic_of, prescription_of, material_of, medium_of); imaging_agentic (lens_blocks.py: Lens.prescription, the lens's JSON form, the blocks prescription_of_lens and lens_from_prescription)
  relies:   C-IMG-46's record; Optiland's sequential Optic (its surfaces' geometry, coordinate systems, materials, interaction models and physical apertures, its aperture, fields and wavelengths); the bridge's builders (imaging.prescription_optic, lens_miniature.aspheric_optic, lens_decentred.decentred_optic, lens_catadioptric.catadioptric_optic, lens_layout.layout_optic, lens_zoom.listing_optic, lens_mirrors.mirror_optic, lens_stock.stock_optic, lens_section.moved_optic) and catalogue.catalogue_material and printed_glass
binds: imaging_measures (ray_tracing_shapely_optiland/lens_prescription.py); imaging_agentic (ray_tracing_shapely_optiland/lens_blocks.py)
port: P-LENS-PRESCRIPTION
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_prescription.py::test_every_builder_s_lens_is_its_record_s_lens; src-python/ray_tracing_shapely_optiland/tests/test_lens_prescription.py::test_the_core_adapters_give_the_record_the_builder_s_optic_reads_back; src-python/ray_tracing_shapely_optiland/tests/test_lens_collection.py::test_a_formula_glass_is_its_formula_in_optiland_and_reads_back
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_prescription.py::test_a_lens_carries_its_record_and_the_record_blocks_wire_it
tracked_by: null
conflicts_with: null
refines: C-IMG-46
rationale: KC8
since: 0.7
---

# C-IMG-47 — Every builder is an adapter into the record

**Assumptions.**
- An Optiland `Optic` made by one of the bridge's builders, or changed from one by its operations.
- A glass is one `catalogue.catalogue_material` resolves strictly, a named material with its data set, indices from
  `catalogue.printed_glass`, an Abbe glass with Buchdahl's model, an index alone, or Sweatt's model.

**Guarantees.**
- For an `Optic` `o` from any builder, `prescription_of(optic_of(prescription_of(o))) == prescription_of(o)`, and
  the rebuilt optic's Seidel sums and real rays at the image are equal to the builder's, exactly.
- The core's adapters agree with the builders: `from_rows` with `prescription_optic`, `from_listing(...).at(k)`
  with `listing_optic` at each position, `from_mirror_system` with `mirror_optic`, `from_decentred` with
  `decentred_optic`.
- A coaxial lens is read by thicknesses. A lens with any surface off its axis is read by placements, and a group
  moved by `moved_optic` keeps its nominal thicknesses, so its group offsets read back.
- A `Lens` carries its record in its JSON form (`prescription`) and is rebuilt from it exactly. The earlier form's
  rows, stop and vignetting are kept beside it for a lens of spheres.
- A formula medium is built as a `FormulaMaterial`, whose index is the formula's at every wavelength, and reads back
  as the same medium. A record's citation stays with the record: an `Optic` has nowhere to hold it.

**Invariants.** The image surface's medium is not read, because it changes no ray. `optic_of` gives it the last
medium, as `prescription_optic` does.

**On violation.** What the record cannot hold raises `PrescriptionError` naming it and is never dropped: a surface
type other than a sphere, plane, conic, even asphere or paraxial surface, an Abbe glass with another model, a
material with neither a catalogue nor a reference, a field off the y axis or of another type, a physical aperture
other than a circle, an aperture of another kind.
