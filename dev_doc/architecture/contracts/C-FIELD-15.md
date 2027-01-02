---
id: C-FIELD-15
title: The vector flux and density measured from 3D rays on ring cells about an axis are each cell's exact average of the rays' field, with a standard error from independent groups; a map is resolved by a stated rule, a fixed set of rays refuses a finer one, and a traced chain's field carries the light delivered to its target
parties:
  provides: analysis_field (analysis.measured_field_3d); optiland_scene_bridge (setup_trace.segments_3d; nonimaging_on_light.field_job, FieldSweepSpec, chain_parts)
  relies:   C-FIELD-05's disk_vector_flux (the check); C-ECON-01's delivered (delivered_3d); C-FLOW-03's sweep
binds: analysis_field (analysis/measured_field_3d.py); optiland_scene_bridge (ray_tracing_shapely_optiland/setup_trace.py, ray_tracing_shapely_optiland/nonimaging_on_light.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_measured_field_3d.py::test_c_field_15_segments_by_hand_are_cut_at_every_plane_and_cylinder; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_measured_field_3d.py::test_c_field_15_a_lambertian_disc_is_its_exact_field; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_measured_field_3d.py::test_c_field_15_a_fixed_set_refuses_a_finer_grid_and_names_what_it_resolves; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_measured_field_3d.py::test_c_field_15_what_cannot_be_measured_is_refused; src-python/ray_tracing_shapely_optiland/tests/test_nonimaging_on_light.py::test_c_field_15_a_chains_field_carries_the_light_to_its_target
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_measured_field_3d.py::test_c_field_15_a_lambertian_disc_is_its_exact_field
tracked_by: null
conflicts_with: null
refines: C-FIELD-04
rationale: KD5
since: 0.7
---

# C-FIELD-15 — The field measured in 3D, with its error and its rays

**Assumptions.** Straight pieces of rays (start, end, power), the axis of
revolution the third coordinate; ring cells with increasing edges, radii from
0. Groups of rays drawn independently.

**Guarantees.**
- Each piece is cut exactly at every plane and cylinder of the grid; a cell
  holds Σ P Δρ, Σ P Δz and Σ P ℓ over its pieces, so J_ρ, J_z and u are the
  exact cell averages of the rays' field (to round-off, against a brute-force
  sum).
- A Lambertian disc's rays give `disk_vector_flux` × L*, averaged over each
  cell, within 3 standard errors in 95 % of the cells carrying 90 % of the
  light; the flux through a plane is the power the rays carry across it.
- A map is resolved when the relative error of |J| is under the tolerance
  (2 %) in every cell of the smallest set carrying the cover (90 %) of the
  light; `resolve_rz` adds groups until it is, or says the budget ended.
- A fixed set of rays refuses a finer grid, naming the merged cells it does
  resolve (`finest_supported`).
- A traced chain's pieces (`segments_3d`) include those inside the parts, and
  the light that left is carried to the target's plane: the flux of J through
  a thin last row is the light `delivered_3d` counts there.

**Invariants.** A grid without two increasing edges each way, or with a
negative radius; a radius not on the grid; a plane outside it; fewer than
two groups to resolve: `FieldResolutionError`.

**Not covered.** ∇·J from neighbouring cells holds where J is smooth over
three cells, not at a source's edge or an interface. The field is averaged
around the axis: a design that is not revolved is not described.

**Checked by.** `test_measured_field_3d.py`, `test_nonimaging_on_light.py`.
