---
id: C-SOURCE-08
title: A rayfile is placed by its apparent source, its height on the axis or the source itself, not by the origin its measurement used; the same placement reaches the 2D section, the 3D source and the LED a design on the light is traced with
parties:
  provides: 'nonimaging_design (optical_elements.sources.source_description: PLACEMENTS, placement_shift; optical_elements.sources.source_spec: rayfile_source_spec(place=...), rayfile_origin, slice_axis, spec_slice); optiland_scene_bridge (rayfile_led: RayfileLed; light_blocks: the block rayfile_led)'
  relies:   whoever puts an optic's focus on a maker's LED, in 2D, in 3D or on the light
port: P-RAYFILE
viewpoint: geometric
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_a_source_is_placed_by_its_apparent_source; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_the_2d_section_of_a_placed_source_is_folded_about_the_optic_s_axis; src-python/ray_tracing_shapely_optiland/tests/test_rayfile_led.py::test_a_lifted_chip_placed_by_its_apparent_height_is_the_chip_at_the_origin; src-python/ray_tracing_shapely_optiland/tests/test_rayfile_led.py::test_placed_by_its_apparent_source_a_chip_off_the_axis_is_moved_onto_it; src-python/ray_tracing_shapely_optiland/tests/test_rayfile_led.py::test_the_spec_placed_alike_puts_the_records_where_the_led_does; src-python/ray_tracing_shapely_optiland/tests/test_rayfile_led.py::test_through_the_blocks_a_chip_s_file_traces_the_lambertian_shares; src-python/ray_tracing_shapely_optiland/tests/test_rayfile_led.py::test_what_cannot_be_an_led_is_refused; src-python/ray_tracing_shapely_optiland/tests/test_rayfile_led.py::test_a_search_s_json_names_a_rayfile_as_its_led
witness: null
tracked_by: null
conflicts_with: null
refines: C-SOURCE-06
rationale: KD5
since: 0.7
---

# C-SOURCE-08 — A rayfile placed by its apparent source

**Assumptions.** A maker's rayfile gives rays in a frame whose origin is the
measurement's (the board, the window, the chip), its z the LED's axis. The
apparent source (`C-SOURCE-06`) is where the light an optic above receives
seems to come from.

**Guarantees.**
- **Three placements** (`PLACEMENTS`): `origin` puts the file's origin at
  the place given; `apparent_height` puts the point (0, 0, h) of the file's
  frame there, h the apparent height, so a chip off its package's axis stays
  off it as the LED is mounted; `apparent_source` puts the apparent
  source's centre (x, y, h) there, the chip moved onto the axis.
  `placement_shift` gives that point.
- **The spec.** `rayfile_source_spec(..., place=...)` writes the file's
  origin as `position`, the place given less the shift along the file's
  axes (x along `e_out`, y along `e_in`, z along `n`: `rayfile_origin`),
  and records `placed` (`by`, `at`, `shift_mm`). Validation refuses a
  `position` that is not that origin (to 10⁻⁹ mm), and a placement by
  `origin` recorded as `placed`.
- **3D.** The 3D source is built from `position` as before
  (`rayfile_frame`): the apparent point lands on `at` exactly.
- **2D.** The section is folded about the axis the source is placed on
  (`slice_axis`, `spec_slice`): the file's own axis, or, placed by the
  apparent source, the file's line through the source's centre. Every slice
  taken from a spec goes through it (the 2D source, the spec's slice
  record, the slice comparison's jobs).
- **On the light.** `RayfileLed` (the block `rayfile_led`) is the LED a
  design on the light is traced with (the role of `DomedChip`): the file's
  rays placed the same way about the origin along +b, the file's z along +b,
  its x out of the plane, its y along −a, the records where the spec placed
  alike puts them (to 10⁻⁹ mm). `rays(count, seed)` draws records without
  repeats while the file has enough, each keeping its share of the flux,
  the set carrying 1 W. No part is added: the package is in the rays. Its
  étendue is a Lambertian disc's of the apparent diameter, π·π(D/2)².
- **In a search.** A search's JSON names a rayfile as its LED
  (`nonimaging_on_light.source_from`: `{"rayfile", "place", "sha256"}`),
  so a stored sweep of searches runs on a maker's rays; a file whose
  SHA-256 is not the one named, or another key, is refused.

**Invariants.** A file raised by a height along its axis, placed by its
apparent height, gives the rays of the file before it was raised placed by
its origin, to the precision of the apparent height (0.01 mm).

**Units and frames.** mm; the scene frame (a, b, c); the file's frame as
`C-SOURCE-02`.

**If the assumption is violated.** An unknown placement, or a spec whose
position does not follow from its `placed`: refused, named. A rayfile
given to the block that was not read from a file: refused.

**What it does not say.** That the apparent source is where the maker's
optic designer would put the focus for every optic: it is the 90 % disc's
narrowest plane (`C-SOURCE-06`); a design may prefer another point, and
`origin` with a position of its own remains.

**Checked by.**
- A chip raised 0.8 mm and moved 0.3 mm off its file's axis: the spec's
  origin, its record and the refusals.
- The 2D section of a source placed by its apparent source, centred on the
  axis.
- The raised chip by its apparent height against the chip by its origin;
  an off-axis chip moved onto the axis; the spec and the LED putting the
  records in the same place; a bare chip's file through the blocks giving
  the Lambertian shares and its étendue.
