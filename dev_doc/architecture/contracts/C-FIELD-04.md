---
id: C-FIELD-04
title: The measured field of an ideal flow-line mirror is its design field within the estimator's noise, and a mirror off its flow line reads above it
parties:
  provides: analysis_field (measured_field.measure_vector_flux, measured_field.mirror_disturbance)
  relies:   whoever reads a design as undisturbed, or a disturbance as real (the field drawings and the agent tools of the field)
binds: analysis_field (measured_field.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_measured_field.py::test_an_ideal_flow_line_mirror_does_not_disturb_its_design_field; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_measured_field.py::test_a_lambertian_strip_measures_its_analytic_field; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_measured_field.py::test_refusals_say_why
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_measured_field.py::test_the_irradiance_is_j_dot_n_as_the_book_draws_it
tracked_by: null
conflicts_with: null
refines: C-FIELD-01
rationale: KD5
since: 0.4
---

# C-FIELD-04 — A mirror on a flow line leaves its field as designed, and the noise says how sure that is

**Assumptions.**
- **The scene:** an element with a design field (its `design_field()`: the
  Lambertian segments whose flow lines its mirrors are on, edges at infinity
  included).
- **The light:** sources that draw their rays at random, so two traces are
  independent.
- **The comparison:** inside a region within the mirrors.

**Guarantees.**
- **The field is measured from the trace alone.**
  - **The estimator:** **J** per cell is the track-length estimator, Σ P ℓ **t** / A
    over the traced segments' pieces in the cell, each segment cut exactly
    at the grid's lines. A collimated beam reads its irradiance P / W.
  - **Every ray counts:** every ray is traced, including the dimmest
    (`MIN_BRIGHTNESS_EXP`).
  - **The noise:** the noise floor is the standard error of two traces with
    different seeds.
- **The measured field meets the analytic one.** Through L* = P / U, a
  Lambertian strip's measured **J** is its analytic **J** within the noise.
  ∇·**J** is 0 within its noise. The irradiance counted on a line is **J**·**N**
  there (Field Theory Fig. 3.15).
- **An ideal mirror does not disturb its design field.**
  - **The ideal designs:** lit from its receiver, an ideal CPC's and an ideal
    trumpet's measured **J** inside their mirrors differs from L* times the
    design field by the noise. The RMS difference over the RMS noise is
    about 1, at about 1 % of the field.
  - **A mirror off its flow line:** a CPC with one arm moved off by a tenth of
    its receiver reads well above it.

**If the assumption is violated.** With no random source, two traces are the
same and there is no noise to measure against: `mirror_disturbance` refuses
it, naming the cause. So does a region that holds no whole cell.

**Checked by.** `test_measured_field.py`, at ray density 10:
- the ideal CPC reads 1.12 and the trumpet 0.79;
- the CPC with its right arm moved by 0.1 reads 3.8, worst by the gap at
  the receiver;
- at density 20 the ideal CPC reads 0.96, the trumpet 1.03, and the moved arms
  3.5 (0.05) and 7.3 (0.1).

Witness: the book's irradiance curve, 0.35 at ±50 and 0.15 at ±75.
