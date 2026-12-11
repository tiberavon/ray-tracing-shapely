---
id: C-SMS-05
title: The lens built point by point for a prescribed irradiance gives it, traced, across the receiver's controlled part, to the march's first order; an irradiance out of the lens's reach is refused; the uncontrolled centre is reported
parties:
  provides: nonimaging_design (irradiance_lens.design_irradiance_lens, IrradianceLens)
  relies:   an illumination design read by its trace (KD5)
binds: nonimaging_design (irradiance_lens.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_irradiance_lens.py::test_an_irradiance_out_of_the_lenss_reach_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_irradiance_lens.py::test_the_design_has_a_flat_bottom_a_top_to_the_axis_and_an_uncontrolled_centre; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_irradiance_lens.py::test_traced_the_lens_gives_the_irradiance_outside_its_centre
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_irradiance_lens.py::test_traced_the_lens_gives_the_irradiance_outside_its_centre
tracked_by: null
conflicts_with: null
refines: C-SMS-01
rationale: KD5
since: 0.4
---

# C-SMS-05 — A lens for a prescribed irradiance

**Assumptions.** A Lambertian emitter E1E2, a flat-bottomed lens O1O2 above it,
a receiver R1R2 above the lens, all symmetric about one vertical axis, in air
(Chaves §10.3, Fig. 10.26–10.30).

**Guarantees.**
- **Out of reach is refused.** Where the étendue per unit length asked for at
  R1 exceeds what the whole lens gives R1, the design is refused, naming both
  numbers and what to change.
- **The design.**
  - The bottom is flat. The top runs from O1, through the Cartesian oval O1X1
    and the march of Fig. 10.27–10.29, to the axis, monotonically along it and
    above the bottom.
  - The central stretch of the receiver the construction does not reach is
    reported (`uncontrolled`, the book's R_L R_R).
- **Traced** (Fresnel reflection off):
  - the irradiance across the receiver's controlled part follows the
    prescribed shape: max/min of E/shape below 1.2 for a flat target and 1.4
    for a ramp. The book's step along the last point's tangent is first
    order, and the ramp shows its bump;
  - no light falls past the receiver's ends.

**Checked by.** `test_irradiance_lens.py`. The ramp is traced and asserted
in the notebook `31_sms_wavefronts_prescribed_output_example` (section 5).
