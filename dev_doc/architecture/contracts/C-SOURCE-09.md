---
id: C-SOURCE-09
title: A Zemax binary source file is read in the layout its published description and a maker's file agree on, a field no file has shown refused by name, and its rays' flux compared with its ray-set flux and a disagreement reported, not refused
parties:
  provides: 'nonimaging_design (optical_elements.sources.rayfile: read_rayfile, sniff_format, write_zemax_bin, ZEMAX_ID); the LED library flow (led_package_flow), which finds ray files by sniff_format'
  relies:   whoever reads a maker's rayfile shipped for Zemax, and the LED library that processes one
port: P-RAYFILE
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile.py::test_a_zemax_binary_file_reads_back_ray_for_ray; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile.py::test_a_zemax_header_that_disagrees_is_reported_not_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile.py::test_a_zemax_field_not_read_is_refused_by_name; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile.py::test_a_zemax_file_of_the_wrong_length_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_a_zemax_binary_package_is_kept_as_tm25
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_the_makers_zemax_files_on_this_machine
tracked_by: null
conflicts_with: null
refines: C-SOURCE-04
rationale: KD16
since: 0.7
---

# C-SOURCE-09 — The Zemax binary layout, read as far as a file shows it

**Assumptions.** The file is Zemax's binary source file, the one makers
ship as "ZemaxBin": a 208-byte header that starts with the identifier
8675309, then one record of seven float32 per ray. Its layout is published
with the program; the reader decodes what that description and a maker's
file agree on, and guesses nothing beyond.

**Guarantees.**
- **Told by its first bytes.** `sniff_format` names `"zemax_bin"` for a
  file that starts with the identifier, `"tm25"` for one that starts
  `TM25`, None otherwise; `read_rayfile` with no format, and the
  `led_package` flow listing a package, go by it, not by the extension.
- **Read:** millimetres (dimension units 4), records of flux only (ray
  format 0: x y z, l m n, flux), flux in watts (flux type 0) or lumens (1),
  kept in that unit. The description is the name; the single wavelength
  and the source flux are in `Rayfile.header`; there is no spectrum.
- **Refused, naming the field:** other dimension units, another ray format
  (records with a wavelength), another flux type, a location, rotation or
  scale other than the identity, and a file that is not exactly the header
  and the records.
- **Read, then checked, not refused** (`KD16`). `Rayfile.flux_check`
  compares the rays' sum with the header's ray-set flux, as for TM-25
  (`C-SOURCE-04`).
- **In the library** such a file is kept as the TM-25 `write_tm25` writes,
  its rays unchanged, its record naming the format it was read as
  (`read_as`).
- **Written alike.** `write_zemax_bin` writes the layout read, and the
  refused fields, so the shipped tests use synthetic files only.

**Invariants.** A file written in the layout read reads back with the same
rays, in the same unit.

**Units and frames.** mm, unit directions, the flux in the file's unit
(`C-SOURCE-05`).

**If the assumption is violated.** Loud: a field not read is refused by
name. A ray-set flux that disagrees with the rays is silent in the read
and loud in `flux_check`; a maker's header may give a relative flux (1.0),
the absolute flux then coming from the datasheet.

**What it does not say.** What units other than millimetres, a ray format
with wavelengths, or a transform would mean: refused until a maker's file
shows one. Whether the rays are physically right: the person's check
(`KD16`).

**Checked by.**
- **Synthetic files:** the layout written and read back ray for ray, in
  watts and in lumens; a disagreeing header reported; each refused field
  refused by name; a file one float short refused; a synthetic Zemax
  package brought into a library and kept as TM-25.
- **Makers' files (witness):** every Zemax binary file under
  `RAY_TRACING_SHAPELY_RAYFILES` is read with its flux check made, or
  refused by a field it names. Skipped where no folder is set.
