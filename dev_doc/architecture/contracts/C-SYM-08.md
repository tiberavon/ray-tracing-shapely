---
id: C-SYM-08
title: A p3 slice at p3 = 0 traces as the plain 2D scene, and an extruded mirror-only optic gives the same projected paths at every p3
parties:
  provides: analysis_field (p3_slices.slice_scene, p3_slices.sum_over_slices)
  relies:   whoever reads a slice as the 3D trace of an extruded optic at one momentum along the extrusion
binds: analysis_field (p3_slices.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_p3_slices.py::test_the_slice_at_zero_is_the_plain_trace; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_p3_slices.py::test_an_extruded_mirror_optic_has_the_same_paths_at_every_p3; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_p3_slices.py::test_the_apparent_ratio_is_read_through_get_ref_index_at
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_p3_slices.py::test_the_rr_lens_extruded_degrades_as_p3_squared
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-SYM-08 — A slice is the 2D scene at p₃ = 0, and changes nothing a mirror does

**Assumptions.** Every optic of the scene declares an extrusion
(`generators.Extrude`). A slice at p₃ is a copy of the scene. Each glass's
index is read, through `get_ref_index_at` and per wavelength, as
√(n² − p₃²)/√(1 − p₃²) relative to air (Chaves eq. 17.17, 17.22). The copy is
marked with its p₃, and the scene file keeps the mark, so the copies the
analyses trace are slices too.

**Guarantees.**
- **At p₃ = 0 a slice is the plain scene.** Its trace is the plain trace,
  segment by segment, and so is its detector's power.
- **A mirror-only optic is the same at every p₃.** Its projected paths are
  the 2D scene's, and its sum over slices is its 2D result, exactly.
- **The index is read per ray.** A Cauchy glass's apparent ratio is taken
  of its index at the ray's wavelength.

**What it does not promise.** Powers through a glass at p₃ ≠ 0. The slice's
p-polarised Fresnel reflectance is not the solid's (`KW-SYM-01`), and
`SliceSum` says so (`fresnel_exact`, `note`).

**If the assumption is violated.** A scene whose optics are not all extruded
is refused. A slice of a slice is refused, and so is |p₃| ≥ 1.

**Checked by.** `test_p3_slices.py`. Witness: the Example 9.1 RR lens
extruded. On the rays on route at p₃ = 0, Map A's in-section spread grows as
0.18 p₃² and the miss as about 1.7 p₃².
