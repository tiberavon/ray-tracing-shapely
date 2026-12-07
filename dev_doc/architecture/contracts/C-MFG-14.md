---
id: C-MFG-14
title: A measure in mm needs a PhysicalScale, derived from a physical length of the scene (the source, the target, their distance, or a PhysicalScene's unit); there is no default, and two lengths that disagree are refused, naming both
parties:
  provides: manufacturability (scale.PhysicalScale, scale.characteristic_lengths, scale.scale_from_*, scale.require_scale)
  relies:   every geometry measure and estimate in mm; the reports, whose first line is the scale
binds: manufacturability (scale.py, geometry.py)
port: null
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_characteristic_lengths_of_a_design_with_both_ends_finite; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_the_scale_from_the_source_and_from_the_target_agree; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_two_lengths_that_disagree_are_refused_naming_both; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_a_source_at_infinity_has_no_length; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_lengths_need_units_and_measures_need_a_scale; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_the_scale_from_the_scene
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_manufacturing_geometry.py::test_two_lengths_that_disagree_are_refused_naming_both
tracked_by: null
conflicts_with: null
refines: null
rationale: KC4
since: 0.4
---

# C-MFG-14 — the physical scale comes from a length of the scene

**Assumptions.** A designed element built from its requirement (it records
its construction arguments), or a scene with a beam, a detector or a
`PhysicalScene`. Physical lengths are pint quantities or strings, which
needs pint (the radiometry extra) when a scale is made.

**Guarantees.**
- **No default.** Every geometry measure in mm takes a `PhysicalScale` and
  refuses anything else, saying how to make one.
- **Named lengths.** `characteristic_lengths` gives a designed element's
  `"source"`, `"target"` and `"distance"` in design units, where the design
  has them, read from its construction arguments. A source or target at
  infinity has no key: an RXI, RX, XR, XX, aplanatic optic or CPC gives its
  receiver, also as `"source"` (its source when used as a collimator), and
  no target or distance. An element it does not know is refused, listing
  those it does.
- **Units checked.** A bare number, or a quantity that is not a length, is
  refused.
- **Agreement.** The scales from two lengths of one design agree to 1e-12
  when the lengths are the design's proportions; two lengths more than the
  tolerance (1 % by default) apart are refused, naming both, their design
  and physical values. A `PhysicalScene`'s unit is one such length.
- **Its origin is kept.** A `PhysicalScale` carries the length it came
  from and those that confirmed it; `describe()` gives them in one line.

**Not covered.** Whether the length given is the right one for the part (an
LED's emitting width against its package's): that is the designer's.

**Checked by.** `test_manufacturing_geometry.py`.
