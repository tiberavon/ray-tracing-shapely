---
id: C-BRIDGE-24
title: A span's declared scatter reaches its 3D face as declared (a lambertian, Harvey-Shack or tabulated BSDF with its scatter fraction); a solid none of whose spans transmits or reflects is refused with the fix named, and a solid's absorbing faces are listed in its build report
parties:
  provides: 'optiland_scene_bridge (ray_tracing_shapely_optiland.span_scatter: apply_span_scatter, check_transmitting, build_report; RevolvedProfileSolid and ExtrudedPolygonSolid: scatter, build_report, base_dir)'
  relies:   a profile of schema 1.6 (C-PROFILE-01's `scatter` and `unset_mechanisms`), written from the 2D finishes (C-MFG-17)
binds: optiland_scene_bridge (ray_tracing_shapely_optiland/span_scatter.py, revolve.py, scene_bridge.py)
port: P-PROFILE
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_span_scatter.py::test_c_bridge_24_a_lambertian_span_scatters_its_fraction; src-python/ray_tracing_shapely_optiland/tests/test_span_scatter.py::test_c_bridge_24_a_lambertian_lobe_is_cos_theta; src-python/ray_tracing_shapely_optiland/tests/test_span_scatter.py::test_c_bridge_24_the_2d_finish_reaches_the_3d_face; src-python/ray_tracing_shapely_optiland/tests/test_span_scatter.py::test_c_bridge_24_refusals; src-python/ray_tracing_shapely_optiland/tests/test_span_scatter.py::test_c_bridge_24_a_tabulated_span_reads_its_table_from_the_profile_folder; src-python/ray_tracing_shapely_optiland/tests/test_revolve.py::test_flat_faces_and_steps_become_discs_and_annuli
witness: src-python/ray_tracing_shapely_optiland/tests/test_span_scatter.py::test_c_bridge_24_a_lambertian_span_scatters_its_fraction
tracked_by: null
conflicts_with: null
refines: null
rationale: null
since: 0.5
---

# C-BRIDGE-24 — A span's scatter reaches its face; a solid that would absorb everything is refused

**Assumptions.** A profile of schema 1.6, whose spans may carry `scatter`
(`C-PROFILE-01`); the solid's interior material, whose index a Harvey lobe's
scatter needs; for a tabulated BSDF, its table (theta_i, theta_s, bsdf, a full
grid) found from the profile's folder (`base_dir`).

**Guarantees.**
- **The face scatters as declared.** A `lambertian` span's face gets
  Optiland's `LambertianBSDF` (reflectance 1, the declared transmissive
  fraction) and `scatter_fraction` = `fraction`: that share of the rays that
  meet it leave in a cosine lobe (within θ of the normal, sin²θ of them), the
  rest refract and reflect as from a polished face. A `harvey` span gets the
  Harvey-Shack lobe and scatter fraction `harvey_face` derives from the
  roughness at the solid's index. A `tabulated` span gets `TabulatedBSDF` on
  its table. What was set is the solid's `scatter`, by label.
- **The same as setting it by hand.** A part whose scatter is declared in the
  profile traces the same rays as the same part with the same BSDFs set on its
  faces after building it (the notebook `41_frosted_tip`).
- **No solid that absorbs everything.** A profile none of whose spans has a
  mechanism (how a glass exported without its mechanisms reads) would build
  as faces that swallow every ray at the first hit. Both solids refuse it,
  naming the three fixes: declare the mechanisms in 2D, set them in the
  profile, or `stray_3d.bare_glass`. A single span with no mechanism still
  builds as an absorbing face, as declared, and the solid's `build_report`
  lists it beside the scattering faces.

**If the assumption is violated.** Loud: a model not among `lambertian`,
`harvey`, `tabulated`; a scatter on a span with no mechanism (an absorbing
face cannot scatter); a fraction outside [0, 1]; a table that is not a full
grid (Optiland's reader); a solid with no transmitting span.

**Checked by.** `test_span_scatter.py`: the scattered share against
`scatter_fraction` (binomial, 4σ), the cosine lobe (sin²θ within 30°, 45° and
60°, mean cos θ 2/3), the 2D finish reaching the face, the table's path, and
the refusals.
