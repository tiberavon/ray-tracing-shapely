---
id: C-ET2D-03
title: A sheet whose rays and curve lie in one plane, placed anywhere in 3D, carries the 2D étendue of that plane's optic
parties:
  provides: analysis_field (analysis.etendue_2d)
  relies:   the 3D-to-2D limit of every 3D design, against the 2D library's étendue
binds: analysis_field (etendue_2d.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_2d.py::test_two_edge_points_are_the_strings_signed_and_moved_rigidly
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_etendue_2d.py::test_two_edge_points_are_the_strings_signed_and_moved_rigidly
tracked_by: null
conflicts_with: null
refines: C-ET2D-02
rationale: KD5
since: 0.4
---

# C-ET2D-03 — In one plane, the sheet's étendue is the 2D étendue

**Assumptions.** A sheet whose rays and curve lie in one plane (Chaves
Fig. 18.14): a 2D configuration, placed in 3D by any rotation and shift.

**Guarantees.**
- Its étendue is the same wherever the plane is put, to rounding, and its
  size is the 2D étendue of the same configuration
  (`etendue_strings`, `C-ETENDUE-01`).

**Not covered.** That a traced 3D optic conserves its sheets: a trace's
accuracy is its own; the sheet-étendue notebook shows it on a traced lens
(conserved to a few parts in 10⁵ with 161 rays a family).

**Checked by.** `test_etendue_2d.py`.
