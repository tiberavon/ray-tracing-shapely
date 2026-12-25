---
id: C-IMG-05
title: A lens drawn in the 2D scene traces its meridional rays as Optiland does, to 10 nm, and names every face it lays flat and every glass it cuts
parties:
  provides: imaging_algebra, imaging_measures (optical_elements.imaging.section.LensSection; ray_tracing_shapely_optiland.lens_section: section_of, compare_section)
  relies:   core_simulator (refraction at merged coincident faces); core_scene_objects (SingletLens, Blocker); Optiland's real-ray trace
binds: imaging_algebra, imaging_measures (optical_elements/imaging/section.py, ray_tracing_shapely_optiland/lens_section.py)
port: P-LENS-SECTION
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_section.py::test_a_cemented_doublet_traces_alike_in_2d_and_in_optiland; src-python/ray_tracing_shapely_optiland/tests/test_lens_section.py::test_a_face_all_but_flat_is_laid_flat_and_still_agrees; src-python/ray_tracing_shapely_optiland/tests/test_lens_section.py::test_an_element_cut_below_its_rays_is_named_and_does_not_agree; src-python/ray_tracing_shapely_optiland/tests/test_lens_section.py::test_a_conic_singlet_agrees_with_optiland
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_section.py::test_a_cemented_doublet_is_two_singlets_sharing_a_face_behind_two_blockers; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_section.py::test_fitted_lowers_two_glasses_whose_air_space_closes
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.6
---

# C-IMG-05 — The 2D section traces as Optiland does

**Assumptions.** A sequential prescription of spheres and planes. Optiland
traces it with no edges: a ray may pass an element above the height where
its faces cross, or through two glasses whose air space has closed. The 2D
scene is made of solids.

**Guarantees.**
- Each glass is one `SingletLens`; a cemented face is two singlets sharing
  it, merged by the simulator. The stop is two blockers in front of the
  stop surface.
- Semi-diameters come from Optiland's real rays over the field, with its
  vignetting.
- The same meridional rays reach the image plane in both within
  `TOLERANCE_MM` = 10⁻⁵ mm (10 nm). Where every face is drawn as it is, they
  agree to about 10⁻¹² mm.
- A face whose sag at the rim is under `FLAT_SAG_MM` = 10⁻⁶ mm is laid flat
  and named (`flattened`). It moves the image by a few 10⁻⁶ mm.
- A glass cut to a positive edge is named (`clipped`). A ray stopped in one
  trace only makes the comparison disagree. It is never dropped.
- A conic or aspheric face and a mirror are drawn and traced as Optiland traces them (`C-IMG-19` covers the mirrors, holes and obscured light).

**Not covered.** Skew rays (the 3D comparison of a profile is `C-BRIDGE-14`'s); the 2D scene's partial reflections (the trace
follows the refracted ray, as a sequential trace does).

**Checked by.** `test_lens_section.py`, `test_imaging_section.py`.
