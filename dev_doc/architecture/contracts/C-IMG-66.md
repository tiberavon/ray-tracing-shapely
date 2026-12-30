---
id: C-IMG-66
title: Stock lenses fetched from an open catalogue at a pinned commit are listed once per lens, each checked at its own design wavelength, and a design published twice is found once
parties:
  provides: imaging_algebra (optical_elements/imaging/stock_sources.py: download_optoparts, read_optoparts, glass_of, stock_part, lens_key, build_stock, load_stock, load_stock_parts, write_checked, default_stock_dir, OPTOPARTS_COMMIT, OPTOPARTS_TERMS, StockRefused; stock.py: StockLens.variants; collection.py: lens_fingerprint, same_lens, normal_patent, SAME_LENS, find's every_variant, the index's group_id, group_size, group_rank); imaging_measures (ray_tracing_shapely_optiland/lens_collection.py: check_stock, build_stock_list, the command stock; lens_stock.py: the crystal names in GLASS_ALIASES)
  relies:   C-IMG-17's stock-list format and substitution; C-IMG-65's index; optoparts' repository at the pinned commit (its lens records and their prescription checks); Optiland's refractiveindex.info materials for the crystals
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/stock_sources.py, stock.py, collection.py); imaging_measures (ray_tracing_shapely_optiland/lens_collection.py, lens_stock.py)
port: P-LENS-COLLECTION
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_stock_sources.py::test_each_lens_is_listed_once_with_its_coatings_as_variants; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_the_same_lens_published_twice_is_found_once; src-python/ray_tracing_shapely_optiland/tests/test_lens_collection.py::test_the_stock_check_computes_each_part_at_its_design_wavelength
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_stock_sources.py::test_a_record_becomes_a_stock_part_with_its_glasses_catalogues
tracked_by: null
conflicts_with: null
refines: C-IMG-17
rationale: KD5
since: 0.7
---

# C-IMG-66 — Stock lenses from optoparts, and each lens once

**Assumptions.** The stock source is optoparts at `OPTOPARTS_COMMIT`, fetched by the user (the command prints
`OPTOPARTS_TERMS` first) or read from a checkout. Its lens records are spherical singlets and cemented doublets with
a prescription. A design of the collection has a stated or checked focal length; one without has no fingerprint and
is a group of its own.

**Guarantees.**
- `download_optoparts` keeps only the lens records (file names checked safe) and the two licence files, and writes
  the commit beside them; nothing from optoparts or a vendor is shipped.
- `build_stock` turns every lens record into a `StockLens` or a refusal with a code (`not_a_lens`, `no_surfaces`,
  `bad_surface`, `unchecked`): a record is never dropped silently. A glass keeps the vendor's name in the catalogue
  its prefix names; a crystal or fused silica is catalogue `crystal`, resolved by the bridge to the
  refractiveindex.info entry optoparts used.
- **One part per lens.** Records of one vendor with the same radii (to 0.001 mm), thicknesses, glasses and diameter
  (`lens_key`) are one part: the uncoated one first, then the shortest part number; the others are its `variants`,
  their coatings, links and dated prices in `parts.jsonl`. No two parts of the list share a `lens_key`, so
  `nearest_parts` never offers one lens twice. `load_stock_list` refuses a list that names one part number
  twice, as a part or as a variant.
- `check_stock` computes each part's paraxial focal length in Optiland at the part's design wavelength and lists a
  part only when it agrees with optoparts' own trace to `STOCK_TRACE_TOLERANCE` (0.1 %). The difference from the
  vendor's printed focal length is recorded per part (`efl_rel_diff`, `within_1pct`) but does not decide the
  listing: a catalogue number is rounded.
- **One lens once in the collection.** Two designs are one lens when their fingerprints (each scaled to f = 1:
  per surface the curvature, the thickness after it, the index after it) agree row by row within `SAME_LENS`
  (0.01, 0.005, 0.01). The index gives each design its `group_id` (the group's best design: in the default search,
  the closest check, MIT, then the smallest id), `group_size` and `group_rank`. `find` filters first and then keeps
  each group's best row among those its filter kept; `every_variant=True` gives every design.

**Invariants.** Rebuilt from the same commit, the stock list is the same. The grouping is a function of the
designs alone.

**On violation.** A record that cannot be a part is in `refused.jsonl` with its code; a part whose check fails
or disagrees with optoparts' trace is left out of the list and kept with its check in `parts.jsonl`.

**What it does not claim.** That a part is in stock or its price current: prices are dated snapshots. That two
designs in one group are independent confirmations of each other: they may be one transcription copied. That a
fingerprint compares aspheric coefficients: two designs that differ only there are grouped.
