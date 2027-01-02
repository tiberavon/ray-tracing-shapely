---
id: C-SOURCE-07
title: An LED library is a folder the user chooses, one folder per LED under a random key with its processed files and its whole entry, a database at the top made again from those folders; a package enters it only through a flow that checks each answer an agent gives, and nothing of a maker's is written elsewhere or fetched
parties:
  provides: 'nonimaging_design (optical_elements.sources.led_library: LedLibrary, GUIDE; optical_elements.sources.led_package_flow: LedPackageFlow, the flow kind led_package); agentic_layer (analysis.led_library_tools: led_guide, led_find, led_entry, led_confirm); blocks (find_led, open_led)'
  relies:   the user who keeps makers' LEDs, the agent that brings a package in, and whoever opens an LED's rays
port: P-LED-LIBRARY
viewpoint: structural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_a_package_is_brought_in_under_a_key; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_the_database_finds_opens_confirms_and_rebuilds; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_the_same_package_twice_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_wrong_answers_are_refused_with_what_would_do; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_the_roles_are_guessed_from_the_names; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_the_tools_read_the_library_and_the_guide; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_the_flow_kind_is_registered_and_the_tools_can_be_added; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_the_blocks_find_an_led_and_open_its_rays; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_led_library.py::test_a_large_file_is_kept_as_a_subset_and_a_git_folder_is_a_library
witness: null
tracked_by: null
conflicts_with: null
refines: C-SOURCE-04
rationale: KD16
since: 0.7
---

# C-SOURCE-07 — The LED library and the flow into it

**Assumptions.** The user downloads a maker's package and unzips it into a
folder; the library never unzips. An agent reads the package (its file
names, its information sheet, its terms) and answers the flow's questions;
what needs reading is the agent's, what can be checked is the flow's.

**Guarantees.**
- **The folder.** `LedLibrary.open(top)` makes a library in an empty or
  absent folder (its parent existing) and refuses a folder holding other
  things; a folder holding only a git clone's files (names starting with a
  dot, `README.md`, `LICENSE`) is empty to it. Under it: `leds.sqlite`, and one folder per LED named by an
  8-character key drawn at random from digits and capitals without 0, 1
  and O. In that folder: each ray file processed (`rays_<count>.TM25RAY`:
  read, written in `write_tm25`'s layout, its rays and unit unchanged, read
  back ray for ray or the entry refused; or, asked for, a larger file's
  random subset, below), the spectrum as two columns
  (`spectrum.csv`), the CAD's STEP as given (`package.step`), and
  `source.json`, the whole entry.
- **Made again.** A library whose `leds.sqlite` is missing is rebuilt from
  the folders' `source.json`; the entries and their trust come back.
- **The flow** (`led_package`): library, package, files, stated, terms,
  process, in that order; each answer checked, a refusal saying what would
  be accepted.
  - **package:** a folder (or one ray file), every file listed with its
    size, SHA-256 and what `read_rayfile` makes of it; an archive refused.
  - **files:** every file given a role (rays, spectrum, cad, information,
    terms, other); a ray file the reader cannot read, or whose count is
    not the file's, refused; no ray file, two spectra, two files of one
    count, a spectrum that is not two columns of numbers: refused. The
    default is the flow's guess, for the agent to check.
  - **stated:** maker and part required; every fact given with where it
    was read; a focus of three numbers (mm, the rays' frame); a flux in W
    or lm. Kept as stated by the maker, never used in place of the rays.
  - **terms:** their text and their file, or a reason there are none.
  - **process:** ray counts the package has; a package whose chosen ray
    files are all in the library already (by SHA-256) refused, naming its
    key. With `subset` n (a whole number above 0, else refused), a file of
    more rays is kept as n of them drawn without replacement (seed
    `SUBSET_SEED`), its flux scaled so they carry the file's, rounded to
    float32; the record keeps the file's count (`ray_count`), the subset's
    (`kept_rays`, the count `rays` and `find` use) and the seed.
- **The checks** recorded in the entry, for a person to confirm: each ray
  file's flux against its header; the rays' flux against the stated flux
  (within 2 %, same unit, else "not compared"); the apparent source
  (`C-SOURCE-06`) against the stated focus (within 0.05 mm along z and
  across); the apparent diameter, one count against another (within 2 %).
- **Trust** (`KD16`): an entry is `read`; `confirm` (the tool
  `led_confirm`) makes it `confirmed`, with who, the date and a note.
- **Using it.** `find` (`led_find`, the block `find_led`) filters by
  text, trust, unit and ranges of the apparent diameter, the half-flux
  angle and the flux; `rays` (the block `open_led`) opens an LED's
  processed file of a given count, the smallest by default, and refuses a
  count it does not have, naming those it has.
- **Terms** (D7): nothing is fetched from a maker; nothing is written
  outside the top folder; the database holds facts, the rays are in the
  user's processed files; a maker's terms are kept in the entry.

**Invariants.** Each entry's folder holds exactly the files its entry
names as kept, and `source.json` equals its row.

**Units and frames.** The rays' frame and unit as the maker's file gives
them (`C-SOURCE-04`, `C-SOURCE-05`); mm; dates ISO.

**If the assumption is violated.** An archive, a wrong role, a count that
is not the file's, a fact without its source: refused at the question. A
processing failure: the flow goes back to `process` with the reason, and
the partial folder is removed.

**What it does not say.** That the agent read the sheet right: the checks
compare what it stated with the rays, and a person confirms. Files over
`MAX_PROCESS_RAYS` (5 M) are not processed by default, and processing
runs in the flow's own step, not as a job (the largest makers' files, 20 M
rays, are about 560 MB). Only TM-25 ray files are read.

**Checked by.**
- A synthetic package laid out as a maker's (two counts in lumens, a
  spectrum, the CAD in three formats, an information sheet, terms) brought
  in: the folder, the rays read back, the entry, every check agreeing.
- The database finds, opens, confirms, and is rebuilt from the folders.
- The same package twice refused; each wrong answer refused with its
  reason; the tools and the blocks over the library.
