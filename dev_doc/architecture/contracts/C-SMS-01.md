---
id: C-SMS-01
title: An SMS step aims at any wavefront through one target protocol; a point or a flat wavefront gives exactly the step the point and plane arguments gave, and a wavefront given as a curve gives the point's or the plane's where it samples one
parties:
  provides: nonimaging_design (sms_chain.Target, PointTarget, PlaneTarget, EikonalTarget, SampledWavefront, cartesian_oval; sms_chain_step)
  relies:   every SMS element (RR, XR, RX, the direct RXI) and the prescribed-output optics of Chaves Ch. 10, whose output wavefronts are curves
binds: nonimaging_design (sms_chain.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_targets.py::test_point_and_plane_targets_give_the_old_step_bit_for_bit; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_targets.py::test_a_points_circle_is_the_point_and_a_line_is_the_flat_wavefront; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_targets.py::test_an_eikonal_of_a_point_source_as_a_target_is_the_point; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_targets.py::test_the_generalised_oval_between_two_circles_is_the_classic_oval; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_targets.py::test_the_generalised_oval_between_two_curved_wavefronts_keeps_s_and_refracts
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_targets.py::test_the_generalised_oval_between_two_curved_wavefronts_keeps_s_and_refracts
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-SMS-01 — SMS to any wavefront

**Assumptions.** A target is a wavefront an SMS step aims at, in a medium of
known index: a point, a flat wavefront, the eikonal of a source after a
refracting curve, or a curve given by points, normals along its propagation,
and an optical path at each point.

**Guarantees.**
- **The old step is unchanged.** `PointTarget` and `PlaneTarget` call
  `ccoptpt` and `coptsl` as the point and plane arguments did. The step
  they give equals the old one to the last bit, or both refuse. The RR, XR,
  RX, DTIRC, RXI and direct-RXI elements serialize to the same bytes as
  before the protocol.
- **A curve that samples a known wavefront is that wavefront.**
  - A circle about G carrying the optical path nρ gives G's path, direction
    and step to 2e-6.
  - A straight line gives the flat wavefront to 1e-9.
  - The eikonal of a point source as a target gives the point to 1e-9.
- **The normal's sign is the propagation's.** Normals that turn back along
  the curve are refused, naming the point. Without normals, `toward` chooses
  them at the first point and continuity the rest.
- **The generalised Cartesian oval** (`cartesian_oval`, Chaves Fig. 9.2):
  - between two circles it is the classic oval (`ccoptpt`) to 5e-6;
  - between two arbitrary curved wavefronts, each of its points has the
    optical path S to 1e-9, and its normal refracts the source's ray into the
    target's to 1e-9.

**Checked by.** `test_sms_targets.py`; the six elements' serializations
hashed against the code before the protocol, identical.
