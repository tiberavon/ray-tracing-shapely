---
id: C-KOH-04
title: The superposed-patch prediction of a Köhler lens's irradiance is returned with the traced irradiance and their difference, never alone, in the trace's units; on Example 12.1 it is within its stated aberration share
parties:
  provides: analysis_field (kohler_view.patch_prediction, kohler_view.PatchPrediction)
  relies:   whoever predicts a Köhler pattern before tracing it, or reads how far the lenticulations' aberrations take the trace from the ideal channels
binds: analysis_field (kohler_view.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_view.py::test_a_prediction_is_never_alone; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_view.py::test_the_patch_prediction_against_the_trace; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_view.py::test_a_source_on_one_side_lights_the_other_side_of_each_exit_lenticulation; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_view.py::test_the_layer_draws_each_patch_and_both_profiles
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_kohler_view.py::test_a_prediction_is_never_alone
tracked_by: null
conflicts_with: null
refines: C-KOH-01
rationale: KD5
since: 0.4
---

# C-KOH-04 — the superposed patches, never alone

**Assumptions.** A `KohlerLens` or `KohlerChannelledLens` in a scene with
one Lambertian beam, the source: any segment inside the integration area.
Partial reflection off (`partial_reflect=False`) when the prediction is to
be compared.

**The prediction.** In an ideal channel each lit point of the exit
lenticulation sees the whole entrance lenticulation lit, so it radiates with
the source's radiance toward the whole receiver. On R1R2 a channel's
irradiance is the field of a Lambertian segment, the lit part of its exit
lenticulation; outside R1R2 it is 0 (Winston, Field Theory §3.4):
E(x) = L* Σ_k J_lit(k)(x)·N. The lit part is each source end mapped by the
ray through the middle of the entrance lenticulation onto the exit one, the
two clipped to the lenticulation's ends (`lit_part`). L* is the source's
basic radiance from the power the trace emitted and its width, so the
prediction is in the trace's units, not fitted to it.

**Guarantees.**
- **Never alone (loud).** `patch_prediction` traces the scene and returns
  `PatchPrediction`: the prediction, the traced irradiance (the mean over the
  seeds), its noise, their difference, `aberration_share` (Σ|traced −
  predicted| / Σ predicted) and `noise_share` (Σ noise / Σ predicted). A
  `PatchPrediction` without its trace, with a trace over other bins, or with
  a number that is not finite is refused. No function returns the
  prediction alone.
- **The lit parts.** With the whole emitter every exit lenticulation is lit
  whole, and the predicted power on R1R2 is L* times the lens's étendue
  (within 3 %, the bins' quadrature). A source on one half of the
  integration area lights the other half of every exit lenticulation (the
  entrance lenticulation's image is inverted), either side of the axis.
- **Against the trace** (Example 12.1, w = 0.004, three seeds): the traced
  power is 85–100 % of the predicted (95 % measured: the crosstalk that
  leaves the receiver), and `aberration_share` is under 0.25 (0.18
  measured, of which the seeds' noise about 0.06); for the right half of the
  integration area, under 0.3 (0.19 measured).
- **Drawn.** `draw_kohler_layer` draws each channel's lit part and its fan
  to the receiver, the junctions, and the predicted and traced profiles,
  each element with its channel, étendue or values (`KB6`).

**Not covered.** The prediction of a channelled lens's surface beyond its
channels and of its steps: their light is in the trace and in the
difference, not in the prediction. The lit part is a one-ray map of each
source end; the spread of the image (the aberration) is what the
difference measures.

**Checked by.** `test_kohler_view.py`.
