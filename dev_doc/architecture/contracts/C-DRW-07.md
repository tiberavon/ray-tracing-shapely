---
id: C-DRW-07
title: A part read back from its drawing is the design; each optical face rebuilt from its prescription alone misses the design by no more than the prescription's budget, the part traces as the design, and a face the drawing does not place is refused
parties:
  provides: manufacturability (read_back.read_back, read_back.ReadBack)
  relies:   the toolmaker cutting the part from the drawing; C-DRW-02 (the prescriptions and their budgets); C-MFG-05 (an exported face's tolerance)
binds: manufacturability (read_back.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_read_back.py::test_c_drw_07_a_singlet_read_back_is_the_design_and_traces_as_it; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_read_back.py::test_c_drw_07_a_table_is_read_between_its_points; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_read_back.py::test_c_drw_07_a_wrong_radius_and_an_unplaced_asphere_are_refused
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_read_back.py::test_c_drw_07_a_singlet_read_back_is_the_design_and_traces_as_it
tracked_by: null
conflicts_with: null
refines: C-DRW-02
rationale: KD1
since: 0.4
---

# C-DRW-07 — A part read back from its drawing is the design

**Assumptions.** A drawing (`drawing.json`, `C-DRW-02`, `C-DRW-03`) of a
revolved or extruded part, and the design element it was made from, which
gives the full section and the straight spans. Every optical face is taken
from the drawing.

**Guarantees.**
- **Read from the drawing alone.** A sphere, conic or even asphere crossing
  the axis of a revolved part is placed at the face's vertex on the axis and
  signed by the face's own sag (the drawing's radius is unsigned); its terms
  are scaled from mm to design units. A table is a Hermite spline through
  its points with their normals, mirrored to the other side of the axis. A
  straight span (plane, cylinder, cone) is the profile's line.
- **Measured.** Each face read back is compared with the design's face (the
  drawing's own profile) at `check_points` points, a table's at its points
  and three between each: the largest distance and normal angle, within the
  prescription's budget (an export's sag and slope tolerance, a table's
  budget, 1 µm and 200 µrad otherwise, `C-MFG-05`).
- **Traces as the design.** The glass read back is a `BasePrism` with the
  design's index; a singlet read back traces as the design (the same power,
  the same pattern to 1e-6).
- **Refused loudly.** `DrawingError` for a face outside its budget (each
  face's measures in the message), a sphere, conic or asphere the drawing
  does not place (off the axis, or on an extruded part: no vertex or axis
  on the drawing), a face not in the element, a free-form part.

**Not covered.** Free-form parts (NURBS nets, Forbes Q2D): their read-back
is in 3D, the STEP's faces sampled and traced through the bridge, and is
not built. Tolerances: the part is read back at its nominal prescriptions;
a toleranced part is `C-MFG-10`'s perturbation.

**Checked by.** `test_manufacturing_read_back.py`.
