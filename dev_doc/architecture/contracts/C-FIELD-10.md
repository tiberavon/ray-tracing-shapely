---
id: C-FIELD-10
title: An optic's four étendues (Chaves §10.4) are Hottel's strings between its emitter, its apertures and its receiver; it couples exactly when U1 = U2, with margin 0 and first-order tolerance
parties:
  provides: analysis_field (coupling.coupling_report, coupling.apertures_of)
  relies:   a designer or an agent asking whether an optic couples a bundle or shapes the light on its receiver, and what tolerance its étendue margin buys
binds: analysis_field (coupling.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_coupling.py::test_the_sms_lens_couples_with_no_margin; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_coupling.py::test_the_irradiance_lens_shapes_with_a_margin; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_coupling.py::test_a_receiver_too_small_cannot_take_the_light_and_bad_input_is_refused; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_coupling.py::test_traced_the_sms_lens_delivers_its_etendue_and_fills_the_bundle; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_coupling.py::test_traced_the_irradiance_lens_delivers_u1_over_the_whole_receiver; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sms_tools.py::test_an_rr_lens_of_the_scene_its_disturbance_and_its_coupling
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_coupling.py::test_the_sms_lens_couples_with_no_margin
tracked_by: null
conflicts_with: null
refines: C-FIELD-06
rationale: KD5
since: 0.4
---

# C-FIELD-10 — Couples or shapes: the four étendues

**Assumptions.** A Lambertian emitter segment, an optic given by its aperture
(its two edges), or by an entry and an exit aperture for a lens with a thick
rim, and a receiver segment. The same medium on both sides of the optic. For
the measured part, a scene whose only source is the emitter, Lambertian and
random.

**Guarantees.**
- **The strings.** U1 (emitter to the entry aperture), U2 (exit aperture to
  the receiver) and U3 (exit aperture to the lit stretch of the receiver) are
  `etendue_strings` between those segments, whichever way each is drawn.
  Without a trace, U3 = U2.
- **The verdict.** The optic *couples* when U1 = U2 to a relative `rtol`
  (the margin is then exactly 0), *shapes* when U1 < U2, and *cannot* when
  U1 > U2 (the receiver cannot take all the light). The margin is U2/U1 − 1,
  and the tolerance class is `etendue.tolerance_class` of it, the rule
  `etendue_margin` uses (`C-FIELD-06`): first order with no margin, second
  order with some.
- **On the reference optics.** The Example 9.1 SMS lens, through its entry
  and exit apertures (`apertures_of`, the ends of its N and X edges): U1 = U2
  = its design étendue to 1e-9, so it couples with margin 0. The
  prescribed-irradiance lens: U1 is the étendue it was designed for, U2 > 2 U1,
  so it shapes, with second-order tolerance.
- **Measured.** U4 is the share of the emitter's power that crosses the
  receiver, times its whole étendue 2n|E1E2|, and the lit stretch is where
  that power falls (the extreme 0.2% at each end left out). Traced with
  Fresnel reflection off: the SMS lens delivers U1 within 5% and fills the
  bundle toward its receiver (U4/U3 = 1 within 5%); the irradiance lens
  delivers U1 within 3% over the whole receiver and fills U1/U2 of the bundle
  within 5%. This is Chaves's U4 = U1 ≪ U2.
- **Refused, with the reason.** A segment that is not two distinct finite
  points; a layout the strings do not cover; a scene that traces more than
  one source, or puts no light on the receiver.

**Checked by.** `test_coupling.py`; the agent tool in `test_sms_tools.py`.
