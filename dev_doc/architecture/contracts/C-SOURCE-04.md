---
id: C-SOURCE-04
title: A TM-25 rayfile is read in every layout a file has shown, its flags deciding its columns, a flag no file has shown refused by name, and its rays' flux compared with its header and a disagreement reported, not refused
parties:
  provides: 'nonimaging_design (optical_elements.sources.rayfile: read_rayfile, write_tm25, Rayfile.flux_check, COLUMNS, FLUX_FLAG, FLUX_TOLERANCE)'
  relies:   whoever reads a maker's rayfile, and the LED library that processes one
port: P-RAYFILE
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_the_default_layout_is_the_one_read; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_a_file_in_lumens_has_the_makers_layout; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_a_file_in_lumens_is_read_in_lumens; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_the_reader_refuses_a_column_it_has_no_file_for; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_both_fluxes_or_none_are_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_a_ray_table_aligned_further_on_is_read; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_the_reader_reads_a_file_with_no_spectrum; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_a_header_that_disagrees_with_its_rays_is_reported_not_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_the_writer_refuses_what_it_cannot_write
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_the_makers_files_on_this_machine
tracked_by: null
conflicts_with: null
refines: C-SOURCE-02
rationale: KD16
since: 0.7
---

# C-SOURCE-04 — The layouts of a TM-25 file, read from the files

**Assumptions.** The file is IES TM-25 version 2013, binary. The standard is
sold, so the reader is written from files: their decoded header, their
ray-data flags, and the makers' files a user reads on their own machine.
A layout no file has shown is not guessed.

**Guarantees.**
- **The flags decide the columns.** Each ray's record is one group of
  float32 columns per set flag, in the order of the flags (`COLUMNS`):
  - flag 0, the start point (x, y, z, mm); flag 1, the direction (unit);
  - flag 2, the radiant flux (W), or flag 4, the luminous flux (lm), one
    of the two (`FLUX_FLAG`). Flag 4 is read from a maker's file, whose
    seventh column is its header's lumens shared among the rays.
- **Refused, naming the flag:** a flag set that no file has shown (3, 5, 6
  or 7), both fluxes, no flux, no start point or no direction, a flag that
  is not 0 or 1.
- **The ray table** fills the file after the 4 bytes that follow the
  spectrum, or after zeros up to the next 32-byte boundary. Anything else
  is refused with the bytes it needed and found.
- **A spectrum of length zero** is read: no spectrum (`spectrum_nm` None).
- **The header's fluxes** are both decoded: the luminous flux (lm, at
  0x0C) and the radiant flux (W, at 0x10).
- **Read, then checked, not refused** (`KD16`). `Rayfile.flux_check`
  compares the rays' sum with the header's flux in the file's unit:
  `{"unit", "header", "rays", "ratio", "agrees", "tolerance"}`, agreeing
  within `FLUX_TOLERANCE` (1e-3). A header that gives no flux has no
  ratio and does not agree. The rays are what is traced; the check tells
  the reader (and the library's record) whether the header can be
  trusted.
- **Written alike.** `write_tm25` writes the default layout and each
  variant (`flux_unit`, the header's fluxes, no spectrum,
  `ray_table_align`, `extra_columns` for a flag no file shows, in the
  order of the flags' indices, the writer's assumption), so the shipped
  tests use synthetic files only.

**Invariants.** A file written in any variant the reader reads reads back
with the same rays, in the same unit.

**Units and frames.** mm, unit directions, the flux in the file's unit
(`C-SOURCE-05`).

**If the assumption is violated.** Loud: a flag no file has shown is
refused by name. A header that disagrees with its rays is silent in the
read and loud in `flux_check`.

**What it does not say.** That a flag's meaning beyond the columns read is
the standard's: flags 3, 5, 6 and 7 stay refused until a maker's file shows
one. Whether the rays are physically right (where they start, the
datasheet's numbers): that is the person's check (`KD16`).

**Checked by.**
- **Synthetic files:** each variant written, then read, or refused by its
  flag; the gap that is not zeros refused; a header off by a thousand
  times its rays reported.
- **Makers' files (witness):** every `.TM25RAY` under
  `RAY_TRACING_SHAPELY_RAYFILES` is read with its flux agreeing, or
  refused by a flag it names. Skipped where no folder is set.
