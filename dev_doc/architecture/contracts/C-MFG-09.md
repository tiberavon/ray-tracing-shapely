---
id: C-MFG-09
title: A stray-light scan classifies every path to the target as design or stray against the element's design paths, and its paths add up to a plain trace's flux
parties:
  provides: manufacturability (analysis.stray.stray_scan, critical_illuminated, mitigate, add_lip; BasePrism.design_paths; the glass finishes; ray_tracing_shapely_optiland.stray_3d)
  relies:   the designer and the moulder deciding where stray light comes from and what removes it, the FLANGE_TIR rule
binds: manufacturability (analysis/stray.py, rules.py), core (glass finishes, hit records), ray_tracing_shapely_optiland (stray_3d.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_a_scan_closes_and_names_the_ghost; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_without_partial_reflection_the_design_carries_it_all; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_design_paths_and_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_the_finishes; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_an_edge_hit_is_recorded_with_the_records_only; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_the_flange_tir_path_is_found_and_ranked; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_flange_tir_rule; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_black_paint_removes_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_add_lip_refusals; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_critical_and_illuminated_faces; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_an_ar_coating_with_its_gain_and_cost; src-python/ray_tracing_shapely_optiland/tests/test_stray_3d.py::test_the_paths_add_up_to_the_detected_flux; src-python/ray_tracing_shapely_optiland/tests/test_stray_3d.py::test_the_design_paths_carry_the_most; src-python/ray_tracing_shapely_optiland/tests/test_stray_3d.py::test_the_lip_front_carries_design_light; src-python/ray_tracing_shapely_optiland/tests/test_stray_3d.py::test_no_design_is_refused
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_stray.py::test_without_partial_reflection_the_design_carries_it_all
tracked_by: null
conflicts_with: null
refines: null
rationale: KD1
since: 0.4
---

# C-MFG-09 — every path to the target is design or stray, and none is lost

**Assumptions.** A scene with one designed element that declares its design
paths (`BasePrism.design_paths`: a singlet's S1 then S2, a TIR collimator's
12b then 12a and 22b, TIR at 22c, then 22a), or the design paths given; a
target segment the light crosses. A ray's events are read from its lineage:
the object and face (functional label) its parent hit, recorded with the
hit records (`Ray.hit_edge_index`), and the kind of the child
(`refract`, `reflect`, `tir`, `scatter`).

**Guarantees.**
- **Closed.** The paths' flux adds up to what a plain trace of the same scene
  (no hit records, the same seed and brightness floor) puts across the
  target, to rounding. With no partial reflection, a singlet's light on the
  target is all design light and equals that plain trace's efficiency.
- **Classified.** A path whose events are a design path is design light;
  otherwise its order (Schaub §3.2.1) is its events outside the closest
  design path, and a path of order 0 that is not one is direct. The ghost of
  a singlet (S2 reflect, S1 reflect) is a second-order path.
- **Found and removed.** A TIR collimator given a lip on 22a has a
  first-order stray path, TIR at the lip's outer side, ranked first among
  the stray paths; `FLANGE_TIR` flags it; black paint on the lip's sides
  removes it (`mitigate`), and the scene's finishes are restored.
- **Finishes.** An AR face reflects a quarter of the Fresnel share (Schaub's
  96 % to 99 %); a black face absorbs; a ground face scatters, Lambertian,
  into a fan. An AR coating's report gives its power gain, the stray change
  and its cost (Mäkinen eq. 8.9).
- **In 3D,** Optiland's recorded events are read into face sequences the
  same way (`stray_paths_3d`), and add up to the detected flux.

**Not covered.** A 3D event has no kind (the log names the face, not what
happened there), and Optiland splits no ray at a Fresnel interface unless
asked, so a 3D scan has no ghosts. The 2D lip's TIR path is not met in 3D
by a point source on or near the axis: why is not checked. A ground face's
split between the two sides is an assumed diffuser's, not a measured BSDF.
Rays dimmer than the brightness floor (10^-8 by default) are not traced.

**Checked by.** `test_manufacturing_stray.py`, `test_stray_3d.py`.
