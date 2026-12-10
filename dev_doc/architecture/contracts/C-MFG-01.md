---
id: C-MFG-01
title: The cooling wall is the largest circle inscribed in the section -- a slab of thickness t gives t, a disc of radius r gives 2r, an RXI its ring with its place -- and for a revolved part it is the inscribed sphere, on or off the axis
parties:
  provides: manufacturability (geometry.cooling_wall, geometry.outline_polygon)
  relies:   the cooling and cycle estimates, and every rule that reads a wall
binds: manufacturability (geometry.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_a_slab_gives_its_thickness_and_a_disc_its_diameter; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_the_rxi_cooling_wall_is_its_ring; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_a_revolved_parts_inscribed_sphere_is_the_circle; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_freeform_solid.py::test_ff_02_a_tilted_plate_its_wall_along_the_normal; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_freeform_solid.py::test_ff_05_a_measured_free_form_reaches_the_estimate
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_the_rxi_cooling_wall_is_its_ring
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-MFG-01 — the cooling wall is the inscribed circle

**Assumptions.** A designed glass whose outline is valid (`C-MFG-12`), its
arcs and curves sampled to `max_sag` (1e-4 design units by default), and a
`PhysicalScale` (`C-MFG-14`).

**Guarantees.**
- **The inscribed circle.** `cooling_wall` gives the diameter and the
  centre of the largest circle inscribed in the section (polylabel, to 1e-6
  of the outline's size), in mm. A slab of thickness t gives t; a disc of
  radius r gives 2r; the RXI of `RXIOpticDirect((−1, 0), (1, 0), 10°,
  n = 1.5)` gives 2.285 at x = ±2.56, its ring, where the largest vertical
  chord (2.48) would overstate it by 8 %.
- **A revolved part.** The section is the whole meridian section. The
  largest sphere inscribed in the solid has the circle's diameter wherever
  the circle sits, on the axis or off it: the sphere's meridian section is
  the circle, and revolving a point moves it no closer to the section's
  boundary. The result says whether the circle reaches the axis (a lump at
  the centre, not a ring) and gives the axial wall to compare.
- **An extruded part.** The wall is no more than the extrusion's length.
- **A free-form part.** Its section says nothing of its wall, so
  `cooling_wall` and `volume_mass` refuse a `Free()` declaration and take
  a `Free(volume_mm3=, wall_mm=, measured=)` that carries them, measured
  in 3D, saying so in the note. `freeform.measure_plate` measures a plate
  between two height fields over a rectangle: its volume by a midpoint
  integral, and its wall as the largest t/√(1 + |∇m|²) on the grid (t the
  thickness, m the mid-surface), no more than the rectangle's sides; a
  flat plate of thickness t gives t, two parallel planes of slope 0.5 give
  t/√1.25.

**Not covered.** A free-form solid's exact inscribed sphere (the plate's
wall is the normal thickness of a thin plate, not a 3D distance field); whether
the inscribed circle is the right wall for a cooling estimate (the cooling
model's calibration).

**Checked by.** `test_manufacturing_geometry.py`; the revolved case by
sampling the sphere in 3D against the section. `test_freeform_solid.py`:
flat, tilted and domed plates, and a measured `Free` through the estimate.
