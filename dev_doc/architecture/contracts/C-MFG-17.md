---
id: C-MFG-17
title: A rough face's Harvey scatter and a glass's bulk haze are traced in the 2D scene; the light a face or a segment scatters leaves as deterministic fans, and the rays made at the event carry what arrived
parties:
  provides: manufacturability (optical_elements.manufacturing.finishes)
  relies:   core_scene_objects (a Glass calls the finish object in its edge_finishes and its bulk_scatter), a stray scan (analysis.stray, the events scatter and haze in a path)
binds: manufacturability (finishes.py); core_scene_objects (glass.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_finishes.py::test_the_harvey_fan; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_finishes.py::test_c_mfg_17_a_harvey_face_scatters_its_tis_and_loses_nothing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_finishes.py::test_c_mfg_17_haze_takes_exp_minus_mu_l_and_loses_nothing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_finishes.py::test_a_scan_with_both_closes_and_names_them; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_finishes.py::test_a_lambertian_face_scatters_its_fraction_as_cos_theta_and_loses_nothing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_finishes.py::test_a_tabulated_face_follows_its_table
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_finishes.py::test_c_mfg_17_a_harvey_face_scatters_its_tis_and_loses_nothing
tracked_by: null
conflicts_with: null
refines: C-MFG-13
rationale: KD1
since: 0.4
---

# C-MFG-17 — Harvey faces and bulk haze, traced

**Assumptions.** A `Glass` of the 2D scene (or a prism, through
`set_finish`) whose edge carries a `HarveyFinish` (RMS roughness σ, roll-off
l, slope s ≤ 0) or whose body carries a `BulkHaze` (haze H measured at the
thickness t0, 3.2 mm by default [assumed]). Brightness is above the scene's
threshold.

**Guarantees.**
- **The fan.** `HarveyFinish.cells(β0)` gives cells of the direction cosine
  β along the face, finer near the specular β0 (edges at β0 ± l 2^k); their
  weights are the Harvey shape's integral (Schaub eq. 3.24) and sum to one;
  the heaviest is the specular cell; at β0 = 0 the fan is symmetric.
- **How much a face scatters.** At normal incidence the transmitted TIS is
  Schaub's eq. 3.28, the one C-MFG-13 checks; the reflected one is
  [4π n σ / λ]²; past the critical angle nothing is transmitted (the
  angular forms are Rayleigh-Rice's smooth-surface result [assumed]).
- **A face loses nothing.** The specular transmitted ray keeps 1 - TIS of
  the polished face's share; the fans (event `scatter`) carry the TIS; with
  partial reflection the reflected branch scatters too, and the rays the face
  makes carry the light that arrived, to 1e-12.
- **A segment loses nothing.** A segment of length L ending on the glass's
  boundary from inside keeps exp(-μ L), μ = -ln(1 - H) / t0; the rest leaves
  its midpoint as an even fan of `rays` rays (event `haze`), and together
  they carry what arrived, to 1e-12.
- **Named in a path.** A `stray_scan` of a scene with both closes, and its
  paths carry the events `scatter` and `haze`.
- **Repeatable.** No random numbers: a trace repeats.

**Not covered.** The 2D fan's angular share is the shape on the plane's
cut, not a 3D BSDF's normalisation (the TIS gives its power); light dropped
below the scene's threshold is not tallied (the simulator does not count
truncation); haze is Lambertian in the volume, Schaub's "gross
simplification"; contamination scatter; the 3D bridge's faces.

**A diffusing face** (`LambertianFinish`): `fraction` of the light that meets
the face leaves as a fan, `transmissive_fraction` of it on the far side, each
side's rays at equal angles carrying the integral of cos θ over their cell;
the rest refracts and reflects as from a polished face, so nothing is lost.
**A measured face** (`TabulatedFinish`): the same, each cell's share the
integral of the table's bsdf(θi, |θ|) cos θ over it [assumed: the section
cuts an azimuthally symmetric lobe; the 2D fan takes its shape from the table
and its power from `fraction`]. Each finish object names what the 3D bridge
builds for it (`profile_scatter`, a span's `scatter`, `C-BRIDGE-24`).

**Checked by.** `test_manufacturing_finishes.py`.
