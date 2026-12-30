---
id: C-IMG-65
title: The lens collection is searched through one read-only index, by parameters or by an agent's SELECT, its flagged designs left out unless asked, and a design found opens as a lens that keeps its citation
parties:
  provides: imaging_algebra (optical_elements/imaging/collection.py: build_index, open_index, describe_index, find, entry, in_default_search, INDEX_TABLES); imaging_measures (ray_tracing_shapely_optiland/lens_collection.py: open_entry, specification_of_entry, lens_from_collection, describe_collection_schema, query_collection, open_collection_design, COLLECTION_TOOLS)
  relies:   C-IMG-64's built collection (designs.jsonl, refused.jsonl, manifest.json); the core's agentic_db.execute_query (one SELECT, 200 rows); C-IMG-47's optic_of; lens_agentic.set_lens_context and the lens database (C-IMG-48), whose lens table carries the citation
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/collection.py); imaging_measures (ray_tracing_shapely_optiland/lens_collection.py)
port: P-LENS-COLLECTION
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_lens_collection.py::test_the_index_finds_a_design_by_its_numbers_and_only_reads; src-python/ray_tracing_shapely_optiland/tests/test_lens_collection.py::test_the_tools_find_a_design_and_open_it_as_a_lens_with_its_citation; src-python/ray_tracing_shapely_optiland/tests/test_lens_collection.py::test_the_block_opens_an_entry_and_a_lens_without_a_source_has_no_citation; src-python/ray_tracing_shapely_optiland/tests/test_lens_collection.py::test_without_a_collection_the_tools_say_how_to_build_it
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_collection.py::test_the_bridge_imports_without_the_source
tracked_by: null
conflicts_with: null
refines: C-IMG-64
rationale: KA6
since: 0.7
---

# C-IMG-65 — The lens collection, searched and opened

**Assumptions.** A collection has been built on the user's machine (`C-IMG-64`); searching it needs neither the
source package nor Optiland, opening a design needs Optiland.

**Guarantees.**
- `build_index` writes `index.sqlite` beside `designs.jsonl` with four described tables (`INDEX_TABLES`): `designs`
  (one row per converted design: the stated numbers, the licence, the patents, the check, `in_default_search`,
  the citation), `glasses` (n_d and V_d of each glass, formula glasses evaluated at the d, F and C lines),
  `notes` and `refused`. The bridge's `build` and `check_collection` write it; `open_index` rebuilds it when it is
  missing or older than `designs.jsonl`, and opens it read-only.
- A design is in the default search when it is checked within 1 %, holds no blank glass (n_d 1.5, V_d 40) and has
  a known licence. `find` returns only those unless `include_flagged`; it filters by focal-length range, F-number
  or faster, element counts, half field, lens type and title, fastest first.
- `entry(id)` gives the entry back; for a refused record its `KeyError` says the code and why.
- The agent's tools answer `{"status", "data" | "message"}` and never raise: `describe_collection_schema` (the
  tables, the counts, or how to build the collection when there is none), `query_collection(sql)` (one `SELECT`
  through `agentic_db.execute_query`, at most 200 rows, on a read-only connection), `open_collection_design(entry_id,
  name)` (the design set as a lens the lens tools name, with its citation, licence, patents, stated numbers, check,
  notes and a note that a patent may still be in force).
- The block `lens_from_collection` gives the lens, its record and the entry's origin. The lens keeps the citation in
  its `construction`, so its `prescription`, and the lens database's `lens.citation`, give it back; a lens with no
  source has a null citation. Once a step after the opening has changed the lens (optimised, re-glassed, edited),
  the citation names the design as its origin, "Derived from a published design, changed since by: <steps>", so
  a changed lens is never cited as the published one.
- Importing the bridge, its tools or its blocks does not import the source package.

**Invariants.** The index holds nothing the collection does not: rebuilt from the same files, it is the same.
Nothing writes to it through a tool.

**On violation.** `find`, `entry` and `open_index` raise `FileNotFoundError` with the build command when no
collection is built; the block raises `BlockTypeError`; the tools answer an error naming the build command, the
SQL error, or the refusal.

**What it does not claim.** A design found is not a design verified (`C-IMG-64`). The same lens published twice
(the same patent in two sources) is two designs: `find` returns it once, by its group (`C-IMG-66`).
