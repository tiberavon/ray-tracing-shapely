---
id: C-IMG-64
title: A published lens record becomes a lens record with its citation, or is refused by code; nothing is corrected silently, the source's own approximations travel with it, and its focal length is checked in Optiland
parties:
  provides: imaging_algebra (optical_elements/imaging/collection.py: convert, build_collection, load_collection, load_refusals, CollectionEntry, ConversionRefused, corpus_root, default_collection_dir); imaging_measures (ray_tracing_shapely_optiland/lens_collection.py: build, check_entry, check_collection, EFL_TOLERANCE)
  relies:   os-optics-lens's records and projects, as its pinned release writes them (PINNED_VERSION), and its per-record attributions and notices; C-IMG-46's record, with the formula medium and the citation; C-IMG-47's optic_of and Optiland's paraxial focal length
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/collection.py); imaging_measures (ray_tracing_shapely_optiland/lens_collection.py)
port: P-LENS-COLLECTION
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_a_record_converts_with_its_stop_glass_asphere_wavelengths_and_citation; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_a_catalogue_formula_is_kept_and_a_placeholder_glass_marked; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_other_sites_model_glasses_are_read_from_their_printed_numbers; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_an_image_plane_on_the_last_vertex_moves_to_the_stated_back_focus; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_what_the_converter_cannot_hold_is_refused_by_code; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_build_writes_entries_refusals_and_the_manifest; src-python/ray_tracing_shapely_optiland/tests/test_lens_collection.py::test_the_check_opens_the_lens_and_finds_the_thick_lens_focal_length
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_a_finite_object_takes_its_heights_and_its_distance_from_the_source
tracked_by: null
conflicts_with: null
refines: C-IMG-46
rationale: KD15
since: 0.7
---

# C-IMG-64 — A published lens, converted with its origin

**Assumptions.** The records are os-optics-lens's, at the release the collection is pinned to; another release is
built only when asked (`allow_other_version`). Nothing of the data ships with the library: the user installs the
source, and the collection is built into a cache folder on the user's machine.

**Guarantees.**
- `convert(record, project, attribution=..., notice_texts=...)` returns a `CollectionEntry`: the lens as a
  `LensPrescription` carrying its `citation`, the lens type, the title, the licence in short and upstream's
  statement of terms, the notice files, a credited person, the patent numbers the citation names, the origin
  (source, version, record, revision), upstream's approximation codes, the converter's `notes`, and what the record
  states (focal length, F-number, half field, element counts).
- The geometry is the project's: the components placed along one axis, the surfaces of each element at their
  vertices, the stop as a plane in air with its opening (a stop touching a glass stands before it), the image at the
  observation plane (one standing on the last vertex holds no image: it is moved to the record's stated paraxial
  back focus, with a note); the aperture is the stop's diameter; upstream's aspheric terms from r⁴ are put after a zero
  for r².
- A glass printed only by n_d and V_d is written as those numbers (a model glass), never as upstream's fitted
  formula; where they are not in the text, upstream's glass name is read (`M-1.5168-64.17`, and the other sites'
  forms such as `SIG-` and `LL-MODEL-`) and its model must agree with it (n_d to 2e-4, V_d to 0.3). A catalogue formula given in air and relative to air is kept as a formula medium. A formula
  whose reference is not stated, a placeholder glass (n_d 1.5, V_d 40 under a real glass's name) and a field
  derived from a printed image height are each written in `notes`.
- The wavelengths are the air values, matched to the vacuum ones by value; the primary is the record's.
- `build_collection` writes every converted record to `designs.jsonl` and every other one to `refused.jsonl` with
  its code, so the counts add up to the corpus; upstream's licence and notice files are copied beside them.
- The bridge's `check_entry` opens the lens in Optiland and computes its paraxial focal length at the primary
  wavelength; `within_1pct` says whether it is the record's to `EFL_TOLERANCE`. A lens that does not open is a
  check result, not an exception.

**Invariants.** No value is changed to make a record fit: what the converter cannot hold is refused, what it had to
decide is noted. The citation is on the lens itself, so it travels with the record into JSON.

**On violation.** `ConversionRefused` (a `ValueError`) with a `code` (`no_stop`, `several_stops`,
`several_configurations`, `image_at_infinity`, `conjugate_not_stated`, `finite_object_angle_field`, `field_beyond_90`,
`off_axis`, `overlap`, `observation`, `unsupported_material`, `unsupported_surface`, `no_record`, `invalid`) and the
reason. A build from an unpinned release raises `ValueError`.

**What it does not claim.** The focal-length check compares two computations from the same transcription: it shows
the conversion is faithful to the source, not that the source is faithful to the patent.
