---
id: C-SOURCE-06
title: A rayfile is described by the source its forward light seems to come from (its height, its 90 % disc, its offset from the axis), the angle holding half its flux, and what the file says of itself, whatever surface its rays start on; a synthetic LED gives the rays a chip bare or under a half-ball dome sends out
parties:
  provides: 'nonimaging_design (optical_elements.sources.source_description: describe, SourceDescription, disc_at; optical_elements.sources.led_package: LedPackage)'
  relies:   whoever places a measured LED, compares a maker's stated focus with the rays, or needs a synthetic LED in place of a maker's file
port: P-RAYFILE
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_a_bare_chip_reads_its_90_percent_disc_at_its_plane_and_45_degrees; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_where_the_rays_start_does_not_change_the_apparent_source; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_a_moved_chip_s_apparent_source_moves_with_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_a_point_like_chip_under_a_dome_loses_the_normal_incidence_reflection; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_a_dome_magnifies_the_chip_and_its_offset_by_its_index; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_a_file_s_unit_check_and_stated_focus_are_reported; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_what_cannot_be_described_or_built_is_refused
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_source_description.py::test_the_makers_files_on_this_machine_are_described
tracked_by: null
conflicts_with: null
refines: C-SOURCE-04
rationale: KD16
since: 0.7
---

# C-SOURCE-06 — What a rayfile's light is, and a synthetic LED

**Assumptions.** The file's z is the LED's axis, its light going to +z. A
ray is a line: where the measurement started it along that line says
nothing of the source.

**Guarantees.**
- **The apparent source.** The rays with a positive z direction, followed
  along their lines, cross each plane z = h in a disc holding 90 % of their
  flux (`quantile`), centred on their flux-weighted median. The plane
  where that disc is smallest is reported: its height, its diameter, its
  centre's offset from the axis. Moving the rays' start points along their
  own lines does not move it.
- **The angle.** `half_flux_deg`: the angle from +z within which half the
  flux leaves, all rays counted.
- **What the file says.** The flux and its unit, the flux check
  (`C-SOURCE-04`), the span of the start points along z, the share of the
  flux leaving forward.
- **Against a stated focus.** Given the maker's stated focus, the distance
  of the apparent source from it, along z and across: reported, not
  reconciled (`KD16`).
- **A synthetic LED** (`LedPackage`): a square Lambertian chip at z = 0,
  bare (rays on the chip, in air) or under a half-ball dome of radius R and
  index n centred on the axis there (each ray refracted out of the sphere,
  its flux times the unpolarised Fresnel transmittance; what the sphere
  reflects or totally reflects dropped, as by an absorbing base). The chip
  may sit off the axis. `to_rayfile` gives a `Rayfile` in W or lm.

**Invariants.** A bare chip of side s reads s times 1.11501 (the disc
covering 90 % of a square), at its plane, and 45° for half the flux. Under
a dome, a chip reads its image: magnified by n, at the same plane, its
offset magnified alike.

**Units and frames.** mm and degrees in the file's frame; the flux in the
file's unit.

**If the assumption is violated.** No ray forward: refused. A quantile
outside (0, 1): refused. A dome that does not cover the chip, a base that
reflects, a chip of no size, a unit other than W or lm: refused by
`LedPackage`.

**What it does not say.** The apparent source is the smallest 90 % disc,
not a chip's edges: a source whose light comes from several places (a
multi-die package) reads one disc about all of them. The dome's light
sent back to the chip is dropped here; the bridge's 3D trace of the domed
chip follows it.

**Checked by.**
- A bare chip against the exact 90 % disc and 45°; the same rays started
  up to 3 mm along their lines; the chip moved, and its source with it.
- Under a dome: a point-like chip transmits 1 − ((n − 1)/(n + 1))², to
  2e-4; a 1 mm chip under a 3 mm dome reads n times the bare disc, to 1 %,
  and an offset chip n times its offset.
- A file in lumens read back: its unit, check and stated focus reported.
- Makers' files (witness): each readable file is described, most of its
  light forward. On the owner's OSRAM file the apparent source is
  0.016 mm above the stated virtual focus and 0.010 mm across from it,
  1.65 mm across, half its flux within 41.6°.
