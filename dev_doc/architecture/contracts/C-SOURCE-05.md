---
id: C-SOURCE-05
title: A rayfile's flux keeps its unit, watts or lumens, through the light at a plane, and is converted to watts only where it is traced, by the spectrum it is traced with; a comparison across units is refused
parties:
  provides: 'nonimaging_design (optical_elements.sources.rayfile: Rayfile.flux_unit; analysis.plane_light: PlaneLight.unit, Description.unit); optiland_scene_bridge (sources: RayfileSource)'
  relies:   whoever reports a rayfile's light, or traces it
port: P-RAYFILE
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_rayfile_layouts.py::test_a_file_in_lumens_is_read_in_lumens; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_plane_light.py::test_a_rayfile_s_unit_is_kept_and_a_mixed_comparison_refused; src-python/ray_tracing_shapely_optiland/tests/test_rayfile_source.py::test_a_file_in_lumens_traces_in_watts_by_its_spectrum
witness: null
tracked_by: null
conflicts_with: null
refines: C-SOURCE-02
rationale: KD5
since: 0.7
---

# C-SOURCE-05 — Lumens stay lumens until they are traced

**Assumptions.** A maker's file may give its flux in lumens (`C-SOURCE-04`).
Lumens become watts only with the light's spectrum and `V(λ)`, and the
core holds no `V(λ)` table (`KW-EYE-01`).

**Guarantees.**
- **Kept.** `read_rayfile` returns the flux in the file's unit,
  `Rayfile.flux_unit` "W" or "lm"; nothing in the core converts it.
- **Carried.** `PlaneLight.from_rayfile` gives the light the file's unit
  (`PlaneLight.unit`), kept by `carried` and `within`, and
  `describe` reports it (`Description.unit`). Light made from bare rays
  has no unit (None).
- **Refused across units.** `describe` given a source's power in one
  unit (`source_unit`) and light in another refuses: "convert one first".
- **Converted where traced.** `RayfileSource` traces in watts, as every
  Optiland source does: a file in lumens is converted by Optiland's
  `lumens_to_watts` with the spectrum the rays are drawn from (the
  file's, or `wavelength_um`), as a source specification in lumens is
  (`C-SOURCE-01`). `total_flux_lumens` keeps the lumens; a
  `total_flux` given is in watts. Each ray keeps its share.

**Invariants.** The rays' weights are unchanged by the conversion: the
births sum to the converted watts, in the file's proportions.

**Units and frames.** W or lm, as the file says; watts in a 3D trace.

**If the assumption is violated.** A unit that is neither W nor lm cannot
be read (`C-SOURCE-04`); a `RayfileSource` given one asks for
`total_flux` in W.

**What it does not say.** That Optiland's conversion is the maker's. On a
maker's red LED (187 lm, a 111-point spectrum) the conversion gives
0.9211 W, the file's header 0.9257 W: 0.5 % apart, the two `V(λ)` tables
and their sampling. The header's watts are reported beside it, not used.

**Checked by.**
- A file in lumens is read in lumens; its light at a plane stays in
  lumens, and a source in watts beside it is refused.
- Traced, it emits Optiland's `lumens_to_watts` of its lumens with its
  spectrum, the 1 : 3 weights kept.
