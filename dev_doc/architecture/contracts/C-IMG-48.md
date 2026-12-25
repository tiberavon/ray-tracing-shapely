---
id: C-IMG-48
title: A lens is asked by SQL - thirteen tables filled from its record by the functions that already compute each number, only when a query names them, read-only and capped, and five tools that read them
parties:
  provides: imaging_measures (lens_db.py: LensDatabase, TABLES, stop_shift, sensitivity_of_sums, limit); imaging_agentic (lens_agentic.py: database_of and the tools describe_lens_schema, query_lens, lens_stop_shift, lens_sensitivity, lens_limit); imaging_algebra (seidel_tables.seidel_table_of)
  relies:   C-IMG-46's record and C-IMG-47's optic_of; the core's agentic_db.execute_query (one read-only SELECT, at most 200 rows); the fillers named in each table (imaging.paraxial_summary, seidel_table_of, lens_buchdahl, lens_design.rms_spot, lens_evaluation, lens_operating, lens_merit, lens_colour, stress, lens_stress, lens_blocks.lens_merit, lens_tolerance.sensitivity, lens_ghosts); eccentricity.stop_shift_to; least_squares.jacobian; lens_forms.transverse_aberrations
binds: imaging_measures (ray_tracing_shapely_optiland/lens_db.py); imaging_agentic (ray_tracing_shapely_optiland/lens_agentic.py); imaging_algebra (ray_tracing_shapely/optical_elements/imaging/seidel_tables.py)
port: P-LENS-DATABASE
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_each_table_equals_the_function_that_fills_it; src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_the_seidel_tables_trace_the_chief_ray_asked; src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_a_table_fills_only_when_a_query_names_it; src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_queries_are_read_only_and_capped; src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_a_lens_the_paraxial_tables_cannot_read_says_why; src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_the_stop_shift_is_the_table_with_the_stop_moved; src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_the_petzval_column_of_the_jacobian_is_its_closed_form; src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_the_limit_reads_the_transverse_aberrations; src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_the_tolerances_table_is_the_sensitivity_of_lens_tolerance; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_prescription.py::test_the_record_s_seidel_table_is_the_listing_s_table_with_its_signs_set
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_the_five_tools_read_the_lens_set; src-python/ray_tracing_shapely_optiland/tests/test_lens_db.py::test_real_rays_are_the_stated_sampling_traced
tracked_by: null
conflicts_with: null
refines: C-IMG-46
rationale: KA6
since: 0.7
---

# C-IMG-48 — A lens is asked by SQL, and the database adds no number

**Assumptions.**
- A `LensPrescription` Optiland can build (`optic_of`), and for the merit table a `Specification`.
- A question about a lens that a table answers is better asked as a query than as one more tool (KA6).

**Guarantees.**
- Each of the thirteen tables holds what its filler returns for the lens, value for value: the Seidel sums and
  wave coefficients are `seidel_table_of`'s, the spots `rms_spot`'s, the foci `lens_colour`'s, the tolerances
  `sensitivity`'s, and so on. The database computes no number of its own.
- A table is filled the first time a query names it, and never before. `describe()` says which are filled.
- A query is one read-only `SELECT`; anything else raises. At most 200 rows come back, and `truncated` says when
  more were cut.
- A table that cannot be filled for this lens is answered empty, with `unfilled` giving the reason. The other
  tables still answer.
- `stop_shift` gives the Seidel sums with the stop moved, by the closed form, equal to the table of the same lens
  with its stop there. `sensitivity_of_sums` gives each sum's derivative by each curvature or thickness.
  `limit` says which order of aberration is largest on the axis and at the full field.
- The Seidel tables (`paraxial`, `aberrations`, the lens's invariant) trace the chief ray the database is made
  with: `chief="paraxial"` (through the paraxial stop's centre, the default) or `"aimed"` (C-IMG-29).
  Buchdahl's coefficients are filed by their order: SA3-DIST3 third, SA5-DIST5 with LCOMA, SOBSA and TOBSA fifth,
  SA7 seventh.
- `seidel_table_of` is the core's `seidel_table` of a coaxial record. Its indices take the sign of each mirror,
  and an r² aspheric term goes into the curvature.
- The five tools read the lens set's lenses through one database per lens and return the error envelope.

**Invariants.** Column names are never SQL keywords (`aberration_order`, `first_surface`, `second_surface`). The
units are in each column's meaning, which `describe_lens_schema` returns.

**On violation.** A write or a second statement raises `ValueError`; an unknown table or column, SQLite's own error. A filler's exception is kept
as the table's reason, never swallowed silently. `seidel_table_of` refuses by name a placed lens, a paraxial
surface, an aperture other than an entrance-pupil diameter at infinity or an object NA at a finite distance, a
medium with no index and no `indices` given, and a field the record does not have.
