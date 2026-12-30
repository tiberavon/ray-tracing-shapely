---
id: C-IMG-46
title: A lens prescription is one record, which round-trips through its JSON form, and a malformed one is refused by name
parties:
  provides: imaging_algebra (optical_elements/imaging/prescription.py: LensPrescription, PrescriptionSurface, Medium, PrescriptionPosition and the adapters from_rows, from_listing, from_mirror_system, from_decentred); the block type lens_prescription (blocks/types.py)
  relies:   AI assistants and the programs acting for them, which hand a lens over, save it, compare it or wire it as this record; the bridge's lens_prescription, which turns it into an Optiland Optic (C-IMG-47)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/prescription.py); the core's block types (ray_tracing_shapely/blocks/types.py: LENS_PRESCRIPTION)
port: P-LENS-PRESCRIPTION
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_prescription.py::test_every_medium_and_surface_kind_round_trips_through_json; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_prescription.py::test_a_malformed_record_is_refused_by_name; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_format_2_is_written_only_when_a_record_needs_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_a_formula_medium_round_trips_and_is_refused_when_malformed
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_prescription.py::test_a_zoom_listing_keeps_its_positions_and_at_picks_one
tracked_by: null
conflicts_with: null
refines: null
rationale: KC8
since: 0.7
---

# C-IMG-46 — One record of a lens

**Assumptions.** None on any caller. The record imports nothing from Optiland.

**Guarantees.**
- A lens is held as one `LensPrescription`: its surfaces (radius, conic, even-asphere terms from r², thickness,
  medium, mirror, semi-diameter, a paraxial surface's focal length, a placement in the global frame) and its system
  (stop, aperture, field angles or heights, wavelengths in µm with the primary and weights, object distance and
  medium, the image surface, vignetting, the positions of a zoom or a configuration, a name, and a citation of
  where the lens came from).
- `LensPrescription.from_dict(p.to_dict()) == p` for every record, also through `json.dumps` and `json.loads`
  (an infinite radius or object distance is written as the text `"inf"`). The JSON form carries its format:
  `lens_prescription/1` for a record that needs nothing newer, `lens_prescription/2` for one with a citation or a
  formula medium (a Sellmeier or power-series formula and its coefficients, in air wavelengths, relative to air).
  Both are read; a record in format 1 is written as it was.
- The adapters make the record without Optiland from a book's rows (`from_rows`, and `rows()` gives the rows
  back), a zoom listing with its positions (`from_listing`; `at(k)` sets a position's spaces), a mirror system
  (`from_mirror_system`) and a decentred SIGMA listing (`from_decentred`).
- The block type `lens_prescription` takes the record or its JSON form.

**Invariants.** The record holds what a book's listing holds and no more: no solves, no pickups, no optimiser
state. A mirror's medium is the one before it. Either every surface and the image carry a placement, or none does.

**On violation.** A malformed record raises `PrescriptionError` (a `ValueError`) naming what is wrong: no
surfaces, a stop outside them, an aperture of another kind or not positive, fields of the wrong kind for the
object's distance, a primary wavelength not listed, weights not one per field or wavelength, a placement on some
surfaces only, a mirror changing medium, a position setting a space the lens does not have, an unknown key, a
medium that fits no form, a formula with its coefficients and terms not paired (or a power series with an exponent
that is not an integer), coefficients on a medium that is not a formula, or a glass named without its catalogue.
