---
id: C-IMG-67
title: A collection design is confirmed only by a source other than its own transcription agreeing with it surface by surface at f = 1, and the index and every opening say by which source and how closely
parties:
  provides: imaging_algebra (optical_elements/imaging/collection_reference.py: read_beam42_listing, read_beam42, rows_of_surfaces, paraxial_focal_length, scaled, differences, compare, lineage, confirm, disagreements, reference_of, Listing, Confirmation, CONFIRM, REFERENCE_SET, reference_set, confirmations_of, confirmation_of, confirmation_text, BEAM42_SOURCE, BEAM42_COMMIT, PATENT_SOURCE; collection.py: normal_patent, the index's confirmed_by, find's confirmed_only); imaging_measures (ray_tracing_shapely_optiland/lens_collection.py: confirmed_by in the opening's answer)
  relies:   C-IMG-66's lens_fingerprint and SAME_LENS; C-IMG-65's index; a Beam42 checkout or download at BEAM42_COMMIT, read on the user's machine
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/collection_reference.py, collection.py); imaging_measures (ray_tracing_shapely_optiland/lens_collection.py)
port: P-LENS-COLLECTION
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_collection_reference.py::test_a_listing_at_another_scale_confirms_the_design_and_a_bent_one_does_not; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_collection_reference.py::test_the_index_marks_a_design_the_reference_set_confirms
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_collection_reference.py::test_the_reference_set_holds_agreements_and_no_prescription
tracked_by: null
conflicts_with: null
refines: C-IMG-64
rationale: KD16
since: 0.7
---

# C-IMG-67 — The reference set: designs a second source or the patent confirms

**Assumptions.** A second source is a prescription of the same lens that the collection did not convert: Beam42's
text listings, or the patent's own table. Both sides are compared as fingerprints (curvature, thickness after,
n_d after, per curved or glass surface), each scaled by its own paraxial trace to f = 1, so the stated focal
lengths play no part.

**Guarantees.**
- `read_beam42_listing` reads a listing's surfaces (a stop, a field stop, a cover glass or a radius 0 as a plane; a
  named thickness from its first variable distance), its patent and example, and the file it says it was made from;
  a value that is not a number raises `ValueError` naming the file and surface.
- `confirm` keeps, per design, the closest listing that agrees on every surface within `CONFIRM` (the grouping's
  `SAME_LENS`: 0.01, 0.005, 0.01). A `Confirmation` records the source, the listing, its reference, the number of
  surfaces, the largest differences, whether the patent numbers agree, and the **lineage**: ``shared`` when the
  listing names the file the design was converted from.
- **A copy confirms nothing.** `confirmation_of` returns the patent's confirmation first, then a second source's,
  never one whose lineage is ``shared``. The index's `confirmed_by` holds its `confirmation_text` (NULL when there
  is none); `find(confirmed_only=True)` keeps confirmed designs; an opened design's answer carries `confirmed_by`.
- `disagreements` lists each listing whose patent the collection names but which agrees with none of that
  patent's designs, with the closest design and the differences (None for another surface count).
- `REFERENCE_SET` holds ids, listing names, references and differences, never a prescription value. Recomputed
  from os-optics-lens 0.4.0 and Beam42 at `BEAM42_COMMIT`, `confirm` reproduces its Beam42 rows exactly.

**Invariants.** A design is confirmed or not by the reference set alone; rebuilding the index does not change it.

**On violation.** A listing that cannot be read is reported by `read_beam42` with its reason, never skipped
silently.

**What it does not claim.** That a confirmed design is the patent's, unless the source is the patent: two
transcriptions may share an error copied from a common file whose lineage is not stated. That a disagreement
is an error: it may be another example, another zoom or focus position, or a source's own modification. That the
comparison covers aspheric coefficients, conics, glasses beyond n_d, or zoom positions beyond the first.
