---
id: C-MFG-22
title: A part's cooling beyond the plate (a box, a cylinder, a section by finite elements) agrees with the series
parties:
  provides: manufacturability (thermal.shape_factor, series_cooling, shape_cooling_band; thermal_fem.revolved_cooling, extruded_cooling, box_cooling, contact_length_mm, FemCooling.time)
  relies:   a cost that takes a thick part's cycle (cooling_time with a shape, cooling_fem)
binds: manufacturability (optical_elements/manufacturing/thermal.py, optical_elements/manufacturing/thermal_fem.py); blocks (blocks/moulding_cost.py: cooling_time, cooling_fem)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_a_box_with_two_open_sides_is_the_plate_and_the_plate_is_eq_8_2; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_the_long_cylinder_and_the_cube_follow_their_first_terms; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_the_shape_factor_is_the_temperatures_not_the_diffusivity; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_shapes_refused_say_why; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_the_finite_elements_agree_with_the_series; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_a_revolved_section_lies_at_positive_r; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_a_cube_s_criteria_agree_with_its_series; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_a_cylinder_s_share_weighs_by_radius_and_one_run_reads_any_target; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_the_contact_length_and_the_share_are_checked; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_a_thin_cap_meshes_without_flat_triangles_and_cools_behind_a_contact; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_blocks_moulding_cost.py::test_a_shape_s_cooling_and_the_finite_elements_are_their_functions
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_thermal_shapes.py::test_the_finite_elements_agree_with_the_series
tracked_by: null
conflicts_with: null
refines: C-MFG-02
rationale: KD5
since: 0.6
---

# C-MFG-22 — The cooling of a thick part

**Assumptions.** Eq. 8.2 (Mäkinen, Handbook of Plastic Optics, Ch. 8) cools a
plate: its centre reaches the ejection temperature, the faces held at the
mould's. A thick optic also loses heat through its sides. Properties are
constant (a `ThermalBlock`'s) and the mould is at one temperature, as eq. 8.2
assumes.

**Guarantees.**
- **The series** (Carslaw and Jaeger): a plate's centre, a long cylinder's
  axis, and their products for a box and a finite cylinder. A box with two
  sides that do not end is the plate (factor 1). The plate's series is eq. 8.2
  to 10⁻⁴ at the blocks' temperatures. The cube and the long cylinder follow
  their first terms once those dominate, with J0's first zero 2.404826 and
  coefficient 1.601975.
- **The shape factor** is the shape's series time over the series time of a
  plate as thick as its smallest dimension. It depends on the temperatures,
  not on the diffusivity. `shape_cooling_band` is eq. 8.2 at that dimension
  times the factor, so a block fitted to eq. 8.2 stays fitted.
- **The finite elements** (scikit-fem, the `thermal` extra) agree with the
  series: a revolved square section and an extruded square to 0.3 %, a box on
  12 tetrahedra a side to 4 %. Each run gives the time the hottest point
  reaches the ejection temperature (the criterion the cost uses) and the time
  the part's mean does, which comes first.
- **The wall behind a contact.** With a contact length ℓ = k / h_c (the
  part's conductivity over the contact coefficient, `contact_length_mm`), the
  faces lose heat as −k ∂T/∂n = h_c (T − T_mould); ℓ = 0 holds them at the
  mould's temperature. An extruded cube's hottest point agrees with the
  product of the plate's series on its Biot roots (λ tan λ = Bi) to 0.3 %.
- **A share of the volume left hot.** Each run keeps, at every step, the
  temperature above which each share of the volume (0 to 0.5, in hundredths)
  lies, so `FemCooling.time` reads the time until no more than a share is above
  the ejection temperature, for any ejection temperature the run cooled to,
  and for another diffusivity (the time scales as 1/α at a fixed contact
  length). These times agree with the series' own field sampled on a grid: a
  cube held and behind a contact (1.5 %), and a cylinder, which checks the
  revolved part's r weighting (0.5 %). Share 0 is the hottest point.
- **The mesh has no flat triangle.** A section's mesh keeps no triangle of
  no area (three points along one edge), so a wall behind a contact, which
  leaves the boundary's nodes free, cannot grow without bound: the RXI's
  0.04 mm cap cools to the end.
- **The blocks are their functions**: `cooling_time` with a shape is
  `shape_cooling_band`, and refuses a wall that is not the shape's smallest
  dimension; `cooling_fem` gives each block's finite-element time, by the
  share ``above`` asked and behind the ``contact_length`` given, which needs
  its ``contact_source``.

**Not covered.** A mould whose temperature varies, its cooling channels, a
contact coefficient that changes over the cycle (it drops when the part
shrinks off the wall), the packing phase, and properties that depend on
temperature. No contact coefficient is given: one comes with its source. What these factors do to real parts (the macrolens of
Mäkinen 2010, Table 8.3's prism) is shown in stream 42's notebooks, not tested.

**Checked by.** `test_thermal_shapes.py`, and the blocks' test in
`test_blocks_moulding_cost.py`.
